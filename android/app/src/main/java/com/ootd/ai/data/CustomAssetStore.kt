package com.ootd.ai.data

import android.content.Context
import android.graphics.Bitmap
import com.ootd.ai.ui.GarmentUiCatalog
import com.ootd.ai.ui.GarmentVisualMeta
import com.ootd.ai.ui.LayeredOutfitState
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

data class CustomStoredItem(
    val assetId: String,
    val assetType: String,
    val displayName: String,
    val slot: String,
    val styleTag: String,
    val fabricNote: String,
    val primaryColorArgb: Long,
    val glbPath: String,
    val thumbPath: String?,
    val createdAtMs: Long,
    val active: Boolean = false
)

/**
 * 本地持久化管理用户导入的自定义人台、外部 .glb 成衣与照片定制 3D 成衣。
 * 落盘在 `filesDir/custom-studio/`，自动经过 GlbProbe 校验与 GlbSanitizer 净化。
 */
class CustomAssetStore(private val context: Context) {

    private val rootDir = File(context.filesDir, "custom-studio").apply { mkdirs() }
    private val modelsDir = File(rootDir, "models").apply { mkdirs() }
    private val thumbsDir = File(rootDir, "thumbs").apply { mkdirs() }
    private val indexFile = File(rootDir, "custom_assets.json")

    fun loadAll(): List<CustomStoredItem> {
        if (!indexFile.isFile) return emptyList()
        return runCatching {
            val arr = JSONArray(indexFile.readText(Charsets.UTF_8))
            buildList {
                for (i in 0 until arr.length()) {
                    val obj = arr.optJSONObject(i) ?: continue
                    val id = obj.optString("asset_id").trim()
                    val glbPath = obj.optString("glb_path").trim()
                    if (id.isEmpty() || !File(glbPath).isFile) continue
                    val thumbRaw = obj.optString("thumb_path").trim()
                    add(
                        CustomStoredItem(
                            assetId = id,
                            assetType = obj.optString("asset_type", "garment"),
                            displayName = obj.optString("display_name", id),
                            slot = obj.optString("slot", LayeredOutfitState.SLOT_INNER_TOP),
                            styleTag = obj.optString("style_tag", "自定义"),
                            fabricNote = obj.optString("fabric_note", "个人上传"),
                            primaryColorArgb = obj.optLong("primary_color", 0xFF485264L),
                            glbPath = glbPath,
                            thumbPath = thumbRaw.takeIf { it.isNotEmpty() && File(it).isFile },
                            createdAtMs = obj.optLong("created_at_ms", 0L),
                            active = obj.optBoolean("active", false)
                        )
                    )
                }
            }.sortedByDescending { it.createdAtMs }
        }.getOrDefault(emptyList())
    }

    private fun saveAll(items: List<CustomStoredItem>) {
        val arr = JSONArray()
        for (item in items) {
            arr.put(
                JSONObject()
                    .put("asset_id", item.assetId)
                    .put("asset_type", item.assetType)
                    .put("display_name", item.displayName)
                    .put("slot", item.slot)
                    .put("style_tag", item.styleTag)
                    .put("fabric_note", item.fabricNote)
                    .put("primary_color", item.primaryColorArgb)
                    .put("glb_path", item.glbPath)
                    .put("thumb_path", item.thumbPath ?: "")
                    .put("created_at_ms", item.createdAtMs)
                    .put("active", item.active)
            )
        }
        val tmp = File(rootDir, "custom_assets.json.tmp")
        tmp.writeText(arr.toString(), Charsets.UTF_8)
        tmp.renameTo(indexFile)
    }

    fun importCustomGlb(
        rawBytes: ByteArray,
        assetType: String,
        displayName: String,
        slot: String
    ): CustomStoredItem {
        val prefix = if (assetType == "person") "custom-person" else "custom-glb"
        val id = "$prefix-${System.currentTimeMillis().toString(36)}"
        val destFile = File(modelsDir, "$id.glb")
        val tmpFile = File(modelsDir, "$id.tmp")
        try {
            tmpFile.writeBytes(rawBytes)
            GlbProbe.probe(tmpFile)
            GlbSanitizer.sanitizeInPlace(tmpFile)
            GlbProbe.probe(tmpFile)
            tmpFile.renameTo(destFile)
        } catch (t: Throwable) {
            tmpFile.delete()
            throw t
        }

        val cleanName = displayName.trim().ifEmpty { if (assetType == "person") "我的三维分身" else "自定义成衣" }
        val effectiveSlot = if (assetType == "person") "body" else slot
        val newItem = CustomStoredItem(
            assetId = id,
            assetType = assetType,
            displayName = cleanName,
            slot = effectiveSlot,
            styleTag = "自定义 3D",
            fabricNote = if (assetType == "person") "个人三维人台" else "自定义 GLB · ${GarmentUiCatalog.slotSimpleTitle(effectiveSlot)}",
            primaryColorArgb = 0xFF485264L,
            glbPath = destFile.absolutePath,
            thumbPath = null,
            createdAtMs = System.currentTimeMillis(),
            active = assetType == "person"
        )

        val current = loadAll().map {
            if (assetType == "person" && it.assetType == "person") it.copy(active = false) else it
        }
        saveAll(listOf(newItem) + current)
        return newItem
    }

