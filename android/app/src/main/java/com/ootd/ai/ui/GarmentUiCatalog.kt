package com.ootd.ai.ui

import com.ootd.ai.data.GarmentOption
import com.ootd.ai.data.StoreGarmentRef

/**
 * 试衣页启动参数：从首页场景卡片、衣橱单品卡、商城商品卡或灵感集一键跳转时传入。
 * 保持所有参数带默认值，确保 `TryOnScreen(onBack = ...)` 向后兼容。
 */
data class TryOnLaunchConfig(
    val initialScene: String = "上班",
    val initialPreference: String = "优先浅色",
    val autoRecommend: Boolean = false,
    val initialGarmentIds: List<String> = emptyList(),
    val openAiTab: Boolean = false,
    val initialPersonId: String? = null,
    val initialStoreGarments: List<StoreGarmentRef> = emptyList()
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

    private val PERSON_NUM_REGEX = Regex("^person-0*([0-9]+)$", RegexOption.IGNORE_CASE)

    private val FALLBACK_PALETTES = listOf(
        0xFF2B3A4E to 0xFF1A2433,
        0xFF47524A to 0xFF2E3630,
        0xFF5A4E43 to 0xFF3E352D,
        0xFF3C4654 to 0xFF262D37,
        0xFF6A5D54 to 0xFF473E38
    )

    /** 将人物 ID 转成界面友好的中文模特名。 */
    fun personDisplayName(personId: String): String {
        val m = PERSON_NUM_REGEX.matchEntire(personId.trim())
        if (m != null) {
            val num = m.groupValues[1].padStart(2, '0')
            return "模特 $num"
        }
        return personId.ifBlank { "默认模特" }
    }

    val QUICK_SCENES: List<String> = listOf("上班", "约会", "休闲", "聚会")
    val QUICK_PREFERENCES: List<String> = listOf("优先浅色", "深色稳重", "清爽简约", "层次叠穿")

    val OCCASION_PRESETS: List<OccasionPreset> = listOf(
        OccasionPreset(
            id = "scene-commute",
            title = "职场通勤",
            subtitle = "灰夹克 · 牛仔裤",
            scene = "上班",
            preference = "深色稳重",
            accentArgb = 0xFF363C46,
            garmentIds = listOf("top-001", "bottom-002", "outer-002")
        ),
        OccasionPreset(
            id = "scene-bright",
            title = "清透日常",
            subtitle = "藏青卫衣 · 米白裤",
            scene = "上班",
            preference = "优先浅色",
            accentArgb = 0xFF1D3258,
            garmentIds = listOf("top-002", "bottom-001", "outer-001")
        ),
        OccasionPreset(
            id = "scene-weekend",
            title = "周末出街",
            subtitle = "印花白 T · 牛仔裤",
            scene = "休闲",
            preference = "清爽简约",
            accentArgb = 0xFF334D74,
            garmentIds = listOf("top-002", "bottom-002")
        ),
        OccasionPreset(
            id = "scene-date",
            title = "朋友约会",
            subtitle = "藏青卫衣 · 牛仔裤",
            scene = "约会",
            preference = "休闲利落",
            accentArgb = 0xFF1D3258,
            garmentIds = listOf("top-002", "bottom-002", "outer-001")
        )
    )

    fun resolveVisualMeta(
        garment: GarmentOption,
        customMetaMap: Map<String, GarmentVisualMeta> = emptyMap(),
        catalogVersion: String = ""
    ): GarmentVisualMeta {
        customMetaMap[garment.assetId]?.let { return it }
        val id = garment.assetId.lowercase()
        val label = garment.label
        val isV5Catalog = catalogVersion.contains("v5", ignoreCase = true) ||
            catalogVersion.contains("ecommerce", ignoreCase = true)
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
                shortName = "印花白 T",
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
            id == "outer-001" -> if (isV5Catalog || label.contains("卫衣") || label.contains("连帽") || label.contains("2DGS", ignoreCase = true)) {
                GarmentVisualMeta(
                    shortName = "藏青连帽卫衣",
                    miniName = "藏青卫衣",
                    fabricNote = "实拍立体剪裁 · 连帽抽绳卫衣",
                    styleTag = "实拍质感",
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
            id == "top-003" -> if (catalogVersion.contains("ecommerce", ignoreCase = true) || label.contains("衬衫") || label.contains("shirt", ignoreCase = true)) {
                GarmentVisualMeta(
                    shortName = "雾霾蓝牛津衬衫",
                    miniName = "牛津衬衫",
                    fabricNote = "精梳牛津纺 · 利落立领通勤剪裁",
                    styleTag = "质感通勤",
                    primaryColorArgb = 0xFF6E89AD,
                    secondaryColorArgb = 0xFF4A6282,
                    hasWeavePattern = true
                )
            } else {
                GarmentVisualMeta(
                    shortName = "实拍挂版卫衣 T",
                    miniName = "挂版卫衣",
                    fabricNote = "实拍立体剪裁 · 细腻织理",
                    styleTag = "实拍质感",
                    primaryColorArgb = 0xFF495463,
                    secondaryColorArgb = 0xFF2F3845,
                    hasWeavePattern = true
                )
            }
            id == "top-004" -> GarmentVisualMeta(
                shortName = "精梳针织短袖",
                miniName = "针织短袖",
                fabricNote = "透气细针织 · 贴合日常剪裁",
                styleTag = "舒爽轻盈",
                primaryColorArgb = 0xFF5D6B62,
                secondaryColorArgb = 0xFF3E4A42,
                hasWeavePattern = true
            )
            id == "outer-003" -> GarmentVisualMeta(
                shortName = "实拍连帽卫衣",
                miniName = "实拍卫衣",
                fabricNote = "实拍连帽外套 · 立体落肩",
                styleTag = "实拍质感",
                primaryColorArgb = 0xFF243A5E,
                secondaryColorArgb = 0xFF16253E,
                hasWeavePattern = true
            )
            id == "outer-004" -> GarmentVisualMeta(
                shortName = "机能立领外套",
                miniName = "立领外套",
                fabricNote = "斜纹防风面料 · 利落立领门襟",
                styleTag = "机能通勤",
                primaryColorArgb = 0xFF3A4440,
                secondaryColorArgb = 0xFF252C29,
                hasWeavePattern = true
            )
            id == "bottom-003" -> GarmentVisualMeta(
                shortName = "深咖直筒西裤",
                miniName = "深咖西裤",
                fabricNote = "垂坠精纺斜纹 · 修饰腿型廓形",
                styleTag = "质感通勤",
                primaryColorArgb = 0xFF52463E,
                secondaryColorArgb = 0xFF362E29,
                hasWeavePattern = true
            )
            id == "bottom-004" -> GarmentVisualMeta(
                shortName = "炭灰针织长裤",
                miniName = "炭灰长裤",
                fabricNote = "高支针织棉 · 柔软松弛裤脚",
                styleTag = "休闲百搭",
                primaryColorArgb = 0xFF3E434D,
                secondaryColorArgb = 0xFF272B32,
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
            else -> resolveDynamicFallback(id, label, garment.slot)
        }
    }

    private fun resolveDynamicFallback(id: String, rawLabel: String, slot: String): GarmentVisualMeta {
        val clean = rawLabel.trim().ifBlank { id }
        val (primary, secondary) = when {
            clean.contains("黑") || clean.contains("炭") -> 0xFF1F242D to 0xFF12161C
            clean.contains("白") || clean.contains("米") || clean.contains("杏") -> 0xFFE5DFD3 to 0xFFCEC6B6
            clean.contains("绿") || clean.contains("橄榄") || clean.contains("军") -> 0xFF435346 to 0xFF2B362E
            clean.contains("棕") || clean.contains("咖") || clean.contains("驼") || clean.contains("卡其") -> 0xFF5C4B3F to 0xFF3D322A
            clean.contains("蓝") || clean.contains("青") || clean.contains("靛") -> 0xFF284166 to 0xFF192B45
            clean.contains("灰") -> 0xFF4B515B to 0xFF30353D
            else -> FALLBACK_PALETTES[(id.hashCode().ushr(1)) % FALLBACK_PALETTES.size]
        }
        val tag = when {
            clean.contains("2DGS", ignoreCase = true) || clean.contains("实拍") -> "实拍质感"
            clean.contains("卫衣") || clean.contains("连帽") -> "卫衣叠穿"
            clean.contains("冲锋") || clean.contains("机能") -> "机能风"
            clean.contains("针织") || clean.contains("毛衣") -> "针织质感"
            clean.contains("衬衫") -> "衬衫"
            slot == LayeredOutfitState.SLOT_OUTERWEAR -> "外搭"
            slot == LayeredOutfitState.SLOT_BOTTOM -> "下装"
            else -> "内搭"
        }
        val fabric = when (slot) {
            LayeredOutfitState.SLOT_OUTERWEAR -> "立体版型外搭 · 自动适配图层遮挡"
            LayeredOutfitState.SLOT_BOTTOM -> "垂坠直筒下装 · 适配全身搭配"
            else -> "贴合身形内搭 · 可叠加外套穿着"
        }
        return GarmentVisualMeta(
            shortName = clean.take(8),
            miniName = clean.take(4),
            fabricNote = fabric,
            styleTag = tag,
            primaryColorArgb = primary,
            secondaryColorArgb = secondary,
            hasWeavePattern = slot != LayeredOutfitState.SLOT_INNER_TOP
        )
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

    /** 按用户阅读习惯排列已选衣物：内搭 -> 外套 -> 下装（仅用于界面摘要，不改变 3D 渲染顺序）。 */
    fun orderedForReading(
        selection: LayeredOutfitSelection,
        garments: List<GarmentOption>
    ): List<GarmentOption> {
        val visible = LayeredOutfitState.orderedVisibleGarments(selection, garments)
        val slotPriority = mapOf(
            LayeredOutfitState.SLOT_INNER_TOP to 0,
            LayeredOutfitState.SLOT_OUTERWEAR to 1,
            LayeredOutfitState.SLOT_BOTTOM to 2
        )
        return visible.sortedWith(
            compareBy<GarmentOption>({ slotPriority[it.slot] ?: 9 }, { it.layer }, { it.assetId })
        )
    }
}
