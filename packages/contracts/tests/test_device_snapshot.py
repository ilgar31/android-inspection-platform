import json
from importlib.resources import files
from pathlib import Path

import pytest
from inspection_contracts import ContractError, parse_message
from inspection_contracts.device_snapshot import parse_device_snapshot, snapshot_schema
from jsonschema import Draft202012Validator

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/device-snapshot.synthetic.json"


def test_snapshot_schema_is_valid_and_shipped():
    stored = json.loads(
        files("inspection_contracts.v1").joinpath("device-snapshot.schema.json").read_text("utf-8")
    )
    Draft202012Validator.check_schema(stored)
    assert stored == snapshot_schema()
    parsed = parse_device_snapshot(FIXTURE.read_bytes())
    assert parsed.fields.battery_voltage_mv.unit == "millivolts"
    assert parsed.fields.manufacturer.value == "Fixture OEM"


@pytest.mark.parametrize(
    "path,value",
    [
        ("schema_version", "2.0.0"),
        ("status", "PASS"),
        ("status", "PARTIAL"),
        ("status", "INTERRUPTED"),
        ("completed_at", "2026-12-06T09:00:00Z"),
        ("fields.manufacturer.value", None),
        ("fields.manufacturer.evidence", None),
        ("fields.manufacturer.status", "UNKNOWN"),
        ("fields.manufacturer.unit", "bytes"),
        ("fields.api_level.value", True),
        ("fields.api_level.value", "34"),
        ("fields.battery_charge_percent.value", 101),
        ("fields.battery_voltage_mv.value", -1),
        ("fields.data_available_bytes.value", 999999999999),
        ("fields.ram_total_bytes.value", 0),
        ("fields.screen_physical.value.width", 0),
        ("fields.security_patch.value", "2026-02-30"),
        ("fields.manufacturer.observed_at", "2026-12-08T09:00:00Z"),
    ],
)
def test_invalid_snapshot_is_rejected(path, value):
    data = json.loads(FIXTURE.read_text("utf-8"))
    keys = path.split(".")
    target = data
    for key in keys[:-1]:
        target = target[key]
    target[keys[-1]] = value
    with pytest.raises(ContractError, match="^INVALID_DEVICE_SNAPSHOT$"):
        parse_device_snapshot(json.dumps(data).encode())


def test_partial_nullable_and_schema_does_not_change_usb_v1():
    data = json.loads(FIXTURE.read_text("utf-8"))
    data["status"] = "PARTIAL"
    data["fields"]["processor"].update(
        value=None, status="UNKNOWN", evidence=None, reason_code="not_available"
    )
    raw = json.dumps(data).encode()
    assert parse_device_snapshot(raw).fields.processor.value is None
    with pytest.raises(ContractError):
        parse_message(raw)
    data["serial"] = "synthetic-private"
    with pytest.raises(ContractError) as error:
        parse_device_snapshot(json.dumps(data).encode())
    assert "synthetic-private" not in str(error.value)


@pytest.mark.parametrize(
    "raw",
    [b"\xff", b"{", b'{"x":1,"x":2}', b'{"x":NaN}', b" " * 65537],
    ids=["encoding", "syntax", "duplicate", "nan", "size"],
)
def test_snapshot_wire_rejections(raw):
    with pytest.raises(ContractError):
        parse_device_snapshot(raw)
