package com.ootd.ai.ui.theme

import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color

/**
 * 衣序 V2「浅瓷暖白 × 北欧原木画廊风」三态语义色板：
 * 默认浅瓷暖白画廊 / 暗夜曜石 / WCAG 2.1 AAA 盲人高对比纯黑×亮黄。
 * 所有页面的 Ootd* 色彩令牌均通过 LocalOotdPalette 动态解析，确保开启盲人模式或暗夜模式时全端 100% 同步变色。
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
    val mistBlue: Color,
    val paleSkyBlue: Color,
    val warmPeach: Color,
    val oakLight: Color,
    val oakMid: Color,
    val oakDeep: Color,
    val pleatButterLight: Color,
    val pleatButterMid: Color,
    val pleatButterShadow: Color,
    val leatherTop: Color,
    val leatherBottom: Color,
    val leatherPiping: Color,
    val leatherHighlight: Color,
    val garmentWellDark: Color,
    val garmentWellLight: Color,
    val champagne: Color,
    val champagneSoft: Color,
    val jade: Color,
    val jadeSoft: Color,
    val rose: Color,
    val roseSoft: Color
)

/** 静态亮色基础值（V2 浅瓷暖白 #FDFCFB × 纯白纸感 × 深牛仔蓝 × 雾蓝/浅粉蓝 × 北欧浅橡木 × 淡黄折页）。 */
object OotdLightRaw {
    val Alabaster = Color(0xFFFDFCFB)
    val AlabasterSoft = Color(0xFFFAF9F7)
    val Paper = Color(0xFFFFFFFF)
    val Linen = Color(0xFFF6F5F2)
    val LinenStrong = Color(0xFFECEAE4)
    val Hairline = Color(0xFFECEAE4)
    val HairlineStrong = Color(0xFFDDD9D0)

    val Ink = Color(0xFF1B2026)
    val OnInk = Color(0xFFFFFFFF)
    val InkMuted = Color(0xFF5A636E)
    val InkSubtle = Color(0xFF646C76)

    // 卡片与抽屉纯净瓷暖白底托语义令牌
    val LeatherTop = Color(0xFFFFFFFF)
    val LeatherBottom = Color(0xFFFAF9F7)
    val LeatherPiping = Color(0xFFECEAE4)
    val LeatherHighlight = Color(0xFFFFFFFF)

    // 主强调色统一深牛仔蓝 #2F5D8A（主 CTA、选中胶囊、Dock 激活态）
    val DenimBlue = Color(0xFF2F5D8A)
    val DenimBlueSoft = Color(0xFFEEF4FA)
    val Navy = DenimBlue
    val NavyDeep = Color(0xFF1F3E5E)
    val AccentIndigo = DenimBlue
    val AccentIndigoSoft = DenimBlueSoft

    // 北欧画廊点缀色（雾蓝 #7FB8D9、浅粉蓝 #CFEFFF、暖桃微圆点≤5%、浅橡木圆台/衣杆、淡黄折页屏风）
    val MistBlue = Color(0xFF7FB8D9)
    val PaleSkyBlue = Color(0xFFCFEFFF)
    val WarmPeach = Color(0xFFF6D8C2)
    val OakLight = Color(0xFFEDD6B8)
    val OakMid = Color(0xFFE3C198)
    val OakDeep = Color(0xFFD4AD7E)
    val PleatButterLight = Color(0xFFF4E9C8)
    val PleatButterMid = Color(0xFFEDE0B6)
    val PleatButterShadow = Color(0xFFDCC791)

