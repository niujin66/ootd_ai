package com.ootd.ai

import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.AdaptiveAssetCache
import com.ootd.ai.data.GarmentAdaptRequest
import com.ootd.ai.data.GarmentAdaptResponse
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.data.StoreGarmentRef
import com.ootd.ai.data.StoreParser
import com.ootd.ai.data.TryOnEventState
import com.ootd.ai.ui.LayeredOutfitState
import com.ootd.ai.ui.SlotAdaptStatus
import com.ootd.ai.ui.TryOnLaunchConfig
import com.ootd.ai.ui.TryOnViewModel
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.nio.file.Files

class V21AdaptiveTryOnTest {

    private fun sampleAssets(): ActiveAssets {
        val g1 = GarmentOption("top-001", "炭黑短袖", "local/top-001.glb", "inner_top", 1)
        val g2 = GarmentOption("bottom-001", "米白工装裤", "local/bottom-001.glb", "bottom", 1)
        val g3 = GarmentOption("outer-001", "藏青卫衣", "local/outer-001.glb", "outerwear", 2, listOf("inner_top"))
        return ActiveAssets(
            sourceLabel = "本地",
            personId = "person-001",
            personDisplayName = "模特 01",
            personPath = "local/person-001.glb",
            catalogVersion = "ecommerce-v2-8sku",
            poseId = "standing-001",
            garments = listOf(g1, g2, g3)
        )
    }

    private fun fakeGlb(payload: String = "mesh-v1"): ByteArray {
        val hdr = byteArrayOf('g'.code.toByte(), 'l'.code.toByte(), 'T'.code.toByte(), 'F'.code.toByte(), 2, 0, 0, 0, 20, 0, 0, 0)
        return hdr + payload.toByteArray(Charsets.UTF_8)
    }

    @Test
    fun serializeAndParseGarmentAdaptModels() {
        val req = GarmentAdaptRequest(
            productId = "sku-outer-001",
            size = "xl",
            presetId = "preset-l",
            innerAdaptationKey = "abcdef0123456789abcdef01"
        )
        val raw = StoreParser.serializeGarmentAdaptRequest(req)
        assertTrue(raw.contains("\"product_id\":\"sku-outer-001\""))
        assertTrue(raw.contains("\"size\":\"XL\""))
        assertTrue(raw.contains("\"inner_adaptation_key\":\"abcdef0123456789abcdef01\""))

        val respJson = """
            {
              "cache_key": "0123456789abcdef0123456789abcdef01234567",
              "cached": true,
              "adapted_asset_url": "/v1/garments/adapted/0123456789abcdef0123456789abcdef01234567",
              "size_bytes": 123456,
              "glb_sha256": "deadbeef",
              "body_digest": "cafebabe",
              "confidence_level": "medium",
              "fit_warnings": ["胸围余量偏紧"],
              "disclaimer": "参考说明",
              "report": {
                "ease_cm": {"chest_cm": 5.5, "shoulder_cm": 2.0},
                "recommended_alternative": "XL",
                "collision_final": {"outer_surface_visible_clip_rate": 0.021}
              }
            }
        """.trimIndent()
        val parsed = StoreParser.parseGarmentAdaptResponse(respJson)
        assertTrue(parsed.cached)
        assertEquals("0123456789abcdef0123456789abcdef01234567", parsed.cacheKey)
        assertEquals(5.5, parsed.easeCm["chest_cm"] ?: 0.0, 0.001)
        assertEquals(0.021, parsed.outerClipRate ?: 0.0, 0.0001)
        assertEquals("XL", parsed.recommendedAlternative)
        assertEquals(listOf("胸围余量偏紧"), parsed.fitWarnings)
    }

    @Test
    fun independentSlotSizesAndCrossStoreMixMatchPreservedAcrossBodySwitch() {
        val vm = TryOnViewModel()
        val shopATop = StoreGarmentRef(
            productId = "sku-top-001", merchantId = "merchant-csu-atelier", shopName = "麓南原创",
            personId = "person-001", catalogVersion = "ecommerce-v2-8sku",
            assetId = "top-001", displayName = "炭黑短袖", slot = LayeredOutfitState.SLOT_INNER_TOP,
            selectedSize = "L"
        )
        val shopBBottom = StoreGarmentRef(
            productId = "sku-bottom-002", merchantId = "merchant-urban-craft", shopName = "轻工装严选",
            personId = "person-001", catalogVersion = "ecommerce-v2-8sku",
            assetId = "bottom-002", displayName = "靛蓝牛仔裤", slot = LayeredOutfitState.SLOT_BOTTOM,
            selectedSize = "S"
        )
        vm.bindSession(sampleAssets(), TryOnLaunchConfig(initialStoreGarments = listOf(shopATop, shopBBottom)))
        assertEquals("L", vm.sizeForSlot(LayeredOutfitState.SLOT_INNER_TOP))
        assertEquals("S", vm.sizeForSlot(LayeredOutfitState.SLOT_BOTTOM))
        assertEquals("M", vm.sizeForSlot(LayeredOutfitState.SLOT_OUTERWEAR))

        // 切换上衣尺码不影响下装与外套
        vm.selectSize("XL", LayeredOutfitState.SLOT_INNER_TOP)
        assertEquals("XL", vm.sizeForSlot(LayeredOutfitState.SLOT_INNER_TOP))
        assertEquals("S", vm.sizeForSlot(LayeredOutfitState.SLOT_BOTTOM))

        // 切换人体不丢失跨店商品引用与独立尺码
        vm.selectBodyPreset("preset-l")
        assertEquals("merchant-csu-atelier", vm.storeGarmentRefBySlot[LayeredOutfitState.SLOT_INNER_TOP]?.merchantId)
        assertEquals("merchant-urban-craft", vm.storeGarmentRefBySlot[LayeredOutfitState.SLOT_BOTTOM]?.merchantId)
        assertEquals("XL", vm.sizeForSlot(LayeredOutfitState.SLOT_INNER_TOP))
        assertEquals("S", vm.sizeForSlot(LayeredOutfitState.SLOT_BOTTOM))
    }

