import json
import socket
import struct
import threading
from pathlib import Path

import pytest
from desktop_bench.android_bridge.wire import BridgeError, FramedSocket, Peer, Ticket, proof
from inspection_contracts.bridge import PROTOCOL

FIXTURES = Path(__file__).resolve().parents[3] / "packages/contracts/fixtures"
GOLDEN = json.loads((FIXTURES / "bridge-auth.synthetic.json").read_text("utf-8"))
SID = GOLDEN["session_id"]


def authenticate_client(wire, session, token):
    nonce = "22" * 32
    wire.send(
        dict(type="AUTH_INIT", protocol_version=PROTOCOL, session_id=session, client_nonce=nonce)
    )
    challenge = wire.required(2)
    expected = proof(token, "server", session, nonce, challenge["server_nonce"])
    assert challenge["proof"] == expected
    wire.send(
        dict(
            type="AUTH_PROOF",
            proof=proof(token, "client", session, nonce, challenge["server_nonce"]),
        )
    )
    assert wire.required(2) == {"type": "AUTH_OK"}


def test_hmac_shared_golden():
    for role in ("server", "client"):
        assert (
            proof(
                bytes.fromhex(GOLDEN["token"]),
                role,
                SID,
                GOLDEN["client_nonce"],
                GOLDEN["server_nonce"],
            )
            == GOLDEN[role + "_proof"]
        )


def test_real_socket_handshake_consumes_ticket_once():
    left, right = socket.socketpair()
    token = bytes.fromhex(GOLDEN["token"])
    ticket = Ticket(SID, token)
    errors = []

    def client():
        try:
            authenticate_client(FramedSocket(right), SID, token)
        except Exception as error:
            errors.append(type(error).__name__)

    worker = threading.Thread(target=client)
    worker.start()
    try:
        ticket.authenticate(FramedSocket(left))
        worker.join(3)
        assert not errors and not worker.is_alive()
        assert ticket.used and ticket.token == b""
        with pytest.raises(BridgeError, match="TOKEN_EXPIRED_OR_USED"):
            ticket.authenticate(FramedSocket(left))
    finally:
        left.close()
        right.close()


@pytest.mark.parametrize("change", ["session", "proof", "expired"])
def test_auth_rejects_bad_credentials(change):
    class Wire:
        def __init__(self):
            self.sent = []

        def required(self, timeout):
            if not self.sent:
                return dict(
                    type="AUTH_INIT",
                    protocol_version=PROTOCOL,
                    session_id="bad" if change == "session" else SID,
                    client_nonce="22" * 32,
                )
            return {"type": "AUTH_PROOF", "proof": "00" * 32}

        def send(self, value):
            self.sent.append(value)

    ticket = Ticket(SID, b"x" * 32, ttl=-1 if change == "expired" else 60)
    with pytest.raises(BridgeError):
        ticket.authenticate(Wire())
    assert not ticket.used


def test_partial_packets_and_limits():
    left, right = socket.socketpair()
    wire = FramedSocket(left)
    try:
        raw = b'{"safe":1}'
        frame = struct.pack(">I", len(raw)) + raw
        right.sendall(frame[:2])
        assert wire.receive(0.01) is None
        right.sendall(frame[2:6])
        assert wire.receive(0.01) is None
        right.sendall(frame[6:])
        assert wire.receive(0.1) == {"safe": 1}
        right.sendall(struct.pack(">I", 65537))
        with pytest.raises(BridgeError, match="FRAME_SIZE"):
            wire.receive(0.1)
    finally:
        left.close()
        right.close()


def test_peer_foreign_session_and_sequence_rejected():
    cases = json.loads((FIXTURES / "bridge-cases.json").read_text("utf-8"))["cases"]
    message = cases[0]["message"]

    class Wire:
        def send(self, value):
            pass

        def receive(self, timeout):
            return message

    with pytest.raises(BridgeError, match="SESSION_MISMATCH"):
        Peer(Wire(), "22222222-2222-4222-8222-222222222222").wait({"HELLO"}, 0.1)
    peer = Peer(Wire(), SID)
    peer.remote_seq = 4
    with pytest.raises(BridgeError, match="INVALID_SEQUENCE"):
        peer.wait({"HELLO"}, 0.1)


def test_duplicate_is_acked_once_without_returning_result_twice():
    cases = json.loads((FIXTURES / "bridge-cases.json").read_text("utf-8"))["cases"]
    first = cases[0]["message"]
    second = dict(first, message_id="33333333-3333-4333-8333-333333333333", seq=1)

    class Wire:
        def __init__(self):
            self.queue = [first, first, second]
            self.sent = []

        def send(self, value):
            self.sent.append(value)

        def receive(self, timeout):
            return self.queue.pop(0)

    wire = Wire()
    peer = Peer(wire, SID)
    assert peer.wait({"HELLO"}, 0.2).message_id == first["message_id"]
    assert peer.wait({"HELLO"}, 0.2).message_id == second["message_id"]
    assert len(wire.sent) == 3


def test_heartbeat_timeout_is_not_reported_as_success():
    import time

    class Wire:
        def send(self, value):
            pass

        def receive(self, timeout):
            return None

    peer = Peer(Wire(), SID)
    peer.last_received = time.monotonic() - 9
    with pytest.raises(BridgeError, match="HEARTBEAT_TIMEOUT"):
        peer.wait({"HELLO"}, 0.1)


def test_retransmission_preserves_message_id():
    import time

    cases = json.loads((FIXTURES / "bridge-cases.json").read_text("utf-8"))["cases"]

    class Wire:
        def __init__(self):
            self.sent = []

        def send(self, value):
            self.sent.append(value)

        def receive(self, timeout):
            return cases[0]["message"]

    wire = Wire()
    peer = Peer(wire, SID)
    identity = peer.send("SESSION_START", {})
    peer.pending[identity][1] = time.monotonic() - 3
    peer.wait({"HELLO"}, 0.2)
    assert wire.sent[0] == wire.sent[1]
