"""Physical release session plus a bounded audit of ONLY our process and channel.

No tokens, signatures, proofs, raw logs or serial are emitted. Installs/removes our APK.
Uses installed Python wheel unless the operator explicitly sets PYTHONPATH.
"""

import argparse
import json
import struct
import sys
from pathlib import Path

from desktop_bench.adb.client import AdbClient, find_adb
from desktop_bench.adb.process import ProcessRunner
from desktop_bench.android_bridge import session
from desktop_bench.android_bridge.apk import Artifact, PackageOps, Tools
from desktop_bench.android_bridge.release import AUTHORITY, DevelopmentIdentity
from desktop_bench.android_bridge.wire import BridgeError


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial")
    parser.add_argument("--apk", type=Path, help="Explicit legacy 0.2.0 artifact/baseline")
    parser.add_argument("--owner-consent", action="store_true", required=True)
    parser.add_argument("--consent-seconds", type=int, default=60)
    parser.add_argument(
        "--scenario", choices=["measure", "stop", "background", "timeout", "usb"], default="measure"
    )
    args = parser.parse_args(argv)
    if not 1 <= args.consent_seconds <= 60:
        parser.error("consent timeout must be 1..60 seconds")
    observations, secrets, checks = [], [], {}

    class Runner(ProcessRunner):
        def run(self, argv, **kwargs):
            result = super().run(argv, **kwargs)
            observations.append(json.dumps(argv) + result.stdout + result.stderr)
            return result

    class Identity(DevelopmentIdentity):
        raw = None

        def envelope(self, value, *a, **kw):
            self.raw = super().envelope(value, *a, **kw)
            secrets.extend([value["token"], json.loads(self.raw)["payload"]])
            return self.raw

    class AuditedOps(PackageOps):
        def clear_bootstrap(self):
            if identity.raw is not None and self.installed() is not None:
                # The authenticated wire session has ended. Reusing its bootstrap
                # must not create another pending session or read the battery again.
                uri = f"content://{AUTHORITY}"

                def status():
                    return self.call(
                        [
                            "shell",
                            "content",
                            "call",
                            "--uri",
                            uri,
                            "--method",
                            "status",
                            "--user",
                            "0",
                        ]
                    )

                before = status()
                try:
                    self.call(
                        ["shell", "content", "write", "--uri", uri + "/bootstrap", "--user", "0"],
                        input_data=struct.pack(">I", len(identity.raw)) + identity.raw,
                    )
                except BridgeError:
                    pass
                after = status()
                checks["used_session_bootstrap_replay_denied"] = (
                    before == after == "Result: Bundle[{state=CLOSED}]"
                )
                pid = self.call(["shell", "pidof", self.package])
                if pid.isdigit():
                    self.call(["logcat", "--pid", pid, "-d", "-t", "80"])
                    checks["own_process_log_audited"] = True
                else:
                    checks["own_process_log_audited"] = False
            super().clear_bootstrap()

    runner = Runner()
    tools = Tools.find()
    identity = Identity(tools.java, runner=runner)
    apk = args.apk or (
        Path(__file__).resolve().parents[1]
        / "apps/android-diagnostics/release-experiment/build/outputs/apk/release"
        / "release-experiment-release.apk"
    )
    artifact = Artifact(apk, tools, runner, policy=identity.policy, bootstrap_signer=identity)
    client = AdbClient(find_adb(), runner=runner)
    previous = session.PackageOps
    previous_peer = session.Peer

    def progress(value):
        if args.scenario != "measure" and value.startswith("Согласие получено"):
            raise BridgeError("UNEXPECTED_CONSENT_FOR_NEGATIVE_TEST")
        if args.scenario != "measure" and value.startswith("Запускаю APK."):
            value = (
                "Запускаю APK. НЕ разрешайте диагностику: отрицательная проверка " + args.scenario
            )
        print(value, file=sys.stderr, flush=True)

    class ObservedPeer(previous_peer):
        def wait(self, kinds, timeout):
            result = super().wait(kinds, timeout)
            if kinds == {"HELLO"}:
                print(
                    "AUTHENTICATED: APK подтвердил ПК; ожидаем действие оператора.",
                    file=sys.stderr,
                    flush=True,
                )
            return result

    session.PackageOps = AuditedOps
    session.Peer = ObservedPeer
    try:
        report = session.run_session(
            client,
            artifact,
            args.serial,
            consent_seconds=args.consent_seconds,
            progress=progress,
        )
    finally:
        session.PackageOps = previous
        session.Peer = previous_peer
    checks["no_secret_in_observed_argv_outputs_own_log"] = all(
        secret not in "".join(observations) for secret in secrets
    )
    report["security_checks"] = checks
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return (
        0
        if (
            report["status"] in {"COMPLETE", "PARTIAL"}
            and report["cleanup"]["status"] == "COMPLETE"
            and all(checks.values())
        )
        else 3
    )


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        print('{"error_code":"PHYSICAL_ROUNDTRIP_CHECK_FAILED"}')
        raise SystemExit(2) from None
