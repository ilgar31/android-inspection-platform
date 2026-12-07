"""One temporary read-only scan; no persistence, APK, IMEI or diagnostic verdicts."""

import time
from datetime import UTC, datetime
from uuid import uuid4

from inspection_contracts.device_snapshot import DeviceFields, DeviceSnapshot, field_unit

from . import parsers
from .client import PROPERTIES, READ_COMMANDS, AdbClient
from .process import AdbError

GROUPS = {name: (name,) for name in PROPERTIES} | {
    "ram": ("ram_total_bytes",),
    "storage": ("data_total_bytes", "data_available_bytes"),
    "screen": ("screen_physical", "screen_override"),
    "battery": ("battery_charge_percent", "battery_temperature_c", "battery_voltage_mv"),
}
SOURCES = {name: "adb.getprop." + prop for name, prop in PROPERTIES.items()} | {
    "ram": "adb.proc.meminfo",
    "storage": "adb.df.data",
    "screen": "adb.wm.size",
    "battery": "adb.dumpsys.battery",
}
REASONS = {
    "ADB_TIMEOUT": "timeout",
    "ADB_OUTPUT_LIMIT": "output_limit",
    "ADB_PERMISSION_DENIED": "permission_denied",
    "ADB_INVALID_OUTPUT": "invalid_data",
    "DEVICE_NOT_FOUND": "disconnected",
    "DEVICE_CHANGED": "transport_changed",
    "DEVICE_UNAUTHORIZED": "permission_denied",
    "DEVICE_OFFLINE": "disconnected",
    "DEVICE_UNSUPPORTED_STATE": "disconnected",
    "SCAN_TIMEOUT": "scan_timeout",
}


def scan_device(
    client: AdbClient, serial: str | None = None, *, scan_timeout: float = 60, clock=time.monotonic
) -> DeviceSnapshot:
    if not 0 < scan_timeout <= 300:
        raise ValueError("scan timeout must be in (0, 300]")
    version = client.version()
    target = client.select(serial)
    deadline = clock() + scan_timeout
    started = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    last_stamp = started

    def stamp():
        nonlocal last_stamp
        last_stamp = max(last_stamp, datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
        return last_stamp

    def remaining():
        duration = deadline - clock()
        if duration <= 0:
            raise AdbError("SCAN_TIMEOUT")
        return duration

    def item(name, source, value=None, reason="not_run", error=False):
        return {
            "value": value,
            "status": "AVAILABLE" if value is not None else "ERROR" if error else "UNKNOWN",
            "unit": field_unit(name),
            "source": source,
            "observed_at": stamp(),
            "evidence": {"reference": source} if value is not None else None,
            "reason_code": None if value is not None else reason,
        }

    observations = {
        name: item(name, SOURCES[group]) for group, names in GROUPS.items() for name in names
    }
    interruption = None
    for group in READ_COMMANDS:
        try:
            client.assert_same(target, remaining())
        except AdbError as error:
            interruption = REASONS.get(error.code, "command_failed")
            break
        command_error = None
        try:
            raw = client.read(target, group, remaining())
        except AdbError as error:
            command_error = error
            raw = ""
        # A read is only attributable after the same transport is revalidated.
        try:
            client.assert_same(target, remaining())
        except AdbError as error:
            interruption = REASONS.get(error.code, "command_failed")
            break
        if command_error is not None:
            reason = REASONS.get(command_error.code, "command_failed")
            for name in GROUPS[group]:
                observations[name] = item(name, SOURCES[group], reason=reason, error=True)
            if command_error.code in {
                "DEVICE_NOT_FOUND",
                "DEVICE_CHANGED",
                "DEVICE_UNAUTHORIZED",
                "DEVICE_OFFLINE",
                "SCAN_TIMEOUT",
            }:
                interruption = reason
                break
            continue
        reason = None
        if group in PROPERTIES:
            values = {group: parsers.property_value(group, raw)}
        elif group == "ram":
            values = {"ram_total_bytes": parsers.mem_total(raw)}
        elif group == "storage":
            values = dict(zip(GROUPS[group], parsers.storage(raw), strict=True))
        elif group == "screen":
            values = dict(zip(GROUPS[group], parsers.screen(raw), strict=True))
        else:
            values, reason = parsers.battery(raw)
        for name, value in values.items():
            observations[name] = item(
                name,
                SOURCES[group],
                value,
                reason
                or ("not_available" if not raw.strip() or group == "screen" else "invalid_data"),
            )
    if interruption:
        for name, observation in observations.items():
            if observation["reason_code"] == "not_run":
                observations[name] = item(
                    name, observation["source"], reason=interruption, error=True
                )
    status = (
        "INTERRUPTED"
        if interruption
        else "COMPLETE"
        if all(observation["status"] == "AVAILABLE" for observation in observations.values())
        else "PARTIAL"
    )
    return DeviceSnapshot(
        schema_version="1.0.0",
        scan_id=str(uuid4()),
        collector_version="0.1.0",
        adb_version=version,
        method="adb",
        device_ref="selected-device",
        started_at=started,
        completed_at=stamp(),
        status=status,
        error_code=interruption,
        fields=DeviceFields.model_validate(observations),
    )
