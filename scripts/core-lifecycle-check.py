"""Physical core endurance/cancel/background acceptance through the public API.

No synthetic values. Installs our APK, requires phone consent, waits 150s without
RAM reading, cancels the real waiter, reads battery, retries interactive memory.
Only then asks the operator to press Home for >30s. Cleanup always belongs to owner.
"""

import argparse
import json
import sys
import time
from pathlib import Path

from desktop_bench.android_bridge.core_session import DiagnosticSession
from inspection_contracts.core_bridge import Limits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk", type=Path, required=True)
    parser.add_argument("--serial")
    parser.add_argument("--owner-consent", action="store_true", required=True)
    args = parser.parse_args()
    session = DiagnosticSession(
        args.apk,
        serial=args.serial,
        owner_consent=True,
        limits=Limits(user_s=300),
        exercise_transport=True,
        progress=lambda value: print(value, file=sys.stderr, flush=True),
    )
    c = session.controller
    first = c.start_test("memory.basic", "interactive")
    c.start_test("battery.basic")
    session.start()
    waiting_since = None
    requested_at = None
    retried = False
    cancelled = False
    previous = None
    try:
        while True:
            s = c.snapshot
            prompt = json.loads(s.prompt_json) if s.prompt_json else None
            if s.state != previous:
                print("STATE " + s.state, file=sys.stderr, flush=True)
                previous = s.state
            if prompt and not cancelled:
                if waiting_since is None:
                    waiting_since = time.monotonic()
                    print(
                        "WAIT_150_SECONDS: do not press memory button or Home yet",
                        file=sys.stderr,
                        flush=True,
                    )
                if time.monotonic() - waiting_since >= 150:
                    c.cancel_test(first, "protocol_exercise_complete")
                    cancelled = True
            if cancelled and not retried and s.state == "READY":
                c.retry_test("memory.basic", "interactive")
                retried = True
            if retried and prompt and requested_at is None and prompt["run_id"] != first:
                requested_at = time.monotonic()
                print(
                    "BACKGROUND_NOW: press Home; remain outside app for >30 seconds",
                    file=sys.stderr,
                    flush=True,
                )
            if (
                requested_at
                and time.monotonic() - requested_at >= 120
                and not s.paused
                and s.state not in {"CLEANUP", "CLOSED", "CANCELLING", "COMPLETING"}
            ):
                c.cancel_session("operator_no_response")
            report = session.wait(0.1)
            if report is not None:
                print(json.dumps(report, indent=2, ensure_ascii=False))
                return (
                    0
                    if report["error_code"] == "BACKGROUND_TIMEOUT"
                    and report["cleanup"]["status"] == "COMPLETE"
                    else 3
                )
    except KeyboardInterrupt:
        session.stop()
        report = session.wait(30)
        if report:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
