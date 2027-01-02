package com.ootd.ai.ui.theme

import android.os.Build
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.dynamicDarkColorScheme
import androidx.compose.material3.dynamicLightColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.Density

/** WCAG 2.1 AAA 盲人/低视力超高对比度主题（纯黑底 × 亮暖黄 × 纯白高反差）。 */
private val HighContrastBlindColorScheme = darkColorScheme(
    primary = Color(0xFFFFD60A),
    onPrimary = Color(0xFF000000),
    primaryContainer = Color(0xFF2B2600),
    onPrimaryContainer = Color(0xFFFFEA75),
    secondary = Color(0xFF64D2FF),
    onSecondary = Color(0xFF000000),
    secondaryContainer = Color(0xFF002635),
    onSecondaryContainer = Color(0xFFB8ECFF),
    tertiary = Color(0xFF30D158),
    onTertiary = Color(0xFF000000),
    background = Color(0xFF000000),
    onBackground = Color(0xFFFFFFFF),
    surface = Color(0xFF101012),
    onSurface = Color(0xFFFFFFFF),
    surfaceVariant = Color(0xFF1C1C1F),
    onSurfaceVariant = Color(0xFFFFEA75),
    outline = Color(0xFFFFD60A),
    outlineVariant = Color(0xFFFFFFFF),
    error = Color(0xFFFF453A),
    onError = Color(0xFF000000),
    errorContainer = Color(0xFF3A0B08),
    onErrorContainer = Color(0xFFFFB4AB)
)

private val DarkColorScheme = darkColorScheme(
    primary = Color.White,
    onPrimary = OotdLightRaw.Ink,
    primaryContainer = Color(0xFF2A2C33),
    onPrimaryContainer = Color.White,
    secondary = Color(0xFFB2AEA6),
    onSecondary = OotdLightRaw.Ink,
    secondaryContainer = OotdStudioColors.GlassSurface,
    onSecondaryContainer = Color(0xFFF4F2EE),
    tertiary = OotdStudioColors.Cyan,
    onTertiary = Color(0xFF0A242B),
    background = Color(0xFF0E1117),
    onBackground = Color(0xFFF4F2EE),
    surface = Color(0xFF161B23),
    onSurface = Color(0xFFF4F2EE),
    surfaceVariant = Color(0xFF1F2632),
    onSurfaceVariant = Color(0xFFA6B0BD),
    outline = Color(0xFF2B3445),
    outlineVariant = Color(0xFF455269),
    error = OotdStudioColors.Coral,
    onError = Color(0xFF310B09)
)

private val LightColorScheme = lightColorScheme(
    primary = OotdLightRaw.DenimBlue,
    onPrimary = Color.White,
    primaryContainer = OotdLightRaw.DenimBlueSoft,
    onPrimaryContainer = OotdLightRaw.Ink,
    secondary = OotdLightRaw.InkMuted,
    onSecondary = Color.White,
    secondaryContainer = OotdLightRaw.Linen,
    onSecondaryContainer = OotdLightRaw.Ink,
    tertiary = OotdLightRaw.MistBlue,
    onTertiary = Color.White,
    tertiaryContainer = OotdLightRaw.PaleSkyBlue,
    onTertiaryContainer = OotdLightRaw.NavyDeep,
    background = OotdLightRaw.Alabaster,
    onBackground = OotdLightRaw.Ink,
    surface = OotdLightRaw.Paper,
    onSurface = OotdLightRaw.Ink,
    surfaceVariant = OotdLightRaw.Linen,
    onSurfaceVariant = OotdLightRaw.InkMuted,
    surfaceContainerLowest = OotdLightRaw.Paper,
    surfaceContainerLow = OotdLightRaw.Alabaster,
    surfaceContainer = OotdLightRaw.Paper,
    surfaceContainerHigh = OotdLightRaw.Paper,
    surfaceContainerHighest = OotdLightRaw.Paper,
    outline = OotdLightRaw.Hairline,
    outlineVariant = OotdLightRaw.HairlineStrong,
    error = OotdLightRaw.Rose,
    onError = Color.White,
    errorContainer = OotdLightRaw.RoseSoft,
    onErrorContainer = Color(0xFF5A1610)
)

@Composable
fun AndroidTheme(
    // 默认锁定画廊浅暖白主题，同时支持暗夜护眼与 WCAG AAA 盲人高对比模式 + 全局动态字号倍率
    darkTheme: Boolean = false,
    highContrast: Boolean = false,
    fontScaleMultiplier: Float = 1.0f,
    dynamicColor: Boolean = false,
    content: @Composable () -> Unit
) {
    val colorScheme = when {
        highContrast -> HighContrastBlindColorScheme
        dynamicColor && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S -> {
            val context = LocalContext.current
            if (darkTheme) dynamicDarkColorScheme(context) else dynamicLightColorScheme(context)
        }
        darkTheme -> DarkColorScheme
        else -> LightColorScheme
    }

    val ootdPalette = when {
        highContrast -> HighContrastBlindOotdPalette
        darkTheme -> DarkOotdPalette
        else -> LightOotdPalette
    }

    val baseDensity = LocalDensity.current
    val scaledDensity = Density(
        density = baseDensity.density,
        fontScale = (baseDensity.fontScale * fontScaleMultiplier).coerceIn(0.85f, 2.0f)
    )

    BoxWithConstraints(modifier = Modifier.fillMaxSize()) {
        val layoutMetrics = remember(maxWidth) { computeOotdLayoutMetrics(maxWidth) }
        CompositionLocalProvider(
            LocalDensity provides scaledDensity,
            LocalOotdPalette provides ootdPalette,
            LocalOotdLayoutMetrics provides layoutMetrics,
            LocalOotdDarkTheme provides (darkTheme || highContrast),
            LocalOotdHighContrast provides highContrast
        ) {
            MaterialTheme(
                colorScheme = colorScheme,
                typography = Typography,
                content = content
            )
        }
    }
}