    @Test
    fun staleAsyncResponseRejectedAndFailureKeepsPreviousPath() {
        val vm = TryOnViewModel()
        vm.bindSession(sampleAssets(), TryOnLaunchConfig())
        val gen1 = vm.nextAdaptationGeneration()
        val resp1 = GarmentAdaptResponse("key-1", false, "/v1/garments/adapted/key-1", 100)
        assertTrue(vm.applyAdaptedSlotPath(LayeredOutfitState.SLOT_INNER_TOP, gen1, "/tmp/v1.glb", resp1))

        val gen2 = vm.nextAdaptationGeneration()
        val gen3 = vm.nextAdaptationGeneration()
        // 过期 gen2 结果不得覆盖最新状态
        assertFalse(vm.applyAdaptedSlotPath(LayeredOutfitState.SLOT_INNER_TOP, gen2, "/tmp/stale.glb", resp1.copy(cacheKey = "stale")))
        assertEquals("/tmp/v1.glb", vm.slotPathOverrides[LayeredOutfitState.SLOT_INNER_TOP])

        // 最新 gen3 失败时必须保留旧模型 /tmp/v1.glb
        assertTrue(vm.markSlotAdaptationError(LayeredOutfitState.SLOT_INNER_TOP, gen3, "网络超时"))
        assertEquals("/tmp/v1.glb", vm.slotPathOverrides[LayeredOutfitState.SLOT_INNER_TOP])
        assertEquals(SlotAdaptStatus.ERROR, vm.slotAdaptationState[LayeredOutfitState.SLOT_INNER_TOP]?.status)
    }

    @Test
    fun tryOnEventOnlyConfirmsAfterRenderWithStableEventId() {
        val vm = TryOnViewModel()
        val ref = StoreGarmentRef(
            productId = "sku-top-001", merchantId = "merchant-csu-atelier", shopName = "麓南原创",
            personId = "person-001", catalogVersion = "ecommerce-v2-8sku",
            assetId = "top-001", displayName = "炭黑短袖", slot = LayeredOutfitState.SLOT_INNER_TOP
        )
        vm.bindSession(sampleAssets(), TryOnLaunchConfig(initialStoreGarments = listOf(ref)))
        val gen = vm.nextAdaptationGeneration()
        val resp = GarmentAdaptResponse("k1", false, "/v1/garments/adapted/k1", 100)
        vm.applyAdaptedSlotPath(LayeredOutfitState.SLOT_INNER_TOP, gen, "/tmp/top-xl.glb", resp)

        val ev = vm.beginTryOnEvent("sku-top-001", LayeredOutfitState.SLOT_INNER_TOP, vm.selectedPresetId, gen)
        assertEquals(TryOnEventState.LOADING, ev.state)

        // 过期 generation 或错误路径不得确认
        assertNull(vm.confirmTryOnEventRendered(LayeredOutfitState.SLOT_INNER_TOP, "/tmp/top-xl.glb", gen - 1))
        assertNull(vm.confirmTryOnEventRendered(LayeredOutfitState.SLOT_INNER_TOP, "/tmp/other.glb", gen))

        val rendered = vm.confirmTryOnEventRendered(LayeredOutfitState.SLOT_INNER_TOP, "/tmp/top-xl.glb", gen)
        assertNotNull(rendered)
        assertEquals(ev.eventId, rendered?.eventId)
        assertEquals(TryOnEventState.RENDERED, rendered?.state)

        // 失败重试保持相同 eventId，成功后不再重复上报
        vm.markTryOnEventResult(rendered!!, false)
        val retry = vm.beginTryOnEvent("sku-top-001", LayeredOutfitState.SLOT_INNER_TOP, vm.selectedPresetId, gen)
        assertEquals(ev.eventId, retry.eventId)
        vm.markTryOnEventResult(retry, true)
        assertNull(vm.confirmTryOnEventRendered(LayeredOutfitState.SLOT_INNER_TOP, "/tmp/top-xl.glb", gen))
    }

    @Test
    fun adaptiveAssetCacheValidatesMagicShaAndPurgesCorrupt() {
        val dir = Files.createTempDirectory("ootd_v21_cache_test").toFile()
        try {
            val cache = AdaptiveAssetCache(dir)
            val bytes = fakeGlb("size-xl")
            val sha = AdaptiveAssetCache.sha256Hex(bytes)
            val target = cache.adaptiveFile("k-xl")
            cache.commitAtomic(target, bytes, sha)
            assertNotNull(cache.getValidFile(target, sha))
            // 摘要不匹配则判无效并自动清理
            assertNull(cache.getValidFile(target, "0000000000"))
            assertFalse(target.exists())

            // 非 glTF 字节拒绝写入
            var threw = false
            try {
                cache.commitAtomic(cache.adaptiveFile("bad"), "not-a-glb-file-content".toByteArray())
            } catch (_: IllegalArgumentException) {
                threw = true
            }
            assertTrue(threw)
        } finally {
            dir.deleteRecursively()
        }
    }
}
