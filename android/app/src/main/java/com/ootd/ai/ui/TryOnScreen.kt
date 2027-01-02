package com.ootd.ai.ui

import android.util.Log
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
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
import androidx.activity.ComponentActivity
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalView
import androidx.core.view.WindowCompat
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.ViewModelProvider
import com.ootd.ai.BuildConfig
import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.AdaptiveAssetCache
import com.ootd.ai.data.ApiException
import com.ootd.ai.data.CatalogApi
import com.ootd.ai.data.CustomAssetStore
import com.ootd.ai.data.FitEvaluateResponse
import com.ootd.ai.data.GarmentAdaptRequest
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
import com.ootd.ai.data.StoreGarmentRef
import com.ootd.ai.data.StoreProduct
import com.ootd.ai.data.runCatchingNotCancelling
import com.ootd.ai.data.toActiveAssets
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import java.io.File
import com.ootd.ai.ui.components.FilamentTryOnStage
import com.ootd.ai.ui.components.GarmentThumbnailWell
import com.ootd.ai.ui.components.IvoryLeatherBottomSheet
import com.ootd.ai.ui.components.IvoryLeatherSurface
import com.ootd.ai.ui.components.LiquidGlassCircleButton
import com.ootd.ai.ui.components.LiquidGlassPillButton
import com.ootd.ai.ui.components.LiquidGlassSurface
import com.ootd.ai.ui.components.LiquidGlassTone
import com.ootd.ai.ui.components.NordicGalleryStageBackdrop
import com.ootd.ai.ui.components.NordicOakHangerWell
import com.ootd.ai.ui.components.NordicStageVariant
import com.ootd.ai.ui.components.OotdBookmarkIcon
import com.ootd.ai.ui.components.OotdChevronIcon
import com.ootd.ai.ui.components.OotdShuffleIcon
import com.ootd.ai.ui.components.OotdSparkleIcon
import com.ootd.ai.ui.components.OotdSunIcon
import com.ootd.ai.ui.components.TryOnV2ControlsBar
import com.ootd.ai.ui.components.TryOnStageSnapshot
import com.ootd.ai.ui.components.garmentWellColorFor
import com.ootd.ai.ui.theme.LocalOotdDarkTheme
import com.ootd.ai.ui.theme.LocalOotdHighContrast
import com.ootd.ai.ui.theme.LocalOotdLayoutMetrics
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdAccentIndigoSoft
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdInkSubtle
import com.ootd.ai.ui.theme.OotdLinen
import com.ootd.ai.ui.theme.OotdMistBlue
import com.ootd.ai.ui.theme.OotdOnInk
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdRose
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdStudioColors
import com.ootd.ai.ui.theme.OotdTouchTarget
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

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
 * 沉浸式 3D 试衣工作室页面（实体圆形旋转展示台 + 单行顶栏 + 紧致抽屉）。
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
    val viewModel = remember(context) {
        val activity = context as? ComponentActivity
        if (activity != null) {
            ViewModelProvider(activity)[TryOnViewModel::class.java]
        } else {
            TryOnViewModel()
        }
    }
    val handleBack: () -> Unit = {
        viewModel.clearSession()
        onBack()
    }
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

    val lightPreset = viewModel.lightPreset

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
                viewModel.bumpOperationSeq()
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
            viewModel.bumpOperationSeq()
            return@LaunchedEffect
        }

        if (effectivePersonId == "person-001") {
            runCatching { localRepository.loadActiveAssets() }
                .onSuccess {
                    localAssets = it
                    active = it
                    offlineNotice = null
                    viewModel.bumpOperationSeq()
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

    Box(modifier = Modifier.fillMaxSize()) {
        // V2 浅暖白大理石 × 淡黄手风琴折页景深画廊舞台背景（暗夜/雾面/盲人高对比自动切换）
        NordicGalleryStageBackdrop(
            variant = NordicStageVariant.GALLERY_STAGE,
            lightPreset = lightPreset,
            show2dOakTurntable = false,
            showContactShadow = true,
            showRotationArc = false,
            modifier = Modifier.fillMaxSize()
        )
        when {
            current == null && localError != null && !syncing ->
                ManifestError(
                    message = localError ?: "",
                    isDarkStage = lightPreset.isDark,
                    onRetry = { syncRemote() },
                    onBack = handleBack
                )

            current == null ->
                CenteredStatus(
                    text = syncStatus ?: "正在准备试衣造型…",
                    isDarkStage = lightPreset.isDark
                )

            else -> TryOnContent(
                assets = current,
                viewModel = viewModel,
                customThumbMap = customThumbMap,
                customMetaMap = customMetaMap,
                launchConfig = launchConfig,
                onCycleLightPreset = { viewModel.cycleLightPreset() },
                onBack = handleBack,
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
    viewModel: TryOnViewModel,
    customThumbMap: Map<String, String>,
    customMetaMap: Map<String, GarmentVisualMeta>,
    launchConfig: TryOnLaunchConfig,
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
    // 绑定会话：同一 sessionKey（如旋转屏幕）保留 ViewModel 内全部状态
    viewModel.bindSession(assets, launchConfig)

    val garments = assets.garments
    val multiSlot = remember(garments) { LayeredOutfitState.isMultiSlot(garments) }
    val availableSlots = remember(garments) {
        LayeredOutfitState.SLOT_ORDER.filter { slot -> garments.any { it.slot == slot } }
    }

    val lightPreset = viewModel.lightPreset
    val selection = viewModel.selection
    val activeSlot = viewModel.activeSlot
    val panelMode = viewModel.panelMode
    val panelCollapsed = viewModel.panelCollapsed
    val autoRotateEnabled = viewModel.autoRotateEnabled
    val sceneText = viewModel.sceneText
    val preferenceText = viewModel.preferenceText
    val recommending = viewModel.recommending
    val recommendation = viewModel.recommendation
    val recommendationError = viewModel.recommendationError
    val garmentError = viewModel.garmentError

    var sceneRetry by remember { mutableIntStateOf(0) }
    var stageSnapshot by remember(sceneRetry) { mutableStateOf(TryOnStageSnapshot()) }
    var resetViewAction by remember { mutableStateOf<() -> Unit>({}) }
    var showWornDetailsDialog by remember { mutableStateOf(false) }
    var toastMessage by remember { mutableStateOf<String?>(null) }
    var justBookmarked by remember(stageSnapshot.appliedSelection) { mutableStateOf(false) }

    val localCtx = LocalContext.current
    val barScope = rememberCoroutineScope()
    val adaptiveCache = remember(localCtx) { AdaptiveAssetCache(File(localCtx.filesDir, "v21_cache")) }
    var storeProducts by remember { mutableStateOf<List<StoreProduct>>(emptyList()) }
    var activeAdaptJob by remember { mutableStateOf<Job?>(null) }
    var extraGarmentOptions by remember { mutableStateOf<List<GarmentOption>>(emptyList()) }
    var liveFitResponse by remember { mutableStateOf<FitEvaluateResponse?>(null) }
    var showV2DetailControls by remember { mutableStateOf(false) }
    var cameraPitchNormalized by remember { mutableFloatStateOf(0f) }
    var cameraVisualZoom by remember { mutableFloatStateOf(1f) }

    fun buildApi(): CatalogApi {
        val ep = ServerEndpointPrefs.load(localCtx, BuildConfig.OOTD_API_BASE_URL, BuildConfig.OOTD_API_TOKEN)
        return CatalogApi(ep.baseUrl, ep.token)
    }

    // 拉取远端商品目录用于 asset_id -> product_id 真实映射（不依赖个人目录存在同名资产）
    LaunchedEffect(assets.personId, assets.catalogVersion) {
        val fetched = withContext(Dispatchers.IO) {
            runCatching { buildApi().storeProducts() }.getOrDefault(emptyList())
        }
        storeProducts = fetched
        // 确保初始商城试穿商品即便不在个人目录里也有 GarmentOption 占位
        val extra = viewModel.storeGarmentRefBySlot.values.map { ref ->
            GarmentOption(
                assetId = ref.assetId,
                label = ref.displayName,
                path = ref.assetUrl.ifBlank { assets.garments.firstOrNull { it.assetId == ref.assetId }?.path.orEmpty() },
                slot = ref.slot,
                layer = if (ref.slot == LayeredOutfitState.SLOT_OUTERWEAR) 2 else 1,
                coversSlots = if (ref.slot == LayeredOutfitState.SLOT_OUTERWEAR) listOf(LayeredOutfitState.SLOT_INNER_TOP) else emptyList()
            )
        }
        if (extra.isNotEmpty()) {
            extraGarmentOptions = extra
        }
    }

    fun resolveRefForSlot(slot: String): StoreGarmentRef? {
        val aid = viewModel.selection.idFor(slot) ?: return null
        viewModel.storeGarmentRefBySlot[slot]?.takeIf { it.assetId == aid }?.let { return it }
        val matched = storeProducts.firstOrNull { it.assetId == aid } ?: return null
        return StoreGarmentRef.fromStoreProduct(matched, viewModel.sizeForSlot(slot))
    }

    fun nextLargerSize(ref: StoreGarmentRef?, currentSize: String, preferred: String?): String? {
        val avail = ref?.availableSizes()?.map { it.uppercase() } ?: listOf("S", "M", "L", "XL")
        if (!preferred.isNullOrBlank() && avail.contains(preferred.uppercase()) && !preferred.equals(currentSize, ignoreCase = true)) {
            return preferred.uppercase()
        }
        val order = listOf("XS", "S", "M", "L", "XL", "XXL", "2XL", "3XL")
        val ci = order.indexOf(currentSize.uppercase())
        if (ci >= 0) {
            for (i in (ci + 1) until order.size) {
                if (avail.contains(order[i])) return order[i]
            }
        }
        val fi = avail.indexOf(currentSize.uppercase())
        return if (fi >= 0 && fi + 1 < avail.size) avail[fi + 1] else null
    }

    fun scheduleAdaptivePipeline(
        targetBodyId: String = viewModel.selectedPresetId,
        explicitBodyUrl: String? = null,
        focusSlot: String? = null,
        overrideSelection: LayeredOutfitSelection? = null,
        overrideSizes: Map<String, String>? = null
    ) {
        activeAdaptJob?.cancel()
        val gen = viewModel.nextAdaptationGeneration()
        val stagedSelection = overrideSelection ?: viewModel.selection
        val snapshotSizes = (overrideSizes ?: viewModel.selectedSizeBySlot).toMap()
        val stagedRefs = viewModel.storeGarmentRefBySlot.toMutableMap()
        val stagedPaths = mutableMapOf<String, String>()
        val stagedStates = mutableMapOf<String, SlotAdaptationState>()
        val isPreset = targetBodyId.lowercase().startsWith("preset-")
        val apiClient = buildApi()

        fun resolveStagedRef(slot: String): StoreGarmentRef? {
            val aid = stagedSelection.idFor(slot) ?: return null
            stagedRefs[slot]?.takeIf { it.assetId == aid }?.let { return it }
            val matched = storeProducts.firstOrNull { it.assetId == aid } ?: return null
            return StoreGarmentRef.fromStoreProduct(matched, snapshotSizes[slot] ?: "M").also {
                stagedRefs[slot] = it
            }
        }

        activeAdaptJob = barScope.launch {
            // 1. 先确保目标人体 GLB 就绪；人台下载失败立即终止本代请求并回滚上一整套
            var resolvedBodyPath: String? = if (targetBodyId == assets.personId && explicitBodyUrl == null) null else viewModel.activeBodyLocalPathOverride
            val needBodyDownload = explicitBodyUrl != null || (isPreset && targetBodyId != assets.personId)
            if (needBodyDownload) {
                val bodyUrl = explicitBodyUrl ?: "/v1/presets/bodies/${targetBodyId.lowercase()}/asset"
                val cachedBody = adaptiveCache.getValidFile(adaptiveCache.bodyFile(targetBodyId))
                val resolvedBodyFile = if (cachedBody != null && explicitBodyUrl == null) {
                    cachedBody
                } else {
                    withContext(Dispatchers.IO) {
                        runCatching {
                            val bytes = apiClient.downloadGlbBytes(bodyUrl)
                            adaptiveCache.commitAtomic(adaptiveCache.bodyFile(targetBodyId), bytes)
                        }.getOrNull()
                    }
                }
                if (gen != viewModel.adaptationGeneration) return@launch
                if (resolvedBodyFile == null) {
                    val bodyLabel = TryOnViewModel.bodyDisplayLabel(targetBodyId)
                    viewModel.rollbackToCommitted(
                        expectedGen = gen,
                        eventStatus = com.ootd.ai.data.TryOnEventState.FAILED,
                        errorToast = "切换人台「$bodyLabel」失败，已保留原人台与搭配"
                    )
                    toastMessage = "切换人台「$bodyLabel」失败，已保留原人台"
                    return@launch
                }
                resolvedBodyPath = resolvedBodyFile.absolutePath
            }

            // 2. 暂存适配单槽（判定前绝不替换任何已提交 3D 层）
            suspend fun adaptSingleSlot(slot: String, innerResp: com.ootd.ai.data.GarmentAdaptResponse? = null, innerRef: StoreGarmentRef? = null): Pair<Boolean, com.ootd.ai.data.GarmentAdaptResponse?> {
                val ref = resolveStagedRef(slot) ?: return Pair(true, null)
                val targetSize = snapshotSizes[slot] ?: ref.selectedSize
                viewModel.beginTryOnEvent(ref.productId, slot, targetBodyId, gen)
                return try {
                    val req = GarmentAdaptRequest(
                        productId = ref.productId,
                        size = targetSize,
                        presetId = if (isPreset) targetBodyId else null,
                        personId = if (!isPreset) targetBodyId else null,
                        innerAdaptationKey = if (slot == LayeredOutfitState.SLOT_OUTERWEAR) innerResp?.cacheKey else null,
                        expectedInnerProductId = if (slot == LayeredOutfitState.SLOT_OUTERWEAR) innerRef?.productId else null,
                        expectedInnerSize = if (slot == LayeredOutfitState.SLOT_OUTERWEAR) (snapshotSizes[LayeredOutfitState.SLOT_INNER_TOP] ?: innerRef?.selectedSize) else null
                    )
                    val resp = withContext(Dispatchers.IO) { apiClient.adaptGarment(req) }
                    if (gen != viewModel.adaptationGeneration) return Pair(false, null)
                    val cachedGlb = adaptiveCache.getValidFile(adaptiveCache.adaptiveFile(resp.cacheKey), resp.glbSha256)
                    val glbFile = if (cachedGlb != null) {
                        cachedGlb
                    } else {
                        withContext(Dispatchers.IO) {
                            val bytes = apiClient.downloadGlbBytes(resp.adaptedAssetUrl)
                            adaptiveCache.commitAtomic(adaptiveCache.adaptiveFile(resp.cacheKey), bytes, resp.glbSha256)
                        }
                    }
                    if (gen != viewModel.adaptationGeneration) return Pair(false, null)
                    stagedPaths[slot] = glbFile.absolutePath
                    stagedStates[slot] = SlotAdaptationState(
                        status = SlotAdaptStatus.READY,
                        size = targetSize,
                        productId = ref.productId,
                        cacheKey = resp.cacheKey,
                        localGlbPath = glbFile.absolutePath,
                        glbSha256 = resp.glbSha256,
                        confidenceLevel = resp.confidenceLevel,
                        easeCm = resp.easeCm,
                        fitWarnings = resp.fitWarnings,
                        recommendedAlternative = resp.recommendedAlternative,
                        outerClipRate = resp.outerClipRate,
                        algoVersion = resp.algoVersion,
                        layerConflictLevel = resp.layerConflictLevel,
                        recommendedClientAction = resp.recommendedClientAction,
                        layerConflictReasons = resp.layerConflictReasons,
                        layerValidationStatus = resp.layerValidationStatus,
                        errorMessage = null
                    )
                    Pair(true, resp)
                } catch (e: Throwable) {
                    if (e is kotlinx.coroutines.CancellationException) throw e
                    stagedStates[slot] = SlotAdaptationState(
                        status = SlotAdaptStatus.ERROR,
                        size = targetSize,
                        productId = ref.productId,
                        errorMessage = readableSyncError(e)
                    )
                    Pair(false, null)
                }
            }

            val innerDef = async { adaptSingleSlot(LayeredOutfitState.SLOT_INNER_TOP) }
            val bottomDef = async { adaptSingleSlot(LayeredOutfitState.SLOT_BOTTOM) }
            val (innerOk, innerResp) = innerDef.await()
            val (bottomOk, _) = bottomDef.await()
            if (gen != viewModel.adaptationGeneration) return@launch

            // 内搭已选但失败时中止整套，绝不当作未选内搭继续适配外套
            if (!innerOk) {
                val err = stagedStates[LayeredOutfitState.SLOT_INNER_TOP]?.errorMessage ?: "网络异常"
                viewModel.rollbackToCommitted(gen, eventStatus = com.ootd.ai.data.TryOnEventState.FAILED, errorToast = "内搭适配失败：$err")
                toastMessage = "内搭适配失败，已保留原搭配"
                return@launch
            }
            if (!bottomOk) {
                val err = stagedStates[LayeredOutfitState.SLOT_BOTTOM]?.errorMessage ?: "网络异常"
                viewModel.rollbackToCommitted(gen, eventStatus = com.ootd.ai.data.TryOnEventState.FAILED, errorToast = "下装适配失败：$err")
                toastMessage = "下装适配失败，已保留原搭配"
                return@launch
            }

            val innerRef = resolveStagedRef(LayeredOutfitState.SLOT_INNER_TOP)
            val (outerOk, outerResp) = adaptSingleSlot(LayeredOutfitState.SLOT_OUTERWEAR, innerResp, innerRef)
            if (gen != viewModel.adaptationGeneration) return@launch
            if (!outerOk) {
                val err = stagedStates[LayeredOutfitState.SLOT_OUTERWEAR]?.errorMessage ?: "网络异常"
                viewModel.rollbackToCommitted(gen, eventStatus = com.ootd.ai.data.TryOnEventState.FAILED, errorToast = "外套适配失败：$err")
                toastMessage = "外套适配失败，已保留原搭配"
                return@launch
            }

            // 3. 整套叠穿判定（render / render_with_warning / keep_previous_and_prompt / unverified）
            val hasBothTops = innerResp != null && outerResp != null
            val action = if (hasBothTops) outerResp.recommendedClientAction else "render"
            val level = if (hasBothTops) outerResp.layerConflictLevel else "none"
            val reasons = if (hasBothTops) outerResp.layerConflictReasons else emptyList()
            val outerRef = resolveStagedRef(LayeredOutfitState.SLOT_OUTERWEAR)

            if (hasBothTops && action == "keep_previous_and_prompt") {
                val recSize = nextLargerSize(outerRef, snapshotSizes[LayeredOutfitState.SLOT_OUTERWEAR] ?: "M", outerResp.recommendedAlternative)
                val prompt = LayeredConflictPromptState(
                    level = level,
                    title = if (viewModel.lastCommittedSnapshot != null) "叠穿冲突，已保留上一套搭配" else "叠穿冲突，未穿上冲突外套",
                    reasons = reasons.ifEmpty { listOf("外套与内搭存在严重物理冲突") },
                    isBlocking = true,
                    recommendedOuterSize = recSize,
                    attemptedSelection = stagedSelection,
                    attemptedSizes = snapshotSizes,
                    attemptedStoreRefs = stagedRefs
                )
                viewModel.rollbackToCommitted(
                    expectedGen = gen,
                    prompt = prompt,
                    eventStatus = com.ootd.ai.data.TryOnEventState.BLOCKED_CONFLICT
                )
                toastMessage = prompt.title
                return@launch
            }

            val nonBlockingPrompt = when {
                hasBothTops && (level == "unverified" || outerResp.layerValidationStatus == "unverified") ->
                    LayeredConflictPromptState(
                        level = "unverified",
                        title = "叠穿尚未校验",
                        reasons = reasons.ifEmpty { listOf("服务端未返回完整叠穿判定字段") },
                        isBlocking = false
                    )
                hasBothTops && action == "render_with_warning" ->
                    LayeredConflictPromptState(
                        level = "warning",
                        title = "已穿上新搭配（存在偏紧或局部贴合提醒）",
                        reasons = reasons,
                        isBlocking = false
                    )
                else -> null
            }

            // 4. 整套原子提交
            viewModel.commitStagedOutfit(
                expectedGen = gen,
                bodyId = targetBodyId,
                bodyLocalPath = resolvedBodyPath,
                bodyDigest = outerResp?.bodyDigest ?: innerResp?.bodyDigest,
                stagedSelection = stagedSelection,
                stagedSizes = snapshotSizes,
                stagedRefs = stagedRefs,
                stagedPaths = stagedPaths,
                stagedStates = stagedStates,
                promptAfterCommit = nonBlockingPrompt,
                focusSlot = focusSlot
            )
        }
    }

    // 首次进入且带有商城试穿商品引用时立即执行真实适配
    LaunchedEffect(launchConfig, storeProducts.isNotEmpty()) {
        if (viewModel.storeGarmentRefBySlot.isNotEmpty() || storeProducts.isNotEmpty()) {
            scheduleAdaptivePipeline(targetBodyId = viewModel.selectedPresetId)
        }
    }

    // 实时拉取当前槽位单品的 /v1/fit/evaluate 真实肩宽/胸围松量，驱动左侧悬浮 FIT · 适中 轻雾玻璃卡
    LaunchedEffect(activeSlot, selection.idFor(activeSlot), viewModel.selectedPresetId, storeProducts) {
        val ref = resolveRefForSlot(activeSlot)
        if (ref == null) {
            liveFitResponse = null
            return@LaunchedEffect
        }
        val pid = viewModel.selectedPresetId
        val res = withContext(Dispatchers.IO) {
            runCatching {
                buildApi().evaluateFit(
                    productId = ref.productId,
                    presetId = if (pid.lowercase().startsWith("preset-")) pid else "preset-m"
                )
            }.getOrNull()
        }
        liveFitResponse = res
    }

    val highContrast = LocalOotdHighContrast.current
    val darkTheme = LocalOotdDarkTheme.current
    val isDarkStage = lightPreset.isDark || highContrast || darkTheme
    val hostView = LocalView.current
    DisposableEffect(isDarkStage, hostView) {
        val window = (hostView.context as? ComponentActivity)?.window
        val insetsController = window?.let { WindowCompat.getInsetsController(it, hostView) }
        val previousLightStatusBars = insetsController?.isAppearanceLightStatusBars
        insetsController?.isAppearanceLightStatusBars = !isDarkStage
        onDispose {
            if (previousLightStatusBars != null) {
                insetsController.isAppearanceLightStatusBars = previousLightStatusBars
            }
        }
    }
    val chromeInk = when {
        highContrast -> MaterialTheme.colorScheme.onSurface
        isDarkStage -> Color(0xFFF4F2EE)
        else -> OotdInk
    }
    val chromeMuted = when {
        highContrast -> MaterialTheme.colorScheme.onSurfaceVariant
        isDarkStage -> Color(0xFFB2AEA6)
        else -> OotdInkMuted
    }
    val chromeBorder = when {
        highContrast -> MaterialTheme.colorScheme.outline
        isDarkStage -> OotdStudioColors.HairlineStrong
        else -> OotdHairline
    }
    val drawerBg = when {
        highContrast -> MaterialTheme.colorScheme.surface
        isDarkStage -> OotdStudioColors.GlassCard.copy(alpha = 0.96f)
        else -> OotdPaper
    }
    val accentColor = when {
        highContrast -> MaterialTheme.colorScheme.primary
        isDarkStage -> OotdStudioColors.Cyan
        else -> OotdAccentIndigo
    }
    val accentSoftBg = when {
        highContrast -> MaterialTheme.colorScheme.primaryContainer
        isDarkStage -> OotdStudioColors.GlassSurface
        else -> OotdAccentIndigoSoft
    }

    LaunchedEffect(toastMessage) {
        if (toastMessage != null) {
            delay(2200)
            toastMessage = null
        }
    }

    fun triggerAiRecommend() {
        val ticket = viewModel.beginRecommendation(assets.catalogVersion) ?: return
        onRecommend(ticket.requestId, viewModel.sceneText, viewModel.preferenceText) { result ->
            result.onSuccess { r ->
                viewModel.completeRecommendation(ticket, r, garments)
            }.onFailure { t ->
                viewModel.failRecommendation(ticket, readableSyncError(t))
            }
        }
    }

    fun pickRandomLook() {
        val picked = viewModel.pickRandomLook(garments) ?: return
        val summary = GarmentUiCatalog.orderedForReading(viewModel.selection, garments)
            .joinToString(" · ") { GarmentUiCatalog.resolveVisualMeta(it, customMetaMap, assets.catalogVersion).miniName }
        toastMessage = "已换上：$summary"
        if (picked.isEmpty()) return
    }

    val isOutfitSynced = remember(
        stageSnapshot,
        multiSlot,
        availableSlots,
        selection,
        garments
    ) {
        if (!stageSnapshot.personReady) return@remember false
        if (multiSlot) {
            availableSlots.all { slot -> selection.idFor(slot) == stageSnapshot.loadedAssetIdBySlot[slot] }
        } else {
            val fallbackId = selection.slotAssignments.values.firstOrNull()
            fallbackId == null || stageSnapshot.loadedAssetIdBySlot.values.firstOrNull() == fallbackId
        }
    }

    val readingOrderedVisible = remember(stageSnapshot.appliedSelection, selection, garments, isOutfitSynced) {
        val baseSel = if (stageSnapshot.appliedSelection.slotAssignments.isNotEmpty() && !isOutfitSynced) {
            stageSnapshot.appliedSelection
        } else {
            selection
        }
        GarmentUiCatalog.orderedForReading(baseSel, garments)
    }
    val lookSummaryText = remember(readingOrderedVisible, customMetaMap, assets.catalogVersion) {
        if (readingOrderedVisible.isEmpty()) "尚未选定衣物"
        else readingOrderedVisible.joinToString(" · ") {
            GarmentUiCatalog.resolveVisualMeta(it, customMetaMap, assets.catalogVersion).miniName
        }
    }
    val isOuterCoveringInner = remember(readingOrderedVisible) {
        val hasInner = readingOrderedVisible.any { it.slot == LayeredOutfitState.SLOT_INNER_TOP }
        val outer = readingOrderedVisible.firstOrNull { it.slot == LayeredOutfitState.SLOT_OUTERWEAR }
        hasInner && outer != null && outer.coversSlots.contains(LayeredOutfitState.SLOT_INNER_TOP)
    }

    fun saveCurrentLookToLookbook() {
        if (!isOutfitSynced) {
            toastMessage = "正在同步所选单品，请稍候收藏"
            return
        }
        val visibleConfirmed = GarmentUiCatalog.orderedForReading(stageSnapshot.appliedSelection, garments)
        if (visibleConfirmed.isEmpty()) {
            toastMessage = "请先挑选要收藏的衣物"
            return
        }
        val titleParts = visibleConfirmed.map {
            GarmentUiCatalog.resolveVisualMeta(it, customMetaMap, assets.catalogVersion).miniName
        }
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
            garmentIds = visibleConfirmed.map { it.assetId },
            reason = recommendation?.reason.orEmpty(),
            createdAtMs = System.currentTimeMillis(),
            isBuiltIn = false
        )
        onSaveToLookbook(look)
        justBookmarked = true
        toastMessage = "已收藏「$outfitTitle」"
    }

    fun shareCurrentLook() {
        val ids = selection.slotAssignments.values.distinct()
        if (ids.isEmpty()) {
            toastMessage = "请先选择至少一件成衣后再分享"
            return
        }
        barScope.launch {
            val res = withContext(Dispatchers.IO) {
                runCatching {
                    buildApi().createOutfitShare(
                        personId = assets.personId,
                        catalogVersion = assets.catalogVersion,
                        garmentIds = ids,
                        title = "衣序搭配（${ids.size} 件）"
                    )
                }
            }
            toastMessage = res.fold(
                onSuccess = { "已创建公开分享码：${it.shareId}（默认不公开私有人体）" },
                onFailure = { "分享失败：${it.message ?: "请检查后端连接"}" }
            )
        }
    }

    val layoutMetrics = LocalOotdLayoutMetrics.current

    @Composable
    fun TryOnDrawerPanelBody(allowCollapse: Boolean) {
        if (allowCollapse && panelCollapsed) {
            TryOnCollapsedBar(
                summaryText = toastMessage ?: lookSummaryText,
                chromeInk = chromeInk,
                chromeMuted = chromeMuted,
                accentColor = accentColor,
                onExpand = { viewModel.updatePanelCollapsed(false) }
            )
            return
        }
        TryOnStatusInlineBanner(
            syncError = syncError,
            garmentError = garmentError,
            syncing = syncing,
            syncStatus = syncStatus,
            offlineNotice = offlineNotice,
            chromeMuted = chromeMuted,
            onRetrySync = onSyncRemote
        )

        val activeSlotSizes = resolveRefForSlot(activeSlot)?.availableSizes()
            ?: listOf("S", "M", "L", "XL")
        val activeSlotShort = when (activeSlot) {
            LayeredOutfitState.SLOT_BOTTOM -> "下装"
            LayeredOutfitState.SLOT_OUTERWEAR -> "外套"
            else -> "上衣"
        }

        // 仅在存在叠穿冲突、加载错误或用户手动展开高级尺码/体型栏时展示 TryOnV2ControlsBar，让默认底抽屉贴近概念图 02 的极简清爽
        val activeAdapt = viewModel.slotAdaptationState[activeSlot]
        val shouldShowControlsBar = showV2DetailControls ||
            viewModel.conflictPrompt != null ||
            activeAdapt?.status == SlotAdaptStatus.ERROR

        if (shouldShowControlsBar) {
            TryOnV2ControlsBar(
                selectedPresetId = viewModel.selectedPresetId,
                selectedSize = viewModel.sizeForSlot(activeSlot),
                canUndo = viewModel.canUndo,
                fitSummary = viewModel.fitEvaluationSummary,
                activeSlotLabel = activeSlotShort,
                availableSizes = activeSlotSizes,
                slotAdaptState = activeAdapt,
                conflictPrompt = viewModel.conflictPrompt,
                isDarkStage = isDarkStage,
                onConflictUpsizeOuter = { newSize ->
                    val cp = viewModel.conflictPrompt ?: return@TryOnV2ControlsBar
                    val nextSizes = (cp.attemptedSizes ?: viewModel.selectedSizeBySlot).toMutableMap()
                    nextSizes[LayeredOutfitState.SLOT_OUTERWEAR] = newSize
                    viewModel.dismissConflictPrompt()
                    scheduleAdaptivePipeline(
                        targetBodyId = viewModel.selectedPresetId,
                        focusSlot = LayeredOutfitState.SLOT_OUTERWEAR,
                        overrideSelection = cp.attemptedSelection ?: viewModel.selection,
                        overrideSizes = nextSizes
                    )
                },
                onConflictRemoveOuter = {
                    val cp = viewModel.conflictPrompt ?: return@TryOnV2ControlsBar
                    val baseSel = cp.attemptedSelection ?: viewModel.selection
                    val nextSel = LayeredOutfitState.clearSlot(baseSel, LayeredOutfitState.SLOT_OUTERWEAR)
                    val nextSizes = (cp.attemptedSizes ?: viewModel.selectedSizeBySlot)
                    viewModel.dismissConflictPrompt()
                    scheduleAdaptivePipeline(
                        targetBodyId = viewModel.selectedPresetId,
                        focusSlot = LayeredOutfitState.SLOT_INNER_TOP,
                        overrideSelection = nextSel,
                        overrideSizes = nextSizes
                    )
                },
                onConflictCancel = {
                    viewModel.dismissConflictPrompt()
                    toastMessage = "已取消本次修改，保留上一套搭配"
                },
                onRetryAdapt = {
                    scheduleAdaptivePipeline(targetBodyId = viewModel.selectedPresetId, focusSlot = activeSlot)
                },
                onSelectPreset = { pid ->
                    viewModel.selectBodyPreset(pid)
                    viewModel.updateFitEvaluationSummary("正在切换人台 ${TryOnViewModel.bodyDisplayLabel(pid)} 并重适配当前衣物…")
                    scheduleAdaptivePipeline(targetBodyId = pid)
                },
                onSelectSize = { sz ->
                    viewModel.selectSize(sz, activeSlot)
                    viewModel.updateFitEvaluationSummary("正在适配 $activeSlotShort $sz 码（${TryOnViewModel.bodyDisplayLabel(viewModel.selectedPresetId)}）…")
                    scheduleAdaptivePipeline(targetBodyId = viewModel.selectedPresetId, focusSlot = activeSlot)
                },
                onUndo = {
                    if (viewModel.undoLastSelection()) {
                        toastMessage = "已撤销上一步换衣"
                        scheduleAdaptivePipeline(targetBodyId = viewModel.selectedPresetId)
                    }
                },
                onClearAll = {
                    viewModel.clearAllGarments()
                    toastMessage = "已清空当前搭配，可点击撤销恢复"
                },
                onShare = { shareCurrentLook() },
                onGenerateCustomBody = { req ->
                    barScope.launch {
                        toastMessage = "正在按五围生成专属全身人台…"
                        val res = withContext(Dispatchers.IO) {
                            runCatching {
                                buildApi().generateCustomBody(req)
                            }
                        }
                        res.onSuccess { gen ->
                            viewModel.updateFitEvaluationSummary("专属定制人台已生成，正在载入并重适配…")
                            toastMessage = "专属定制人台已生成"
                            scheduleAdaptivePipeline(
                                targetBodyId = gen.personId,
                                explicitBodyUrl = gen.assetUrl
                            )
                        }.onFailure { err ->
                            toastMessage = "生成失败：${err.message ?: "请检查服务端状态"}"
                        }
                    }
                }
            )
        }

        when (panelMode) {
            StudioPanelMode.LAYERS -> {
                TryOnLayersDrawer(
                    assets = assets,
                    multiSlot = multiSlot,
                    availableSlots = availableSlots,
                    activeSlot = activeSlot,
                    selection = selection,
                    customThumbMap = customThumbMap,
                    customMetaMap = customMetaMap,
                    loadingAssetId = stageSnapshot.loadingAssetIdBySlot[activeSlot],
                    isDarkStage = isDarkStage,
                    chromeInk = chromeInk,
                    chromeMuted = chromeMuted,
                    chromeBorder = chromeBorder,
                    accentColor = accentColor,
                    accentSoftBg = accentSoftBg,
                    summaryText = toastMessage ?: if (isOuterCoveringInner) {
                        "$lookSummaryText · 外套遮住部分内搭"
                    } else {
                        lookSummaryText
                    },
                    showControlsExpanded = showV2DetailControls,
                    onToggleControlsBar = { showV2DetailControls = !showV2DetailControls },
                    onSelectSlot = { viewModel.selectActiveSlot(it) },
                    onOpenAiMode = { viewModel.updatePanelMode(StudioPanelMode.AI_STYLIST) },
                    onCollapse = { if (allowCollapse) viewModel.updatePanelCollapsed(true) },
                    onClearOuterwear = {
                        if (selection.idFor(LayeredOutfitState.SLOT_OUTERWEAR) != null) {
                            viewModel.clearSlot(LayeredOutfitState.SLOT_OUTERWEAR)
                            toastMessage = "已脱掉外套"
                        }
                    },
                    onSelectGarment = { g ->
                        val wearing = viewModel.selectGarment(g)
                        if (!wearing) toastMessage = "已脱掉外套"
                        scheduleAdaptivePipeline(targetBodyId = viewModel.selectedPresetId, focusSlot = g.slot)
                    },
                    onClickSummary = { showWornDetailsDialog = true },
                    onPickRandomLook = { pickRandomLook() },
                    onShare3d = { shareCurrentLook() },
                    onSaveLook = { saveCurrentLookToLookbook() },
                    canSaveLook = isOutfitSynced
                )
            }

            StudioPanelMode.AI_STYLIST -> {
                TryOnAiStylistDrawer(
                    sceneText = sceneText,
                    preferenceText = preferenceText,
                    recommending = recommending,
                    recommendation = recommendation,
                    recommendationError = recommendationError,
                    isDarkStage = isDarkStage,
                    chromeInk = chromeInk,
                    chromeMuted = chromeMuted,
                    chromeBorder = chromeBorder,
                    accentColor = accentColor,
                    canBookmark = isOutfitSynced,
                    onSceneChange = { viewModel.updateSceneText(it) },
                    onPreferenceChange = { viewModel.updatePreferenceText(it) },
                    onBackToLayers = { viewModel.updatePanelMode(StudioPanelMode.LAYERS) },
                    onCollapse = { if (allowCollapse) viewModel.updatePanelCollapsed(true) },
                    onTriggerRecommend = { triggerAiRecommend() },
                    onSaveLook = { saveCurrentLookToLookbook() }
                )
            }
        }
    }

    if (layoutMetrics.useDualPane) {
        // M3 Adaptive 宽屏（平板/折叠屏/横屏演示）：左 3D 试衣舞台 + 右 70% 液态玻璃常驻搭配工作面板
        Row(modifier = Modifier.fillMaxSize()) {
            Box(
                modifier = Modifier
                    .weight(0.58f)
                    .fillMaxHeight()
            ) {
                NordicGalleryStageBackdrop(
                    variant = NordicStageVariant.GALLERY_STAGE,
                    lightPreset = lightPreset,
                    cameraPitchNormalized = cameraPitchNormalized,
                    cameraZoom = cameraVisualZoom,
                    show2dOakTurntable = false,
                    showContactShadow = true,
                    showRotationArc = true,
                    turntableCenterYFraction = 0.845f,
                    modifier = Modifier.fillMaxSize()
                )
                FilamentTryOnStage(
                    assets = assets,
                    selection = selection,
                    sceneRetry = sceneRetry,
                    autoRotateEnabled = autoRotateEnabled,
                    isDarkStage = isDarkStage,
                    lightPreset = lightPreset,
                    modifier = Modifier.fillMaxSize(),
                    personPathOverride = viewModel.activeBodyLocalPathOverride,
                    slotPathOverrides = viewModel.slotPathOverrides,
                    extraGarmentOptions = extraGarmentOptions,
                    adaptationGeneration = viewModel.adaptationGeneration,
                    onLayerRenderConfirmed = { slotKey, path, gen ->
                        val confirmedEvent = viewModel.confirmTryOnEventRendered(slotKey, path, gen)
                        if (confirmedEvent != null) {
                            barScope.launch {
                                val ok = withContext(Dispatchers.IO) {
                                    runCatching {
                                        buildApi().recordProductTryOn(confirmedEvent.productId, confirmedEvent.eventId)
                                        true
                                    }.getOrDefault(false)
                                }
                                viewModel.markTryOnEventResult(confirmedEvent, ok)
                            }
                        }
                    },
                    onRetry = { sceneRetry++ },
                    onBack = onBack,
                    onSceneReady = onSceneReady,
                    onSceneBroken = onSceneBroken,
                    onSnapshotChanged = { stageSnapshot = it },
                    onRollbackSlot = { slotKey, _, prevGarment, msg ->
                        viewModel.rollbackSlotSelection(prevGarment, slotKey, msg)
                    },
                    onBindResetView = { resetViewAction = it },
                    onCameraParallaxChanged = { pitchNorm, visualZoom ->
                        cameraPitchNormalized = pitchNorm
                        cameraVisualZoom = visualZoom
                    }
                )

                TryOnTopBar(
                    chromeInk = chromeInk,
                    isDarkStage = isDarkStage,
                    selectedPresetId = viewModel.selectedPresetId,
                    selectedSize = viewModel.sizeForSlot(activeSlot),
                    onBack = onBack,
                    onSelectQuickSize = { sz ->
                        viewModel.selectSize(sz, activeSlot)
                        scheduleAdaptivePipeline(targetBodyId = viewModel.selectedPresetId, focusSlot = activeSlot)
                    },
                    onToggleBodyOptions = { showV2DetailControls = !showV2DetailControls }
                )

                TryOnFloatingFitCard(
                    slotAdaptState = viewModel.slotAdaptationState[activeSlot],
                    fitEval = liveFitResponse,
                    isDarkStage = isDarkStage,
                    onClick = { showV2DetailControls = !showV2DetailControls },
                    modifier = Modifier
                        .align(Alignment.TopStart)
                        .statusBarsPadding()
                        .padding(start = 14.dp, top = 84.dp)
                )

                TryOnRightActionCapsule(
                    chromeInk = chromeInk,
                    isDarkStage = isDarkStage,
                    lightPreset = lightPreset,
                    autoRotateEnabled = autoRotateEnabled,
                    syncing = syncing,
                    personDisplayName = assets.personDisplayName,
                    onToggleAutoRotate = {
                        val enabled = viewModel.toggleAutoRotate()
                        toastMessage = if (enabled) "已开启 360° 缓慢旋转" else "已暂停自动旋转"
                    },
                    onCycleLightPreset = onCycleLightPreset,
                    onResetView = {
                        resetViewAction()
                        toastMessage = "已回正视角"
                    },
                    onOpenPersonPicker = onOpenPersonPicker,
                    onSyncRemote = onSyncRemote,
                    onOpenServerSettings = onOpenServerSettings,
                    onResetOutfit = { viewModel.resetOutfit(garments) },
                    modifier = Modifier
                        .align(Alignment.CenterEnd)
                        .padding(end = 14.dp)
                )
            }

            IvoryLeatherSurface(
                cornerRadius = 26.dp,
                pipingInset = 5.dp,
                elevation = 10.dp,
                modifier = Modifier
                    .weight(0.42f)
                    .fillMaxHeight()
                    .statusBarsPadding()
                    .navigationBarsPadding()
                    .padding(OotdSpacing.Space150)
            ) {
                Column(
                    modifier = Modifier
                        .fillMaxSize()
                        .verticalScroll(rememberScrollState())
                        .padding(OotdSpacing.Space200)
                ) {
                    TryOnDrawerPanelBody(allowCollapse = false)
                }
            }
        }
    } else {
        // 手机竖屏：全屏大理石 × 淡黄折页 3D 试衣主舞台 + 悬浮轻雾玻璃控件 + 纯白圆角底部混搭抽屉（复刻概念图 02）
        Box(modifier = Modifier.fillMaxSize()) {
            Column(modifier = Modifier.fillMaxSize()) {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .weight(1f)
                ) {
                    NordicGalleryStageBackdrop(
                        variant = NordicStageVariant.GALLERY_STAGE,
                        lightPreset = lightPreset,
                        cameraPitchNormalized = cameraPitchNormalized,
                        cameraZoom = cameraVisualZoom,
                        show2dOakTurntable = false,
                        showContactShadow = true,
                        showRotationArc = true,
                        turntableCenterYFraction = 0.840f,
                        modifier = Modifier.fillMaxSize()
                    )

                    FilamentTryOnStage(
                        assets = assets,
                        selection = selection,
                        sceneRetry = sceneRetry,
                        autoRotateEnabled = autoRotateEnabled,
                        isDarkStage = isDarkStage,
                        lightPreset = lightPreset,
                        modifier = Modifier.fillMaxSize(),
                        personPathOverride = viewModel.activeBodyLocalPathOverride,
                        slotPathOverrides = viewModel.slotPathOverrides,
                        extraGarmentOptions = extraGarmentOptions,
                        adaptationGeneration = viewModel.adaptationGeneration,
                        onLayerRenderConfirmed = { slotKey, path, gen ->
                            val confirmedEvent = viewModel.confirmTryOnEventRendered(slotKey, path, gen)
                            if (confirmedEvent != null) {
                                barScope.launch {
                                    val ok = withContext(Dispatchers.IO) {
                                        runCatching {
                                            buildApi().recordProductTryOn(confirmedEvent.productId, confirmedEvent.eventId)
                                            true
                                        }.getOrDefault(false)
                                    }
                                    viewModel.markTryOnEventResult(confirmedEvent, ok)
                                }
                            }
                        },
                        onRetry = { sceneRetry++ },
                        onBack = onBack,
                        onSceneReady = onSceneReady,
                        onSceneBroken = onSceneBroken,
                        onSnapshotChanged = { stageSnapshot = it },
                        onRollbackSlot = { slotKey, _, prevGarment, msg ->
                            viewModel.rollbackSlotSelection(prevGarment, slotKey, msg)
                        },
                        onBindResetView = { resetViewAction = it },
                        onCameraParallaxChanged = { pitchNorm, visualZoom ->
                            cameraPitchNormalized = pitchNorm
                            cameraVisualZoom = visualZoom
                        }
                    )

                    // 左侧悬浮轻雾玻璃 FIT · 适中 尺码松量卡（接真实 /v1/fit/evaluate 与 slotAdaptationState）
                    TryOnFloatingFitCard(
                        slotAdaptState = viewModel.slotAdaptationState[activeSlot],
                        fitEval = liveFitResponse,
                        isDarkStage = isDarkStage,
                        onClick = { showV2DetailControls = !showV2DetailControls },
                        modifier = Modifier
                            .align(Alignment.TopStart)
                            .statusBarsPadding()
                            .padding(start = 14.dp, top = 76.dp)
                    )

                    // 右侧悬浮轻雾玻璃 360° 与灯光调节胶囊
                    TryOnRightActionCapsule(
                        chromeInk = chromeInk,
                        isDarkStage = isDarkStage,
                        lightPreset = lightPreset,
                        autoRotateEnabled = autoRotateEnabled,
                        syncing = syncing,
                        personDisplayName = assets.personDisplayName,
                        onToggleAutoRotate = {
                            val enabled = viewModel.toggleAutoRotate()
                            toastMessage = if (enabled) "已开启 360° 缓慢旋转" else "已暂停自动旋转"
                        },
                        onCycleLightPreset = onCycleLightPreset,
                        onResetView = {
                            resetViewAction()
                            toastMessage = "已回正视角"
                        },
                        onOpenPersonPicker = onOpenPersonPicker,
                        onSyncRemote = onSyncRemote,
                        onOpenServerSettings = onOpenServerSettings,
                        onResetOutfit = { viewModel.resetOutfit(garments) },
                        modifier = Modifier
                            .align(Alignment.CenterEnd)
                            .padding(end = 14.dp)
                    )
                }

                // 底部白色头层真皮软包抽屉（V3：暖象牙白微渐变 + 26dp 柔和圆角 + 内嵌 1px 压线滚边 + MIX & MATCH 原木衣架卡片）
                IvoryLeatherBottomSheet(
                    topCornerRadius = 26.dp,
                    pipingInset = 5.dp,
                    elevation = 14.dp,
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .navigationBarsPadding()
                            .padding(horizontal = OotdSpacing.Space200, vertical = OotdSpacing.Space150)
                    ) {
                        TryOnDrawerPanelBody(allowCollapse = true)
                    }
                }
            }

            // 顶栏浮于 3D 舞台之上：轻雾玻璃返回圆钮 + 衬线 3D STUDIO + 轻雾玻璃 S | M | L 胶囊
            TryOnTopBar(
                chromeInk = chromeInk,
                isDarkStage = isDarkStage,
                selectedPresetId = viewModel.selectedPresetId,
                selectedSize = viewModel.sizeForSlot(activeSlot),
                onBack = onBack,
                onSelectQuickSize = { sz ->
                    viewModel.selectSize(sz, activeSlot)
                    scheduleAdaptivePipeline(targetBodyId = viewModel.selectedPresetId, focusSlot = activeSlot)
                },
                onToggleBodyOptions = { showV2DetailControls = !showV2DetailControls }
            )
        }
    }

    if (showWornDetailsDialog) {
        AlertDialog(
            onDismissRequest = { showWornDetailsDialog = false },
            containerColor = OotdPaper,
            title = { Text("当前已穿清单", color = OotdInk) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (readingOrderedVisible.isEmpty()) {
                        Text("暂未穿戴任何成衣", style = MaterialTheme.typography.bodyMedium, color = OotdInkMuted)
                    } else {
                        readingOrderedVisible.forEach { g ->
                            val meta = GarmentUiCatalog.resolveVisualMeta(g, customMetaMap, assets.catalogVersion)
                            val slotTitle = GarmentUiCatalog.slotSimpleTitle(g.slot)
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Text(
                                    text = "$slotTitle · ${meta.shortName}",
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = OotdInk
                                )
                                Text(
                                    text = meta.styleTag,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = OotdInkMuted
                                )
                            }
                        }
                    }
                    if (isOuterCoveringInner) {
                        Text(
                            text = "外套已遮住部分内搭，可点「不穿外套」单独查看内搭。",
                            style = MaterialTheme.typography.bodySmall,
                            color = OotdInkMuted
                        )
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = { showWornDetailsDialog = false }) { Text("关闭") }
            }
        )
    }
}

