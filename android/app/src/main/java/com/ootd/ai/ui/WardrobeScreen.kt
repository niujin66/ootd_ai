package com.ootd.ai.ui

import android.graphics.BitmapFactory
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.exponentialDecay
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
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
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.boundsInWindow
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.positionInWindow
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.zIndex
import com.ootd.ai.R
import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.CustomStoredItem
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.data.GlbByteWarmupCache
import com.ootd.ai.data.RackShowroomCatalog
import com.ootd.ai.data.RemotePerson
import com.ootd.ai.ui.components.FilamentStageMode
import com.ootd.ai.ui.components.FilamentTryOnStage
import com.ootd.ai.ui.components.FloatingGarmentOverlay
import com.ootd.ai.ui.components.FloatingLiveMotionState
import com.ootd.ai.ui.components.GarmentThumbnailWell
import com.ootd.ai.ui.components.IvoryLeatherSurface
import com.ootd.ai.ui.components.LiquidGlassBackdropHost
import com.ootd.ai.ui.components.LiquidGlassCircleButton
import com.ootd.ai.ui.components.LiquidGlassPillButton
import com.ootd.ai.ui.components.LiquidGlassTone
import com.ootd.ai.ui.components.NordicEditorialHeader
import com.ootd.ai.ui.components.NordicOakHangerWell
import com.ootd.ai.ui.components.NordicPleatAccentStrip
import com.ootd.ai.ui.components.OotdHangerIcon
import com.ootd.ai.ui.components.OotdRefreshIcon
import com.ootd.ai.ui.components.PreparingCardBorderShimmer
import com.ootd.ai.ui.components.ReconstructUploadCard
import com.ootd.ai.ui.components.garmentWellColorFor
import com.ootd.ai.ui.components.sharePointerInputWithSiblings
import com.ootd.ai.ui.spatial.FloatingGarmentPhase
import com.ootd.ai.ui.spatial.FloatingGarmentPhysics
import com.ootd.ai.ui.spatial.FloatingGarmentReducer
import com.ootd.ai.ui.spatial.FloatingGarmentState
import com.ootd.ai.ui.spatial.FloatingGarmentTarget
import com.ootd.ai.ui.spatial.FloatingRectPx
import com.ootd.ai.ui.spatial.FloatingSourceOrigin
import com.ootd.ai.ui.theme.LocalOotdBottomDockInset
import com.ootd.ai.ui.theme.LocalOotdDarkTheme
import com.ootd.ai.ui.theme.LocalOotdHighContrast
import com.ootd.ai.ui.theme.LocalOotdLayoutMetrics
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdAccentIndigoSoft
import com.ootd.ai.ui.theme.OotdAlabaster
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdJade
import com.ootd.ai.ui.theme.OotdLinen
import com.ootd.ai.ui.theme.OotdNavy
import com.ootd.ai.ui.theme.OotdOnInk
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdRose
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdTouchTarget
import io.github.sceneview.SurfaceType
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private enum class WardrobeFilter(val label: String, val slotKey: String?) {
    ALL("全部", null),
    INNER("内搭", LayeredOutfitState.SLOT_INNER_TOP),
    OUTER("外套", LayeredOutfitState.SLOT_OUTERWEAR),
    BOTTOM("下装", LayeredOutfitState.SLOT_BOTTOM)
}

private enum class UploadModalMode(val title: String) {
    PHOTO("用照片制作"),
    GLB("导入模型"),
    RECONSTRUCT_VIDEO("视频重建")
}

private data class TemplateChoice(val templateId: String, val slot: String, val title: String)

