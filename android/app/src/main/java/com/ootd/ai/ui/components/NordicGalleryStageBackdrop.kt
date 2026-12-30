package com.ootd.ai.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.R
import com.ootd.ai.ui.GarmentVisualMeta
import com.ootd.ai.ui.StudioLightPreset
import com.ootd.ai.ui.spatial.WeatherMood
import com.ootd.ai.ui.theme.LocalOotdDarkTheme
import com.ootd.ai.ui.theme.LocalOotdHighContrast
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdMistBlue
import com.ootd.ai.ui.theme.OotdOakDeep
import com.ootd.ai.ui.theme.OotdOakLight
import com.ootd.ai.ui.theme.OotdOakMid
import com.ootd.ai.ui.theme.OotdPaleSkyBlue
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdPleatButterLight
import com.ootd.ai.ui.theme.OotdPleatButterMid
import com.ootd.ai.ui.theme.OotdPleatButterShadow
import com.ootd.ai.ui.theme.OotdStudioColors
import com.ootd.ai.ui.theme.OotdWarmPeach
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

enum class NordicStageVariant {
    /** 首页 / 3D 试衣间 / 发现商城横幅：清晰建筑景深卡拉拉白大理石墙地 + 右侧动态淡黄手风琴折页屏风 */
    GALLERY_STAGE,
    /** 数字衣架展厅：浅景深奶油虚化白色大理石 + 右侧动态淡黄折页画廊背景 */
    RACK_BOKEH
}

/**
 * 衣序 V2「浅瓷暖白 × 北欧白大理石 × 淡黄手风琴折页」可复用画廊舞台背景组件：
 * - 底层为高分辨率物理渲染的纯净卡拉拉白大理石墙面与地面（清晰自然墙地接缝透视，零无关家具杂讯）；
 * - 中层预置右侧极简落地窗与独立渲染的**淡黄手风琴折页屏风**，受左上斜向电影级暖白窗光照射呈现真实立体明暗竖折；
 * - 提前预留完整动效接口供第 3、4 步无缝驱动：
 *   - [roomParallaxOffset]：同房环绕切换驱动墙地与折页 `12°–15°` 视差横移（远景墙 1.0× / 折页屏风 1.35× 纵深分层）；
 *   - [pleatRetractProgress]：`0f` 完整展开 ~ `1f` 向右边缘折叠收拢露出落地窗与室外天光（供第 4 步「出门」模式复用）；
 *   - [cameraPitchNormalized] / [cameraZoom]：与 3D 旋转台相机俯仰与缩放同步微视差，防止 2D 墙地与 3D 底座穿帮；
 *   - [highContrast]：为 `true` 时自动降级为纯黑无纹理 WCAG 2.1 AAA 高对比底色。
 */
