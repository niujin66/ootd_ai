package com.ootd.ai.ui.components

import android.net.Uri
import android.util.Log
import android.view.TextureView
import android.view.View
import android.view.ViewGroup
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.google.android.filament.gltfio.FilamentAsset
import com.ootd.ai.BuildConfig
import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.ui.PublishGate
import com.ootd.ai.ui.LayeredOutfitSelection
import com.ootd.ai.ui.LayeredOutfitState
import com.ootd.ai.ui.StageBounds
import com.ootd.ai.ui.StudioLightPreset
import com.ootd.ai.ui.TurntableCameraManipulator
import com.ootd.ai.ui.spatial.FilamentLightTarget
import com.ootd.ai.ui.spatial.FloatingGarmentPose
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdStudioColors
import dev.romainguy.kotlin.math.Float3
import io.github.sceneview.ModelLoadState
import io.github.sceneview.SceneView
import io.github.sceneview.SurfaceType
import io.github.sceneview.loaders.ModelLoadProgress
import io.github.sceneview.loaders.ModelLoader
import io.github.sceneview.model.model
import io.github.sceneview.node.ModelNode
import io.github.sceneview.node.Node
import io.github.sceneview.rememberCameraNode
import io.github.sceneview.rememberEngine
import io.github.sceneview.rememberFillLightNode
import io.github.sceneview.rememberMainLightNode
import io.github.sceneview.rememberModelLoader
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.io.File

private val DEFAULT_PERSON_STAGE_BOUNDS = StageBounds(
    minX = -0.325f,
    maxX = 0.325f,
    minY = 0.0f,
    maxY = 1.683f,
    minZ = -0.142f,
    maxZ = 0.142f
)

/**
 * 舞台状态快照，用于驱动抽屉加载指示器、收藏校验与阅读摘要。
 */
data class TryOnStageSnapshot(
    val personReady: Boolean = false,
    val loadedPersonPath: String? = null,
    val loadingAssetIdBySlot: Map<String, String> = emptyMap(),
    val loadedAssetIdBySlot: Map<String, String> = emptyMap(),
    val loadedPathBySlot: Map<String, String> = emptyMap(),
    val appliedSelection: LayeredOutfitSelection = LayeredOutfitSelection()
)

/**
 * 单 Filament 引擎双态视图模式（严格单一 Engine，零显存翻倍）：
 * - [MANNEQUIN_STAGE]：正常渲染浅橡木圆台 + 人台 + 3 槽位叠穿成衣；
 * - [FLOATING_GARMENT]：隐藏圆台与人模节点，仅渲染当前从衣架摘下的单件 3D 成衣（背景全透明，无遮罩）。
 */
enum class FilamentStageMode {
    MANNEQUIN_STAGE,
    FLOATING_GARMENT
}

/**
 * 将本地磁盘绝对路径转为 `file://` URI，APK 内相对路径保持原样，
 * 统一交给 SceneView 的 `awaitModelInstance` 在后台 IO/Default 线程读取与解纹理（杜绝主线程同步阻塞）。
 */
private fun normalizeModelLocation(path: String): String =
    if (path.startsWith("/")) Uri.fromFile(File(path)).toString() else path

/**
 * 串行异步模型加载器（根治人台加载慢与主线程卡顿）：
 * - SceneView / gltfio 在同一 `ModelLoader` 上并发触发多次 `asyncBeginLoad` 时，
 *   第二次加载会阻塞主线程等待前一次纹理全部解码完（见 `ModelLoader.kt` 官方源码说明）；
 * - 通过轻量级 `Mutex` 将同一引擎内的模型加载串行排队，且所有读取/解码均走 `awaitModelInstance` 后台线程，
 *   退出或切路径时在 `DisposableEffect.onDispose` 确定性调用 `modelLoader.destroyModel(asset)` 释放显存。
 */
