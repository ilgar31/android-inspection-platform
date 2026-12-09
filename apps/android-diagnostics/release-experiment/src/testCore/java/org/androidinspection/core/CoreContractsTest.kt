package org.androidinspection.core

import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.junit.runners.Parameterized

@RunWith(Parameterized::class)
class CoreContractsTest(private val name: String, private val valid: Boolean, private val raw: String) {
    @Test fun sharedPythonKotlinCase() {
        val accepted = try { CoreContracts.decode(raw.toByteArray()); true } catch (_: Exception) { false }
        assertEquals(name, valid, accepted)
    }
    companion object {
        @JvmStatic @Parameterized.Parameters(name="{0}") fun cases(): Collection<Array<Any>> {
            val fixture = CoreContractsTest::class.java.classLoader!!.getResourceAsStream("core-cases.json")!!.use {
                CoreContracts.objectFrom(it.readBytes())
            }
            return fixture.getValue("cases").jsonArray.map {
                val c=it.jsonObject
                arrayOf(c.getValue("name").jsonPrimitive.content, c.getValue("valid").jsonPrimitive.boolean,
                    c.getValue("message").toString())
            }
        }
    }
}
