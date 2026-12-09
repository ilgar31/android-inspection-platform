package org.androidinspection.core

import java.util.concurrent.CompletableFuture
import java.util.concurrent.TimeUnit
import java.util.concurrent.TimeoutException
import kotlinx.serialization.json.JsonPrimitive

data class ActionSpec(
    val kind: String, val label: String, val actor: String = "phone", val permission: String? = null,
    val choices: List<String> = emptyList(), val minimum: Double = 0.0, val maximum: Double = 100.0,
)
class WorkContext(
    val cancellation: Cancellation,
    private val action: (ActionSpec, (JsonPrimitive) -> Unit) -> Unit,
    private val progress: (Int?) -> Unit,
) {
    fun checkpoint() { if (cancellation.cancelled.get() || Thread.currentThread().isInterrupted) throw InterruptedException() }
    fun progress(percent: Int? = null) { checkpoint(); require(percent == null || percent in 0..100); progress.invoke(percent); checkpoint() }
    fun requestAction(spec: ActionSpec): JsonPrimitive {
        checkpoint()
        val response = CompletableFuture<JsonPrimitive>()
        action(spec) { response.complete(it) }
        while (true) {
            checkpoint()
            try { return response.get(100, TimeUnit.MILLISECONDS).also { checkpoint() } }
            catch (_: TimeoutException) { /* Controller's monotonic watchdog owns the deadline. */ }
        }
    }
    fun requestPermission(code: String): Boolean = requestAction(
        ActionSpec("permission", "permission", "android_system", code)
    ).content == "granted"
}

/** Platform permission requests are correlated, bounded and never fabricated by the PC. */
data class PermissionRequest(val run: String, val prompt: String, val code: String, val deadline: Long)
class PermissionCoordinator(private val clock: () -> Long) {
    private var pending: PermissionRequest? = null
    @Synchronized fun request(run: String, prompt: String, code: String, allowed: Set<String>, deadline: Long): PermissionRequest {
        require(pending == null && code in allowed && clock() < deadline)
        CoreContracts.id(run); CoreContracts.id(prompt)
        return PermissionRequest(run, prompt, code, deadline).also { pending = it }
    }
    @Synchronized fun snapshot() = pending
    @Synchronized fun complete(run: String, prompt: String, granted: Boolean): Boolean? {
        val p = pending ?: return null
        if (p.run != run || p.prompt != prompt || clock() >= p.deadline) return null
        pending = null; return granted
    }
    @Synchronized fun cancel() { pending = null }
}
