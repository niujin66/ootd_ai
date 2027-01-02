package com.ootd.ai.ui.spatial

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.atan
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.tan

/**
 * 2D → 3D 破框悬浮成衣状态机阶段：
 * `IDLE → [PREPARING] → LAUNCHING（第 0 帧即真 3D）→ FLOATING → RETURNING / TOSSING_TO_MANNEQUIN / HANGING_TO_RACK`。
 *
 * - [PREPARING]：远端/大体积 `.glb` 尚未就绪时，成衣留在原卡片内轻压 `0.97×` 扫光蓄力，
 *   绝不用 2D 纸片先行起飞半空跳变；待真 3D Ready 瞬间再一步破框飞出。
 */
enum class FloatingGarmentPhase {
    IDLE,
    PREPARING,
    LAUNCHING,
    FLOATING,
    RETURNING,
    TOSSING_TO_MANNEQUIN,
    HANGING_TO_RACK
}

/** 弹出源入口类型（决定底部 60% 玻璃双按钮文案与「挂进衣架」飞入行为）。 */
enum class FloatingSourceOrigin {
    SHOP_GRID,
    MY_WARDROBE_GRID,
    RACK_RAIL
}

/** 屏幕坐标系下的像素矩形（纯 Kotlin，无 Android 依赖，供单测验证起飞锚点与黑幕命中分流）。 */
data class FloatingRectPx(
    val left: Float,
    val top: Float,
    val right: Float,
    val bottom: Float
) {
    val width: Float get() = (right - left).coerceAtLeast(1f)
    val height: Float get() = (bottom - top).coerceAtLeast(1f)
    val centerX: Float get() = (left + right) * 0.5f
    val centerY: Float get() = (top + bottom) * 0.5f

    fun contains(x: Float, y: Float): Boolean =
        x in left..right && y in top..bottom
}

/** 破框进行立体细看的单品描述。 */
data class FloatingGarmentTarget(
    val id: String,
    val assetId: String,
    val title: String,
    val slot: String,
    val glbPath: String?,
    val rackFrontAsset: String? = null,
    val rackBackAsset: String? = null,
    val customThumbPath: String? = null,
    val isShopNew: Boolean = false,
    val sourceOrigin: FloatingSourceOrigin = FloatingSourceOrigin.MY_WARDROBE_GRID
)

/**
 * 悬浮成衣状态机快照：
 * - [isPreparing]：远端/未就绪 `.glb` 正在原卡片内蓄力加载，原图不离位、不显示黑幕；
 * - [isActive]：已正式进入破框弹出、悬浮、收回、抛衣或挂进衣架阶段；
 * - [using2dFallback]：仅当离线且该单品彻底无可用 `.glb` 文件时启用纯 2D 透视翻转，全程零跳变。
 */
data class FloatingGarmentState(
    val phase: FloatingGarmentPhase = FloatingGarmentPhase.IDLE,
    val target: FloatingGarmentTarget? = null,
    val originRect: FloatingRectPx? = null,
    val hangTargetRect: FloatingRectPx? = null,
    val progress: Float = 0f,
    val model3dReady: Boolean = false,
    val using2dFallback: Boolean = false
) {
    val isPreparing: Boolean get() = phase == FloatingGarmentPhase.PREPARING && target != null
    val isActive: Boolean get() = phase != FloatingGarmentPhase.IDLE && phase != FloatingGarmentPhase.PREPARING && target != null
    val preparingItemId: String? get() = if (isPreparing) target?.id else null
    val detachedItemId: String? get() = if (isActive) target?.id else null
}

/** 抛衣上台落地回调结果。 */
data class FloatingTossCompletion(
    val landedTarget: FloatingGarmentTarget?,
    val nextState: FloatingGarmentState
)

/** 挂进衣架飞入落地回调结果。 */
data class FloatingHangCompletion(
    val hungTarget: FloatingGarmentTarget?,
    val nextState: FloatingGarmentState
)

/**
 * 某一帧下悬浮成衣的完整姿态快照：
 * - 真 3D 世界坐标与缩放（[worldX] / [worldY] / [worldZ] / [worldScale]）：基于悬浮独立平视相机精确反投影，
 *   配合 `FilamentAsset.boundingBox` 单位高度预归一化，直接驱动 `floatingGroupNode` 在 3D 空间内沿迎面抛物线飞行；
 * - 2D 屏幕退化位移与缩放（[translationX] / [translationY] / [scale]）：仅在离线无 `.glb` 走纯 2D 翻转时使用；
 * - 悬空呼吸柔影（[breathBobNorm] / [shadowAlpha] / [shadowScale]）、44% 半透明黑幕与底层宫格纵深缩放（`1.0f ↔ 0.96f`）。
 */
data class FloatingGarmentPose(
    val translationX: Float,
    val translationY: Float,
    val scale: Float,
    val worldX: Float,
    val worldY: Float,
    val worldZ: Float,
    val worldScale: Float,
    val yawDeg: Float,
    val pitchDeg: Float,
    val rollDeg: Float,
    val alpha: Float,
    val scrimAlpha: Float,
    val backdropScale: Float,
    val breathBobNorm: Float,
    val shadowAlpha: Float,
    val shadowScale: Float,
    val hitBox: FloatingRectPx
)

/**
 * 拖拽旋转指数阻尼追随纯 Kotlin 状态步进器（严格对齐 `floating-garment-demo.html` 轻盈丝线悬吊手感）：
 * - 拖动时仅更新目标角（`targetYawDeg / targetPitchDeg`），实际渲染角每帧按 `1 - exp(-dt * 12)` 指数追随；
 * - 松手后水平角保留平滑惯性滑行（`exp(-dt * 4.2)`），俯仰角按 `1 - exp(-dt * 4.8)` 温柔回正至 `0°`。
 */
