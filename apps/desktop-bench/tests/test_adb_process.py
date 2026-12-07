import os
import sys
import time
from pathlib import Path

import pytest
from desktop_bench.adb.process import AdbError, ProcessRunner


def test_arguments_are_not_shell_and_server_environment_is_local(monkeypatch):
    monkeypatch.setenv("ADB_SERVER_SOCKET", "tcp:synthetic.invalid:1")
    monkeypatch.setenv("ANDROID_SERIAL", "synthetic-other")
    result = ProcessRunner().run(
        [
            sys.executable,
            "-c",
            "import sys,os; print(sys.argv[1]); print(os.getenv('ADB_SERVER_SOCKET')); "
            "print(os.getenv('ANDROID_SERIAL'))",
            "literal & | ; $()",
        ],
        timeout=5,
    )
    assert result.returncode == 0
    assert result.stdout.splitlines() == ["literal & | ; $()", "None", "None"]
    assert os.environ["ANDROID_SERIAL"] == "synthetic-other"


def test_timeout_kills_only_owned_child():
    start = time.monotonic()
    with pytest.raises(AdbError, match="^ADB_TIMEOUT$"):
        ProcessRunner().run([sys.executable, "-c", "import time; time.sleep(10)"], timeout=0.2)
    assert time.monotonic() - start < 5


@pytest.mark.parametrize("target", ["stdout", "stderr"])
def test_output_is_bounded_while_process_runs(target):
    with pytest.raises(AdbError, match="^ADB_OUTPUT_LIMIT$"):
        ProcessRunner().run(
            [sys.executable, "-c", f"import sys; sys.{target}.buffer.write(b'x'*1000000)"],
            max_output=8192,
            timeout=5,
        )


def test_invalid_utf8_and_missing_executable(tmp_path):
    with pytest.raises(AdbError, match="^ADB_INVALID_OUTPUT$"):
        ProcessRunner().run([sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'\\xff')"])
    with pytest.raises(AdbError, match="^ADB_EXEC_FAILED$"):
        ProcessRunner().run([str(tmp_path / "not-installed.exe")])


def test_cli_unicode_help_works_in_ascii_pipe(monkeypatch):
    root = Path(__file__).resolve().parents[3]
    monkeypatch.setenv("PYTHONIOENCODING", "ascii")
    monkeypatch.setenv(
        "PYTHONPATH",
        os.pathsep.join(
            [
                str(root / "apps/desktop-bench/src"),
                str(root / "packages/contracts/src"),
            ]
        ),
    )
    result = ProcessRunner().run([sys.executable, "-m", "desktop_bench", "adb", "--help"])
    assert result.returncode == 0
    assert "без установки APK" in result.stdout


def test_bounded_bootstrap_stdin_does_not_change_arguments():
    result = ProcessRunner().run(
        [
            sys.executable,
            "-c",
            "import sys; print(len(sys.stdin.buffer.read()))",
        ],
        input_data=b"synthetic-private-bootstrap",
    )
    assert result.stdout.strip() == "27"
    with pytest.raises(ValueError):
        ProcessRunner().run([sys.executable], input_data=b"x" * 4097)
