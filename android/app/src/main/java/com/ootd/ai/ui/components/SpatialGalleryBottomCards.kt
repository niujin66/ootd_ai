package com.ootd.ai.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.R
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.ui.GarmentUiCatalog
import com.ootd.ai.ui.GarmentVisualMeta
import com.ootd.ai.ui.LayeredOutfitSelection
import com.ootd.ai.ui.theme.LocalOotdHighContrast
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdAccentIndigoSoft
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdJade
import com.ootd.ai.ui.theme.OotdLinen
import com.ootd.ai.ui.theme.OotdOnInk
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdRose
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdTouchTarget

/**
 * 衣架前景底部「买衣单品卡」（收紧内边距与高度 + 60% 轻质白石英液态玻璃协调，释放挂衣区垂直空间）。
 */
@Composable
fun ShopBottomGalleryCard(
    item: SpatialRackItem?,
    isFavorite: Boolean,
    fitSummary: String?,
    isDarkStage: Boolean,
    onTryOnIn3dStage: () -> Unit,
    onToggleFavorite: () -> Unit
) {
    val highContrast = LocalOotdHighContrast.current
    val isLargeFont = LocalDensity.current.fontScale >= 1.45f
    val ink = if (highContrast) MaterialTheme.colorScheme.onSurface else if (isDarkStage) Color(0xFFF4F2EE) else OotdInk
    val muted = if (highContrast) MaterialTheme.colorScheme.onSurfaceVariant else if (isDarkStage) Color(0xFFC2C9D4) else OotdInkMuted

    LiquidGlassSurface(
        shape = RoundedCornerShape(20.dp),
        cornerRadius = 20.dp,
        darkSurface = isDarkStage,
        elevation = 8.dp,
        modifier = Modifier.fillMaxWidth()
    ) {
        if (item == null) {
            Text(
                text = "左右滑动衣架挑衣服，或在上面切换分类。",
                style = MaterialTheme.typography.bodySmall,
                color = muted,
                modifier = Modifier.padding(horizontal = 14.dp, vertical = 12.dp)
            )
        } else {
            Column(
                modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(6.dp)
                        ) {
                            Text(
                                text = item.title,
                                style = MaterialTheme.typography.titleSmall,
                                fontWeight = FontWeight.Bold,
                                color = ink,
                                maxLines = if (isLargeFont) 2 else 1,
                                overflow = TextOverflow.Ellipsis
                            )
                            Box(
                                modifier = Modifier
                                    .size(7.dp)
                                    .clip(CircleShape)
                                    .background(if (fitSummary?.contains("偏紧") == true) OotdRose else OotdJade)
                            )
                        }
                        Text(
                            text = listOf(item.fabric, fitSummary ?: "版型合身").filter { it.isNotBlank() }.joinToString(" · "),
                            fontSize = 11.5.sp,
                            color = muted,
                            maxLines = if (isLargeFont) 2 else 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                    if (item.priceText.isNotBlank()) {
                        Spacer(Modifier.width(OotdSpacing.Space100))
                        Text(
                            text = item.priceText,
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.Bold,
                            color = ink
                        )
                    }
                }

                if (isLargeFont) {
                    Column(
                        modifier = Modifier.fillMaxWidth(),
                        verticalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        Button(
                            onClick = onTryOnIn3dStage,
                            shape = RoundedCornerShape(OotdRadius.Pill),
                            colors = ButtonDefaults.buttonColors(
                                containerColor = OotdAccentIndigo,
                                contentColor = OotdOnInk
                            ),
                            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 8.dp),
                            modifier = Modifier
                                .fillMaxWidth()
                                .heightIn(min = OotdTouchTarget.Min)
                        ) {
                            Text("上台试穿", fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        }
                        OutlinedButton(
                            onClick = onToggleFavorite,
                            shape = RoundedCornerShape(OotdRadius.Pill),
                            border = BorderStroke(1.dp, OotdHairlineStrong),
                            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 8.dp),
                            modifier = Modifier
                                .fillMaxWidth()
                                .heightIn(min = OotdTouchTarget.Min)
                        ) {
                            Text(
                                text = if (isFavorite) "★ 已收藏" else "先收藏",
                                color = if (isFavorite) OotdAccentIndigo else ink,
                                fontWeight = FontWeight.SemiBold,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                        }
                    }
                } else {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        OutlinedButton(
                            onClick = onToggleFavorite,
                            shape = RoundedCornerShape(OotdRadius.Pill),
                            border = BorderStroke(1.dp, if (highContrast) MaterialTheme.colorScheme.outline else OotdHairlineStrong),
                            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                            modifier = Modifier
                                .weight(0.40f)
                                .heightIn(min = 42.dp)
                        ) {
                            Text(
                                text = if (isFavorite) "★ 已收藏" else "先收藏",
                                fontSize = 12.sp,
                                color = if (isFavorite) OotdAccentIndigo else ink,
                                fontWeight = FontWeight.SemiBold,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                        }
                        Button(
                            onClick = onTryOnIn3dStage,
                            shape = RoundedCornerShape(OotdRadius.Pill),
                            colors = ButtonDefaults.buttonColors(
                                containerColor = OotdAccentIndigo,
                                contentColor = OotdOnInk
                            ),
                            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 6.dp),
                            modifier = Modifier
                                .weight(0.60f)
                                .heightIn(min = 42.dp)
                        ) {
                            Text("上台试穿", fontSize = 12.5.sp, fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        }
                    }
                }
            }
        }
    }
}

