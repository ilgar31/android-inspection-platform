package org.androidinspection.release

import java.security.PublicKey
import java.security.SecureRandom
import java.security.Signature
import java.util.Base64
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.*
import org.androidinspection.diagnostics.Bootstrap
import org.androidinspection.diagnostics.BridgeContracts

@Serializable data class SignedEnvelope(val payload: String, val signature: String)
/** Monotonic, single-use, process-local gate. Shell UID is only an outer IPC fence. */
class BootstrapGate(private val key: PublicKey, private val protocol: String = "1.1.0", private val clock: () -> Long) {
    init { require(protocol in setOf("1.1.0", "1.2.0")) }
    private var phase = "IDLE"
    private var nonce = ""
    private var issued = 0L
    private var deadline = 0L
    private var pending = ByteArray(0)
    private val hex = Regex("^[0-9a-f]{64}$")

    @Synchronized fun challenge(): String {
        require(phase == "IDLE")
        nonce = ByteArray(32).also { SecureRandom().nextBytes(it) }
            .joinToString("") { "%02x".format(it.toInt() and 255) }
        issued = clock(); deadline = issued + 60000; phase = "CHALLENGE"
        return nonce
    }

    @Synchronized fun reserve() {
        require(state() == "CHALLENGE")
        phase = "WRITING"
    }

    @Synchronized fun accept(raw: ByteArray) {
        try {
            require(state() == "WRITING")
            val envelope = BridgeContracts.json.decodeFromJsonElement<SignedEnvelope>(BridgeContracts.objectFrom(raw, 4096))
            val payload = Base64.getDecoder().decode(envelope.payload)
            try {
                val signature = Base64.getDecoder().decode(envelope.signature)
                require(signature.size == 256)
                val verifier = Signature.getInstance("SHA256withRSA")
                verifier.initVerify(key)
                verifier.update("android-inspection/bootstrap/v1\n".toByteArray(Charsets.US_ASCII))
                verifier.update(payload)
                require(verifier.verify(signature))
                val obj = BridgeContracts.objectFrom(payload, 2048)
                require(obj.keys == setOf("bootstrap_version", "challenge", "package", "protocol_version",
                    "session_id", "port", "token", "device_binding", "ttl_ms"))
                for (field in listOf("bootstrap_version", "port", "ttl_ms")) require(!obj.getValue(field).jsonPrimitive.isString)
                for (field in listOf("challenge", "package", "protocol_version", "session_id", "token", "device_binding")) require(obj.getValue(field).jsonPrimitive.isString)
                require(obj.getValue("bootstrap_version").jsonPrimitive.int == 1)
                require(obj.getValue("challenge").jsonPrimitive.content == nonce)
                require(obj.getValue("package").jsonPrimitive.content == "org.androidinspection.diagnostics.release")
                require(obj.getValue("protocol_version").jsonPrimitive.content == protocol)
                val session = obj.getValue("session_id").jsonPrimitive.content
                require(Regex("^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$").matches(session))
                val token = obj.getValue("token").jsonPrimitive.content
                require(hex.matches(token) && hex.matches(obj.getValue("device_binding").jsonPrimitive.content))
                val port = obj.getValue("port").jsonPrimitive.int
                val ttl = obj.getValue("ttl_ms").jsonPrimitive.int
                require(port in 1..65535 && ttl in 1..60000 && clock() - issued < ttl)
                pending = BridgeContracts.json.encodeToString(Bootstrap(protocol, session, port, token)).toByteArray()
                deadline = issued + ttl; nonce = ""; phase = "PENDING"
            } finally { payload.fill(0) }
        } catch (_: Exception) {
            close("REJECTED")
        } finally { raw.fill(0) }
    }

    @Synchronized fun state(): String {
        if (phase in setOf("CHALLENGE", "WRITING", "PENDING") && clock() >= deadline) close("EXPIRED")
        return phase
    }

    @Synchronized fun consume(): ByteArray {
        require(state() == "PENDING")
        phase = "ACTIVE"
        return pending.also { pending = ByteArray(0) }
    }

    @Synchronized fun close(reason: String = "CLOSED") {
        pending.fill(0); pending = ByteArray(0); nonce = ""; phase = reason
    }
}
