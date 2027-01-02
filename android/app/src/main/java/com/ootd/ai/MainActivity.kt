package com.ootd.ai

import android.app.Activity
import android.graphics.BitmapFactory
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.ContentTransform
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Alignment
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.sp
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.accessibility.BlindModeController
import com.ootd.ai.accessibility.HapticCue
import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.AppSettingsState
import com.ootd.ai.data.AppSettingsStore
import com.ootd.ai.data.AuthSessionStore
import com.ootd.ai.data.CatalogApi
import com.ootd.ai.data.LocalSecureAccountEngine
import com.ootd.ai.data.CustomAssetStore
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.data.LocalAssetRepository
import com.ootd.ai.data.OutfitLookbookStore
import com.ootd.ai.data.RemotePackageRepository
import com.ootd.ai.data.RemotePerson
import com.ootd.ai.data.ServerEndpointPrefs
import com.ootd.ai.data.runCatchingNotCancelling
import com.ootd.ai.data.toActiveAssets
import com.ootd.ai.ui.AccountAuthScreen
import com.ootd.ai.ui.AccountCenterTab
import com.ootd.ai.ui.BlindAssistantScreen
import com.ootd.ai.ui.CaptureGuideScreen
import com.ootd.ai.ui.LayeredOutfitState
import com.ootd.ai.ui.LookbookScreen
import com.ootd.ai.ui.PendingGalleryOutfitRequest
import com.ootd.ai.ui.ProfileScreen
import com.ootd.ai.ui.RackShowroomScreen
import com.ootd.ai.ui.SettingsScreen
import com.ootd.ai.ui.SpatialGalleryScreen
import com.ootd.ai.ui.StoreScreen
import com.ootd.ai.ui.TryOnLaunchConfig
import com.ootd.ai.ui.TryOnScreen
import com.ootd.ai.ui.TryOnViewModel
import com.ootd.ai.ui.WardrobeScreen
import com.ootd.ai.ui.components.LiquidCapsuleShape
import com.ootd.ai.ui.components.LiquidGlassBackdropHost
import com.ootd.ai.ui.components.LiquidGlassSurface
import com.ootd.ai.ui.components.LiquidOvalDockShape
import com.ootd.ai.ui.components.OotdBookmarkIcon
import com.ootd.ai.ui.components.OotdCompassIcon
import com.ootd.ai.ui.components.OotdPersonIcon
import com.ootd.ai.ui.theme.AndroidTheme
import com.ootd.ai.ui.theme.LocalOotdBottomDockInset
import com.ootd.ai.ui.theme.LocalOotdLayoutMetrics
import com.ootd.ai.ui.theme.OotdAlabaster
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdTouchTarget
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

/**
 * 「衣序」主入口与 3 入口悬浮玻璃坞壳层：
 * - 画廊（默认主入口：北欧白大理石画廊 3D 舞台 + 数字衣架预览 + 场合速配）
 * - 搭配集（个人收藏与精选搭配一键上身）
 * - 我的（账号隐私、3D 采集入口、体型管理、数字衣橱/商城、系统设置与盲人语音穿搭台）
 * - 全屏 3D 试衣工作室（TryOnScreen）与 3D 采集引导（CaptureGuideScreen）
 */
internal sealed interface AppRoute {
    data object MainShell : AppRoute
    data class TryOn(val config: TryOnLaunchConfig = TryOnLaunchConfig()) : AppRoute
    data object Wardrobe : AppRoute
    data object Store : AppRoute
    data object CaptureGuide : AppRoute
    data class AccountAuth(val initialTab: AccountCenterTab = AccountCenterTab.OVERVIEW) : AppRoute
    data object Settings : AppRoute
    data object BlindAssistant : AppRoute
    data object RackShowroom : AppRoute
}

/**
 * 旗舰级丝滑阻尼曲线（近似 iOS / 鸿蒙原生推屏缓动）：起手跟手迅速、收尾柔和贴停。
 */
private val OotdSilkyEasing = CubicBezierEasing(0.22f, 1f, 0.36f, 1f)

private fun AppRoute.isHeavySurface(): Boolean =
    this is AppRoute.TryOn || this is AppRoute.CaptureGuide

internal enum class MainTab(val title: String) {
    GALLERY("画廊"),
    LOOKBOOK("搭配集"),
    MINE("我的")
}

class AppShellViewModel : ViewModel() {
    internal val routeState = mutableStateOf<AppRoute>(AppRoute.MainShell)
    internal val currentTabState = mutableStateOf(MainTab.GALLERY)
    internal val selectedPersonIdState = mutableStateOf("person-001")
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            OotdAppRoot()
        }
    }
}

@Composable
private fun OotdAppRoot() {
    val context = LocalContext.current
    val settingsStore = remember(context) { AppSettingsStore(context) }
    var appSettings by remember { mutableStateOf(settingsStore.load()) }
    val blindController = remember(context) { BlindModeController(context) }
    DisposableEffect(blindController) {
        onDispose { blindController.shutdown() }
    }
    LaunchedEffect(appSettings.blindSpeechRate) {
        blindController.setSpeechRate(appSettings.blindSpeechRate)
    }

    fun updateSettings(next: AppSettingsState) {
        val blindJustEnabled = !appSettings.blindModeEnabled && next.blindModeEnabled
        val blindJustDisabled = appSettings.blindModeEnabled && !next.blindModeEnabled
        appSettings = next
        settingsStore.save(next)
        if (blindJustEnabled) {
            blindController.setSpeechRate(next.blindSpeechRate)
            blindController.vibrate(HapticCue.SUCCESS, next.blindHapticLevel)
            blindController.speak("语音和高对比模式已打开，字号变大并开启震动提示，点进语音穿搭台就能听搭配。", flush = true)
        } else if (blindJustDisabled) {
            blindController.stopSpeaking()
        }
    }

    AndroidTheme(
        darkTheme = appSettings.effectiveDarkTheme,
        highContrast = appSettings.effectiveHighContrast,
        fontScaleMultiplier = appSettings.effectiveFontScale
    ) {
        OotdAppContent(
            appSettings = appSettings,
            settingsStore = settingsStore,
            blindController = blindController,
            onUpdateSettings = ::updateSettings
        )
    }
}

