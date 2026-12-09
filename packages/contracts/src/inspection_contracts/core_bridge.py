"""USB 1.2: bounded, versioned multi-test messages. Legacy schemas are independent."""

from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import ConfigDict, Field, model_validator

from .bridge import strict_json
from .models import ContractError, Identifier, StrictModel, UtcTime, Uuid

PROTOCOL = "1.2.0"
Status = Literal[
    "MEASURED",
    "PASS",
    "FAIL",
    "ERROR",
    "SKIPPED",
    "UNSUPPORTED",
    "UNKNOWN",
    "CANCELLED",
    "INTERRUPTED",
]
Mode = Literal["automatic", "manual", "interactive"]
Reason = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")]
ErrorCode = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{0,63}$")]


class Limits(StrictModel):
    model_config = ConfigDict(frozen=True)
    session_s: Annotated[int, Field(ge=1, le=900)] = 900
    consent_s: Annotated[int, Field(ge=1, le=60)] = 60
    test_s: Annotated[int, Field(ge=1, le=120)] = 10
    user_s: Annotated[int, Field(ge=1, le=300)] = 120
    background_s: Annotated[int, Field(ge=1, le=30)] = 30
    cancel_s: Annotated[int, Field(ge=1, le=5)] = 5


class Descriptor(StrictModel):
    code: Identifier
    version: Literal["1.0.0"]
    modes: Annotated[list[Mode], Field(min_length=1, max_length=3)]
    result_schema: Identifier
    min_api: Annotated[int, Field(ge=26, le=999)] = 26
    permissions: Annotated[list[Identifier], Field(max_length=8)] = Field(default_factory=list)


DESCRIPTORS = (
    Descriptor(
        code="battery.basic",
        version="1.0.0",
        modes=["automatic", "manual"],
        result_schema="battery.basic.v1",
    ),
    Descriptor(
        code="memory.basic",
        version="1.0.0",
        modes=["automatic", "interactive"],
        result_schema="memory.basic.v1",
    ),
)
TESTS = {item.code: item for item in DESCRIPTORS}
METRICS = {
    "battery.basic": {
        "battery.charge": ("percent", 0, 100),
        "battery.temperature": ("celsius", -50, 150),
        "battery.voltage": ("millivolts", 1, 30000),
        "battery.charging_state": ("state", "charging", "discharging", "not_charging", "full"),
        "battery.power_source": ("state", "battery", "ac", "usb", "wireless", "dock", "multiple"),
        "battery.present": ("boolean",),
        "battery.technology": ("text",),
    },
    "memory.basic": {
        "memory.total": ("bytes", 0, 2**53 - 1),
        "memory.available": ("bytes", 0, 2**53 - 1),
        "memory.threshold": ("bytes", 0, 2**53 - 1),
        "memory.low": ("boolean",),
    },
}


class Metric(StrictModel):
    code: Identifier
    value: int | float | bool | Annotated[str, Field(min_length=1, max_length=64)] | None
    unit: Literal["percent", "celsius", "millivolts", "bytes", "state", "boolean", "text"]
    status: Literal["MEASURED", "UNKNOWN", "ERROR", "UNSUPPORTED"]
    evidence: Identifier | None
    reason_code: Reason | None

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.status == "MEASURED":
            if self.value is None or self.evidence is None or self.reason_code is not None:
                raise ValueError("measured_requires_value")
            if isinstance(self.value, str) and not self.value.isprintable():
                raise ValueError("invalid_text")
        elif self.value is not None or self.evidence is not None or self.reason_code is None:
            raise ValueError("missing_requires_reason")
        return self


class Prompt(StrictModel):
    prompt_id: Uuid
    kind: Literal["number", "confirm", "choice", "permission"]
    actor: Literal["phone", "desktop", "android_system"]
    label_code: Identifier
    permission: Identifier | None = None
    choices: Annotated[list[Identifier], Field(max_length=8)] = Field(default_factory=list)
    minimum: Annotated[float, Field(ge=-1000000, le=1000000)] = 0.0
    maximum: Annotated[float, Field(ge=-1000000, le=1000000)] = 100.0

    @model_validator(mode="after")
    def valid_choices(self) -> Self:
        if self.minimum > self.maximum or len(set(self.choices)) != len(self.choices):
            raise ValueError("invalid_prompt_bounds")
        if (self.kind == "choice") != bool(self.choices):
            raise ValueError("choice_options_required")
        return self