data class FloatingDragDampingState(
    val targetYawDeg: Float = 0f,
    val targetPitchDeg: Float = 0f,
    val displayYawDeg: Float = 0f,
    val displayPitchDeg: Float = 0f,
    val yawInertiaVelDegPerSec: Float = 0f,
    val isDragging: Boolean = false
)

object FloatingDragDamping {
    const val FOLLOW_RESPONSE_RATE = 12.0f
    const val PITCH_RETURN_RATE = 4.8f
    const val YAW_INERTIA_DECAY_RATE = 4.2f
    const val MAX_PITCH_DEG = 34.0f
    const val MAX_INERTIA_VEL_DEG_S = 320.0f

    fun step(state: FloatingDragDampingState, dtSecRaw: Float): FloatingDragDampingState {
        val dt = dtSecRaw.coerceIn(0f, 0.05f)
        if (dt <= 0f) return state

        var nextTargetYaw = state.targetYawDeg
        var nextTargetPitch = state.targetPitchDeg.coerceIn(-MAX_PITCH_DEG, MAX_PITCH_DEG)
        var nextVelYaw = state.yawInertiaVelDegPerSec

        if (!state.isDragging) {
            if (abs(nextVelYaw) > 0.4f) {
                nextTargetYaw += nextVelYaw * dt
                nextVelYaw *= exp((-dt * YAW_INERTIA_DECAY_RATE).toDouble()).toFloat()
            } else {
                nextVelYaw = 0f
            }
            val pitchReturn = (1.0 - exp((-dt * PITCH_RETURN_RATE).toDouble())).toFloat()
            nextTargetPitch += (0f - nextTargetPitch) * pitchReturn
            if (abs(nextTargetPitch) < 0.02f) nextTargetPitch = 0f
        } else {
            nextVelYaw = 0f
        }

        val followRate = (1.0 - exp((-dt * FOLLOW_RESPONSE_RATE).toDouble())).toFloat()
        val nextDisplayYaw = state.displayYawDeg + (nextTargetYaw - state.displayYawDeg) * followRate
        val nextDisplayPitch = state.displayPitchDeg + (nextTargetPitch - state.displayPitchDeg) * followRate

        return state.copy(
            targetYawDeg = nextTargetYaw,
            targetPitchDeg = nextTargetPitch,
            displayYawDeg = nextDisplayYaw,
            displayPitchDeg = nextDisplayPitch,
            yawInertiaVelDegPerSec = nextVelYaw
        )
    }
}

/** 屏幕矩形反投影到悬浮独立平视相机 `z = 0` 平面后的世界坐标与高度缩放。 */
data class FloatingWorldAnchor(
    val x: Float,
    val y: Float,
    val z: Float,
    val scale: Float
)

/**
 * 纯 Kotlin 悬浮成衣 3D 世界坐标反投影、迎面 Z 弧线运动学、悬空呼吸柔影、44% 黑幕与双向纵深（`1.0f → 0.96f`）判定引擎。
 */
object FloatingGarmentPhysics {

    /** 破框弹出与侧身转正时长（精确对齐 floating-garment-demo.html 并略偏从容）。 */
    const val LAUNCH_DURATION_MS = 1120

    /** 点外侧黑幕或按钮收回时长（与 floating-garment-demo.html 的 0.80s 严格一致）。 */
    const val RETURN_DURATION_MS = 800

    /** 抛衣上台弧线时长。 */
    const val TOSS_DURATION_MS = 720

    /** 挂进衣架缩飞入顶栏胶囊时长。 */
    const val HANG_TO_RACK_DURATION_MS = 680

    /** 悬浮专用平视影棚相机距离 `eye = (0, 0, 5.2)` → `target = (0, 0, 0)`（与 floating-garment-demo.html 同源）。 */
    const val FLOATING_CAMERA_Z = 5.2f

    /** 悬浮终点 Z 坐标（温和迎面靠近镜头，保留立体层次又避免贴脸过巨）。 */
    const val TARGET_WORLD_Z = 0.28f

    /** 悬浮终点占视口高度基准比例（约 46%，在竖屏手机上完整舒适呈现并给上下留足呼吸留白）。 */
    const val TARGET_HEIGHT_FRACTION = 0.46f

    /** 悬浮终点占视口宽度安全上限（约 66%，保证 360° 旋转或宽袖廓形左右留足边距不越界）。 */
    const val TARGET_WIDTH_MAX_FRACTION = 0.66f

    /** 悬浮终点略居中偏上偏移比例（避让底部 60% 液态玻璃双按钮条与底部阴影）。 */
    const val TARGET_CENTER_Y_FRACTION = 0.085f

    /** 破框弹出真 3D 抛物线弧高与迎面 Z 弧突。 */
    const val LAUNCH_ARC_Y_FRACTION = 0.09f
    const val LAUNCH_ARC_Z = 0.22f

    /** SceneView 默认 28mm 焦距（24mm 传感器高）对应的垂直视场角弧度。 */
    val DEFAULT_VERTICAL_FOV_RAD: Double = 2.0 * atan(12.0 / 28.0)

    /** 克制半透明黑色背景幕布目标不透明度（约 0.44f，无矩形弹窗框）。 */
    const val SCRIM_MAX_ALPHA = 0.44f

    /** 双向纵深推远：3D 成衣迎面破框时底层宫格轻微退缩至 0.96f，收回时回弹至 1.0f。 */
    const val BACKDROP_MIN_SCALE = 0.96f

