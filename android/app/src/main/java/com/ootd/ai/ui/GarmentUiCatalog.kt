package com.ootd.ai.ui

import com.ootd.ai.data.GarmentOption

/**
 * 试衣页启动参数：从首页场景卡片、衣橱单品卡、或灵感集一键跳转时传入。
 * 保持所有参数带默认值，确保 `TryOnScreen(onBack = ...)` 向后兼容。
 */
data class TryOnLaunchConfig(
    val initialScene: String = "上班",
    val initialPreference: String = "优先浅色",
    val autoRecommend: Boolean = false,
    val initialGarmentIds: List<String> = emptyList(),
    val openAiTab: Boolean = false
)

/** 单品视觉元数据（极简买手短名、4字槽位缩写、面料描述与色点），与 Web 端完全同步。 */
data class GarmentVisualMeta(
    val shortName: String,
    val miniName: String,
    val fabricNote: String,
    val styleTag: String,
    val primaryColorArgb: Long,
    val secondaryColorArgb: Long,
    val hasWeavePattern: Boolean = true
)

/** 首页「今日场景一键搭配」卡片数据。 */
data class OccasionPreset(
    val id: String,
    val title: String,
    val subtitle: String,
    val scene: String,
    val preference: String,
    val accentArgb: Long,
    val garmentIds: List<String>
)

object GarmentUiCatalog {

    val QUICK_SCENES: List<String> = listOf("上班", "约会", "休闲", "聚会")
    val QUICK_PREFERENCES: List<String> = listOf("优先浅色", "深色稳重", "清爽简约", "层次叠穿")

    val OCCASION_PRESETS: List<OccasionPreset> = listOf(
        OccasionPreset(
            id = "scene-commute",
            title = "职场通勤",
            subtitle = "立领夹克 · 利落深色",
            scene = "上班",
            preference = "深色稳重",
            accentArgb = 0xFF363C46,
            garmentIds = listOf("top-001", "bottom-002", "outer-002")
        ),
        OccasionPreset(
            id = "scene-bright",
            title = "清透日常",
            subtitle = "开襟叠穿 · 浅色层次",
            scene = "上班",
            preference = "优先浅色",
            accentArgb = 0xFF1D3762,
            garmentIds = listOf("top-002", "bottom-001", "outer-001")
        ),
        OccasionPreset(
            id = "scene-weekend",
            title = "周末出街",
            subtitle = "纯棉白 T · 靛蓝牛仔",
            scene = "休闲",
            preference = "清爽简约",
            accentArgb = 0xFF334D74,
            garmentIds = listOf("top-002", "bottom-002")
        ),
        OccasionPreset(
            id = "scene-date",
            title = "质感约会",
            subtitle = "藏青开襟 · 呼吸感前襟",
            scene = "约会",
            preference = "层次叠穿",
            accentArgb = 0xFF1B2230,
            garmentIds = listOf("top-002", "bottom-002", "outer-001")
        )
    )

