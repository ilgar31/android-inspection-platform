"""Development release identity and signed, challenge-bound bootstrap (not wire v1.1)."""

import base64
import hashlib
import json
import os
import re
import struct
import time
from importlib.resources import files
from pathlib import Path
from typing import Annotated, Literal

from inspection_contracts.models import StrictModel, Uuid
from pydantic import Field, ValidationError

from desktop_bench.adb.process import ProcessRunner

from .apk import ApkPolicy
from .wire import BridgeError

RELEASE_PACKAGE = "org.androidinspection.diagnostics.release"
RELEASE_ACTIVITY = RELEASE_PACKAGE + "/org.androidinspection.release.ReleaseActivity"
AUTHORITY = RELEASE_PACKAGE + ".bootstrap"
PROBE_PACKAGE = "org.androidinspection.bootstrapprobe"

Hex32 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class BootstrapPayload(StrictModel):
    bootstrap_version: Annotated[int, Field(ge=1, le=1)]
    challenge: Hex32
    package: Literal["org.androidinspection.diagnostics.release"]
    protocol_version: Literal["1.1.0"]
    session_id: Uuid
    port: Annotated[int, Field(ge=1, le=65535)]
    token: Hex32
    device_binding: Hex32
    ttl_ms: Annotated[int, Field(ge=1, le=60000)]


class CoreBootstrapPayload(BootstrapPayload):
    protocol_version: Literal["1.2.0"]


def key_directory():
    return Path(os.environ["LOCALAPPDATA"]) / "AndroidInspectionR2/development-identity"


def protect_directory(path):
    if os.name != "nt":
        raise BridgeError("WINDOWS_PRIVATE_KEY_SETUP_REQUIRED")
    path.mkdir(parents=True, exist_ok=True)
    runner = ProcessRunner()
    literal = str(path).replace("'", "''")
    script = (
        "$ErrorActionPreference='Stop'; try {"
        "$sid=[System.Security.Principal.WindowsIdentity]::GetCurrent().User;"
        "$acl=New-Object System.Security.AccessControl.DirectorySecurity;"
        "$acl.SetAccessRuleProtection($true,$false); $acl.SetOwner($sid);"
        "$rule=New-Object System.Security.AccessControl.FileSystemAccessRule("
        "$sid,'FullControl','ContainerInherit,ObjectInherit','None','Allow');"
        "$acl.AddAccessRule($rule);"
        f"[System.IO.Directory]::CreateDirectory('{literal}') | Out-Null;"
        f"[System.IO.Directory]::SetAccessControl('{literal}', $acl)"
        "} catch { exit 1 }"
    )
    result = runner.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script])
    if result.returncode:
        raise BridgeError("PRIVATE_KEY_ACL_FAILED")


