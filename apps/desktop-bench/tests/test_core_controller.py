import copy
import json
from pathlib import Path
from uuid import uuid4

import pytest
from desktop_bench.diagnostics.controller import CoreError, SessionController
from desktop_bench.diagnostics.models import DeviceContext
from desktop_bench.diagnostics.timeouts import AttemptBudget
from inspection_contracts.core_bridge import DESCRIPTORS, Limits, parse_core

FIXTURES = Path(__file__).resolve().parents[3] / "packages/contracts/fixtures"
RESULT = next(
    c["message"]["payload"]
    for c in json.loads((FIXTURES / "core-cases.json").read_text())["cases"]
    if c["name"] == "result"
)


def test_installation_does_not_consume_connect_budget_or_extend_session():
    now = [0.0]
    c = SessionController(str(uuid4()), None, ["battery.basic"], clock=lambda: now[0])
    c.bind_device(DeviceContext("SYNTHETIC_1", 7, 33))
    c.resource_phase("INSTALLING")
    now[0] = 100
    c.resource_phase("AUTHENTICATING")
    c.tick()
    assert c.deadline == 900
    now[0] = 161
    with pytest.raises(CoreError, match="PHASE_TIMEOUT"):
        c.tick()


class Harness:
    def __init__(self):
        self.now, self.seq = 0.0, 0
        self.c = SessionController(
            str(uuid4()),
            DeviceContext("SYNTHETIC_1", 7, 33),
            ["battery.basic", "memory.basic"],
            clock=lambda: self.now,
        )

    def receive(self, kind, payload, record=None, session=None):
        message = dict(
            protocol_version="1.2.0",
            session_id=session or self.c.session_id,
            message_id=str(uuid4()),
            seq=self.seq,
            type=kind,
            test_code=record.test_code if record else None,
            attempt=record.attempt if record else None,
            timestamp="2026-12-09T00:00:00Z",
            payload=payload,
        )
        self.seq += 1
        self.c.accept(parse_core(json.dumps(message).encode()))

    def ready(self):
        self.receive(
            "HELLO",
            dict(app_version="0.3.0", android_api=33, tests=[d.model_dump() for d in DESCRIPTORS]),
        )
        commands = self.c.take_commands()
        assert commands[0][0] == "SESSION_START"
        self.receive("SESSION_READY", dict(consent_id=str(uuid4()), tests=list(self.c.tests)))

    def result(self, record, status="MEASURED"):
        payload = copy.deepcopy(RESULT)
        payload.update(
            run_id=record.run_id,
            command_message_id=record.command_message_id,
            mode=record.mode,
            sample_id=str(uuid4()),
        )
        if status != "MEASURED":
            payload.update(
                status=status,
                reason_code="operator_cancelled",
                metrics=[],
                method="unavailable",
                source=None,
                sample_id=None,
            )
        self.receive("TEST_RESULT", payload, record)


def test_two_runs_retry_and_snapshot_history_are_not_mutable():
    h = Harness()
    c = h.c
    first = c.start_test("battery.basic")
    channel = c.subscribe()
    assert c.take_commands() == []  # No consent, no start.
    h.ready()
    commands = c.take_commands()
    assert commands[0][0] == "TEST_START"
    a = c.records()[0]
    h.result(a)
    frozen = c.snapshot
    second = c.retry_test("battery.basic")
    assert first != second and c.records()[-1].attempt == 2
    assert json.loads(frozen.attempts_json)[0]["result"]["status"] == "MEASURED"
    h.result(c.records()[-1])
    c.finish()
    assert [a.attempt for a in c.records()] == [1, 2]
    assert c.take_commands()[-1][0] == "SESSION_COMPLETE"
    assert channel.qsize() == 1
    c.unsubscribe(channel)


def test_cancel_test_then_another_test_does_not_cancel_session():
    h = Harness()
    c = h.c
    h.ready()
    run = c.start_test("battery.basic")
    c.start_test("memory.basic")
    c.cancel_test(run)
    h.result(c.records()[0], "CANCELLED")
    assert c.records()[0].confirmed and c.records()[0].observed_status == "CANCELLED"
    assert c.take_commands()[-1][2] == "memory.basic"
    assert c.snapshot.state == "RUNNING"


def test_global_stop_never_dispatches_queued_work():
    h = Harness()
    c = h.c
    h.ready()
    c.start_test("battery.basic")
    c.start_test("memory.basic")
    c.take_commands()
    c.cancel_session()
    h.result(c.records()[0], "CANCELLED")
    commands = c.take_commands()
    assert not any(cmd[0] == "TEST_START" for cmd in commands)
    assert c.records()[1].result is None and not c.records()[1].confirmed
    assert c.records()[1].observed_status == "CANCELLED"


def test_no_confirmation_is_fabricated_when_link_is_lost():
    h = Harness()
    h.ready()
    h.c.start_test("battery.basic")
    h.c.interrupt("CONNECTION_LOST")
    h.c.close()
    a = h.c.records()[0]
    assert a.result is None and not a.confirmed and a.observed_status == "INTERRUPTED"
    assert h.c.snapshot.outcome == "INTERRUPTED"


