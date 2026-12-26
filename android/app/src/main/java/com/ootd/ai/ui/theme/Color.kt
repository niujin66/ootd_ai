package com.ootd.ai.ui.theme

import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color

/**
 * 衣序三态语义色板（默认画廊暖白 / 暗夜曜石 / WCAG 2.1 AAA 盲人高对比纯黑×亮黄）。
 * 所有页面的 Ootd* 色彩令牌均通过 LocalOotdPalette 动态解析，确保开启盲人模式或暗夜模式时，
 * 灵感首页、发现商城、衣橱、搭配、试衣间、衣架展厅与我的页 100% 同步变色。
 */
@Immutable
data class OotdPalette(
    val alabaster: Color,
    val paper: Color,
    val linen: Color,
    val linenStrong: Color,
    val hairline: Color,
    val hairlineStrong: Color,
    val ink: Color,
    val onInk: Color,
    val inkMuted: Color,
    val inkSubtle: Color,
    val navy: Color,
    val navyDeep: Color,
    val accentIndigo: Color,
    val accentIndigoSoft: Color,
    val garmentWellDark: Color,
    val garmentWellLight: Color,
    val champagne: Color,
    val champagneSoft: Color,
    val jade: Color,
    val jadeSoft: Color,
    val rose: Color,
    val roseSoft: Color
)

/** 静态亮色基础值（供 Theme.kt 构建 LightColorScheme 及非 Composable 场景引用）。 */
object OotdLightRaw {
    val Alabaster = Color(0xFFFCFBF8)
    val Paper = Color(0xFFFFFFFF)
    val Linen = Color(0xFFF2F0EB)
    val LinenStrong = Color(0xFFEAE6DE)
    val Hairline = Color(0xFFE6E3DC)
    val HairlineStrong = Color(0xFFCFCAC0)

    val Ink = Color(0xFF1B2026)
    val OnInk = Color(0xFFFFFFFF)
    val InkMuted = Color(0xFF5E5C57)
    val InkSubtle = Color(0xFF938F86)

    val Navy = Color(0xFF1B2026)
    val NavyDeep = Color(0xFF23252A)
    val AccentIndigo = Color(0xFF244B7A)
    val AccentIndigoSoft = Color(0xFFEFF2F5)
    val GarmentWellDark = Color(0xFFF1EFEB)
    val GarmentWellLight = Color(0xFFE3E5E6)
    val Champagne = Color(0xFF5E5C57)
    val ChampagneSoft = Color(0xFFF2F0EB)
    val Jade = Color(0xFF1F7A4D)
    val JadeSoft = Color(0xFFE3F2EA)
    val Rose = Color(0xFFB83A2D)
    val RoseSoft = Color(0xFFFBEAE8)
}

val LightOotdPalette = OotdPalette(
    alabaster = OotdLightRaw.Alabaster,
    paper = OotdLightRaw.Paper,
    linen = OotdLightRaw.Linen,
    linenStrong = OotdLightRaw.LinenStrong,
    hairline = OotdLightRaw.Hairline,
    hairlineStrong = OotdLightRaw.HairlineStrong,
    ink = OotdLightRaw.Ink,
    onInk = OotdLightRaw.OnInk,
    inkMuted = OotdLightRaw.InkMuted,
    inkSubtle = OotdLightRaw.InkSubtle,
    navy = OotdLightRaw.Navy,
    navyDeep = OotdLightRaw.NavyDeep,
    accentIndigo = OotdLightRaw.AccentIndigo,
    accentIndigoSoft = OotdLightRaw.AccentIndigoSoft,
    garmentWellDark = OotdLightRaw.GarmentWellDark,
    garmentWellLight = OotdLightRaw.GarmentWellLight,
    champagne = OotdLightRaw.Champagne,
    champagneSoft = OotdLightRaw.ChampagneSoft,
    jade = OotdLightRaw.Jade,
    jadeSoft = OotdLightRaw.JadeSoft,
    rose = OotdLightRaw.Rose,
    roseSoft = OotdLightRaw.RoseSoft
)

val DarkOotdPalette = OotdPalette(
    alabaster = Color(0xFF0E1117),
    paper = Color(0xFF161B23),
    linen = Color(0xFF1F2632),
    linenStrong = Color(0xFF2A3343),
    hairline = Color(0xFF2B3445),
    hairlineStrong = Color(0xFF455269),
    ink = Color(0xFFF3F1EC),
    onInk = Color(0xFF0E1117),
    inkMuted = Color(0xFFA6B0BD),
    inkSubtle = Color(0xFF7B8594),
    navy = Color(0xFFEBEFF5),
    navyDeep = Color(0xFFF3F1EC),
    accentIndigo = Color(0xFF7CC2EC),
    accentIndigoSoft = Color(0xFF1C2E42),
    garmentWellDark = Color(0xFF242A35),
    garmentWellLight = Color(0xFF313947),
    champagne = Color(0xFFCBBFAF),
    champagneSoft = Color(0xFF25211C),
    jade = Color(0xFF4ADE80),
    jadeSoft = Color(0xFF132D1E),
    rose = Color(0xFFFF8A80),
    roseSoft = Color(0xFF391A1A)
)

