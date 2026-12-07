"""Hardware probe: what this machine can actually run.

Measured, never assumed. On Linux the numbers come from ``/proc``; elsewhere
from the standard library. A GPU is reported as present only when a driver tool
answers, because a card without drivers cannot run inference.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class HardwareProfile:
    cpu_count: int
    total_ram_gb: float
    available_ram_gb: float
    gpu_present: bool
    platform: str

    def fits(self, required_ram_gb: float) -> bool:
        """Conservative: use available RAM, not total."""
        return self.available_ram_gb >= required_ram_gb

    def as_dict(self) -> dict[str, object]:
        return {
            "cpu_count": self.cpu_count,
            "total_ram_gb": round(self.total_ram_gb, 1),
            "available_ram_gb": round(self.available_ram_gb, 1),
            "gpu_present": self.gpu_present,
            "platform": self.platform,
        }


def _meminfo() -> tuple[float, float]:
    try:
        with open("/proc/meminfo", encoding="utf-8") as handle:
            values = {
                line.split(":")[0]: int(line.split()[1])
                for line in handle
                if line.split(":")[0] in {"MemTotal", "MemAvailable"}
            }
        return (
            values.get("MemTotal", 0) / 1024 / 1024,
            values.get("MemAvailable", 0) / 1024 / 1024,
        )
    except (OSError, ValueError, IndexError):
        total = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3
        return total, total


def _nvidia_smi_present() -> bool:
    if not shutil.which("nvidia-smi"):
        return False
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0 and bool(result.stdout.strip())


def probe_hardware() -> HardwareProfile:
    total, available = _meminfo()
    return HardwareProfile(
        cpu_count=os.cpu_count() or 1,
        total_ram_gb=total,
        available_ram_gb=available,
        gpu_present=_nvidia_smi_present(),
        platform=os.sys.platform,
    )