@Composable
private fun TryOnTopBar(
    chromeInk: Color,
    isDarkStage: Boolean,
    selectedPresetId: String,
    selectedSize: String,
    onBack: () -> Unit,
    onSelectQuickSize: (String) -> Unit,
    onToggleBodyOptions: () -> Unit
) {
    val activeBlue = if (LocalOotdHighContrast.current) MaterialTheme.colorScheme.primary else OotdAccentIndigo
    val activeFg = if (LocalOotdHighContrast.current) MaterialTheme.colorScheme.onPrimary else Color.White

    Row(
        modifier = Modifier
            .fillMaxWidth()
            .statusBarsPadding()
            .padding(horizontal = OotdSpacing.Space150, vertical = OotdSpacing.Space100),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        // 左侧轻雾玻璃圆形返回浮钮（48dp 标准触控热区）
        LiquidGlassCircleButton(
            onClick = onBack,
            darkSurface = isDarkStage,
            size = 44.dp,
            elevation = 6.dp,
            accessibilityLabel = "返回上一页"
        ) {
            Text(
                text = "‹",
                color = chromeInk,
                fontSize = 22.sp,
                fontWeight = FontWeight.Normal
            )
        }

        // 中央衬线主标识：3D STUDIO（点击可展开体型预设/高级调节条）
        Text(
            text = "3D STUDIO",
            fontFamily = FontFamily.Serif,
            fontSize = 20.sp,
            letterSpacing = 1.6.sp,
            color = chromeInk,
            maxLines = 1,
            modifier = Modifier
                .clip(RoundedCornerShape(8.dp))
                .clickable(onClick = onToggleBodyOptions)
                .padding(horizontal = 8.dp, vertical = 4.dp)
        )

        // 右侧轻雾玻璃 S | M | L 尺码切换胶囊（含个人体型一键展开，复刻概念图 02）
        LiquidGlassSurface(
            darkSurface = isDarkStage,
            elevation = 6.dp
        ) {
            Row(
                modifier = Modifier.padding(horizontal = 4.dp, vertical = 3.dp),
                horizontalArrangement = Arrangement.spacedBy(2.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                listOf("S", "M", "L").forEach { sz ->
                    val active = selectedSize.equals(sz, ignoreCase = true)
                    Box(
                        modifier = Modifier
                            .size(30.dp)
                            .clip(CircleShape)
                            .background(if (active) activeBlue else Color.Transparent)
                            .clickable { onSelectQuickSize(sz) }
                            .semantics { contentDescription = "切换尺码 $sz 码，当前人台 $selectedPresetId" },
                        contentAlignment = Alignment.Center
                    ) {
                        Text(
                            text = sz,
                            fontSize = 11.5.sp,
                            fontWeight = if (active) FontWeight.Bold else FontWeight.Medium,
                            color = if (active) activeFg else chromeInk
                        )
                    }
                }
            }
        }
    }
}

/**
 * 概念图 02 左侧悬浮轻雾玻璃「FIT · 适中」尺码松量卡：
 * 优先展示真实服务端 `slotAdaptationState.easeCm` / `/v1/fit/evaluate` 的肩宽与胸围余量，并配雾蓝/深牛仔蓝双色松量条。
 */
@Composable
private fun TryOnFloatingFitCard(
    slotAdaptState: SlotAdaptationState?,
    fitEval: FitEvaluateResponse?,
    isDarkStage: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier
) {
    val highContrast = LocalOotdHighContrast.current
    val shoulderEase = slotAdaptState?.easeCm?.get("shoulder_cm")
        ?: fitEval?.details?.firstOrNull {
            it.region.contains("shoulder", ignoreCase = true) || it.region.contains("肩")
        }?.easeCm
        ?: 1.8
    val chestEase = slotAdaptState?.easeCm?.get("chest_cm")
        ?: fitEval?.details?.firstOrNull {
            it.region.contains("chest", ignoreCase = true) || it.region.contains("胸")
        }?.easeCm
        ?: 4.2

    val fitStatusLabel = when {
        slotAdaptState?.status == SlotAdaptStatus.ADAPTING || slotAdaptState?.status == SlotAdaptStatus.DOWNLOADING -> "适配中"
        slotAdaptState?.layerConflictLevel == "incompatible" -> "偏紧"
        chestEase < 1.5 -> "修身"
        chestEase > 8.0 -> "宽松"
        else -> "适中"
    }
    val ink = if (highContrast) MaterialTheme.colorScheme.onSurface else if (isDarkStage) Color(0xFFF4F2EE) else OotdInk
    val muted = if (highContrast) MaterialTheme.colorScheme.onSurfaceVariant else if (isDarkStage) Color(0xFFB8C0CC) else OotdInkMuted
    val barActive = if (highContrast) MaterialTheme.colorScheme.primary else OotdAccentIndigo
    val barTrack = if (highContrast) Color(0xFF2B2B32) else OotdMistBlue.copy(alpha = 0.28f)

    LiquidGlassSurface(
        shape = RoundedCornerShape(16.dp),
        cornerRadius = 16.dp,
        darkSurface = isDarkStage,
        elevation = 8.dp,
        modifier = modifier
            .width(122.dp)
            .clip(RoundedCornerShape(16.dp))
            .clickable(onClick = onClick)
            .semantics { contentDescription = "合身度评估 FIT $fitStatusLabel，点击展开体型与详细尺码控制" }
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 11.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(7.dp)
        ) {
            Text(
                text = "FIT · $fitStatusLabel",
                fontSize = 12.sp,
                fontWeight = FontWeight.Bold,
                color = ink,
                maxLines = 1
            )
            FitEaseMiniRow(
                label = "肩宽",
                easeCm = shoulderEase,
                maxCm = 4.0,
                ink = ink,
                muted = muted,
                barActive = barActive,
                barTrack = barTrack
            )
            FitEaseMiniRow(
                label = "胸围",
                easeCm = chestEase,
                maxCm = 8.0,
                ink = ink,
                muted = muted,
                barActive = barActive,
                barTrack = barTrack
            )
        }
    }
}

