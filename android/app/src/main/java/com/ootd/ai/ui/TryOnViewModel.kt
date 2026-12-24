package com.ootd.ai.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.data.RecommendationGuard
import com.ootd.ai.data.RecommendationResult
import java.util.UUID

enum class StudioPanelMode(val title: String) {
    LAYERS("试衣间"),
    AI_STYLIST("AI 搭配")
}

enum class StudioLightPreset(val shortLabel: String, val label: String, val isDark: Boolean) {
    GALLERY("柔光", "柔光暖白", false),
    MIST("雾面", "雾面冷灰", false),
    OBSIDIAN("暗调", "暗调画廊", true)
}

data class RecommendationTicket(
    val seqAtStart: Int,
    val catalogVersionAtStart: String,
    val requestId: String
)

/**
 * 3D 试衣工作室状态载体（B-1 架构拆分）。
 *
 * 承载当前试穿槽位、展示台控制开关、面板模式、体型预设、来源筛选与 AI 推荐状态。
 * 绑定在 Activity 作用域 ViewModel 中，屏幕旋转 / 重建后不丢失用户已选单品与会话状态。
 */
class TryOnViewModel : ViewModel() {

    var boundSessionKey by mutableStateOf<String?>(null)
        private set

    var boundPersonId by mutableStateOf<String?>(null)
        private set

    var boundCatalogVersion by mutableStateOf<String?>(null)
        private set

    var selection by mutableStateOf(LayeredOutfitSelection())
        private set

    var activeSlot by mutableStateOf(LayeredOutfitState.SLOT_INNER_TOP)
        private set

    var panelMode by mutableStateOf(StudioPanelMode.LAYERS)
        private set

    var panelCollapsed by mutableStateOf(false)
        private set

    var lightPreset by mutableStateOf(StudioLightPreset.GALLERY)
        private set

    var autoRotateEnabled by mutableStateOf(false)
        private set

    var sceneText by mutableStateOf("上班")
        private set

    var preferenceText by mutableStateOf("优先浅色")
        private set

    var recommending by mutableStateOf(false)
        private set

    var recommendation by mutableStateOf<RecommendationResult?>(null)
        private set

    var recommendationError by mutableStateOf<String?>(null)
        private set

    var garmentError by mutableStateOf<String?>(null)
        private set

    var operationSeq by mutableIntStateOf(0)
        private set

    // B-3 电商扩展预留状态（S/M/L/个人体型预设 + 商城新款/我的旧衣筛选 + 尺码评估摘要）
    var selectedPresetId by mutableStateOf("person-001")
        private set

    var catalogSourceFilter by mutableStateOf("all")
        private set

    var fitEvaluationSummary by mutableStateOf<String?>(null)
        private set

    var selectedSize by mutableStateOf("M")
        private set

    var bodySwitchSeq by mutableIntStateOf(0)
        private set

    private val undoStack = ArrayDeque<LayeredOutfitSelection>()

    val canUndo: Boolean
        get() = undoStack.isNotEmpty()

    fun sessionKeyFor(assets: ActiveAssets, launchConfig: TryOnLaunchConfig): String {
        val ids = launchConfig.initialGarmentIds.joinToString(",")
        return "${assets.personId}|${assets.catalogVersion}|$ids|${launchConfig.openAiTab}"
    }

