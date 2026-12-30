package com.ootd.ai.ui.components

import android.graphics.RenderEffect
import android.graphics.RuntimeShader
import android.os.Build
import androidx.annotation.RequiresApi
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Stable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.asComposeRenderEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.layer.GraphicsLayer
import androidx.compose.ui.graphics.layer.drawLayer
import androidx.compose.ui.graphics.rememberGraphicsLayer
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.positionInRoot
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import com.ootd.ai.ui.theme.LocalOotdDarkTheme
import com.ootd.ai.ui.theme.LocalOotdHighContrast
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdTouchTarget
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.sin

/**
 * 标准胶囊圆角轮廓（Apple p1 / p2 规范：上下平直平行 + 两端正半圆弧，r = height / 2），
 * 告别过大弧度造成的两端过度收窄。
 */
val LiquidCapsuleShape: Shape = RoundedCornerShape(percent = 50)

/** 兼容旧引用别名：指向标准胶囊圆角（平直上下边 + 正半圆端点） */
val LiquidEllipseShape: Shape = LiquidCapsuleShape

/** 宽幅悬浮导航坞与侧边轨专用标准胶囊形态 */
val LiquidOvalDockShape: Shape = LiquidCapsuleShape

/**
 * 衣序光学级「60% 雾面石英胶囊液态玻璃（Optical Liquid Glass）」引擎（对标 Apple p1 / p2 参考）：
 * 1. 严格分层：仅用于悬浮在内容之上的导航坞、胶囊浮钮、圆钮与滑块，绝不污染静态正文卡片；
 * 2. 按钮遮挡区域（内部）：采用柔和双尺度 Mie 雾化散射 + 60% 白石英有效不透明度，对深色成衣与墙缝具备稳定隔离度，**零色散、零彩边干扰**；
 * 3. 打光边沿局部色散：仅在左上主受光弧与右下微弱副反光弧的极窄玻璃倒角边沿处，叠加通透的局部棱镜色散与 1px 珍珠白锐利高光边；
 * 4. 盲人高对比模式（LocalOotdHighContrast）自动降级为 100% 不透明 WCAG AAA 实体控件。
 */
@Stable
class LiquidGlassBackdropState(val backdropLayer: GraphicsLayer) {
    var hostRootOffset by mutableStateOf(Offset.Zero)
}

val LocalLiquidGlassBackdrop = staticCompositionLocalOf<LiquidGlassBackdropState?> { null }

@Composable
fun LiquidGlassBackdropHost(
    modifier: Modifier = Modifier,
    overlay: @Composable BoxScope.() -> Unit,
    content: @Composable BoxScope.() -> Unit
) {
    val highContrast = LocalOotdHighContrast.current
    val graphicsLayer = rememberGraphicsLayer()
    val backdropState = remember(graphicsLayer) { LiquidGlassBackdropState(graphicsLayer) }
    val captureEnabled = !highContrast && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU

    Box(
        modifier = modifier.onGloballyPositioned { coords ->
            backdropState.hostRootOffset = coords.positionInRoot()
        }
    ) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .drawWithContent {
                    if (captureEnabled) {
                        graphicsLayer.record {
                            this@drawWithContent.drawContent()
                        }
                        drawLayer(graphicsLayer)
                    } else {
                        drawContent()
                    }
                },
            content = content
        )

        CompositionLocalProvider(
            LocalLiquidGlassBackdrop provides if (captureEnabled) backdropState else null
        ) {
            overlay()
        }
    }
}

/**
 * AGSL 实时胶囊光学玻璃片元着色器（Android 13+ / API 33–37 原生 GPU 加速，对标参考图 p1/p2）：
 * - 精准胶囊/圆角矩形 SDF（上下直线平直 + 两端半圆弧）；
 * - 按钮遮挡内部：采用平滑 13-tap 适度高斯圆盘模糊（radius ≈ 9.5px），严格 0 色散，呈现丝润通透的 50% 玻璃质感；
 * - 仅在受光打光附近的极窄外沿（edgeBand * lightZone）施加细腻透明棱镜色散与玻璃折光，未打光侧与内部完全零色散。
 */
