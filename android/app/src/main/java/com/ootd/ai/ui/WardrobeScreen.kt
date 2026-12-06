package com.ootd.ai.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.ui.components.GarmentThumbnailWell
import com.ootd.ai.ui.components.OotdHangerIcon
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdInkSubtle
import com.ootd.ai.ui.theme.OotdJade
import com.ootd.ai.ui.theme.OotdLinen
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRose

private enum class WardrobeFilter(val label: String, val slotKey: String?) {
    ALL("全部", null),
    INNER("内搭", LayeredOutfitState.SLOT_INNER_TOP),
    OUTER("外套", LayeredOutfitState.SLOT_OUTERWEAR),
    BOTTOM("下装", LayeredOutfitState.SLOT_BOTTOM)
}

/**
 * 数字衣橱 Tab：画廊暖白 2 列单品网格 + 真实 3D 成衣抠图，支持分类筛选与一键试穿。
 */
@Composable
fun WardrobeScreen(
    assets: ActiveAssets?,
    syncing: Boolean,
    syncMessage: String?,
    syncError: String?,
    onSyncRemote: () -> Unit,
    onTryGarment: (GarmentOption) -> Unit,
    onOpenTryOn: () -> Unit,
    modifier: Modifier = Modifier
) {
    var selectedFilter by remember { mutableStateOf(WardrobeFilter.ALL) }
    val allGarments = assets?.garments.orEmpty()
    val filtered = remember(allGarments, selectedFilter) {
        val key = selectedFilter.slotKey
        val list = if (key == null) allGarments else allGarments.filter { it.slot == key }
        val order = mapOf(
            LayeredOutfitState.SLOT_INNER_TOP to 0,
            LayeredOutfitState.SLOT_OUTERWEAR to 1,
            LayeredOutfitState.SLOT_BOTTOM to 2
        )
        list.sortedBy { order[it.slot] ?: 9 }
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp, vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text("数字衣橱", style = MaterialTheme.typography.headlineMedium, color = OotdInk)
                Spacer(Modifier.height(2.dp))
                Text(
                    text = if (allGarments.isNotEmpty()) "共 ${allGarments.size} 件精选成衣 · 已就绪" else "正在整理衣橱…",
                    style = MaterialTheme.typography.bodySmall,
                    color = OotdInkMuted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
            }
            OutlinedButton(
                onClick = onSyncRemote,
                enabled = !syncing,
                shape = RoundedCornerShape(50),
                border = BorderStroke(1.dp, OotdHairlineStrong),
                colors = ButtonDefaults.outlinedButtonColors(containerColor = OotdPaper, contentColor = OotdInk),
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 8.dp)
            ) {
                if (syncing) {
                    CircularProgressIndicator(modifier = Modifier.size(14.dp), strokeWidth = 2.dp, color = OotdInk)
                    Spacer(Modifier.width(6.dp))
                    Text("同步中")
                } else {
                    Text("云端更新", style = MaterialTheme.typography.labelLarge)
                }
            }
        }

        if (!syncMessage.isNullOrBlank()) {
            Surface(
                color = OotdPaper,
                shape = RoundedCornerShape(10.dp),
                border = BorderStroke(1.dp, OotdJade.copy(alpha = 0.35f))
            ) {
                Text(
                    text = syncMessage,
                    style = MaterialTheme.typography.bodySmall,
                    color = OotdJade,
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp)
                )
            }
        }
        if (!syncError.isNullOrBlank()) {
            Surface(
                color = OotdPaper,
                shape = RoundedCornerShape(10.dp),
                border = BorderStroke(1.dp, OotdRose.copy(alpha = 0.35f))
            ) {
                Text(
                    text = "更新失败：$syncError",
                    style = MaterialTheme.typography.bodySmall,
                    color = OotdRose,
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp)
                )
            }
        }

        // 极简分类筛选胶囊（全员极黑选中态，无研发黑话）
        LazyRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            modifier = Modifier.fillMaxWidth()
        ) {
            items(WardrobeFilter.entries) { filter ->
                val count = if (filter.slotKey == null) allGarments.size else allGarments.count { it.slot == filter.slotKey }
                val active = filter == selectedFilter
                Surface(
                    onClick = { selectedFilter = filter },
                    shape = RoundedCornerShape(50),
                    color = if (active) OotdInk else OotdPaper,
                    border = BorderStroke(1.dp, if (active) OotdInk else OotdHairline)
                ) {
                    Text(
                        text = "${filter.label} ($count)",
                        style = MaterialTheme.typography.labelLarge,
                        color = if (active) Color.White else OotdInkMuted,
                        modifier = Modifier.padding(horizontal = 14.dp, vertical = 7.dp)
                    )
                }
            }
        }

        if (filtered.isEmpty()) {
            Surface(
                color = OotdPaper,
                shape = RoundedCornerShape(12.dp),
                border = BorderStroke(1.dp, OotdHairline),
                modifier = Modifier.fillMaxWidth()
            ) {
                Column(
                    modifier = Modifier.padding(24.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    OotdHangerIcon(tint = OotdInkMuted, modifier = Modifier.size(32.dp))
                    Text("该分类暂未收录成衣", style = MaterialTheme.typography.titleMedium, color = OotdInk)
                    Button(
                        onClick = onOpenTryOn,
                        shape = RoundedCornerShape(10.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = OotdInk, contentColor = Color.White)
                    ) {
                        Text("进入 3D 试衣间")
                    }
                }
            }
        } else {
            val rows = filtered.chunked(2)
            rows.forEach { pair ->
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    pair.forEach { garment ->
                        GarmentWardrobeCard(
                            garment = garment,
                            onTryOn = { onTryGarment(garment) },
                            modifier = Modifier.weight(1f)
                        )
                    }
                    if (pair.size == 1) {
                        Spacer(Modifier.weight(1f))
                    }
                }
            }
        }

        Spacer(Modifier.height(12.dp))
    }
}

