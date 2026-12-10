"""Synthetic Android peer over REAL localhost sockets; never hardware evidence."""

import json
import socket
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from desktop_bench.android_bridge import core_session as module
from desktop_bench.android_bridge import session as legacy
from desktop_bench.android_bridge.core_wire import CorePeer
from desktop_bench.android_bridge.wire import FramedSocket, proof
from inspection_contracts.core_bridge import DESCRIPTORS, METRICS


@pytest.fixture
def harness(tmp_path, monkeypatch):
    state = SimpleNamespace(installed=False, fail=None, workers=[], errors=[], reverse=False)
    # Simulate the timestamp captured before a long operator installation.
    # Authentication, sockets and all subsequent deadlines retain real time.
    calls = iter([100])
    monkeypatch.setattr(
        module, "time", SimpleNamespace(monotonic=lambda: time.monotonic() - next(calls, 0))
    )
    target = SimpleNamespace(
        serial="SYNTHETIC_1",
        transport_id=7,
        model="Fixture",
        product="fixture",
        model_code="fixture",
    )
    client = SimpleNamespace(select=lambda serial: target, assert_same=lambda *a: None)
    artifact = SimpleNamespace(
        sha256="22" * 32,
        certificate="11" * 32,
        policy=SimpleNamespace(package="org.androidinspection.diagnostics.release"),
    )
    monkeypatch.setattr(module.Tools, "find", lambda: SimpleNamespace(java=Path("fixture.java")))
    monkeypatch.setattr(
        module, "DevelopmentIdentity", lambda *a, **kw: SimpleNamespace(policy=artifact.policy)
    )
    monkeypatch.setattr(module, "Artifact", lambda *a, **kw: artifact)
    monkeypatch.setattr(module, "find_adb", lambda *a: Path("synthetic.exe"))
    monkeypatch.setattr(module, "AdbClient", lambda *a, **kw: client)
    monkeypatch.setattr(module, "receipt_directory", lambda: tmp_path)
    monkeypatch.setattr(legacy, "receipt_directory", lambda: tmp_path)

    class Ops:
        def __init__(self, *args):
            pass

        def inspect(self):
            return {"android_api": 33, "installed": False}

        def mappings(self):
            return {}

        def install(self):
            if state.fail == "install":
                from desktop_bench.android_bridge.wire import BridgeError

                raise BridgeError("INSTALL_TIMEOUT")
            state.installed = True

        def installed(self):
            return object() if state.installed else None

        def reverse(self, phone, host):
            state.host = host
            state.reverse = True

        def bootstrap(self, value):
            state.bootstrap = value

        def start(self):
            def app():
                try:
                    with socket.create_connection(
                        ("127.0.0.1", state.host), timeout=2
                    ) as connection:
                        wire = FramedSocket(connection)
                        data = state.bootstrap
                        nonce = "11" * 32
                        wire.send(
                            dict(
                                type="AUTH_INIT",
                                protocol_version="1.2.0",
                                session_id=data["session_id"],
                                client_nonce=nonce,
                            )
                        )
                        challenge = wire.required(2)
                        token = bytes.fromhex(data["token"])
                        wire.send(
                            dict(
                                type="AUTH_PROOF",
                                proof=proof(
                                    token,
                                    "client",
                                    data["session_id"],
                                    nonce,
                                    challenge["server_nonce"],
                                    "1.2.0",
                                ),
                            )
                        )
                        assert wire.required(2) == {"type": "AUTH_OK"}
                        peer = CorePeer(connection, data["session_id"])
                        peer.send(
                            "HELLO",
                            dict(
                                app_version="0.3.0",
                                android_api=33,
                                tests=[d.model_dump() for d in DESCRIPTORS],
                            ),
                        )
                        while True:
                            m = peer.poll(0.1)
                            if m is None:
                                continue
                            if m.type == "SESSION_START":
                                peer.send(
                                    "SESSION_READY",
                                    dict(consent_id=str(uuid4()), tests=m.payload["tests"]),
                                )
                            elif m.type == "TEST_START":
                                if state.fail == "disconnect":
                                    return
                                values = {
                                    "percent": 50.0,
                                    "celsius": 25.0,
                                    "millivolts": 4000,
                                    "bytes": 100,
                                    "boolean": False,
                                    "text": "synthetic",
                                }
                                metrics = []
                                for code, spec in METRICS[m.test_code].items():
                                    value = values.get(spec[0])
                                    if spec[0] == "state":
                                        value = (
                                            "usb" if code == "battery.power_source" else "charging"
                                        )
                                    metrics.append(
                                        dict(
                                            code=code,
                                            value=value,
                                            unit=spec[0],
                                            status="MEASURED",
                                            evidence="test.synthetic",
                                            reason_code=None,
                                        )
                                    )
                                peer.send(
                                    "TEST_EVENT",
                                    dict(
                                        run_id=m.payload["run_id"],
                                        command_message_id=m.message_id,
                                        event="STARTED",
                                    ),
                                    m.test_code,
                                    m.attempt,
                                )
                                peer.send(
                                    "TEST_RESULT",
                                    dict(
                                        run_id=m.payload["run_id"],
                                        command_message_id=m.message_id,
                                        test_version="1.0.0",
                                        mode=m.payload["mode"],
                                        status="MEASURED",
                                        method="android_api",
                                        source="android.action_battery_changed"
                                        if m.test_code == "battery.basic"
                                        else "android.activity_manager",
                                        source_version="1.0.0",
                                        criterion_id=None,
                                        sample_id=str(uuid4()),
                                        metrics=metrics,
                                        reason_code=None,
                                        elapsed_ms=1,
                                    ),
                                    m.test_code,
                                    m.attempt,
                                )
                            elif m.type in {"SESSION_COMPLETE", "SESSION_CANCEL"}:
                                peer.send("SESSION_COMPLETE", dict(reason="completed"))
                                while peer.pending:
                                    peer.poll(0.1)
                                return
                            else:
                                raise AssertionError(m.type)
                except Exception as error:
                    state.errors.append(type(error).__name__)

            t = threading.Thread(target=app)
            state.workers.append(t)
            t.start()

        def remove_reverse(self, *args):
            state.reverse = False

        def clear_bootstrap(self):
            state.bootstrap = {}

        def uninstall(self):
            state.installed = False

    monkeypatch.setattr(module, "PackageOps", Ops)
    monkeypatch.setattr(legacy, "PackageOps", Ops)
    return state, tmp_path