private const val LIQUID_GLASS_AGSL = """
    uniform shader content;
    uniform float2 size;
    uniform float cornerRadius;
    uniform float isDark;
    uniform float pressBoost;
    uniform float flowPhase;

    float sdRoundBox(float2 p, float2 b, float r) {
        float2 q = abs(p) - b + float2(r);
        return min(max(q.x, q.y), 0.0) + length(max(q, 0.0)) - r;
    }

    float3 sampleMistDiffusion(float2 uv, float2 maxPos, float sharpRad, float mistRad) {
        // 双尺度雾化散射（60% 雾面石英 Mie 光学模型）：44% 保留背景柔和结构轮廓 + 56% 轻薄白石英云雾光晕，
        // 对深色成衣与大理石墙缝具备清晰稳定的隔离度，且按钮内部严格 0 色散
        float2 c = clamp(uv, float2(0.5), maxPos);
        float3 sharp = content.eval(c).rgb * 0.46;
        sharp += content.eval(clamp(c + float2( sharpRad, 0.0), float2(0.5), maxPos)).rgb * 0.135;
        sharp += content.eval(clamp(c + float2(-sharpRad, 0.0), float2(0.5), maxPos)).rgb * 0.135;
        sharp += content.eval(clamp(c + float2(0.0,  sharpRad), float2(0.5), maxPos)).rgb * 0.135;
        sharp += content.eval(clamp(c + float2(0.0, -sharpRad), float2(0.5), maxPos)).rgb * 0.135;

        float d = mistRad * 0.7071;
        float3 mist = content.eval(clamp(c + float2( mistRad, 0.0), float2(0.5), maxPos)).rgb * 0.125;
        mist += content.eval(clamp(c + float2(-mistRad, 0.0), float2(0.5), maxPos)).rgb * 0.125;
        mist += content.eval(clamp(c + float2(0.0,  mistRad), float2(0.5), maxPos)).rgb * 0.125;
        mist += content.eval(clamp(c + float2(0.0, -mistRad), float2(0.5), maxPos)).rgb * 0.125;
        mist += content.eval(clamp(c + float2( d,  d), float2(0.5), maxPos)).rgb * 0.125;
        mist += content.eval(clamp(c + float2(-d,  d), float2(0.5), maxPos)).rgb * 0.125;
        mist += content.eval(clamp(c + float2( d, -d), float2(0.5), maxPos)).rgb * 0.125;
        mist += content.eval(clamp(c + float2(-d, -d), float2(0.5), maxPos)).rgb * 0.125;

        return mix(sharp, mist, 0.56);
    }

    float fineMistGrain(float2 coord) {
        return fract(sin(dot(coord, float2(12.9898, 78.233))) * 43758.5453) - 0.5;
    }

    half4 main(float2 fragCoord) {
        float2 safeSize = max(size, float2(4.0));
        float2 halfSize = safeSize * 0.5;
        float r = clamp(cornerRadius, 2.0, min(halfSize.x, halfSize.y));
        float2 p = fragCoord - halfSize;

        float dist = sdRoundBox(p, halfSize, r);
        float distIn = max(0.0, -dist);

        // 胶囊边界精确法向量
        float eps = 1.0;
        float gx = sdRoundBox(p + float2(eps, 0.0), halfSize, r) - sdRoundBox(p - float2(eps, 0.0), halfSize, r);
        float gy = sdRoundBox(p + float2(0.0, eps), halfSize, r) - sdRoundBox(p - float2(0.0, eps), halfSize, r);
        float2 normal = normalize(float2(gx, gy) + float2(0.00001));

        // 仅在极窄倒角边沿生效的边缘因子（内部严格为 0）
        float bevel = clamp(min(safeSize.x, safeSize.y) * 0.20, 7.0, 12.0);
        float edgeDome = 1.0 - clamp(distIn / bevel, 0.0, 1.0);
        float edgeBand = edgeDome * edgeDome;

        // 定向主光源（左上）与极轻副反光（右下）——决定“打光附近”区域
        float lightAngle = -2.36 + sin(flowPhase) * 0.10;
        float2 lightDir = float2(cos(lightAngle), sin(lightAngle));
        float topLeft = clamp(dot(normal, lightDir), 0.0, 1.0);
        float botRight = clamp(dot(normal, -lightDir), 0.0, 1.0);

        // 严格收束到“打光附近边沿”的受光权重（其余未打光区与按钮内部恒为 0）
        float primaryHot = pow(topLeft, 3.2);
        float secondaryHot = pow(botRight, 4.0) * 0.58;
        float litEdgeFactor = edgeBand * clamp(primaryHot + secondaryHot, 0.0, 1.0);

        float2 maxPos = safeSize - float2(0.5);

        // 1. 遮挡内部区域：60% 雾面石英柔焦散射（隔离深色成衣与墙缝杂讯），严格 0 色散
        float2 edgeRefract = -normal * (edgeBand * (5.2 + pressBoost * 2.0));
        float2 baseUv = clamp(fragCoord + edgeRefract, float2(0.5), maxPos);
        float3 col = sampleMistDiffusion(baseUv, maxPos, 2.2, 8.2);

        // 2. 仅在打光附近的极窄按钮边沿做透明色散（Transparent Prismatic Edge Dispersion）
        if (litEdgeFactor > 0.015) {
            float2 dispVec = normal * ((2.6 + pressBoost * 1.1) * litEdgeFactor);
            float2 uvR = clamp(baseUv - dispVec, float2(0.5), maxPos);
            float2 uvB = clamp(baseUv + dispVec, float2(0.5), maxPos);
            float rSplit = content.eval(uvR).r;
            float bSplit = content.eval(uvB).b;
            float splitMix = clamp(litEdgeFactor * 0.68, 0.0, 0.68);
            col.r = mix(col.r, rSplit, splitMix);
            col.b = mix(col.b, bSplit, splitMix);
        }

        // 极细腻雾化微颗粒与自然通透提纯
        float luma = dot(col, float3(0.2126, 0.7152, 0.0722));
        col = clamp(mix(float3(luma), col, 1.18) + float3(fineMistGrain(fragCoord) * 0.010), 0.0, 1.0);

        // 60% 雾面微光白石英玻璃体（亮色呈温润白石英雾感，暗夜呈通透深曜石雾感）
        float3 tintColor = mix(float3(0.992, 0.990, 0.985), float3(0.08, 0.10, 0.14), isDark);
        float coreTint = mix(0.52, 0.50, isDark) * (1.0 - edgeBand * 0.16) + pressBoost * 0.04;
        col = mix(col, tintColor, clamp(coreTint, 0.0, 0.62));

        // 3. 精细 1px 定向高光边 + 仅打光处的极清透棱镜边缘光泽
        float outerRim = 1.0 - smoothstep(0.0, 1.8, distIn);
        float baseRim = outerRim * mix(0.18, 0.13, isDark);
        float specRim = outerRim * (pow(topLeft, 2.2) * mix(0.88, 0.74, isDark) + pow(botRight, 2.8) * mix(0.42, 0.34, isDark));
        float3 litEdgePrism =
            float3(1.00, 0.74, 0.56) * (outerRim * primaryHot * (0.24 + pressBoost * 0.08)) +
            float3(0.48, 0.86, 1.00) * (outerRim * secondaryHot * (0.26 + pressBoost * 0.08));

        col += float3(1.0) * (baseRim + specRim) + litEdgePrism;

        return half4(clamp(col, 0.0, 1.0), 1.0);
    }
"""

