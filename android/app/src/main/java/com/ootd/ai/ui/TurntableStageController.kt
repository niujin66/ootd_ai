package com.ootd.ai.ui

import dev.romainguy.kotlin.math.Float3
import dev.romainguy.kotlin.math.Mat4
import dev.romainguy.kotlin.math.lookAt
import io.github.sceneview.gesture.CameraGestureDetector
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.atan
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin
import kotlin.math.tan

/** 三维舞台包围盒快照（米制，+Y 向上，+Z 为正面）。 */
data class StageBounds(
    val minX: Float,
    val maxX: Float,
    val minY: Float,
    val maxY: Float,
    val minZ: Float,
    val maxZ: Float
) {
    val width: Float get() = (maxX - minX).coerceAtLeast(0f)
    val height: Float get() = (maxY - minY).coerceAtLeast(0f)
    val depth: Float get() = (maxZ - minZ).coerceAtLeast(0f)
}

data class TurntableFramingResult(
    val pivot: Float3,
    val target: Float3,
    val baseDistance: Float,
    val pitchDeg: Float
)

/**
 * 纯 Kotlin 圆形旋转展示台构图与角度数学工具（无 Android Context 依赖，供 JVM 单测验证）。
 * - 圆台几何规格（米）：盘面直径 0.96m、顶面 y=0、底座总高 0.075m；
 * - 镜头仅在人物加载完成或舞台尺寸变化后按有效视口重算，旋转、换衣、收藏不重算。
 */
object TurntableFramingMath {

    const val TURNTABLE_DIAMETER_M = 0.96f
    const val TURNTABLE_TOTAL_THICKNESS_M = 0.075f
    const val DEFAULT_PITCH_DEG = 5.5f
    const val MIN_PITCH_DEG = 2.0f
    const val MAX_PITCH_DEG = 19.0f

    // SceneView CameraNode 默认焦距 28mm（传感器高度 24mm）对应的垂直视场角
    val DEFAULT_VERTICAL_FOV_RAD: Double = 2.0 * atan(12.0 / 28.0)

    /** 取人物世界包围盒的水平中心与鞋底接触面作为固定旋转中心 P。 */
    fun computePivot(personBounds: StageBounds): Float3 = Float3(
        x = (personBounds.minX + personBounds.maxX) * 0.5f,
        y = personBounds.minY,
        z = (personBounds.minZ + personBounds.maxZ) * 0.5f
    )

    fun normalizeAngle360(deg: Float): Float {
        val m = deg % 360f
        return if (m < 0f) m + 360f else m
    }

    /** 计算 fromDeg -> toDeg 的最短有向角差（区间 (-180, 180]），防止 359° -> 0° 倒转整圈。 */
    fun normalizeShortestDeltaDeg(fromDeg: Float, toDeg: Float): Float {
        var delta = (toDeg - fromDeg) % 360f
        if (delta > 180f) delta -= 360f
        if (delta <= -180f) delta += 360f
        return delta
    }

