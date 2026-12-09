package org.androidinspection.release

import java.security.KeyPairGenerator
import java.security.Signature
import java.util.Base64
import kotlinx.serialization.json.*
import org.androidinspection.diagnostics.BridgeContracts
import org.junit.Assert.*
import org.junit.Test

class BootstrapGateTest {
    private val keys = KeyPairGenerator.getInstance("RSA").apply { initialize(2048) }.generateKeyPair()
    private var now = 100L
    private val gate = BootstrapGate(keys.public) { now }
    private val session = "11111111-2222-4333-8444-555555555555"
    private fun envelope(challenge: String, edit: (MutableMap<String, JsonElement>) -> Unit = {}): ByteArray {
        val obj = mutableMapOf<String, JsonElement>(
            "bootstrap_version" to JsonPrimitive(1), "challenge" to JsonPrimitive(challenge),
            "package" to JsonPrimitive("org.androidinspection.diagnostics.release"),
            "protocol_version" to JsonPrimitive("1.1.0"), "session_id" to JsonPrimitive(session),
            "port" to JsonPrimitive(35001), "token" to JsonPrimitive("11".repeat(32)),
            "device_binding" to JsonPrimitive("22".repeat(32)), "ttl_ms" to JsonPrimitive(60000),
        )
        edit(obj)
        val raw = JsonObject(obj).toString().toByteArray()
        val signer = Signature.getInstance("SHA256withRSA").apply {
            initSign(keys.private); update("android-inspection/bootstrap/v1\n".toByteArray()); update(raw)
        }
        return buildJsonObject {
            put("payload", Base64.getEncoder().encodeToString(raw))
            put("signature", Base64.getEncoder().encodeToString(signer.sign()))
        }.toString().toByteArray()
    }
    private fun rejected(block: () -> Unit) {
        try { block(); fail("must reject") } catch (_: IllegalArgumentException) {}
    }
    @Test fun signedBootstrapIsSingleUseAndWireUnchanged() {
        val nonce = gate.challenge(); val raw = envelope(nonce)
        gate.reserve(); gate.accept(raw)
        assertTrue(raw.all { it == 0.toByte() })
        assertEquals("PENDING", gate.state())
        val value = BridgeContracts.objectFrom(gate.consume())
        assertEquals(setOf("protocol_version", "session_id", "port", "token"), value.keys)
        assertEquals(session, value.getValue("session_id").jsonPrimitive.content)
        rejected { gate.consume() }; rejected { gate.reserve() }; rejected { gate.challenge() }
    }
    @Test fun expiredChallengeRejectsWrite() {
        gate.challenge(); now += 60000; assertEquals("EXPIRED", gate.state()); rejected { gate.reserve() }
    }
    @Test fun expiredPendingErasesAndCannotBeConsumed() {
        val raw = envelope(gate.challenge()); gate.reserve(); gate.accept(raw)
        now += 60000; rejected { gate.consume() }; assertEquals("EXPIRED", gate.state())
    }
    @Test fun shorterSignedTtlIsEnforcedFromChallengeIssuance() {
        val raw = envelope(gate.challenge()) { it["ttl_ms"] = JsonPrimitive(10) }
        now += 11; gate.reserve(); gate.accept(raw); assertEquals("REJECTED", gate.state())
    }
    @Test fun staleChallengeAndDifferentSessionPayloadCannotBeSubstituted() {
        val raw = envelope("ff".repeat(32)); gate.challenge(); gate.reserve(); gate.accept(raw)
        assertEquals("REJECTED", gate.state()); rejected { gate.consume() }
    }
    @Test fun mutationAfterSigningIsRejected() {
        val raw = envelope(gate.challenge()).toString(Charsets.UTF_8)
        val obj = BridgeContracts.objectFrom(raw.toByteArray()).toMutableMap()
        val payload = String(Base64.getDecoder().decode(obj.getValue("payload").jsonPrimitive.content))
        obj["payload"] = JsonPrimitive(Base64.getEncoder().encodeToString(payload.replace(session, "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee").toByteArray()))
        gate.reserve(); gate.accept(JsonObject(obj).toString().toByteArray()); assertEquals("REJECTED", gate.state())
    }
    @Test fun invalidShapesAndLimitsNeverBecomePending() {
        for (edit in listOf<(MutableMap<String, JsonElement>) -> Unit>(
            { it["port"] = JsonPrimitive(0) }, { it["port"] = JsonPrimitive("35001") },
            { it["ttl_ms"] = JsonPrimitive(60001) }, { it["ttl_ms"] = JsonPrimitive(0) },
            { it["protocol_version"] = JsonPrimitive("1.2.0") },
            { it["token"] = JsonPrimitive("invalid") }, { it["device_binding"] = JsonPrimitive("bad") },
            { it["session_id"] = JsonPrimitive("bad") }, { it["extra"] = JsonPrimitive(true) },
            { it.remove("package") }, { it["package"] = JsonPrimitive("other.app") },
        )) {
            val fresh = BootstrapGate(keys.public) { now }; val nonce = fresh.challenge()
            fresh.reserve(); fresh.accept(envelope(nonce, edit)); assertEquals("REJECTED", fresh.state())
        }
    }
    @Test fun oversizedMalformedAndUnsignedAreRejected() {
        for (raw in listOf(ByteArray(4097), "{}".toByteArray(), "{\"payload\":\"!\",\"signature\":\"!\"}".toByteArray())) {
            val fresh = BootstrapGate(keys.public) { now }; fresh.challenge(); fresh.reserve(); fresh.accept(raw)
            assertEquals("REJECTED", fresh.state())
        }
    }
    @Test fun foreignSigningKeyIsRejectedEvenWithMatchingChallenge() {
        val other = KeyPairGenerator.getInstance("RSA").apply { initialize(2048) }.generateKeyPair()
        val fresh = BootstrapGate(other.public) { now }; val nonce = fresh.challenge()
        fresh.reserve(); fresh.accept(envelope(nonce)); assertEquals("REJECTED", fresh.state())
    }
    @Test fun cancelErasesPendingWithoutMeasurement() {
        val raw = envelope(gate.challenge()); gate.reserve(); gate.accept(raw); gate.close()
        assertEquals("CLOSED", gate.state()); rejected { gate.consume() }
    }
    @Test fun sharedPythonKotlinBootstrapShapes() {
        val fixture = javaClass.classLoader!!.getResourceAsStream("release-bootstrap-cases.json")!!.use {
            BridgeContracts.objectFrom(it.readBytes())
        }
        for (case in fixture.getValue("cases").jsonArray) {
            val item = case.jsonObject
            val fresh = BootstrapGate(keys.public) { now }
            val nonce = fresh.challenge()
            val raw = envelope(nonce) { value ->
                value.clear()
                value.putAll(fixture.getValue("base").jsonObject)
                value.putAll(item.getValue("overrides").jsonObject)
                value["challenge"] = JsonPrimitive(nonce)
            }
            fresh.reserve(); fresh.accept(raw)
            assertEquals(item.getValue("name").jsonPrimitive.content,
                if (item.getValue("valid").jsonPrimitive.boolean) "PENDING" else "REJECTED", fresh.state())
        }
    }
}
