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
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.MutableIntState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.BuildConfig
import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.ApiException
import com.ootd.ai.data.CatalogApi
import com.ootd.ai.data.CustomAssetStore
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.data.LocalAssetRepository
import com.ootd.ai.data.OutfitLookbookStore
import com.ootd.ai.data.RecommendationRequest
import com.ootd.ai.data.RecommendationResult
import com.ootd.ai.data.RemotePackage
import com.ootd.ai.data.RemotePackageRepository
import com.ootd.ai.data.RemotePerson
import com.ootd.ai.data.SavedOutfit
import com.ootd.ai.data.ServerEndpoint
import com.ootd.ai.data.ServerEndpointConfig
import com.ootd.ai.data.ServerEndpointPrefs
import com.ootd.ai.data.runCatchingNotCancelling
import com.ootd.ai.data.toActiveAssets
import com.ootd.ai.ui.components.GarmentThumbnailWell
import com.ootd.ai.ui.components.OotdBookmarkIcon
import com.ootd.ai.ui.components.OotdChevronIcon
import com.ootd.ai.ui.components.OotdSparkleIcon
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdInkSubtle
import com.ootd.ai.ui.theme.OotdLinen
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRose
import com.ootd.ai.ui.theme.OotdStudioColors
import dev.romainguy.kotlin.math.Float3
import io.github.sceneview.ModelLoadState
import io.github.sceneview.SceneView
import io.github.sceneview.loaders.ModelLoader
import io.github.sceneview.node.ModelNode
import io.github.sceneview.rememberEngine
import io.github.sceneview.rememberFillLightNode
import io.github.sceneview.rememberMainLightNode
import io.github.sceneview.rememberModelLoadState
import io.github.sceneview.rememberModelLoader
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private enum class StudioPanelMode(val title: String) {
    LAYERS("试衣间"),
    AI_STYLIST("AI 搭配师")
}

private enum class StudioLightPreset(val label: String, val isDark: Boolean) {
    GALLERY("柔光暖白", false),
    MIST("雾面冷灰", false),
    OBSIDIAN("暗调画廊", true)
}

/**
 * 加载模型：APK 内的资产（相对路径）走 SceneView 的资产加载；
 * 服务端下载到磁盘的包是绝对路径，必须用 File 直接读，
 * 否则 Filament 会把它当成 asset 名去查，必然失败。
 */
@Composable
private fun rememberModelState(modelLoader: ModelLoader, path: String?): ModelLoadState? {
    if (path.isNullOrEmpty()) return null
    if (!path.startsWith("/")) return rememberModelLoadState(modelLoader, path)

    var state by remember(path) { mutableStateOf<ModelLoadState?>(null) }
    LaunchedEffect(path) {
        state = null
        // Filament 引擎只能在它创建的那个线程（主线程）上用，放后台线程会直接 native 崩溃。
        state = runCatching { modelLoader.createModelInstance(java.io.File(path)) }
            .fold(
                onSuccess = { ModelLoadState.Ready(it) },
                onFailure = { ModelLoadState.Failed(it) }
            )
    }
    return state
}

private fun readableSyncError(t: Throwable): String = when (t) {
    is ApiException -> t.message?.takeIf { it.isNotBlank() } ?: "服务端返回 HTTP ${t.code}"
    is java.net.UnknownHostException -> "找不到服务端地址，请检查网络"
    is java.net.ConnectException -> "连不上服务端"
    is java.net.SocketTimeoutException -> "连接服务端超时"
    is javax.net.ssl.SSLException -> "和服务端的安全连接建立失败"
    is java.io.IOException -> "网络连接中断"
    is IllegalStateException -> t.message?.takeIf { it.isNotBlank() } ?: "资产校验没通过"
    else -> t.message?.trim()?.takeIf { it.isNotBlank() }
        ?.let { if (it.length > 60) it.take(60) + "…" else it }
        ?: "未知错误"
}

/**
 * 沉浸式 3D 试衣工作室页面（画廊暖白 / 雾面冷灰 / 暗调画廊三档影棚）。
 * 完整保留 E04 / R01 / R02 / R04 稳定性机制与 Filament 工作室双灯布光，
 * 同步 Web v2.5 真实 3D 成衣缩略图瓷砖、点击切换外套穿脱、随机灵感与前后台词隔离。
 */
