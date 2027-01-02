package com.ootd.ai.ui.spatial

import kotlin.math.PI
import kotlin.math.sin

/**
 * 空间画廊单主体（3D 人台或浅橡木挂衣杆）在某一环绕进度下的 GPU 变换姿态。
 * - [offsetXFraction] / [offsetYFraction]：相对舞台宽/高的平移比例；
 * - [scale]：透视远近缩放（前景 `1.0f`，人台后景 `0.48f`，衣架待命态 `0.56f`）；
 * - [blurDp]：浅景深虚化半径（前景 `0f`，人台后景 `13.0dp` 真实深度散景）；
 * - [alpha]：远近大气衰减透明度（人台后景 `0.68f`）；
 * - [zIndex]：前后景层叠顺序（后景 `1f`，前景 `3f`，为中层 `2f` 空气透视薄雾留出严格分层）。
 */
data class SpatialObjectPose(
    val offsetXFraction: Float,
    val offsetYFraction: Float,
    val scale: Float,
    val blurDp: Float,
    val alpha: Float,
    val zIndex: Float
)

data class OrbitalSwapFrame(
    val mannequin: SpatialObjectPose,
    val rack: SpatialObjectPose,
    val roomParallaxOffset: Float,
    val mannequinOrbitYawDeg: Float = 0f,
    val cameraDistanceScale: Float = 1.0f,
    val backgroundMistAlpha: Float = 0f
)

/**
 * 同房双焦点互补弧线环绕数学引擎（纯 Kotlin，零 Android 依赖）：
 * - 输入 `orbitProgress ∈ [0f, 1f]`（`0f` = 人台居中前景、`1f` = 衣架居中前景）；
 * - 人台沿左后弧线优雅退深至左上视觉空白区（`scale = 0.48f`、`blur = 13.0dp`、`alpha = 0.68f`），
 *   并叠加真实 3D 机位弧线偏航（`0° → -20°`）与机位拉远（`1.0x → 1.18x`）以及 `16%` 空气透视薄雾；
 * - 衣架同步沿右前互补弧线旋至前景中央（`zIndex = 3f` 严格高于人台后景 `zIndex = 1f`），绝不重叠穿模；
 * - 同步输出 `roomParallaxOffset` 驱动 `NordicGalleryStageBackdrop` 产生 `12°–15°` 房内横移视差。
 */
object OrbitalSwapMath {

    /** 兼容引用别名：指向人台后景退深终态缩放 `0.48f`。 */
    const val BACKGROUND_SCALE = 0.48f
    const val MANNEQUIN_BG_SCALE = 0.48f
    const val MANNEQUIN_BG_OFFSET_X = -0.30f
    const val MANNEQUIN_BG_OFFSET_Y = -0.14f
    const val MANNEQUIN_BG_BLUR_DP = 13.0f
    const val MANNEQUIN_BG_ALPHA = 0.68f
    const val MANNEQUIN_BG_MIST_ALPHA = 0.16f
    const val MANNEQUIN_BG_ORBIT_YAW_DEG = -20.0f
    const val MANNEQUIN_BG_CAMERA_DIST_SCALE = 1.18f

    const val RACK_BG_SCALE = 0.56f
    const val RACK_BG_OFFSET_X = -0.34f
    const val RACK_BG_OFFSET_Y = -0.12f
    const val RACK_BG_BLUR_DP = 6.5f
    const val RACK_BG_ALPHA = 0.72f

    const val LAYER_BACKGROUND_Z = 1f
    const val LAYER_MIST_VEIL_Z = 2f
    const val LAYER_FOREGROUND_Z = 3f

    /** 对应 `NordicGalleryStageBackdrop` 约 13.5° 建筑墙缝与折页纵深视差。 */
    const val MAX_ROOM_PARALLAX_OFFSET = 0.92f

    private fun lerp(a: Float, b: Float, t: Float): Float = a + (b - a) * t

    fun computeFrame(orbitProgress: Float): OrbitalSwapFrame {
        val t = orbitProgress.coerceIn(0f, 1f)
        val arcSin = sin(t * PI).toFloat()

        // 唯一 3D 人台：前景 (0, 0, 1.0, z=3) -> 沿左后弧线退深至 (-0.30, -0.14, 0.48, blur=13dp, alpha=0.68, z=1)
        val mannequinPose = SpatialObjectPose(
            offsetXFraction = lerp(0f, MANNEQUIN_BG_OFFSET_X, t) - 0.09f * arcSin,
            offsetYFraction = lerp(0f, MANNEQUIN_BG_OFFSET_Y, t) - 0.03f * arcSin,
            scale = lerp(1.0f, MANNEQUIN_BG_SCALE, t),
            blurDp = lerp(0f, MANNEQUIN_BG_BLUR_DP, t),
            alpha = lerp(1.0f, MANNEQUIN_BG_ALPHA, t),
            zIndex = if (t < 0.5f) LAYER_FOREGROUND_Z else LAYER_BACKGROUND_Z
        )

        // 浅橡木挂衣杆：左翼景深 (-0.34, -0.12, 0.56, z=1) -> 沿右前互补弧线旋至前景中央 (0, 0, 1.0, z=3)
        val rackPose = SpatialObjectPose(
            offsetXFraction = lerp(RACK_BG_OFFSET_X, 0f, t) + 0.16f * arcSin,
            offsetYFraction = lerp(RACK_BG_OFFSET_Y, 0f, t) + 0.04f * arcSin,
            scale = lerp(RACK_BG_SCALE, 1.0f, t),
            blurDp = lerp(RACK_BG_BLUR_DP, 0f, t),
            alpha = lerp(RACK_BG_ALPHA, 1.0f, t),
            zIndex = if (t < 0.5f) LAYER_BACKGROUND_Z else LAYER_FOREGROUND_Z
        )

        val roomParallax = lerp(0f, MAX_ROOM_PARALLAX_OFFSET, t)
        val orbitYawDeg = lerp(0f, MANNEQUIN_BG_ORBIT_YAW_DEG, t)
        val distScale = lerp(1.0f, MANNEQUIN_BG_CAMERA_DIST_SCALE, t)
        val mistAlpha = lerp(0f, MANNEQUIN_BG_MIST_ALPHA, t)

        return OrbitalSwapFrame(
            mannequin = mannequinPose,
            rack = rackPose,
            roomParallaxOffset = roomParallax,
            mannequinOrbitYawDeg = orbitYawDeg,
            cameraDistanceScale = distScale,
            backgroundMistAlpha = mistAlpha
        )
    }
}