    /** 初始侧身角（对齐 floating-garment-demo.html：±62° → 0° 舒缓转正，严禁 360° 狂转）。 */
    const val START_SIDE_YAW_DEG = 62.0f
    const val START_ROLL_DEG = 6.2f
    const val START_PITCH_DEG = 4.0f

    /** 悬浮微呼吸节奏系数（放慢约 15%，更松弛自然）。 */
    const val BREATH_TIME_SCALE = 0.85f

    /** 「抛衣上台（Toss-to-TryOn）」手势触发阈值：垂直上滑 > 72dp 且 velocityY < -1400 px/s。 */
    const val TOSS_MIN_UPWARD_DP = 72.0f
    const val TOSS_VELOCITY_Y_THRESHOLD_PX_S = -1400.0f

    /** 斜后方虚化 3D 人台在舞台中的相对锚点。 */
    const val MANNEQUIN_ANCHOR_X_FRACTION = 0.21f
    const val MANNEQUIN_ANCHOR_Y_FRACTION = 0.36f

    private fun lerp(a: Float, b: Float, t: Float): Float = a + (b - a) * t

    private fun smoothstep(edge0: Float, edge1: Float, x: Float): Float {
        val t = ((x - edge0) / (edge1 - edge0)).coerceIn(0f, 1f)
        return t * t * (3f - 2f * t)
    }

    /** 计算悬浮平视相机在世界 `z = planeZ` 处的可视高度。 */
    fun visibleHeightAtZ(
        planeZ: Float = 0f,
        verticalFovRad: Double = DEFAULT_VERTICAL_FOV_RAD
    ): Float {
        val dist = (FLOATING_CAMERA_Z - planeZ).coerceAtLeast(0.5f)
        return (2.0 * tan(verticalFovRad * 0.5) * dist).toFloat()
    }

    /** 将卡片在 `FilamentTryOnStage` 容器内的本地像素矩形精确反投影到 `z = 0` 世界平面。 */
    fun unprojectRectToWorld(
        rect: FloatingRectPx,
        viewportW: Float,
        viewportH: Float,
        verticalFovRad: Double = DEFAULT_VERTICAL_FOV_RAD
    ): FloatingWorldAnchor {
        val safeW = viewportW.coerceAtLeast(320f)
        val safeH = viewportH.coerceAtLeast(480f)
        val visH = visibleHeightAtZ(planeZ = 0f, verticalFovRad = verticalFovRad)
        val visW = visH * (safeW / safeH)
        val ndcX = (rect.centerX / safeW) * 2f - 1f
        val ndcY = -((rect.centerY / safeH) * 2f - 1f)
        val scale = ((rect.height / safeH) * visH).coerceAtLeast(0.10f)
        return FloatingWorldAnchor(
            x = ndcX * visW * 0.5f,
            y = ndcY * visH * 0.5f,
            z = 0f,
            scale = scale
        )
    }

    /** 将容器内像素点反投影到指定世界深度 `planeZ`。 */
    fun unprojectPointToWorld(
        px: Float,
        py: Float,
        viewportW: Float,
        viewportH: Float,
        planeZ: Float = 0f,
        verticalFovRad: Double = DEFAULT_VERTICAL_FOV_RAD
    ): FloatingWorldAnchor {
        val safeW = viewportW.coerceAtLeast(320f)
        val safeH = viewportH.coerceAtLeast(480f)
        val visH = visibleHeightAtZ(planeZ = planeZ, verticalFovRad = verticalFovRad)
        val visW = visH * (safeW / safeH)
        val ndcX = (px / safeW) * 2f - 1f
        val ndcY = -((py / safeH) * 2f - 1f)
        return FloatingWorldAnchor(
            x = ndcX * visW * 0.5f,
            y = ndcY * visH * 0.5f,
            z = planeZ,
            scale = 1f
        )
    }

    /** 计算悬浮终点世界位置与安全限幅缩放（占视口高度 ~46% 且宽不超视口 66%，确保任何竖屏手机一屏完整装下）。 */
    fun computeFloatingTargetWorld(
        viewportW: Float,
        viewportH: Float,
        garmentAspectRatio: Float = 0.72f,
        verticalFovRad: Double = DEFAULT_VERTICAL_FOV_RAD
    ): FloatingWorldAnchor {
        val safeW = viewportW.coerceAtLeast(320f)
        val safeH = viewportH.coerceAtLeast(480f)
        val planeH = visibleHeightAtZ(planeZ = TARGET_WORLD_Z, verticalFovRad = verticalFovRad)
        val planeW = planeH * (safeW / safeH)
        val safeAspect = garmentAspectRatio.coerceIn(0.42f, 1.85f)
        val desiredScale = planeH * TARGET_HEIGHT_FRACTION
        val maxWidthScale = (planeW * TARGET_WIDTH_MAX_FRACTION) / safeAspect
        val clampedScale = min(desiredScale, maxWidthScale).coerceAtLeast(0.36f)
        return FloatingWorldAnchor(
            x = 0f,
            y = planeH * TARGET_CENTER_Y_FRACTION,
            z = TARGET_WORLD_Z,
            scale = clampedScale
        )
    }

    /** 单次缓出位移曲线（与 floating-garment-demo.html 数学完全一致：`1 - (1 - u)^3.6`）。 */
    fun easeOutWeighted(t: Float): Float {
        val u = t.coerceIn(0f, 1f)
        return (1.0 - (1.0 - u).pow(3.6)).toFloat()
    }

