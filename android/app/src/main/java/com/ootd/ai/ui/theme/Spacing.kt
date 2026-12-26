package com.ootd.ai.ui.theme

import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

/**
 * 衣序全端统一空间令牌（Fluent 2 4dp 阶梯底座 + Atlassian 小/中/大三档语义管理）。
 * 约定：所有新写与重构页面统一使用此令牌与 Arrangement.spacedBy(...)，杜绝散装手写数字。
 */
object OotdSpacing {
    val Space0: Dp = 0.dp
    val Space025: Dp = 2.dp   // 图标/文字光学微调（Optical Adjustment）
    val Space050: Dp = 4.dp   // 极紧密组件内距
    val Space075: Dp = 6.dp   // 图标与文字标准间距
    val Space100: Dp = 8.dp   // 小间距：胶囊按钮组、徽章、紧凑元素
    val Space150: Dp = 12.dp  // 中间距下限：卡片网格沟槽、次级分组
    val Space200: Dp = 16.dp  // 中间距标准：卡片内边距、窄屏页边距
    val Space250: Dp = 20.dp  // 标准手机左右安全页边距
    val Space300: Dp = 24.dp  // 中间距上限：模块分隔、平板页边距
    val Space400: Dp = 32.dp  // 大间距：宽屏左右安全页边距、章节呼吸留白
    val Space500: Dp = 40.dp
    val Space600: Dp = 48.dp
    val Space800: Dp = 64.dp

    // 常用语义别名
    val IconTextGap: Dp = Space075
    val ChipGap: Dp = Space100
    val GridGutter: Dp = Space150
    val CardPadding: Dp = Space200
    val SectionGap: Dp = Space250
}

/** 统一圆角令牌（与品牌“圆润、轻盈、有秩序”视觉语言对齐）。 */
object OotdRadius {
    val Small: Dp = 10.dp
    val Medium: Dp = 14.dp
    val Large: Dp = 20.dp
    val Dock: Dp = 28.dp
    val Pill: Dp = 999.dp
}

/** 触控热区标准（严格遵循 Android M3 / Apple HIG 最小 48dp 无障碍热区）。 */
object OotdTouchTarget {
    val Min: Dp = 48.dp
    val CompactButton: Dp = 42.dp
}

/** Material Design 3 窗口宽度断点分级。 */
enum class OotdWindowWidthClass {
    /** < 600dp：主流手机竖屏 */
    COMPACT,
    /** 600–839dp：折叠屏展开 / 小平板 */
    MEDIUM,
    /** >= 840dp：平板横屏 / 投屏大屏演示 */
    EXPANDED
}

@Immutable
data class OotdLayoutMetrics(
    val widthClass: OotdWindowWidthClass = OotdWindowWidthClass.COMPACT,
    val screenMargin: Dp = OotdSpacing.Space250,
    val wardrobeColumns: Int = 2,
    val useNavigationRail: Boolean = false,
    val useDualPane: Boolean = false
)

fun computeOotdLayoutMetrics(maxWidth: Dp): OotdLayoutMetrics = when {
    maxWidth >= 840.dp -> OotdLayoutMetrics(
        widthClass = OotdWindowWidthClass.EXPANDED,
        screenMargin = OotdSpacing.Space400,
        wardrobeColumns = 4,
        useNavigationRail = true,
        useDualPane = true
    )
    maxWidth >= 600.dp -> OotdLayoutMetrics(
        widthClass = OotdWindowWidthClass.MEDIUM,
        screenMargin = OotdSpacing.Space300,
        wardrobeColumns = 3,
        useNavigationRail = true,
        useDualPane = true
    )
    else -> OotdLayoutMetrics(
        widthClass = OotdWindowWidthClass.COMPACT,
        screenMargin = if (maxWidth < 340.dp) OotdSpacing.Space200 else OotdSpacing.Space250,
        wardrobeColumns = 2,
        useNavigationRail = false,
        useDualPane = false
    )
}

val LocalOotdLayoutMetrics = staticCompositionLocalOf { OotdLayoutMetrics() }
val LocalOotdDarkTheme = staticCompositionLocalOf { false }
val LocalOotdHighContrast = staticCompositionLocalOf { false }
/** 底部悬浮液态玻璃导航坞的内边距留白（内容可滚动穿透玻璃下方折射，仅在列表末尾补齐防遮挡）。 */
val LocalOotdBottomDockInset = staticCompositionLocalOf { 0.dp }