def test_full_session_two_tests_and_repeat_through_public_api_cleans_resources(harness):
    state, directory = harness
    session = module.DiagnosticSession(Path("synthetic.apk"), owner_consent=True)
    c = session.controller
    channel = c.subscribe()
    c.start_test("battery.basic")
    c.start_test("memory.basic")
    session.start()
    repeated = False
    import time

    until = time.monotonic() + 10
    while time.monotonic() < until:
        records = c.records()
        if records and records[0].state == "FINISHED" and not repeated:
            c.retry_test("battery.basic")
            repeated = True
        if len(records) == 3 and all(a.state == "FINISHED" for a in records):
            c.finish()
            break
        time.sleep(0.01)
    report = session.wait(10)
    for t in state.workers:
        t.join(3)
    assert state.errors == []
    assert report["status"] == "COMPLETE", report
    assert [a["test_code"] for a in report["attempts"]] == [
        "battery.basic",
        "memory.basic",
        "battery.basic",
    ]
    assert [a["attempt"] for a in report["attempts"]] == [1, 1, 2]
    assert report["cleanup"]["status"] == "COMPLETE"
    assert not state.installed and not state.reverse and not list(directory.iterdir())
    assert not any(t.is_alive() for t in state.workers)
    assert channel.qsize() == 1 and report["events"]
    assert "SYNTHETIC_1" not in json.dumps(report) and "token" not in json.dumps(report)


def test_disconnection_has_no_fabricated_result_and_stops_workers(harness):
    state, directory = harness
    state.fail = "disconnect"
    session = module.DiagnosticSession(Path("synthetic.apk"), owner_consent=True)
    session.controller.start_test("battery.basic")
    session.start()
    report = session.wait(10)
    for t in state.workers:
        t.join(3)
    assert report["status"] == "INTERRUPTED", report
    assert report["attempts"][0]["result"] is None
    assert not report["attempts"][0]["confirmed"]
    assert report["cleanup"]["status"] == "COMPLETE" and not list(directory.iterdir())


def test_owner_consent_required_before_any_resource_is_created(tmp_path):
    from desktop_bench.diagnostics.controller import CoreError

    with pytest.raises(CoreError, match="OWNER_INSTALL_AND_REMOVAL_CONSENT_REQUIRED"):
        module.DiagnosticSession(tmp_path / "not-installed.apk")


def test_ambiguous_install_retains_recovery_receipt(harness):
    state, directory = harness
    state.fail = "install"
    session = module.DiagnosticSession(Path("synthetic.apk"), owner_consent=True)
    session.controller.start_test("battery.basic")
    session.start()
    report = session.wait(10)
    assert report["cleanup"]["status"] == "PENDING"
    assert report["cleanup"]["errors"] == ["INSTALLATION_OUTCOME_UNCONFIRMED"]
    assert list(directory.glob("*.json")) and list(directory.glob("*.lock"))
    assert report["attempts"][0]["result"] is None
