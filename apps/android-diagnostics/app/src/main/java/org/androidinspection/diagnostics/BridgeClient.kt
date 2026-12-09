package org.androidinspection.diagnostics

import android.content.Context
import android.os.Build
import java.net.Socket
import java.net.SocketTimeoutException
import java.nio.ByteBuffer
import java.security.MessageDigest
import java.security.SecureRandom
import java.time.Instant
import java.time.temporal.ChronoUnit
import java.util.UUID
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec
import kotlinx.serialization.json.*

/** Session exists only while the Activity is visible. No background service or network endpoint. */
class BridgeClient(
    private val context: Context,
    private val bootstrapSource: (() -> ByteArray)? = null,
    private val state: (String) -> Unit,
) {
    @Volatile private var running = true
    @Volatile var consent = 0
    @Volatile private var socket: Socket? = null
    private val json = BridgeContracts.json
    private var seq = 0
    private var remoteSeq = -1
    private val seen = linkedMapOf<String, String>()
    private val pending = linkedMapOf<String, Pending>()
    private data class Pending(val value: JsonObject, var time: Long, var retries: Int)
    private lateinit var bootstrap: Bootstrap
    private lateinit var wire: Frames
    private var lastReceive = 0L
    private var lastSend = 0L
    private var started = false
    private var ready = false
    private var measured = false

    fun stop() { running = false; try { socket?.close() } catch (_: Exception) {} }

    fun run() {
        var token = ByteArray(0)
        val file = java.io.File(context.filesDir, "bridge-bootstrap.json")
        try {
            val raw = bootstrapSource?.invoke() ?: run {
                require(file.isFile && file.length() in 1..4096)
                file.readBytes().also { file.delete() }
            }
            bootstrap = json.decodeFromJsonElement<Bootstrap>(BridgeContracts.objectFrom(raw, 4096))
            require(bootstrap.protocol_version == BridgeContracts.VERSION && bootstrap.port in 1..65535)
            require(Regex("^[0-9a-f-]{36}$").matches(bootstrap.session_id))
            require(Regex("^[0-9a-f]{64}$").matches(bootstrap.token))
            token = bootstrap.token.chunked(2).map { it.toInt(16).toByte() }.toByteArray()
            bootstrap = bootstrap.copy(token = "")
            state("Подключение к компьютеру…")
            val connection = Socket()
            socket = connection
            connection.connect(java.net.InetSocketAddress("127.0.0.1", bootstrap.port), 5000)
            connection.soTimeout = 500
            wire = Frames(connection)
            val client = ByteArray(32).also { SecureRandom().nextBytes(it) }.hex()
            wire.send(buildJsonObject {
                put("type", "AUTH_INIT"); put("protocol_version", BridgeContracts.VERSION)
                put("session_id", bootstrap.session_id); put("client_nonce", client)
            })
            val challenge = required(5000)
            require(challenge.keys == setOf("type", "server_nonce", "proof") && challenge["type"]?.jsonPrimitive?.content == "AUTH_CHALLENGE")
            val server = challenge.getValue("server_nonce").jsonPrimitive.content
            require(Regex("^[0-9a-f]{64}$").matches(server))
            val expected = proof(token, "server", bootstrap.session_id, client, server)
            require(MessageDigest.isEqual(expected.toByteArray(), challenge.getValue("proof").jsonPrimitive.content.toByteArray()))
            wire.send(buildJsonObject { put("type", "AUTH_PROOF"); put("proof", proof(token, "client", bootstrap.session_id, client, server)) })
            require(required(5000) == buildJsonObject { put("type", "AUTH_OK") })
            token.fill(0)
            lastReceive = now(); lastSend = now()
            send("HELLO", json.encodeToJsonElement(BridgeHello("0.2.0", Build.VERSION.SDK_INT, listOf("battery.basic"))).jsonObject)
            state("Компьютер подтверждён. Нажмите «Разрешить диагностику».")
            val deadline = now() + 120000
            while (running && now() < deadline) {
                if (now() - lastReceive > 8000) error("connection lost")
                if (now() - lastSend >= 2000) send("HEARTBEAT", buildJsonObject { put("reply", false) })
                for (p in pending.values.toList()) if (now() - p.time >= 2000) {
                    require(p.retries < 2)
                    wire.send(p.value); p.time = now(); p.retries++
                }
                if (consent < 0) { send("ERROR", buildJsonObject { put("code", "CONSENT_DENIED") }); break }
                if (started && consent > 0 && !ready) {
                    send("SESSION_READY", buildJsonObject {})
                    ready = true
                    state("Подключено. Ожидание команды проверки батареи.")
                }
                val frame = wire.receive() ?: continue
                val message = BridgeContracts.decode(frame.toString().toByteArray(Charsets.UTF_8))
                require(message.session_id == bootstrap.session_id)
                val digest = MessageDigest.getInstance("SHA-256").digest(frame.toString().toByteArray()).hex()
                val previous = seen[message.message_id]
                if (previous != null) {
                    require(previous == digest)
                    if (message.type !in setOf("ACK", "HEARTBEAT")) ack(message)
                    continue
                }
                require(message.seq > remoteSeq && seen.size < 256)
                remoteSeq = message.seq; seen[message.message_id] = digest; lastReceive = now()
                when (message.type) {
                    "ACK" -> pending.remove(message.payload.getValue("ack_message_id").jsonPrimitive.content)
                    "HEARTBEAT" -> if (!message.payload.getValue("reply").jsonPrimitive.boolean) send("HEARTBEAT", buildJsonObject { put("reply", true) })
                    "SESSION_START" -> { require(!started); started = true; ack(message) }
                    "TEST_START" -> {
                        require(ready && !measured)
                        measured = true
                        ack(message)
                        state("Читаю батарею через Android API…")
                        val readings = BatteryReader.read(context, message.message_id)
                        readings.forEach { (code, reading) -> send("TEST_RESULT", json.encodeToJsonElement(reading).jsonObject, code, 1) }
                        state("Результат передан. Ожидание завершения и удаления APK.")
                    }
                    "SESSION_COMPLETE" -> { ack(message); state("Сессия завершена. Приложение будет удалено с ПК."); return }
                    else -> error("invalid direction")
                }
            }
            state(if (consent < 0) "Диагностика отменена." else "Связь потеряна или сессия истекла. Данные не сохранялись.")
        } catch (_: Exception) {
            if (running) state("Связь потеряна или подключение отклонено. Повторите сессию на ПК.")
        } finally {
            token.fill(0)
            file.delete()
            java.io.File(context.filesDir, "bridge-bootstrap.tmp").delete()
            pending.clear(); seen.clear()
            stop()
        }
    }

    private fun required(timeout: Long): JsonObject {
        val deadline = now() + timeout
        while (running && now() < deadline) wire.receive()?.let { return it }
        error("timeout")
    }

    private fun ack(m: Message) { send("ACK", buildJsonObject { put("ack_message_id", m.message_id) }) }
    private fun send(type: String, payload: JsonObject, code: String? = null, attempt: Int? = null) {
        val message = Message(BridgeContracts.VERSION, bootstrap.session_id, UUID.randomUUID().toString(), seq++, type, code, attempt, Instant.now().truncatedTo(ChronoUnit.SECONDS).toString(), payload)
        val objectValue = json.encodeToJsonElement(message).jsonObject
        BridgeContracts.decode(objectValue.toString().toByteArray())
        wire.send(objectValue); lastSend = now()
        if (type !in setOf("ACK", "HEARTBEAT")) pending[message.message_id] = Pending(objectValue, now(), 0)
    }

    companion object {
        private fun now() = System.nanoTime() / 1000000
        fun proof(token: ByteArray, role: String, session: String, client: String, server: String, protocol: String = BridgeContracts.VERSION): String {
            require(protocol in setOf("1.1.0", "1.2.0"))
            val mac = Mac.getInstance("HmacSHA256")
            mac.init(SecretKeySpec(token, "HmacSHA256"))
            return mac.doFinal("$role|$protocol|$session|$client|$server".toByteArray(Charsets.US_ASCII)).hex()
        }
        private fun ByteArray.hex() = joinToString("") { "%02x".format(it.toInt() and 255) }
    }

    private class Frames(private val socket: Socket) {
        private var buffer = ByteArray(0)
        fun send(value: JsonObject) {
            val bytes = value.toString().toByteArray(Charsets.UTF_8)
            require(bytes.size in 1..65536)
            socket.getOutputStream().write(ByteBuffer.allocate(4).putInt(bytes.size).array() + bytes)
            socket.getOutputStream().flush()
        }
        fun receive(): JsonObject? {
            while (true) {
                if (buffer.size >= 4) {
                    val length = ByteBuffer.wrap(buffer, 0, 4).int
                    require(length in 1..65536)
                    if (buffer.size >= length + 4) {
                        val raw = buffer.copyOfRange(4, length + 4)
                        buffer = buffer.copyOfRange(length + 4, buffer.size)
                        return BridgeContracts.objectFrom(raw)
                    }
                }
                val chunk = ByteArray(4096)
                val count = try { socket.getInputStream().read(chunk) } catch (_: SocketTimeoutException) { return null }
                require(count > 0)
                buffer += chunk.copyOf(count)
            }
        }
    }
}