class Hello(StrictModel):
    app_version: Literal["0.3.0"]
    android_api: Annotated[int, Field(ge=26, le=999)]
    tests: Annotated[list[Descriptor], Field(min_length=1, max_length=32)]


class SessionStart(StrictModel):
    tests: Annotated[list[Identifier], Field(min_length=1, max_length=32)]
    limits: Limits

    @model_validator(mode="after")
    def unique(self) -> Self:
        if len(set(self.tests)) != len(self.tests):
            raise ValueError("duplicate_scope")
        return self


class Ready(StrictModel):
    consent_id: Uuid
    tests: Annotated[list[Identifier], Field(min_length=1, max_length=32)]


class Start(StrictModel):
    run_id: Uuid
    test_version: Literal["1.0.0"]
    mode: Mode
    parameters: dict = Field(default_factory=dict, max_length=0)

    @model_validator(mode="after")
    def bounded_parameters(self) -> Self:
        if self.parameters:
            raise ValueError("no_parameters_for_current_modules")
        return self


class Correlated(StrictModel):
    run_id: Uuid
    command_message_id: Uuid


class Event(Correlated):
    event: Literal[
        "STARTED",
        "PROGRESS",
        "OBSERVATION",
        "WAITING_USER",
        "WAITING_PERMISSION",
        "PAUSED",
        "RESUMED",
        "CANCELLING",
    ]
    progress: Annotated[int, Field(ge=0, le=100)] | None = None
    prompt: Prompt | None = None
    observations: Annotated[list[Metric], Field(max_length=32)] = Field(default_factory=list)

    @model_validator(mode="after")
    def valid_prompt(self) -> Self:
        if (self.event in {"WAITING_USER", "WAITING_PERMISSION"}) != (self.prompt is not None):
            raise ValueError("prompt_state_mismatch")
        if self.event != "OBSERVATION" and self.observations:
            raise ValueError("unexpected_observations")
        return self


class Action(Correlated):
    prompt_id: Uuid
    actor: Literal["phone", "desktop", "android_system"]
    value: int | float | bool | Identifier


class Cancel(Correlated):
    reason: Reason


class Skip(Start):
    reason: Reason


class Result(Correlated):
    test_version: Literal["1.0.0"]
    mode: Mode
    status: Status
    method: Literal["android_api", "manual", "unavailable"]
    source: Identifier | None
    source_version: Literal["1.0.0"]
    criterion_id: Identifier | None
    sample_id: Uuid | None
    metrics: Annotated[list[Metric], Field(max_length=32)]
    reason_code: Reason | None
    elapsed_ms: Annotated[int, Field(ge=0, le=900000)]

    @model_validator(mode="after")
    def valid_result(self) -> Self:
        measured = [m for m in self.metrics if m.status == "MEASURED"]
        if len({m.code for m in self.metrics}) != len(self.metrics):
            raise ValueError("duplicate_metrics")
        if measured and (self.sample_id is None or self.source is None):
            raise ValueError("missing_provenance")
        if self.status in {"MEASURED", "PASS", "FAIL"}:
            if not measured or self.reason_code is not None:
                raise ValueError("missing_measurement")
        elif self.reason_code is None:
            raise ValueError("missing_reason")
        if self.status in {"PASS", "FAIL"} and self.criterion_id is None:
            raise ValueError("missing_criterion")
        if self.status not in {"PASS", "FAIL"} and self.criterion_id is not None:
            raise ValueError("unexpected_criterion")
        if self.method == "manual" and (
            self.mode != "manual" or self.source != "operator.reported"
        ):
            raise ValueError("manual_provenance")
        if measured and self.method == "unavailable":
            raise ValueError("unavailable_has_measurements")
        if measured and self.mode == "manual" and self.method != "manual":
            raise ValueError("manual_requires_manual_source")
        return self