@Composable
fun TryOnScreen(
    onBack: () -> Unit,
    launchConfig: TryOnLaunchConfig = TryOnLaunchConfig(),
    selectedPersonId: String = "person-001",
    availablePersons: List<RemotePerson> = emptyList(),
    onSelectPerson: (String) -> Unit = {}
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var activePersonOverride by remember(launchConfig) { mutableStateOf<String?>(null) }
    val effectivePersonId = activePersonOverride
        ?: launchConfig.initialPersonId?.takeIf { it.isNotBlank() }
        ?: selectedPersonId

    val localRepository = remember { LocalAssetRepository(context) }
    val lookbookStore = remember { OutfitLookbookStore(context) }
    val customStore = remember { CustomAssetStore(context) }
    val customThumbMap = remember { customStore.thumbnailFileMap() }
    val customMetaMap = remember { customStore.visualMetaMap() }

    var serverEndpoint by remember {
        mutableStateOf(
            ServerEndpointPrefs.load(
                context,
                BuildConfig.OOTD_API_BASE_URL,
                BuildConfig.OOTD_API_TOKEN
            )
        )
    }
    val api = remember(serverEndpoint) { CatalogApi(serverEndpoint.baseUrl, serverEndpoint.token) }
    val remoteRepository = remember(api) { RemotePackageRepository(context, api) }
    var showServerDialog by remember { mutableStateOf(false) }

    var localAssets by remember { mutableStateOf<ActiveAssets?>(null) }
    var localError by remember { mutableStateOf<String?>(null) }

    var remoteAssets by remember { mutableStateOf<ActiveAssets?>(null) }
    var remotePersons by remember { mutableStateOf<List<RemotePerson>>(emptyList()) }
    var showPersonDialog by remember { mutableStateOf(false) }
    var loadingPersons by remember { mutableStateOf(false) }
    var personDialogError by remember { mutableStateOf<String?>(null) }
    var syncing by remember { mutableStateOf(false) }
    var syncStatus by remember { mutableStateOf<String?>(null) }
    var syncError by remember { mutableStateOf<String?>(null) }

    var active by remember { mutableStateOf<ActiveAssets?>(null) }
    var offlineNotice by remember { mutableStateOf<String?>(null) }

    var publishPending by remember { mutableStateOf<RemotePackage?>(null) }
    var usingRestored by remember { mutableStateOf(false) }
    var previousActive by remember { mutableStateOf<ActiveAssets?>(null) }

    // R01：操作序号，手动换衣或切目录立即递增，作废在途推荐结果
    val operationSeq = remember { mutableIntStateOf(0) }
    var lightPreset by remember { mutableStateOf(StudioLightPreset.GALLERY) }

    fun syncRemote(
        overrideRepo: RemotePackageRepository = remoteRepository,
        overrideApi: CatalogApi = api,
        targetPersonId: String? = null
    ) {
        if (syncing) return
        syncing = true
        syncError = null
        syncStatus = "正在连接云端试衣库…"
        scope.launch {
            runCatchingNotCancelling {
                val persons = runCatchingNotCancelling {
                    withContext(Dispatchers.IO) { overrideApi.persons() }
                }.getOrElse { emptyList() }
                if (persons.isNotEmpty()) {
                    remotePersons = persons
                }
                val resolvedPerson = targetPersonId
                    ?: effectivePersonId.takeIf { pid -> persons.isEmpty() || persons.any { it.personId == pid } }
                    ?: persons.firstOrNull()?.personId
                    ?: active?.personId
                    ?: "person-001"
                activePersonOverride = resolvedPerson
                overrideRepo.sync(personId = resolvedPerson) { syncStatus = it }
            }.onSuccess { pkg ->
                val assets = pkg.toActiveAssets()
                if (publishPending == null) previousActive = active
                remoteAssets = assets
                active = assets
                activePersonOverride = assets.personId
                onSelectPerson(assets.personId)
                usingRestored = false
                offlineNotice = null
                publishPending = pkg
                operationSeq.intValue++
                syncStatus = null
            }.onFailure { t ->
                syncError = readableSyncError(t)
                syncStatus = null
            }
            syncing = false
        }
    }

    fun openPersonPicker() {
        showPersonDialog = true
        loadingPersons = true
        personDialogError = null
        scope.launch {
            val res = runCatchingNotCancelling {
                withContext(Dispatchers.IO) { api.persons() }
            }
            loadingPersons = false
            res.onSuccess { list ->
                remotePersons = list
                if (list.isEmpty()) {
                    personDialogError = "云端暂无已发布的模特资产"
                }
            }.onFailure { t ->
                personDialogError = readableSyncError(t)
            }
        }
    }

    LaunchedEffect(effectivePersonId) {
        syncError = null
        val restored = runCatchingNotCancelling {
            remoteRepository.restoreForPerson(effectivePersonId)
        }.getOrNull()
        if (restored != null) {
            val assets = restored.toActiveAssets()
            remoteAssets = assets
            active = assets
            usingRestored = true
            offlineNotice = null
            operationSeq.intValue++
            return@LaunchedEffect
        }

        if (effectivePersonId == "person-001") {
            runCatching { localRepository.loadActiveAssets() }
                .onSuccess {
                    localAssets = it
                    active = it
                    offlineNotice = null
                    operationSeq.intValue++
                }
                .onFailure { localError = it.message ?: "本地试衣资产读取失败" }
        } else {
            syncRemote(targetPersonId = effectivePersonId)
        }
    }

    fun confirmVisible() {
        val pkg = publishPending ?: return
        publishPending = null
        previousActive = null
        scope.launch {
            runCatchingNotCancelling { remoteRepository.publishActive(pkg) }
                .onFailure { t ->
                    offlineNotice = "已切换穿搭，但保存本地版本记录失败（${t.message ?: "未知原因"}）"
                }
        }
    }

    fun rollbackToSafe(reason: String) {
        if (publishPending == null && !usingRestored) return
        val previous = previousActive
        publishPending = null
        usingRestored = false
        previousActive = null
        scope.launch {
            val fallback = previous ?: runCatching { localRepository.loadActiveAssets() }.getOrNull()
            if (fallback == null) {
                localError = "$reason，且没有可用的备用资产"
                return@launch
            }
            if (previous != null) {
                remoteAssets = previous
            } else {
                remoteAssets = null
                localAssets = fallback
            }
            active = fallback
            offlineNotice = "部分造型资源加载异常（$reason），已自动回退"
        }
    }

    val current = remember(active, customStore) {
        active?.let { customStore.mergeInto(it) }
    }
    val bgTop = when (lightPreset) {
        StudioLightPreset.GALLERY -> OotdStudioColors.GalleryTop
        StudioLightPreset.MIST -> OotdStudioColors.MistTop
        StudioLightPreset.OBSIDIAN -> OotdStudioColors.ObsidianTop
    }
    val bgBottom = when (lightPreset) {
        StudioLightPreset.GALLERY -> OotdStudioColors.GalleryBottom
        StudioLightPreset.MIST -> OotdStudioColors.MistBottom
        StudioLightPreset.OBSIDIAN -> OotdStudioColors.ObsidianBottom
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(Brush.verticalGradient(colors = listOf(bgTop, bgBottom)))
    ) {
        when {
            current == null && localError != null && !syncing ->
                ManifestError(
                    message = localError ?: "",
                    isDarkStage = lightPreset.isDark,
                    onRetry = { syncRemote() },
                    onBack = onBack
                )

            current == null ->
                CenteredStatus(
                    text = syncStatus ?: "正在准备试衣造型…",
                    isDarkStage = lightPreset.isDark
                )

            else -> TryOnContent(
                assets = current,
                customThumbMap = customThumbMap,
                customMetaMap = customMetaMap,
                launchConfig = launchConfig,
                operationSeq = operationSeq,
                lightPreset = lightPreset,
                onCycleLightPreset = {
                    lightPreset = when (lightPreset) {
                        StudioLightPreset.GALLERY -> StudioLightPreset.MIST
                        StudioLightPreset.MIST -> StudioLightPreset.OBSIDIAN
                        StudioLightPreset.OBSIDIAN -> StudioLightPreset.GALLERY
                    }
                },
                onBack = onBack,
                onSyncRemote = { syncRemote() },
                onOpenPersonPicker = { openPersonPicker() },
                onOpenServerSettings = { showServerDialog = true },
                onSaveToLookbook = { outfit -> lookbookStore.saveOutfit(outfit) },
                syncing = syncing,
                syncStatus = syncStatus,
                syncError = syncError,
                offlineNotice = offlineNotice,
                onSceneReady = { confirmVisible() },
                onSceneBroken = { rollbackToSafe(it) },
                onRecommend = { requestId, scene, preference, onResult ->
                    scope.launch {
                        val outcome = withContext(Dispatchers.IO) {
                            runCatching {
                                api.recommend(
                                    RecommendationRequest(
                                        requestId = requestId,
                                        personId = current.personId,
                                        catalogVersion = current.catalogVersion,
                                        scene = scene,
                                        preference = preference
                                    )
                                )
                            }
                        }
                        onResult(outcome)
                    }
                }
            )
        }

        if (showServerDialog) {
            ServerEndpointDialog(
                current = serverEndpoint,
                assets = current,
                defaultUrl = BuildConfig.OOTD_API_BASE_URL,
                onDismiss = { showServerDialog = false },
                onSave = { rawUrl, rawToken, syncNow ->
                    val next = ServerEndpointPrefs.save(
                        context = context,
                        rawUrl = rawUrl,
                        rawToken = rawToken,
                        defaultUrl = BuildConfig.OOTD_API_BASE_URL,
                        defaultToken = BuildConfig.OOTD_API_TOKEN
                    )
                    serverEndpoint = next
                    showServerDialog = false
                    syncStatus = "已更新云端地址"
                    syncError = null
                    if (syncNow) {
                        val nextApi = CatalogApi(next.baseUrl, next.token)
                        val nextRepo = RemotePackageRepository(context, nextApi)
                        syncRemote(overrideRepo = nextRepo, overrideApi = nextApi)
                    }
                },
                onReset = {
                    val next = ServerEndpointPrefs.reset(
                        context = context,
                        defaultUrl = BuildConfig.OOTD_API_BASE_URL,
                        defaultToken = BuildConfig.OOTD_API_TOKEN
                    )
                    serverEndpoint = next
                    showServerDialog = false
                    syncStatus = "已恢复默认地址"
                    syncError = null
                }
            )
        }
        if (showPersonDialog) {
            RemotePersonPickerDialog(
                currentPersonId = current?.personId ?: effectivePersonId,
                persons = remotePersons.ifEmpty { availablePersons },
                loading = loadingPersons,
                error = personDialogError,
                onDismiss = { showPersonDialog = false },
                onRefresh = { openPersonPicker() },
                onSelectPerson = { chosen ->
                    showPersonDialog = false
                    activePersonOverride = chosen.personId
                    onSelectPerson(chosen.personId)
                    syncRemote(targetPersonId = chosen.personId)
                }
            )
        }
    }
}

