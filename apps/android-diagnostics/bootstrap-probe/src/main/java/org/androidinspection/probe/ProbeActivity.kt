package org.androidinspection.probe

import android.app.Activity
import android.content.ContentProvider
import android.content.ContentValues
import android.database.Cursor
import android.net.Uri
import android.os.Binder
import android.os.Bundle
import android.os.Process
import android.widget.TextView

object ProbeResult { var value = "NOT_RUN" }

class ProbeActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val uri = Uri.parse("content://org.androidinspection.diagnostics.release.bootstrap")
        fun denied(block: () -> Unit): Boolean = try { block(); false } catch (_: SecurityException) { true }
        val ordinary = Process.myUid() >= 10000
        // Only SecurityException counts. Missing provider/crash is not a successful denial.
        try {
            val challenge = denied { contentResolver.call(uri, "challenge", null, null) }
            val status = denied { contentResolver.call(uri, "status", null, null) }
            val read = denied { contentResolver.openFileDescriptor(uri.buildUpon().appendPath("bootstrap").build(), "r")?.close() }
            val write = denied { contentResolver.openFileDescriptor(uri.buildUpon().appendPath("bootstrap").build(), "w")?.close() }
            ProbeResult.value = if (ordinary && challenge && status && read && write) "ORDINARY_UID_ALL_DENIED" else "FAILED"
        } catch (_: Exception) { ProbeResult.value = "PROBE_ERROR" }
        setContentView(TextView(this).apply { text = ProbeResult.value; textSize = 20f })
    }
}

class ProbeResultProvider : ContentProvider() {
    override fun onCreate() = true
    override fun call(method: String, arg: String?, extras: Bundle?): Bundle {
        if (Binder.getCallingUid() != 2000 || method != "result" || arg != null || extras?.isEmpty == false) denied()
        return Bundle().apply { putString("state", ProbeResult.value) }
    }
    private fun denied(): Nothing = throw SecurityException("DENIED")
    override fun query(uri: Uri, projection: Array<out String>?, selection: String?, selectionArgs: Array<out String>?, sortOrder: String?): Cursor = denied()
    override fun getType(uri: Uri): String = denied()
    override fun insert(uri: Uri, values: ContentValues?): Uri = denied()
    override fun delete(uri: Uri, selection: String?, selectionArgs: Array<out String>?): Int = denied()
    override fun update(uri: Uri, values: ContentValues?, selection: String?, selectionArgs: Array<out String>?): Int = denied()
}
