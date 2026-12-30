package com.ootd.ai.ui.components

import android.content.Context
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.os.Handler
import android.os.HandlerThread
import android.os.Looper
import android.os.SystemClock
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.Stable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.ootd.ai.ui.spatial.WindowGyroParallaxFilter
import com.ootd.ai.ui.spatial.WindowParallaxOffset
import kotlin.math.asin
import kotlin.math.atan2

/**
 * 轻量陀螺仪窗外视差状态载体：
 * - 在 `Canvas` / `graphicsLayer` 绘制阶段读取 [tiltX] / [tiltY]（∈ `[-1f, 1f]`），避免高频传感器触发整页重组；
 * - 未开启出门模式、页面退后台或无传感器设备时稳定归零。
 */
@Stable
class WindowParallaxState {
    var tiltX by mutableFloatStateOf(0f)
        internal set
    var tiltY by mutableFloatStateOf(0f)
        internal set

    internal fun update(offset: WindowParallaxOffset) {
        tiltX = offset.tiltX
        tiltY = offset.tiltY
    }

    internal fun reset() {
        tiltX = 0f
        tiltY = 0f
    }
}

/**
 * 落地窗陀螺仪视差传感器桥接器（参照 `RotationSensorBridge.kt` 后台 HandlerThread 节流与安全释放架构）：
 * - 优先使用无磁力计漂移的 `TYPE_GAME_ROTATION_VECTOR`，不可用时回退 `TYPE_ROTATION_VECTOR`；
 * - 直接从旋转矩阵重力投影 `(R[6], R[7], R[8])` 提取连续倾角，避免竖屏握持 `getOrientation` 万向节死锁跳变；
 * - 经 [WindowGyroParallaxFilter] 自动记录自然握持基准角并施加低通滤波与限幅，约 33Hz 节流回传主线程。
 */
class WindowParallaxSensorBridge(
    context: Context,
    private val filter: WindowGyroParallaxFilter = WindowGyroParallaxFilter(),
    private val onParallaxChanged: (WindowParallaxOffset) -> Unit
) : SensorEventListener {

    private val sensorManager = context.getSystemService(Context.SENSOR_SERVICE) as? SensorManager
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
        filter.reset()
        val thread = HandlerThread("ootd-window-parallax").apply { start() }
        val handler = Handler(thread.looper)
        sensorThread = thread
        sensorHandler = handler
        lastEmitMs = 0L
        started = manager.registerListener(this, sensor, SensorManager.SENSOR_DELAY_GAME, handler)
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
        filter.reset()
        mainHandler.post { onParallaxChanged(WindowParallaxOffset()) }
    }

    override fun onSensorChanged(event: SensorEvent) {
        if (!started) return
        val type = event.sensor.type
        if (type != Sensor.TYPE_GAME_ROTATION_VECTOR && type != Sensor.TYPE_ROTATION_VECTOR) return

        SensorManager.getRotationMatrixFromVector(rotationMatrix, event.values)
        // 从世界系重力在机体系投影 (R[6], R[7], R[8]) 直接取无奇点连续倾角，避免竖屏握持接近 90° 时欧拉角万向节跳变
        val gx = rotationMatrix[6].coerceIn(-1f, 1f)
        val gy = rotationMatrix[7]
        val gz = rotationMatrix[8]
        val rollRad = asin(gx.toDouble()).toFloat()
        val pitchRad = atan2(gz.toDouble(), gy.toDouble()).toFloat()

        val filtered = filter.updateFromAbsoluteOrientation(rollRad = rollRad, pitchRad = pitchRad)
        val now = SystemClock.uptimeMillis()
        if (now - lastEmitMs < 28L) return
        lastEmitMs = now
        mainHandler.post {
            if (started) onParallaxChanged(filtered)
        }
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) = Unit
}

/**
 * 组合级陀螺仪窗外视差 Hook：
 * - 仅在 [enabled] 为 `true` 且宿主处于 `ON_RESUME` 可见前台时注册传感器；
 * - 退出「出门」模式、切出 Tab、开启盲人高对比或页面 `ON_PAUSE` 立即注销传感器，零后台耗电。
 */
@Composable
fun rememberWindowGyroParallax(enabled: Boolean): WindowParallaxState {
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current
    val state = remember { WindowParallaxState() }
    var isResumed by remember(lifecycleOwner) {
        mutableStateOf(lifecycleOwner.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED))
    }

    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_RESUME -> isResumed = true
                Lifecycle.Event.ON_PAUSE, Lifecycle.Event.ON_STOP -> isResumed = false
                else -> Unit
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    val bridge = remember(context) {
        WindowParallaxSensorBridge(
            context = context.applicationContext,
            onParallaxChanged = { offset -> state.update(offset) }
        )
    }

    val shouldRun = enabled && isResumed
    DisposableEffect(bridge, shouldRun) {
        if (shouldRun && bridge.isSensorAvailable) {
            bridge.start()
        } else {
            bridge.stop()
            state.reset()
        }
        onDispose {
            bridge.stop()
            state.reset()
        }
    }

    return state
}
