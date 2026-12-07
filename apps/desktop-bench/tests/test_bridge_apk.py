from pathlib import Path
from types import SimpleNamespace

import pytest
from desktop_bench.adb.process import Output
from desktop_bench.android_bridge.apk import PACKAGE, Artifact, PackageOps, Tools
from desktop_bench.android_bridge.wire import BridgeError

PIN = "8f33a43a98e65a0d59561a1f8543601410df685b979775eff295330b7ba054c8"


class ToolRunner:
    def __init__(self, cert=PIN, package=PACKAGE):
        self.cert, self.package = cert, package

    def run(self, argv, **kwargs):
        if "verify" in argv:
            return Output(f"Signer #1 certificate SHA-256 digest: {self.cert}\r\n", "", 0)
        return Output(
            f"package: name='{self.package}' versionCode='2' versionName='0.2.0'\n"
            "minSdkVersion:'26'\napplication-debuggable\n",
            "",
            0,
        )


def test_own_apk_and_certificate_pin(tmp_path):
    apk = tmp_path / "own.apk"
    apk.write_bytes(b"synthetic-not-an-apk")
    tools = Tools(Path("java"), Path("signer.jar"), Path("aapt"))
    good = Artifact(apk, tools, ToolRunner())
    assert good.version == "0.2.0" and good.min_sdk == 26 and good.debuggable
    with pytest.raises(BridgeError, match="APK_SIGNATURE_MISMATCH"):
        Artifact(apk, tools, ToolRunner(cert="00" * 32))
    with pytest.raises(BridgeError, match="APK_PACKAGE_MISMATCH"):
        Artifact(apk, tools, ToolRunner(package="other.app"))


def test_missing_package_is_not_an_operation_error_and_bootstrap_not_in_argv():
    calls = []

    class Runner:
        def check_server(self, *args):
            pass

        def run(self, argv, **kwargs):
            calls.append((argv, kwargs))
            return Output("", "", 1 if "path" in argv else 0)

    client = SimpleNamespace(
        executable=Path("synthetic.exe"),
        server_port=5037,
        _protocol=41,
        runner=Runner(),
        assert_same=lambda *a: None,
    )
    target = SimpleNamespace(transport_id=7)
    ops = PackageOps(client, target, None)
    assert ops.installed() is None
    ops.bootstrap({"token": "synthetic-only"})
    argv, kwargs = calls[-1]
    assert "synthetic-only" not in repr(argv) and b"synthetic-only" in kwargs["input_data"]
    assert argv[5:7] == ["-t", "7"]


def test_uninstall_refuses_foreign_signature():
    ops = PackageOps(None, None, None)
    operations = []

    def installed():
        raise BridgeError("APK_SIGNATURE_MISMATCH")

    ops.installed = installed
    ops.call = lambda args, **kwargs: operations.append(args)
    with pytest.raises(BridgeError):
        ops.uninstall()
    assert operations == []


def test_reverse_cleanup_preserves_foreign_mapping():
    ops = PackageOps(None, None, None)
    ops.mappings = lambda: {"tcp:30001": "tcp:9999"}
    operations = []
    ops.call = lambda args, **kwargs: operations.append(args)
    with pytest.raises(BridgeError, match="REVERSE_OWNERSHIP_CONFLICT"):
        ops.remove_reverse(30001, 50000)
    assert not operations


def test_malformed_installed_apk_path_is_not_pulled():
    ops = PackageOps(None, None, None)
    calls = []

    def call(args, **kwargs):
        calls.append(args)
        return "package:/sdcard/customer.jpg"

    ops.call = call
    with pytest.raises(BridgeError, match="INSTALLED_PACKAGE_UNVERIFIED"):
        ops.installed()
    assert len(calls) == 1
