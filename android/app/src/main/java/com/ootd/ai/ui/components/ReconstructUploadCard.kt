package com.ootd.ai.ui.components

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.ootd.ai.BuildConfig
import com.ootd.ai.data.CatalogApi
import com.ootd.ai.data.ReconstructJobStatus
import com.ootd.ai.data.RemotePerson
import com.ootd.ai.data.ServerEndpointPrefs
import com.ootd.ai.ui.GarmentUiCatalog
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdJade
import com.ootd.ai.ui.theme.OotdJadeSoft
import com.ootd.ai.ui.theme.OotdLinen
import com.ootd.ai.ui.theme.OotdNavy
import com.ootd.ai.ui.theme.OotdOnInk
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRose
import com.ootd.ai.ui.theme.OotdRoseSoft
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.IOException

private data class VideoMetaSnapshot(
    val sizeBytes: Long?,
    val mimeType: String
)

private fun queryVideoMeta(context: Context, uri: Uri): VideoMetaSnapshot {
    val resolver = context.contentResolver
    val sizeFromCursor = runCatching {
        resolver.query(uri, arrayOf(OpenableColumns.SIZE), null, null, null)?.use { cursor ->
            if (cursor.moveToFirst()) {
                val idx = cursor.getColumnIndex(OpenableColumns.SIZE)
                if (idx >= 0 && !cursor.isNull(idx)) cursor.getLong(idx).takeIf { it > 0L } else null
            } else null
        }
    }.getOrNull()

    val sizeBytes = sizeFromCursor ?: runCatching {
        resolver.openAssetFileDescriptor(uri, "r")?.use { afd ->
            afd.length.takeIf { it > 0L }
        }
    }.getOrNull()

    val mime = resolver.getType(uri)?.takeIf { it.isNotBlank() } ?: "video/mp4"
    return VideoMetaSnapshot(sizeBytes = sizeBytes, mimeType = mime)
}

private fun formatStageLabel(stage: String, status: String): String = when (status) {
    "queued" -> "排队等待 GPU 资源"
    "succeeded" -> "重建完成并已发布"
    "failed" -> "重建失败"
    "cancelled" -> "已取消"
    else -> when (stage) {
        "extracting", "frames" -> "抽取关键帧"
        "sfm", "colmap" -> "位姿解算"
        "training", "reconstructing" -> "2DGS 点云重建中"
        "baking", "mesh" -> "烘焙纹理与网格"
        "publishing", "validating" -> "校验并发布至云端目录"
        else -> stage.ifBlank { "云端处理中" }
    }
}

