import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from desktop_bench.android_bridge import cli


@pytest.fixture
def fake_cli(monkeypatch):
    calls = []
    monkeypatch.setattr(cli.Tools, "find", lambda *args: None)
    monkeypatch.setattr(cli, "Artifact", lambda *args: SimpleNamespace())
    monkeypatch.setattr(cli, "find_adb", lambda *args: Path("synthetic.exe"))
    monkeypatch.setattr(
        cli,
        "AdbClient",
        lambda *args, **kwargs: SimpleNamespace(
            select=lambda serial: SimpleNamespace(serial="SYNTHETIC_1")
        ),
    )
    monkeypatch.setattr(
        cli, "PackageOps", lambda *args: SimpleNamespace(inspect=lambda: {"installed": False})
    )

    def run(*args, **kwargs):
        calls.append(True)
        return {
            "status": "COMPLETE",
            "cleanup": {"status": "COMPLETE"},
            "results": [],
            "error_code": None,
        }

    monkeypatch.setattr(cli, "run_session", run)
    return calls


def test_install_requires_explicit_owner_consent(fake_cli, capsys):
    assert cli.main(["run", "--apk", "synthetic.apk"]) == 2
    assert fake_cli == []
    assert "--owner-consent" in capsys.readouterr().err


def test_explicit_run_and_json_output(fake_cli, capsys):
    assert cli.main(["run", "--apk", "synthetic.apk", "--owner-consent", "--json"]) == 0
    assert fake_cli == [True]
    assert json.loads(capsys.readouterr().out)["cleanup"]["status"] == "COMPLETE"


def test_inspect_never_installs(fake_cli, capsys):
    assert cli.main(["inspect", "--apk", "synthetic.apk"]) == 0
    assert fake_cli == []
    assert json.loads(capsys.readouterr().out) == {"installed": False}
