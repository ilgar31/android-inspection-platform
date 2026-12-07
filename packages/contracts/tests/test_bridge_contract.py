import json
from importlib.resources import files
from pathlib import Path

import pytest
from inspection_contracts.bridge import bridge_schema, parse_bridge
from inspection_contracts.models import ContractError, parse_message
from jsonschema import Draft202012Validator

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CASES = json.loads((FIXTURES / "bridge-cases.json").read_text("utf-8"))["cases"]


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_bridge_shared_cases(case):
    raw = json.dumps(case["message"]).encode()
    if case["valid"]:
        assert parse_bridge(raw).model_dump() == case["message"]
        with pytest.raises(ContractError):
            parse_message(raw)
    else:
        with pytest.raises(ContractError):
            parse_bridge(raw)


def test_bridge_schema_export():
    schema = json.loads(
        files("inspection_contracts.v1_1").joinpath("message.schema.json").read_text("utf-8")
    )
    Draft202012Validator.check_schema(schema)
    assert schema == bridge_schema()


@pytest.mark.parametrize(
    "raw",
    [b"\xff", b"{}", b'{"seq":1,"seq":2}', b'{"x":NaN}', b" " * 65537],
    ids=["utf8", "empty", "duplicate", "nan", "size"],
)
def test_bridge_wire_rejections(raw):
    with pytest.raises(ContractError):
        parse_bridge(raw)