@Composable
fun NordicGalleryStageBackdrop(
    modifier: Modifier = Modifier,
    variant: NordicStageVariant = NordicStageVariant.GALLERY_STAGE,
    lightPreset: StudioLightPreset = StudioLightPreset.GALLERY,
    roomParallaxOffset: Float = 0f,
    pleatRetractProgress: Float = 0f,
    weatherMood: WeatherMood = WeatherMood.SUNNY,
    weatherTimelineProgress: Float = 0.25f,
    windowParallaxState: WindowParallaxState? = null,
    animateOutdoorWeather: Boolean = true,
    cameraPitchNormalized: Float = 0f,
    cameraZoom: Float = 1f,
    highContrast: Boolean = LocalOotdHighContrast.current,
    show2dOakTurntable: Boolean = false,
    showContactShadow: Boolean = true,
    showRotationArc: Boolean = false,
    turntableCenterYFraction: Float = 0.840f
) {
    val darkTheme = LocalOotdDarkTheme.current
    val isDarkStage = lightPreset.isDark || darkTheme

    val parallax = roomParallaxOffset.coerceIn(-1.2f, 1.2f)
    val retract = pleatRetractProgress.coerceIn(0f, 1f)
    val timelineP = weatherTimelineProgress.coerceIn(0f, 1f)
    val pitch = cameraPitchNormalized.coerceIn(-1f, 1f)
    val zoom = cameraZoom.coerceIn(0.65f, 1.65f)
    val zoomScale = 1f + (zoom - 1f) * 0.20f

    // 共享单份 600ms 切天气交叉溶变 + 60fps 零重组气象时钟（仅出门开窗、前台可见且非盲人高对比时运转）
    val weatherAtmosphere = rememberOutdoorWeatherAtmosphereState(
        weatherMood = weatherMood,
        retractProgress = retract,
        animateClock = !highContrast && animateOutdoorWeather
    )

    val mistBlue = OotdMistBlue
    val oakLight = OotdOakLight
    val oakMid = OotdOakMid
    val oakDeep = OotdOakDeep
    val pleatLight = OotdPleatButterLight
    val pleatMid = OotdPleatButterMid
    val pleatShadow = OotdPleatButterShadow

    Box(modifier = modifier) {
        when {
            highContrast -> {
                // 盲人 WCAG 2.1 AAA 模式：纯黑无纹理高对比底色，零干扰杂讯
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(Color(0xFF000000))
                )
            }

            isDarkStage -> {
                // 暗夜 / OBSIDIAN 影棚底墙与透视大理石地面
                Canvas(modifier = Modifier.fillMaxSize()) {
                    val w = size.width
                    val h = size.height
                    val wallShiftX = -parallax * w * 0.085f
                    val horizonY = h * (0.658f + pitch * 0.042f)

                    drawRect(
                        Brush.verticalGradient(
                            colors = listOf(OotdStudioColors.ObsidianTop, OotdStudioColors.ObsidianBottom)
                        )
                    )
                    drawRect(
                        brush = Brush.verticalGradient(
                            colors = listOf(Color(0xFF1E222B), Color(0xFF101217)),
                            startY = horizonY,
                            endY = h
                        ),
                        topLeft = Offset(0f, horizonY),
                        size = Size(w, (h - horizonY).coerceAtLeast(0f))
                    )
                    drawLine(
                        color = Color.White.copy(alpha = 0.12f),
                        start = Offset(0f, horizonY),
                        end = Offset(w, horizonY),
                        strokeWidth = 1.dp.toPx()
                    )
                    val vpX = w * 0.50f + wallShiftX
                    listOf(-1.6f, -0.8f, 0.0f, 0.8f, 1.6f).forEach { rx ->
                        drawLine(
                            color = Color.White.copy(alpha = 0.05f),
                            start = Offset(vpX + rx * w * 0.14f, horizonY),
                            end = Offset(vpX + rx * w * 0.68f, h),
                            strokeWidth = 1.dp.toPx()
                        )
                    }
                }

                // 暗调影棚同样支持「出门」三层景深落地窗与 5 档天气（位于暗调折页屏风之后）
                if (retract > 0.01f) {
                    OutdoorWeatherWindowStage(
                        atmosphere = weatherAtmosphere,
                        timelineProgress = timelineP,
                        retractProgress = retract,
                        roomParallaxOffset = parallax,
                        cameraPitchNormalized = pitch,
                        parallaxState = windowParallaxState,
                        isDarkStage = true,
                        modifier = Modifier.fillMaxSize()
                    )
                }

                // 右侧暗调手风琴折页屏风（可向右边缘平滑收拢露出落地窗）
                Canvas(modifier = Modifier.fillMaxSize()) {
                    val w = size.width
                    val h = size.height
                    val pleatShiftX = -parallax * w * 0.115f
                    val horizonY = h * (0.658f + pitch * 0.042f)
                    val expandedLeft = w * 0.55f + pleatShiftX
                    val retractedLeft = w * 0.94f
                    val screenLeft = expandedLeft + (retractedLeft - expandedLeft) * retract
                    val screenWidth = (w * 1.12f - screenLeft).coerceAtLeast(12.dp.toPx())
                    val flutes = 11
                    val fluteW = screenWidth / flutes
                    for (i in 0 until flutes) {
                        val x0 = screenLeft + i * fluteW
                        drawRect(
                            brush = Brush.horizontalGradient(
                                colors = listOf(
                                    Color(0xFF2C313B),
                                    Color(0xFF1A1D25),
                                    Color(0xFF323743)
                                ),
                                startX = x0,
                                endX = x0 + fluteW
                            ),
                            topLeft = Offset(x0, 0f),
                            size = Size(fluteW + 0.6f, horizonY)
                        )
                    }
                }

                if (retract > 0.01f) {
                    OutdoorWeatherIndoorAtmosphere(
                        atmosphere = weatherAtmosphere,
                        timelineProgress = timelineP,
                        retractProgress = retract,
                        roomParallaxOffset = parallax,
                        cameraPitchNormalized = pitch,
                        isDarkStage = true,
                        modifier = Modifier.fillMaxSize()
                    )
                }
            }

            else -> {
                // V2 浅瓷暖白画廊：纯净无家具卡拉拉白大理石墙地（带 1.24× 横向余量与相机视差缩放）
                val drawableRes = when (variant) {
                    NordicStageVariant.GALLERY_STAGE -> R.drawable.bg_nordic_gallery_stage
                    NordicStageVariant.RACK_BOKEH -> R.drawable.bg_nordic_rack_gallery
                }
                Image(
                    painter = painterResource(id = drawableRes),
                    contentDescription = null,
                    contentScale = ContentScale.Crop,
                    modifier = Modifier
                        .fillMaxSize()
                        .graphicsLayer {
                            val totalScale = 1.24f * zoomScale
                            scaleX = totalScale
                            scaleY = totalScale
                            translationX = -parallax * size.width * 0.085f
                            translationY = pitch * size.height * 0.042f
                        }
                )

                // 中层后置：「出门」三层景深建筑落地窗（5 档 60fps 天气演示 + API 33+ AGSL 液态玻璃雨珠 + 陀螺仪视差），
                // 严密裁切在玻璃窗框内且位于淡黄折页屏风之后，拉开屏风时真实展露窗景
                if (retract > 0.01f) {
                    OutdoorWeatherWindowStage(
                        atmosphere = weatherAtmosphere,
                        timelineProgress = timelineP,
                        retractProgress = retract,
                        roomParallaxOffset = parallax,
                        cameraPitchNormalized = pitch,
                        parallaxState = windowParallaxState,
                        isDarkStage = false,
                        modifier = Modifier.fillMaxSize()
                    )
                }

                // 中层前置：右侧纵向起伏的「淡黄手风琴折页屏风」（独立 1.35× 视差 + 可向右边缘平滑折叠）
                Canvas(modifier = Modifier.fillMaxSize()) {
                    val w = size.width
                    val h = size.height
                    val pleatShiftX = -parallax * w * 0.115f
                    val horizonY = h * (0.658f + pitch * 0.042f)
                    val isBokeh = variant == NordicStageVariant.RACK_BOKEH

                    val expandedLeft = w * 0.545f + pleatShiftX
                    val retractedLeft = w * 0.945f
                    val screenLeft = expandedLeft + (retractedLeft - expandedLeft) * retract
                    val screenRight = w * 1.12f
                    val screenWidth = (screenRight - screenLeft).coerceAtLeast(18.dp.toPx())

                    // 屏风左侧投向卡拉拉白大理石墙面 / 落地玻璃的柔和自然阴影
                    val wallShadowW = (if (isBokeh) 24.dp else 15.dp).toPx()
                    drawRect(
                        brush = Brush.horizontalGradient(
                            colors = listOf(
                                Color.Transparent,
                                Color(0xFF9C8D73).copy(alpha = if (isBokeh) 0.11f else 0.16f)
                            ),
                            startX = screenLeft - wallShadowW,
                            endX = screenLeft
                        ),
                        topLeft = Offset(screenLeft - wallShadowW, 0f),
                        size = Size(wallShadowW, horizonY)
                    )

                    // 11 道纵向手风琴立体折页（左上暖白窗光照射 -> 左侧受光亮脊 + 右侧柔和金米凹影）
                    val flutes = 11
                    val fluteW = screenWidth / flutes
                    val bokehSoften = if (isBokeh) 0.72f else 1.0f
                    for (i in 0 until flutes) {
                        val x0 = screenLeft + i * fluteW
                        val depthFade = (1f - (i.toFloat() / flutes) * 0.08f).coerceIn(0.86f, 1f)
                        val litCrest = Color(0xFFF9F1D8).copy(alpha = 0.96f * depthFade)
                        val warmFace = pleatLight.copy(alpha = 0.98f * depthFade)
                        val midTone = pleatMid.copy(alpha = 0.97f * depthFade)
                        val foldShadow = pleatShadow.copy(alpha = (0.86f * bokehSoften) * depthFade)
                        val bounceEdge = Color(0xFFF2E6C2).copy(alpha = 0.94f * depthFade)

                        drawRect(
                            brush = Brush.horizontalGradient(
                                0.00f to foldShadow,
                                0.22f to litCrest,
                                0.48f to warmFace,
                                0.76f to midTone,
                                0.92f to foldShadow,
                                1.00f to bounceEdge,
                                startX = x0,
                                endX = x0 + fluteW
                            ),
                            topLeft = Offset(x0, 0f),
                            size = Size(fluteW + 0.7f, horizonY)
                        )
                    }

                    // 折页屏风底缘与白大理石地面的精细接缝微影
                    val baseShadowH = 10.dp.toPx()
                    drawRect(
                        brush = Brush.verticalGradient(
                            colors = listOf(
                                Color(0xFF7B6B50).copy(alpha = if (isBokeh) 0.10f else 0.18f),
                                Color.Transparent
                            ),
                            startY = horizonY,
                            endY = horizonY + baseShadowH
                        ),
                        topLeft = Offset(screenLeft, horizonY),
                        size = Size((w - screenLeft).coerceAtLeast(0f), baseShadowH)
                    )

                    // 墙地交界处的柔和瓷白反射过渡，消除生硬切割感
                    drawLine(
                        color = Color(0xFFDCD7CE).copy(alpha = if (isBokeh) 0.35f else 0.62f),
                        start = Offset(0f, horizonY),
                        end = Offset(w, horizonY),
                        strokeWidth = 1.dp.toPx()
                    )

                    // 雾面冷灰预设叠加克制冷调画廊薄纱
                    if (lightPreset == StudioLightPreset.MIST) {
                        drawRect(Color(0xFFEAF0F6).copy(alpha = 0.42f))
                    }
                }

                // 室内五档建筑光影联动（位于折页屏风之前，让整间画廊与收折屏风同步沐浴在丁达尔光柱/树影/雨雾/雪反光/夜灯中）
                if (retract > 0.01f) {
                    OutdoorWeatherIndoorAtmosphere(
                        atmosphere = weatherAtmosphere,
                        timelineProgress = timelineP,
                        retractProgress = retract,
                        roomParallaxOffset = parallax,
                        cameraPitchNormalized = pitch,
                        isDarkStage = false,
                        modifier = Modifier.fillMaxSize()
                    )
                }
            }
        }

        // 顶层电影级打光与落地阴影：左上斜向暖白窗光衰减 + 接地接触影 + 可选 2D 浅橡木圆台与雾蓝 360° 弧线
        if (!highContrast) {
            Canvas(modifier = Modifier.fillMaxSize()) {
                val w = size.width
                val h = size.height

                // 左上斜向电影级暖白窗光衰减（夜晚出门态自动淡出以免冲淡 3600K 暖廊夜光）
                val indoorWarmBeamScale = (1f - weatherAtmosphere.weightOf(WeatherMood.NIGHT) * retract).coerceIn(0f, 1f)
                if (!isDarkStage && indoorWarmBeamScale > 0.02f) {
                    drawRect(
                        brush = Brush.radialGradient(
                            colors = listOf(
                                Color(0xFFFFFEF9).copy(alpha = (0.32f + retract * 0.06f) * indoorWarmBeamScale),
                                Color(0xFFFFFBF0).copy(alpha = 0.10f * indoorWarmBeamScale),
                                Color.Transparent
                            ),
                            center = Offset(w * (0.12f - parallax * 0.04f), h * 0.08f),
                            radius = maxOf(w, h) * 0.78f
                        )
                    )
                    // 极克制的斜向窗棂柔光束，增强建筑空间通透感
                    val sunBeam = Path().apply {
                        moveTo(0f, h * 0.06f)
                        lineTo(w * 0.44f, 0f)
                        lineTo(w * 0.86f, h * 0.54f)
                        lineTo(w * 0.22f, h * 0.74f)
                        close()
                    }
                    drawPath(
                        path = sunBeam,
                        brush = Brush.linearGradient(
                            colors = listOf(
                                Color(0xFFFFFDF7).copy(alpha = 0.14f * indoorWarmBeamScale),
                                Color(0xFFFFFDF7).copy(alpha = 0.04f * indoorWarmBeamScale),
                                Color.Transparent
                            ),
                            start = Offset(0f, h * 0.08f),
                            end = Offset(w * 0.75f, h * 0.62f)
                        )
                    )
                }

                val discCx = w * 0.50f
                val discCy = h * (turntableCenterYFraction + pitch * 0.020f)
                val discRx = (w * 0.238f * zoomScale).coerceIn(58.dp.toPx(), 156.dp.toPx())
                val discRy = discRx * 0.225f
                val discThickness = (discRx * 0.21f).coerceIn(12.dp.toPx(), 28.dp.toPx())

                // 真实接地接触影（Contact Shadow：柔和右偏，与左上主光方向严格一致）
                if (showContactShadow) {
                    drawOval(
                        brush = Brush.radialGradient(
                            colors = listOf(
                                Color(0xFF423526).copy(alpha = if (isDarkStage) 0.45f else 0.22f),
                                Color(0xFF5A4835).copy(alpha = if (isDarkStage) 0.20f else 0.09f),
                                Color.Transparent
                            ),
                            center = Offset(discCx + discRx * 0.12f, discCy + discThickness * 0.74f),
                            radius = discRx * 1.24f
                        ),
                        topLeft = Offset(discCx - discRx * 1.08f, discCy + discThickness * 0.22f),
                        size = Size(discRx * 2.38f, discRy * 2.55f)
                    )
                }

                // 2D 浅橡木圆柱旋转展台（首页与发现商城精选横幅使用；3D 试衣间由 Filament 渲染真 3D 橡木圆台）
                if (show2dOakTurntable) {
                    val leftX = discCx - discRx
                    val rightX = discCx + discRx
                    val topY = discCy - discRy
                    val botCy = discCy + discThickness

                    // 圆柱侧面浅橡木刷纹筒身
                    val sidePath = Path().apply {
                        moveTo(leftX, discCy)
                        lineTo(leftX, botCy)
                        cubicTo(
                            leftX, botCy + discRy * 1.32f,
                            rightX, botCy + discRy * 1.32f,
                            rightX, botCy
                        )
                        lineTo(rightX, discCy)
                        close()
                    }
                    drawPath(
                        path = sidePath,
                        brush = Brush.horizontalGradient(
                            0.00f to oakLight,
                            0.28f to Color(0xFFF3DEC1),
                            0.62f to oakMid,
                            0.88f to oakDeep,
                            1.00f to Color(0xFFC19668),
                            startX = leftX,
                            endX = rightX
                        )
                    )
                    // 侧面细微横向原木年轮纹理
                    for (lineIdx in 1..3) {
                        val frac = lineIdx / 4.2f
                        val yL = discCy + discThickness * frac
                        val grainPath = Path().apply {
                            moveTo(leftX + 2f, yL)
                            cubicTo(
                                leftX + discRx * 0.4f, yL + discRy * 0.95f,
                                rightX - discRx * 0.4f, yL + discRy * 0.95f,
                                rightX - 2f, yL
                            )
                        }
                        drawPath(
                            path = grainPath,
                            color = Color(0xFF9C7247).copy(alpha = 0.16f),
                            style = Stroke(width = 1.dp.toPx())
                        )
                    }

                    // 圆柱顶面温润浅橡木盘面
                    drawOval(
                        brush = Brush.linearGradient(
                            colors = listOf(Color(0xFFF5E3C9), oakLight, oakMid),
                            start = Offset(leftX, topY),
                            end = Offset(rightX, discCy + discRy)
                        ),
                        topLeft = Offset(leftX, topY),
                        size = Size(discRx * 2f, discRy * 2f)
                    )
                    // 顶面精致受光边线
                    drawOval(
                        color = Color.White.copy(alpha = 0.48f),
                        topLeft = Offset(leftX, topY),
                        size = Size(discRx * 2f, discRy * 2f),
                        style = Stroke(width = 1.dp.toPx())
                    )
                    // 模特鞋底在橡木台面上的细腻足底接触影
                    drawOval(
                        brush = Brush.radialGradient(
                            colors = listOf(
                                Color(0xFF5C442B).copy(alpha = 0.24f),
                                Color.Transparent
                            ),
                            center = Offset(discCx, discCy),
                            radius = discRx * 0.46f
                        ),
                        topLeft = Offset(discCx - discRx * 0.46f, discCy - discRy * 0.42f),
                        size = Size(discRx * 0.92f, discRy * 0.84f)
                    )
                }

                // 圆台前右缘精致雾蓝 360° 弧形旋转箭头提示（对齐概念图 01 / 02）
                if (showRotationArc) {
                    val arcRx = discRx * 1.18f
                    val arcRy = discRy * 1.38f
                    val arcCy = discCy + discThickness * 0.34f
                    val arcPath = Path()
                    val startDeg = -26.0
                    val endDeg = 52.0
                    val steps = 28
                    for (i in 0..steps) {
                        val deg = startDeg + (endDeg - startDeg) * (i.toDouble() / steps)
                        val rad = deg * PI / 180.0
                        val px = discCx + (arcRx * cos(rad)).toFloat()
                        val py = arcCy + (arcRy * sin(rad)).toFloat()
                        if (i == 0) arcPath.moveTo(px, py) else arcPath.lineTo(px, py)
                    }
                    val arcColor = if (isDarkStage) mistBlue.copy(alpha = 0.92f) else mistBlue
                    drawPath(
                        path = arcPath,
                        brush = Brush.linearGradient(
                            colors = listOf(arcColor, arcColor.copy(alpha = 0.35f)),
                            start = Offset(discCx + arcRx, arcCy - arcRy * 0.5f),
                            end = Offset(discCx + arcRx * 0.4f, arcCy + arcRy)
                        ),
                        style = Stroke(width = 2.dp.toPx(), cap = StrokeCap.Round)
                    )
                    // 箭头末端（指向右上方旋转方向）
                    val tipRad = startDeg * PI / 180.0
                    val tipX = discCx + (arcRx * cos(tipRad)).toFloat()
                    val tipY = arcCy + (arcRy * sin(tipRad)).toFloat()
                    val headSize = 6.5.dp.toPx()
                    val arrowHead = Path().apply {
                        moveTo(tipX - headSize * 0.95f, tipY + headSize * 0.15f)
                        lineTo(tipX, tipY)
                        lineTo(tipX - headSize * 0.35f, tipY + headSize * 0.95f)
                    }
                    drawPath(
                        path = arrowHead,
                        color = arcColor,
                        style = Stroke(width = 2.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round)
                    )
                }
            }
        }
    }
}

