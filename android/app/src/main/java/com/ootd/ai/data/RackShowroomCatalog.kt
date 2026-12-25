package com.ootd.ai.data

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.util.concurrent.ConcurrentHashMap

/**
 * 衣序 On-the-Rack 原生数字衣架展厅资产模型与 2D 透明图无缝接入契约。
 *
 * 【2D 衣服图无缝接入规范】
 * - 推荐上传 3:4 竖版透明背景 PNG（如 420×560 / 540×720），衣架挂钩顶点居中对齐于顶部 y≈26px；
 * - 同一单品多配色图保持相同外轮廓尺寸，即可实现 100% 像素锁定的自下而上羽化换色与 3D 翻面；
 * - 内置 7 件影棚实拍风格成衣（均含正/背/侧三视图，6 件含 2–3 配色），同时也支持用户在手机端点击「+ 2D 挂衣」
 *   直接从相册选取任意 2D 衣服图即时挂上金属衣架。
 */
data class RackColorwaySpec(
    val id: String,
    val name: String,
    val shortLabel: String,
    val swatchHex: Long,
    val inkHex: Long,
    val frontAsset: String? = null,
    val backAsset: String? = null,
    val sideAsset: String? = null,
    val customFrontUri: Uri? = null,
    val customBackUri: Uri? = null
)

data class RackGarmentSpec(
    val id: String,
    val skuCode: String,
    val title: String,
    val subtitle: String,
    val category: String,
    val price: String,
    val linkedAssetId: String,
    val linkedSlot: String,
    val sizes: List<String> = listOf("S", "M", "L", "XL"),
    val details: List<String>,
    val colorways: List<RackColorwaySpec>,
    val isUserUploaded: Boolean = false
)

