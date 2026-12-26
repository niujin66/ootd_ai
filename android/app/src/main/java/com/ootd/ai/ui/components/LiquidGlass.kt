package com.ootd.ai.ui.components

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
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.ootd.ai.ui.theme.LocalOotdDarkTheme
import com.ootd.ai.ui.theme.LocalOotdHighContrast
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdTouchTarget

/**
 * 衣序 Apple HIG 风格「70% 不透明度液态玻璃（Liquid Glass）」组件体系：
 * - 核心不透明度严格锁定 0.70f（70%），兼顾通透景深与文字清晰度；
 * - 五层光学结构：柔和环境投影 + 70% 半透明霜感基底 + 斜向液态高光与衣序晴川蓝轻折射 + 双色折射描边 + 弹性按压缩放；
 * - 盲人 / 低视力高对比模式（LocalOotdHighContrast）自动降级为 100% 不透明 WCAG AAA 实体表面，绝不牺牲无障碍可读性。
 */
const val LIQUID_GLASS_OPACITY = 0.70f

enum class LiquidGlassTone {
    /** 随当前主题/舞台自动切换的霜白或曜石烟熏 70% 液态玻璃 */
    FROSTED,
    /** 深色墨蓝 70% 液态玻璃（适合主 CTA 按钮，白字高对比） */
    OBSIDIAN_CTA,
    /** 衣序晴川蓝轻润色 70% 液态玻璃（适合特色入口、选中高亮态） */
    SKY_TINT
}

/**
 * 底层液态玻璃表面容器，可用于悬浮导航坞、试衣控制条、抽屉、浮层卡片等。
 */