/**
 * 衣序 V2 统一画廊页头：
 * 英文衬线主标识（OOTD / DISCOVER / WARDROBE）+ 克制中文/副标题 + 暖桃微圆点（≤5%）+ 右侧操作槽位。
 */
@Composable
fun NordicEditorialHeader(
    englishTitle: String,
    subtitle: String,
    modifier: Modifier = Modifier,
    showPeachDot: Boolean = true,
    trailing: @Composable () -> Unit = {}
) {
    Row(
        modifier = modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = englishTitle,
                style = MaterialTheme.typography.displaySmall,
                fontFamily = FontFamily.Serif,
                color = OotdInk,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Text(
                    text = subtitle,
                    style = MaterialTheme.typography.bodyMedium,
                    letterSpacing = if (subtitle.all { it.isLetterOrDigit() || it.isWhitespace() }) 1.6.sp else 0.4.sp,
                    color = OotdInkMuted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
                if (showPeachDot) {
                    Box(
                        modifier = Modifier
                            .size(6.dp)
                            .clip(CircleShape)
                            .background(OotdWarmPeach)
                    )
                }
            }
        }
        Spacer(Modifier.width(10.dp))
        trailing()
    }
}

/**
 * 温润浅橡木水平衣杆（供灵感首页 ON-THE-RACK 预览、商城/衣橱挂衣卡片与数字衣架展厅复用）。
 */
