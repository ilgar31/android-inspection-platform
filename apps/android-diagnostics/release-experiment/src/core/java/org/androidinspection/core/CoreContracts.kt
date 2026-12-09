package org.androidinspection.core

import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.time.format.ResolverStyle
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.*
import org.androidinspection.diagnostics.BridgeContracts

@Serializable data class Limits(
    val session_s: Int = 900, val consent_s: Int = 60, val test_s: Int = 10,
    val user_s: Int = 120, val background_s: Int = 30, val cancel_s: Int = 5,
) {
    fun validate() {
        require(session_s in 1..900 && consent_s in 1..60 && test_s in 1..120)
        require(user_s in 1..300 && background_s in 1..30 && cancel_s in 1..5)
    }
}
@Serializable data class Descriptor(val code: String, val version: String, val modes: List<String>, val result_schema: String, val min_api: Int = 26, val permissions: List<String> = emptyList())
@Serializable data class Metric(val code: String, val value: JsonPrimitive?, val unit: String, val status: String, val evidence: String?, val reason_code: String?)
@Serializable data class Prompt(val prompt_id: String, val kind: String, val actor: String, val label_code: String, val permission: String? = null,
    val choices: List<String> = emptyList(), val minimum: Double = 0.0, val maximum: Double = 100.0)
@Serializable data class Hello(val app_version: String, val android_api: Int, val tests: List<Descriptor>)
@Serializable data class SessionStart(val tests: List<String>, val limits: Limits)
@Serializable data class Ready(val consent_id: String, val tests: List<String>)
@Serializable data class Start(val run_id: String, val test_version: String, val mode: String, val parameters: JsonObject = buildJsonObject {})
@Serializable data class Skip(val run_id: String, val test_version: String, val mode: String, val parameters: JsonObject = buildJsonObject {}, val reason: String)
@Serializable data class Event(val run_id: String, val command_message_id: String, val event: String, val progress: Int? = null, val prompt: Prompt? = null, val observations: List<Metric> = emptyList())
@Serializable data class Action(val run_id: String, val command_message_id: String, val prompt_id: String, val actor: String, val value: JsonPrimitive)
@Serializable data class Cancel(val run_id: String, val command_message_id: String, val reason: String)
@Serializable data class Result(
    val run_id: String, val command_message_id: String, val test_version: String, val mode: String,
    val status: String, val method: String, val source: String?, val source_version: String,
    val criterion_id: String?, val sample_id: String?, val metrics: List<Metric>,
    val reason_code: String?, val elapsed_ms: Int,
)
@Serializable data class SessionEvent(val state: String, val reason: String)
@Serializable data class ReasonPayload(val reason: String)
@Serializable data class Rejected(val command_message_id: String, val run_id: String?, val code: String)
@Serializable data class Ack(val ack_message_id: String)
@Serializable data class Heartbeat(val reply: Boolean)
@Serializable data class Failure(val code: String)
@Serializable data class CoreMessage(
    val protocol_version: String, val session_id: String, val message_id: String, val seq: Int,
    val type: String, val test_code: String?, val attempt: Int?, val timestamp: String, val payload: JsonObject,
)

