"""Owner-authorized core hardware audit. No simulated measurements or secret exports.

CLI arguments are forwarded to `diagnose`; --check-wire adds a bounded delivery
duplicate and a conflicting reused-run command. Only our PID log is inspected.
All observations and bootstrap material remain in process memory.
"""

import io
import json
import struct
import sys
from contextlib import redirect_stdout

from desktop_bench.android_bridge import core_session as owner
from desktop_bench.android_bridge import session as cleanup_owner
from desktop_bench.android_bridge.release import AUTHORITY
from desktop_bench.android_bridge.wire import BridgeError
from desktop_bench.diagnostics.cli import main as diagnose


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    check_wire = "--check-wire" in args
    if check_wire:
        args.remove("--check-wire")
    observations, secrets, private_outputs, checks = [], [], [], {}
    original = owner.CancellableRunner, owner.DevelopmentIdentity, owner.PackageOps, owner.CorePeer
    original_cleanup_ops = cleanup_owner.PackageOps
    audit_bytes = 0
    identity = None

    class Runner(original[0]):
        def run(self, argv, **kwargs):
            nonlocal audit_bytes
            result = super().run(argv, **kwargs)
            # Signer's stdout is private IPC carrying the requested signature,
            # not a console/log export. Audit all argv/stderr, and check this
            # IPC separately for token/payload disclosure below.
            signing_ipc = any(str(a).endswith("BootstrapSigner.java") for a in argv)
            if signing_ipc:
                private_outputs.append(result.stdout)
            text = json.dumps(argv) + ("" if signing_ipc else result.stdout) + result.stderr
            audit_bytes += len(text.encode())
            if audit_bytes <= 4 * 1024**2:
                observations.append(text)
            return result

    class Identity(original[1]):
        raw = None

        def __init__(self, *a, **kw):
            nonlocal identity
            super().__init__(*a, **kw)
            identity = self

        def envelope(self, value, *a, **kw):
            self.raw = super().envelope(value, *a, **kw)
            envelope = json.loads(self.raw)
            secrets.extend([value["token"], envelope["payload"], envelope["signature"]])
            return self.raw

    class Ops(original[2]):
        def clear_bootstrap(self):
            if identity is not None and identity.raw and self.installed() is not None:

                def status():
                    return self.call(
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

                before = status()
                try:
                    self.call(
                        [
                            "shell",
                            "content",
                            "write",
                            "--uri",
                            f"content://{AUTHORITY}/bootstrap",
                            "--user",
                            "0",
                        ],
                        input_data=struct.pack(">I", len(identity.raw)) + identity.raw,
                    )
                except BridgeError:
                    pass
                checks["finished_bootstrap_replay_denied"] = (
                    before == status() == "Result: Bundle[{state=CLOSED}]"
                )
                pid = self.call(["shell", "pidof", self.package])
                if pid.isdigit():
                    self.call(["logcat", "--pid", pid, "-d", "-t", "80"])
                    checks["own_pid_log_audited"] = True
                else:
                    checks["own_pid_log_audited"] = False
            super().clear_bootstrap()

    class Peer(original[3]):
        injected = False
        conflict = None

        def send(self, kind, payload, code=None, attempt=None, message_id=None):
            result = super().send(kind, payload, code, attempt, message_id)
            if check_wire and kind == "TEST_START" and not self.injected:
                self.injected = True
                self.wire.send(self.pending[result][0])
                checks["identical_delivery_duplicate_sent"] = True
                self.conflict = super().send(kind, payload, code, attempt)
            return result

        def poll(self, *a, **kw):
            message = super().poll(*a, **kw)
            if (
                message
                and message.type == "COMMAND_REJECTED"
                and message.payload["command_message_id"] == self.conflict
            ):
                checks["conflicting_reused_run_rejected"] = message.payload["code"] == "RUN_REUSED"
                return None
            return message

    capture = io.StringIO()
    try:
        owner.CancellableRunner, owner.DevelopmentIdentity, owner.PackageOps, owner.CorePeer = (
            Runner,
            Identity,
            Ops,
            Peer,
        )
        cleanup_owner.PackageOps = Ops
        with redirect_stdout(capture):
            result = diagnose(args)
    finally:
        owner.CancellableRunner, owner.DevelopmentIdentity, owner.PackageOps, owner.CorePeer = (
            original
        )
        cleanup_owner.PackageOps = original_cleanup_ops
    report = json.loads(capture.getvalue())
    observed = "".join(observations) + capture.getvalue()
    checks["audit_within_memory_limit"] = audit_bytes <= 4 * 1024**2
    checks["no_secret_in_own_argv_outputs_log_report"] = bool(secrets) and all(
        value not in observed for value in secrets
    )
    checks["private_signer_output_contains_no_token_or_payload"] = bool(secrets) and all(
        value not in "".join(private_outputs)
        for index, value in enumerate(secrets)
        if index % 3 != 2
    )
    if check_wire:
        checks.setdefault("conflicting_reused_run_rejected", False)
        checks["delivery_duplicate_did_not_create_attempt"] = (
            len(report.get("attempts", [])) == (3 if "--repeat-battery" in args else 2)
            and report.get("status") == "COMPLETE"
        )
    print(
        json.dumps(
            {"kind": "PHYSICAL_CORE_AUDIT", "checks": checks, "report": report},
            ensure_ascii=False,
            indent=2,
        )
    )
    return result if all(checks.values()) else 3


if __name__ == "__main__":
    raise SystemExit(main())
