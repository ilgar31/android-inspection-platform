"""Own all blocking USB resources behind a thread-safe controller API."""

import hashlib
import json
import secrets
import socket
import threading
import time
from pathlib import Path
from uuid import uuid4

from inspection_contracts import ContractError
from inspection_contracts.core_bridge import PROTOCOL, CoreReport, Limits

from desktop_bench.adb.client import AdbClient, find_adb
from desktop_bench.adb.process import ProcessRunner
from desktop_bench.diagnostics.controller import CoreError, SessionController
from desktop_bench.diagnostics.models import DeviceContext

from .apk import Artifact, PackageOps, Tools
from .core_wire import CorePeer
from .release import DevelopmentIdentity
from .session import cleanup_receipt, receipt_directory, save_receipt
from .wire import BridgeError, FramedSocket, Ticket


class CancellableRunner(ProcessRunner):
    def __init__(self, event):
        self.event = event
        self.enabled = True
        self.deadline = None

    def run(self, argv, **kwargs):
        if self.deadline is not None:
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise CoreError("CLEANUP_TIMEOUT")
            kwargs["timeout"] = min(kwargs.get("timeout", 5), remaining)
        if self.enabled:
            kwargs["cancel_event"] = self.event
        return super().run(argv, **kwargs)


class DiagnosticSession:
    """UI constructs/starts this handle, subscribes to controller, calls commands, joins.

    No socket/ADB ownership escapes this object. start is nonblocking; wait is for
    CLI/tests, not the GUI thread. Raw device context is never part of snapshots.
    """

    def __init__(
        self,
        apk: Path,
        *,
        serial=None,
        tests=("battery.basic", "memory.basic"),
        limits: Limits | None = None,
        adb_path=None,
        tools=None,
        owner_consent=False,
        progress=lambda value: None,
        exercise_transport=False,
        expected_transport_id=None,
    ):
        if not owner_consent:
            raise CoreError("OWNER_INSTALL_AND_REMOVAL_CONSENT_REQUIRED")
        self.apk, self.serial, self.adb_path = apk, serial, adb_path
        self.tools = tools
        self.expected_transport_id = expected_transport_id
        self.progress = progress
        self._exercise_transport = exercise_transport
        self.controller = SessionController(str(uuid4()), None, tests, limits)
        self._stop = threading.Event()
        self._guard_stop = threading.Event()
        self._done = threading.Event()
        self._connected = False
        self._thread = None
        self._report = None
        self.controller.cancel_hook = self._cancel_preflight

    def _cancel_preflight(self):
        if not self._connected:
            self._stop.set()

    def start(self):
        if self._thread is not None:
            raise CoreError("SESSION_ALREADY_STARTED")
        self._thread = threading.Thread(target=self._run, name="inspection-core-owner")
        self._thread.start()
        return self.controller

    def wait(self, timeout=None):
        if not self._done.wait(timeout):
            return None
        self._thread.join(timeout=2)
        return json.loads(json.dumps(self._report))

    def stop(self):
        self.controller.cancel_session()

    def _run(self):
        c = self.controller
        runner = CancellableRunner(self._stop)
        listener = connection = ticket = receipt = lock = None
        guard = None
        artifact = client = peer = None
        installation_unconfirmed = False
        guard_error = []
        guard_validated = [time.monotonic()]
        cleanup = {"status": "COMPLETE", "errors": []}

        def check():
            if self._stop.is_set():
                raise CoreError("OPERATION_CANCELLED")
            if time.monotonic() >= c.deadline:
                raise CoreError("SESSION_TIMEOUT")
            if guard_error:
                raise CoreError(guard_error[0])

        try:
            tools = self.tools or Tools.find()
            identity = DevelopmentIdentity(tools.java, runner, core=True)
            artifact = Artifact(
                self.apk, tools, runner, policy=identity.policy, bootstrap_signer=identity
            )
            client = AdbClient(find_adb(self.adb_path), runner=runner)
            target = client.select(self.serial)
            if (
                self.expected_transport_id is not None
                and target.transport_id != self.expected_transport_id
            ):
                raise CoreError("DEVICE_CHANGED")
            ops = PackageOps(client, target, artifact)
            inspected = ops.inspect()
            check()
            c.bind_device(
                DeviceContext(target.serial, target.transport_id, inspected["android_api"])
            )
            directory = receipt_directory()
            directory.mkdir(parents=True, exist_ok=True)
            lock = directory / (hashlib.sha256(target.serial.encode()).hexdigest() + ".lock")
            with lock.open("x", encoding="ascii") as stream:
                stream.write(c.session_id)
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            listener.bind(("127.0.0.1", 0))
            listener.listen(3)
            listener.settimeout(0.2)
            host = listener.getsockname()[1]
            phone = secrets.randbelow(20000) + 30000
            existing = ops.mappings()
            for _ in range(10):
                if f"tcp:{phone}" not in existing:
                    break
                phone = secrets.randbelow(20000) + 30000
            else:
                raise BridgeError("NO_REVERSE_PORT")
            receipt = directory / (c.session_id + ".json")
            metadata = dict(
                session_id=c.session_id,
                serial=target.serial,
                model=target.model,
                product=target.product,
                model_code=target.model_code,
                package=artifact.policy.package,
                certificate=artifact.certificate,
                phone_port=phone,
                host_port=host,
                package_owned=True,
                reverse_owned=False,
            )
            save_receipt(receipt, metadata)
            c.resource_phase("INSTALLING")
            self.progress(
                "Установка проверенного core APK. Подтвердите системный запрос на телефоне."
            )
            installation_unconfirmed = True
            ops.install()
            installation_unconfirmed = False
            check()
            metadata["reverse_owned"] = True
            save_receipt(receipt, metadata)
            ops.reverse(phone, host)
            token = secrets.token_bytes(32)
            ticket = Ticket(c.session_id, token, protocol=PROTOCOL)
            ops.bootstrap(
                dict(
                    protocol_version=PROTOCOL,
                    session_id=c.session_id,
                    port=phone,
                    token=token.hex(),
                )
            )
            token = b""
            check()
            c.resource_phase("AUTHENTICATING")
            ops.start()
            # start() has just verified the selected transport. The guard age
            # begins here, not before the operator's installation prompt.
            guard_validated[0] = time.monotonic()

            # Separate selected-device guard never blocks the heartbeat pump.
            def guard_loop():
                while not self._guard_stop.is_set():
                    try:
                        client.assert_same(target, 5)
                        guard_validated[0] = time.monotonic()
                    except Exception as error:
                        guard_error.append(getattr(error, "code", "DEVICE_CHANGED"))
                        if connection is not None:
                            connection.close()
                        return
                    self._guard_stop.wait(1)

            guard = threading.Thread(target=guard_loop, name="inspection-core-device-guard")
            guard.start()
            for _ in range(3):
                while time.monotonic() < min(ticket.deadline, c.deadline):
                    check()
                    try:
                        connection, _ = listener.accept()
                        break
                    except TimeoutError:
                        continue
                else:
                    raise BridgeError("CONNECT_TIMEOUT")
                try:
                    ticket.authenticate(FramedSocket(connection))
                    break
                except (BridgeError, ValueError):
                    connection.close()
                    connection = None
            if not ticket.used or connection is None:
                raise BridgeError("AUTH_REJECTED")
            listener.close()
            self._connected = True
            peer = CorePeer(connection, c.session_id)
            self.progress("CORE_AUTHENTICATED: ожидается согласие внутри core APK.")
            last_probe = time.monotonic()
            while c.snapshot.state != "CLEANUP":
                check()
                c.tick()
                for command in c.take_commands():
                    peer.send(*command)
                if self._exercise_transport and time.monotonic() - last_probe >= 0.25:
                    peer.send("HEARTBEAT", {"reply": False})
                    last_probe = time.monotonic()
                message = peer.poll()
                if message is not None:
                    # Preserve frames while a slow identity guard catches up; never
                    # commit a result after the guard has actually reported failure.
                    check()
                    if time.monotonic() - guard_validated[0] > 6:
                        raise CoreError("DEVICE_VALIDATION_TIMEOUT")
                    c.accept(message)
        except (Exception, KeyboardInterrupt) as error:
            code = (
                "OPERATION_CANCELLED"
                if isinstance(error, KeyboardInterrupt)
                else (
                    getattr(error, "code", None)
                    or (
                        str(error)
                        if isinstance(error, (CoreError, BridgeError, ContractError))
                        else "CORE_FAILED"
                    )
                )
            )
            if guard_error:
                code = guard_error[0]
            if not code.replace("_", "").isalnum() or len(code) > 64:
                code = "CORE_FAILED"
            c.interrupt(code)
        finally:
            self._connected = False
            self._guard_stop.set()
            if connection is not None:
                connection.close()
            if listener is not None:
                listener.close()
            if ticket is not None:
                ticket.token, ticket.used = b"", True
            if guard is not None:
                guard.join(timeout=7)
            runner.enabled = False  # Cleanup must still work after an operator Stop.
            runner.deadline = time.monotonic() + 25
            if receipt is not None and receipt.exists() and artifact is not None:
                # Killing the ADB client does not prove PackageInstaller cancelled.
                # Keep ownership metadata if a timed-out/cancelled install might
                # still await the owner's decision on the phone.
                pending_install = False
                if installation_unconfirmed:
                    try:
                        pending_install = ops.installed() is None
                    except Exception:
                        pending_install = True
                cleanup = (
                    {"status": "PENDING", "errors": ["INSTALLATION_OUTCOME_UNCONFIRMED"]}
                    if pending_install
                    else cleanup_receipt(client, artifact, receipt)
                )
                if cleanup["status"] != "COMPLETE":
                    self.progress("Cleanup PENDING; diagnose cleanup --receipt " + str(receipt))
            elif lock is not None and lock.exists() and lock.read_text("ascii") == c.session_id:
                lock.unlink()
            c.close()
            self._report = CoreReport(
                session_id=c.session_id,
                android_api=c.device.android_api if c.device else None,
                apk_sha256=artifact.sha256 if artifact else None,
                status=c.snapshot.outcome,
                error_code=c.snapshot.error_code,
                attempts=c.records(),
                events=json.loads(c.snapshot.events_json),
                cleanup=cleanup,
                transport={
                    "sent": peer.seq,
                    "received": peer.received,
                    "dedup_entries": len(peer.seen),
                }
                if peer
                else {},
            ).model_dump()
            self._done.set()
