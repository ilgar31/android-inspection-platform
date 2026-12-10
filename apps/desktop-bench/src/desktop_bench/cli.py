"Validate an explicitly supplied technical fixture without echoing its data."

import argparse
import sys
from pathlib import Path

from inspection_contracts import MAX_MESSAGE_BYTES, PROTOCOL_VERSION, ContractError, parse_message


def main(argv: list[str] | None = None) -> int:
    # Windows redirected output can otherwise fail on Cyrillic and Unicode.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments and arguments[0] == "gui":
        try:
            from .gui.app import main as gui_main
        except ImportError:
            message = (
                "Для GUI нужны PySide6-Essentials и shiboken6. Установите requi"
                "rements-gui.lock в проектную .venv по README."
            )
            if sys.stderr is not None:
                print(message, file=sys.stderr)
            else:
                import ctypes

                ctypes.windll.user32.MessageBoxW(None, message, "Inspection Bench", 16)
            return 2
        return gui_main(arguments[1:])
    if arguments and arguments[0] == "diagnose":
        from .diagnostics.cli import main as core_main

        return core_main(arguments[1:])
    if arguments and arguments[0] == "apk-release":
        from .android_bridge.release_cli import main as release_main

        return release_main(arguments[1:])
    if arguments and arguments[0] == "apk":
        from .android_bridge.cli import main as apk_main

        return apk_main(arguments[1:])
    if arguments and arguments[0] == "adb":
        from .adb.cli import main as adb_main

        return adb_main(arguments[1:])
    parser = argparse.ArgumentParser(
        description="Development contract validator. USB tools: python -m desktop_bench adb --help"
    )
    parser.add_argument(
        "--version", action="version", version=f"0.1.0 / protocol {PROTOCOL_VERSION}"
    )
    parser.add_argument("file", type=Path, help="explicit technical JSON fixture")
    parser.add_argument("--session", help="expected session UUID")
    args = parser.parse_args(arguments)
    try:
        with args.file.open("rb") as stream:
            raw = stream.read(MAX_MESSAGE_BYTES + 1)
        parse_message(raw, expected_session_id=args.session)
    except OSError:
        print("FILE_READ_ERROR")
        return 2
    except ContractError as error:
        print(str(error))
        return 2
    print("VALID_CONTRACT (not a device test)")
    return 0
