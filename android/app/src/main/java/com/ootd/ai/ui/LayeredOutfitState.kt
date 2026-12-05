package com.ootd.ai.ui

import com.ootd.ai.data.GarmentOption
import com.ootd.ai.data.RecommendationResult

/**
 * 多槽位分层穿搭状态（第 1 层 inner_top / bottom，第 2 层 outerwear）。
 * 保持纯 Kotlin 无 Android 依赖，供 TryOnScreen 与 JVM 单元测试共用。
 */
data class LayeredOutfitSelection(
    val slotAssignments: Map<String, String> = emptyMap()
) {
    fun idFor(slot: String): String? = slotAssignments[slot]
}

object LayeredOutfitState {

    const val SLOT_INNER_TOP = "inner_top"
    const val SLOT_OUTERWEAR = "outerwear"
    const val SLOT_BOTTOM = "bottom"

    val SLOT_ORDER: List<String> = listOf(SLOT_INNER_TOP, SLOT_OUTERWEAR, SLOT_BOTTOM)

    fun slotDisplayTitle(slot: String): String = when (slot) {
        SLOT_INNER_TOP -> "内搭 L1"
        SLOT_OUTERWEAR -> "外套 L2"
        SLOT_BOTTOM -> "裤装 L1"
        else -> slot
    }

    /** 目录包含至少 2 个槽位时启用分层多槽位面板；旧单槽位包保持极简列表。 */
    fun isMultiSlot(garments: List<GarmentOption>): Boolean =
        garments.map { it.slot }.distinct().size > 1

    /** 默认穿第一件内搭 + 第一条裤子；外套默认不穿，方便用户一键点击试穿覆盖对比。 */
    fun initialSelection(garments: List<GarmentOption>): LayeredOutfitSelection {
        if (!isMultiSlot(garments)) {
            val first = garments.firstOrNull() ?: return LayeredOutfitSelection()
            return LayeredOutfitSelection(mapOf(first.slot to first.assetId))
        }
        val selected = linkedMapOf<String, String>()
        garments.firstOrNull { it.slot == SLOT_INNER_TOP }?.let { selected[SLOT_INNER_TOP] = it.assetId }
        garments.firstOrNull { it.slot == SLOT_BOTTOM }?.let { selected[SLOT_BOTTOM] = it.assetId }
        if (selected.isEmpty()) {
            garments.firstOrNull()?.let { selected[it.slot] = it.assetId }
        }
        return LayeredOutfitSelection(selected)
    }

    fun selectGarment(
        current: LayeredOutfitSelection,
        garment: GarmentOption
    ): LayeredOutfitSelection = LayeredOutfitSelection(
        current.slotAssignments.toMutableMap().apply { put(garment.slot, garment.assetId) }
    )

    fun clearSlot(
        current: LayeredOutfitSelection,
        slot: String
    ): LayeredOutfitSelection = LayeredOutfitSelection(
        current.slotAssignments.toMutableMap().apply { remove(slot) }
    )

    /** 将服务端返回的套装 ID 列表或单件 ID 应用到当前分层槽位。 */
    fun applyRecommendation(
        current: LayeredOutfitSelection,
        result: RecommendationResult,
        garments: List<GarmentOption>
    ): LayeredOutfitSelection {
        val byId = garments.associateBy { it.assetId }
        val ids = if (result.outfitGarmentIds.isNotEmpty()) {
            result.outfitGarmentIds
        } else {
            listOfNotNull(result.garmentId)
        }
        val next = current.slotAssignments.toMutableMap()
        val recommendedSlots = mutableSetOf<String>()
        for (id in ids) {
            val g = byId[id] ?: continue
            next[g.slot] = g.assetId
            recommendedSlots.add(g.slot)
        }
        // 套装未包含外套时脱掉旧外套，避免残留上一套的外套
        if (ids.size > 1 && SLOT_OUTERWEAR !in recommendedSlots) {
            next.remove(SLOT_OUTERWEAR)
        }
        return LayeredOutfitSelection(next)
    }

    /** 严格按 layer 升序（L1 内搭/下装 -> L2 外套）返回要渲染的衣物列表。 */
    fun orderedVisibleGarments(
        selection: LayeredOutfitSelection,
        garments: List<GarmentOption>
    ): List<GarmentOption> {
        val byId = garments.associateBy { it.assetId }
        return selection.slotAssignments.values
            .mapNotNull { byId[it] }
            .distinctBy { it.assetId }
            .sortedWith(compareBy<GarmentOption>({ it.layer }, { it.slot }, { it.assetId }))
    }

    /** 当高图层外套覆盖了已选低图层内搭时，生成可读中文分层提示。 */
    fun coverageNotice(
        selection: LayeredOutfitSelection,
        garments: List<GarmentOption>
    ): String? {
        val visible = orderedVisibleGarments(selection, garments)
        if (visible.isEmpty()) return null
        val bySlot = visible.associateBy { it.slot }
        val outer = visible.firstOrNull { it.layer >= 2 && it.coversSlots.isNotEmpty() } ?: return null
        val coveredNames = outer.coversSlots.mapNotNull { coveredSlot ->
            bySlot[coveredSlot]?.let { "${it.label}(L${it.layer})" }
        }
        if (coveredNames.isEmpty()) return null
        return "${outer.label}(L${outer.layer}) 已覆盖 ${coveredNames.joinToString("、")}，领口/前襟保留层次外露"
    }
}
