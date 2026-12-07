package org.androidinspection.diagnostics

import java.nio.ByteBuffer
import java.nio.charset.CodingErrorAction
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.time.format.ResolverStyle
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.*

@Serializable data class Measurement(val value: Double?, val unit: String)
@Serializable data class Evidence(val reference: String)
@Serializable data class ResultPayload(
    val test_version: String,
    val status: String,
    val method: String,
    val source: String?,
    val source_version: String?,
    val measurement: Measurement?,
    val evidence: Evidence?,
    val criterion: String?,
    val reason_code: String?,
)
@Serializable data class HelloPayload(val client_version: String, val nonce: String, val capabilities: List<String>)
@Serializable data class AckPayload(val ack_message_id: String)
@Serializable data class CompletePayload(val reason: String)
@Serializable data class Message(
    val protocol_version: String,
    val session_id: String,
    val message_id: String,
    val seq: Int,
    val type: String,
    val test_code: String?,
    val attempt: Int?,
    val timestamp: String,
    val payload: JsonObject,
)

class ContractException(val code: String) : IllegalArgumentException(code)

/** Contract-only decoder. It neither authenticates a peer nor opens a USB/socket connection. */
object Contracts {
    const val PROTOCOL_VERSION = "1.0.0"
    const val MAX_MESSAGE_BYTES = 65536
    private val json = Json { ignoreUnknownKeys = false; isLenient = false; coerceInputValues = false }
    private val identifier = Regex("^[a-z][a-z0-9._-]{0,63}$")
    private val uuid = Regex("^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
    private val version = Regex("^[0-9]{1,3}\\.[0-9]{1,3}\\.[0-9]{1,3}$")
    private val timestamp = Regex("^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")
    private val utcFormat = DateTimeFormatter.ofPattern("uuuu-MM-dd'T'HH:mm:ss'Z'").withResolverStyle(ResolverStyle.STRICT)

    fun decode(raw: ByteArray, expectedSessionId: String? = null): Message {
        if (raw.size > MAX_MESSAGE_BYTES) throw ContractException("MESSAGE_TOO_LARGE")
        val message = try {
            val text = Charsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                .decode(ByteBuffer.wrap(raw)).toString()
            checkKeys(text)
            val element = json.parseToJsonElement(text)
            // Kotlin serializers otherwise accept quoted numbers. Inspect numeric primitives first.
            val root = element.jsonObject
            requireNumber(root["seq"])
            if (root["attempt"] != JsonNull) requireNumber(root["attempt"])
            root["payload"]?.jsonObject?.get("measurement")?.let { measurement ->
                if (measurement != JsonNull) {
                    measurement.jsonObject["value"]?.let { if (it != JsonNull) requireNumber(it) }
                }
            }
            val decoded = json.decodeFromJsonElement<Message>(element)
            validate(decoded)
            decoded
        } catch (_: Exception) {
            throw ContractException("INVALID_MESSAGE")
        }
        if (expectedSessionId != null) {
            if (!uuid.matches(expectedSessionId)) throw ContractException("INVALID_SESSION_CONTEXT")
            if (message.session_id != expectedSessionId) throw ContractException("SESSION_MISMATCH")
        }
        return message
    }

    fun encode(message: Message): ByteArray = json.encodeToString(message).toByteArray(Charsets.UTF_8).also { decode(it) }

    private fun requireNumber(value: JsonElement?) {
        val primitive = value as? JsonPrimitive ?: error("number required")
        require(!primitive.isString && primitive.doubleOrNull?.isFinite() == true)
    }

    private fun validate(m: Message) {
        require(m.protocol_version == PROTOCOL_VERSION && uuid.matches(m.session_id) && uuid.matches(m.message_id))
        require(m.seq >= 0 && (m.attempt == null || m.attempt >= 1))
        require(m.test_code == null || identifier.matches(m.test_code))
        require(timestamp.matches(m.timestamp))
        LocalDateTime.parse(m.timestamp, utcFormat)
        require(!m.timestamp.startsWith("0000"))
        when (m.type) {
            "TEST_RESULT" -> {
                require(m.test_code != null && m.attempt != null)
                validateResult(json.decodeFromJsonElement<ResultPayload>(m.payload))
            }
            "HELLO" -> {
                require(m.test_code == null && m.attempt == null)
                val p = json.decodeFromJsonElement<HelloPayload>(m.payload)
                require(version.matches(p.client_version) && uuid.matches(p.nonce))
                require(p.capabilities.size <= 32 && p.capabilities.all { identifier.matches(it) })
            }
            "ACK" -> {
                require((m.test_code == null) == (m.attempt == null))
                require(uuid.matches(json.decodeFromJsonElement<AckPayload>(m.payload).ack_message_id))
            }
            "SESSION_COMPLETE" -> {
                require(m.test_code == null && m.attempt == null)
                require(json.decodeFromJsonElement<CompletePayload>(m.payload).reason in setOf("completed", "cancelled", "error"))
            }
            else -> error("unsupported type")
        }
    }

    private fun validateResult(p: ResultPayload) {
        require(version.matches(p.test_version))
        require(p.status in setOf("MEASURED", "PASS", "FAIL", "UNKNOWN", "SKIPPED", "ERROR", "UNSUPPORTED"))
        require(p.method in setOf("android_api", "adb", "manual", "unavailable"))
        require(p.reason_code == null || p.reason_code in setOf("not_available", "not_run", "permission_denied", "cancelled", "failed", "not_supported"))
        require(p.source == null || identifier.matches(p.source))
        require(p.source_version == null || version.matches(p.source_version))
        require(p.criterion == null || identifier.matches(p.criterion))
        require(p.evidence == null || identifier.matches(p.evidence.reference))
        val value = p.measurement?.value
        p.measurement?.let { require(it.unit in setOf("percent", "celsius", "bytes")) }
        if (p.status in setOf("MEASURED", "PASS", "FAIL")) {
            require(value != null && p.source != null && p.source_version != null && p.evidence != null)
            require(p.method != "unavailable" && p.reason_code == null)
        } else {
            require(value == null && p.reason_code != null)
        }
        if (p.status in setOf("PASS", "FAIL")) require(p.criterion != null) else require(p.criterion == null)
        if (value != null) {
            require(value.isFinite())
            when (p.measurement.unit) {
                "percent" -> require(value in 0.0..100.0)
                "celsius" -> require(value in -50.0..150.0)
                "bytes" -> require(value >= 0 && value <= 9007199254740991.0 && value % 1.0 == 0.0)
            }
        }
    }

    /** Detect duplicate (including escaped) object keys before the JSON library overwrites them. */
    internal fun checkKeys(text: String) {
        val stack = mutableListOf<MutableSet<String>?>()
        var index = 0
        while (index < text.length) {
            when (text[index]) {
                '{' -> { stack.add(mutableSetOf()); require(stack.size <= 64) }
                '[' -> { stack.add(null); require(stack.size <= 64) }
                '}', ']' -> { require(stack.isNotEmpty()); stack.removeAt(stack.lastIndex) }
                '"' -> {
                    val start = index++
                    while (index < text.length && text[index] != '"') {
                        if (text[index] == '\\') index++
                        index++
                    }
                    require(index < text.length)
                    var next = index + 1
                    while (next < text.length && text[next].isWhitespace()) next++
                    if (next < text.length && text[next] == ':') {
                        val key = json.decodeFromString<String>(text.substring(start, index + 1))
                        require(stack.lastOrNull()?.add(key) == true)
                    }
                }
            }
            index++
        }
        require(stack.isEmpty())
    }
}
