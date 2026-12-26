package com.ootd.ai.ui.components

import android.graphics.RenderEffect
import android.graphics.RuntimeShader
import android.os.Build
import androidx.annotation.RequiresApi
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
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
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.asComposeRenderEffect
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
import kotlin.math.min

/**
 * 衣序真实光学级「液态玻璃（Optical Liquid Glass）」引擎：
 * 1. 严格分层：仅用于悬浮在内容之上的导航坞、浮钮、分段滑块等 Chrome 控件，绝不污染静态正文与数据卡片；
 * 2. 真边缘透镜折射（API 33+ AGSL RuntimeShader）：记录下层动态滚动内容到 GPU GraphicsLayer，
 *    内部中心保持高通透低雾感（≤ 10–14% 低着色、近零模糊），光学折射弯曲与微弱色散严格集中在圆角外缘；
 * 3. 统一左上定向高光描边（1px 锐利镜面高光由左上向右下柔和衰减）+ 克制悬浮环境影；
 * 4. 盲人高对比模式（LocalOotdHighContrast）自动关闭折射与透明，无缝降级为 100% 不透明 WCAG AAA 实体控件。
 */
@Stable
class LiquidGlassBackdropState(val backdropLayer: GraphicsLayer) {
    var hostRootOffset by mutableStateOf(Offset.Zero)
}

val LocalLiquidGlassBackdrop = staticCompositionLocalOf<LiquidGlassBackdropState?> { null }

/**
 * 光学液态玻璃背景宿主管线：
 * 将可滚动/可交互内容包裹在 [content] 中，悬浮玻璃控件放在 [overlay] 中，
 * 下层内容会实时滚动穿透玻璃下方并在边缘产生真实光学透镜折射。
 */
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
 * AGSL 实时光学液态玻璃片元着色器（Android 13+ / API 33–37 原生 GPU 加速）：
 * - 精准圆角矩形 SDF 距离场：中心区零畸变清晰可读，外缘 12–20px 呈现柔和曲面透镜折射；
 * - 极轻 2.4px 五点微柔光 + 1.32x 光学饱和度提升，拒绝厚重乳白毛玻璃；
 * - 仅在最外缘 6px 施加克制的 R/G/B 微色散；
 * - 左上角主光源 1.2px 锐利高光边 + 右下柔和冷天蓝微折射回光。
 */
