package com.ootd.ai.ui.components

import androidx.annotation.DrawableRes
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.ootd.ai.R
import com.ootd.ai.ui.GarmentVisualMeta
import com.ootd.ai.ui.theme.OotdLinen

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
 * 真实 3D 离屏棚拍单品抠图托盘；远端新增未收录 ID 时优雅回退至面料色卡纹理。
 */
@Composable
fun GarmentThumbnailWell(
    assetId: String,
    meta: GarmentVisualMeta,
    modifier: Modifier = Modifier,
    wellColor: Color = OotdLinen,
    imagePadding: Dp = 8.dp
) {
    val resId = garmentThumbnailResId(assetId)
    Box(
        modifier = modifier.background(wellColor),
        contentAlignment = Alignment.Center
    ) {
        if (resId != null) {
            Image(
                painter = painterResource(id = resId),
                contentDescription = meta.shortName,
                contentScale = ContentScale.Fit,
                modifier = Modifier
                    .fillMaxSize()
                    .padding(imagePadding)
            )
        } else {
            FabricSwatchCanvas(
                primaryColor = Color(meta.primaryColorArgb),
                secondaryColor = Color(meta.secondaryColorArgb),
                hasWeavePattern = meta.hasWeavePattern,
                modifier = Modifier.fillMaxSize()
            )
        }
    }
}
