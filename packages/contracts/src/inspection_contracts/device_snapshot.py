"""Additive PC-side ADB snapshot contract. Does not change the USB protocol v1."""

import json
from datetime import datetime
from importlib.resources import files
from typing import Annotated, Literal, Self

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as SchemaError
from pydantic import Field, ValidationError, model_validator

from .models import (
    FORMAT_CHECKER,
    MAX_MESSAGE_BYTES,
    ContractError,
    Evidence,
    Identifier,
    StrictModel,
    UtcTime,
    Uuid,
    Version,
    _invalid_constant,
    _unique_object,
)

Text = Annotated[str, Field(min_length=1, max_length=256, pattern=r"^[^\x00-\x1f\x7f]+$")]
ByteCount = Annotated[int, Field(ge=0, le=9_007_199_254_740_991)]
Reason = Literal[
    "not_available",
    "invalid_data",
    "permission_denied",
    "command_failed",
    "timeout",
    "output_limit",
    "disconnected",
    "transport_changed",
    "scan_timeout",
    "not_run",
    "untrusted_source",
]


class Observation[T](StrictModel):
    value: T | None
    status: Literal["AVAILABLE", "UNKNOWN", "ERROR"]
    unit: Literal["bytes", "percent", "celsius", "millivolts", "pixels"] | None
    source: Identifier
    observed_at: UtcTime
    evidence: Evidence | None
    reason_code: Reason | None

    @model_validator(mode="after")
    def consistent(self) -> Self:
        datetime.strptime(self.observed_at, "%Y-%m-%dT%H:%M:%SZ")
        if self.status == "AVAILABLE":
            if self.value is None or self.evidence is None or self.reason_code is not None:
                raise ValueError("available_requires_value_and_evidence")
        elif self.value is not None or self.reason_code is None or self.evidence is not None:
            raise ValueError("unavailable_requires_null_and_reason")
        return self


class Resolution(StrictModel):
    width: Annotated[int, Field(ge=1, le=32768)]
    height: Annotated[int, Field(ge=1, le=32768)]


class DeviceFields(StrictModel):
    manufacturer: Observation[Text]
    brand: Observation[Text]
    model: Observation[Text]
    model_code: Observation[Text]
    android_version: Observation[Text]
    api_level: Observation[Annotated[int, Field(ge=1, le=999)]]
    firmware_version: Observation[Text]
    security_patch: Observation[Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]]
    processor: Observation[Text]
    cpu_platform: Observation[Text]
    architectures: Observation[Annotated[list[Text], Field(min_length=1, max_length=16)]]
    ram_total_bytes: Observation[Annotated[int, Field(ge=1, le=9_007_199_254_740_991)]]
    data_total_bytes: Observation[Annotated[int, Field(ge=1, le=9_007_199_254_740_991)]]
    data_available_bytes: Observation[ByteCount]
    screen_physical: Observation[Resolution]
    screen_override: Observation[Resolution]
    battery_charge_percent: Observation[Annotated[float, Field(ge=0, le=100)]]
    battery_temperature_c: Observation[Annotated[float, Field(ge=-50, le=150)]]
    battery_voltage_mv: Observation[Annotated[int, Field(ge=1, le=30000)]]


def field_unit(name: str) -> str | None:
    if name.endswith("_bytes"):
        return "bytes"
    if name.startswith("screen_"):
        return "pixels"
    return {
        "battery_charge_percent": "percent",
        "battery_temperature_c": "celsius",
        "battery_voltage_mv": "millivolts",
    }.get(name)


class DeviceSnapshot(StrictModel):
    schema_version: Literal["1.0.0"]
    scan_id: Uuid
    collector_version: Literal["0.1.0"]
    adb_version: Version
    method: Literal["adb"]
    device_ref: Literal["selected-device"]
    started_at: UtcTime
    completed_at: UtcTime
    status: Literal["COMPLETE", "PARTIAL", "INTERRUPTED"]
    error_code: Reason | None
    fields: DeviceFields

    @model_validator(mode="after")
    def consistent(self) -> Self:
        started = datetime.strptime(self.started_at, "%Y-%m-%dT%H:%M:%SZ")
        completed = datetime.strptime(self.completed_at, "%Y-%m-%dT%H:%M:%SZ")
        if completed < started:
            raise ValueError("invalid_interval")
        observations = [getattr(self.fields, name) for name in DeviceFields.model_fields]
        for name in DeviceFields.model_fields:
            item = getattr(self.fields, name)
            if (
                item.unit != field_unit(name)
                or not self.started_at <= item.observed_at <= self.completed_at
            ):
                raise ValueError("invalid_field_metadata")
        if (self.status == "INTERRUPTED") != (self.error_code is not None):
            raise ValueError("invalid_interruption")
        all_available = all(item.status == "AVAILABLE" for item in observations)
        if self.status == "COMPLETE" and not all_available:
            raise ValueError("incomplete_fields")
        if self.status == "PARTIAL" and all_available:
            raise ValueError("invalid_partial")
        patch = self.fields.security_patch.value
        if patch is not None:
            datetime.strptime(patch, "%Y-%m-%d")
        total, available = (
            self.fields.data_total_bytes.value,
            self.fields.data_available_bytes.value,
        )
        if total is not None and available is not None and available > total:
            raise ValueError("invalid_storage_counts")
        return self


def snapshot_schema() -> dict:
    schema = DeviceSnapshot.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["$id"] = "urn:android-inspection:device-snapshot:1.0.0"
    for definition in schema["$defs"].values():
        props = definition.get("properties", {})
        if {"status", "value", "observed_at"} <= props.keys():
            props["observed_at"]["format"] = "date-time"
            definition["allOf"] = [
                {
                    "if": {"properties": {"status": {"const": "AVAILABLE"}}},
                    "then": {
                        "properties": {
                            "value": {"not": {"type": "null"}},
                            "evidence": {"not": {"type": "null"}},
                            "reason_code": {"type": "null"},
                        }
                    },
                    "else": {
                        "properties": {
                            "value": {"type": "null"},
                            "evidence": {"type": "null"},
                            "reason_code": {"not": {"type": "null"}},
                        }
                    },
                }
            ]
    for name in ("started_at", "completed_at"):
        schema["properties"][name]["format"] = "date-time"
    for name, prop in schema["$defs"]["DeviceFields"]["properties"].items():
        prop["allOf"] = [{"properties": {"unit": {"const": field_unit(name)}}}]
    return schema


def parse_device_snapshot(raw: bytes) -> DeviceSnapshot:
    if len(raw) > MAX_MESSAGE_BYTES:
        raise ContractError("MESSAGE_TOO_LARGE")
    try:
        data = json.loads(
            raw.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_invalid_constant
        )
        schema = json.loads(
            files("inspection_contracts.v1")
            .joinpath("device-snapshot.schema.json")
            .read_text("utf-8")
        )
        Draft202012Validator(schema, format_checker=FORMAT_CHECKER).validate(data)
        return DeviceSnapshot.model_validate(data)
    except (ValueError, TypeError, RecursionError, ValidationError, SchemaError):
        raise ContractError("INVALID_DEVICE_SNAPSHOT") from None