private const val LIQUID_GLASS_AGSL = """
    uniform shader content;
    uniform float2 size;
    uniform float cornerRadius;
    uniform float isDark;
    uniform float pressBoost;

    float sdRoundedBox(float2 p, float2 b, float r) {
        float2 q = abs(p) - b + float2(r);
        return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
    }

    float3 sampleMicroSoft(float2 uv, float2 maxPos) {
        float2 c = clamp(uv, float2(0.5), maxPos);
        float2 o1 = float2(3.4, 3.4);
        float2 o2 = float2(2.4, 2.4);
        float3 col = content.eval(c).rgb * 0.24;
        col += content.eval(clamp(c + float2( o1.x,  0.0), float2(0.5), maxPos)).rgb * 0.11;
        col += content.eval(clamp(c + float2(-o1.x,  0.0), float2(0.5), maxPos)).rgb * 0.11;
        col += content.eval(clamp(c + float2( 0.0,  o1.y), float2(0.5), maxPos)).rgb * 0.11;
        col += content.eval(clamp(c + float2( 0.0, -o1.y), float2(0.5), maxPos)).rgb * 0.11;
        col += content.eval(clamp(c + float2( o2.x,  o2.y), float2(0.5), maxPos)).rgb * 0.08;
        col += content.eval(clamp(c + float2(-o2.x,  o2.y), float2(0.5), maxPos)).rgb * 0.08;
        col += content.eval(clamp(c + float2( o2.x, -o2.y), float2(0.5), maxPos)).rgb * 0.08;
        col += content.eval(clamp(c + float2(-o2.x, -o2.y), float2(0.5), maxPos)).rgb * 0.08;
        return col;
    }

    half4 main(float2 fragCoord) {
        float2 safeSize = max(size, float2(4.0));
        float2 halfSize = safeSize * 0.5;
        float2 p = fragCoord - halfSize;
        float r = min(cornerRadius, min(halfSize.x, halfSize.y) - 0.5);

        float d = sdRoundedBox(p, halfSize, r);
        float distIn = max(0.0, -d);

        // 圆角外缘光滑法向量（从中心指向边缘）
        float2 q = abs(p) - (halfSize - float2(r));
        float2 grad;
        if (q.x > 0.0 && q.y > 0.0) {
            grad = normalize(q + float2(0.0001));
        } else if (q.x > q.y) {
            grad = float2(1.0, 0.0);
        } else {
            grad = float2(0.0, 1.0);
        }
        float2 normal = grad * float2(p.x >= 0.0 ? 1.0 : -1.0, p.y >= 0.0 ? 1.0 : -1.0);

        // 严格集中在圆角外缘的透镜折射区，内部核心保持通透锐利
        float bevel = clamp(min(safeSize.x, safeSize.y) * 0.30, 11.0, 22.0);
        float edgeZone = 1.0 - smoothstep(0.0, bevel, distIn);
        float lensCurve = pow(edgeZone, 1.70);
        float2 refractShift = -normal * lensCurve * (13.5 + pressBoost * 3.5);
        float2 maxPos = safeSize - float2(0.5);
        float2 uv = clamp(fragCoord + refractShift, float2(0.5), maxPos);

        // 极细外缘色散（仅限边缘 7px，轻盈水晶感，无彩虹脏边）
        float chromaMask = pow(1.0 - smoothstep(0.0, 7.0, distIn), 1.85);
        float2 chromaOff = normal * (1.35 * chromaMask);

        float3 baseRgb = sampleMicroSoft(uv, maxPos);
        float rChan = content.eval(clamp(uv + chromaOff, float2(0.5), maxPos)).r;
        float bChan = content.eval(clamp(uv - chromaOff, float2(0.5), maxPos)).b;
        float3 col = float3(
            mix(baseRgb.r, rChan, 0.55 * chromaMask),
            baseRgb.g,
            mix(baseRgb.b, bChan, 0.55 * chromaMask)
        );

        // 光学饱和度微提升（saturate 132%）
        float luma = dot(col, float3(0.2126, 0.7152, 0.0722));
        col = clamp(mix(float3(luma), col, 1.32), 0.0, 1.0);

        // 清透低着色核心（浅色 ≤ 14% / 暗色 ≤ 14%），兼顾通透感与前景文字可读性
        float3 tintColor = mix(float3(0.995, 0.997, 1.0), float3(0.08, 0.11, 0.16), isDark);
        float tintAlpha = mix(0.13, 0.14, isDark) + pressBoost * 0.04;
        col = mix(col, tintColor, tintAlpha);

        // 左上角定向镜面高光边缘（1.2–2px 清晰晶莹边缘光）
        float2 lightDir = normalize(float2(-0.72, -0.69));
        float rimMask = 1.0 - smoothstep(0.0, 2.2, distIn);
        float topLeft = clamp(dot(normal, lightDir), 0.0, 1.0);
        float botRight = clamp(dot(normal, -lightDir), 0.0, 1.0);

        float specIntensity = pow(topLeft, 1.35) * (mix(0.88, 0.52, isDark) + pressBoost * 0.18);
        float innerSheen = smoothstep(1.5, bevel * 0.65, distIn) * (1.0 - smoothstep(bevel * 0.45, bevel * 1.1, distIn)) * topLeft * mix(0.10, 0.07, isDark);
        float3 bounceSky = float3(0.55, 0.80, 0.96) * (botRight * 0.18 * rimMask);

        col += float3(1.0) * (specIntensity * rimMask + innerSheen) + bounceSky;
        // 外边缘极细水晶折光微压暗，增强玻璃体轮廓
        float crispEdge = (1.0 - smoothstep(0.0, 1.1, distIn)) * (1.0 - topLeft) * mix(0.10, 0.16, isDark);
        col *= (1.0 - crispEdge);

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
    pressBoost: Float
): androidx.compose.ui.graphics.RenderEffect {
    shader.setFloatUniform("size", widthPx.coerceAtLeast(4f), heightPx.coerceAtLeast(4f))
    shader.setFloatUniform("cornerRadius", cornerRadiusPx.coerceAtLeast(2f))
    shader.setFloatUniform("isDark", if (darkSurface) 1f else 0f)
    shader.setFloatUniform("pressBoost", pressBoost.coerceIn(0f, 1f))
    return RenderEffect.createRuntimeShaderEffect(shader, "content").asComposeRenderEffect()
}

enum class LiquidGlassTone {
    /** 清透低着色光学液态玻璃（随主题自动适应明暗） */
    CLEAR,
    /** 兼容旧调用别名，等价于 CLEAR */
    FROSTED,
    /** 深色墨蓝轻透光学胶囊（高对比浮钮，白字） */
    OBSIDIAN_CTA,
    /** 衣序晴川蓝轻透润色胶囊（特色悬浮控件） */
    SKY_TINT
}

/**
 * 真实光学液态玻璃悬浮容器：
 * - 在 LiquidGlassBackdropHost 内 + Android 13+ 时，自动启用实时 GPU AGSL 边缘透镜折射与微色散；
 * - 其他场景优雅降级为清透低着色（≤12%）+ 左上定向高光描边 + 轻悬浮影；
 * - 盲人高对比模式自动切换为 100% 不透明纯黑×亮黄实体描边。
 */
@Composable
fun LiquidGlassSurface(
    modifier: Modifier = Modifier,
    shape: Shape = RoundedCornerShape(OotdRadius.Dock),
    cornerRadius: Dp = OotdRadius.Dock,
    tone: LiquidGlassTone = LiquidGlassTone.CLEAR,
    darkSurface: Boolean = LocalOotdDarkTheme.current,
    elevation: Dp = 10.dp,
    pressBoost: Float = 0f,
    contentAlignment: Alignment = Alignment.TopStart,
    content: @Composable BoxScope.() -> Unit
) {
    val highContrast = LocalOotdHighContrast.current
    val cs = MaterialTheme.colorScheme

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
                .clip(shape)
                .background(solidBg)
                .border(2.dp, cs.outline, shape),
            contentAlignment = contentAlignment
        ) {
            CompositionLocalProvider(LocalContentColor provides solidFg) {
                content()
            }
        }
        return
    }

    val backdropState = LocalLiquidGlassBackdrop.current
    val density = LocalDensity.current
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

    // 低着色清透底色（≤ 10–14% 极清透核心；无实底折射宿时略增至柔和可辨）
    val overlayTint = when (tone) {
        LiquidGlassTone.OBSIDIAN_CTA ->
            Color(0xFF141B26).copy(alpha = 0.78f)
        LiquidGlassTone.SKY_TINT ->
            if (darkSurface) Color(0xFF3E8EC4).copy(alpha = if (hasLiveRefraction) 0.14f else 0.22f)
            else Color(0xFF7CC2EC).copy(alpha = if (hasLiveRefraction) 0.12f else 0.20f)
        LiquidGlassTone.CLEAR, LiquidGlassTone.FROSTED ->
            if (darkSurface) Color(0xFF121720).copy(alpha = if (hasLiveRefraction) 0.08f else 0.38f)
            else Color(0xFFFFFFFF).copy(alpha = if (hasLiveRefraction) 0.08f else 0.34f)
    }

    // 左上主光定向 1dp 锐利高光描边 + 极克制冷/暖外缘微色散暗示
    val rimAlphaBoost = (pressBoost * 0.14f).coerceIn(0f, 0.18f)
    val rimBorderBrush = when (tone) {
        LiquidGlassTone.OBSIDIAN_CTA -> Brush.linearGradient(
            colors = listOf(
                Color.White.copy(alpha = (0.58f + rimAlphaBoost).coerceAtMost(0.95f)),
                Color(0xFF8CCCF4).copy(alpha = 0.24f),
                Color.White.copy(alpha = 0.14f)
            )
        )
        else -> Brush.linearGradient(
            colors = if (darkSurface) {
                listOf(
                    Color.White.copy(alpha = (0.52f + rimAlphaBoost).coerceAtMost(0.92f)),
                    Color(0xFF8CCCF4).copy(alpha = 0.22f),
                    Color(0xFFF6D8C2).copy(alpha = 0.12f),
                    Color.White.copy(alpha = 0.10f)
                )
            } else {
                listOf(
                    Color.White.copy(alpha = (0.94f + rimAlphaBoost).coerceAtMost(1f)),
                    Color(0xFF7CC2EC).copy(alpha = 0.26f),
                    Color(0xFFF6D8C2).copy(alpha = 0.16f),
                    Color(0xFF1B2026).copy(alpha = 0.12f)
                )
            }
        )
    }

    val topLeftSpecularGlaze = Brush.linearGradient(
        colors = if (darkSurface) {
            listOf(
                Color.White.copy(alpha = 0.14f + pressBoost * 0.08f),
                Color.Transparent,
                Color(0xFF8CCCF4).copy(alpha = 0.06f)
            )
        } else {
            listOf(
                Color.White.copy(alpha = 0.32f + pressBoost * 0.12f),
                Color.White.copy(alpha = 0.03f),
                Color(0xFF8CCCF4).copy(alpha = 0.08f)
            )
        },
        start = Offset.Zero,
        end = Offset(
            x = mySize.width.toFloat().coerceAtLeast(180f),
            y = mySize.height.toFloat().coerceAtLeast(90f)
        )
    )

    val defaultContentColor = when (tone) {
        LiquidGlassTone.OBSIDIAN_CTA -> Color.White
        LiquidGlassTone.SKY_TINT -> if (darkSurface) Color(0xFFEAF6FF) else Color(0xFF132238)
        LiquidGlassTone.CLEAR, LiquidGlassTone.FROSTED -> if (darkSurface) Color(0xFFF4F2EE) else OotdInk
    }

    val shadowColor = if (darkSurface) Color.Black.copy(alpha = 0.44f) else Color(0xFF141D2B).copy(alpha = 0.16f)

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
                        shape = shape,
                        ambientColor = shadowColor,
                        spotColor = shadowColor
                    )
                } else {
                    Modifier
                }
            )
            .clip(shape),
        contentAlignment = contentAlignment
    ) {
        // 光学底层折射层（独立于前景文字/图标，确保边缘透镜折射实时生效且前景文字 100% 锐利）
        if (hasLiveRefraction && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            val activeShader = runtimeShader
            val activeBackdrop = backdropState
            if (activeShader != null && activeBackdrop != null) {
                val radiusPx = remember(cornerRadius, mySize, density) {
                    val maxR = min(mySize.width, mySize.height) * 0.5f
                    with(density) { cornerRadius.toPx() }.coerceAtMost(maxR)
                }
                val effect = createLiquidGlassRenderEffect(
                    shader = activeShader,
                    widthPx = mySize.width.toFloat(),
                    heightPx = mySize.height.toFloat(),
                    cornerRadiusPx = radiusPx,
                    darkSurface = darkSurface,
                    pressBoost = pressBoost
                )
                val dx = activeBackdrop.hostRootOffset.x - myRootOffset.x
                val dy = activeBackdrop.hostRootOffset.y - myRootOffset.y
                Box(
                    modifier = Modifier
                        .matchParentSize()
                        .graphicsLayer {
                            clip = true
                            this.shape = shape
                            renderEffect = effect
                        }
                        .drawBehind {
                            translate(left = dx, top = dy) {
                                drawLayer(activeBackdrop.backdropLayer)
                            }
                        }
                )
            }
        }

        // 清透低着色与左上定向镜面高光膜
        Box(
            modifier = Modifier
                .matchParentSize()
                .background(overlayTint)
                .background(topLeftSpecularGlaze)
                .border(width = 1.dp, brush = rimBorderBrush, shape = shape)
        )

        CompositionLocalProvider(LocalContentColor provides defaultContentColor) {
            content()
        }
    }
}

/**
 * 光学液态玻璃悬浮胶囊按钮（内置弹簧按压微缩放与高光强度响应 + 48dp 无障碍热区）。
 */
@Composable
fun LiquidGlassPillButton(
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    tone: LiquidGlassTone = LiquidGlassTone.CLEAR,
    darkSurface: Boolean = LocalOotdDarkTheme.current,
    minHeight: Dp = OotdTouchTarget.CompactButton,
    elevation: Dp = 8.dp,
    contentPadding: PaddingValues = PaddingValues(horizontal = OotdSpacing.Space200, vertical = OotdSpacing.Space100),
    accessibilityLabel: String? = null,
    content: @Composable RowScope.() -> Unit
) {
    val interactionSource = remember { MutableInteractionSource() }
    val pressed by interactionSource.collectIsPressedAsState()
    val scale by animateFloatAsState(
        targetValue = if (pressed && enabled) 0.965f else 1f,
        animationSpec = spring(dampingRatio = 0.62f, stiffness = 560f),
        label = "liquidGlassPillScale"
    )
    val pressBoost by animateFloatAsState(
        targetValue = if (pressed && enabled) 1f else 0f,
        animationSpec = spring(dampingRatio = 0.72f, stiffness = 520f),
        label = "liquidGlassPillBoost"
    )

    LiquidGlassSurface(
        shape = RoundedCornerShape(OotdRadius.Pill),
        cornerRadius = OotdRadius.Pill,
        tone = tone,
        darkSurface = darkSurface,
        elevation = if (enabled) elevation else 0.dp,
        pressBoost = pressBoost,
        contentAlignment = Alignment.Center,
        modifier = modifier
            .graphicsLayer {
                scaleX = scale
                scaleY = scale
                alpha = if (enabled) 1f else 0.48f
            }
            .defaultMinSize(minHeight = minHeight)
            .clip(RoundedCornerShape(OotdRadius.Pill))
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
 * 光学液态玻璃悬浮圆形按钮（默认 48dp 无障碍标准热区）。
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
    elevation: Dp = 8.dp,
    content: @Composable BoxScope.() -> Unit
) {
    val interactionSource = remember { MutableInteractionSource() }
    val pressed by interactionSource.collectIsPressedAsState()
    val scale by animateFloatAsState(
        targetValue = if (pressed && enabled) 0.94f else 1f,
        animationSpec = spring(dampingRatio = 0.58f, stiffness = 560f),
        label = "liquidGlassCircleScale"
    )
    val pressBoost by animateFloatAsState(
        targetValue = if (pressed && enabled) 1f else 0f,
        animationSpec = spring(dampingRatio = 0.72f, stiffness = 520f),
        label = "liquidGlassCircleBoost"
    )

    LiquidGlassSurface(
        shape = CircleShape,
        cornerRadius = size / 2,
        tone = tone,
        darkSurface = darkSurface,
        elevation = if (enabled) elevation else 0.dp,
        pressBoost = pressBoost,
        contentAlignment = Alignment.Center,
        modifier = modifier
            .size(size)
            .graphicsLayer {
                scaleX = scale
                scaleY = scale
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
