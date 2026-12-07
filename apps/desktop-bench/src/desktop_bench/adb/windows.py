"""Optional read-only PnP hints, without exporting instance IDs or serial numbers."""

import json
import os
from pathlib import Path

from .process import AdbError, ProcessRunner

PNP_SCRIPT = r"""$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$rows = @(Get-CimInstance Win32_PnPEntity | Where-Object {
    $_.PNPClass -eq 'WPD' -or $_.PNPClass -eq 'AndroidUsbDeviceClass' -or
    $_.Name -match '(?i)\badb\b|android|\bmtp\b'
} | ForEach-Object {
    $vid = $null; $pidValue = $null
    if ($_.PNPDeviceID -match 'VID_([0-9A-Fa-f]{4})&PID_([0-9A-Fa-f]{4})') {
        $vid = $Matches[1]; $pidValue = $Matches[2]
    }
    [pscustomobject]@{name=$_.Name; class=$_.PNPClass; vid=$vid; pid=$pidValue;
        error_code=$_.ConfigManagerErrorCode}
})
ConvertTo-Json -InputObject $rows -Compress
"""


def pnp_hints(runner=None) -> dict:
    if os.name != "nt":
        return {"status": "UNAVAILABLE", "devices": []}
    executable = (
        Path(os.environ.get("SystemRoot", r"C:\Windows"))
        / "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    try:
        result = (runner or ProcessRunner()).run(
            [str(executable), "-NoProfile", "-NonInteractive", "-Command", PNP_SCRIPT], timeout=10
        )
        rows = json.loads(result.stdout.lstrip("\ufeff"))
        if result.returncode or not isinstance(rows, list) or len(rows) > 128:
            raise ValueError("invalid PnP response")
        for row in rows:
            if not isinstance(row, dict) or set(row) != {
                "name",
                "class",
                "vid",
                "pid",
                "error_code",
            }:
                raise ValueError("invalid PnP device")
        return {"status": "OBSERVED", "devices": rows}
    except (AdbError, ValueError, TypeError):
        return {"status": "UNAVAILABLE", "devices": []}