@Composable
private fun TryOnContent(
    assets: ActiveAssets,
    customThumbMap: Map<String, String>,
    customMetaMap: Map<String, GarmentVisualMeta>,
    launchConfig: TryOnLaunchConfig,
    operationSeq: MutableIntState,
    lightPreset: StudioLightPreset,
    onCycleLightPreset: () -> Unit,
    onBack: () -> Unit,
    onSyncRemote: () -> Unit,
    onOpenPersonPicker: () -> Unit,
    onOpenServerSettings: () -> Unit,
    onSaveToLookbook: (SavedOutfit) -> Unit,
    syncing: Boolean,
    syncStatus: String?,
    syncError: String?,
    offlineNotice: String?,
    onSceneReady: () -> Unit,
    onSceneBroken: (reason: String) -> Unit,
    onRecommend: (
        requestId: String,
        scene: String,
        preference: String,
        onResult: (Result<RecommendationResult>) -> Unit
    ) -> Unit
) {
    val engine = rememberEngine()
    val modelLoader = rememberModelLoader(engine)
    val mainLightNode = rememberMainLightNode(engine) {
        intensity = 16_000f
        lightDirection = Float3(-0.35f, -0.55f, -0.75f)
    }
    val fillLightNode = rememberFillLightNode(engine) {
        intensity = 9_500f
        lightDirection = Float3(0.55f, -0.25f, 0.80f)
    }

    val garments = assets.garments
    val garmentsById = remember(garments) { garments.associateBy { it.assetId } }
    val multiSlot = remember(garments) { LayeredOutfitState.isMultiSlot(garments) }
    val availableSlots = remember(garments) {
        LayeredOutfitState.SLOT_ORDER.filter { slot -> garments.any { it.slot == slot } }
    }

    var selection by remember(assets, launchConfig) {
        mutableStateOf(
            GarmentUiCatalog.applyPresetGarmentIds(
                base = LayeredOutfitState.initialSelection(garments),
                garmentIds = launchConfig.initialGarmentIds,
                garments = garments
            )
        )
    }
    var appliedSelection by remember(assets) { mutableStateOf(selection) }
    var activeSlot by remember(assets, launchConfig) {
        val presetSlot = launchConfig.initialGarmentIds.firstNotNullOfOrNull { garmentsById[it]?.slot }
        mutableStateOf(presetSlot ?: availableSlots.firstOrNull() ?: LayeredOutfitState.SLOT_INNER_TOP)
    }

    var panelMode by remember(launchConfig) {
        mutableStateOf(if (launchConfig.openAiTab) StudioPanelMode.AI_STYLIST else StudioPanelMode.LAYERS)
    }
    var panelCollapsed by remember { mutableStateOf(false) }

    var garmentError by remember { mutableStateOf<String?>(null) }
    var rollbackGuard by remember { mutableStateOf(false) }
    var sceneRetry by remember { mutableIntStateOf(0) }

    var sceneText by remember(launchConfig) { mutableStateOf(launchConfig.initialScene.ifBlank { "上班" }) }
    var preferenceText by remember(launchConfig) { mutableStateOf(launchConfig.initialPreference.ifBlank { "优先浅色" }) }
    var recommending by remember { mutableStateOf(false) }
    var recommendation by remember { mutableStateOf<RecommendationResult?>(null) }
    var recommendationError by remember { mutableStateOf<String?>(null) }

    var toastMessage by remember { mutableStateOf<String?>(null) }
    var justBookmarked by remember(selection) { mutableStateOf(false) }

    val isDarkStage = lightPreset.isDark
    val chromeBg = if (isDarkStage) OotdStudioColors.GlassCard.copy(alpha = 0.88f) else OotdPaper.copy(alpha = 0.90f)
    val chromeCardBg = if (isDarkStage) OotdStudioColors.GlassSurface else OotdLinen
    val chromeInk = if (isDarkStage) Color(0xFFF4F2EE) else OotdInk
    val chromeMuted = if (isDarkStage) Color(0xFFB2AEA6) else OotdInkMuted
    val chromeBorder = if (isDarkStage) OotdStudioColors.HairlineStrong else OotdHairline
    val drawerBg = if (isDarkStage) OotdStudioColors.GlassCard.copy(alpha = 0.94f) else OotdPaper.copy(alpha = 0.97f)

    LaunchedEffect(toastMessage) {
        if (toastMessage != null) {
            delay(2200)
            toastMessage = null
        }
    }

    fun triggerAiRecommend() {
        if (recommending) return
        val seqAtStart = operationSeq.intValue
        val versionAtStart = assets.catalogVersion
        val requestId = "req-" + java.util.UUID.randomUUID().toString().take(8)
        recommending = true
        recommendationError = null
        onRecommend(requestId, sceneText, preferenceText) { result ->
            recommending = false
            if (seqAtStart != operationSeq.intValue) {
                recommendationError = "已有手动换衣操作，本次推荐已忽略"
                return@onRecommend
            }
            result.onSuccess { r ->
                if (r.requestId.isNotBlank() && r.requestId != requestId) {
                    recommendationError = "推荐请求标识不匹配，已忽略"
                    return@onSuccess
                }
                if (r.catalogVersion.isNotBlank() && r.catalogVersion != versionAtStart) {
                    recommendationError = "衣橱目录已更新，请重新生成搭配"
                    return@onSuccess
                }
                recommendation = r
                if (r.isNoMatch) {
                    recommendationError = r.reason.ifBlank { "当前衣橱暂未收录匹配该风格的成衣" }
                } else {
                    val reject = com.ootd.ai.data.RecommendationGuard.rejectReason(
                        r,
                        garments.map { it.assetId }.toSet()
                    )
                    if (reject != null) {
                        recommendationError = "$reject，保持当前造型"
                    } else {
                        garmentError = null
                        rollbackGuard = false
                        selection = LayeredOutfitState.applyRecommendation(selection, r, garments)
                    }
                }
            }.onFailure { t ->
                recommendationError = readableSyncError(t)
            }
        }
    }

    fun pickRandomLook() {
        val inners = garments.filter { it.slot == LayeredOutfitState.SLOT_INNER_TOP }
        val bottoms = garments.filter { it.slot == LayeredOutfitState.SLOT_BOTTOM }
        val outers = garments.filter { it.slot == LayeredOutfitState.SLOT_OUTERWEAR }
        if (inners.isEmpty() || bottoms.isEmpty()) return

        val outerOpts: List<GarmentOption?> = listOf(null) + outers
        val curInner = selection.idFor(LayeredOutfitState.SLOT_INNER_TOP)
        val curBottom = selection.idFor(LayeredOutfitState.SLOT_BOTTOM)
        val curOuter = selection.idFor(LayeredOutfitState.SLOT_OUTERWEAR)

        val candidates = buildList {
            for (i in inners) {
                for (b in bottoms) {
                    for (o in outerOpts) {
                        if (i.assetId != curInner || b.assetId != curBottom || o?.assetId != curOuter) {
                            add(listOfNotNull(i, b, o))
                        }
                    }
                }
            }
        }
        val picked = candidates.randomOrNull() ?: return
        operationSeq.intValue++
        garmentError = null
        rollbackGuard = false
        selection = GarmentUiCatalog.applyPresetGarmentIds(
            base = selection,
            garmentIds = picked.map { it.assetId },
            garments = garments
        )
        val summary = picked.joinToString(" + ") { GarmentUiCatalog.resolveVisualMeta(it, customMetaMap).miniName }
        toastMessage = "随机灵感：$summary"
    }

    fun saveCurrentLookToLookbook() {
        val visible = LayeredOutfitState.orderedVisibleGarments(selection, garments)
        if (visible.isEmpty()) {
            toastMessage = "请先挑选要收藏的衣物"
            return
        }
        val titleParts = visible.map { GarmentUiCatalog.resolveVisualMeta(it, customMetaMap).miniName }
        val outfitTitle = buildString {
            append(sceneText.ifBlank { "日常" })
            append(" · ")
            append(titleParts.lastOrNull() ?: "穿搭")
        }
        val look = SavedOutfit(
            id = "saved-" + System.currentTimeMillis(),
            title = outfitTitle,
            scene = sceneText.trim(),
            preference = preferenceText.trim(),
            garmentIds = visible.map { it.assetId },
            reason = recommendation?.reason.orEmpty(),
            createdAtMs = System.currentTimeMillis(),
            isBuiltIn = false
        )
        onSaveToLookbook(look)
        justBookmarked = true
        toastMessage = "已收藏「$outfitTitle」到灵感集"
    }

    key(assets, sceneRetry) {
        val personState = rememberModelState(modelLoader, assets.personPath)
        val innerReq = selection.idFor(LayeredOutfitState.SLOT_INNER_TOP)?.let { garmentsById[it] }
        val bottomReq = selection.idFor(LayeredOutfitState.SLOT_BOTTOM)?.let { garmentsById[it] }
        val outerReq = selection.idFor(LayeredOutfitState.SLOT_OUTERWEAR)?.let { garmentsById[it] }
        val fallbackSingleReq = if (!multiSlot) {
            selection.slotAssignments.values.firstOrNull()?.let { garmentsById[it] }
        } else null

        val innerState = rememberModelState(modelLoader, (innerReq ?: fallbackSingleReq)?.path)
        val bottomState = rememberModelState(modelLoader, bottomReq?.path)
        val outerState = rememberModelState(modelLoader, outerReq?.path)

        var appliedStates by remember { mutableStateOf<Map<String, ModelLoadState.Ready>>(emptyMap()) }
        var garmentVerified by remember { mutableStateOf(false) }

        LaunchedEffect(personState) {
            if (personState is ModelLoadState.Failed) {
                onSceneBroken("人物模型解不开")
            }
        }

        LaunchedEffect(personState, garmentVerified) {
            val personReady = personState is ModelLoadState.Ready
            if (PublishGate.shouldPublish(personReady = personReady, garmentReady = garmentVerified)) {
                onSceneReady()
            }
        }

        @Composable
        fun ObserveSlotState(slotKey: String, reqGarment: GarmentOption?, state: ModelLoadState?) {
            LaunchedEffect(state, reqGarment?.assetId) {
                if (rollbackGuard) return@LaunchedEffect
                if (reqGarment == null) {
                    appliedStates = appliedStates - slotKey
                    appliedSelection = LayeredOutfitState.clearSlot(appliedSelection, slotKey)
                    return@LaunchedEffect
                }
                when (state) {
                    is ModelLoadState.Ready -> {
                        garmentError = null
                        appliedStates = appliedStates + (slotKey to state)
                        appliedSelection = LayeredOutfitState.selectGarment(appliedSelection, reqGarment)
                        garmentVerified = true
                    }

                    is ModelLoadState.Failed -> {
                        val prevId = appliedSelection.idFor(slotKey)
                        if (prevId != null && prevId != reqGarment.assetId) {
                            garmentError = "${reqGarment.label} 加载失败（已保留上一件）：" +
                                (state.error.message ?: "无法识别的三维格式")
                            rollbackGuard = true
                            val prevGarment = garmentsById[prevId]
                            if (prevGarment != null) {
                                selection = LayeredOutfitState.selectGarment(selection, prevGarment)
                            }
                        } else if (appliedStates.isEmpty()) {
                            onSceneBroken("衣物模型解不开")
                        } else {
                            garmentError = "${reqGarment.label} 加载失败：" +
                                (state.error.message ?: "无法识别的三维格式")
                            selection = LayeredOutfitState.clearSlot(selection, slotKey)
                        }
                    }

                    else -> Unit
                }
            }
        }

        if (multiSlot) {
            ObserveSlotState(LayeredOutfitState.SLOT_INNER_TOP, innerReq, innerState)
            ObserveSlotState(LayeredOutfitState.SLOT_BOTTOM, bottomReq, bottomState)
            ObserveSlotState(LayeredOutfitState.SLOT_OUTERWEAR, outerReq, outerState)
        } else {
            val singleSlot = fallbackSingleReq?.slot ?: LayeredOutfitState.SLOT_INNER_TOP
            ObserveSlotState(singleSlot, fallbackSingleReq, innerState)
        }

        LaunchedEffect(selection) {
            if (rollbackGuard) rollbackGuard = false
        }

        val visibleNow = remember(selection, garments) {
            LayeredOutfitState.orderedVisibleGarments(selection, garments)
        }
        val lookSummaryText = remember(visibleNow, customMetaMap) {
            if (visibleNow.isEmpty()) "尚未选定衣物"
            else visibleNow.joinToString(" · ") { GarmentUiCatalog.resolveVisualMeta(it, customMetaMap).miniName }
        }

        Column(modifier = Modifier.fillMaxSize()) {
            // 1. 顶部杂志风工具栏（独立固定顶栏区，避免 3D SurfaceView 与 UI 叠压遮挡）
            var menuExpanded by remember { mutableStateOf(false) }
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .statusBarsPadding()
                    .padding(horizontal = 14.dp, vertical = 8.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    StudioPillButton(
                        bg = chromeBg,
                        border = chromeBorder,
                        onClick = onBack
                    ) {
                        Text("‹ 返回", color = chromeInk, style = MaterialTheme.typography.labelLarge)
                    }

                    // 右侧：光影预设切换 + 收藏 + 折叠 + 更多设置
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                    StudioPillButton(
                        bg = chromeBg,
                        border = chromeBorder,
                        onClick = onCycleLightPreset
                    ) {
                        Text(
                            text = lightPreset.label.take(2),
                            color = chromeInk,
                            style = MaterialTheme.typography.labelMedium
                        )
                    }
                    StudioIconButton(
                        bg = chromeBg,
                        border = chromeBorder,
                        onClick = { saveCurrentLookToLookbook() }
                    ) {
                        OotdBookmarkIcon(
                            tint = chromeInk,
                            filled = justBookmarked,
                            modifier = Modifier.size(16.dp)
                        )
                    }
                    StudioIconButton(
                        bg = chromeBg,
                        border = chromeBorder,
                        onClick = { panelCollapsed = !panelCollapsed }
                    ) {
                        OotdChevronIcon(
                            tint = chromeInk,
                            pointDown = !panelCollapsed,
                            modifier = Modifier.size(16.dp)
                        )
                    }
                    Box {
                        StudioIconButton(
                            bg = chromeBg,
                            border = chromeBorder,
                            onClick = { menuExpanded = true }
                        ) {
                            Text("⋯", color = chromeInk, fontSize = 15.sp, fontWeight = FontWeight.Bold)
                        }
                        DropdownMenu(
                            expanded = menuExpanded,
                            onDismissRequest = { menuExpanded = false }
                        ) {
                            DropdownMenuItem(
                                text = { Text("随机灵感换装") },
                                onClick = {
                                    menuExpanded = false
                                    pickRandomLook()
                                }
                            )
                            DropdownMenuItem(
                                text = { Text("切换影棚光影（当前：${lightPreset.label}）") },
                                onClick = {
                                    menuExpanded = false
                                    onCycleLightPreset()
                                }
                            )
                            DropdownMenuItem(
                                text = { Text("切换云端模特（当前：${assets.personDisplayName}）") },
                                enabled = !syncing,
                                onClick = {
                                    menuExpanded = false
                                    onOpenPersonPicker()
                                }
                            )
                            DropdownMenuItem(
                                text = { Text(if (syncing) "更新中…" else "更新云端衣橱") },
                                enabled = !syncing,
                                onClick = {
                                    menuExpanded = false
                                    onSyncRemote()
                                }
                            )
                            DropdownMenuItem(
                                text = { Text("工作室设置与技术口径") },
                                onClick = {
                                    menuExpanded = false
                                    onOpenServerSettings()
                                }
                            )
                            DropdownMenuItem(
                                text = { Text("恢复默认造型") },
                                onClick = {
                                    menuExpanded = false
                                    operationSeq.intValue++
                                    garmentError = null
                                    rollbackGuard = false
                                    recommendation = null
                                    recommendationError = null
                                    selection = LayeredOutfitState.initialSelection(garments)
                                }
                            )
                        }
                    }
                }
                }

                // 第二行：独立居中的杂志风 LOOK 摘要胶囊
                Surface(
                    color = chromeBg,
                    shape = RoundedCornerShape(50),
                    border = BorderStroke(1.dp, chromeBorder),
                    modifier = Modifier.padding(horizontal = 4.dp)
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 5.dp)
                    ) {
                        Text(
                            text = "LOOK",
                            color = chromeMuted,
                            style = MaterialTheme.typography.labelSmall,
                            fontWeight = FontWeight.Bold,
                            letterSpacing = 1.2.sp
                        )
                        Spacer(Modifier.width(7.dp))
                        Box(
                            modifier = Modifier
                                .width(1.dp)
                                .height(10.dp)
                                .background(chromeBorder)
                        )
                        Spacer(Modifier.width(7.dp))
                        Text(
                            text = lookSummaryText,
                            color = chromeInk,
                            style = MaterialTheme.typography.labelSmall,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                }
            }

            // 2. 中部独立 3D Filament 试衣舞台（严格限制在顶栏与底栏之间，折叠面板时自动放大画幅）
            Box(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth()
            ) {
                SceneView(
                    modifier = Modifier.fillMaxSize(),
                    engine = engine,
                    modelLoader = modelLoader,
                    isOpaque = false,
                    framingPadding = 0.08f,
                    contentPadding = PaddingValues(top = 12.dp, bottom = 12.dp),
                    mainLightNode = mainLightNode,
                    fillLightNode = fillLightNode
                ) {
                    (personState as? ModelLoadState.Ready)?.let { ModelNode(modelInstance = it.instance) }
                    val renderOrder = if (multiSlot) {
                        listOf(
                            Triple(LayeredOutfitState.SLOT_BOTTOM, bottomReq, bottomState),
                            Triple(LayeredOutfitState.SLOT_INNER_TOP, innerReq, innerState),
                            Triple(LayeredOutfitState.SLOT_OUTERWEAR, outerReq, outerState)
                        )
                    } else {
                        val singleSlot = fallbackSingleReq?.slot ?: LayeredOutfitState.SLOT_INNER_TOP
                        listOf(Triple(singleSlot, fallbackSingleReq, innerState))
                    }
                    renderOrder.forEach { (slotKey, reqG, slotState) ->
                        val nodeState = if (reqG != null) {
                            (slotState as? ModelLoadState.Ready) ?: appliedStates[slotKey]
                        } else null
                        nodeState?.let { ModelNode(modelInstance = it.instance) }
                    }
                }

                if (personState is ModelLoadState.Loading || personState == null) {
                    CenteredCard(text = "正在准备试衣造型…", isDarkStage = isDarkStage)
                }

                (personState as? ModelLoadState.Failed)?.let { failed ->
                    FailedCard(
                        title = "试衣模型加载失败",
                        detail = failed.error.message ?: "无法读取模型资产",
                        isDarkStage = isDarkStage,
                        onRetry = { sceneRetry++ },
                        onBack = onBack
                    )
                }
            }

            // 3. 轻提示胶囊（位于底栏上方，不被 3D 视口或顶栏遮挡）
            toastMessage?.let { msg ->
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 20.dp, vertical = 6.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Surface(
                        color = OotdInk,
                        shape = RoundedCornerShape(50)
                    ) {
                        Text(
                            text = msg,
                            color = Color.White,
                            style = MaterialTheme.typography.labelMedium,
                            modifier = Modifier.padding(horizontal = 15.dp, vertical = 7.dp)
                        )
                    }
                }
            }

            // 4. 底部可折叠画廊风试衣间抽屉
            Surface(
                color = drawerBg,
                shape = RoundedCornerShape(topStart = 20.dp, topEnd = 20.dp),
                border = BorderStroke(1.dp, chromeBorder),
                modifier = Modifier.fillMaxWidth()
            ) {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .navigationBarsPadding()
                        .padding(horizontal = 14.dp, vertical = 12.dp)
                ) {
                    if (panelCollapsed) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    text = lookSummaryText,
                                    color = chromeInk,
                                    style = MaterialTheme.typography.labelLarge,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis
                                )
                                Text(
                                    text = "单指滑动旋转，双指缩放检视剪裁细节",
                                    color = chromeMuted,
                                    style = MaterialTheme.typography.labelSmall
                                )
                            }
                            Spacer(Modifier.width(10.dp))
                            Button(
                                onClick = { panelCollapsed = false },
                                shape = RoundedCornerShape(50),
                                colors = ButtonDefaults.buttonColors(
                                    containerColor = chromeInk,
                                    contentColor = if (isDarkStage) OotdInk else Color.White
                                ),
                                contentPadding = PaddingValues(horizontal = 15.dp, vertical = 8.dp)
                            ) {
                                Text("展开衣橱", fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.labelLarge)
                            }
                        }
                    } else {
                        val statusBanner: Pair<String, Color>? = when {
                            syncError != null -> "云端更新失败：$syncError（保留当前造型）" to OotdRose
                            garmentError != null -> garmentError!! to OotdRose
                            syncing && syncStatus != null -> syncStatus to chromeMuted
                            offlineNotice != null -> offlineNotice to chromeMuted
                            else -> null
                        }
                        statusBanner?.let { (text, tint) ->
                            Text(
                                text = text,
                                color = tint,
                                style = MaterialTheme.typography.labelSmall,
                                maxLines = 2,
                                overflow = TextOverflow.Ellipsis
                            )
                            Spacer(Modifier.height(6.dp))
                        }

                        // 模式分段切换 + 随机灵感按钮
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Row(
                                modifier = Modifier
                                    .clip(RoundedCornerShape(50))
                                    .background(chromeCardBg)
                                    .padding(3.dp),
                                horizontalArrangement = Arrangement.spacedBy(4.dp)
                            ) {
                                StudioPanelMode.entries.forEach { mode ->
                                    val selected = mode == panelMode
                                    Surface(
                                        onClick = { panelMode = mode },
                                        shape = RoundedCornerShape(50),
                                        color = if (selected) chromeInk else Color.Transparent
                                    ) {
                                        Row(
                                            verticalAlignment = Alignment.CenterVertically,
                                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp)
                                        ) {
                                            if (mode == StudioPanelMode.AI_STYLIST) {
                                                OotdSparkleIcon(
                                                    tint = if (selected) {
                                                        if (isDarkStage) OotdInk else Color.White
                                                    } else chromeInk,
                                                    modifier = Modifier.size(13.dp)
                                                )
                                                Spacer(Modifier.width(4.dp))
                                            }
                                            Text(
                                                text = mode.title,
                                                color = if (selected) {
                                                    if (isDarkStage) OotdInk else Color.White
                                                } else chromeMuted,
                                                style = MaterialTheme.typography.labelLarge,
                                                fontSize = 12.sp
                                            )
                                        }
                                    }
                                }
                            }

                            Surface(
                                onClick = { pickRandomLook() },
                                shape = RoundedCornerShape(50),
                                color = chromeCardBg,
                                border = BorderStroke(1.dp, chromeBorder)
                            ) {
                                Text(
                                    text = "随机灵感",
                                    color = chromeInk,
                                    style = MaterialTheme.typography.labelMedium,
                                    modifier = Modifier.padding(horizontal = 11.dp, vertical = 6.dp)
                                )
                            }
                        }

                        Spacer(Modifier.height(10.dp))

                        when (panelMode) {
                            StudioPanelMode.LAYERS -> {
                                if (multiSlot) {
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                                    ) {
                                        availableSlots.forEach { slot ->
                                            val isActiveTab = slot == activeSlot
                                            val assignedId = selection.idFor(slot)
                                            val assignedMeta = assignedId?.let { garmentsById[it] }?.let {
                                                GarmentUiCatalog.resolveVisualMeta(it, customMetaMap)
                                            }
                                            val slotLabel = GarmentUiCatalog.slotSimpleTitle(slot)
                                            val tabText = assignedMeta?.let { "$slotLabel · ${it.miniName}" } ?: slotLabel
                                            Surface(
                                                onClick = { activeSlot = slot },
                                                shape = RoundedCornerShape(50),
                                                color = if (isActiveTab) chromeInk else chromeCardBg,
                                                border = BorderStroke(
                                                    1.dp,
                                                    if (isActiveTab) chromeInk else chromeBorder
                                                ),
                                                modifier = Modifier.weight(1f)
                                            ) {
                                                Box(
                                                    contentAlignment = Alignment.Center,
                                                    modifier = Modifier.padding(horizontal = 8.dp, vertical = 7.dp)
                                                ) {
                                                    Text(
                                                        text = tabText,
                                                        color = if (isActiveTab) {
                                                            if (isDarkStage) OotdInk else Color.White
                                                        } else chromeInk,
                                                        style = MaterialTheme.typography.labelMedium,
                                                        fontSize = 11.5.sp,
                                                        maxLines = 1,
                                                        overflow = TextOverflow.Ellipsis
                                                    )
                                                }
                                            }
                                        }
                                    }
                                    Spacer(Modifier.height(10.dp))
                                }

                                val shownOptions = if (multiSlot) {
                                    garments.filter { it.slot == activeSlot }
                                } else {
                                    garments
                                }

                                LazyRow(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    if (multiSlot && activeSlot == LayeredOutfitState.SLOT_OUTERWEAR) {
                                        item(key = "clear-outerwear") {
                                            val noOuter = selection.idFor(LayeredOutfitState.SLOT_OUTERWEAR) == null
                                            Surface(
                                                onClick = {
                                                    if (!noOuter) {
                                                        operationSeq.intValue++
                                                        garmentError = null
                                                        rollbackGuard = false
                                                        selection = LayeredOutfitState.clearSlot(
                                                            selection,
                                                            LayeredOutfitState.SLOT_OUTERWEAR
                                                        )
                                                    }
                                                },
                                                color = if (noOuter) chromeInk.copy(alpha = 0.08f) else chromeCardBg,
                                                shape = RoundedCornerShape(10.dp),
                                                border = BorderStroke(
                                                    width = if (noOuter) 1.5.dp else 1.dp,
                                                    color = if (noOuter) chromeInk else chromeBorder
                                                ),
                                                modifier = Modifier.width(88.dp).height(114.dp)
                                            ) {
                                                Column(
                                                    modifier = Modifier.fillMaxSize().padding(10.dp),
                                                    verticalArrangement = Arrangement.Center,
                                                    horizontalAlignment = Alignment.CenterHorizontally
                                                ) {
                                                    Text(
                                                        text = if (noOuter) "已脱外套" else "脱掉外套",
                                                        color = chromeInk,
                                                        style = MaterialTheme.typography.labelLarge,
                                                        fontSize = 12.sp
                                                    )
                                                    Spacer(Modifier.height(4.dp))
                                                    Text(
                                                        text = "仅看内搭",
                                                        color = chromeMuted,
                                                        style = MaterialTheme.typography.labelSmall,
                                                        fontSize = 10.sp
                                                    )
                                                }
                                            }
                                        }
                                    }

                                    items(shownOptions, key = { it.assetId }) { g ->
                                        val isCurrent = selection.idFor(g.slot) == g.assetId
                                        val meta = remember(g.assetId, g.label, g.slot, customMetaMap) {
                                            GarmentUiCatalog.resolveVisualMeta(g, customMetaMap)
                                        }
                                        StudioGarmentTile(
                                            garment = g,
                                            meta = meta,
                                            customThumbPath = customThumbMap[g.assetId],
                                            selected = isCurrent,
                                            isDarkStage = isDarkStage,
                                            onClick = {
                                                operationSeq.intValue++
                                                garmentError = null
                                                rollbackGuard = false
                                                if (isCurrent && g.slot == LayeredOutfitState.SLOT_OUTERWEAR) {
                                                    selection = LayeredOutfitState.clearSlot(selection, g.slot)
                                                    toastMessage = "已脱掉外套"
                                                } else if (!isCurrent) {
                                                    selection = LayeredOutfitState.selectGarment(selection, g)
                                                }
                                            }
                                        )
                                    }
                                }
                            }

                            StudioPanelMode.AI_STYLIST -> {
                                LazyRow(
                                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                                    modifier = Modifier.fillMaxWidth()
                                ) {
                                    items(GarmentUiCatalog.QUICK_SCENES) { s ->
                                        StudioChoiceChip(
                                            label = s,
                                            selected = sceneText == s,
                                            isDarkStage = isDarkStage,
                                            onClick = { sceneText = s }
                                        )
                                    }
                                    items(GarmentUiCatalog.QUICK_PREFERENCES) { p ->
                                        StudioChoiceChip(
                                            label = p,
                                            selected = preferenceText == p,
                                            isDarkStage = isDarkStage,
                                            onClick = { preferenceText = p }
                                        )
                                    }
                                }

                                Spacer(Modifier.height(8.dp))

                                val fieldColors = OutlinedTextFieldDefaults.colors(
                                    focusedTextColor = chromeInk,
                                    unfocusedTextColor = chromeInk,
                                    cursorColor = chromeInk,
                                    focusedBorderColor = chromeInk,
                                    unfocusedBorderColor = chromeBorder,
                                    focusedLabelColor = chromeInk,
                                    unfocusedLabelColor = chromeMuted
                                )
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    OutlinedTextField(
                                        value = sceneText,
                                        onValueChange = { sceneText = it },
                                        label = { Text("场合") },
                                        singleLine = true,
                                        colors = fieldColors,
                                        modifier = Modifier.weight(1f)
                                    )
                                    OutlinedTextField(
                                        value = preferenceText,
                                        onValueChange = { preferenceText = it },
                                        label = { Text("偏好") },
                                        singleLine = true,
                                        colors = fieldColors,
                                        modifier = Modifier.weight(1f)
                                    )
                                    Button(
                                        onClick = { triggerAiRecommend() },
                                        enabled = !recommending,
                                        shape = RoundedCornerShape(10.dp),
                                        colors = ButtonDefaults.buttonColors(
                                            containerColor = chromeInk,
                                            contentColor = if (isDarkStage) OotdInk else Color.White
                                        ),
                                        contentPadding = PaddingValues(horizontal = 14.dp),
                                        modifier = Modifier.height(54.dp)
                                    ) {
                                        if (recommending) {
                                            CircularProgressIndicator(
                                                modifier = Modifier.size(18.dp),
                                                strokeWidth = 2.dp,
                                                color = if (isDarkStage) OotdInk else Color.White
                                            )
                                        } else {
                                            Text("搭配", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                                        }
                                    }
                                }

                                recommendationError?.let { err ->
                                    Spacer(Modifier.height(6.dp))
                                    Text(err, color = OotdRose, style = MaterialTheme.typography.bodySmall)
                                }

                                recommendation?.let { r ->
                                    if (!r.isNoMatch && r.reason.isNotBlank()) {
                                        Spacer(Modifier.height(8.dp))
                                        Surface(
                                            color = chromeCardBg,
                                            shape = RoundedCornerShape(10.dp),
                                            border = BorderStroke(1.dp, chromeBorder)
                                        ) {
                                            Row(
                                                modifier = Modifier.fillMaxWidth().padding(horizontal = 10.dp, vertical = 8.dp),
                                                horizontalArrangement = Arrangement.SpaceBetween,
                                                verticalAlignment = Alignment.CenterVertically
                                            ) {
                                                Text(
                                                    text = r.reason,
                                                    color = chromeInk,
                                                    style = MaterialTheme.typography.bodySmall,
                                                    maxLines = 2,
                                                    overflow = TextOverflow.Ellipsis,
                                                    modifier = Modifier.weight(1f)
                                                )
                                                Spacer(Modifier.width(8.dp))
                                                TextButton(
                                                    onClick = { saveCurrentLookToLookbook() },
                                                    contentPadding = PaddingValues(horizontal = 8.dp, vertical = 4.dp)
                                                ) {
                                                    Text("收藏", color = chromeInk, style = MaterialTheme.typography.labelMedium)
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun StudioGarmentTile(
    garment: GarmentOption,
    meta: GarmentVisualMeta,
    customThumbPath: String?,
    selected: Boolean,
    isDarkStage: Boolean,
    onClick: () -> Unit
) {
    val cardBg = if (isDarkStage) OotdStudioColors.GlassSurface else OotdPaper
    val wellBg = if (isDarkStage) Color(0xFF2B2E36) else OotdLinen
    val borderIdle = if (isDarkStage) OotdStudioColors.Hairline else OotdHairline
    val borderSel = if (isDarkStage) Color.White else OotdInk
    val inkColor = if (isDarkStage) Color(0xFFF4F2EE) else OotdInk
    val subColor = if (isDarkStage) Color(0xFFB2AEA6) else OotdInkMuted

    Surface(
        onClick = onClick,
        color = cardBg,
        shape = RoundedCornerShape(10.dp),
        border = BorderStroke(
            width = if (selected) 1.5.dp else 1.dp,
            color = if (selected) borderSel else borderIdle
        ),
        modifier = Modifier.width(126.dp).height(114.dp)
    ) {
        Column(modifier = Modifier.fillMaxSize()) {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(66.dp)
            ) {
                GarmentThumbnailWell(
                    assetId = garment.assetId,
                    meta = meta,
                    customThumbPath = customThumbPath,
                    wellColor = wellBg,
                    imagePadding = 4.dp,
                    modifier = Modifier.matchParentSize()
                )
                if (selected) {
                    Box(
                        modifier = Modifier
                            .align(Alignment.TopEnd)
                            .padding(5.dp)
                            .size(16.dp)
                            .clip(CircleShape)
                            .background(borderSel),
                        contentAlignment = Alignment.Center
                    ) {
                        Text(
                            text = "✓",
                            color = if (isDarkStage) OotdInk else Color.White,
                            fontSize = 10.sp,
                            fontWeight = FontWeight.Bold
                        )
                    }
                }
            }
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(horizontal = 8.dp, vertical = 5.dp),
                verticalArrangement = Arrangement.Center
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(
                        modifier = Modifier
                            .size(7.dp)
                            .clip(CircleShape)
                            .background(Color(meta.primaryColorArgb))
                            .border(0.6.dp, OotdHairlineStrong, CircleShape)
                    )
                    Spacer(Modifier.width(5.dp))
                    Text(
                        text = meta.shortName,
                        color = inkColor,
                        style = MaterialTheme.typography.labelLarge,
                        fontSize = 11.5.sp,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }
                Text(
                    text = meta.styleTag,
                    color = subColor,
                    style = MaterialTheme.typography.labelSmall,
                    fontSize = 10.sp,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
            }
        }
    }
}

@Composable
private fun StudioChoiceChip(
    label: String,
    selected: Boolean,
    isDarkStage: Boolean,
    onClick: () -> Unit
) {
    val activeBg = if (isDarkStage) Color.White else OotdInk
    val activeInk = if (isDarkStage) OotdInk else Color.White
    val idleBg = if (isDarkStage) OotdStudioColors.GlassSurface else OotdLinen
    val idleInk = if (isDarkStage) Color(0xFFD8D5CE) else OotdInkMuted
    val idleBorder = if (isDarkStage) OotdStudioColors.Hairline else OotdHairline

    Surface(
        onClick = onClick,
        shape = RoundedCornerShape(50),
        color = if (selected) activeBg else idleBg,
        border = BorderStroke(1.dp, if (selected) activeBg else idleBorder)
    ) {
        Text(
            text = label,
            color = if (selected) activeInk else idleInk,
            style = MaterialTheme.typography.labelMedium,
            modifier = Modifier.padding(horizontal = 11.dp, vertical = 5.dp)
        )
    }
}

@Composable
private fun StudioPillButton(
    bg: Color,
    border: Color,
    onClick: () -> Unit,
    content: @Composable () -> Unit
) {
    Surface(
        onClick = onClick,
        color = bg,
        shape = RoundedCornerShape(50),
        border = BorderStroke(1.dp, border)
    ) {
        Box(
            contentAlignment = Alignment.Center,
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 7.dp)
        ) {
            content()
        }
    }
}

@Composable
private fun StudioIconButton(
    bg: Color,
    border: Color,
    onClick: () -> Unit,
    content: @Composable () -> Unit
) {
    Surface(
        onClick = onClick,
        color = bg,
        shape = CircleShape,
        border = BorderStroke(1.dp, border),
        modifier = Modifier.size(34.dp)
    ) {
        Box(contentAlignment = Alignment.Center) {
            content()
        }
    }
}

@Composable
private fun CenteredStatus(text: String, isDarkStage: Boolean) {
    val bg = if (isDarkStage) OotdStudioColors.GlassCard.copy(alpha = 0.92f) else OotdPaper
    val ink = if (isDarkStage) Color.White else OotdInk
    val border = if (isDarkStage) OotdStudioColors.Hairline else OotdHairline
    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Surface(color = bg, shape = RoundedCornerShape(50), border = BorderStroke(1.dp, border)) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier.padding(horizontal = 18.dp, vertical = 11.dp)
            ) {
                CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp, color = ink)
                Spacer(Modifier.width(10.dp))
                Text(text, color = ink, style = MaterialTheme.typography.bodyMedium)
            }
        }
    }
}

