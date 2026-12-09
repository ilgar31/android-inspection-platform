import base64
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from desktop_bench.android_bridge.apk import ApkPolicy, Artifact, PackageOps, Tools
from desktop_bench.android_bridge.release import (
    AUTHORITY,
    RELEASE_ACTIVITY,
    RELEASE_PACKAGE,
    BootstrapPayload,
    DevelopmentIdentity,
)
from desktop_bench.android_bridge.wire import BridgeError
from test_bridge_apk import PIN, ToolRunner

FIXTURES = Path(__file__).resolve().parents[3] / "packages/contracts/fixtures"
CASES = json.loads((FIXTURES / "release-bootstrap-cases.json").read_text())


@pytest.mark.parametrize("case", CASES["cases"], ids=lambda case: case["name"])
def test_shared_bootstrap_shapes(case):
    from pydantic import ValidationError

    value = CASES["base"] | case["overrides"]
    if case["valid"]:
        assert BootstrapPayload.model_validate(value).model_dump() == value
    else:
        with pytest.raises(ValidationError):
            BootstrapPayload.model_validate(value)


def identity():
    result = object.__new__(DevelopmentIdentity)
    result.certificate = "12" * 32
    result.invoke = lambda expected, data: base64.b64encode(b"s" * 256).decode()
    return result


def test_signed_envelope_binds_challenge_device_and_session():
    value = {
        "protocol_version": "1.1.0",
        "session_id": "11111111-2222-4333-8444-555555555555",
        "port": 35001,
        "token": "ab" * 32,
    }
    result = json.loads(identity().envelope(value, "11" * 32, "22" * 32))
    raw = base64.b64decode(result["payload"])
    data = json.loads(raw)
    assert data == dict(
        value,
        bootstrap_version=1,
        challenge="11" * 32,
        package=RELEASE_PACKAGE,
        device_binding="22" * 32,
        ttl_ms=60000,
    )
    assert raw == json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


@pytest.mark.parametrize("challenge,ttl", [("bad", 60), ("00" * 32, 0), ("00" * 32, 60001)])
def test_bad_challenge_or_ttl_not_signed(challenge, ttl):
    with pytest.raises(BridgeError, match="INVALID_BOOTSTRAP_CHALLENGE"):
        identity().envelope({}, challenge, "00" * 32, ttl_ms=ttl)


def test_secret_only_in_stdin_and_all_operations_selected():
    calls = []

    class Ops:
        target = SimpleNamespace(serial="SYNTHETIC_1", transport_id=7)

        def installed(self):
            return True

        def call(self, argv, **kwargs):
            calls.append((argv, kwargs))
            if "challenge" in argv:
                return "Result: Bundle[{challenge=" + "11" * 32 + "}]"
            if "status" in argv:
                return "Result: Bundle[{state=PENDING}]"
            return ""

    token = "ab" * 32
    identity().deliver(
        Ops(),
        {
            "protocol_version": "1.1.0",
            "port": 35001,
            "token": token,
            "session_id": "11111111-2222-4333-8444-555555555555",
        },
    )
    assert "run-as" not in repr(calls)
    assert token not in repr([argv for argv, _ in calls])
    writes = [(argv, kw) for argv, kw in calls if "write" in argv]
    assert len(writes) == 1 and writes[0][0][4] == f"content://{AUTHORITY}/bootstrap"
    assert token in base64.b64decode(json.loads(writes[0][1]["input_data"][4:])["payload"]).decode()


def test_release_requires_explicit_pin_and_non_debuggable(tmp_path):
    path = tmp_path / "release.apk"
    path.write_bytes(b"synthetic")
    tools = Tools(Path("java"), Path("signer"), Path("aapt"))
    policy = ApkPolicy(RELEASE_PACKAGE, RELEASE_ACTIVITY, PIN, release=True)
    with pytest.raises(BridgeError, match="RELEASE_MUST_NOT_BE_DEBUGGABLE"):
        Artifact(path, tools, ToolRunner(package=RELEASE_PACKAGE), policy=policy)
    with pytest.raises(BridgeError, match="APK_SIGNATURE_MISMATCH"):
        Artifact(path, tools, ToolRunner(cert="33" * 32), policy=policy)


def test_release_cleanup_never_uses_run_as():
    artifact = SimpleNamespace(policy=ApkPolicy(RELEASE_PACKAGE, RELEASE_ACTIVITY, PIN, True))
    ops = PackageOps(None, None, artifact)
    calls = []
    ops.installed = lambda: True
    ops.call = lambda argv, **kw: calls.append(argv)
    ops.clear_bootstrap()
    assert calls == [["shell", "am", "force-stop", RELEASE_PACKAGE]]


def test_release_bootstrap_cannot_fall_back_to_legacy_secret_file():
    artifact = SimpleNamespace(
        policy=ApkPolicy(RELEASE_PACKAGE, RELEASE_ACTIVITY, PIN, True), bootstrap_signer=None
    )
    ops = PackageOps(None, None, artifact)
    with pytest.raises(BridgeError, match="RELEASE_SIGNER_REQUIRED"):
        ops.bootstrap({"token": "synthetic"})
