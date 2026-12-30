package com.ootd.ai.ui.spatial

import com.ootd.ai.ui.LayeredOutfitSelection
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Step 3「出门」气象光影、昼夜温差穿脱时间轴、轻量 A/B 对比与盲人语音播报纯 Kotlin 单元测试。
 */
class GoOutWeatherAndCompareTest {

    @Test
    fun `warm sensitivity thresholds strictly mirror server weather_py`() {
        assertEquals(22.0f, GoOutWeatherEngine.outerwearThresholdC(WarmSensitivity.COLD), 1e-4f)
        assertEquals(18.0f, GoOutWeatherEngine.outerwearThresholdC(WarmSensitivity.NORMAL), 1e-4f)
        assertEquals(15.0f, GoOutWeatherEngine.outerwearThresholdC(WarmSensitivity.HOT), 1e-4f)

        // 20°C 晴日：怕冷穿外套、正常与怕热单穿
        assertTrue(GoOutWeatherEngine.shouldWearOuterwear(20f, WarmSensitivity.COLD, WeatherMood.SUNNY))
        assertFalse(GoOutWeatherEngine.shouldWearOuterwear(20f, WarmSensitivity.NORMAL, WeatherMood.SUNNY))
        assertFalse(GoOutWeatherEngine.shouldWearOuterwear(20f, WarmSensitivity.HOT, WeatherMood.SUNNY))

        // 16°C 晴日：怕冷与正常穿外套、怕热单穿
        assertTrue(GoOutWeatherEngine.shouldWearOuterwear(16f, WarmSensitivity.COLD, WeatherMood.SUNNY))
        assertTrue(GoOutWeatherEngine.shouldWearOuterwear(16f, WarmSensitivity.NORMAL, WeatherMood.SUNNY))
        assertFalse(GoOutWeatherEngine.shouldWearOuterwear(16f, WarmSensitivity.HOT, WeatherMood.SUNNY))

        // 阴雨态 19.5°C（正常体感）：考虑雨湿偏凉，阈值宽容 +2.5°C 仍建议穿外套
        assertTrue(GoOutWeatherEngine.shouldWearOuterwear(19.5f, WarmSensitivity.NORMAL, WeatherMood.RAINY))
    }

    @Test
    fun `diurnal timeline smoothly interpolates 08_00 to 14_00 to 21_00 and toggles outerwear`() {
        val morning = GoOutWeatherEngine.evaluateTimeline(0f, WeatherMood.SUNNY, WarmSensitivity.NORMAL)
        assertEquals("08:00", morning.timeLabel)
        assertEquals(WeatherMood.SUNNY.minTempC, morning.tempC, 0.05f)
        assertTrue("早间 13°C 应自动叠穿外套", morning.shouldWearOuterwear)

        val noon = GoOutWeatherEngine.evaluateTimeline(0.5f, WeatherMood.SUNNY, WarmSensitivity.NORMAL)
        assertEquals("14:00", noon.timeLabel)
        assertEquals(WeatherMood.SUNNY.maxTempC, noon.tempC, 0.05f)
        assertFalse("午后 23°C 超过正常阈值 18°C，应自动隐藏外套单穿内搭", noon.shouldWearOuterwear)
        assertTrue("午后太阳高度角应高于早间", noon.sunAngleDeg > morning.sunAngleDeg)

        val evening = GoOutWeatherEngine.evaluateTimeline(1.0f, WeatherMood.SUNNY, WarmSensitivity.NORMAL)
        assertEquals("21:00", evening.timeLabel)
        assertEquals(WeatherMood.SUNNY.eveningTempC, evening.tempC, 0.05f)
        assertTrue("晚间降温至 16°C 应自动重新叠穿外套", evening.shouldWearOuterwear)
    }

    @Test
    fun `weather mood cycles cleanly for offline defense demo and interpolates filament lighting`() {
        assertEquals(WeatherMood.RAINY, WeatherMood.SUNNY.next())
        assertEquals(WeatherMood.COLD_WIND, WeatherMood.RAINY.next())
        assertEquals(WeatherMood.NIGHT, WeatherMood.COLD_WIND.next())
        assertEquals(WeatherMood.SUNNY, WeatherMood.NIGHT.next())

        val nightLight = GoOutWeatherEngine.resolveFilamentLight(
            goOutProgress = 1f,
            mood = WeatherMood.NIGHT,
            timelineProgress = 1f
        )
        assertTrue("夜间 3600K 主光应呈暖色调 (R > B)", nightLight.mainR > nightLight.mainB + 0.25f)
        assertTrue("夜间远景补光应呈深靛蓝冷调 (B > R)", nightLight.fillB > nightLight.fillR + 0.30f)

        val coldWindLight = GoOutWeatherEngine.resolveFilamentLight(
            goOutProgress = 1f,
            mood = WeatherMood.COLD_WIND,
            timelineProgress = 0.3f
        )
        assertTrue("寒风 7000K 主光偏清冷 (B > R)", coldWindLight.mainB > coldWindLight.mainR)
        assertTrue("寒风右侧轮廓补光应偏淡暖 (R > B)", coldWindLight.fillR > coldWindLight.fillB)
    }

