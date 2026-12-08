"""The hardware probe, against a fake /proc and /sys.

The property under test is the one the owner asked for: virtual RAM is reported
but never counted, and anything the probe could not read is said out loud instead
of being reported as a comfortable zero.
"""

from pathlib import Path

import pytest

from penguin.model.hardware import device_name, probe_hardware


def a_phone(
    tmp_path: Path,
    *,
    total_mb: int = 3900,
    available_mb: int = 1200,
    swap_mb: int = 1024,
    battery: str | None = "310",
    zone_temp: str | None = "45000",
    gpu_node: bool = True,
    parts: tuple[str, ...] = ("0xd0b",) * 4 + ("0xd05",) * 4,
) -> Path:
    root = tmp_path / "phone"
    (root / "proc").mkdir(parents=True)
    (root / "proc" / "meminfo").write_text(
        f"MemTotal: {total_mb * 1024} kB\n"
        f"MemAvailable: {available_mb * 1024} kB\n"
        f"MemFree: {available_mb * 512} kB\n"
        f"SwapTotal: {swap_mb * 1024} kB\n",
        encoding="utf-8",
    )
    cpuinfo = ["processor\t: 0", "Hardware\t: Qualcomm Technologies, Inc SM6450"]
    for index, part in enumerate(parts, start=1):
        cpuinfo += [f"processor\t: {index}", f"CPU part\t: {part}"]
    (root / "proc" / "cpuinfo").write_text("\n".join(cpuinfo) + "\n", encoding="utf-8")
    if battery is not None:
        supply = root / "sys" / "class" / "power_supply" / "battery"
        supply.mkdir(parents=True)
        (supply / "temp").write_text(battery, encoding="utf-8")
    if zone_temp is not None:
        zone = root / "sys" / "class" / "thermal" / "thermal_zone0"
        zone.mkdir(parents=True)
        (zone / "temp").write_text(zone_temp, encoding="utf-8")
    if gpu_node:
        (root / "dev").mkdir()
        (root / "dev" / "kgsl-3d0").write_text("", encoding="utf-8")
    return root


def test_virtual_ram_is_reported_and_never_counted_as_ram(tmp_path):
    profile = probe_hardware(a_phone(tmp_path))
    assert profile.total_ram_gb == pytest.approx(3900 / 1024)
    assert profile.available_ram_gb == pytest.approx(1200 / 1024)
    assert profile.virtual_ram_gb == pytest.approx(1.0)
    assert profile.physical_ram_gb == profile.total_ram_gb
    assert profile.fits(1.0) is True
    assert profile.fits(1.9) is False
    assert profile.as_dict()["virtual_ram_counted_as_ram"] is False
    assert any("not counted as RAM" in note for note in profile.notes)


def test_the_fit_question_uses_available_ram_not_the_total(tmp_path):
    profile = probe_hardware(a_phone(tmp_path, total_mb=3900, available_mb=800))
    assert profile.fits(1.5) is False
    assert profile.budget_for(0.53) == pytest.approx(-0.25)
    assert profile.budget_for(2.0) < 0


def test_big_and_small_cores_are_read_from_the_part_numbers(tmp_path):
    profile = probe_hardware(a_phone(tmp_path))
    assert profile.big_cores == 4
    assert profile.small_cores == 4
    assert any("unrecognised" not in note for note in profile.notes)


def test_an_unrecognised_core_is_not_guessed(tmp_path):
    profile = probe_hardware(a_phone(tmp_path, parts=("0xdead",) * 4))
    assert profile.big_cores == 0
    assert profile.small_cores == 0
    assert any("unrecognised" in note for note in profile.notes)


def test_battery_temperature_in_tenths_and_millidegrees(tmp_path):
    assert probe_hardware(a_phone(tmp_path)).battery_temperature_c == 31.0
    other = tmp_path / "milli"
    other.mkdir()
    assert probe_hardware(a_phone(other, battery="31000")).battery_temperature_c == 31.0


def test_a_battery_temperature_that_cannot_be_a_battery_is_refused(tmp_path):
    profile = probe_hardware(a_phone(tmp_path, battery="99999"))
    assert profile.battery_temperature_c is None
    assert any("not a battery" in note for note in profile.notes)
    other = tmp_path / "nan"
    other.mkdir()
    assert probe_hardware(a_phone(other, battery="hot")).battery_temperature_c is None


def test_the_thermal_state_follows_the_hottest_zone(tmp_path):
    cool = tmp_path / "cool"
    cool.mkdir()
    assert probe_hardware(a_phone(cool, zone_temp="45000")).thermal_state == "cool"
    warm = tmp_path / "warm"
    warm.mkdir()
    assert probe_hardware(a_phone(warm, zone_temp="60000")).thermal_state == "warm"
    hot = tmp_path / "hot"
    hot.mkdir()
    assert probe_hardware(a_phone(hot, zone_temp="78000")).thermal_state == "hot"


def test_what_could_not_be_read_is_reported(tmp_path):
    root = tmp_path / "bare"
    (root / "proc").mkdir(parents=True)
    (root / "proc" / "meminfo").write_text("MemTotal: 4194304 kB\n", encoding="utf-8")
    profile = probe_hardware(root)
    assert profile.battery_temperature_c is None
    assert profile.thermal_state == "unknown"
    assert profile.gpu_present is False
    assert any("battery temperature" in note for note in profile.notes)
    assert any("thermal" in note for note in profile.notes)
    assert any("cpuinfo" in note for note in profile.notes)


def test_a_gpu_is_present_only_when_a_node_or_tool_answers(tmp_path):
    assert probe_hardware(a_phone(tmp_path)).gpu_present is True
    other = tmp_path / "nogpu"
    other.mkdir()
    assert probe_hardware(a_phone(other, gpu_node=False)).gpu_present is False


def test_the_soc_name_is_recorded(tmp_path):
    assert "SM6450" in device_name(a_phone(tmp_path))


def test_the_profile_keeps_its_original_fields_for_callers(tmp_path):
    from penguin.model.hardware import HardwareProfile

    profile = HardwareProfile(
        cpu_count=4, total_ram_gb=8.0, available_ram_gb=6.0, gpu_present=False, platform="linux"
    )
    assert profile.fits(5.5) is True
    assert profile.as_dict()["virtual_ram_gb"] == 0.0
    assert profile.as_dict()["thermal_state"] == "unknown"


def test_architecture_os_version_and_free_disk_are_reported(tmp_path):
    profile = probe_hardware(a_phone(tmp_path), disk_path=tmp_path)
    assert profile.architecture
    assert profile.os_version
    assert profile.free_disk_gb is not None and profile.free_disk_gb > 0
    assert profile.gpu_memory_gb is None
    assert any("GPU memory" in note for note in profile.notes)


def test_an_android_release_is_read_when_the_file_is_readable(tmp_path):
    root = a_phone(tmp_path)
    (root / "system").mkdir()
    (root / "system" / "build.prop").write_text(
        "ro.build.version.release=13\nro.build.version.sdk=33\n", encoding="utf-8"
    )
    assert probe_hardware(root).os_version == "13"
