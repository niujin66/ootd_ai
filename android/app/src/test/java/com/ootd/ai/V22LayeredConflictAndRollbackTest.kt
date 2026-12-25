package com.ootd.ai

import com.ootd.ai.data.StoreParser
import com.ootd.ai.data.StoreProduct
import com.ootd.ai.data.StoreGarmentRef
import com.ootd.ai.data.TryOnEventState
import com.ootd.ai.ui.LayeredConflictPromptState
import com.ootd.ai.ui.LayeredOutfitSelection
import com.ootd.ai.ui.LayeredOutfitState
import com.ootd.ai.ui.SlotAdaptStatus
import com.ootd.ai.ui.SlotAdaptationState
import com.ootd.ai.ui.TryOnViewModel
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * V2.2 Android 双快照原子提交、分层冲突回滚、缺字段未校验与试穿事件不增计数单元测试。
 */
class V22LayeredConflictAndRollbackTest {

    private fun ref(pid: String, aid: String, slot: String, size: String) = StoreGarmentRef(
        productId = pid,
        merchantId = "m1",
        shopName = "Shop",
        personId = "person-001",
        catalogVersion = "v5",
        assetId = aid,
        displayName = aid,
        slot = slot,
        sizeChart = mapOf("M" to mapOf("chest_cm" to 98.0), "L" to mapOf("chest_cm" to 120.0), "XL" to mapOf("chest_cm" to 115.0)),
        selectedSize = size
    )

    @Test
    fun parseMissingV22FieldsMarksUnverifiedNotPassed() {
        val legacyJson = """
            {
              "cache_key": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
              "cached": false,
              "adapted_asset_url": "/v1/garments/adapted/aaa",
              "size_bytes": 123,
              "confidence_level": "high",
              "fit_warnings": [],
              "report": { "algo_version": "garment-adapt-v2.1" }
            }
        """.trimIndent()
        val parsed = StoreParser.parseGarmentAdaptResponse(legacyJson)
        assertEquals("unverified", parsed.layerConflictLevel)
        assertEquals("unverified", parsed.layerValidationStatus)
        assertEquals("render_with_warning", parsed.recommendedClientAction)
        assertTrue(parsed.layerConflictReasons.any { it.contains("叠穿尚未校验") })
    }

    @Test
    fun parseV22ConflictFieldsCorrectly() {
        val v22Json = """
            {
              "cache_key": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
              "cached": true,
              "adapted_asset_url": "/v1/garments/adapted/bbb",
              "size_bytes": 456,
              "confidence_level": "low",
              "fit_warnings": [],
              "report": {
                "algo_version": "garment-adapt-v2.2",
                "layer_conflict_level": "incompatible",
                "recommended_client_action": "keep_previous_and_prompt",
                "layer_validation_status": "verified",
                "layer_conflict_reasons": ["外套胸围比内搭小 5.0 cm"],
                "vertical_anchor_shift_mm": 59.4
              }
            }
        """.trimIndent()
        val parsed = StoreParser.parseGarmentAdaptResponse(v22Json)
        assertEquals("incompatible", parsed.layerConflictLevel)
        assertEquals("keep_previous_and_prompt", parsed.recommendedClientAction)
        assertEquals("verified", parsed.layerValidationStatus)
        assertEquals(listOf("外套胸围比内搭小 5.0 cm"), parsed.layerConflictReasons)
        assertEquals(59.4, parsed.verticalAnchorShiftMm!!, 0.01)
    }

