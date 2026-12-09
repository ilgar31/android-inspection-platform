"""Export canonical schema after an intentional versioned model change."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packages/contracts/src"))

from inspection_contracts.bridge import bridge_schema  # noqa: E402
from inspection_contracts.core_bridge import core_schema, report_schema  # noqa: E402
from inspection_contracts.device_snapshot import snapshot_schema  # noqa: E402
from inspection_contracts.models import message_schema  # noqa: E402

target = (
    Path(__file__).resolve().parents[1]
    / "packages/contracts/src/inspection_contracts/v1/message.schema.json"
)
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(
    json.dumps(message_schema(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
)
target.with_name("device-snapshot.schema.json").write_text(
    json.dumps(snapshot_schema(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
)
bridge_target = target.parent.parent / "v1_1/message.schema.json"
bridge_target.parent.mkdir(parents=True, exist_ok=True)
bridge_target.write_text(json.dumps(bridge_schema(), indent=2) + "\n", encoding="utf-8")
core_target = target.parent.parent / "v1_2/message.schema.json"
core_target.parent.mkdir(parents=True, exist_ok=True)
core_target.write_text(json.dumps(core_schema(), indent=2) + "\n", encoding="utf-8")
core_target.with_name("session-report.schema.json").write_text(
    json.dumps(report_schema(), indent=2) + "\n", encoding="utf-8"
)
