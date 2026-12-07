from pathlib import Path

import pytest
from adb_fakes import ONE, TWO, FakeRunner
from desktop_bench.adb.client import AdbClient
from desktop_bench.adb.process import AdbError, Output
from desktop_bench.adb.scan import scan_device
from inspection_contracts.device_snapshot import parse_device_snapshot


def test_synthetic_roundtrip_conversions_and_no_serial_export():
    runner = FakeRunner()
    runner.listing = TWO
    snapshot = scan_device(AdbClient(Path("synthetic.exe"), runner=runner), "SYNTHETIC_2")
    fields = snapshot.fields
    assert snapshot.status == "COMPLETE"
    assert fields.manufacturer.value == "Fixture OEM"
    assert fields.api_level.value == 34
    assert fields.architectures.value == ["arm64-v8a", "armeabi-v7a"]
    assert fields.ram_total_bytes.value == 8 * 1024**3
    assert fields.data_total_bytes.value == 64 * 1024**3
    assert fields.data_available_bytes.value == 48 * 1024**3
    assert fields.screen_physical.value.width == 1080
    assert fields.battery_charge_percent.value == 80
    assert fields.battery_temperature_c.value == 31.5
    assert fields.battery_voltage_mv.value == 4200
    encoded = snapshot.model_dump_json().encode()
    assert b"SYNTHETIC_" not in encoded
    assert parse_device_snapshot(encoded) == snapshot
    reads = [call for call, _ in runner.calls if "shell" in call]
    assert len(reads) == 15
    assert all(call[5:7] == ["-t", "2"] for call in reads)


@pytest.mark.parametrize(
    "name,raw,field",
    [
        ("model", "", "model"),
        ("api_level", "bad", "api_level"),
        ("security_patch", "2026-02-30", "security_patch"),
        ("ram", "MemTotal: 8 MB", "ram_total_bytes"),
        ("battery", "level: 100\nscale: 0", "battery_charge_percent"),
        (
            "storage",
            "Filesystem 1K-blocks Used Available Use% Mounted on\nx 1 0 2 0% /data",
            "data_available_bytes",
        ),
    ],
)
def test_missing_or_invalid_is_null(name, raw, field):
    runner = FakeRunner()
    runner.responses[name] = raw
    snapshot = scan_device(AdbClient(Path("synthetic.exe"), runner=runner))
    observed = getattr(snapshot.fields, field)
    assert snapshot.status == "PARTIAL"
    assert observed.value is None and observed.status == "UNKNOWN"
    assert observed.evidence is None and observed.reason_code is not None


@pytest.mark.parametrize(
    "response,reason",
    [
        (AdbError("ADB_TIMEOUT"), "timeout"),
        (AdbError("ADB_OUTPUT_LIMIT"), "output_limit"),
        (Output("", "permission denied", 1), "permission_denied"),
        (Output("Permission Denial: dumpsys denied", "", 0), "permission_denied"),
        (Output("", "unexpected failure with private data", 1), "command_failed"),
    ],
)
def test_command_failure_keeps_other_fields(response, reason):
    runner = FakeRunner()
    runner.responses["model"] = response
    snapshot = scan_device(AdbClient(Path("synthetic.exe"), runner=runner))
    assert snapshot.status == "PARTIAL"
    assert snapshot.fields.model.status == "ERROR"
    assert snapshot.fields.model.reason_code == reason
    assert snapshot.fields.brand.value == "Fixture"


@pytest.mark.parametrize(
    "listing,reason",
    [
        ("List of devices attached\n", "disconnected"),
        (ONE.replace("transport_id:1", "transport_id:3"), "transport_changed"),
        (ONE.replace(" device product:", " offline product:"), "disconnected"),
        (ONE.replace(" device product:", " unauthorized product:"), "permission_denied"),
    ],
)
def test_interrupt_discards_unconfirmed_read_and_never_switches(listing, reason):
    runner = FakeRunner()
    runner.listing = TWO

    def disconnect(fake, name):
        if fake.read_count == 2:
            fake.listing = listing + TWO.splitlines()[-1] + "\n"

    runner.on_read = disconnect
    snapshot = scan_device(AdbClient(Path("synthetic.exe"), runner=runner), "SYNTHETIC_1")
    assert snapshot.status == "INTERRUPTED" and snapshot.error_code == reason
    assert snapshot.fields.manufacturer.value == "Fixture OEM"
    assert snapshot.fields.brand.value is None
    assert runner.read_count == 2
    assert all(call[5:7] == ["-t", "1"] for call, _ in runner.calls if "shell" in call)


def test_whole_scan_budget():
    runner = FakeRunner()
    ticks = iter([0, 0, 0, 20])
    snapshot = scan_device(
        AdbClient(Path("synthetic.exe"), runner=runner), scan_timeout=10, clock=lambda: next(ticks)
    )
    assert snapshot.status == "INTERRUPTED" and snapshot.error_code == "scan_timeout"
    assert snapshot.fields.manufacturer.value is None
    assert runner.read_count == 1


def test_overridden_battery_is_not_real_measurement():
    runner = FakeRunner()
    runner.responses["battery"] += "UPDATES STOPPED -- use reset to restart\n"
    snapshot = scan_device(AdbClient(Path("synthetic.exe"), runner=runner))
    assert snapshot.fields.battery_temperature_c.value is None
    assert snapshot.fields.battery_temperature_c.reason_code == "untrusted_source"
    assert not any("reset" in arg for call, _ in runner.calls for arg in call)


def test_no_implicit_persistence(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    scan_device(AdbClient(Path("synthetic.exe"), runner=FakeRunner()))
    assert not list(tmp_path.iterdir())