object RackShowroomCatalog {
    val defaultItems: List<RackGarmentSpec> = listOf(
        RackGarmentSpec(
            id = "atelier-heavy-tee",
            skuCode = "OA-01",
            title = "ATELIER HEAVYWEIGHT TEE",
            subtitle = "240g 重磅落肩精梳纯棉短袖",
            category = "INNER TOP",
            price = "¥ 280",
            linkedAssetId = "top-001",
            linkedSlot = "inner_top",
            details = listOf(
                "240g 高密精梳纯棉，立体双针罗纹领口自然垂坠",
                "前胸极简 OOTD ATELIER 印字，后背中缝与 ARCHIVE 01 工艺标",
                "直通 Filament 3D 试衣间（支持与外套分层叠穿校验）",
                "支持炭黑 / 暖骨白 / 晴川蓝三色自下而上羽化换色"
            ),
            colorways = listOf(
                RackColorwaySpec("carbon", "CARBON BLACK", "CARBON", 0xFF1F2227, 0xFFF2EFEA, "rack_showroom/tee_carbon_front.png", "rack_showroom/tee_carbon_back.png", "rack_showroom/tee_carbon_side.png"),
                RackColorwaySpec("chalk", "WARM CHALK", "CHALK", 0xFFE9E5DC, 0xFF1A1D22, "rack_showroom/tee_chalk_front.png", "rack_showroom/tee_chalk_back.png", "rack_showroom/tee_chalk_side.png"),
                RackColorwaySpec("glacier", "GLACIER BLUE", "GLACIER", 0xFF94C8EC, 0xFF16202E, "rack_showroom/tee_glacier_front.png", "rack_showroom/tee_glacier_back.png", "rack_showroom/tee_glacier_side.png")
            )
        ),
        RackGarmentSpec(
            id = "2dgs-sculpt-hoodie",
            skuCode = "OA-02",
            title = "2DGS SCULPTED HOODIE",
            subtitle = "4K 实拍重建重磅连帽卫衣",
            category = "OUTERWEAR",
            price = "¥ 620",
            linkedAssetId = "outer-001",
            linkedSlot = "outerwear",
            details = listOf(
                "460g 重磅毛圈纯棉，立体双层帽型与金属收口抽绳",
                "背面 ARCHIVE 02 / OOTD 极简印字，真实 3D Y 轴翻面检视",
                "对应衣序 2DGS 实拍三维重建主推资产（outer-001）",
                "提供深海军蓝 / 石英灰 / 松苔绿三款垂吊色卡切换"
            ),
            colorways = listOf(
                RackColorwaySpec("navy", "DEEP NAVY", "NAVY", 0xFF1D304E, 0xFFEFF2F7, "rack_showroom/hoodie_navy_front.png", "rack_showroom/hoodie_navy_back.png", "rack_showroom/hoodie_navy_side.png"),
                RackColorwaySpec("quartz", "ASH QUARTZ", "QUARTZ", 0xFFC9C4BA, 0xFF1B1E23, "rack_showroom/hoodie_quartz_front.png", "rack_showroom/hoodie_quartz_back.png", "rack_showroom/hoodie_quartz_side.png"),
                RackColorwaySpec("moss", "PINE MOSS", "MOSS", 0xFF31443A, 0xFFECEAE3, "rack_showroom/hoodie_moss_front.png", "rack_showroom/hoodie_moss_back.png", "rack_showroom/hoodie_moss_side.png")
            )
        ),
        RackGarmentSpec(
            id = "stand-collar-jacket",
            skuCode = "OA-03",
            title = "STAND-COLLAR SHELL JACKET",
            subtitle = "都市防风立领隐藏门襟夹克",
            category = "OUTERWEAR",
            price = "¥ 890",
            linkedAssetId = "outer-002",
            linkedSlot = "outerwear",
            details = listOf(
                "哑光锦棉斜纹防泼水面料，建筑感立领与插肩弧袖",
                "后背防风覆片与立体中缝，翻面清晰呈现结构线条",
                "内置 V2.2 分区域几何自适应与 2.5% 穿模警戒保护",
                "石墨深灰 / 砂岩米双色一键羽化过渡预览"
            ),
            colorways = listOf(
                RackColorwaySpec("graphite", "GRAPHITE", "GRAPH", 0xFF32373E, 0xFFF0EEE8, "rack_showroom/jacket_graphite_front.png", "rack_showroom/jacket_graphite_back.png", "rack_showroom/jacket_graphite_side.png"),
                RackColorwaySpec("sand", "RAW SAND", "SAND", 0xFFC6B59C, 0xFF201D18, "rack_showroom/jacket_sand_front.png", "rack_showroom/jacket_sand_back.png", "rack_showroom/jacket_sand_side.png")
            )
        ),
        RackGarmentSpec(
            id = "oxford-atelier-shirt",
            skuCode = "OA-04",
            title = "OXFORD ARCHITECTURAL SHIRT",
            subtitle = "60 支双股挺括通勤牛津纺衬衫",
            category = "INNER TOP",
            price = "¥ 420",
            linkedAssetId = "top-002",
            linkedSlot = "inner_top",
            details = listOf(
                "60 支双股精纺牛津棉，珠光纽扣门襟与挺括尖领",
                "适配 S / M / L 标准人台与自定义五围智能尺码建议",
                "支持冰川浅蓝 / 暖骨白 / 曜石黑三色实时换色",
                "一键联动 3D 试衣间与外套叠穿呈现清晰领口层次"
            ),
            colorways = listOf(
                RackColorwaySpec("ice", "ICE OXFORD", "ICE", 0xFFC4D7EB, 0xFF1A2534, "rack_showroom/shirt_ice_front.png", "rack_showroom/shirt_ice_back.png", "rack_showroom/shirt_ice_side.png"),
                RackColorwaySpec("bone", "BONE WHITE", "BONE", 0xFFF1EEE7, 0xFF1C1F24, "rack_showroom/shirt_bone_front.png", "rack_showroom/shirt_bone_back.png", "rack_showroom/shirt_bone_side.png"),
                RackColorwaySpec("obsidian", "OBSIDIAN", "INK", 0xFF262B34, 0xFFECE9E2, "rack_showroom/shirt_obsidian_front.png", "rack_showroom/shirt_obsidian_back.png", "rack_showroom/shirt_obsidian_side.png")
            )
        ),
        RackGarmentSpec(
            id = "wide-pleated-cargo",
            skuCode = "OA-05",
            title = "WIDE PLEATED CARGO",
            subtitle = "水洗斜纹双省直筒工装长裤",
            category = "BOTTOM",
            price = "¥ 540",
            linkedAssetId = "bottom-001",
            linkedSlot = "bottom",
            details = listOf(
                "重磅水洗卡其斜纹棉，双省腰褶勾勒利落垂坠裤线",
                "风琴立体侧袋 + 金属夹裤衣架精准垂挂展示",
                "一对一联动 3D 试衣间米白工装裤资产（bottom-001）",
                "提供燕麦卡其与炭黑双色挂签快速对比下装搭配"
            ),
            colorways = listOf(
                RackColorwaySpec("khaki", "OAT KHAKI", "KHAKI", 0xFFC4B395, 0xFF211E19, "rack_showroom/cargo_khaki_front.png", "rack_showroom/cargo_khaki_back.png", "rack_showroom/cargo_khaki_side.png"),
                RackColorwaySpec("charcoal", "CHARCOAL", "CHAR", 0xFF30343B, 0xFFF0EDE6, "rack_showroom/cargo_charcoal_front.png", "rack_showroom/cargo_charcoal_back.png", "rack_showroom/cargo_charcoal_side.png")
            )
        ),
        RackGarmentSpec(
            id = "raw-selvedge-denim",
            skuCode = "OA-06",
            title = "RAW SELVEDGE STRAIGHT DENIM",
            subtitle = "13.5oz 原色竹节赤耳直筒牛仔",
            category = "BOTTOM",
            price = "¥ 590",
            linkedAssetId = "bottom-002",
            linkedSlot = "bottom",
            details = listOf(
                "13.5oz 原色竹节靛蓝丹宁，经典赭石明缝与哑光铜铆钉",
                "干脆直筒廓形，百搭卫衣、衬衫与立领夹克",
                "直接联动 3D 试衣间靛蓝牛仔资产（bottom-002）"
            ),
            colorways = listOf(
                RackColorwaySpec("indigo", "RAW INDIGO", "INDIGO", 0xFF273752, 0xFFEBD2A7, "rack_showroom/denim_indigo_front.png", "rack_showroom/denim_indigo_back.png", "rack_showroom/denim_indigo_side.png")
            )
        ),
        RackGarmentSpec(
            id = "wool-chore-coat",
            skuCode = "OA-07",
            title = "CROPPED WOOL CHORE COAT",
            subtitle = "建筑廓形短款精纺羊毛工装大衣",
            category = "OUTERWEAR",
            price = "¥ 1,280",
            linkedAssetId = "outer-002",
            linkedSlot = "outerwear",
            details = listOf(
                "70% 澳洲美丽奴精纺呢料，挺括驳领与天然牛角扣",
                "后背立体中缝与下摆开衩，静奢质感一键翻面检视",
                "提供意式浓缩棕与橄榄灰绿双色渐变试色"
            ),
            colorways = listOf(
                RackColorwaySpec("espresso", "ESPRESSO WOOL", "ESPR", 0xFF3B2B23, 0xFFF0E8DE, "rack_showroom/coat_espresso_front.png", "rack_showroom/coat_espresso_back.png", "rack_showroom/coat_espresso_side.png"),
                RackColorwaySpec("olive", "OLIVE DRAB", "OLIVE", 0xFF454F3E, 0xFFEEECE5, "rack_showroom/coat_olive_front.png", "rack_showroom/coat_olive_back.png", "rack_showroom/coat_olive_side.png")
            )
        )
    )
}

