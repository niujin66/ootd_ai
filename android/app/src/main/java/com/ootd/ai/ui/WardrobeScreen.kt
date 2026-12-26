package com.ootd.ai.ui

import android.graphics.BitmapFactory
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.CustomStoredItem
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.data.RemotePerson
import com.ootd.ai.ui.components.GarmentThumbnailWell
import com.ootd.ai.ui.components.LiquidGlassCircleButton
import com.ootd.ai.ui.components.LiquidGlassPillButton
import com.ootd.ai.ui.components.LiquidGlassTone
import com.ootd.ai.ui.components.OotdHangerIcon
import com.ootd.ai.ui.components.OotdRefreshIcon
import com.ootd.ai.ui.components.ReconstructUploadCard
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
import com.ootd.ai.ui.theme.OotdJade
import com.ootd.ai.ui.theme.OotdLinen
import com.ootd.ai.ui.theme.OotdNavy
import com.ootd.ai.ui.theme.OotdOnInk
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRose
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdTouchTarget
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private enum class WardrobeFilter(val label: String, val slotKey: String?) {
    ALL("全部", null),
    INNER("内搭", LayeredOutfitState.SLOT_INNER_TOP),
    OUTER("外套", LayeredOutfitState.SLOT_OUTERWEAR),
    BOTTOM("下装", LayeredOutfitState.SLOT_BOTTOM)
}

private enum class UploadModalMode(val title: String) {
    PHOTO("用照片制作"),
    GLB("导入模型"),
    RECONSTRUCT_VIDEO("视频重建")
}

private data class TemplateChoice(val templateId: String, val slot: String, val title: String)

/**
 * 「我的衣橱」页面：
 * - 单行页头（衣橱总数归入标题）+ 图标同步 + 「+ 上传」
 * - 轻量文字 + 靛蓝下划线分类筛选
 * - 2 列 4:5 自适应托底大图卡片（白衣用冷浅灰，深衣用暖灰），去重复角标与每卡黑按钮
 */
