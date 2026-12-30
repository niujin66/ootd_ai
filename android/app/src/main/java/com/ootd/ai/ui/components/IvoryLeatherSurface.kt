package com.ootd.ai.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.RoundRect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.ootd.ai.ui.theme.LocalOotdDarkTheme
import com.ootd.ai.ui.theme.LocalOotdHighContrast
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdLeatherBottom
import com.ootd.ai.ui.theme.OotdLeatherHighlight
import com.ootd.ai.ui.theme.OotdLeatherPiping
import com.ootd.ai.ui.theme.OotdLeatherTop

/**
 * 衣序 V3「白色头层真皮软包倒角容器」（Ivory Leather Cushion Surface）：
 * - 暖象牙白微渐变（#FFFFFF → #F8F6F1）呈现软包曲面立体受光；
 * - 22–28dp 柔和圆角 + 顶部珍珠柔光内缘 + 内嵌 1px 细压线滚边双边框（Stitched Piping）；
 * - 柔和漫反射枕形投影（Diffuse Pillow Shadow）；
 * - 盲人 WCAG AAA 高对比模式自动降级为 100% 不透明纯实体高反差黄框容器，零半透杂讯。
 */
@Composable
fun IvoryLeatherSurface(
    modifier: Modifier = Modifier,
    cornerRadius: Dp = 24.dp,
    pipingInset: Dp = 4.5.dp,
    elevation: Dp = 8.dp,
    showInnerPiping: Boolean = true,
    contentAlignment: Alignment = Alignment.TopStart,
    content: @Composable BoxScope.() -> Unit
) {
    val highContrast = LocalOotdHighContrast.current
    val darkTheme = LocalOotdDarkTheme.current
    val shape = RoundedCornerShape(cornerRadius)

    if (highContrast) {
        val cs = MaterialTheme.colorScheme
        Box(
            modifier = modifier
                .clip(shape)
                .background(cs.surface)
                .border(1.5.dp, cs.outline, shape),
            contentAlignment = contentAlignment
        ) {
            CompositionLocalProvider(LocalContentColor provides cs.onSurface) {
                content()
            }
        }
        return
    }

    val topCol = OotdLeatherTop
    val botCol = OotdLeatherBottom
    val pipingCol = OotdLeatherPiping
    val highlightCol = OotdLeatherHighlight
    val outerHairline = OotdHairline
    val shadowTint = if (darkTheme) Color.Black.copy(alpha = 0.45f) else Color(0xFF7D7261).copy(alpha = 0.16f)

    Box(
        modifier = modifier
            .then(
                if (elevation > 0.dp) {
                    Modifier.shadow(
                        elevation = elevation,
                        shape = shape,
                        ambientColor = shadowTint,
                        spotColor = shadowTint
                    )
                } else {
                    Modifier
                }
            )
            .clip(shape)
            .background(Brush.verticalGradient(listOf(topCol, botCol)))
            .drawWithContent {
                drawContent()

                val rPx = cornerRadius.toPx().coerceAtMost(minOf(size.width, size.height) * 0.5f)
                val stroke1 = 1.dp.toPx()

                // 1. 顶部软包柔光内缘（模拟头层真皮圆角倒角顶面受光）
                drawRoundRect(
                    brush = Brush.verticalGradient(
                        0.0f to highlightCol.copy(alpha = if (darkTheme) 0.18f else 0.92f),
                        0.18f to highlightCol.copy(alpha = 0f),
                        startY = 0f,
                        endY = size.height
                    ),
                    cornerRadius = CornerRadius(rPx, rPx)
                )

                // 2. 外缘极细真皮包边描线
                drawRoundRect(
                    brush = Brush.verticalGradient(
                        colors = listOf(
                            highlightCol.copy(alpha = if (darkTheme) 0.30f else 0.95f),
                            outerHairline
                        )
                    ),
                    topLeft = Offset(stroke1 * 0.5f, stroke1 * 0.5f),
                    size = Size(size.width - stroke1, size.height - stroke1),
                    cornerRadius = CornerRadius((rPx - stroke1 * 0.5f).coerceAtLeast(0f)),
                    style = Stroke(width = stroke1)
                )

                // 3. 内嵌 1px 细压线滚边双边框（Signature V3 Stitched Piping Frame）
                if (showInnerPiping && size.width > 48.dp.toPx() && size.height > 44.dp.toPx()) {
                    val inset = pipingInset.toPx()
                    val innerR = (rPx - inset).coerceAtLeast(4.dp.toPx())
                    drawRoundRect(
                        color = pipingCol.copy(alpha = if (darkTheme) 0.55f else 0.78f),
                        topLeft = Offset(inset, inset),
                        size = Size(
                            (size.width - inset * 2f).coerceAtLeast(0f),
                            (size.height - inset * 2f).coerceAtLeast(0f)
                        ),
                        cornerRadius = CornerRadius(innerR, innerR),
                        style = Stroke(width = 0.85.dp.toPx())
                    )
                }
            },
        contentAlignment = contentAlignment
    ) {
        CompositionLocalProvider(LocalContentColor provides OotdInk) {
            content()
        }
    }
}