class SessionEvent(StrictModel):
    state: Literal["PAUSED", "READY"]
    reason: Reason


class ReasonPayload(StrictModel):
    reason: Reason


class Rejected(StrictModel):
    command_message_id: Uuid
    run_id: Uuid | None
    code: ErrorCode


class Ack(StrictModel):
    ack_message_id: Uuid


class Heartbeat(StrictModel):
    reply: bool


class Error(StrictModel):
    code: ErrorCode


PAYLOADS = {
    "HELLO": Hello,
    "SESSION_START": SessionStart,
    "SESSION_READY": Ready,
    "TEST_START": Start,
    "TEST_EVENT": Event,
    "ACTION_RESPONSE": Action,
    "TEST_CANCEL": Cancel,
    "TEST_SKIP": Skip,
    "TEST_RESULT": Result,
    "SESSION_EVENT": SessionEvent,
    "SESSION_CANCEL": ReasonPayload,
    "SESSION_COMPLETE": ReasonPayload,
    "COMMAND_REJECTED": Rejected,
    "ACK": Ack,
    "HEARTBEAT": Heartbeat,
    "ERROR": Error,
}
ATTEMPT_TYPES = {
    "TEST_START",
    "TEST_EVENT",
    "ACTION_RESPONSE",
    "TEST_CANCEL",
    "TEST_SKIP",
    "TEST_RESULT",
}


def validate_metrics(code: str, metrics: list[Metric]):
    definition = METRICS.get(code)
    if definition is None:
        raise ValueError("unsupported_schema")
    for metric in metrics:
        spec = definition.get(metric.code)
        if spec is None or metric.unit != spec[0]:
            raise ValueError("metric_schema_mismatch")
        value = metric.value
        if value is None:
            continue
        unit = metric.unit
        if unit in {"percent", "celsius", "millivolts", "bytes"}:
            if type(value) not in (int, float) or not spec[1] <= value <= spec[2]:
                raise ValueError("numeric_bounds")
            if unit == "bytes" and type(value) is not int:
                raise ValueError("integer_bytes_required")
        elif unit == "boolean" and type(value) is not bool:
            raise ValueError("boolean_required")
        elif unit in {"text", "state"}:
            if type(value) is not str or (unit == "state" and value not in spec[1:]):
                raise ValueError("invalid_state")
    values = {m.code: m.value for m in metrics}
    total, available = values.get("memory.total"), values.get("memory.available")
    if total is not None and available is not None and available > total:
        raise ValueError("available_exceeds_total")


class CoreMessage(StrictModel):
    protocol_version: Literal["1.2.0"]
    session_id: Uuid
    message_id: Uuid
    seq: Annotated[int, Field(ge=0, le=2147483647)]
    type: Literal[
        "HELLO",
        "SESSION_START",
        "SESSION_READY",
        "TEST_START",
        "TEST_EVENT",
        "ACTION_RESPONSE",
        "TEST_CANCEL",
        "TEST_SKIP",
        "TEST_RESULT",
        "SESSION_EVENT",
        "SESSION_CANCEL",
        "SESSION_COMPLETE",
        "COMMAND_REJECTED",
        "ACK",
        "HEARTBEAT",
        "ERROR",
    ]
    test_code: Identifier | None
    attempt: Annotated[int, Field(ge=1, le=10)] | None
    timestamp: UtcTime
    payload: dict

    @model_validator(mode="after")
    def valid_message(self) -> Self:
        datetime.strptime(self.timestamp, "%Y-%m-%dT%H:%M:%SZ")
        body = PAYLOADS[self.type].model_validate(self.payload)
        if self.type in ATTEMPT_TYPES:
            if self.test_code is None or self.attempt is None:
                raise ValueError("missing_attempt")
        elif self.test_code is not None or self.attempt is not None:
            raise ValueError("unexpected_attempt")
        if self.type in {"TEST_START", "TEST_SKIP"}:
            descriptor = TESTS.get(self.test_code)
            if descriptor is None or body.mode not in descriptor.modes:
                raise ValueError("unsupported_mode")
        if self.type == "TEST_RESULT":
            validate_metrics(self.test_code, body.metrics)
            if body.status in {"MEASURED", "PASS", "FAIL"} and {
                m.code for m in body.metrics
            } != set(METRICS[self.test_code]):
                raise ValueError("missing_metric_status")
            if body.method == "android_api" and body.source != {
                "battery.basic": "android.action_battery_changed",
                "memory.basic": "android.activity_manager",
            }.get(self.test_code):
                raise ValueError("wrong_source")
            if body.mode == "manual" and any(
                m.status == "MEASURED" and m.code != "battery.charge" for m in body.metrics
            ):
                raise ValueError("manual_scope")
        if self.type == "TEST_EVENT":
            validate_metrics(self.test_code, body.observations)
        if self.type == "HELLO" and len({d.code for d in body.tests}) != len(body.tests):
            raise ValueError("duplicate_descriptors")
        return self