@Composable
private fun rememberQueuedAsyncModelState(
    modelLoader: ModelLoader,
    loadMutex: Mutex,
    path: String?,
    enabled: Boolean = true,
    initialDelayMs: Long = 0L,
    onModelDestroyed: (String) -> Unit = {}
): ModelLoadState? {
    if (!enabled || path.isNullOrBlank()) return null
    val location = remember(path) { normalizeModelLocation(path) }
    val state = remember(modelLoader, location) {
        mutableStateOf<ModelLoadState>(
            ModelLoadState.Loading(ModelLoadProgress(ModelLoadProgress.Stage.Reading, 0f))
        )
    }
    val scope = rememberCoroutineScope()
    DisposableEffect(modelLoader, location) {
        var readyAsset: FilamentAsset? = null
        val job = scope.launch {
            if (initialDelayMs > 0L) delay(initialDelayMs)
            try {
                val instance = loadMutex.withLock {
                    modelLoader.awaitModelInstance(location) { progress ->
                        state.value = ModelLoadState.Loading(progress)
                    }
                }
                readyAsset = instance.model
                state.value = ModelLoadState.Ready(instance)
            } catch (c: CancellationException) {
                throw c
            } catch (t: Throwable) {
                state.value = ModelLoadState.Failed(t)
            }
        }
        onDispose {
            job.cancel()
            readyAsset?.let { asset ->
                runCatching { modelLoader.destroyModel(asset) }
                onModelDestroyed(path)
            }
            readyAsset = null
        }
    }
    return state.value
}

/**
 * 兼容外部旧调用入口（如历史 TryOnScreen）：走后台 `awaitModelInstance` 加载并在退出时释放显存。
 */
@Composable
fun rememberTryOnModelState(modelLoader: ModelLoader, path: String?): ModelLoadState? {
    val localMutex = remember(modelLoader) { Mutex() }
    return rememberQueuedAsyncModelState(
        modelLoader = modelLoader,
        loadMutex = localMutex,
        path = path
    )
}

/**
 * 独立 3D 试衣圆形旋转展示台（B-1 架构拆分）。
 *
 * 封装 Filament 引擎、灯光、实体 0.96m 圆台、人模/L1/L2 分层共轴旋转、
 * 0.72 Smoothstep 取景、R02 加载失败保旧衣与 PublishGate 门禁。
 */