    /** 侧身转正单次缓出曲线（略更舒缓 `1 - (1 - u)^3.0`，让 62° 侧身转正立体感清晰可见）。 */
    fun easeOutRotation(t: Float): Float {
        val u = t.coerceIn(0f, 1f)
        return (1.0 - (1.0 - u).pow(3.0)).toFloat()
    }

    /** 收回对称缓动曲线（与 floating-garment-demo.html 的 `easeInOutCubic` 严格一致）。 */
    fun easeInOutCubic(t: Float): Float {
        val u = t.coerceIn(0f, 1f)
        return if (u < 0.5f) {
            4f * u * u * u
        } else {
            (1.0 - (-2.0 * u + 2.0).pow(3.0) / 2.0).toFloat()
        }
    }

    /** 判定是否触发「抛衣上台（Toss-to-TryOn）」：须同时满足向上位移 > 72dp 且向上速度 < -1400 px/s。 */
    fun shouldTriggerToss(
        deltaYPx: Float,
        velocityYPxPerSec: Float,
        density: Float
    ): Boolean {
        val minDisplacementPx = TOSS_MIN_UPWARD_DP * density.coerceAtLeast(1f)
        return deltaYPx < -minDisplacementPx && velocityYPxPerSec < TOSS_VELOCITY_Y_THRESHOLD_PX_S
    }

    /** 计算悬浮检视态下成衣的精准投影包围盒（包围盒内接管 360° 拖转/抛衣，包围盒外点击严格仅收回）。 */
    fun computeInspectHitBox(stageW: Float, stageH: Float): FloatingRectPx {
        val safeW = stageW.coerceAtLeast(320f)
        val safeH = stageH.coerceAtLeast(560f)
        val boxW = (safeW * 0.64f).coerceIn(196f, safeW * 0.74f)
        val boxH = (safeH * 0.45f).coerceIn(220f, safeH * 0.52f)
        val cx = safeW * 0.50f
        val cy = safeH * 0.415f
        return FloatingRectPx(
            left = cx - boxW * 0.5f,
            top = cy - boxH * 0.5f,
            right = cx + boxW * 0.5f,
            bottom = cy + boxH * 0.5f
        )
    }

    /** 命中分流：true = 落入悬浮成衣包围盒接管 360° 旋转/抛衣；false = 落入成衣轮廓外黑幕区（只收回绝不连弹）。 */
    fun isPointInsideGarmentHitBox(x: Float, y: Float, hitBox: FloatingRectPx): Boolean =
        hitBox.contains(x, y)

    /** 根据起飞卡片相对屏幕中心的左右位置自动决定 ±62° 初始侧身方向。 */
    fun resolveSideSign(originRect: FloatingRectPx?, stageW: Float): Float {
        val ox = originRect?.centerX ?: (stageW * 0.5f)
        val dx = ox - stageW * 0.5f
        return when {
            dx < -16f -> 1f
            dx > 16f -> -1f
            else -> 1f
        }
    }