    val GarmentWellDark = Color(0xFFF6F5F2)
    val GarmentWellLight = Color(0xFFF0EEEA)
    val Champagne = Color(0xFF6B737E)
    val ChampagneSoft = Color(0xFFF6F5F2)
    val Jade = Color(0xFF227A58)
    val JadeSoft = Color(0xFFE5F4EE)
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
    mistBlue = OotdLightRaw.MistBlue,
    paleSkyBlue = OotdLightRaw.PaleSkyBlue,
    warmPeach = OotdLightRaw.WarmPeach,
    oakLight = OotdLightRaw.OakLight,
    oakMid = OotdLightRaw.OakMid,
    oakDeep = OotdLightRaw.OakDeep,
    pleatButterLight = OotdLightRaw.PleatButterLight,
    pleatButterMid = OotdLightRaw.PleatButterMid,
    pleatButterShadow = OotdLightRaw.PleatButterShadow,
    leatherTop = OotdLightRaw.LeatherTop,
    leatherBottom = OotdLightRaw.LeatherBottom,
    leatherPiping = OotdLightRaw.LeatherPiping,
    leatherHighlight = OotdLightRaw.LeatherHighlight,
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
    navy = Color(0xFF7FB8D9),
    navyDeep = Color(0xFFEBEFF5),
    accentIndigo = Color(0xFF7FB8D9),
    accentIndigoSoft = Color(0xFF1C2E42),
    mistBlue = Color(0xFF7FB8D9),
    paleSkyBlue = Color(0xFF1F394D),
    warmPeach = Color(0xFFE8B898),
    oakLight = Color(0xFF8C7254),
    oakMid = Color(0xFF6F5940),
    oakDeep = Color(0xFF52402C),
    pleatButterLight = Color(0xFF3A3528),
    pleatButterMid = Color(0xFF2F2B21),
    pleatButterShadow = Color(0xFF232018),
    leatherTop = Color(0xFF1C222D),
    leatherBottom = Color(0xFF141922),
    leatherPiping = Color(0xFF313B4C),
    leatherHighlight = Color(0xFF3A465C),
    garmentWellDark = Color(0xFF202631),
    garmentWellLight = Color(0xFF2B3342),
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
    mistBlue = Color(0xFF64D2FF),
    paleSkyBlue = Color(0xFF002635),
    warmPeach = Color(0xFFFFD60A),
    oakLight = Color(0xFFFFD60A),
    oakMid = Color(0xFFE6BE00),
    oakDeep = Color(0xFFB89600),
    pleatButterLight = Color(0xFF1C1C22),
    pleatButterMid = Color(0xFF121216),
    pleatButterShadow = Color(0xFF08080A),
    leatherTop = Color(0xFF0E0E12),
    leatherBottom = Color(0xFF0E0E12),
    leatherPiping = Color(0xFFFFD60A),
    leatherHighlight = Color(0xFFFFD60A),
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

// 动态主题语义令牌（全 App 零硬编码，随 V2 浅暖白画廊 / 暗夜 / 盲人高对比自动切换）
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
val OotdMistBlue: Color @Composable get() = LocalOotdPalette.current.mistBlue
val OotdPaleSkyBlue: Color @Composable get() = LocalOotdPalette.current.paleSkyBlue
val OotdWarmPeach: Color @Composable get() = LocalOotdPalette.current.warmPeach
val OotdOakLight: Color @Composable get() = LocalOotdPalette.current.oakLight
val OotdOakMid: Color @Composable get() = LocalOotdPalette.current.oakMid
val OotdOakDeep: Color @Composable get() = LocalOotdPalette.current.oakDeep
val OotdPleatButterLight: Color @Composable get() = LocalOotdPalette.current.pleatButterLight
val OotdPleatButterMid: Color @Composable get() = LocalOotdPalette.current.pleatButterMid
val OotdPleatButterShadow: Color @Composable get() = LocalOotdPalette.current.pleatButterShadow
val OotdLeatherTop: Color @Composable get() = LocalOotdPalette.current.leatherTop
val OotdLeatherBottom: Color @Composable get() = LocalOotdPalette.current.leatherBottom
val OotdLeatherPiping: Color @Composable get() = LocalOotdPalette.current.leatherPiping
val OotdLeatherHighlight: Color @Composable get() = LocalOotdPalette.current.leatherHighlight

val OotdGarmentWellDark: Color @Composable get() = LocalOotdPalette.current.garmentWellDark
val OotdGarmentWellLight: Color @Composable get() = LocalOotdPalette.current.garmentWellLight
val OotdChampagne: Color @Composable get() = LocalOotdPalette.current.champagne
val OotdChampagneSoft: Color @Composable get() = LocalOotdPalette.current.champagneSoft
val OotdJade: Color @Composable get() = LocalOotdPalette.current.jade
val OotdJadeSoft: Color @Composable get() = LocalOotdPalette.current.jadeSoft
val OotdRose: Color @Composable get() = LocalOotdPalette.current.rose
val OotdRoseSoft: Color @Composable get() = LocalOotdPalette.current.roseSoft

/** 3D 试衣工作室三档影棚光影令牌（默认 V2 浅暖白大理石画廊 / 雾面冷灰 / 暗调画廊）。 */
object OotdStudioColors {
    val GalleryTop = Color(0xFFFDFCFB)
    val GalleryBottom = Color(0xFFF6F5F2)

    val MistTop = Color(0xFFF1F4F8)
    val MistBottom = Color(0xFFE3E8EF)

    val ObsidianTop = Color(0xFF23262D)
    val ObsidianBottom = Color(0xFF101217)

    val BgTop = ObsidianTop
    val BgMid = Color(0xFF181A1F)
    val BgBottom = ObsidianBottom

    val GlassCard = Color(0xFF18191E)
    val GlassSurface = Color(0xFF23252C)
    val Hairline = Color(0x24FFFFFF)
    val HairlineStrong = Color(0x47FFFFFF)

    val Gold = Color(0xFFDBA46B)
    val GoldInk = Color(0xFF1B150E)
    val Cyan = Color(0xFF7FB8D9)
    val Jade = Color(0xFF4ADE80)
    val Amber = Color(0xFFFFD166)
    val Coral = Color(0xFFFF8A80)
}
