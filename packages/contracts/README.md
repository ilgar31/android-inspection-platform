# USB/result contract 1.0.0 — MVP-01

> Documentation v1.4 context: R2 is authorized by Ilgar on 2026-12-08; no customer
> acceptance or joint R1+R2 review has occurred. The implemented v1.0/v1.1 behavior
> below is preserved. R2-ARCH-01 will first test a release bootstrap on a real Pixel;
> ContentProvider is a candidate, not an accepted implementation. Future extensions
> require a new version and an explicit compatibility matrix; no v1.2 schema is
> implemented by this documentation change. See [R2 plan](../../docs/stages/R2_ARCH_01.md).


Historical v1.0 remains supported by its validator/fixtures. Working APK sessions
use the additive **1.1.0** bridge described below; v1.0 does not silently accept v1.1.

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

## Working APK bridge 1.1.0 — MVP-04

Models: `inspection_contracts/bridge.py`, Kotlin `BridgeContracts.kt`; exported
schema: `v1_1/message.schema.json`. Python `parse_bridge` and Kotlin decode are
authoritative for cross-field semantics (unit/test/value/provenance association).
The schema describes message/payload shapes; it does not replace state-machine
and cross-field validation. Old v1.0 schemas and fixtures are unchanged.

### Framing and messages

One compact UTF-8 JSON object per frame: 4-byte unsigned big-endian length,
then 1..65,536 bytes. Reject bad encoding, duplicate keys, non-finite numbers,
unknown fields/types/versions and excessive nesting. Fragmented reads retain the
partial header/body; EOF is connection loss. Length is checked before allocation.
Times are UTC whole seconds. Session/message IDs are lower-case UUIDs.
`seq` is monotonic per sender; `attempt` is exactly integer 1 for the one basic test,
null for control messages. Unknown versions fail closed, without downgrade.

| Type | Direction | Payload / action |
| --- | --- | --- |
| HELLO | APK → PC | app_version=0.2.0, android_api, capabilities=[battery.basic] |
| SESSION_START | PC → APK | empty; starts consent waiting, not measurement |
| SESSION_READY | APK → PC | empty; owner has pressed the visible consent button |
| TEST_START | PC → APK | battery.basic, attempt 1; one API sample only |
| TEST_RESULT | APK → PC | seven readings, linked to command_message_id/sample_id |
| ACK | both | ack_message_id; ACK/heartbeat are not themselves ACKed |
| HEARTBEAT | both | reply=false ping, reply=true response |
| SESSION_COMPLETE | PC → APK | completed/cancelled/error; APK ACKs and closes |
| ERROR | APK → PC | CONSENT_DENIED, APP_BACKGROUND, INVALID_MESSAGE or MEASUREMENT_FAILED |

Results: battery.charge (percent), battery.temperature (celsius), battery.voltage
(millivolts), battery.charging_state (enum), battery.power_source (enum),
battery.present (boolean), battery.technology (bounded text). One snapshot produces
seven results, including explicit UNKNOWN/null for unavailable fields. All results
must match the pending command, attempt, one sample_id and negotiated session/API.
Source is `android.action_battery_changed`, method android_api, test/source adapter
version 1.0.0. MEASURED requires an actual value and evidence reference; UNKNOWN/ERROR
requires null, no evidence and a reason. No PASS/health interpretation or ADB fallback.

Pending non-heartbeat/non-ACK messages may be retransmitted twice after 2 seconds,
preserving all fields/message_id. Identical duplicate IDs are ACKed but not applied
twice; changed content with the same ID is rejected. Unknown lower seq is rejected.
Deduplication is bounded to 256 messages/session. APK permits one TEST_START;
a repeated transport delivery is deduplicated, a different second command is refused.

### Bootstrap and authentication

Bench checks the independently pinned APK certificate/package before creating a
session, and binds its listener exclusively to 127.0.0.1. A separate randomized
phone port is mapped only on the chosen transport, using reverse --no-rebind.
An existing mapping is not overwritten. There is no LAN listener or central API.

