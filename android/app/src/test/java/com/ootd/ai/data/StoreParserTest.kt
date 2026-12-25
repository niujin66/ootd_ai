package com.ootd.ai.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

class StoreParserTest {

    @Test
    fun parseProductsAndPriceFormatting() {
        val json = """
            {
              "total": 2,
              "products": [
                {
                  "product_id": "sku-top-001",
                  "merchant_id": "shop-a",
                  "shop_name": "麓南原创",
                  "person_id": "person-001",
                  "catalog_version": "ecommerce-v2-8sku",
                  "asset_id": "top-001",
                  "display_name": "炭黑重磅短袖",
                  "slot": "inner_top",
                  "brand": "麓南原创",
                  "price_cents": 11900,
                  "currency": "CNY",
                  "fabric": "100% 纯棉",
                  "size_chart": {"M": {"chest_cm": 99.0, "length_cm": 69.0}}
                },
                {
                  "product_id": "sku-half",
                  "asset_id": "top-002",
                  "price_cents": 12950,
                  "currency": "CNY"
                }
              ]
            }
        """.trimIndent()
        val list = StoreParser.parseProducts(json)
        assertEquals(2, list.size)
        assertEquals("¥119", list[0].formattedPrice())
        assertEquals("¥129.50", list[1].formattedPrice())
        assertEquals(99.0, list[0].sizeChart["M"]?.get("chest_cm") ?: 0.0, 1e-6)
    }

    @Test
    fun parseBodyPresetsFitAndGenerateBody() {
        val presets = StoreParser.parseBodyPresets(
            """{"presets":[{"preset_id":"preset-m","preset_kind":"standard","display_name":"标准 M","height_cm":175,"weight_kg":66,"chest_cm":92,"waist_cm":76,"hip_cm":92,"shoulder_cm":44.5,"body_person_id":"preset-m","asset_available":true}]}"""
        )
        assertEquals(1, presets.size)
        assertTrue(presets[0].assetAvailable)

        val fit = StoreParser.parseFitEvaluation(
            """{"product_id":"sku-top-001","recommended_size":"M","alternative_size":"L","fit_summary":"合身","explanation":"推荐 M 码","details":{"chest":{"ease_cm":7.0,"label":"合身舒适"}},"risks":[],"data_completeness":1.0,"disclaimer":"参考"}"""
        )
        assertEquals("M", fit.recommendedSize)
        assertEquals("L", fit.alternativeSize)
        assertEquals(1, fit.details.size)

        val gen = StoreParser.parseGenerateBody(
            """{"person_id":"custom-01","catalog_version":"user-1","asset_url":"/v1/assets/custom-01/user-1/custom-01","preset_id":"custom-01","generation_engine":"parametric-deform","neck_seam_max_gap_m":0.00002,"disclaimer":"估算"}"""
        )
        assertEquals("custom-01", gen.personId)
        assertEquals("parametric-deform", gen.generationEngine)
        assertNotNull(gen.presetId)

        val share = StoreParser.parseOutfitShare(
            """{"share_id":"abc123","share_url":"/share/abc123","expires_at":"2026-12-31T00:00:00Z","share_body_mode":"public_preset"}"""
        )
        assertEquals("abc123", share.shareId)
        assertFalse(share.shareBodyMode.isBlank())
    }

    @Test
    fun estimateBodyFromHeightWeightStaysInValidBounds() {
        val small = StoreParser.estimateBodyFromHeightWeight(150.0, 42.0)
        val large = StoreParser.estimateBodyFromHeightWeight(195.0, 95.0)
        assertTrue(large.chestCm > small.chestCm)
        assertTrue(large.waistCm > small.waistCm)
        assertTrue(large.hipCm > small.hipCm)
        assertTrue(small.chestCm in 65.0..140.0)
        assertTrue(large.waistCm in 50.0..135.0)
    }
}