/**
 * 「我的旧衣 & AI 推荐」紧致底部画廊卡（60% 轻质白石英液态玻璃 + 左侧原样保留原版 `mascot_bunny.png` 零重绘）。
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun AiStylistBottomGalleryCard(
    occasion: String,
    summaryText: String?,
    busy: Boolean,
    pinnedCount: Int,
    isDarkStage: Boolean,
    onSelectOccasion: (String) -> Unit,
    onInspectFull3dOutfit: () -> Unit
) {
    val highContrast = LocalOotdHighContrast.current
    val isLargeFont = LocalDensity.current.fontScale >= 1.45f
    val ink = if (highContrast) MaterialTheme.colorScheme.onSurface else if (isDarkStage) Color(0xFFF4F2EE) else OotdInk
    val muted = if (highContrast) MaterialTheme.colorScheme.onSurfaceVariant else if (isDarkStage) Color(0xFFC2C9D4) else OotdInkMuted

    LiquidGlassSurface(
        shape = RoundedCornerShape(20.dp),
        cornerRadius = 20.dp,
        darkSurface = isDarkStage,
        elevation = 8.dp,
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Image(
                    painter = painterResource(id = R.drawable.mascot_bunny),
                    contentDescription = "衣序小蓝兔",
                    contentScale = ContentScale.Crop,
                    modifier = Modifier
                        .size(40.dp)
                        .clip(CircleShape)
                        .border(1.dp, OotdHairline, CircleShape)
                        .background(OotdLinen)
                )
                Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        Text(
                            text = "AI 帮你搭",
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.Bold,
                            color = ink
                        )
                        if (pinnedCount > 0) {
                            Text(
                                text = "· 新旧混搭",
                                style = MaterialTheme.typography.labelSmall,
                                color = OotdAccentIndigo,
                                fontWeight = FontWeight.SemiBold
                            )
                        }
                    }
                    Text(
                        text = if (busy) "正在按「$occasion」帮你想搭配…" else (summaryText ?: "选个场合，用家里衣服一键配整套"),
                        fontSize = 11.5.sp,
                        lineHeight = 15.sp,
                        color = muted,
                        maxLines = if (isLargeFont) 4 else 2,
                        overflow = TextOverflow.Ellipsis
                    )
                }
            }

            if (isLargeFont) {
                Column(
                    modifier = Modifier.fillMaxWidth(),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        listOf("通勤", "约会", "休闲").forEach { occ ->
                            val active = occasion == occ
                            Surface(
                                shape = RoundedCornerShape(OotdRadius.Pill),
                                color = if (active) OotdAccentIndigoSoft else OotdLinen,
                                border = BorderStroke(1.dp, if (active) OotdAccentIndigo else OotdHairline),
                                modifier = Modifier
                                    .clip(RoundedCornerShape(OotdRadius.Pill))
                                    .clickable { onSelectOccasion(occ) }
                            ) {
                                Text(
                                    text = occ,
                                    fontSize = 11.5.sp,
                                    fontWeight = if (active) FontWeight.Bold else FontWeight.Medium,
                                    color = if (active) OotdAccentIndigo else OotdInk,
                                    modifier = Modifier.padding(horizontal = 11.dp, vertical = 6.dp)
                                )
                            }
                        }
                    }
                    Button(
                        onClick = onInspectFull3dOutfit,
                        shape = RoundedCornerShape(OotdRadius.Pill),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = OotdAccentIndigo,
                            contentColor = OotdOnInk
                        ),
                        contentPadding = PaddingValues(horizontal = 14.dp, vertical = 8.dp),
                        modifier = Modifier
                            .fillMaxWidth()
                            .heightIn(min = OotdTouchTarget.Min)
                    ) {
                        Text("穿上看看", fontSize = 12.sp, fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
            } else {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("通勤", "约会", "休闲").forEach { occ ->
                            val active = occasion == occ
                            Surface(
                                shape = RoundedCornerShape(OotdRadius.Pill),
                                color = if (active) OotdAccentIndigoSoft else (if (highContrast) Color(0xFF1A1A20) else OotdPaper.copy(alpha = 0.85f)),
                                border = BorderStroke(1.dp, if (active) OotdAccentIndigo else OotdHairline),
                                modifier = Modifier
                                    .clip(RoundedCornerShape(OotdRadius.Pill))
                                    .clickable { onSelectOccasion(occ) }
                            ) {
                                Text(
                                    text = occ,
                                    fontSize = 11.sp,
                                    fontWeight = if (active) FontWeight.Bold else FontWeight.Medium,
                                    color = if (active) OotdAccentIndigo else ink,
                                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                                )
                            }
                        }
                    }

                    Button(
                        onClick = onInspectFull3dOutfit,
                        shape = RoundedCornerShape(OotdRadius.Pill),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = OotdAccentIndigo,
                            contentColor = OotdOnInk
                        ),
                        contentPadding = PaddingValues(horizontal = 14.dp, vertical = 6.dp),
                        modifier = Modifier.heightIn(min = 40.dp)
                    ) {
                        Text("穿上看看", fontSize = 12.sp, fontWeight = FontWeight.Bold)
                    }
                }
            }
        }
    }
}

/**
 * 对比态「换件对比」轻单排横向单品选择条：
 * 允许在不退出对比态、不丢弃快照 A 的前提下，直接给当前 B 切换另一件成衣做实时分屏比对。
 */