@Composable
fun WardrobeScreen(
    assets: ActiveAssets?,
    customThumbMap: Map<String, String> = emptyMap(),
    customMetaMap: Map<String, GarmentVisualMeta> = emptyMap(),
    customPersons: List<CustomStoredItem> = emptyList(),
    syncing: Boolean,
    syncMessage: String?,
    syncError: String?,
    onSyncRemote: () -> Unit,
    onOpenRackShowroom: () -> Unit = {},
    onTryGarment: (GarmentOption) -> Unit,
    onOpenTryOn: () -> Unit,
    onCreateFromPhoto: suspend (
        templateId: String,
        slot: String,
        displayName: String,
        chestOnly: Boolean,
        photoUri: Uri,
        syncToServer: Boolean
    ) -> Result<GarmentOption> = { _, _, _, _, _, _ -> Result.failure(IllegalStateException("未接入生成回调")) },
    onImportCustomGlb: suspend (
        assetType: String,
        slot: String,
        displayName: String,
        glbUri: Uri,
        syncToServer: Boolean
    ) -> Result<String> = { _, _, _, _, _ -> Result.failure(IllegalStateException("未接入导入回调")) },
    onActivateCustomPerson: (String?) -> Unit = {},
    onDeleteCustomAsset: (String) -> Unit = {},
    selectedPersonId: String = "person-001",
    availablePersons: List<RemotePerson> = emptyList(),
    onSelectPerson: (String) -> Unit = {},
    onReconstructSucceeded: (personId: String, publishedAssetId: String?) -> Unit = { _, _ -> },
    modifier: Modifier = Modifier
) {
    var selectedFilter by remember { mutableStateOf(WardrobeFilter.ALL) }
    var showUploadDialog by remember { mutableStateOf(false) }
    var detailGarment by remember { mutableStateOf<GarmentOption?>(null) }

    val catalogVersion = assets?.catalogVersion.orEmpty()
    val allGarments = assets?.garments.orEmpty()
    val filtered = remember(allGarments, selectedFilter, customMetaMap) {
        val key = selectedFilter.slotKey
        val list = if (key == null) allGarments else allGarments.filter { it.slot == key }
        val order = mapOf(
            LayeredOutfitState.SLOT_INNER_TOP to 0,
            LayeredOutfitState.SLOT_OUTERWEAR to 1,
            LayeredOutfitState.SLOT_BOTTOM to 2
        )
        list.sortedWith(
            compareByDescending<GarmentOption> { customMetaMap.containsKey(it.assetId) || it.assetId.startsWith("custom-") }
                .thenBy { order[it.slot] ?: 9 }
        )
    }

    val templateChoices = remember(allGarments, customMetaMap, catalogVersion) {
        allGarments
            .filter { !it.assetId.startsWith("custom-") }
            .map { g ->
                val meta = GarmentUiCatalog.resolveVisualMeta(g, customMetaMap, catalogVersion)
                TemplateChoice(templateId = g.assetId, slot = g.slot, title = meta.shortName)
            }
    }

    BoxWithConstraints(
        modifier = modifier
            .fillMaxSize()
            .background(OotdAlabaster)
    ) {
        val layoutMetrics = LocalOotdLayoutMetrics.current
        val bottomDockInset = LocalOotdBottomDockInset.current
        val horizontalPad = layoutMetrics.screenMargin
        val gridCols = layoutMetrics.wardrobeColumns

        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(start = horizontalPad, end = horizontalPad, top = OotdSpacing.Space200, bottom = bottomDockInset + OotdSpacing.Space300),
            verticalArrangement = Arrangement.spacedBy(OotdSpacing.Space150)
        ) {
            // 1. 页头：我的衣橱 6 件 | 70% 液态玻璃同步圆钮 + 展厅 + 上传胶囊
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(
                    verticalAlignment = Alignment.Bottom,
                    modifier = Modifier.weight(1f)
                ) {
                    Text(
                        text = "我的衣橱",
                        style = MaterialTheme.typography.headlineMedium,
                        color = OotdInk,
                        maxLines = 1
                    )
                    Spacer(Modifier.width(OotdSpacing.Space100))
                    Text(
                        text = if (assets == null) "加载中" else "${allGarments.size} 件",
                        style = MaterialTheme.typography.bodyMedium,
                        color = OotdInkMuted,
                        modifier = Modifier.padding(bottom = OotdSpacing.Space025)
                    )
                }

                Row(
                    horizontalArrangement = Arrangement.spacedBy(OotdSpacing.Space100),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    LiquidGlassCircleButton(
                        onClick = onSyncRemote,
                        enabled = !syncing,
                        size = OotdTouchTarget.Min,
                        elevation = 5.dp,
                        accessibilityLabel = if (syncing) "正在同步衣橱" else "同步衣橱"
                    ) {
                        if (syncing) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(18.dp),
                                strokeWidth = 2.dp,
                                color = OotdAccentIndigo
                            )
                        } else {
                            OotdRefreshIcon(tint = OotdInk, modifier = Modifier.size(20.dp))
                        }
                    }

                    LiquidGlassPillButton(
                        onClick = onOpenRackShowroom,
                        tone = LiquidGlassTone.SKY_TINT,
                        minHeight = OotdTouchTarget.CompactButton,
                        elevation = 5.dp,
                        contentPadding = PaddingValues(horizontal = OotdSpacing.Space150, vertical = OotdSpacing.Space100)
                    ) {
                        Text("衣架展厅", style = MaterialTheme.typography.labelLarge, color = OotdInk)
                    }

                    LiquidGlassPillButton(
                        onClick = { showUploadDialog = true },
                        tone = LiquidGlassTone.OBSIDIAN_CTA,
                        minHeight = OotdTouchTarget.CompactButton,
                        elevation = 6.dp,
                        contentPadding = PaddingValues(horizontal = OotdSpacing.Space200, vertical = OotdSpacing.Space100)
                    ) {
                        Text("+ 上传", style = MaterialTheme.typography.labelLarge)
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
                    Row(
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = "同步失败：$syncError",
                            style = MaterialTheme.typography.bodySmall,
                            color = OotdRose,
                            modifier = Modifier.weight(1f)
                        )
                        Spacer(Modifier.width(8.dp))
                        Text(
                            text = "重试",
                            style = MaterialTheme.typography.labelMedium,
                            color = OotdAccentIndigo,
                            modifier = Modifier.clickable(enabled = !syncing, onClick = onSyncRemote)
                        )
                    }
                }
            }

            if (availablePersons.size > 1) {
                LazyRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier.fillMaxWidth()
                ) {
                    items(availablePersons, key = { it.personId }) { person ->
                        val active = person.personId == selectedPersonId
                        val label = buildString {
                            val shown = person.displayName.takeIf { it.isNotBlank() && it != person.personId }
                                ?: GarmentUiCatalog.personDisplayName(person.personId)
                            append(shown)
                            if (person.garmentCount > 0) append(" · ${person.garmentCount}")
                        }
                        Surface(
                            onClick = { onSelectPerson(person.personId) },
                            shape = RoundedCornerShape(50),
                            color = if (active) OotdAccentIndigoSoft else OotdPaper,
                            border = BorderStroke(1.dp, if (active) OotdAccentIndigo else OotdHairline)
                        ) {
                            Text(
                                text = label,
                                style = MaterialTheme.typography.labelMedium,
                                fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
                                color = if (active) OotdAccentIndigo else OotdInkMuted,
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp)
                            )
                        }
                    }
                }
            }

            // 2. 轻量分类筛选（一行文字 + 靛蓝下划线）
            Column(modifier = Modifier.fillMaxWidth()) {
                LazyRow(
                    horizontalArrangement = Arrangement.spacedBy(22.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    items(WardrobeFilter.entries) { filter ->
                        val count = if (filter.slotKey == null) allGarments.size else allGarments.count { it.slot == filter.slotKey }
                        val active = filter == selectedFilter
                        Column(
                            modifier = Modifier
                                .clip(RoundedCornerShape(6.dp))
                                .clickable { selectedFilter = filter }
                                .padding(top = 4.dp, bottom = 2.dp),
                            horizontalAlignment = Alignment.CenterHorizontally
                        ) {
                            Text(
                                text = "${filter.label} $count",
                                style = MaterialTheme.typography.titleSmall,
                                color = if (active) OotdAccentIndigo else OotdInkMuted,
                                fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
                                maxLines = 1
                            )
                            Spacer(Modifier.height(6.dp))
                            Box(
                                modifier = Modifier
                                    .width(30.dp)
                                    .height(2.dp)
                                    .background(if (active) OotdAccentIndigo else Color.Transparent)
                            )
                        }
                    }
                }
                HorizontalDivider(thickness = 0.8.dp, color = OotdHairline)
            }

            // 3. 成衣 2 列大图展示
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
                        Text(
                            text = if (allGarments.isEmpty()) "衣橱暂未收录成衣" else "该分类暂未收录成衣",
                            style = MaterialTheme.typography.titleMedium,
                            color = OotdInk
                        )
                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            if (selectedFilter != WardrobeFilter.ALL && allGarments.isNotEmpty()) {
                                OutlinedButton(
                                    onClick = { selectedFilter = WardrobeFilter.ALL },
                                    shape = RoundedCornerShape(10.dp),
                                    border = BorderStroke(1.dp, OotdHairlineStrong)
                                ) {
                                    Text("查看全部", color = OotdInk)
                                }
                            }
                            Button(
                                onClick = onOpenTryOn,
                                shape = RoundedCornerShape(10.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = OotdNavy, contentColor = OotdOnInk)
                            ) {
                                Text("进入 3D 试衣间")
                            }
                        }
                    }
                }
            } else {
                // M3 自适应多列网格：手机 2 列 / 折叠屏 3 列 / 平板大屏 4 列
                val rows = filtered.chunked(gridCols)
                rows.forEach { rowItems ->
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(OotdSpacing.GridGutter)
                    ) {
                        rowItems.forEach { garment ->
                            GarmentWardrobeTile(
                                garment = garment,
                                catalogVersion = catalogVersion,
                                customThumbPath = customThumbMap[garment.assetId],
                                customMetaMap = customMetaMap,
                                onTryOn = { onTryGarment(garment) },
                                onOpenDetail = { detailGarment = garment },
                                modifier = Modifier.weight(1f)
                            )
                        }
                        repeat(gridCols - rowItems.size) {
                            Spacer(Modifier.weight(1f))
                        }
                    }
                }
            }

            Spacer(Modifier.height(12.dp))
        }
    }

    detailGarment?.let { item ->
        val isCustom = customMetaMap.containsKey(item.assetId) || item.assetId.startsWith("custom-")
        val meta = GarmentUiCatalog.resolveVisualMeta(item, customMetaMap, catalogVersion)
        GarmentDetailDialog(
            garment = item,
            meta = meta,
            catalogVersion = catalogVersion,
            customThumbPath = customThumbMap[item.assetId],
            canDelete = isCustom,
            onDismiss = { detailGarment = null },
            onTryOn = {
                detailGarment = null
                onTryGarment(item)
            },
            onDeleteConfirmed = {
                detailGarment = null
                onDeleteCustomAsset(item.assetId)
            }
        )
    }

    if (showUploadDialog) {
        UploadCustomAssetDialog(
            hasRemoteServer = assets?.sourceLabel == "服务端",
            templateChoices = templateChoices,
            customPersons = customPersons,
            availablePersons = availablePersons,
            selectedPersonId = selectedPersonId,
            onDismiss = { showUploadDialog = false },
            onCreateFromPhoto = { tplId, slot, name, chestOnly, uri, sync ->
                val res = onCreateFromPhoto(tplId, slot, name, chestOnly, uri, sync)
                res.onSuccess { created ->
                    showUploadDialog = false
                    onTryGarment(created)
                }
                res.map { }
            },
            onImportCustomGlb = { type, slot, name, uri, sync ->
                val res = onImportCustomGlb(type, slot, name, uri, sync)
                res.onSuccess {
                    showUploadDialog = false
                    onOpenTryOn()
                }
                res.map { }
            },
            onReconstructSucceeded = { pid, aid ->
                showUploadDialog = false
                onReconstructSucceeded(pid, aid)
            },
            onActivateCustomPerson = onActivateCustomPerson,
            onDeleteCustomAsset = onDeleteCustomAsset
        )
    }
}

