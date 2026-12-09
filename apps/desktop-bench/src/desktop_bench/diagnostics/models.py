"""Immutable public snapshots; raw device identifiers stay inside the resource owner."""

from dataclasses import dataclass


@dataclass(frozen=True)
class DeviceContext:
    serial: str
    transport_id: int
    android_api: int


@dataclass(frozen=True)
class Snapshot:
    session_id: str
    state: str
    outcome: str | None
    error_code: str | None
    # Encoded immutable values, not mutable model references shared with the UI.
    attempts_json: str
    prompt_json: str | None
    events_json: str
    remaining_s: float
    paused: bool = False