@Composable
private fun GarmentWardrobeCard(
    garment: GarmentOption,
    onTryOn: () -> Unit,
    modifier: Modifier = Modifier
) {
    val meta = remember(garment.assetId, garment.label, garment.slot) {
        GarmentUiCatalog.resolveVisualMeta(garment)
    }

    Surface(
        color = OotdPaper,
        shape = RoundedCornerShape(12.dp),
        border = BorderStroke(1.dp, OotdHairline),
        modifier = modifier
    ) {
        Column(modifier = Modifier.fillMaxWidth()) {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .aspectRatio(1f)
                    .clip(RoundedCornerShape(topStart = 12.dp, topEnd = 12.dp))
            ) {
                GarmentThumbnailWell(
                    assetId = garment.assetId,
                    meta = meta,
                    wellColor = OotdLinen,
                    imagePadding = 10.dp,
                    modifier = Modifier.matchParentSize()
                )
                Surface(
                    color = OotdPaper.copy(alpha = 0.90f),
                    shape = RoundedCornerShape(4.dp),
                    border = BorderStroke(0.5.dp, OotdHairline),
                    modifier = Modifier.align(Alignment.TopStart).padding(8.dp)
                ) {
                    Text(
                        text = GarmentUiCatalog.slotSimpleTitle(garment.slot),
                        style = MaterialTheme.typography.labelSmall,
                        color = OotdInkMuted,
                        modifier = Modifier.padding(horizontal = 7.dp, vertical = 2.dp)
                    )
                }
            }

            Column(
                modifier = Modifier.padding(11.dp),
                verticalArrangement = Arrangement.spacedBy(5.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier.weight(1f)
                    ) {
                        Box(
                            modifier = Modifier
                                .size(8.dp)
                                .clip(CircleShape)
                                .background(Color(meta.primaryColorArgb))
                                .border(0.8.dp, OotdHairlineStrong, CircleShape)
                        )
                        Spacer(Modifier.width(5.dp))
                        Text(
                            text = meta.shortName,
                            style = MaterialTheme.typography.titleSmall,
                            color = OotdInk,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                    Spacer(Modifier.width(4.dp))
                    Text(
                        text = meta.styleTag,
                        style = MaterialTheme.typography.labelSmall,
                        color = OotdInkSubtle,
                        maxLines = 1
                    )
                }

                Text(
                    text = meta.fabricNote,
                    style = MaterialTheme.typography.bodySmall,
                    color = OotdInkMuted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )

                Spacer(Modifier.height(2.dp))
                Button(
                    onClick = onTryOn,
                    shape = RoundedCornerShape(8.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = OotdInk,
                        contentColor = Color.White
                    ),
                    contentPadding = PaddingValues(horizontal = 10.dp, vertical = 7.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text("3D 试穿", fontWeight = FontWeight.Medium, style = MaterialTheme.typography.labelLarge)
                }
            }
        }
    }
}