    fun computeFraming(
        personBounds: StageBounds,
        viewportWidthPx: Int,
        viewportHeightPx: Int,
        includeTurntable: Boolean = true,
        pitchDeg: Float = DEFAULT_PITCH_DEG,
        verticalFovRad: Double = DEFAULT_VERTICAL_FOV_RAD
    ): TurntableFramingResult {
        val avatarH = personBounds.height.coerceAtLeast(1.10f)
        val avatarW = personBounds.width.coerceAtLeast(0.42f)
        val avatarD = personBounds.depth.coerceAtLeast(0.24f)
        val pivot = computePivot(personBounds)

        val discDrop = if (includeTurntable) TURNTABLE_TOTAL_THICKNESS_M else 0f
        val discHalfW = if (includeTurntable) TURNTABLE_DIAMETER_M * 0.5f else avatarW * 0.5f
        val totalSpanY = avatarH + discDrop

        // 视点略微上移（+0.038 × 总高），让人台自然居中于顶栏 3D STUDIO（占顶 ~15%）与底部抽屉之间的宽敞安全区：
        // 发顶稳居 ~21%（远离顶栏文字），鞋底 ~82.6%，浅橡木圆台前缘 ~93.2%（留足底部画廊地面，彻底杜绝遮挡上下文字）
        val targetY = pivot.y - discDrop * 0.45f + totalSpanY * 0.538f
        val target = Float3(pivot.x, targetY, pivot.z)

        val aspect = if (viewportWidthPx > 0 && viewportHeightPx > 0) {
            (viewportWidthPx.toDouble() / viewportHeightPx.toDouble()).coerceIn(0.32, 2.5)
        } else {
            0.714
        }
        val tanHalfV = tan(verticalFovRad * 0.5)
        val tanHalfH = tanHalfV * aspect

        // 默认远景取景占比收敛至 66.5%（baseDistance ≈ 3.16m），让人模+浅橡木圆台与宏阔深邃的北欧画廊背景形成舒展呼吸比例
        val qH = 0.665
        val dy = (totalSpanY * 0.5) / (qH * tanHalfV) + (avatarD * 0.5) * 0.55

        val qWAvatar = 0.72
        val dxAvatar = (avatarW * 0.5) / (qWAvatar * tanHalfH) + (avatarD * 0.5) * 0.55

        // 在宽高比 [0.64, 0.80] 区间用 Smoothstep 平滑过渡盘面占比（0.66 -> 0.54），保持零阶跃且留足左右浮卡安全区
        val discRatioT = ((aspect - 0.64) / (0.80 - 0.64)).coerceIn(0.0, 1.0)
        val discSmooth = discRatioT * discRatioT * (3.0 - 2.0 * discRatioT)
        val qWDisc = 0.66 - 0.12 * discSmooth
        val dxDisc = if (includeTurntable) (discHalfW / (qWDisc * tanHalfH) + discHalfW * 0.20) else 0.0

        val distance = max(dy, max(dxAvatar, dxDisc)).toFloat().coerceIn(1.35f, 6.0f)
        return TurntableFramingResult(
            pivot = pivot,
            target = target,
            baseDistance = distance,
            pitchDeg = pitchDeg.coerceIn(MIN_PITCH_DEG, MAX_PITCH_DEG)
        )
    }
}

/**
 * 圆形旋转展示台相机与手势单一控制源：
 * - 单指水平拖动驱动旋转父节点 `yawDeg`（人+衣+转盘同转，禁止重复相机水平绕轨）；
 * - 单指垂直小幅拖动调整轻量俯角（禁止钻入台下）；
 * - 双指捏合与双击调整用户倍率（不触发自动回正、不改人物）；
 * - 切面板、换衣、收藏、自动旋转均不重新加载 GLB 或触发 Compose 重组。
 */
