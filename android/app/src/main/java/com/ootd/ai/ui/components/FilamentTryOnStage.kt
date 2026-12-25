package com.ootd.ai.ui.components

import android.util.Log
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
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.onSizeChanged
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
import com.ootd.ai.ui.TurntableCameraManipulator
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdStudioColors
import dev.romainguy.kotlin.math.Float3
import io.github.sceneview.ModelLoadState
import io.github.sceneview.SceneView
import io.github.sceneview.loaders.ModelLoader
import io.github.sceneview.node.ModelNode
import io.github.sceneview.node.Node
import io.github.sceneview.rememberCameraNode
import io.github.sceneview.rememberEngine
import io.github.sceneview.rememberFillLightNode
import io.github.sceneview.rememberMainLightNode
import io.github.sceneview.rememberModelLoadState
import io.github.sceneview.rememberModelLoader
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
 * 加载模型：APK 内的资产（相对路径）走 SceneView 的资产加载；
 * 服务端下载到磁盘的包是绝对路径，必须用 File 直接读，
 * 并在退出/切换路径时调用 `modelLoader.destroyModel(asset)` 释放 4K VRAM（保留 Wave 0-1 修复）。
 */
@Composable
fun rememberTryOnModelState(modelLoader: ModelLoader, path: String?): ModelLoadState? {
    if (path.isNullOrEmpty()) return null
    if (!path.startsWith("/")) return rememberModelLoadState(modelLoader, path)

    var state by remember(path) { mutableStateOf<ModelLoadState?>(null) }
    var loadedAsset by remember(path) { mutableStateOf<FilamentAsset?>(null) }
    LaunchedEffect(path) {
        state = null
        val result = runCatching { modelLoader.createModelInstance(File(path)) }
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
    onBindResetView: (() -> Unit) -> Unit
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

    val turntableBaseState = rememberModelLoadState(modelLoader, "studio/turntable_base.glb")
    val turntableRotorState = rememberModelLoadState(modelLoader, "studio/turntable_rotor.glb")
    val turntableReady = turntableBaseState is ModelLoadState.Ready && turntableRotorState is ModelLoadState.Ready

    val turntableManipulator = remember { TurntableCameraManipulator() }
    var rotatingGroupNode by remember { mutableStateOf<Node?>(null) }

    LaunchedEffect(turntableManipulator) {
        onBindResetView { turntableManipulator.resetViewSmooth() }
    }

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

    // 仅随 sceneRetry 重建整个 SceneView，单槽位/人台路径变化仅重载对应 ModelLoader，保留相机/灯光/旋转角度无闪烁替换
    key(sceneRetry) {
        val personState = rememberTryOnModelState(modelLoader, effectivePersonPath)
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

        val innerState = rememberTryOnModelState(modelLoader, innerPath)
        val bottomState = rememberTryOnModelState(modelLoader, bottomPath)
        val outerState = rememberTryOnModelState(modelLoader, outerPath)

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
                if (turntableBaseState is ModelLoadState.Ready && turntableRotorState is ModelLoadState.Ready) {
                    ModelNode(
                        modelInstance = turntableBaseState.instance,
                        position = framingPivot
                    )
                }

                Node(
                    position = framingPivot,
                    rotation = Float3(0f, turntableManipulator.yawDeg, 0f),
                    apply = {
                        rotatingGroupNode = this
                        rotation = Float3(0f, turntableManipulator.yawDeg, 0f)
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

            if (personState is ModelLoadState.Loading || personState == null) {
                StageStatusCard(text = "正在准备试衣造型…", isDarkStage = isDarkStage)
            }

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
