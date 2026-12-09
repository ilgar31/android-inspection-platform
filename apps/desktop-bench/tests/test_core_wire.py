import socket
import sys
import threading
import time
from uuid import uuid4

import pytest
from desktop_bench.adb.process import AdbError, ProcessRunner
from desktop_bench.android_bridge.core_wire import CorePeer
from desktop_bench.android_bridge.wire import BridgeError, FramedSocket, Ticket, proof


def test_rolling_window_allows_more_than_256_real_frames():
    left, right = socket.socketpair()
    with left, right:
        session = str(uuid4())
        a, b = CorePeer(left, session), CorePeer(right, session)
        for _ in range(600):
            a.send("HEARTBEAT", {"reply": False})
            assert b.poll(0.1) is None
            assert a.poll(0.1) is None
        assert b.received == 600 and a.received == 600
        assert len(a.seen) == len(b.seen) == 512
        assert not a.pending and not b.pending


def test_duplicate_is_acknowledged_but_modified_reuse_is_rejected():
    left, right = socket.socketpair()
    with left, right:
        session = str(uuid4())
        a, b = CorePeer(left, session), CorePeer(right, session)
        identifier = a.send(
            "TEST_START",
            {
                "run_id": str(uuid4()),
                "test_version": "1.0.0",
                "mode": "automatic",
                "parameters": {},
            },
            "battery.basic",
            1,
        )
        raw = dict(a.pending[identifier][0])
        assert b.poll(0.1).type == "TEST_START"
        a.wire.send(raw)
        assert b.poll(0.1) is None
        raw["payload"] = dict(raw["payload"], mode="manual")
        a.wire.send(raw)
        with pytest.raises(BridgeError, match="MESSAGE_ID_REUSED"):
            b.poll(0.1)


def test_replayed_evicted_sequence_cannot_be_executed_again():
    left, right = socket.socketpair()
    with left, right:
        session = str(uuid4())
        a, b = CorePeer(left, session), CorePeer(right, session)
        a.send("SESSION_CANCEL", {"reason": "operator_cancelled"})
        raw = next(iter(a.pending.values()))[0]
        b.poll(0.1)
        a.poll(0.1)
        for _ in range(513):
            a.send("HEARTBEAT", {"reply": False})
            b.poll(0.1)
            a.poll(0.1)
        a.wire.send(raw)
        with pytest.raises(BridgeError, match="INVALID_SEQUENCE"):
            b.poll(0.1)


def test_core_hmac_roundtrip_and_cross_version_separation():
    left, right = socket.socketpair()
    session = str(uuid4())
    token = b"synthetic-security-token-32bytes!"[:32]
    ticket = Ticket(session, token, protocol="1.2.0")
    errors = []

    def android():
        try:
            w = FramedSocket(right)
            nonce = "11" * 32
            w.send(
                dict(
                    type="AUTH_INIT",
                    protocol_version="1.2.0",
                    session_id=session,
                    client_nonce=nonce,
                )
            )
            challenge = w.required(2)
            server = challenge["server_nonce"]
            assert challenge["proof"] == proof(token, "server", session, nonce, server, "1.2.0")
            w.send(
                dict(
                    type="AUTH_PROOF", proof=proof(token, "client", session, nonce, server, "1.2.0")
                )
            )
            assert w.required(2) == {"type": "AUTH_OK"}
        except Exception as error:
            errors.append(type(error).__name__)

    t = threading.Thread(target=android)
    t.start()
    with left, right:
        ticket.authenticate(FramedSocket(left))
        t.join(3)
    assert ticket.used and ticket.token == b"" and errors == [] and not t.is_alive()
    assert proof(token, "server", session, "11" * 32, "22" * 32) != proof(
        token, "server", session, "11" * 32, "22" * 32, "1.2.0"
    )


def test_cancellation_kills_only_owned_child_and_joins_pipe_workers():
    event = threading.Event()
    timer = threading.Timer(0.3, event.set)
    timer.start()
    start = time.monotonic()
    try:
        with pytest.raises(AdbError, match="OPERATION_CANCELLED"):
            ProcessRunner().run(
                [sys.executable, "-c", "import time; time.sleep(30)"],
                timeout=30,
                cancel_event=event,
            )
    finally:
        timer.cancel()
        timer.join()
    assert time.monotonic() - start < 5
