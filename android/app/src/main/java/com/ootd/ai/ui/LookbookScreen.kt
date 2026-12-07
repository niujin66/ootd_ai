package com.ootd.ai.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.data.SavedOutfit
import com.ootd.ai.ui.components.GarmentThumbnailWell
import com.ootd.ai.ui.components.OotdBookmarkIcon
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdInkSubtle
import com.ootd.ai.ui.theme.OotdLinen
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRose

/**
 * 搭配灵感集 Tab：真实 3D 单品抠图拼贴展示精选与收藏造型，一键复现整套穿搭。
 */
@Composable
fun LookbookScreen(
    outfits: List<SavedOutfit>,
    assets: ActiveAssets?,
    customThumbMap: Map<String, String> = emptyMap(),
    customMetaMap: Map<String, GarmentVisualMeta> = emptyMap(),
    onApplyOutfit: (SavedOutfit) -> Unit,
    onDeleteOutfit: (String) -> Unit,
    onEnterTryOn: () -> Unit,
    modifier: Modifier = Modifier
) {
    val garmentsById = remember(assets) {
        assets?.garments?.associateBy { it.assetId }.orEmpty()
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp, vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        Column(
            modifier = Modifier.fillMaxWidth(),
            verticalArrangement = Arrangement.spacedBy(4.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "搭配灵感集",
                    style = MaterialTheme.typography.headlineMedium,
                    color = OotdInk,
                    modifier = Modifier.weight(1f)
                )
                Spacer(Modifier.width(8.dp))
                OutlinedButton(
                    onClick = onEnterTryOn,
                    shape = RoundedCornerShape(50),
                    border = BorderStroke(1.dp, OotdHairlineStrong),
                    colors = ButtonDefaults.outlinedButtonColors(containerColor = OotdPaper, contentColor = OotdInk),
                    contentPadding = PaddingValues(horizontal = 13.dp, vertical = 8.dp)
                ) {
                    Text("+ 新建搭配", style = MaterialTheme.typography.labelLarge)
                }
            }
            Text(
                text = "试衣间点击收藏即可保存个人造型（共 ${outfits.size} 套）",
                style = MaterialTheme.typography.bodySmall,
                color = OotdInkMuted
            )
        }

        outfits.forEach { outfit ->
            OutfitLookCard(
                outfit = outfit,
                garmentsById = garmentsById,
                customThumbMap = customThumbMap,
                customMetaMap = customMetaMap,
                onApply = { onApplyOutfit(outfit) },
                onDelete = { onDeleteOutfit(outfit.id) }
            )
        }

        Spacer(Modifier.height(12.dp))
    }
}

@Composable
private fun OutfitLookCard(
    outfit: SavedOutfit,
    garmentsById: Map<String, GarmentOption>,
    customThumbMap: Map<String, String>,
    customMetaMap: Map<String, GarmentVisualMeta>,
    onApply: () -> Unit,
    onDelete: () -> Unit
) {
    Surface(
        color = OotdPaper,
        shape = RoundedCornerShape(12.dp),
        border = BorderStroke(1.dp, OotdHairline),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(11.dp)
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
                    OotdBookmarkIcon(
                        tint = if (outfit.isBuiltIn) OotdInkMuted else OotdInk,
                        filled = true,
                        modifier = Modifier.size(15.dp)
                    )
                    Spacer(Modifier.width(7.dp))
                    Text(
                        text = outfit.title,
                        style = MaterialTheme.typography.titleMedium,
                        color = OotdInk,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }

                Spacer(Modifier.width(8.dp))
                Surface(
                    color = OotdLinen,
                    shape = RoundedCornerShape(50)
                ) {
                    Text(
                        text = if (outfit.isBuiltIn) "编辑精选" else "个人收藏",
                        style = MaterialTheme.typography.labelSmall,
                        color = OotdInkMuted,
                        modifier = Modifier.padding(horizontal = 9.dp, vertical = 3.dp)
                    )
                }
            }

            // 3 列真实 3D 单品拼贴框
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                outfit.garmentIds.take(3).forEach { gid ->
                    val option = garmentsById[gid] ?: GarmentOption(gid, gid, "")
                    val meta = GarmentUiCatalog.resolveVisualMeta(option, customMetaMap)
                    Surface(
                        color = OotdLinen,
                        shape = RoundedCornerShape(8.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Column(
                            horizontalAlignment = Alignment.CenterHorizontally,
                            modifier = Modifier.padding(vertical = 8.dp, horizontal = 6.dp)
                        ) {
                            GarmentThumbnailWell(
                                assetId = gid,
                                meta = meta,
                                customThumbPath = customThumbMap[gid],
                                imagePadding = 2.dp,
                                modifier = Modifier.size(62.dp)
                            )
                            Spacer(Modifier.height(4.dp))
                            Text(
                                text = meta.miniName,
                                style = MaterialTheme.typography.labelSmall,
                                color = OotdInkMuted,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                        }
                    }
                }
            }

            if (outfit.reason.isNotBlank()) {
                Text(
                    text = outfit.reason,
                    style = MaterialTheme.typography.bodySmall,
                    color = OotdInkMuted,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis
                )
            } else {
                val sceneTag = listOf(outfit.scene, outfit.preference).filter { it.isNotBlank() }.joinToString(" · ")
                if (sceneTag.isNotBlank()) {
                    Text(
                        text = sceneTag,
                        style = MaterialTheme.typography.labelMedium,
                        color = OotdInkSubtle
                    )
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                if (!outfit.isBuiltIn) {
                    TextButton(
                        onClick = onDelete,
                        colors = ButtonDefaults.textButtonColors(contentColor = OotdRose),
                        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 4.dp)
                    ) {
                        Text("删除", style = MaterialTheme.typography.labelMedium)
                    }
                } else {
                    Spacer(Modifier.width(1.dp))
                }

                Button(
                    onClick = onApply,
                    shape = RoundedCornerShape(8.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = OotdInk,
                        contentColor = Color.White
                    ),
                    contentPadding = PaddingValues(horizontal = 16.dp, vertical = 9.dp)
                ) {
                    Text("换上这套", fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.labelLarge)
                }
            }
        }
    }
}