@Composable
fun FilamentTryOnStage(
    assets: ActiveAssets,
    selection: LayeredOutfitSelection,
    sceneRetry: Int,
    autoRotateEnabled: Boolean,
    isDarkStage: Boolean,
    modifier: Modifier = Modifier,
    surfaceType: SurfaceType = SurfaceType.TextureSurface,
    stageMode: FilamentStageMode = FilamentStageMode.MANNEQUIN_STAGE,
    touchPassThrough: Boolean = stageMode == FilamentStageMode.FLOATING_GARMENT,
    floatingGarmentPath: String? = null,
    prewarmFloatingGarmentPath: String? = null,
    floatingPoseProvider: (() -> FloatingGarmentPose)? = null,
    floatingYawDeg: Float = 0f,
    floatingPitchDeg: Float = 0f,
    floatingRollDeg: Float = 0f,
    floatingScaleFactor: Float = 1.0f,
    onFloatingModelStateChanged: (readyPath: String?, failedPath: String?) -> Unit = { _, _ -> },
    onFloatingModelDestroyed: (String) -> Unit = {},
    lightPreset: StudioLightPreset = StudioLightPreset.GALLERY,
    lightOverride: FilamentLightTarget? = null,
    orbitalYawOffsetDeg: Float = 0f,
    orbitalDistanceMultiplier: Float = 1.0f,
    interactionLocked: Boolean = false,
    personPathOverride: String? = null,
    slotPathOverrides: Map<String, String> = emptyMap(),
    extraGarmentOptions: List<GarmentOption> = emptyList(),
    adaptationGeneration: Long = 0L,
    onLayerRenderConfirmed: (slot: String, path: String, generation: Long) -> Unit = { _, _, _ -> },
    onRetry: () -> Unit,
    onBack: () -> Unit,
    onSceneReady: () -> Unit,
    onSceneBroken: (reason: String) -> Unit,
    onSnapshotChanged: (TryOnStageSnapshot) -> Unit,
    onRollbackSlot: (slotKey: String, failedGarment: GarmentOption, prevGarment: GarmentOption?, message: String) -> Unit,
    onBindResetView: (() -> Unit) -> Unit,
    onCameraParallaxChanged: (pitchNormalized: Float, visualZoom: Float) -> Unit = { _, _ -> }
) {
    val engine = rememberEngine()
    val modelLoader = rememberModelLoader(engine)
    val modelLoadMutex = remember(modelLoader) { Mutex() }
    val cameraNode = rememberCameraNode(engine)
    val hostComposeView = LocalView.current
    val latestFloatingPoseProvider by rememberUpdatedState(floatingPoseProvider)
    val latestStageMode by rememberUpdatedState(stageMode)

    // 悬浮细看态下令 TextureView 让渡原生触摸消费（SceneRenderer 默认 OnTouchListener 恒返回 true），
    // 配合外层 sharePointerInputWithSiblings 实现轮廓外空白区 100% 真实点击穿透给下层衣架，同时保持 60fps 正常渲染。
    LaunchedEffect(hostComposeView, touchPassThrough, sceneRetry) {
        fun applyTextureTouchPassThrough(root: View, passThrough: Boolean): Boolean {
            var found = false
            if (root is TextureView) {
                root.isEnabled = !passThrough
                found = true
            } else if (root is ViewGroup) {
                for (i in 0 until root.childCount) {
                    if (applyTextureTouchPassThrough(root.getChildAt(i), passThrough)) {
                        found = true
                    }
                }
            }
            return found
        }
        if (!applyTextureTouchPassThrough(hostComposeView, touchPassThrough)) {
            androidx.compose.runtime.withFrameNanos { }
            applyTextureTouchPassThrough(hostComposeView, touchPassThrough)
        }
    }
    DisposableEffect(hostComposeView) {
        onDispose {
            fun restoreEnabled(root: View) {
                if (root is TextureView) {
                    root.isEnabled = true
                } else if (root is ViewGroup) {
                    for (i in 0 until root.childCount) {
                        restoreEnabled(root.getChildAt(i))
                    }
                }
            }
            restoreEnabled(hostComposeView)
        }
    }
    // V2 北欧画廊主光：左上斜向暖白窗光（与大理石墙地窗光及右侧淡黄折页受光方向严格一致）
    val mainLightNode = rememberMainLightNode(engine) {
        intensity = 19_500f
        lightDirection = Float3(0.46f, -0.56f, -0.69f)
    }
    // 柔和冷白轮廓补光，突出成衣织物层次与浅橡木圆台边沿光泽
    val fillLightNode = rememberFillLightNode(engine) {
        intensity = 11_200f
        lightDirection = Float3(-0.54f, -0.22f, 0.81f)
    }

    LaunchedEffect(lightPreset, isDarkStage, lightOverride) {
        val lm = engine.lightManager
        val mainInst = lm.getInstance(mainLightNode.entity)
        val fillInst = lm.getInstance(fillLightNode.entity)
        if (lightOverride != null) {
            mainLightNode.intensity = lightOverride.mainIntensity
            mainLightNode.lightDirection = Float3(
                lightOverride.mainDirX,
                lightOverride.mainDirY,
                lightOverride.mainDirZ
            )
            fillLightNode.intensity = lightOverride.fillIntensity
            fillLightNode.lightDirection = Float3(
                lightOverride.fillDirX,
                lightOverride.fillDirY,
                lightOverride.fillDirZ
            )
            if (mainInst != 0) lm.setColor(mainInst, lightOverride.mainR, lightOverride.mainG, lightOverride.mainB)
            if (fillInst != 0) lm.setColor(fillInst, lightOverride.fillR, lightOverride.fillG, lightOverride.fillB)
            return@LaunchedEffect
        }
        when {
            isDarkStage || lightPreset == StudioLightPreset.OBSIDIAN -> {
                mainLightNode.intensity = 16_000f
                mainLightNode.lightDirection = Float3(0.40f, -0.52f, -0.75f)
                fillLightNode.intensity = 8_600f
                fillLightNode.lightDirection = Float3(-0.56f, -0.20f, 0.80f)
                if (mainInst != 0) lm.setColor(mainInst, 1.00f, 0.96f, 0.90f)
                if (fillInst != 0) lm.setColor(fillInst, 0.78f, 0.89f, 1.00f)
            }
            lightPreset == StudioLightPreset.MIST -> {
                mainLightNode.intensity = 17_800f
                mainLightNode.lightDirection = Float3(0.38f, -0.55f, -0.74f)
                fillLightNode.intensity = 12_200f
                fillLightNode.lightDirection = Float3(-0.50f, -0.26f, 0.82f)
                if (mainInst != 0) lm.setColor(mainInst, 0.96f, 0.98f, 1.00f)
                if (fillInst != 0) lm.setColor(fillInst, 0.88f, 0.94f, 1.00f)
            }
            else -> {
                // GALLERY：左上暖白自然晨光 + 柔和冷白轮廓补光，与浅瓷白大理石背景及浅橡木圆台严格同向
                mainLightNode.intensity = 19_500f
                mainLightNode.lightDirection = Float3(0.46f, -0.56f, -0.69f)
                fillLightNode.intensity = 11_200f
                fillLightNode.lightDirection = Float3(-0.54f, -0.22f, 0.81f)
                if (mainInst != 0) lm.setColor(mainInst, 1.00f, 0.975f, 0.935f)
                if (fillInst != 0) lm.setColor(fillInst, 0.90f, 0.955f, 1.00f)
            }
        }
    }

    val turntableManipulator = remember { TurntableCameraManipulator() }
    var mannequinStageRootNode by remember { mutableStateOf<Node?>(null) }
    var rotatingGroupNode by remember { mutableStateOf<Node?>(null) }
    var floatingGroupNode by remember { mutableStateOf<Node?>(null) }
    var floatingCenterOffset by remember(floatingGarmentPath) { mutableStateOf(Float3(0f, 0.96f, 0f)) }
    var floatingAutoScale by remember(floatingGarmentPath) { mutableStateOf(1.18f) }

    LaunchedEffect(turntableManipulator) {
        onBindResetView { turntableManipulator.resetViewSmooth() }
    }

    LaunchedEffect(autoRotateEnabled) {
        turntableManipulator.autoRotateEnabled = autoRotateEnabled
    }

    LaunchedEffect(interactionLocked, stageMode) {
        turntableManipulator.interactionLocked = interactionLocked || stageMode == FilamentStageMode.FLOATING_GARMENT
        turntableManipulator.floatingAnimationActive = stageMode == FilamentStageMode.FLOATING_GARMENT
        // 永不卸载人台与圆台节点：仅通过 isVisible 毫秒级切换显示，杜绝切回后人台消失（卡没）
        mannequinStageRootNode?.isVisible = (stageMode == FilamentStageMode.MANNEQUIN_STAGE)
    }

    // 外部空间环绕偏航与拉远倍率注入：不篡改用户自身旋转角与双指缩放，同时主动唤醒 SceneView OnDemand 渲染帧
    LaunchedEffect(orbitalYawOffsetDeg, orbitalDistanceMultiplier, stageMode, floatingYawDeg, floatingPitchDeg, floatingRollDeg, floatingScaleFactor) {
        turntableManipulator.orbitalYawOffsetDeg = if (stageMode == FilamentStageMode.FLOATING_GARMENT) 0f else orbitalYawOffsetDeg
        turntableManipulator.orbitalDistanceMultiplier = if (stageMode == FilamentStageMode.FLOATING_GARMENT) 0.86f else orbitalDistanceMultiplier
        cameraNode.transform = turntableManipulator.getTransform()
        rotatingGroupNode?.rotation = Float3(0f, turntableManipulator.effectiveYawDeg, 0f)
        mannequinStageRootNode?.isVisible = (stageMode == FilamentStageMode.MANNEQUIN_STAGE)
        floatingGroupNode?.let { fn ->
            val livePose = latestFloatingPoseProvider?.invoke()
            val yaw = livePose?.yawDeg ?: floatingYawDeg
            val pitch = livePose?.pitchDeg ?: floatingPitchDeg
            val roll = livePose?.rollDeg ?: floatingRollDeg
            val scaleF = livePose?.scale ?: floatingScaleFactor
            fn.rotation = Float3(pitch, yaw, roll)
            val s = (floatingAutoScale * scaleF).coerceIn(0.20f, 3.2f)
            fn.scale = Float3(s, s, s)
        }
    }

    val lifecycleOwner = LocalLifecycleOwner.current
    DisposableEffect(lifecycleOwner, turntableManipulator, onCameraParallaxChanged) {
        turntableManipulator.onYawApplied = { yaw ->
            rotatingGroupNode?.rotation = Float3(0f, yaw, 0f)
        }
        turntableManipulator.onCameraParallaxChanged = { pitchNorm, visualZoom ->
            onCameraParallaxChanged(pitchNorm, visualZoom)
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
            turntableManipulator.onCameraParallaxChanged = null
        }
    }

    val garments = remember(assets.garments, extraGarmentOptions) {
        if (extraGarmentOptions.isEmpty()) assets.garments
        else {
            val map = linkedMapOf<String, GarmentOption>()
            assets.garments.forEach { map[it.assetId] = it }
            extraGarmentOptions.forEach { map[it.assetId] = it }
            map.values.toList()
        }
    }
    val garmentsById = remember(garments) { garments.associateBy { it.assetId } }
    val multiSlot = remember(garments) { LayeredOutfitState.isMultiSlot(garments) }
    val effectivePersonPath = personPathOverride?.takeIf { it.isNotBlank() } ?: assets.personPath

    var personBounds by remember(sceneRetry) { mutableStateOf<StageBounds?>(null) }
    var stageSizePx by remember { mutableStateOf(IntSize.Zero) }
    var framingPivot by remember(sceneRetry) { mutableStateOf(Float3(0f, 0f, 0f)) }

    // 仅随 sceneRetry 重建整个 SceneView；所有模型严格经由单引擎串行队列后台加载：
    // 优先加载人模（最快现身），待人模就绪后再依次串行载入圆台与下装/内搭/外套，杜绝 gltfio 并发抢占锁死主线程
    key(sceneRetry) {
        val personState = rememberQueuedAsyncModelState(
            modelLoader = modelLoader,
            loadMutex = modelLoadMutex,
            path = effectivePersonPath
        )
        val personLoadedOrFailed = personState is ModelLoadState.Ready || personState is ModelLoadState.Failed

        val turntableBaseState = rememberQueuedAsyncModelState(
            modelLoader = modelLoader,
            loadMutex = modelLoadMutex,
            path = "studio/turntable_base.glb",
            enabled = personLoadedOrFailed
        )
        val turntableRotorState = rememberQueuedAsyncModelState(
            modelLoader = modelLoader,
            loadMutex = modelLoadMutex,
            path = "studio/turntable_rotor.glb",
            enabled = turntableBaseState is ModelLoadState.Ready || turntableBaseState is ModelLoadState.Failed
        )
        val turntableReady = turntableBaseState is ModelLoadState.Ready && turntableRotorState is ModelLoadState.Ready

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

        val innerReq = selection.idFor(LayeredOutfitState.SLOT_INNER_TOP)?.let { garmentsById[it] }
        val bottomReq = selection.idFor(LayeredOutfitState.SLOT_BOTTOM)?.let { garmentsById[it] }
        val outerReq = selection.idFor(LayeredOutfitState.SLOT_OUTERWEAR)?.let { garmentsById[it] }
        val fallbackSingleReq = if (!multiSlot) {
            selection.slotAssignments.values.firstOrNull()?.let { garmentsById[it] }
        } else null

        val innerPath = innerReq?.let { slotPathOverrides[LayeredOutfitState.SLOT_INNER_TOP] ?: it.path }
            ?: fallbackSingleReq?.let { slotPathOverrides[it.slot] ?: it.path }
        val bottomPath = bottomReq?.let { slotPathOverrides[LayeredOutfitState.SLOT_BOTTOM] ?: it.path }
        val outerPath = outerReq?.let { slotPathOverrides[LayeredOutfitState.SLOT_OUTERWEAR] ?: it.path }

        // 严格分步串行载入：人模就绪 -> 下装 -> 内搭 -> 外套，完全消除并发卡顿
        val bottomState = rememberQueuedAsyncModelState(
            modelLoader = modelLoader,
            loadMutex = modelLoadMutex,
            path = bottomPath,
            enabled = personLoadedOrFailed
        )
        val bottomSettled = bottomPath.isNullOrBlank() || bottomState is ModelLoadState.Ready || bottomState is ModelLoadState.Failed
        val innerState = rememberQueuedAsyncModelState(
            modelLoader = modelLoader,
            loadMutex = modelLoadMutex,
            path = innerPath,
            enabled = personLoadedOrFailed && bottomSettled
        )
        val innerSettled = innerPath.isNullOrBlank() || innerState is ModelLoadState.Ready || innerState is ModelLoadState.Failed
        val outerState = rememberQueuedAsyncModelState(
            modelLoader = modelLoader,
            loadMutex = modelLoadMutex,
            path = outerPath,
            enabled = personLoadedOrFailed && bottomSettled && innerSettled
        )
        // 悬浮单品与按下抢跑共用唯一槽位（0ms 零延迟启动，充分利用手指按下到抬手的 70–120ms 窗口，第 0 帧即真 3D 破框）
        val effectiveFloatingPath = if (stageMode == FilamentStageMode.FLOATING_GARMENT) {
            floatingGarmentPath
        } else {
            prewarmFloatingGarmentPath
        }
        val floatingModelState = rememberQueuedAsyncModelState(
            modelLoader = modelLoader,
            loadMutex = modelLoadMutex,
            path = effectiveFloatingPath,
            initialDelayMs = 0L,
            onModelDestroyed = onFloatingModelDestroyed
        )

        LaunchedEffect(effectiveFloatingPath, floatingModelState) {
            if (effectiveFloatingPath.isNullOrBlank()) {
                onFloatingModelStateChanged(null, null)
            } else {
                when (floatingModelState) {
                    is ModelLoadState.Ready -> onFloatingModelStateChanged(effectiveFloatingPath, null)
                    is ModelLoadState.Failed -> onFloatingModelStateChanged(null, effectiveFloatingPath)
                    else -> Unit
                }
            }
        }

        var appliedStates by remember { mutableStateOf<Map<String, ModelLoadState.Ready>>(emptyMap()) }
        var loadedAssetIdBySlot by remember { mutableStateOf<Map<String, String>>(emptyMap()) }
        var loadedPathBySlot by remember { mutableStateOf<Map<String, String>>(emptyMap()) }
        var appliedSelection by remember { mutableStateOf(LayeredOutfitSelection()) }
        var garmentVerified by remember { mutableStateOf(false) }
        var rollbackGuard by remember { mutableStateOf(false) }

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
        fun ObserveSlotState(slotKey: String, reqGarment: GarmentOption?, reqPath: String?, state: ModelLoadState?) {
            LaunchedEffect(state, reqGarment?.assetId, reqPath, adaptationGeneration, personState) {
                if (rollbackGuard) return@LaunchedEffect
                if (reqGarment == null) {
                    appliedStates = appliedStates - slotKey
                    loadedAssetIdBySlot = loadedAssetIdBySlot - slotKey
                    loadedPathBySlot = loadedPathBySlot - slotKey
                    appliedSelection = LayeredOutfitState.clearSlot(appliedSelection, slotKey)
                    return@LaunchedEffect
                }
                when (state) {
                    is ModelLoadState.Ready -> {
                        appliedStates = appliedStates + (slotKey to state)
                        loadedAssetIdBySlot = loadedAssetIdBySlot + (slotKey to reqGarment.assetId)
                        if (!reqPath.isNullOrBlank()) {
                            loadedPathBySlot = loadedPathBySlot + (slotKey to reqPath)
                        }
                        appliedSelection = LayeredOutfitState.selectGarment(appliedSelection, reqGarment)
                        garmentVerified = true
                        // 仅当人体和该槽位均 Ready 且等待下一渲染帧推进后再通知上层确认试穿（注：真机屏幕实显另需 Level 6 真机验收）
                        if (personState is ModelLoadState.Ready && !reqPath.isNullOrBlank()) {
                            androidx.compose.runtime.withFrameNanos { }
                            onLayerRenderConfirmed(slotKey, reqPath, adaptationGeneration)
                        }
                    }

                    is ModelLoadState.Failed -> {
                        val prevId = appliedSelection.idFor(slotKey)
                        if (prevId != null && prevId != reqGarment.assetId) {
                            rollbackGuard = true
                            onRollbackSlot(
                                slotKey,
                                reqGarment,
                                garmentsById[prevId],
                                "${reqGarment.label} 加载失败，已保留上一件"
                            )
                        } else if (appliedStates.isEmpty()) {
                            onSceneBroken("衣物模型解不开")
                        } else {
                            onRollbackSlot(
                                slotKey,
                                reqGarment,
                                null,
                                "${reqGarment.label} 加载失败，已跳过"
                            )
                        }
                    }

                    else -> Unit
                }
            }
        }

        if (multiSlot) {
            ObserveSlotState(LayeredOutfitState.SLOT_INNER_TOP, innerReq, innerPath, innerState)
            ObserveSlotState(LayeredOutfitState.SLOT_BOTTOM, bottomReq, bottomPath, bottomState)
            ObserveSlotState(LayeredOutfitState.SLOT_OUTERWEAR, outerReq, outerPath, outerState)
        } else {
            val singleSlot = fallbackSingleReq?.slot ?: LayeredOutfitState.SLOT_INNER_TOP
            ObserveSlotState(singleSlot, fallbackSingleReq, innerPath, innerState)
        }

        LaunchedEffect(selection) {
            if (rollbackGuard) rollbackGuard = false
        }

        val loadingIds = remember(innerReq, innerState, outerReq, outerState, bottomReq, bottomState) {
            buildMap {
                if (innerReq != null && innerState !is ModelLoadState.Ready && innerState !is ModelLoadState.Failed) {
                    put(LayeredOutfitState.SLOT_INNER_TOP, innerReq.assetId)
                }
                if (outerReq != null && outerState !is ModelLoadState.Ready && outerState !is ModelLoadState.Failed) {
                    put(LayeredOutfitState.SLOT_OUTERWEAR, outerReq.assetId)
                }
                if (bottomReq != null && bottomState !is ModelLoadState.Ready && bottomState !is ModelLoadState.Failed) {
                    put(LayeredOutfitState.SLOT_BOTTOM, bottomReq.assetId)
                }
            }
        }

        LaunchedEffect(personState, effectivePersonPath, loadingIds, loadedAssetIdBySlot, loadedPathBySlot, appliedSelection) {
            onSnapshotChanged(
                TryOnStageSnapshot(
                    personReady = personState is ModelLoadState.Ready,
                    loadedPersonPath = if (personState is ModelLoadState.Ready) effectivePersonPath else null,
                    loadingAssetIdBySlot = loadingIds,
                    loadedAssetIdBySlot = loadedAssetIdBySlot,
                    loadedPathBySlot = loadedPathBySlot,
                    appliedSelection = appliedSelection
                )
            )
        }

        Box(
            modifier = modifier
                .fillMaxWidth()
                .onSizeChanged { stageSizePx = it }
        ) {
            SceneView(
                modifier = Modifier.fillMaxSize(),
                surfaceType = surfaceType,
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
                    rotatingGroupNode?.rotation = Float3(0f, turntableManipulator.effectiveYawDeg, 0f)
                    if (latestStageMode == FilamentStageMode.FLOATING_GARMENT) {
                        floatingGroupNode?.let { fn ->
                            val livePose = latestFloatingPoseProvider?.invoke()
                            val yaw = livePose?.yawDeg ?: floatingYawDeg
                            val pitch = livePose?.pitchDeg ?: floatingPitchDeg
                            val roll = livePose?.rollDeg ?: floatingRollDeg
                            val scaleF = livePose?.scale ?: floatingScaleFactor
                            fn.rotation = Float3(pitch, yaw, roll)
                            val s = (floatingAutoScale * scaleF).coerceIn(0.20f, 3.2f)
                            fn.scale = Float3(s, s, s)
                        }
                    }
                }
            ) {
                // 1. 常驻人台与浅橡木圆台根节点：严禁随模式切换卸载，仅通过 isVisible 切换显隐，彻底根治人台“卡没”
                Node(
                    apply = {
                        mannequinStageRootNode = this
                        isVisible = (stageMode == FilamentStageMode.MANNEQUIN_STAGE)
                    }
                ) {
                    if (turntableBaseState is ModelLoadState.Ready && turntableRotorState is ModelLoadState.Ready) {
                        ModelNode(
                            modelInstance = turntableBaseState.instance,
                            position = framingPivot
                        )
                    }

                    Node(
                        position = framingPivot,
                        rotation = Float3(0f, turntableManipulator.effectiveYawDeg, 0f),
                        apply = {
                            rotatingGroupNode = this
                            rotation = Float3(0f, turntableManipulator.effectiveYawDeg, 0f)
                        }
                    ) {
                        if (turntableBaseState is ModelLoadState.Ready && turntableRotorState is ModelLoadState.Ready) {
                            ModelNode(modelInstance = turntableRotorState.instance)
                        }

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

                // 2. 临时悬浮成衣节点：仅在 FLOATING_GARMENT 态加载与挂载，退出立即销毁资产释放显存
                if (stageMode == FilamentStageMode.FLOATING_GARMENT) {
                    (floatingModelState as? ModelLoadState.Ready)?.let { fReady ->
                        val initPose = latestFloatingPoseProvider?.invoke()
                        val s = (floatingAutoScale * (initPose?.scale ?: floatingScaleFactor)).coerceIn(0.20f, 3.2f)
                        Node(
                            position = Float3(framingPivot.x, framingPivot.y + 0.94f, framingPivot.z),
                            rotation = Float3(
                                initPose?.pitchDeg ?: floatingPitchDeg,
                                initPose?.yawDeg ?: floatingYawDeg,
                                initPose?.rollDeg ?: floatingRollDeg
                            ),
                            scale = Float3(s, s, s),
                            apply = {
                                floatingGroupNode = this
                            }
                        ) {
                            Node(
                                position = Float3(
                                    -floatingCenterOffset.x,
                                    -floatingCenterOffset.y,
                                    -floatingCenterOffset.z
                                )
                            ) {
                                ModelNode(
                                    modelInstance = fReady.instance,
                                    apply = {
                                        val box = boundingBox
                                        val c = box.center
                                        val h = box.halfExtent
                                        val maxSpan = maxOf(h[0] * 2f, h[1] * 2f, h[2] * 2f).coerceAtLeast(0.25f)
                                        val targetScale = (1.16f / maxSpan).coerceIn(0.65f, 2.4f)
                                        val nextCenter = Float3(c[0], c[1], c[2])
                                        if (nextCenter != floatingCenterOffset) floatingCenterOffset = nextCenter
                                        if (kotlin.math.abs(targetScale - floatingAutoScale) > 0.02f) {
                                            floatingAutoScale = targetScale
                                        }
                                    }
                                )
                            }
                        }
                    }
                }
            }

            if (stageMode == FilamentStageMode.MANNEQUIN_STAGE && (personState is ModelLoadState.Loading || personState == null)) {
                StageStatusCard(text = "正在准备试衣造型…", isDarkStage = isDarkStage)
            }

            if (stageMode == FilamentStageMode.MANNEQUIN_STAGE) {
                (personState as? ModelLoadState.Failed)?.let { failed ->
                    StageFailedCard(
                        title = "试衣模型加载失败",
                        detail = failed.error.message ?: "无法读取模型资产",
                        isDarkStage = isDarkStage,
                        onRetry = onRetry,
                        onBack = onBack
                    )
                }
            }
        }
    }
}

@Composable
private fun StageStatusCard(text: String, isDarkStage: Boolean) {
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
private fun StageFailedCard(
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
                        modifier = Modifier.height(44.dp)
                    ) { Text("返回", color = ink) }
                }
            }
        }
    }
}
