import copy
import json
from importlib.resources import files
from pathlib import Path

import pytest
from inspection_contracts import ContractError, parse_message
from inspection_contracts.bridge import parse_bridge
from inspection_contracts.core_bridge import (
    AttemptRecord,
    Limits,
    Metric,
    Prompt,
    core_schema,
    parse_core,
    report_schema,
)
from jsonschema import Draft202012Validator, FormatChecker
from pydantic import ValidationError

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/core-cases.json"
CASES = json.loads(FIXTURE.read_text("utf-8"))["cases"]


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_shared_core_cases(case):
    raw = json.dumps(case["message"]).encode()
    if case["valid"]:
        assert parse_core(raw).protocol_version == "1.2.0"
        Draft202012Validator(core_schema(), format_checker=FormatChecker()).validate(
            case["message"]
        )
    else:
        with pytest.raises(ContractError, match="INVALID_CORE_MESSAGE"):
            parse_core(raw)


@pytest.mark.parametrize("parser", [parse_message, parse_bridge])
def test_legacy_rejects_new_contract(parser):
    with pytest.raises(ContractError):
        parser(json.dumps(CASES[0]["message"]).encode())


def test_exported_schemas_match_models():
    for name, function in [
        ("message.schema.json", core_schema),
        ("session-report.schema.json", report_schema),
    ]:
        exported = json.loads(files("inspection_contracts.v1_2").joinpath(name).read_text("utf-8"))
        assert exported == function()
        Draft202012Validator.check_schema(exported)


def test_manual_values_are_not_relabelled_as_api_or_health_pass():
    message = copy.deepcopy(next(c["message"] for c in CASES if c["name"] == "result"))
    p = message["payload"]
    p.update(mode="manual", method="manual", source="operator.reported")
    for m in p["metrics"][1:]:
        m.update(value=None, status="UNKNOWN", evidence=None, reason_code="not_collected_manually")
    parsed = parse_core(json.dumps(message).encode())
    assert parsed.payload["status"] == "MEASURED"
    assert parsed.payload["metrics"][1]["value"] is None
    p["method"] = "android_api"
    p["source"] = "android.action_battery_changed"
    with pytest.raises(ContractError):
        parse_core(json.dumps(message).encode())


@pytest.mark.parametrize(
    "change",
    [
        {"session_s": 901},
        {"session_s": True},
        {"user_s": 0},
        {"cancel_s": 6},
        {"background_s": 31},
        {"consent_s": 61},
        {"test_s": 121},
        {"test_s": "10"},
    ],
)
def test_limits_are_typed_and_bounded(change):
    with pytest.raises(ValidationError):
        Limits(**change)


def test_unknown_does_not_become_zero():
    m = Metric(
        code="memory.total",
        value=None,
        unit="bytes",
        status="UNKNOWN",
        evidence=None,
        reason_code="not_available",
    )
    assert m.model_dump()["value"] is None
    with pytest.raises(ValidationError):
        Metric(**(m.model_dump() | {"value": 0}))


def test_report_cannot_claim_android_confirmation_without_a_result():
    message = next(c["message"] for c in CASES if c["name"] == "result")
    p = message["payload"]
    with pytest.raises(ValidationError):
        AttemptRecord(
            run_id=p["run_id"],
            test_code="battery.basic",
            attempt=1,
            mode="automatic",
            command_message_id=p["command_message_id"],
            state="FINISHED",
            result=None,
            observed_status="MEASURED",
            observed_reason=None,
            confirmed=True,
        )


def test_generic_choice_prompt_is_bounded():
    p = Prompt(
        prompt_id=CASES[0]["message"]["session_id"],
        kind="choice",
        actor="phone",
        label_code="future.module.question",
        choices=["yes", "no"],
    )
    assert p.choices == ["yes", "no"]
    with pytest.raises(ValidationError):
        Prompt(**(p.model_dump() | {"choices": []}))


@pytest.mark.parametrize("raw", [b"{}", b"[]", b'{"seq":0,"seq":0}', b'{"value":NaN}', b"\xff"])
def test_bad_framing_has_only_safe_error(raw):
    with pytest.raises(ContractError, match="^INVALID_CORE_MESSAGE$"):
        parse_core(raw)