    /**
     * 计算单帧悬浮成衣的真 3D 世界坐标姿态、悬空呼吸柔影、44% 黑幕透明度与底层宫格纵深缩放（`1.0f ↔ 0.96f`）。
     *
     * @param stageW 实际 3D 舞台容器宽度（像素）
     * @param stageH 实际 3D 舞台容器高度（像素）
     * @param garmentAspectRatio 同步预归一化得到的成衣宽高比（宽 / 高），用于窄屏安全限幅
     * @param verticalFovRad 悬浮相机垂直视场角弧度（与 `cameraNode` 一致）
     */
    fun computePose(
        state: FloatingGarmentState,
        stageW: Float,
        stageH: Float,
        breathTimeSec: Float,
        userYawDeg: Float = 0f,
        userPitchDeg: Float = 0f,
        reducedMotion: Boolean = false,
        garmentAspectRatio: Float = 0.72f,
        verticalFovRad: Double = DEFAULT_VERTICAL_FOV_RAD
    ): FloatingGarmentPose {
        val safeW = stageW.coerceAtLeast(320f)
        val safeH = stageH.coerceAtLeast(480f)
        val hitBox = computeInspectHitBox(safeW, safeH)
        val origin = state.originRect ?: FloatingRectPx(
            left = safeW * 0.35f,
            top = safeH * 0.24f,
            right = safeW * 0.65f,
            bottom = safeH * 0.54f
        )
        val sideSign = resolveSideSign(origin, safeW)

        // 2D 屏幕退化空间坐标（仅无 GLB 纯 2D 翻转时使用）
        val originDx = origin.centerX - hitBox.centerX
        val originDy = origin.centerY - hitBox.centerY
        val originScale2d = (origin.height / hitBox.height).coerceIn(0.30f, 0.85f)

        // 真 3D 世界空间起点与终点（精准反投影自卡片本地像素坐标）
        val visH0 = visibleHeightAtZ(planeZ = 0f, verticalFovRad = verticalFovRad)
        val planeHTarget = visibleHeightAtZ(planeZ = TARGET_WORLD_Z, verticalFovRad = verticalFovRad)
        val startWorld = unprojectRectToWorld(origin, safeW, safeH, verticalFovRad)
        val targetWorld = computeFloatingTargetWorld(safeW, safeH, garmentAspectRatio, verticalFovRad)

        val bt = breathTimeSec * BREATH_TIME_SCALE
        val normBob = if (reducedMotion) 0f else {
            (sin(bt * 1.13) * 0.62 + sin(bt * 0.71 + 1.4) * 0.38).toFloat()
        }
        val breathBobScreenY = normBob * (safeH * 0.011f)
        // 世界空间 +Y 向上，与屏幕坐标相反，保持自然呼吸浮动幅度约 ±1.1% 视口高
        val breathBobWorldY = normBob * (planeHTarget * 0.011f)
        val breathYaw = if (reducedMotion) 0f else {
            (sin(bt * 0.59 + 0.9) * 0.65 + cos(bt * 0.37) * 0.35).toFloat() * 2.6f
        }
        val breathPitch = if (reducedMotion) 0f else {
            (sin(bt * 0.83 + 0.5) * 0.60 + cos(bt * 0.47) * 0.40).toFloat() * 1.6f
        }
        val breathRoll = if (reducedMotion) 0f else {
            (sin(bt * 0.67 + 1.8) * 0.65 + sin(bt * 0.41) * 0.35).toFloat() * 1.8f
        }

        val p = state.progress.coerceIn(0f, 1f)
        return when (state.phase) {
            FloatingGarmentPhase.IDLE,
            FloatingGarmentPhase.PREPARING -> FloatingGarmentPose(
                translationX = originDx,
                translationY = originDy,
                scale = originScale2d,
                worldX = startWorld.x,
                worldY = startWorld.y,
                worldZ = startWorld.z,
                worldScale = startWorld.scale,
                yawDeg = sideSign * START_SIDE_YAW_DEG,
                pitchDeg = 0f,
                rollDeg = 0f,
                alpha = 0f,
                scrimAlpha = 0f,
                backdropScale = 1.0f,
                breathBobNorm = 0f,
                shadowAlpha = 0f,
                shadowScale = 1f,
                hitBox = hitBox
            )

            FloatingGarmentPhase.LAUNCHING -> {
                val e = easeOutWeighted(p)
                val eRot = easeOutRotation(p)
                val arcLift2d = if (reducedMotion) 0f else sin(p * PI).toFloat() * (safeH * 0.055f)
                val arcWorldY = if (reducedMotion) 0f else sin(p * PI).toFloat() * (visH0 * LAUNCH_ARC_Y_FRACTION)
                val arcWorldZ = if (reducedMotion) 0f else sin(p * PI).toFloat() * LAUNCH_ARC_Z
                val hoverBlend = smoothstep(0.68f, 1.0f, p)
                val startYaw = if (reducedMotion) 0f else sideSign * START_SIDE_YAW_DEG
                val startRoll = if (reducedMotion) 0f else -sideSign * START_ROLL_DEG
                val startPitch = if (reducedMotion) 0f else START_PITCH_DEG
                val scrimFadeIn = easeOutWeighted((p / 0.68f).coerceIn(0f, 1f)) * SCRIM_MAX_ALPHA
                val bgScale = if (reducedMotion) 1.0f else lerp(1.0f, BACKDROP_MIN_SCALE, e)
                val effBob = normBob * hoverBlend
                val shadowVis = smoothstep(0.30f, 1.0f, p)
                val shadowAlpha = (shadowVis * (0.88f - effBob * 0.14f)).coerceIn(0f, 1f)
                val shadowScale = (1f - effBob * 0.08f).coerceIn(0.84f, 1.16f)

                FloatingGarmentPose(
                    translationX = lerp(originDx, 0f, e),
                    translationY = lerp(originDy, 0f, e) - arcLift2d - breathBobScreenY * hoverBlend,
                    scale = lerp(originScale2d, 1.0f, e),
                    worldX = lerp(startWorld.x, targetWorld.x, e),
                    worldY = lerp(startWorld.y, targetWorld.y, e) + arcWorldY + breathBobWorldY * hoverBlend,
                    worldZ = lerp(startWorld.z, targetWorld.z, e) + arcWorldZ,
                    worldScale = lerp(startWorld.scale, targetWorld.scale, e),
                    yawDeg = lerp(startYaw, 0f, eRot) + (breathYaw + userYawDeg) * hoverBlend,
                    pitchDeg = lerp(startPitch, 0f, eRot) + (breathPitch + userPitchDeg) * hoverBlend,
                    rollDeg = lerp(startRoll, 0f, eRot) + breathRoll * hoverBlend,
                    alpha = (0.88f + p * 0.12f).coerceIn(0f, 1f),
                    scrimAlpha = scrimFadeIn,
                    backdropScale = bgScale,
                    breathBobNorm = effBob,
                    shadowAlpha = shadowAlpha,
                    shadowScale = shadowScale,
                    hitBox = hitBox
                )
            }

            FloatingGarmentPhase.FLOATING -> {
                val shadowAlpha = (0.88f - normBob * 0.14f).coerceIn(0f, 1f)
                val shadowScale = (1f - normBob * 0.08f).coerceIn(0.84f, 1.16f)
                FloatingGarmentPose(
                    translationX = 0f,
                    translationY = -breathBobScreenY,
                    scale = 1.0f,
                    worldX = targetWorld.x,
                    worldY = targetWorld.y + breathBobWorldY,
                    worldZ = targetWorld.z,
                    worldScale = targetWorld.scale,
                    yawDeg = breathYaw + userYawDeg,
                    pitchDeg = breathPitch + userPitchDeg,
                    rollDeg = breathRoll,
                    alpha = 1.0f,
                    scrimAlpha = SCRIM_MAX_ALPHA,
                    backdropScale = if (reducedMotion) 1.0f else BACKDROP_MIN_SCALE,
                    breathBobNorm = normBob,
                    shadowAlpha = shadowAlpha,
                    shadowScale = shadowScale,
                    hitBox = hitBox
                )
            }

            FloatingGarmentPhase.RETURNING -> {
                val e = easeInOutCubic(p)
                val arcLift2d = if (reducedMotion) 0f else sin(p * PI).toFloat() * (safeH * 0.038f)
                val arcWorldY = if (reducedMotion) 0f else sin(p * PI).toFloat() * (visH0 * 0.08f)
                val arcWorldZ = if (reducedMotion) 0f else sin(p * PI).toFloat() * 0.20f
                val endYaw = if (reducedMotion) 0f else sideSign * (START_SIDE_YAW_DEG * 0.90f)
                val bgScale = if (reducedMotion) 1.0f else lerp(BACKDROP_MIN_SCALE, 1.0f, e)
                val shadowFade = (1f - p * 2.8f).coerceIn(0f, 1f) * 0.84f
                FloatingGarmentPose(
                    translationX = lerp(0f, originDx, e),
                    translationY = lerp(0f, originDy, e) - arcLift2d,
                    scale = lerp(1.0f, originScale2d, e),
                    worldX = lerp(targetWorld.x, startWorld.x, e),
                    worldY = lerp(targetWorld.y, startWorld.y, e) + arcWorldY,
                    worldZ = lerp(targetWorld.z, startWorld.z, e) + arcWorldZ,
                    worldScale = lerp(targetWorld.scale, startWorld.scale, e),
                    yawDeg = lerp(userYawDeg, endYaw, e),
                    pitchDeg = lerp(userPitchDeg, 0f, e),
                    rollDeg = lerp(0f, -sideSign * START_ROLL_DEG, e),
                    alpha = ((1f - p) / 0.18f).coerceIn(0f, 1f),
                    scrimAlpha = (1f - e) * SCRIM_MAX_ALPHA,
                    backdropScale = bgScale,
                    breathBobNorm = 0f,
                    shadowAlpha = shadowFade,
                    shadowScale = 1f,
                    hitBox = hitBox
                )
            }

            FloatingGarmentPhase.TOSSING_TO_MANNEQUIN -> {
                val e = easeOutWeighted(p)
                val anchorX = safeW * MANNEQUIN_ANCHOR_X_FRACTION
                val anchorY = safeH * MANNEQUIN_ANCHOR_Y_FRACTION
                val targetDx = anchorX - hitBox.centerX
                val targetDy = anchorY - hitBox.centerY
                val tossArcLift2d = if (reducedMotion) 0f else sin(p * PI).toFloat() * (safeH * 0.14f)
                val manWorld = unprojectPointToWorld(anchorX, anchorY, safeW, safeH, planeZ = -0.35f, verticalFovRad = verticalFovRad)
                val tossArcWorldY = if (reducedMotion) 0f else sin(p * PI).toFloat() * (visH0 * 0.14f)
                val tossArcWorldZ = if (reducedMotion) 0f else sin(p * PI).toFloat() * 0.18f
                val bgScale = if (reducedMotion) 1.0f else lerp(BACKDROP_MIN_SCALE, 1.0f, e)
                val shadowFade = (1f - p * 3.0f).coerceIn(0f, 1f) * 0.80f
                FloatingGarmentPose(
                    translationX = lerp(0f, targetDx, e),
                    translationY = lerp(0f, targetDy, e) - tossArcLift2d,
                    scale = lerp(1.0f, 0.28f, e),
                    worldX = lerp(targetWorld.x, manWorld.x, e),
                    worldY = lerp(targetWorld.y, manWorld.y, e) + tossArcWorldY,
                    worldZ = lerp(targetWorld.z, manWorld.z, e) + tossArcWorldZ,
                    worldScale = lerp(targetWorld.scale, targetWorld.scale * 0.26f, e),
                    yawDeg = lerp(userYawDeg, -28f, e),
                    pitchDeg = lerp(userPitchDeg, -14f, e),
                    rollDeg = lerp(0f, -12f, e),
                    alpha = ((1f - p) / 0.22f).coerceIn(0f, 1f),
                    scrimAlpha = (1f - e) * SCRIM_MAX_ALPHA,
                    backdropScale = bgScale,
                    breathBobNorm = 0f,
                    shadowAlpha = shadowFade,
                    shadowScale = 1f,
                    hitBox = hitBox
                )
            }

            FloatingGarmentPhase.HANGING_TO_RACK -> {
                val e = easeOutWeighted(p)
                val destX = state.hangTargetRect?.centerX ?: (safeW * 0.24f)
                val destY = state.hangTargetRect?.centerY ?: (safeH * 0.08f)
                val targetDx = destX - hitBox.centerX
                val targetDy = destY - hitBox.centerY
                val hangArcLift2d = if (reducedMotion) 0f else sin(p * PI).toFloat() * (safeH * 0.08f)
                val hangWorld = unprojectPointToWorld(destX, destY, safeW, safeH, planeZ = 0f, verticalFovRad = verticalFovRad)
                val hangArcWorldY = if (reducedMotion) 0f else sin(p * PI).toFloat() * (visH0 * 0.08f)
                val hangArcWorldZ = if (reducedMotion) 0f else sin(p * PI).toFloat() * 0.16f
                val bgScale = if (reducedMotion) 1.0f else lerp(BACKDROP_MIN_SCALE, 1.0f, e)
                val shadowFade = (1f - p * 3.0f).coerceIn(0f, 1f) * 0.80f
                FloatingGarmentPose(
                    translationX = lerp(0f, targetDx, e),
                    translationY = lerp(0f, targetDy, e) - hangArcLift2d,
                    scale = lerp(1.0f, 0.16f, e),
                    worldX = lerp(targetWorld.x, hangWorld.x, e),
                    worldY = lerp(targetWorld.y, hangWorld.y, e) + hangArcWorldY,
                    worldZ = lerp(targetWorld.z, hangWorld.z, e) + hangArcWorldZ,
                    worldScale = lerp(targetWorld.scale, targetWorld.scale * 0.15f, e),
                    yawDeg = lerp(userYawDeg, -38f, e),
                    pitchDeg = lerp(userPitchDeg, -10f, e),
                    rollDeg = lerp(0f, -14f, e),
                    alpha = ((1f - p) / 0.20f).coerceIn(0f, 1f),
                    scrimAlpha = (1f - e) * SCRIM_MAX_ALPHA,
                    backdropScale = bgScale,
                    breathBobNorm = 0f,
                    shadowAlpha = shadowFade,
                    shadowScale = 1f,
                    hitBox = hitBox
                )
            }
        }
    }
}

