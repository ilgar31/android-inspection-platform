package org.androidinspection.release

import android.app.Activity
import android.os.Bundle
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import org.androidinspection.diagnostics.BridgeClient

/** Same technical consent screen as R1; the product UI is a separate approved task. */
class ReleaseActivity : Activity() {
    private var client: BridgeClient? = null
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val gate = ReleaseBootstrap.gate(applicationContext)
        val status = TextView(this).apply { text = "R2 · Release USB experiment\nТолько параметры батареи. Без личных файлов."; textSize = 20f }
        val allow = Button(this).apply { text = "Разрешить диагностику"; setOnClickListener { client?.consent = 1; isEnabled = false } }
        val stop = Button(this).apply { text = "Стоп"; setOnClickListener { client?.consent = -1; status.text = "Диагностика отменена." } }
        setContentView(LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setPadding(32, 48, 32, 32)
            addView(status); addView(allow); addView(stop)
        })
        client = BridgeClient(applicationContext, { gate.consume() }) { value -> runOnUiThread { status.text = value } }
        Thread({ try { client?.run() } finally { gate.close() } }, "inspection-release-session").start()
    }
    override fun onStop() {
        client?.stop(); ReleaseBootstrap.gate(applicationContext).close(); super.onStop()
    }
}
