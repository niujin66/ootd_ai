package com.ootd.ai.ui

import android.graphics.Bitmap
import android.graphics.Rect
import android.graphics.RenderEffect
import android.graphics.Shader
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.view.PixelCopy
import androidx.activity.ComponentActivity
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.ContentTransform
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asComposeRenderEffect
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.clipRect
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.boundsInWindow
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.positionInWindow
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.zIndex
import androidx.lifecycle.ViewModelProvider
import com.ootd.ai.BuildConfig
import com.ootd.ai.accessibility.HapticCue
import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.AdaptiveAssetCache
import com.ootd.ai.data.CatalogApi
import com.ootd.ai.data.FitEvaluateResponse
import com.ootd.ai.data.GarmentAdaptRequest
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.data.RecommendationRequest
import com.ootd.ai.data.SavedOutfit
import com.ootd.ai.data.ServerEndpointPrefs
import com.ootd.ai.data.StoreFavoriteStore
import com.ootd.ai.data.StoreGarmentRef
import com.ootd.ai.data.StoreProduct
import com.ootd.ai.ui.components.AiStylistBottomGalleryCard
import com.ootd.ai.ui.components.CompareGarmentQuickStrip
import com.ootd.ai.ui.components.DiurnalTimelineGlassBar
import com.ootd.ai.ui.components.FilamentStageMode
import com.ootd.ai.ui.components.FilamentTryOnStage
import com.ootd.ai.ui.components.FloatingGarmentOverlay
import com.ootd.ai.ui.components.FloatingGarmentShadowLayer
import com.ootd.ai.ui.components.FloatingLiveMotionState
import com.ootd.ai.ui.components.sharePointerInputWithSiblings
import com.ootd.ai.ui.components.GoOutWeatherGlassCard
import com.ootd.ai.ui.components.LightweightMannequinCompareOverlay
import com.ootd.ai.ui.components.LiquidGlassBackdropHost
import com.ootd.ai.ui.components.LiquidGlassSurface
import com.ootd.ai.ui.components.LiquidGlassTone
import com.ootd.ai.ui.components.MannequinFrontTopBar
import com.ootd.ai.ui.components.MyWardrobeGarmentGrid
import com.ootd.ai.ui.components.NordicGalleryStageBackdrop
import com.ootd.ai.ui.components.NordicStageVariant
import com.ootd.ai.ui.components.OotdBookmarkIcon
import com.ootd.ai.ui.components.OotdSunIcon
import com.ootd.ai.ui.components.OotdVoiceWaveIcon
import com.ootd.ai.ui.components.PhysicalInertiaRack
import com.ootd.ai.ui.components.RackFrontTopBar
import com.ootd.ai.ui.components.ShopECommerceGrid
import com.ootd.ai.ui.components.ShopQuickFilterStrip
import com.ootd.ai.ui.components.SpatialBodyPopover
import com.ootd.ai.ui.components.SpatialFitGlassCard
import com.ootd.ai.ui.components.SpatialRackCatalogMapper
import com.ootd.ai.ui.components.SpatialRackItem
import com.ootd.ai.ui.components.TryOnStageSnapshot
import com.ootd.ai.ui.components.WardrobeMixHeaderStrip
import com.ootd.ai.ui.components.rememberWindowGyroParallax
import com.ootd.ai.ui.spatial.CompareEaseMetrics
import com.ootd.ai.ui.spatial.FloatingGarmentNarrator
import com.ootd.ai.ui.spatial.FloatingGarmentPhase
import com.ootd.ai.ui.spatial.FloatingGarmentPhysics
import com.ootd.ai.ui.spatial.FloatingGarmentReducer
import com.ootd.ai.ui.spatial.FloatingGarmentState
import com.ootd.ai.ui.spatial.FloatingGarmentTarget
import com.ootd.ai.ui.spatial.FloatingModelVramLedger
import com.ootd.ai.ui.spatial.FloatingRectPx
import com.ootd.ai.ui.spatial.FloatingSourceOrigin
import com.ootd.ai.ui.spatial.GestureOwner
import com.ootd.ai.ui.spatial.GoOutWeatherEngine
import com.ootd.ai.ui.spatial.MannequinCompareReducer
import com.ootd.ai.ui.spatial.MannequinCompareState
import com.ootd.ai.ui.spatial.MyRackViewMode
import com.ootd.ai.ui.spatial.OrbitalSwapMath
import com.ootd.ai.ui.spatial.PhysicalRailSource
import com.ootd.ai.ui.spatial.RackContextMode
import com.ootd.ai.ui.spatial.SpatialAccessibilityNarrator
import com.ootd.ai.ui.spatial.SpatialGalleryReducer
import com.ootd.ai.ui.spatial.SpatialGalleryState
import com.ootd.ai.ui.spatial.StageFocusMode
import com.ootd.ai.ui.spatial.WarmSensitivity
import com.ootd.ai.ui.spatial.WeatherMood
import com.ootd.ai.ui.theme.LocalOotdBottomDockInset
import com.ootd.ai.ui.theme.LocalOotdDarkTheme
import com.ootd.ai.ui.theme.LocalOotdHighContrast
import com.ootd.ai.ui.theme.LocalOotdLayoutMetrics
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdAlabaster
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdOnInk
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdTouchTarget
import io.github.sceneview.SurfaceType
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.util.UUID
import kotlin.math.roundToInt

private val OrbitalEasing = CubicBezierEasing(0.18f, 0.88f, 0.28f, 1.0f)
private const val ORBIT_DURATION_MS = 1350
private const val GO_OUT_PLEAT_DURATION_MS = 680

/** 由搭配集（Lookbook）直接回流到统一空间画廊的待换装整套请求。 */
data class PendingGalleryOutfitRequest(
    val requestId: Long,
    val garmentIds: List<String>,
    val title: String = ""
)

/**
 * 衣序统一空间画廊主屏（核心组件已拆分为 `SpatialGalleryTopBars.kt`、`SpatialGalleryBottomCards.kt`、`SpatialBodySheet.kt`、`GoOutAndCompareOverlays.kt`）：
 * 1. **单 3D 管线 + 原生 TextureView**：全屏唯一 `FilamentTryOnStage(SurfaceType.TextureSurface)`，严格服从 `zIndex`、真高斯后景散景与 60% 实时 AGSL 折射；
 * 2. **纯净舞台 1:1 毫米级对比工作台**：触发对比前瞬隐 HUD 仅截舞台 `Rect`、`interactionLocked` 锁机位、顶部单行秒切尺码/换件对比、底部单一「选码决策卡」；
 * 3. **首页直达「3D 定制人台」**：顶栏「我的▾ / 标准▾」展开 60% 玻璃身材弹出层并直达 `CaptureGuideScreen`；
 * 4. **搭配集无缝回流**：`pendingOutfitRequest` 按 `bottom + inner_top → outerwear` 严格 3 槽位上身并回到人台前景。
 */
