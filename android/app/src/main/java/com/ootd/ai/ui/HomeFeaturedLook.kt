package com.ootd.ai.ui

import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.GarmentOption

enum class HeroCoverKind {
    V5_PERSON001_DARK_CARGO,
    GARMENT_STILL_LIFE,
    EMPTY_WARDROBE
}

/** 首页封面单一事实数据源：严格校验当前人物、目录版本与有效衣物 ID，确保封面与试衣间同人同套。 */
data class FeaturedLookUi(
    val personId: String,
    val catalogVersion: String,
    val coverKind: HeroCoverKind,
    val eyebrow: String?,
    val title: String,
    val subtitle: String,
    val garmentIds: List<String>,
    val items: List<GarmentOption>,
    val scene: String,
    val preference: String,
    val canLaunchLook: Boolean
)

/** 经过当前目录完整性校验的场合卡片模型（不悄悄补入缺件衣物）。 */
data class ResolvedOccasionUi(
    val preset: OccasionPreset,
    val title: String,
    val subtitle: String,
    val primarySwatchArgb: Long,
    val secondarySwatchArgb: Long
)

object HomeFeaturedLookResolver {

    const val V5_FINAL_CATALOG_VERSION = "fullbody-2dgs-v5-final"
    private const val V5_DEFAULT_PERSON_ID = "person-001"
    private val V5_HERO_GARMENT_IDS = listOf("top-001", "bottom-001")

    /**
     * 解析首页封面推荐组合：
     * - activeAssets 为 null 返回 null（加载态，不展示假数量）
     * - 空衣橱返回 EMPTY_WARDROBE
     * - 仅当 person-001 + fullbody-2dgs-v5-final + top-001 & bottom-001 均存在时展示「黑与米白」V5 实穿全身图
     * - 其他人物/版本/缺件目录降级为真实单品静物组合
     */
    fun resolveFeaturedLook(
        assets: ActiveAssets?,
        customMetaMap: Map<String, GarmentVisualMeta> = emptyMap()
    ): FeaturedLookUi? {
        if (assets == null) return null

        val garments = assets.garments
        if (garments.isEmpty()) {
            return FeaturedLookUi(
                personId = assets.personId,
                catalogVersion = assets.catalogVersion,
                coverKind = HeroCoverKind.EMPTY_WARDROBE,
                eyebrow = null,
                title = "衣橱暂无成衣",
                subtitle = "去衣橱添加单品或进入试衣间浏览",
                garmentIds = emptyList(),
                items = emptyList(),
                scene = "上班",
                preference = "优先浅色",
                canLaunchLook = false
            )
        }

        val byId = garments.associateBy { it.assetId }
        val matchesV5Hero = assets.personId == V5_DEFAULT_PERSON_ID &&
            assets.catalogVersion == V5_FINAL_CATALOG_VERSION &&
            V5_HERO_GARMENT_IDS.all { byId.containsKey(it) }

        if (matchesV5Hero) {
            val heroItems = V5_HERO_GARMENT_IDS.mapNotNull { byId[it] }
            return FeaturedLookUi(
                personId = assets.personId,
                catalogVersion = assets.catalogVersion,
                coverKind = HeroCoverKind.V5_PERSON001_DARK_CARGO,
                eyebrow = "今日搭配",
                title = "黑与米白",
                subtitle = heroItems.joinToString(" · ") {
                    GarmentUiCatalog.resolveVisualMeta(it, customMetaMap, assets.catalogVersion).miniName
                },
                garmentIds = heroItems.map { it.assetId },
                items = heroItems,
                scene = "休闲",
                preference = "清爽简约",
                canLaunchLook = true
            )
        }

        val initial = LayeredOutfitState.initialSelection(garments)
        val ordered = GarmentUiCatalog.orderedForReading(initial, garments)
        val subtitle = ordered.joinToString(" · ") {
            GarmentUiCatalog.resolveVisualMeta(it, customMetaMap, assets.catalogVersion).miniName
        }

        return FeaturedLookUi(
            personId = assets.personId,
            catalogVersion = assets.catalogVersion,
            coverKind = HeroCoverKind.GARMENT_STILL_LIFE,
            eyebrow = null,
            title = "今日穿搭",
            subtitle = subtitle.ifBlank { "${garments.size} 件可试穿成衣" },
            garmentIds = ordered.map { it.assetId },
            items = ordered,
            scene = "上班",
            preference = "优先浅色",
            canLaunchLook = ordered.isNotEmpty()
        )
    }

    /** 仅返回在当前目录中全部 ID 真实有效的场合，避免半套或悄悄补入错误单品。 */
    fun resolveOccasions(
        assets: ActiveAssets?,
        customMetaMap: Map<String, GarmentVisualMeta> = emptyMap()
    ): List<ResolvedOccasionUi> {
        if (assets == null || assets.garments.isEmpty()) return emptyList()
        val byId = assets.garments.associateBy { it.assetId }
        return GarmentUiCatalog.OCCASION_PRESETS.mapNotNull { preset ->
            val matched = preset.garmentIds.mapNotNull { byId[it] }
            if (matched.size != preset.garmentIds.size) {
                return@mapNotNull null
            }
            val topOrOuter = matched.firstOrNull { it.slot == LayeredOutfitState.SLOT_OUTERWEAR }
                ?: matched.firstOrNull { it.slot == LayeredOutfitState.SLOT_INNER_TOP }
                ?: matched.first()
            val bottom = matched.firstOrNull { it.slot == LayeredOutfitState.SLOT_BOTTOM }
                ?: matched.lastOrNull()
                ?: topOrOuter
            val firstMeta = GarmentUiCatalog.resolveVisualMeta(topOrOuter, customMetaMap, assets.catalogVersion)
            val secondMeta = GarmentUiCatalog.resolveVisualMeta(bottom, customMetaMap, assets.catalogVersion)
            ResolvedOccasionUi(
                preset = preset,
                title = preset.title,
                subtitle = preset.subtitle,
                primarySwatchArgb = firstMeta.primaryColorArgb,
                secondarySwatchArgb = secondMeta.primaryColorArgb
            )
        }
    }
}
