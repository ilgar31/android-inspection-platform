package org.androidinspection.diagnostics

import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.junit.runners.Parameterized

@RunWith(Parameterized::class)
class BridgeTest(private val name: String, private val valid: Boolean, private val raw: String) {
    companion object {
        @JvmStatic @Parameterized.Parameters(name = "{0}")
        fun cases(): List<Array<Any>> {
            val text = requireNotNull(BridgeTest::class.java.getResource("/bridge-cases.json")).readText()
            return Json.parseToJsonElement(text).jsonObject.getValue("cases").jsonArray.map {
                val c = it.jsonObject
                arrayOf(c.getValue("name").jsonPrimitive.content, c.getValue("valid").jsonPrimitive.boolean, c.getValue("message").toString())
            }
        }
    }
    @Test fun sharedCase() {
        if (valid) assertEquals(Json.parseToJsonElement(raw), BridgeContracts.json.encodeToJsonElement(BridgeContracts.decode(raw.toByteArray())))
        else assertThrows(Exception::class.java) { BridgeContracts.decode(raw.toByteArray()) }
    }
}

class BatteryAndAuthTest {
    @Test fun hmacGolden() {
        val text = requireNotNull(javaClass.getResource("/bridge-auth.synthetic.json")).readText()
        val golden = Json.parseToJsonElement(text).jsonObject
        fun v(key: String) = golden.getValue(key).jsonPrimitive.content
        val token = v("token").chunked(2).map { it.toInt(16).toByte() }.toByteArray()
        for (role in listOf("client", "server")) assertEquals(v(role + "_proof"), BridgeClient.proof(token, role, v("session_id"), v("client_nonce"), v("server_nonce")))
    }
    @Test fun actualApiUnitsAndUnknown() {
        val values = BatteryReader.normalize(50, 100, 315, 4200, 2, 2, true, "Li-ion")
        assertEquals(50.0, values.getValue("battery.charge")!!.double, .001)
        assertEquals(31.5, values.getValue("battery.temperature")!!.double, .001)
        assertEquals(4200, values.getValue("battery.voltage")!!.int)
        assertEquals("charging", values.getValue("battery.charging_state")!!.content)
        assertTrue(BatteryReader.normalize(null,null,null,null,null,null,null,null).values.all { it == null })
        val invalid = BatteryReader.normalize(101,100,9999,0,999,999,null,"")
        assertTrue(invalid.values.all { it == null })
    }
}