@RequiresApi(Build.VERSION_CODES.TIRAMISU)
private fun createLiquidGlassRenderEffect(
    shader: RuntimeShader,
    widthPx: Float,
    heightPx: Float,
    cornerRadiusPx: Float,
    darkSurface: Boolean,
    pressBoost: Float,
    flowPhase: Float
): androidx.compose.ui.graphics.RenderEffect {
    shader.setFloatUniform("size", widthPx.coerceAtLeast(4f), heightPx.coerceAtLeast(4f))
    shader.setFloatUniform("cornerRadius", cornerRadiusPx.coerceAtLeast(2f))
    shader.setFloatUniform("isDark", if (darkSurface) 1f else 0f)
    shader.setFloatUniform("pressBoost", pressBoost.coerceIn(0f, 1f))
    shader.setFloatUniform("flowPhase", flowPhase)
    return RenderEffect.createRuntimeShaderEffect(shader, "content").asComposeRenderEffect()
}

enum class LiquidGlassTone {
    /** 50% 透明平滑液态玻璃（随主题自动适应明暗） */
    CLEAR,
    /** 兼容旧调用别名，等价于 CLEAR */
    FROSTED,
    /** 深色墨蓝 50% 透明胶囊（高对比浮钮，白字） */
    OBSIDIAN_CTA,
    /** 衣序晴川蓝 50% 透明胶囊（特色悬浮控件） */
    SKY_TINT
}

