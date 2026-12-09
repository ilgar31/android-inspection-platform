"""Small CLI adapter over the same controller API intended for the future GUI."""

import argparse
import json
import sys
import time
from pathlib import Path

from inspection_contracts.core_bridge import Limits

from desktop_bench.adb.client import AdbClient, find_adb
from desktop_bench.android_bridge.apk import Artifact, PackageOps, Tools
from desktop_bench.android_bridge.core_session import DiagnosticSession
from desktop_bench.android_bridge.release import DevelopmentIdentity
from desktop_bench.android_bridge.session import cleanup_receipt

from .controller import CoreError


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="R2 core 1.2: real battery/RAM, no UI dependencies"
    )
    parser.add_argument("command", choices=["run", "inspect", "cleanup"])
    parser.add_argument("--apk", type=Path, required=True)
    parser.add_argument("--serial")
    parser.add_argument("--adb-path")
    parser.add_argument("--owner-consent", action="store_true")
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--tests", nargs="+", default=["battery.basic", "memory.basic"])
    parser.add_argument("--battery-mode", choices=["automatic", "manual"], default="automatic")
    parser.add_argument("--memory-mode", choices=["automatic", "interactive"], default="automatic")
    parser.add_argument("--repeat-battery", action="store_true")
    parser.add_argument(
        "--scenario",
        choices=[
            "run",
            "cancel-test",
            "phone-cancel",
            "stop",
            "pc-stop",
            "background",
            "usb",
            "timeout",
            "session-timeout",
            "endurance",
            "skip",
        ],
        default="run",
    )
    for name, default in [
        ("session", 900),
        ("consent", 60),
        ("test", 10),
        ("user", 120),
        ("background", 30),
        ("cancel", 5),
    ]:
        parser.add_argument(f"--{name}-seconds", type=int, default=default)
    parser.add_argument("--hold-seconds", type=int, default=270)
    args = parser.parse_args(argv)
    try:
        if args.command != "run":
            tools = Tools.find()
            identity = DevelopmentIdentity(tools.java, core=True)
            artifact = Artifact(args.apk, tools, policy=identity.policy, bootstrap_signer=identity)
            client = AdbClient(find_adb(args.adb_path))
            if args.command == "cleanup":
                if args.receipt is None:
                    parser.error("--receipt required")
                report = cleanup_receipt(client, artifact, args.receipt, args.serial)
            else:
                report = PackageOps(client, client.select(args.serial), artifact).inspect()
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 0 if report.get("status", "COMPLETE") == "COMPLETE" else 3
        limits = Limits(
            **{
                name + "_s": getattr(args, name + "_seconds")
                for name in ("session", "consent", "test", "user", "background", "cancel")
            }
        )
        scenario = args.scenario
        if not 1 <= args.hold_seconds <= 285:
            parser.error("--hold-seconds must be 1..285")
        interactive = scenario in {
            "cancel-test",
            "phone-cancel",
            "stop",
            "pc-stop",
            "background",
            "usb",
            "timeout",
            "session-timeout",
            "endurance",
        }
        tests = ["memory.basic", "battery.basic"] if interactive else args.tests
        session = DiagnosticSession(
            args.apk,
            serial=args.serial,
            tests=tests,
            limits=limits,
            adb_path=args.adb_path,
            owner_consent=args.owner_consent,
            progress=lambda text: print(text, file=sys.stderr, flush=True),
            exercise_transport=scenario == "endurance",
        )
        c = session.controller
        for code in tests:
            mode = (
                ("interactive" if interactive else args.memory_mode)
                if code == "memory.basic"
                else args.battery_mode
            )
            if scenario == "skip" and code == "memory.basic":
                c.skip_test(code, mode)
            else:
                c.start_test(code, mode)
        c = session.start()
        previous = None
        marker = None
        acted = False
        repeated = False
        prompt_since = None
        finished_requested = False
        try:
            while True:
                snapshot = c.snapshot
                attempts = json.loads(snapshot.attempts_json)
                key = (
                    snapshot.state,
                    tuple((a["run_id"], a["state"]) for a in attempts),
                    snapshot.prompt_json,
                )
                if key != previous:
                    print(
                        "STATE "
                        + snapshot.state
                        + " · "
                        + ", ".join(
                            f"{a['test_code']}#{a['attempt']}:{a['state']}" for a in attempts
                        ),
                        file=sys.stderr,
                        flush=True,
                    )
                    previous = key
                prompt = json.loads(snapshot.prompt_json) if snapshot.prompt_json else None
                if prompt:
                    if marker != prompt["prompt_id"]:
                        marker = prompt["prompt_id"]
                        prompt_since = time.monotonic()
                        print(
                            "PHONE_ACTION " + prompt["label_code"] + " · " + scenario,
                            file=sys.stderr,
                            flush=True,
                        )
                    if scenario == "cancel-test" and not acted:
                        c.cancel_test(prompt["run_id"])
                        acted = True
                    elif scenario == "pc-stop" and not acted:
                        c.cancel_session()
                        acted = True
                    elif (
                        scenario == "endurance"
                        and not acted
                        and time.monotonic() - prompt_since >= args.hold_seconds
                    ):
                        c.cancel_test(prompt["run_id"], "protocol_exercise_complete")
                        acted = True
                if (
                    args.repeat_battery
                    and not repeated
                    and snapshot.state in {"READY", "RUNNING"}
                    and any(a["test_code"] == "battery.basic" and a["confirmed"] for a in attempts)
                ):
                    c.retry_test("battery.basic", args.battery_mode)
                    repeated = True
                if (
                    attempts
                    and snapshot.state in {"READY", "RUNNING"}
                    and all(a["state"] == "FINISHED" for a in attempts)
                    and not finished_requested
                ):
                    if not args.repeat_battery or repeated:
                        c.finish()
                        finished_requested = True
                report = session.wait(0.1)
                if report is not None:
                    print(json.dumps(report, ensure_ascii=False, indent=2))
                    return (
                        0
                        if report["status"] in {"COMPLETE", "PARTIAL"}
                        and report["cleanup"]["status"] == "COMPLETE"
                        else 3
                    )
        except KeyboardInterrupt:
            session.stop()
            report = session.wait(30)
            if report is None:
                raise CoreError("STOP_STILL_PENDING") from None
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 130
    except Exception as error:
        from desktop_bench.adb.process import AdbError
        from desktop_bench.android_bridge.wire import BridgeError

        code = (
            str(error)
            if isinstance(error, (CoreError, AdbError, BridgeError))
            else "INVALID_CORE_CONFIGURATION"
        )
        if not code.replace("_", "").isalnum() or len(code) > 64:
            code = "INVALID_CORE_CONFIGURATION"
        print(json.dumps({"error_code": code}))
        return 2
