import json
from pathlib import Path

import pytest
from adb_fakes import TWO, FakeRunner
from desktop_bench.adb import cli
from desktop_bench.adb.client import AdbClient
from desktop_bench.cli import main


@pytest.fixture
def fake_cli(monkeypatch):
    runner = FakeRunner()
    monkeypatch.setattr(cli, "find_adb", lambda _: Path("synthetic.exe"))
    monkeypatch.setattr(
        cli, "AdbClient", lambda path, **kwargs: AdbClient(path, runner=runner, **kwargs)
    )
    monkeypatch.setattr(cli, "pnp_hints", lambda: {"status": "OBSERVED", "devices": []})
    return runner


def test_cli_dispatch_and_serial_masking(fake_cli, capsys):
    assert main(["adb", "devices", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["devices"][0]["serial"] == "***IC_1"
    assert main(["adb", "devices", "--show-serials"]) == 0
    assert "SYNTHETIC_1" in capsys.readouterr().out


def test_cli_scan_uses_contract_and_preserves_partial_exit(fake_cli, capsys):
    fake_cli.responses["model"] = ""
    assert main(["adb", "scan", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "PARTIAL"
    assert result["fields"]["model"]["value"] is None
    assert "serial" not in result
    assert main(["adb", "scan"]) == 0
    assert "null [UNKNOWN:" in capsys.readouterr().out


def test_multiple_requires_selection_and_no_data_commands(fake_cli, capsys):
    fake_cli.listing = TWO
    assert main(["adb", "scan", "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["error_code"] == "MULTIPLE_DEVICES"
    assert fake_cli.read_count == 0
    assert main(["adb", "scan", "--serial", "SYNTHETIC_2", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "COMPLETE"


def test_no_devices_is_not_no_usb(fake_cli, capsys):
    fake_cli.listing = "List of devices attached\n"
    assert main(["adb", "doctor", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "NO_DEVICES" and "pnp" in result
    assert main(["adb", "scan"]) == 2
    assert "NO_DEVICES" in capsys.readouterr().out


def test_interrupted_scan_returns_partial_snapshot_and_exit_three(fake_cli, capsys):
    def disconnect(runner, name):
        runner.listing = "List of devices attached\n"

    fake_cli.on_read = disconnect
    assert main(["adb", "scan", "--json"]) == 3
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "INTERRUPTED"
    assert result["error_code"] == "disconnected"


def test_operator_cancel_does_not_echo_traceback(fake_cli, capsys):
    def cancel(runner, name):
        raise KeyboardInterrupt

    fake_cli.on_read = cancel
    assert main(["adb", "scan", "--json"]) == 130
    assert json.loads(capsys.readouterr().out) == {"error_code": "CANCELLED"}


@pytest.mark.parametrize(
    "state,code", [("unauthorized", "DEVICE_UNAUTHORIZED"), ("offline", "DEVICE_OFFLINE")]
)
def test_cli_state_instructions(fake_cli, capsys, state, code):
    fake_cli.listing = fake_cli.listing.replace(" device product:", f" {state} product:")
    assert main(["adb", "scan", "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["error_code"] == code


@pytest.mark.parametrize(
    "flag,value",
    [
        ("--server-port", "0"),
        ("--server-port", "65536"),
        ("--timeout", "nan"),
        ("--timeout", "31"),
        ("--timeout", "-1"),
    ],
)
def test_bad_options_rejected_before_launch(flag, value, fake_cli):
    with pytest.raises(SystemExit) as error:
        main(["adb", "doctor", flag, value])
    assert error.value.code == 2
    assert fake_cli.calls == []