/**
 * 50% 透明标准胶囊光学液态玻璃容器（参考图 p1 / p2 精调）：
 * - 弧度严格采用平直上下边 + 半圆端点（[LiquidCapsuleShape]），不再过度外凸；
 * - 内部遮挡区域仅作适度平滑模糊（零色散）；仅在打光附近的极窄按钮边沿呈现清透色散与锐利 1px 高光边；
 * - 盲人高对比模式自动切换为 100% 不透明纯黑×亮黄实体描边。
 */
@Composable
fun LiquidGlassSurface(
    modifier: Modifier = Modifier,
    shape: Shape = LiquidCapsuleShape,
    cornerRadius: Dp = OotdRadius.Pill,
    isWideOvalDock: Boolean = false,
    tone: LiquidGlassTone = LiquidGlassTone.CLEAR,
    darkSurface: Boolean = LocalOotdDarkTheme.current,
    elevation: Dp = 10.dp,
    pressBoost: Float = 0f,
    animateFlow: Boolean = true,
    contentAlignment: Alignment = Alignment.TopStart,
    content: @Composable BoxScope.() -> Unit
) {
    val highContrast = LocalOotdHighContrast.current
    val cs = MaterialTheme.colorScheme
    val resolvedShape = if (isWideOvalDock) LiquidCapsuleShape else shape

    if (highContrast) {
        val solidBg = when (tone) {
            LiquidGlassTone.OBSIDIAN_CTA -> cs.primary
            LiquidGlassTone.SKY_TINT -> cs.secondaryContainer
            LiquidGlassTone.CLEAR, LiquidGlassTone.FROSTED -> cs.surface
        }
        val solidFg = when (tone) {
            LiquidGlassTone.OBSIDIAN_CTA -> cs.onPrimary
            LiquidGlassTone.SKY_TINT -> cs.onSecondaryContainer
            LiquidGlassTone.CLEAR, LiquidGlassTone.FROSTED -> cs.onSurface
        }
        Box(
            modifier = modifier
                .clip(resolvedShape)
                .background(solidBg)
                .border(2.dp, cs.outline, resolvedShape),
            contentAlignment = contentAlignment
        ) {
            CompositionLocalProvider(LocalContentColor provides solidFg) {
                content()
            }
        }
        return
    }

    val flowPhase: Float = if (animateFlow) {
        val infinite = rememberInfiniteTransition(label = "liquidGlassFlow")
        val p by infinite.animateFloat(
            initialValue = 0f,
            targetValue = (2.0 * PI).toFloat(),
            animationSpec = infiniteRepeatable(
                animation = tween(durationMillis = 9600, easing = LinearEasing),
                repeatMode = RepeatMode.Restart
            ),
            label = "liquidFlowPhase"
        )
        p
    } else {
        0f
    }

    val density = LocalDensity.current
    val requestedCornerPx = with(density) { cornerRadius.toPx() }
    val backdropState = LocalLiquidGlassBackdrop.current
    var myRootOffset by remember { mutableStateOf(Offset.Zero) }
    var mySize by remember { mutableStateOf(IntSize.Zero) }
    val runtimeShader = remember {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            runCatching { RuntimeShader(LIQUID_GLASS_AGSL) }.getOrNull()
        } else {
            null
        }
    }

    val hasLiveRefraction =
        backdropState != null &&
            runtimeShader != null &&
            Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            mySize.width > 4 &&
            mySize.height > 4 &&
            tone != LiquidGlassTone.OBSIDIAN_CTA

    // 60% 雾面微光白石英透光策略：
    // - 有实时 AGSL 宿时由着色器承载 ~52% + 表层 10% ≈ 60% 有效不透明度；
    // - 无 AGSL 宿兜底时（如 API < 33 或弹窗外层）亮色采用 0.66 -> 0.58 极轻纵向白石英渐变，暗色 0.60，SKY_TINT 0.56 / 0.60
    val overlayBrush: Brush? = when {
        !hasLiveRefraction && !darkSurface && (tone == LiquidGlassTone.CLEAR || tone == LiquidGlassTone.FROSTED) ->
            Brush.verticalGradient(
                colors = listOf(
                    Color(0xFFFEFDFA).copy(alpha = 0.66f),
                    Color(0xFFFAF8F4).copy(alpha = 0.58f)
                )
            )
        else -> null
    }
    val overlayTint = when (tone) {
        LiquidGlassTone.OBSIDIAN_CTA ->
            Color(0xFF2F5D8A).copy(alpha = 0.94f)
        LiquidGlassTone.SKY_TINT ->
            if (darkSurface) Color(0xFF4A8EC2).copy(alpha = if (hasLiveRefraction) 0.16f else 0.60f)
            else Color(0xFF7FB8D9).copy(alpha = if (hasLiveRefraction) 0.16f else 0.56f)
        LiquidGlassTone.CLEAR, LiquidGlassTone.FROSTED ->
            if (darkSurface) Color(0xFF10151F).copy(alpha = if (hasLiveRefraction) 0.10f else 0.60f)
            else Color(0xFFFCFBFA).copy(alpha = if (hasLiveRefraction) 0.10f else 0.62f)
    }

    val defaultContentColor = when (tone) {
        LiquidGlassTone.OBSIDIAN_CTA -> Color.White
        LiquidGlassTone.SKY_TINT -> if (darkSurface) Color(0xFFEAF6FF) else Color(0xFF132238)
        LiquidGlassTone.CLEAR, LiquidGlassTone.FROSTED -> if (darkSurface) Color(0xFFF4F2EE) else OotdInk
    }

    val shadowColor = if (darkSurface) Color.Black.copy(alpha = 0.44f) else Color(0xFF121C2B).copy(alpha = 0.15f)

    Box(
        modifier = modifier
            .onGloballyPositioned { coords ->
                myRootOffset = coords.positionInRoot()
                mySize = coords.size
            }
            .then(
                if (elevation > 0.dp) {
                    Modifier.shadow(
                        elevation = elevation,
                        shape = resolvedShape,
                        ambientColor = shadowColor,
                        spotColor = shadowColor
                    )
                } else {
                    Modifier
                }
            )
            .clip(resolvedShape),
        contentAlignment = contentAlignment
    ) {
        // 1. 底层实时 GPU AGSL 适度平滑模糊（内部零色散）+ 打光边沿局部透明色散层
        if (hasLiveRefraction && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            val activeShader = runtimeShader
            val activeBackdrop = backdropState
            val maxCapsuleR = min(mySize.width, mySize.height) * 0.5f
            val effectiveCornerPx = if (isWideOvalDock || resolvedShape == LiquidCapsuleShape || resolvedShape == CircleShape) {
                maxCapsuleR
            } else {
                min(requestedCornerPx, maxCapsuleR)
            }
            val effect = createLiquidGlassRenderEffect(
                shader = activeShader,
                widthPx = mySize.width.toFloat(),
                heightPx = mySize.height.toFloat(),
                cornerRadiusPx = effectiveCornerPx,
                darkSurface = darkSurface,
                pressBoost = pressBoost,
                flowPhase = flowPhase
            )
            val dx = activeBackdrop.hostRootOffset.x - myRootOffset.x
            val dy = activeBackdrop.hostRootOffset.y - myRootOffset.y
            Box(
                modifier = Modifier
                    .matchParentSize()
                    .graphicsLayer {
                        clip = true
                        this.shape = resolvedShape
                        renderEffect = effect
                    }
                    .drawBehind {
                        translate(left = dx, top = dy) {
                            drawLayer(activeBackdrop.backdropLayer)
                        }
                    }
            )
        }

        // 2. 60% 雾面石英玻璃表层 + p1/p2 精细胶囊边沿（仅打光附近带极清透局部色散，内部纯净无色散）
        val isObsidian = tone == LiquidGlassTone.OBSIDIAN_CTA
        val tintBgModifier = if (overlayBrush != null) {
            Modifier.background(overlayBrush)
        } else {
            Modifier.background(overlayTint)
        }
        Box(
            modifier = Modifier
                .matchParentSize()
                .then(tintBgModifier)
                .drawBehind {
                    val w = size.width
                    val h = size.height
                    if (w < 2f || h < 2f) return@drawBehind

                    val maxR = min(w, h) * 0.5f
                    val r = if (isWideOvalDock || resolvedShape == LiquidCapsuleShape || resolvedShape == CircleShape) {
                        maxR
                    } else {
                        min(requestedCornerPx, maxR)
                    }
                    val corner = CornerRadius(r, r)
                    val driftX = sin(flowPhase.toDouble()).toFloat() * min(w * 0.04f, 12.dp.toPx())
                    val boost = pressBoost.coerceIn(0f, 1f)

                    // (a) 左上受光弧极柔和的内部漫反射（参考图 p1 左侧半圆肩部的细腻提亮，中心保持纯净）
                    val shoulderRadius = (min(w, h) * 0.95f).coerceAtLeast(28f)
                    drawRoundRect(
                        brush = Brush.radialGradient(
                            colors = listOf(
                                Color.White.copy(alpha = (if (darkSurface || isObsidian) 0.14f else 0.30f) + boost * 0.08f),
                                Color.Transparent
                            ),
                            center = Offset(r * 0.75f + driftX, h * 0.24f),
                            radius = shoulderRadius
                        ),
                        cornerRadius = corner
                    )

                    // (b) 仅在左上主受光弧边沿的极清透局部棱镜色散（宽度仅限边沿 1.3dp，其余边与内部完全透明）
                    val strokeW = 1.25.dp.toPx()
                    val halfS = strokeW * 0.5f
                    val insetSize = Size((w - strokeW).coerceAtLeast(1f), (h - strokeW).coerceAtLeast(1f))
                    val insetCorner = CornerRadius((r - halfS).coerceAtLeast(0f), (r - halfS).coerceAtLeast(0f))

                    val litSpotRadius = (min(w, h) * 1.15f).coerceAtLeast(36f)
                    val topLeftDispersion = Brush.radialGradient(
                        0.00f to Color.White.copy(alpha = (if (darkSurface || isObsidian) 0.84f else 0.98f)),
                        0.36f to Color(0xFFFFC094).copy(alpha = 0.30f + boost * 0.08f),
                        0.58f to Color(0xFF7AD8FF).copy(alpha = 0.26f + boost * 0.08f),
                        0.84f to Color.Transparent,
                        1.00f to Color.Transparent,
                        center = Offset(r * 0.55f + driftX * 0.5f, h * 0.14f),
                        radius = litSpotRadius
                    )
                    drawRoundRect(
                        brush = topLeftDispersion,
                        topLeft = Offset(halfS, halfS),
                        size = insetSize,
                        cornerRadius = insetCorner,
                        style = Stroke(width = strokeW)
                    )

                    // (c) 右下副受光弧极轻的透明色散反光边
                    val botRightDispersion = Brush.radialGradient(
                        0.00f to Color.White.copy(alpha = if (darkSurface || isObsidian) 0.48f else 0.72f),
                        0.40f to Color(0xFF82D6FF).copy(alpha = 0.26f + boost * 0.06f),
                        0.66f to Color(0xFFFFB892).copy(alpha = 0.16f),
                        0.88f to Color.Transparent,
                        1.00f to Color.Transparent,
                        center = Offset(w - r * 0.55f + driftX * 0.3f, h * 0.88f),
                        radius = litSpotRadius * 0.92f
                    )
                    drawRoundRect(
                        brush = botRightDispersion,
                        topLeft = Offset(halfS, halfS),
                        size = insetSize,
                        cornerRadius = insetCorner,
                        style = Stroke(width = strokeW)
                    )

                    // (d) 1px 珍珠白石英高光外缘轮廓（V3 白石英玻璃标志性珍珠边）
                    val baseRimW = 1.dp.toPx()
                    val baseRimColor = if (darkSurface || isObsidian) {
                        Color.White.copy(alpha = 0.22f)
                    } else {
                        Color.White.copy(alpha = 0.84f)
                    }
                    drawRoundRect(
                        color = baseRimColor,
                        topLeft = Offset(baseRimW * 0.5f, baseRimW * 0.5f),
                        size = Size((w - baseRimW).coerceAtLeast(1f), (h - baseRimW).coerceAtLeast(1f)),
                        cornerRadius = CornerRadius((r - baseRimW * 0.5f).coerceAtLeast(0f), (r - baseRimW * 0.5f).coerceAtLeast(0f)),
                        style = Stroke(width = baseRimW)
                    )
                }
        )

        CompositionLocalProvider(LocalContentColor provides defaultContentColor) {
            content()
        }
    }
}

