"""APK inspection and narrowly scoped package operations on the selected transport."""

import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

from desktop_bench.adb.process import ProcessRunner

from .wire import BridgeError

PACKAGE = "org.androidinspection.diagnostics"
ACTIVITY = PACKAGE + "/.MainActivity"
BOOTSTRAP = "files/bridge-bootstrap.json"


@dataclass(frozen=True)
class ApkPolicy:
    package: str
    activity: str
    certificate: str
    release: bool = False
    version: str = "0.2.0"
    protocol: str = "1.1.0"


@dataclass(frozen=True)
class Tools:
    java: Path
    signer: Path
    aapt: Path

    @classmethod
    def find(cls, sdk_path=None, jdk_path=None):
        portable = Path(sys.prefix) / "inspection-runtime"
        if sdk_path is None and jdk_path is None:
            candidate = cls(
                portable / "java/bin/java.exe", portable / "apksigner.jar", portable / "aapt2.exe"
            )
            if all(p.is_file() for p in (candidate.java, candidate.signer, candidate.aapt)):
                return candidate
        sdk = Path(
            sdk_path
            or os.environ.get("ANDROID_HOME")
            or os.environ.get("ANDROID_SDK_ROOT")
            or Path(os.environ.get("LOCALAPPDATA", "")) / "Android/Sdk"
        )
        jdk = Path(jdk_path or r"C:\Program Files\Android\Android Studio\jbr")
        java = jdk / "bin/java.exe"
        if not java.is_file():
            java = Path(shutil.which("java") or "missing-java")
        build = sdk / "build-tools/35.0.1"
        result = cls(java, build / "lib/apksigner.jar", build / "aapt2.exe")
        if not all(path.is_file() for path in (result.java, result.signer, result.aapt)):
            raise BridgeError("SDK_TOOLS_NOT_FOUND")
        return result


class Artifact:
    def __init__(
        self, path: Path, tools: Tools, runner=None, *, policy=None, bootstrap_signer=None
    ):
        self.policy = policy or ApkPolicy(
            PACKAGE,
            ACTIVITY,
            files(__package__).joinpath("signer.sha256").read_text("ascii").strip(),
        )
        self.bootstrap_signer = bootstrap_signer
        self.path = path.resolve()
        self.tools = tools
        self.runner = runner or ProcessRunner()
        if not self.path.is_file() or not 1 <= self.path.stat().st_size <= 20 * 1024**2:
            raise BridgeError("APK_NOT_FOUND_OR_TOO_LARGE")
        self.sha256 = hashlib.sha256(self.path.read_bytes()).hexdigest()
        result = self.runner.run(
            [str(tools.java), "-jar", str(tools.signer), "verify", "--print-certs", str(self.path)],
            timeout=30,
        )
        signatures = re.findall(
            r"^Signer #[0-9]+ certificate SHA-256 digest: ([0-9a-f]{64})\r?$",
            result.stdout,
            re.MULTILINE,
        )
        self.certificate = self.policy.certificate
        if result.returncode or signatures != [self.certificate]:
            raise BridgeError("APK_SIGNATURE_MISMATCH")
        result = self.runner.run([str(tools.aapt), "dump", "badging", str(self.path)], timeout=10)
        package = re.search(
            r"^package: name='([^']+)' versionCode='([0-9]+)' versionName='([^']*)'", result.stdout
        )
        minimum = re.search(
            r"^(?:minSdkVersion|sdkVersion):'([0-9]+)'", result.stdout, re.MULTILINE
        )
        if result.returncode or not package or package[1] != self.policy.package or not minimum:
            raise BridgeError("APK_PACKAGE_MISMATCH")
        self.version_code = int(package[2])
        self.version = package[3]
        self.min_sdk = int(minimum[1])
        self.debuggable = "application-debuggable" in result.stdout.splitlines()
        if self.policy.release and self.debuggable:
            raise BridgeError("RELEASE_MUST_NOT_BE_DEBUGGABLE")


