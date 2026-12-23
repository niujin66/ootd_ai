package com.ootd.ai.capture

import android.content.Context
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.os.Handler
import android.os.HandlerThread
import android.os.Looper
import android.os.SystemClock

/**
 * Android 旋转矢量传感器桥接器，将 TYPE_ROTATION_VECTOR 实时喂给 OrientationSectorTracker。
 * 回调运行在独立后台 HandlerThread 上并节流回传主线程（避免 50Hz 抢占 UI 帧预算）。
 * 当设备缺少旋转矢量传感器时安全降级为无数据状态，不崩溃。
 */
class RotationSensorBridge(
    context: Context,
    private val tracker: OrientationSectorTracker,
    private val onUpdate: (OrientationSnapshot) -> Unit
) : SensorEventListener {

    private val sensorManager = context.getSystemService(Context.SENSOR_SERVICE) as? SensorManager
    // 优先使用无磁力计漂移的 TYPE_GAME_ROTATION_VECTOR（室内金属环境绕拍 360° 更稳），不可用时回退 TYPE_ROTATION_VECTOR
    private val rotationSensor: Sensor? =
        sensorManager?.getDefaultSensor(Sensor.TYPE_GAME_ROTATION_VECTOR)
            ?: sensorManager?.getDefaultSensor(Sensor.TYPE_ROTATION_VECTOR)
    private val rotationMatrix = FloatArray(9)
    private val mainHandler = Handler(Looper.getMainLooper())
    private var sensorThread: HandlerThread? = null
    private var sensorHandler: Handler? = null
    @Volatile
    private var started = false
    private var lastEmitMs = 0L

    val isSensorAvailable: Boolean
        get() = rotationSensor != null

    fun start() {
        val manager = sensorManager ?: return
        val sensor = rotationSensor ?: return
        if (started) return
        val thread = HandlerThread("ootd-rotation-sensor").apply { start() }
        val handler = Handler(thread.looper)
        sensorThread = thread
        sensorHandler = handler
        lastEmitMs = 0L
        started = manager.registerListener(this, sensor, SensorManager.SENSOR_DELAY_UI, handler)
        if (!started) {
            thread.quitSafely()
            sensorThread = null
            sensorHandler = null
        }
    }

    fun stop() {
        if (!started && sensorThread == null) return
        started = false
        sensorManager?.unregisterListener(this)
        mainHandler.removeCallbacksAndMessages(null)
        sensorThread?.quitSafely()
        sensorThread = null
        sensorHandler = null
    }

    override fun onSensorChanged(event: SensorEvent) {
        if (!started) return
        val type = event.sensor.type
        if (type != Sensor.TYPE_GAME_ROTATION_VECTOR && type != Sensor.TYPE_ROTATION_VECTOR) return
        SensorManager.getRotationMatrixFromVector(rotationMatrix, event.values)
        val snapshot = tracker.updateFromRotationMatrix(rotationMatrix)
        val now = SystemClock.uptimeMillis()
        if (now - lastEmitMs < 50L) return
        lastEmitMs = now
        mainHandler.post {
            if (started) onUpdate(snapshot)
        }
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) = Unit
}