Bootstrap: protocol_version, session_id, phone port, random 32-byte token. It is
written via bounded stdin/run-as to the private files directory of our verified
debuggable package, mode 0600, then atomically renamed. APK reads/deletes the file.
The token is never put in launch extras, command arguments, output, receipt or
diagnostic results. This bootstrap requires a debug APK; release deployment needs
a separately agreed mechanism and signing key. No root/bypass.

Pre-auth frames are separate from diagnostic messages:

1. AUTH_INIT: protocol_version, session_id, fresh 32-byte hex client_nonce.
2. AUTH_CHALLENGE: fresh server_nonce and server proof.
3. AUTH_PROOF: client proof.
4. AUTH_OK: only after successful proof; token becomes used and cannot reconnect.

Proof is HMAC-SHA256 with the token as key, lowercase hex output, ASCII input:
`role|1.1.0|session_id|client_nonce|server_nonce`, role `server` or `client`.
Constant-time proof comparison; shared synthetic golden vectors test Python/Kotlin.
Token expires on PC monotonic clock after 60 seconds; each handshake read is bounded
to 5 seconds, at most three candidate connections. After authentication listener
closes; only that socket can carry results. This is peer authentication on local
USB/loopback, not encryption of the battery payload.

### Loss, lifecycle and cleanup

PC checks the selected transport/serial/model/product before operations and at
least once a second during the exchange; Android API level is checked again in HELLO.
Serial is in process memory/private cleanup receipt only, not the result report.
Both peers heartbeat every 2 seconds; 8 seconds without valid traffic terminates
work. Consent wait is 60 seconds; APK session is bounded to 120 seconds. App onStop
closes the socket, no foreground/background service is started. Lost USB invalidates
the ticket and session. No automatic reconnect/resume or switch to another phone;
a new run creates a new UUID/token after cleanup.

`session.py` closes owned sockets in finally; removes only the owned reverse mapping
and an independently reverified own package. Failed cleanup is PENDING. A private,
cleanup-only receipt and per-device lock survive PC/USB failure. They contain no
token or results, stay outside Git, and must match expected device, package, pinned
certificate and lock before deletion is attempted. Successful cleanup removes both.
APK cannot uninstall itself if USB is lost: owner reconnects the same device and
runs the explicit cleanup command. Never claim removal while the device is absent.

Reports contain only technical values and session/command metadata.
`bridge-cases.json` and `bridge-auth.synthetic.json` are synthetic test fixtures,
not real tokens or hardware evidence. Real physical reports are separately stored
under `docs/progress/evidence/mvp-04/`.

## Core USB 1.2.0 (R2-CORE-01)

`core_bridge.py` and `v1_2/` add a separate strict contract; v1.0/v1.1 remain intact.
Core APK 0.3.0 negotiates descriptors and explicit scope after signed bootstrap and
mutual authentication. No downgrade. Generic TEST_START/SKIP/CANCEL, TEST_EVENT,
ACTION_RESPONSE and TEST_RESULT use session/run/test/attempt/command correlation.
Retry is a new run/sample, delivery retry is not a new attempt. PC allocates runs;
Android confirms consent, execution, phone actions and results. ACK is delivery only.

Result status is independent of execution state. MEASURED is observation, PASS/FAIL
require a criterion. Missing data remains null with reason. Manual values use
operator.reported; passive MemoryInfo is not a physical RAM integrity test.
Unconfirmed interruption retains result=null. Confirmed history is immutable.

Limits use monotonic deadlines: session <=900s, consent <=60s, execution <=120s,
user <=300s, background <=30s, cancel <=5s. No heartbeat/action extends the session.
USB loss forbids reconnect/resume: cleanup the same device then authorize a new run.
Bounds: 64 attempts/session, 10/test, 8192 frames/direction, rolling dedup 512,
32 pending ACK, 1024 retained events. Generic prompt supports number/confirm/choice
and permission coordination; current battery/RAM modules need no permissions.

The 30 cases in core-cases.json and authority/budget traces in core-state-cases.json
are labelled synthetic tests, shared by Python/Kotlin. They are never hardware data.
See [ADR-014](../../docs/33_ARCHITECTURE_DECISIONS.md#adr-014--многотестовое-ядро-usb-12)
and [the acceptance plan](../../docs/stages/R2_CORE_01.md).
