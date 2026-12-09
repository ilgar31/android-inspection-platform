"""Explicit development release entry point; legacy `apk` remains unchanged."""

import argparse
import json
import sys
from pathlib import Path

from desktop_bench.adb.client import AdbClient, find_adb
from desktop_bench.adb.process import AdbError

from .apk import Artifact, PackageOps, Tools
from .release import DevelopmentIdentity
from .session import cleanup_receipt, run_session
from .wire import BridgeError


def main(argv=None):
    parser = argparse.ArgumentParser(description="R2-ARCH-01: development signed release, USB only")
    parser.add_argument("command", choices=["setup-key", "inspect", "run", "cleanup"])
    parser.add_argument("--apk", type=Path)
    parser.add_argument("--serial")
    parser.add_argument("--adb-path")
    parser.add_argument("--sdk-path")
    parser.add_argument("--jdk-path")
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--owner-consent", action="store_true")
    parser.add_argument("--consent-seconds", type=int, default=60)
    args = parser.parse_args(argv)
    try:
        tools = Tools.find(args.sdk_path, args.jdk_path)
        if args.command == "setup-key":
            identity = DevelopmentIdentity.initialize(tools.java)
            print(json.dumps({"development_certificate_sha256": identity.certificate}))
            return 0
        if args.apk is None or not 1 <= args.consent_seconds <= 60:
            parser.error("--apk required; consent timeout must be 1..60 seconds")
        identity = DevelopmentIdentity(tools.java)
        artifact = Artifact(args.apk, tools, policy=identity.policy, bootstrap_signer=identity)
        client = AdbClient(find_adb(args.adb_path))
        if args.command == "inspect":
            report = PackageOps(client, client.select(args.serial), artifact).inspect()
        elif args.command == "cleanup":
            if args.receipt is None:
                parser.error("--receipt required")
            report = cleanup_receipt(client, artifact, args.receipt, args.serial)
        else:
            if not args.owner_consent:
                raise BridgeError("OWNER_INSTALL_AND_REMOVAL_CONSENT_REQUIRED")
            report = run_session(
                client,
                artifact,
                args.serial,
                consent_seconds=args.consent_seconds,
                progress=lambda text: print(text, file=sys.stderr, flush=True),
            )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return (
            0
            if (
                args.command == "inspect"
                or report["status"] == "COMPLETE"
                or (
                    report["status"] == "PARTIAL"
                    and report.get("cleanup", {}).get("status") == "COMPLETE"
                )
            )
            and report.get("cleanup", {"status": "COMPLETE"})["status"] == "COMPLETE"
            else 3
        )
    except (AdbError, BridgeError) as error:
        print(json.dumps({"error_code": str(error)}))
        return 2
    except (OSError, ValueError):
        print('{"error_code":"INVALID_RELEASE_CONFIGURATION"}')
        return 2