@Composable
fun SpatialGalleryScreen(
    activeAssets: ActiveAssets?,
    customThumbMap: Map<String, String> = emptyMap(),
    customMetaMap: Map<String, GarmentVisualMeta> = emptyMap(),
    blindModeEnabled: Boolean = false,
    warmSensitivityRaw: String = "normal",
    pendingOutfitRequest: PendingGalleryOutfitRequest? = null,
    onConsumePendingOutfit: () -> Unit = {},
    onUpdateWarmSensitivity: (String) -> Unit = {},
    onSpeakBlindCue: (String) -> Unit = {},
    onVibrateBlindCue: (HapticCue) -> Unit = {},
    onSaveToLookbook: (SavedOutfit) -> Unit = {},
    onOpenWardrobeUpload: () -> Unit = {},
    onOpenCaptureGuide: () -> Unit = {},
    onOpenBlindAssistant: () -> Unit = {},
    onRetryLoad: () -> Unit = {},
    isVisibleToUser: Boolean = true,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val density = LocalDensity.current
    val highContrast = LocalOotdHighContrast.current
    val darkTheme = LocalOotdDarkTheme.current
    val layoutMetrics = LocalOotdLayoutMetrics.current
    val bottomDockInset = LocalOotdBottomDockInset.current

    val viewModel = remember(context) {
        val activity = context as? ComponentActivity
        if (activity != null) ViewModelProvider(activity)[TryOnViewModel::class.java]
        else TryOnViewModel()
    }
    val favoriteStore = remember(context) { StoreFavoriteStore(context) }
    val adaptiveCache = remember(context) { AdaptiveAssetCache(File(context.filesDir, "v21_cache")) }

    fun buildApi(): CatalogApi {
        val ep = ServerEndpointPrefs.load(context, BuildConfig.OOTD_API_BASE_URL, BuildConfig.OOTD_API_TOKEN)
        return CatalogApi(ep.baseUrl, ep.token)
    }

    var spatialState by remember { mutableStateOf(SpatialGalleryState()) }
    val orbitAnim = remember { Animatable(0f) }

    // 首页「3D 定制人台」身材弹出层开关
    var bodySheetOpen by remember { mutableStateOf(false) }

    // 「出门（Go-Out）」建筑气象态（5 档晴/雨/风/雪/夜 + 600ms 灯光溶变 + 陀螺仪视差）+ 早晚温差穿脱时间轴
    var goOutActive by remember { mutableStateOf(false) }
    val goOutAnim = remember { Animatable(0f) }
    var weatherMood by remember { mutableStateOf(WeatherMood.SUNNY) }
    var prevWeatherMoodForLight by remember { mutableStateOf<WeatherMood?>(null) }
    val weatherLightDissolveAnim = remember { Animatable(1f) }
    LaunchedEffect(weatherMood) {
        val prev = prevWeatherMoodForLight
        if (prev != null && prev != weatherMood) {
            weatherLightDissolveAnim.snapTo(0f)
            weatherLightDissolveAnim.animateTo(
                targetValue = 1f,
                animationSpec = tween(durationMillis = 600, easing = FastOutSlowInEasing)
            )
        }
        prevWeatherMoodForLight = weatherMood
    }
    val outdoorWindowActive = goOutActive && isVisibleToUser && !highContrast && spatialState.focusMode == StageFocusMode.MANNEQUIN_FRONT
    val windowParallaxState = rememberWindowGyroParallax(enabled = outdoorWindowActive)
    var warmSensitivity by remember(warmSensitivityRaw) {
        mutableStateOf(WarmSensitivity.fromApiValue(warmSensitivityRaw))
    }
    var goOutPurpose by remember { mutableStateOf(GoOutWeatherEngine.PURPOSE_OPTIONS.first()) }
    var weatherTimelineProgress by remember { mutableFloatStateOf(0.22f) }
    var goOutReasonText by remember { mutableStateOf("按今天天气帮你配好出门穿搭。") }
    var goOutBusy by remember { mutableStateOf(false) }
    var goOutOuterwearRemembered by remember { mutableStateOf<GarmentOption?>(null) }
    var lastTimelineOuterwearOn by remember { mutableStateOf<Boolean?>(null) }
    var preGoOutSelection by remember { mutableStateOf<LayeredOutfitSelection?>(null) }
    var undoGoOutVisible by remember { mutableStateOf(false) }
    var goOutOutfitCycleIndex by remember { mutableIntStateOf(0) }

    // 纯净舞台精准对照状态（单 3D 管线 + 1:1 舞台 Rect 截取 + 相机锁定）
    var compareState by remember { mutableStateOf(MannequinCompareState()) }
    var compareBitmapA by remember { mutableStateOf<ImageBitmap?>(null) }
    var capturingCompareSnapshot by remember { mutableStateOf(false) }
    var stageWindowRect by remember { mutableStateOf<Rect?>(null) }
    var stageRootOffset by remember { mutableStateOf(Offset.Zero) }
    var stageLocalTopLeft by remember { mutableStateOf(Offset.Zero) }
    var myRackTabRectInStage by remember { mutableStateOf<FloatingRectPx?>(null) }

    // 2D → 3D 破框悬浮成衣 + 真 3D 世界坐标飞行 + 指数阻尼拖转 + 抛衣上台（零重组 GPU graphicsLayer + onFrame 驱动）
    var floatingState by remember { mutableStateOf(FloatingGarmentState()) }
    var prewarmFloatingPath by remember { mutableStateOf<String?>(null) }
    var loadedFloatingModelPath by remember { mutableStateOf<String?>(null) }
    val floatingLive = remember { FloatingLiveMotionState() }
    val floatingAnim = remember { Animatable(0f) }
    var floatingAnimJob by remember { mutableStateOf<Job?>(null) }
    var floatingRackItemMap by remember { mutableStateOf<Map<String, SpatialRackItem>>(emptyMap()) }
    val floatingVramLedger = remember { FloatingModelVramLedger() }

    // 仅在悬浮态激活时推进呼吸时钟（纯 2D 离线降级时同步驱动指数阻尼；真 3D 态由 SceneView.onFrame 按 vsync dt 驱动阻尼）
    LaunchedEffect(floatingState.phase, floatingState.using2dFallback) {
        if (floatingState.phase == FloatingGarmentPhase.LAUNCHING || floatingState.phase == FloatingGarmentPhase.FLOATING) {
            var lastNanos = withFrameNanos { it }
            while (true) {
                val now = withFrameNanos { it }
                val dt = ((now - lastNanos) / 1_000_000_000f).coerceIn(0f, 0.05f)
                lastNanos = now
                floatingLive.breathSec += dt
                if (floatingState.using2dFallback) {
                    floatingLive.stepDamping(dt)
                }
            }
        }
    }

    val timelineSnapshot = remember(weatherTimelineProgress, weatherMood, warmSensitivity) {
        GoOutWeatherEngine.evaluateTimeline(weatherTimelineProgress, weatherMood, warmSensitivity)
    }

    var storeProducts by remember { mutableStateOf<List<StoreProduct>>(emptyList()) }
    var favoriteProductIds by remember { mutableStateOf(favoriteStore.loadAll()) }
    var liveFitResponse by remember { mutableStateOf<FitEvaluateResponse?>(null) }
    var extraGarmentOptions by remember { mutableStateOf<List<GarmentOption>>(emptyList()) }
    var stageSnapshot by remember { mutableStateOf(TryOnStageSnapshot()) }
    var sceneRetry by remember { mutableIntStateOf(0) }
    var cameraPitchNormalized by remember { mutableFloatStateOf(0f) }
    var cameraVisualZoom by remember { mutableFloatStateOf(1f) }
    var toastMessage by remember { mutableStateOf<String?>(null) }
    var aiSummaryText by remember { mutableStateOf<String?>(null) }
    var aiBusy by remember { mutableStateOf(false) }
    var activeAdaptJob by remember { mutableStateOf<Job?>(null) }
    var resetViewAction by remember { mutableStateOf<() -> Unit>({}) }

    // 绑定本地/远端资产到唯一 TryOnViewModel（保证单 3D 管线稳定、不重复重建）
    LaunchedEffect(activeAssets?.personId, activeAssets?.catalogVersion) {
        val assets = activeAssets ?: return@LaunchedEffect
        viewModel.bindSession(
            assets = assets,
            launchConfig = TryOnLaunchConfig(initialPersonId = assets.personId)
        )
    }

    // 拉取真实商城新款（/v1/store/products）
    LaunchedEffect(Unit) {
        val fetched = withContext(Dispatchers.IO) {
            runCatching { buildApi().storeProducts() }.getOrDefault(emptyList())
        }
        storeProducts = fetched
    }

    LaunchedEffect(toastMessage) {
        if (toastMessage != null) {
            delay(2200)
            toastMessage = null
        }
    }

    LaunchedEffect(undoGoOutVisible) {
        if (undoGoOutVisible) {
            delay(2400)
            undoGoOutVisible = false
        }
    }

    // 实时合身度评估（POST /v1/fit/evaluate），驱动人台前景左侧 FIT · 适中玻璃卡与对比决策卡
    val activeSlot = viewModel.activeSlot
    val activeAssetId = viewModel.selection.idFor(activeSlot)
    LaunchedEffect(activeSlot, activeAssetId, viewModel.selectedPresetId, storeProducts) {
        val aid = activeAssetId
        val matchedProd = storeProducts.firstOrNull { it.assetId == aid }
        if (matchedProd == null) {
            liveFitResponse = null
            return@LaunchedEffect
        }
        val pid = viewModel.selectedPresetId
        val eval = withContext(Dispatchers.IO) {
            runCatching {
                buildApi().evaluateFit(
                    productId = matchedProd.productId,
                    presetId = if (pid.lowercase().startsWith("preset-")) pid else "preset-m"
                )
            }.getOrNull()
        }
        liveFitResponse = eval
    }

    // 实时解析当前尺码的三项余量（优先使用服务端真实数据，缺省使用尺码步进基准确保对比 Δ 实时响应）
    fun currentEaseMetricsFor(slotKey: String = viewModel.activeSlot): CompareEaseMetrics {
        val sz = viewModel.sizeForSlot(slotKey)
        val fallback = GoOutWeatherEngine.estimateSizeEaseMetrics(sz)
        val slotState = viewModel.slotAdaptationState[slotKey]
        val shoulder = slotState?.easeCm?.get("shoulder_cm")
            ?: liveFitResponse?.details?.firstOrNull { it.region.contains("shoulder", true) || it.region.contains("肩") }?.easeCm
            ?: fallback.shoulderCm
        val chest = slotState?.easeCm?.get("chest_cm")
            ?: liveFitResponse?.details?.firstOrNull { it.region.contains("chest", true) || it.region.contains("胸") }?.easeCm
            ?: fallback.chestCm
        val waistHip = slotState?.easeCm?.get("waist_cm")
            ?: liveFitResponse?.details?.firstOrNull {
                it.region.contains("waist", true) || it.region.contains("hip", true) || it.region.contains("腰") || it.region.contains("臀")
            }?.easeCm
            ?: fallback.waistHipCm
        return CompareEaseMetrics(shoulderCm = shoulder, chestCm = chest, waistHipCm = waistHip)
    }

    fun exitCompareCleanly() {
        compareState = MannequinCompareReducer.exit()
        compareBitmapA = null
        capturingCompareSnapshot = false
    }

    // 发起同房双焦点环绕动画（620ms，严格互锁）
    fun orbitTo(target: StageFocusMode, onSettled: (() -> Unit)? = null) {
        if (spatialState.focusMode == target && !spatialState.isOrbitTransitioning) {
            onSettled?.invoke()
            return
        }
        val next = SpatialGalleryReducer.requestFocusMode(spatialState, target)
        if (next === spatialState) return
        bodySheetOpen = false
        spatialState = next
        if (target == StageFocusMode.RACK_FRONT && compareState.active) {
            exitCompareCleanly()
        }
        if (target == StageFocusMode.MANNEQUIN_FRONT) {
            prewarmFloatingPath = null
            loadedFloatingModelPath = null
            if (floatingState.isActive || floatingState.isPreparing) {
                floatingAnimJob?.cancel()
                floatingState = FloatingGarmentState()
            }
        }
        val targetVal = if (target == StageFocusMode.RACK_FRONT) 1f else 0f
        scope.launch {
            orbitAnim.animateTo(
                targetValue = targetVal,
                animationSpec = tween(durationMillis = ORBIT_DURATION_MS, easing = OrbitalEasing)
            )
            spatialState = SpatialGalleryReducer.onOrbitSettled(spatialState)
            onVibrateBlindCue(HapticCue.SWITCH)
            onSpeakBlindCue(SpatialAccessibilityNarrator.announceFocusMode(target, spatialState.rackMode))
            onSettled?.invoke()
        }
    }

    // 搭配集（Lookbook）无缝回流至空间画廊：严格遵守 bottom + inner_top 先于 outerwear 的 3 槽位顺序
    LaunchedEffect(pendingOutfitRequest?.requestId, activeAssets) {
        val req = pendingOutfitRequest ?: return@LaunchedEffect
        val assets = activeAssets ?: return@LaunchedEffect
        if (compareState.active) exitCompareCleanly()
        bodySheetOpen = false

        val allGarments = assets.garments + extraGarmentOptions
        val requested = req.garmentIds.mapNotNull { gid -> allGarments.firstOrNull { it.assetId == gid } }
        val bottom = requested.firstOrNull { it.slot == LayeredOutfitState.SLOT_BOTTOM }
        val inner = requested.firstOrNull { it.slot == LayeredOutfitState.SLOT_INNER_TOP }
        val outer = requested.firstOrNull { it.slot == LayeredOutfitState.SLOT_OUTERWEAR }

        bottom?.let { viewModel.selectGarment(it, toggleOffOuterwear = false) }
        inner?.let { viewModel.selectGarment(it, toggleOffOuterwear = false) }
        if (outer != null) {
            delay(80L)
            viewModel.selectGarment(outer, toggleOffOuterwear = false)
        } else if (requested.isNotEmpty()) {
            viewModel.clearSlot(LayeredOutfitState.SLOT_OUTERWEAR)
        }

        if (spatialState.focusMode != StageFocusMode.MANNEQUIN_FRONT) {
            orbitTo(StageFocusMode.MANNEQUIN_FRONT)
        }
        val titleText = req.title.ifBlank { "所选搭配" }
        toastMessage = "已换上「$titleText」"
        onVibrateBlindCue(HapticCue.SUCCESS)
        onSpeakBlindCue("已经帮你换上「$titleText」。")
        onConsumePendingOutfit()
    }

    // 「出门」模式：带真实天气调用 POST /v1/recommendations，并在人台原地逐层换装（先内搭+下装，再按温度叠穿外套）
    fun triggerGoOutRecommendation(
        targetMood: WeatherMood = weatherMood,
        targetSensitivity: WarmSensitivity = warmSensitivity,
        targetPurpose: String = goOutPurpose,
        targetTimelineP: Float = weatherTimelineProgress,
        cycleSeed: Int = goOutOutfitCycleIndex
    ) {
        val assets = activeAssets ?: return
        val snap = GoOutWeatherEngine.evaluateTimeline(targetTimelineP, targetMood, targetSensitivity)
        goOutBusy = true
        scope.launch {
            val payload = GoOutWeatherEngine.buildWeatherPayload(targetMood, targetTimelineP)
            val prefText = buildString {
                append(targetMood.displayName)
                append(" · 体感")
                append(targetSensitivity.label)
                append(" · ")
                append(if (snap.shouldWearOuterwear) "建议加外套" else "单穿正好")
                if (cycleSeed > 0) append(" · 换一套方案$cycleSeed")
            }
            val remoteRes = withContext(Dispatchers.IO) {
                runCatching {
                    buildApi().recommend(
                        RecommendationRequest(
                            requestId = "goout-${UUID.randomUUID().toString().take(8)}",
                            personId = assets.personId,
                            catalogVersion = assets.catalogVersion,
                            scene = targetPurpose,
                            preference = prefText,
                            weather = payload,
                            weatherCity = targetMood.defaultCity
                        )
                    )
                }.getOrNull()
            }
            goOutBusy = false

            val remoteIds = remoteRes?.outfitGarmentIds?.takeIf { it.isNotEmpty() }
                ?: listOfNotNull(remoteRes?.garmentId?.takeIf { it.isNotBlank() })
            val chosenGarments: List<GarmentOption> = if (remoteRes != null && !remoteRes.isNoMatch && remoteIds.isNotEmpty()) {
                goOutReasonText = remoteRes.reason.ifBlank {
                    "${targetMood.defaultCity} ${snap.tempC.roundToInt()}°C（${targetSensitivity.label}），按${targetPurpose}帮你配好了这身。"
                }
                remoteIds.mapNotNull { id -> assets.garments.firstOrNull { it.assetId == id } }
            } else {
                val inners = assets.garments.filter { it.slot == LayeredOutfitState.SLOT_INNER_TOP }
                val bottoms = assets.garments.filter { it.slot == LayeredOutfitState.SLOT_BOTTOM }
                val outers = assets.garments.filter { it.slot == LayeredOutfitState.SLOT_OUTERWEAR }
                val pickedInner = inners.getOrNull(cycleSeed % inners.size.coerceAtLeast(1))
                val pickedBottom = bottoms.getOrNull(cycleSeed % bottoms.size.coerceAtLeast(1))
                val pickedOuter = outers.getOrNull((cycleSeed + targetMood.ordinal) % outers.size.coerceAtLeast(1))
                goOutReasonText = when {
                    targetMood == WeatherMood.SNOWY && snap.shouldWearOuterwear ->
                        "${targetMood.defaultCity} ${snap.tempC.roundToInt()}°C 下雪偏冷，${targetPurpose}出门建议穿厚外套保暖。"
                    snap.shouldWearOuterwear ->
                        "${targetMood.defaultCity} ${snap.tempC.roundToInt()}°C 有点凉，${targetPurpose}出门建议加件外套。"
                    else ->
                        "${targetMood.defaultCity} ${snap.tempC.roundToInt()}°C 挺舒服，单穿打底加长裤正好。"
                }
                listOfNotNull(pickedInner, pickedBottom, pickedOuter)
            }

            val baseLayer = chosenGarments.filter { it.slot != LayeredOutfitState.SLOT_OUTERWEAR }
            val chosenOuter = chosenGarments.firstOrNull { it.slot == LayeredOutfitState.SLOT_OUTERWEAR }
                ?: assets.garments.firstOrNull { it.slot == LayeredOutfitState.SLOT_OUTERWEAR }
            goOutOuterwearRemembered = chosenOuter

            baseLayer.forEach { g -> viewModel.selectGarment(g, toggleOffOuterwear = false) }
            delay(140L)
            if (snap.shouldWearOuterwear && chosenOuter != null) {
                viewModel.selectGarment(chosenOuter, toggleOffOuterwear = false)
            } else {
                viewModel.clearSlot(LayeredOutfitState.SLOT_OUTERWEAR)
            }
            lastTimelineOuterwearOn = snap.shouldWearOuterwear

            val wornSummary = GarmentUiCatalog.orderedForReading(viewModel.selection, assets.garments)
                .joinToString("、") { GarmentUiCatalog.resolveVisualMeta(it, customMetaMap, assets.catalogVersion).shortName }
                .ifBlank { "当前造型" }
            onVibrateBlindCue(HapticCue.SUCCESS)
            onSpeakBlindCue(
                SpatialAccessibilityNarrator.announceGoOutEntered(
                    mood = targetMood,
                    snapshot = snap,
                    sensitivity = targetSensitivity,
                    outfitSummary = wornSummary
                )
            )
        }
    }

    fun enterGoOutMode() {
        if (goOutActive) return
        bodySheetOpen = false
        val startGoOut: () -> Unit = {
            if (compareState.active) exitCompareCleanly()
            preGoOutSelection = viewModel.selection
            undoGoOutVisible = false
            goOutActive = true
            scope.launch {
                goOutAnim.animateTo(
                    targetValue = 1f,
                    animationSpec = tween(durationMillis = GO_OUT_PLEAT_DURATION_MS, easing = OrbitalEasing)
                )
            }
            triggerGoOutRecommendation()
        }
        if (spatialState.focusMode == StageFocusMode.RACK_FRONT) {
            orbitTo(StageFocusMode.MANNEQUIN_FRONT, onSettled = startGoOut)
        } else {
            startGoOut()
        }
    }

    fun exitGoOutMode() {
        if (!goOutActive) return
        goOutActive = false
        undoGoOutVisible = true
        scope.launch {
            goOutAnim.animateTo(
                targetValue = 0f,
                animationSpec = tween(durationMillis = GO_OUT_PLEAT_DURATION_MS, easing = OrbitalEasing)
            )
        }
        onVibrateBlindCue(HapticCue.SWITCH)
        onSpeakBlindCue("已经回到室内试衣间，刚才配好的出门衣服给你留着了。")
    }

    fun handleTimelineScrub(newProgress: Float) {
        weatherTimelineProgress = newProgress.coerceIn(0f, 1f)
        val snap = GoOutWeatherEngine.evaluateTimeline(weatherTimelineProgress, weatherMood, warmSensitivity)
        if (lastTimelineOuterwearOn != snap.shouldWearOuterwear) {
            lastTimelineOuterwearOn = snap.shouldWearOuterwear
            val assets = activeAssets
            val outer = goOutOuterwearRemembered
                ?: assets?.garments?.firstOrNull { it.slot == LayeredOutfitState.SLOT_OUTERWEAR }
            if (snap.shouldWearOuterwear && outer != null) {
                viewModel.selectGarment(outer, toggleOffOuterwear = false)
            } else {
                viewModel.clearSlot(LayeredOutfitState.SLOT_OUTERWEAR)
            }
            val outerName = outer?.let { g ->
                GarmentUiCatalog.resolveVisualMeta(g, customMetaMap, assets?.catalogVersion.orEmpty()).shortName
            }
            onVibrateBlindCue(HapticCue.SWITCH)
            onSpeakBlindCue(SpatialAccessibilityNarrator.announceTimelineOuterwearChange(snap, outerName))
        }
    }

    /**
     * 纯净舞台精准对比入口（彻底杜绝 HUD 重影与身体错位）：
     * 1. 先瞬隐 HUD 2 帧拿到不含任何按钮/Dock 的纯净舞台画面；
     * 2. 使用 `PixelCopy.request(window, stageWindowRect, bmp, ...)` 精准只截 `FilamentTryOnStage` 容器像素矩形；
     * 3. 启用 `interactionLocked = true` 锁死相机角度与倍率，并将快照 A 按 `ContentScale.FillBounds` 1:1 叠在同一舞台容器上。
     */
    fun toggleCompareMode() {
        if (compareState.active) {
            exitCompareCleanly()
            onSpeakBlindCue("已退出尺码与混搭对比。")
            return
        }
        if (capturingCompareSnapshot) return
        bodySheetOpen = false

        val assets = activeAssets
        val sz = viewModel.sizeForSlot(activeSlot)
        val summary = if (assets != null) {
            GarmentUiCatalog.orderedForReading(viewModel.selection, assets.garments)
                .joinToString("·") { GarmentUiCatalog.resolveVisualMeta(it, customMetaMap, assets.catalogVersion).miniName }
                .ifBlank { "当前造型" }
        } else "当前造型"
        val metricsA = currentEaseMetricsFor(activeSlot)
        val easeText = "胸围 +${String.format("%.1f", metricsA.chestCm)}cm"
        val frozenSelection = viewModel.selection
        val frozenSizes = viewModel.selectedSizeBySlot.toMap()

        scope.launch {
            // 1. 瞬隐所有 HUD 与辅助弧线，等待 2 帧合成纯净舞台画面
            capturingCompareSnapshot = true
            withFrameNanos { }
            withFrameNanos { }
            delay(36L)

            val activity = context as? ComponentActivity
            val window = activity?.window
            val srcRect = stageWindowRect?.let { Rect(it) }

            fun finishActivate(captured: ImageBitmap?) {
                compareBitmapA = captured
                compareState = MannequinCompareReducer.captureAndStart(
                    label = summary,
                    sizeLabel = "${sz}码",
                    easeSummary = easeText,
                    selection = frozenSelection,
                    sizesBySlot = frozenSizes,
                    shoulderCm = metricsA.shoulderCm,
                    chestCm = metricsA.chestCm,
                    waistHipCm = metricsA.waistHipCm
                )
                capturingCompareSnapshot = false
                toastMessage = "已留好 ${sz} 码对比，点上方可以换尺码或换衣服"
                onVibrateBlindCue(HapticCue.TAP)
                onSpeakBlindCue("已固定 ${sz} 码作对比，点上方可以换别的尺码或衣服比一比。")
            }

            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && window != null && srcRect != null && srcRect.width() > 32 && srcRect.height() > 32) {
                val maxEdge = 1280f
                val downscale = (maxEdge / maxOf(srcRect.width(), srcRect.height()).toFloat()).coerceAtMost(1f)
                val bw = (srcRect.width() * downscale).roundToInt().coerceAtLeast(64)
                val bh = (srcRect.height() * downscale).roundToInt().coerceAtLeast(64)
                val bmp = Bitmap.createBitmap(bw, bh, Bitmap.Config.ARGB_8888)
                val requested = runCatching {
                    PixelCopy.request(
                        window,
                        srcRect,
                        bmp,
                        { res ->
                            if (res == PixelCopy.SUCCESS) {
                                finishActivate(bmp.asImageBitmap())
                            } else {
                                bmp.recycle()
                                finishActivate(null)
                            }
                        },
                        Handler(Looper.getMainLooper())
                    )
                }.isSuccess
                if (!requested) {
                    bmp.recycle()
                    finishActivate(null)
                }
            } else {
                finishActivate(null)
            }
        }
    }

    // 选码决策：就选 A（应用快照 A 的造型与各槽位尺码并退出对比）
    fun applyCompareChoiceA() {
        val decision = MannequinCompareReducer.chooseA(compareState)
        val assets = activeAssets
        val allGarments = (assets?.garments.orEmpty()) + extraGarmentOptions
        decision.appliedSizesBySlot?.forEach { (slot, sz) ->
            viewModel.selectSize(sz, slot)
        }
        decision.appliedSelection?.let { selA ->
            // 严格先下装/内搭再外套，若 A 无外套则收起外套
            listOf(
                LayeredOutfitState.SLOT_BOTTOM,
                LayeredOutfitState.SLOT_INNER_TOP,
                LayeredOutfitState.SLOT_OUTERWEAR
            ).forEach { slot ->
                val aid = selA.idFor(slot)
                val opt = aid?.let { id -> allGarments.firstOrNull { it.assetId == id } }
                if (opt != null) viewModel.selectGarment(opt, toggleOffOuterwear = false)
                else if (slot == LayeredOutfitState.SLOT_OUTERWEAR) viewModel.clearSlot(slot)
            }
        }
        compareState = decision.nextState
        compareBitmapA = null
        toastMessage = "已选这套衣服和尺码"
        onVibrateBlindCue(HapticCue.SUCCESS)
        onSpeakBlindCue("已为你选好这套衣服和尺码。")
    }

    // 选码决策：保留当前方案并退出对比
    fun applyCompareChoiceB() {
        val decision = MannequinCompareReducer.chooseB(compareState)
        compareState = decision.nextState
        compareBitmapA = null
        toastMessage = "已保留现在这套"
        onVibrateBlindCue(HapticCue.SUCCESS)
        onSpeakBlindCue("已为你保留现在这套衣服。")
    }

    // 静默同步换装到唯一 3D 人台，严格遵守 3 槽位顺序与 R02 回滚
    fun applyRackItemSilentlyToMannequin(item: SpatialRackItem) {
        val assets = activeAssets ?: return
        val existing = assets.garments.firstOrNull { it.assetId == item.assetId }
        val option = existing ?: GarmentOption(
            assetId = item.assetId,
            label = item.title,
            path = item.storeProduct?.assetUrl.orEmpty(),
            slot = item.slot,
            layer = if (item.slot == LayeredOutfitState.SLOT_OUTERWEAR) 2 else 1,
            coversSlots = if (item.slot == LayeredOutfitState.SLOT_OUTERWEAR) {
                listOf(LayeredOutfitState.SLOT_INNER_TOP)
            } else emptyList()
        )
        if (existing == null && option.path.isNotBlank()) {
            extraGarmentOptions = (extraGarmentOptions.filterNot { it.assetId == option.assetId } + option)
        }

        if (existing != null || option.path.isNotBlank()) {
            viewModel.selectActiveSlot(option.slot)
            viewModel.selectGarment(option, toggleOffOuterwear = false)
        }

        spatialState = if (item.isShopNew) {
            SpatialGalleryReducer.pinShopGarment(spatialState, option.slot, option.assetId)
        } else {
            SpatialGalleryReducer.applyWardrobeGarment(spatialState, option.slot)
        }

        val prod = item.storeProduct ?: return
        activeAdaptJob?.cancel()
        val gen = viewModel.nextAdaptationGeneration()
        val targetBodyId = viewModel.selectedPresetId
        val targetSize = viewModel.sizeForSlot(option.slot)
        val isPreset = targetBodyId.lowercase().startsWith("preset-")
        activeAdaptJob = scope.launch {
            runCatching {
                val api = buildApi()
                val resp = withContext(Dispatchers.IO) {
                    api.adaptGarment(
                        GarmentAdaptRequest(
                            productId = prod.productId,
                            size = targetSize,
                            presetId = if (isPreset) targetBodyId else null,
                            personId = if (!isPreset) targetBodyId else null
                        )
                    )
                }
                if (gen != viewModel.adaptationGeneration) return@launch
                val cached = adaptiveCache.getValidFile(adaptiveCache.adaptiveFile(resp.cacheKey), resp.glbSha256)
                val glbFile = cached ?: withContext(Dispatchers.IO) {
                    val bytes = api.downloadGlbBytes(resp.adaptedAssetUrl)
                    adaptiveCache.commitAtomic(adaptiveCache.adaptiveFile(resp.cacheKey), bytes, resp.glbSha256)
                }
                if (gen != viewModel.adaptationGeneration) return@launch
                val ref = StoreGarmentRef.fromStoreProduct(prod, targetSize)
                val nextRefs = viewModel.storeGarmentRefBySlot + (option.slot to ref)
                val nextPaths = viewModel.slotPathOverrides + (option.slot to glbFile.absolutePath)
                val nextStates = viewModel.slotAdaptationState + (
                    option.slot to SlotAdaptationState(
                        status = SlotAdaptStatus.READY,
                        size = targetSize,
                        productId = prod.productId,
                        cacheKey = resp.cacheKey,
                        localGlbPath = glbFile.absolutePath,
                        glbSha256 = resp.glbSha256,
                        easeCm = resp.easeCm,
                        recommendedAlternative = resp.recommendedAlternative,
                        layerConflictLevel = resp.layerConflictLevel,
                        recommendedClientAction = resp.recommendedClientAction,
                        layerConflictReasons = resp.layerConflictReasons
                    )
                )
                viewModel.commitStagedOutfit(
                    expectedGen = gen,
                    bodyId = targetBodyId,
                    bodyLocalPath = viewModel.activeBodyLocalPathOverride,
                    bodyDigest = resp.bodyDigest,
                    stagedSelection = viewModel.selection,
                    stagedSizes = viewModel.selectedSizeBySlot,
                    stagedRefs = nextRefs,
                    stagedPaths = nextPaths,
                    stagedStates = nextStates,
                    focusSlot = option.slot
                )
            }
        }
    }

    fun applySizeOrPreset(size: String? = null, presetId: String? = null) {
        val targetSlot = viewModel.activeSlot
        val nextPreset = presetId ?: viewModel.selectedPresetId
        val nextSize = size ?: viewModel.sizeForSlot(targetSlot)
        if (presetId != null) viewModel.selectBodyPreset(presetId)
        if (size != null) viewModel.selectSize(size, targetSlot)

        val currentAid = viewModel.selection.idFor(targetSlot)
        val matchedProd = storeProducts.firstOrNull { it.assetId == currentAid }
        toastMessage = if (presetId != null) {
            "已切换至 ${TryOnViewModel.bodyDisplayLabel(nextPreset)}"
        } else {
            "已切换为 $nextSize 码"
        }
        if (matchedProd != null) {
            applyRackItemSilentlyToMannequin(
                SpatialRackCatalogMapper.fromStoreProducts(
                    listOf(matchedProd),
                    spatialState.pinnedShopGarmentIds,
                    activeAssets?.catalogVersion.orEmpty()
                ).first()
            )
        }
    }

    fun clearAllPinnedShopItems() {
        val cleared = SpatialGalleryReducer.clearPinnedShopGarments(spatialState)
        spatialState = cleared.state
        val assets = activeAssets
        if (assets != null && cleared.clearedSlots.isNotEmpty()) {
            val baseSel = LayeredOutfitState.initialSelection(assets.garments)
            cleared.clearedSlots.forEach { slot ->
                val fallbackId = baseSel.idFor(slot)
                val fallbackOpt = fallbackId?.let { id -> assets.garments.firstOrNull { it.assetId == id } }
                if (fallbackOpt != null) {
                    viewModel.selectGarment(fallbackOpt, toggleOffOuterwear = false)
                } else {
                    viewModel.clearSlot(slot)
                }
            }
        }
        toastMessage = "已脱下试穿新款"
    }

    fun requestAiMixRecommendation(occasion: String, applyToMannequinAndOrbit: Boolean = false) {
        val assets = activeAssets ?: return
        spatialState = spatialState.copy(aiOccasion = occasion)
        val pinnedNames = spatialState.pinnedShopGarmentIds.mapNotNull { aid ->
            storeProducts.firstOrNull { it.assetId == aid }?.displayName
                ?: assets.garments.firstOrNull { it.assetId == aid }?.let {
                    GarmentUiCatalog.resolveVisualMeta(it, customMetaMap, assets.catalogVersion).shortName
                }
        }
        aiBusy = true
        scope.launch {
            val sceneQuery = when (occasion) {
                "约会" -> "约会"
                "休闲" -> "周末出门"
                else -> "上班通勤"
            }
            val prefQuery = if (pinnedNames.isNotEmpty()) {
                "围绕新款「${pinnedNames.joinToString("、")}」搭家里旧衣"
            } else {
                "简约日常好穿"
            }
            val remoteRes = withContext(Dispatchers.IO) {
                runCatching {
                    buildApi().recommend(
                        RecommendationRequest(
                            requestId = "spatial-${UUID.randomUUID().toString().take(8)}",
                            personId = assets.personId,
                            catalogVersion = assets.catalogVersion,
                            scene = sceneQuery,
                            preference = prefQuery
                        )
                    )
                }.getOrNull()
            }
            aiBusy = false
            val recommendedIds = remoteRes?.outfitGarmentIds?.takeIf { it.isNotEmpty() }
                ?: listOfNotNull(remoteRes?.garmentId?.takeIf { it.isNotBlank() })
            if (remoteRes != null && !remoteRes.isNoMatch && recommendedIds.isNotEmpty()) {
                aiSummaryText = remoteRes.reason.ifBlank {
                    "按「$occasion」帮你配好了整套衣服，直接就能穿出门。"
                }
                if (applyToMannequinAndOrbit) {
                    recommendedIds.forEach { gid ->
                        val g = assets.garments.firstOrNull { it.assetId == gid } ?: return@forEach
                        if (!spatialState.pinnedShopSlotToAssetId.containsKey(g.slot)) {
                            viewModel.selectGarment(g, toggleOffOuterwear = false)
                        }
                    }
                    orbitTo(StageFocusMode.MANNEQUIN_FRONT)
                }
            } else {
                aiSummaryText = if (pinnedNames.isNotEmpty()) {
                    "留着这件新款「${pinnedNames.first()}」，再搭件衣橱里的浅色打底和直筒裤，${occasion}穿正合适。"
                } else {
                    "「$occasion」穿浅色打底配外套和直筒裤，舒服又好看。"
                }
                if (applyToMannequinAndOrbit) {
                    val occPreset = HomeFeaturedLookResolver.resolveOccasions(assets, customMetaMap)
                        .firstOrNull { it.preset.title.contains(occasion.take(1)) }
                        ?: HomeFeaturedLookResolver.resolveOccasions(assets, customMetaMap).firstOrNull()
                    occPreset?.preset?.garmentIds?.forEach { gid ->
                        val g = assets.garments.firstOrNull { it.assetId == gid } ?: return@forEach
                        if (!spatialState.pinnedShopSlotToAssetId.containsKey(g.slot)) {
                            viewModel.selectGarment(g, toggleOffOuterwear = false)
                        }
                    }
                    orbitTo(StageFocusMode.MANNEQUIN_FRONT)
                }
            }
        }
    }

    val catalogVersion = activeAssets?.catalogVersion.orEmpty()
    val allShopItems = remember(
        storeProducts,
        spatialState.pinnedShopGarmentIds,
        catalogVersion
    ) {
        SpatialRackCatalogMapper.fromStoreProducts(
            products = storeProducts,
            pinnedAssetIds = spatialState.pinnedShopGarmentIds,
            catalogVersion = catalogVersion
        )
    }

    val filteredShopItems = remember(
        allShopItems,
        spatialState.shopSearchQuery,
        spatialState.shopCategoryFilter
    ) {
        val q = spatialState.shopSearchQuery.trim().lowercase()
        val cat = spatialState.shopCategoryFilter
        allShopItems.filter { item ->
            val matchCat = cat == "all" || item.slot == cat
            val matchQ = q.isEmpty() ||
                item.title.lowercase().contains(q) ||
                item.fabric.lowercase().contains(q) ||
                item.shopName.lowercase().contains(q)
            matchCat && matchQ
        }
    }

    val wardrobeItems = remember(
        activeAssets?.garments,
        customThumbMap,
        customMetaMap,
        spatialState.pinnedShopGarmentIds,
        catalogVersion
    ) {
        SpatialRackCatalogMapper.fromWardrobeGarments(
            garments = activeAssets?.garments.orEmpty(),
            customThumbMap = customThumbMap,
            customMetaMap = customMetaMap,
            pinnedAssetIds = spatialState.pinnedShopGarmentIds,
            catalogVersion = catalogVersion
        )
    }

    // 挂进衣架的待试新款 + 已穿新款锚点；若暂无手动挂入新款，则在「待试新款 & AI 推荐杆」补充精选 AI 混搭新款以便右拉体验
    val hungAndPinnedShopItems = remember(allShopItems, spatialState.hungToRackShopIds, spatialState.pinnedShopGarmentIds) {
        val targetIds = spatialState.hungToRackShopIds + spatialState.pinnedShopGarmentIds
        allShopItems.filter { targetIds.contains(it.assetId) }
    }
    val pendingAndAiRailItems = remember(hungAndPinnedShopItems, allShopItems, wardrobeItems) {
        if (hungAndPinnedShopItems.isNotEmpty()) {
            hungAndPinnedShopItems
        } else {
            allShopItems.take(4).ifEmpty { wardrobeItems }
        }
    }

    // 实体浅橡木挂衣杆当前展示条目（我的旧衣杆 ⇄ 待试新款 & AI 推荐杆）
    // 注意：衣架内浏览与切换衣物不自动替换人台当前衣服，仅在用户主动点击「上台 3D 试穿 / 抛衣上台 / 查看 3D 整套」时上身
    val currentPhysicalRailItems = if (spatialState.physicalRailSource == PhysicalRailSource.MY_WARDROBE) {
        wardrobeItems
    } else {
        pendingAndAiRailItems
    }

    LaunchedEffect(spatialState.rackMode, spatialState.pinnedShopGarmentIds, spatialState.hungToRackShopIds) {
        if (spatialState.rackMode == RackContextMode.MY_WARDROBE_AI && aiSummaryText == null) {
            requestAiMixRecommendation(spatialState.aiOccasion, applyToMannequinAndOrbit = false)
        }
    }

    val orbitFrame = OrbitalSwapMath.computeFrame(orbitAnim.value)
    val gestureOwner = SpatialGalleryReducer.gestureOwnerFor(spatialState)
    val lightPreset = viewModel.lightPreset
    val isNightGoOut = goOutAnim.value > 0.35f && weatherMood == WeatherMood.NIGHT
    val isDarkStage = lightPreset.isDark || darkTheme || highContrast || isNightGoOut

    val goOutLightOverride = remember(
        goOutAnim.value,
        weatherMood,
        prevWeatherMoodForLight,
        weatherLightDissolveAnim.value,
        weatherTimelineProgress,
        lightPreset.isDark,
        darkTheme
    ) {
        if (goOutAnim.value > 0.005f) {
            val darkIndoor = lightPreset.isDark || darkTheme
            val targetLight = GoOutWeatherEngine.resolveFilamentLight(
                goOutProgress = goOutAnim.value,
                mood = weatherMood,
                timelineProgress = weatherTimelineProgress,
                isDarkIndoor = darkIndoor
            )
            val prev = prevWeatherMoodForLight
            if (prev != null && prev != weatherMood && weatherLightDissolveAnim.value < 0.999f) {
                val prevLight = GoOutWeatherEngine.resolveFilamentLight(
                    goOutProgress = goOutAnim.value,
                    mood = prev,
                    timelineProgress = weatherTimelineProgress,
                    isDarkIndoor = darkIndoor
                )
                GoOutWeatherEngine.lerpFilamentLight(prevLight, targetLight, weatherLightDissolveAnim.value)
            } else {
                targetLight
            }
        } else null
    }

    val effectiveMannequinSelection = if (compareState.active && compareState.showingSnapshotAOnLiveStage) {
        compareState.snapshotA?.selection ?: viewModel.selection
    } else {
        viewModel.selection
    }

    // 解析单品对应的可用本地/缓存 GLB 路径（无可用 GLB 时优雅降级为高清 2D 透视悬浮，零崩溃）
    fun resolveLocalGlbPathForRackItem(item: SpatialRackItem): String? {
        val fromAssets = activeAssets?.garments?.firstOrNull { it.assetId == item.assetId }?.path
        if (!fromAssets.isNullOrBlank()) return fromAssets
        val fromExtra = extraGarmentOptions.firstOrNull { it.assetId == item.assetId }?.path
        if (!fromExtra.isNullOrBlank() && !fromExtra.startsWith("http", ignoreCase = true)) return fromExtra
        return null
    }

    fun runFloatingPhaseAnimation(
        phase: FloatingGarmentPhase,
        durationMs: Int,
        onFinished: () -> Unit
    ) {
        floatingAnimJob?.cancel()
        floatingLive.progress = 0f
        floatingAnimJob = scope.launch {
            floatingAnim.snapTo(0f)
            // 强制线性时间输入 u ∈ [0, 1]，由 FloatingGarmentPhysics.computePose 执行唯一一次单重缓动，彻底杜绝双重缓动叠加
            floatingAnim.animateTo(
                targetValue = 1f,
                animationSpec = tween(durationMillis = durationMs, easing = LinearEasing)
            ) {
                // 仅更新高频 Draw-Phase 状态载体，绝不修改 floatingState 触发整屏重组
                floatingLive.progress = value
            }
            floatingLive.progress = 1f
            onFinished()
        }
    }

    fun startReturnFloatingGarment() {
        val cur = floatingState
        if (cur.isPreparing) {
            floatingState = FloatingGarmentReducer.cancelPreparing(cur)
            prewarmFloatingPath = null
            loadedFloatingModelPath = null
            return
        }
        if (!cur.isActive ||
            cur.phase == FloatingGarmentPhase.RETURNING ||
            cur.phase == FloatingGarmentPhase.TOSSING_TO_MANNEQUIN ||
            cur.phase == FloatingGarmentPhase.HANGING_TO_RACK
        ) return
        val title = cur.target?.title.orEmpty()
        val origin = cur.target?.sourceOrigin ?: FloatingSourceOrigin.MY_WARDROBE_GRID
        floatingLive.isUserDragging = false
        floatingLive.yawInertiaVelDegPerSec = 0f
        floatingState = FloatingGarmentReducer.requestReturn(cur)
        onVibrateBlindCue(HapticCue.TAP)
        runFloatingPhaseAnimation(FloatingGarmentPhase.RETURNING, FloatingGarmentPhysics.RETURN_DURATION_MS) {
            floatingState = FloatingGarmentReducer.onReturnCompleted(floatingState)
            prewarmFloatingPath = null
            loadedFloatingModelPath = null
            if (title.isNotBlank()) onSpeakBlindCue(FloatingGarmentNarrator.announceReturned(title, origin))
        }
    }

    // 手指刚按下卡片即刻抢跑预载 3D 模型（利用按下到抬手天然 70–120ms 窗口）
    fun prewarmFloatingItemOnPress(item: SpatialRackItem) {
        if (floatingState.isActive) return
        val localGlb = resolveLocalGlbPathForRackItem(item)
        if (!localGlb.isNullOrBlank() && prewarmFloatingPath != localGlb) {
            prewarmFloatingPath = localGlb
        }
    }

    fun startFloatingBreakoutAnimation(target: FloatingGarmentTarget) {
        floatingLive.resetAngles()
        target.glbPath?.let { floatingVramLedger.onModelLoaded(it) }
        onSpeakBlindCue(FloatingGarmentNarrator.announceDetached(target.title, target.sourceOrigin))
        runFloatingPhaseAnimation(FloatingGarmentPhase.LAUNCHING, FloatingGarmentPhysics.LAUNCH_DURATION_MS) {
            floatingState = FloatingGarmentReducer.onLaunchCompleted(floatingState)
        }
    }

    fun launchFloatingInspection(
        item: SpatialRackItem,
        stageOriginRect: FloatingRectPx,
        sourceOrigin: FloatingSourceOrigin
    ) {
        // 严格规则：已有悬浮成衣时绝不连弹另一件，只收回当前成衣
        if (floatingState.isActive) {
            startReturnFloatingGarment()
            return
        }
        val localGlb = resolveLocalGlbPathForRackItem(item)
        val hasValidGlb = !localGlb.isNullOrBlank()
        val alreadyReady = hasValidGlb && loadedFloatingModelPath == localGlb
        if (hasValidGlb) {
            prewarmFloatingPath = localGlb
        }

        val target = FloatingGarmentTarget(
            id = item.id,
            assetId = item.assetId,
            title = item.title,
            slot = item.slot,
            glbPath = localGlb,
            rackFrontAsset = item.rackFrontAsset,
            rackBackAsset = item.rackBackAsset,
            customThumbPath = item.customThumbPath,
            isShopNew = item.isShopNew,
            sourceOrigin = sourceOrigin
        )
        floatingRackItemMap = floatingRackItemMap + (item.id to item)
        floatingLive.resetAngles()

        // 换算为 FilamentTryOnStage 容器自身本地像素坐标，确保卡片中心与 3D 起飞点严丝合缝
        val localOriginRect = FloatingRectPx(
            left = stageOriginRect.left - stageLocalTopLeft.x,
            top = stageOriginRect.top - stageLocalTopLeft.y,
            right = stageOriginRect.right - stageLocalTopLeft.x,
            bottom = stageOriginRect.bottom - stageLocalTopLeft.y
        )

        val next = FloatingGarmentReducer.launch(
            state = floatingState,
            target = target,
            originRect = localOriginRect,
            hasValidGlb = hasValidGlb,
            isGlbAlreadyReady = alreadyReady
        )
        floatingState = next
        onVibrateBlindCue(HapticCue.TAP)

        if (next.phase == FloatingGarmentPhase.LAUNCHING) {
            // 第 0 帧即真 3D 破框（或离线纯 2D 翻转，全程无跳变）
            startFloatingBreakoutAnimation(target)
        }
    }

    // 「挂进衣架」：约 480ms 弧线缩飞入顶栏「我的衣架」胶囊并 +1，挂入实体衣架待试新款
    fun triggerHangToRack() {
        val cur = floatingState
        val target = cur.target ?: return
        if (cur.phase == FloatingGarmentPhase.HANGING_TO_RACK || cur.phase == FloatingGarmentPhase.TOSSING_TO_MANNEQUIN) return
        floatingLive.isUserDragging = false
        floatingLive.yawInertiaVelDegPerSec = 0f
        val localRackTabRect = myRackTabRectInStage?.let { r ->
            FloatingRectPx(
                left = r.left - stageLocalTopLeft.x,
                top = r.top - stageLocalTopLeft.y,
                right = r.right - stageLocalTopLeft.x,
                bottom = r.bottom - stageLocalTopLeft.y
            )
        }
        floatingState = FloatingGarmentReducer.requestHangToRack(cur, localRackTabRect)
        onVibrateBlindCue(HapticCue.SUCCESS)
        onSpeakBlindCue(FloatingGarmentNarrator.announceHungToRack(target.title))

        runFloatingPhaseAnimation(FloatingGarmentPhase.HANGING_TO_RACK, FloatingGarmentPhysics.HANG_TO_RACK_DURATION_MS) {
            val done = FloatingGarmentReducer.onHangToRackCompleted(floatingState)
            floatingState = done.nextState
            prewarmFloatingPath = null
            loadedFloatingModelPath = null
            val hung = done.hungTarget ?: return@runFloatingPhaseAnimation
            spatialState = SpatialGalleryReducer.hangShopItemToRack(spatialState, hung.assetId)
            toastMessage = "已挂进我的衣架 +1"
        }
    }

    // 「抛衣上台」：540ms 抛物线缩飞向后景人台 -> 淡出黑幕、穿上对应槽位 -> 顺滑旋回试穿画面
    fun triggerTossToMannequin() {
        val cur = floatingState
        val target = cur.target ?: return
        if (cur.phase == FloatingGarmentPhase.TOSSING_TO_MANNEQUIN || cur.phase == FloatingGarmentPhase.HANGING_TO_RACK) return
        floatingLive.isUserDragging = false
        floatingLive.yawInertiaVelDegPerSec = 0f
        floatingState = FloatingGarmentReducer.requestTossToMannequin(cur)
        onVibrateBlindCue(HapticCue.SUCCESS)
        onSpeakBlindCue(FloatingGarmentNarrator.announceTossedToMannequin(target.title))

        runFloatingPhaseAnimation(FloatingGarmentPhase.TOSSING_TO_MANNEQUIN, FloatingGarmentPhysics.TOSS_DURATION_MS) {
            val done = FloatingGarmentReducer.onTossCompleted(floatingState)
            floatingState = done.nextState
            prewarmFloatingPath = null
            loadedFloatingModelPath = null
            val landed = done.landedTarget ?: return@runFloatingPhaseAnimation
            val rackItem = floatingRackItemMap[landed.id]
            if (rackItem != null) {
                applyRackItemSilentlyToMannequin(rackItem)
            } else {
                activeAssets?.garments?.firstOrNull { it.assetId == landed.assetId }?.let { g ->
                    viewModel.selectActiveSlot(g.slot)
                    viewModel.selectGarment(g, toggleOffOuterwear = false)
                }
            }
            toastMessage = "已穿上「${landed.title}」"
            orbitTo(StageFocusMode.MANNEQUIN_FRONT)
        }
    }

    BoxWithConstraints(
        modifier = modifier
            .fillMaxSize()
            .background(OotdAlabaster)
            .onGloballyPositioned { coords ->
                stageRootOffset = coords.positionInWindow()
            }
    ) {
        val stageW = constraints.maxWidth.toFloat().coerceAtLeast(360f)
        val stageH = constraints.maxHeight.toFloat().coerceAtLeast(640f)
        val isLargeFontStage = density.fontScale >= 1.45f
        val topHudClearance = 84.dp +
            (if (blindModeEnabled) 58.dp else 0.dp) +
            (if (isLargeFontStage) 48.dp else 0.dp)
        val stageBottomPad = bottomDockInset + 18.dp
        val stageBottomPadPx = with(density) { stageBottomPad.toPx() }
        val hudVisible = !capturingCompareSnapshot
        val effectiveStageVpW = if (floatingLive.stageViewportW > 32f) floatingLive.stageViewportW else stageW
        val effectiveStageVpH = if (floatingLive.stageViewportH > 32f) {
            floatingLive.stageViewportH
        } else {
            (stageH - stageBottomPadPx).coerceAtLeast(360f)
        }
        val floatingHitBox = remember(effectiveStageVpW, effectiveStageVpH) {
            FloatingGarmentPhysics.computeInspectHitBox(effectiveStageVpW, effectiveStageVpH)
        }
        val computeLiveFloatingPose: () -> com.ootd.ai.ui.spatial.FloatingGarmentPose = remember(
            floatingState,
            stageW,
            stageH,
            stageBottomPadPx
        ) {
            {
                val vpW = if (floatingLive.stageViewportW > 32f) floatingLive.stageViewportW else stageW
                val vpH = if (floatingLive.stageViewportH > 32f) {
                    floatingLive.stageViewportH
                } else {
                    (stageH - stageBottomPadPx).coerceAtLeast(360f)
                }
                FloatingGarmentPhysics.computePose(
                    state = floatingState.copy(progress = floatingLive.progress),
                    stageW = vpW,
                    stageH = vpH,
                    breathTimeSec = floatingLive.breathSec,
                    userYawDeg = floatingLive.displayUserYawDeg,
                    userPitchDeg = floatingLive.displayUserPitchDeg,
                    reducedMotion = false,
                    garmentAspectRatio = floatingLive.garmentAspectRatio,
                    verticalFovRad = floatingLive.stageVerticalFovRad
                )
            }
        }
        val activeFloating3d = floatingState.isActive && !floatingState.using2dFallback

        // 主画廊内部包裹 LiquidGlassBackdropHost：
        // - 底层 content（Layer 0–2）：建筑背景 + 原生 TextureView 3D 人台 + 纯净 1:1 快照 A 裁剪层 + 16% 空气透视薄雾 + 浅橡木挂衣架
        // - 上层 overlay（Layer 3–6）：所有 60% 雾面石英液态玻璃顶栏、浮卡、对比工作台、身材弹出层与提示条
        LiquidGlassBackdropHost(
            modifier = Modifier.fillMaxSize(),
            overlay = {
                if (hudVisible) {
                    // ==================== 对比态独占极简工作台（自动隐藏所有无关按钮，杜绝遮挡） ====================
                    if (compareState.active) {
                        val snapA = compareState.snapshotA
                        val curSz = viewModel.sizeForSlot(activeSlot)
                        val curNames = activeAssets?.let { assets ->
                            GarmentUiCatalog.orderedForReading(viewModel.selection, assets.garments)
                                .joinToString("·") { GarmentUiCatalog.resolveVisualMeta(it, customMetaMap, assets.catalogVersion).miniName }
                        }.orEmpty().ifBlank { "当前造型" }
                        val curMetricsB = currentEaseMetricsFor(activeSlot)
                        val deltas = remember(snapA, curMetricsB) {
                            if (snapA != null) MannequinCompareReducer.computeEaseDeltas(snapA, curMetricsB) else emptyList()
                        }
                        val quickCompareGarments = remember(activeAssets?.garments, extraGarmentOptions) {
                            (activeAssets?.garments.orEmpty() + extraGarmentOptions).distinctBy { it.assetId }
                        }

                        LightweightMannequinCompareOverlay(
                            compareState = compareState,
                            currentBSize = curSz,
                            currentBLabel = curNames,
                            deltas = deltas,
                            isDarkStage = isDarkStage,
                            topPadding = OotdSpacing.Space150 + (if (blindModeEnabled) 56.dp else 0.dp),
                            bottomPadding = bottomDockInset + OotdSpacing.Space150,
                            horizontalMargin = layoutMetrics.screenMargin,
                            onSelectSizeForB = { sz -> applySizeOrPreset(size = sz) },
                            onToggleGarmentPicker = {
                                compareState = MannequinCompareReducer.toggleGarmentPicker(compareState)
                            },
                            onSplitChanged = { frac ->
                                compareState = MannequinCompareReducer.updateSplit(compareState, frac)
                            },
                            onPeekAChanged = { peeking ->
                                compareState = MannequinCompareReducer.setPeekingA(compareState, peeking)
                            },
                            onChooseA = ::applyCompareChoiceA,
                            onChooseB = ::applyCompareChoiceB,
                            onExitCompare = ::exitCompareCleanly,
                            onSpeakDeltas = {
                                if (snapA != null) {
                                    onVibrateBlindCue(if (deltas.any { it.isTightWarning }) HapticCue.WARNING else HapticCue.SUCCESS)
                                    onSpeakBlindCue(
                                        SpatialAccessibilityNarrator.announceCompareDelta(
                                            snapshotA = snapA,
                                            currentBSizeLabel = "${curSz}码",
                                            deltas = deltas
                                        )
                                    )
                                }
                            },
                            garmentPickerContent = {
                                CompareGarmentQuickStrip(
                                    garments = quickCompareGarments,
                                    currentSelection = viewModel.selection,
                                    customMetaMap = customMetaMap,
                                    catalogVersion = catalogVersion,
                                    isDarkStage = isDarkStage,
                                    onSelectGarmentForB = { garment ->
                                        viewModel.selectActiveSlot(garment.slot)
                                        viewModel.selectGarment(garment, toggleOffOuterwear = false)
                                        val shortName = GarmentUiCatalog.resolveVisualMeta(garment, customMetaMap, catalogVersion).shortName
                                        toastMessage = "已换上「$shortName」做对比"
                                    }
                                )
                            },
                            modifier = Modifier
                                .fillMaxSize()
                                .zIndex(15f)
                        )
                    } else {
                        // ==================== LAYER 3: 正常顶栏（60% 雾面石英液态玻璃） ====================
                        Column(
                            modifier = Modifier
                                .fillMaxWidth()
                                .align(Alignment.TopCenter)
                                .zIndex(10f)
                                .padding(
                                    horizontal = layoutMetrics.screenMargin,
                                    vertical = OotdSpacing.Space150
                                ),
                            verticalArrangement = Arrangement.spacedBy(OotdSpacing.Space100)
                        ) {
                            if (blindModeEnabled) {
                                Surface(
                                    shape = RoundedCornerShape(OotdRadius.Medium),
                                    color = MaterialTheme.colorScheme.primary,
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clip(RoundedCornerShape(OotdRadius.Medium))
                                        .clickable(onClick = onOpenBlindAssistant)
                                        .semantics { contentDescription = "打开盲人语音穿搭台" }
                                ) {
                                    Row(
                                        modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                                    ) {
                                        OotdVoiceWaveIcon(tint = MaterialTheme.colorScheme.onPrimary, modifier = Modifier.size(22.dp))
                                        Text(
                                            text = "盲人语音穿搭助手（点此进入语音台）",
                                            style = MaterialTheme.typography.labelLarge,
                                            fontWeight = FontWeight.Bold,
                                            color = MaterialTheme.colorScheme.onPrimary
                                        )
                                    }
                                }
                            }

                            AnimatedContent(
                                targetState = spatialState.focusMode,
                                transitionSpec = {
                                    ContentTransform(
                                        targetContentEnter = fadeIn(tween(240)),
                                        initialContentExit = fadeOut(tween(180))
                                    )
                                },
                                label = "spatialTopBarSwitch"
                            ) { mode ->
                                if (mode == StageFocusMode.MANNEQUIN_FRONT) {
                                    MannequinFrontTopBar(
                                        selectedSize = viewModel.sizeForSlot(activeSlot),
                                        selectedPresetId = viewModel.selectedPresetId,
                                        bodySheetOpen = bodySheetOpen,
                                        goOutActive = goOutActive,
                                        goOutBadgeText = "${weatherMood.symbol} ${timelineSnapshot.tempC.roundToInt()}° 出门",
                                        isDarkStage = isDarkStage,
                                        onSelectSize = { sz -> applySizeOrPreset(size = sz) },
                                        onToggleBodySheet = { bodySheetOpen = !bodySheetOpen },
                                        onToggleGoOut = {
                                            if (goOutActive) exitGoOutMode() else enterGoOutMode()
                                        }
                                    )
                                } else {
                                    RackFrontTopBar(
                                        rackMode = spatialState.rackMode,
                                        myRackViewMode = spatialState.myRackViewMode,
                                        hungShopCount = spatialState.hungToRackShopIds.size,
                                        goOutBadgeText = "${weatherMood.symbol} 出门",
                                        isDarkStage = isDarkStage,
                                        onSelectRackMode = { target ->
                                            spatialState = SpatialGalleryReducer.switchRackMode(spatialState, target)
                                            onSpeakBlindCue(SpatialAccessibilityNarrator.announceFocusMode(StageFocusMode.RACK_FRONT, target))
                                        },
                                        onToggleMyRackViewMode = {
                                            spatialState = SpatialGalleryReducer.toggleMyRackViewMode(spatialState)
                                            onVibrateBlindCue(HapticCue.TAP)
                                            onSpeakBlindCue(
                                                if (spatialState.myRackViewMode == MyRackViewMode.GRID) {
                                                    "已切换为双列宫格总览全部衣服。"
                                                } else {
                                                    "已切回核心浅橡木实体挂衣架。"
                                                }
                                            )
                                        },
                                        onMyRackTabPositioned = { winRect ->
                                            myRackTabRectInStage = FloatingRectPx(
                                                left = winRect.left - stageRootOffset.x,
                                                top = winRect.top - stageRootOffset.y,
                                                right = winRect.right - stageRootOffset.x,
                                                bottom = winRect.bottom - stageRootOffset.y
                                            )
                                        },
                                        onEnterGoOut = ::enterGoOutMode,
                                        onReturnToMannequin = { orbitTo(StageFocusMode.MANNEQUIN_FRONT) }
                                    )
                                }
                            }

                            // 选衣前景态减负筛选条（逛新衣：60% 液态玻璃可展开搜索圆钮 + 分类芯片；我的衣架：录入新衣 + 杆轨切换 + 清空待试）
                            AnimatedVisibility(
                                visible = spatialState.focusMode == StageFocusMode.RACK_FRONT,
                                enter = fadeIn(tween(220)),
                                exit = fadeOut(tween(160))
                            ) {
                                if (spatialState.rackMode == RackContextMode.SHOP_NEW) {
                                    ShopQuickFilterStrip(
                                        query = spatialState.shopSearchQuery,
                                        category = spatialState.shopCategoryFilter,
                                        isDarkStage = isDarkStage,
                                        onQueryChange = { q -> spatialState = spatialState.copy(shopSearchQuery = q, rackFocusedIndex = 0) },
                                        onCategoryChange = { c -> spatialState = spatialState.copy(shopCategoryFilter = c, rackFocusedIndex = 0) }
                                    )
                                } else {
                                    WardrobeMixHeaderStrip(
                                        myRackViewMode = spatialState.myRackViewMode,
                                        railSource = spatialState.physicalRailSource,
                                        pendingNewCount = spatialState.totalPendingNewCount,
                                        isDarkStage = isDarkStage,
                                        onToggleRailSource = {
                                            spatialState = SpatialGalleryReducer.togglePhysicalRailSource(spatialState)
                                            onVibrateBlindCue(HapticCue.SWITCH)
                                            toastMessage = if (spatialState.physicalRailSource == PhysicalRailSource.PENDING_NEW_AND_AI) {
                                                "已切到待试新款"
                                            } else {
                                                "已切回我的旧衣"
                                            }
                                        },
                                        onAddNewGarment = onOpenWardrobeUpload,
                                        onClearShopPins = ::clearAllPinnedShopItems
                                    )
                                }
                            }
                        }

                        // ==================== LAYER 4: 人台前景专属悬浮卡（左卡 FIT⇄气象 / 右侧工具栏 / 精准斜后方衣架热区 / 底部条） ====================
                        AnimatedVisibility(
                            visible = spatialState.focusMode == StageFocusMode.MANNEQUIN_FRONT,
                            enter = fadeIn(tween(260)),
                            exit = fadeOut(tween(180)),
                            modifier = Modifier
                                .fillMaxSize()
                                .zIndex(11f)
                        ) {
                            Box(modifier = Modifier.fillMaxSize()) {
                                // 左侧 60% 液态玻璃浮卡：室内 FIT · 适中 / 出门气象卡
                                Column(
                                    modifier = Modifier
                                        .align(Alignment.TopStart)
                                        .padding(start = layoutMetrics.screenMargin, top = topHudClearance),
                                    verticalArrangement = Arrangement.spacedBy(OotdSpacing.Space100)
                                ) {
                                    AnimatedContent(
                                        targetState = goOutActive,
                                        transitionSpec = {
                                            ContentTransform(
                                                targetContentEnter = fadeIn(tween(280)),
                                                initialContentExit = fadeOut(tween(180))
                                            )
                                        },
                                        label = "leftGlassCardFlip"
                                    ) { inGoOut ->
                                        if (inGoOut) {
                                            GoOutWeatherGlassCard(
                                                mood = weatherMood,
                                                timeline = timelineSnapshot,
                                                sensitivity = warmSensitivity,
                                                purpose = goOutPurpose,
                                                aiReason = goOutReasonText,
                                                busy = goOutBusy,
                                                isDarkStage = isDarkStage,
                                                onCycleWeatherMood = {
                                                    val nextMood = weatherMood.next()
                                                    weatherMood = nextMood
                                                    toastMessage = "已切换天气：${nextMood.displayName}"
                                                    triggerGoOutRecommendation(targetMood = nextMood)
                                                },
                                                onSelectSensitivity = { nextSens ->
                                                    warmSensitivity = nextSens
                                                    onUpdateWarmSensitivity(nextSens.apiValue)
                                                    triggerGoOutRecommendation(targetSensitivity = nextSens)
                                                },
                                                onSelectPurpose = { nextPurpose ->
                                                    goOutPurpose = nextPurpose
                                                    triggerGoOutRecommendation(targetPurpose = nextPurpose)
                                                },
                                                onRefreshOutfit = {
                                                    goOutOutfitCycleIndex++
                                                    triggerGoOutRecommendation(cycleSeed = goOutOutfitCycleIndex)
                                                }
                                            )
                                        } else {
                                            SpatialFitGlassCard(
                                                fitEval = liveFitResponse,
                                                slotAdaptState = viewModel.slotAdaptationState[activeSlot],
                                                currentSize = viewModel.sizeForSlot(activeSlot),
                                                hasOuterwear = viewModel.selection.idFor(LayeredOutfitState.SLOT_OUTERWEAR) != null,
                                                isDarkStage = isDarkStage,
                                                onUpsizeOne = { bigger -> applySizeOrPreset(size = bigger) },
                                                onSpeakFitDetail = { statusLabel, sh, ch, wh, tight ->
                                                    onVibrateBlindCue(if (tight) HapticCue.WARNING else HapticCue.SUCCESS)
                                                    onSpeakBlindCue(
                                                        SpatialAccessibilityNarrator.announceFitEase(
                                                            statusLabel = statusLabel,
                                                            shoulderCm = sh,
                                                            chestCm = ch,
                                                            waistHipCm = wh,
                                                            hasOuterwear = viewModel.selection.idFor(LayeredOutfitState.SLOT_OUTERWEAR) != null
                                                        )
                                                    )
                                                }
                                            )
                                        }
                                    }

                                    if (!goOutActive && spatialState.hasPinnedShopGarments) {
                                        LiquidGlassSurface(
                                            darkSurface = isDarkStage,
                                            elevation = 6.dp,
                                            modifier = Modifier
                                                .clip(RoundedCornerShape(OotdRadius.Pill))
                                                .clickable(onClick = ::clearAllPinnedShopItems)
                                        ) {
                                            Row(
                                                modifier = Modifier.padding(horizontal = 11.dp, vertical = 6.dp),
                                                verticalAlignment = Alignment.CenterVertically,
                                                horizontalArrangement = Arrangement.spacedBy(6.dp)
                                            ) {
                                                Box(
                                                    modifier = Modifier
                                                        .size(6.dp)
                                                        .clip(CircleShape)
                                                        .background(OotdAccentIndigo)
                                                )
                                                Text(
                                                    text = "试穿新款(${spatialState.pinnedShopGarmentIds.size}) · 清空",
                                                    fontSize = 11.sp,
                                                    fontWeight = FontWeight.SemiBold,
                                                    color = if (isDarkStage) Color.White else OotdInk,
                                                    maxLines = 1,
                                                    overflow = TextOverflow.Ellipsis
                                                )
                                            }
                                        }
                                    }
                                }

                                // 右侧 60% 液态玻璃竖向操作胶囊（360° / 光影 / 对比 / 收藏）
                                LiquidGlassSurface(
                                    darkSurface = isDarkStage,
                                    elevation = 7.dp,
                                    modifier = Modifier
                                        .align(Alignment.CenterEnd)
                                        .padding(end = layoutMetrics.screenMargin)
                                ) {
                                    Column(
                                        modifier = Modifier.padding(vertical = 6.dp, horizontal = 5.dp),
                                        horizontalAlignment = Alignment.CenterHorizontally,
                                        verticalArrangement = Arrangement.spacedBy(4.dp)
                                    ) {
                                        val tint = if (isDarkStage && !highContrast) Color(0xFFF4F2EE) else OotdInk
                                        Box(
                                            modifier = Modifier
                                                .size(44.dp)
                                                .clip(CircleShape)
                                                .background(if (viewModel.autoRotateEnabled) OotdAccentIndigo.copy(alpha = 0.16f) else Color.Transparent)
                                                .clickable {
                                                    val on = viewModel.toggleAutoRotate()
                                                    toastMessage = if (on) "已开启 360° 自动转圈" else "已暂停旋转"
                                                }
                                                .semantics { contentDescription = "切换 360 度自动旋转" },
                                            contentAlignment = Alignment.Center
                                        ) {
                                            Text(
                                                text = "360°",
                                                fontSize = 11.sp,
                                                fontWeight = FontWeight.Bold,
                                                color = if (viewModel.autoRotateEnabled) OotdAccentIndigo else tint
                                            )
                                        }
                                        Box(
                                            modifier = Modifier
                                                .size(44.dp)
                                                .clip(CircleShape)
                                                .clickable {
                                                    if (goOutActive) {
                                                        val nextMood = weatherMood.next()
                                                        weatherMood = nextMood
                                                        toastMessage = "已切换天气：${nextMood.displayName}"
                                                        triggerGoOutRecommendation(targetMood = nextMood)
                                                    } else {
                                                        viewModel.cycleLightPreset()
                                                        toastMessage = "已切换光线：${viewModel.lightPreset.label}"
                                                    }
                                                }
                                                .semantics { contentDescription = if (goOutActive) "切换晴天、下雨、大风、下雪、夜晚天气" else "切换室内影棚光影" },
                                            contentAlignment = Alignment.Center
                                        ) {
                                            OotdSunIcon(tint = tint, modifier = Modifier.size(19.dp))
                                        }
                                        Box(
                                            modifier = Modifier
                                                .size(44.dp)
                                                .clip(CircleShape)
                                                .clickable(onClick = ::toggleCompareMode)
                                                .semantics { contentDescription = "保存当前穿搭并开启尺码对比" },
                                            contentAlignment = Alignment.Center
                                        ) {
                                            Text(
                                                text = "对比",
                                                fontSize = 11.sp,
                                                fontWeight = FontWeight.Bold,
                                                color = tint,
                                                maxLines = 1
                                            )
                                        }
                                        Box(
                                            modifier = Modifier
                                                .size(44.dp)
                                                .clip(CircleShape)
                                                .clickable {
                                                    val assets = activeAssets ?: return@clickable
                                                    val ids = viewModel.selection.slotAssignments.values.distinct()
                                                    if (ids.isEmpty()) {
                                                        toastMessage = "请先选择成衣再收藏"
                                                        return@clickable
                                                    }
                                                    val names = GarmentUiCatalog.orderedForReading(viewModel.selection, assets.garments)
                                                        .map { GarmentUiCatalog.resolveVisualMeta(it, customMetaMap, assets.catalogVersion).miniName }
                                                    val title = "${if (goOutActive) goOutPurpose else spatialState.aiOccasion} · ${names.lastOrNull() ?: "日常穿搭"}"
                                                    onSaveToLookbook(
                                                        SavedOutfit(
                                                            id = "saved-${System.currentTimeMillis()}",
                                                            title = title,
                                                            scene = if (goOutActive) goOutPurpose else spatialState.aiOccasion,
                                                            preference = if (goOutActive) weatherMood.displayName else "日常搭配",
                                                            garmentIds = ids,
                                                            reason = if (goOutActive) goOutReasonText else aiSummaryText.orEmpty(),
                                                            createdAtMs = System.currentTimeMillis(),
                                                            isBuiltIn = false
                                                        )
                                                    )
                                                    toastMessage = "已收藏「$title」到搭配集"
                                                }
                                                .semantics { contentDescription = "收藏当前全身穿搭" },
                                            contentAlignment = Alignment.Center
                                        ) {
                                            OotdBookmarkIcon(tint = tint, filled = false, modifier = Modifier.size(19.dp))
                                        }
                                    }
                                }

                                // 精准贴合斜后方浅橡木挂衣架的左下独立点按区（严格避让上方 FIT 浮卡与居中 3D 人台，附极克制微标）
                                if (!goOutActive && !bodySheetOpen) {
                                    Box(
                                        modifier = Modifier
                                            .align(Alignment.BottomStart)
                                            .padding(start = layoutMetrics.screenMargin, bottom = bottomDockInset + 76.dp)
                                            .size(width = 128.dp, height = 140.dp)
                                            .pointerInput(Unit) {
                                                detectTapGestures(onTap = { orbitTo(StageFocusMode.RACK_FRONT) })
                                            }
                                            .semantics { contentDescription = "点这里去挑衣服" },
                                        contentAlignment = Alignment.BottomStart
                                    ) {
                                        LiquidGlassSurface(
                                            darkSurface = isDarkStage,
                                            elevation = 4.dp
                                        ) {
                                            Text(
                                                text = "点这里挑衣服",
                                                fontSize = 10.sp,
                                                fontWeight = FontWeight.SemiBold,
                                                color = if (highContrast) MaterialTheme.colorScheme.onSurface else if (isDarkStage) Color(0xFFF4F2EE) else OotdInkMuted,
                                                maxLines = 1,
                                                overflow = TextOverflow.Ellipsis,
                                                modifier = Modifier.padding(horizontal = 9.dp, vertical = 5.dp)
                                            )
                                        }
                                    }
                                }

                                // 底部控件：出门态为昼夜温差穿脱时间轴；室内态为操作提示 + 右下「切到衣架 ↻」
                                if (goOutActive) {
                                    DiurnalTimelineGlassBar(
                                        mood = weatherMood,
                                        timeline = timelineSnapshot,
                                        isDarkStage = isDarkStage,
                                        onProgressChange = ::handleTimelineScrub,
                                        modifier = Modifier
                                            .align(Alignment.BottomCenter)
                                            .padding(
                                                start = layoutMetrics.screenMargin,
                                                end = layoutMetrics.screenMargin,
                                                bottom = bottomDockInset + OotdSpacing.Space150
                                            )
                                    )
                                } else {
                                    Row(
                                        modifier = Modifier
                                            .align(Alignment.BottomCenter)
                                            .fillMaxWidth()
                                            .padding(
                                                start = layoutMetrics.screenMargin,
                                                end = layoutMetrics.screenMargin,
                                                bottom = bottomDockInset + 14.dp
                                            ),
                                        horizontalArrangement = Arrangement.spacedBy(OotdSpacing.Space100),
                                        verticalAlignment = Alignment.CenterVertically
                                    ) {
                                        if (!isLargeFontStage) {
                                            LiquidGlassSurface(
                                                darkSurface = isDarkStage,
                                                elevation = 5.dp,
                                                modifier = Modifier
                                                    .weight(1f, fill = false)
                                                    .clip(RoundedCornerShape(OotdRadius.Pill))
                                                    .clickable { resetViewAction() }
                                            ) {
                                                Text(
                                                    text = "滑一滑转着看 · 双指放大",
                                                    fontSize = 11.sp,
                                                    fontWeight = FontWeight.Medium,
                                                    color = if (highContrast) MaterialTheme.colorScheme.onSurface else if (isDarkStage) Color.White else OotdInkMuted,
                                                    maxLines = 1,
                                                    overflow = TextOverflow.Ellipsis,
                                                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 9.dp)
                                                )
                                            }
                                            Spacer(Modifier.weight(1f))
                                        } else {
                                            Spacer(Modifier.weight(1f))
                                        }

                                        Button(
                                            onClick = { orbitTo(StageFocusMode.RACK_FRONT) },
                                            shape = RoundedCornerShape(OotdRadius.Pill),
                                            colors = ButtonDefaults.buttonColors(
                                                containerColor = OotdAccentIndigo,
                                                contentColor = OotdOnInk
                                            ),
                                            elevation = ButtonDefaults.buttonElevation(defaultElevation = 6.dp),
                                            contentPadding = PaddingValues(horizontal = 20.dp, vertical = 12.dp),
                                            modifier = Modifier
                                                .heightIn(min = OotdTouchTarget.Min)
                                                .semantics { contentDescription = "切换到衣架和商城挑衣服" }
                                        ) {
                                            Text(
                                                text = "挑衣服",
                                                style = MaterialTheme.typography.labelLarge,
                                                fontWeight = FontWeight.Bold,
                                                maxLines = 1,
                                                overflow = TextOverflow.Ellipsis
                                            )
                                        }
                                    }
                                }
                            }
                        }

                        // ==================== LAYER 5: 实体衣架前景底部「AI 搭配推荐」卡（仅核心原木衣架态显示，宫格流与悬浮态自动让位） ====================
                        AnimatedVisibility(
                            visible = spatialState.isShowingPhysicalRail && !floatingState.isActive,
                            enter = fadeIn(tween(240)),
                            exit = fadeOut(tween(180)),
                            modifier = Modifier
                                .align(Alignment.BottomCenter)
                                .fillMaxWidth()
                                .zIndex(12f)
                                .padding(
                                    start = layoutMetrics.screenMargin,
                                    end = layoutMetrics.screenMargin,
                                    bottom = bottomDockInset + OotdSpacing.Space100
                                )
                        ) {
                            AiStylistBottomGalleryCard(
                                occasion = spatialState.aiOccasion,
                                summaryText = aiSummaryText,
                                busy = aiBusy,
                                pinnedCount = spatialState.totalPendingNewCount,
                                isDarkStage = isDarkStage,
                                onSelectOccasion = { occ -> requestAiMixRecommendation(occ, applyToMannequinAndOrbit = false) },
                                onInspectFull3dOutfit = { requestAiMixRecommendation(spatialState.aiOccasion, applyToMannequinAndOrbit = true) }
                            )
                        }

                        // ==================== 模块五：2D → 3D 破屏悬浮成衣交互层（黑幕拦截点外侧仅收回 + 2D Ghost 0ms 无缝交棒 3D + 挂进衣架/抛衣上台） ====================
                        if (floatingState.isActive) {
                            val activeMeta = floatingState.target?.let { ft ->
                                activeAssets?.garments?.firstOrNull { it.assetId == ft.assetId }?.let { g ->
                                    GarmentUiCatalog.resolveVisualMeta(g, customMetaMap, catalogVersion)
                                } ?: floatingRackItemMap[ft.id]?.visualMeta
                            }
                            FloatingGarmentOverlay(
                                state = floatingState,
                                hitBox = floatingHitBox,
                                poseProvider = computeLiveFloatingPose,
                                catalogVersion = catalogVersion,
                                visualMeta = activeMeta,
                                isDarkStage = isDarkStage,
                                bottomPadding = bottomDockInset + OotdSpacing.Space100,
                                horizontalMargin = layoutMetrics.screenMargin,
                                renderVisualScrim = false,
                                onDragStart = { floatingLive.onDragStart() },
                                onDragRotate = { dYaw, dPitch ->
                                    floatingLive.addDragDelta(dYaw, dPitch)
                                },
                                onDragMomentumRelease = { velYaw ->
                                    floatingLive.onDragRelease(velYaw)
                                },
                                onTossToMannequin = ::triggerTossToMannequin,
                                onHangToRack = ::triggerHangToRack,
                                onDismissByScrimTap = ::startReturnFloatingGarment,
                                modifier = Modifier
                                    .fillMaxSize()
                                    .zIndex(16f)
                            )
                        }

                        // ==================== 首页「3D 定制人台」60% 液态玻璃身材弹出层 ====================
                        AnimatedVisibility(
                            visible = bodySheetOpen && spatialState.focusMode == StageFocusMode.MANNEQUIN_FRONT,
                            enter = fadeIn(tween(180)),
                            exit = fadeOut(tween(150)),
                            modifier = Modifier
                                .fillMaxSize()
                                .zIndex(18f)
                        ) {
                            SpatialBodyPopover(
                                selectedPresetId = viewModel.selectedPresetId,
                                topOffset = topHudClearance - 12.dp,
                                isDarkStage = isDarkStage,
                                onSelectPreset = { presetId -> applySizeOrPreset(presetId = presetId) },
                                onOpenCaptureCustomAvatar = onOpenCaptureGuide,
                                onDismiss = { bodySheetOpen = false }
                            )
                        }
                    }

                    // ==================== LAYER 6: 退出「出门」保留套装 2 秒撤销条 + 轻量提示条 ====================
                    val bannerFg = if (highContrast) MaterialTheme.colorScheme.onPrimary else Color.White
                    val bannerActionFg = if (highContrast) MaterialTheme.colorScheme.onPrimary else Color(0xFFFFE599)

                    AnimatedVisibility(
                        visible = undoGoOutVisible && !goOutActive && !compareState.active,
                        enter = fadeIn(tween(180)),
                        exit = fadeOut(tween(220)),
                        modifier = Modifier
                            .align(Alignment.BottomCenter)
                            .padding(bottom = bottomDockInset + 74.dp, start = layoutMetrics.screenMargin, end = layoutMetrics.screenMargin)
                            .zIndex(21f)
                    ) {
                        LiquidGlassSurface(tone = LiquidGlassTone.OBSIDIAN_CTA, elevation = 8.dp) {
                            Row(
                                modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(12.dp)
                            ) {
                                Text(
                                    text = "已保留今日出门套装",
                                    fontSize = 12.sp,
                                    fontWeight = FontWeight.Medium,
                                    color = bannerFg,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                    modifier = Modifier.weight(1f, fill = false)
                                )
                                Text(
                                    text = "撤销",
                                    fontSize = 12.sp,
                                    fontWeight = FontWeight.Bold,
                                    color = bannerActionFg,
                                    modifier = Modifier
                                        .clip(RoundedCornerShape(8.dp))
                                        .clickable {
                                            val prev = preGoOutSelection
                                            val assets = activeAssets
                                            if (prev != null && assets != null) {
                                                LayeredOutfitState.SLOT_ORDER.forEach { slot ->
                                                    val prevId = prev.idFor(slot)
                                                    val opt = prevId?.let { id -> assets.garments.firstOrNull { it.assetId == id } }
                                                    if (opt != null) viewModel.selectGarment(opt, toggleOffOuterwear = false)
                                                    else viewModel.clearSlot(slot)
                                                }
                                            }
                                            undoGoOutVisible = false
                                            toastMessage = "已恢复进入出门前的穿搭"
                                        }
                                        .padding(horizontal = 6.dp, vertical = 2.dp)
                                )
                            }
                        }
                    }

                    AnimatedVisibility(
                        visible = toastMessage != null,
                        enter = fadeIn(tween(180)),
                        exit = fadeOut(tween(180)),
                        modifier = Modifier
                            .align(Alignment.TopCenter)
                            .padding(top = topHudClearance, start = layoutMetrics.screenMargin, end = layoutMetrics.screenMargin)
                            .zIndex(20f)
                    ) {
                        toastMessage?.let { msg ->
                            LiquidGlassSurface(tone = LiquidGlassTone.OBSIDIAN_CTA, elevation = 8.dp) {
                                Text(
                                    text = msg,
                                    fontSize = 12.sp,
                                    fontWeight = FontWeight.Medium,
                                    color = bannerFg,
                                    maxLines = 2,
                                    overflow = TextOverflow.Ellipsis,
                                    modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp)
                                )
                            }
                        }
                    }
                }
            }
        ) {
            // ==================== LAYER 0: 同房北欧白大理石 × 淡黄折页 / 五档落地窗气象背景（含 AGSL 雨珠与陀螺仪视差） ====================
            NordicGalleryStageBackdrop(
                variant = NordicStageVariant.GALLERY_STAGE,
                lightPreset = lightPreset,
                roomParallaxOffset = orbitFrame.roomParallaxOffset,
                pleatRetractProgress = goOutAnim.value,
                weatherMood = weatherMood,
                weatherTimelineProgress = weatherTimelineProgress,
                windowParallaxState = windowParallaxState,
                animateOutdoorWeather = outdoorWindowActive,
                cameraPitchNormalized = cameraPitchNormalized,
                cameraZoom = cameraVisualZoom,
                highContrast = highContrast,
                show2dOakTurntable = false,
                showContactShadow = orbitAnim.value < 0.45f,
                showRotationArc = orbitAnim.value < 0.30f && !compareState.active && !capturingCompareSnapshot,
                turntableCenterYFraction = 0.77f,
                modifier = Modifier
                    .fillMaxSize()
                    .zIndex(0f)
            )

            // ==================== LAYER 14: 悬浮态克制 44% 半透明黑色背景幕布（纯 GPU graphicsLayer alpha，0 重组） ====================
            if (floatingState.isActive) {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .zIndex(14f)
                        .graphicsLayer {
                            val raw = computeLiveFloatingPose().scrimAlpha
                            alpha = if (highContrast) {
                                (raw / FloatingGarmentPhysics.SCRIM_MAX_ALPHA).coerceIn(0f, 1f) * 0.90f
                            } else raw
                        }
                        .background(Color.Black)
                )

                // LAYER 14.5: 悬浮成衣正下方「随呼吸反向缩放悬空柔影」（位于 44% 黑幕之上、真 3D 成衣之下）
                FloatingGarmentShadowLayer(
                    hitBox = floatingHitBox,
                    poseProvider = computeLiveFloatingPose,
                    modifier = Modifier
                        .fillMaxSize()
                        .zIndex(14.5f)
                )
            }

            // ==================== LAYER 1 / 3A / 15: 唯一 Filament 3D 引擎双态复用（悬浮态容器 100% 静止，由真 3D 世界坐标飞行） ====================
            val manPose = orbitFrame.mannequin
            val manBlurPx = with(density) { manPose.blurDp.dp.toPx() }
            val stageZ = if (activeFloating3d) 15f else manPose.zIndex
            Box(
                modifier = Modifier
                    .sharePointerInputWithSiblings(enabled = activeFloating3d)
                    .fillMaxSize()
                    .zIndex(stageZ)
                    .padding(bottom = stageBottomPad)
                    .onGloballyPositioned { coords ->
                        val b = coords.boundsInWindow()
                        val r = Rect(
                            b.left.roundToInt(),
                            b.top.roundToInt(),
                            b.right.roundToInt(),
                            b.bottom.roundToInt()
                        )
                        if (r.width() > 32 && r.height() > 32) {
                            stageLocalTopLeft = Offset(
                                b.left - stageRootOffset.x,
                                b.top - stageRootOffset.y
                            )
                            if (!activeFloating3d) {
                                stageWindowRect = r
                            }
                        }
                    }
                    .graphicsLayer {
                        if (activeFloating3d) {
                            // 悬浮态彻底停止平移外层 TextureView：完全保持容器静止，由 3D 相机空间世界坐标与 Z 弧线驱动成衣飞行
                            val livePose = computeLiveFloatingPose()
                            translationX = 0f
                            translationY = 0f
                            scaleX = 1f
                            scaleY = 1f
                            alpha = livePose.alpha
                            renderEffect = null
                        } else {
                            translationX = manPose.offsetXFraction * stageW
                            translationY = manPose.offsetYFraction * stageH
                            scaleX = manPose.scale
                            scaleY = manPose.scale
                            alpha = manPose.alpha
                            renderEffect = if (!highContrast && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S && manBlurPx > 0.6f) {
                                RenderEffect.createBlurEffect(
                                    manBlurPx,
                                    manBlurPx,
                                    Shader.TileMode.CLAMP
                                ).asComposeRenderEffect()
                            } else null
                        }
                    }
            ) {
                val assets = activeAssets
                if (assets != null) {
                    FilamentTryOnStage(
                        assets = assets,
                        selection = effectiveMannequinSelection,
                        sceneRetry = sceneRetry,
                        autoRotateEnabled = isVisibleToUser && viewModel.autoRotateEnabled && gestureOwner == GestureOwner.TURNTABLE_3D && !compareState.active && !activeFloating3d,
                        isDarkStage = isDarkStage,
                        surfaceType = SurfaceType.TextureSurface,
                        stageMode = if (activeFloating3d) FilamentStageMode.FLOATING_GARMENT else FilamentStageMode.MANNEQUIN_STAGE,
                        touchPassThrough = activeFloating3d || !isVisibleToUser,
                        floatingGarmentPath = if (activeFloating3d) floatingState.target?.glbPath else null,
                        prewarmFloatingGarmentPath = prewarmFloatingPath,
                        floatingLiveMotion = floatingLive,
                        floatingPoseProvider = computeLiveFloatingPose,
                        onFloatingModelStateChanged = { readyPath, failedPath ->
                            if (readyPath != null) {
                                loadedFloatingModelPath = readyPath
                                if (floatingState.phase == FloatingGarmentPhase.PREPARING &&
                                    floatingState.target?.glbPath == readyPath
                                ) {
                                    val promoted = FloatingGarmentReducer.onPreparedModelReady(floatingState)
                                    floatingState = promoted
                                    promoted.target?.let { startFloatingBreakoutAnimation(it) }
                                }
                            } else if (failedPath != null) {
                                if (loadedFloatingModelPath == failedPath) loadedFloatingModelPath = null
                                if (floatingState.phase == FloatingGarmentPhase.PREPARING &&
                                    floatingState.target?.glbPath == failedPath
                                ) {
                                    val fallback = FloatingGarmentReducer.onPreparedModelFailed(floatingState)
                                    floatingState = fallback
                                    fallback.target?.let { startFloatingBreakoutAnimation(it) }
                                } else if (floatingState.isActive &&
                                    floatingState.target?.glbPath == failedPath &&
                                    !floatingState.using2dFallback
                                ) {
                                    floatingState = FloatingGarmentReducer.markFallback2d(floatingState)
                                }
                            }
                        },
                        onFloatingModelDestroyed = { destroyedPath ->
                            floatingVramLedger.onModelDisposed(destroyedPath)
                        },
                        lightPreset = lightPreset,
                        lightOverride = goOutLightOverride,
                        orbitalYawOffsetDeg = orbitFrame.mannequinOrbitYawDeg,
                        orbitalDistanceMultiplier = orbitFrame.cameraDistanceScale,
                        interactionLocked = compareState.active || capturingCompareSnapshot || activeFloating3d,
                        personPathOverride = viewModel.activeBodyLocalPathOverride,
                        slotPathOverrides = if (compareState.active && compareState.showingSnapshotAOnLiveStage) emptyMap() else viewModel.slotPathOverrides,
                        extraGarmentOptions = extraGarmentOptions,
                        adaptationGeneration = viewModel.adaptationGeneration,
                        onRetry = { sceneRetry++ },
                        onBack = { orbitTo(StageFocusMode.MANNEQUIN_FRONT) },
                        onSceneReady = {},
                        onSceneBroken = { reason -> toastMessage = "造型暂不可用：$reason" },
                        onSnapshotChanged = { stageSnapshot = it },
                        onRollbackSlot = { slotKey, _, prevGarment, msg ->
                            viewModel.rollbackSlotSelection(prevGarment, slotKey, msg)
                            toastMessage = msg
                        },
                        onBindResetView = { resetViewAction = it },
                        onCameraParallaxChanged = { pitchNorm, visualZoom ->
                            cameraPitchNormalized = pitchNorm
                            cameraVisualZoom = visualZoom
                        },
                        modifier = Modifier.fillMaxSize()
                    )
                } else {
                    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                        Column(
                            horizontalAlignment = Alignment.CenterHorizontally,
                            verticalArrangement = Arrangement.spacedBy(OotdSpacing.Space150)
                        ) {
                            CircularProgressIndicator(color = OotdAccentIndigo)
                            Text("正在打开试衣间…", style = MaterialTheme.typography.bodySmall, color = OotdInkMuted)
                            OutlinedButton(onClick = onRetryLoad) { Text("重试") }
                        }
                    }
                }

                if (gestureOwner != GestureOwner.TURNTABLE_3D && !activeFloating3d) {
                    Box(
                        modifier = Modifier
                            .fillMaxSize()
                            .clickable(
                                indication = null,
                                interactionSource = remember { MutableInteractionSource() },
                                onClick = {
                                    if (spatialState.focusMode == StageFocusMode.RACK_FRONT) {
                                        orbitTo(StageFocusMode.MANNEQUIN_FRONT)
                                    }
                                }
                            )
                            .semantics { contentDescription = "点击斜后方虚化 3D 人台旋回前景精看" }
                    )
                }
            }

            // ==================== 对比态 1:1 纯净快照 A 裁剪层（与 FilamentTryOnStage 同坐标同边距，FillBounds 毫米级对齐） ====================
            val frozenA = compareBitmapA
            if (compareState.active && frozenA != null && !highContrast && !compareState.showingSnapshotAOnLiveStage) {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .zIndex(5f)
                        .padding(bottom = stageBottomPad)
                        .drawWithContent {
                            clipRect(
                                left = 0f,
                                top = 0f,
                                right = size.width * compareState.splitFraction,
                                bottom = size.height
                            ) {
                                this@drawWithContent.drawContent()
                            }
                        }
                ) {
                    Image(
                        bitmap = frozenA,
                        contentDescription = "原方案试穿对比图",
                        contentScale = ContentScale.FillBounds,
                        modifier = Modifier.fillMaxSize()
                    )
                }
            }

            // ==================== LAYER 2: 16% 空气透视薄雾层（严格介于后景 z=1 与前景 z=3 之间） ====================
            if (!highContrast && orbitFrame.backgroundMistAlpha > 0.005f) {
                val mistAlpha = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                    orbitFrame.backgroundMistAlpha
                } else {
                    (orbitFrame.backgroundMistAlpha * 1.45f).coerceAtMost(0.24f)
                }
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .zIndex(OrbitalSwapMath.LAYER_MIST_VEIL_Z)
                        .background(
                            if (isDarkStage) Color(0xFF101319).copy(alpha = mistAlpha)
                            else Color(0xFFFDFCFB).copy(alpha = mistAlpha)
                        )
                )
            }

            // ==================== LAYER 1 / 3B: 选衣工作区（核心浅橡木实体挂衣架 ⇄ 我的衣架宫格视图 ⇄ 逛新衣网购双列宫格） ====================
            val rackPose = orbitFrame.rack
            val rackBlurPx = with(density) { rackPose.blurDp.dp.toPx() }
            val rackTopPad = if (spatialState.focusMode == StageFocusMode.RACK_FRONT) 94.dp else 72.dp
            val rackBottomPad = bottomDockInset + 136.dp
            val gridTopPad = topHudClearance + 42.dp
            val gridBottomPad = bottomDockInset + 22.dp

            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .zIndex(rackPose.zIndex)
                    .graphicsLayer {
                        val bgDepth = if (floatingState.isActive) computeLiveFloatingPose().backdropScale else 1.0f
                        translationX = rackPose.offsetXFraction * stageW
                        translationY = rackPose.offsetYFraction * stageH
                        scaleX = rackPose.scale * bgDepth
                        scaleY = rackPose.scale * bgDepth
                        alpha = rackPose.alpha
                        renderEffect = if (!highContrast && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S && rackBlurPx > 0.6f) {
                            RenderEffect.createBlurEffect(
                                rackBlurPx,
                                rackBlurPx,
                                Shader.TileMode.CLAMP
                            ).asComposeRenderEffect()
                        } else null
                    }
            ) {
                val showShopGrid = spatialState.focusMode == StageFocusMode.RACK_FRONT &&
                    spatialState.rackMode == RackContextMode.SHOP_NEW
                val showMyWardrobeGrid = spatialState.focusMode == StageFocusMode.RACK_FRONT &&
                    spatialState.rackMode == RackContextMode.MY_WARDROBE_AI &&
                    spatialState.myRackViewMode == MyRackViewMode.GRID

                when {
                    showShopGrid -> {
                        ShopECommerceGrid(
                            items = filteredShopItems,
                            favoriteProductIds = favoriteProductIds,
                            hungToRackAssetIds = spatialState.hungToRackShopIds,
                            detachedItemId = floatingState.detachedItemId,
                            preparingItemId = floatingState.preparingItemId,
                            catalogVersion = catalogVersion,
                            stageRootOffset = stageRootOffset,
                            isDarkStage = isDarkStage,
                            topPadding = gridTopPad,
                            bottomPadding = gridBottomPad,
                            horizontalPadding = layoutMetrics.screenMargin,
                            resolveGlbPath = ::resolveLocalGlbPathForRackItem,
                            onPressPreload = ::prewarmFloatingItemOnPress,
                            onTapProductCard = { item, originRect ->
                                launchFloatingInspection(item, originRect, FloatingSourceOrigin.SHOP_GRID)
                            },
                            onToggleFavorite = { item ->
                                val pid = item.storeProduct?.productId
                                if (pid != null) {
                                    favoriteProductIds = favoriteStore.toggle(pid)
                                    toastMessage = if (favoriteProductIds.contains(pid)) "已收藏" else "已取消收藏"
                                } else {
                                    toastMessage = "已收藏"
                                }
                            },
                            modifier = Modifier.fillMaxSize()
                        )
                    }

                    showMyWardrobeGrid -> {
                        MyWardrobeGarmentGrid(
                            wardrobeItems = wardrobeItems,
                            pendingShopItems = hungAndPinnedShopItems,
                            detachedItemId = floatingState.detachedItemId,
                            preparingItemId = floatingState.preparingItemId,
                            catalogVersion = catalogVersion,
                            stageRootOffset = stageRootOffset,
                            isDarkStage = isDarkStage,
                            topPadding = gridTopPad,
                            bottomPadding = gridBottomPad,
                            horizontalPadding = layoutMetrics.screenMargin,
                            resolveGlbPath = ::resolveLocalGlbPathForRackItem,
                            onPressPreload = ::prewarmFloatingItemOnPress,
                            onTapGarmentCard = { item, originRect ->
                                launchFloatingInspection(item, originRect, FloatingSourceOrigin.MY_WARDROBE_GRID)
                            },
                            onAddNewGarment = onOpenWardrobeUpload,
                            onClearPendingShopItems = ::clearAllPinnedShopItems,
                            onSwitchBackToRail = {
                                spatialState = SpatialGalleryReducer.setMyRackViewMode(spatialState, MyRackViewMode.RACK_RAIL)
                            },
                            modifier = Modifier.fillMaxSize()
                        )
                    }

                    else -> {
                        // 100% 保留核心浅橡木实体挂衣架（兼任人台前景时的斜后方待命衣架与「我的衣架」默认核心态）
                        PhysicalInertiaRack(
                            items = currentPhysicalRailItems,
                            railSource = spatialState.physicalRailSource,
                            focusedIndex = spatialState.rackFocusedIndex,
                            isBackFace = spatialState.isBackFace,
                            catalogVersion = catalogVersion,
                            gesturesEnabled = gestureOwner == GestureOwner.RACK_RAIL && !floatingState.isActive,
                            detachedItemId = floatingState.detachedItemId,
                            onFocusedIndexChanged = { idx ->
                                spatialState = SpatialGalleryReducer.updateRackFocusedIndex(spatialState, idx)
                            },
                            onTapCenteredItem = { item ->
                                // 衣架界面点按居中衣物仅翻看正/背面（不自动替换人台衣服）
                                if (!item.rackBackAsset.isNullOrBlank()) {
                                    spatialState = SpatialGalleryReducer.toggleBackFace(spatialState)
                                } else {
                                    toastMessage = "点下面「3D 细看」可以转着看，再决定要不要上台试穿"
                                }
                            },
                            onInspect3dItem = { item, rectInRack ->
                                val rackTopOffsetPx = with(density) { rackTopPad.toPx() }
                                val stageRect = FloatingRectPx(
                                    left = rectInRack.left,
                                    top = rectInRack.top + rackTopOffsetPx,
                                    right = rectInRack.right,
                                    bottom = rectInRack.bottom + rackTopOffsetPx
                                )
                                launchFloatingInspection(item, stageRect, FloatingSourceOrigin.RACK_RAIL)
                            },
                            onTapEmptySpace = ::startReturnFloatingGarment,
                            onToggleBackFace = {
                                spatialState = SpatialGalleryReducer.toggleBackFace(spatialState)
                            },
                            onRequestRailSourceSwitch = { nextSource ->
                                spatialState = SpatialGalleryReducer.switchPhysicalRailSource(spatialState, nextSource)
                                onVibrateBlindCue(HapticCue.SWITCH)
                                toastMessage = if (nextSource == PhysicalRailSource.PENDING_NEW_AND_AI) {
                                    "已切到待试新款"
                                } else {
                                    "已切回我的旧衣"
                                }
                            },
                            onTapWhenBackground = {
                                if (spatialState.focusMode == StageFocusMode.MANNEQUIN_FRONT) {
                                    orbitTo(StageFocusMode.RACK_FRONT)
                                }
                            },
                            modifier = Modifier
                                .fillMaxSize()
                                .padding(top = rackTopPad, bottom = rackBottomPad)
                        )
                    }
                }
            }
        }
    }
}