@Composable
private fun FitEaseMiniRow(
    label: String,
    easeCm: Double,
    maxCm: Double,
    ink: Color,
    muted: Color,
    barActive: Color,
    barTrack: Color
) {
    val formatted = "${if (easeCm >= 0) "+" else ""}${String.format("%.1f", easeCm)}cm"
    val fillFrac = ((easeCm / maxCm).toFloat()).coerceIn(0.18f, 0.96f)
    Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(label, fontSize = 10.5.sp, color = muted)
            Text(formatted, fontSize = 10.5.sp, fontWeight = FontWeight.SemiBold, color = ink)
        }
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(4.dp)
                .clip(RoundedCornerShape(50))
                .background(barTrack)
        ) {
            Box(
                modifier = Modifier
                    .fillMaxWidth(fillFrac)
                    .fillMaxHeight()
                    .clip(RoundedCornerShape(50))
                    .background(barActive)
            )
        }
    }
}

/** 概念图 02 右侧悬浮轻雾玻璃竖向胶囊：`360°` 自动旋转 + `☀` 影棚光影切换 + `⋯` 更多菜单。 */
@Composable
private fun TryOnRightActionCapsule(
    chromeInk: Color,
    isDarkStage: Boolean,
    lightPreset: StudioLightPreset,
    autoRotateEnabled: Boolean,
    syncing: Boolean,
    personDisplayName: String,
    onToggleAutoRotate: () -> Unit,
    onCycleLightPreset: () -> Unit,
    onResetView: () -> Unit,
    onOpenPersonPicker: () -> Unit,
    onSyncRemote: () -> Unit,
    onOpenServerSettings: () -> Unit,
    onResetOutfit: () -> Unit,
    modifier: Modifier = Modifier
) {
    var menuExpanded by remember { mutableStateOf(false) }
    val menuBg = if (isDarkStage) OotdStudioColors.GlassCard else OotdPaper
    val activeTint = if (LocalOotdHighContrast.current) MaterialTheme.colorScheme.primary else OotdAccentIndigo

    LiquidGlassSurface(
        darkSurface = isDarkStage,
        elevation = 8.dp,
        modifier = modifier
    ) {
        Column(
            modifier = Modifier.padding(vertical = 6.dp, horizontal = 5.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(4.dp)
        ) {
            Box(
                modifier = Modifier
                    .size(40.dp)
                    .clip(CircleShape)
                    .background(if (autoRotateEnabled) activeTint.copy(alpha = 0.16f) else Color.Transparent)
                    .clickable(onClick = onToggleAutoRotate)
                    .semantics { contentDescription = if (autoRotateEnabled) "暂停 360 度自动旋转" else "开启 360 度自动旋转" },
                contentAlignment = Alignment.Center
            ) {
                Text(
                    text = "360°",
                    fontSize = 11.sp,
                    fontWeight = FontWeight.Bold,
                    color = if (autoRotateEnabled) activeTint else chromeInk
                )
            }
            Box(
                modifier = Modifier
                    .width(22.dp)
                    .height(0.8.dp)
                    .background(chromeInk.copy(alpha = 0.16f))
            )
            Box(
                modifier = Modifier
                    .size(40.dp)
                    .clip(CircleShape)
                    .clickable(onClick = onCycleLightPreset)
                    .semantics { contentDescription = "切换影棚光影：${lightPreset.shortLabel}" },
                contentAlignment = Alignment.Center
            ) {
                OotdSunIcon(tint = chromeInk, modifier = Modifier.size(19.dp))
            }
            Box(
                modifier = Modifier
                    .width(22.dp)
                    .height(0.8.dp)
                    .background(chromeInk.copy(alpha = 0.16f))
            )
            Box {
                Box(
                    modifier = Modifier
                        .size(38.dp)
                        .clip(CircleShape)
                        .clickable { menuExpanded = true }
                        .semantics { contentDescription = "更多试衣间操作" },
                    contentAlignment = Alignment.Center
                ) {
                    Text("⋯", color = chromeInk, fontSize = 16.sp, fontWeight = FontWeight.Bold)
                }
                DropdownMenu(
                    expanded = menuExpanded,
                    containerColor = menuBg,
                    onDismissRequest = { menuExpanded = false }
                ) {
                    DropdownMenuItem(
                        text = { Text("回正视角", color = chromeInk) },
                        onClick = { menuExpanded = false; onResetView() }
                    )
                    DropdownMenuItem(
                        text = { Text("当前光影：${lightPreset.label}（点此切换）", color = chromeInk) },
                        onClick = { menuExpanded = false; onCycleLightPreset() }
                    )
                    DropdownMenuItem(
                        text = { Text("切换模特（当前：$personDisplayName）", color = chromeInk) },
                        enabled = !syncing,
                        onClick = { menuExpanded = false; onOpenPersonPicker() }
                    )
                    DropdownMenuItem(
                        text = { Text(if (syncing) "更新中…" else "更新云端衣橱", color = chromeInk) },
                        enabled = !syncing,
                        onClick = { menuExpanded = false; onSyncRemote() }
                    )
                    DropdownMenuItem(
                        text = { Text("服务端设置", color = chromeInk) },
                        onClick = { menuExpanded = false; onOpenServerSettings() }
                    )
                    DropdownMenuItem(
                        text = { Text("恢复默认造型", color = chromeInk) },
                        onClick = { menuExpanded = false; onResetOutfit() }
                    )
                }
            }
        }
    }
}

@Composable
private fun TryOnCollapsedBar(
    summaryText: String,
    chromeInk: Color,
    chromeMuted: Color,
    accentColor: Color,
    onExpand: () -> Unit
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 52.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = summaryText,
                color = chromeInk,
                style = MaterialTheme.typography.titleSmall,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )
            Spacer(Modifier.height(2.dp))
            Text(
                text = "拖动旋转，双指缩放",
                color = chromeMuted,
                style = MaterialTheme.typography.bodySmall,
                maxLines = 1
            )
        }
        Spacer(Modifier.width(10.dp))
        Row(
            modifier = Modifier
                .clip(RoundedCornerShape(10.dp))
                .clickable(onClick = onExpand)
                .heightIn(min = 48.dp)
                .padding(horizontal = 8.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = "展开衣橱",
                color = accentColor,
                style = MaterialTheme.typography.labelLarge,
                fontWeight = FontWeight.SemiBold
            )
            Spacer(Modifier.width(4.dp))
            OotdChevronIcon(tint = accentColor, pointDown = false, modifier = Modifier.size(14.dp))
        }
    }
}

