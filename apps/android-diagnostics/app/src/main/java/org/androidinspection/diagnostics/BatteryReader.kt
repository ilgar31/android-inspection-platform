package org.androidinspection.diagnostics

import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.Build
import kotlinx.serialization.json.JsonPrimitive

/** One instantaneous API report, never a battery health verdict or an ADB fallback. */
object BatteryReader {
    fun read(context: Context, commandId: String): Map<String, BridgeReading> {
        val sample = java.util.UUID.randomUUID().toString()
        val intent = try { context.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED)) }
        catch (_: SecurityException) { return unavailable(commandId, sample, "permission_denied") }
        if (intent == null) return unavailable(commandId, sample, "not_available")
        fun integer(key: String): Int? = if (intent.hasExtra(key)) intent.getIntExtra(key, Int.MIN_VALUE).takeUnless { it == Int.MIN_VALUE } else null
        val values = normalize(
            integer(BatteryManager.EXTRA_LEVEL), integer(BatteryManager.EXTRA_SCALE),
            integer(BatteryManager.EXTRA_TEMPERATURE), integer(BatteryManager.EXTRA_VOLTAGE),
            integer(BatteryManager.EXTRA_STATUS), integer(BatteryManager.EXTRA_PLUGGED),
            if (intent.hasExtra(BatteryManager.EXTRA_PRESENT)) intent.getBooleanExtra(BatteryManager.EXTRA_PRESENT, false) else null,
            intent.getStringExtra(BatteryManager.EXTRA_TECHNOLOGY),
        )
        return values.mapValues { (code, value) -> reading(commandId, sample, code, value, "not_available") }
    }

    fun normalize(level: Int?, scale: Int?, temperature: Int?, voltage: Int?, status: Int?, plugged: Int?, present: Boolean?, technology: String?): Map<String, JsonPrimitive?> {
        val charge = if (level != null && scale != null && scale > 0 && level in 0..scale && present != false) 100.0 * level / scale else null
        val temp = temperature?.takeIf { it in -500..1500 && present != false }?.div(10.0)
        val volts = voltage?.takeIf { it in 1..30000 && present != false }
        val state = when (status) { 2 -> "charging"; 3 -> "discharging"; 4 -> "not_charging"; 5 -> "full"; else -> null }
        val power = when (plugged) { 0 -> "battery"; 1 -> "ac"; 2 -> "usb"; 4 -> "wireless"; 8 -> "dock"; null -> null; else -> if (plugged in 1..15) "multiple" else null }
        return linkedMapOf(
            "battery.charge" to charge?.let { JsonPrimitive(it) },
            "battery.temperature" to temp?.let { JsonPrimitive(it) },
            "battery.voltage" to volts?.let { JsonPrimitive(it) },
            "battery.charging_state" to state?.let { JsonPrimitive(it) },
            "battery.power_source" to power?.let { JsonPrimitive(it) },
            "battery.present" to present?.let { JsonPrimitive(it) },
            "battery.technology" to technology?.takeIf { it.length in 1..64 && it.all { c -> c.code >= 32 && c.code != 127 } }?.let { JsonPrimitive(it) },
        )
    }

    private fun unavailable(command: String, sample: String, reason: String) = BridgeContracts.fields.mapValues { (code, _) -> reading(command, sample, code, null, reason) }
    private fun reading(command: String, sample: String, code: String, value: JsonPrimitive?, reason: String) = BridgeReading(
        command, sample, "1.0.0", if (value == null) "UNKNOWN" else "MEASURED", "android_api",
        "android.action_battery_changed", "1.0.0", Build.VERSION.SDK_INT, value,
        BridgeContracts.fields.getValue(code), if (value == null) null else "android.action_battery_changed", if (value == null) reason else null,
    )
}