/**
 * 衣序 V3「底部白色头层真皮软包抽屉容器」（供 3D 试衣间 MIX & MATCH 与数字衣架展厅底部详情卡复用）：
 * 仅顶部左右两角 26dp 柔和倒角 + 顶缘珍珠柔光 + 内嵌 1px 细压线滚边拱形内框 + 柔和向上枕形浮影。
 */
@Composable
fun IvoryLeatherBottomSheet(
    modifier: Modifier = Modifier,
    topCornerRadius: Dp = 26.dp,
    pipingInset: Dp = 5.dp,
    elevation: Dp = 14.dp,
    content: @Composable BoxScope.() -> Unit
) {
    val highContrast = LocalOotdHighContrast.current
    val darkTheme = LocalOotdDarkTheme.current
    val shape = RoundedCornerShape(topStart = topCornerRadius, topEnd = topCornerRadius)

    if (highContrast) {
        val cs = MaterialTheme.colorScheme
        Box(
            modifier = modifier
                .clip(shape)
                .background(cs.surface)
                .border(1.5.dp, cs.outline, shape)
        ) {
            CompositionLocalProvider(LocalContentColor provides cs.onSurface) {
                content()
            }
        }
        return
    }

    val topCol = OotdLeatherTop
    val botCol = OotdLeatherBottom
    val pipingCol = OotdLeatherPiping
    val highlightCol = OotdLeatherHighlight
    val outerHairline = OotdHairline
    val shadowTint = if (darkTheme) Color.Black.copy(alpha = 0.50f) else Color(0xFF7D7261).copy(alpha = 0.18f)

    Box(
        modifier = modifier
            .shadow(
                elevation = elevation,
                shape = shape,
                ambientColor = shadowTint,
                spotColor = shadowTint
            )
            .clip(shape)
            .background(Brush.verticalGradient(listOf(topCol, botCol)))
            .drawWithContent {
                drawContent()

                val rPx = topCornerRadius.toPx().coerceAtMost(size.width * 0.45f)
                val stroke1 = 1.dp.toPx()

                // 顶部软包柔光内缘
                val topSheenPath = Path().apply {
                    addRoundRect(
                        RoundRect(
                            left = 0f,
                            top = 0f,
                            right = size.width,
                            bottom = size.height,
                            topLeftCornerRadius = CornerRadius(rPx, rPx),
                            topRightCornerRadius = CornerRadius(rPx, rPx),
                            bottomLeftCornerRadius = CornerRadius.Zero,
                            bottomRightCornerRadius = CornerRadius.Zero
                        )
                    )
                }
                drawPath(
                    path = topSheenPath,
                    brush = Brush.verticalGradient(
                        0.0f to highlightCol.copy(alpha = if (darkTheme) 0.16f else 0.88f),
                        0.12f to Color.Transparent
                    )
                )

                // 外缘顶弧描边
                val outerPath = Path().apply {
                    addRoundRect(
                        RoundRect(
                            left = stroke1 * 0.5f,
                            top = stroke1 * 0.5f,
                            right = size.width - stroke1 * 0.5f,
                            bottom = size.height + rPx,
                            topLeftCornerRadius = CornerRadius(rPx, rPx),
                            topRightCornerRadius = CornerRadius(rPx, rPx),
                            bottomLeftCornerRadius = CornerRadius.Zero,
                            bottomRightCornerRadius = CornerRadius.Zero
                        )
                    )
                }
                drawPath(
                    path = outerPath,
                    color = outerHairline,
                    style = Stroke(width = stroke1)
                )

                // 内嵌 1px 细压线滚边顶弧双框
                val inset = pipingInset.toPx()
                val innerR = (rPx - inset).coerceAtLeast(6.dp.toPx())
                val innerPath = Path().apply {
                    addRoundRect(
                        RoundRect(
                            left = inset,
                            top = inset,
                            right = (size.width - inset).coerceAtLeast(inset),
                            bottom = size.height + rPx,
                            topLeftCornerRadius = CornerRadius(innerR, innerR),
                            topRightCornerRadius = CornerRadius(innerR, innerR),
                            bottomLeftCornerRadius = CornerRadius.Zero,
                            bottomRightCornerRadius = CornerRadius.Zero
                        )
                    )
                }
                drawPath(
                    path = innerPath,
                    color = pipingCol.copy(alpha = if (darkTheme) 0.50f else 0.72f),
                    style = Stroke(width = 0.85.dp.toPx())
                )
            }
    ) {
        CompositionLocalProvider(LocalContentColor provides OotdInk) {
            content()
        }
    }
}