/**
 * 纯 Kotlin 悬浮成衣状态机归约器：
 * - 第 0 帧即真 3D 破框（未就绪先进入 [FloatingGarmentPhase.PREPARING] 原卡扫光蓄力，绝不用 2D 纸片抢飞跳变）；
 * - 严格遵循「黑幕拦截 + 点击衣物外仅收回绝不连弹」规范。
 */
object FloatingGarmentReducer {

    /**
     * 从宫格或衣架触发破框弹出：
     * - 若当前已有悬浮成衣（[LAUNCHING] / [FLOATING]），任何外部误触发都严格仅执行收回（`RETURNING`），绝不连弹新衣；
     * - 若有 `.glb` 且已就绪（[isGlbAlreadyReady] = true）：第 0 帧直接进入 [LAUNCHING] 真 3D 破框；
     * - 若有 `.glb` 但仍在加载中：进入 [PREPARING]，留在原卡片轻压 `0.97×` 扫光蓄力，待 [onPreparedModelReady] 再真 3D 弹出；
     * - 仅当彻底离线且完全无 `.glb` 文件（`hasValidGlb == false`）时，走纯 2D 透视翻转且全程不跳变。
     */
    fun launch(
        state: FloatingGarmentState,
        target: FloatingGarmentTarget,
        originRect: FloatingRectPx?,
        hasValidGlb: Boolean,
        isGlbAlreadyReady: Boolean = hasValidGlb
    ): FloatingGarmentState {
        if (state.phase == FloatingGarmentPhase.LAUNCHING || state.phase == FloatingGarmentPhase.FLOATING) {
            return requestReturn(state)
        }
        if (state.phase == FloatingGarmentPhase.PREPARING) {
            if (state.target?.id == target.id) return FloatingGarmentState()
        } else if (state.phase != FloatingGarmentPhase.IDLE) {
            return state
        }

        if (!hasValidGlb) {
            return FloatingGarmentState(
                phase = FloatingGarmentPhase.LAUNCHING,
                target = target,
                originRect = originRect,
                progress = 0f,
                model3dReady = false,
                using2dFallback = true
            )
        }
        return if (isGlbAlreadyReady) {
            FloatingGarmentState(
                phase = FloatingGarmentPhase.LAUNCHING,
                target = target,
                originRect = originRect,
                progress = 0f,
                model3dReady = true,
                using2dFallback = false
            )
        } else {
            FloatingGarmentState(
                phase = FloatingGarmentPhase.PREPARING,
                target = target,
                originRect = originRect,
                progress = 0f,
                model3dReady = false,
                using2dFallback = false
            )
        }
    }