/**
 * 50% 透明标准胶囊光学液态玻璃按钮（参考图 p1 / p2：平直上下边 + 正半圆端点）。
 */
@Composable
fun LiquidGlassPillButton(
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    tone: LiquidGlassTone = LiquidGlassTone.CLEAR,
    darkSurface: Boolean = LocalOotdDarkTheme.current,
    minHeight: Dp = OotdTouchTarget.CompactButton,
    elevation: Dp = 9.dp,
    contentPadding: PaddingValues = PaddingValues(horizontal = 18.dp, vertical = OotdSpacing.Space100),
    accessibilityLabel: String? = null,
    content: @Composable RowScope.() -> Unit
) {
    val highContrast = LocalOotdHighContrast.current
    val interactionSource = remember { MutableInteractionSource() }
    val pressed by interactionSource.collectIsPressedAsState()
    val scaleXAnim by animateFloatAsState(
        targetValue = if (pressed && enabled && !highContrast) 1.028f else 1f,
        animationSpec = spring(dampingRatio = 0.48f, stiffness = 500f),
        label = "liquidGlassPillScaleX"
    )
    val scaleYAnim by animateFloatAsState(
        targetValue = if (pressed && enabled && !highContrast) 0.955f else 1f,
        animationSpec = spring(dampingRatio = 0.48f, stiffness = 500f),
        label = "liquidGlassPillScaleY"
    )
    val pressBoost by animateFloatAsState(
        targetValue = if (pressed && enabled) 1f else 0f,
        animationSpec = spring(dampingRatio = 0.62f, stiffness = 500f),
        label = "liquidGlassPillBoost"
    )

    LiquidGlassSurface(
        shape = LiquidCapsuleShape,
        isWideOvalDock = false,
        tone = tone,
        darkSurface = darkSurface,
        elevation = if (enabled) elevation else 0.dp,
        pressBoost = pressBoost,
        contentAlignment = Alignment.Center,
        modifier = modifier
            .graphicsLayer {
                scaleX = scaleXAnim
                scaleY = scaleYAnim
                alpha = if (enabled) 1f else 0.48f
            }
            .defaultMinSize(minHeight = minHeight)
            .clip(LiquidCapsuleShape)
            .clickable(
                enabled = enabled,
                role = Role.Button,
                interactionSource = interactionSource,
                indication = null,
                onClick = onClick
            )
            .then(
                if (accessibilityLabel != null) {
                    Modifier.semantics { contentDescription = accessibilityLabel }
                } else {
                    Modifier
                }
            )
    ) {
        Row(
            modifier = Modifier.padding(contentPadding),
            horizontalArrangement = Arrangement.spacedBy(OotdSpacing.IconTextGap, Alignment.CenterHorizontally),
            verticalAlignment = Alignment.CenterVertically,
            content = content
        )
    }
}

