"""ADB discovery, device enumeration and transport-bound allowlisted reads."""

import os
import re
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from .process import AdbError, ProcessRunner

PROPERTIES = {
    "manufacturer": "ro.product.manufacturer",
    "brand": "ro.product.brand",
    "model": "ro.product.model",
    "model_code": "ro.product.device",
    "android_version": "ro.build.version.release",
    "api_level": "ro.build.version.sdk",
    "firmware_version": "ro.build.display.id",
    "security_patch": "ro.build.version.security_patch",
    "processor": "ro.soc.model",
    "cpu_platform": "ro.board.platform",
    "architectures": "ro.product.cpu.abilist",
}
READ_COMMANDS = {name: ("shell", "getprop", prop) for name, prop in PROPERTIES.items()} | {
    "ram": ("shell", "cat", "/proc/meminfo"),
    "storage": ("shell", "df", "-k", "/data"),
    "screen": ("shell", "wm", "size"),
    "battery": ("shell", "dumpsys", "battery"),
}


def find_adb(explicit: str | None = None) -> Path:
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_file() or path.suffix.lower() not in {".exe", ""}:
            raise AdbError("ADB_NOT_FOUND")
        return path.resolve()
    candidates = []
    for key in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        if root := os.environ.get(key):
            candidates.append(Path(root) / "platform-tools/adb.exe")
    if root := os.environ.get("LOCALAPPDATA"):
        candidates.append(Path(root) / "Android/Sdk/platform-tools/adb.exe")
    if command := shutil.which("adb"):
        candidates.append(Path(command))
    for path in candidates:
        if path.is_file() and path.suffix.lower() in {".exe", ""}:
            return path.resolve()
    raise AdbError("ADB_NOT_FOUND")


@dataclass(frozen=True)
class Device:
    serial: str
    state: str
    model: str | None
    product: str | None
    model_code: str | None
    transport_id: int | None

    @property
    def usb_candidate(self) -> bool:
        # Windows ADB may report get-devpath=unknown, so do not claim USB proof.
        return bool(
            re.fullmatch(r"[A-Za-z0-9_-]{1,128}", self.serial)
        ) and not self.serial.startswith("emulator-")


def parse_devices(text: str) -> list[Device]:
    devices = []
    lines = text.splitlines()
    if not lines or lines[0].strip() != "List of devices attached":
        raise AdbError("ADB_INVALID_OUTPUT")
    seen = set()
    transports = set()
    for line in lines[1:]:
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) < 2 or parts[0] in seen or len(parts[0]) > 256:
            raise AdbError("ADB_INVALID_OUTPUT")
        seen.add(parts[0])
        state = "no_permissions" if parts[1:3] == ["no", "permissions"] else parts[1]
        attrs = {}
        for item in parts[2:]:
            if ":" in item:
                key, value = item.split(":", 1)
                if key in {"model", "product", "device", "transport_id"}:
                    if key in attrs:
                        raise AdbError("ADB_INVALID_OUTPUT")
                    attrs[key] = value
        transport = attrs.get("transport_id")
        if transport is not None:
            if not re.fullmatch(r"[1-9][0-9]{0,9}", transport) or int(transport) in transports:
                raise AdbError("ADB_INVALID_OUTPUT")
            transport = int(transport)
            transports.add(transport)
        devices.append(
            Device(
                parts[0],
                state,
                attrs.get("model"),
                attrs.get("product"),
                attrs.get("device"),
                transport,
            )
        )
    return devices


class AdbClient:
    def __init__(
        self, executable: Path, *, server_port: int = 5037, timeout: float = 5, runner=None
    ):
        if not 1 <= server_port <= 65535 or not 0 < timeout <= 30:
            raise ValueError("invalid ADB limits")
        self.executable = executable
        self.server_port = server_port
        self.timeout = timeout
        self.runner = runner or ProcessRunner()
        self._protocol = None

    def _run(self, args: tuple[str, ...], timeout: float | None = None) -> str:
        duration = min(timeout, self.timeout) if timeout is not None else self.timeout
        if args != ("version",):
            if self._protocol is None:
                self.version()
            start = time.monotonic()
            self.runner.check_server(self.server_port, self._protocol, duration)
            duration -= time.monotonic() - start
            if duration <= 0:
                raise AdbError("ADB_TIMEOUT")
        result = self.runner.run(
            [str(self.executable), "-H", "127.0.0.1", "-P", str(self.server_port), *args],
            timeout=duration,
        )
        if result.returncode:
            detail = (result.stdout + result.stderr).lower()
            for marker, code in [
                ("unauthorized", "DEVICE_UNAUTHORIZED"),
                ("offline", "DEVICE_OFFLINE"),
                ("not found", "DEVICE_NOT_FOUND"),
                ("permission denied", "ADB_PERMISSION_DENIED"),
            ]:
                if marker in detail:
                    raise AdbError(code)
            raise AdbError("ADB_COMMAND_FAILED")
        if (
            result.stdout.lstrip()
            .lower()
            .startswith(("error:", "permission denial", "permission denied"))
        ):
            raise AdbError(
                "ADB_PERMISSION_DENIED"
                if "permission" in result.stdout.lower()
                else "ADB_COMMAND_FAILED"
            )
        return result.stdout

    def version(self) -> str:
        text = self._run(("version",))
        protocol = re.search(
            r"^Android Debug Bridge version 1\.0\.([0-9]+)\r?$", text, re.MULTILINE
        )
        if protocol is None:
            raise AdbError("ADB_INVALID_VERSION")
        match = re.search(
            r"^Version ([0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3})(?:-|\s|$)", text, re.MULTILINE
        )
        if not match:
            raise AdbError("ADB_INVALID_VERSION")
        self._protocol = int(protocol[1])
        return match[1]

    def devices(self, timeout: float | None = None) -> list[Device]:
        return parse_devices(self._run(("devices", "-l"), timeout))

    def select(self, serial: str | None) -> Device:
        devices = self.devices()
        if serial is None:
            if not devices:
                raise AdbError("NO_DEVICES")
            if len(devices) != 1:
                raise AdbError("MULTIPLE_DEVICES")
            selected = devices[0]
        else:
            selected = next((device for device in devices if device.serial == serial), None)
            if selected is None:
                raise AdbError("DEVICE_NOT_FOUND")
        self.require_ready(selected)
        if not selected.usb_candidate:
            raise AdbError("USB_DEVICE_REQUIRED")
        if selected.transport_id is None:
            raise AdbError("TRANSPORT_ID_UNAVAILABLE")
        return selected

    @staticmethod
    def require_ready(device: Device):
        if device.state != "device":
            raise AdbError(
                {
                    "unauthorized": "DEVICE_UNAUTHORIZED",
                    "offline": "DEVICE_OFFLINE",
                    "no_permissions": "ADB_PERMISSION_DENIED",
                }.get(device.state, "DEVICE_UNSUPPORTED_STATE")
            )

    def assert_same(self, target: Device, timeout: float):
        current = next(
            (device for device in self.devices(timeout) if device.serial == target.serial), None
        )
        if current is None:
            raise AdbError("DEVICE_NOT_FOUND")
        self.require_ready(current)
        if (current.transport_id, current.model, current.product, current.model_code) != (
            target.transport_id,
            target.model,
            target.product,
            target.model_code,
        ):
            raise AdbError("DEVICE_CHANGED")

    def read(self, target: Device, name: str, timeout: float) -> str:
        if name not in READ_COMMANDS or target.transport_id is None:
            raise AdbError("COMMAND_NOT_ALLOWED")
        return self._run(("-t", str(target.transport_id), *READ_COMMANDS[name]), timeout)
