package org.androidinspection.release

import android.content.Context
import android.os.Process
import android.os.SystemClock
import java.net.Socket
import java.net.SocketTimeoutException
import java.nio.ByteBuffer
import java.security.MessageDigest
import java.security.SecureRandom
import java.time.Instant
import java.time.temporal.ChronoUnit
import java.util.UUID
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import kotlinx.serialization.json.*
import org.androidinspection.core.*
import org.androidinspection.diagnostics.Bootstrap
import org.androidinspection.diagnostics.BridgeClient

object CoreOwner {
    private var instance: CoreRuntime? = null
    @Synchronized fun get(context: Context): CoreRuntime = instance ?: CoreRuntime(context.applicationContext).also { instance = it; it.start() }
}

class CoreRuntime(private val context: Context) {
    private data class Outgoing(val kind: String, val payload: JsonObject, val code: String?, val attempt: Int?)
    private data class Pending(val value: JsonObject, var sent: Long, var retries: Int)
    private val outbound = ArrayBlockingQueue<Outgoing>(32)
    private val modules = AndroidModules(context)
    private val watchdog = Executors.newSingleThreadScheduledExecutor { task -> Thread(task, "inspection-core-watchdog") }
    private val started = AtomicBoolean(false)
    @Volatile private var running = true
    @Volatile private var socket: Socket? = null
    @Volatile private var lastReceive = 0L
    @Volatile private var closeAt: Long? = null
    @Volatile var lastError: String? = null
        private set
    val permissions = PermissionCoordinator(SystemClock::elapsedRealtime)
    val controller = SessionController(SystemClock::elapsedRealtime, modules, { kind, payload, code, attempt ->
        if (!outbound.offer(Outgoing(kind, payload, code, attempt))) abort("OUTBOX_LIMIT", false)
    }, ::abort)
    val permissionPort = AndroidPermissionPort(context, controller, permissions)

