from pathlib import Path

import pytest
from adb_fakes import ONE, TWO, FakeRunner
from desktop_bench.adb.client import AdbClient, find_adb, parse_devices
from desktop_bench.adb.process import AdbError, Output


def test_device_attributes_and_multiple_selection():
    devices = parse_devices(TWO)
    assert [item.transport_id for item in devices] == [1, 2]
    assert devices[0].model == "Fixture_Phone"
    runner = FakeRunner()
    runner.listing = TWO
    client = AdbClient(Path("synthetic.exe"), runner=runner)
    with pytest.raises(AdbError, match="MULTIPLE_DEVICES"):
        client.select(None)
    assert client.select("SYNTHETIC_2").transport_id == 2
    with pytest.raises(AdbError, match="DEVICE_NOT_FOUND"):
        client.select("unknown; arbitrary shell")
    assert all("shell" not in call[0] for call in runner.calls)


@pytest.mark.parametrize(
    "state,code",
    [
        ("unauthorized", "DEVICE_UNAUTHORIZED"),
        ("offline", "DEVICE_OFFLINE"),
        ("recovery", "DEVICE_UNSUPPORTED_STATE"),
        ("no permissions", "ADB_PERMISSION_DENIED"),
    ],
)
def test_states_are_not_scannable(state, code):
    runner = FakeRunner()
    runner.listing = ONE.replace(" device product:", f" {state} product:")
    with pytest.raises(AdbError, match=code):
        AdbClient(Path("synthetic.exe"), runner=runner).select(None)
    assert runner.read_count == 0


@pytest.mark.parametrize(
    "listing,code",
    [
        ("List of devices attached\n", "NO_DEVICES"),
        (ONE.replace(" transport_id:1", ""), "TRANSPORT_ID_UNAVAILABLE"),
        (ONE.replace("SYNTHETIC_1", "127.0.0.1:5555"), "USB_DEVICE_REQUIRED"),
        (ONE.replace("SYNTHETIC_1", "emulator-5554"), "USB_DEVICE_REQUIRED"),
        (ONE.replace("SYNTHETIC_1", "adb-synthetic._adb-tls-connect._tcp"), "USB_DEVICE_REQUIRED"),
    ],
)
def test_absent_transport_and_non_usb_candidates(listing, code):
    runner = FakeRunner()
    runner.listing = listing
    with pytest.raises(AdbError, match=code):
        AdbClient(Path("synthetic.exe"), runner=runner).select(None)


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "server failed",
        ONE + ONE.splitlines()[1],
        ONE.replace("transport_id:1", "transport_id:0"),
        ONE.replace("transport_id:1", "transport_id:x"),
        ONE + "OTHER device transport_id:1\n",
    ],
)
def test_invalid_listing_rejected(raw):
    with pytest.raises(AdbError, match="ADB_INVALID_OUTPUT"):
        parse_devices(raw)


def test_only_allowlisted_transport_reads_and_explicit_loopback_port():
    runner = FakeRunner()
    client = AdbClient(Path("synthetic.exe"), server_port=5137, runner=runner)
    target = client.select(None)
    assert client.version() == "35.0.2"
    client.read(target, "model", 2)
    assert runner.calls[-1][1] == pytest.approx(2, abs=0.05)
    assert runner.calls[-1][0] == (
        [
            "synthetic.exe",
            "-H",
            "127.0.0.1",
            "-P",
            "5137",
            "-t",
            "1",
            "shell",
            "getprop",
            "ro.product.model",
        ]
    )
    with pytest.raises(AdbError, match="COMMAND_NOT_ALLOWED"):
        client.read(target, "install", 2)


def test_version_and_safe_error_codes():
    class Runner:
        def run(self, *args, **kwargs):
            return Output("unexpected", "", 0)

    with pytest.raises(AdbError, match="ADB_INVALID_VERSION"):
        AdbClient(Path("synthetic.exe"), runner=Runner()).version()
    runner = FakeRunner()
    runner.responses["model"] = Output("", "secret-serial: device offline", 1)
    client = AdbClient(Path("synthetic.exe"), runner=runner)
    with pytest.raises(AdbError) as error:
        client.read(client.select(None), "model", 1)
    assert str(error.value) == "DEVICE_OFFLINE"


def test_windows_crlf_version_and_conflicting_server_do_not_run_device_commands():
    class Runner(FakeRunner):
        def run(self, argv, **kwargs):
            result = super().run(argv, **kwargs)
            if argv[-1] == "version":
                return Output(result.stdout.replace("\n", "\r\n"), "", 0)
            return result

        def check_server(self, *args):
            raise AdbError("ADB_SERVER_VERSION_CONFLICT")

    runner = Runner()
    client = AdbClient(Path("synthetic.exe"), runner=runner)
    assert client.version() == "35.0.2"
    with pytest.raises(AdbError, match="ADB_SERVER_VERSION_CONFLICT"):
        client.devices()
    assert all(call[-1] == "version" for call, _ in runner.calls)


def test_adb_discovery_uses_existing_sdk_without_path_changes(tmp_path, monkeypatch):
    import desktop_bench.adb.client as module

    for key in ("ANDROID_HOME", "ANDROID_SDK_ROOT", "LOCALAPPDATA"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(module.shutil, "which", lambda _: None)
    with pytest.raises(AdbError, match="ADB_NOT_FOUND"):
        find_adb()
    sdk = tmp_path / "sdk"
    executable = sdk / "platform-tools/adb.exe"
    executable.parent.mkdir(parents=True)
    executable.write_bytes(b"synthetic-discovery-only")
    monkeypatch.setenv("ANDROID_HOME", str(sdk))
    assert find_adb() == executable.resolve()
    assert find_adb(str(executable)) == executable.resolve()
    with pytest.raises(AdbError, match="ADB_NOT_FOUND"):
        find_adb(str(tmp_path / "not-installed.exe"))