@Composable
fun LiquidGlassSurface(
    modifier: Modifier = Modifier,
    shape: Shape = RoundedCornerShape(OotdRadius.Large),
    tone: LiquidGlassTone = LiquidGlassTone.FROSTED,
    darkSurface: Boolean = LocalOotdDarkTheme.current,
    elevation: Dp = 10.dp,
    opacity: Float = LIQUID_GLASS_OPACITY,
    contentAlignment: Alignment = Alignment.TopStart,
    content: @Composable BoxScope.() -> Unit
) {
    val highContrast = LocalOotdHighContrast.current
    val cs = MaterialTheme.colorScheme

    if (highContrast) {
        val solidBg = when (tone) {
            LiquidGlassTone.OBSIDIAN_CTA -> cs.primary
            LiquidGlassTone.SKY_TINT -> cs.secondaryContainer
            LiquidGlassTone.FROSTED -> cs.surface
        }
        val solidFg = when (tone) {
            LiquidGlassTone.OBSIDIAN_CTA -> cs.onPrimary
            LiquidGlassTone.SKY_TINT -> cs.onSecondaryContainer
            LiquidGlassTone.FROSTED -> cs.onSurface
        }
        Box(
            modifier = modifier
                .clip(shape)
                .background(solidBg)
                .border(1.5.dp, cs.outline, shape),
            contentAlignment = contentAlignment
        ) {
            CompositionLocalProvider(LocalContentColor provides solidFg) {
                content()
            }
        }
        return
    }

    val clampedAlpha = opacity.coerceIn(0.45f, 0.92f)
    val baseFill = when (tone) {
        LiquidGlassTone.FROSTED ->
            if (darkSurface) Color(0xFF151922).copy(alpha = clampedAlpha)
            else Color(0xFFFDFCFA).copy(alpha = clampedAlpha)
        LiquidGlassTone.OBSIDIAN_CTA ->
            Color(0xFF161D28).copy(alpha = clampedAlpha)
        LiquidGlassTone.SKY_TINT ->
            if (darkSurface) Color(0xFF1C2E42).copy(alpha = clampedAlpha)
            else Color(0xFFE6F4FD).copy(alpha = clampedAlpha)
    }

    val specularBrush = when (tone) {
        LiquidGlassTone.OBSIDIAN_CTA -> Brush.linearGradient(
            colors = listOf(
                Color.White.copy(alpha = 0.24f),
                Color.White.copy(alpha = 0.05f),
                Color(0xFF8CCCF4).copy(alpha = 0.14f)
            ),
            start = Offset(0f, 0f),
            end = Offset(520f, 420f)
        )
        LiquidGlassTone.SKY_TINT -> Brush.linearGradient(
            colors = listOf(
                Color.White.copy(alpha = if (darkSurface) 0.22f else 0.56f),
                Color(0xFF8CCCF4).copy(alpha = if (darkSurface) 0.12f else 0.16f),
                Color.White.copy(alpha = if (darkSurface) 0.06f else 0.24f)
            ),
            start = Offset(0f, 0f),
            end = Offset(520f, 420f)
        )
        LiquidGlassTone.FROSTED -> Brush.linearGradient(
            colors = if (darkSurface) {
                listOf(
                    Color.White.copy(alpha = 0.18f),
                    Color.White.copy(alpha = 0.03f),
                    Color(0xFF8CCCF4).copy(alpha = 0.10f)
                )
            } else {
                listOf(
                    Color.White.copy(alpha = 0.54f),
                    Color.White.copy(alpha = 0.12f),
                    Color(0xFF8CCCF4).copy(alpha = 0.14f)
                )
            },
            start = Offset(0f, 0f),
            end = Offset(560f, 440f)
        )
    }

    val rimBorderBrush = when (tone) {
        LiquidGlassTone.OBSIDIAN_CTA -> Brush.linearGradient(
            colors = listOf(
                Color.White.copy(alpha = 0.44f),
                Color(0xFF8CCCF4).copy(alpha = 0.28f),
                Color.White.copy(alpha = 0.14f)
            )
        )
        LiquidGlassTone.SKY_TINT -> Brush.linearGradient(
            colors = if (darkSurface) {
                listOf(
                    Color(0xFFB5E0FA).copy(alpha = 0.50f),
                    Color(0xFF7CC2EC).copy(alpha = 0.24f),
                    Color.White.copy(alpha = 0.16f)
                )
            } else {
                listOf(
                    Color.White.copy(alpha = 0.92f),
                    Color(0xFF7FB8D9).copy(alpha = 0.45f),
                    Color.White.copy(alpha = 0.55f)
                )
            }
        )
        LiquidGlassTone.FROSTED -> Brush.linearGradient(
            colors = if (darkSurface) {
                listOf(
                    Color.White.copy(alpha = 0.36f),
                    Color(0xFF8CCCF4).copy(alpha = 0.18f),
                    Color.White.copy(alpha = 0.10f)
                )
            } else {
                listOf(
                    Color.White.copy(alpha = 0.94f),
                    Color(0xFF7FB8D9).copy(alpha = 0.28f),
                    Color(0xFF1B2026).copy(alpha = 0.11f)
                )
            }
        )
    }

    val defaultContentColor = when (tone) {
        LiquidGlassTone.OBSIDIAN_CTA -> Color.White
        LiquidGlassTone.SKY_TINT -> if (darkSurface) Color(0xFFEAF6FF) else Color(0xFF172540)
        LiquidGlassTone.FROSTED -> if (darkSurface) Color(0xFFF4F2EE) else OotdInk
    }

    val shadowColor = if (darkSurface) Color.Black.copy(alpha = 0.42f) else Color(0xFF1B2536).copy(alpha = 0.16f)

    Box(
        modifier = modifier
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
            .clip(shape)
            .background(baseFill)
            .background(specularBrush)
            .border(width = 1.dp, brush = rimBorderBrush, shape = shape),
        contentAlignment = contentAlignment
    ) {
        CompositionLocalProvider(LocalContentColor provides defaultContentColor) {
            content()
        }
    }
}

/**
 * 70% 液态玻璃胶囊按钮（内置弹性按压物理反馈 + 无障碍热区）。
 */
@Composable
fun LiquidGlassPillButton(
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    tone: LiquidGlassTone = LiquidGlassTone.FROSTED,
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

    LiquidGlassSurface(
        shape = RoundedCornerShape(OotdRadius.Pill),
        tone = tone,
        darkSurface = darkSurface,
        elevation = if (enabled) elevation else 0.dp,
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
 * 70% 液态玻璃圆形图标按钮（默认 48dp 标准无障碍热区，适合试衣间收藏/更多、衣架展厅左右轮播箭头等）。
 */
@Composable
fun LiquidGlassCircleButton(
    onClick: () -> Unit,
    accessibilityLabel: String,
    modifier: Modifier = Modifier,
    size: Dp = OotdTouchTarget.Min,
    enabled: Boolean = true,
    tone: LiquidGlassTone = LiquidGlassTone.FROSTED,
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

    LiquidGlassSurface(
        shape = CircleShape,
        tone = tone,
        darkSurface = darkSurface,
        elevation = if (enabled) elevation else 0.dp,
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
