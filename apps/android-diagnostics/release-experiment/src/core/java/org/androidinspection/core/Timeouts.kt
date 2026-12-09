package org.androidinspection.core

class AttemptBudget(private val clock: () -> Long, limits: Limits, private val deadline: Long) {
    private val remaining = mutableMapOf("RUNNING" to limits.test_s * 1000L,
        "WAITING" to limits.user_s * 1000L, "PAUSED" to limits.background_s * 1000L)
    private var phase = "RUNNING"
    private var since = clock()
    fun transition(state: String) {
        val now = clock()
        remaining[phase] = (remaining.getValue(phase) - (now - since)).coerceAtLeast(0)
        phase = when (state) { "AWAITING_USER", "AWAITING_PERMISSION" -> "WAITING"; "PAUSED" -> "PAUSED"; else -> "RUNNING" }
        since = now
    }
    fun expires() = minOf(deadline, since + remaining.getValue(phase))
}
