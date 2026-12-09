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
import androidx.compose.material3.CircularProgressIndicator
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.CustomStoredItem
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.data.RemotePerson
import com.ootd.ai.ui.components.GarmentThumbnailWell
import com.ootd.ai.ui.components.OotdHangerIcon
import com.ootd.ai.ui.components.ReconstructUploadCard
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdInkSubtle
import com.ootd.ai.ui.theme.OotdJade
import com.ootd.ai.ui.theme.OotdLinen
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRose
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
    PHOTO("照片变 3D"),
    GLB("导入模型"),
    RECONSTRUCT_VIDEO("视频 3D 重建")
}

private data class TemplateChoice(val templateId: String, val slot: String, val title: String)

private val TEMPLATE_CHOICES = listOf(
    TemplateChoice("top-001", LayeredOutfitState.SLOT_INNER_TOP, "合身短袖"),
    TemplateChoice("top-002", LayeredOutfitState.SLOT_INNER_TOP, "宽松印花 T"),
    TemplateChoice("outer-001", LayeredOutfitState.SLOT_OUTERWEAR, "开襟外套"),
    TemplateChoice("outer-002", LayeredOutfitState.SLOT_OUTERWEAR, "拉链夹克"),
    TemplateChoice("bottom-001", LayeredOutfitState.SLOT_BOTTOM, "宽松工装裤"),
    TemplateChoice("bottom-002", LayeredOutfitState.SLOT_BOTTOM, "直筒牛仔裤")
)