object RackBitmapLoader {
    private val cache = ConcurrentHashMap<String, ImageBitmap>()

    suspend fun loadAsset(context: Context, assetPath: String): ImageBitmap? {
        cache[assetPath]?.let { return it }
        return withContext(Dispatchers.IO) {
            runCatching {
                context.assets.open(assetPath).use { stream ->
                    BitmapFactory.decodeStream(stream)?.asImageBitmap()
                }
            }.getOrNull()?.also { bmp ->
                cache[assetPath] = bmp
            }
        }
    }

    suspend fun loadUri(context: Context, uri: Uri): ImageBitmap? {
        val key = "uri:$uri"
        cache[key]?.let { return it }
        return withContext(Dispatchers.IO) {
            runCatching {
                val opts = BitmapFactory.Options().apply { inJustDecodeBounds = true }
                context.contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, opts) }
                var sample = 1
                while (opts.outWidth / sample > 900 || opts.outHeight / sample > 1200) {
                    sample *= 2
                }
                val decodeOpts = BitmapFactory.Options().apply {
                    inSampleSize = sample
                    inPreferredConfig = Bitmap.Config.ARGB_8888
                }
                context.contentResolver.openInputStream(uri)?.use {
                    BitmapFactory.decodeStream(it, null, decodeOpts)?.asImageBitmap()
                }
            }.getOrNull()?.also { bmp ->
                cache[key] = bmp
            }
        }
    }
}
