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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.LocalContext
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
import com.ootd.ai.ui.HomeScreen
import com.ootd.ai.ui.LayeredOutfitState
import com.ootd.ai.ui.LookbookScreen
import com.ootd.ai.ui.ProfileScreen
import com.ootd.ai.ui.RackShowroomScreen
import com.ootd.ai.ui.SettingsScreen
import com.ootd.ai.ui.StoreScreen
import com.ootd.ai.ui.TryOnLaunchConfig
import com.ootd.ai.ui.TryOnScreen
import com.ootd.ai.ui.WardrobeScreen
import com.ootd.ai.ui.components.LiquidGlassBackdropHost
import com.ootd.ai.ui.components.LiquidGlassSurface
import com.ootd.ai.ui.components.LiquidGlassTone
import com.ootd.ai.ui.components.OotdBookmarkIcon
import com.ootd.ai.ui.components.OotdCompassIcon
import com.ootd.ai.ui.components.OotdHangerIcon
import com.ootd.ai.ui.components.OotdPersonIcon
import com.ootd.ai.ui.components.OotdShopBagIcon
import com.ootd.ai.ui.theme.AndroidTheme
import com.ootd.ai.ui.theme.LocalOotdBottomDockInset
import com.ootd.ai.ui.theme.LocalOotdLayoutMetrics
import com.ootd.ai.ui.theme.OotdChampagneSoft
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdNavy
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdTouchTarget
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

/**
 * 「衣序」主入口与三 Tab 工作室壳层：
 * - 灵感首页（场景卡 + 3D 入口 + 三步引导）
 * - 数字衣橱（L1/L2 分槽位成衣展示与一键试穿）
 * - 搭配灵感集（精选与收藏穿搭一键上身）
 * - 全屏 3D 试衣工作室（TryOnScreen）与 3D 采集引导（CaptureGuideScreen）
 */
internal sealed interface AppRoute {
    data object MainShell : AppRoute
    data class TryOn(val config: TryOnLaunchConfig = TryOnLaunchConfig()) : AppRoute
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
    HOME("灵感"),
    STORE("发现"),
    WARDROBE("衣橱"),
    LOOKBOOK("搭配"),
    MINE("我的")
}

