import json
from importlib.resources import files
from pathlib import Path

import pytest
from inspection_contracts import MAX_MESSAGE_BYTES, ContractError, parse_message
from inspection_contracts.models import FORMAT_CHECKER, message_schema
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "packages/contracts/fixtures"
CASES = json.loads((FIXTURES / "validation-cases.json").read_text("utf-8"))["cases"]
RAW_CASES = json.loads((FIXTURES / "wire-cases.json").read_text("utf-8"))["cases"]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["name"])
def test_shared_cases(case):
    raw = json.dumps(case["message"]).encode("utf-8")
    validator = Draft202012Validator(message_schema(), format_checker=FORMAT_CHECKER)
    assert validator.is_valid(case["message"]) == case["valid"]
    if case["valid"]:
        message = parse_message(raw)
        assert message.model_dump(mode="json") == case["message"]
        assert (
            parse_message(message.model_dump_json().encode()).model_dump() == message.model_dump()
        )
    else:
        with pytest.raises(ContractError, match="^INVALID_MESSAGE$"):
            parse_message(raw)


@pytest.mark.parametrize("case", RAW_CASES, ids=lambda case: case["name"])
def test_wire_rejections(case):
    with pytest.raises(ContractError):
        parse_message(case["raw"].encode("utf-8"))


def test_schema_is_valid_and_matches_models():
    stored = json.loads(
        files("inspection_contracts").joinpath("v1/message.schema.json").read_text("utf-8")
    )
    Draft202012Validator.check_schema(stored)
    assert stored == message_schema(), (
        "Regenerate schema only after reviewing contract compatibility"
    )


def test_bounded_input_and_encoding():
    for raw in [b" " * (MAX_MESSAGE_BYTES + 1), b"\xff", b"[" * 2000]:
        with pytest.raises(ContractError):
            parse_message(raw)


def test_session_and_safe_errors():
    measured = json.dumps(CASES[0]["message"]).encode()
    session = CASES[0]["message"]["session_id"]
    assert parse_message(measured, expected_session_id=session).session_id == session
    with pytest.raises(ContractError, match="^SESSION_MISMATCH$"):
        parse_message(measured, expected_session_id="22222222-2222-4222-8222-222222222222")
    with pytest.raises(ContractError, match="^INVALID_SESSION_CONTEXT$"):
        parse_message(measured, expected_session_id="bad")
    with pytest.raises(ContractError) as error:
        parse_message(b'{"private_value":"sentinel-do-not-echo"}')
    assert "sentinel" not in str(error.value)


def test_unknown_stays_unknown():
    case = next(case for case in CASES if case["name"] == "unknown-null-value")
    payload = parse_message(json.dumps(case["message"]).encode()).payload
    assert payload.status == "UNKNOWN"
    assert payload.measurement.value is None
