"""CLI must preserve a transport failure rather than retry terminal interrupted runs."""

import json
from types import SimpleNamespace

from desktop_bench.diagnostics import cli


def test_failed_session_with_repeat_option_keeps_original_report(monkeypatch, capsys):
    report = {
        "status": "INTERRUPTED",
        "error_code": "CONNECTION_LOST",
        "cleanup": {"status": "COMPLETE"},
    }

    class Controller:
        snapshot = SimpleNamespace(
            state="CLEANUP",
            attempts_json=json.dumps(
                [
                    {
                        "test_code": "battery.basic",
                        "attempt": 1,
                        "run_id": "synthetic",
                        "state": "FINISHED",
                        "confirmed": False,
                    }
                ]
            ),
            prompt_json=None,
        )

        def start_test(self, *args):
            pass

        def retry_test(self, *args):
            raise AssertionError("must not retry an interrupted session")

        def finish(self):
            raise AssertionError("must not finish an interrupted session")

    class Session:
        controller = Controller()

        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            return self.controller

        def wait(self, *args):
            return report

    monkeypatch.setattr(cli, "DiagnosticSession", Session)
    assert cli.main(["run", "--apk", "synthetic.apk", "--owner-consent", "--repeat-battery"]) == 3
    assert json.loads(capsys.readouterr().out) == report
