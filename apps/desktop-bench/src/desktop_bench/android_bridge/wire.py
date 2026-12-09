"""Bounded framing, mutually authenticated single-use session and delivery tracking."""

import hashlib
import hmac
import json
import secrets
import select
import socket
import struct
import time
from datetime import UTC, datetime
from uuid import uuid4

from inspection_contracts.bridge import PROTOCOL, parse_bridge, strict_json


class BridgeError(Exception):
    pass


def proof(
    token: bytes, role: str, session: str, client: str, server: str, protocol=PROTOCOL
) -> str:
    if protocol not in {"1.1.0", "1.2.0"}:
        raise BridgeError("UNSUPPORTED_PROTOCOL")
    text = "|".join((role, protocol, session, client, server)).encode("ascii")
    return hmac.new(token, text, hashlib.sha256).hexdigest()


class FramedSocket:
    def __init__(self, connection: socket.socket):
        self.socket = connection
        self.buffer = bytearray()

    def send(self, value: dict):
        raw = json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode(
            "utf-8"
        )
        if not 0 < len(raw) <= 65536:
            raise BridgeError("FRAME_SIZE")
        self.socket.settimeout(3)
        try:
            self.socket.sendall(struct.pack(">I", len(raw)) + raw)
        except OSError:
            raise BridgeError("CONNECTION_LOST") from None

    def receive(self, timeout: float = 0.25) -> dict | None:
        deadline = time.monotonic() + timeout
        while True:
            if len(self.buffer) >= 4:
                length = struct.unpack(">I", self.buffer[:4])[0]
                if not 0 < length <= 65536:
                    raise BridgeError("FRAME_SIZE")
                if len(self.buffer) >= length + 4:
                    raw = bytes(self.buffer[4 : length + 4])
                    del self.buffer[: length + 4]
                    return strict_json(raw)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            try:
                if not select.select([self.socket], [], [], remaining)[0]:
                    return None
                chunk = self.socket.recv(4096)
            except OSError:
                raise BridgeError("CONNECTION_LOST") from None
            if not chunk:
                raise BridgeError("CONNECTION_LOST")
            self.buffer.extend(chunk)

    def required(self, timeout: float) -> dict:
        value = self.receive(timeout)
        if value is None:
            raise BridgeError("HANDSHAKE_TIMEOUT")
        return value


class Ticket:
    def __init__(self, session: str, token: bytes, ttl: float = 60, *, protocol=PROTOCOL):
        if protocol not in {"1.1.0", "1.2.0"}:
            raise BridgeError("UNSUPPORTED_PROTOCOL")
        self.protocol = protocol
        self.session = session
        self.token = token
        self.deadline = time.monotonic() + ttl
        self.used = False

    def authenticate(self, wire: FramedSocket):
        if self.used or time.monotonic() >= self.deadline:
            raise BridgeError("TOKEN_EXPIRED_OR_USED")
        init = wire.required(5)
        if set(init) != {"type", "protocol_version", "session_id", "client_nonce"} or (
            init["type"],
            init["protocol_version"],
            init["session_id"],
        ) != ("AUTH_INIT", self.protocol, self.session):
            raise BridgeError("AUTH_REJECTED")
        client = init["client_nonce"]
        if (
            not isinstance(client, str)
            or len(client) != 64
            or any(c not in "0123456789abcdef" for c in client)
        ):
            raise BridgeError("AUTH_REJECTED")
        server = secrets.token_hex(32)
        wire.send(
            {
                "type": "AUTH_CHALLENGE",
                "server_nonce": server,
                "proof": proof(self.token, "server", self.session, client, server, self.protocol),
            }
        )
        response = wire.required(5)
        expected = proof(self.token, "client", self.session, client, server, self.protocol)
        if (
            set(response) != {"type", "proof"}
            or response["type"] != "AUTH_PROOF"
            or not isinstance(response["proof"], str)
            or not hmac.compare_digest(response["proof"], expected)
            or time.monotonic() >= self.deadline
        ):
            raise BridgeError("AUTH_REJECTED")
        self.used = True
        self.token = b""
        wire.send({"type": "AUTH_OK"})


class Peer:
    def __init__(self, wire: FramedSocket, session: str, check_device=lambda: None):
        self.wire = wire
        self.session = session
        self.seq = 0
        self.remote_seq = -1
        self.seen = {}
        self.check_device = check_device
        self.last_check = 0
        self.last_received = time.monotonic()
        self.last_sent = time.monotonic()
        self.pending = {}

    def send(self, kind: str, payload: dict, test_code=None, attempt=None) -> str:
        message = dict(
            protocol_version=PROTOCOL,
            session_id=self.session,
            message_id=str(uuid4()),
            seq=self.seq,
            type=kind,
            test_code=test_code,
            attempt=attempt,
            timestamp=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            payload=payload,
        )
        parse_bridge(json.dumps(message).encode())
        self.seq += 1
        self.wire.send(message)
        self.last_sent = time.monotonic()
        if kind not in {"ACK", "HEARTBEAT"}:
            self.pending[message["message_id"]] = [message, self.last_sent, 0]
        return message["message_id"]

    def wait(self, kinds: set[str], timeout: float):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            now = time.monotonic()
            if now - self.last_check >= 1:
                self.check_device()
                self.last_check = time.monotonic()
            if now - self.last_received > 8:
                raise BridgeError("HEARTBEAT_TIMEOUT")
            if now - self.last_sent >= 2:
                self.send("HEARTBEAT", {"reply": False})
            for record in list(self.pending.values()):
                if now - record[1] >= 2:
                    if record[2] >= 2:
                        raise BridgeError("ACK_TIMEOUT")
                    self.wire.send(record[0])
                    record[1], record[2] = now, record[2] + 1
            value = self.wire.receive(min(0.25, max(0.001, deadline - now)))
            if value is None:
                continue
            message = parse_bridge(json.dumps(value).encode())
            if message.session_id != self.session:
                raise BridgeError("SESSION_MISMATCH")
            digest = hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
            old = self.seen.get(message.message_id)
            if old:
                if old != digest:
                    raise BridgeError("MESSAGE_ID_REUSED")
                if message.type not in {"ACK", "HEARTBEAT"}:
                    self.send("ACK", {"ack_message_id": message.message_id})
                continue
            if message.seq <= self.remote_seq or len(self.seen) >= 256:
                raise BridgeError("INVALID_SEQUENCE")
            self.remote_seq = message.seq
            self.seen[message.message_id] = digest
            self.last_received = time.monotonic()
            if message.type == "HEARTBEAT":
                if not message.payload["reply"]:
                    self.send("HEARTBEAT", {"reply": True})
                continue
            if message.type == "ERROR":
                raise BridgeError(message.payload["code"])
            if message.type == "ACK":
                self.pending.pop(message.payload["ack_message_id"], None)
                if "ACK" not in kinds:
                    continue
            if message.type not in kinds:
                raise BridgeError("UNEXPECTED_MESSAGE")
            if message.type not in {"ACK"}:
                self.check_device()
                self.send("ACK", {"ack_message_id": message.message_id})
            return message
        raise BridgeError("PHASE_TIMEOUT")
