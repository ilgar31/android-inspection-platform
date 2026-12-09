package org.androidinspection.core

import java.util.UUID
import java.util.concurrent.atomic.AtomicBoolean
import kotlinx.serialization.json.*

/** No Android or UI types. Desktop allocates runs; this controller owns actual execution. */
class Cancellation { val cancelled = AtomicBoolean(false) }
data class Observation(val metrics: List<Metric>, val method: String, val source: String?, val sample: String?)
interface WorkHandle { fun cancel(); fun done(): Boolean }
interface ModuleRunner {
    fun start(code: String, mode: String, context: WorkContext, completed: (Observation?, String?) -> Unit): WorkHandle
    fun close()
}
data class Attempt(val run: String, val command: String, val code: String, val number: Int, val mode: String)
data class Snapshot(
    val state: String, val active: Attempt?, val phase: String?, val prompt: Prompt?,
    val consentRequired: Boolean, val resumeRequired: Boolean, val visible: Boolean,
    val finished: Int, val scope: List<String>,
)

class SessionController(
    private val clock: () -> Long,
    private val runner: ModuleRunner,
    private val emit: (String, JsonObject, String?, Int?) -> Unit,
    private val abort: (String, Boolean) -> Unit,
) {
    private val started = clock()
    private var deadline = started + 900000
    private var limits = Limits()
    private var phaseDeadline = deadline
    private var attemptDeadline = deadline
    private var backgroundDeadline: Long? = null
    private var cancelDeadline: Long? = null
    private var scope = emptyList<String>()
    private var state = "AUTHENTICATING"
    private var active: Attempt? = null
    private var phase: String? = null
    private var prompt: Prompt? = null
    private var actionCompletion: ((JsonPrimitive) -> Unit)? = null
    private var budget: AttemptBudget? = null
    private var beforePause: String? = null
    private var token: Cancellation? = null
    private var work: WorkHandle? = null
    private var workStarted = 0L
    private var cancelReason: String? = null
    private var cancelStatus = "CANCELLED"
    private var visible = false
    private var paused = false
    private var configPause = false
    private var resumeRequired = false
    private var external = false
    private var completionSent = false
    private var stopping = false
    private val history = linkedMapOf<String, Result>()
    private val attempts = linkedMapOf<String, Attempt>()
    private val next = mutableMapOf<String, Int>()
    private var sessionId: String? = null

    @Synchronized fun bindSession(id: String) {
        CoreContracts.id(id); require(sessionId == null); sessionId = id
    }

    @Synchronized fun snapshot() = Snapshot(state, active, phase, prompt,
        state == "AWAITING_CONSENT", resumeRequired, visible, history.size, scope.toList())
    @Synchronized fun history() = history.mapValues { it.value.copy(metrics=it.value.metrics.toList()) }
    private fun send(kind: String, payload: JsonObject, a: Attempt? = null) {
        emit(kind, payload, a?.code, a?.number)
    }
    private fun event(kind: String, p: Prompt? = null, metrics: List<Metric> = emptyList()) {
        val a = active ?: return
        send("TEST_EVENT", CoreContracts.payload(Event(a.run, a.command, kind, prompt=p, observations=metrics)), a)
    }
    private fun rejected(m: CoreMessage, code: String, run: String? = null) {
        send("COMMAND_REJECTED", CoreContracts.payload(Rejected(m.message_id, run, code)))
    }
    @Synchronized fun receive(m: CoreMessage) {
        require(m.session_id == sessionId)
        when (m.type) {
            "SESSION_START" -> {
                require(state == "AUTHENTICATING")
                val value = CoreContracts.json.decodeFromJsonElement<SessionStart>(m.payload)
                require(value.tests.all { it in CoreContracts.registry })
                value.limits.validate(); limits = value.limits
                deadline = minOf(deadline, clock() + limits.session_s * 1000L)
                scope = value.tests.toList(); state = "AWAITING_CONSENT"
                phaseDeadline = minOf(deadline, clock() + limits.consent_s * 1000L)
            }
            "TEST_START", "TEST_SKIP" -> {
                val value = if (m.type == "TEST_START") CoreContracts.json.decodeFromJsonElement<Start>(m.payload)
                    else CoreContracts.json.decodeFromJsonElement<Skip>(m.payload).let { Start(it.run_id, it.test_version, it.mode, it.parameters) }
                val a = Attempt(value.run_id, m.message_id, m.test_code!!, m.attempt!!, value.mode)
                if (a.run in attempts) { rejected(m, "RUN_REUSED", a.run); return }
                if (state != "READY" || paused || active != null || a.code !in scope) { rejected(m, "CONFLICTING_ACTION", a.run); return }
                if (a.number != (next[a.code] ?: 1) || attempts.size >= 64) { rejected(m, "ATTEMPT_MISMATCH", a.run); return }
                next[a.code] = a.number + 1; attempts[a.run] = a; active = a
                state = "RUNNING"; phase = "RUNNING"; workStarted = clock()
                attemptDeadline = minOf(deadline, clock() + (limits.test_s + limits.user_s + limits.background_s) * 1000L)
                phaseDeadline = minOf(attemptDeadline, clock() + limits.test_s * 1000L)
                budget = AttemptBudget(clock, limits, deadline)
                if (m.type == "TEST_SKIP") {
                    finish("SKIPPED", "operator_skipped"); return
                }
                beginWork()
            }
            "ACTION_RESPONSE" -> {
                val action = CoreContracts.json.decodeFromJsonElement<Action>(m.payload)
                // Current production prompts belong to the phone. PC cannot impersonate it.
                if (prompt?.actor != "desktop" || action.actor != "desktop") { rejected(m, "WRONG_ACTION_ENDPOINT", action.run_id); return }
                applyAction(action, false)
            }
            "TEST_CANCEL" -> {
                val value = CoreContracts.json.decodeFromJsonElement<Cancel>(m.payload)
                val a = active
                if (a == null || value.run_id != a.run || value.command_message_id != a.command || m.test_code != a.code || m.attempt != a.number) {
                    rejected(m, if (history.containsKey(value.run_id)) "ALREADY_TERMINAL" else "RUN_MISMATCH", value.run_id); return
                }
                cancelActive(value.reason, if (value.reason == "timeout") "ERROR" else "CANCELLED")
            }
            "SESSION_CANCEL" -> stopInternal(false, CoreContracts.json.decodeFromJsonElement<ReasonPayload>(m.payload).reason)
            "SESSION_COMPLETE" -> {
                if (active != null) { rejected(m, "ACTIVE_TEST"); return }
                complete(CoreContracts.json.decodeFromJsonElement<ReasonPayload>(m.payload).reason)
            }
            else -> error("invalid direction")
        }
    }
    @Synchronized fun authorize(): Boolean {
        if (state != "AWAITING_CONSENT" || !visible || paused || clock() >= phaseDeadline) return false
        state = "READY"
        send("SESSION_READY", CoreContracts.payload(Ready(UUID.randomUUID().toString(), scope)))
        return true
    }
    @Synchronized fun userAction(promptId: String, value: JsonPrimitive): Boolean {
        val a = active ?: return false
        val p = prompt ?: return false
        if (p.prompt_id != promptId || p.actor != "phone" || !visible || paused || phase != "AWAITING_USER") return false
        return applyAction(Action(a.run, a.command, promptId, "phone", value), true)
    }
    @Synchronized fun permissionAction(promptId: String, granted: Boolean): Boolean {
        val a = active ?: return false
        val p = prompt ?: return false
        if (!visible || paused || phase != "AWAITING_PERMISSION" || p.prompt_id != promptId || p.actor != "android_system") return false
        return applyAction(Action(a.run, a.command, promptId, "android_system", JsonPrimitive(if (granted) "granted" else "denied")), true)
    }
    private fun applyAction(action: Action, local: Boolean): Boolean {
        val a = active ?: return false
        val p = prompt ?: return false
        if (action.run_id != a.run || action.command_message_id != a.command || action.prompt_id != p.prompt_id || action.actor != p.actor || clock() >= phaseDeadline) return false
        if (p.kind == "number") {
            if (action.value.isString || action.value.booleanOrNull != null || action.value.doubleOrNull?.let { it.isFinite() && it >= p.minimum && it <= p.maximum } != true) return false
        } else if (p.kind == "confirm" && (action.value.isString || action.value.booleanOrNull != true)) return false
        else if (p.kind == "choice" && (!action.value.isString || action.value.content !in p.choices)) return false
        if (local) send("ACTION_RESPONSE", CoreContracts.payload(action), a)
        prompt = null
        phase = "RUNNING"; budget!!.transition("RUNNING"); phaseDeadline = budget!!.expires()
        val completion = actionCompletion; actionCompletion = null
        completion?.invoke(action.value)
        return true
    }
    private fun beginWork() {
        val a = active ?: return
        require(visible && !paused && !stopping)
        phase = "RUNNING"; phaseDeadline = minOf(attemptDeadline, clock() + limits.test_s * 1000L)
        event("STARTED")
        val cancellation = Cancellation(); token = cancellation
        val context = WorkContext(cancellation, { spec, completion ->
            synchronized(this) {
                require(active?.run == a.run && prompt == null && !paused && !stopping)
                if (spec.kind == "permission") require(spec.actor == "android_system" && spec.permission in CoreContracts.registry.getValue(a.code).permissions)
                prompt = Prompt(UUID.randomUUID().toString(), spec.kind, spec.actor, spec.label,
                    spec.permission, spec.choices, spec.minimum, spec.maximum)
                actionCompletion = completion
                phase = if (spec.kind == "permission") "AWAITING_PERMISSION" else "AWAITING_USER"
                budget!!.transition(phase!!); phaseDeadline = budget!!.expires()
                event(if (spec.kind == "permission") "WAITING_PERMISSION" else "WAITING_USER", prompt)
            }
        }, { percent -> synchronized(this) { if (active?.run == a.run && cancelReason == null) {
            val current = active!!
            send("TEST_EVENT", CoreContracts.payload(Event(current.run, current.command, "PROGRESS", progress=percent)), current)
        } } })
        work = runner.start(a.code, a.mode, context) { observation, error ->
            synchronized(this) {
                if (active?.run != a.run) return@synchronized
                if (cancelReason != null || cancellation.cancelled.get()) {
                    finish(cancelStatus, cancelReason ?: "cancelled")
                } else if (error != null) finish(if (error == "permission_denied") "UNKNOWN" else "ERROR", error)
                else if (observation != null) {
                    CoreContracts.validateMetrics(a.code, observation.metrics)
                    event("OBSERVATION", metrics=observation.metrics)
                    finish(if (observation.metrics.any { it.status == "MEASURED" }) "MEASURED" else "UNKNOWN",
                        if (observation.metrics.any { it.status == "MEASURED" }) null else "not_available", observation)
                } else finish("ERROR", "failed")
            }
        }
    }
    private fun finish(status: String, reason: String?, observation: Observation? = null) {
        val a = active ?: return
        require(work == null || work!!.done()) // Never confirm cancellation of live work.
        val r = Result(a.run, a.command, "1.0.0", a.mode, status,
            observation?.method ?: "unavailable", observation?.source, "1.0.0", null,
            observation?.sample, observation?.metrics?.toList() ?: emptyList(), reason,
            (clock() - workStarted).coerceIn(0, 900000).toInt())
        CoreContracts.validateResult(a.code, r)
        check(!history.containsKey(a.run)); history[a.run] = r
        send("TEST_RESULT", CoreContracts.payload(r), a)
        active = null; phase = null; prompt = null; actionCompletion = null; token = null; work = null; budget = null
        cancelReason = null; cancelDeadline = null
        state = if (stopping) "CANCELLING" else "READY"
        if (stopping) complete("cancelled")
    }
    private fun cancelActive(reason: String, status: String = "CANCELLED") {
        if (active == null || cancelReason != null) return
        cancelReason = reason; cancelStatus = status; prompt = null; actionCompletion = null
        phase = "CANCELLING"; token?.cancelled?.set(true); work?.cancel()
        event("CANCELLING"); cancelDeadline = minOf(deadline, clock() + limits.cancel_s * 1000L)
        if (work == null || work!!.done()) finish(status, reason)
    }
    @Synchronized fun cancelTest() { cancelActive("phone_cancelled") }
    @Synchronized fun stop() { stopInternal(true, "phone_stop") }
    private fun stopInternal(local: Boolean, reason: String) {
        if (state in setOf("CLOSED", "COMPLETING") || stopping) return
        stopping = true; state = "CANCELLING"
        if (local) send("SESSION_CANCEL", CoreContracts.payload(ReasonPayload(reason)))
        if (active == null) complete("cancelled") else cancelActive(reason)
    }
    private fun complete(reason: String) {
        if (completionSent) return
        completionSent = true; state = "COMPLETING"
        send("SESSION_COMPLETE", CoreContracts.payload(ReasonPayload(reason)))
    }
    @Synchronized fun background(configuration: Boolean = false) {
        if (state in setOf("CLOSED", "COMPLETING")) return
        visible = false; paused = true; configPause = configuration
        beforePause = phase
        budget?.transition("PAUSED")
        resumeRequired = !configuration
        backgroundDeadline = minOf(deadline, budget?.expires() ?: (clock() + limits.background_s * 1000L))
        send("SESSION_EVENT", CoreContracts.payload(SessionEvent("PAUSED", if (configuration) "configuration" else "app_background")))
        if (phase == "RUNNING") cancelActive("app_background")
        else if (active != null) event("PAUSED")
    }
    @Synchronized fun foreground() {
        visible = true
        if (external) { external = false; send("SESSION_EVENT", CoreContracts.payload(SessionEvent("READY", "permission_returned"))) }
        if (configPause) resumeInternal()
    }
    @Synchronized fun externalPause() {
        require(prompt?.actor == "android_system" && phase == "AWAITING_PERMISSION")
        visible = false; external = true
        send("SESSION_EVENT", CoreContracts.payload(SessionEvent("PAUSED", "permission")))
    }
    @Synchronized fun resume(): Boolean {
        if (!visible || !paused || backgroundDeadline?.let { clock() >= it } == true) return false
        resumeInternal(); return true
    }
    private fun resumeInternal() {
        paused = false; configPause = false; resumeRequired = false; backgroundDeadline = null
        if (active != null && cancelReason == null) {
            phase = beforePause ?: "RUNNING"; budget?.transition(phase!!); phaseDeadline = budget!!.expires()
        }
        send("SESSION_EVENT", CoreContracts.payload(SessionEvent("READY", "foreground_confirmed")))
        if (active != null) event("RESUMED")
    }
    @Synchronized fun tick() {
        val now = clock()
        if (state == "CLOSED") return
        if (cancelDeadline?.let { now >= it } == true && work?.done() != true) {
            abort("CANCEL_TIMEOUT", true); return
        }
        if (backgroundDeadline?.let { now >= it } == true) { fail("BACKGROUND_TIMEOUT"); return }
        if (now >= deadline) { fail("SESSION_TIMEOUT"); return }
        if (state == "AWAITING_CONSENT" && now >= phaseDeadline) { fail("CONSENT_TIMEOUT"); return }
        if (active != null && cancelReason == null && ((!paused && now >= phaseDeadline) || now >= attemptDeadline)) {
            cancelActive(if (phase == "AWAITING_USER") "user_timeout" else "execution_timeout", "ERROR")
        }
        if (cancelReason != null && (work == null || work!!.done())) finish(cancelStatus, cancelReason)
    }
    private fun fail(code: String) {
        send("ERROR", CoreContracts.payload(Failure(code)))
        stopping = true
        if (active != null) cancelActive(code.lowercase(), "INTERRUPTED")
        abort(code, false)
    }
    @Synchronized fun lost() {
        if (state == "CLOSED") return
        stopping = true
        token?.cancelled?.set(true); work?.cancel()
        prompt = null; actionCompletion = null; active = null; phase = null; state = "CLOSED"; runner.close()
    }
    @Synchronized fun closed() { lost() }
}