    @Test
    fun case01Then02BlockedRollsBackWholeOutfitAndDoesNotIncrementTryOn() {
        val vm = TryOnViewModel()
        val sel01 = LayeredOutfitSelection(mapOf("inner_top" to "top-002", "outerwear" to "outer-001"))
        val sizes01 = mapOf("inner_top" to "M", "outerwear" to "M")
        val refs01 = mapOf("inner_top" to ref("sku-top-002", "top-002", "inner_top", "M"), "outerwear" to ref("sku-outer-001", "outer-001", "outerwear", "M"))
        val paths01 = mapOf("inner_top" to "/tmp/in_m.glb", "outerwear" to "/tmp/out_m.glb")
        val states01 = mapOf("inner_top" to SlotAdaptationState(status = SlotAdaptStatus.READY, size = "M"), "outerwear" to SlotAdaptationState(status = SlotAdaptStatus.READY, size = "M"))

        val gen1 = vm.nextAdaptationGeneration()
        val ev1 = vm.beginTryOnEvent("sku-top-002", "inner_top", "preset-m", gen1)
        assertTrue(vm.commitStagedOutfit(gen1, "preset-m", "/tmp/body_m.glb", "dig-m", sel01, sizes01, refs01, paths01, states01))
        val confirmed = vm.confirmTryOnEventRendered("inner_top", "/tmp/in_m.glb", gen1)
        assertNotNull(confirmed)
        vm.markTryOnEventResult(confirmed!!, true)
        assertEquals(1, vm.tryOnReportedCount())

        // Case 02: XL inner + M outer -> incompatible -> rollback whole outfit back to 01
        val gen2 = vm.nextAdaptationGeneration()
        vm.beginTryOnEvent("sku-outer-001", "outerwear", "preset-m", gen2)
        val prompt = LayeredConflictPromptState(
            level = "incompatible",
            title = "叠穿冲突，已保留上一套搭配",
            reasons = listOf("外套胸围比内搭小 5.0 cm"),
            isBlocking = true,
            recommendedOuterSize = "L"
        )
        assertTrue(vm.rollbackToCommitted(gen2, prompt = prompt, eventStatus = TryOnEventState.BLOCKED_CONFLICT))

        // Verify WHOLE outfit stayed at 01 (inner M + outer M, NOT XL inner!)
        assertEquals("M", vm.sizeForSlot("inner_top"))
        assertEquals("M", vm.sizeForSlot("outerwear"))
        assertEquals("/tmp/in_m.glb", vm.slotPathOverrides["inner_top"])
        assertEquals("/tmp/out_m.glb", vm.slotPathOverrides["outerwear"])
        assertEquals("preset-m", vm.selectedPresetId)
        assertEquals(TryOnEventState.BLOCKED_CONFLICT, vm.findTryOnEventState("sku-outer-001", "preset-m", "outerwear"))
        assertNull(vm.confirmTryOnEventRendered("outerwear", "/tmp/out_m.glb", gen2))
        assertEquals(1, vm.tryOnReportedCount())

        // Cancel clears prompt and preserves 01
        vm.dismissConflictPrompt()
        assertNull(vm.conflictPrompt)
        assertEquals("M", vm.sizeForSlot("inner_top"))
    }

    @Test
    fun bodyDownloadFailureAndStaleGenerationDoNotOverwriteCommittedState() {
        val vm = TryOnViewModel()
        val sel = LayeredOutfitSelection(mapOf("inner_top" to "top-002"))
        val g1 = vm.nextAdaptationGeneration()
        vm.commitStagedOutfit(
            g1, "preset-m", "/tmp/body_m.glb", "dig-m",
            sel, mapOf("inner_top" to "M"),
            mapOf("inner_top" to ref("sku-top-002", "top-002", "inner_top", "M")),
            mapOf("inner_top" to "/tmp/in_m.glb"),
            mapOf("inner_top" to SlotAdaptationState(status = SlotAdaptStatus.READY, size = "M"))
        )

        // Attempt M -> L body switch fails -> must keep preset-m & /tmp/body_m.glb
        val g2 = vm.nextAdaptationGeneration()
        assertTrue(vm.rollbackToCommitted(g2, eventStatus = TryOnEventState.FAILED, errorToast = "下载失败"))
        assertEquals("preset-m", vm.selectedPresetId)
        assertEquals("/tmp/body_m.glb", vm.activeBodyLocalPathOverride)

        // Out-of-order stale generation commit must be ignored
        val g3 = vm.nextAdaptationGeneration()
        assertFalse(
            vm.commitStagedOutfit(
                g2, "preset-l", "/tmp/body_l.glb", "dig-l",
                sel, mapOf("inner_top" to "L"),
                emptyMap(), emptyMap(), emptyMap()
            )
        )
        assertEquals("preset-m", vm.selectedPresetId)
        assertEquals(g3, vm.adaptationGeneration)
    }
}
