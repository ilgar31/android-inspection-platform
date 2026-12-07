"""USB bridge 1.1.0; v1.0 message and DeviceSnapshot contracts remain independent."""

import json
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from .models import ContractError, StrictModel, UtcTime, Uuid, _invalid_constant, _unique_object

PROTOCOL = "1.1.0"
FIELDS = (
    "battery.charge",
    "battery.temperature",
    "battery.voltage",
    "battery.charging_state",
    "battery.power_source",
    "battery.present",
    "battery.technology",
)
UNITS = dict(
    zip(
        FIELDS,
        ("percent", "celsius", "millivolts", "state", "state", "boolean", "text"),
        strict=True,
    )
)


class Hello(StrictModel):
    app_version: Literal["0.2.0"]
    android_api: Annotated[int, Field(ge=26, le=999)]
    capabilities: list[Literal["battery.basic"]]


class Empty(StrictModel):
    pass


class Start(StrictModel):
    command: Literal["battery.basic"]


class Heartbeat(StrictModel):
    reply: bool


class Ack(StrictModel):
    ack_message_id: Uuid


class Complete(StrictModel):
    reason: Literal["completed", "cancelled", "error"]


class Error(StrictModel):
    code: Literal["CONSENT_DENIED", "APP_BACKGROUND", "INVALID_MESSAGE", "MEASUREMENT_FAILED"]


class Reading(StrictModel):
    command_message_id: Uuid
    sample_id: Uuid
    test_version: Literal["1.0.0"]
    status: Literal["MEASURED", "UNKNOWN", "ERROR"]
    method: Literal["android_api"]
    source: Literal["android.action_battery_changed"]
    source_version: Literal["1.0.0"]
    android_api: Annotated[int, Field(ge=26, le=999)]
    value: float | bool | str | None
    unit: Literal["percent", "celsius", "millivolts", "state", "boolean", "text"]
    evidence: Literal["android.action_battery_changed"] | None
    reason_code: Literal["not_available", "permission_denied", "failed"] | None


PAYLOADS = {
    "HELLO": Hello,
    "SESSION_START": Empty,
    "SESSION_READY": Empty,
    "TEST_START": Start,
    "TEST_RESULT": Reading,
    "ACK": Ack,
    "HEARTBEAT": Heartbeat,
    "SESSION_COMPLETE": Complete,
    "ERROR": Error,
}


class BridgeMessage(StrictModel):
    protocol_version: Literal["1.1.0"]
    session_id: Uuid
    message_id: Uuid
    seq: Annotated[int, Field(ge=0, le=2147483647)]
    type: Literal[
        "HELLO",
        "SESSION_START",
        "SESSION_READY",
        "TEST_START",
        "TEST_RESULT",
        "ACK",
        "HEARTBEAT",
        "SESSION_COMPLETE",
        "ERROR",
    ]
    test_code: str | None
    attempt: Literal[1] | None
    timestamp: UtcTime
    payload: dict

    @model_validator(mode="after")
    def valid_message(self) -> Self:
        datetime.strptime(self.timestamp, "%Y-%m-%dT%H:%M:%SZ")
        payload = PAYLOADS[self.type].model_validate(self.payload)
        if self.type in {"TEST_START", "TEST_RESULT"}:
            allowed = ("battery.basic",) if self.type == "TEST_START" else FIELDS
            if self.test_code not in allowed or self.attempt != 1:
                raise ValueError("invalid_test")
        elif self.test_code is not None or self.attempt is not None:
            raise ValueError("invalid_control_fields")
        if self.type == "TEST_RESULT":
            reading = payload
            if reading.unit != UNITS[self.test_code]:
                raise ValueError("wrong_unit")
            value = reading.value
            if reading.status != "MEASURED":
                if value is not None or reading.reason_code is None or reading.evidence is not None:
                    raise ValueError("unknown_requires_null")
            else:
                if value is None or reading.reason_code is not None or reading.evidence is None:
                    raise ValueError("measured_requires_evidence")
                if reading.unit in {"percent", "celsius", "millivolts"}:
                    bounds = {"percent": (0, 100), "celsius": (-50, 150), "millivolts": (1, 30000)}
                    low, high = bounds[reading.unit]
                    if type(value) not in (int, float) or not low <= value <= high:
                        raise ValueError("invalid_numeric")
                elif reading.unit == "boolean":
                    if type(value) is not bool:
                        raise ValueError("invalid_boolean")
                elif type(value) is not str or not 1 <= len(value) <= 64 or not value.isprintable():
                    raise ValueError("invalid_text")
                elif self.test_code == "battery.charging_state" and value not in {
                    "charging",
                    "discharging",
                    "not_charging",
                    "full",
                }:
                    raise ValueError("invalid_state")
                elif self.test_code == "battery.power_source" and value not in {
                    "battery",
                    "ac",
                    "usb",
                    "wireless",
                    "dock",
                    "multiple",
                }:
                    raise ValueError("invalid_state")
        return self


def strict_json(raw: bytes, limit: int = 65536) -> dict:
    if not 0 < len(raw) <= limit:
        raise ContractError("INVALID_FRAME")
    try:
        value = json.loads(
            raw.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_invalid_constant
        )
        if not isinstance(value, dict):
            raise ValueError("object_required")
        return value
    except (ValueError, RecursionError, TypeError):
        raise ContractError("INVALID_FRAME") from None


def parse_bridge(raw: bytes) -> BridgeMessage:
    try:
        value = strict_json(raw)
        if value.get("attempt") is not None and type(value["attempt"]) is not int:
            raise ValueError("integer_attempt_required")
        return BridgeMessage.model_validate(value)
    except (ValueError, TypeError, RecursionError):
        raise ContractError("INVALID_BRIDGE_MESSAGE") from None


def bridge_schema() -> dict:
    schema = BridgeMessage.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["$id"] = "urn:android-inspection:usb:1.1.0"
    schema["properties"]["timestamp"]["format"] = "date-time"
    schema["allOf"] = []
    for kind, model in PAYLOADS.items():
        sub = model.model_json_schema()
        schema["allOf"].append(
            {
                "if": {"properties": {"type": {"const": kind}}},
                "then": {"properties": {"payload": sub}},
            }
        )
    return schema