@Composable
private fun CenteredCard(text: String, isDarkStage: Boolean) = CenteredStatus(text, isDarkStage)

@Composable
private fun FailedCard(
    title: String,
    detail: String,
    isDarkStage: Boolean,
    onRetry: () -> Unit,
    onBack: () -> Unit
) {
    val bg = if (isDarkStage) OotdStudioColors.GlassCard.copy(alpha = 0.94f) else OotdPaper
    val ink = if (isDarkStage) Color.White else OotdInk
    val sub = if (isDarkStage) Color.White.copy(alpha = 0.78f) else OotdInkMuted
    val border = if (isDarkStage) OotdStudioColors.HairlineStrong else OotdHairlineStrong
    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Surface(
            color = bg,
            shape = RoundedCornerShape(16.dp),
            border = BorderStroke(1.dp, border),
            modifier = Modifier.fillMaxWidth(0.86f)
        ) {
            Column(
                horizontalAlignment = Alignment.CenterHorizontally,
                modifier = Modifier.padding(20.dp)
            ) {
                Text(title, color = ink, style = MaterialTheme.typography.titleMedium)
                Spacer(Modifier.height(8.dp))
                Text(text = detail, color = sub, style = MaterialTheme.typography.bodySmall, textAlign = TextAlign.Center)
                Spacer(Modifier.height(16.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Button(
                        onClick = onRetry,
                        shape = RoundedCornerShape(10.dp),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = ink,
                            contentColor = if (isDarkStage) OotdInk else Color.White
                        ),
                        modifier = Modifier.height(44.dp)
                    ) { Text("重试", fontWeight = FontWeight.SemiBold) }
                    OutlinedButton(
                        onClick = onBack,
                        shape = RoundedCornerShape(10.dp),
                        border = BorderStroke(1.dp, border),
                        colors = ButtonDefaults.outlinedButtonColors(contentColor = ink),
                        modifier = Modifier.height(44.dp)
                    ) { Text("返回") }
                }
            }
        }
    }
}