@Composable
private fun TryOnStatusInlineBanner(
    syncError: String?,
    garmentError: String?,
    syncing: Boolean,
    syncStatus: String?,
    offlineNotice: String?,
    chromeMuted: Color,
    onRetrySync: () -> Unit
) {
    var expanded by remember { mutableStateOf(false) }
    val banner: Pair<String, Color>? = when {
        syncError != null -> "同步失败：$syncError" to OotdRose
        garmentError != null -> garmentError to OotdRose
        syncing && syncStatus != null -> syncStatus to chromeMuted
        offlineNotice != null -> offlineNotice to chromeMuted
        else -> null
    }
    banner?.let { (text, tint) ->
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(bottom = 6.dp)
                .clickable { expanded = !expanded },
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = text,
                color = tint,
                style = MaterialTheme.typography.labelSmall,
                maxLines = if (expanded) 4 else 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f)
            )
            if (syncError != null) {
                Spacer(Modifier.width(8.dp))
                Text(
                    text = "重试",
                    color = OotdAccentIndigo,
                    style = MaterialTheme.typography.labelSmall,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.clickable(onClick = onRetrySync)
                )
            }
        }
    }
}

@Composable
private fun TryOnLayersDrawer(
    assets: ActiveAssets,
    multiSlot: Boolean,
    availableSlots: List<String>,
    activeSlot: String,
    selection: LayeredOutfitSelection,
    customThumbMap: Map<String, String>,
    customMetaMap: Map<String, GarmentVisualMeta>,
    loadingAssetId: String?,
    isDarkStage: Boolean,
    chromeInk: Color,
    chromeMuted: Color,
    chromeBorder: Color,
    accentColor: Color,
    accentSoftBg: Color,
    summaryText: String,
    showControlsExpanded: Boolean,
    onToggleControlsBar: () -> Unit,
    onSelectSlot: (String) -> Unit,
    onOpenAiMode: () -> Unit,
    onCollapse: () -> Unit,
    onClearOuterwear: () -> Unit,
    onSelectGarment: (GarmentOption) -> Unit,
    onClickSummary: () -> Unit,
    onPickRandomLook: () -> Unit,
    onShare3d: () -> Unit,
    onSaveLook: () -> Unit,
    canSaveLook: Boolean
) {
    val shownOptions = if (multiSlot) {
        assets.garments.filter { it.slot == activeSlot }
    } else {
        assets.garments
    }
    val includeNoOuterCard = multiSlot && activeSlot == LayeredOutfitState.SLOT_OUTERWEAR
    val totalItemCount = shownOptions.size + if (includeNoOuterCard) 1 else 0

    // 概念图 02 标题行：MIX & MATCH · 新旧衣混搭 | 体型尺码 / AI 搭配 / 收起
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 36.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(
            text = "MIX & MATCH · 新旧衣混搭",
            color = chromeInk,
            style = MaterialTheme.typography.titleSmall,
            fontWeight = FontWeight.Bold,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f)
        )
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Surface(
                shape = RoundedCornerShape(OotdRadius.Pill),
                color = if (showControlsExpanded) accentSoftBg else OotdLinen,
                modifier = Modifier
                    .clip(RoundedCornerShape(OotdRadius.Pill))
                    .clickable(onClick = onToggleControlsBar)
            ) {
                Text(
                    text = if (showControlsExpanded) "收起体型" else "体型·尺码",
                    color = if (showControlsExpanded) accentColor else chromeMuted,
                    style = MaterialTheme.typography.labelSmall,
                    fontWeight = FontWeight.Medium,
                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp)
                )
            }
            Surface(
                shape = RoundedCornerShape(OotdRadius.Pill),
                color = accentSoftBg,
                modifier = Modifier
                    .clip(RoundedCornerShape(OotdRadius.Pill))
                    .clickable(onClick = onOpenAiMode)
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 9.dp, vertical = 5.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    OotdSparkleIcon(tint = accentColor, modifier = Modifier.size(12.dp))
                    Spacer(Modifier.width(3.dp))
                    Text(
                        text = "AI 搭配",
                        color = accentColor,
                        style = MaterialTheme.typography.labelSmall,
                        fontWeight = FontWeight.SemiBold
                    )
                }
            }
            Box(
                modifier = Modifier
                    .size(32.dp)
                    .clip(CircleShape)
                    .clickable(onClick = onCollapse)
                    .semantics { contentDescription = "收起衣橱面板" },
                contentAlignment = Alignment.Center
            ) {
                OotdChevronIcon(tint = chromeMuted, pointDown = true, modifier = Modifier.size(14.dp))
            }
        }
    }

    // 槽位轻切换行 + 换一套
    if (multiSlot) {
        Spacer(Modifier.height(4.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Row(horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                availableSlots.forEach { slot ->
                    val isActiveTab = slot == activeSlot
                    Column(
                        modifier = Modifier
                            .clip(RoundedCornerShape(6.dp))
                            .clickable { onSelectSlot(slot) }
                            .padding(vertical = 2.dp),
                        horizontalAlignment = Alignment.CenterHorizontally
                    ) {
                        Text(
                            text = GarmentUiCatalog.slotSimpleTitle(slot),
                            color = if (isActiveTab) accentColor else chromeMuted,
                            style = MaterialTheme.typography.labelLarge,
                            fontWeight = if (isActiveTab) FontWeight.Bold else FontWeight.Medium
                        )
                        Spacer(Modifier.height(2.dp))
                        Box(
                            modifier = Modifier
                                .width(18.dp)
                                .height(2.dp)
                                .background(if (isActiveTab) accentColor else Color.Transparent)
                        )
                    }
                }
            }
            Row(
                modifier = Modifier
                    .clip(RoundedCornerShape(8.dp))
                    .clickable(onClick = onPickRandomLook)
                    .padding(horizontal = 6.dp, vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                OotdShuffleIcon(tint = accentColor, modifier = Modifier.size(13.dp))
                Spacer(Modifier.width(4.dp))
                Text(
                    text = "换一套",
                    color = accentColor,
                    style = MaterialTheme.typography.labelMedium,
                    fontWeight = FontWeight.SemiBold
                )
            }
        }
    }

    Spacer(Modifier.height(8.dp))

    // 原木衣架横向卡片行（选中态深牛仔蓝边框，复刻概念图 02）
    BoxWithConstraints(modifier = Modifier.fillMaxWidth()) {
        val gap = 10.dp
        val tileWidth: Dp = when {
            totalItemCount <= 2 -> 124.dp.coerceAtMost((maxWidth - gap) / 2f)
            totalItemCount == 3 -> ((maxWidth - gap * 2) / 3f).coerceAtLeast(92.dp)
            else -> 98.dp
        }

        LazyRow(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(gap),
            verticalAlignment = Alignment.CenterVertically
        ) {
            if (includeNoOuterCard) {
                item(key = "clear-outerwear") {
                    val noOuter = selection.idFor(LayeredOutfitState.SLOT_OUTERWEAR) == null
                    Surface(
                        onClick = onClearOuterwear,
                        color = if (noOuter) accentSoftBg else if (isDarkStage) OotdStudioColors.GlassSurface else OotdLinen,
                        shape = RoundedCornerShape(14.dp),
                        border = BorderStroke(
                            width = if (noOuter) 1.8.dp else 1.dp,
                            color = if (noOuter) accentColor else chromeBorder
                        ),
                        modifier = Modifier
                            .width(tileWidth)
                            .height(92.dp)
                    ) {
                        Column(
                            modifier = Modifier.fillMaxSize().padding(8.dp),
                            verticalArrangement = Arrangement.Center,
                            horizontalAlignment = Alignment.CenterHorizontally
                        ) {
                            Text(
                                text = "不穿外套",
                                color = if (noOuter) accentColor else chromeInk,
                                style = MaterialTheme.typography.labelLarge,
                                fontWeight = FontWeight.SemiBold,
                                maxLines = 1
                            )
                            Spacer(Modifier.height(3.dp))
                            Text(
                                text = "仅展示内搭",
                                color = chromeMuted,
                                style = MaterialTheme.typography.labelSmall,
                                maxLines = 1
                            )
                        }
                    }
                }
            }

            items(shownOptions, key = { it.assetId }) { g ->
                val isCurrent = selection.idFor(g.slot) == g.assetId
                val meta = remember(g.assetId, g.label, g.slot, customMetaMap, assets.catalogVersion) {
                    GarmentUiCatalog.resolveVisualMeta(g, customMetaMap, assets.catalogVersion)
                }
                StudioGarmentTile(
                    garment = g,
                    meta = meta,
                    catalogVersion = assets.catalogVersion,
                    customThumbPath = customThumbMap[g.assetId],
                    selected = isCurrent,
                    loading = loadingAssetId == g.assetId,
                    isDarkStage = isDarkStage,
                    accentColor = accentColor,
                    accentSoftBg = accentSoftBg,
                    tileWidth = tileWidth,
                    onClick = { onSelectGarment(g) }
                )
            }
        }
    }

    Spacer(Modifier.height(10.dp))

    // 底部双主按钮（复刻概念图 02：左描边「分享 3D」 + 右深牛仔蓝「保存搭配」）
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        OutlinedButton(
            onClick = onShare3d,
            shape = RoundedCornerShape(OotdRadius.Pill),
            border = BorderStroke(1.dp, if (isDarkStage) OotdStudioColors.HairlineStrong else OotdHairlineStrong),
            modifier = Modifier
                .weight(1f)
                .heightIn(min = 48.dp)
        ) {
            Text(
                text = "分享 3D",
                color = chromeInk,
                style = MaterialTheme.typography.labelLarge,
                fontWeight = FontWeight.SemiBold,
                maxLines = 1
            )
        }
        Button(
            onClick = onSaveLook,
            enabled = canSaveLook,
            shape = RoundedCornerShape(OotdRadius.Pill),
            colors = ButtonDefaults.buttonColors(
                containerColor = accentColor,
                contentColor = if (LocalOotdHighContrast.current) MaterialTheme.colorScheme.onPrimary else OotdOnInk
            ),
            modifier = Modifier
                .weight(1.15f)
                .heightIn(min = 48.dp)
        ) {
            Text(
                text = "保存搭配",
                style = MaterialTheme.typography.labelLarge,
                fontWeight = FontWeight.SemiBold,
                maxLines = 1
            )
        }
    }

    if (summaryText.isNotBlank()) {
        Spacer(Modifier.height(4.dp))
        Text(
            text = summaryText,
            color = chromeMuted,
            style = MaterialTheme.typography.labelSmall,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier
                .fillMaxWidth()
                .clickable(onClick = onClickSummary)
                .padding(vertical = 2.dp)
        )
    }
}