class PackageOps:
    def __init__(self, client, target, artifact: Artifact):
        self.client, self.target, self.artifact = client, target, artifact

    @property
    def package(self):
        return getattr(getattr(self.artifact, "policy", None), "package", PACKAGE)

    def call(self, args: list[str], timeout=10, input_data=None):
        self.client.assert_same(self.target, 5)
        if self.client._protocol is None:
            self.client.version()
        self.client.runner.check_server(self.client.server_port, self.client._protocol, 5)
        argv = [
            str(self.client.executable),
            "-H",
            "127.0.0.1",
            "-P",
            str(self.client.server_port),
            "-t",
            str(self.target.transport_id),
            *args,
        ]
        kwargs = {"timeout": timeout}
        if input_data is not None:
            kwargs["input_data"] = input_data
        result = self.client.runner.run(argv, **kwargs)
        self.client.assert_same(self.target, 5)
        if (
            args == ["shell", "pm", "path", "--user", "0", self.package]
            and result.returncode == 1
            and not result.stdout.strip()
            and not result.stderr.strip()
        ):
            return ""  # PackageManager's documented absence is not an install failure.
        if result.returncode:
            if args and args[0] == "install":
                for code in ("INSTALL_FAILED_USER_RESTRICTED", "INSTALL_CANCELED_BY_USER"):
                    if code in result.stdout + result.stderr:
                        raise BridgeError(code)
            raise BridgeError("APK_ADB_OPERATION_FAILED")
        return result.stdout.strip()

    def installed(self) -> Artifact | None:
        result = self.call(["shell", "pm", "path", "--user", "0", self.package])
        if not result:
            return None
        lines = result.splitlines()
        if len(lines) != 1 or not re.fullmatch(
            r"package:/data/app/[A-Za-z0-9_./=+~-]+/base\.apk", result
        ):
            raise BridgeError("INSTALLED_PACKAGE_UNVERIFIED")
        remote = result.removeprefix("package:")
        size = self.call(["shell", "stat", "-c", "%s", remote])
        if not size.isdigit() or not 1 <= int(size) <= 20 * 1024**2:
            raise BridgeError("INSTALLED_PACKAGE_UNVERIFIED")
        with tempfile.TemporaryDirectory(prefix="inspection-own-apk-") as temp:
            local = Path(temp) / "base.apk"
            self.call(["pull", remote, str(local)], timeout=30)
            return Artifact(
                local, self.artifact.tools, self.artifact.runner, policy=self.artifact.policy
            )

    def inspect(self):
        raw = self.client.read(self.target, "api_level", 5).strip()
        if not raw.isdigit() or int(raw) < self.artifact.min_sdk:
            raise BridgeError("ANDROID_INCOMPATIBLE")
        if self.artifact.min_sdk != 26 or self.artifact.version != self.artifact.policy.version:
            raise BridgeError("APK_VERSION_INCOMPATIBLE")
        if not self.artifact.debuggable and not self.artifact.policy.release:
            raise BridgeError("DEBUG_BOOTSTRAP_REQUIRED")
        present = self.installed()
        if present is not None and present.version_code > self.artifact.version_code:
            raise BridgeError("APK_DOWNGRADE_REFUSED")
        return {
            "package": self.package,
            "version": self.artifact.version,
            "sha256": self.artifact.sha256,
            "certificate_sha256": self.artifact.certificate,
            "android_api": int(raw),
            "installed": present is not None,
            "installed_version": present.version if present else None,
        }

    def install(self):
        result = self.call(["install", "-r", str(self.artifact.path)], timeout=120)
        if result != "Success" and not result.endswith("\nSuccess"):
            raise BridgeError("INSTALL_FAILED")
        present = self.installed()
        if present is None or present.sha256 != self.artifact.sha256:
            raise BridgeError("INSTALL_VERIFICATION_FAILED")

    def start(self):
        result = self.call(
            ["shell", "am", "start", "-W", "-n", self.artifact.policy.activity], timeout=15
        )
        if "Error" in result or "Exception" in result:
            raise BridgeError("APP_START_FAILED")

    def bootstrap(self, value: dict):
        if getattr(getattr(self.artifact, "policy", None), "release", False):
            if self.artifact.bootstrap_signer is None:
                raise BridgeError("RELEASE_SIGNER_REQUIRED")
            self.artifact.bootstrap_signer.deliver(self, value)
            return
        # Fixed own-package script. Secret bytes go only through stdin, never argv.
        script = (
            "umask 077; mkdir -p files; cat > files/bridge-bootstrap.tmp && "
            "mv files/bridge-bootstrap.tmp files/bridge-bootstrap.json"
        )
        self.call(
            ["shell", "run-as", PACKAGE, "sh", "-c", "'" + script + "'"],
            input_data=json.dumps(value, separators=(",", ":")).encode(),
        )

    def mappings(self):
        result = self.call(["reverse", "--list"])
        mappings = {}
        for line in result.splitlines():
            parts = line.split()
            if len(parts) != 3 or not all(re.fullmatch(r"tcp:[0-9]{1,5}", p) for p in parts[1:]):
                raise BridgeError("REVERSE_LIST_UNVERIFIED")
            mappings[parts[1]] = parts[2]
        return mappings

    def reverse(self, phone_port: int, host_port: int):
        self.call(["reverse", "--no-rebind", f"tcp:{phone_port}", f"tcp:{host_port}"])
        if self.mappings().get(f"tcp:{phone_port}") != f"tcp:{host_port}":
            raise BridgeError("REVERSE_VERIFICATION_FAILED")

    def remove_reverse(self, phone_port: int, host_port: int):
        mappings = self.mappings()
        key = f"tcp:{phone_port}"
        if key in mappings:
            if mappings[key] != f"tcp:{host_port}":
                raise BridgeError("REVERSE_OWNERSHIP_CONFLICT")
            self.call(["reverse", "--remove", key])
            if key in self.mappings():
                raise BridgeError("REVERSE_CLEANUP_FAILED")

    def uninstall(self):
        if self.installed() is not None:
            self.call(["shell", "am", "force-stop", self.package])
            result = self.call(["uninstall", self.package], timeout=30)
            if result != "Success" or self.installed() is not None:
                raise BridgeError("UNINSTALL_FAILED")

    def clear_bootstrap(self):
        if self.installed() is not None:
            if getattr(self.artifact.policy, "release", False):
                self.call(["shell", "am", "force-stop", self.package])
                return  # Release secrets exist only in this process's memory.
            self.call(
                [
                    "shell",
                    "run-as",
                    PACKAGE,
                    "rm",
                    "-f",
                    "files/bridge-bootstrap.json",
                    "files/bridge-bootstrap.tmp",
                ]
            )
