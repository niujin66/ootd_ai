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
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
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
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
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
import com.ootd.ai.ui.components.OotdShuffleIcon
import com.ootd.ai.ui.components.OotdSparkleIcon
import com.ootd.ai.ui.components.OotdSunIcon
import com.ootd.ai.ui.components.garmentWellColorFor
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdAccentIndigoSoft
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
import io.github.sceneview.node.Node
import io.github.sceneview.rememberCameraNode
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
    AI_STYLIST("AI 搭配")
}

private enum class StudioLightPreset(val shortLabel: String, val label: String, val isDark: Boolean) {
    GALLERY("柔光", "柔光暖白", false),
    MIST("雾面", "雾面冷灰", false),
    OBSIDIAN("暗调", "暗调画廊", true)
}

private val DEFAULT_PERSON_STAGE_BOUNDS = StageBounds(
    minX = -0.325f,
    maxX = 0.325f,
    minY = 0.0f,
    maxY = 1.683f,
    minZ = -0.142f,
    maxZ = 0.142f
)

/**
 * 加载模型：APK 内的资产（相对路径）走 SceneView 的资产加载；
 * 服务端下载到磁盘的包是绝对路径，必须用 File 直接读。
 */
@Composable
private fun rememberModelState(modelLoader: ModelLoader, path: String?): ModelLoadState? {
    if (path.isNullOrEmpty()) return null
    if (!path.startsWith("/")) return rememberModelLoadState(modelLoader, path)

    var state by remember(path) { mutableStateOf<ModelLoadState?>(null) }
    var loadedAsset by remember(path) { mutableStateOf<com.google.android.filament.gltfio.FilamentAsset?>(null) }
    LaunchedEffect(path) {
        state = null
        val result = runCatching { modelLoader.createModelInstance(java.io.File(path)) }
        result.onSuccess { instance ->
            loadedAsset = instance.asset
            state = ModelLoadState.Ready(instance)
        }.onFailure { err ->
            state = ModelLoadState.Failed(err)
        }
    }
    DisposableEffect(path) {
        onDispose {
            loadedAsset?.let { asset ->
                runCatching { modelLoader.destroyModel(asset) }
            }
            loadedAsset = null
        }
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
    val cameraNode = rememberCameraNode(engine)
    val mainLightNode = rememberMainLightNode(engine) {
        intensity = 16_000f
        lightDirection = Float3(-0.35f, -0.55f, -0.75f)
    }
    val fillLightNode = rememberFillLightNode(engine) {
        intensity = 9_500f
        lightDirection = Float3(0.55f, -0.25f, 0.80f)
    }

    // 圆形旋转展示台模型属于场景道具，与衣橱业务、发布门禁、衣物回滚完全隔离
    val turntableBaseState = rememberModelLoadState(modelLoader, "studio/turntable_base.glb")
    val turntableRotorState = rememberModelLoadState(modelLoader, "studio/turntable_rotor.glb")
    val turntableReady = turntableBaseState is ModelLoadState.Ready && turntableRotorState is ModelLoadState.Ready

    val turntableManipulator = remember { TurntableCameraManipulator() }
    var rotatingGroupNode by remember { mutableStateOf<Node?>(null) }
    var autoRotateEnabled by remember { mutableStateOf(false) }

    LaunchedEffect(autoRotateEnabled) {
        turntableManipulator.autoRotateEnabled = autoRotateEnabled
    }

    val lifecycleOwner = LocalLifecycleOwner.current
    DisposableEffect(lifecycleOwner, turntableManipulator) {
        turntableManipulator.onYawApplied = { yaw ->
            rotatingGroupNode?.rotation = Float3(0f, yaw, 0f)
        }
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_PAUSE -> turntableManipulator.pauseAutoMotion()
                Lifecycle.Event.ON_RESUME -> turntableManipulator.resumeAutoRotateIfEnabled()
                else -> Unit
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose {
            lifecycleOwner.lifecycle.removeObserver(observer)
            turntableManipulator.pauseAutoMotion()
            turntableManipulator.onYawApplied = null
        }
    }

    val garments = assets.garments
    val garmentsById = remember(garments) { garments.associateBy { it.assetId } }
    val multiSlot = remember(garments) { LayeredOutfitState.isMultiSlot(garments) }
    val availableSlots = remember(garments) {
        LayeredOutfitState.SLOT_ORDER.filter { slot -> garments.any { it.slot == slot } }
    }

    var sceneRetry by remember { mutableIntStateOf(0) }
    var selection by remember(assets, launchConfig) {
        mutableStateOf(
            GarmentUiCatalog.applyPresetGarmentIds(
                base = LayeredOutfitState.initialSelection(garments),
                garmentIds = launchConfig.initialGarmentIds,
                garments = garments
            )
        )
    }
    var appliedSelection by remember(assets, sceneRetry) { mutableStateOf(LayeredOutfitSelection()) }
    var loadedAssetIdBySlot by remember(assets, sceneRetry) { mutableStateOf<Map<String, String>>(emptyMap()) }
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
    var showWornDetailsDialog by remember { mutableStateOf(false) }

    var sceneText by remember(launchConfig) { mutableStateOf(launchConfig.initialScene.ifBlank { "上班" }) }
    var preferenceText by remember(launchConfig) { mutableStateOf(launchConfig.initialPreference.ifBlank { "优先浅色" }) }
    var recommending by remember { mutableStateOf(false) }
    var recommendation by remember { mutableStateOf<RecommendationResult?>(null) }
    var recommendationError by remember { mutableStateOf<String?>(null) }

    var toastMessage by remember { mutableStateOf<String?>(null) }
    var justBookmarked by remember(appliedSelection) { mutableStateOf(false) }

    var personBounds by remember(assets, sceneRetry) { mutableStateOf<StageBounds?>(null) }
    var stageSizePx by remember { mutableStateOf(IntSize.Zero) }
    var framingPivot by remember(assets, sceneRetry) { mutableStateOf(Float3(0f, 0f, 0f)) }

    val isDarkStage = lightPreset.isDark
    val chromeInk = if (isDarkStage) Color(0xFFF4F2EE) else OotdInk
    val chromeMuted = if (isDarkStage) Color(0xFFB2AEA6) else OotdInkMuted
    val chromeBorder = if (isDarkStage) OotdStudioColors.HairlineStrong else OotdHairline
    val drawerBg = if (isDarkStage) OotdStudioColors.GlassCard.copy(alpha = 0.96f) else OotdPaper
    val accentColor = if (isDarkStage) OotdStudioColors.Cyan else OotdAccentIndigo
    val accentSoftBg = if (isDarkStage) OotdStudioColors.GlassSurface else OotdAccentIndigoSoft

    LaunchedEffect(toastMessage) {
        if (toastMessage != null) {
            delay(2200)
            toastMessage = null
        }
    }

    LaunchedEffect(personBounds, stageSizePx, turntableReady) {
        if (stageSizePx.width <= 0 || stageSizePx.height <= 0) return@LaunchedEffect
        val bounds = personBounds ?: DEFAULT_PERSON_STAGE_BOUNDS
        val res = turntableManipulator.updateFraming(
            personBounds = bounds,
            viewportWidthPx = stageSizePx.width,
            viewportHeightPx = stageSizePx.height,
            includeTurntable = turntableReady
        )
        framingPivot = res.pivot
        cameraNode.transform = turntableManipulator.getTransform()
        if (BuildConfig.DEBUG) {
            Log.d(
                "TryOnStage",
                "stage=${stageSizePx.width}x${stageSizePx.height} person=${assets.personId} " +
                    "pivot=${res.pivot} dist=${res.baseDistance} turntable=$turntableReady"
            )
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
        val summary = GarmentUiCatalog.orderedForReading(selection, garments)
            .joinToString(" · ") { GarmentUiCatalog.resolveVisualMeta(it, customMetaMap, assets.catalogVersion).miniName }
        toastMessage = "已换上：$summary"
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
                    loadedAssetIdBySlot = loadedAssetIdBySlot - slotKey
                    appliedSelection = LayeredOutfitState.clearSlot(appliedSelection, slotKey)
                    return@LaunchedEffect
                }
                when (state) {
                    is ModelLoadState.Ready -> {
                        garmentError = null
                        appliedStates = appliedStates + (slotKey to state)
                        loadedAssetIdBySlot = loadedAssetIdBySlot + (slotKey to reqGarment.assetId)
                        appliedSelection = LayeredOutfitState.selectGarment(appliedSelection, reqGarment)
                        garmentVerified = true
                    }

                    is ModelLoadState.Failed -> {
                        val prevId = appliedSelection.idFor(slotKey)
                        if (prevId != null && prevId != reqGarment.assetId) {
                            garmentError = "${reqGarment.label} 加载失败，已保留上一件"
                            rollbackGuard = true
                            val prevGarment = garmentsById[prevId]
                            if (prevGarment != null) {
                                selection = LayeredOutfitState.selectGarment(selection, prevGarment)
                            }
                        } else if (appliedStates.isEmpty()) {
                            onSceneBroken("衣物模型解不开")
                        } else {
                            garmentError = "${reqGarment.label} 加载失败，已跳过"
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

        val isOutfitSynced = remember(
            personState,
            multiSlot,
            availableSlots,
            selection,
            loadedAssetIdBySlot,
            fallbackSingleReq
        ) {
            if (personState !is ModelLoadState.Ready) return@remember false
            if (multiSlot) {
                availableSlots.all { slot -> selection.idFor(slot) == loadedAssetIdBySlot[slot] }
            } else {
                fallbackSingleReq == null || loadedAssetIdBySlot[fallbackSingleReq.slot] == fallbackSingleReq.assetId
            }
        }

        val readingOrderedVisible = remember(appliedSelection, selection, garments, isOutfitSynced) {
            val baseSel = if (appliedSelection.slotAssignments.isNotEmpty() && !isOutfitSynced) {
                appliedSelection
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
            val visibleConfirmed = GarmentUiCatalog.orderedForReading(appliedSelection, garments)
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

        Column(modifier = Modifier.fillMaxSize()) {
            // 1. 单行顶栏（去除了独立 LOOK 胶囊与顶部折叠图标，把垂直空间还给人物）
            TryOnTopBar(
                chromeInk = chromeInk,
                isDarkStage = isDarkStage,
                lightPreset = lightPreset,
                justBookmarked = justBookmarked,
                canBookmark = isOutfitSynced,
                autoRotateEnabled = autoRotateEnabled,
                syncing = syncing,
                personDisplayName = assets.personDisplayName,
                onBack = onBack,
                onCycleLightPreset = onCycleLightPreset,
                onBookmark = { saveCurrentLookToLookbook() },
                onResetView = {
                    turntableManipulator.resetViewSmooth()
                    toastMessage = "已回正视角"
                },
                onToggleAutoRotate = {
                    autoRotateEnabled = !autoRotateEnabled
                    toastMessage = if (autoRotateEnabled) "已开启缓慢旋转" else "已暂停自动旋转"
                },
                onOpenPersonPicker = onOpenPersonPicker,
                onSyncRemote = onSyncRemote,
                onOpenServerSettings = onOpenServerSettings,
                onResetOutfit = {
                    operationSeq.intValue++
                    garmentError = null
                    rollbackGuard = false
                    recommendation = null
                    recommendationError = null
                    selection = LayeredOutfitState.initialSelection(garments)
                }
            )

            // 2. 独立 3D 展示台（固定底座 + 同步旋转人/衣/转盘）
            Box(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth()
                    .onSizeChanged { stageSizePx = it }
            ) {
                SceneView(
                    modifier = Modifier.fillMaxSize(),
                    engine = engine,
                    modelLoader = modelLoader,
                    cameraNode = cameraNode,
                    cameraManipulator = turntableManipulator,
                    isOpaque = false,
                    autoCenterContent = false,
                    autoFitContent = false,
                    framingPadding = 0f,
                    contentPadding = PaddingValues(0.dp),
                    mainLightNode = mainLightNode,
                    fillLightNode = fillLightNode,
                    onFrame = {
                        cameraNode.transform = turntableManipulator.getTransform()
                        rotatingGroupNode?.rotation = Float3(0f, turntableManipulator.yawDeg, 0f)
                    }
                ) {
                    // 固定底座：不随转盘旋转
                    if (turntableBaseState is ModelLoadState.Ready && turntableRotorState is ModelLoadState.Ready) {
                        ModelNode(
                            modelInstance = turntableBaseState.instance,
                            position = framingPivot
                        )
                    }

                    // 旋转父节点：T(P) * Ry(yaw)
                    Node(
                        position = framingPivot,
                        rotation = Float3(0f, turntableManipulator.yawDeg, 0f),
                        apply = {
                            rotatingGroupNode = this
                            rotation = Float3(0f, turntableManipulator.yawDeg, 0f)
                        }
                    ) {
                        // 转盘与刻线（与人体共享原点 P 同步旋转）
                        if (turntableBaseState is ModelLoadState.Ready && turntableRotorState is ModelLoadState.Ready) {
                            ModelNode(modelInstance = turntableRotorState.instance)
                        }

                        // T(-P) * M_initial：人、L1、L2 共享初始坐标系并绕 P 同步转动
                        Node(position = Float3(-framingPivot.x, -framingPivot.y, -framingPivot.z)) {
                            (personState as? ModelLoadState.Ready)?.let { pReady ->
                                ModelNode(
                                    modelInstance = pReady.instance,
                                    apply = {
                                        val box = boundingBox
                                        val c = box.center
                                        val h = box.halfExtent
                                        val measured = StageBounds(
                                            minX = c[0] - h[0],
                                            maxX = c[0] + h[0],
                                            minY = c[1] - h[1],
                                            maxY = c[1] + h[1],
                                            minZ = c[2] - h[2],
                                            maxZ = c[2] + h[2]
                                        )
                                        if (measured.height > 0.3f && measured != personBounds) {
                                            personBounds = measured
                                        }
                                    }
                                )
                            }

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

            // 3. 底部可折叠抽屉（仅上圆角，绝不再在独立行插入 toast 挤压 3D 舞台）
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
                        .padding(horizontal = 16.dp, vertical = 10.dp)
                ) {
                    if (panelCollapsed) {
                        TryOnCollapsedBar(
                            summaryText = toastMessage ?: lookSummaryText,
                            chromeInk = chromeInk,
                            chromeMuted = chromeMuted,
                            accentColor = accentColor,
                            onExpand = { panelCollapsed = false }
                        )
                    } else {
                        TryOnStatusInlineBanner(
                            syncError = syncError,
                            garmentError = garmentError,
                            syncing = syncing,
                            syncStatus = syncStatus,
                            offlineNotice = offlineNotice,
                            chromeMuted = chromeMuted,
                            onRetrySync = onSyncRemote
                        )

                        when (panelMode) {
                            StudioPanelMode.LAYERS -> {
                                val loadingSlotId: String? = when (activeSlot) {
                                    LayeredOutfitState.SLOT_INNER_TOP ->
                                        if (innerReq != null && innerState !is ModelLoadState.Ready && innerState !is ModelLoadState.Failed) innerReq.assetId else null
                                    LayeredOutfitState.SLOT_OUTERWEAR ->
                                        if (outerReq != null && outerState !is ModelLoadState.Ready && outerState !is ModelLoadState.Failed) outerReq.assetId else null
                                    LayeredOutfitState.SLOT_BOTTOM ->
                                        if (bottomReq != null && bottomState !is ModelLoadState.Ready && bottomState !is ModelLoadState.Failed) bottomReq.assetId else null
                                    else -> null
                                }
                                TryOnLayersDrawer(
                                    assets = assets,
                                    multiSlot = multiSlot,
                                    availableSlots = availableSlots,
                                    activeSlot = activeSlot,
                                    selection = selection,
                                    customThumbMap = customThumbMap,
                                    customMetaMap = customMetaMap,
                                    loadingAssetId = loadingSlotId,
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
                                    onSelectSlot = { activeSlot = it },
                                    onOpenAiMode = { panelMode = StudioPanelMode.AI_STYLIST },
                                    onCollapse = { panelCollapsed = true },
                                    onClearOuterwear = {
                                        if (selection.idFor(LayeredOutfitState.SLOT_OUTERWEAR) != null) {
                                            operationSeq.intValue++
                                            garmentError = null
                                            rollbackGuard = false
                                            selection = LayeredOutfitState.clearSlot(
                                                selection,
                                                LayeredOutfitState.SLOT_OUTERWEAR
                                            )
                                            toastMessage = "已脱掉外套"
                                        }
                                    },
                                    onSelectGarment = { g ->
                                        val isCurrent = selection.idFor(g.slot) == g.assetId
                                        operationSeq.intValue++
                                        garmentError = null
                                        rollbackGuard = false
                                        if (isCurrent && g.slot == LayeredOutfitState.SLOT_OUTERWEAR) {
                                            selection = LayeredOutfitState.clearSlot(selection, g.slot)
                                            toastMessage = "已脱掉外套"
                                        } else if (!isCurrent) {
                                            selection = LayeredOutfitState.selectGarment(selection, g)
                                        }
                                    },
                                    onClickSummary = { showWornDetailsDialog = true },
                                    onPickRandomLook = { pickRandomLook() }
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
                                    onSceneChange = { sceneText = it },
                                    onPreferenceChange = { preferenceText = it },
                                    onBackToLayers = { panelMode = StudioPanelMode.LAYERS },
                                    onCollapse = { panelCollapsed = true },
                                    onTriggerRecommend = { triggerAiRecommend() },
                                    onSaveLook = { saveCurrentLookToLookbook() }
                                )
                            }
                        }
                    }
                }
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
}

@Composable
private fun TryOnTopBar(
    chromeInk: Color,
    isDarkStage: Boolean,
    lightPreset: StudioLightPreset,
    justBookmarked: Boolean,
    canBookmark: Boolean,
    autoRotateEnabled: Boolean,
    syncing: Boolean,
    personDisplayName: String,
    onBack: () -> Unit,
    onCycleLightPreset: () -> Unit,
    onBookmark: () -> Unit,
    onResetView: () -> Unit,
    onToggleAutoRotate: () -> Unit,
    onOpenPersonPicker: () -> Unit,
    onSyncRemote: () -> Unit,
    onOpenServerSettings: () -> Unit,
    onResetOutfit: () -> Unit
) {
    var menuExpanded by remember { mutableStateOf(false) }
    val compactTopLabels = LocalDensity.current.fontScale >= 1.35f
    val menuBg = if (isDarkStage) OotdStudioColors.GlassCard else OotdPaper

    Row(
        modifier = Modifier
            .fillMaxWidth()
            .statusBarsPadding()
            .padding(horizontal = 12.dp, vertical = 2.dp)
            .height(50.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Row(
            modifier = Modifier
                .clip(RoundedCornerShape(10.dp))
                .clickable(onClick = onBack)
                .heightIn(min = 48.dp)
                .padding(horizontal = 6.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = "‹",
                color = chromeInk,
                fontSize = 22.sp,
                fontWeight = FontWeight.Normal
            )
            Spacer(Modifier.width(4.dp))
            Text(
                text = "试衣间",
                color = chromeInk,
                style = MaterialTheme.typography.titleMedium,
                maxLines = 1
            )
        }

        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(2.dp)
        ) {
            Row(
                modifier = Modifier
                    .clip(RoundedCornerShape(10.dp))
                    .clickable(onClick = onCycleLightPreset)
                    .heightIn(min = 48.dp)
                    .padding(horizontal = 8.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                OotdSunIcon(tint = chromeInk, modifier = Modifier.size(18.dp))
                if (!compactTopLabels) {
                    Spacer(Modifier.width(5.dp))
                    Text(
                        text = lightPreset.shortLabel,
                        color = chromeInk,
                        style = MaterialTheme.typography.labelLarge,
                        maxLines = 1
                    )
                }
            }

            Box(
                modifier = Modifier
                    .size(48.dp)
                    .clip(CircleShape)
                    .alpha(if (canBookmark) 1f else 0.45f)
                    .clickable(enabled = canBookmark, onClick = onBookmark)
                    .semantics { contentDescription = if (canBookmark) "收藏当前造型" else "造型加载中" },
                contentAlignment = Alignment.Center
            ) {
                OotdBookmarkIcon(
                    tint = chromeInk,
                    filled = justBookmarked,
                    modifier = Modifier.size(19.dp)
                )
            }

            Box {
                Box(
                    modifier = Modifier
                        .size(48.dp)
                        .clip(CircleShape)
                        .clickable { menuExpanded = true }
                        .semantics { contentDescription = "更多试衣间操作" },
                    contentAlignment = Alignment.Center
                ) {
                    Text("⋯", color = chromeInk, fontSize = 18.sp, fontWeight = FontWeight.Bold)
                }
                DropdownMenu(
                    expanded = menuExpanded,
                    containerColor = menuBg,
                    onDismissRequest = { menuExpanded = false }
                ) {
                    DropdownMenuItem(
                        text = { Text("回正视角", color = chromeInk) },
                        onClick = {
                            menuExpanded = false
                            onResetView()
                        }
                    )
                    DropdownMenuItem(
                        text = { Text(if (autoRotateEnabled) "暂停自动旋转" else "开启自动旋转", color = chromeInk) },
                        onClick = {
                            menuExpanded = false
                            onToggleAutoRotate()
                        }
                    )
                    DropdownMenuItem(
                        text = { Text("切换模特（当前：$personDisplayName）", color = chromeInk) },
                        enabled = !syncing,
                        onClick = {
                            menuExpanded = false
                            onOpenPersonPicker()
                        }
                    )
                    DropdownMenuItem(
                        text = { Text(if (syncing) "更新中…" else "更新云端衣橱", color = chromeInk) },
                        enabled = !syncing,
                        onClick = {
                            menuExpanded = false
                            onSyncRemote()
                        }
                    )
                    DropdownMenuItem(
                        text = { Text("设置", color = chromeInk) },
                        onClick = {
                            menuExpanded = false
                            onOpenServerSettings()
                        }
                    )
                    DropdownMenuItem(
                        text = { Text("恢复默认造型", color = chromeInk) },
                        onClick = {
                            menuExpanded = false
                            onResetOutfit()
                        }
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
    onSelectSlot: (String) -> Unit,
    onOpenAiMode: () -> Unit,
    onCollapse: () -> Unit,
    onClearOuterwear: () -> Unit,
    onSelectGarment: (GarmentOption) -> Unit,
    onClickSummary: () -> Unit,
    onPickRandomLook: () -> Unit
) {
    val shownOptions = if (multiSlot) {
        assets.garments.filter { it.slot == activeSlot }
    } else {
        assets.garments
    }
    val includeNoOuterCard = multiSlot && activeSlot == LayeredOutfitState.SLOT_OUTERWEAR
    val totalItemCount = shownOptions.size + if (includeNoOuterCard) 1 else 0

    // 第一行：类别文字 + 靛蓝下划线 | AI 搭配入口 + 收起按钮
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 40.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        if (multiSlot) {
            Row(
                horizontalArrangement = Arrangement.spacedBy(18.dp),
                verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier.weight(1f)
            ) {
                availableSlots.forEach { slot ->
                    val isActiveTab = slot == activeSlot
                    Column(
                        modifier = Modifier
                            .clip(RoundedCornerShape(6.dp))
                            .clickable { onSelectSlot(slot) }
                            .padding(vertical = 4.dp, horizontal = 2.dp),
                        horizontalAlignment = Alignment.CenterHorizontally
                    ) {
                        Text(
                            text = GarmentUiCatalog.slotSimpleTitle(slot),
                            color = if (isActiveTab) accentColor else chromeMuted,
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = if (isActiveTab) FontWeight.SemiBold else FontWeight.Medium,
                            maxLines = 1
                        )
                        Spacer(Modifier.height(3.dp))
                        Box(
                            modifier = Modifier
                                .width(22.dp)
                                .height(2.dp)
                                .background(if (isActiveTab) accentColor else Color.Transparent)
                        )
                    }
                }
            }
        } else {
            Text(
                text = "可选成衣",
                color = chromeInk,
                style = MaterialTheme.typography.titleSmall,
                modifier = Modifier.weight(1f)
            )
        }

        Row(verticalAlignment = Alignment.CenterVertically) {
            Row(
                modifier = Modifier
                    .clip(RoundedCornerShape(10.dp))
                    .clickable(onClick = onOpenAiMode)
                    .heightIn(min = 40.dp)
                    .padding(horizontal = 8.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                OotdSparkleIcon(tint = accentColor, modifier = Modifier.size(14.dp))
                Spacer(Modifier.width(4.dp))
                Text(
                    text = "AI 搭配",
                    color = accentColor,
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = FontWeight.Medium,
                    maxLines = 1
                )
            }
            Box(
                modifier = Modifier
                    .size(40.dp)
                    .clip(CircleShape)
                    .clickable(onClick = onCollapse)
                    .semantics { contentDescription = "收起衣橱面板" },
                contentAlignment = Alignment.Center
            ) {
                OotdChevronIcon(tint = chromeMuted, pointDown = true, modifier = Modifier.size(15.dp))
            }
        }
    }

    Spacer(Modifier.height(6.dp))

    // 第二行：两件居中、三件排满、更多横滑露出下一件
    BoxWithConstraints(modifier = Modifier.fillMaxWidth()) {
        val gap = 10.dp
        val tileWidth: Dp = when {
            totalItemCount <= 2 -> 132.dp.coerceAtMost((maxWidth - gap) / 2f)
            totalItemCount == 3 -> ((maxWidth - gap * 2) / 3f).coerceAtLeast(94.dp)
            else -> 110.dp
        }
        val useCenteredRow = totalItemCount <= 2

        LazyRow(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = if (useCenteredRow) Arrangement.spacedBy(gap, Alignment.CenterHorizontally) else Arrangement.spacedBy(gap),
            verticalAlignment = Alignment.CenterVertically
        ) {
            if (includeNoOuterCard) {
                item(key = "clear-outerwear") {
                    val noOuter = selection.idFor(LayeredOutfitState.SLOT_OUTERWEAR) == null
                    Surface(
                        onClick = onClearOuterwear,
                        color = if (noOuter) accentSoftBg else if (isDarkStage) OotdStudioColors.GlassSurface else OotdLinen,
                        shape = RoundedCornerShape(11.dp),
                        border = BorderStroke(
                            width = if (noOuter) 1.8.dp else 1.dp,
                            color = if (noOuter) accentColor else chromeBorder
                        ),
                        modifier = Modifier
                            .width(tileWidth)
                            .height(96.dp)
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

    Spacer(Modifier.height(8.dp))

    // 第三行：阅读顺序搭配摘要 | 「换一套」
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 38.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(
            text = summaryText,
            color = chromeMuted,
            style = MaterialTheme.typography.bodySmall,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier
                .weight(1f)
                .clip(RoundedCornerShape(6.dp))
                .clickable(onClick = onClickSummary)
                .padding(vertical = 6.dp)
        )
        Spacer(Modifier.width(10.dp))
        Row(
            modifier = Modifier
                .clip(RoundedCornerShape(10.dp))
                .clickable(onClick = onPickRandomLook)
                .heightIn(min = 38.dp)
                .padding(horizontal = 8.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            OotdShuffleIcon(tint = accentColor, modifier = Modifier.size(15.dp))
            Spacer(Modifier.width(5.dp))
            Text(
                text = "换一套",
                color = accentColor,
                style = MaterialTheme.typography.labelLarge,
                fontWeight = FontWeight.Medium,
                maxLines = 1
            )
        }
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
        shape = RoundedCornerShape(11.dp),
        border = BorderStroke(
            width = if (selected) 1.8.dp else 1.dp,
            color = if (selected) accentColor else borderIdle
        ),
        modifier = Modifier
            .width(tileWidth)
            .height(96.dp)
    ) {
        Column(modifier = Modifier.fillMaxSize()) {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(70.dp)
            ) {
                GarmentThumbnailWell(
                    assetId = garment.assetId,
                    meta = meta,
                    customThumbPath = customThumbPath,
                    catalogVersion = catalogVersion,
                    garmentLabel = garment.label,
                    wellColor = wellBg,
                    imagePadding = 5.dp,
                    modifier = Modifier.matchParentSize()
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
                } else if (selected) {
                    Box(
                        modifier = Modifier
                            .align(Alignment.TopEnd)
                            .padding(5.dp)
                            .size(17.dp)
                            .clip(CircleShape)
                            .background(accentColor),
                        contentAlignment = Alignment.Center
                    ) {
                        Text(
                            text = "✓",
                            color = Color.White,
                            fontSize = 10.sp,
                            fontWeight = FontWeight.Bold
                        )
                    }
                }
            }
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(horizontal = 6.dp),
                contentAlignment = Alignment.Center
            ) {
                Text(
                    text = meta.miniName,
                    color = if (selected) accentColor else inkColor,
                    style = MaterialTheme.typography.labelMedium,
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