@Composable
private fun OotdAppContent(
    appSettings: AppSettingsState,
    settingsStore: AppSettingsStore,
    blindController: BlindModeController,
    onUpdateSettings: (AppSettingsState) -> Unit
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val shellVm = remember(context) {
        val activity = context as? ComponentActivity
        if (activity != null) {
            ViewModelProvider(activity)[AppShellViewModel::class.java]
        } else {
            AppShellViewModel()
        }
    }

    var route by remember(shellVm) { shellVm.routeState }
    var currentTab by remember(shellVm) { shellVm.currentTabState }

    val lookbookStore = remember(context) { OutfitLookbookStore(context) }
    val localRepo = remember(context) { LocalAssetRepository(context) }
    val customStore = remember(context) { CustomAssetStore(context) }
    val authStore = remember(context) { AuthSessionStore(context) }
    var authSession by remember { mutableStateOf(authStore.load()) }
    var avatarRefreshTick by remember { mutableIntStateOf(0) }

    var activeAssets by remember { mutableStateOf<ActiveAssets?>(null) }
    var customThumbMap by remember { mutableStateOf(customStore.thumbnailFileMap()) }
    var customMetaMap by remember { mutableStateOf(customStore.visualMetaMap()) }
    var customPersons by remember { mutableStateOf(customStore.loadAll().filter { it.assetType == "person" }) }
    var selectedPersonId by remember(shellVm) { shellVm.selectedPersonIdState }
    var availablePersons by remember { mutableStateOf<List<RemotePerson>>(emptyList()) }
    var lookbookOutfits by remember { mutableStateOf(lookbookStore.loadAll()) }
    var syncing by remember { mutableStateOf(false) }
    var syncMsg by remember { mutableStateOf<String?>(null) }
    var syncErr by remember { mutableStateOf<String?>(null) }
    var pendingGalleryOutfit by remember { mutableStateOf<PendingGalleryOutfitRequest?>(null) }

    fun mergeAvailablePersons(
        remote: List<RemotePerson>,
        cachedIds: List<String>,
        currentActive: ActiveAssets?
    ): List<RemotePerson> {
        val byId = linkedMapOf<String, RemotePerson>()
        remote.forEach { byId[it.personId] = it }
        cachedIds.forEach { pid ->
            if (!byId.containsKey(pid)) {
                byId[pid] = RemotePerson(
                    personId = pid,
                    displayName = com.ootd.ai.ui.GarmentUiCatalog.personDisplayName(pid),
                    catalogVersion = "",
                    poseId = "",
                    garmentCount = if (currentActive?.personId == pid) currentActive.garments.size else 0
                )
            }
        }
        val curPid = currentActive?.personId?.takeIf { it.isNotBlank() } ?: "person-001"
        if (!byId.containsKey(curPid)) {
            byId[curPid] = RemotePerson(
                personId = curPid,
                displayName = currentActive?.personDisplayName?.takeIf { it.isNotBlank() }
                    ?: com.ootd.ai.ui.GarmentUiCatalog.personDisplayName(curPid),
                catalogVersion = currentActive?.catalogVersion.orEmpty(),
                poseId = currentActive?.poseId.orEmpty(),
                garmentCount = currentActive?.garments?.size ?: 0,
                bodyHeightCm = currentActive?.bodyHeightCm,
                bodyWeightKg = currentActive?.bodyWeightKg
            )
        }
        if (!byId.containsKey("person-001")) {
            byId["person-001"] = RemotePerson(
                personId = "person-001",
                displayName = com.ootd.ai.ui.GarmentUiCatalog.personDisplayName("person-001"),
                catalogVersion = "",
                poseId = "",
                garmentCount = 0
            )
        }
        return byId.values.toList()
    }

    fun refreshShellSnapshot(targetPersonId: String? = null) {
        lookbookOutfits = lookbookStore.loadAll()
        customThumbMap = customStore.thumbnailFileMap()
        customMetaMap = customStore.visualMetaMap()
        customPersons = customStore.loadAll().filter { it.assetType == "person" }
        scope.launch {
            val endpoint = ServerEndpointPrefs.load(context, BuildConfig.OOTD_API_BASE_URL, BuildConfig.OOTD_API_TOKEN)
            val api = CatalogApi(endpoint.baseUrl, endpoint.token)
            val remoteRepo = RemotePackageRepository(context, api)
            val restored = runCatchingNotCancelling {
                if (targetPersonId != null) remoteRepo.restoreForPerson(targetPersonId)
                else remoteRepo.restoreLast()
            }.getOrNull()
            val effectivePid = targetPersonId ?: restored?.catalog?.personId ?: selectedPersonId
            val localFallback = if (effectivePid == "person-001") {
                runCatching { localRepo.loadActiveAssets() }.getOrNull()
            } else null
            val restoredAssets = restored?.toActiveAssets()
            val base = when {
                restoredAssets == null -> localFallback
                localFallback != null &&
                    restoredAssets.personId == localFallback.personId &&
                    (restoredAssets.catalogVersion.contains("fixture", ignoreCase = true) ||
                        (localFallback.catalogVersion.contains("ecommerce", ignoreCase = true) &&
                            restoredAssets.garments.size < localFallback.garments.size)) -> localFallback
                else -> restoredAssets
            }
            if (base != null) {
                selectedPersonId = base.personId.ifBlank { effectivePid }
                activeAssets = customStore.mergeInto(base)
            }
            val remoteList = runCatchingNotCancelling {
                withContext(Dispatchers.IO) { api.persons() }
            }.getOrDefault(emptyList())
            availablePersons = mergeAvailablePersons(remoteList, remoteRepo.listCachedPersons(), activeAssets)
        }
    }

    LaunchedEffect(Unit) {
        refreshShellSnapshot()
    }

    var lastBackPressMs by remember { mutableLongStateOf(0L) }
    BackHandler {
        when {
            route !is AppRoute.MainShell -> {
                route = AppRoute.MainShell
                refreshShellSnapshot()
            }
            currentTab != MainTab.GALLERY -> {
                currentTab = MainTab.GALLERY
            }
            else -> {
                val now = System.currentTimeMillis()
                if (now - lastBackPressMs < 2000L) {
                    (context as? Activity)?.finish()
                } else {
                    lastBackPressMs = now
                    Toast.makeText(context, "再按一次返回退出衣序", Toast.LENGTH_SHORT).show()
                }
            }
        }
    }

    fun syncRemoteFromShell(targetPersonId: String = selectedPersonId) {
        if (syncing) return
        syncing = true
        syncErr = null
        syncMsg = "正在连接服务端…"
        scope.launch {
            val endpoint = ServerEndpointPrefs.load(context, BuildConfig.OOTD_API_BASE_URL, BuildConfig.OOTD_API_TOKEN)
            val api = CatalogApi(endpoint.baseUrl, endpoint.token)
            val repo = RemotePackageRepository(context, api)
            val remotePersons = runCatchingNotCancelling {
                withContext(Dispatchers.IO) { api.persons() }
            }.getOrNull()
            runCatchingNotCancelling {
                repo.sync(personId = targetPersonId) { syncMsg = it }
            }.onSuccess { pkg ->
                runCatchingNotCancelling { repo.publishActive(pkg) }
                selectedPersonId = pkg.catalog.personId
                activeAssets = customStore.mergeInto(pkg.toActiveAssets())
                availablePersons = mergeAvailablePersons(remotePersons.orEmpty(), repo.listCachedPersons(), activeAssets)
                syncMsg = "已同步 ${com.ootd.ai.ui.GarmentUiCatalog.personDisplayName(pkg.catalog.personId)}（共 ${pkg.catalog.garments.size} 件）"
            }.onFailure { t ->
                if (remotePersons != null) {
                    availablePersons = mergeAvailablePersons(remotePersons, repo.listCachedPersons(), activeAssets)
                }
                syncErr = t.message?.takeIf { it.isNotBlank() } ?: "连接服务端失败"
                syncMsg = null
            }
            syncing = false
        }
    }

    fun selectPerson(personId: String) {
        if (personId.isBlank() || personId == selectedPersonId) return
        selectedPersonId = personId
        syncErr = null
        syncMsg = null
        scope.launch {
            val endpoint = ServerEndpointPrefs.load(context, BuildConfig.OOTD_API_BASE_URL, BuildConfig.OOTD_API_TOKEN)
            val api = CatalogApi(endpoint.baseUrl, endpoint.token)
            val repo = RemotePackageRepository(context, api)
            val cached = runCatchingNotCancelling { repo.restoreForPerson(personId) }.getOrNull()
            if (cached != null) {
                runCatchingNotCancelling { repo.publishActive(cached) }
                activeAssets = customStore.mergeInto(cached.toActiveAssets())
                availablePersons = mergeAvailablePersons(availablePersons, repo.listCachedPersons(), activeAssets)
            } else {
                syncRemoteFromShell(personId)
            }
        }
    }

    fun handleReconstructSucceeded(targetPersonId: String, publishedAssetId: String?) {
        val pid = targetPersonId.ifBlank { selectedPersonId }
        if (syncing) return
        syncing = true
        syncErr = null
        syncMsg = "正在同步新生成的 3D 衣服…"
        scope.launch {
            val endpoint = ServerEndpointPrefs.load(context, BuildConfig.OOTD_API_BASE_URL, BuildConfig.OOTD_API_TOKEN)
            val api = CatalogApi(endpoint.baseUrl, endpoint.token)
            val repo = RemotePackageRepository(context, api)
            val remotePersons = runCatchingNotCancelling {
                withContext(Dispatchers.IO) { api.persons() }
            }.getOrNull()
            runCatchingNotCancelling {
                repo.sync(personId = pid) { syncMsg = it }
            }.onSuccess { pkg ->
                runCatchingNotCancelling { repo.publishActive(pkg) }
                selectedPersonId = pkg.catalog.personId
                activeAssets = customStore.mergeInto(pkg.toActiveAssets())
                availablePersons = mergeAvailablePersons(remotePersons.orEmpty(), repo.listCachedPersons(), activeAssets)
                syncMsg = "已同步 ${com.ootd.ai.ui.GarmentUiCatalog.personDisplayName(pkg.catalog.personId)} 的新衣服"
                val garmentIds = publishedAssetId
                    ?.takeIf { it.isNotBlank() && !it.startsWith("person-") && it != pkg.catalog.personId }
                    ?.let { listOf(it) }
                    ?: emptyList()
                route = AppRoute.TryOn(
                    TryOnLaunchConfig(
                        initialGarmentIds = garmentIds,
                        openAiTab = false,
                        initialPersonId = pkg.catalog.personId
                    )
                )
            }.onFailure { t ->
                syncErr = t.message?.takeIf { it.isNotBlank() } ?: "同步新衣服失败"
                syncMsg = null
            }
            syncing = false
        }
    }

    AnimatedContent(
        targetState = route,
        modifier = Modifier.fillMaxSize(),
        contentKey = { it::class },
        transitionSpec = {
            when {
                // 3D 试衣间与相机采集页承载 SurfaceView/CameraX，用轻缩放+淡入淡出避免原生图层横移拖影
                targetState.isHeavySurface() || initialState.isHeavySurface() -> ContentTransform(
                    targetContentEnter = fadeIn(tween(240, easing = OotdSilkyEasing)) +
                        scaleIn(tween(260, easing = OotdSilkyEasing), initialScale = 0.965f),
                    initialContentExit = fadeOut(tween(190)),
                    targetContentZIndex = if (targetState.isHeavySurface()) 1f else 0f,
                    sizeTransform = null
                )
                // 返回主页壳层：当前二级页在上层向右滑出，主页从左侧 20% 视差回弹就位
                targetState is AppRoute.MainShell -> ContentTransform(
                    targetContentEnter = slideInHorizontally(
                        animationSpec = tween(300, easing = OotdSilkyEasing)
                    ) { -(it * 0.20f).toInt() } + fadeIn(tween(240, easing = OotdSilkyEasing)),
                    initialContentExit = slideOutHorizontally(
                        animationSpec = tween(300, easing = OotdSilkyEasing)
                    ) { (it * 0.96f).toInt() } + fadeOut(tween(220, easing = OotdSilkyEasing)),
                    targetContentZIndex = -1f,
                    sizeTransform = null
                )
                // 推入二级页（设置 / 登录与安全中心 / 盲人语音穿搭台）：右侧滑入覆盖 + 背景左移视差
                else -> ContentTransform(
                    targetContentEnter = slideInHorizontally(
                        animationSpec = tween(320, easing = OotdSilkyEasing)
                    ) { (it * 0.96f).toInt() } + fadeIn(tween(220, easing = OotdSilkyEasing)),
                    initialContentExit = slideOutHorizontally(
                        animationSpec = tween(320, easing = OotdSilkyEasing)
                    ) { -(it * 0.20f).toInt() } + fadeOut(tween(240, easing = OotdSilkyEasing)),
                    targetContentZIndex = 1f,
                    sizeTransform = null
                )
            }
        },
        label = "AppRouteSilkyTransition"
    ) { r ->
    when (r) {
        is AppRoute.TryOn -> TryOnScreen(
            onBack = {
                route = AppRoute.MainShell
                refreshShellSnapshot(selectedPersonId)
            },
            launchConfig = r.config,
            selectedPersonId = selectedPersonId,
            availablePersons = availablePersons,
            onSelectPerson = { selectPerson(it) }
        )

        is AppRoute.CaptureGuide -> CaptureGuideScreen(
            onBack = {
                route = AppRoute.MainShell
                refreshShellSnapshot(selectedPersonId)
            },
            availablePersons = availablePersons,
            initialPersonId = selectedPersonId,
            onReconstructSucceeded = { pid, aid -> handleReconstructSucceeded(pid, aid) }
        )

        is AppRoute.AccountAuth -> {
            val ep = ServerEndpointPrefs.load(context, BuildConfig.OOTD_API_BASE_URL, BuildConfig.OOTD_API_TOKEN)
            AccountAuthScreen(
                initialBaseUrl = ep.baseUrl,
                accountMode = appSettings.accountMode,
                initialTab = r.initialTab,
                sessionStore = authStore,
                avatarRefreshTick = avatarRefreshTick,
                onAvatarUpdated = { avatarRefreshTick++ },
                onBack = {
                    route = AppRoute.MainShell
                    refreshShellSnapshot(selectedPersonId)
                },
                onOpenSettings = {
                    route = AppRoute.Settings
                },
                onSpeakCue = { msg ->
                    if (appSettings.blindModeEnabled && appSettings.blindAutoAnnounce) {
                        blindController.speak(msg, flush = true)
                    }
                },
                onSessionChanged = { next ->
                    authSession = next
                    if (next != null && next.baseUrl != LocalSecureAccountEngine.LOCAL_BASE_URL) {
                        ServerEndpointPrefs.save(
                            context,
                            rawUrl = next.baseUrl,
                            rawToken = next.session.accessToken,
                            defaultUrl = BuildConfig.OOTD_API_BASE_URL,
                            defaultToken = BuildConfig.OOTD_API_TOKEN
                        )
                    } else if (next == null) {
                        ServerEndpointPrefs.save(
                            context,
                            rawUrl = ep.baseUrl,
                            rawToken = "",
                            defaultUrl = BuildConfig.OOTD_API_BASE_URL,
                            defaultToken = BuildConfig.OOTD_API_TOKEN
                        )
                    }
                }
            )
        }

        is AppRoute.Settings -> SettingsScreen(
            settings = appSettings,
            settingsStore = settingsStore,
            onUpdateSettings = onUpdateSettings,
            onBack = { route = AppRoute.MainShell },
            onOpenBlindAssistant = { route = AppRoute.BlindAssistant },
            onOpenPrivacyCenter = { route = AppRoute.AccountAuth(AccountCenterTab.PRIVACY) },
            onTestBlindVoice = { rate ->
                blindController.setSpeechRate(rate)
                blindController.vibrate(HapticCue.TAP, appSettings.blindHapticLevel)
                blindController.speak("你好，这是衣序盲人语音助手当前语速试听。配色协调、摸衣找衣一目了然。", flush = true)
            }
        )

        is AppRoute.BlindAssistant -> BlindAssistantScreen(
            availableGarments = activeAssets?.garments.orEmpty(),
            settings = appSettings,
            controller = blindController,
            onUpdateSpeechRate = { rate -> onUpdateSettings(appSettings.copy(blindSpeechRate = rate)) },
            onOpenIn3DTryOn = { gids ->
                route = AppRoute.TryOn(
                    TryOnLaunchConfig(
                        initialPersonId = selectedPersonId,
                        initialGarmentIds = gids,
                        openAiTab = false
                    )
                )
            },
            onBack = { route = AppRoute.MainShell }
        )

        is AppRoute.RackShowroom -> RackShowroomScreen(
            onBack = { route = AppRoute.MainShell },
            onTryOnGarment = { linkedAssetId ->
                route = AppRoute.TryOn(
                    TryOnLaunchConfig(
                        initialPersonId = selectedPersonId,
                        initialGarmentIds = listOf(linkedAssetId),
                        openAiTab = false
                    )
                )
            }
        )

        is AppRoute.Store -> Box(
            modifier = Modifier
                .fillMaxSize()
                .background(OotdAlabaster)
                .statusBarsPadding()
                .navigationBarsPadding()
        ) {
            StoreScreen(
                currentPresetId = selectedPersonId,
                onBack = { route = AppRoute.MainShell },
                onTryOnProduct = { prod ->
                    val ref = com.ootd.ai.data.StoreGarmentRef.fromStoreProduct(prod)
                    route = AppRoute.TryOn(
                        TryOnLaunchConfig(
                            initialPersonId = selectedPersonId,
                            initialGarmentIds = listOf(prod.assetId),
                            openAiTab = false,
                            initialStoreGarments = listOf(ref)
                        )
                    )
                },
                modifier = Modifier.fillMaxSize()
            )
        }

        is AppRoute.Wardrobe -> Box(
            modifier = Modifier
                .fillMaxSize()
                .background(OotdAlabaster)
                .statusBarsPadding()
                .navigationBarsPadding()
        ) {
            WardrobeScreen(
                assets = activeAssets,
                customThumbMap = customThumbMap,
                customMetaMap = customMetaMap,
                customPersons = customPersons,
                syncing = syncing,
                syncMessage = syncMsg,
                syncError = syncErr,
                onBack = {
                    route = AppRoute.MainShell
                    refreshShellSnapshot(selectedPersonId)
                },
                onSyncRemote = { syncRemoteFromShell(selectedPersonId) },
                onOpenRackShowroom = { route = AppRoute.RackShowroom },
                selectedPersonId = selectedPersonId,
                availablePersons = availablePersons,
                onSelectPerson = { selectPerson(it) },
                onReconstructSucceeded = { pid, aid -> handleReconstructSucceeded(pid, aid) },
                onTryGarment = { g ->
                    pendingGalleryOutfit = PendingGalleryOutfitRequest(
                        requestId = System.currentTimeMillis(),
                        garmentIds = listOf(g.assetId),
                        title = g.label.ifBlank { "我的单品" }
                    )
                    currentTab = MainTab.GALLERY
                    route = AppRoute.MainShell
                },
                onOpenTryOn = {
                    currentTab = MainTab.GALLERY
                    route = AppRoute.MainShell
                },
                onCreateFromPhoto = { templateId, slot, displayName, chestOnly, photoUri, syncToServer ->
                    withContext(Dispatchers.IO) {
                        runCatching {
                            val base = activeAssets
                                ?: throw IllegalStateException("请先等待衣橱基础资产加载完成")
                            val matchedTemplate = base.garments.firstOrNull {
                                it.assetId == templateId && it.slot == slot
                            } ?: base.garments.firstOrNull { it.assetId == templateId }
                                ?: throw IllegalStateException("当前衣橱缺少对应 3D 版型模板，请切换模板或先同步目录")
                            val templatePath = matchedTemplate.path
                            val bmp = context.contentResolver.openInputStream(photoUri)?.use {
                                BitmapFactory.decodeStream(it)
                            } ?: throw IllegalStateException("无法解码选择的衣服照片")

                            val created = customStore.createGarmentFromPhoto(
                                templatePath = templatePath,
                                photoBitmap = bmp,
                                displayName = displayName,
                                slot = slot,
                                chestPrintOnly = chestOnly
                            )
                            bmp.recycle()
                            if (syncToServer) {
                                val endpoint = ServerEndpointPrefs.load(context, BuildConfig.OOTD_API_BASE_URL, BuildConfig.OOTD_API_TOKEN)
                                val api = CatalogApi(endpoint.baseUrl, endpoint.token)
                                api.uploadAsset(
                                    personId = base.personId,
                                    assetType = "garment",
                                    displayName = displayName,
                                    slot = slot,
                                    tags = listOf("custom"),
                                    glbBytes = File(created.glbPath).readBytes()
                                )
                            }
                            refreshShellSnapshot()
                            GarmentOption(
                                assetId = created.assetId,
                                label = created.displayName,
                                path = created.glbPath,
                                slot = created.slot,
                                layer = if (created.slot == LayeredOutfitState.SLOT_OUTERWEAR) 2 else 1
                            )
                        }
                    }
                },
                onImportCustomGlb = { assetType, slot, displayName, glbUri, syncToServer ->
                    withContext(Dispatchers.IO) {
                        runCatching {
                            val raw = context.contentResolver.openInputStream(glbUri)?.use { it.readBytes() }
                                ?: throw IllegalStateException("无法读取所选三维模型文件")
                            val item = customStore.importCustomGlb(
                                rawBytes = raw,
                                assetType = assetType,
                                displayName = displayName,
                                slot = slot
                            )
                            if (syncToServer) {
                                val endpoint = ServerEndpointPrefs.load(context, BuildConfig.OOTD_API_BASE_URL, BuildConfig.OOTD_API_TOKEN)
                                val api = CatalogApi(endpoint.baseUrl, endpoint.token)
                                val pid = activeAssets?.personId ?: selectedPersonId
                                api.uploadAsset(
                                    personId = pid,
                                    assetType = assetType,
                                    displayName = displayName,
                                    slot = slot,
                                    tags = listOf("custom"),
                                    glbBytes = File(item.glbPath).readBytes()
                                )
                            }
                            refreshShellSnapshot()
                            item.assetId
                        }
                    }
                },
                onActivateCustomPerson = { pid ->
                    customStore.setActivePerson(pid)
                    refreshShellSnapshot()
                },
                onDeleteCustomAsset = { aid ->
                    customStore.deleteItem(aid)
                    refreshShellSnapshot()
                },
                modifier = Modifier.fillMaxSize()
            )
        }

        is AppRoute.MainShell -> {
            val navCs = MaterialTheme.colorScheme
            val layoutMetrics = LocalOotdLayoutMetrics.current
            val selectTab: (MainTab) -> Unit = { tab ->
                currentTab = tab
                if (appSettings.blindModeEnabled) {
                    blindController.vibrate(HapticCue.SWITCH, appSettings.blindHapticLevel)
                    if (appSettings.blindAutoAnnounce) {
                        blindController.speak("已切换到${tab.title}页面", flush = true)
                    }
                } else if (appSettings.hapticFeedbackEnabled) {
                    blindController.vibrate(HapticCue.TAP, "light")
                }
            }

            @Composable
            fun MainTabContent(contentModifier: Modifier) {
                // 保持空间画廊（唯一 Filament 3D 引擎）跨底栏 Tab 常驻保活：
                // 切去「搭配集」「我的」再切回「画廊」0ms 秒显，杜绝销毁重建引擎导致的人台反复慢加载与卡没。
                Box(modifier = contentModifier) {
                    SpatialGalleryScreen(
                        activeAssets = activeAssets,
                        customThumbMap = customThumbMap,
                        customMetaMap = customMetaMap,
                        blindModeEnabled = appSettings.blindModeEnabled,
                        warmSensitivityRaw = appSettings.warmSensitivity,
                        pendingOutfitRequest = pendingGalleryOutfit,
                        onConsumePendingOutfit = { pendingGalleryOutfit = null },
                        onUpdateWarmSensitivity = { nextSens ->
                            onUpdateSettings(appSettings.copy(warmSensitivity = nextSens))
                        },
                        onSpeakBlindCue = { msg ->
                            if (appSettings.blindModeEnabled && appSettings.blindAutoAnnounce) {
                                blindController.speak(msg, flush = true)
                            }
                        },
                        onVibrateBlindCue = { cue ->
                            if (appSettings.blindModeEnabled) {
                                blindController.vibrate(cue, appSettings.blindHapticLevel)
                            } else if (appSettings.hapticFeedbackEnabled) {
                                blindController.vibrate(cue, "light")
                            }
                        },
                        onSaveToLookbook = { outfit ->
                            lookbookStore.saveOutfit(outfit)
                            lookbookOutfits = lookbookStore.loadAll()
                        },
                        onOpenWardrobeUpload = {
                            if (route is AppRoute.MainShell) route = AppRoute.Wardrobe
                        },
                        onOpenCaptureGuide = {
                            if (route is AppRoute.MainShell) route = AppRoute.CaptureGuide
                        },
                        onOpenBlindAssistant = {
                            if (route is AppRoute.MainShell) route = AppRoute.BlindAssistant
                        },
                        onRetryLoad = { refreshShellSnapshot(selectedPersonId) },
                        isVisibleToUser = currentTab == MainTab.GALLERY,
                        modifier = Modifier.fillMaxSize()
                    )

                    AnimatedContent(
                        targetState = currentTab,
                        modifier = Modifier.fillMaxSize(),
                        transitionSpec = {
                            if (targetState == MainTab.GALLERY || initialState == MainTab.GALLERY) {
                                ContentTransform(
                                    targetContentEnter = fadeIn(tween(200, easing = OotdSilkyEasing)),
                                    initialContentExit = fadeOut(tween(150)),
                                    sizeTransform = null
                                )
                            } else {
                                val forward = targetState.ordinal >= initialState.ordinal
                                val enterOffset: (Int) -> Int = { if (forward) (it * 0.16f).toInt() else -(it * 0.16f).toInt() }
                                val exitOffset: (Int) -> Int = { if (forward) -(it * 0.12f).toInt() else (it * 0.12f).toInt() }
                                ContentTransform(
                                    targetContentEnter = slideInHorizontally(
                                        animationSpec = tween(260, easing = OotdSilkyEasing),
                                        initialOffsetX = enterOffset
                                    ) + fadeIn(tween(210, easing = OotdSilkyEasing)),
                                    initialContentExit = slideOutHorizontally(
                                        animationSpec = tween(200, easing = OotdSilkyEasing),
                                        targetOffsetX = exitOffset
                                    ) + fadeOut(tween(150)),
                                    sizeTransform = null
                                )
                            }
                        },
                        label = "MainTabOverlayTransition"
                    ) { tab ->
                        when (tab) {
                            MainTab.GALLERY -> Box(modifier = Modifier.fillMaxSize())

                            MainTab.LOOKBOOK -> Box(
                                modifier = Modifier
                                    .fillMaxSize()
                                    .background(OotdAlabaster)
                                    .clickable(
                                        indication = null,
                                        interactionSource = remember { MutableInteractionSource() },
                                        onClick = {}
                                    )
                            ) {
                                LookbookScreen(
                                    outfits = lookbookOutfits,
                                    assets = activeAssets,
                                    customThumbMap = customThumbMap,
                                    customMetaMap = customMetaMap,
                                    onApplyOutfit = { outfit ->
                                        pendingGalleryOutfit = PendingGalleryOutfitRequest(
                                            requestId = System.currentTimeMillis(),
                                            garmentIds = outfit.garmentIds,
                                            title = outfit.title
                                        )
                                        selectTab(MainTab.GALLERY)
                                    },
                                    onDeleteOutfit = { id ->
                                        lookbookOutfits = lookbookStore.deleteCustomOutfit(id)
                                    },
                                    onEnterTryOn = { selectTab(MainTab.GALLERY) },
                                    modifier = Modifier.fillMaxSize()
                                )
                            }

                            MainTab.MINE -> Box(
                                modifier = Modifier
                                    .fillMaxSize()
                                    .background(OotdAlabaster)
                                    .clickable(
                                        indication = null,
                                        interactionSource = remember { MutableInteractionSource() },
                                        onClick = {}
                                    )
                            ) {
                                ProfileScreen(
                                    authSession = authSession,
                                    settings = appSettings,
                                    garmentCount = activeAssets?.garments?.size ?: 0,
                                    savedLookCount = lookbookOutfits.size,
                                    avatarRefreshTick = avatarRefreshTick,
                                    currentBodyDisplayName = TryOnViewModel.bodyDisplayLabel(appSettings.defaultBodyPreset),
                                    onAvatarUpdated = { avatarRefreshTick++ },
                                    onOpenLoginOrAccount = { tabTarget ->
                                        if (route is AppRoute.MainShell) route = AppRoute.AccountAuth(tabTarget)
                                    },
                                    onOpenSettings = {
                                        if (route is AppRoute.MainShell) route = AppRoute.Settings
                                    },
                                    onOpenBlindAssistant = {
                                        if (route is AppRoute.MainShell) route = AppRoute.BlindAssistant
                                    },
                                    onToggleBlindMode = { enabled ->
                                        onUpdateSettings(appSettings.copy(blindModeEnabled = enabled))
                                    },
                                    onOpenCaptureGuide = {
                                        if (route is AppRoute.MainShell) route = AppRoute.CaptureGuide
                                    },
                                    onOpenTryOn = { selectTab(MainTab.GALLERY) },
                                    onOpenStore = {
                                        if (route is AppRoute.MainShell) route = AppRoute.Store
                                    },
                                    onOpenWardrobe = {
                                        if (route is AppRoute.MainShell) route = AppRoute.Wardrobe
                                    },
                                    onOpenLookbook = { currentTab = MainTab.LOOKBOOK },
                                    modifier = Modifier.fillMaxSize()
                                )
                            }
                        }
                    }
                }
            }

            if (layoutMetrics.useNavigationRail) {
                // M3 Adaptive 宽屏（平板/折叠屏/横屏演示）：左侧光学液态玻璃悬浮导航轨 + 主内容区
                Row(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(navCs.background)
                ) {
                    LiquidGlassSurface(
                        shape = LiquidOvalDockShape,
                        isWideOvalDock = true,
                        elevation = 12.dp,
                        contentAlignment = Alignment.Center,
                        modifier = Modifier
                            .statusBarsPadding()
                            .navigationBarsPadding()
                            .padding(start = OotdSpacing.Space150, top = OotdSpacing.Space150, bottom = OotdSpacing.Space150)
                            .width(82.dp)
                            .fillMaxHeight()
                    ) {
                        Column(
                            modifier = Modifier
                                .fillMaxHeight()
                                .padding(vertical = OotdSpacing.Space200, horizontal = OotdSpacing.Space075),
                            verticalArrangement = Arrangement.spacedBy(OotdSpacing.Space100, Alignment.CenterVertically),
                            horizontalAlignment = Alignment.CenterHorizontally
                        ) {
                            MainTab.entries.forEach { tab ->
                                LiquidGlassNavItem(
                                    tab = tab,
                                    selected = tab == currentTab,
                                    highContrast = appSettings.effectiveHighContrast,
                                    darkTheme = appSettings.effectiveDarkTheme,
                                    showOwnPill = true,
                                    onClick = { selectTab(tab) },
                                    modifier = Modifier.fillMaxWidth()
                                )
                            }
                        }
                    }

                    CompositionLocalProvider(LocalOotdBottomDockInset provides 0.dp) {
                        MainTabContent(
                            contentModifier = Modifier
                                .weight(1f)
                                .fillMaxHeight()
                                .statusBarsPadding()
                                .navigationBarsPadding()
                        )
                    }
                }
            } else {
                // 手机竖屏：真穿透式光学液态玻璃底部悬浮坞（列表内容直接滚动穿过玻璃下方产生边缘透镜折射）
                LiquidGlassBackdropHost(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(navCs.background),
                    overlay = {
                        LiquidGlassSurface(
                            shape = LiquidOvalDockShape,
                            isWideOvalDock = true,
                            elevation = 14.dp,
                            modifier = Modifier
                                .align(Alignment.BottomCenter)
                                .navigationBarsPadding()
                                .padding(horizontal = OotdSpacing.Space150, vertical = OotdSpacing.Space100)
                                .fillMaxWidth()
                        ) {
                            BoxWithConstraints(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(horizontal = OotdSpacing.Space150, vertical = OotdSpacing.Space075)
                            ) {
                                val tabCount = MainTab.entries.size
                                val slotWidth = maxWidth / tabCount
                                val targetLeft = slotWidth * currentTab.ordinal
                                val targetRight = targetLeft + slotWidth
                                var prevTabOrdinal by remember { mutableStateOf(currentTab.ordinal) }
                                val movingRight = currentTab.ordinal >= prevTabOrdinal
                                LaunchedEffect(currentTab.ordinal) {
                                    prevTabOrdinal = currentTab.ordinal
                                }

                                // 液态水滴双弹簧拉伸：前缘更敏捷、尾缘弹性拖曳，切页时呈真实水珠拉丝滑移并柔和回弹
                                val leadingSpec = spring<Dp>(dampingRatio = 0.64f, stiffness = 540f)
                                val trailingSpec = spring<Dp>(dampingRatio = 0.56f, stiffness = 280f)
                                val animLeft by animateDpAsState(
                                    targetValue = targetLeft,
                                    animationSpec = if (movingRight) trailingSpec else leadingSpec,
                                    label = "liquidDropLeft"
                                )
                                val animRight by animateDpAsState(
                                    targetValue = targetRight,
                                    animationSpec = if (movingRight) leadingSpec else trailingSpec,
                                    label = "liquidDropRight"
                                )
                                val dropWidth = (animRight - animLeft).coerceAtLeast(slotWidth)
                                val stretchRatio = ((dropWidth - slotWidth) / slotWidth).coerceIn(0f, 1.2f)
                                val activeIndicatorBlue = when {
                                    appSettings.effectiveHighContrast -> navCs.primary
                                    appSettings.effectiveDarkTheme -> Color(0xFF7FB8D9)
                                    else -> Color(0xFF2F5D8A)
                                }
                                val morphPillColor = when {
                                    appSettings.effectiveHighContrast -> navCs.primaryContainer
                                    appSettings.effectiveDarkTheme -> Color.White.copy(alpha = 0.14f)
                                    else -> Color(0xFF2F5D8A).copy(alpha = 0.08f)
                                }
                                // V2 北欧画廊轻雾化 Dock 选中滑块（随 1.5×–2.0× 大字号自动增高，零裁切）
                                val isLargeDockFont = LocalDensity.current.fontScale >= 1.45f
                                val dockPillHeight = if (isLargeDockFont) 66.dp else 52.dp
                                Box(
                                    modifier = Modifier
                                        .offset { IntOffset(animLeft.roundToPx(), 0) }
                                        .width(dropWidth)
                                        .height(dockPillHeight)
                                        .graphicsLayer {
                                            scaleY = 1f - stretchRatio * 0.05f
                                        }
                                        .clip(LiquidCapsuleShape)
                                        .background(morphPillColor),
                                    contentAlignment = Alignment.BottomCenter
                                ) {
                                    Box(
                                        modifier = Modifier
                                            .padding(bottom = 3.dp)
                                            .width(22.dp)
                                            .height(3.dp)
                                            .clip(RoundedCornerShape(50))
                                            .background(activeIndicatorBlue)
                                    )
                                }

                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceEvenly,
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    MainTab.entries.forEach { tab ->
                                        LiquidGlassNavItem(
                                            tab = tab,
                                            selected = tab == currentTab,
                                            highContrast = appSettings.effectiveHighContrast,
                                            darkTheme = appSettings.effectiveDarkTheme,
                                            showOwnPill = false,
                                            onClick = { selectTab(tab) },
                                            modifier = Modifier.weight(1f)
                                        )
                                    }
                                }
                            }
                        }
                    }
                ) {
                    val dockInset = if (LocalDensity.current.fontScale >= 1.45f) 110.dp else 96.dp
                    CompositionLocalProvider(LocalOotdBottomDockInset provides dockInset) {
                        MainTabContent(
                            contentModifier = Modifier
                                .fillMaxSize()
                                .statusBarsPadding()
                                .navigationBarsPadding()
                        )
                    }
                }
            }
        }
    }
    }
}

