package org.androidinspection.diagnostics

import android.app.Activity
import android.os.Bundle
import android.widget.TextView
import android.widget.Button
import android.widget.LinearLayout

class MainActivity : Activity() {
    private var client: BridgeClient? = null
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val status = TextView(this).apply { text = "R1 · Диагностика батареи через USB\nБез доступа к личным файлам. Ожидание сессии…"; textSize = 20f }
        val allow = Button(this).apply { text = "Разрешить диагностику"; setOnClickListener { client?.consent = 1; isEnabled = false } }
        val cancel = Button(this).apply { text = "Стоп"; setOnClickListener { client?.consent = -1; status.text = "Диагностика отменена." } }
        setContentView(LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setPadding(32, 48, 32, 32)
            addView(status); addView(allow); addView(cancel)
        })
        client = BridgeClient(applicationContext) { value -> runOnUiThread { status.text = value } }
        Thread({ client?.run() }, "inspection-usb-session").start()
    }

    override fun onStop() { client?.stop(); super.onStop() }
}