@Composable
private fun GarmentWardrobeTile(
    garment: GarmentOption,
    catalogVersion: String,
    customThumbPath: String?,
    customMetaMap: Map<String, GarmentVisualMeta>,
    onTryOn: () -> Unit,
    onOpenDetail: () -> Unit,
    modifier: Modifier = Modifier
) {
    val meta = remember(garment.assetId, garment.label, garment.slot, customMetaMap, catalogVersion) {
        GarmentUiCatalog.resolveVisualMeta(garment, customMetaMap, catalogVersion)
    }
    val wellColor = garmentWellColorFor(meta)

    Column(modifier = modifier) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .aspectRatio(0.82f)
                .clip(RoundedCornerShape(12.dp))
                .clickable(role = Role.Button, onClick = onTryOn)
                .semantics { contentDescription = "试穿 ${meta.shortName}" }
        ) {
            GarmentThumbnailWell(
                assetId = garment.assetId,
                meta = meta,
                customThumbPath = customThumbPath,
                catalogVersion = catalogVersion,
                garmentLabel = garment.label,
                wellColor = wellColor,
                imagePadding = 12.dp,
                modifier = Modifier.matchParentSize()
            )
        }

        Spacer(Modifier.height(8.dp))

        // 行 1：色点 + 单品短名（点击查看详情）
        Row(
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(6.dp))
                .clickable(onClick = onOpenDetail)
                .padding(vertical = 2.dp)
        ) {
            Box(
                modifier = Modifier
                    .size(8.dp)
                    .clip(CircleShape)
                    .background(Color(meta.primaryColorArgb))
                    .border(0.8.dp, OotdHairlineStrong, CircleShape)
            )
            Spacer(Modifier.width(6.dp))
            Text(
                text = meta.shortName,
                style = MaterialTheme.typography.titleSmall,
                color = OotdInk,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )
        }

        // 行 2：左侧详情入口 + 右侧轻量「试穿 ↗」（热区分离）
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = "${GarmentUiCatalog.slotSimpleTitle(garment.slot)} ›",
                style = MaterialTheme.typography.bodySmall,
                color = OotdInkMuted,
                maxLines = 1,
                modifier = Modifier
                    .clip(RoundedCornerShape(6.dp))
                    .clickable(onClick = onOpenDetail)
                    .padding(vertical = 6.dp, horizontal = 2.dp)
            )
            Text(
                text = "试穿 ↗",
                style = MaterialTheme.typography.labelMedium,
                color = OotdAccentIndigo,
                maxLines = 1,
                modifier = Modifier
                    .clip(RoundedCornerShape(6.dp))
                    .clickable(onClick = onTryOn)
                    .padding(vertical = 6.dp, horizontal = 4.dp)
            )
        }
    }
}

