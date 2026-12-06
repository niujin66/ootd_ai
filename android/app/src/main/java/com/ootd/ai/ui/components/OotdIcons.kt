package com.ootd.ai.ui.components

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke

/** AI 星芒图标（用于搭配师入口与一键推荐按钮）。 */
@Composable
fun OotdSparkleIcon(
    tint: Color,
    modifier: Modifier = Modifier
) {
    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val cx = w * 0.44f
        val cy = h * 0.52f
        val r = minOf(w, h) * 0.34f
        val star = Path().apply {
            moveTo(cx, cy - r)
            quadraticTo(cx + r * 0.16f, cy - r * 0.16f, cx + r, cy)
            quadraticTo(cx + r * 0.16f, cy + r * 0.16f, cx, cy + r)
            quadraticTo(cx - r * 0.16f, cy + r * 0.16f, cx - r, cy)
            quadraticTo(cx - r * 0.16f, cy - r * 0.16f, cx, cy - r)
            close()
        }
        drawPath(star, color = tint)

        val sx = w * 0.80f
        val sy = h * 0.24f
        val sr = minOf(w, h) * 0.12f
        drawLine(tint, Offset(sx, sy - sr), Offset(sx, sy + sr), strokeWidth = w * 0.08f, cap = StrokeCap.Round)
        drawLine(tint, Offset(sx - sr, sy), Offset(sx + sr, sy), strokeWidth = w * 0.08f, cap = StrokeCap.Round)
    }
}

/** 极简衣架图标（用于衣橱 Tab 与单品卡片）。 */
@Composable
fun OotdHangerIcon(
    tint: Color,
    modifier: Modifier = Modifier
) {
    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val sw = minOf(w, h) * 0.085f
        val stroke = Stroke(width = sw, cap = StrokeCap.Round, join = StrokeJoin.Round)
        val hook = Path().apply {
            moveTo(w * 0.43f, h * 0.26f)
            cubicTo(w * 0.43f, h * 0.15f, w * 0.58f, h * 0.15f, w * 0.57f, h * 0.27f)
            cubicTo(w * 0.57f, h * 0.34f, w * 0.50f, h * 0.35f, w * 0.50f, h * 0.42f)
        }
        drawPath(hook, color = tint, style = stroke)

        val body = Path().apply {
            moveTo(w * 0.50f, h * 0.42f)
            lineTo(w * 0.12f, h * 0.72f)
            quadraticTo(w * 0.09f, h * 0.77f, w * 0.15f, h * 0.78f)
            lineTo(w * 0.85f, h * 0.78f)
            quadraticTo(w * 0.91f, h * 0.77f, w * 0.88f, h * 0.72f)
            close()
        }
        drawPath(body, color = tint, style = stroke)
    }
}

/** 书签收藏图标（用于搭配灵感集 Tab 与一键收藏按钮）。 */
@Composable
fun OotdBookmarkIcon(
    tint: Color,
    filled: Boolean = false,
    modifier: Modifier = Modifier
) {
    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val sw = minOf(w, h) * 0.085f
        val path = Path().apply {
            moveTo(w * 0.25f, h * 0.16f)
            lineTo(w * 0.75f, h * 0.16f)
            lineTo(w * 0.75f, h * 0.84f)
            lineTo(w * 0.50f, h * 0.67f)
            lineTo(w * 0.25f, h * 0.84f)
            close()
        }
        if (filled) {
            drawPath(path, color = tint)
        } else {
            drawPath(path, color = tint, style = Stroke(width = sw, cap = StrokeCap.Round, join = StrokeJoin.Round))
        }
    }
}

/** 灵感指南针 / 首页 Tab 图标。 */
@Composable
fun OotdCompassIcon(
    tint: Color,
    modifier: Modifier = Modifier
) {
    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val sw = minOf(w, h) * 0.085f
        drawCircle(
            color = tint,
            radius = minOf(w, h) * 0.36f,
            style = Stroke(width = sw)
        )
        val needle = Path().apply {
            moveTo(w * 0.63f, h * 0.37f)
            lineTo(w * 0.54f, h * 0.54f)
            lineTo(w * 0.37f, h * 0.63f)
            lineTo(w * 0.46f, h * 0.46f)
            close()
        }
        drawPath(needle, color = tint)
    }
}