/**
 * 50% 透明正圆液态玻璃图标浮钮（参考图 p1 右侧圆形 × 钮）。
 */
@Composable
fun LiquidGlassCircleButton(
    onClick: () -> Unit,
    accessibilityLabel: String,
    modifier: Modifier = Modifier,
    size: Dp = OotdTouchTarget.Min,
    enabled: Boolean = true,
    tone: LiquidGlassTone = LiquidGlassTone.CLEAR,
    darkSurface: Boolean = LocalOotdDarkTheme.current,
    elevation: Dp = 9.dp,
    content: @Composable BoxScope.() -> Unit
) {
    val highContrast = LocalOotdHighContrast.current
    val interactionSource = remember { MutableInteractionSource() }
    val pressed by interactionSource.collectIsPressedAsState()
    val scaleXAnim by animateFloatAsState(
        targetValue = if (pressed && enabled && !highContrast) 1.045f else 1f,
        animationSpec = spring(dampingRatio = 0.46f, stiffness = 480f),
        label = "liquidGlassCircleScaleX"
    )
    val scaleYAnim by animateFloatAsState(
        targetValue = if (pressed && enabled && !highContrast) 0.94f else 1f,
        animationSpec = spring(dampingRatio = 0.46f, stiffness = 480f),
        label = "liquidGlassCircleScaleY"
    )
    val pressBoost by animateFloatAsState(
        targetValue = if (pressed && enabled) 1f else 0f,
        animationSpec = spring(dampingRatio = 0.62f, stiffness = 500f),
        label = "liquidGlassCircleBoost"
    )

    LiquidGlassSurface(
        shape = CircleShape,
        isWideOvalDock = false,
        tone = tone,
        darkSurface = darkSurface,
        elevation = if (enabled) elevation else 0.dp,
        pressBoost = pressBoost,
        contentAlignment = Alignment.Center,
        modifier = modifier
            .size(size)
            .graphicsLayer {
                scaleX = scaleXAnim
                scaleY = scaleYAnim
                alpha = if (enabled) 1f else 0.45f
            }
            .clip(CircleShape)
            .clickable(
                enabled = enabled,
                role = Role.Button,
                interactionSource = interactionSource,
                indication = null,
                onClick = onClick
            )
            .semantics { contentDescription = accessibilityLabel },
        content = content
    )
}