    /** 原卡片蓄力期间真 3D 模型解码就绪 -> 立即第 0 帧真 3D 破框飞出。 */
    fun onPreparedModelReady(state: FloatingGarmentState): FloatingGarmentState =
        if (state.phase == FloatingGarmentPhase.PREPARING && state.target != null) {
            state.copy(
                phase = FloatingGarmentPhase.LAUNCHING,
                progress = 0f,
                model3dReady = true,
                using2dFallback = false
            )
        } else state

    /** 原卡片蓄力期间远端/离线模型加载失败 -> 优雅切为纯 2D 透视翻转，全程无跳变。 */
    fun onPreparedModelFailed(state: FloatingGarmentState): FloatingGarmentState =
        if (state.phase == FloatingGarmentPhase.PREPARING && state.target != null) {
            state.copy(
                phase = FloatingGarmentPhase.LAUNCHING,
                progress = 0f,
                model3dReady = false,
                using2dFallback = true
            )
        } else state

    fun cancelPreparing(state: FloatingGarmentState): FloatingGarmentState =
        if (state.phase == FloatingGarmentPhase.PREPARING) FloatingGarmentState() else state

    /**
     * 全屏半透明黑幕点击分流（核心红线）：
     * - 落在悬浮成衣包围盒外任意坐标（即使下方正好是另一件商品框图）-> 仅进入 [FloatingGarmentPhase.RETURNING] 收回当前成衣，绝不切换弹新衣；
     * - 落在包围盒内 -> 保持当前态，交由 360° 拖转或抛衣手势处理。
     */
    fun onTapScreenAt(
        state: FloatingGarmentState,
        tapX: Float,
        tapY: Float,
        hitBox: FloatingRectPx
    ): FloatingGarmentState {
        if (state.phase != FloatingGarmentPhase.FLOATING && state.phase != FloatingGarmentPhase.LAUNCHING) {
            return state
        }
        return if (FloatingGarmentPhysics.isPointInsideGarmentHitBox(tapX, tapY, hitBox)) {
            state
        } else {
            requestReturn(state)
        }
    }

    fun updateProgress(state: FloatingGarmentState, progress: Float): FloatingGarmentState =
        if (!state.isActive) state else state.copy(progress = progress.coerceIn(0f, 1f))

