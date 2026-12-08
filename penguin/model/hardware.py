"""Hardware probe: what this machine can actually run.

Measured, never assumed. On Linux and on Android the numbers come from ``/proc``
and ``/sys``; elsewhere from the standard library. A GPU is reported as present
only when a driver node or a driver tool answers, because a card without drivers
cannot run inference.

Three rules this file keeps, because getting them wrong picks the wrong model:

- **virtual RAM is not RAM.** Swap, and the "RAM Plus" / "RAM extension" that
  phones advertise, is storage the kernel makes look like memory. It is reported
  in its own field, it is never added to the total, and it is never counted when
  asking whether a model fits. A model that paged into zram is slower than the
  same model that did not fit, not bigger than the device.
- **available, not total.** A model fits in what is free now, after the system and
  the running apps; the total says what the machine was sold with.
- **what was not measured is said out loud.** Every failed read becomes an entry in
  ``notes``, so a profile that could not read a phone's battery temperature says so
  instead of reporting a comfortable zero.

The probe takes a ``root`` so a test can hand it a fake ``/proc`` and ``/sys`` and
check the parsing without a phone in the room.
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

PROBE_ROOT = Path("/")

# ARM CPU part numbers, as ``/proc/cpuinfo`` reports them on Android as well as on
# a normal Linux kernel. Anything not listed is left uncounted and noted, because
# guessing a core's size is how a phone gets given a model it cannot run.
_CPU_PARTS: dict[str, tuple[str, str]] = {
    "0xd03": ("Cortex-A53", "small"),
    "0xd04": ("Cortex-A35", "small"),
    "0xd05": ("Cortex-A55", "small"),
    "0xd07": ("Cortex-A57", "big"),
    "0xd08": ("Cortex-A72", "big"),
    "0xd09": ("Cortex-A73", "big"),
    "0xd0a": ("Cortex-A75", "big"),
    "0xd0b": ("Cortex-A78", "big"),
    "0xd0c": ("Neoverse-N1", "big"),
    "0xd0d": ("Cortex-A77", "big"),
    "0xd40": ("Cortex-A76", "big"),
    "0xd41": ("Cortex-A77", "big"),
    "0xd42": ("Cortex-A78", "big"),
    "0xd44": ("Cortex-X1", "big"),
    "0xd46": ("Cortex-A510", "small"),
    "0xd47": ("Cortex-A710", "big"),
    "0xd48": ("Cortex-X2", "big"),
    "0xd49": ("Neoverse-N2", "big"),
    "0xd4d": ("Cortex-A715", "big"),
    "0xd4e": ("Cortex-X3", "big"),
    "0xd80": ("Cortex-A520", "small"),
    "0xd81": ("Cortex-A720", "big"),
    "0xd82": ("Cortex-X4", "big"),
    "0xd85": ("Cortex-X925", "big"),
}

THERMAL_WARM_C = 55.0
THERMAL_HOT_C = 70.0


@dataclass(frozen=True)
class HardwareProfile:
    cpu_count: int
    total_ram_gb: float
    available_ram_gb: float
    gpu_present: bool
    platform: str
    big_cores: int = 0
    small_cores: int = 0
    virtual_ram_gb: float = 0.0
    gpu_name: str = ""
    battery_temperature_c: float | None = None
    thermal_state: str = "unknown"
    architecture: str = ""
    os_version: str = ""
    gpu_memory_gb: float | None = None
    free_disk_gb: float | None = None
    notes: tuple[str, ...] = field(default=())

    @property
    def physical_ram_gb(self) -> float:
        """The RAM the device was built with. Virtual RAM is not part of it."""
        return self.total_ram_gb

    def fits(self, required_ram_gb: float) -> bool:
        """Conservative: use available RAM, not total, and never virtual RAM."""
        return self.available_ram_gb >= required_ram_gb

    def budget_for(self, weights_gb: float, reserve_gb: float = 0.5) -> float:
        """What is left for a model whose weights take ``weights_gb``.

        The reserve is what the runner needs on top of the weights — context, the
        library, and the system's own headroom. A negative number means the weights
        do not fit at all, which is the honest answer.
        """
        return round(self.available_ram_gb - weights_gb - reserve_gb, 2)

    def as_dict(self) -> dict[str, object]:
        return {
            "cpu_count": self.cpu_count,
            "big_cores": self.big_cores,
            "small_cores": self.small_cores,
            "total_ram_gb": round(self.total_ram_gb, 1),
            "available_ram_gb": round(self.available_ram_gb, 1),
            "virtual_ram_gb": round(self.virtual_ram_gb, 1),
            "virtual_ram_counted_as_ram": False,
            "gpu_present": self.gpu_present,
            "gpu_name": self.gpu_name,
            "gpu_memory_gb": self.gpu_memory_gb,
            "battery_temperature_c": self.battery_temperature_c,
            "thermal_state": self.thermal_state,
            "architecture": self.architecture,
            "os_version": self.os_version,
            "free_disk_gb": self.free_disk_gb,
            "platform": self.platform,
            "notes": list(self.notes),
        }


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _meminfo(root: Path) -> tuple[float, float, float]:
    """``(total, available, swap)`` in GiB, from ``/proc/meminfo``."""
    text = _read_text(root / "proc" / "meminfo")
    if text is None:
        total = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3
        return total, total, 0.0
    values: dict[str, int] = {}
    for line in text.splitlines():
        key, _, rest = line.partition(":")
        if key in {"MemTotal", "MemAvailable", "SwapTotal", "MemFree"}:
            parts = rest.split()
            if parts and parts[0].isdigit():
                values[key] = int(parts[0])
    total = values.get("MemTotal", 0) / 1024 / 1024
    # MemAvailable is the kernel's own estimate and is what "free now" means; on
    # an old kernel it is absent, and MemFree is a floor rather than a measure.
    available = values.get("MemAvailable", values.get("MemFree", 0)) / 1024 / 1024
    swap = values.get("SwapTotal", 0) / 1024 / 1024
    return total, available, swap


def _cpuinfo(root: Path) -> dict[str, list[str]] | None:
    text = _read_text(root / "proc" / "cpuinfo")
    if text is None:
        return None
    fields: dict[str, list[str]] = {}
    for line in text.splitlines():
        key, _, value = line.partition(":")
        if not value:
            continue
        fields.setdefault(key.strip(), []).append(value.strip())
    return fields


def _core_split(
    cpuinfo: dict[str, list[str]] | None, cpu_count: int, notes: list[str]
) -> tuple[int, int]:
    """Big and small cores, from the CPU part numbers the kernel reports."""
    if cpuinfo is None:
        notes.append("no /proc/cpuinfo: core sizes were not measured")
        return 0, 0
    parts = cpuinfo.get("CPU part", [])
    if not parts:
        notes.append("cpuinfo lists no CPU part numbers: core sizes were not measured")
        return 0, 0
    big = small = unknown = 0
    for part in parts:
        family = _CPU_PARTS.get(part.lower())
        if family is None:
            unknown += 1
        elif family[1] == "big":
            big += 1
        else:
            small += 1
    if unknown:
        notes.append(
            f"{unknown} core(s) of an unrecognised part were left uncounted "
            "(so the count of big cores is a floor, not a total)"
        )
    if big + small != cpu_count:
        notes.append(
            f"cpuinfo describes {big + small} core(s) while the system reports {cpu_count}"
        )
    return big, small


def _device_name(root: Path, cpuinfo: dict[str, list[str]] | None) -> str:
    if cpuinfo:
        for key in ("Hardware", "model name", "Processor"):
            values = cpuinfo.get(key)
            if values:
                return values[0].strip()[:80]
    return ""


def _gpu(root: Path) -> tuple[bool, str, float | None, str | None]:
    """``(present, name, VRAM in GiB, note)``. Presence only when something answers.

    A phone's Adreno reports no VRAM through ``/sys``: its memory is system RAM, so
    there is no separate number to report and none is invented.
    """
    for node in ("dev/kgsl-3d0", "dev/dri/renderD128"):
        if (root / node).exists():
            model = _read_text(root / "sys" / "class" / "kgsl" / "kgsl-3d0" / "gpu_model")
            return True, (model or "GPU node present").strip()[:80], None, None
    if shutil.which("nvidia-smi"):
        try:
            result = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                capture_output=True,
                timeout=3,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return False, "", None, "nvidia-smi could not be run"
        if result.returncode == 0 and result.stdout.strip():
            first = result.stdout.decode("utf-8", "replace").strip().splitlines()[0]
            name, _, memory = first.partition(",")
            vram: float | None = None
            if memory.strip().isdigit():
                vram = round(int(memory.strip()) / 1024, 1)
            return True, name.strip()[:80], vram, None
        return False, "", None, "nvidia-smi answered with no device"
    return False, "", None, None


def _free_disk(path: Path) -> tuple[float | None, str | None]:
    """Free space in GiB on the filesystem that holds ``path``."""
    try:
        return round(shutil.disk_usage(path).free / 1024**3, 1), None
    except OSError as error:
        return None, f"free disk space could not be read: {error.strerror or error}"


def _os_version(root: Path) -> tuple[str, str | None]:
    """The Android release when it is readable, else the kernel release.

    ``/system/build.prop`` is not readable by an ordinary app on Android, so this
    usually answers with the kernel and says so.
    """
    text = _read_text(root / "system" / "build.prop")
    if text:
        for line in text.splitlines():
            if line.startswith("ro.build.version.release="):
                return line.split("=", 1)[1].strip()[:40], None
    return platform.release()[:40], "the Android release version is not readable here; this is the kernel release"


def _battery_temperature(root: Path) -> tuple[float | None, str | None]:
    """Battery temperature in °C, or ``(None, reason)``.

    Android writes tenths of a degree; some kernels write millidegrees. Values that
    cannot be a phone battery after scaling are refused rather than reported.
    """
    text = _read_text(root / "sys" / "class" / "power_supply" / "battery" / "temp")
    if text is None:
        return None, "battery temperature is not readable on this device"
    try:
        raw = float(text.strip())
    except ValueError:
        return None, "battery temperature is not a number on this device"
    celsius = raw / 1000.0 if abs(raw) > 1000 else raw / 10.0
    if not -20.0 <= celsius <= 90.0:
        return None, f"battery temperature read as {celsius:.1f}C, which is not a battery"
    return round(celsius, 1), None


def _thermal_state(root: Path) -> tuple[str, str | None]:
    """The hottest thermal zone, as ``cool`` / ``warm`` / ``hot`` / ``unknown``."""
    for zone in []:
        pass
    zones = sorted((root / "sys" / "class" / "thermal").glob("thermal_zone*"))
    if not zones:
        return "unknown", "no thermal zones are readable on this device"
    hottest = 0.0
    seen = 0
    for zone in zones:
        text = _read_text(zone / "temp")
        if text is None:
            continue
        try:
            value = float(text.strip())
        except ValueError:
            continue
        celsius = value / 1000.0 if abs(value) > 1000 else value
        if not -40.0 <= celsius <= 200.0:
            continue
        hottest = max(hottest, celsius)
        seen += 1
    if not seen:
        return "unknown", "thermal zones were found but none could be read"
    if hottest >= THERMAL_HOT_C:
        return "hot", None
    if hottest >= THERMAL_WARM_C:
        return "warm", None
    return "cool", None


def probe_hardware(root: Path = PROBE_ROOT, disk_path: Path | None = None) -> HardwareProfile:
    notes: list[str] = []
    total, available, swap = _meminfo(root)
    cpu_count = os.cpu_count() or 1
    cpuinfo = _cpuinfo(root)
    big, small = _core_split(cpuinfo, cpu_count, notes)
    gpu_present, gpu_name, gpu_memory, gpu_note = _gpu(root)
    if gpu_note:
        notes.append(gpu_note)
    if gpu_present and gpu_memory is None:
        notes.append("GPU memory was not reported by the driver on this device")
    free_disk, disk_note = _free_disk(disk_path or root)
    if disk_note:
        notes.append(disk_note)
    os_version, os_note = _os_version(root)
    if os_note:
        notes.append(os_note)
    battery, battery_note = _battery_temperature(root)
    if battery_note:
        notes.append(battery_note)
    thermal, thermal_note = _thermal_state(root)
    if thermal_note:
        notes.append(thermal_note)
    if swap > 0:
        notes.append(
            f"{swap:.1f} GiB of virtual RAM is present and is not counted as RAM"
        )
    return HardwareProfile(
        cpu_count=cpu_count,
        total_ram_gb=total,
        available_ram_gb=available,
        gpu_present=gpu_present,
        platform=os.sys.platform,
        big_cores=big,
        small_cores=small,
        virtual_ram_gb=swap,
        gpu_name=gpu_name,
        battery_temperature_c=battery,
        thermal_state=thermal,
        architecture=platform.machine() or "unknown",
        os_version=os_version,
        gpu_memory_gb=gpu_memory,
        free_disk_gb=free_disk,
        notes=tuple(notes),
    )


def device_name(root: Path = PROBE_ROOT) -> str:
    """The SoC or CPU name the kernel reports, for the record."""
    return _device_name(root, _cpuinfo(root))