@Composable
private fun ManifestError(
    message: String,
    isDarkStage: Boolean,
    onRetry: () -> Unit,
    onBack: () -> Unit
) {
    val bg = if (isDarkStage) OotdStudioColors.GlassCard.copy(alpha = 0.94f) else OotdPaper
    val ink = if (isDarkStage) Color.White else OotdInk
    val sub = if (isDarkStage) Color.White.copy(alpha = 0.78f) else OotdInkMuted
    val border = if (isDarkStage) OotdStudioColors.HairlineStrong else OotdHairlineStrong
    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Surface(
            color = bg,
            shape = RoundedCornerShape(16.dp),
            border = BorderStroke(1.dp, border),
            modifier = Modifier.fillMaxWidth(0.88f)
        ) {
            Column(
                horizontalAlignment = Alignment.CenterHorizontally,
                modifier = Modifier.padding(24.dp)
            ) {
                Text("未能载入试衣资产", color = ink, style = MaterialTheme.typography.titleMedium)
                Spacer(Modifier.height(8.dp))
                Text(text = message, color = sub, style = MaterialTheme.typography.bodySmall, textAlign = TextAlign.Center)
                Spacer(Modifier.height(16.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Button(
                        onClick = onRetry,
                        shape = RoundedCornerShape(10.dp),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = ink,
                            contentColor = if (isDarkStage) OotdInk else Color.White
                        ),
                        modifier = Modifier.height(44.dp)
                    ) { Text("连接云端目录", fontWeight = FontWeight.SemiBold) }
                    OutlinedButton(
                        onClick = onBack,
                        shape = RoundedCornerShape(10.dp),
                        border = BorderStroke(1.dp, border),
                        colors = ButtonDefaults.outlinedButtonColors(contentColor = ink),
                        modifier = Modifier.height(44.dp)
                    ) { Text("返回") }
                }
            }
        }
    }
}