    fun onLaunchCompleted(state: FloatingGarmentState): FloatingGarmentState =
        if (state.phase == FloatingGarmentPhase.LAUNCHING) {
            state.copy(phase = FloatingGarmentPhase.FLOATING, progress = 1f)
        } else state

    fun requestReturn(state: FloatingGarmentState): FloatingGarmentState =
        if (state.phase == FloatingGarmentPhase.LAUNCHING || state.phase == FloatingGarmentPhase.FLOATING) {
            state.copy(
                phase = FloatingGarmentPhase.RETURNING,
                progress = 0f
            )
        } else state

    fun onReturnCompleted(state: FloatingGarmentState): FloatingGarmentState =
        if (state.phase == FloatingGarmentPhase.RETURNING) FloatingGarmentState() else state

    fun requestTossToMannequin(state: FloatingGarmentState): FloatingGarmentState =
        if (state.phase == FloatingGarmentPhase.LAUNCHING || state.phase == FloatingGarmentPhase.FLOATING) {
            state.copy(
                phase = FloatingGarmentPhase.TOSSING_TO_MANNEQUIN,
                progress = 0f
            )
        } else state

    fun onTossCompleted(state: FloatingGarmentState): FloatingTossCompletion =
        FloatingTossCompletion(
            landedTarget = if (state.phase == FloatingGarmentPhase.TOSSING_TO_MANNEQUIN) state.target else null,
            nextState = FloatingGarmentState()
        )

    /** 「逛新衣」弹出态点击「挂进衣架」：缩飞入顶栏「我的衣架」胶囊。 */
    fun requestHangToRack(
        state: FloatingGarmentState,
        rackTabRect: FloatingRectPx?
    ): FloatingGarmentState =
        if (state.phase == FloatingGarmentPhase.LAUNCHING || state.phase == FloatingGarmentPhase.FLOATING) {
            state.copy(
                phase = FloatingGarmentPhase.HANGING_TO_RACK,
                hangTargetRect = rackTabRect,
                progress = 0f
            )
        } else state

    fun onHangToRackCompleted(state: FloatingGarmentState): FloatingHangCompletion =
        FloatingHangCompletion(
            hungTarget = if (state.phase == FloatingGarmentPhase.HANGING_TO_RACK) state.target else null,
            nextState = FloatingGarmentState()
        )

    fun markModel3dReady(state: FloatingGarmentState): FloatingGarmentState = when (state.phase) {
        FloatingGarmentPhase.PREPARING -> onPreparedModelReady(state)
        else -> if (state.isActive && !state.using2dFallback) state.copy(model3dReady = true) else state
    }

    fun markFallback2d(state: FloatingGarmentState): FloatingGarmentState = when (state.phase) {
        FloatingGarmentPhase.PREPARING -> onPreparedModelFailed(state)
        else -> if (state.isActive) state.copy(using2dFallback = true, model3dReady = false) else state
    }
}

/**
 * 悬浮单品显存回收账本（单 Filament 引擎下追踪临时加载单品，确保任何时刻最多只驻留 1 份临时模型，
 * 退出或切换时 100% 触发 `destroyModel`，绝不累积上涨）。
 */
class FloatingModelVramLedger {
    private var activePath: String? = null
    private val destroyedPaths = mutableListOf<String>()

    val activeCount: Int get() = if (activePath != null) 1 else 0
    val destroyedCount: Int get() = destroyedPaths.size
    val destroyedHistory: List<String> get() = destroyedPaths.toList()

    fun onModelLoaded(path: String, destroyOld: (String) -> Unit = {}) {
        val prev = activePath
        if (prev != null && prev != path) {
            destroyOld(prev)
            destroyedPaths.add(prev)
        }
        activePath = path
    }

    fun onModelDisposed(path: String, destroyAction: (String) -> Unit = {}) {
        if (activePath == path) {
            destroyAction(path)
            destroyedPaths.add(path)
            activePath = null
        } else if (path.isNotBlank() && activePath == null) {
            destroyedPaths.add(path)
        }
    }
}

/** 悬浮成衣盲人自然口语语音播报。 */
object FloatingGarmentNarrator {

    fun announceDetached(title: String, sourceOrigin: FloatingSourceOrigin = FloatingSourceOrigin.MY_WARDROBE_GRID): String {
        val secondaryAction = when (sourceOrigin) {
            FloatingSourceOrigin.SHOP_GRID -> "挂进衣架"
            FloatingSourceOrigin.MY_WARDROBE_GRID -> "放回衣橱"
            FloatingSourceOrigin.RACK_RAIL -> "挂回衣架"
        }
        return "正在看「$title」，左右滑可以转着看，也可以点底部按钮上台试穿或$secondaryAction，点外面空白就能收回去。"
    }

    fun announceReturned(title: String, sourceOrigin: FloatingSourceOrigin = FloatingSourceOrigin.MY_WARDROBE_GRID): String =
        when (sourceOrigin) {
            FloatingSourceOrigin.MY_WARDROBE_GRID -> "已经把「$title」放回衣橱了。"
            FloatingSourceOrigin.SHOP_GRID -> "已经收起「$title」。"
            FloatingSourceOrigin.RACK_RAIL -> "已经把「$title」挂回衣架了。"
        }

    fun announceHungToRack(title: String): String =
        "已经把「$title」挂进我的衣架，随时可以和旧衣服搭着试。"

    fun announceTossedToMannequin(title: String): String =
        "正在把「$title」穿到人台上，马上切回试穿画面。"
}
