import json
import socket
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from desktop_bench.android_bridge import session as module
from desktop_bench.android_bridge.apk import PACKAGE
from desktop_bench.android_bridge.wire import BridgeError, FramedSocket, Peer
from inspection_contracts.bridge import FIELDS
from test_bridge_wire import authenticate_client


@pytest.fixture
def harness(tmp_path, monkeypatch):
    class Ops:
        def __init__(self, *args):
            pass

        def inspect(self):
            return {"installed": False, "android_api": 36}

        def mappings(self):
            return {}

        def install(self):
            if context.fail == "install":
                raise BridgeError("INSTALL_FAILED")
            context.installed = True

        def reverse(self, phone, host):
            if context.fail == "reverse":
                raise BridgeError("REVERSE_FAILED")
            context.host = host

        def bootstrap(self, value):
            if context.fail == "bootstrap":
                raise BridgeError("BOOTSTRAP_FAILED")
            context.bootstrap = value

        def start(self):
            if context.fail == "start":
                raise BridgeError("START_FAILED")

            def app():
                try:
                    with socket.create_connection(
                        ("127.0.0.1", context.host), timeout=2
                    ) as connection:
                        wire = FramedSocket(connection)
                        data = context.bootstrap
                        authenticate_client(wire, data["session_id"], bytes.fromhex(data["token"]))
                        peer = Peer(wire, data["session_id"])
                        peer.send(
                            "HELLO",
                            {
                                "app_version": "0.2.0",
                                "android_api": 36,
                                "capabilities": ["battery.basic"],
                            },
                        )
                        peer.wait({"SESSION_START"}, 3)
                        if context.fail == "consent":
                            peer.send("ERROR", {"code": "CONSENT_DENIED"})
                            return
                        peer.send("SESSION_READY", {})
                        command = peer.wait({"TEST_START"}, 3)
                        if context.fail == "disconnect":
                            return
                        template = json.loads(
                            (
                                Path(__file__).resolve().parents[3]
                                / "packages/contracts/fixtures/bridge-cases.json"
                            ).read_text("utf-8")
                        )["cases"][8]["message"]["payload"]
                        from uuid import uuid4

                        sample = str(uuid4())
                        values = [50.0, 25.0, 4200.0, "charging", "usb", True, "Li-ion"]
                        from inspection_contracts.bridge import UNITS

                        for code, value in zip(FIELDS, values, strict=True):
                            payload = dict(
                                template,
                                command_message_id=command.message_id,
                                sample_id=sample,
                                value=value,
                                unit=UNITS[code],
                            )
                            peer.send("TEST_RESULT", payload, code, 1)
                        peer.wait({"SESSION_COMPLETE"}, 3)
                except Exception as error:
                    context.errors.append(type(error).__name__ + ":" + str(error))

            context.worker = threading.Thread(target=app)
            context.worker.start()

        def remove_reverse(self, *args):
            context.reverse_removed = True

        def clear_bootstrap(self):
            context.bootstrap = {}

        def uninstall(self):
            if context.fail == "cleanup":
                raise BridgeError("UNINSTALL_FAILED")
            context.installed = False

    context = SimpleNamespace(
        fail=None, installed=False, bootstrap={}, worker=None, errors=[], reverse_removed=False
    )
    monkeypatch.setattr(module, "PackageOps", Ops)
    monkeypatch.setattr(module, "receipt_directory", lambda: tmp_path)
    target = SimpleNamespace(
        serial="SYNTHETIC_1", model="Fixture", product="fixture", model_code="fixture"
    )
    client = SimpleNamespace(select=lambda serial: target, assert_same=lambda *a: None)
    artifact = SimpleNamespace(certificate="11" * 32, sha256="22" * 32)
    return context, client, artifact, tmp_path


def test_full_session_over_real_local_sockets_cleans_resources(harness):
    context, client, artifact, folder = harness
    result = module.run_session(client, artifact)
    context.worker.join(4)
    assert context.errors == []
    assert result["status"] == "COMPLETE", result
    assert len(result["results"]) == 7 and result["cleanup"]["status"] == "COMPLETE"
    assert not context.installed and context.reverse_removed
    assert not list(folder.iterdir())
    assert "SYNTHETIC_1" not in json.dumps(result) and "token" not in json.dumps(result)


@pytest.mark.parametrize(
    "phase", ["install", "reverse", "bootstrap", "start", "consent", "disconnect"]
)
def test_failure_at_each_stage_cleans_without_fake_success(harness, phase):
    context, client, artifact, folder = harness
    context.fail = phase
    result = module.run_session(client, artifact)
    if context.worker:
        context.worker.join(4)
    assert result["status"] == ("INTERRUPTED" if phase == "disconnect" else "ERROR")
    assert result["cleanup"]["status"] == "COMPLETE"
    assert not context.installed and not list(folder.iterdir())


def test_pending_cleanup_receipt_is_not_a_false_success(harness):
    context, client, artifact, folder = harness
    context.fail = "cleanup"
    result = module.run_session(client, artifact)
    context.worker.join(4)
    assert result["cleanup"]["status"] == "PENDING"
    receipts = list(folder.glob("*.json"))
    assert len(receipts) == 1
    data = json.loads(receipts[0].read_text("utf-8"))
    assert "token" not in data and "results" not in data and data["package"] == PACKAGE
    context.fail = None
    assert module.cleanup_receipt(client, artifact, receipts[0])["status"] == "COMPLETE"
    assert not list(folder.iterdir())


def test_forged_receipt_does_not_touch_device(harness):
    _, client, artifact, folder = harness
    path = folder / "forged.json"
    path.write_text('{"package":"other"}')
    assert module.cleanup_receipt(client, artifact, path)["status"] == "PENDING"
    assert path.exists()


def test_listener_setup_failure_leaves_no_lock_or_receipt(harness, monkeypatch):
    _, client, artifact, folder = harness

    class FailedSocket:
        def setsockopt(self, *args):
            pass

        def bind(self, *args):
            raise OSError("synthetic bind failure")

        def close(self):
            pass

    monkeypatch.setattr(module.socket, "socket", lambda *args: FailedSocket())
    with pytest.raises(OSError):
        module.run_session(client, artifact)
    assert not list(folder.iterdir())
