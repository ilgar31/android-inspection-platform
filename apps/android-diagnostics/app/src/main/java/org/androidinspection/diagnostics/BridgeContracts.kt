package org.androidinspection.diagnostics

import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.time.format.ResolverStyle
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.*

@Serializable data class BridgeHello(val app_version: String, val android_api: Int, val capabilities: List<String>)
@Serializable class BridgeEmpty
@Serializable data class BridgeStart(val command: String)
@Serializable data class BridgeHeartbeat(val reply: Boolean)
@Serializable data class BridgeAck(val ack_message_id: String)
@Serializable data class BridgeComplete(val reason: String)
@Serializable data class BridgeFailure(val code: String)
@Serializable data class BridgeReading(
    val command_message_id: String, val sample_id: String,
    val test_version: String, val status: String, val method: String,
    val source: String, val source_version: String, val android_api: Int,
    val value: JsonPrimitive?, val unit: String, val evidence: String?, val reason_code: String?,
)
@Serializable data class Bootstrap(val protocol_version: String, val session_id: String, val port: Int, val token: String)

object BridgeContracts {
    const val VERSION = "1.1.0"
    val json = Json { ignoreUnknownKeys = false; isLenient = false; coerceInputValues = false }
    val fields = linkedMapOf(
        "battery.charge" to "percent", "battery.temperature" to "celsius",
        "battery.voltage" to "millivolts", "battery.charging_state" to "state",
        "battery.power_source" to "state", "battery.present" to "boolean",
        "battery.technology" to "text",
    )
    private val uuid = Regex("^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
    private val utc = DateTimeFormatter.ofPattern("uuuu-MM-dd'T'HH:mm:ss'Z'").withResolverStyle(ResolverStyle.STRICT)

    fun objectFrom(raw: ByteArray, limit: Int = 65536): JsonObject {
        require(raw.isNotEmpty() && raw.size <= limit)
        val text = Charsets.UTF_8.newDecoder().decode(java.nio.ByteBuffer.wrap(raw)).toString()
        Contracts.checkKeys(text)
        return json.parseToJsonElement(text).jsonObject
    }

    fun decode(raw: ByteArray): Message {
        val element = objectFrom(raw)
        for (name in listOf("seq", "attempt")) {
            val value = element[name]
            if (value != JsonNull) {
                val primitive = value as? JsonPrimitive ?: error("number")
                require(!primitive.isString && primitive.intOrNull != null)
            }
        }
        val m = json.decodeFromJsonElement<Message>(element)
        if (m.type in setOf("HELLO", "TEST_RESULT")) {
            val api = m.payload["android_api"]?.jsonPrimitive ?: error("api required")
            require(!api.isString && api.intOrNull != null)
        }
        require(m.protocol_version == VERSION && uuid.matches(m.session_id) && uuid.matches(m.message_id))
        require(m.seq >= 0)
        require(Regex("^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$").matches(m.timestamp))
        require(!m.timestamp.startsWith("0000"))
        LocalDateTime.parse(m.timestamp, utc)
        if (m.type == "TEST_START" || m.type == "TEST_RESULT") {
            require(m.attempt == 1)
            require(if (m.type == "TEST_START") m.test_code == "battery.basic" else m.test_code in fields)
        } else require(m.attempt == null && m.test_code == null)
        when (m.type) {
            "HELLO" -> {
                val p = json.decodeFromJsonElement<BridgeHello>(m.payload)
                require(p.app_version == "0.2.0" && p.android_api in 26..999)
                require(p.capabilities.all { it == "battery.basic" })
            }
            "SESSION_START", "SESSION_READY" -> json.decodeFromJsonElement<BridgeEmpty>(m.payload)
            "TEST_START" -> require(json.decodeFromJsonElement<BridgeStart>(m.payload).command == "battery.basic")
            "HEARTBEAT" -> {
                require(m.payload["reply"]?.jsonPrimitive?.isString == false)
                json.decodeFromJsonElement<BridgeHeartbeat>(m.payload)
            }
            "ACK" -> require(uuid.matches(json.decodeFromJsonElement<BridgeAck>(m.payload).ack_message_id))
            "SESSION_COMPLETE" -> require(json.decodeFromJsonElement<BridgeComplete>(m.payload).reason in setOf("completed", "cancelled", "error"))
            "ERROR" -> require(json.decodeFromJsonElement<BridgeFailure>(m.payload).code in setOf("CONSENT_DENIED", "APP_BACKGROUND", "INVALID_MESSAGE", "MEASUREMENT_FAILED"))
            "TEST_RESULT" -> validateReading(m.test_code!!, json.decodeFromJsonElement(m.payload))
            else -> error("unsupported type")
        }
        return m
    }

    private fun validateReading(code: String, p: BridgeReading) {
        require(uuid.matches(p.command_message_id) && uuid.matches(p.sample_id))
        require(p.test_version == "1.0.0" && p.source_version == "1.0.0" && p.android_api in 26..999)
        require(p.method == "android_api" && p.source == "android.action_battery_changed")
        require(p.unit == fields[code] && p.status in setOf("MEASURED", "UNKNOWN", "ERROR"))
        val v = p.value?.takeUnless { it == JsonNull }
        if (p.status != "MEASURED") {
            require(v == null && p.evidence == null && p.reason_code in setOf("not_available", "permission_denied", "failed"))
            return
        }
        require(v != null && p.evidence == p.source && p.reason_code == null)
        when (p.unit) {
            "percent", "celsius", "millivolts" -> {
                val value = v.doubleOrNull ?: error("numeric")
                require(!v.isString && value.isFinite())
                require(when (p.unit) {
                    "percent" -> value in 0.0..100.0
                    "celsius" -> value in -50.0..150.0
                    else -> value in 1.0..30000.0
                })
            }
            "boolean" -> require(!v.isString && v.booleanOrNull != null)
            else -> {
                require(v.isString && v.content.length in 1..64 && v.content.all { it.code >= 32 && it.code != 127 })
                if (code == "battery.charging_state") require(v.content in setOf("charging", "discharging", "not_charging", "full"))
                if (code == "battery.power_source") require(v.content in setOf("battery", "ac", "usb", "wireless", "dock", "multiple"))
            }
        }
    }
}
