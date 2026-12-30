package com.ootd.ai.ui.components

import android.graphics.BitmapFactory
import androidx.annotation.DrawableRes
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.ootd.ai.R
import com.ootd.ai.ui.GarmentVisualMeta
import com.ootd.ai.ui.theme.OotdGarmentWellDark
import com.ootd.ai.ui.theme.OotdGarmentWellLight
import java.io.File
import kotlin.math.pow

enum class BuiltinGarmentThumb {
    TOP_001,
    TOP_002,
    BOTTOM_001,
    BOTTOM_002,
    OUTER_001_LEGACY,
    OUTER_001_V5_HOODIE,
    OUTER_002,
    FALLBACK_SWATCH
}

/** 根据目录版本或单品名称校验 outer-001 是否应展示 V5 连帽卫衣实体图，避免新旧包错位。 */
fun isV5HoodieOuter001(catalogVersion: String, garmentLabel: String): Boolean {
    if (catalogVersion.contains("v5", ignoreCase = true) ||
        catalogVersion.contains("ecommerce", ignoreCase = true)
    ) return true
    return garmentLabel.contains("卫衣") ||
        garmentLabel.contains("连帽") ||
        garmentLabel.contains("2DGS", ignoreCase = true)
}

/** 纯 Kotlin 内置缩略图上下文解析，供 UI 与 JVM 单元测试共用。 */
fun resolveBuiltinGarmentThumb(
    assetId: String,
    catalogVersion: String = "",
    garmentLabel: String = ""
): BuiltinGarmentThumb = when (assetId.lowercase()) {
    "top-001" -> BuiltinGarmentThumb.TOP_001
    "top-002" -> BuiltinGarmentThumb.TOP_002
    "bottom-001" -> BuiltinGarmentThumb.BOTTOM_001
    "bottom-002" -> BuiltinGarmentThumb.BOTTOM_002
    "outer-001" -> if (isV5HoodieOuter001(catalogVersion, garmentLabel)) {
        BuiltinGarmentThumb.OUTER_001_V5_HOODIE
    } else {
        BuiltinGarmentThumb.OUTER_001_LEGACY
    }
    "outer-002" -> BuiltinGarmentThumb.OUTER_002
    else -> BuiltinGarmentThumb.FALLBACK_SWATCH
}

private fun srgbChannelLinear(channel8: Int): Double {
    val c = channel8.coerceIn(0, 255) / 255.0
    return if (c <= 0.04045) c / 12.92 else ((c + 0.055) / 1.055).pow(2.4)
}

/** 基于 sRGB 相对亮度判断是否为浅色衣物（白 T、米白裤），用于自适应切换稍深浅灰托底。 */
fun isLightGarmentColor(argb: Long): Boolean {
    val r = ((argb shr 16) and 0xFFL).toInt()
    val g = ((argb shr 8) and 0xFFL).toInt()
    val b = (argb and 0xFFL).toInt()
    val lum = 0.2126 * srgbChannelLinear(r) + 0.7152 * srgbChannelLinear(g) + 0.0722 * srgbChannelLinear(b)
    return lum >= 0.55
}

@Composable
fun garmentWellColorFor(
    meta: GarmentVisualMeta,
    isDarkStage: Boolean = false
): Color = when {
    isDarkStage -> Color(0xFF2B2E36)
    isLightGarmentColor(meta.primaryColorArgb) -> OotdGarmentWellLight
    else -> OotdGarmentWellDark
}

@DrawableRes
fun garmentThumbnailResId(assetId: String): Int? =
    garmentThumbnailResId(assetId = assetId, catalogVersion = "", garmentLabel = "")

@DrawableRes
fun garmentThumbnailResId(
    assetId: String,
    catalogVersion: String = "",
    garmentLabel: String = ""
): Int? = when (resolveBuiltinGarmentThumb(assetId, catalogVersion, garmentLabel)) {
    BuiltinGarmentThumb.TOP_001 -> R.drawable.garment_top_001
    BuiltinGarmentThumb.TOP_002 -> R.drawable.garment_top_002
    BuiltinGarmentThumb.BOTTOM_001 -> R.drawable.garment_bottom_001
    BuiltinGarmentThumb.BOTTOM_002 -> R.drawable.garment_bottom_002
    BuiltinGarmentThumb.OUTER_001_LEGACY -> R.drawable.garment_outer_001
    BuiltinGarmentThumb.OUTER_001_V5_HOODIE -> R.drawable.garment_outer_001_v5
    BuiltinGarmentThumb.OUTER_002 -> R.drawable.garment_outer_002
    BuiltinGarmentThumb.FALLBACK_SWATCH -> null
}

/**
 * 真实 3D 成衣抠图托盘：
 * 查找优先级：自定义缩略图 -> 与目录/标签上下文匹配的内置 3D 抠图 -> FabricSwatchCanvas 面料色样。
 */
@Composable
fun GarmentThumbnailWell(
    assetId: String,
    meta: GarmentVisualMeta,
    modifier: Modifier = Modifier,
    customThumbPath: String? = null,
    catalogVersion: String = "",
    garmentLabel: String = "",
    wellColor: Color = garmentWellColorFor(meta),
    imagePadding: Dp = 8.dp
) {
    val customBitmap = remember(customThumbPath) {
        if (customThumbPath.isNullOrBlank()) null
        else runCatching {
            val f = File(customThumbPath)
            if (f.isFile) decodeSampledBitmap(f.absolutePath, maxEdgePx = 512)?.asImageBitmap() else null
        }.getOrNull()
    }
    val resId = garmentThumbnailResId(
        assetId = assetId,
        catalogVersion = catalogVersion,
        garmentLabel = garmentLabel
    )

    Box(
        modifier = modifier.background(wellColor),
        contentAlignment = Alignment.Center
    ) {
        when {
            customBitmap != null -> Image(
                bitmap = customBitmap,
                contentDescription = meta.shortName,
                contentScale = ContentScale.Fit,
                modifier = Modifier
                    .fillMaxSize()
                    .padding(imagePadding)
            )
            resId != null -> Image(
                painter = painterResource(id = resId),
                contentDescription = meta.shortName,
                contentScale = ContentScale.Fit,
                modifier = Modifier
                    .fillMaxSize()
                    .padding(imagePadding)
            )
            else -> FabricSwatchCanvas(
                primaryColor = Color(meta.primaryColorArgb),
                secondaryColor = Color(meta.secondaryColorArgb),
                hasWeavePattern = meta.hasWeavePattern,
                modifier = Modifier.fillMaxSize()
            )
        }
    }
}

private fun decodeSampledBitmap(path: String, maxEdgePx: Int): android.graphics.Bitmap? {
    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeFile(path, bounds)
    if (bounds.outWidth <= 0 || bounds.outHeight <= 0) return null
    var sample = 1
    while (bounds.outWidth / sample > maxEdgePx || bounds.outHeight / sample > maxEdgePx) {
        sample *= 2
    }
    val opts = BitmapFactory.Options().apply { inSampleSize = sample }
    return BitmapFactory.decodeFile(path, opts)
}
