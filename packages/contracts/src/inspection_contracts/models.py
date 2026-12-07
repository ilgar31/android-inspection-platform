"""Strict R1 message types and cross-field rules. All errors are safe codes."""

import json
import re
from datetime import datetime
from importlib.resources import files
from typing import Annotated, Literal, Self

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError as SchemaError
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, model_validator

PROTOCOL_VERSION = "1.0.0"
MAX_MESSAGE_BYTES = 65536
MAX_INTEGER = 2_147_483_647
FORMAT_CHECKER = FormatChecker()


@FORMAT_CHECKER.checks("date-time", raises=ValueError)
def _utc_datetime(value: object) -> bool:
    # Never silently skip dates when jsonschema's optional RFC3339 extra is absent.
    if isinstance(value, str):
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    return True


Identifier = Annotated[str, Field(pattern=r"^[a-z][a-z0-9._-]{0,63}$")]
Uuid = Annotated[
    str, Field(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
]
Version = Annotated[str, Field(pattern=r"^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$")]
UtcTime = Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")]


class ContractError(ValueError):
    """Never includes incoming values, tokens or device identifiers."""


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Measurement(StrictModel):
    value: float | None
    unit: Literal["percent", "celsius", "bytes"]


class Evidence(StrictModel):
    # A safe API/method identifier, never raw personal data or a local file path.
    reference: Identifier


class ResultPayload(StrictModel):
    test_version: Version
    status: Literal["MEASURED", "PASS", "FAIL", "UNKNOWN", "SKIPPED", "ERROR", "UNSUPPORTED"]
    method: Literal["android_api", "adb", "manual", "unavailable"]
    source: Identifier | None
    source_version: Version | None
    measurement: Measurement | None
    evidence: Evidence | None
    criterion: Identifier | None
    reason_code: (
        Literal[
            "not_available", "not_run", "permission_denied", "cancelled", "failed", "not_supported"
        ]
        | None
    )

    @model_validator(mode="after")
    def consistent_result(self) -> Self:
        measured = self.measurement is not None and self.measurement.value is not None
        if self.status in {"MEASURED", "PASS", "FAIL"}:
            if not (measured and self.source and self.source_version and self.evidence):
                raise ValueError("measurement_and_provenance_required")
            if self.method == "unavailable" or self.reason_code is not None:
                raise ValueError("invalid_measured_result")
        elif measured or self.reason_code is None:
            raise ValueError("unmeasured_result_requires_reason_and_null_value")
        if self.status in {"PASS", "FAIL"}:
            if self.criterion is None:
                raise ValueError("criterion_required")
        elif self.criterion is not None:
            raise ValueError("criterion_only_for_verdict")
        if measured:
            value = self.measurement.value
            unit = self.measurement.unit
            if unit == "percent" and not 0 <= value <= 100:
                raise ValueError("percent_out_of_range")
            if unit == "celsius" and not -50 <= value <= 150:
                raise ValueError("temperature_out_of_range")
            if unit == "bytes" and (value < 0 or value > 9_007_199_254_740_991 or value % 1):
                raise ValueError("invalid_byte_count")
        return self


class HelloPayload(StrictModel):
    client_version: Version
    nonce: Uuid
    capabilities: Annotated[list[Identifier], Field(max_length=32)]


class AckPayload(StrictModel):
    ack_message_id: Uuid


class CompletePayload(StrictModel):
    reason: Literal["completed", "cancelled", "error"]


class Envelope(StrictModel):
    protocol_version: Literal["1.0.0"]
    session_id: Uuid
    message_id: Uuid
    seq: Annotated[int, Field(ge=0, le=MAX_INTEGER)]
    test_code: Identifier | None
    attempt: Annotated[int, Field(ge=1, le=MAX_INTEGER)] | None
    timestamp: UtcTime

    @model_validator(mode="after")
    def valid_time(self) -> Self:
        datetime.strptime(self.timestamp, "%Y-%m-%dT%H:%M:%SZ")
        return self


class ResultMessage(Envelope):
    type: Literal["TEST_RESULT"]
    test_code: Identifier
    attempt: Annotated[int, Field(ge=1, le=MAX_INTEGER)]
    payload: ResultPayload


class HelloMessage(Envelope):
    type: Literal["HELLO"]
    test_code: None
    attempt: None
    payload: HelloPayload


class AckMessage(Envelope):
    type: Literal["ACK"]
    payload: AckPayload

    @model_validator(mode="after")
    def paired_test_fields(self) -> Self:
        if (self.test_code is None) != (self.attempt is None):
            raise ValueError("test_fields_must_be_paired")
        return self


class CompleteMessage(Envelope):
    type: Literal["SESSION_COMPLETE"]
    test_code: None
    attempt: None
    payload: CompletePayload


Message = Annotated[
    ResultMessage | HelloMessage | AckMessage | CompleteMessage, Field(discriminator="type")
]
ADAPTER = TypeAdapter(Message)


def message_schema() -> dict:
    """Schema includes structural and cross-field result constraints."""
    schema = ADAPTER.json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["$id"] = "urn:android-inspection:usb:1.0.0"
    measurement = schema["$defs"]["Measurement"]
    measurement["allOf"] = [
        {"if": {"properties": {"unit": {"const": unit}}}, "then": {"properties": {"value": limits}}}
        for unit, limits in [
            ("percent", {"minimum": 0, "maximum": 100}),
            ("celsius", {"minimum": -50, "maximum": 150}),
            ("bytes", {"minimum": 0, "maximum": 9_007_199_254_740_991, "multipleOf": 1}),
        ]
    ]
    nonnull = {"not": {"type": "null"}}
    has_value = {"type": "object", "properties": {"value": {"type": "number"}}}
    payload = schema["$defs"]["ResultPayload"]
    payload["allOf"] = [
        {
            "if": {"properties": {"status": {"enum": ["MEASURED", "PASS", "FAIL"]}}},
            "then": {
                "properties": {
                    "measurement": has_value,
                    "source": nonnull,
                    "source_version": nonnull,
                    "evidence": nonnull,
                    "method": {"not": {"const": "unavailable"}},
                    "reason_code": {"type": "null"},
                }
            },
            "else": {
                "properties": {
                    "measurement": {
                        "anyOf": [
                            {"type": "null"},
                            {"type": "object", "properties": {"value": {"type": "null"}}},
                        ]
                    },
                    "reason_code": nonnull,
                }
            },
        },
        {
            "if": {"properties": {"status": {"enum": ["PASS", "FAIL"]}}},
            "then": {"properties": {"criterion": nonnull}},
            "else": {"properties": {"criterion": {"type": "null"}}},
        },
    ]
    schema["$defs"]["AckMessage"]["allOf"] = [
        {
            "oneOf": [
                {"properties": {"test_code": {"type": "null"}, "attempt": {"type": "null"}}},
                {"properties": {"test_code": {"type": "string"}, "attempt": {"type": "integer"}}},
            ]
        }
    ]
    for definition in schema["$defs"].values():
        if "timestamp" in definition.get("properties", {}):
            definition["properties"]["timestamp"]["format"] = "date-time"
    return schema


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("DUPLICATE_KEY")
        result[key] = value
    return result


def _invalid_constant(value: str) -> None:
    raise ContractError("INVALID_MESSAGE")


def parse_message(raw: bytes, *, expected_session_id: str | None = None) -> Message:
    """Validate one bounded UTF-8 JSON object; no transport or token handling."""
    if len(raw) > MAX_MESSAGE_BYTES:
        raise ContractError("MESSAGE_TOO_LARGE")
    try:
        data = json.loads(
            raw.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_invalid_constant
        )
        # Reject Python's permissive JSON constants and bool-as-number before modelling.
        schema = json.loads(
            files("inspection_contracts").joinpath("v1/message.schema.json").read_text("utf-8")
        )
        Draft202012Validator(schema, format_checker=FORMAT_CHECKER).validate(data)
        message = ADAPTER.validate_python(data)
    except ContractError:
        raise
    except (ValueError, TypeError, RecursionError, ValidationError, SchemaError):
        raise ContractError("INVALID_MESSAGE") from None
    if expected_session_id is not None:
        if not re.fullmatch(
            r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", expected_session_id
        ):
            raise ContractError("INVALID_SESSION_CONTEXT")
        if message.session_id != expected_session_id:
            raise ContractError("SESSION_MISMATCH")
    return message
