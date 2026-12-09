"""One v1.2 I/O pump, rolling replay window and bounded reliable delivery."""

import hashlib
import json
import time
from collections import OrderedDict
from datetime import UTC, datetime
from uuid import uuid4

from inspection_contracts.core_bridge import PROTOCOL, parse_core

from .wire import BridgeError, FramedSocket


class CorePeer:
    def __init__(self, connection, session, *, clock=time.monotonic):
        self.wire = FramedSocket(connection)
        self.session = session
        self.clock = clock
        self.seq, self.remote_seq = 0, -1
        self.seen = OrderedDict()
        self.pending = {}
        self.received = 0
        self.last_received = self.last_sent = clock()

    def send(self, kind, payload, code=None, attempt=None, message_id=None):
        if self.seq >= 8192:
            raise BridgeError("MESSAGE_LIMIT")
        if kind not in {"ACK", "HEARTBEAT"} and len(self.pending) >= 32:
            raise BridgeError("PENDING_LIMIT")
        value = dict(
            protocol_version=PROTOCOL,
            session_id=self.session,
            message_id=message_id or str(uuid4()),
            seq=self.seq,
            type=kind,
            test_code=code,
            attempt=attempt,
            timestamp=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            payload=payload,
        )
        message = parse_core(json.dumps(value).encode())
        self.seq += 1
        self.wire.send(value)
        self.last_sent = self.clock()
        if kind not in {"ACK", "HEARTBEAT"}:
            self.pending[message.message_id] = [value, self.last_sent, 0]
        return message.message_id

    def poll(self, timeout=0.1):
        now = self.clock()
        if now - self.last_received >= 8:
            raise BridgeError("HEARTBEAT_TIMEOUT")
        if now - self.last_sent >= 2:
            self.send("HEARTBEAT", {"reply": False})
        for item in list(self.pending.values()):
            if now - item[1] >= 2:
                if item[2] >= 2:
                    raise BridgeError("ACK_TIMEOUT")
                self.wire.send(item[0])
                item[1], item[2] = now, item[2] + 1
        raw = self.wire.receive(timeout)
        if raw is None:
            return None
        message = parse_core(json.dumps(raw).encode())
        if message.session_id != self.session:
            raise BridgeError("SESSION_MISMATCH")
        digest = hashlib.sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()
        old = self.seen.get(message.message_id)
        if old is not None:
            if old != digest:
                raise BridgeError("MESSAGE_ID_REUSED")
            self.last_received = now
            if message.type not in {"ACK", "HEARTBEAT"}:
                self.send("ACK", {"ack_message_id": message.message_id})
            return None
        if message.seq <= self.remote_seq or self.received >= 8192:
            raise BridgeError("INVALID_SEQUENCE")
        self.remote_seq = message.seq
        self.received += 1
        self.seen[message.message_id] = digest
        if len(self.seen) > 512:
            self.seen.popitem(last=False)
        self.last_received = now
        if message.type == "ACK":
            self.pending.pop(message.payload["ack_message_id"], None)
            return None
        if message.type == "HEARTBEAT":
            if not message.payload["reply"]:
                self.send("HEARTBEAT", {"reply": True})
            return None
        self.send("ACK", {"ack_message_id": message.message_id})
        return message