class AppShellViewModel : ViewModel() {
    internal val routeState = mutableStateOf<AppRoute>(AppRoute.MainShell)
    internal val currentTabState = mutableStateOf(MainTab.HOME)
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
            blindController.speak("盲人语音穿搭模式已开启，高对比大字号和触觉反馈已生效。你可以随时点击进入语音穿搭台。", flush = true)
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
            val base = restored?.toActiveAssets()
                ?: if (effectivePid == "person-001") runCatching { localRepo.loadActiveAssets() }.getOrNull() else null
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
            currentTab != MainTab.HOME -> {
                currentTab = MainTab.HOME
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
        syncMsg = "正在拉取云端重建资产…"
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
                syncMsg = "已同步 ${com.ootd.ai.ui.GarmentUiCatalog.personDisplayName(pkg.catalog.personId)} 新建资产"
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
                syncErr = t.message?.takeIf { it.isNotBlank() } ?: "同步云端重建资产失败"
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

            fun launchTryOnSafely(config: TryOnLaunchConfig) {
                if (route is AppRoute.MainShell) {
                    route = AppRoute.TryOn(config)
                }
            }

            @Composable
            fun MainTabContent(contentModifier: Modifier) {
                AnimatedContent(
                    targetState = currentTab,
                    modifier = contentModifier,
                    transitionSpec = {
                        val forward = targetState.ordinal >= initialState.ordinal
                        val enterOffset: (Int) -> Int = { if (forward) (it * 0.16f).toInt() else -(it * 0.16f).toInt() }
                        val exitOffset: (Int) -> Int = { if (forward) -(it * 0.12f).toInt() else (it * 0.12f).toInt() }
                        ContentTransform(
                            targetContentEnter = slideInHorizontally(
                                animationSpec = tween(280, easing = OotdSilkyEasing),
                                initialOffsetX = enterOffset
                            ) + fadeIn(tween(230, easing = OotdSilkyEasing)),
                            initialContentExit = slideOutHorizontally(
                                animationSpec = tween(220, easing = OotdSilkyEasing),
                                targetOffsetX = exitOffset
                            ) + fadeOut(tween(160)),
                            sizeTransform = null
                        )
                    },
                    label = "MainTabSilkyTransition"
                ) { tab ->
                    when (tab) {
                        MainTab.HOME -> HomeScreen(
                            onEnterTryOn = { launchTryOnSafely(TryOnLaunchConfig(initialPersonId = selectedPersonId)) },
                            onEnterCaptureGuide = {
                                if (route is AppRoute.MainShell) route = AppRoute.CaptureGuide
                            },
                            onOpenRackShowroom = {
                                if (route is AppRoute.MainShell) route = AppRoute.RackShowroom
                            },
                            onOpenBlindAssistant = {
                                if (route is AppRoute.MainShell) route = AppRoute.BlindAssistant
                            },
                            blindModeEnabled = appSettings.blindModeEnabled,
                            onLaunchTryOnWithConfig = { cfg -> launchTryOnSafely(cfg) },
                            onOpenWardrobe = { currentTab = MainTab.WARDROBE },
                            onOpenLookbook = { currentTab = MainTab.LOOKBOOK },
                            onRetryLoad = { refreshShellSnapshot(selectedPersonId) },
                            activeAssets = activeAssets,
                            customThumbMap = customThumbMap,
                            customMetaMap = customMetaMap,
                            assetsLoading = activeAssets == null && syncErr == null,
                            syncError = syncErr,
                            savedLookCount = lookbookOutfits.size,
                            modifier = Modifier.fillMaxSize()
                        )

                        MainTab.STORE -> StoreScreen(
                            currentPresetId = selectedPersonId,
                            onTryOnProduct = { prod ->
                                // V2.1 P0-09/P0-10：传递完整 StoreGarmentRef（保留商家/来源/尺码表），
                                // 禁止点击瞬间提前上报试穿事件，统一交由 TryOnScreen 在 Filament 首帧确认后以稳定 event_id 幂等上报。
                                val ref = com.ootd.ai.data.StoreGarmentRef.fromStoreProduct(prod)
                                launchTryOnSafely(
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

                        MainTab.WARDROBE -> WardrobeScreen(
                            assets = activeAssets,
                            customThumbMap = customThumbMap,
                            customMetaMap = customMetaMap,
                            customPersons = customPersons,
                            syncing = syncing,
                            syncMessage = syncMsg,
                            syncError = syncErr,
                            onSyncRemote = { syncRemoteFromShell(selectedPersonId) },
                            onOpenRackShowroom = {
                                if (route is AppRoute.MainShell) route = AppRoute.RackShowroom
                            },
                            selectedPersonId = selectedPersonId,
                            availablePersons = availablePersons,
                            onSelectPerson = { selectPerson(it) },
                            onReconstructSucceeded = { pid, aid -> handleReconstructSucceeded(pid, aid) },
                            onTryGarment = { g ->
                                route = AppRoute.TryOn(
                                    TryOnLaunchConfig(
                                        initialGarmentIds = listOf(g.assetId),
                                        openAiTab = false,
                                        initialPersonId = selectedPersonId
                                    )
                                )
                            },
                            onOpenTryOn = { route = AppRoute.TryOn(TryOnLaunchConfig(initialPersonId = selectedPersonId)) },
                            onCreateFromPhoto = { templateId, slot, displayName, chestOnly, photoUri, syncToServer ->
                                withContext(Dispatchers.IO) {
                                    runCatching {
                                        val base = activeAssets
                                            ?: throw IllegalStateException("请先等待衣橱基础资产加载完成")
                                        val matchedTemplate = base.garments.firstOrNull {
                                            it.assetId == templateId && it.slot == slot
                                        } ?: base.garments.firstOrNull { it.assetId == templateId }
                                            ?: throw IllegalStateException("当前衣橱缺少对应 3D 版型模板（$templateId），请切换模板或先同步目录")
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
                                            ?: throw IllegalStateException("无法读取所选 .glb 文件")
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

                        MainTab.LOOKBOOK -> LookbookScreen(
                            outfits = lookbookOutfits,
                            assets = activeAssets,
                            customThumbMap = customThumbMap,
                            customMetaMap = customMetaMap,
                            onApplyOutfit = { outfit ->
                                launchTryOnSafely(
                                    TryOnLaunchConfig(
                                        initialPersonId = selectedPersonId,
                                        initialScene = outfit.scene.ifBlank { "上班" },
                                        initialPreference = outfit.preference.ifBlank { "优先浅色" },
                                        initialGarmentIds = outfit.garmentIds,
                                        openAiTab = false
                                    )
                                )
                            },
                            onDeleteOutfit = { id ->
                                lookbookOutfits = lookbookStore.deleteCustomOutfit(id)
                            },
                            onEnterTryOn = { route = AppRoute.TryOn(TryOnLaunchConfig(initialPersonId = selectedPersonId)) },
                            modifier = Modifier.fillMaxSize()
                        )

                        MainTab.MINE -> ProfileScreen(
                            authSession = authSession,
                            settings = appSettings,
                            garmentCount = activeAssets?.garments?.size ?: 0,
                            savedLookCount = lookbookOutfits.size,
                            avatarRefreshTick = avatarRefreshTick,
                            onAvatarUpdated = { avatarRefreshTick++ },
                            onOpenLoginOrAccount = { tab ->
                                if (route is AppRoute.MainShell) route = AppRoute.AccountAuth(tab)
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
                            onOpenWardrobe = { currentTab = MainTab.WARDROBE },
                            onOpenLookbook = { currentTab = MainTab.LOOKBOOK },
                            modifier = Modifier.fillMaxSize()
                        )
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
                        shape = RoundedCornerShape(OotdRadius.Dock),
                        cornerRadius = OotdRadius.Dock,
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
                            shape = RoundedCornerShape(OotdRadius.Dock),
                            cornerRadius = OotdRadius.Dock,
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
                                    .padding(horizontal = OotdSpacing.Space075, vertical = OotdSpacing.Space075)
                            ) {
                                val tabCount = MainTab.entries.size
                                val slotWidth = maxWidth / tabCount
                                val indicatorX by animateDpAsState(
                                    targetValue = slotWidth * currentTab.ordinal,
                                    animationSpec = spring(dampingRatio = 0.72f, stiffness = 460f),
                                    label = "liquidDockIndicatorX"
                                )
                                val morphPillColor = when {
                                    appSettings.effectiveHighContrast -> navCs.primaryContainer
                                    appSettings.effectiveDarkTheme -> Color.White.copy(alpha = 0.14f)
                                    else -> Color(0xFF7CC2EC).copy(alpha = 0.22f)
                                }
                                // 弹簧滑移液态选中指示胶囊
                                Box(
                                    modifier = Modifier
                                        .offset { IntOffset(indicatorX.roundToPx(), 0) }
                                        .width(slotWidth)
                                        .height(52.dp)
                                        .clip(RoundedCornerShape(OotdRadius.Large))
                                        .background(morphPillColor)
                                )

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
                    CompositionLocalProvider(LocalOotdBottomDockInset provides 96.dp) {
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
            .defaultMinSize(minHeight = 52.dp)
            .clip(RoundedCornerShape(OotdRadius.Large))
            .background(pillBg)
            .clickable(
                role = Role.Tab,
                interactionSource = remember { MutableInteractionSource() },
                indication = null,
                onClick = onClick
            )
            .padding(vertical = OotdSpacing.Space075, horizontal = OotdSpacing.Space050),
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
                MainTab.HOME -> OotdCompassIcon(iconColor, Modifier.size(21.dp))
                MainTab.STORE -> OotdShopBagIcon(iconColor, filled = selected, modifier = Modifier.size(21.dp))
                MainTab.WARDROBE -> OotdHangerIcon(iconColor, Modifier.size(21.dp))
                MainTab.LOOKBOOK -> OotdBookmarkIcon(iconColor, filled = selected, modifier = Modifier.size(21.dp))
                MainTab.MINE -> OotdPersonIcon(iconColor, filled = selected, modifier = Modifier.size(21.dp))
            }
        }
        Spacer(Modifier.height(3.dp))
        Text(
            text = tab.title,
            color = iconColor,
            fontSize = 11.sp,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
            maxLines = 1
        )
    }
}
