package com.ootd.ai.data

import org.json.JSONArray
import org.json.JSONObject

/**
 * 衣序 2.0 电商化数据模型与纯 JSON 解析器（对齐 server/app.py 契约）。
 *
 * 所有商品价格、名称、店铺与尺码均来自服务端或缓存 JSON，严禁硬编码在 UI 组件中。
 */
data class StoreProduct(
    val productId: String,
    val merchantId: String,
    val shopName: String,
    val personId: String,
    val catalogVersion: String,
    val assetId: String,
    val displayName: String,
    val slot: String,
    val brand: String,
    val priceCents: Long,
    val currency: String = "CNY",
    val fabric: String = "",
    val careTip: String = "",
    val styleTip: String = "",
    val tags: List<String> = emptyList(),
    val sizeChart: Map<String, Map<String, Double>> = emptyMap(),
    val listingStatus: String = "published",
    val tryonCount: Int = 0,
    val assetUrl: String = ""
) {
    fun formattedPrice(): String {
        val safe = priceCents.coerceAtLeast(0L)
        val yuan = safe / 100
        val cents = safe % 100
        val num = if (cents == 0L) "$yuan" else "$yuan.${cents.toString().padStart(2, '0')}"
        return if (currency.equals("CNY", ignoreCase = true)) "¥$num" else "${currency.uppercase()} $num"
    }
}

data class BodyPresetOption(
    val presetId: String,
    val presetKind: String,
    val displayName: String,
    val heightCm: Double,
    val weightKg: Double,
    val chestCm: Double,
    val waistCm: Double,
    val hipCm: Double,
    val shoulderCm: Double,
    val bodyPersonId: String,
    val bodyAssetUrl: String? = null,
    val assetAvailable: Boolean = false
)

data class FitRegionDetail(
    val region: String,
    val easeCm: Double?,
    val label: String
)

data class FitEvaluateResponse(
    val productId: String,
    val recommendedSize: String,
    val alternativeSize: String?,
    val fitSummary: String,
    val explanation: String,
    val details: List<FitRegionDetail>,
    val risks: List<String>,
    val dataCompleteness: Double,
    val disclaimer: String
)

data class GenerateBodyRequest(
    val personId: String? = null,
    val displayName: String? = null,
    val heightCm: Double,
    val weightKg: Double,
    val chestCm: Double,
    val waistCm: Double,
    val hipCm: Double,
    val shoulderCm: Double? = null,
    val engine: String = "auto",
    val registerPreset: Boolean = true
)

data class GenerateBodyResponse(
    val personId: String,
    val catalogVersion: String,
    val assetUrl: String,
    val presetId: String?,
    val generationEngine: String,
    val neckSeamMaxGapM: Double,
    val disclaimer: String
)

data class OutfitShareResponse(
    val shareId: String,
    val shareUrl: String,
    val expiresAt: String,
    val shareBodyMode: String
)

object StoreParser {

    fun parseProducts(json: String): List<StoreProduct> {
        val root = JSONObject(json)
        val arr = root.optJSONArray("products") ?: return emptyList()
        return buildList {
            for (i in 0 until arr.length()) {
                val obj = arr.optJSONObject(i) ?: continue
                val pid = obj.optString("product_id").trim()
                val aid = obj.optString("asset_id").trim()
                if (pid.isEmpty() || aid.isEmpty()) continue
                add(
                    StoreProduct(
                        productId = pid,
                        merchantId = obj.optString("merchant_id").trim(),
                        shopName = obj.optString("shop_name").ifBlank { obj.optString("merchant_id").ifBlank { "衣序合作店铺" } },
                        personId = obj.optString("person_id", "person-001").ifBlank { "person-001" },
                        catalogVersion = obj.optString("catalog_version"),
                        assetId = aid,
                        displayName = obj.optString("display_name").ifBlank { pid },
                        slot = obj.optString("slot", "inner_top").ifBlank { "inner_top" },
                        brand = obj.optString("brand"),
                        priceCents = obj.optLong("price_cents", 0L),
                        currency = obj.optString("currency", "CNY").ifBlank { "CNY" },
                        fabric = obj.optString("fabric"),
                        careTip = obj.optString("care_tip"),
                        styleTip = obj.optString("style_tip"),
                        tags = parseStringList(obj.optJSONArray("tags")),
                        sizeChart = parseSizeChart(obj.optJSONObject("size_chart")),
                        listingStatus = obj.optString("listing_status", "published"),
                        tryonCount = obj.optInt("tryon_count", 0),
                        assetUrl = obj.optString("url")
                    )
                )
            }
        }
    }

    fun parseBodyPresets(json: String): List<BodyPresetOption> {
        val root = JSONObject(json)
        val arr = root.optJSONArray("presets") ?: return emptyList()
        return buildList {
            for (i in 0 until arr.length()) {
                val obj = arr.optJSONObject(i) ?: continue
                val id = obj.optString("preset_id").trim()
                if (id.isEmpty()) continue
                add(
                    BodyPresetOption(
                        presetId = id,
                        presetKind = obj.optString("preset_kind", "standard"),
                        displayName = obj.optString("display_name").ifBlank { id },
                        heightCm = obj.optDouble("height_cm", 170.0),
                        weightKg = obj.optDouble("weight_kg", 62.0),
                        chestCm = obj.optDouble("chest_cm", 90.0),
                        waistCm = obj.optDouble("waist_cm", 74.0),
                        hipCm = obj.optDouble("hip_cm", 92.0),
                        shoulderCm = obj.optDouble("shoulder_cm", 44.0),
                        bodyPersonId = obj.optString("body_person_id").ifBlank { id },
                        bodyAssetUrl = obj.optString("body_asset_url").ifBlank { null },
                        assetAvailable = obj.optBoolean("asset_available", false)
                    )
                )
            }
        }
    }