    fun createGarmentFromPhoto(
        templatePath: String,
        photoBitmap: Bitmap,
        displayName: String,
        slot: String,
        chestPrintOnly: Boolean
    ): CustomStoredItem {
        val templateBytes = if (templatePath.startsWith("/")) {
            File(templatePath).readBytes()
        } else {
            context.assets.open(templatePath).use { it.readBytes() }
        }
        val baked = GarmentPhotoAtlasBaker.bakeFromPhoto(photoBitmap, chestPrintOnly = chestPrintOnly)
        val outGlbBytes = CustomGlbGarmentBuilder.bakePhotoOntoTemplateGlb(templateBytes, baked.atlasJpegBytes)

        val id = "custom-photo-${System.currentTimeMillis().toString(36)}"
        val glbFile = File(modelsDir, "$id.glb")
        val tmpFile = File(modelsDir, "$id.tmp")
        val thumbFile = File(thumbsDir, "$id.png")
        try {
            tmpFile.writeBytes(outGlbBytes)
            GlbProbe.probe(tmpFile)
            tmpFile.renameTo(glbFile)
            thumbFile.writeBytes(baked.thumbnailPngBytes)
        } catch (t: Throwable) {
            tmpFile.delete()
            thumbFile.delete()
            throw t
        }

        val cleanName = displayName.trim().ifEmpty { "照片定制衣物" }
        val newItem = CustomStoredItem(
            assetId = id,
            assetType = "garment",
            displayName = cleanName,
            slot = slot,
            styleTag = "照片定制",
            fabricNote = "个人照片定制 · ${GarmentUiCatalog.slotSimpleTitle(slot)}",
            primaryColorArgb = baked.primaryColorArgb,
            glbPath = glbFile.absolutePath,
            thumbPath = thumbFile.absolutePath,
            createdAtMs = System.currentTimeMillis(),
            active = false
        )
        saveAll(listOf(newItem) + loadAll())
        return newItem
    }

    fun setActivePerson(assetId: String?) {
        val updated = loadAll().map {
            if (it.assetType == "person") it.copy(active = (assetId != null && it.assetId == assetId)) else it
        }
        saveAll(updated)
    }

    fun deleteItem(assetId: String) {
        val current = loadAll()
        val victim = current.firstOrNull { it.assetId == assetId }
        if (victim != null) {
            File(victim.glbPath).delete()
            victim.thumbPath?.let { File(it).delete() }
        }
        saveAll(current.filterNot { it.assetId == assetId })
    }

    fun mergeInto(base: ActiveAssets): ActiveAssets {
        val all = loadAll()
        if (all.isEmpty()) return base
        val customPerson = all.firstOrNull { it.assetType == "person" && it.active }
        val existingIds = base.garments.map { it.assetId }.toSet()
        val customGarments = all
            .filter { it.assetType == "garment" && it.assetId !in existingIds }
            .map { item ->
                GarmentOption(
                    assetId = item.assetId,
                    label = item.displayName,
                    path = item.glbPath,
                    slot = item.slot,
                    layer = if (item.slot == LayeredOutfitState.SLOT_OUTERWEAR) 2 else 1,
                    coversSlots = if (item.slot == LayeredOutfitState.SLOT_OUTERWEAR) listOf("inner_top") else emptyList()
                )
            }
        return base.copy(
            personPath = customPerson?.glbPath ?: base.personPath,
            garments = customGarments + base.garments
        )
    }

    fun thumbnailFileMap(): Map<String, String> =
        loadAll().mapNotNull { item -> item.thumbPath?.let { item.assetId to it } }.toMap()

    fun visualMetaMap(): Map<String, GarmentVisualMeta> =
        loadAll()
            .filter { it.assetType == "garment" }
            .associate { item ->
                item.assetId to GarmentVisualMeta(
                    shortName = item.displayName.take(7),
                    miniName = item.displayName.take(4),
                    fabricNote = item.fabricNote,
                    styleTag = item.styleTag,
                    primaryColorArgb = item.primaryColorArgb,
                    secondaryColorArgb = item.primaryColorArgb,
                    hasWeavePattern = false
                )
            }
}