object CoreContracts {
    const val VERSION = "1.2.0"
    val json = BridgeContracts.json
    val descriptors = listOf(
        Descriptor("battery.basic", "1.0.0", listOf("automatic", "manual"), "battery.basic.v1"),
        Descriptor("memory.basic", "1.0.0", listOf("automatic", "interactive"), "memory.basic.v1"),
    )
    val registry = descriptors.associateBy { it.code }
    val units = mapOf(
        "battery.basic" to BridgeContracts.fields,
        "memory.basic" to linkedMapOf("memory.total" to "bytes", "memory.available" to "bytes", "memory.threshold" to "bytes", "memory.low" to "boolean"),
    )
    val statuses = setOf("MEASURED", "PASS", "FAIL", "ERROR", "SKIPPED", "UNSUPPORTED", "UNKNOWN", "CANCELLED", "INTERRUPTED")
    private val uuid = Regex("^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
    private val identifier = Regex("^[a-z][a-z0-9._-]{0,63}$")
    private val reason = Regex("^[a-z][a-z0-9_]{0,63}$")
    private val errorCode = Regex("^[A-Z][A-Z0-9_]{0,63}$")
    private val utc = DateTimeFormatter.ofPattern("uuuu-MM-dd'T'HH:mm:ss'Z'").withResolverStyle(ResolverStyle.STRICT)
    fun id(value: String) { require(uuid.matches(value)) }
    fun reason(value: String) { require(reason.matches(value)) }
    fun objectFrom(raw: ByteArray) = BridgeContracts.objectFrom(raw)
    inline fun <reified T> payload(value: T): JsonObject = json.encodeToJsonElement(value).jsonObject

    private fun primitiveTypes(value: JsonElement, key: String = "") {
        val numbers = setOf("seq", "attempt", "android_api", "min_api", "elapsed_ms", "progress", "session_s", "consent_s", "test_s", "user_s", "background_s", "cancel_s")
        when (value) {
            is JsonObject -> value.forEach { (k, v) -> primitiveTypes(v, k) }
            is JsonArray -> value.forEach { primitiveTypes(it) }
            is JsonPrimitive -> if (value != JsonNull) {
                if (key in numbers) require(!value.isString && value.intOrNull != null)
                if (key == "reply") require(!value.isString && value.booleanOrNull != null)
            }
        }
    }
    fun decode(raw: ByteArray): CoreMessage {
        val obj = objectFrom(raw); primitiveTypes(obj)
        val m = json.decodeFromJsonElement<CoreMessage>(obj)
        require(m.protocol_version == VERSION && m.seq >= 0)
        id(m.session_id); id(m.message_id)
        require(!m.timestamp.startsWith("0000") && Regex("^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$").matches(m.timestamp))
        LocalDateTime.parse(m.timestamp, utc)
        val attemptType = m.type in setOf("TEST_START", "TEST_SKIP", "TEST_EVENT", "ACTION_RESPONSE", "TEST_CANCEL", "TEST_RESULT")
        if (attemptType) require(m.test_code != null && identifier.matches(m.test_code) && m.attempt != null && m.attempt in 1..10)
        else require(m.test_code == null && m.attempt == null)
        val p = m.payload
        when (m.type) {
            "HELLO" -> {
                val h = json.decodeFromJsonElement<Hello>(p)
                require(h.app_version == "0.3.0" && h.android_api in 26..999 && h.tests.size in 1..32 && h.tests.distinctBy { it.code }.size == h.tests.size)
                h.tests.forEach { require(identifier.matches(it.code) && it.version == "1.0.0" && it.modes.size in 1..3 && it.modes.all { mode -> mode in setOf("automatic", "manual", "interactive") } && identifier.matches(it.result_schema) && it.min_api in 26..999) }
                h.tests.forEach { require(it.permissions.size <= 8 && it.permissions.all { permission -> identifier.matches(permission) }) }
            }
            "SESSION_START" -> {
                val s = json.decodeFromJsonElement<SessionStart>(p); s.limits.validate()
                require(s.tests.size in 1..32 && s.tests.distinct().size == s.tests.size && s.tests.all { identifier.matches(it) })
            }
            "SESSION_READY" -> { val r = json.decodeFromJsonElement<Ready>(p); id(r.consent_id); require(r.tests.size in 1..32 && r.tests.all { identifier.matches(it) }) }
            "TEST_START" -> validateStart(m.test_code!!, json.decodeFromJsonElement<Start>(p))
            "TEST_SKIP" -> {
                val s = json.decodeFromJsonElement<Skip>(p); reason(s.reason)
                validateStart(m.test_code!!, Start(s.run_id, s.test_version, s.mode, s.parameters))
            }
            "TEST_EVENT" -> {
                val e = json.decodeFromJsonElement<Event>(p); id(e.run_id); id(e.command_message_id)
                require(e.event in setOf("STARTED", "PROGRESS", "OBSERVATION", "WAITING_USER", "WAITING_PERMISSION", "PAUSED", "RESUMED", "CANCELLING"))
                require(e.progress == null || e.progress in 0..100)
                require((e.event in setOf("WAITING_USER", "WAITING_PERMISSION")) == (e.prompt != null))
                require(e.event == "OBSERVATION" || e.observations.isEmpty())
                e.prompt?.let { id(it.prompt_id); require(it.kind in setOf("number", "confirm", "choice", "permission") && it.actor in setOf("phone", "desktop", "android_system") && identifier.matches(it.label_code)); it.permission?.let { value -> require(identifier.matches(value)) }
                    require(it.minimum.isFinite() && it.maximum.isFinite() && it.minimum >= -1000000 && it.maximum <= 1000000 && it.minimum <= it.maximum)
                    require(it.choices.size <= 8 && it.choices.distinct().size == it.choices.size && it.choices.all { value -> identifier.matches(value) })
                    require((it.kind == "choice") == it.choices.isNotEmpty()) }
                validateMetrics(m.test_code!!, e.observations)
            }
            "ACTION_RESPONSE" -> {
                val a = json.decodeFromJsonElement<Action>(p); id(a.run_id); id(a.command_message_id); id(a.prompt_id)
                require(a.actor in setOf("phone", "desktop", "android_system"))
                require(if (a.value.isString) identifier.matches(a.value.content) else a.value != JsonNull && (a.value.booleanOrNull != null || a.value.doubleOrNull?.isFinite() == true))
            }
            "TEST_CANCEL" -> { val c = json.decodeFromJsonElement<Cancel>(p); id(c.run_id); id(c.command_message_id); reason(c.reason) }
            "TEST_RESULT" -> validateResult(m.test_code!!, json.decodeFromJsonElement<Result>(p))
            "SESSION_EVENT" -> { val e = json.decodeFromJsonElement<SessionEvent>(p); require(e.state in setOf("PAUSED", "READY")); reason(e.reason) }
            "SESSION_CANCEL", "SESSION_COMPLETE" -> reason(json.decodeFromJsonElement<ReasonPayload>(p).reason)
            "COMMAND_REJECTED" -> { val r = json.decodeFromJsonElement<Rejected>(p); id(r.command_message_id); r.run_id?.let { id(it) }; require(errorCode.matches(r.code)) }
            "ACK" -> id(json.decodeFromJsonElement<Ack>(p).ack_message_id)
            "HEARTBEAT" -> json.decodeFromJsonElement<Heartbeat>(p)
            "ERROR" -> require(errorCode.matches(json.decodeFromJsonElement<Failure>(p).code))
            else -> error("unknown type")
        }
        return m
    }
    private fun validateStart(code: String, s: Start) {
        id(s.run_id); require(s.test_version == "1.0.0" && s.parameters.isEmpty() && s.mode in (registry[code]?.modes ?: emptyList()))
    }
    fun validateMetrics(code: String, metrics: List<Metric>) {
        require(metrics.size <= 32)
        val fields = units[code] ?: error("unknown schema")
        for (m in metrics) {
            require(fields[m.code] == m.unit && m.status in setOf("MEASURED", "UNKNOWN", "ERROR", "UNSUPPORTED"))
            m.evidence?.let { require(identifier.matches(it)) }; m.reason_code?.let { reason(it) }
            if (m.status != "MEASURED") { require(m.value == null && m.evidence == null && m.reason_code != null); continue }
            require(m.value != null && m.value != JsonNull && m.evidence != null && m.reason_code == null)
            val v = m.value
            when (m.unit) {
                "percent", "celsius", "millivolts", "bytes" -> {
                    require(!v.isString && v.booleanOrNull == null)
                    val number = v.double; require(number.isFinite())
                    val range = when (m.unit) { "percent" -> 0.0..100.0; "celsius" -> -50.0..150.0; "millivolts" -> 1.0..30000.0; else -> 0.0..9007199254740991.0 }
                    require(number in range)
                    if (m.unit == "bytes") require(v.longOrNull != null)
                }
                "boolean" -> require(!v.isString && v.booleanOrNull != null)
                "text" -> require(v.isString && v.content.length in 1..64 && v.content.all { it.code >= 32 && it.code != 127 })
                "state" -> require(v.isString && v.content in if (m.code == "battery.charging_state") setOf("charging", "discharging", "not_charging", "full") else setOf("battery", "ac", "usb", "wireless", "dock", "multiple"))
            }
        }
        val total = metrics.find { it.code == "memory.total" }?.value?.longOrNull
        val available = metrics.find { it.code == "memory.available" }?.value?.longOrNull
        require(total == null || available == null || available <= total)
    }
    fun validateResult(code: String, r: Result) {
        id(r.run_id); id(r.command_message_id); r.sample_id?.let { id(it) }
        require(r.test_version == "1.0.0" && r.source_version == "1.0.0" && r.mode in setOf("automatic", "manual", "interactive"))
        require(r.status in statuses && r.method in setOf("android_api", "manual", "unavailable") && r.elapsed_ms in 0..900000)
        r.source?.let { require(identifier.matches(it)) }; r.criterion_id?.let { require(identifier.matches(it)) }; r.reason_code?.let { reason(it) }
        validateMetrics(code, r.metrics); require(r.metrics.distinctBy { it.code }.size == r.metrics.size)
        if (r.status in setOf("MEASURED", "PASS", "FAIL")) require(r.metrics.map { it.code }.toSet() == units.getValue(code).keys)
        val measured = r.metrics.filter { it.status == "MEASURED" }
        if (measured.isNotEmpty()) require(r.sample_id != null && r.source != null && r.method != "unavailable")
        if (measured.isNotEmpty() && r.mode == "manual") require(r.method == "manual")
        if (r.status in setOf("MEASURED", "PASS", "FAIL")) require(measured.isNotEmpty() && r.reason_code == null) else require(r.reason_code != null)
        require((r.status in setOf("PASS", "FAIL")) == (r.criterion_id != null))
        if (r.method == "manual") require(r.mode == "manual" && r.source == "operator.reported")
        if (r.method == "android_api") require(r.source == if (code == "battery.basic") "android.action_battery_changed" else "android.activity_manager")
        if (r.mode == "manual") require(measured.all { it.code == "battery.charge" })
    }
}
