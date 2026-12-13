package com.ootd.ai.ui.theme

import android.os.Build
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.dynamicDarkColorScheme
import androidx.compose.material3.dynamicLightColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext

private val DarkColorScheme = darkColorScheme(
    primary = Color.White,
    onPrimary = OotdInk,
    primaryContainer = Color(0xFF2A2C33),
    onPrimaryContainer = Color.White,
    secondary = Color(0xFFB2AEA6),
    onSecondary = OotdInk,
    secondaryContainer = OotdStudioColors.GlassSurface,
    onSecondaryContainer = Color(0xFFF4F2EE),
    tertiary = OotdStudioColors.Cyan,
    onTertiary = Color(0xFF0A242B),
    background = OotdStudioColors.ObsidianBottom,
    onBackground = Color(0xFFF4F2EE),
    surface = OotdStudioColors.GlassCard,
    onSurface = Color(0xFFF4F2EE),
    surfaceVariant = OotdStudioColors.GlassSurface,
    onSurfaceVariant = Color(0xFFB2AEA6),
    outline = OotdStudioColors.Hairline,
    outlineVariant = OotdStudioColors.HairlineStrong,
    error = OotdStudioColors.Coral,
    onError = Color(0xFF310B09)
)

private val LightColorScheme = lightColorScheme(
    primary = OotdInk,
    onPrimary = Color.White,
    primaryContainer = OotdLinen,
    onPrimaryContainer = OotdInk,
    secondary = OotdInkMuted,
    onSecondary = Color.White,
    secondaryContainer = OotdLinen,
    onSecondaryContainer = OotdInk,
    tertiary = OotdJade,
    onTertiary = Color.White,
    tertiaryContainer = OotdJadeSoft,
    onTertiaryContainer = Color(0xFF0F3D27),
    background = OotdAlabaster,
    onBackground = OotdInk,
    surface = OotdPaper,
    onSurface = OotdInk,
    surfaceVariant = OotdLinen,
    onSurfaceVariant = OotdInkMuted,
    surfaceContainerLowest = OotdPaper,
    surfaceContainerLow = OotdAlabaster,
    surfaceContainer = OotdPaper,
    surfaceContainerHigh = OotdPaper,
    surfaceContainerHighest = OotdPaper,
    outline = OotdHairline,
    outlineVariant = OotdHairlineStrong,
    error = OotdRose,
    onError = Color.White,
    errorContainer = OotdRoseSoft,
    onErrorContainer = Color(0xFF5A1610)
)

@Composable
fun AndroidTheme(
    // 默认锁定画廊浅暖白主题，保证与 Web 工作室视觉语言完全统一
    darkTheme: Boolean = false,
    dynamicColor: Boolean = false,
    content: @Composable () -> Unit
) {
    val colorScheme = when {
        dynamicColor && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S -> {
            val context = LocalContext.current
            if (darkTheme) dynamicDarkColorScheme(context) else dynamicLightColorScheme(context)
        }

        darkTheme -> DarkColorScheme
        else -> LightColorScheme
    }

    MaterialTheme(
        colorScheme = colorScheme,
        typography = Typography,
        content = content
    )
}