/**
 * 复用组件：将环拍视频（录制结果或相册挑选）流式上传至 `/v1/reconstruct/jobs`，
 * 轮询 2DGS 重建进度，支持取消并在 `succeeded` 后自动触发端上同步与试穿跳转。
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ReconstructUploadCard(
    videoUri: Uri,
    initialMode: String,
    availablePersons: List<RemotePerson>,
    initialPersonId: String,
    onJobSucceeded: (personId: String, publishedAssetId: String?, catalogVersion: String?) -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val latestOnSucceeded by rememberUpdatedState(onJobSucceeded)

    var mode by remember(videoUri) { mutableStateOf(if (initialMode == "head") "head" else "garment") }
    var slot by remember(videoUri) { mutableStateOf("outerwear") }
    var personId by remember(videoUri, initialPersonId) {
        mutableStateOf(initialPersonId.ifBlank { "person-001" })
    }
    var displayName by remember(videoUri) {
        mutableStateOf(if (initialMode == "head") "4K 头部重建" else "实拍外套")
    }
    var fastMode by remember(videoUri) { mutableStateOf(true) }

    var videoMeta by remember(videoUri) { mutableStateOf<VideoMetaSnapshot?>(null) }
    var submitting by remember(videoUri) { mutableStateOf(false) }
    var cancelling by remember(videoUri) { mutableStateOf(false) }
    var activeJob by remember(videoUri) { mutableStateOf<ReconstructJobStatus?>(null) }
    var errorMsg by remember(videoUri) { mutableStateOf<String?>(null) }
    var statusNotice by remember(videoUri) { mutableStateOf<String?>(null) }
    var triggeredJobId by remember(videoUri) { mutableStateOf<String?>(null) }

    val personOptions = remember(availablePersons, personId) {
        if (availablePersons.isNotEmpty()) {
            availablePersons
        } else {
            val pid = personId.ifBlank { "person-001" }
            listOf(
                RemotePerson(
                    personId = pid,
                    displayName = GarmentUiCatalog.personDisplayName(pid),
                    catalogVersion = "",
                    poseId = "",
                    garmentCount = 0
                )
            )
        }
    }

    LaunchedEffect(videoUri) {
        videoMeta = withContext(Dispatchers.IO) { queryVideoMeta(context, videoUri) }
    }

    LaunchedEffect(activeJob?.jobId) {
        val jobId = activeJob?.jobId ?: return@LaunchedEffect
        while (true) {
            val curStatus = activeJob?.status
            if (curStatus != "queued" && curStatus != "running") {
                if (curStatus == "succeeded" && triggeredJobId != jobId) {
                    triggeredJobId = jobId
                    val doneJob = activeJob
                    if (doneJob != null) {
                        latestOnSucceeded(doneJob.personId, doneJob.publishedAssetId, doneJob.catalogVersion)
                    }
                }
                break
            }

            delay(2500L)
            try {
                val endpoint = ServerEndpointPrefs.load(
                    context,
                    BuildConfig.OOTD_API_BASE_URL,
                    BuildConfig.OOTD_API_TOKEN
                )
                val updated = withContext(Dispatchers.IO) {
                    CatalogApi(endpoint.baseUrl, endpoint.token).reconstructJob(jobId)
                }
                activeJob = updated
                when (updated.status) {
                    "succeeded" -> {
                        statusNotice = "云端重建已完成，正在自动同步最新 3D 目录…"
                        if (triggeredJobId != jobId) {
                            triggeredJobId = jobId
                            latestOnSucceeded(updated.personId, updated.publishedAssetId, updated.catalogVersion)
                        }
                        break
                    }
                    "cancelled" -> {
                        activeJob = null
                        statusNotice = "已取消重建任务，可修改参数后重新上传"
                        break
                    }
                    "failed" -> {
                        errorMsg = updated.error?.takeIf { it.isNotBlank() }
                            ?: updated.message.takeIf { it.isNotBlank() }
                            ?: "云端重建失败，请重拍或调整光线后重试"
                        break
                    }
                }
            } catch (ce: CancellationException) {
                throw ce
            } catch (t: Throwable) {
                errorMsg = "查询重建进度失败：${CatalogApi.readableReconstructError(t)}"
                break
            }
        }
    }

    Surface(
        color = OotdPaper,
        shape = RoundedCornerShape(14.dp),
        border = BorderStroke(1.dp, OotdHairlineStrong),
        modifier = modifier.fillMaxWidth()
    ) {
        Column(
            modifier = Modifier.padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = "云端 2DGS 三维重建",
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.Bold,
                        color = OotdInk
                    )
                    val sizeText = videoMeta?.sizeBytes?.let { bytes ->
                        val mb = bytes.toDouble() / (1024.0 * 1024.0)
                        String.format("%.1f MiB · 流式分块直传", mb)
                    } ?: "流式分块直传（上限 512 MiB）"
                    Text(
                        text = sizeText,
                        style = MaterialTheme.typography.labelSmall,
                        color = OotdInkMuted
                    )
                }
            }

            val runningJob = activeJob?.takeIf { it.status == "queued" || it.status == "running" }
            if (runningJob != null) {
                Surface(
                    color = OotdLinen,
                    shape = RoundedCornerShape(10.dp),
                    border = BorderStroke(1.dp, OotdHairline),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Column(
                        modifier = Modifier.padding(12.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(
                                text = formatStageLabel(runningJob.stage, runningJob.status),
                                style = MaterialTheme.typography.labelLarge,
                                fontWeight = FontWeight.SemiBold,
                                color = OotdInk
                            )
                            Text(
                                text = "${runningJob.progress}%",
                                style = MaterialTheme.typography.labelMedium,
                                fontWeight = FontWeight.Bold,
                                color = OotdInk
                            )
                        }
                        LinearProgressIndicator(
                            progress = { (runningJob.progress / 100f).coerceIn(0f, 1f) },
                            modifier = Modifier
                                .fillMaxWidth()
                                .height(6.dp),
                            color = OotdInk,
                            trackColor = OotdHairline
                        )
                        if (runningJob.message.isNotBlank()) {
                            Text(
                                text = runningJob.message,
                                style = MaterialTheme.typography.bodySmall,
                                color = OotdInkMuted
                            )
                        }
                        OutlinedButton(
                            enabled = !cancelling,
                            onClick = {
                                cancelling = true
                                errorMsg = null
                                scope.launch {
                                    try {
                                        val endpoint = ServerEndpointPrefs.load(
                                            context,
                                            BuildConfig.OOTD_API_BASE_URL,
                                            BuildConfig.OOTD_API_TOKEN
                                        )
                                        val res = withContext(Dispatchers.IO) {
                                            CatalogApi(endpoint.baseUrl, endpoint.token)
                                                .cancelReconstructJob(runningJob.jobId)
                                        }
                                        activeJob = res
                                        if (res.status == "cancelled") {
                                            activeJob = null
                                            statusNotice = "已取消重建任务"
                                        }
                                    } catch (ce: CancellationException) {
                                        throw ce
                                    } catch (t: Throwable) {
                                        errorMsg = CatalogApi.readableReconstructError(t, isCancel = true)
                                    } finally {
                                        cancelling = false
                                    }
                                }
                            },
                            shape = RoundedCornerShape(10.dp),
                            border = BorderStroke(1.dp, OotdHairlineStrong),
                            modifier = Modifier
                                .fillMaxWidth()
                                .heightIn(min = 42.dp)
                        ) {
                            Text(if (cancelling) "正在取消…" else "取消重建", color = OotdRose)
                        }
                    }
                }
            } else {
                Text("重建类型", style = MaterialTheme.typography.labelMedium, color = OotdInk)
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    listOf("garment" to "成衣重建", "head" to "头部重建 (4K)").forEach { (key, label) ->
                        val active = mode == key
                        Surface(
                            onClick = {
                                if (!submitting) {
                                    mode = key
                                    if (key == "head" && displayName == "实拍外套") displayName = "4K 头部重建"
                                    if (key == "garment" && displayName == "4K 头部重建") displayName = "实拍外套"
                                    errorMsg = null
                                }
                            },
                            shape = RoundedCornerShape(8.dp),
                            color = if (active) OotdNavy else OotdLinen,
                            border = BorderStroke(1.dp, if (active) OotdNavy else OotdHairline)
                        ) {
                            Text(
                                text = label,
                                style = MaterialTheme.typography.labelSmall,
                                color = if (active) OotdOnInk else OotdInk,
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                            )
                        }
                    }
                }

                if (mode == "garment") {
                    Text("衣物槽位（仅支持内搭/外套）", style = MaterialTheme.typography.labelMedium, color = OotdInk)
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        listOf("inner_top" to "内搭 (L1)", "outerwear" to "外套 (L2)").forEach { (key, label) ->
                            val active = slot == key
                            Surface(
                                onClick = { if (!submitting) slot = key },
                                shape = RoundedCornerShape(8.dp),
                                color = if (active) OotdNavy else OotdLinen,
                                border = BorderStroke(1.dp, if (active) OotdNavy else OotdHairline)
                            ) {
                                Text(
                                    text = label,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = if (active) OotdOnInk else OotdInk,
                                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                                )
                            }
                        }
                    }
                    Text(
                        text = "提示：下装（bottom）暂不支持云端 2DGS 重建。",
                        style = MaterialTheme.typography.labelSmall,
                        color = OotdInkMuted
                    )
                }

                Text("目标模特", style = MaterialTheme.typography.labelMedium, color = OotdInk)
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    personOptions.forEach { p ->
                        val active = personId == p.personId
                        val label = p.displayName.takeIf { it.isNotBlank() }
                            ?: GarmentUiCatalog.personDisplayName(p.personId)
                        Surface(
                            onClick = { if (!submitting) personId = p.personId },
                            shape = RoundedCornerShape(50),
                            color = if (active) OotdNavy else OotdLinen,
                            border = BorderStroke(1.dp, if (active) OotdNavy else OotdHairline)
                        ) {
                            Text(
                                text = label,
                                style = MaterialTheme.typography.labelSmall,
                                color = if (active) OotdOnInk else OotdInk,
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                            )
                        }
                    }
                }

                OutlinedTextField(
                    value = displayName,
                    onValueChange = { displayName = it },
                    label = { Text("展示名称") },
                    placeholder = { Text("例如：实拍机能外套") },
                    singleLine = true,
                    enabled = !submitting,
                    modifier = Modifier.fillMaxWidth()
                )

                Row(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Surface(
                        onClick = { if (!submitting) fastMode = !fastMode },
                        shape = RoundedCornerShape(50),
                        color = if (fastMode) OotdNavy else OotdLinen,
                        border = BorderStroke(1.dp, if (fastMode) OotdNavy else OotdHairline)
                    ) {
                        Text(
                            text = if (fastMode) "快速重建 ✓" else "标准精细重建",
                            style = MaterialTheme.typography.labelSmall,
                            color = if (fastMode) OotdOnInk else OotdInk,
                            modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                        )
                    }
                    Text(
                        text = if (fastMode) "耗时更短，适合现场联调" else "高步数精细烘焙",
                        style = MaterialTheme.typography.labelSmall,
                        color = OotdInkMuted
                    )
                }

                Button(
                    enabled = !submitting,
                    colors = ButtonDefaults.buttonColors(
                        containerColor = OotdNavy,
                        contentColor = OotdOnInk
                    ),
                    shape = RoundedCornerShape(10.dp),
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = 48.dp),
                    onClick = {
                        errorMsg = null
                        statusNotice = null
                        val meta = videoMeta ?: VideoMetaSnapshot(sizeBytes = null, mimeType = "video/mp4")
                        val localErr = CatalogApi.validateReconstructParams(
                            mode = mode,
                            displayName = displayName,
                            slot = slot,
                            sizeBytes = meta.sizeBytes
                        )
                        if (localErr != null) {
                            errorMsg = localErr
                            return@Button
                        }

                        submitting = true
                        scope.launch {
                            try {
                                val endpoint = ServerEndpointPrefs.load(
                                    context,
                                    BuildConfig.OOTD_API_BASE_URL,
                                    BuildConfig.OOTD_API_TOKEN
                                )
                                val job = withContext(Dispatchers.IO) {
                                    val freshMeta = queryVideoMeta(context, videoUri)
                                    CatalogApi(endpoint.baseUrl, endpoint.token).submitReconstructJob(
                                        mode = mode,
                                        personId = personId,
                                        displayName = displayName,
                                        slot = slot,
                                        tags = listOf("2dgs", "mobile-capture"),
                                        fast = fastMode,
                                        contentType = freshMeta.mimeType,
                                        contentLengthBytes = freshMeta.sizeBytes,
                                        openStream = {
                                            context.contentResolver.openInputStream(videoUri)
                                                ?: throw IOException("无法打开选中的录像文件，请确认权限或重新选取")
                                        }
                                    )
                                }
                                activeJob = job
                                statusNotice = "已提交云端队列（${job.jobId}），正在实时刷新进度…"
                                if (job.status == "succeeded" && triggeredJobId != job.jobId) {
                                    triggeredJobId = job.jobId
                                    latestOnSucceeded(job.personId, job.publishedAssetId, job.catalogVersion)
                                }
                            } catch (ce: CancellationException) {
                                throw ce
                            } catch (t: Throwable) {
                                errorMsg = CatalogApi.readableReconstructError(t)
                            } finally {
                                submitting = false
                            }
                        }
                    }
                ) {
                    if (submitting) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(16.dp),
                            strokeWidth = 2.dp,
                            color = OotdOnInk
                        )
                        Spacer(Modifier.width(8.dp))
                        Text("正在上传环拍视频…")
                    } else {
                        Text("上传至云端 3D 重建", fontWeight = FontWeight.SemiBold)
                    }
                }
            }

            statusNotice?.let { notice ->
                Surface(
                    color = OotdJadeSoft,
                    shape = RoundedCornerShape(8.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text(
                        text = notice,
                        style = MaterialTheme.typography.bodySmall,
                        color = OotdJade,
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 7.dp)
                    )
                }
            }

            errorMsg?.let { err ->
                Surface(
                    color = OotdRoseSoft,
                    shape = RoundedCornerShape(8.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text(
                        text = err,
                        style = MaterialTheme.typography.bodySmall,
                        color = OotdRose,
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 7.dp)
                    )
                }
            }
        }
    }
}