    @Test
    fun `lightweight compare reducer computes ease deltas, toggles garment picker, and resolves chooseA or chooseB`() {
        val selA = LayeredOutfitSelection(mapOf("inner_top" to "top-001", "bottom" to "bottom-001"))
        var cmp = MannequinCompareReducer.captureAndStart(
            label = "M 码 · 炭黑短袖",
            sizeLabel = "M码",
            easeSummary = "胸围 +4.2cm",
            selection = selA,
            sizesBySlot = mapOf("inner_top" to "M", "bottom" to "M"),
            shoulderCm = 1.8,
            chestCm = 4.2,
            waistHipCm = 3.4
        )
        assertTrue(cmp.active)
        val snapA = cmp.snapshotA
        assertNotNull(snapA)
        assertEquals(0.50f, cmp.splitFraction, 1e-4f)
        assertFalse(cmp.garmentPickerOpen)

        cmp = MannequinCompareReducer.updateSplit(cmp, 0.02f)
        assertEquals(0.10f, cmp.splitFraction, 1e-4f)
        cmp = MannequinCompareReducer.updateSplit(cmp, 0.99f)
        assertEquals(0.90f, cmp.splitFraction, 1e-4f)

        cmp = MannequinCompareReducer.toggleGarmentPicker(cmp)
        assertTrue(cmp.garmentPickerOpen)
        cmp = MannequinCompareReducer.toggleGarmentPicker(cmp, open = false)
        assertFalse(cmp.garmentPickerOpen)

        cmp = MannequinCompareReducer.setPeekingA(cmp, true)
        assertTrue(cmp.showingSnapshotAOnLiveStage)

        // 差值计算：B 切至 L 码后胸围 +2.0cm 更舒展，肩宽缩小 -0.6cm 标记偏紧
        val deltas = MannequinCompareReducer.computeEaseDeltas(
            snapshotA = snapA!!,
            currentB = CompareEaseMetrics(shoulderCm = 1.2, chestCm = 6.2, waistHipCm = 3.5)
        )
        assertEquals(3, deltas.size)
        val shoulder = deltas[0]
        val chest = deltas[1]
        val waist = deltas[2]
        assertEquals("肩宽", shoulder.label)
        assertEquals(-0.6, shoulder.deltaCm, 1e-4)
        assertEquals("偏紧", shoulder.verdict)
        assertTrue(shoulder.isTightWarning)

        assertEquals("胸围", chest.label)
        assertEquals(2.0, chest.deltaCm, 1e-4)
        assertEquals("更舒展", chest.verdict)
        assertFalse(chest.isTightWarning)

        assertEquals("腰臀", waist.label)
        assertEquals(0.1, waist.deltaCm, 1e-4)
        assertEquals("基本一致", waist.verdict)

        // 盲人对比差值语音播报
        val compareCue = SpatialAccessibilityNarrator.announceCompareDelta(snapA, "L码", deltas)
        assertTrue(compareCue.contains("原方案是M码") && compareCue.contains("现在是L码") && compareCue.contains("更舒展"))

        // 决策「就选 A」：返回快照 A 造型与各槽位尺码，并退出对比
        val pickA = MannequinCompareReducer.chooseA(cmp)
        assertEquals(CompareChoice.SNAPSHOT_A, pickA.choice)
        assertEquals(selA, pickA.appliedSelection)
        assertEquals(mapOf("inner_top" to "M", "bottom" to "M"), pickA.appliedSizesBySlot)
        assertFalse(pickA.nextState.active)

        // 决策「就选 B」：不覆盖当前 B，并退出对比
        val pickB = MannequinCompareReducer.chooseB(cmp)
        assertEquals(CompareChoice.CURRENT_B, pickB.choice)
        assertEquals(null, pickB.appliedSelection)
        assertEquals(null, pickB.appliedSizesBySlot)
        assertFalse(pickB.nextState.active)
    }

    @Test
    fun `accessibility narrator emits complete Chinese cues for weather, timeline, and fit ease`() {
        val snapNoon = GoOutWeatherEngine.evaluateTimeline(0.5f, WeatherMood.SUNNY, WarmSensitivity.NORMAL)
        val enterCue = SpatialAccessibilityNarrator.announceGoOutEntered(
            mood = WeatherMood.SUNNY,
            snapshot = snapNoon,
            sensitivity = WarmSensitivity.NORMAL,
            outfitSummary = "炭黑短袖、米白工装裤"
        )
        assertTrue(enterCue.contains("杭州") && enterCue.contains("23度") && enterCue.contains("正常"))

        val stripCue = SpatialAccessibilityNarrator.announceTimelineOuterwearChange(snapNoon, "深灰夹克")
        assertTrue(stripCue.contains("14:00") && stripCue.contains("收起外套"))

        val fitTightCue = SpatialAccessibilityNarrator.announceFitEase("偏紧", 0.2, 0.8, 1.5, hasOuterwear = true)
        assertTrue(fitTightCue.contains("偏紧") && fitTightCue.contains("换大一码") && fitTightCue.contains("外套"))
    }
}
