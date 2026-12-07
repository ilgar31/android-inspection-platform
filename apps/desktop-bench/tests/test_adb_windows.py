import os
from pathlib import Path

import pytest
from desktop_bench.adb.process import AdbError, Output, ProcessRunner
from desktop_bench.adb.windows import PNP_SCRIPT, pnp_hints


@pytest.mark.skipif(os.name != "nt", reason="Windows PnP wrapper")
@pytest.mark.parametrize(
    "result,expected",
    [
        (Output("[]", "", 0), "OBSERVED"),
        (Output("invalid", "", 0), "UNAVAILABLE"),
        (Output('[{"PNPDeviceID":"synthetic-private"}]', "", 0), "UNAVAILABLE"),
        (AdbError("ADB_TIMEOUT"), "UNAVAILABLE"),
    ],
)
def test_pnp_schema_and_failure(result, expected):
    class Runner:
        def run(self, argv, **kwargs):
            assert argv[-1] == PNP_SCRIPT
            if isinstance(result, Exception):
                raise result
            return result

    assert pnp_hints(Runner())["status"] == expected


@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell grammar")
def test_pnp_script_is_valid_powershell_without_running_device_query():
    script = (
        "$tokens=$null; $errors=$null; "
        "[System.Management.Automation.Language.Parser]::ParseInput(@'\n"
        + PNP_SCRIPT
        + "\n'@, [ref]$tokens, [ref]$errors) | Out-Null; "
        "if ($errors.Count -gt 0) { exit 1 }"
    )
    executable = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = ProcessRunner().run(
        [str(executable), "-NoProfile", "-NonInteractive", "-Command", script]
    )
    assert result.returncode == 0