/** 立体 3D 立方体图标（用于进入 3D 试衣间按钮）。 */
@Composable
fun OotdCube3DIcon(
    tint: Color,
    modifier: Modifier = Modifier
) {
    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val sw = minOf(w, h) * 0.085f
        val stroke = Stroke(width = sw, cap = StrokeCap.Round, join = StrokeJoin.Round)
        val hex = Path().apply {
            moveTo(w * 0.50f, h * 0.14f)
            lineTo(w * 0.83f, h * 0.33f)
            lineTo(w * 0.83f, h * 0.68f)
            lineTo(w * 0.50f, h * 0.86f)
            lineTo(w * 0.17f, h * 0.68f)
            lineTo(w * 0.17f, h * 0.33f)
            close()
        }
        drawPath(hex, color = tint, style = stroke)
        drawLine(tint, Offset(w * 0.17f, h * 0.33f), Offset(w * 0.50f, h * 0.51f), strokeWidth = sw, cap = StrokeCap.Round)
        drawLine(tint, Offset(w * 0.83f, h * 0.33f), Offset(w * 0.50f, h * 0.51f), strokeWidth = sw, cap = StrokeCap.Round)
        drawLine(tint, Offset(w * 0.50f, h * 0.51f), Offset(w * 0.50f, h * 0.86f), strokeWidth = sw, cap = StrokeCap.Round)
    }
}

/** 相机扫描取景框图标（用于 3D 采集引导入口）。 */
@Composable
fun OotdScanIcon(
    tint: Color,
    modifier: Modifier = Modifier
) {
    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val sw = minOf(w, h) * 0.085f
        val pad = w * 0.16f
        val seg = w * 0.22f
        // 四角取景框
        drawLine(tint, Offset(pad, pad + seg), Offset(pad, pad), sw, StrokeCap.Round)
        drawLine(tint, Offset(pad, pad), Offset(pad + seg, pad), sw, StrokeCap.Round)

        drawLine(tint, Offset(w - pad - seg, pad), Offset(w - pad, pad), sw, StrokeCap.Round)
        drawLine(tint, Offset(w - pad, pad), Offset(w - pad, pad + seg), sw, StrokeCap.Round)

        drawLine(tint, Offset(pad, h - pad - seg), Offset(pad, h - pad), sw, StrokeCap.Round)
        drawLine(tint, Offset(pad, h - pad), Offset(pad + seg, h - pad), sw, StrokeCap.Round)

        drawLine(tint, Offset(w - pad - seg, h - pad), Offset(w - pad, h - pad), sw, StrokeCap.Round)
        drawLine(tint, Offset(w - pad, h - pad - seg), Offset(w - pad, h - pad), sw, StrokeCap.Round)

        // 中央扫描线 + 人像圆点
        drawCircle(tint, radius = minOf(w, h) * 0.13f, style = Stroke(width = sw))
    }
}

/** 向上/向下折叠指示箭头。 */
@Composable
fun OotdChevronIcon(
    tint: Color,
    pointDown: Boolean,
    modifier: Modifier = Modifier
) {
    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val sw = minOf(w, h) * 0.10f
        val yEdge = if (pointDown) h * 0.36f else h * 0.64f
        val yTip = if (pointDown) h * 0.66f else h * 0.34f
        val path = Path().apply {
            moveTo(w * 0.22f, yEdge)
            lineTo(w * 0.50f, yTip)
            lineTo(w * 0.78f, yEdge)
        }
        drawPath(path, color = tint, style = Stroke(width = sw, cap = StrokeCap.Round, join = StrokeJoin.Round))
    }
}

/** 带微斜纹布料质感的渐变色卡，用于衣橱单品卡和穿搭色标。 */
@Composable
fun FabricSwatchCanvas(
    primaryColor: Color,
    secondaryColor: Color,
    hasWeavePattern: Boolean,
    modifier: Modifier = Modifier
) {
    Box(
        modifier = modifier.background(
            Brush.linearGradient(
                colors = listOf(primaryColor, secondaryColor)
            )
        )
    ) {
        Canvas(modifier = Modifier.matchParentSize()) {
            if (hasWeavePattern) {
                val step = 12f
                val lineColor = Color.White.copy(alpha = 0.08f)
                var x = -size.height
                while (x < size.width + size.height) {
                    drawLine(
                        color = lineColor,
                        start = Offset(x, 0f),
                        end = Offset(x + size.height * 0.65f, size.height),
                        strokeWidth = 1.4f
                    )
                    x += step
                }
            }
            // 顶部细微高光织边
            drawRoundRect(
                color = Color.White.copy(alpha = 0.12f),
                topLeft = Offset(0f, 0f),
                size = Size(size.width, 2f),
                cornerRadius = CornerRadius(2f, 2f)
            )
        }
    }
}