    /**
     * 绑定当前试衣会话。
     * - 同一 `sessionKey`（例如屏幕旋转后 Activity 重建）保留全部用户交互状态；
     * - 切换人物、目录版本或全新入口配置时干净重置。
     */
    fun bindSession(assets: ActiveAssets, launchConfig: TryOnLaunchConfig) {
        val nextKey = sessionKeyFor(assets, launchConfig)
        if (boundSessionKey == nextKey) return

        val garments = assets.garments
        val garmentsById = garments.associateBy { it.assetId }
        val availableSlots = LayeredOutfitState.SLOT_ORDER.filter { slot -> garments.any { it.slot == slot } }
        val presetSlot = launchConfig.initialGarmentIds.firstNotNullOfOrNull { garmentsById[it]?.slot }

        boundSessionKey = nextKey
        boundPersonId = assets.personId
        boundCatalogVersion = assets.catalogVersion
        selection = GarmentUiCatalog.applyPresetGarmentIds(
            base = LayeredOutfitState.initialSelection(garments),
            garmentIds = launchConfig.initialGarmentIds,
            garments = garments
        )
        activeSlot = presetSlot ?: availableSlots.firstOrNull() ?: LayeredOutfitState.SLOT_INNER_TOP
        panelMode = if (launchConfig.openAiTab) StudioPanelMode.AI_STYLIST else StudioPanelMode.LAYERS
        panelCollapsed = false
        sceneText = launchConfig.initialScene.ifBlank { "上班" }
        preferenceText = launchConfig.initialPreference.ifBlank { "优先浅色" }
        recommending = false
        recommendation = null
        recommendationError = null
        garmentError = null
        selectedPresetId = assets.personId.ifBlank { "person-001" }
        fitEvaluationSummary = null
        operationSeq++
    }

    /** 显式返回离开试衣间时调用，保证下次进入重新按入口配置初始化。 */
    fun clearSession() {
        boundSessionKey = null
        boundPersonId = null
        boundCatalogVersion = null
        recommending = false
        recommendation = null
        recommendationError = null
        garmentError = null
        fitEvaluationSummary = null
    }

    fun selectGarment(garment: GarmentOption, toggleOffOuterwear: Boolean = true): Boolean {
        val prev = selection
        val isCurrent = selection.idFor(garment.slot) == garment.assetId
        operationSeq++
        garmentError = null
        return if (isCurrent && toggleOffOuterwear && garment.slot == LayeredOutfitState.SLOT_OUTERWEAR) {
            undoStack.addLast(prev)
            if (undoStack.size > 20) undoStack.removeFirst()
            selection = LayeredOutfitState.clearSlot(selection, garment.slot)
            false
        } else {
            if (!isCurrent) {
                undoStack.addLast(prev)
                if (undoStack.size > 20) undoStack.removeFirst()
                selection = LayeredOutfitState.selectGarment(selection, garment)
            }
            true
        }
    }

    fun clearSlot(slot: String) {
        if (selection.idFor(slot) == null) return
        operationSeq++
        garmentError = null
        selection = LayeredOutfitState.clearSlot(selection, slot)
    }

    fun rollbackSlotSelection(garment: GarmentOption?, slot: String, errorMsg: String) {
        garmentError = errorMsg
        selection = if (garment != null) {
            LayeredOutfitState.selectGarment(selection, garment)
        } else {
            LayeredOutfitState.clearSlot(selection, slot)
        }
    }

    fun clearGarmentError() {
        garmentError = null
    }

    fun resetOutfit(garments: List<GarmentOption>) {
        operationSeq++
        garmentError = null
        recommendation = null
        recommendationError = null
        selection = LayeredOutfitState.initialSelection(garments)
    }

    fun pickRandomLook(
        garments: List<GarmentOption>,
        selector: (List<List<GarmentOption>>) -> List<GarmentOption>? = { it.randomOrNull() }
    ): List<GarmentOption>? {
        val inners = garments.filter { it.slot == LayeredOutfitState.SLOT_INNER_TOP }
        val bottoms = garments.filter { it.slot == LayeredOutfitState.SLOT_BOTTOM }
        val outers = garments.filter { it.slot == LayeredOutfitState.SLOT_OUTERWEAR }
        if (inners.isEmpty() || bottoms.isEmpty()) return null

        val outerOpts: List<GarmentOption?> = listOf(null) + outers
        val curInner = selection.idFor(LayeredOutfitState.SLOT_INNER_TOP)
        val curBottom = selection.idFor(LayeredOutfitState.SLOT_BOTTOM)
        val curOuter = selection.idFor(LayeredOutfitState.SLOT_OUTERWEAR)

        val candidates = buildList {
            for (i in inners) {
                for (b in bottoms) {
                    for (o in outerOpts) {
                        if (i.assetId != curInner || b.assetId != curBottom || o?.assetId != curOuter) {
                            add(listOfNotNull(i, b, o))
                        }
                    }
                }
            }
        }
        val picked = selector(candidates) ?: return null
        operationSeq++
        garmentError = null
        selection = GarmentUiCatalog.applyPresetGarmentIds(
            base = selection,
            garmentIds = picked.map { it.assetId },
            garments = garments
        )
        return picked
    }

