"""Visible owner-consented APK operations; no mock mode and no central API."""

import argparse
import json
import sys
from pathlib import Path

from desktop_bench.adb.client import AdbClient, find_adb
from desktop_bench.adb.process import AdbError

from .apk import Artifact, PackageOps, Tools
from .session import cleanup_receipt, run_session
from .wire import BridgeError


def main(argv=None):
    parser = argparse.ArgumentParser(description="MVP-04: собственный debug APK через USB")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("inspect", "run", "cleanup"):
        command = commands.add_parser(name)
        command.add_argument("--serial", help="выбранный телефон; без выбора допустим только один")
        command.add_argument("--apk", type=Path, required=True)
        command.add_argument("--adb-path")
        command.add_argument("--sdk-path")
        command.add_argument("--jdk-path")
        command.add_argument("--server-port", type=int, default=5037)
        command.add_argument("--json", action="store_true")
        if name == "run":
            command.add_argument(
                "--owner-consent",
                action="store_true",
                help="владелец разрешил установку и последующее удаление нашего APK",
            )
        if name == "cleanup":
            command.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        artifact = Artifact(args.apk, Tools.find(args.sdk_path, args.jdk_path))
        client = AdbClient(find_adb(args.adb_path), server_port=args.server_port)
        if args.command == "cleanup":
            report = cleanup_receipt(client, artifact, args.receipt, args.serial)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if report["status"] == "COMPLETE" else 3
        target = client.select(args.serial)
        inspection = PackageOps(client, target, artifact).inspect()
        if args.command == "inspect":
            print(json.dumps(inspection, ensure_ascii=False, indent=2))
            return 0
        if not args.owner_consent:
            print("Нужно согласие на установку/удаление: --owner-consent.", file=sys.stderr)
            return 2
        report = run_session(
            client,
            artifact,
            target.serial,
            progress=lambda text: print(text, file=sys.stderr, flush=True),
        )
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print(f"Сессия: {report['status']}; cleanup: {report['cleanup']['status']}")
            for message in report["results"]:
                payload = message["payload"]
                print(
                    f"{message['test_code']}: {payload['value']} "
                    f"{payload['unit']} [{payload['status']}]"
                )
            if report["error_code"]:
                print(report["error_code"])
        return (
            0
            if report["status"] in {"COMPLETE", "PARTIAL"}
            and report["cleanup"]["status"] == "COMPLETE"
            else 3
        )
    except (AdbError, BridgeError) as error:
        print(json.dumps({"error_code": str(error)}))
        return 2
    except (OSError, ValueError):
        print('{"error_code":"INVALID_APK_OR_CONFIGURATION"}')
        return 2