class DevelopmentIdentity:
    """Explicit local trust anchor. Never learn a pin from an untrusted APK."""

    def __init__(self, java: Path, runner=None, *, core=False):
        self.protocol = "1.2.0" if core else "1.1.0"
        self.java = java
        self.runner = runner or ProcessRunner()
        self.directory = key_directory()
        self.keystore = self.directory / "release.p12"
        self.password = self.directory / "password.txt"
        try:
            self.certificate = (self.directory / "certificate.sha256").read_text("ascii").strip()
        except OSError:
            raise BridgeError("DEVELOPMENT_IDENTITY_NOT_INITIALIZED") from None
        if not re.fullmatch(r"[0-9a-f]{64}", self.certificate):
            raise BridgeError("INVALID_DEVELOPMENT_IDENTITY")
        self.policy = ApkPolicy(
            RELEASE_PACKAGE,
            RELEASE_PACKAGE + "/org.androidinspection.release.CoreActivity"
            if core
            else RELEASE_ACTIVITY,
            self.certificate,
            release=True,
            version="0.3.0" if core else "0.2.0",
            protocol=self.protocol,
        )

    @classmethod
    def initialize(cls, java):
        directory = key_directory()
        protect_directory(directory)
        source = files(__package__).joinpath("BootstrapSigner.java")
        result = ProcessRunner().run(
            [str(java), str(source), "initialize", str(directory)], timeout=30
        )
        if result.returncode or not re.fullmatch(r"[0-9a-f]{64}", result.stdout.strip()):
            raise BridgeError("DEVELOPMENT_KEY_GENERATION_FAILED")
        identity = cls(java)
        if identity.invoke("fingerprint") != identity.certificate:
            raise BridgeError("DEVELOPMENT_IDENTITY_MISMATCH")
        return identity

    def invoke(self, expected, data=None):
        with files(__package__).joinpath("BootstrapSigner.java").open("rb") as stream:
            # Resource is an ordinary installed source file in our Windows wheel.
            source = Path(stream.name)
        result = self.runner.run(
            [str(self.java), str(source), str(self.keystore), str(self.password), expected],
            input_data=data,
            timeout=30,
        )
        if result.returncode or result.stderr:
            raise BridgeError("BOOTSTRAP_SIGNING_FAILED")
        return result.stdout.strip()

    def envelope(self, value, challenge, binding, *, ttl_ms=60000):
        if not re.fullmatch(r"[0-9a-f]{64}", challenge) or not 1 <= ttl_ms <= 60000:
            raise BridgeError("INVALID_BOOTSTRAP_CHALLENGE")
        try:
            model = (
                CoreBootstrapPayload
                if getattr(self, "protocol", "1.1.0") == "1.2.0"
                else BootstrapPayload
            )
            data = model.model_validate(
                dict(
                    value,
                    bootstrap_version=1,
                    challenge=challenge,
                    package=RELEASE_PACKAGE,
                    device_binding=binding,
                    ttl_ms=ttl_ms,
                )
            ).model_dump()
        except ValidationError:
            raise BridgeError("INVALID_BOOTSTRAP_PAYLOAD") from None
        payload = json.dumps(
            data,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("ascii")
        signature = self.invoke(self.certificate, payload)
        try:
            if len(base64.b64decode(signature, validate=True)) != 256:
                raise ValueError
        except ValueError:
            raise BridgeError("BOOTSTRAP_SIGNING_FAILED") from None
        return json.dumps(
            {"payload": base64.b64encode(payload).decode("ascii"), "signature": signature},
            separators=(",", ":"),
        ).encode("ascii")

    def deliver(self, ops, value):
        protocol = getattr(self, "protocol", "1.1.0")
        policy = getattr(getattr(ops, "artifact", None), "policy", None)
        if (
            value.get("protocol_version") != protocol
            or getattr(policy, "protocol", "1.1.0") != protocol
        ):
            raise BridgeError("BOOTSTRAP_PROTOCOL_MISMATCH")
        # Independently verified ownership before stopping only our release package.
        if ops.installed() is None:
            raise BridgeError("RELEASE_NOT_INSTALLED")
        ops.call(["shell", "am", "force-stop", RELEASE_PACKAGE])
        result = ops.call(
            [
                "shell",
                "content",
                "call",
                "--uri",
                f"content://{AUTHORITY}",
                "--method",
                "challenge",
                "--user",
                "0",
            ]
        )
        challenge = re.fullmatch(r"Result: Bundle\[\{challenge=([0-9a-f]{64})\}\]", result)
        if not challenge:
            raise BridgeError("BOOTSTRAP_CHALLENGE_REJECTED")
        binding = hashlib.sha256(
            f"{ops.target.serial}|{ops.target.transport_id}|{value['session_id']}".encode()
        ).hexdigest()
        envelope = self.envelope(value, challenge[1], binding)
        ops.call(
            [
                "shell",
                "content",
                "write",
                "--uri",
                f"content://{AUTHORITY}/bootstrap",
                "--user",
                "0",
            ],
            input_data=struct.pack(">I", len(envelope)) + envelope,
        )
        # content's exit status alone is not proof of an asynchronously accepted pipe.
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            result = ops.call(
                [
                    "shell",
                    "content",
                    "call",
                    "--uri",
                    f"content://{AUTHORITY}",
                    "--method",
                    "status",
                    "--user",
                    "0",
                ]
            )
            if result == "Result: Bundle[{state=PENDING}]":
                return
            if result != "Result: Bundle[{state=WRITING}]":
                break
            time.sleep(0.1)
        raise BridgeError("BOOTSTRAP_NOT_ACCEPTED")
