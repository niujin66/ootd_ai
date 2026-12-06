package com.ootd.ai.data

import com.ootd.ai.ui.GarmentUiCatalog
import com.ootd.ai.ui.LayeredOutfitState
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class OutfitLookbookCodecTest {

    private val demoGarments = listOf(
        GarmentOption("top-001", "炭黑印花短袖T恤", "top-001.glb", slot = LayeredOutfitState.SLOT_INNER_TOP, layer = 1),
        GarmentOption("top-002", "浅灰白色印花短袖T恤", "top-002.glb", slot = LayeredOutfitState.SLOT_INNER_TOP, layer = 1),
        GarmentOption("bottom-001", "米白宽腿工装裤", "bottom-001.glb", slot = LayeredOutfitState.SLOT_BOTTOM, layer = 1),
        GarmentOption("bottom-002", "深蓝直筒牛仔裤", "bottom-002.glb", slot = LayeredOutfitState.SLOT_BOTTOM, layer = 1),
        GarmentOption("outer-001", "藏青开襟休闲外套", "outer-001.glb", slot = LayeredOutfitState.SLOT_OUTERWEAR, layer = 2, coversSlots = listOf("inner_top")),
        GarmentOption("outer-002", "深灰拉链夹克", "outer-002.glb", slot = LayeredOutfitState.SLOT_OUTERWEAR, layer = 2, coversSlots = listOf("inner_top"))
    )

    @Test
    fun `encode and decode preserves saved outfits roundtrip`() {
        val original = listOf(
            SavedOutfit(
                id = "custom-1",
                title = "职场浅灰开襟",
                scene = "上班",
                preference = "优先浅色",
                garmentIds = listOf("top-002", "bottom-002", "outer-001"),
                reason = "清爽与稳重平衡",
                createdAtMs = 1733456000L
            )
        )
        val encoded = OutfitLookbookCodec.encode(original)
        val decoded = OutfitLookbookCodec.decode(encoded)
        assertEquals(1, decoded.size)
        assertEquals("custom-1", decoded[0].id)
        assertEquals(listOf("top-002", "bottom-002", "outer-001"), decoded[0].garmentIds)
        assertFalse(decoded[0].isBuiltIn)
    }

    @Test
    fun `decode malformed json returns empty list without crashing`() {
        assertTrue(OutfitLookbookCodec.decode("not-json").isEmpty())
        assertTrue(OutfitLookbookCodec.decode("").isEmpty())
        assertTrue(OutfitLookbookCodec.decode(null).isEmpty())
    }

    @Test
    fun `upsert deduplicates identical garment combinations and caps list`() {
        val first = SavedOutfit(
            id = "id-1",
            title = "方案1",
            scene = "上班",
            preference = "深色",
            garmentIds = listOf("top-001", "bottom-002", "outer-002")
        )
        val duplicateWithDifferentOrder = first.copy(
            id = "id-2",
            title = "方案2（更新标题）",
            garmentIds = listOf("outer-002", "bottom-002", "top-001")
        )
        val afterFirst = OutfitLookbookCodec.upsertOutfit(emptyList(), first)
        val afterDup = OutfitLookbookCodec.upsertOutfit(afterFirst, duplicateWithDifferentOrder)
        assertEquals(1, afterDup.size)
        assertEquals("id-2", afterDup[0].id)
        assertEquals("方案2（更新标题）", afterDup[0].title)
    }

    @Test
    fun `builtInPresets reference valid layered combinations`() {
        val presets = OutfitLookbookCodec.builtInPresets()
        assertEquals(3, presets.size)
        assertTrue(presets.all { it.isBuiltIn && it.garmentIds.size >= 2 })
    }

    @Test
    fun `applyPresetGarmentIds selects full look and clears stale outerwear when preset has none`() {
        val baseWithOuter = LayeredOutfitState.selectGarment(
            LayeredOutfitState.initialSelection(demoGarments),
            demoGarments.first { it.assetId == "outer-002" }
        )
        val dailyClean = GarmentUiCatalog.applyPresetGarmentIds(
            base = baseWithOuter,
            garmentIds = listOf("top-002", "bottom-002"),
            garments = demoGarments
        )
        assertEquals("top-002", dailyClean.idFor(LayeredOutfitState.SLOT_INNER_TOP))
        assertEquals("bottom-002", dailyClean.idFor(LayeredOutfitState.SLOT_BOTTOM))
        assertEquals(null, dailyClean.idFor(LayeredOutfitState.SLOT_OUTERWEAR))
    }

    @Test
    fun `resolveVisualMeta maps distinct colors for outerwear denim and bottom001`() {
        val outerMeta = GarmentUiCatalog.resolveVisualMeta(demoGarments.first { it.assetId == "outer-001" })
        val denimMeta = GarmentUiCatalog.resolveVisualMeta(demoGarments.first { it.assetId == "bottom-002" })
        val cargoMeta = GarmentUiCatalog.resolveVisualMeta(
            GarmentOption("bottom-001", "原版米白工装裤", "bottom-001.glb", slot = LayeredOutfitState.SLOT_BOTTOM, layer = 1)
        )
        assertTrue(outerMeta.shortName.contains("藏青"))
        assertEquals("藏青外套", outerMeta.miniName)
        assertTrue(denimMeta.fabricNote.contains("丹宁"))
        assertEquals("米白工装", cargoMeta.miniName)
        assertTrue(outerMeta.hasWeavePattern)
    }
}