    fun bumpOperationSeq() {
        operationSeq++
    }

    fun selectActiveSlot(slot: String) {
        activeSlot = slot
    }

    fun updatePanelMode(mode: StudioPanelMode) {
        panelMode = mode
    }

    fun updatePanelCollapsed(collapsed: Boolean) {
        panelCollapsed = collapsed
    }

    fun cycleLightPreset(): StudioLightPreset {
        val next = when (lightPreset) {
            StudioLightPreset.GALLERY -> StudioLightPreset.MIST
            StudioLightPreset.MIST -> StudioLightPreset.OBSIDIAN
            StudioLightPreset.OBSIDIAN -> StudioLightPreset.GALLERY
        }
        lightPreset = next
        return next
    }

    fun toggleAutoRotate(): Boolean {
        autoRotateEnabled = !autoRotateEnabled
        return autoRotateEnabled
    }

    fun updateSceneText(value: String) {
        sceneText = value
    }

    fun updatePreferenceText(value: String) {
        preferenceText = value
    }

    fun selectBodyPreset(presetId: String): Int {
        if (presetId.isNotBlank()) {
            selectedPresetId = presetId
            bodySwitchSeq++
        }
        return bodySwitchSeq
    }

    fun selectSize(size: String) {
        if (size.isNotBlank()) {
            selectedSize = size.trim().uppercase()
        }
    }

    fun undoLastSelection(): Boolean {
        if (undoStack.isEmpty()) return false
        selection = undoStack.removeLast()
        operationSeq++
        garmentError = null
        return true
    }

    fun clearAllGarments() {
        undoStack.addLast(selection)
        if (undoStack.size > 20) undoStack.removeFirst()
        selection = LayeredOutfitSelection()
        operationSeq++
        garmentError = null
    }

    fun selectCatalogSourceFilter(source: String) {
        catalogSourceFilter = source
    }

    fun updateFitEvaluationSummary(summary: String?) {
        fitEvaluationSummary = summary
    }

    fun beginRecommendation(catalogVersion: String, requestId: String? = null): RecommendationTicket? {
        if (recommending) return null
        val ticket = RecommendationTicket(
            seqAtStart = operationSeq,
            catalogVersionAtStart = catalogVersion,
            requestId = requestId ?: ("req-" + UUID.randomUUID().toString().take(8))
        )
        recommending = true
        recommendationError = null
        return ticket
    }

    /**
     * R01 保护：只有当序号、请求 ID 与目录版本全部匹配时才应用推荐结果。
     */
    fun completeRecommendation(
        ticket: RecommendationTicket,
        result: RecommendationResult,
        garments: List<GarmentOption>
    ): Boolean {
        recommending = false
        if (ticket.seqAtStart != operationSeq) {
            recommendationError = "已有手动换衣操作，本次推荐已忽略"
            return false
        }
        if (result.requestId.isNotBlank() && result.requestId != ticket.requestId) {
            recommendationError = "推荐请求标识不匹配，已忽略"
            return false
        }
        if (result.catalogVersion.isNotBlank() && result.catalogVersion != ticket.catalogVersionAtStart) {
            recommendationError = "衣橱目录已更新，请重新生成搭配"
            return false
        }
        recommendation = result
        if (result.isNoMatch) {
            recommendationError = result.reason.ifBlank { "当前衣橱暂未收录匹配该风格的成衣" }
            return false
        }
        val reject = RecommendationGuard.rejectReason(
            result,
            garments.map { it.assetId }.toSet()
        )
        if (reject != null) {
            recommendationError = "$reject，保持当前造型"
            return false
        }
        garmentError = null
        selection = LayeredOutfitState.applyRecommendation(selection, result, garments)
        return true
    }

    fun failRecommendation(ticket: RecommendationTicket, message: String) {
        recommending = false
        if (ticket.seqAtStart != operationSeq) {
            recommendationError = "已有手动换衣操作，本次推荐已忽略"
            return
        }
        recommendationError = message
    }
}