@Composable
fun NordicLightOakRail(
    modifier: Modifier = Modifier,
    barHeight: Dp = 10.dp,
    showShadow: Boolean = true
) {
    val highContrast = LocalOotdHighContrast.current
    val oakLight = OotdOakLight
    val oakMid = OotdOakMid
    val oakDeep = OotdOakDeep

    Canvas(modifier = modifier.height(barHeight + if (showShadow) 6.dp else 0.dp)) {
        val w = size.width
        val bh = barHeight.toPx()
        if (showShadow && !highContrast) {
            drawRoundRect(
                brush = Brush.verticalGradient(
                    colors = listOf(Color(0xFF423424).copy(alpha = 0.16f), Color.Transparent),
                    startY = bh * 0.7f,
                    endY = size.height
                ),
                topLeft = Offset(4f, bh * 0.7f),
                size = Size((w - 8f).coerceAtLeast(1f), size.height - bh * 0.7f),
                cornerRadius = CornerRadius(bh * 0.5f, bh * 0.5f)
            )
        }
        drawRoundRect(
            brush = Brush.verticalGradient(
                0.00f to oakLight,
                0.28f to (if (highContrast) oakLight else Color(0xFFF6E4CA)),
                0.68f to oakMid,
                1.00f to oakDeep,
                startY = 0f,
                endY = bh
            ),
            topLeft = Offset.Zero,
            size = Size(w, bh),
            cornerRadius = CornerRadius(bh * 0.5f, bh * 0.5f)
        )
        // 顶部柔和自然光细高光
        if (!highContrast) {
            drawLine(
                color = Color.White.copy(alpha = 0.45f),
                start = Offset(bh * 0.6f, bh * 0.24f),
                end = Offset(w - bh * 0.6f, bh * 0.24f),
                strokeWidth = 1.dp.toPx(),
                cap = StrokeCap.Round
            )
        }
    }
}

