"""Explicit, owner-authorized physical bootstrap experiment. No measurements or mock mode.

Run only on a test phone; installs/removes two independently signature-verified own APKs.
Only normalized booleans are emitted. Secrets and process observations stay in memory.
"""

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import struct
import sys
import time
from importlib.resources import files
from pathlib import Path
from uuid import uuid4

from desktop_bench.adb.client import AdbClient, find_adb
from desktop_bench.adb.process import ProcessRunner
from desktop_bench.android_bridge.apk import ApkPolicy, Artifact, PackageOps, Tools
from desktop_bench.android_bridge.release import (
    AUTHORITY,
    PROBE_PACKAGE,
    DevelopmentIdentity,
)
from desktop_bench.android_bridge.session import receipt_directory, save_receipt
from desktop_bench.android_bridge.wire import BridgeError


def experiment_directory():
    return Path(os.environ["LOCALAPPDATA"]) / "AndroidInspectionR2/experiments"


def cleanup_experiment(client, artifacts, path, expected_serial=None):
    try:
        if path.resolve().parent != experiment_directory().resolve() or path.stat().st_size > 8192:
            raise ValueError
        data = json.loads(path.read_text("utf-8"))
        if set(data) != {"session", "serial", "model", "product", "model_code", "certificates"}:
            raise ValueError
        if (
            path.name != data["session"] + ".json"
            or not re.fullmatch(r"[0-9a-f-]{36}", data["session"])
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", data["serial"])
            or (expected_serial is not None and expected_serial != data["serial"])
            or data["certificates"] != {a.policy.package: a.certificate for a in artifacts}
        ):
            raise ValueError
        lock = receipt_directory() / (hashlib.sha256(data["serial"].encode()).hexdigest() + ".lock")
        if lock.read_text("ascii") != data["session"]:
            raise ValueError
        target = client.select(data["serial"])
        if [target.model, target.product, target.model_code] != [
            data["model"],
            data["product"],
            data["model_code"],
        ]:
            raise ValueError
        for artifact in reversed(artifacts):
            PackageOps(client, target, artifact).uninstall()
        path.unlink()
        lock.unlink()
        return True
    except Exception:
        return False


