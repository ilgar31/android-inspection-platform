"""Record exact wheel versions/hashes after resolving requirements-dev.in.

Windows x64 / CPython 3.13 only. Review newly resolved versions before accepting.
Run pip download into an empty project-local directory, then pass that directory.
"""

import argparse
import email
import hashlib
import zipfile
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("wheel_directory", type=Path)
args = parser.parse_args()
rows = {}
for wheel in args.wheel_directory.glob("*.whl"):
    with zipfile.ZipFile(wheel) as archive:
        metadata_path = next(n for n in archive.namelist() if n.endswith(".dist-info/METADATA"))
        metadata = email.message_from_bytes(archive.read(metadata_path))
    name, version = metadata["Name"], metadata["Version"]
    key = name.lower().replace("_", "-")
    if key in rows:
        raise SystemExit("Use a directory containing exactly one wheel per distribution")
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    rows[key] = f"{name}=={version} --hash=sha256:{digest}"
if not rows:
    raise SystemExit("No wheels found")
target = Path(__file__).resolve().parents[1] / "requirements-dev.lock"
header = "# Windows x64, CPython 3.13; exact downloaded wheels, no global installation.\n"
target.write_text(header + "\n".join(rows[name] for name in sorted(rows)) + "\n", encoding="utf-8")
