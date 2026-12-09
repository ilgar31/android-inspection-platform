package org.androidinspection.release

import android.content.ContentProvider
import android.content.ContentValues
import android.content.Context
import android.content.pm.PackageManager
import android.database.Cursor
import android.net.Uri
import android.os.Binder
import android.os.Build
import android.os.Bundle
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.system.Os
import android.system.OsConstants
import android.system.StructPollfd
import java.nio.ByteBuffer
import java.security.cert.CertificateFactory

object ReleaseBootstrap {
    private var instance: BootstrapGate? = null
    @Suppress("DEPRECATION")
    @Synchronized fun gate(context: Context): BootstrapGate {
        if (instance == null) {
            val pm = context.packageManager
            val certificates = if (Build.VERSION.SDK_INT >= 28) {
                pm.getPackageInfo(context.packageName, PackageManager.GET_SIGNING_CERTIFICATES).signingInfo!!.apkContentsSigners
            } else pm.getPackageInfo(context.packageName, PackageManager.GET_SIGNATURES).signatures!!
            require(certificates.size == 1)
            val key = CertificateFactory.getInstance("X.509").generateCertificate(certificates.single().toByteArray().inputStream()).publicKey
            instance = BootstrapGate(key, BuildConfig.USB_PROTOCOL, SystemClock::elapsedRealtime)
        }
        return instance!!
    }
}

class BootstrapProvider : ContentProvider() {
    private val authority = "org.androidinspection.diagnostics.release.bootstrap"
    private fun shellOnly() {
        // Checked synchronously on Binder entry, before creating any worker.
        if (Binder.getCallingUid() != 2000) throw SecurityException("BOOTSTRAP_ACCESS_DENIED")
    }
    private fun checkUri(uri: Uri) {
        if (uri.scheme != "content" || uri.authority != authority || uri.path != "/bootstrap" ||
            uri.query != null || uri.fragment != null) throw SecurityException("BOOTSTRAP_URI_DENIED")
    }
    override fun onCreate() = true
    override fun call(method: String, arg: String?, extras: Bundle?): Bundle {
        shellOnly()
        if (arg != null || extras?.isEmpty == false) throw SecurityException("BOOTSTRAP_ARGUMENT_DENIED")
        val gate = ReleaseBootstrap.gate(context!!)
        return when (method) {
            "challenge" -> Bundle().apply { putString("challenge", gate.challenge()) }
            "status" -> Bundle().apply { putString("state", gate.state()) }
            else -> throw SecurityException("BOOTSTRAP_METHOD_DENIED")
        }
    }
    override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor {
        shellOnly(); checkUri(uri)
        if (mode != "w") throw SecurityException("BOOTSTRAP_READ_DENIED")
        val gate = ReleaseBootstrap.gate(context!!)
        gate.reserve()
        val pipe = ParcelFileDescriptor.createPipe()
        Thread({
            try {
                ParcelFileDescriptor.AutoCloseInputStream(pipe[0]).use { stream ->
                    val end = SystemClock.elapsedRealtime() + 5000
                    fun exact(size: Int): ByteArray {
                        val bytes = ByteArray(size)
                        var offset = 0
                        while (offset < size) {
                            val remaining = end - SystemClock.elapsedRealtime()
                            require(remaining > 0)
                            val poll = StructPollfd().apply { fd = pipe[0].fileDescriptor; events = OsConstants.POLLIN.toShort() }
                            require(Os.poll(arrayOf(poll), remaining.toInt()) > 0)
                            val count = stream.read(bytes, offset, size - offset)
                            require(count > 0); offset += count
                        }
                        return bytes
                    }
                    // A fixed frame avoids depending on platform pipe EOF/FD lifetime.
                    val length = ByteBuffer.wrap(exact(4)).int
                    require(length in 1..4092)
                    gate.accept(exact(length))
                }
            } catch (_: Exception) { gate.close("REJECTED") }
        }, "inspection-bootstrap-pipe").start()
        return pipe[1]
    }
    private fun denied(): Nothing = throw SecurityException("BOOTSTRAP_OPERATION_DENIED")
    override fun query(uri: Uri, projection: Array<out String>?, selection: String?, selectionArgs: Array<out String>?, sortOrder: String?): Cursor = denied()
    override fun getType(uri: Uri): String = denied()
    override fun insert(uri: Uri, values: ContentValues?): Uri = denied()
    override fun delete(uri: Uri, selection: String?, selectionArgs: Array<out String>?): Int = denied()
    override fun update(uri: Uri, values: ContentValues?, selection: String?, selectionArgs: Array<out String>?): Int = denied()
}