def test_late_old_attempt_and_other_session_are_rejected():
    h = Harness()
    h.ready()
    h.c.start_test("battery.basic")
    old = h.c.records()[0]
    h.result(old)
    h.c.retry_test("battery.basic")
    with pytest.raises(CoreError, match="LATE_OR_CONFLICTING_RESULT"):
        h.result(old)
    with pytest.raises(CoreError, match="SESSION_MISMATCH"):
        h.receive("SESSION_CANCEL", {"reason": "operator_cancelled"}, session=str(uuid4()))


def test_two_devices_do_not_share_runs_or_results():
    left, right = Harness(), Harness()
    left.ready()
    right.ready()
    left.c.start_test("battery.basic")
    right.c.start_test("battery.basic")
    payload = copy.deepcopy(RESULT)
    record = left.c.records()[0]
    payload.update(run_id=record.run_id, command_message_id=record.command_message_id)
    with pytest.raises(CoreError, match="RESULT_ATTRIBUTION_FAILED"):
        right.receive("TEST_RESULT", payload, record)
    assert right.c.records()[0].result is None


def test_conflicting_start_and_retry_are_rejected():
    h = Harness()
    h.ready()
    h.c.start_test("battery.basic")
    with pytest.raises(CoreError, match="TEST_ALREADY_PENDING"):
        h.c.start_test("battery.basic")
    with pytest.raises(CoreError, match="RETRY_REQUIRES_TERMINAL"):
        h.c.retry_test("battery.basic")


def test_pc_cannot_answer_a_phone_prompt():
    h = Harness()
    h.ready()
    h.c.start_test("battery.basic", "manual")
    a = h.c.records()[0]
    p = str(uuid4())
    h.receive(
        "TEST_EVENT",
        dict(
            run_id=a.run_id,
            command_message_id=a.command_message_id,
            event="WAITING_USER",
            prompt=dict(prompt_id=p, kind="number", actor="phone", label_code="charge_percent"),
        ),
        a,
    )
    with pytest.raises(CoreError, match="STALE_OR_WRONG_ENDPOINT_ACTION"):
        h.c.submit_action(a.run_id, p, 50)


def test_replayed_started_event_does_not_extend_execution_deadline():
    h = Harness()
    h.ready()
    h.c.start_test("battery.basic")
    a = h.c.records()[0]
    for time in (2, 4, 8):
        h.now = time
        h.receive(
            "TEST_EVENT",
            dict(run_id=a.run_id, command_message_id=a.command_message_id, event="STARTED"),
            a,
        )
    h.now = 10
    h.c.tick()
    assert h.c.records()[0].state == "CANCELLING"


def test_attempt_budgets_are_cumulative_and_session_cap_never_moves():
    now = [0.0]
    limits = Limits(test_s=10, user_s=20, background_s=5)
    b = AttemptBudget(lambda: now[0], limits, 25)
    now[0] = 4
    b.transition("AWAITING_USER")
    assert b.expires == 24
    now[0] = 8
    b.transition("RUNNING")
    assert b.expires == 14
    now[0] = 10
    b.transition("AWAITING_USER")
    assert b.expires == 25
    now[0] = 12
    b.transition("PAUSED")
    assert b.expires == 17
    now[0] = 13
    b.transition("RUNNING")
    assert b.expires == 17


def test_shared_state_and_budget_contract():
    fixture = json.loads((FIXTURES / "core-state-cases.json").read_text())
    now = [0.0]
    budget = AttemptBudget(lambda: now[0], Limits(test_s=10, user_s=20, background_s=5), 25)
    for step in fixture["budget_trace"]:
        now[0] = step["at_ms"] / 1000
        budget.transition(step["transition"])
        assert budget.expires * 1000 == step["expires_ms"]
    h = Harness()
    h.ready()
    h.c.start_test("battery.basic", "manual")
    record = h.c.records()[0]
    states = fixture["attempt_states"]
    assert record.state == states["allocated"]
    base = dict(run_id=record.run_id, command_message_id=record.command_message_id)
    h.receive("TEST_EVENT", dict(base, event="STARTED"), record)
    assert h.c.records()[0].state == states["started"]
    prompt = str(uuid4())
    h.receive(
        "TEST_EVENT",
        dict(
            base,
            event="WAITING_USER",
            prompt=dict(
                prompt_id=prompt, kind="number", actor="phone", label_code="charge_percent"
            ),
        ),
        record,
    )
    assert h.c.records()[0].state == states["waiting_user"]
    h.receive("ACTION_RESPONSE", dict(base, prompt_id=prompt, actor="phone", value=42), record)
    assert h.c.records()[0].state == states["action_accepted"]


def test_cancel_timeout_does_not_claim_work_stopped():
    h = Harness()
    h.ready()
    run = h.c.start_test("battery.basic")
    h.c.cancel_test(run)
    h.now = 6
    with pytest.raises(CoreError, match="CANCEL_TIMEOUT"):
        h.c.tick()
    assert h.c.records()[0].result is None


def test_session_deadline_is_absolute():
    h = Harness()
    h.ready()
    h.now = 900
    with pytest.raises(CoreError, match="SESSION_TIMEOUT"):
        h.c.tick()
