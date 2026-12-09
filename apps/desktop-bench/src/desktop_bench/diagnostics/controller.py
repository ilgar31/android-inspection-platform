"""Desktop authority: allocation/scheduling. Android alone confirms execution/results.

All mutations have one lock; network and ADB execute outside it. Subscriptions are
latest immutable snapshots, so a slow UI cannot block heartbeat or lose history.
"""

import copy
import json
import queue
import threading
import time
from collections import deque
from uuid import uuid4

from inspection_contracts.core_bridge import (
    TESTS,
    Action,
    AttemptRecord,
    Event,
    Hello,
    Limits,
    Ready,
    Result,
)

from .models import Snapshot
from .registry import negotiate
from .timeouts import AttemptBudget


class CoreError(Exception):
    pass


class SessionController:
    def __init__(self, session_id, device, tests, limits=None, *, clock=time.monotonic):
        if not tests or len(set(tests)) != len(tests) or any(t not in TESTS for t in tests):
            raise CoreError("INVALID_SCOPE")
        self.session_id, self._device = session_id, device
        self.tests = tuple(tests)
        self.limits = limits or Limits()
        self.clock = clock
        self.deadline = clock() + self.limits.session_s
        self.state, self.outcome, self.error_code = (
            "AUTHENTICATING" if device else "PREFLIGHT",
            None,
            None,
        )
        self.cancel_hook = lambda: None
        self._lock = threading.RLock()
        self._attempts = {}
        self._order = []
        self._queue = deque()
        self._commands = deque()
        self._events = deque(maxlen=1024)
        self._subscribers = []
        self._active = None
        self._prompt = None
        self._phase_deadline = min(self.deadline, clock() + 60)
        self._cancel_deadline = None
        self._finish_requested = False
        self._paused = False
        self._budget = None

    def _snapshot(self):
        return Snapshot(
            self.session_id,
            self.state,
            self.outcome,
            self.error_code,
            json.dumps([self._attempts[r].model_dump() for r in self._order], sort_keys=True),
            json.dumps(self._prompt) if self._prompt else None,
            json.dumps(list(self._events)),
            max(0, self.deadline - self.clock()),
            self._paused,
        )

    @property
    def snapshot(self):
        with self._lock:
            return self._snapshot()

    @property
    def device(self):
        return self._device

    def bind_device(self, device):
        with self._lock:
            if self.device is not None or self.state != "PREFLIGHT":
                raise CoreError("DEVICE_ALREADY_BOUND")
            self._device = device
            self._publish()

    def resource_phase(self, state):
        with self._lock:
            if state not in {"INSTALLING", "AUTHENTICATING"} or self.state not in {
                "PREFLIGHT",
                "INSTALLING",
                "AUTHENTICATING",
            }:
                raise CoreError("INVALID_RESOURCE_PHASE")
            self.state = state
            if state == "AUTHENTICATING":
                # Installation has its own ADB timeout, not the connect budget.
                self._phase_deadline = min(self.deadline, self.clock() + 60)
            self._publish()

    def subscribe(self):
        with self._lock:
            if len(self._subscribers) >= 16:
                raise CoreError("SUBSCRIBER_LIMIT")
            channel = queue.Queue(maxsize=1)
            channel.put_nowait(self._snapshot())
            self._subscribers.append(channel)
            return channel

    def unsubscribe(self, channel):
        with self._lock:
            if channel in self._subscribers:
                self._subscribers.remove(channel)

    def _publish(self):
        snapshot = self._snapshot()
        if len(snapshot.attempts_json.encode()) > 2 * 1024**2:
            raise CoreError("REPORT_LIMIT")
        for channel in self._subscribers:
            try:
                channel.get_nowait()
            except queue.Empty:
                pass
            channel.put_nowait(snapshot)

    def _emit(self, kind, payload, code=None, attempt=None, message_id=None):
        if len(self._commands) >= 32:
            raise CoreError("COMMAND_QUEUE_LIMIT")
        message_id = message_id or str(uuid4())
        self._commands.append((kind, copy.deepcopy(payload), code, attempt, message_id))
        return message_id

    def take_commands(self):
        with self._lock:
            result = list(self._commands)
            self._commands.clear()
            return result

    def _replace(self, run_id, **changes):
        self._attempts[run_id] = self._attempts[run_id].model_copy(update=changes, deep=True)

    def start_test(self, code, mode="automatic"):
        return self._enqueue(code, mode, None)

    def retry_test(self, code, mode=None):
        with self._lock:
            previous = [a for a in self._attempts.values() if a.test_code == code]
            if not previous or previous[-1].state != "FINISHED":
                raise CoreError("RETRY_REQUIRES_TERMINAL")
            return self._enqueue(code, mode or previous[-1].mode, None)

    def skip_test(self, code, mode="automatic", reason="operator_skipped"):
        return self._enqueue(code, mode, reason)

    def _enqueue(self, code, mode, skip):
        with self._lock:
            if (
                self.state
                not in {
                    "PREFLIGHT",
                    "INSTALLING",
                    "AUTHENTICATING",
                    "AWAITING_CONSENT",
                    "READY",
                    "RUNNING",
                }
                or self._finish_requested
            ):
                raise CoreError("SESSION_NOT_ACCEPTING_TESTS")
            if code not in self.tests or mode not in TESTS[code].modes:
                raise CoreError("TEST_NOT_AUTHORIZED")
            if any(a.test_code == code and a.state != "FINISHED" for a in self._attempts.values()):
                raise CoreError("TEST_ALREADY_PENDING")
            number = sum(a.test_code == code for a in self._attempts.values()) + 1
            if len(self._order) >= 64 or number > 10:
                raise CoreError("ATTEMPT_LIMIT")
            run, command = str(uuid4()), str(uuid4())
            self._attempts[run] = AttemptRecord(
                run_id=run,
                test_code=code,
                attempt=number,
                mode=mode,
                command_message_id=command,
                state="QUEUED",
                result=None,
                observed_status=None,
                observed_reason=None,
                confirmed=False,
            )
            self._order.append(run)
            self._queue.append((run, skip))
            self._dispatch()
            self._publish()
            return run

    def _dispatch(self):
        if self._active or self._paused or self.state not in {"READY", "RUNNING"}:
            return
        while self._queue:
            run, skip = self._queue.popleft()
            record = self._attempts[run]
            if record.state == "FINISHED":
                continue
            self._active = run
            self._budget = AttemptBudget(self.clock, self.limits, self.deadline)
            self.state = "RUNNING"
            self._phase_deadline = min(self.deadline, self.clock() + self.limits.test_s)
            payload = {
                "run_id": run,
                "test_version": "1.0.0",
                "mode": record.mode,
                "parameters": {},
            }
            if skip:
                payload["reason"] = skip
            self._emit(
                "TEST_SKIP" if skip else "TEST_START",
                payload,
                record.test_code,
                record.attempt,
                record.command_message_id,
            )
            return
        self.state = "READY"
        if self._finish_requested:
            self._complete()

    def _correlate(self, message):
        run = message.payload.get("run_id")
        record = self._attempts.get(run)
        if record is None or (
            message.test_code,
            message.attempt,
            message.payload.get("command_message_id"),
        ) != (record.test_code, record.attempt, record.command_message_id):
            raise CoreError("RESULT_ATTRIBUTION_FAILED")
        if run != self._active or record.state == "FINISHED":
            raise CoreError("LATE_OR_CONFLICTING_RESULT")
        return record

    def accept(self, message):
        with self._lock:
            if message.session_id != self.session_id or self.state in {"CLOSED", "CLEANUP"}:
                raise CoreError("SESSION_MISMATCH")
            kind, payload = message.type, message.payload
            if kind == "HELLO":
                if self.state != "AUTHENTICATING":
                    raise CoreError("DUPLICATE_HELLO")
                hello = Hello.model_validate(payload)
                if hello.android_api != self.device.android_api:
                    raise CoreError("ANDROID_API_MISMATCH")
                try:
                    negotiate(hello.tests, self.tests)
                except ValueError:
                    raise CoreError("CAPABILITY_MISMATCH") from None
                remaining = max(1, int(self.deadline - self.clock()))
                limits = self.limits.model_copy(update={"session_s": remaining})
                self._emit(
                    "SESSION_START", {"tests": list(self.tests), "limits": limits.model_dump()}
                )
                self.state = "AWAITING_CONSENT"
                self._phase_deadline = min(self.deadline, self.clock() + self.limits.consent_s)
            elif kind == "SESSION_READY":
                if self.state != "AWAITING_CONSENT" or Ready.model_validate(payload).tests != list(
                    self.tests
                ):
                    raise CoreError("INVALID_CONSENT_SCOPE")
                self.state = "READY"
                self._dispatch()
            elif kind == "TEST_EVENT":
                record = self._correlate(message)
                event = Event.model_validate(payload)
                self._events.append(message.model_dump())
                state = {
                    "WAITING_USER": "AWAITING_USER",
                    "WAITING_PERMISSION": "AWAITING_PERMISSION",
                    "PAUSED": "PAUSED",
                    "CANCELLING": "CANCELLING",
                }.get(event.event, "RUNNING")
                if event.event == "RESUMED" and self._prompt:
                    state = "AWAITING_USER"
                # Once cancellation is pending, progress cannot resurrect the attempt.
                if record.state != "CANCELLING":
                    self._replace(record.run_id, state=state)
                    if self._budget and event.event not in {"PROGRESS", "OBSERVATION"}:
                        self._budget.transition(state)
                        self._phase_deadline = self._budget.expires
                    if event.prompt:
                        if self._prompt is not None:
                            raise CoreError("PROMPT_CONFLICT")
                        self._prompt = event.prompt.model_dump() | {"run_id": record.run_id}
            elif kind == "ACTION_RESPONSE":
                record = self._correlate(message)
                action = Action.model_validate(payload)
                if not self._prompt or (action.prompt_id, action.actor) != (
                    self._prompt["prompt_id"],
                    self._prompt["actor"],
                ):
                    raise CoreError("STALE_ACTION")
                self._events.append(message.model_dump())
                self._prompt = None
                self._replace(record.run_id, state="RUNNING")
                self._budget.transition("RUNNING")
                self._phase_deadline = self._budget.expires
            elif kind == "TEST_RESULT":
                record = self._correlate(message)
                result = Result.model_validate(payload)
                if result.mode != record.mode:
                    raise CoreError("RESULT_MODE_MISMATCH")
                if result.sample_id and any(
                    a.result is not None and a.result.sample_id == result.sample_id
                    for a in self._attempts.values()
                ):
                    raise CoreError("SAMPLE_REUSED")
                self._replace(
                    record.run_id,
                    state="FINISHED",
                    result=result,
                    confirmed=True,
                    observed_status=result.status,
                    observed_reason=result.reason_code,
                )
                self._active = None
                self._prompt = None
                self._cancel_deadline = None
                if self.state != "CANCELLING":
                    self.state = "READY"
                    self._dispatch()
            elif kind == "SESSION_EVENT":
                self._events.append(message.model_dump())
                self._paused = payload["state"] == "PAUSED"
                if self._paused and payload["reason"] != "permission":
                    self._phase_deadline = min(
                        self.deadline, self.clock() + self.limits.background_s
                    )
                    if self._budget:
                        self._budget.transition("PAUSED")
                        self._phase_deadline = self._budget.expires
                elif not self._paused:
                    if self._budget and self._active:
                        self._budget.transition(
                            "AWAITING_PERMISSION"
                            if self._prompt and self._prompt["actor"] == "android_system"
                            else "AWAITING_USER"
                            if self._prompt
                            else "RUNNING"
                        )
                        self._phase_deadline = self._budget.expires
                    self._dispatch()
            elif kind == "SESSION_CANCEL":
                self._events.append(message.model_dump())
                self.cancel_session("phone_stop")
            elif kind == "COMMAND_REJECTED":
                self._events.append(message.model_dump())
                if payload["code"] != "ALREADY_TERMINAL":
                    raise CoreError("COMMAND_REJECTED")
            elif kind == "ERROR":
                raise CoreError(payload["code"])
            elif kind == "SESSION_COMPLETE":
                if self._active is not None:
                    raise CoreError("ACTIVE_TEST_AT_CLOSE")
                self.state = "CLEANUP"
            else:
                raise CoreError("INVALID_DIRECTION")
            if self.state == "CANCELLING" and self._active is None:
                self._complete("cancelled")
            self._publish()

    def submit_action(self, run_id, prompt_id, value):
        with self._lock:
            if not self._prompt or (run_id, prompt_id, self._prompt["actor"]) != (
                self._active,
                self._prompt["prompt_id"],
                "desktop",
            ):
                raise CoreError("STALE_OR_WRONG_ENDPOINT_ACTION")
            record = self._attempts[run_id]
            self._emit(
                "ACTION_RESPONSE",
                {
                    "run_id": run_id,
                    "command_message_id": record.command_message_id,
                    "prompt_id": prompt_id,
                    "actor": "desktop",
                    "value": value,
                },
                record.test_code,
                record.attempt,
            )

    def cancel_test(self, run_id, reason="operator_cancelled"):
        with self._lock:
            record = self._attempts.get(run_id)
            if record is None or record.state == "FINISHED":
                raise CoreError("ALREADY_TERMINAL")
            if run_id != self._active:
                self._replace(
                    run_id,
                    state="FINISHED",
                    observed_status="CANCELLED",
                    observed_reason="not_started",
                )
            else:
                self._replace(run_id, state="CANCELLING")
                self._emit(
                    "TEST_CANCEL",
                    {
                        "run_id": run_id,
                        "command_message_id": record.command_message_id,
                        "reason": reason,
                    },
                    record.test_code,
                    record.attempt,
                )
                self._cancel_deadline = min(self.deadline, self.clock() + self.limits.cancel_s)
            self._publish()

    def cancel_session(self, reason="operator_cancelled"):
        with self._lock:
            if self.state in {"CLOSED", "CLEANUP", "COMPLETING", "CANCELLING"}:
                return
            self.state, self.outcome = "CANCELLING", "CANCELLED"
            for run in self._order:
                if run != self._active and self._attempts[run].state != "FINISHED":
                    self._replace(
                        run,
                        state="FINISHED",
                        observed_status="CANCELLED",
                        observed_reason="session_cancelled",
                    )
            self._queue.clear()
            self._emit("SESSION_CANCEL", {"reason": reason})
            self._cancel_deadline = min(self.deadline, self.clock() + self.limits.cancel_s)
            self.cancel_hook()
            self._publish()

    def finish(self):
        with self._lock:
            self._finish_requested = True
            if self.state == "READY" and self._active is None:
                self._complete()
            self._publish()

    def _complete(self, reason="completed"):
        self.state = "COMPLETING"
        self._emit("SESSION_COMPLETE", {"reason": reason})
        self._phase_deadline = self.clock() + 8

    def tick(self):
        with self._lock:
            now = self.clock()
            if self.state in {"CLOSED", "CLEANUP"}:
                return
            if self._cancel_deadline is not None and now >= self._cancel_deadline:
                raise CoreError("CANCEL_TIMEOUT")
            if now >= self.deadline:
                raise CoreError("SESSION_TIMEOUT")
            if (
                self.state in {"AUTHENTICATING", "AWAITING_CONSENT", "COMPLETING"}
                and now >= self._phase_deadline
            ):
                raise CoreError("PHASE_TIMEOUT")
            if (
                self._active
                and now >= self._phase_deadline
                and self._attempts[self._active].state != "CANCELLING"
            ):
                self.cancel_test(self._active, "timeout")

    def interrupt(self, code):
        with self._lock:
            self.error_code = code
            previous_outcome = self.outcome
            self.outcome = (
                "INTERRUPTED"
                if code
                in {
                    "CONNECTION_LOST",
                    "DEVICE_NOT_FOUND",
                    "DEVICE_CHANGED",
                    "DEVICE_OFFLINE",
                    "DEVICE_UNAUTHORIZED",
                    "HEARTBEAT_TIMEOUT",
                }
                else "ERROR"
            )
            for run in self._order:
                if self._attempts[run].state != "FINISHED":
                    self._replace(
                        run,
                        state="FINISHED",
                        observed_status="INTERRUPTED",
                        observed_reason="connection_lost"
                        if self.outcome == "INTERRUPTED"
                        else "session_error",
                    )
            if code == "OPERATION_CANCELLED" or previous_outcome == "CANCELLED":
                self.outcome = "CANCELLED"
            self._commands.clear()
            self._queue.clear()
            self._prompt = None
            self._active = None
            self.state = "CLEANUP"
            self._publish()

    def close(self):
        with self._lock:
            if self.outcome is None:
                self.outcome = (
                    "COMPLETE"
                    if self._order
                    and all(
                        a.confirmed
                        and a.result.status in {"MEASURED", "PASS", "FAIL"}
                        and all(m.status == "MEASURED" for m in a.result.metrics)
                        for a in self._attempts.values()
                    )
                    else "PARTIAL"
                )
            self.state = "CLOSED"
            self._publish()

    def records(self):
        with self._lock:
            return [self._attempts[r].model_copy(deep=True) for r in self._order]
