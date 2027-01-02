package com.ootd.ai.ui

import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.ui.components.BuiltinGarmentThumb
import com.ootd.ai.ui.components.isLightGarmentColor
import com.ootd.ai.ui.components.resolveBuiltinGarmentThumb
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class FrontendRedesignAndTurntableTest {

    private fun v5Garments(): List<GarmentOption> = listOf(
        GarmentOption("top-001", "炭黑高密短袖 T 恤", "top-001.glb", slot = LayeredOutfitState.SLOT_INNER_TOP, layer = 1),
        GarmentOption("top-002", "浅灰白印花短袖", "top-002.glb", slot = LayeredOutfitState.SLOT_INNER_TOP, layer = 1),
        GarmentOption("bottom-001", "米白直筒工装裤", "bottom-001.glb", slot = LayeredOutfitState.SLOT_BOTTOM, layer = 1),
        GarmentOption("bottom-002", "深蓝直筒牛仔裤", "bottom-002.glb", slot = LayeredOutfitState.SLOT_BOTTOM, layer = 1),
        GarmentOption("outer-001", "2DGS 实拍藏青连帽卫衣", "outer-001.glb", slot = LayeredOutfitState.SLOT_OUTERWEAR, layer = 2, coversSlots = listOf("inner_top")),
        GarmentOption("outer-002", "深灰立领拉链夹克", "outer-002.glb", slot = LayeredOutfitState.SLOT_OUTERWEAR, layer = 2, coversSlots = listOf("inner_top"))
    )

    private fun assets(
        personId: String = "person-001",
        catalogVersion: String = HomeFeaturedLookResolver.V5_FINAL_CATALOG_VERSION,
        garments: List<GarmentOption> = v5Garments()
    ) = ActiveAssets(
        sourceLabel = "本地",
        personId = personId,
        catalogVersion = catalogVersion,
        poseId = "standing-001",
        personPath = "person.glb",
        garments = garments
    )

    @Test
    fun `home resolver picks V5 dark cargo hero only for matching person and catalog`() {
        val v5 = HomeFeaturedLookResolver.resolveFeaturedLook(assets())
        assertNotNull(v5)
        assertEquals(HeroCoverKind.V5_PERSON001_DARK_CARGO, v5!!.coverKind)
        assertEquals("黑与米白", v5.title)
        assertEquals(listOf("top-001", "bottom-001"), v5.garmentIds)
        assertTrue(v5.canLaunchLook)

        val person2 = HomeFeaturedLookResolver.resolveFeaturedLook(assets(personId = "person-002"))
        assertNotNull(person2)
        assertEquals(HeroCoverKind.GARMENT_STILL_LIFE, person2!!.coverKind)
        assertEquals("person-002", person2.personId)

        val v4 = HomeFeaturedLookResolver.resolveFeaturedLook(assets(catalogVersion = "fullbody-2dgs-v4"))
        assertNotNull(v4)
        assertEquals(HeroCoverKind.GARMENT_STILL_LIFE, v4!!.coverKind)
    }

    @Test
    fun `home resolver handles null loading, empty wardrobe, partial degrade, and single slot`() {
        assertNull(HomeFeaturedLookResolver.resolveFeaturedLook(null))

        val empty = HomeFeaturedLookResolver.resolveFeaturedLook(assets(garments = emptyList()))
        assertNotNull(empty)
        assertEquals(HeroCoverKind.EMPTY_WARDROBE, empty!!.coverKind)
        assertFalse(empty.canLaunchLook)

        val missingCargo = HomeFeaturedLookResolver.resolveFeaturedLook(
            assets(garments = v5Garments().filterNot { it.assetId == "bottom-001" })
        )
        assertNotNull(missingCargo)
        assertEquals(HeroCoverKind.GARMENT_STILL_LIFE, missingCargo!!.coverKind)
        assertFalse(missingCargo.garmentIds.contains("bottom-001"))

        val singleSlot = HomeFeaturedLookResolver.resolveFeaturedLook(
            assets(garments = listOf(GarmentOption("top-001", "短袖", "top-001.glb")))
        )
        assertNotNull(singleSlot)
        assertEquals(HeroCoverKind.GARMENT_STILL_LIFE, singleSlot!!.coverKind)
        assertEquals(listOf("top-001"), singleSlot.garmentIds)
    }

    @Test
    fun `resolveOccasions filters out incomplete presets when garments are missing`() {
        val fullOccasions = HomeFeaturedLookResolver.resolveOccasions(assets())
        assertEquals(4, fullOccasions.size)

        val noOuterCatalog = assets(garments = v5Garments().filterNot { it.slot == LayeredOutfitState.SLOT_OUTERWEAR })
        val filteredOccasions = HomeFeaturedLookResolver.resolveOccasions(noOuterCatalog)
        // 只有「周末出街」（top-002 + bottom-002）不需要外套
        assertEquals(1, filteredOccasions.size)
        assertEquals("scene-weekend", filteredOccasions.single().preset.id)
    }

    @Test
    fun `outer-001 thumbnail distinguishes V5 hoodie vs legacy cardigan and falls back for unknown`() {
        assertEquals(
            BuiltinGarmentThumb.OUTER_001_V5_HOODIE,
            resolveBuiltinGarmentThumb("outer-001", catalogVersion = "fullbody-2dgs-v5-final", garmentLabel = "")
        )
        assertEquals(
            BuiltinGarmentThumb.OUTER_001_V5_HOODIE,
            resolveBuiltinGarmentThumb("outer-001", catalogVersion = "", garmentLabel = "2DGS 实拍藏青连帽卫衣")
        )
        assertEquals(
            BuiltinGarmentThumb.OUTER_001_LEGACY,
            resolveBuiltinGarmentThumb("outer-001", catalogVersion = "fullbody-2dgs-v4", garmentLabel = "藏青开襟休闲外套")
        )
        assertEquals(
            BuiltinGarmentThumb.FALLBACK_SWATCH,
            resolveBuiltinGarmentThumb("outer-999", catalogVersion = "fullbody-2dgs-v5-final", garmentLabel = "新卫衣")
        )

        assertTrue(isLightGarmentColor(0xFFECE9E2))
        assertTrue(isLightGarmentColor(0xFFDAD3C4))
        assertFalse(isLightGarmentColor(0xFF1B2230))
        assertFalse(isLightGarmentColor(0xFF1D3258))
    }

    @Test
    fun `orderedForReading puts inner, outer, bottom while render order keeps layer1 before layer2`() {
        val garments = v5Garments()
        var sel = LayeredOutfitState.initialSelection(garments)
        sel = LayeredOutfitState.selectGarment(sel, garments.first { it.assetId == "outer-001" })

        val reading = GarmentUiCatalog.orderedForReading(sel, garments)
        assertEquals(listOf("top-001", "outer-001", "bottom-001"), reading.map { it.assetId })

        val render = LayeredOutfitState.orderedVisibleGarments(sel, garments)
        assertEquals(listOf(1, 1, 2), render.map { it.layer })
    }

    @Test
    fun `turntable framing computes foot pivot, stable distances, and shortest yaw wrap`() {
        val bounds = StageBounds(
            minX = -0.325f,
            maxX = 0.325f,
            minY = 0.0f,
            maxY = 1.683f,
            minZ = -0.142f,
            maxZ = 0.142f
        )
        val pivot = TurntableFramingMath.computePivot(bounds)
        assertEquals(0f, pivot.x, 1e-4f)
        assertEquals(0f, pivot.y, 1e-4f)
        assertEquals(0f, pivot.z, 1e-4f)

        val defaultStage = TurntableFramingMath.computeFraming(bounds, viewportWidthPx = 1080, viewportHeightPx = 1510)
        assertTrue(defaultStage.baseDistance in 1.8f..3.2f)

        val collapsedStage = TurntableFramingMath.computeFraming(bounds, viewportWidthPx = 1080, viewportHeightPx = 1840)
        assertTrue(collapsedStage.baseDistance in 1.8f..3.4f)

        assertEquals(1f, TurntableFramingMath.normalizeShortestDeltaDeg(359f, 0f), 1e-4f)
        assertEquals(-2f, TurntableFramingMath.normalizeShortestDeltaDeg(1f, 359f), 1e-4f)
        assertEquals(0f, TurntableFramingMath.normalizeAngle360(360f), 1e-4f)
    }

    @Test
    fun `turntable framing transitions smoothly across aspect 0_72 without sudden distance jump`() {
        val bounds = StageBounds(
            minX = -0.325f,
            maxX = 0.325f,
            minY = 0.0f,
            maxY = 1.683f,
            minZ = -0.142f,
            maxZ = 0.142f
        )
        val below072 = TurntableFramingMath.computeFraming(bounds, viewportWidthPx = 1080, viewportHeightPx = 1502)
        val above072 = TurntableFramingMath.computeFraming(bounds, viewportWidthPx = 1080, viewportHeightPx = 1498)
        assertTrue(
            "Expected continuous distance across 0.72 boundary, diff=${kotlin.math.abs(above072.baseDistance - below072.baseDistance)}",
            kotlin.math.abs(above072.baseDistance - below072.baseDistance) < 0.02f
        )

        var prevDist: Float? = null
        var aspect = 0.60
        while (aspect <= 0.8501) {
            val w = kotlin.math.round(aspect * 1000.0).toInt()
            val frame = TurntableFramingMath.computeFraming(bounds, viewportWidthPx = w, viewportHeightPx = 1000)
            prevDist?.let { prev ->
                assertTrue(
                    "Step jump too large at aspect=$aspect: prev=$prev curr=${frame.baseDistance}",
                    kotlin.math.abs(frame.baseDistance - prev) < 0.02f
                )
            }
            prevDist = frame.baseDistance
            aspect += 0.005
        }
    }

    @Test
    fun `turntable camera manipulator reports normalized pitch and zoom parallax safely`() {
        var lastPitch = 99f
        var lastZoom = 99f
        val manipulator = TurntableCameraManipulator(
            onCameraParallaxChanged = { p, z ->
                lastPitch = p
                lastZoom = z
            }
        )
        assertEquals(0f, manipulator.pitchNormalized, 1e-4f)
        assertEquals(1f, manipulator.visualZoom, 1e-4f)

        manipulator.doubleTapZoom(500, 500, zoomIn = true)
        assertTrue("doubleTapZoom should zoom in (> 1.0), got=$lastZoom", lastZoom > 1.2f)
        assertEquals(manipulator.visualZoom, lastZoom, 1e-4f)

        manipulator.grabBegin(500, 500, strafe = false)
        manipulator.grabUpdate(560, 620)
        manipulator.grabEnd()
        assertTrue("vertical drag should shift normalized pitch within [-1, 1], got=$lastPitch", lastPitch in -1f..1f && lastPitch != 0f)
    }
}
