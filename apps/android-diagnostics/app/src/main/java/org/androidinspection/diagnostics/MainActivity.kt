package org.androidinspection.diagnostics

import android.app.Activity
import android.os.Bundle
import android.widget.TextView

class MainActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(TextView(this).apply {
            setText(R.string.skeleton_notice)
            textSize = 20f
            setPadding(32, 48, 32, 32)
        })
    }
}
