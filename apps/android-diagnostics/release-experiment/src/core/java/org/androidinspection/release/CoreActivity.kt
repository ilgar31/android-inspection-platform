package org.androidinspection.release

import android.app.Activity
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputType
import android.view.WindowManager
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import kotlinx.serialization.json.JsonPrimitive

/** Technical adapter only. Core owns all state/USB/work; no Compose or product UI. */
class CoreActivity : Activity() {
    private lateinit var owner: CoreRuntime
    private val handler = Handler(Looper.getMainLooper())
    private lateinit var status: TextView
    private lateinit var allow: Button
    private lateinit var action: Button
    private lateinit var number: EditText
    private lateinit var resume: Button
    private lateinit var cancel: Button
    private var promptId: String? = null
    private val refresh = object : Runnable {
        override fun run() { render(); handler.postDelayed(this, 100) }
    }
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        owner = CoreOwner.get(applicationContext)
        status = TextView(this).apply { textSize = 18f }
        allow = Button(this).apply { text = "Разрешить диагностику"; setOnClickListener { owner.controller.authorize(); render() } }
        number = EditText(this).apply { hint = "Наблюдаемый заряд, 0–100%"; inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_FLAG_DECIMAL }
        action = Button(this).apply { setOnClickListener {
            val p = owner.controller.snapshot().prompt
            if (p != null) {
                val value = if (p.kind == "number") number.text.toString().toDoubleOrNull()?.let { JsonPrimitive(it) } else JsonPrimitive(true)
                if (value != null && owner.controller.userAction(p.prompt_id, value)) number.text.clear()
            }
            render()
        } }
        resume = Button(this).apply { text = "Продолжить после возврата"; setOnClickListener { owner.controller.resume(); render() } }
        cancel = Button(this).apply { text = "Отменить тест"; setOnClickListener { owner.controller.cancelTest(); render() } }
        val stop = Button(this).apply { text = "Стоп всей диагностики"; setOnClickListener { owner.controller.stop(); render() } }
        setContentView(LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setPadding(24, 32, 24, 24)
            addView(status); addView(allow); addView(number); addView(action); addView(resume); addView(cancel); addView(stop)
        })
    }
    private fun render() {
        owner.permissionPort.deliver()
        val s = owner.controller.snapshot()
        status.text = "CORE 0.3.0 / USB 1.2.0\nБатарея и доступная RAM — не заключение об исправности.\n" +
            "${s.state} · ${s.phase ?: ""}\n${s.active?.code ?: ""} · попытка ${s.active?.number ?: ""}\nГотово: ${s.finished}\n" +
            (if (s.state == "CLOSED") "Связь закрыта: ${owner.lastError ?: "сессия завершена"}. Очистка выполняется на ПК." else "Тесты: ${s.scope.joinToString()}")
        allow.isEnabled = s.consentRequired && s.visible && !s.resumeRequired
        allow.visibility = if (s.consentRequired) android.view.View.VISIBLE else android.view.View.GONE
        val p = s.prompt
        if (p?.prompt_id != promptId) { number.text.clear(); promptId = p?.prompt_id }
        number.visibility = if (p?.kind == "number") android.view.View.VISIBLE else android.view.View.GONE
        action.visibility = if (p != null) android.view.View.VISIBLE else android.view.View.GONE
        action.text = if (p?.kind == "number") "Передать наблюдаемый заряд" else "Начать чтение памяти"
        action.isEnabled = p != null && p.actor == "phone" && s.visible && !s.resumeRequired
        if (p?.kind == "permission") owner.permissionPort.launch(this, p)
        resume.visibility = if (s.resumeRequired) android.view.View.VISIBLE else android.view.View.GONE
        cancel.isEnabled = s.active != null && s.state !in setOf("CLOSED", "COMPLETING")
    }
    override fun onResume() { super.onResume(); owner.controller.foreground(); handler.post(refresh) }
    override fun onStop() {
        handler.removeCallbacks(refresh)
        if (owner.permissionPort.expectedPause()) owner.controller.externalPause()
        else owner.controller.background(isChangingConfigurations)
        super.onStop()
    }
    override fun onDestroy() { handler.removeCallbacks(refresh); super.onDestroy() }
    @Deprecated("Framework callback adapter; core has no Activity dependency")
    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        owner.permissionPort.result(requestCode, grantResults.size == 1 && grantResults[0] == android.content.pm.PackageManager.PERMISSION_GRANTED)
    }
}