@Composable
private fun LiquidGlassNavItem(
    tab: MainTab,
    selected: Boolean,
    highContrast: Boolean,
    darkTheme: Boolean,
    showOwnPill: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier
) {
    val navCs = MaterialTheme.colorScheme
    val activeColor = if (highContrast || darkTheme) navCs.primary else OotdAccentIndigo
    val idleColor = if (highContrast) navCs.onSurface else navCs.onSurfaceVariant
    val iconColor by animateColorAsState(
        targetValue = if (selected) activeColor else idleColor,
        animationSpec = tween(220, easing = OotdSilkyEasing),
        label = "navIconColor"
    )
    val pillBg by animateColorAsState(
        targetValue = when {
            !showOwnPill || !selected -> Color.Transparent
            highContrast -> navCs.primaryContainer
            darkTheme -> Color.White.copy(alpha = 0.14f)
            else -> Color(0xFF7CC2EC).copy(alpha = 0.24f)
        },
        animationSpec = tween(240, easing = OotdSilkyEasing),
        label = "navPillBg"
    )
    val iconScale by animateFloatAsState(
        targetValue = if (selected) 1.08f else 1.0f,
        animationSpec = spring(dampingRatio = 0.58f, stiffness = 580f),
        label = "navIconScale"
    )

    Column(
        modifier = modifier
            .defaultMinSize(minWidth = OotdTouchTarget.Min, minHeight = 52.dp)
            .clip(RoundedCornerShape(OotdRadius.Large))
            .background(pillBg)
            .clickable(
                role = Role.Tab,
                interactionSource = remember { MutableInteractionSource() },
                indication = null,
                onClick = onClick
            )
            .padding(vertical = OotdSpacing.Space075, horizontal = OotdSpacing.Space075),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center
    ) {
        Box(
            modifier = Modifier.graphicsLayer {
                scaleX = iconScale
                scaleY = iconScale
            }
        ) {
            when (tab) {
                MainTab.GALLERY -> OotdCompassIcon(iconColor, Modifier.size(22.dp))
                MainTab.LOOKBOOK -> OotdBookmarkIcon(iconColor, filled = selected, modifier = Modifier.size(22.dp))
                MainTab.MINE -> OotdPersonIcon(iconColor, filled = selected, modifier = Modifier.size(22.dp))
            }
        }
        Spacer(Modifier.height(3.dp))
        Text(
            text = tab.title,
            color = iconColor,
            fontSize = 11.5.sp,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
            maxLines = 1
        )
    }
}
