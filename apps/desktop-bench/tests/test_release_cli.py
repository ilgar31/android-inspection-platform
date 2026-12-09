import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from desktop_bench.android_bridge import release_cli as cli


@pytest.fixture
def harness(monkeypatch):
    state = SimpleNamespace(calls=[], status="COMPLETE", cleanup="COMPLETE")
    monkeypatch.setattr(cli.Tools, "find", lambda *a: SimpleNamespace(java=Path("fixture.java")))
    monkeypatch.setattr(cli, "DevelopmentIdentity", lambda *a: SimpleNamespace(policy="fixture"))
    monkeypatch.setattr(cli, "Artifact", lambda *a, **kw: SimpleNamespace())
    monkeypatch.setattr(cli, "find_adb", lambda *a: Path("fixture.exe"))
    monkeypatch.setattr(
        cli,
        "AdbClient",
        lambda *a, **kw: SimpleNamespace(select=lambda serial: SimpleNamespace(serial=serial)),
    )
    monkeypatch.setattr(
        cli, "PackageOps", lambda *a: SimpleNamespace(inspect=lambda: {"installed": False})
    )

    def run(client, artifact, serial, **kw):
        state.calls.append((serial, kw["consent_seconds"]))
        return {"status": state.status, "cleanup": {"status": state.cleanup}}

    monkeypatch.setattr(cli, "run_session", run)
    return state


def test_release_requires_owner_install_removal_consent(harness, capsys):
    assert cli.main(["run", "--apk", "fixture.apk"]) == 2
    assert harness.calls == []
    assert (
        json.loads(capsys.readouterr().out)["error_code"]
        == "OWNER_INSTALL_AND_REMOVAL_CONSENT_REQUIRED"
    )


def test_release_inspection_never_runs_session(harness, capsys):
    assert cli.main(["inspect", "--apk", "fixture.apk"]) == 0
    assert harness.calls == []
    assert json.loads(capsys.readouterr().out) == {"installed": False}


@pytest.mark.parametrize(
    "status,cleanup,exit_code",
    [
        ("COMPLETE", "COMPLETE", 0),
        ("PARTIAL", "COMPLETE", 0),
        ("COMPLETE", "PENDING", 3),
        ("INTERRUPTED", "PENDING", 3),
        ("ERROR", "COMPLETE", 3),
    ],
)
def test_release_result_exit_and_selected_serial(harness, capsys, status, cleanup, exit_code):
    harness.status, harness.cleanup = status, cleanup
    assert (
        cli.main(
            [
                "run",
                "--apk",
                "fixture.apk",
                "--owner-consent",
                "--serial",
                "SYNTHETIC_2",
                "--consent-seconds",
                "5",
            ]
        )
        == exit_code
    )
    assert harness.calls == [("SYNTHETIC_2", 5)]
    assert json.loads(capsys.readouterr().out)["cleanup"]["status"] == cleanup