    fun parseFitEvaluation(json: String): FitEvaluateResponse {
        val obj = JSONObject(json)
        val detailsObj = obj.optJSONObject("details") ?: JSONObject()
        val details = buildList {
            val keys = detailsObj.keys()
            while (keys.hasNext()) {
                val k = keys.next()
                val d = detailsObj.optJSONObject(k) ?: continue
                val ease = if (d.has("ease_cm") && !d.isNull("ease_cm")) d.optDouble("ease_cm") else null
                add(FitRegionDetail(region = k, easeCm = ease, label = d.optString("label")))
            }
        }
        return FitEvaluateResponse(
            productId = obj.optString("product_id"),
            recommendedSize = obj.optString("recommended_size"),
            alternativeSize = obj.optString("alternative_size").ifBlank { null },
            fitSummary = obj.optString("fit_summary"),
            explanation = obj.optString("explanation").ifBlank { obj.optString("fit_summary") },
            details = details,
            risks = parseStringList(obj.optJSONArray("risks")),
            dataCompleteness = obj.optDouble("data_completeness", 1.0),
            disclaimer = obj.optString("disclaimer")
        )
    }

    fun parseGenerateBody(json: String): GenerateBodyResponse {
        val obj = JSONObject(json)
        return GenerateBodyResponse(
            personId = obj.optString("person_id"),
            catalogVersion = obj.optString("catalog_version"),
            assetUrl = obj.optString("asset_url"),
            presetId = obj.optString("preset_id").ifBlank { null },
            generationEngine = obj.optString("generation_engine", "parametric-deform"),
            neckSeamMaxGapM = obj.optDouble("neck_seam_max_gap_m", 0.0),
            disclaimer = obj.optString("disclaimer")
        )
    }

    fun parseOutfitShare(json: String): OutfitShareResponse {
        val obj = JSONObject(json)
        return OutfitShareResponse(
            shareId = obj.optString("share_id"),
            shareUrl = obj.optString("share_url"),
            expiresAt = obj.optString("expires_at"),
            shareBodyMode = obj.optString("share_body_mode", "public_preset")
        )
    }

    /** 按身高体重快速估算三围与肩宽（仅供快速体验模式，UI 显式提示估算免责）。 */
    fun estimateBodyFromHeightWeight(heightCm: Double, weightKg: Double): GenerateBodyRequest {
        val h = heightCm.coerceIn(140.0, 210.0)
        val w = weightKg.coerceIn(35.0, 150.0)
        val bmi = w / ((h / 100.0) * (h / 100.0))
        val delta = (bmi - 21.3).coerceIn(-6.0, 12.0)
        val chest = (88.0 + (h - 168.0) * 0.45 + delta * 2.1).coerceIn(65.0, 140.0)
        val waist = (74.0 + (h - 168.0) * 0.25 + delta * 2.6).coerceIn(50.0, 135.0)
        val hip = (90.0 + (h - 168.0) * 0.30 + delta * 1.9).coerceIn(70.0, 145.0)
        val shoulder = (43.0 + (h - 168.0) * 0.16 + delta * 0.45).coerceIn(34.0, 60.0)
        return GenerateBodyRequest(
            displayName = "快速估算体型 (${h.toInt()}cm/${w.toInt()}kg)",
            heightCm = h,
            weightKg = w,
            chestCm = kotlin.math.round(chest * 2) / 2.0,
            waistCm = kotlin.math.round(waist * 2) / 2.0,
            hipCm = kotlin.math.round(hip * 2) / 2.0,
            shoulderCm = kotlin.math.round(shoulder * 2) / 2.0,
            engine = "auto",
            registerPreset = true
        )
    }

    private fun parseStringList(arr: JSONArray?): List<String> {
        if (arr == null) return emptyList()
        return buildList {
            for (i in 0 until arr.length()) {
                val s = arr.optString(i).trim()
                if (s.isNotEmpty()) add(s)
            }
        }
    }

    private fun parseSizeChart(obj: JSONObject?): Map<String, Map<String, Double>> {
        if (obj == null) return emptyMap()
        val out = linkedMapOf<String, Map<String, Double>>()
        val keys = obj.keys()
        while (keys.hasNext()) {
            val sizeKey = keys.next()
            val dims = obj.optJSONObject(sizeKey) ?: continue
            val map = linkedMapOf<String, Double>()
            val dKeys = dims.keys()
            while (dKeys.hasNext()) {
                val dk = dKeys.next()
                val v = dims.optDouble(dk, Double.NaN)
                if (v.isFinite() && v > 0) map[dk] = v
            }
            if (map.isNotEmpty()) out[sizeKey] = map
        }
        return out
    }
}
