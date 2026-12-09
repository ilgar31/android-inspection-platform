"""Cumulative per-attempt budgets, shared in behavior with Kotlin Timeouts.kt."""


class AttemptBudget:
    def __init__(self, clock, limits, deadline):
        self.clock, self.deadline = clock, deadline
        self.remaining = {
            "RUNNING": float(limits.test_s),
            "WAITING": float(limits.user_s),
            "PAUSED": float(limits.background_s),
        }
        self.phase, self.since = "RUNNING", clock()

    def transition(self, state):
        now = self.clock()
        self.remaining[self.phase] = max(0, self.remaining[self.phase] - (now - self.since))
        self.phase = (
            "WAITING"
            if state in {"AWAITING_USER", "AWAITING_PERMISSION"}
            else ("PAUSED" if state == "PAUSED" else "RUNNING")
        )
        self.since = now

    @property
    def expires(self):
        return min(self.deadline, self.since + self.remaining[self.phase])
