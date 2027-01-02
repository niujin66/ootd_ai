package com.ootd.ai.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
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
import com.ootd.ai.data.SavedOutfit
import com.ootd.ai.ui.components.GarmentThumbnailWell
import com.ootd.ai.ui.components.NordicEditorialHeader
import com.ootd.ai.ui.components.OotdBookmarkIcon
import com.ootd.ai.ui.components.garmentWellColorFor
import com.ootd.ai.ui.theme.LocalOotdBottomDockInset
import com.ootd.ai.ui.theme.LocalOotdLayoutMetrics
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdAccentIndigoSoft
import com.ootd.ai.ui.theme.OotdAlabaster
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdInkSubtle
import com.ootd.ai.ui.theme.OotdLinen
import com.ootd.ai.ui.theme.OotdNavy
import com.ootd.ai.ui.theme.OotdOnInk
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdRose
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdTouchTarget

/**
 * 搭配灵感集 Tab：
 * - 区分「我的收藏」与「精选搭配」，不把内置预设算作个人收藏
 * - 透传 catalogVersion 与标签上下文，确保 V5 藏青连帽卫衣缩略图和理由一致
 * - 恢复搭配前核验当前目录是否包含全部单品，缺件时给出清晰提示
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
    val catalogVersion = assets?.catalogVersion.orEmpty()
    val garmentsById = remember(assets) {
        assets?.garments?.associateBy { it.assetId }.orEmpty()
    }
    val customOutfits = remember(outfits) { outfits.filter { !it.isBuiltIn } }
    val presetOutfits = remember(outfits) { outfits.filter { it.isBuiltIn } }
    var applyNotice by remember { mutableStateOf<String?>(null) }

    fun handleApply(outfit: SavedOutfit) {
        if (assets == null) {
            applyNotice = "请等待当前人物衣橱加载完成"
            return
        }
        val missingIds = outfit.garmentIds.filterNot { garmentsById.containsKey(it) }
        if (missingIds.isNotEmpty()) {
            val missingNames = missingIds.map { gid ->
                GarmentUiCatalog.resolveVisualMeta(
                    garment = GarmentOption(assetId = gid, label = "", path = ""),
                    customMetaMap = customMetaMap,
                    catalogVersion = catalogVersion
                ).shortName
            }
            applyNotice = "当前模特（${assets.personDisplayName}）暂缺「${missingNames.joinToString("、")}」，暂无法完整恢复该搭配"
            return
        }
        applyNotice = null
        onApplyOutfit(outfit)
    }

    val layoutMetrics = LocalOotdLayoutMetrics.current
    val bottomDockInset = LocalOotdBottomDockInset.current

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(OotdAlabaster)
            .verticalScroll(rememberScrollState())
            .padding(
                start = layoutMetrics.screenMargin,
                end = layoutMetrics.screenMargin,
                top = OotdSpacing.Space200,
                bottom = bottomDockInset + OotdSpacing.Space300
            ),
        verticalArrangement = Arrangement.spacedBy(OotdSpacing.Space200)
    ) {
        NordicEditorialHeader(
            englishTitle = "搭配集",
            subtitle = "收藏和常穿搭配",
            showPeachDot = true,
            trailing = {
                Button(
                    onClick = onEnterTryOn,
                    shape = RoundedCornerShape(OotdRadius.Pill),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = OotdAccentIndigo,
                        contentColor = OotdOnInk
                    ),
                    contentPadding = PaddingValues(horizontal = OotdSpacing.Space200, vertical = OotdSpacing.Space100),
                    modifier = Modifier.heightIn(min = OotdTouchTarget.Min)
                ) {
                    Text("+ 新建搭配", style = MaterialTheme.typography.labelLarge)
                }
            }
        )

        applyNotice?.let { msg ->
            Surface(
                color = OotdPaper,
                shape = RoundedCornerShape(10.dp),
                border = BorderStroke(1.dp, OotdRose.copy(alpha = 0.45f)),
                modifier = Modifier.fillMaxWidth()
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(msg, style = MaterialTheme.typography.bodySmall, color = OotdRose, modifier = Modifier.weight(1f))
                    Spacer(Modifier.width(8.dp))
                    Text(
                        text = "知道了",
                        style = MaterialTheme.typography.labelSmall,
                        color = OotdAccentIndigo,
                        modifier = Modifier.clickable { applyNotice = null }
                    )
                }
            }
        }

        Text(
            text = "我的收藏（${customOutfits.size} 套）",
            style = MaterialTheme.typography.titleMedium,
            color = OotdInk
        )

        if (customOutfits.isEmpty()) {
            Surface(
                color = OotdPaper,
                shape = RoundedCornerShape(12.dp),
                border = BorderStroke(1.dp, OotdHairline),
                modifier = Modifier.fillMaxWidth()
            ) {
                Text(
                    text = "还没有收藏搭配，试衣时点右侧书签就能存下来。",
                    style = MaterialTheme.typography.bodySmall,
                    color = OotdInkMuted,
                    modifier = Modifier.padding(16.dp)
                )
            }
        } else {
            customOutfits.forEach { outfit ->
                OutfitLookCard(
                    outfit = outfit,
                    catalogVersion = catalogVersion,
                    garmentsById = garmentsById,
                    customThumbMap = customThumbMap,
                    customMetaMap = customMetaMap,
                    onApply = { handleApply(outfit) },
                    onDelete = { onDeleteOutfit(outfit.id) }
                )
            }
        }

        if (presetOutfits.isNotEmpty()) {
            Spacer(Modifier.height(4.dp))
            Text(
                text = "精选搭配（${presetOutfits.size} 套）",
                style = MaterialTheme.typography.titleMedium,
                color = OotdInk
            )
            presetOutfits.forEach { outfit ->
                OutfitLookCard(
                    outfit = outfit,
                    catalogVersion = catalogVersion,
                    garmentsById = garmentsById,
                    customThumbMap = customThumbMap,
                    customMetaMap = customMetaMap,
                    onApply = { handleApply(outfit) },
                    onDelete = { onDeleteOutfit(outfit.id) }
                )
            }
        }

        Spacer(Modifier.height(12.dp))
    }
}

@Composable
private fun OutfitLookCard(
    outfit: SavedOutfit,
    catalogVersion: String,
    garmentsById: Map<String, GarmentOption>,
    customThumbMap: Map<String, String>,
    customMetaMap: Map<String, GarmentVisualMeta>,
    onApply: () -> Unit,
    onDelete: () -> Unit
) {
    var expandReason by remember { mutableStateOf(false) }

        Surface(
            color = OotdPaper,
            shape = RoundedCornerShape(OotdRadius.Medium),
            border = BorderStroke(1.dp, OotdHairline),
            modifier = Modifier.fillMaxWidth()
        ) {
            Column(
                modifier = Modifier.padding(OotdSpacing.CardPadding),
                verticalArrangement = Arrangement.spacedBy(OotdSpacing.Space150)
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
                        tint = if (outfit.isBuiltIn) OotdInkMuted else OotdAccentIndigo,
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
                    color = if (outfit.isBuiltIn) OotdLinen else OotdAccentIndigoSoft,
                    shape = RoundedCornerShape(50)
                ) {
                    Text(
                        text = if (outfit.isBuiltIn) "精选参考" else "我的收藏",
                        style = MaterialTheme.typography.labelSmall,
                        color = if (outfit.isBuiltIn) OotdInkMuted else OotdAccentIndigo,
                        modifier = Modifier.padding(horizontal = 9.dp, vertical = 3.dp)
                    )
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                outfit.garmentIds.take(3).forEach { gid ->
                    val option = garmentsById[gid] ?: GarmentOption(gid, gid, "")
                    val meta = GarmentUiCatalog.resolveVisualMeta(option, customMetaMap, catalogVersion)
                    val wellColor = garmentWellColorFor(meta)
                    Surface(
                        color = wellColor,
                        shape = RoundedCornerShape(10.dp),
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
                                catalogVersion = catalogVersion,
                                garmentLabel = option.label,
                                wellColor = wellColor,
                                imagePadding = 3.dp,
                                modifier = Modifier
                                    .size(62.dp)
                                    .clip(RoundedCornerShape(8.dp))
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
                    maxLines = if (expandReason) 6 else 2,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.clickable { expandReason = !expandReason }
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
                    shape = RoundedCornerShape(10.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = OotdNavy,
                        contentColor = OotdOnInk
                    ),
                    contentPadding = PaddingValues(horizontal = 16.dp, vertical = 9.dp)
                ) {
                    Text("换上这套", fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.labelLarge)
                }
            }
        }
    }
}