@Composable
private fun GarmentDetailDialog(
    garment: GarmentOption,
    meta: GarmentVisualMeta,
    catalogVersion: String,
    customThumbPath: String?,
    canDelete: Boolean,
    onDismiss: () -> Unit,
    onTryOn: () -> Unit,
    onDeleteConfirmed: () -> Unit
) {
    var confirmDelete by remember { mutableStateOf(false) }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = OotdPaper,
        title = { Text(garment.label.ifBlank { meta.shortName }, color = OotdInk) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                GarmentThumbnailWell(
                    assetId = garment.assetId,
                    meta = meta,
                    customThumbPath = customThumbPath,
                    catalogVersion = catalogVersion,
                    garmentLabel = garment.label,
                    wellColor = garmentWellColorFor(meta),
                    imagePadding = 12.dp,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(176.dp)
                        .clip(RoundedCornerShape(12.dp))
                )
                Row(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Surface(
                        color = OotdAccentIndigoSoft,
                        shape = RoundedCornerShape(6.dp)
                    ) {
                        Text(
                            text = GarmentUiCatalog.slotSimpleTitle(garment.slot),
                            style = MaterialTheme.typography.labelSmall,
                            color = OotdAccentIndigo,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
                        )
                    }
                    Surface(
                        color = OotdLinen,
                        shape = RoundedCornerShape(6.dp)
                    ) {
                        Text(
                            text = meta.styleTag,
                            style = MaterialTheme.typography.labelSmall,
                            color = OotdInkMuted,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
                        )
                    }
                }
                if (meta.fabricNote.isNotBlank()) {
                    Text(
                        text = meta.fabricNote,
                        style = MaterialTheme.typography.bodySmall,
                        color = OotdInkMuted
                    )
                }
                if (confirmDelete) {
                    Surface(
                        color = OotdLinen,
                        shape = RoundedCornerShape(8.dp),
                        border = BorderStroke(1.dp, OotdRose.copy(alpha = 0.4f))
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth().padding(horizontal = 10.dp, vertical = 8.dp),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text("确认删除该自定义单品？", style = MaterialTheme.typography.bodySmall, color = OotdRose)
                            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                TextButton(onClick = { confirmDelete = false }) { Text("取消") }
                                TextButton(onClick = onDeleteConfirmed) {
                                    Text("确认删除", color = OotdRose, fontWeight = FontWeight.SemiBold)
                                }
                            }
                        }
                    }
                }
            }
        },
        confirmButton = {
            Button(
                onClick = onTryOn,
                colors = ButtonDefaults.buttonColors(containerColor = OotdNavy, contentColor = OotdOnInk),
                shape = RoundedCornerShape(10.dp)
            ) {
                Text("3D 试穿")
            }
        },
        dismissButton = {
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                if (canDelete && !confirmDelete) {
                    TextButton(onClick = { confirmDelete = true }) {
                        Text("删除单品", color = OotdRose)
                    }
                }
                TextButton(onClick = onDismiss) { Text("关闭") }
            }
        }
    )
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun UploadCustomAssetDialog(
    hasRemoteServer: Boolean,
    templateChoices: List<TemplateChoice>,
    customPersons: List<CustomStoredItem>,
    availablePersons: List<RemotePerson>,
    selectedPersonId: String,
    onDismiss: () -> Unit,
    onCreateFromPhoto: suspend (
        templateId: String,
        slot: String,
        displayName: String,
        chestOnly: Boolean,
        photoUri: Uri,
        syncToServer: Boolean
    ) -> Result<Unit>,
    onImportCustomGlb: suspend (
        assetType: String,
        slot: String,
        displayName: String,
        glbUri: Uri,
        syncToServer: Boolean
    ) -> Result<Unit>,
    onReconstructSucceeded: (personId: String, publishedAssetId: String?) -> Unit,
    onActivateCustomPerson: (String?) -> Unit,
    onDeleteCustomAsset: (String) -> Unit
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var mode by remember { mutableStateOf(UploadModalMode.PHOTO) }
    var working by remember { mutableStateOf(false) }
    var errorMsg by remember { mutableStateOf<String?>(null) }

    // 照片定制状态：仅从当前目录确有且槽位匹配的模板中选取
    var photoUri by remember { mutableStateOf<Uri?>(null) }
    var photoName by remember { mutableStateOf("我的定制上衣") }
    var pickedTemplate by remember(templateChoices) { mutableStateOf(templateChoices.firstOrNull()) }
    var chestPrintOnly by remember { mutableStateOf(false) }
    var syncRemote by remember { mutableStateOf(hasRemoteServer) }

    // GLB 导入状态
    var glbUri by remember { mutableStateOf<Uri?>(null) }
    var glbRoleType by remember { mutableStateOf("person") }
    var glbSlot by remember { mutableStateOf(LayeredOutfitState.SLOT_INNER_TOP) }
    var glbName by remember { mutableStateOf("") }

    // 环拍视频 2DGS 云端重建状态
    var videoUri by remember { mutableStateOf<Uri?>(null) }

    val photoPicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) {
            photoUri = uri
            errorMsg = null
        }
    }

    val glbPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            glbUri = uri
            if (glbName.isBlank()) {
                glbName = if (glbRoleType == "person") "我的三维分身" else "自定义成衣"
            }
            errorMsg = null
        }
    }

    val videoPicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) {
            videoUri = uri
            errorMsg = null
        }
    }

    AlertDialog(
        onDismissRequest = { if (!working) onDismiss() },
        containerColor = OotdPaper,
        title = { Text("上传衣物与 3D 模型", color = OotdInk) },
        text = {
            Column(
                modifier = Modifier.verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(10.dp))
                        .background(OotdLinen)
                        .padding(3.dp),
                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    UploadModalMode.entries.forEach { m ->
                        val active = m == mode
                        Surface(
                            onClick = { if (!working) { mode = m; errorMsg = null } },
                            shape = RoundedCornerShape(7.dp),
                            color = if (active) OotdPaper else Color.Transparent,
                            modifier = Modifier.weight(1f)
                        ) {
                            Box(contentAlignment = Alignment.Center, modifier = Modifier.padding(vertical = 7.dp)) {
                                Text(
                                    text = m.title,
                                    style = MaterialTheme.typography.labelMedium,
                                    color = if (active) OotdAccentIndigo else OotdInkMuted,
                                    fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal
                                )
                            }
                        }
                    }
                }

                if (mode == UploadModalMode.PHOTO) {
                    Text(
                        text = "将衣物照片贴图到现有 3D 版型预览，不执行点云三维重建。",
                        style = MaterialTheme.typography.bodySmall,
                        color = OotdInkMuted
                    )
                    OutlinedButton(
                        onClick = { photoPicker.launch("image/*") },
                        shape = RoundedCornerShape(10.dp),
                        border = BorderStroke(1.dp, OotdHairlineStrong),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Text(if (photoUri == null) "从相册选择衣服照片" else "已选照片 · 点击更换")
                    }

                    OutlinedTextField(
                        value = photoName,
                        onValueChange = { photoName = it },
                        label = { Text("单品名称") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth()
                    )

                    Text("选择已有 3D 立体版型", style = MaterialTheme.typography.labelMedium, color = OotdInk)
                    if (templateChoices.isEmpty()) {
                        Text(
                            text = "当前衣橱目录暂无可用 3D 版型模板，请先同步目录后再使用照片贴图。",
                            style = MaterialTheme.typography.bodySmall,
                            color = OotdRose
                        )
                    } else {
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                            verticalArrangement = Arrangement.spacedBy(6.dp)
                        ) {
                            templateChoices.forEach { tpl ->
                                val active = tpl == pickedTemplate
                                Surface(
                                    onClick = { pickedTemplate = tpl },
                                    shape = RoundedCornerShape(8.dp),
                                    color = if (active) OotdAccentIndigoSoft else OotdLinen,
                                    border = BorderStroke(1.dp, if (active) OotdAccentIndigo else OotdHairline)
                                ) {
                                    Text(
                                        text = tpl.title,
                                        style = MaterialTheme.typography.labelSmall,
                                        color = if (active) OotdAccentIndigo else OotdInk,
                                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                                    )
                                }
                            }
                        }
                    }

                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf(false to "整衣铺满", true to "胸口印花").forEach { (chest, label) ->
                            val active = chestPrintOnly == chest
                            Surface(
                                onClick = { chestPrintOnly = chest },
                                shape = RoundedCornerShape(50),
                                color = if (active) OotdAccentIndigoSoft else OotdPaper,
                                border = BorderStroke(1.dp, if (active) OotdAccentIndigo else OotdHairlineStrong)
                            ) {
                                Text(
                                    text = label,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = if (active) OotdAccentIndigo else OotdInk,
                                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp)
                                )
                            }
                        }
                    }
                } else if (mode == UploadModalMode.RECONSTRUCT_VIDEO) {
                    OutlinedButton(
                        onClick = { videoPicker.launch("video/*") },
                        shape = RoundedCornerShape(10.dp),
                        border = BorderStroke(1.dp, OotdHairlineStrong),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Text(if (videoUri == null) "选择环拍视频云端 2DGS 重建" else "已选环拍视频 · 点击更换")
                    }

                    val pickedVideo = videoUri
                    if (pickedVideo != null) {
                        ReconstructUploadCard(
                            videoUri = pickedVideo,
                            initialMode = "garment",
                            availablePersons = availablePersons,
                            initialPersonId = selectedPersonId,
                            onJobSucceeded = { pid, aid, _ -> onReconstructSucceeded(pid, aid) }
                        )
                    } else {
                        Text(
                            text = "从相册选取 MP4 环拍视频，流式上传后在云端执行 2DGS 三维重建并自动同步至试衣间。",
                            style = MaterialTheme.typography.bodySmall,
                            color = OotdInkMuted
                        )
                    }
                } else {
                    Text("导入类型与槽位", style = MaterialTheme.typography.labelMedium, color = OotdInk)
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        listOf(
                            Triple("person", "body", "我的人台分身"),
                            Triple("garment", LayeredOutfitState.SLOT_INNER_TOP, "内搭"),
                            Triple("garment", LayeredOutfitState.SLOT_OUTERWEAR, "外套"),
                            Triple("garment", LayeredOutfitState.SLOT_BOTTOM, "下装")
                        ).forEach { (type, slot, title) ->
                            val active = glbRoleType == type && (type == "person" || glbSlot == slot)
                            Surface(
                                onClick = { glbRoleType = type; glbSlot = slot },
                                shape = RoundedCornerShape(8.dp),
                                color = if (active) OotdAccentIndigoSoft else OotdLinen,
                                border = BorderStroke(1.dp, if (active) OotdAccentIndigo else OotdHairline)
                            ) {
                                Text(
                                    text = title,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = if (active) OotdAccentIndigo else OotdInk,
                                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                                )
                            }
                        }
                    }

                    OutlinedButton(
                        onClick = { glbPicker.launch(arrayOf("*/*")) },
                        shape = RoundedCornerShape(10.dp),
                        border = BorderStroke(1.dp, OotdHairlineStrong),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Text(if (glbUri == null) "选择本地 .glb 三维文件" else "已选模型文件 · 点击重选")
                    }

                    OutlinedTextField(
                        value = glbName,
                        onValueChange = { glbName = it },
                        label = { Text("显示名称") },
                        placeholder = { Text("例如：我的三维分身 / 自制夹克") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth()
                    )

                    if (customPersons.isNotEmpty()) {
                        Text("已保存的人台", style = MaterialTheme.typography.labelMedium, color = OotdInk)
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(8.dp))
                                .background(OotdLinen)
                                .clickable { onActivateCustomPerson(null) }
                                .padding(horizontal = 10.dp, vertical = 7.dp),
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            Text("默认人台", style = MaterialTheme.typography.bodySmall, color = OotdInk)
                            if (customPersons.none { it.active }) {
                                Text("使用中", style = MaterialTheme.typography.labelSmall, color = OotdAccentIndigo)
                            } else {
                                Text("切换", style = MaterialTheme.typography.labelSmall, color = OotdInk)
                            }
                        }
                        customPersons.forEach { p ->
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clip(RoundedCornerShape(8.dp))
                                    .background(OotdLinen)
                                    .padding(horizontal = 10.dp, vertical = 7.dp),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Text(
                                    text = p.displayName,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = OotdInk,
                                    modifier = Modifier.weight(1f).clickable { onActivateCustomPerson(p.assetId) }
                                )
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Text(
                                        text = if (p.active) "使用中" else "启用",
                                        style = MaterialTheme.typography.labelSmall,
                                        color = if (p.active) OotdJade else OotdAccentIndigo,
                                        modifier = Modifier.clickable { onActivateCustomPerson(p.assetId) }
                                    )
                                    Text(
                                        text = "删除",
                                        style = MaterialTheme.typography.labelSmall,
                                        color = OotdRose,
                                        modifier = Modifier.clickable { onDeleteCustomAsset(p.assetId) }
                                    )
                                }
                            }
                        }
                    }
                }

                if (hasRemoteServer && mode != UploadModalMode.RECONSTRUCT_VIDEO) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier.clickable { syncRemote = !syncRemote }
                    ) {
                        Checkbox(
                            checked = syncRemote,
                            onCheckedChange = { syncRemote = it },
                            colors = CheckboxDefaults.colors(checkedColor = OotdAccentIndigo)
                        )
                        Text("同时发布到云端目录", style = MaterialTheme.typography.bodySmall, color = OotdInk)
                    }
                }

                errorMsg?.let { err ->
                    Text(err, style = MaterialTheme.typography.bodySmall, color = OotdRose)
                }
            }
        },
        confirmButton = {
            if (mode != UploadModalMode.RECONSTRUCT_VIDEO) {
                val canSubmitPhoto = mode != UploadModalMode.PHOTO || pickedTemplate != null
                Button(
                    enabled = !working && canSubmitPhoto,
                    colors = ButtonDefaults.buttonColors(containerColor = OotdNavy, contentColor = OotdOnInk),
                    onClick = {
                        errorMsg = null
                        if (mode == UploadModalMode.PHOTO) {
                            val tpl = pickedTemplate
                            if (tpl == null) {
                                errorMsg = "当前目录暂无可用 3D 版型模板"
                                return@Button
                            }
                            val u = photoUri
                            if (u == null) {
                                errorMsg = "请先从相册选择一张衣服照片"
                                return@Button
                            }
                            working = true
                            scope.launch {
                                val check = withContext(Dispatchers.IO) {
                                    runCatching {
                                        context.contentResolver.openInputStream(u)?.use { BitmapFactory.decodeStream(it) }
                                            ?: throw IllegalStateException("无法读取所选图片")
                                    }
                                }
                                val res = if (check.isSuccess) {
                                    onCreateFromPhoto(
                                        tpl.templateId,
                                        tpl.slot,
                                        photoName.ifBlank { "我的定制衣物" },
                                        chestPrintOnly,
                                        u,
                                        syncRemote
                                    )
                                } else {
                                    Result.failure(check.exceptionOrNull() ?: IllegalStateException("图片读取失败"))
                                }
                                working = false
                                res.onFailure { errorMsg = it.message ?: "生成失败" }
                            }
                        } else {
                            val u = glbUri
                            if (u == null) {
                                errorMsg = "请先选择 .glb 三维文件"
                                return@Button
                            }
                            working = true
                            scope.launch {
                                val res = onImportCustomGlb(
                                    glbRoleType,
                                    glbSlot,
                                    glbName.ifBlank { if (glbRoleType == "person") "我的三维分身" else "自定义成衣" },
                                    u,
                                    syncRemote
                                )
                                working = false
                                res.onFailure { errorMsg = it.message ?: "导入失败" }
                            }
                        }
                    }
                ) {
                    if (working) {
                        CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp, color = OotdOnInk)
                        Spacer(Modifier.width(6.dp))
                        Text("处理中…")
                    } else {
                        Text(if (mode == UploadModalMode.PHOTO) "生成并试穿" else "导入并生效")
                    }
                }
            }
        },
        dismissButton = {
            TextButton(enabled = !working, onClick = onDismiss) {
                Text(if (mode == UploadModalMode.RECONSTRUCT_VIDEO) "关闭" else "取消")
            }
        }
    )
}