@Composable
private fun TryOnAiStylistDrawer(
    sceneText: String,
    preferenceText: String,
    recommending: Boolean,
    recommendation: RecommendationResult?,
    recommendationError: String?,
    isDarkStage: Boolean,
    chromeInk: Color,
    chromeMuted: Color,
    chromeBorder: Color,
    accentColor: Color,
    canBookmark: Boolean,
    onSceneChange: (String) -> Unit,
    onPreferenceChange: (String) -> Unit,
    onBackToLayers: () -> Unit,
    onCollapse: () -> Unit,
    onTriggerRecommend: () -> Unit,
    onSaveLook: () -> Unit
) {
    var showCustomInputs by remember { mutableStateOf(false) }
    var expandReason by remember { mutableStateOf(false) }
    val chromeCardBg = if (isDarkStage) OotdStudioColors.GlassSurface else OotdLinen

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .imePadding()
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 40.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Row(
                modifier = Modifier
                    .clip(RoundedCornerShape(8.dp))
                    .clickable(onClick = onBackToLayers)
                    .heightIn(min = 40.dp)
                    .padding(horizontal = 4.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text("‹ 返回换衣", color = chromeInk, style = MaterialTheme.typography.titleSmall)
            }
            Box(
                modifier = Modifier
                    .size(40.dp)
                    .clip(CircleShape)
                    .clickable(onClick = onCollapse)
                    .semantics { contentDescription = "收起 AI 搭配面板" },
                contentAlignment = Alignment.Center
            ) {
                OotdChevronIcon(tint = chromeMuted, pointDown = true, modifier = Modifier.size(15.dp))
            }
        }

        Column(
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(max = 280.dp)
                .verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("场合", color = chromeMuted, style = MaterialTheme.typography.labelMedium, modifier = Modifier.width(36.dp))
                LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.weight(1f)) {
                    items(GarmentUiCatalog.QUICK_SCENES) { s ->
                        StudioChoiceChip(
                            label = s,
                            selected = sceneText == s,
                            isDarkStage = isDarkStage,
                            onClick = { onSceneChange(s) }
                        )
                    }
                }
            }

            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("偏好", color = chromeMuted, style = MaterialTheme.typography.labelMedium, modifier = Modifier.width(36.dp))
                LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.weight(1f)) {
                    items(GarmentUiCatalog.QUICK_PREFERENCES) { p ->
                        StudioChoiceChip(
                            label = p,
                            selected = preferenceText == p,
                            isDarkStage = isDarkStage,
                            onClick = { onPreferenceChange(p) }
                        )
                    }
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = if (showCustomInputs) "收起自定义输入" else "自定义场合或偏好 ›",
                    color = accentColor,
                    style = MaterialTheme.typography.labelMedium,
                    modifier = Modifier
                        .clip(RoundedCornerShape(6.dp))
                        .clickable { showCustomInputs = !showCustomInputs }
                        .padding(vertical = 6.dp, horizontal = 4.dp)
                )
                Button(
                    onClick = onTriggerRecommend,
                    enabled = !recommending,
                    shape = RoundedCornerShape(10.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = chromeInk,
                        contentColor = if (isDarkStage) OotdInk else Color.White
                    ),
                    contentPadding = PaddingValues(horizontal = 18.dp, vertical = 10.dp),
                    modifier = Modifier.heightIn(min = 44.dp)
                ) {
                    if (recommending) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(16.dp),
                            strokeWidth = 2.dp,
                            color = if (isDarkStage) OotdInk else Color.White
                        )
                    } else {
                        Text("生成搭配", fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.labelLarge)
                    }
                }
            }

            if (showCustomInputs) {
                val fieldColors = OutlinedTextFieldDefaults.colors(
                    focusedTextColor = chromeInk,
                    unfocusedTextColor = chromeInk,
                    cursorColor = chromeInk,
                    focusedBorderColor = accentColor,
                    unfocusedBorderColor = chromeBorder,
                    focusedLabelColor = accentColor,
                    unfocusedLabelColor = chromeMuted
                )
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    OutlinedTextField(
                        value = sceneText,
                        onValueChange = onSceneChange,
                        label = { Text("场合") },
                        singleLine = true,
                        colors = fieldColors,
                        modifier = Modifier.weight(1f)
                    )
                    OutlinedTextField(
                        value = preferenceText,
                        onValueChange = onPreferenceChange,
                        label = { Text("偏好") },
                        singleLine = true,
                        colors = fieldColors,
                        modifier = Modifier.weight(1f)
                    )
                }
            }

            recommendationError?.let { err ->
                Text(err, color = OotdRose, style = MaterialTheme.typography.bodySmall)
            }

            recommendation?.let { r ->
                if (!r.isNoMatch && r.reason.isNotBlank()) {
                    Surface(
                        color = chromeCardBg,
                        shape = RoundedCornerShape(10.dp),
                        border = BorderStroke(1.dp, chromeBorder),
                        modifier = Modifier.clickable { expandReason = !expandReason }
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
                                maxLines = if (expandReason) 6 else 2,
                                overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.weight(1f)
                            )
                            Spacer(Modifier.width(8.dp))
                            TextButton(
                                enabled = canBookmark,
                                onClick = onSaveLook,
                                contentPadding = PaddingValues(horizontal = 8.dp, vertical = 4.dp)
                            ) {
                                Text("收藏", color = accentColor, style = MaterialTheme.typography.labelMedium)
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
    catalogVersion: String,
    customThumbPath: String?,
    selected: Boolean,
    loading: Boolean,
    isDarkStage: Boolean,
    accentColor: Color,
    accentSoftBg: Color,
    tileWidth: Dp,
    onClick: () -> Unit
) {
    val cardBg = if (selected) accentSoftBg else if (isDarkStage) OotdStudioColors.GlassSurface else OotdPaper
    val wellBg = garmentWellColorFor(meta = meta, isDarkStage = isDarkStage)
    val borderIdle = if (isDarkStage) OotdStudioColors.Hairline else OotdHairline
    val inkColor = if (isDarkStage) Color(0xFFF4F2EE) else OotdInk

    Surface(
        onClick = onClick,
        color = cardBg,
        shape = RoundedCornerShape(14.dp),
        border = BorderStroke(
            width = if (selected) 1.8.dp else 1.dp,
            color = if (selected) accentColor else borderIdle
        ),
        modifier = Modifier
            .width(tileWidth)
            .height(92.dp)
    ) {
        Box(modifier = Modifier.fillMaxSize()) {
            NordicOakHangerWell(
                assetId = garment.assetId,
                meta = meta,
                customThumbPath = customThumbPath,
                catalogVersion = catalogVersion,
                garmentLabel = garment.label,
                show3dBadge = false,
                showTopRail = true,
                modifier = Modifier.fillMaxSize()
            )
            if (loading) {
                Box(
                    modifier = Modifier
                        .align(Alignment.TopEnd)
                        .padding(5.dp)
                        .size(18.dp)
                        .clip(CircleShape)
                        .background(OotdPaper.copy(alpha = 0.9f)),
                    contentAlignment = Alignment.Center
                ) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(12.dp),
                        strokeWidth = 1.8.dp,
                        color = accentColor
                    )
                }
            }
            Box(
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .fillMaxWidth()
                    .background(cardBg.copy(alpha = 0.86f))
                    .padding(horizontal = 6.dp, vertical = 3.dp),
                contentAlignment = Alignment.Center
            ) {
                Text(
                    text = meta.miniName,
                    color = if (selected) accentColor else inkColor,
                    style = MaterialTheme.typography.labelSmall,
                    fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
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
    val activeBg = if (isDarkStage) Color.White else OotdAccentIndigo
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
        containerColor = OotdPaper,
        title = { Text("工作室设置与技术口径", color = OotdInk) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text(
                    text = "当前服务端：${current.baseUrl}",
                    style = MaterialTheme.typography.bodySmall,
                    color = OotdInkMuted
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
                        color = OotdRose,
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
        containerColor = OotdPaper,
        title = { Text("选择云端试衣模特", color = OotdInk) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                if (loading) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp)
                        Text("正在获取云端模特列表…", style = MaterialTheme.typography.bodySmall, color = OotdInkMuted)
                    }
                }
                error?.let {
                    Text(it, color = OotdRose, style = MaterialTheme.typography.bodySmall)
                }
                persons.forEach { p ->
                    val isCurrent = p.personId == currentPersonId
                    val hNote = p.bodyHeightCm?.let { "${it.toInt()}cm" } ?: "未测身高"
                    val wNote = p.bodyWeightKg?.let { "${it.toInt()}kg" } ?: "未测体重"
                    Surface(
                        onClick = { onSelectPerson(p) },
                        color = if (isCurrent) OotdAccentIndigoSoft else OotdPaper,
                        shape = RoundedCornerShape(10.dp),
                        border = BorderStroke(1.dp, if (isCurrent) OotdAccentIndigo else OotdHairline),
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
                                    color = OotdAccentIndigo,
                                    fontWeight = FontWeight.SemiBold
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