@Composable
fun CompareGarmentQuickStrip(
    garments: List<GarmentOption>,
    currentSelection: LayeredOutfitSelection,
    customMetaMap: Map<String, GarmentVisualMeta>,
    catalogVersion: String,
    isDarkStage: Boolean,
    onSelectGarmentForB: (GarmentOption) -> Unit,
    modifier: Modifier = Modifier
) {
    val highContrast = LocalOotdHighContrast.current
    val ink = if (highContrast) MaterialTheme.colorScheme.onSurface else if (isDarkStage) Color(0xFFF4F2EE) else OotdInk
    val activeBg = if (highContrast) MaterialTheme.colorScheme.primary else OotdAccentIndigo
    val activeFg = if (highContrast) MaterialTheme.colorScheme.onPrimary else Color.White

    LiquidGlassSurface(
        shape = RoundedCornerShape(18.dp),
        cornerRadius = 18.dp,
        darkSurface = isDarkStage,
        elevation = 7.dp,
        modifier = modifier.fillMaxWidth()
    ) {
        LazyRow(
            contentPadding = PaddingValues(horizontal = 10.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            items(garments, key = { it.assetId }) { garment ->
                val meta = GarmentUiCatalog.resolveVisualMeta(garment, customMetaMap, catalogVersion)
                val worn = currentSelection.idFor(garment.slot) == garment.assetId
                Surface(
                    shape = RoundedCornerShape(OotdRadius.Pill),
                    color = when {
                        worn -> activeBg
                        highContrast -> Color(0xFF141418)
                        isDarkStage -> Color.White.copy(alpha = 0.12f)
                        else -> OotdPaper.copy(alpha = 0.88f)
                    },
                    border = BorderStroke(
                        width = if (worn || highContrast) 1.5.dp else 1.dp,
                        color = if (worn) activeBg else if (highContrast) MaterialTheme.colorScheme.outline else OotdHairline
                    ),
                    modifier = Modifier
                        .heightIn(min = if (highContrast) 44.dp else 36.dp)
                        .clip(RoundedCornerShape(OotdRadius.Pill))
                        .clickable { onSelectGarmentForB(garment) }
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 7.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(5.dp)
                    ) {
                        Box(
                            modifier = Modifier
                                .size(7.dp)
                                .clip(CircleShape)
                                .background(if (worn) activeFg else Color(meta.primaryColorArgb))
                        )
                        Text(
                            text = meta.shortName,
                            fontSize = 11.5.sp,
                            fontWeight = if (worn) FontWeight.Bold else FontWeight.Medium,
                            color = if (worn) activeFg else ink,
                            maxLines = 1
                        )
                    }
                }
            }
        }
    }
}