/**
 * 「我的衣橱」页面：
 * - 单行页头（衣橱总数归入标题）+ 图标同步 + 「+ 上传」
 * - 轻量文字 + 靛蓝下划线分类筛选
 * - 2 列 4:5 自适应托底大图卡片（白衣用冷浅灰，深衣用暖灰），去重复角标与每卡黑按钮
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
    onBack: (() -> Unit)? = null,
    onOpenRackShowroom: () -> Unit = {},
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
    var detailGarment by remember { mutableStateOf<GarmentOption?>(null) }

    // 独立衣橱宫格卡片接入第 0 帧真 3D 破框检视（按下抢跑 + 未就绪卡内 0.97× 扫光蓄力 + 44% 黑幕 + 底层 0.96× 双向纵深）
    val wardrobeContext = LocalContext.current
    val floatScope = rememberCoroutineScope()
    var wardrobeRootOffset by remember { mutableStateOf(Offset.Zero) }
    var floatingState by remember { mutableStateOf(FloatingGarmentState()) }
    var prewarmFloatingPath by remember { mutableStateOf<String?>(null) }
    var loadedFloatingModelPath by remember { mutableStateOf<String?>(null) }
    val floatingLive = remember { FloatingLiveMotionState() }
    var floatingGarmentMap by remember { mutableStateOf<Map<String, GarmentOption>>(emptyMap()) }
    val floatingAnim = remember { Animatable(0f) }
    val floatingYaw = remember { Animatable(0f) }
    val floatingPitch = remember { Animatable(0f) }
    var floatingAnimJob by remember { mutableStateOf<Job?>(null) }
    var floatingMomentumJob by remember { mutableStateOf<Job?>(null) }

    LaunchedEffect(assets?.garments) {
        val paths = assets?.garments.orEmpty()
            .map { it.path }
            .filter { it.isNotBlank() && !it.startsWith("http", ignoreCase = true) }
            .take(6)
        if (paths.isNotEmpty()) {
            GlbByteWarmupCache.warmPaths(wardrobeContext, paths)
        }
    }

    LaunchedEffect(floatingState.phase) {
        if (floatingState.phase == FloatingGarmentPhase.LAUNCHING || floatingState.phase == FloatingGarmentPhase.FLOATING) {
            var lastNanos = withFrameNanos { it }
            while (true) {
                val now = withFrameNanos { it }
                floatingLive.breathSec += ((now - lastNanos) / 1_000_000_000f).coerceIn(0f, 0.05f)
                lastNanos = now
            }
        }
    }

    fun runWardrobeFloatingAnim(durationMs: Int, onDone: () -> Unit) {
        floatingAnimJob?.cancel()
        floatingLive.progress = 0f
        floatingAnimJob = floatScope.launch {
            floatingAnim.snapTo(0f)
            // 强制线性时间输入 u ∈ [0, 1]，由 FloatingGarmentPhysics.computePose 执行单重缓动，杜绝双重缓动叠加
            floatingAnim.animateTo(
                targetValue = 1f,
                animationSpec = tween(durationMillis = durationMs, easing = LinearEasing)
            ) {
                floatingLive.progress = value
            }
            floatingLive.progress = 1f
            onDone()
        }
    }

    fun startWardrobeBreakoutAnimation() {
        floatingLive.resetAngles()
        floatScope.launch {
            floatingYaw.snapTo(0f)
            floatingPitch.snapTo(0f)
        }
        runWardrobeFloatingAnim(FloatingGarmentPhysics.LAUNCH_DURATION_MS) {
            floatingState = FloatingGarmentReducer.onLaunchCompleted(floatingState)
        }
    }

    fun dismissWardrobeFloating() {
        val cur = floatingState
        if (cur.isPreparing) {
            floatingState = FloatingGarmentReducer.cancelPreparing(cur)
            prewarmFloatingPath = null
            loadedFloatingModelPath = null
            return
        }
        if (!cur.isActive || cur.phase == FloatingGarmentPhase.RETURNING || cur.phase == FloatingGarmentPhase.TOSSING_TO_MANNEQUIN) return
        floatingMomentumJob?.cancel()
        floatingState = FloatingGarmentReducer.requestReturn(cur)
        runWardrobeFloatingAnim(FloatingGarmentPhysics.RETURN_DURATION_MS) {
            floatingState = FloatingGarmentReducer.onReturnCompleted(floatingState)
            prewarmFloatingPath = null
            loadedFloatingModelPath = null
        }
    }

    fun prewarmWardrobeItemOnPress(garment: GarmentOption) {
        if (floatingState.isActive) return
        if (garment.path.isNotBlank() && !garment.path.startsWith("http", ignoreCase = true)) {
            prewarmFloatingPath = garment.path
        }
    }

    fun launchWardrobeFloating(garment: GarmentOption, originRect: FloatingRectPx) {
        if (floatingState.isActive) {
            dismissWardrobeFloating()
            return
        }
        val meta = GarmentUiCatalog.resolveVisualMeta(garment, customMetaMap, assets?.catalogVersion.orEmpty())
        val rackSpec = RackShowroomCatalog.defaultItems.firstOrNull { it.linkedAssetId == garment.assetId }
        val cw = rackSpec?.colorways?.firstOrNull()
        val hasGlb = garment.path.isNotBlank() && !garment.path.startsWith("http", ignoreCase = true)
        val alreadyReady = hasGlb && loadedFloatingModelPath == garment.path
        if (hasGlb) prewarmFloatingPath = garment.path
        val target = FloatingGarmentTarget(
            id = "wardrobe-route-${garment.assetId}",
            assetId = garment.assetId,
            title = meta.shortName,
            slot = garment.slot,
            glbPath = if (hasGlb) garment.path else null,
            rackFrontAsset = if (customThumbMap.containsKey(garment.assetId)) null else cw?.frontAsset,
            rackBackAsset = if (customThumbMap.containsKey(garment.assetId)) null else cw?.backAsset,
            customThumbPath = customThumbMap[garment.assetId],
            isShopNew = false,
            sourceOrigin = FloatingSourceOrigin.MY_WARDROBE_GRID
        )
        floatingGarmentMap = floatingGarmentMap + (target.id to garment)
        floatingMomentumJob?.cancel()
        val next = FloatingGarmentReducer.launch(
            state = floatingState,
            target = target,
            originRect = originRect,
            hasValidGlb = hasGlb,
            isGlbAlreadyReady = alreadyReady
        )
        floatingState = next
        if (next.phase == FloatingGarmentPhase.LAUNCHING) {
            startWardrobeBreakoutAnimation()
        }
    }

    fun tossWardrobeFloatingToTryOn() {
        val cur = floatingState
        val target = cur.target ?: return
        if (cur.phase == FloatingGarmentPhase.TOSSING_TO_MANNEQUIN) return
        floatingMomentumJob?.cancel()
        floatingState = FloatingGarmentReducer.requestTossToMannequin(cur)
        runWardrobeFloatingAnim(FloatingGarmentPhysics.TOSS_DURATION_MS) {
            val done = FloatingGarmentReducer.onTossCompleted(floatingState)
            floatingState = done.nextState
            prewarmFloatingPath = null
            loadedFloatingModelPath = null
            val garment = floatingGarmentMap[target.id]
            if (garment != null) onTryGarment(garment) else onOpenTryOn()
        }
    }

    val catalogVersion = assets?.catalogVersion.orEmpty()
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

    val templateChoices = remember(allGarments, customMetaMap, catalogVersion) {
        allGarments
            .filter { !it.assetId.startsWith("custom-") }
            .map { g ->
                val meta = GarmentUiCatalog.resolveVisualMeta(g, customMetaMap, catalogVersion)
                TemplateChoice(templateId = g.assetId, slot = g.slot, title = meta.shortName)
            }
    }

    BoxWithConstraints(
        modifier = modifier
            .fillMaxSize()
            .background(OotdAlabaster)
            .onGloballyPositioned { coords ->
                wardrobeRootOffset = coords.positionInWindow()
            }
    ) {
        val layoutMetrics = LocalOotdLayoutMetrics.current
        val bottomDockInset = LocalOotdBottomDockInset.current
        val horizontalPad = layoutMetrics.screenMargin
        val gridCols = layoutMetrics.wardrobeColumns
        val highContrast = LocalOotdHighContrast.current
        val isDarkStage = LocalOotdDarkTheme.current || highContrast
        val stageW = constraints.maxWidth.toFloat().coerceAtLeast(360f)
        val stageH = constraints.maxHeight.toFloat().coerceAtLeast(640f)
        val floatingHitBox = remember(stageW, stageH) {
            FloatingGarmentPhysics.computeInspectHitBox(stageW, stageH)
        }
        val computeLiveFloatingPose: () -> com.ootd.ai.ui.spatial.FloatingGarmentPose = remember(
            floatingState,
            stageW,
            stageH
        ) {
            {
                FloatingGarmentPhysics.computePose(
                    state = floatingState.copy(progress = floatingLive.progress),
                    stageW = stageW,
                    stageH = stageH,
                    breathTimeSec = floatingLive.breathSec,
                    userYawDeg = floatingLive.userYawDeg,
                    userPitchDeg = floatingLive.userPitchDeg
                )
            }
        }

        LiquidGlassBackdropHost(
            modifier = Modifier.fillMaxSize(),
            overlay = {
                if (floatingState.isActive) {
                    val activeGarment = floatingState.target?.let { floatingGarmentMap[it.id] }
                    val activeMeta = activeGarment?.let {
                        GarmentUiCatalog.resolveVisualMeta(it, customMetaMap, catalogVersion)
                    }
                    FloatingGarmentOverlay(
                        state = floatingState,
                        hitBox = floatingHitBox,
                        poseProvider = computeLiveFloatingPose,
                        catalogVersion = catalogVersion,
                        visualMeta = activeMeta,
                        isDarkStage = isDarkStage,
                        bottomPadding = bottomDockInset + OotdSpacing.Space150,
                        horizontalMargin = horizontalPad,
                        renderVisualScrim = false,
                        onDragRotate = { dYaw, dPitch ->
                            floatingMomentumJob?.cancel()
                            val nextYaw = floatingLive.userYawDeg + dYaw
                            val nextPitch = (floatingLive.userPitchDeg + dPitch).coerceIn(-34f, 34f)
                            floatingLive.userYawDeg = nextYaw
                            floatingLive.userPitchDeg = nextPitch
                            floatScope.launch {
                                floatingYaw.snapTo(nextYaw)
                                floatingPitch.snapTo(nextPitch)
                            }
                        },
                        onDragMomentumRelease = { velYaw ->
                            floatingMomentumJob?.cancel()
                            floatingMomentumJob = floatScope.launch {
                                val clampedVel = velYaw.coerceIn(-260f, 260f)
                                if (kotlin.math.abs(clampedVel) > 18f) {
                                    floatingYaw.animateDecay(
                                        initialVelocity = clampedVel,
                                        animationSpec = exponentialDecay(frictionMultiplier = 3.2f)
                                    ) {
                                        floatingLive.userYawDeg = value
                                    }
                                }
                                floatingPitch.animateTo(
                                    targetValue = 0f,
                                    animationSpec = spring(dampingRatio = 0.84f, stiffness = 170f)
                                ) {
                                    floatingLive.userPitchDeg = value
                                }
                            }
                        },
                        onTossToMannequin = ::tossWardrobeFloatingToTryOn,
                        onDismissByScrimTap = ::dismissWardrobeFloating,
                        modifier = Modifier
                            .fillMaxSize()
                            .zIndex(16f)
                    )
                }
            }
        ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .graphicsLayer {
                    val s = if (floatingState.isActive) computeLiveFloatingPose().backdropScale else 1.0f
                    scaleX = s
                    scaleY = s
                }
                .verticalScroll(rememberScrollState())
                .padding(start = horizontalPad, end = horizontalPad, top = OotdSpacing.Space200, bottom = bottomDockInset + OotdSpacing.Space300),
            verticalArrangement = Arrangement.spacedBy(OotdSpacing.Space150)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(OotdSpacing.Space150)
            ) {
                if (onBack != null) {
                    LiquidGlassCircleButton(
                        onClick = onBack,
                        size = OotdTouchTarget.Min,
                        elevation = 5.dp,
                        accessibilityLabel = "返回上一页"
                    ) {
                        Text("‹", color = OotdInk, fontSize = 22.sp)
                    }
                }
                NordicEditorialHeader(
                    englishTitle = "我的衣橱",
                    subtitle = if (assets == null) "正在打开衣橱…" else "共 ${allGarments.size} 件衣服",
                    showPeachDot = true,
                    modifier = Modifier.weight(1f),
                    trailing = {
                        Row(
                            horizontalArrangement = Arrangement.spacedBy(OotdSpacing.Space100),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            LiquidGlassCircleButton(
                                onClick = onSyncRemote,
                                enabled = !syncing,
                                size = OotdTouchTarget.Min,
                                elevation = 5.dp,
                                accessibilityLabel = if (syncing) "正在同步衣橱" else "同步衣橱"
                            ) {
                                if (syncing) {
                                    CircularProgressIndicator(
                                        modifier = Modifier.size(16.dp),
                                        strokeWidth = 2.dp,
                                        color = OotdAccentIndigo
                                    )
                                } else {
                                    OotdRefreshIcon(tint = OotdInk, modifier = Modifier.size(18.dp))
                                }
                            }

                            Surface(
                                shape = RoundedCornerShape(OotdRadius.Pill),
                                color = OotdAccentIndigo,
                                shadowElevation = if (LocalOotdHighContrast.current) 0.dp else 3.dp,
                                modifier = Modifier
                                    .heightIn(min = OotdTouchTarget.Min)
                                    .clip(RoundedCornerShape(OotdRadius.Pill))
                                    .clickable { showUploadDialog = true }
                                    .semantics { contentDescription = "录入新衣，支持拍照、导入 3D 模型或视频实拍建模" }
                            ) {
                                Box(
                                    contentAlignment = Alignment.Center,
                                    modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp)
                                ) {
                                    Text(
                                        text = "+ 录入新衣",
                                        style = MaterialTheme.typography.labelLarge,
                                        fontWeight = FontWeight.SemiBold,
                                        color = OotdOnInk,
                                        maxLines = 1
                                    )
                                }
                            }
                        }
                    }
                )
            }

            // 1.5 顶部 V3 白色头层真皮软包「AI 搭配师」卡（左侧原样保留 mascot_bunny.png，右侧淡黄折页竖向肌理 + 一键试穿胶囊）
            IvoryLeatherSurface(
                cornerRadius = 24.dp,
                pipingInset = 4.5.dp,
                elevation = 7.dp,
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(24.dp))
                    .clickable(onClick = onOpenTryOn)
            ) {
                Box(modifier = Modifier.fillMaxWidth().heightIn(min = 84.dp)) {
                    NordicPleatAccentStrip(
                        modifier = Modifier
                            .align(Alignment.CenterEnd)
                            .fillMaxWidth(0.42f)
                            .matchParentSize()
                    )
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 14.dp, vertical = 14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        Image(
                            painter = painterResource(id = R.drawable.mascot_bunny),
                            contentDescription = "衣序小蓝兔",
                            modifier = Modifier
                                .size(46.dp)
                                .clip(CircleShape)
                                .border(1.dp, OotdHairline, CircleShape),
                            contentScale = ContentScale.Crop
                        )
                        Column(
                            modifier = Modifier.weight(1f),
                            verticalArrangement = Arrangement.spacedBy(3.dp)
                        ) {
                            Text(
                                text = "AI 帮你搭",
                                style = MaterialTheme.typography.titleSmall,
                                fontWeight = FontWeight.Bold,
                                color = OotdInk
                            )
                            Text(
                                text = "按今天天气和场合配好整套，点一下就能试穿",
                                style = MaterialTheme.typography.bodySmall,
                                color = OotdInkMuted,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                        }
                        Surface(
                            shape = RoundedCornerShape(OotdRadius.Pill),
                            color = OotdPaper.copy(alpha = 0.92f),
                            border = BorderStroke(1.dp, OotdAccentIndigo.copy(alpha = 0.65f)),
                            modifier = Modifier
                                .clip(RoundedCornerShape(OotdRadius.Pill))
                                .clickable(onClick = onOpenTryOn)
                        ) {
                            Text(
                                text = "一键试穿",
                                style = MaterialTheme.typography.labelMedium,
                                fontWeight = FontWeight.SemiBold,
                                color = OotdAccentIndigo,
                                modifier = Modifier.padding(horizontal = 14.dp, vertical = 8.dp)
                            )
                        }
                    }
                }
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
                    Row(
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = "同步失败：$syncError",
                            style = MaterialTheme.typography.bodySmall,
                            color = OotdRose,
                            modifier = Modifier.weight(1f)
                        )
                        Spacer(Modifier.width(8.dp))
                        Text(
                            text = "重试",
                            style = MaterialTheme.typography.labelMedium,
                            color = OotdAccentIndigo,
                            modifier = Modifier.clickable(enabled = !syncing, onClick = onSyncRemote)
                        )
                    }
                }
            }

            if (availablePersons.size > 1) {
                LazyRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier.fillMaxWidth()
                ) {
                    items(availablePersons, key = { it.personId }) { person ->
                        val active = person.personId == selectedPersonId
                        val label = buildString {
                            val shown = person.displayName.takeIf { it.isNotBlank() && it != person.personId }
                                ?: GarmentUiCatalog.personDisplayName(person.personId)
                            append(shown)
                            if (person.garmentCount > 0) append(" · ${person.garmentCount}")
                        }
                        Surface(
                            onClick = { onSelectPerson(person.personId) },
                            shape = RoundedCornerShape(50),
                            color = if (active) OotdAccentIndigoSoft else OotdPaper,
                            border = BorderStroke(1.dp, if (active) OotdAccentIndigo else OotdHairline)
                        ) {
                            Text(
                                text = label,
                                style = MaterialTheme.typography.labelMedium,
                                fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
                                color = if (active) OotdAccentIndigo else OotdInkMuted,
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp)
                            )
                        }
                    }
                }
            }

            // 2. 分类胶囊筛选（深牛仔蓝激活胶囊 + 衣架展厅快捷胶囊，复刻概念图 04）
            LazyRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier.fillMaxWidth()
            ) {
                items(WardrobeFilter.entries) { filter ->
                    val count = if (filter.slotKey == null) allGarments.size else allGarments.count { it.slot == filter.slotKey }
                    val active = filter == selectedFilter
                    Surface(
                        shape = RoundedCornerShape(OotdRadius.Pill),
                        color = if (active) OotdAccentIndigo else OotdPaper,
                        border = BorderStroke(1.dp, if (active) OotdAccentIndigo else OotdHairlineStrong),
                        modifier = Modifier
                            .clip(RoundedCornerShape(OotdRadius.Pill))
                            .clickable { selectedFilter = filter }
                    ) {
                        Text(
                            text = if (filter == WardrobeFilter.ALL) filter.label else "${filter.label} $count",
                            style = MaterialTheme.typography.labelLarge,
                            color = if (active) OotdOnInk else OotdInk,
                            fontWeight = if (active) FontWeight.SemiBold else FontWeight.Medium,
                            maxLines = 1,
                            modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp)
                        )
                    }
                }
                item(key = "rack-shortcut") {
                    Surface(
                        shape = RoundedCornerShape(OotdRadius.Pill),
                        color = OotdAccentIndigoSoft,
                        border = BorderStroke(1.dp, OotdAccentIndigo.copy(alpha = 0.35f)),
                        modifier = Modifier
                            .clip(RoundedCornerShape(OotdRadius.Pill))
                            .clickable(onClick = onOpenRackShowroom)
                    ) {
                        Text(
                            text = "数字衣架 ›",
                            style = MaterialTheme.typography.labelLarge,
                            color = OotdAccentIndigo,
                            fontWeight = FontWeight.SemiBold,
                            maxLines = 1,
                            modifier = Modifier.padding(horizontal = 14.dp, vertical = 8.dp)
                        )
                    }
                }
            }

            // 3. 成衣 2 列大图展示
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
                        Text(
                            text = if (allGarments.isEmpty()) "衣橱暂未收录成衣" else "该分类暂未收录成衣",
                            style = MaterialTheme.typography.titleMedium,
                            color = OotdInk
                        )
                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            if (selectedFilter != WardrobeFilter.ALL && allGarments.isNotEmpty()) {
                                OutlinedButton(
                                    onClick = { selectedFilter = WardrobeFilter.ALL },
                                    shape = RoundedCornerShape(10.dp),
                                    border = BorderStroke(1.dp, OotdHairlineStrong)
                                ) {
                                    Text("查看全部", color = OotdInk)
                                }
                            }
                            Button(
                                onClick = onOpenTryOn,
                                shape = RoundedCornerShape(10.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = OotdNavy, contentColor = OotdOnInk)
                            ) {
                                Text("进入 3D 试衣间")
                            }
                        }
                    }
                }
            } else {
                // M3 自适应多列网格：手机 2 列 / 折叠屏 3 列 / 平板大屏 4 列
                val rows = filtered.chunked(gridCols)
                rows.forEach { rowItems ->
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(OotdSpacing.GridGutter)
                    ) {
                        rowItems.forEach { garment ->
                            val itemId = "wardrobe-route-${garment.assetId}"
                            val isDetached = floatingState.detachedItemId == itemId
                            val isPreparing = floatingState.preparingItemId == itemId
                            GarmentWardrobeTile(
                                garment = garment,
                                catalogVersion = catalogVersion,
                                customThumbPath = customThumbMap[garment.assetId],
                                customMetaMap = customMetaMap,
                                rootOffset = wardrobeRootOffset,
                                isDetached = isDetached,
                                isPreparing = isPreparing,
                                onPressPreload = { prewarmWardrobeItemOnPress(garment) },
                                onInspect3d = { rect -> launchWardrobeFloating(garment, rect) },
                                onTryOn = { onTryGarment(garment) },
                                onOpenDetail = { detailGarment = garment },
                                modifier = Modifier.weight(1f)
                            )
                        }
                        repeat(gridCols - rowItems.size) {
                            Spacer(Modifier.weight(1f))
                        }
                    }
                }
            }

            Spacer(Modifier.height(12.dp))
        }

        // 44% 半透明黑幕（纯 GPU alpha 驱动，0 重组）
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
        }

        // 按需单引擎悬浮 3D 检视层（支持按下抢跑与蓄力完成后第 0 帧真 3D 破框；收回即销毁并调用 destroyModel）
        val needFloatingEngine = !prewarmFloatingPath.isNullOrBlank() ||
            (floatingState.isActive && !floatingState.using2dFallback) ||
            floatingState.isPreparing
        if (needFloatingEngine && assets != null) {
            val active3d = floatingState.isActive && !floatingState.using2dFallback
            Box(
                modifier = Modifier
                    .sharePointerInputWithSiblings(enabled = true)
                    .fillMaxSize()
                    .zIndex(if (active3d) 15f else -1f)
                    .graphicsLayer {
                        if (active3d) {
                            val livePose = computeLiveFloatingPose()
                            translationX = livePose.translationX
                            translationY = livePose.translationY - stageH * 0.04f
                            alpha = livePose.alpha
                        } else {
                            alpha = 0f
                        }
                    }
            ) {
                FilamentTryOnStage(
                    assets = assets,
                    selection = LayeredOutfitSelection(),
                    sceneRetry = 0,
                    autoRotateEnabled = false,
                    isDarkStage = isDarkStage,
                    surfaceType = SurfaceType.TextureSurface,
                    stageMode = if (active3d) FilamentStageMode.FLOATING_GARMENT else FilamentStageMode.MANNEQUIN_STAGE,
                    touchPassThrough = true,
                    floatingGarmentPath = if (active3d) floatingState.target?.glbPath else null,
                    prewarmFloatingGarmentPath = prewarmFloatingPath,
                    floatingPoseProvider = computeLiveFloatingPose,
                    onFloatingModelStateChanged = { readyPath, failedPath ->
                        if (readyPath != null) {
                            loadedFloatingModelPath = readyPath
                            if (floatingState.phase == FloatingGarmentPhase.PREPARING &&
                                floatingState.target?.glbPath == readyPath
                            ) {
                                floatingState = FloatingGarmentReducer.onPreparedModelReady(floatingState)
                                startWardrobeBreakoutAnimation()
                            }
                        } else if (failedPath != null) {
                            if (loadedFloatingModelPath == failedPath) loadedFloatingModelPath = null
                            if (floatingState.phase == FloatingGarmentPhase.PREPARING &&
                                floatingState.target?.glbPath == failedPath
                            ) {
                                floatingState = FloatingGarmentReducer.onPreparedModelFailed(floatingState)
                                startWardrobeBreakoutAnimation()
                            } else if (floatingState.isActive && !floatingState.using2dFallback) {
                                floatingState = FloatingGarmentReducer.markFallback2d(floatingState)
                            }
                        }
                    },
                    onRetry = {},
                    onBack = ::dismissWardrobeFloating,
                    onSceneReady = {},
                    onSceneBroken = {},
                    onSnapshotChanged = {},
                    onRollbackSlot = { _, _, _, _ -> },
                    onBindResetView = {},
                    modifier = Modifier.fillMaxSize()
                )
            }
        }
        }
    }

    detailGarment?.let { item ->
        val isCustom = customMetaMap.containsKey(item.assetId) || item.assetId.startsWith("custom-")
        val meta = GarmentUiCatalog.resolveVisualMeta(item, customMetaMap, catalogVersion)
        GarmentDetailDialog(
            garment = item,
            meta = meta,
            catalogVersion = catalogVersion,
            customThumbPath = customThumbMap[item.assetId],
            canDelete = isCustom,
            onDismiss = { detailGarment = null },
            onTryOn = {
                detailGarment = null
                onTryGarment(item)
            },
            onDeleteConfirmed = {
                detailGarment = null
                onDeleteCustomAsset(item.assetId)
            }
        )
    }

    if (showUploadDialog) {
        UploadCustomAssetDialog(
            hasRemoteServer = assets?.sourceLabel == "服务端",
            templateChoices = templateChoices,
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
private fun GarmentWardrobeTile(
    garment: GarmentOption,
    catalogVersion: String,
    customThumbPath: String?,
    customMetaMap: Map<String, GarmentVisualMeta>,
    rootOffset: Offset,
    isDetached: Boolean,
    isPreparing: Boolean = false,
    onPressPreload: () -> Unit = {},
    onInspect3d: (FloatingRectPx) -> Unit,
    onTryOn: () -> Unit,
    onOpenDetail: () -> Unit,
    modifier: Modifier = Modifier
) {
    val meta = remember(garment.assetId, garment.label, garment.slot, customMetaMap, catalogVersion) {
        GarmentUiCatalog.resolveVisualMeta(garment, customMetaMap, catalogVersion)
    }
    var cardRect by remember(garment.assetId) { mutableStateOf<FloatingRectPx?>(null) }
    val pressScale by animateFloatAsState(
        targetValue = if (isPreparing) 0.97f else 1.0f,
        animationSpec = tween(durationMillis = 160),
        label = "wardrobeTilePrepareScale"
    )

    Surface(
        shape = RoundedCornerShape(18.dp),
        color = OotdPaper,
        border = if (isDetached) null else BorderStroke(1.dp, if (isPreparing) OotdAccentIndigo else OotdHairline),
        shadowElevation = if (LocalOotdHighContrast.current || isDetached) 0.dp else 1.5.dp,
        modifier = modifier
            .graphicsLayer {
                scaleX = pressScale
                scaleY = pressScale
            }
            .onGloballyPositioned { coords ->
                val b = coords.boundsInWindow()
                cardRect = FloatingRectPx(
                    left = b.left - rootOffset.x,
                    top = b.top - rootOffset.y,
                    right = b.right - rootOffset.x,
                    bottom = b.bottom - rootOffset.y
                )
            }
            .clip(RoundedCornerShape(18.dp))
            .pointerInput(garment.assetId) {
                awaitEachGesture {
                    awaitFirstDown(requireUnconsumed = false)
                    onPressPreload()
                }
            }
            .clickable(role = Role.Button) {
                onInspect3d(cardRect ?: FloatingRectPx(180f, 360f, 520f, 820f))
            }
            .semantics { contentDescription = "查看 ${meta.shortName} 的 3D 细节" }
    ) {
        Box(modifier = Modifier.fillMaxWidth()) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(10.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                if (isDetached) {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .aspectRatio(0.92f)
                            .clip(RoundedCornerShape(14.dp))
                            .background(OotdLinen.copy(alpha = 0.55f)),
                        contentAlignment = Alignment.Center
                    ) {
                        Text(
                            text = "查看中",
                            style = MaterialTheme.typography.labelSmall,
                            color = OotdInkMuted
                        )
                    }
                } else {
                    NordicOakHangerWell(
                        assetId = garment.assetId,
                        meta = meta,
                        customThumbPath = customThumbPath,
                        catalogVersion = catalogVersion,
                        garmentLabel = garment.label,
                        show3dBadge = true,
                        showTopRail = true,
                        modifier = Modifier
                            .fillMaxWidth()
                            .aspectRatio(0.92f)
                    )
                }

                Text(
                    text = meta.shortName,
                    style = MaterialTheme.typography.titleSmall,
                    color = OotdInk,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable(onClick = onOpenDetail)
                )

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Surface(
                        shape = RoundedCornerShape(6.dp),
                        color = OotdLinen,
                        modifier = Modifier.clickable(onClick = onOpenDetail)
                    ) {
                        Text(
                            text = meta.styleTag.ifBlank { GarmentUiCatalog.slotSimpleTitle(garment.slot) },
                            style = MaterialTheme.typography.labelSmall,
                            color = OotdInkMuted,
                            maxLines = 1,
                            modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp)
                        )
                    }
                    Text(
                        text = if (isPreparing) "加载中…" else "试穿 ↗",
                        style = MaterialTheme.typography.labelMedium,
                        fontWeight = FontWeight.SemiBold,
                        color = OotdAccentIndigo,
                        maxLines = 1,
                        modifier = Modifier
                            .clip(RoundedCornerShape(6.dp))
                            .clickable(onClick = onTryOn)
                            .padding(vertical = 2.dp, horizontal = 4.dp)
                    )
                }
            }

            if (isPreparing) {
                PreparingCardBorderShimmer(
                    cornerRadius = 18.dp,
                    modifier = Modifier.matchParentSize()
                )
            }

            if (isDetached) {
                val dashColor = OotdAccentIndigo.copy(alpha = 0.72f)
                Canvas(modifier = Modifier.matchParentSize()) {
                    drawRoundRect(
                        color = dashColor,
                        cornerRadius = CornerRadius(18.dp.toPx(), 18.dp.toPx()),
                        style = Stroke(
                            width = 1.6.dp.toPx(),
                            pathEffect = PathEffect.dashPathEffect(floatArrayOf(12f, 8f), 0f)
                        )
                    )
                }
            }
        }
    }
}

@Composable
private fun GarmentDetailDialog(
    garment: GarmentOption,
    meta: GarmentVisualMeta,
    catalogVersion: String,
    customThumbPath: String?,
    canDelete: Boolean,
    onDismiss: () -> Unit,
    onTryOn: () -> Unit,
    onDeleteConfirmed: () -> Unit
) {
    var confirmDelete by remember { mutableStateOf(false) }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = OotdPaper,
        title = { Text(garment.label.ifBlank { meta.shortName }, color = OotdInk) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                GarmentThumbnailWell(
                    assetId = garment.assetId,
                    meta = meta,
                    customThumbPath = customThumbPath,
                    catalogVersion = catalogVersion,
                    garmentLabel = garment.label,
                    wellColor = garmentWellColorFor(meta),
                    imagePadding = 12.dp,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(176.dp)
                        .clip(RoundedCornerShape(12.dp))
                )
                Row(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Surface(
                        color = OotdAccentIndigoSoft,
                        shape = RoundedCornerShape(6.dp)
                    ) {
                        Text(
                            text = GarmentUiCatalog.slotSimpleTitle(garment.slot),
                            style = MaterialTheme.typography.labelSmall,
                            color = OotdAccentIndigo,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
                        )
                    }
                    Surface(
                        color = OotdLinen,
                        shape = RoundedCornerShape(6.dp)
                    ) {
                        Text(
                            text = meta.styleTag,
                            style = MaterialTheme.typography.labelSmall,
                            color = OotdInkMuted,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
                        )
                    }
                }
                if (meta.fabricNote.isNotBlank()) {
                    Text(
                        text = meta.fabricNote,
                        style = MaterialTheme.typography.bodySmall,
                        color = OotdInkMuted
                    )
                }
                if (confirmDelete) {
                    Surface(
                        color = OotdLinen,
                        shape = RoundedCornerShape(8.dp),
                        border = BorderStroke(1.dp, OotdRose.copy(alpha = 0.4f))
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth().padding(horizontal = 10.dp, vertical = 8.dp),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text("确认删除该自定义单品？", style = MaterialTheme.typography.bodySmall, color = OotdRose)
                            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                TextButton(onClick = { confirmDelete = false }) { Text("取消") }
                                TextButton(onClick = onDeleteConfirmed) {
                                    Text("确认删除", color = OotdRose, fontWeight = FontWeight.SemiBold)
                                }
                            }
                        }
                    }
                }
            }
        },
        confirmButton = {
            Button(
                onClick = onTryOn,
                colors = ButtonDefaults.buttonColors(containerColor = OotdNavy, contentColor = OotdOnInk),
                shape = RoundedCornerShape(10.dp)
            ) {
                Text("3D 试穿")
            }
        },
        dismissButton = {
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                if (canDelete && !confirmDelete) {
                    TextButton(onClick = { confirmDelete = true }) {
                        Text("删除单品", color = OotdRose)
                    }
                }
                TextButton(onClick = onDismiss) { Text("关闭") }
            }
        }
    )
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun UploadCustomAssetDialog(
    hasRemoteServer: Boolean,
    templateChoices: List<TemplateChoice>,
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

    // 照片定制状态：仅从当前目录确有且槽位匹配的模板中选取
    var photoUri by remember { mutableStateOf<Uri?>(null) }
    var photoName by remember { mutableStateOf("我的定制上衣") }
    var pickedTemplate by remember(templateChoices) { mutableStateOf(templateChoices.firstOrNull()) }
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
        containerColor = OotdPaper,
        title = { Text("上传衣物与 3D 模型", color = OotdInk) },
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
                                    color = if (active) OotdAccentIndigo else OotdInkMuted,
                                    fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal
                                )
                            }
                        }
                    }
                }

                if (mode == UploadModalMode.PHOTO) {
                    Text(
                        text = "将衣物照片贴图到现有 3D 版型预览，不执行点云三维重建。",
                        style = MaterialTheme.typography.bodySmall,
                        color = OotdInkMuted
                    )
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

                    Text("选择已有 3D 立体版型", style = MaterialTheme.typography.labelMedium, color = OotdInk)
                    if (templateChoices.isEmpty()) {
                        Text(
                            text = "当前衣橱目录暂无可用 3D 版型模板，请先同步目录后再使用照片贴图。",
                            style = MaterialTheme.typography.bodySmall,
                            color = OotdRose
                        )
                    } else {
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                            verticalArrangement = Arrangement.spacedBy(6.dp)
                        ) {
                            templateChoices.forEach { tpl ->
                                val active = tpl == pickedTemplate
                                Surface(
                                    onClick = { pickedTemplate = tpl },
                                    shape = RoundedCornerShape(8.dp),
                                    color = if (active) OotdAccentIndigoSoft else OotdLinen,
                                    border = BorderStroke(1.dp, if (active) OotdAccentIndigo else OotdHairline)
                                ) {
                                    Text(
                                        text = tpl.title,
                                        style = MaterialTheme.typography.labelSmall,
                                        color = if (active) OotdAccentIndigo else OotdInk,
                                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                                    )
                                }
                            }
                        }
                    }

                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf(false to "整衣铺满", true to "胸口印花").forEach { (chest, label) ->
                            val active = chestPrintOnly == chest
                            Surface(
                                onClick = { chestPrintOnly = chest },
                                shape = RoundedCornerShape(50),
                                color = if (active) OotdAccentIndigoSoft else OotdPaper,
                                border = BorderStroke(1.dp, if (active) OotdAccentIndigo else OotdHairlineStrong)
                            ) {
                                Text(
                                    text = label,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = if (active) OotdAccentIndigo else OotdInk,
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
                        Text(if (videoUri == null) "选择环拍视频生成 3D 成衣" else "已选环拍视频 · 点击更换")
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
                            text = "从相册选取环拍视频，上传后云端自动生成 3D 成衣并同步至试衣间。",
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
                                color = if (active) OotdAccentIndigoSoft else OotdLinen,
                                border = BorderStroke(1.dp, if (active) OotdAccentIndigo else OotdHairline)
                            ) {
                                Text(
                                    text = title,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = if (active) OotdAccentIndigo else OotdInk,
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
                        Text(if (glbUri == null) "选择本地 3D 模型文件" else "已选模型文件 · 点击重选")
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
                            Text("默认人台", style = MaterialTheme.typography.bodySmall, color = OotdInk)
                            if (customPersons.none { it.active }) {
                                Text("使用中", style = MaterialTheme.typography.labelSmall, color = OotdAccentIndigo)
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
                                        color = if (p.active) OotdJade else OotdAccentIndigo,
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
                        Checkbox(
                            checked = syncRemote,
                            onCheckedChange = { syncRemote = it },
                            colors = CheckboxDefaults.colors(checkedColor = OotdAccentIndigo)
                        )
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
                val canSubmitPhoto = mode != UploadModalMode.PHOTO || pickedTemplate != null
                Button(
                    enabled = !working && canSubmitPhoto,
                    colors = ButtonDefaults.buttonColors(containerColor = OotdNavy, contentColor = OotdOnInk),
                    onClick = {
                        errorMsg = null
                        if (mode == UploadModalMode.PHOTO) {
                            val tpl = pickedTemplate
                            if (tpl == null) {
                                errorMsg = "当前目录暂无可用 3D 版型模板"
                                return@Button
                            }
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
                                        tpl.templateId,
                                        tpl.slot,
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
                        CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp, color = OotdOnInk)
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
