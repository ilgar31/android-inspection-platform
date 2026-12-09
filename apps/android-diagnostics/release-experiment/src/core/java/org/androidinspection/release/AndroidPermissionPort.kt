package org.androidinspection.release

import android.app.Activity
import android.content.Context
import android.content.pm.PackageManager
import android.os.SystemClock
import org.androidinspection.core.*

/** Framework UI adapter; unused by the two current passive readers. No fake grants. */
class AndroidPermissionPort(
    private val context: Context, private val controller: SessionController,
    private val coordinator: PermissionCoordinator,
) {
    private val requests = java.util.concurrent.ConcurrentHashMap<Int, PermissionRequest>()
    private var nextCode = 2000
    @Volatile private var resolution: Pair<PermissionRequest, Boolean>? = null
    private val names = mapOf("camera" to android.Manifest.permission.CAMERA,
        "microphone" to android.Manifest.permission.RECORD_AUDIO)

    @Suppress("DEPRECATION")
    fun launch(activity: Activity, prompt: Prompt) {
        if (prompt.kind != "permission" || prompt.actor != "android_system" || coordinator.snapshot() != null || resolution != null) return
        val s = controller.snapshot(); val a = s.active ?: return
        if (!s.visible || s.prompt?.prompt_id != prompt.prompt_id) return
        val allowed = CoreContracts.registry.getValue(a.code).permissions.toSet()
        val permission = prompt.permission ?: return
        val request = coordinator.request(a.run, prompt.prompt_id, permission, allowed,
            SystemClock.elapsedRealtime() + 300000)
        val name = names[permission]
        val declared = context.packageManager.getPackageInfo(context.packageName, PackageManager.GET_PERMISSIONS).requestedPermissions?.toSet() ?: emptySet()
        if (name == null || name !in declared) {
            coordinator.complete(request.run, request.prompt, false)
            resolution = request to false
            return
        }
        if (context.checkSelfPermission(name) == PackageManager.PERMISSION_GRANTED) {
            coordinator.complete(request.run, request.prompt, true)
            resolution = request to true
            return
        }
        check(nextCode < 3024)
        val requestCode = nextCode++
        requests[requestCode] = request
        activity.requestPermissions(arrayOf(name), requestCode)
    }
    fun result(requestCode: Int, granted: Boolean) {
        val request = requests.remove(requestCode) ?: return
        val actual = coordinator.complete(request.run, request.prompt, granted) ?: return
        resolution = request to actual
    }
    fun deliver() {
        reconcile()
        val value = resolution ?: return
        val s = controller.snapshot()
        if (!s.visible) return
        if (s.active?.run != value.first.run || s.prompt?.prompt_id != value.first.prompt) {
            resolution = null; return
        }
        if (controller.permissionAction(value.first.prompt, value.second)) resolution = null
    }
    private fun reconcile() {
        val current = coordinator.snapshot() ?: resolution?.first ?: return
        val s = controller.snapshot()
        if (s.active?.run != current.run || s.prompt?.prompt_id != current.prompt) cancel()
    }
    fun expectedPause(): Boolean {
        reconcile()
        return coordinator.snapshot() != null || resolution != null
    }
    fun cancel() { coordinator.cancel(); resolution = null; requests.clear() }
}
