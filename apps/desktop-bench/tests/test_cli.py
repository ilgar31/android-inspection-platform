import json
from pathlib import Path

from desktop_bench.cli import main

ROOT = Path(__file__).resolve().parents[3]


def test_cli_accepts_explicit_fixture(capsys):
    assert main([str(ROOT / "packages/contracts/fixtures/measured.synthetic.json")]) == 0
    assert capsys.readouterr().out == "VALID_CONTRACT (not a device test)\n"


def test_cli_rejects_bad_file_without_echo(tmp_path, capsys):
    sample = tmp_path / "sample.json"
    sample.write_text(json.dumps({"token": "sentinel-do-not-echo"}))
    assert main([str(sample)]) == 2
    assert capsys.readouterr().out == "INVALID_MESSAGE\n"
    assert main([str(tmp_path / "missing.json")]) == 2
    assert capsys.readouterr().out == "FILE_READ_ERROR\n"