/**
 * 浅橡木衣架挂钩与横杆装饰托盘（供发现商城与我的衣橱 2 列纯白商品卡复用，复刻概念图 03/04）。
 */
@Composable
fun NordicOakHangerWell(
    assetId: String,
    meta: GarmentVisualMeta,
    modifier: Modifier = Modifier,
    customThumbPath: String? = null,
    catalogVersion: String = "",
    garmentLabel: String = "",
    show3dBadge: Boolean = true,
    showTopRail: Boolean = true
) {
    val highContrast = LocalOotdHighContrast.current
    val darkTheme = LocalOotdDarkTheme.current
    val wellBg = garmentWellColorFor(meta = meta, isDarkStage = darkTheme && !highContrast)
    val oakMid = OotdOakMid
    val oakDeep = OotdOakDeep

    Box(
        modifier = modifier
            .clip(RoundedCornerShape(14.dp))
            .background(wellBg)
    ) {
        // 内壁柔和左上自然光影（复刻概念图 03/04 挂衣龛内微阴影）
        if (!highContrast && !darkTheme) {
            Canvas(modifier = Modifier.fillMaxSize()) {
                drawRect(
                    brush = Brush.linearGradient(
                        colors = listOf(Color(0xFFECEAE3), Color(0xFFF7F6F3), Color(0xFFF2F0EA)),
                        start = Offset.Zero,
                        end = Offset(size.width, size.height)
                    )
                )
            }
        }

        // 顶部原木挂衣横杆 + 精致挂钩
        if (showTopRail) {
            NordicLightOakRail(
                barHeight = 5.dp,
                showShadow = true,
                modifier = Modifier
                    .fillMaxWidth()
                    .align(Alignment.TopCenter)
                    .padding(top = 10.dp)
            )
            Canvas(
                modifier = Modifier
                    .align(Alignment.TopCenter)
                    .padding(top = 12.dp)
                    .size(width = 48.dp, height = 22.dp)
            ) {
                val cx = size.width * 0.5f
                val sw = 1.6.dp.toPx()
                // 金属细挂钩
                drawLine(
                    color = if (highContrast) Color(0xFFFFD60A) else Color(0xFF9E988E),
                    start = Offset(cx, 0f),
                    end = Offset(cx, size.height * 0.48f),
                    strokeWidth = sw,
                    cap = StrokeCap.Round
                )
                // 浅橡木三角形衣架肩部
                val shoulder = Path().apply {
                    moveTo(cx, size.height * 0.42f)
                    lineTo(size.width * 0.08f, size.height * 0.94f)
                    lineTo(size.width * 0.92f, size.height * 0.94f)
                    close()
                }
                drawPath(
                    path = shoulder,
                    brush = Brush.horizontalGradient(listOf(oakMid, oakDeep))
                )
            }
        }

        // 真实成衣缩略图
        GarmentThumbnailWell(
            assetId = assetId,
            meta = meta,
            customThumbPath = customThumbPath,
            catalogVersion = catalogVersion,
            garmentLabel = garmentLabel,
            wellColor = Color.Transparent,
            imagePadding = 10.dp,
            modifier = Modifier
                .fillMaxSize()
                .padding(top = if (showTopRail) 20.dp else 4.dp)
        )

        // 右上角极简 3D 轻雾化角标（概念图 03/04）
        if (show3dBadge) {
            Surface(
                shape = RoundedCornerShape(50),
                color = if (highContrast) Color(0xFFFFD60A) else OotdPaper.copy(alpha = 0.86f),
                border = BorderStroke(0.8.dp, if (highContrast) Color.Black else OotdHairline),
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .padding(8.dp)
            ) {
                Text(
                    text = "3D",
                    fontSize = 10.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = if (highContrast) Color.Black else OotdInkMuted,
                    modifier = Modifier.padding(horizontal = 7.dp, vertical = 2.dp)
                )
            }
        }
    }
}

