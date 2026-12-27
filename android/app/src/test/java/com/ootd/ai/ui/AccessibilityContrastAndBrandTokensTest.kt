package com.ootd.ai.ui

import androidx.compose.ui.graphics.Color
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdAccentIndigoSoft
import com.ootd.ai.ui.theme.OotdAlabaster
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdInkSubtle
import com.ootd.ai.ui.theme.OotdJade
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRose
import com.ootd.ai.ui.theme.OotdStudioColors
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow

/**
 * B-4 品牌色与 WCAG 2.1 AA 对比度自动化门禁：
 * - 浅暖白画廊体系与暗调画廊体系的正文/标签/状态色均须满足 >= 4.5:1。
 */
class AccessibilityContrastAndBrandTokensTest {

    private fun linearize(channel: Float): Double {
        val c = channel.toDouble()
        return if (c <= 0.04045) c / 12.92 else ((c + 0.055) / 1.055).pow(2.4)
    }

    private fun relativeLuminance(color: Color): Double =
        0.2126 * linearize(color.red) +
            0.7152 * linearize(color.green) +
            0.0722 * linearize(color.blue)

    private fun contrastRatio(fg: Color, bg: Color): Double {
        val l1 = relativeLuminance(fg)
        val l2 = relativeLuminance(bg)
        return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)
    }

    private fun assertAa(name: String, fg: Color, bg: Color, minRatio: Double = 4.5) {
        val ratio = contrastRatio(fg, bg)
        assertTrue(
            "$name 对比度不足：${String.format("%.2f", ratio)}:1 < ${minRatio}:1",
            ratio >= minRatio
        )
    }

    @Test
    fun lightBrandPaletteMeetsWcagAa() {
        assertAa("OotdInk on OotdPaper", OotdInk, OotdPaper)
        assertAa("OotdInkMuted on OotdPaper", OotdInkMuted, OotdPaper)
        assertAa("OotdInkSubtle on OotdPaper", OotdInkSubtle, OotdPaper)
        assertAa("OotdInkSubtle on OotdAlabaster", OotdInkSubtle, OotdAlabaster)
        assertAa("OotdAccentIndigo on OotdPaper", OotdAccentIndigo, OotdPaper)
        assertAa("OotdAccentIndigo on OotdAccentIndigoSoft", OotdAccentIndigo, OotdAccentIndigoSoft)
        assertAa("OotdRose on OotdPaper", OotdRose, OotdPaper)
        assertAa("OotdJade on OotdPaper", OotdJade, OotdPaper)
        assertAa("Store favorite gold on OotdPaper", Color(0xFF9A5B00), OotdPaper)
    }

    @Test
    fun darkStagePaletteMeetsWcagAa() {
        val darkInk = Color(0xFFF4F2EE)
        val darkMuted = Color(0xFFB2AEA6)
        val darkAccentBg = Color(0xFF1F3347)
        val darkBannerBg = Color(0xFF1E293B)
        val darkBannerFg = Color(0xFFE6F0FA)
        val darkErrorBg = Color(0xFF3F1616)
        val darkErrorFg = Color(0xFFFECACA)

        assertAa("darkInk on GlassCard", darkInk, OotdStudioColors.GlassCard)
        assertAa("darkInk on GlassSurface", darkInk, OotdStudioColors.GlassSurface)
        assertAa("darkMuted on GlassCard", darkMuted, OotdStudioColors.GlassCard)
        assertAa("darkMuted on GlassSurface", darkMuted, OotdStudioColors.GlassSurface)
        assertAa("Cyan on GlassCard", OotdStudioColors.Cyan, OotdStudioColors.GlassCard)
        assertAa("Cyan on GlassSurface", OotdStudioColors.Cyan, OotdStudioColors.GlassSurface)
        assertAa("Cyan on darkAccentBg", OotdStudioColors.Cyan, darkAccentBg)
        assertAa("darkBannerFg on darkBannerBg", darkBannerFg, darkBannerBg)
        assertAa("darkErrorFg on darkErrorBg", darkErrorFg, darkErrorBg)
    }

    @Test
    fun stageLightingLuminanceOrderIsGalleryMistObsidian() {
        val galleryL = relativeLuminance(OotdStudioColors.GalleryTop)
        val mistL = relativeLuminance(OotdStudioColors.MistTop)
        val obsidianL = relativeLuminance(OotdStudioColors.ObsidianTop)
        assertTrue("柔光暖白亮度应高于雾面冷灰", galleryL > mistL)
        assertTrue("雾面冷灰亮度应明显高于暗调画廊", mistL > obsidianL)
    }
}
