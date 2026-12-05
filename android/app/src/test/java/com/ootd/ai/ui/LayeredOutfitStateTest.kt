package com.ootd.ai.ui

import com.ootd.ai.data.GarmentOption
import com.ootd.ai.data.RecommendationResult
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class LayeredOutfitStateTest {

    private val catalogGarments = listOf(
        GarmentOption("top-001", "白色短袖", "/p/top-001.glb", slot = "inner_top", layer = 1),
        GarmentOption("top-002", "黑色长袖", "/p/top-002.glb", slot = "inner_top", layer = 1),
        GarmentOption("bottom-001", "深蓝牛仔裤", "/p/bottom-001.glb", slot = "bottom", layer = 1),
        GarmentOption(
            "outer-001",
            "藏青开衫夹克",
            "/p/outer-001.glb",
            slot = "outerwear",
            layer = 2,
            coversSlots = listOf("inner_top")
        )
    )

    @Test
    fun `initialSelection picks layer1 inner_top and bottom without outerwear`() {
        assertTrue(LayeredOutfitState.isMultiSlot(catalogGarments))
        val sel = LayeredOutfitState.initialSelection(catalogGarments)
        val visible = LayeredOutfitState.orderedVisibleGarments(sel, catalogGarments)
        assertEquals(listOf("bottom-001", "top-001"), visible.map { it.assetId })
        assertNull(LayeredOutfitState.coverageNotice(sel, catalogGarments))
    }

    @Test
    fun `selecting outerwear renders layer2 after layer1 and reports coverage notice`() {
        var sel = LayeredOutfitState.initialSelection(catalogGarments)
        sel = LayeredOutfitState.selectGarment(sel, catalogGarments[3])
        val visible = LayeredOutfitState.orderedVisibleGarments(sel, catalogGarments)
        assertEquals(listOf("bottom-001", "top-001", "outer-001"), visible.map { it.assetId })
        assertEquals(listOf(1, 1, 2), visible.map { it.layer })

        val notice = LayeredOutfitState.coverageNotice(sel, catalogGarments)
        assertNotNull(notice)
        assertTrue(notice!!.contains("藏青开衫夹克(L2)"))
        assertTrue(notice.contains("白色短袖(L1)"))

        sel = LayeredOutfitState.clearSlot(sel, LayeredOutfitState.SLOT_OUTERWEAR)
        assertEquals(
            listOf("bottom-001", "top-001"),
            LayeredOutfitState.orderedVisibleGarments(sel, catalogGarments).map { it.assetId }
        )
    }

    @Test
    fun `applyRecommendation switches full layered outfit and removes old outerwear when warm`() {
        val withOuter = LayeredOutfitState.selectGarment(
            LayeredOutfitState.initialSelection(catalogGarments),
            catalogGarments[3]
        )
        val warmRec = RecommendationResult(
            requestId = "r1",
            catalogVersion = "layered-01",
            status = "ok",
            garmentId = "top-002",
            reason = "test",
            mode = "mock",
            outfitGarmentIds = listOf("top-002", "bottom-001")
        )
        val next = LayeredOutfitState.applyRecommendation(withOuter, warmRec, catalogGarments)
        assertEquals(
            listOf("bottom-001", "top-002"),
            LayeredOutfitState.orderedVisibleGarments(next, catalogGarments).map { it.assetId }
        )
    }

    @Test
    fun `legacy single-slot catalog stays single-slot`() {
        val legacy = listOf(
            GarmentOption("top-001", "短袖", "/p/1.glb"),
            GarmentOption("top-002", "POLO", "/p/2.glb")
        )
        assertFalse(LayeredOutfitState.isMultiSlot(legacy))
        val sel = LayeredOutfitState.initialSelection(legacy)
        assertEquals(listOf("top-001"), LayeredOutfitState.orderedVisibleGarments(sel, legacy).map { it.assetId })
    }
}
