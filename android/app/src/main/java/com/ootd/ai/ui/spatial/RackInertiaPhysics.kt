package com.ootd.ai.ui.spatial

import kotlin.math.abs
import kotlin.math.sign
import kotlin.math.tanh

enum class OvershootReleaseAction {
    NONE,
    SPRING_BACK,
    TRIGGER_MODE_SWITCH
}

/**
 * 杆头向右边界拉扯切态的实时状态快照。
 * - [rawPullPx]：用户累计向右拉出杆头的原始位移（像素）；
 * - [dampedPullPx]：施加二次阻尼后的视觉弹性位移；
 * - [progress]：相对 30% 屏宽阈值的进度（`1.0f` 即触达锁扣切换线）；
 * - [thresholdArmed]：当前是否已拉过 30% 屏宽锁扣线；
 * - [justCrossedThreshold]：上升沿标志（从 false -> true 的瞬间触发一次触觉震动锁扣）。
 */
data class OvershootPullState(
    val rawPullPx: Float = 0f,
    val dampedPullPx: Float = 0f,
    val progress: Float = 0f,
    val thresholdArmed: Boolean = false,
    val justCrossedThreshold: Boolean = false
)

/**
 * 单杆物理惯性衣架运动学与边界过冲切态数学模块（纯 Kotlin，零 Android 依赖）：
 * 1. 瞬时水平滑速 -> 挂衣惯性摆角 `tiltDeg ∈ [-6°, +6°]`（双曲正切柔和限幅，无生硬拐点）；
 * 2. 减速停稳轻弹簧回正参数；
 * 3. 滑到杆头后继续向右拉出超过 `30%` 屏宽时的二次阻尼曲线、微震动锁扣与松手切态/回弹判定；
 * 4. 视口内 3–5 件可见挂衣裁剪，避免对杆外成衣执行无效 GPU 变换。
 */
object RackInertiaPhysics {

    const val MAX_TILT_DEG = 6.0f
    const val VELOCITY_REFERENCE_PX_PER_SEC = 1400f
    const val BOUNDARY_SWITCH_THRESHOLD_RATIO = 0.30f

    const val RETURN_SPRING_DAMPING_RATIO = 0.58f
    const val RETURN_SPRING_STIFFNESS = 320f
    const val DECAY_FRICTION_MULTIPLIER = 2.35f

    /**
     * 将水平滑行速度（px/s，向右为正）平滑映射为衣架垂挂惯性摆角 `[-6°, +6°]`：
     * 向右拨动挂衣时，衣摆因惯性略微向左后拖尾（正速度对应正向顶部旋转角使下摆略左偏）。
     */
    fun velocityToTiltDeg(velocityPxPerSec: Float): Float {
        if (!velocityPxPerSec.isFinite() || abs(velocityPxPerSec) < 8f) return 0f
        val normalized = (velocityPxPerSec / VELOCITY_REFERENCE_PX_PER_SEC).toDouble()
        return (tanh(normalized) * MAX_TILT_DEG).toFloat().coerceIn(-MAX_TILT_DEG, MAX_TILT_DEG)
    }

    /**
     * 二次阻尼拉扯曲线：前段跟手、逼近阈值后阻力渐增，呈现物理挂杆限位拉感。
     */
    fun dampedOverscrollPx(rawPullPx: Float, viewportWidthPx: Float): Float {
        val safeW = viewportWidthPx.coerceAtLeast(240f)
        if (!rawPullPx.isFinite() || rawPullPx == 0f) return 0f
        val mag = abs(rawPullPx)
        val c = safeW * 0.42f
        val damped = (mag * c) / (mag + c)
        return sign(rawPullPx) * damped
    }

    /**
     * 计算杆头继续向右拉扯（`rawPullPx > 0`）时的过冲状态与 30% 屏宽锁扣判定。
     */
    fun evaluateBoundaryPull(
        rawPullPx: Float,
        viewportWidthPx: Float,
        wasArmed: Boolean
    ): OvershootPullState {
        val safeW = viewportWidthPx.coerceAtLeast(240f)
        val clampedRaw = rawPullPx.coerceAtLeast(0f)
        if (clampedRaw <= 0.5f) {
            return OvershootPullState()
        }
        val thresholdPx = safeW * BOUNDARY_SWITCH_THRESHOLD_RATIO
        val progress = (clampedRaw / thresholdPx).coerceIn(0f, 1.5f)
        val armed = clampedRaw >= thresholdPx
        return OvershootPullState(
            rawPullPx = clampedRaw,
            dampedPullPx = dampedOverscrollPx(clampedRaw, safeW),
            progress = progress,
            thresholdArmed = armed,
            justCrossedThreshold = armed && !wasArmed
        )
    }

    /** 松手时判定：未满 30% 屏宽回弹归位，超过（含）30% 触发惯性切态。 */
    fun evaluateReleaseAction(
        pullState: OvershootPullState
    ): OvershootReleaseAction = when {
        pullState.rawPullPx <= 0.5f -> OvershootReleaseAction.NONE
        pullState.thresholdArmed -> OvershootReleaseAction.TRIGGER_MODE_SWITCH
        else -> OvershootReleaseAction.SPRING_BACK
    }

    /** 仅对视口内居中焦位左右 2 件（共 3–5 件）可见成衣启用 GPU 倾斜物理变换。 */
    fun isSlotVisibleOnRail(
        slotIndex: Int,
        centeredFloatIndex: Float,
        halfWindowSlots: Float = 2.2f
    ): Boolean = abs(slotIndex.toFloat() - centeredFloatIndex) <= halfWindowSlots
}