@Composable
private fun ServerEndpointDialog(
    current: ServerEndpoint,
    assets: ActiveAssets?,
    defaultUrl: String,
    onDismiss: () -> Unit,
    onSave: (rawUrl: String, rawToken: String, syncNow: Boolean) -> Unit,
    onReset: () -> Unit
) {
    var urlText by remember(current) { mutableStateOf(if (current.isCustomUrl) current.baseUrl else "") }
    var tokenText by remember(current) { mutableStateOf(if (current.isCustomToken) current.token else "") }
    var validationError by remember { mutableStateOf<String?>(null) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("工作室设置与技术口径") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text(
                    text = "当前服务端：${current.baseUrl}",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                OutlinedTextField(
                    value = urlText,
                    onValueChange = {
                        urlText = it
                        validationError = null
                    },
                    label = { Text("后端地址（留空用默认）") },
                    placeholder = { Text(defaultUrl.ifBlank { "https://example.ngrok-free.dev" }) },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = tokenText,
                    onValueChange = { tokenText = it },
                    label = { Text("访问令牌 Token（留空用默认）") },
                    placeholder = { Text("Bearer Token") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                validationError?.let { err ->
                    Text(
                        text = err,
                        color = MaterialTheme.colorScheme.error,
                        style = MaterialTheme.typography.bodySmall
                    )
                }
                assets?.let { a ->
                    Surface(
                        color = OotdLinen,
                        shape = RoundedCornerShape(8.dp),
                        border = BorderStroke(1.dp, OotdHairline),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Column(
                            modifier = Modifier.padding(10.dp),
                            verticalArrangement = Arrangement.spacedBy(2.dp)
                        ) {
                            Text(
                                text = "资产校验与人台口径",
                                style = MaterialTheme.typography.labelMedium,
                                color = OotdInk
                            )
                            Text(
                                text = "来源：${a.sourceLabel} · ${a.catalogVersion}（共 ${a.garments.size} 件成衣）",
                                style = MaterialTheme.typography.bodySmall,
                                color = OotdInkMuted
                            )
                            Text(
                                text = "渲染规范：glTF 2.0 二进制 GLB（多层遮挡穿戴）",
                                style = MaterialTheme.typography.bodySmall,
                                color = OotdInkMuted
                            )
                        }
                    }
                }
            }
        },
        confirmButton = {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                TextButton(onClick = onReset) { Text("恢复默认") }
                OutlinedButton(onClick = {
                    val err = ServerEndpointConfig.validateBaseUrl(urlText)
                    if (err != null) {
                        validationError = err
                    } else {
                        onSave(urlText, tokenText, false)
                    }
                }) { Text("仅保存") }
                Button(onClick = {
                    val err = ServerEndpointConfig.validateBaseUrl(urlText)
                    if (err != null) {
                        validationError = err
                    } else {
                        onSave(urlText, tokenText, true)
                    }
                }) { Text("保存并拉取") }
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("取消") }
        }
    )
}

