# USB/result contract 1.0.0 — MVP-01

Development contract, not a working USB channel. Python models in
`src/inspection_contracts/models.py` produce `v1/message.schema.json` with
`scripts/export-schema.py`. The exported Draft 2020-12 schema ships in the wheel.
Kotlin DTOs/decoder live in the single Android app module. Both implementations
consume the same positive, negative and raw-wire cases in `fixtures/`.
All fixture values are **synthetic test data**, never hardware evidence.

## Envelope and result

One UTF-8 JSON object, at most 65,536 bytes (before future transport framing).
Reject duplicate keys, unknown fields/types/versions, non-finite numbers, quoted
numbers, invalid calendar dates, and invalid identifiers. Integer envelope fields
use integer JSON notation and range 0..2,147,483,647; attempt starts at 1.
Times are UTC `YYYY-MM-DDTHH:MM:SSZ` (whole seconds, no leap seconds).
All nullable fields remain required, explicitly `null` when unavailable.
JSON Schema consumers **must enable date-time format assertion**; Python supplies
an explicit checker rather than silently relying on an optional jsonschema extra.

Every envelope has `protocol_version`, `session_id`, `message_id`, `seq`, `type`,
`test_code`, `attempt`, `timestamp`, `payload`. Session/message IDs are lower-case
UUID strings. MVP-01 implements these types only:

| Type | Payload | test_code / attempt |
| --- | --- | --- |
| HELLO | client_version, nonce, capabilities | both null |
| TEST_RESULT | typed result below | both required |
| ACK | ack_message_id | both null or both present |
| SESSION_COMPLETE | completed / cancelled / error reason | both null |

Result: test_version, status, method, source, source_version, measurement, evidence,
criterion, reason_code. Measurement is a single nullable numeric value plus unit:
percent (0..100), celsius (-50..150), bytes (nonnegative integer, at most 2^53-1).
These are representation bounds, **not safe load limits or health criteria**.
Source/version and evidence reference identify provenance; reference is a safe
technical identifier, not raw system output, customer data or a filesystem path.

MEASURED requires an actual value and provenance. PASS/FAIL additionally require a
versioned test and explicit criterion identifier; contract validity is not proof
that the test or criterion is physically valid. UNKNOWN/SKIPPED/ERROR/UNSUPPORTED
require a reason and a null measurement value. Missing measurement never becomes
PASS. Charge is not SOH; temperature alone does not establish health.

## Session/transport obligations for MVP-04 (not implemented here)

Bind the temporary session/inspection ID to one explicitly selected transport.
Only a session-local loopback endpoint through authorized ADB reverse is allowed.
Check APK identity/signature and negotiated version before accepting measurements.
Use a cryptographically random, single-use, short-lived token bound to that session
and transport, separate from persisted result messages. Never log/export it.
Token delivery, expiry enforcement, nonce/replay handling and the actual listener
remain MVP-04. `expected_session_id` here only checks message attribution; it is
**not authentication**.

ACK identifies the received message; retransmission preserves message_id and is
acknowledged without applying results twice. Reject an old/closed session; seq is
monotonic per sender. A retry of a diagnostic creates a new attempt; duplicate
delivery does not. Lost USB pauses/stops work and requires revalidation of the same
device. Ambiguous identity requires a new session. Cleanup must remain available
without the central network. Runtime enforcement of these rules is not MVP-01.

Additional events from the thematic requirements are reserved, not accepted as
arbitrary payloads now. Extend schema/DTOs/fixtures together and bump protocol
version for incompatible changes. Unknown versions are not guessed.

## PC-side device snapshot 1.0.0 — MVP-03

`device_snapshot.py` and `v1/device-snapshot.schema.json` add a separate ADB scan
document. The USB message schema/protocol above remains unchanged; snapshots are
not accepted as USB messages. No APK communication or token implementation is added.

Envelope: schema_version, random scan_id, collector_version, adb_version, method,
device_ref, started_at/completed_at (UTC), status, error_code, fields. No raw serial,
IMEI, account, filesystem instance IDs or user contents are exported. `device_ref`
is the temporary literal `selected-device`, not a persistent device identity.
Scanning holds serial/transport only in memory and never switches devices on loss.

Each fixed field has value (nullable), AVAILABLE/UNKNOWN/ERROR, explicit unit
(nullable for text), source identifier, observed_at, evidence reference (nullable),
reason_code (nullable). AVAILABLE requires a typed value and evidence. Missing or
invalid readings have null value, no evidence and an explicit reason. Source,
collector version and adb_version describe how the observation was obtained;
evidence.reference identifies the allowlisted read, not an independent hardware test.

Fields: manufacturer/brand/model/model_code, Android/API, firmware/security patch,
reported SoC/platform/ABI, MemTotal, total/available bytes of the filesystem queried
by `df -k /data`, physical/override screen size, charge/temperature/voltage. Storage
and RAM are OS-visible capacity, not advertised hardware configuration. Battery
temperature is converted from tenths of a degree; voltage is in millivolts, charge
is level/scale. No SOH or health verdict is inferred. Numeric bounds are contract
representation limits, not safety or load-test thresholds.

COMPLETE means every field was returned, never PASS. PARTIAL means some fields
are unknown/error (a missing screen override is normal). INTERRUPTED means scan
termination due to disconnect, changed transport, lost authorization or overall
deadline; previously confirmed fields remain, pending/unconfirmed fields are null.
CLI exit codes: 0 for COMPLETE/PARTIAL, 2 for no scan/precondition/contract error,
3 for INTERRUPTED, 130 for operator cancellation. There is no implicit persistence.

Use `parse_device_snapshot()` for authoritative validation, including date/time
ordering, patch calendar validity, exact units, status/value/evidence consistency
and available <= total storage. JSON Schema covers shapes, primitive bounds, units
and per-field availability; cross-field ordering checks also require Python models.
`scripts/export-schema.py` exports both schemas; tests detect schema drift.
`fixtures/device-snapshot.synthetic.json` is test-only. Real redacted evidence is
kept separately under `docs/progress/evidence/mvp-03/` and is never a mock backend.