class TurntableCameraManipulator(
    var onYawApplied: ((Float) -> Unit)? = null,
    var onCameraParallaxChanged: ((pitchNormalized: Float, visualZoom: Float) -> Unit)? = null
) : CameraGestureDetector.CameraManipulator {

    var yawDeg: Float = 0f
        private set

    var pitchDeg: Float = TurntableFramingMath.DEFAULT_PITCH_DEG
        private set

    var userZoomFactor: Float = 1.0f
        private set

    /**
     * 外部空间环绕注入的叠加偏航角（度），仅作用于渲染层，绝不篡改用户自身旋转角 [yawDeg]。
     */
    var orbitalYawOffsetDeg: Float = 0f
        set(value) {
            if (abs(field - value) > 1e-4f) {
                field = value
                onYawApplied?.invoke(effectiveYawDeg)
            }
        }

    /**
     * 外部空间环绕注入的叠加机位拉远倍率（`1.0f` 基准 -> `1.18f` 退入后景），绝不篡改用户双指缩放 [userZoomFactor]。
     */
    var orbitalDistanceMultiplier: Float = 1.0f
        set(value) {
            field = value.coerceIn(0.80f, 1.60f)
        }

    /** 最终驱动旋转父节点的合成偏航角 = 用户自身角度 + 外部空间环绕叠加偏航角。 */
    val effectiveYawDeg: Float
        get() = TurntableFramingMath.normalizeAngle360(yawDeg + orbitalYawOffsetDeg)

    /**
     * 相机交互锁：分屏对比模式下设为 `true`，冻结当前视角与缩放倍率，
     * 避免用户误触旋转或双指缩放导致静态快照 A 与实时 B 身体脱节错位。
     */
    var interactionLocked: Boolean = false
        set(value) {
            field = value
            if (value) {
                grabActive = false
                pinchActive = false
                resettingView = false
                yawVelocityDegPerSec = 0f
            }
        }

    /** 归一化俯仰角（相对默认俯角 5.5° 映射至 -1..1），供 2D 画廊背景同步地平线微视差。 */
    val pitchNormalized: Float
        get() = ((pitchDeg - TurntableFramingMath.DEFAULT_PITCH_DEG) /
            (TurntableFramingMath.MAX_PITCH_DEG - TurntableFramingMath.DEFAULT_PITCH_DEG))
            .coerceIn(-1f, 1f)

    /** 直观放大倍率（1.0 为默认远景，>1.0 为捏合放大），供 2D 画廊背景同步缩放防穿帮。 */
    val visualZoom: Float
        get() = (1f / userZoomFactor.coerceIn(0.45f, 1.45f)).coerceIn(0.68f, 1.65f)

    private var lastReportedPitch: Float = 0f
    private var lastReportedZoom: Float = 1f

    private fun emitParallaxIfMoved() {
        val p = pitchNormalized
        val z = visualZoom
        if (abs(p - lastReportedPitch) > 0.005f || abs(z - lastReportedZoom) > 0.005f) {
            lastReportedPitch = p
            lastReportedZoom = z
            onCameraParallaxChanged?.invoke(p, z)
        }
    }

    var autoRotateEnabled: Boolean = false
        set(value) {
            field = value
            if (!value) autoRotatePausedByTouch = false
        }

    private var viewportW: Int = 1080
    private var viewportH: Int = 1500
    private var targetPos: Float3 = Float3(0f, 0.91f, 0f)
    private var baseDistance: Float = 3.16f

    private var grabActive = false
    private var lastGrabX = 0
    private var lastGrabY = 0
    private var lastMoveTimeNs = 0L
    private var yawVelocityDegPerSec = 0f

    private var pinchActive = false
    private var autoRotatePausedByTouch = false

    // 平滑回正视角动画目标
    private var resettingView = false
    private var resetStartYaw = 0f
    private var resetStartPitch = TurntableFramingMath.DEFAULT_PITCH_DEG
    private var resetStartZoom = 1.0f
    private var resetProgress = 0f

    /**
     * 悬浮 3D 成衣动画活跃标志：保持 SceneView 原生 vsync 帧循环唤醒（通过 `onBeforeRenderFloatingFrame` 零 Compose 重组驱动 3D 姿态），
     * 同时依然允许 [interactionLocked] 锁住人台相机手势，互不冲突。
     */
    var floatingAnimationActive: Boolean = false

    /**
     * 悬浮 3D 成衣独立平视相机覆写：
     * SceneView 的内部帧循环在 `renderer.render(view)` **之前**调用 `cameraManipulator.getTransform()` 写入 `cameraNode.transform`，
     * 而 `onFrame` 在 `renderFrame` **之后**才回调。因此悬浮态平视相机（eye=(0,0,5.2)）必须通过此处覆写，
     * 才能确保每一帧渲染都严格使用悬浮相机而非被 3.16m 人台相机覆盖导致成衣放大溢出屏幕。
     */
    var floatingCameraOverride: Mat4? = null

    /**
     * 悬浮态渲染前逐帧回调（在 SceneView `onBeforeRender` 内、早于 `renderer.render(view)` 执行），
     * 用于推进拖拽指数阻尼并同步写入 `floatingGroupNode` 的世界坐标/缩放/旋转，实现零延迟对齐。
     */
    var onBeforeRenderFloatingFrame: ((dtSec: Float) -> Unit)? = null

    override val isFrameActive: Boolean
        get() = floatingAnimationActive || (!interactionLocked && (
            grabActive ||
                pinchActive ||
                abs(yawVelocityDegPerSec) > 0.6f ||
                (autoRotateEnabled && !autoRotatePausedByTouch) ||
                resettingView
            ))

    override fun setViewport(width: Int, height: Int) {
        if (width > 0 && height > 0) {
            viewportW = width
            viewportH = height
        }
    }

    /** 仅在人物首次就绪、换人物或布局稳定尺寸变化时校准基准镜距，不重置用户 yaw 与缩放倍率。 */
    fun updateFraming(
        personBounds: StageBounds,
        viewportWidthPx: Int = viewportW,
        viewportHeightPx: Int = viewportH,
        includeTurntable: Boolean = true
    ): TurntableFramingResult {
        if (viewportWidthPx > 0 && viewportHeightPx > 0) {
            viewportW = viewportWidthPx
            viewportH = viewportHeightPx
        }
        val res = TurntableFramingMath.computeFraming(
            personBounds = personBounds,
            viewportWidthPx = viewportW,
            viewportHeightPx = viewportHeightPx,
            includeTurntable = includeTurntable,
            pitchDeg = pitchDeg
        )
        targetPos = res.target
        baseDistance = res.baseDistance
        return res
    }

    /** 「回正视角」仅平滑重置镜头方向与圆台角度，绝不改变所穿衣物。 */
    fun resetViewSmooth() {
        yawVelocityDegPerSec = 0f
        resetStartYaw = yawDeg
        resetStartPitch = pitchDeg
        resetStartZoom = userZoomFactor
        resetProgress = 0f
        resettingView = true
    }

    fun pauseAutoMotion() {
        yawVelocityDegPerSec = 0f
        grabActive = false
        pinchActive = false
        if (autoRotateEnabled) {
            autoRotatePausedByTouch = true
        }
    }

    fun resumeAutoRotateIfEnabled() {
        if (autoRotateEnabled) {
            autoRotatePausedByTouch = false
        }
    }

    override fun getTransform(): Mat4 {
        floatingCameraOverride?.let { return it }
        val clampedPitchRad = (pitchDeg * PI / 180.0)
        val distance = (baseDistance * userZoomFactor * orbitalDistanceMultiplier).coerceIn(0.90f, 8.2f)
        val yOffset = (distance * sin(clampedPitchRad)).toFloat()
        val zOffset = (distance * cos(clampedPitchRad)).toFloat()
        val eye = Float3(targetPos.x, targetPos.y + yOffset, targetPos.z + zOffset)
        return lookAt(eye = eye, target = targetPos, up = Float3(0f, 1f, 0f))
    }

    override fun grabBegin(x: Int, y: Int, strafe: Boolean) {
        if (interactionLocked) return
        grabActive = true
        resettingView = false
        autoRotatePausedByTouch = true
        yawVelocityDegPerSec = 0f
        lastGrabX = x
        lastGrabY = y
        lastMoveTimeNs = System.nanoTime()
    }

    override fun grabUpdate(x: Int, y: Int) {
        if (interactionLocked || !grabActive) return
        val dx = x - lastGrabX
        val dy = y - lastGrabY
        lastGrabX = x
        lastGrabY = y

        val now = System.nanoTime()
        val dtSec = ((now - lastMoveTimeNs).coerceAtLeast(1_000_000L)) / 1_000_000_000f
        lastMoveTimeNs = now

        val widthPx = viewportW.coerceAtLeast(360).toFloat()
        // 滑过一屏宽约转动 180°
        val dYaw = (dx / widthPx) * 180f
        yawDeg = TurntableFramingMath.normalizeAngle360(yawDeg + dYaw)

        val dPitch = (dy / viewportH.coerceAtLeast(480).toFloat()) * 22f
        pitchDeg = (pitchDeg + dPitch).coerceIn(
            TurntableFramingMath.MIN_PITCH_DEG,
            TurntableFramingMath.MAX_PITCH_DEG
        )

        val instVel = (dYaw / dtSec).coerceIn(-300f, 300f)
        yawVelocityDegPerSec = yawVelocityDegPerSec * 0.50f + instVel * 0.50f
        onYawApplied?.invoke(effectiveYawDeg)
        emitParallaxIfMoved()
    }

    override fun grabEnd() {
        grabActive = false
        if (abs(yawVelocityDegPerSec) < 12f) {
            yawVelocityDegPerSec = 0f
        }
    }

    override fun scrollBegin(x: Int, y: Int, separation: Float) {
        if (interactionLocked) return
        pinchActive = true
        resettingView = false
        yawVelocityDegPerSec = 0f
    }

    override fun scrollUpdate(x: Int, y: Int, prevSeparation: Float, currSeparation: Float) {
        if (interactionLocked || prevSeparation <= 1f || currSeparation <= 1f) return
        val ratio = (prevSeparation / currSeparation).coerceIn(0.85f, 1.18f)
        userZoomFactor = (userZoomFactor * ratio).coerceIn(0.45f, 1.45f)
        emitParallaxIfMoved()
    }

    override fun scrollEnd() {
        pinchActive = false
    }

    override fun doubleTapZoom(x: Int, y: Int, zoomIn: Boolean) {
        if (interactionLocked) return
        resettingView = false
        userZoomFactor = if (abs(userZoomFactor - 1.0f) < 0.12f) {
            0.64f
        } else {
            1.0f
        }
        emitParallaxIfMoved()
    }

    override fun stopInertia() {
        yawVelocityDegPerSec = 0f
    }

    override fun update(deltaTime: Float) {
        val dt = deltaTime.coerceIn(0f, 0.05f)
        if (floatingAnimationActive) {
            onBeforeRenderFloatingFrame?.invoke(dt)
        }
        if (interactionLocked) return
        if (dt <= 0f) return

        var yawChanged = false
        if (resettingView) {
            // 先快后慢舒缓回正曲线（900ms，3 次幂缓出，起手顺滑从容不急刹）
            resetProgress = (resetProgress + dt / 0.90f).coerceAtMost(1f)
            val inv = 1f - resetProgress
            val t = 1f - inv * inv * inv
            val shortestYawDelta = TurntableFramingMath.normalizeShortestDeltaDeg(resetStartYaw, 0f)
            yawDeg = TurntableFramingMath.normalizeAngle360(resetStartYaw + shortestYawDelta * t)
            pitchDeg = resetStartPitch + (TurntableFramingMath.DEFAULT_PITCH_DEG - resetStartPitch) * t
            userZoomFactor = resetStartZoom + (1.0f - resetStartZoom) * t
            yawChanged = true
            if (resetProgress >= 1f) {
                yawDeg = 0f
                pitchDeg = TurntableFramingMath.DEFAULT_PITCH_DEG
                userZoomFactor = 1.0f
                resettingView = false
            }
        } else if (!grabActive) {
            if (abs(yawVelocityDegPerSec) > 0.6f) {
                yawDeg = TurntableFramingMath.normalizeAngle360(yawDeg + yawVelocityDegPerSec * dt)
                yawVelocityDegPerSec *= exp(-3.6f * dt)
                if (abs(yawVelocityDegPerSec) <= 0.6f) {
                    yawVelocityDegPerSec = 0f
                }
                yawChanged = true
            } else if (autoRotateEnabled && !autoRotatePausedByTouch && !pinchActive) {
                // 每 22 秒旋转一整圈，如慢转画廊展示台般舒缓
                yawDeg = TurntableFramingMath.normalizeAngle360(yawDeg + (360f / 22f) * dt)
                yawChanged = true
            }
        }

        if (yawChanged) {
            onYawApplied?.invoke(effectiveYawDeg)
        }
        if (resettingView || abs(pitchNormalized - lastReportedPitch) > 0.005f || abs(visualZoom - lastReportedZoom) > 0.005f) {
            emitParallaxIfMoved()
        }
    }
}