/**
 * 淡黄折页竖向肌理点缀条（供「我的衣橱」顶部 AI 搭配师卡右侧使用，复刻概念图 04）。
 */
@Composable
fun NordicPleatAccentStrip(modifier: Modifier = Modifier) {
    val highContrast = LocalOotdHighContrast.current
    if (highContrast) return
    val light = OotdPleatButterLight
    val mid = OotdPleatButterMid
    val shadow = OotdPleatButterShadow

    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val flutes = 6
        val fw = w / flutes
        for (i in 0 until flutes) {
            val x0 = i * fw
            val fade = ((i + 0.5f) / flutes).coerceIn(0.15f, 1f)
            drawRect(
                brush = Brush.horizontalGradient(
                    colors = listOf(
                        light.copy(alpha = 0.92f * fade),
                        mid.copy(alpha = 0.95f * fade),
                        shadow.copy(alpha = 0.72f * fade),
                        light.copy(alpha = 0.88f * fade)
                    ),
                    startX = x0,
                    endX = x0 + fw
                ),
                topLeft = Offset(x0, 0f),
                size = Size(fw + 0.5f, h)
            )
        }
        // 左侧柔和渐隐融入纯白卡面
        drawRect(
            brush = Brush.horizontalGradient(
                0f to Color.White,
                0.35f to Color.White.copy(alpha = 0.45f),
                1f to Color.Transparent,
                startX = 0f,
                endX = w * 0.45f
            ),
            size = Size(w * 0.45f, h)
        )
    }
}
