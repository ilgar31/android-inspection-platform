package org.androidinspection.diagnostics

import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.junit.runners.Parameterized

@RunWith(Parameterized::class)
class ContractsTest(private val name: String, private val valid: Boolean, private val raw: String) {
    companion object {
        @JvmStatic @Parameterized.Parameters(name = "{0}")
        fun cases(): List<Array<Any>> {
            fun read(name: String): JsonArray {
                val text = requireNotNull(ContractsTest::class.java.getResource("/$name")).readText()
                return Json.parseToJsonElement(text).jsonObject.getValue("cases").jsonArray
            }
            return read("validation-cases.json").map { item ->
                val c = item.jsonObject
                arrayOf<Any>(c.getValue("name").jsonPrimitive.content, c.getValue("valid").jsonPrimitive.boolean, c.getValue("message").toString())
            } + read("wire-cases.json").map { item ->
                val c = item.jsonObject
                arrayOf<Any>(c.getValue("name").jsonPrimitive.content, false, c.getValue("raw").jsonPrimitive.content)
            }
        }
    }

    @Test fun sharedContractCase() {
        if (valid) {
            val message = Contracts.decode(raw.toByteArray())
            assertEquals(Json.parseToJsonElement(raw), Json.parseToJsonElement(Contracts.encode(message).decodeToString()))
            assertEquals(message, Contracts.decode(Contracts.encode(message), message.session_id))
        } else {
            assertThrows(ContractException::class.java) { Contracts.decode(raw.toByteArray()) }
        }
    }
}

class WireBoundaryTest {
    private fun measured(): ByteArray = requireNotNull(javaClass.getResource("/measured.synthetic.json")).readBytes()

    @Test fun sizeEncodingAndSession() {
        assertThrows(ContractException::class.java) { Contracts.decode(ByteArray(65537)) }
        assertThrows(ContractException::class.java) { Contracts.decode(byteArrayOf(0xff.toByte())) }
        assertThrows(ContractException::class.java) { Contracts.decode("[".repeat(2000).toByteArray()) }
        assertEquals("SESSION_MISMATCH", assertThrows(ContractException::class.java) {
            Contracts.decode(measured(), "22222222-2222-4222-8222-222222222222")
        }.code)
        assertEquals("INVALID_SESSION_CONTEXT", assertThrows(ContractException::class.java) {
            Contracts.decode(measured(), "bad")
        }.code)
    }

    @Test fun errorsDoNotEchoData() {
        val error = assertThrows(ContractException::class.java) {
            Contracts.decode("{\"token\":\"sentinel-do-not-echo\"}".toByteArray())
        }
        assertFalse(error.message.orEmpty().contains("sentinel"))
    }
}
