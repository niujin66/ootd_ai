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
import com.ootd.ai.ui.theme.OotdLinen
import java.io.File

@DrawableRes
fun garmentThumbnailResId(assetId: String): Int? = when (assetId.lowercase()) {
    "top-001" -> R.drawable.garment_top_001
    "top-002" -> R.drawable.garment_top_002
    "bottom-001" -> R.drawable.garment_bottom_001
    "bottom-002" -> R.drawable.garment_bottom_002
    "outer-001" -> R.drawable.garment_outer_001
    "outer-002" -> R.drawable.garment_outer_002
    else -> null
}

/**
 * 真实 3D 成衣抠图托盘：优先展示用户照片定制/自定义缩略图文件，其次内置 3D 抠图资源，未知远端单品回退至面料色卡。
 */
@Composable
fun GarmentThumbnailWell(
    assetId: String,
    meta: GarmentVisualMeta,
    modifier: Modifier = Modifier,
    customThumbPath: String? = null,
    wellColor: Color = OotdLinen,
    imagePadding: Dp = 8.dp
) {
    val customBitmap = remember(customThumbPath) {
        if (customThumbPath.isNullOrBlank()) null
        else runCatching {
            val f = File(customThumbPath)
            if (f.isFile) decodeSampledBitmap(f.absolutePath, maxEdgePx = 512)?.asImageBitmap() else null
        }.getOrNull()
    }
    val resId = garmentThumbnailResId(assetId)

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