def parse_core(raw: bytes) -> CoreMessage:
    try:
        return CoreMessage.model_validate(strict_json(raw))
    except (ValueError, TypeError, RecursionError):
        raise ContractError("INVALID_CORE_MESSAGE") from None


def core_schema():
    schema = CoreMessage.model_json_schema()
    schema.update(
        {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": "urn:android-inspection:usb:1.2.0",
        }
    )
    schema["properties"]["timestamp"]["format"] = "date-time"
    schema["allOf"] = []
    for kind, model in PAYLOADS.items():
        sub = model.model_json_schema()
        schema.setdefault("$defs", {}).update(sub.pop("$defs", {}))
        schema["allOf"].append(
            {
                "if": {"properties": {"type": {"const": kind}}},
                "then": {"properties": {"payload": sub}},
            }
        )
    return schema


class AttemptRecord(StrictModel):
    run_id: Uuid
    test_code: Identifier
    attempt: Annotated[int, Field(ge=1, le=10)]
    mode: Mode
    command_message_id: Uuid
    state: Literal[
        "QUEUED",
        "RUNNING",
        "AWAITING_USER",
        "AWAITING_PERMISSION",
        "PAUSED",
        "CANCELLING",
        "FINISHED",
    ]
    result: Result | None
    observed_status: Status | None
    observed_reason: Reason | None
    confirmed: bool

    @model_validator(mode="after")
    def valid_authority(self) -> Self:
        if self.confirmed != (self.result is not None):
            raise ValueError("result_authority_mismatch")
        if self.result is not None:
            if (
                self.result.run_id,
                self.result.command_message_id,
                self.result.mode,
                self.result.status,
                self.result.reason_code,
            ) != (
                self.run_id,
                self.command_message_id,
                self.mode,
                self.observed_status,
                self.observed_reason,
            ):
                raise ValueError("record_attribution")
            if self.state != "FINISHED":
                raise ValueError("terminal_result_state")
        return self


class CoreReport(StrictModel):
    schema_version: Literal["1.2.0"] = "1.2.0"
    protocol_version: Literal["1.2.0"] = "1.2.0"
    session_id: Uuid
    device_ref: Literal["selected-device"] = "selected-device"
    android_api: Annotated[int, Field(ge=26, le=999)] | None = None
    apk_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None
    status: Literal["COMPLETE", "PARTIAL", "CANCELLED", "INTERRUPTED", "ERROR"]
    error_code: ErrorCode | None
    attempts: Annotated[list[AttemptRecord], Field(max_length=64)]
    cleanup: dict
    transport: dict = Field(default_factory=dict)
    events: Annotated[list[CoreMessage], Field(max_length=1024)] = Field(default_factory=list)


def report_schema():
    schema = CoreReport.model_json_schema()
    schema.update(
        {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": "urn:android-inspection:session-report:1.2.0",
        }
    )
    return schema
