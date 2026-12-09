package org.androidinspection.release

import android.app.ActivityManager
import android.content.Context
import java.util.UUID
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import kotlinx.serialization.json.JsonPrimitive
import org.androidinspection.core.*
import org.androidinspection.diagnostics.BatteryReader

/** Only two passive readers. No CPU/RAM load, file scan or runtime permissions. */
class AndroidModules(private val context: Context) : ModuleRunner {
    private val worker = Executors.newSingleThreadExecutor { task -> Thread(task, "inspection-core-module") }
    private var current: Cancellation? = null
    private var running: CountDownLatch? = null

    override fun start(code: String, mode: String, execution: WorkContext, completed: (Observation?, String?) -> Unit): WorkHandle {
        check(running?.count != 1L)
        val token = execution.cancellation
        current = token
        val done = AtomicBoolean(false)
        val began = AtomicBoolean(false)
        val exited = CountDownLatch(1); running = exited
        val future = worker.submit {
            began.set(true)
            var observation: Observation? = null
            var error: String? = null
            try {
                if (!token.cancelled.get()) observation = when (code) {
                    "battery.basic" -> battery(mode, execution)
                    "memory.basic" -> memory(mode, execution)
                    else -> throw IllegalArgumentException("unsupported test")
                }
            } catch (_: SecurityException) { error = "permission_denied" }
              catch (_: Exception) { error = "failed" }
            finally {
                // Native reader has returned and all module resources are released.
                done.set(true); exited.countDown()
            }
            completed(observation, error)
        }
        return object : WorkHandle {
            override fun cancel() {
                token.cancelled.set(true); future.cancel(true)
                if (!began.get()) { done.set(true); exited.countDown() }
            }
            override fun done() = done.get()
        }
    }
    override fun close() { current?.cancelled?.set(true); worker.shutdownNow() }
    fun awaitStopped(seconds: Long): Boolean {
        val nativeStopped = running?.await(seconds, TimeUnit.SECONDS) ?: true
        return nativeStopped && worker.awaitTermination(seconds, TimeUnit.SECONDS)
    }
    private fun battery(mode: String, execution: WorkContext): Observation {
        if (mode == "manual") {
            val value = execution.requestAction(ActionSpec("number", "charge_percent"))
            execution.checkpoint()
            val metrics = CoreContracts.units.getValue("battery.basic").map { (code, unit) ->
                val available = code == "battery.charge"
                Metric(code, if (available) value else null, unit, if (available) "MEASURED" else "UNKNOWN",
                    if (available) "operator.observed_charge" else null, if (available) null else "not_collected_manually")
            }
            return Observation(metrics, "manual", "operator.reported", UUID.randomUUID().toString())
        }
        execution.progress()
        val values = BatteryReader.read(context, UUID.randomUUID().toString())
        execution.checkpoint()
        val metrics = values.map { (code, reading) -> Metric(code, reading.value, reading.unit,
            reading.status, reading.evidence, reading.reason_code) }
        return Observation(metrics, "android_api", "android.action_battery_changed", UUID.randomUUID().toString())
    }
    private fun memory(mode: String, execution: WorkContext): Observation {
        if (mode == "interactive") execution.requestAction(ActionSpec("confirm", "confirm_memory"))
        execution.progress()
        val manager = context.getSystemService(Context.ACTIVITY_SERVICE) as? ActivityManager
            ?: return Observation(CoreContracts.units.getValue("memory.basic").map { (code, unit) ->
                Metric(code, null, unit, "UNKNOWN", null, "not_available") }, "android_api", "android.activity_manager", null)
        val info = ActivityManager.MemoryInfo()
        manager.getMemoryInfo(info) // Never return the zero-initialized object on an exception.
        execution.checkpoint()
        if (info.totalMem <= 0) return Observation(
            CoreContracts.units.getValue("memory.basic").map { (code, unit) ->
                Metric(code, null, unit, "UNKNOWN", null, "not_available")
            }, "android_api", "android.activity_manager", null)
        val values = linkedMapOf("memory.total" to JsonPrimitive(info.totalMem),
            "memory.available" to JsonPrimitive(info.availMem), "memory.threshold" to JsonPrimitive(info.threshold),
            "memory.low" to JsonPrimitive(info.lowMemory))
        val metrics = values.map { (code, value) -> Metric(code, value,
            CoreContracts.units.getValue("memory.basic").getValue(code), "MEASURED", "android.activity_manager.get_memory_info", null) }
        CoreContracts.validateMetrics("memory.basic", metrics)
        return Observation(metrics, "android_api", "android.activity_manager", UUID.randomUUID().toString())
    }
}
