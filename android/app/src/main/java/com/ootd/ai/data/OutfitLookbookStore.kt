package com.ootd.ai.data

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

/** 一套保存的穿搭方案（支持内置模板与用户在试衣间收藏的搭配）。 */
data class SavedOutfit(
    val id: String,
    val title: String,
    val scene: String,
    val preference: String,
    val garmentIds: List<String>,
    val reason: String = "",
    val createdAtMs: Long = 0L,
    val isBuiltIn: Boolean = false
)

/** 纯 Kotlin + org.json 编解码与去重逻辑，无 Android Context 依赖，供 JVM 单元测试验证。 */
object OutfitLookbookCodec {

    fun builtInPresets(): List<SavedOutfit> = listOf(
        SavedOutfit(
            id = "preset-commute-layered",
            title = "通勤叠穿 · 藏青层次",
            scene = "上班",
            preference = "优先浅色",
            garmentIds = listOf("top-002", "bottom-001", "outer-001"),
            reason = "藏青立领开襟外套叠穿浅灰印花短袖与米白工装裤，领口与前襟保留通透呼吸感。",
            createdAtMs = 1L,
            isBuiltIn = true
        ),
        SavedOutfit(
            id = "preset-urban-zip",
            title = "都市利落 · 深灰夹克",
            scene = "通勤",
            preference = "深色稳重",
            garmentIds = listOf("top-001", "bottom-002", "outer-002"),
            reason = "深灰防风拉链夹克搭配炭黑短袖与靛蓝水洗直筒牛仔，线条干脆耐看。",
            createdAtMs = 2L,
            isBuiltIn = true
        ),
        SavedOutfit(
            id = "preset-clean-daily",
            title = "清透日常 · 白 T 牛仔",
            scene = "休闲",
            preference = "清爽简约",
            garmentIds = listOf("top-002", "bottom-002"),
            reason = "双纱纯棉浅灰短袖搭原色靛蓝直筒牛仔裤，轻量耐看，不显冗余。",
            createdAtMs = 3L,
            isBuiltIn = true
        )
    )

    fun encode(items: List<SavedOutfit>): String {
        val arr = JSONArray()
        for (item in items) {
            val obj = JSONObject()
                .put("id", item.id)
                .put("title", item.title)
                .put("scene", item.scene)
                .put("preference", item.preference)
                .put("reason", item.reason)
                .put("created_at_ms", item.createdAtMs)
                .put("garment_ids", JSONArray(item.garmentIds))
            arr.put(obj)
        }
        return arr.toString()
    }

    fun decode(raw: String?): List<SavedOutfit> {
        if (raw.isNullOrBlank()) return emptyList()
        return runCatching {
            val arr = JSONArray(raw)
            buildList {
                for (i in 0 until arr.length()) {
                    val obj = arr.optJSONObject(i) ?: continue
                    val id = obj.optString("id").trim()
                    val title = obj.optString("title").trim()
                    val gArr = obj.optJSONArray("garment_ids") ?: continue
                    val gIds = buildList {
                        for (j in 0 until gArr.length()) {
                            val gid = gArr.optString(j).trim()
                            if (gid.isNotEmpty()) add(gid)
                        }
                    }.distinct()
                    if (id.isNotEmpty() && title.isNotEmpty() && gIds.isNotEmpty()) {
                        add(
                            SavedOutfit(
                                id = id,
                                title = title,
                                scene = obj.optString("scene").trim(),
                                preference = obj.optString("preference").trim(),
                                garmentIds = gIds,
                                reason = obj.optString("reason").trim(),
                                createdAtMs = obj.optLong("created_at_ms", 0L),
                                isBuiltIn = false
                            )
                        )
                    }
                }
            }
        }.getOrDefault(emptyList())
    }

    /** 插入或更新收藏方案：同一套衣物组合去重并置顶，最多保留 20 条。 */
    fun upsertOutfit(existing: List<SavedOutfit>, incoming: SavedOutfit, maxEntries: Int = 20): List<SavedOutfit> {
        val incomingSig = incoming.garmentIds.distinct().sorted()
        if (incomingSig.isEmpty()) return existing
        val filtered = existing.filterNot { it.id == incoming.id || it.garmentIds.distinct().sorted() == incomingSig }
        return (listOf(incoming.copy(garmentIds = incoming.garmentIds.distinct(), isBuiltIn = false)) + filtered)
            .take(maxEntries)
    }
}

/** 搭配灵感集本地持久化（SharedPreferences）。 */
class OutfitLookbookStore(context: Context) {
    private val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    fun loadCustom(): List<SavedOutfit> =
        OutfitLookbookCodec.decode(prefs.getString(KEY_SAVED_OUTFITS, null))

    fun loadAll(): List<SavedOutfit> =
        loadCustom() + OutfitLookbookCodec.builtInPresets()

    fun saveOutfit(outfit: SavedOutfit): List<SavedOutfit> {
        val updated = OutfitLookbookCodec.upsertOutfit(loadCustom(), outfit)
        prefs.edit().putString(KEY_SAVED_OUTFITS, OutfitLookbookCodec.encode(updated)).apply()
        return updated + OutfitLookbookCodec.builtInPresets()
    }

    fun deleteCustomOutfit(id: String): List<SavedOutfit> {
        val updated = loadCustom().filterNot { it.id == id }
        prefs.edit().putString(KEY_SAVED_OUTFITS, OutfitLookbookCodec.encode(updated)).apply()
        return updated + OutfitLookbookCodec.builtInPresets()
    }

    companion object {
        private const val PREFS_NAME = "ootd_lookbook_prefs"
        private const val KEY_SAVED_OUTFITS = "saved_outfits_json"
    }
}
