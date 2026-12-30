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

        // 雪天（SNOWY）：自带冷偏置（+6°C），即使怕热或临近温和气温仍强建议穿厚外套
        assertTrue(GoOutWeatherEngine.shouldWearOuterwear(-4f, WarmSensitivity.HOT, WeatherMood.SNOWY))
        assertTrue(GoOutWeatherEngine.shouldWearOuterwear(19.5f, WarmSensitivity.HOT, WeatherMood.SNOWY))
        assertTrue(GoOutWeatherEngine.shouldWearOuterwear(23.5f, WarmSensitivity.NORMAL, WeatherMood.SNOWY))
        assertFalse(GoOutWeatherEngine.shouldWearOuterwear(26.0f, WarmSensitivity.NORMAL, WeatherMood.SNOWY))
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
    fun `weather mood cycles cleanly through all 5 moods including snowy and interpolates filament lighting`() {
        assertEquals(WeatherMood.RAINY, WeatherMood.SUNNY.next())
        assertEquals(WeatherMood.COLD_WIND, WeatherMood.RAINY.next())
        assertEquals(WeatherMood.SNOWY, WeatherMood.COLD_WIND.next())
        assertEquals(WeatherMood.NIGHT, WeatherMood.SNOWY.next())
        assertEquals(WeatherMood.SUNNY, WeatherMood.NIGHT.next())

        // 验证 5 档自然口语化称呼与雪天规格字段
        assertEquals(
            listOf("晴天", "下雨", "大风", "下雪", "夜晚"),
            WeatherMood.entries.map { it.displayName }
        )
        assertEquals("雪", WeatherMood.SNOWY.shortLabel)
        assertEquals("❄", WeatherMood.SNOWY.symbol)
        assertEquals(6800, WeatherMood.SNOWY.kelvin)
        assertEquals("哈尔滨", WeatherMood.SNOWY.defaultCity)
        assertEquals(-6f, WeatherMood.SNOWY.minTempC, 1e-4f)
        assertEquals(1f, WeatherMood.SNOWY.maxTempC, 1e-4f)
        assertEquals(-4f, WeatherMood.SNOWY.eveningTempC, 1e-4f)
        assertEquals(0.65f, WeatherMood.SNOWY.rainProb, 1e-4f)
        assertEquals("小到中雪", WeatherMood.SNOWY.conditionText)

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

        val snowMorningLight = GoOutWeatherEngine.resolveFilamentLight(
            goOutProgress = 1f,
            mood = WeatherMood.SNOWY,
            timelineProgress = 0.0f
        )
        val snowNoonLight = GoOutWeatherEngine.resolveFilamentLight(
            goOutProgress = 1f,
            mood = WeatherMood.SNOWY,
            timelineProgress = 0.5f
        )
        assertTrue("雪天 6800K 主光应偏清冷 (B > R)", snowNoonLight.mainB > snowNoonLight.mainR)
        assertTrue("雪天补光应自下而上（雪地反光 fillDirY > 0）", snowNoonLight.fillDirY > 0.25f)
        assertTrue("雪天补光呈冷白柔和反光 (B >= R)", snowNoonLight.fillB >= snowNoonLight.fillR)
        assertTrue("午间雪天亮度应高于清晨", snowNoonLight.mainIntensity > snowMorningLight.mainIntensity)

        val midDissolve = GoOutWeatherEngine.lerpFilamentLight(snowNoonLight, nightLight, 0.5f)
        assertEquals(
            (snowNoonLight.mainIntensity + nightLight.mainIntensity) * 0.5f,
            midDissolve.mainIntensity,
            1e-2f
        )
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

        val snapSnow = GoOutWeatherEngine.evaluateTimeline(0.0f, WeatherMood.SNOWY, WarmSensitivity.NORMAL)
        val snowCue = SpatialAccessibilityNarrator.announceGoOutEntered(
            mood = WeatherMood.SNOWY,
            snapshot = snapSnow,
            sensitivity = WarmSensitivity.NORMAL,
            outfitSummary = "深灰夹克、针织打底、长裤"
        )
        assertTrue(snowCue.contains("哈尔滨") && snowCue.contains("下雪") && snowCue.contains("厚外套"))
    }

    @Test
    fun `gyro window parallax filter locks natural baseline, low-pass smooths, clamps, and scales 3 layers`() {
        val filter = WindowGyroParallaxFilter(smoothingAlpha = 0.25f, maxTiltRad = 0.30f, deadzoneRad = 0.005f)

        // 首次采样记录自然握持姿态（如竖屏倾斜 55° ≈ 0.96 rad）并保持零点，避免初始跳动
        val init = filter.updateFromAbsoluteOrientation(rollRad = 0.02f, pitchRad = 0.96f)
        assertEquals(0f, init.tiltX, 1e-5f)
        assertEquals(0f, init.tiltY, 1e-5f)

        // 死区内微小抖动不触发视差
        val jitter = filter.updateFromAbsoluteOrientation(rollRad = 0.022f, pitchRad = 0.962f)
        assertEquals(0f, jitter.tiltX, 1e-5f)
        assertEquals(0f, jitter.tiltY, 1e-5f)

        // 极端大幅倾斜必须严格限幅在 [-1, 1] 内并单调平滑逼近
        var prevX = 0f
        var out = WindowParallaxOffset()
        repeat(24) {
            out = filter.updateFromAbsoluteOrientation(rollRad = 0.02f + 1.2f, pitchRad = 0.96f - 1.2f)
            assertTrue("低通滤波应单调向正限幅逼近", out.tiltX >= prevX)
            assertTrue(out.tiltX in -1f..1f)
            assertTrue(out.tiltY in -1f..1f)
            prevX = out.tiltX
        }
        assertTrue("连续倾斜后应平滑收敛接近 +1", out.tiltX > 0.95f)
        assertTrue("连续反倾后应平滑收敛接近 -1", out.tiltY < -0.95f)

        // 三层建筑视差位移倍率：窗框 ±3dp、中景 ±8dp、远景 ±14dp
        val fullRight = WindowParallaxOffset(tiltX = 1f, tiltY = -0.5f)
        assertEquals(3f, fullRight.shiftDpX(WindowParallaxLayer.FRAME), 1e-4f)
        assertEquals(8f, fullRight.shiftDpX(WindowParallaxLayer.MIDGROUND), 1e-4f)
        assertEquals(14f, fullRight.shiftDpX(WindowParallaxLayer.BACKGROUND), 1e-4f)
        assertEquals(-7f, fullRight.shiftDpY(WindowParallaxLayer.BACKGROUND), 1e-4f)

        // 离场归零衰减
        repeat(45) { out = filter.decayTowardZero(0.20f) }
        assertEquals(0f, out.tiltX, 1e-4f)
        assertEquals(0f, out.tiltY, 1e-4f)
    }

    @Test
    fun `raindrop surface tension simulation runs stick-slip-merge-pause cycle with zero invalid values`() {
        val sim = RaindropFieldSimulation()
        assertEquals(18, RaindropFieldSimulation.TOTAL_DROPS)
        assertEquals(7, RaindropFieldSimulation.RUNNER_COUNT)
        assertEquals(11, RaindropFieldSimulation.STATIC_COUNT)
        assertEquals(18 * 4, sim.dropsUniformBuffer.size)
        assertEquals(7 * 4, sim.trailsUniformBuffer.size)

        val seenPhases = mutableSetOf<Int>()
        var sawMovingTrail = false

        // 模拟 20 秒 60fps（1200 帧），验证蓄力停顿 -> 加速滑落 -> 融合微珠 -> 短暂停顿完整周期
        repeat(1200) {
            sim.step(1f / 60f)
            for (i in 0 until RaindropFieldSimulation.RUNNER_COUNT) {
                seenPhases.add(sim.dropPhase[i])
                if (sim.dropPhase[i] == RaindropFieldSimulation.PHASE_SLIP && sim.trailAlpha[i] > 0.25f) {
                    sawMovingTrail = true
                }
                assertFalse("雨珠 X 不应出现 NaN", sim.dropX[i].isNaN())
                assertFalse("雨珠 Y 不应出现 NaN", sim.dropY[i].isNaN())
                assertTrue("雨珠半径保持合理正值", sim.dropRadius[i] in 0.01f..0.08f)
                assertTrue("雨珠纵向水滴拉伸比合理", sim.dropStretch[i] in 1.0f..1.65f)
            }
        }

        assertTrue("应经历蓄力停顿 PHASE_STICK", seenPhases.contains(RaindropFieldSimulation.PHASE_STICK))
        assertTrue("应经历加速滑落 PHASE_SLIP", seenPhases.contains(RaindropFieldSimulation.PHASE_SLIP))
        assertTrue("应经历短暂停顿 PHASE_PAUSE", seenPhases.contains(RaindropFieldSimulation.PHASE_PAUSE))
        assertTrue("滑落时应生成湿润折射水痕", sawMovingTrail)
        assertTrue("滑落雨珠应至少触发 1 次融合微珠微涨事件", sim.mergeEventsCount > 0)
    }
}