class AuditRunner(ProcessRunner):
    def __init__(self):
        self.observations = []

    def run(self, argv, **kwargs):
        result = super().run(argv, **kwargs)
        self.observations.append(json.dumps(argv) + result.stdout + result.stderr)
        return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial")
    parser.add_argument("--apk", type=Path)
    parser.add_argument("--core", action="store_true", help="Explicit core 0.3.0 / USB 1.2 profile")
    parser.add_argument("--owner-consent", action="store_true", required=True)
    parser.add_argument("--cleanup-receipt", type=Path)
    args = parser.parse_args(argv)
    runner = AuditRunner()
    client = AdbClient(find_adb(), runner=runner)
    target = None if args.cleanup_receipt else client.select(args.serial)
    tools = Tools.find()
    identity = DevelopmentIdentity(tools.java, runner=runner, core=args.core)
    root = Path(__file__).resolve().parents[1] / "apps/android-diagnostics"
    release = Artifact(
        args.apk
        or root
        / (
            "release-experiment/build/outputs/apk/core/release/release-experiment-core-release.apk"
            if args.core
            else "release-experiment/build/outputs/apk/release/release-experiment-release.apk"
        ),
        tools,
        runner,
        policy=identity.policy,
        bootstrap_signer=identity,
    )
    pin = files("desktop_bench.android_bridge").joinpath("signer.sha256").read_text().strip()
    probe = Artifact(
        root / "bootstrap-probe/build/outputs/apk/release/bootstrap-probe-release.apk",
        tools,
        runner,
        policy=ApkPolicy(
            PROBE_PACKAGE, PROBE_PACKAGE + "/org.androidinspection.probe.ProbeActivity", pin, True
        ),
    )
    if args.cleanup_receipt:
        cleaned = cleanup_experiment(client, [release, probe], args.cleanup_receipt, args.serial)
        print(json.dumps({"cleanup": "COMPLETE" if cleaned else "PENDING"}))
        return 0 if cleaned else 3
    ops, probe_ops = PackageOps(client, target, release), PackageOps(client, target, probe)
    # Preflight both identities before any install; refuse pending sessions.
    lock = receipt_directory() / (hashlib.sha256(target.serial.encode()).hexdigest() + ".lock")
    if lock.exists():
        raise BridgeError("CLEANUP_REQUIRED_FOR_DEVICE")
    ops.inspect()
    probe_ops.inspect()
    session = str(uuid4())
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("x", encoding="ascii") as stream:
        stream.write(session)
    receipt = experiment_directory() / (session + ".json")
    try:
        save_receipt(
            receipt,
            {
                "session": session,
                "serial": target.serial,
                "model": target.model,
                "product": target.product,
                "model_code": target.model_code,
                "certificates": {a.policy.package: a.certificate for a in [release, probe]},
            },
        )
    except BaseException:
        lock.unlink(missing_ok=True)
        raise
    checks = {}
    secret_values = []

    def call(method):
        return ops.call(
            [
                "shell",
                "content",
                "call",
                "--uri",
                f"content://{AUTHORITY}",
                "--method",
                method,
                "--user",
                "0",
            ]
        )

    def reset():
        ops.call(["shell", "am", "force-stop", release.policy.package])
        text = call("challenge")
        match = re.fullmatch(r"Result: Bundle\[\{challenge=([0-9a-f]{64})\}\]", text)
        if not match:
            raise BridgeError("CHALLENGE_FAILED")
        return match[1]

    def state():
        for _ in range(20):
            text = call("status")
            match = re.fullmatch(r"Result: Bundle\[\{state=([A-Z]+)\}\]", text)
            if not match:
                raise BridgeError("STATUS_FAILED")
            if match[1] != "WRITING":
                return match[1]
            time.sleep(0.1)
        raise BridgeError("PIPE_TIMEOUT")

    def envelope(challenge, ttl=60000):
        value = {
            "protocol_version": identity.protocol,
            "session_id": str(uuid4()),
            "port": 35001,
            "token": secrets.token_hex(32),
        }
        secret_values.append(value["token"])
        raw = identity.envelope(value, challenge, "22" * 32, ttl_ms=ttl)
        secret_values.append(json.loads(raw)["payload"])
        return raw

    def write(raw):
        # ADB content may return exit 0 on provider errors: assert independent state.
        try:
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
                input_data=struct.pack(">I", len(raw)) + raw,
            )
        except BridgeError:
            pass
        return state()

    try:
        print(
            "Experiment: install verified release (confirm system prompt if shown).",
            file=sys.stderr,
            flush=True,
        )
        ops.install()
        print(
            "Experiment: install verified probe (confirm second system prompt if shown).",
            file=sys.stderr,
            flush=True,
        )
        probe_ops.install()
        probe_ops.start()
        result = probe_ops.call(
            [
                "shell",
                "content",
                "call",
                "--uri",
                "content://org.androidinspection.bootstrapprobe.result",
                "--method",
                "result",
                "--user",
                "0",
            ]
        )
        checks["ordinary_uid_challenge_status_read_write_denied"] = (
            result == "Result: Bundle[{state=ORDINARY_UID_ALL_DENIED}]"
        )
        checks["release_debuggable_false"] = not release.debuggable
        # This is intentionally a negative test, never a dependency of the release path.
        denied = False
        try:
            text = ops.call(["shell", "run-as", release.policy.package, "id"])
            denied = "not debuggable" in text
        except BridgeError:
            denied = True
        checks["run_as_unavailable"] = denied

        nonce = reset()
        valid = envelope(nonce)
        forged = json.loads(valid)
        forged["signature"] = base64.b64encode(b"\0" * 256).decode()
        checks["shell_uid_with_forged_signature_denied"] = (
            write(json.dumps(forged).encode()) == "REJECTED"
        )

        nonce = reset()
        valid = envelope(nonce)
        modified = json.loads(valid)
        value = json.loads(base64.b64decode(modified["payload"]))
        value["session_id"] = str(uuid4())
        modified["payload"] = base64.b64encode(json.dumps(value).encode()).decode()
        checks["session_substitution_denied"] = write(json.dumps(modified).encode()) == "REJECTED"

        nonce = reset()
        expired = envelope(nonce, 100)
        time.sleep(0.15)
        checks["expired_bootstrap_denied"] = (
            write(expired) == "REJECTED"
        )  # signing/ADB exceeds 100ms

        nonce = reset()
        pending = envelope(nonce, 12000)
        checks["valid_signed_pending"] = write(pending) == "PENDING"
        checks["pending_replay_denied_without_replacement"] = write(pending) == "PENDING"
        time.sleep(12.1)
        checks["pending_ttl_expires"] = state() == "EXPIRED"

        old = envelope(reset())
        reset()
        checks["old_process_challenge_replay_denied"] = write(old) == "REJECTED"

        nonce = reset()
        checks["unsigned_format_denied"] = write(b"{}") == "REJECTED"
        nonce = reset()
        # Open read must fail; exit status/message is inspected only in memory.
        try:
            text = ops.call(
                [
                    "shell",
                    "content",
                    "read",
                    "--uri",
                    f"content://{AUTHORITY}/bootstrap",
                    "--user",
                    "0",
                ]
            )
            checks["shell_read_denied"] = "BOOTSTRAP_READ_DENIED" in text or any(
                "BOOTSTRAP_READ_DENIED" in output for output in runner.observations
            )
        except BridgeError:
            checks["shell_read_denied"] = True
        observations = "".join(runner.observations)
        checks["no_secret_in_observed_argv_stdout_stderr"] = all(
            value not in observations for value in secret_values
        )
    finally:
        cleaned = cleanup_experiment(client, [release, probe], receipt, target.serial)
        checks["both_verified_packages_removed"] = cleaned
        if not cleaned:
            print(
                "Cleanup PENDING; rerun this script --owner-consent --cleanup-receipt "
                + str(receipt),
                file=sys.stderr,
            )
    report = {
        "kind": "PHYSICAL_BOOTSTRAP_NEGATIVES",
        "model": target.model,
        "android_api": int(client.read(target, "api_level", 5)),
        "checks": checks,
    }
    print(json.dumps(report, indent=2))
    return 0 if all(checks.values()) else 3


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        # No raw output/arguments/locals on a failed experiment.
        code = (
            str(error) if isinstance(error, BridgeError) else "PHYSICAL_SECURITY_EXPERIMENT_FAILED"
        )
        if not re.fullmatch(r"[A-Z_]{1,80}", code):
            code = "PHYSICAL_SECURITY_EXPERIMENT_FAILED"
        print(json.dumps({"error_code": code, "cleanup": "VERIFY_REQUIRED"}))
        raise SystemExit(2) from None
