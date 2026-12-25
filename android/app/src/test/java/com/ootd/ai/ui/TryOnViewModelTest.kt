package com.ootd.ai.ui

import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.data.RecommendationResult
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class TryOnViewModelTest {

    private val top1 = GarmentOption("top-001", "炭黑短袖", "/tmp/top-001.glb", slot = "inner_top", layer = 1)
    private val top2 = GarmentOption("top-002", "印花白 T", "/tmp/top-002.glb", slot = "inner_top", layer = 1)
    private val outer1 = GarmentOption("outer-001", "藏青卫衣", "/tmp/outer-001.glb", slot = "outerwear", layer = 2)
    private val outer2 = GarmentOption("outer-002", "深灰夹克", "/tmp/outer-002.glb", slot = "outerwear", layer = 2)
    private val bottom1 = GarmentOption("bottom-001", "米白工装", "/tmp/bottom-001.glb", slot = "bottom", layer = 1)
    private val bottom2 = GarmentOption("bottom-002", "靛蓝牛仔", "/tmp/bottom-002.glb", slot = "bottom", layer = 1)

    private fun assets(
        personId: String = "person-001",
        version: String = "fullbody-2dgs-v5-final",
        garments: List<GarmentOption> = listOf(top1, top2, outer1, outer2, bottom1, bottom2)
    ) = ActiveAssets(
        sourceLabel = "本地",
        personId = personId,
        poseId = "standing-001",
        catalogVersion = version,
        personPath = "/tmp/$personId.glb",
        garments = garments
    )

    @Test
    fun `initial bindSession applies launch preset garments, active slot and ai tab`() {
        val vm = TryOnViewModel()
        val cfg = TryOnLaunchConfig(
            initialPersonId = "person-001",
            initialScene = "约会",
            initialPreference = "深色稳重",
            initialGarmentIds = listOf("outer-002", "bottom-002"),
            openAiTab = true
        )

        vm.bindSession(assets(), cfg)

        assertEquals("outer-002", vm.selection.idFor("outerwear"))
        assertEquals("bottom-002", vm.selection.idFor("bottom"))
        assertEquals("outerwear", vm.activeSlot)
        assertEquals(StudioPanelMode.AI_STYLIST, vm.panelMode)
        assertEquals("约会", vm.sceneText)
        assertEquals("深色稳重", vm.preferenceText)
    }

    @Test
    fun `re-binding with same sessionKey survives rotation and preserves user state`() {
        val vm = TryOnViewModel()
        val a = assets()
        val cfg = TryOnLaunchConfig(initialPersonId = "person-001")
        vm.bindSession(a, cfg)

        vm.selectGarment(top2)
        vm.selectGarment(outer1)
        vm.selectActiveSlot("outerwear")
        vm.updatePanelMode(StudioPanelMode.AI_STYLIST)
        vm.updatePanelCollapsed(true)
        vm.cycleLightPreset()
        vm.toggleAutoRotate()
        vm.selectBodyPreset("preset-l")
        vm.selectCatalogSourceFilter("merchant")

        val ticket = vm.beginRecommendation(a.catalogVersion, requestId = "req-keep")!!
        val rec = RecommendationResult(
            requestId = "req-keep",
            catalogVersion = a.catalogVersion,
            status = "ok",
            garmentId = "bottom-002",
            outfitGarmentIds = listOf("top-002", "bottom-002"),
            reason = "清爽通勤搭配",
            mode = "ai"
        )
        assertTrue(vm.completeRecommendation(ticket, rec, a.garments))

        // Simulate Activity recreation / screen rotation calling bindSession again
        vm.bindSession(a, cfg)

        assertEquals("top-002", vm.selection.idFor("inner_top"))
        assertEquals("bottom-002", vm.selection.idFor("bottom"))
        assertEquals("outerwear", vm.activeSlot)
        assertEquals(StudioPanelMode.AI_STYLIST, vm.panelMode)
        assertTrue(vm.panelCollapsed)
        assertEquals(StudioLightPreset.MIST, vm.lightPreset)
        assertTrue(vm.autoRotateEnabled)
        assertEquals("preset-l", vm.selectedPresetId)
        assertEquals("merchant", vm.catalogSourceFilter)
        assertEquals("清爽通勤搭配", vm.recommendation?.reason)
    }

    @Test
    fun `switching personId or catalogVersion resets stale selection and recommendation`() {
        val vm = TryOnViewModel()
        val v5 = assets(personId = "person-001", version = "fullbody-2dgs-v5-final")
        vm.bindSession(v5, TryOnLaunchConfig(initialPersonId = "person-001"))

        val ticket = vm.beginRecommendation(v5.catalogVersion, requestId = "req-old")!!
        vm.completeRecommendation(
            ticket,
            RecommendationResult(
                requestId = "req-old",
                catalogVersion = v5.catalogVersion,
                status = "ok",
                garmentId = "top-002",
                reason = "旧版本推荐",
                mode = "ai"
            ),
            v5.garments
        )
        assertNotNull(vm.recommendation)

        val p2 = assets(personId = "person-002", version = "fullbody-2dgs-v5-p2")
        vm.bindSession(p2, TryOnLaunchConfig(initialPersonId = "person-002"))

        assertNull(vm.recommendation)
        assertEquals("person-002", vm.boundPersonId)
        assertEquals("fullbody-2dgs-v5-p2", vm.boundCatalogVersion)
        assertEquals("person-002", vm.selectedPresetId)
    }

    @Test
    fun `manual garment switch bumps operationSeq and rejects stale AI recommendation`() {
        val vm = TryOnViewModel()
        val a = assets()
        vm.bindSession(a, TryOnLaunchConfig())

        val ticket = vm.beginRecommendation(a.catalogVersion, requestId = "req-stale")!!
        val seqBefore = vm.operationSeq
        vm.selectGarment(top2)
        assertTrue(vm.operationSeq > seqBefore)

        val accepted = vm.completeRecommendation(
            ticket,
            RecommendationResult(
                requestId = "req-stale",
                catalogVersion = a.catalogVersion,
                status = "ok",
                garmentId = "top-001",
                reason = "过期推荐",
                mode = "ai"
            ),
            a.garments
        )

        assertFalse(accepted)
        assertEquals("top-002", vm.selection.idFor("inner_top"))
        assertEquals("已有手动换衣操作，本次推荐已忽略", vm.recommendationError)
    }

    @Test
    fun `pickRandomLook changes outfit and bumps operationSeq`() {
        val vm = TryOnViewModel()
        val a = assets()
        vm.bindSession(a, TryOnLaunchConfig())

        val beforeSeq = vm.operationSeq
        val beforeSel = vm.selection
        val picked = vm.pickRandomLook(a.garments) { it.lastOrNull() }

        assertNotNull(picked)
        assertTrue(vm.operationSeq > beforeSeq)
        assertNotEquals(beforeSel, vm.selection)
    }

    @Test
    fun `clearSession resets boundSessionKey for a fresh next visit`() {
        val vm = TryOnViewModel()
        val a = assets()
        val cfg = TryOnLaunchConfig(initialGarmentIds = listOf("top-001"))
        vm.bindSession(a, cfg)
        vm.selectGarment(top2)
        assertEquals("top-002", vm.selection.idFor("inner_top"))

        vm.clearSession()
        assertNull(vm.boundSessionKey)

        vm.bindSession(a, cfg)
        assertEquals("top-001", vm.selection.idFor("inner_top"))
    }

    @Test
    fun `undo clearAll size and bodySwitchSeq work cleanly`() {
        val vm = TryOnViewModel()
        val a = assets()
        vm.bindSession(a, TryOnLaunchConfig(initialGarmentIds = listOf("top-001")))
        assertFalse(vm.canUndo)

        vm.selectGarment(top2)
        assertTrue(vm.canUndo)
        assertEquals("top-002", vm.selection.idFor("inner_top"))

        assertTrue(vm.undoLastSelection())
        assertEquals("top-001", vm.selection.idFor("inner_top"))
        assertFalse(vm.canUndo)

        vm.clearAllGarments()
        assertNull(vm.selection.idFor("inner_top"))
        assertTrue(vm.undoLastSelection())
        assertEquals("top-001", vm.selection.idFor("inner_top"))

        vm.selectSize("xl")
        assertEquals("XL", vm.selectedSize)

        val seq1 = vm.selectBodyPreset("preset-s")
        val seq2 = vm.selectBodyPreset("preset-l")
        assertTrue(seq2 > seq1)
        assertEquals("preset-l", vm.selectedPresetId)
    }
}
