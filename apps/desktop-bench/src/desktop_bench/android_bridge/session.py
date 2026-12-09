"""One visible temporary APK session, with an explicit cleanup-only recovery receipt."""

import hashlib
import json
import os
import re
import secrets
import socket
import time
from pathlib import Path
from uuid import uuid4

from inspection_contracts.bridge import FIELDS, PROTOCOL, Reading

from .apk import PACKAGE, PackageOps
from .wire import BridgeError, FramedSocket, Peer, Ticket


def receipt_directory() -> Path:
    # Private cleanup metadata only, never a diagnostics database or sync queue.
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "AndroidInspectionR1/cleanup"


def save_receipt(path: Path, value: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(value, stream, separators=(",", ":"))
    os.replace(temporary, path)


def cleanup_receipt(client, artifact, path: Path, expected_serial=None) -> dict:
    try:
        if path.stat().st_size > 8192:
            raise ValueError
        data = json.loads(path.read_text("utf-8"))
        required = {
            "session_id",
            "serial",
            "model",
            "product",
            "model_code",
            "package",
            "certificate",
            "phone_port",
            "host_port",
            "package_owned",
            "reverse_owned",
        }
        if (
            set(data) != required
            or data["package"] != getattr(getattr(artifact, "policy", None), "package", PACKAGE)
            or data["certificate"] != artifact.certificate
        ):
            raise ValueError
        for key in ("phone_port", "host_port"):
            if type(data[key]) is not int or not 1 <= data[key] <= 65535:
                raise ValueError
        if (
            type(data["package_owned"]) is not bool
            or type(data["reverse_owned"]) is not bool
            or not isinstance(data["serial"], str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", data["serial"])
            or not re.fullmatch(r"[0-9a-f-]{36}", data["session_id"])
            or path.resolve().parent != receipt_directory().resolve()
            or path.name != data["session_id"] + ".json"
            or (expected_serial is not None and expected_serial != data["serial"])
        ):
            raise ValueError
        lock = path.parent / (hashlib.sha256(data["serial"].encode()).hexdigest() + ".lock")
        if not lock.is_file() or lock.read_text("ascii") != data["session_id"]:
            raise ValueError
        target = client.select(data["serial"])
        if (target.model, target.product, target.model_code) != (
            data["model"],
            data["product"],
            data["model_code"],
        ):
            raise BridgeError("DEVICE_CHANGED")
        ops = PackageOps(client, target, artifact)
        errors = []
        if data["reverse_owned"]:
            try:
                ops.remove_reverse(data["phone_port"], data["host_port"])
            except Exception:
                errors.append("REVERSE_CLEANUP_PENDING")
        if data["package_owned"]:
            try:
                ops.clear_bootstrap()
                ops.uninstall()
            except Exception:
                errors.append("APK_CLEANUP_PENDING")
        if errors:
            return {"status": "PENDING", "errors": errors}
        path.unlink()
        lock = path.parent / (hashlib.sha256(data["serial"].encode()).hexdigest() + ".lock")
        if lock.is_file() and lock.read_text("ascii") == data["session_id"]:
            lock.unlink()
        return {"status": "COMPLETE", "errors": []}
    except Exception:
        return {"status": "PENDING", "errors": ["DEVICE_OR_RECEIPT_UNVERIFIED"]}


def run_session(
    client, artifact, serial=None, *, consent_seconds=60, progress=lambda text: None
) -> dict:
    target = client.select(serial)
    ops = PackageOps(client, target, artifact)
    inspection = ops.inspect()
    directory = receipt_directory()
    directory.mkdir(parents=True, exist_ok=True)
    session = str(uuid4())
    lock = directory / (hashlib.sha256(target.serial.encode()).hexdigest() + ".lock")
    try:
        with lock.open("x", encoding="ascii") as stream:
            stream.write(session)
    except FileExistsError:
        raise BridgeError("CLEANUP_REQUIRED_FOR_DEVICE") from None
    listener = None
    receipt = None
    try:
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(("127.0.0.1", 0))
        listener.listen(3)
        listener.settimeout(1)
        host_port = listener.getsockname()[1]
        phone_port = secrets.randbelow(20000) + 30000
        receipt = directory / (session + ".json")
        metadata = {
            "session_id": session,
            "serial": target.serial,
            "model": target.model,
            "product": target.product,
            "model_code": target.model_code,
            "package": getattr(getattr(artifact, "policy", None), "package", PACKAGE),
            "certificate": artifact.certificate,
            "phone_port": phone_port,
            "host_port": host_port,
            "package_owned": inspection["installed"],
            "reverse_owned": False,
        }
        save_receipt(receipt, metadata)
    except BaseException:
        if listener is not None:
            listener.close()
        if receipt is not None:
            receipt.unlink(missing_ok=True)
            receipt.with_suffix(".tmp").unlink(missing_ok=True)
        lock.unlink(missing_ok=True)
        raise
    report = {
        "schema_version": "1.0.0",
        "protocol_version": PROTOCOL,
        "session_id": session,
        "package": getattr(getattr(artifact, "policy", None), "package", PACKAGE),
        "apk_sha256": artifact.sha256,
        "status": "ERROR",
        "error_code": None,
        "results": [],
        "cleanup": {"status": "PENDING"},
    }
    connection = None
    ticket = None
    peer = None
    try:
        for _ in range(10):
            if f"tcp:{phone_port}" not in ops.mappings():
                break
            phone_port = secrets.randbelow(20000) + 30000
        else:
            raise BridgeError("NO_REVERSE_PORT")
        metadata["phone_port"] = phone_port
        save_receipt(receipt, metadata)
        progress("Проверки пройдены. Установка собственного диагностического APK…")
        # Ownership is independently verified before install; after an ambiguous install
        # timeout cleanup still verifies the actual installed signature before removal.
        metadata["package_owned"] = True
        save_receipt(receipt, metadata)
        ops.install()
        metadata["reverse_owned"] = True
        save_receipt(receipt, metadata)
        ops.reverse(phone_port, host_port)
        token = secrets.token_bytes(32)
        ticket = Ticket(session, token)
        ops.bootstrap(
            {
                "protocol_version": PROTOCOL,
                "session_id": session,
                "port": phone_port,
                "token": token.hex(),
            }
        )
        token = b""
        progress("Запускаю APK. На телефоне нажмите «Разрешить диагностику».")
        ops.start()
        authenticated = False
        for _ in range(3):
            while time.monotonic() < ticket.deadline:
                client.assert_same(target, 5)
                try:
                    connection, _ = listener.accept()
                    break
                except TimeoutError:
                    continue
            else:
                raise BridgeError("CONNECT_TIMEOUT")
            wire = FramedSocket(connection)
            try:
                ticket.authenticate(wire)
                authenticated = True
                break
            except (BridgeError, ValueError):
                connection.close()
                connection = None
        if not authenticated:
            raise BridgeError("AUTH_REJECTED")
        listener.close()  # only this authenticated connection can deliver results
        peer = Peer(wire, session, lambda: client.assert_same(target, 5))
        hello = peer.wait({"HELLO"}, 10)
        if hello.payload["android_api"] != inspection["android_api"]:
            raise BridgeError("ANDROID_API_MISMATCH")
        if "battery.basic" not in hello.payload["capabilities"]:
            raise BridgeError("BATTERY_NOT_SUPPORTED")
        peer.send("SESSION_START", {})
        peer.wait({"SESSION_READY"}, consent_seconds)
        progress("Согласие получено; запрашиваю батарею через Android API.")
        command = peer.send("TEST_START", {"command": "battery.basic"}, "battery.basic", 1)
        collected = {}
        sample = None
        deadline = time.monotonic() + 10
        while len(collected) < len(FIELDS):
            message = peer.wait({"TEST_RESULT"}, max(0.001, deadline - time.monotonic()))
            payload = Reading.model_validate(message.payload)
            if payload.command_message_id != command or message.test_code in collected:
                raise BridgeError("RESULT_ATTRIBUTION_FAILED")
            if sample is not None and payload.sample_id != sample:
                raise BridgeError("SAMPLE_MISMATCH")
            sample = payload.sample_id
            collected[message.test_code] = message.model_dump()
            report["results"] = list(collected.values())
        complete_id = peer.send("SESSION_COMPLETE", {"reason": "completed"})
        while True:
            ack = peer.wait({"ACK"}, 5)
            if ack.payload["ack_message_id"] == complete_id:
                break
        report["status"] = (
            "COMPLETE"
            if all(value["payload"]["status"] == "MEASURED" for value in collected.values())
            else "PARTIAL"
        )
    except KeyboardInterrupt:
        report["status"], report["error_code"] = "CANCELLED", "CANCELLED"
    except Exception as error:
        # Only safe enumerated error identifiers are exposed, never raw command output.
        code = getattr(error, "code", None) or (
            str(error) if isinstance(error, BridgeError) else "BRIDGE_FAILED"
        )
        report["error_code"] = (
            code if code.replace("_", "").isalnum() and len(code) < 80 else "BRIDGE_FAILED"
        )
        if code in {
            "DEVICE_NOT_FOUND",
            "DEVICE_CHANGED",
            "DEVICE_OFFLINE",
            "DEVICE_UNAUTHORIZED",
            "CONNECTION_LOST",
            "HEARTBEAT_TIMEOUT",
        }:
            report["status"] = "INTERRUPTED"
    finally:
        if peer is not None and report["status"] in {"ERROR", "CANCELLED", "INTERRUPTED"}:
            try:
                peer.send(
                    "SESSION_COMPLETE",
                    {"reason": "cancelled" if report["status"] == "CANCELLED" else "error"},
                )
            except Exception:
                pass
        if ticket:
            ticket.token = b""
            ticket.used = True
        if connection:
            connection.close()
        listener.close()
        report["cleanup"] = cleanup_receipt(client, artifact, receipt)
        if report["cleanup"]["status"] != "COMPLETE":
            progress(
                "Очистка не завершена. После подключения выполните apk cleanup --receipt "
                + str(receipt)
            )
        else:
            progress("Сессия закрыта, собственный APK удалён, USB-канал очищен.")
    return report