/**
 * 数字衣橱 Tab：画廊暖白 2 列单品网格 + 真实 3D 成衣抠图，
 * 支持用户从相册传衣服照片生成 3D 成衣、导入自定义 .glb 人物/成衣模型及一键试穿。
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
                    text = "数字衣橱",
                    style = MaterialTheme.typography.headlineMedium,
                    color = OotdInk,
                    modifier = Modifier.weight(1f)
                )
                Spacer(Modifier.width(8.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                    Button(
                        onClick = { showUploadDialog = true },
                        shape = RoundedCornerShape(50),
                        colors = ButtonDefaults.buttonColors(containerColor = OotdInk, contentColor = Color.White),
                        contentPadding = PaddingValues(horizontal = 13.dp, vertical = 8.dp)
                    ) {
                        Text("+ 上传", style = MaterialTheme.typography.labelLarge)
                    }
                    OutlinedButton(
                        onClick = onSyncRemote,
                        enabled = !syncing,
                        shape = RoundedCornerShape(50),
                        border = BorderStroke(1.dp, OotdHairlineStrong),
                        colors = ButtonDefaults.outlinedButtonColors(containerColor = OotdPaper, contentColor = OotdInk),
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp)
                    ) {
                        if (syncing) {
                            CircularProgressIndicator(modifier = Modifier.size(14.dp), strokeWidth = 2.dp, color = OotdInk)
                            Spacer(Modifier.width(5.dp))
                            Text("同步中")
                        } else {
                            Text("同步", style = MaterialTheme.typography.labelLarge)
                        }
                    }
                }
            }
            Text(
                text = if (allGarments.isNotEmpty()) "共 ${allGarments.size} 件成衣 · 支持上传个人衣物与模型" else "正在整理衣橱…",
                style = MaterialTheme.typography.bodySmall,
                color = OotdInkMuted,
                maxLines = 2
            )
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

        if (availablePersons.size > 1) {
            LazyRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier.fillMaxWidth()
            ) {
                items(availablePersons) { person ->
                    val active = person.personId == selectedPersonId
                    val label = buildString {
                        val shown = person.displayName.takeIf { it.isNotBlank() && it != person.personId }
                            ?: GarmentUiCatalog.personDisplayName(person.personId)
                        append(shown)
                        if (person.garmentCount > 0) append(" (${person.garmentCount})")
                    }
                    Surface(
                        onClick = { onSelectPerson(person.personId) },
                        shape = RoundedCornerShape(50),
                        color = if (active) OotdLinen else OotdPaper,
                        border = BorderStroke(1.dp, if (active) OotdInk else OotdHairline)
                    ) {
                        Text(
                            text = label,
                            style = MaterialTheme.typography.labelMedium,
                            fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
                            color = if (active) OotdInk else OotdInkMuted,
                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp)
                        )
                    }
                }
            }
        }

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
                        val isCustom = customMetaMap.containsKey(garment.assetId)
                        GarmentWardrobeCard(
                            garment = garment,
                            customThumbPath = customThumbMap[garment.assetId],
                            customMetaMap = customMetaMap,
                            canDelete = isCustom,
                            onTryOn = { onTryGarment(garment) },
                            onDelete = { onDeleteCustomAsset(garment.assetId) },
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

    if (showUploadDialog) {
        UploadCustomAssetDialog(
            hasRemoteServer = assets?.sourceLabel == "服务端",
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
private fun GarmentWardrobeCard(
    garment: GarmentOption,
    customThumbPath: String?,
    customMetaMap: Map<String, GarmentVisualMeta>,
    canDelete: Boolean,
    onTryOn: () -> Unit,
    onDelete: () -> Unit,
    modifier: Modifier = Modifier
) {
    val meta = remember(garment.assetId, garment.label, garment.slot, customMetaMap) {
        GarmentUiCatalog.resolveVisualMeta(garment, customMetaMap)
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
                    customThumbPath = customThumbPath,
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
                if (canDelete) {
                    Surface(
                        onClick = onDelete,
                        color = OotdPaper.copy(alpha = 0.92f),
                        shape = CircleShape,
                        border = BorderStroke(0.5.dp, OotdHairlineStrong),
                        modifier = Modifier.align(Alignment.TopEnd).padding(8.dp).size(24.dp)
                    ) {
                        Box(contentAlignment = Alignment.Center) {
                            Text("✕", color = OotdRose, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                        }
                    }
                }
            }

            Column(
                modifier = Modifier.padding(11.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp)
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier.fillMaxWidth()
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

                Text(
                    text = meta.styleTag,
                    style = MaterialTheme.typography.labelSmall,
                    color = OotdInkSubtle,
                    maxLines = 1
                )

                Text(
                    text = meta.fabricNote,
                    style = MaterialTheme.typography.bodySmall,
                    color = OotdInkMuted,
                    minLines = 2,
                    maxLines = 2,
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

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun UploadCustomAssetDialog(
    hasRemoteServer: Boolean,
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

    // 照片定制状态
    var photoUri by remember { mutableStateOf<Uri?>(null) }
    var photoName by remember { mutableStateOf("我的定制上衣") }
    var pickedTemplate by remember { mutableStateOf(TEMPLATE_CHOICES.first()) }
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
        title = { Text("上传衣物与 3D 模型") },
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
                                    color = if (active) OotdInk else OotdInkMuted,
                                    fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal
                                )
                            }
                        }
                    }
                }

                if (mode == UploadModalMode.PHOTO) {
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

                    Text("选择 3D 立体版型", style = MaterialTheme.typography.labelMedium, color = OotdInk)
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        TEMPLATE_CHOICES.forEach { tpl ->
                            val active = tpl == pickedTemplate
                            Surface(
                                onClick = { pickedTemplate = tpl },
                                shape = RoundedCornerShape(8.dp),
                                color = if (active) OotdInk else OotdLinen,
                                border = BorderStroke(1.dp, if (active) OotdInk else OotdHairline)
                            ) {
                                Text(
                                    text = tpl.title,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = if (active) Color.White else OotdInk,
                                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                                )
                            }
                        }
                    }

                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf(false to "整衣铺满", true to "胸口印花").forEach { (chest, label) ->
                            val active = chestPrintOnly == chest
                            Surface(
                                onClick = { chestPrintOnly = chest },
                                shape = RoundedCornerShape(50),
                                color = if (active) OotdInk else OotdPaper,
                                border = BorderStroke(1.dp, if (active) OotdInk else OotdHairlineStrong)
                            ) {
                                Text(
                                    text = label,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = if (active) Color.White else OotdInk,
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
                            text = "支持从相册选取 MP4 环拍视频，流式上传后在云端执行 2DGS 重建并自动同步至试衣间。",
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
                                color = if (active) OotdInk else OotdLinen,
                                border = BorderStroke(1.dp, if (active) OotdInk else OotdHairline)
                            ) {
                                Text(
                                    text = title,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = if (active) Color.White else OotdInk,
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
                            Text("默认人台（168cm 标准）", style = MaterialTheme.typography.bodySmall, color = OotdInk)
                            if (customPersons.none { it.active }) {
                                Text("使用中", style = MaterialTheme.typography.labelSmall, color = OotdInkMuted)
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
                                        color = if (p.active) OotdJade else OotdInk,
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
                        Checkbox(checked = syncRemote, onCheckedChange = { syncRemote = it })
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
                Button(
                    enabled = !working,
                    colors = ButtonDefaults.buttonColors(containerColor = OotdInk, contentColor = Color.White),
                    onClick = {
                    errorMsg = null
                    if (mode == UploadModalMode.PHOTO) {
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
                                    pickedTemplate.templateId,
                                    pickedTemplate.slot,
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
                        CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp, color = Color.White)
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