/** WCAG 2.1 AAA 盲人 / 低视力超高对比度语义色板（纯黑底 × 纯白主文 × 亮暖黄强轮廓与主操作）。 */
val HighContrastBlindOotdPalette = OotdPalette(
    alabaster = Color(0xFF000000),
    paper = Color(0xFF0E0E12),
    linen = Color(0xFF1A1A20),
    linenStrong = Color(0xFF26262F),
    hairline = Color(0xFFFFD60A),
    hairlineStrong = Color(0xFFFFFFFF),
    ink = Color(0xFFFFFFFF),
    onInk = Color(0xFF000000),
    inkMuted = Color(0xFFFFEA75),
    inkSubtle = Color(0xFFFFE066),
    navy = Color(0xFFFFD60A),
    navyDeep = Color(0xFFFFFFFF),
    accentIndigo = Color(0xFFFFD60A),
    accentIndigoSoft = Color(0xFF2B2600),
    garmentWellDark = Color(0xFF18181F),
    garmentWellLight = Color(0xFF24242E),
    champagne = Color(0xFFFFEA75),
    champagneSoft = Color(0xFF2B2600),
    jade = Color(0xFF30D158),
    jadeSoft = Color(0xFF0D2D15),
    rose = Color(0xFFFF453A),
    roseSoft = Color(0xFF3A0B08)
)

val LocalOotdPalette = staticCompositionLocalOf { LightOotdPalette }

// 动态主题语义令牌（全 App 零硬编码，随画廊暖白 / 暗夜 / 盲人高对比自动切换）
val OotdAlabaster: Color @Composable get() = LocalOotdPalette.current.alabaster
val OotdPaper: Color @Composable get() = LocalOotdPalette.current.paper
val OotdLinen: Color @Composable get() = LocalOotdPalette.current.linen
val OotdLinenStrong: Color @Composable get() = LocalOotdPalette.current.linenStrong
val OotdHairline: Color @Composable get() = LocalOotdPalette.current.hairline
val OotdHairlineStrong: Color @Composable get() = LocalOotdPalette.current.hairlineStrong

val OotdInk: Color @Composable get() = LocalOotdPalette.current.ink
val OotdOnInk: Color @Composable get() = LocalOotdPalette.current.onInk
val OotdInkMuted: Color @Composable get() = LocalOotdPalette.current.inkMuted
val OotdInkSubtle: Color @Composable get() = LocalOotdPalette.current.inkSubtle

val OotdNavy: Color @Composable get() = LocalOotdPalette.current.navy
val OotdNavyDeep: Color @Composable get() = LocalOotdPalette.current.navyDeep
val OotdAccentIndigo: Color @Composable get() = LocalOotdPalette.current.accentIndigo
val OotdAccentIndigoSoft: Color @Composable get() = LocalOotdPalette.current.accentIndigoSoft
val OotdGarmentWellDark: Color @Composable get() = LocalOotdPalette.current.garmentWellDark
val OotdGarmentWellLight: Color @Composable get() = LocalOotdPalette.current.garmentWellLight
val OotdChampagne: Color @Composable get() = LocalOotdPalette.current.champagne
val OotdChampagneSoft: Color @Composable get() = LocalOotdPalette.current.champagneSoft
val OotdJade: Color @Composable get() = LocalOotdPalette.current.jade
val OotdJadeSoft: Color @Composable get() = LocalOotdPalette.current.jadeSoft
val OotdRose: Color @Composable get() = LocalOotdPalette.current.rose
val OotdRoseSoft: Color @Composable get() = LocalOotdPalette.current.roseSoft

/** 3D 试衣工作室三档影棚光影令牌（默认画廊暖白 / 雾面冷灰 / 暗调画廊）。 */
object OotdStudioColors {
    val GalleryTop = Color(0xFFFAF9F6)
    val GalleryBottom = Color(0xFFEAE5DC)

    val MistTop = Color(0xFFF1F3F6)
    val MistBottom = Color(0xFFDFE3E9)

    val ObsidianTop = Color(0xFF23252A)
    val ObsidianBottom = Color(0xFF101114)

    val BgTop = ObsidianTop
    val BgMid = Color(0xFF181A1F)
    val BgBottom = ObsidianBottom

    val GlassCard = Color(0xFF18191E)
    val GlassSurface = Color(0xFF23252C)
    val Hairline = Color(0x24FFFFFF)
    val HairlineStrong = Color(0x47FFFFFF)

    val Gold = Color(0xFFDBA46B)
    val GoldInk = Color(0xFF1B150E)
    val Cyan = Color(0xFF8EE3EF)
    val Jade = Color(0xFF4ADE80)
    val Amber = Color(0xFFFFD166)
    val Coral = Color(0xFFFF8A80)
}