@Composable
private fun RemotePersonPickerDialog(
    currentPersonId: String,
    persons: List<RemotePerson>,
    loading: Boolean,
    error: String?,
    onDismiss: () -> Unit,
    onRefresh: () -> Unit,
    onSelectPerson: (RemotePerson) -> Unit
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("选择云端试衣模特") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                if (loading) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp)
                        Text("正在获取云端模特列表…", style = MaterialTheme.typography.bodySmall)
                    }
                }
                error?.let {
                    Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
                }
                persons.forEach { p ->
                    val isCurrent = p.personId == currentPersonId
                    val hNote = p.bodyHeightCm?.let { "${it.toInt()}cm" } ?: "未测身高"
                    val wNote = p.bodyWeightKg?.let { "${it.toInt()}kg" } ?: "未测体重"
                    Surface(
                        onClick = { onSelectPerson(p) },
                        color = if (isCurrent) OotdLinen else OotdPaper,
                        shape = RoundedCornerShape(10.dp),
                        border = BorderStroke(1.dp, if (isCurrent) OotdInk else OotdHairline),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = 12.dp, vertical = 10.dp),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    text = "${p.displayName} (${p.personId})",
                                    style = MaterialTheme.typography.labelLarge,
                                    color = OotdInk
                                )
                                Text(
                                    text = "$hNote · $wNote · ${p.garmentCount} 件成衣 · ${p.catalogVersion}",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = OotdInkMuted
                                )
                            }
                            if (isCurrent) {
                                Text(
                                    text = "当前",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = OotdRose
                                )
                            }
                        }
                    }
                }
            }
        },
        confirmButton = {
            TextButton(onClick = onRefresh, enabled = !loading) { Text("刷新列表") }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("关闭") }
        }
    )
}