    fun start() {
        if (started.compareAndSet(false, true)) Thread(::run, "inspection-core-channel").start()
    }
    private fun now() = SystemClock.elapsedRealtime()
    private fun abort(code: String, unresponsive: Boolean) {
        if (closeAt != null && !unresponsive) return
        lastError = code
        controller.lost()
        modules.close(); permissionPort.cancel()
        if (unresponsive) {
            // Only our own process, only after the actual work failed to stop.
            Process.killProcess(Process.myPid())
            return
        }
        closeAt = now() + 200
    }
    private fun run() {
        var token = ByteArray(0)
        try {
            val raw = ReleaseBootstrap.gate(context).consume()
            val bootstrap = try { CoreContracts.json.decodeFromJsonElement<Bootstrap>(CoreContracts.objectFrom(raw)) }
                finally { raw.fill(0) }
            require(bootstrap.protocol_version == CoreContracts.VERSION && bootstrap.port in 1..65535)
            CoreContracts.id(bootstrap.session_id)
            controller.bindSession(bootstrap.session_id)
            require(Regex("^[0-9a-f]{64}$").matches(bootstrap.token))
            token = bootstrap.token.chunked(2).map { it.toInt(16).toByte() }.toByteArray()
            val connection = Socket(); socket = connection
            connection.connect(java.net.InetSocketAddress("127.0.0.1", bootstrap.port), 5000)
            connection.soTimeout = 100
            val frames = Frames(connection)
            fun required(timeout: Long): JsonObject {
                val until = now() + timeout
                while (running && now() < until) frames.receive()?.let { return it }
                error("handshake timeout")
            }
            val nonce = ByteArray(32).also { SecureRandom().nextBytes(it) }.hex()
            frames.send(buildJsonObject { put("type", "AUTH_INIT"); put("protocol_version", CoreContracts.VERSION)
                put("session_id", bootstrap.session_id); put("client_nonce", nonce) })
            val challenge = required(5000)
            require(challenge.keys == setOf("type", "server_nonce", "proof") && challenge["type"]?.jsonPrimitive?.content == "AUTH_CHALLENGE")
            val server = challenge.getValue("server_nonce").jsonPrimitive.content
            require(Regex("^[0-9a-f]{64}$").matches(server))
            val proof = BridgeClient.proof(token, "server", bootstrap.session_id, nonce, server, CoreContracts.VERSION)
            require(MessageDigest.isEqual(proof.toByteArray(), challenge.getValue("proof").jsonPrimitive.content.toByteArray()))
            frames.send(buildJsonObject { put("type", "AUTH_PROOF"); put("proof", BridgeClient.proof(token, "client", bootstrap.session_id, nonce, server, CoreContracts.VERSION)) })
            require(required(5000) == buildJsonObject { put("type", "AUTH_OK") })
            token.fill(0)
            var seq = 0; var remoteSeq = -1; var received = 0
            var lastSend = now(); lastReceive = now()
            val pending = linkedMapOf<String, Pending>()
            val seen = linkedMapOf<String, String>()
            var completionId: String? = null
            fun send(kind: String, payload: JsonObject, code: String? = null, attempt: Int? = null) {
                require(seq < 8192)
                if (kind !in setOf("ACK", "HEARTBEAT")) require(pending.size < 32)
                val m = CoreMessage(CoreContracts.VERSION, bootstrap.session_id, UUID.randomUUID().toString(), seq++, kind, code, attempt,
                    Instant.now().truncatedTo(ChronoUnit.SECONDS).toString(), payload)
                val obj = CoreContracts.payload(m)
                CoreContracts.decode(obj.toString().toByteArray())
                frames.send(obj); lastSend = now()
                if (kind !in setOf("ACK", "HEARTBEAT")) pending[m.message_id] = Pending(obj, now(), 0)
                if (kind == "SESSION_COMPLETE") completionId = m.message_id
            }
            fun ack(m: CoreMessage) = send("ACK", CoreContracts.payload(Ack(m.message_id)))
            watchdog.scheduleWithFixedDelay({
                try {
                    controller.tick()
                    if (now() - lastReceive >= 8000) abort("HEARTBEAT_TIMEOUT", false)
                    if (closeAt?.let { now() >= it } == true) { running = false; socket?.close() }
                } catch (_: Exception) { abort("WATCHDOG_ERROR", false) }
            }, 100, 100, TimeUnit.MILLISECONDS)
            send("HELLO", CoreContracts.payload(Hello("0.3.0", android.os.Build.VERSION.SDK_INT, CoreContracts.descriptors)))
            while (running) {
                while (true) {
                    val o = outbound.poll() ?: break
                    send(o.kind, o.payload, o.code, o.attempt)
                }
                if (completionId != null && pending.isEmpty()) break
                val time = now()
                if (time - lastSend >= 2000) send("HEARTBEAT", CoreContracts.payload(Heartbeat(false)))
                for (p in pending.values.toList()) if (time - p.sent >= 2000) {
                    require(p.retries < 2); frames.send(p.value); p.sent = time; p.retries++
                }
                val obj = frames.receive() ?: continue
                val m = CoreContracts.decode(obj.toString().toByteArray())
                require(m.session_id == bootstrap.session_id)
                val digest = MessageDigest.getInstance("SHA-256").digest(canonical(obj).toString().toByteArray()).hex()
                val old = seen[m.message_id]
                if (old != null) {
                    require(old == digest); lastReceive = now()
                    if (m.type !in setOf("ACK", "HEARTBEAT")) ack(m)
                    continue
                }
                require(m.seq > remoteSeq && received < 8192)
                remoteSeq = m.seq; received++; seen[m.message_id] = digest
                if (seen.size > 512) seen.remove(seen.keys.first())
                lastReceive = now()
                when (m.type) {
                    "ACK" -> pending.remove(m.payload.getValue("ack_message_id").jsonPrimitive.content)
                    "HEARTBEAT" -> if (!m.payload.getValue("reply").jsonPrimitive.boolean) send("HEARTBEAT", CoreContracts.payload(Heartbeat(true)))
                    else -> { ack(m); controller.receive(m) }
                }
            }
        } catch (_: Exception) {
            if (lastError == null) lastError = "CONNECTION_LOST"
        } finally {
            running = false; token.fill(0)
            try { socket?.close() } catch (_: Exception) {}
            controller.closed(); permissionPort.cancel(); modules.close()
            watchdog.shutdownNow()
            if (!modules.awaitStopped(5)) Process.killProcess(Process.myPid())
            watchdog.awaitTermination(1, TimeUnit.SECONDS)
            outbound.clear(); ReleaseBootstrap.gate(context).close()
        }
    }
    private fun canonical(value: JsonElement): JsonElement = when (value) {
        is JsonObject -> JsonObject(value.toSortedMap().mapValues { canonical(it.value) })
        is JsonArray -> JsonArray(value.map { canonical(it) })
        else -> value
    }
    private fun ByteArray.hex() = joinToString("") { "%02x".format(it.toInt() and 255) }
    private class Frames(private val socket: Socket) {
        private var buffer = ByteArray(0)
        fun send(obj: JsonObject) {
            val data = obj.toString().toByteArray(Charsets.UTF_8); require(data.size in 1..65536)
            socket.getOutputStream().write(ByteBuffer.allocate(4).putInt(data.size).array() + data)
            socket.getOutputStream().flush()
        }
        fun receive(): JsonObject? {
            while (true) {
                if (buffer.size >= 4) {
                    val size = ByteBuffer.wrap(buffer, 0, 4).int; require(size in 1..65536)
                    if (buffer.size >= size + 4) {
                        val raw = buffer.copyOfRange(4, size + 4); buffer = buffer.copyOfRange(size + 4, buffer.size)
                        return CoreContracts.objectFrom(raw)
                    }
                }
                val bytes = ByteArray(4096)
                val count = try { socket.getInputStream().read(bytes) } catch (_: SocketTimeoutException) { return null }
                require(count > 0); buffer += bytes.copyOf(count)
            }
        }
    }
}