    fun resolveVisualMeta(
        garment: GarmentOption,
        customMetaMap: Map<String, GarmentVisualMeta> = emptyMap()
    ): GarmentVisualMeta {
        customMetaMap[garment.assetId]?.let { return it }
        val id = garment.assetId.lowercase()
        val label = garment.label
        return when {
            id == "top-001" -> GarmentVisualMeta(
                shortName = "炭黑重磅短袖",
                miniName = "炭黑短袖",
                fabricNote = "240g 精梳纯棉 · 利落合身剪裁",
                styleTag = "经典百搭",
                primaryColorArgb = 0xFF1B2230,
                secondaryColorArgb = 0xFF2D374B,
                hasWeavePattern = false
            )
            id == "top-002" -> GarmentVisualMeta(
                shortName = "浅灰印花 T",
                miniName = "印花白 T",
                fabricNote = "双纱纯棉 · 立体罗纹领口",
                styleTag = "清透日常",
                primaryColorArgb = 0xFFECE9E2,
                secondaryColorArgb = 0xFFD6D1C6,
                hasWeavePattern = false
            )
            id == "bottom-001" -> GarmentVisualMeta(
                shortName = "米白工装裤",
                miniName = "米白工装",
                fabricNote = "水洗斜纹卡其棉 · 垂坠直筒",
                styleTag = "松弛廓形",
                primaryColorArgb = 0xFFDAD3C4,
                secondaryColorArgb = 0xFFC2B9A7,
                hasWeavePattern = true
            )
            id == "bottom-002" -> GarmentVisualMeta(
                shortName = "靛蓝牛仔裤",
                miniName = "靛蓝牛仔",
                fabricNote = "竹节斜纹丹宁 · 挺括直筒",
                styleTag = "复古丹宁",
                primaryColorArgb = 0xFF334D74,
                secondaryColorArgb = 0xFF21334F,
                hasWeavePattern = true
            )
            id == "outer-001" -> if (label.contains("卫衣") || label.contains("连帽") || label.contains("2DGS")) {
                GarmentVisualMeta(
                    shortName = "2DGS 藏青连帽卫衣",
                    miniName = "藏青卫衣",
                    fabricNote = "4K 实拍 2DGS 三维重建 · 重磅卫衣棉",
                    styleTag = "2DGS 实拍",
                    primaryColorArgb = 0xFF1D3258,
                    secondaryColorArgb = 0xFF12213B,
                    hasWeavePattern = true
                )
            } else {
                GarmentVisualMeta(
                    shortName = "藏青开襟外套",
                    miniName = "藏青外套",
                    fabricNote = "立体翻领前襟 · 叠穿层次剪裁",
                    styleTag = "开襟叠穿",
                    primaryColorArgb = 0xFF1D3762,
                    secondaryColorArgb = 0xFF122341,
                    hasWeavePattern = true
                )
            }
            id == "outer-002" -> GarmentVisualMeta(
                shortName = "深灰拉链夹克",
                miniName = "深灰夹克",
                fabricNote = "防风哑光面料 · 极简金属门襟",
                styleTag = "都市利落",
                primaryColorArgb = 0xFF363C46,
                secondaryColorArgb = 0xFF232831,
                hasWeavePattern = true
            )
            label.contains("工装") || label.contains("米白") || label.contains("卡其") -> GarmentVisualMeta(
                shortName = "米白工装裤",
                miniName = "米白工装",
                fabricNote = "水洗斜纹卡其棉 · 垂坠直筒",
                styleTag = "松弛廓形",
                primaryColorArgb = 0xFFDAD3C4,
                secondaryColorArgb = 0xFFC2B9A7,
                hasWeavePattern = true
            )
            label.contains("牛仔") -> GarmentVisualMeta(
                shortName = "靛蓝牛仔裤",
                miniName = "靛蓝牛仔",
                fabricNote = "竹节斜纹丹宁 · 挺括直筒",
                styleTag = "复古丹宁",
                primaryColorArgb = 0xFF334D74,
                secondaryColorArgb = 0xFF21334F,
                hasWeavePattern = true
            )
            label.contains("炭黑") -> GarmentVisualMeta(
                shortName = "炭黑重磅短袖",
                miniName = "炭黑短袖",
                fabricNote = "240g 精梳纯棉 · 利落合身剪裁",
                styleTag = "经典百搭",
                primaryColorArgb = 0xFF1B2230,
                secondaryColorArgb = 0xFF2D374B,
                hasWeavePattern = false
            )
            label.contains("浅灰") || label.contains("印花短袖") -> GarmentVisualMeta(
                shortName = "浅灰印花 T",
                miniName = "印花白 T",
                fabricNote = "双纱纯棉 · 立体罗纹领口",
                styleTag = "清透日常",
                primaryColorArgb = 0xFFECE9E2,
                secondaryColorArgb = 0xFFD6D1C6,
                hasWeavePattern = false
            )
            label.contains("藏青") || label.contains("开襟") -> GarmentVisualMeta(
                shortName = "藏青开襟外套",
                miniName = "藏青外套",
                fabricNote = "立体翻领前襟 · 叠穿层次剪裁",
                styleTag = "开襟叠穿",
                primaryColorArgb = 0xFF1D3762,
                secondaryColorArgb = 0xFF122341,
                hasWeavePattern = true
            )
            label.contains("深灰") || label.contains("拉链") -> GarmentVisualMeta(
                shortName = "深灰拉链夹克",
                miniName = "深灰夹克",
                fabricNote = "防风哑光面料 · 极简金属门襟",
                styleTag = "都市利落",
                primaryColorArgb = 0xFF363C46,
                secondaryColorArgb = 0xFF232831,
                hasWeavePattern = true
            )
            garment.slot == LayeredOutfitState.SLOT_BOTTOM -> GarmentVisualMeta(
                shortName = label.take(6),
                miniName = label.take(4),
                fabricNote = "基础下装",
                styleTag = "下装",
                primaryColorArgb = 0xFF455266,
                secondaryColorArgb = 0xFF2F3847,
                hasWeavePattern = true
            )
            garment.slot == LayeredOutfitState.SLOT_OUTERWEAR -> GarmentVisualMeta(
                shortName = label.take(6),
                miniName = label.take(4),
                fabricNote = "外搭外套",
                styleTag = "外套",
                primaryColorArgb = 0xFF2C3E57,
                secondaryColorArgb = 0xFF1D293B,
                hasWeavePattern = true
            )
            else -> GarmentVisualMeta(
                shortName = label.take(6),
                miniName = label.take(4),
                fabricNote = "贴身内搭",
                styleTag = "内搭",
                primaryColorArgb = 0xFF2E3440,
                secondaryColorArgb = 0xFF1F242E,
                hasWeavePattern = false
            )
        }
    }

    /** 统一时尚中文槽位标签（无 L1/L2 开发黑话）。 */
    fun slotSimpleTitle(slot: String): String = when (slot) {
        LayeredOutfitState.SLOT_INNER_TOP -> "内搭"
        LayeredOutfitState.SLOT_OUTERWEAR -> "外套"
        LayeredOutfitState.SLOT_BOTTOM -> "下装"
        else -> slot
    }

    /** 将指定的一组衣物 ID（来自衣橱单品或搭配方案）应用到初始分层选衣状态上。 */
    fun applyPresetGarmentIds(
        base: LayeredOutfitSelection,
        garmentIds: List<String>,
        garments: List<GarmentOption>
    ): LayeredOutfitSelection {
        if (garmentIds.isEmpty()) return base
        val byId = garments.associateBy { it.assetId }
        val resolved = garmentIds.mapNotNull { byId[it] }
        if (resolved.isEmpty()) return base

        var next = base
        for (g in resolved) {
            next = LayeredOutfitState.selectGarment(next, g)
        }
        // 传入整套方案（≥2 件）且未含外套时自动脱掉旧外套
        val hasOuter = resolved.any { it.slot == LayeredOutfitState.SLOT_OUTERWEAR }
        if (resolved.size >= 2 && !hasOuter) {
            next = LayeredOutfitState.clearSlot(next, LayeredOutfitState.SLOT_OUTERWEAR)
        }
        return next
    }
}
