package com.ootd.ai.ui.components

import android.view.HapticFeedbackConstants
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.exponentialDecay
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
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
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.TransformOrigin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.util.VelocityTracker
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.data.RackBitmapLoader
import com.ootd.ai.data.RackShowroomCatalog
import com.ootd.ai.data.StoreProduct
import com.ootd.ai.ui.GarmentUiCatalog
import com.ootd.ai.ui.GarmentVisualMeta
import com.ootd.ai.ui.spatial.FloatingRectPx
import com.ootd.ai.ui.spatial.OvershootPullState
import com.ootd.ai.ui.spatial.OvershootReleaseAction
import com.ootd.ai.ui.spatial.PhysicalRailSource
import com.ootd.ai.ui.spatial.RackInertiaPhysics
import com.ootd.ai.ui.theme.LocalOotdDarkTheme
import com.ootd.ai.ui.theme.LocalOotdHighContrast
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdOakDeep
import com.ootd.ai.ui.theme.OotdOakMid
import com.ootd.ai.ui.theme.OotdOnInk
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdSpacing
import kotlinx.coroutines.launch
import kotlin.math.abs
import kotlin.math.roundToInt

/**
 * 单杆物理挂衣项统一视图模型（同时适配「逛新款」真实商城数据与「我的旧衣」个人数字衣橱）。
 */
data class SpatialRackItem(
    val id: String,
    val assetId: String,
    val slot: String,
    val title: String,
    val subtitle: String,
    val priceText: String = "",
    val fabric: String = "",
    val shopName: String = "",
    val isShopNew: Boolean = false,
    val isPinnedOnMannequin: Boolean = false,
    val rackFrontAsset: String? = null,
    val rackBackAsset: String? = null,
    val customThumbPath: String? = null,
    val visualMeta: GarmentVisualMeta,
    val storeProduct: StoreProduct? = null,
    val garmentOption: GarmentOption? = null
)

object SpatialRackCatalogMapper {

    private fun matchRackShowroomAssets(assetId: String): Pair<String?, String?> {
        val matched = RackShowroomCatalog.defaultItems.firstOrNull { it.linkedAssetId == assetId }
            ?: return null to null
        val cw = matched.colorways.firstOrNull() ?: return null to null
        return cw.frontAsset to cw.backAsset
    }

    fun fromStoreProducts(
        products: List<StoreProduct>,
        pinnedAssetIds: Set<String>,
        catalogVersion: String
    ): List<SpatialRackItem> {
        if (products.isEmpty()) {
            // 离线兜底展示衣架展厅内置款式（仍完整保留真实 linkedAssetId 以便试穿）
            return RackShowroomCatalog.defaultItems.map { spec ->
                val cw = spec.colorways.first()
                val opt = GarmentOption(
                    assetId = spec.linkedAssetId,
                    label = spec.subtitle,
                    path = "",
                    slot = spec.linkedSlot
                )
                val meta = GarmentUiCatalog.resolveVisualMeta(opt, emptyMap(), catalogVersion)
                SpatialRackItem(
                    id = "shop-${spec.id}",
                    assetId = spec.linkedAssetId,
                    slot = spec.linkedSlot,
                    title = meta.shortName,
                    subtitle = spec.subtitle,
                    priceText = spec.price,
                    fabric = meta.fabricNote,
                    shopName = "衣序买手画廊",
                    isShopNew = true,
                    isPinnedOnMannequin = pinnedAssetIds.contains(spec.linkedAssetId),
                    rackFrontAsset = cw.frontAsset,
                    rackBackAsset = cw.backAsset,
                    visualMeta = meta
                )
            }
        }
        return products.map { prod ->
            val opt = GarmentOption(
                assetId = prod.assetId,
                label = prod.displayName,
                path = prod.assetUrl,
                slot = prod.slot
            )
            val meta = GarmentUiCatalog.resolveVisualMeta(opt, emptyMap(), catalogVersion)
            val (front, back) = matchRackShowroomAssets(prod.assetId)
            SpatialRackItem(
                id = "shop-${prod.productId}",
                assetId = prod.assetId,
                slot = prod.slot,
                title = prod.displayName,
                subtitle = prod.fabric.ifBlank { prod.shopName },
                priceText = prod.formattedPrice(),
                fabric = prod.fabric.ifBlank { meta.fabricNote },
                shopName = prod.shopName,
                isShopNew = true,
                isPinnedOnMannequin = pinnedAssetIds.contains(prod.assetId),
                rackFrontAsset = front,
                rackBackAsset = back,
                visualMeta = meta,
                storeProduct = prod
            )
        }
    }

    fun fromWardrobeGarments(
        garments: List<GarmentOption>,
        customThumbMap: Map<String, String>,
        customMetaMap: Map<String, GarmentVisualMeta>,
        pinnedAssetIds: Set<String>,
        catalogVersion: String
    ): List<SpatialRackItem> = garments.map { g ->
        val meta = GarmentUiCatalog.resolveVisualMeta(g, customMetaMap, catalogVersion)
        val (front, back) = if (customThumbMap.containsKey(g.assetId)) {
            null to null
        } else {
            matchRackShowroomAssets(g.assetId)
        }
        SpatialRackItem(
            id = "wardrobe-${g.assetId}",
            assetId = g.assetId,
            slot = g.slot,
            title = meta.shortName,
            subtitle = meta.fabricNote,
            fabric = meta.styleTag,
            isShopNew = false,
            isPinnedOnMannequin = pinnedAssetIds.contains(g.assetId),
            rackFrontAsset = front,
            rackBackAsset = back,
            customThumbPath = customThumbMap[g.assetId],
            visualMeta = meta,
            garmentOption = g
        )
    }
}

private val RackFlipEase = CubicBezierEasing(0.22f, 1f, 0.36f, 1f)

/**
 * 单杆物理惯性浅橡木挂衣架：
 * - 任一时刻整根木杆只展示当前模式（逛新款 或 我的旧衣），绝不左右分半；
 * - 使用 `exponentialDecay` 驱动惯性滑行，仅对视口内可见 3–5 件挂衣应用 GPU `rotationZ ∈ [-6°, +6°]` 垂挂摆角，
 *   停稳时轻弹簧回正；划过居中焦位触发 `HapticFeedbackConstants.CLOCK_TICK`；
 * - 滑到杆头（`index == 0`）后继续向右用力拉过 30% 屏宽触发震动锁扣与惯性整排切态；
 * - 支持居中单品轻点 3D Y 轴正/背面翻转；
 * - 当 [gesturesEnabled] 为 `false`（斜后方待命态）时彻底禁用横杆拖动，避免与 3D 人台手势冲突。
 */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun PhysicalInertiaRack(
    items: List<SpatialRackItem>,
    railSource: PhysicalRailSource,
    focusedIndex: Int,
    isBackFace: Boolean,
    catalogVersion: String,
    gesturesEnabled: Boolean,
    modifier: Modifier = Modifier,
    detachedItemId: String? = null,
    onFocusedIndexChanged: (Int) -> Unit,
    onTapCenteredItem: (SpatialRackItem) -> Unit,
    onInspect3dItem: (item: SpatialRackItem, originRect: FloatingRectPx) -> Unit = { _, _ -> },
    onTapEmptySpace: () -> Unit = {},
    onToggleBackFace: () -> Unit,
    onRequestRailSourceSwitch: (PhysicalRailSource) -> Unit,
    onTapWhenBackground: () -> Unit
) {
    val view = LocalView.current
    val density = LocalDensity.current
    val scope = rememberCoroutineScope()
    val highContrast = LocalOotdHighContrast.current
    val darkTheme = LocalOotdDarkTheme.current

    val latestItems by rememberUpdatedState(items)
    val latestRailSource by rememberUpdatedState(railSource)
    val latestOnFocusChange by rememberUpdatedState(onFocusedIndexChanged)
    val latestOnRailSourceSwitch by rememberUpdatedState(onRequestRailSourceSwitch)

    // 连续滚动位置（以「单品槽位索引」为单位：0f = 第 0 件居中，N-1f = 末件居中）
    val scrollIndexAnim = remember { Animatable(focusedIndex.toFloat().coerceAtLeast(0f)) }
    // 挂衣惯性摆角（仅作用于视口内 3–5 件挂衣）
    val tiltDegAnim = remember { Animatable(0f) }
    // 整排切态入场/离场惯性横移（用于过冲松手切杆时的物理滑出滑入）
    val rowSwapOffsetPx = remember { Animatable(0f) }

    var overshootState by remember { mutableStateOf(OvershootPullState()) }
    var lastHapticIndex by remember { mutableIntStateOf(focusedIndex) }
    var lastSwapSource by remember { mutableStateOf(railSource) }

    // 外部或过冲切换杆轨（我的旧衣杆 ⇄ 待试新款 & AI 推荐杆）时播放整排轻惯性滑入晃停
    LaunchedEffect(railSource, items.size) {
        val clamped = focusedIndex.coerceIn(0, (items.size - 1).coerceAtLeast(0))
        if (lastSwapSource != railSource) {
            val fromLeft = railSource == PhysicalRailSource.PENDING_NEW_AND_AI
            lastSwapSource = railSource
            overshootState = OvershootPullState()
            scrollIndexAnim.snapTo(clamped.toFloat())
            lastHapticIndex = clamped
            rowSwapOffsetPx.snapTo(if (fromLeft) -420f else 420f)
            tiltDegAnim.snapTo(if (fromLeft) 5.2f else -5.2f)
            launch {
                rowSwapOffsetPx.animateTo(
                    targetValue = 0f,
                    animationSpec = spring(dampingRatio = 0.72f, stiffness = 260f)
                )
            }
            launch {
                tiltDegAnim.animateTo(
                    targetValue = 0f,
                    animationSpec = spring(
                        dampingRatio = RackInertiaPhysics.RETURN_SPRING_DAMPING_RATIO,
                        stiffness = RackInertiaPhysics.RETURN_SPRING_STIFFNESS
                    )
                )
            }
        } else if (items.isNotEmpty() && scrollIndexAnim.value > items.lastIndex.toFloat()) {
            scrollIndexAnim.snapTo(items.lastIndex.toFloat())
            lastHapticIndex = items.lastIndex
        }
    }

    // 同步外部点击切换居中项
    LaunchedEffect(focusedIndex) {
        if (items.isEmpty()) return@LaunchedEffect
        val target = focusedIndex.coerceIn(0, items.lastIndex).toFloat()
        if (abs(scrollIndexAnim.value - target) > 0.45f && !scrollIndexAnim.isRunning) {
            scrollIndexAnim.animateTo(
                targetValue = target,
                animationSpec = spring(dampingRatio = 0.78f, stiffness = 320f)
            )
            lastHapticIndex = focusedIndex
        }
    }

    BoxWithConstraints(
        modifier = modifier
            .fillMaxSize()
            .then(
                if (!gesturesEnabled) {
                    Modifier.clickable(
                        indication = null,
                        interactionSource = remember { MutableInteractionSource() },
                        onClick = onTapWhenBackground
                    )
                } else {
                    Modifier
                }
            )
    ) {
        val stageW = constraints.maxWidth.toFloat().coerceAtLeast(320f)
        val stageH = constraints.maxHeight.toFloat().coerceAtLeast(320f)
        val slotPitchPx = (stageW * 0.50f).coerceIn(with(density) { 156.dp.toPx() }, with(density) { 248.dp.toPx() })
        val railTopY = (stageH * 0.14f).coerceIn(with(density) { 44.dp.toPx() }, with(density) { 112.dp.toPx() })
        val garmentHeightDp = with(density) { (stageH * 0.62f).coerceIn(190.dp.toPx(), 340.dp.toPx()).toDp() }
        val garmentWidthDp = with(density) { (slotPitchPx * 0.88f).coerceIn(144.dp.toPx(), 230.dp.toPx()).toDp() }

        val dragModifier = if (gesturesEnabled) {
            Modifier.pointerInput(stageW, slotPitchPx, latestItems.size) {
                var velocityTracker: VelocityTracker? = null
                var rawOvershoot = 0f

                detectHorizontalDragGestures(
                    onDragStart = {
                        velocityTracker = VelocityTracker()
                        rawOvershoot = 0f
                        overshootState = OvershootPullState()
                        scope.launch {
                            scrollIndexAnim.stop()
                            tiltDegAnim.stop()
                        }
                    },
                    onHorizontalDrag = { change, dragAmount ->
                        change.consume()
                        velocityTracker?.addPosition(change.uptimeMillis, change.position)
                        val count = latestItems.size
                        if (count <= 0) return@detectHorizontalDragGestures
                        val maxIdx = (count - 1).toFloat()

                        val currentVal = scrollIndexAnim.value
                        // 划到杆头（index <= 0）后继续向右用力拉（dragAmount > 0）-> 进入二次阻尼过冲切态
                        if ((currentVal <= 0.01f && dragAmount > 0f) || rawOvershoot > 0f) {
                            rawOvershoot = (rawOvershoot + dragAmount).coerceAtLeast(0f)
                            val nextPull = RackInertiaPhysics.evaluateBoundaryPull(
                                rawPullPx = rawOvershoot,
                                viewportWidthPx = stageW,
                                wasArmed = overshootState.thresholdArmed
                            )
                            if (nextPull.justCrossedThreshold) {
                                view.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
                            }
                            overshootState = nextPull
                            scope.launch {
                                scrollIndexAnim.snapTo(0f)
                                tiltDegAnim.snapTo(
                                    RackInertiaPhysics.velocityToTiltDeg(dragAmount * 32f)
                                )
                            }
                        } else {
                            val nextIdx = (currentVal - dragAmount / slotPitchPx).coerceIn(0f, maxIdx)
                            val rounded = nextIdx.roundToInt().coerceIn(0, count - 1)
                            if (rounded != lastHapticIndex) {
                                lastHapticIndex = rounded
                                view.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK)
                                latestOnFocusChange(rounded)
                            }
                            scope.launch {
                                scrollIndexAnim.snapTo(nextIdx)
                                tiltDegAnim.snapTo(
                                    RackInertiaPhysics.velocityToTiltDeg(dragAmount * 38f)
                                )
                            }
                        }
                    },
                    onDragCancel = {
                        rawOvershoot = 0f
                        overshootState = OvershootPullState()
                        scope.launch {
                            tiltDegAnim.animateTo(
                                0f,
                                spring(
                                    dampingRatio = RackInertiaPhysics.RETURN_SPRING_DAMPING_RATIO,
                                    stiffness = RackInertiaPhysics.RETURN_SPRING_STIFFNESS
                                )
                            )
                        }
                    },
                    onDragEnd = {
                        val vxPx = velocityTracker?.calculateVelocity()?.x ?: 0f
                        velocityTracker = null

                        val releaseAction = RackInertiaPhysics.evaluateReleaseAction(overshootState)
                        if (releaseAction == OvershootReleaseAction.TRIGGER_MODE_SWITCH) {
                            val targetSource = if (latestRailSource == PhysicalRailSource.MY_WARDROBE) {
                                PhysicalRailSource.PENDING_NEW_AND_AI
                            } else {
                                PhysicalRailSource.MY_WARDROBE
                            }
                            rawOvershoot = 0f
                            overshootState = OvershootPullState()
                            scope.launch {
                                // 整排旧单品带惯性向右滑出，随后触发切杆由新单品从左滑入晃停
                                rowSwapOffsetPx.animateTo(
                                    targetValue = stageW * 0.85f,
                                    animationSpec = tween(durationMillis = 190, easing = RackFlipEase)
                                )
                                latestOnRailSourceSwitch(targetSource)
                            }
                            return@detectHorizontalDragGestures
                        }

                        if (releaseAction == OvershootReleaseAction.SPRING_BACK) {
                            rawOvershoot = 0f
                            overshootState = OvershootPullState()
                            scope.launch {
                                tiltDegAnim.animateTo(
                                    0f,
                                    spring(
                                        dampingRatio = RackInertiaPhysics.RETURN_SPRING_DAMPING_RATIO,
                                        stiffness = RackInertiaPhysics.RETURN_SPRING_STIFFNESS
                                    )
                                )
                            }
                            return@detectHorizontalDragGestures
                        }

                        val count = latestItems.size
                        if (count <= 0) return@detectHorizontalDragGestures
                        val maxIdx = (count - 1).toFloat()

                        scope.launch {
                            val decay = exponentialDecay<Float>(
                                frictionMultiplier = RackInertiaPhysics.DECAY_FRICTION_MULTIPLIER
                            )
                            val velInSlots = -vxPx / slotPitchPx
                            scrollIndexAnim.updateBounds(lowerBound = 0f, upperBound = maxIdx)
                            scrollIndexAnim.animateDecay(
                                initialVelocity = velInSlots,
                                animationSpec = decay
                            ) {
                                val rounded = value.roundToInt().coerceIn(0, count - 1)
                                if (rounded != lastHapticIndex) {
                                    lastHapticIndex = rounded
                                    view.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK)
                                    latestOnFocusChange(rounded)
                                }
                                val liveTilt = RackInertiaPhysics.velocityToTiltDeg(-velocity * slotPitchPx)
                                launch { tiltDegAnim.snapTo(liveTilt) }
                            }
                            scrollIndexAnim.updateBounds(lowerBound = null, upperBound = null)

                            val snapTarget = scrollIndexAnim.value.roundToInt().coerceIn(0, count - 1)
                            if (snapTarget != lastHapticIndex) {
                                lastHapticIndex = snapTarget
                                view.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK)
                            }
                            latestOnFocusChange(snapTarget)

                            launch {
                                scrollIndexAnim.animateTo(
                                    targetValue = snapTarget.toFloat(),
                                    animationSpec = spring(dampingRatio = 0.78f, stiffness = 360f)
                                )
                            }
                            launch {
                                tiltDegAnim.animateTo(
                                    targetValue = 0f,
                                    animationSpec = spring(
                                        dampingRatio = RackInertiaPhysics.RETURN_SPRING_DAMPING_RATIO,
                                        stiffness = RackInertiaPhysics.RETURN_SPRING_STIFFNESS
                                    )
                                )
                            }
                        }
                    }
                )
            }
        } else {
            Modifier
        }

        val emptyTapModifier = if (gesturesEnabled && detachedItemId != null) {
            Modifier.pointerInput(detachedItemId) {
                detectTapGestures(onTap = { onTapEmptySpace() })
            }
        } else {
            Modifier
        }

        Box(
            modifier = Modifier
                .fillMaxSize()
                .then(dragModifier)
                .then(emptyTapModifier)
        ) {
            // 1. 满宽温润浅橡木挂衣横杆（两端带建筑木托法兰）
            NordicLightOakRail(
                barHeight = 11.dp,
                showShadow = true,
                modifier = Modifier
                    .fillMaxWidth()
                    .offset { IntOffset(0, railTopY.roundToInt()) }
            )

            // 2. 边界右拉过冲切杆液态玻璃提示胶囊（仅滑到杆头右拉时浮现：我的旧衣杆 ⇄ 待试新款 & AI 推荐杆）
            if (gesturesEnabled && overshootState.rawPullPx > 12f) {
                val nextSourceLabel = if (railSource == PhysicalRailSource.MY_WARDROBE) {
                    if (overshootState.thresholdArmed) "松手看待试新款 ✓" else "继续右拉看待试新款"
                } else {
                    if (overshootState.thresholdArmed) "松手回我的旧衣 ✓" else "继续右拉回我的旧衣"
                }
                val progressFrac = overshootState.progress.coerceIn(0f, 1f)
                LiquidGlassSurface(
                    tone = if (overshootState.thresholdArmed) LiquidGlassTone.OBSIDIAN_CTA else LiquidGlassTone.CLEAR,
                    darkSurface = darkTheme,
                    elevation = 8.dp,
                    modifier = Modifier
                        .align(Alignment.TopStart)
                        .padding(start = OotdSpacing.Space200)
                        .offset { IntOffset(0, (railTopY + with(density) { 26.dp.toPx() }).roundToInt()) }
                ) {
                    val armedFg = if (highContrast) MaterialTheme.colorScheme.onPrimary else Color.White
                    Column(
                        modifier = Modifier.padding(horizontal = 14.dp, vertical = 9.dp),
                        verticalArrangement = Arrangement.spacedBy(5.dp)
                    ) {
                        Text(
                            text = nextSourceLabel,
                            fontSize = 12.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = if (overshootState.thresholdArmed) armedFg else OotdInk
                        )
                        Box(
                            modifier = Modifier
                                .width(156.dp)
                                .height(3.dp)
                                .clip(RoundedCornerShape(50))
                                .background(
                                    if (overshootState.thresholdArmed) armedFg.copy(alpha = 0.35f)
                                    else OotdHairline
                                )
                        ) {
                            Box(
                                modifier = Modifier
                                    .fillMaxWidth(progressFrac)
                                    .height(3.dp)
                                    .clip(RoundedCornerShape(50))
                                    .background(if (overshootState.thresholdArmed) armedFg else OotdAccentIndigo)
                            )
                        }
                    }
                }
            }

            // 3. 挂衣列表：仅对视口内可见的 3–5 件应用 GPU 惯性倾角旋转（transformOrigin = 挂钩顶心）
            val centerFloat = scrollIndexAnim.value
            val currentTilt = tiltDegAnim.value
            val combinedShiftX = rowSwapOffsetPx.value + overshootState.dampedPullPx

            if (items.isEmpty()) {
                Box(
                    modifier = Modifier.fillMaxSize(),
                    contentAlignment = Alignment.Center
                ) {
                    Surface(
                        color = OotdPaper,
                        shape = RoundedCornerShape(OotdRadius.Medium),
                        border = BorderStroke(1.dp, OotdHairline)
                    ) {
                        Text(
                            text = if (railSource == PhysicalRailSource.PENDING_NEW_AND_AI) {
                                "还没有待试新款，去「逛新衣」挑几件挂进来吧"
                            } else {
                                "衣橱里还没有衣服，点上面录入一件吧"
                            },
                            style = MaterialTheme.typography.bodySmall,
                            color = OotdInkMuted,
                            modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp)
                        )
                    }
                }
            } else {
                items.forEachIndexed { idx, item ->
                    if (!RackInertiaPhysics.isSlotVisibleOnRail(idx, centerFloat)) return@forEachIndexed

                    val distFromCenter = idx.toFloat() - centerFloat
                    val absDist = abs(distFromCenter)
                    val isCentered = absDist < 0.38f
                    val itemScale = (1.0f - absDist * 0.14f).coerceIn(0.76f, 1.0f)
                    val itemAlpha = (1.0f - absDist * 0.28f).coerceIn(0.42f, 1.0f)
                    val itemX = stageW * 0.5f + distFromCenter * slotPitchPx + combinedShiftX - with(density) { garmentWidthDp.toPx() * 0.5f }
                    val itemY = railTopY + with(density) { 4.dp.toPx() }
                    val itemWPx = with(density) { garmentWidthDp.toPx() }
                    val itemHPx = with(density) { garmentHeightDp.toPx() }
                    val itemOriginRect = FloatingRectPx(
                        left = itemX,
                        top = itemY,
                        right = itemX + itemWPx,
                        bottom = itemY + itemHPx
                    )
                    val isDetached = detachedItemId == item.id

                    val flipAngle by animateFloatAsState(
                        targetValue = if (isCentered && isBackFace) 180f else 0f,
                        animationSpec = tween(durationMillis = 420, easing = RackFlipEase),
                        label = "rackItemFlip_${item.id}"
                    )

                    Box(
                        modifier = Modifier
                            .offset { IntOffset(itemX.roundToInt(), itemY.roundToInt()) }
                            .size(width = garmentWidthDp, height = garmentHeightDp)
                            .graphicsLayer {
                                transformOrigin = TransformOrigin(0.5f, 0.04f)
                                rotationZ = currentTilt
                                scaleX = itemScale
                                scaleY = itemScale
                                alpha = itemAlpha
                            }
                            .then(
                                if (gesturesEnabled) {
                                    Modifier.combinedClickable(
                                        indication = null,
                                        interactionSource = remember { MutableInteractionSource() },
                                        onLongClick = {
                                            view.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
                                            onInspect3dItem(item, itemOriginRect)
                                        },
                                        onClick = {
                                            if (detachedItemId != null) {
                                                // 已有悬浮成衣时点击木杆上另一件衣服（或再次点原衣钩）：无缝接力切换 / 挂回
                                                onInspect3dItem(item, itemOriginRect)
                                            } else if (isCentered) {
                                                onTapCenteredItem(item)
                                            } else {
                                                scope.launch {
                                                    scrollIndexAnim.animateTo(
                                                        targetValue = idx.toFloat(),
                                                        animationSpec = spring(dampingRatio = 0.78f, stiffness = 340f)
                                                    )
                                                    lastHapticIndex = idx
                                                    view.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK)
                                                    onFocusedIndexChanged(idx)
                                                }
                                            }
                                        }
                                    )
                                } else {
                                    Modifier
                                }
                            )
                            .semantics {
                                contentDescription = if (isDetached) {
                                    "${item.title}，正在查看中，点一下挂回衣架"
                                } else {
                                    "${item.title}，${if (isCentered) "当前正中，长按或点 3D 细看" else "点一下移到正中"}"
                                }
                            },
                        contentAlignment = Alignment.TopCenter
                    ) {
                        HangingOakGarmentCard(
                            item = item,
                            flipAngle = flipAngle,
                            catalogVersion = catalogVersion,
                            isDetached = isDetached,
                            showCenteredActions = gesturesEnabled && isCentered && detachedItemId == null,
                            hasBackFace = !item.rackBackAsset.isNullOrBlank(),
                            highContrast = highContrast,
                            onFlipClick = onToggleBackFace,
                            onInspect3dClick = { onInspect3dItem(item, itemOriginRect) },
                            modifier = Modifier.fillMaxSize()
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun HangingOakGarmentCard(
    item: SpatialRackItem,
    flipAngle: Float,
    catalogVersion: String,
    isDetached: Boolean,
    showCenteredActions: Boolean,
    hasBackFace: Boolean,
    highContrast: Boolean,
    onFlipClick: () -> Unit,
    onInspect3dClick: () -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val density = LocalDensity.current.density
    val oakMid = OotdOakMid
    val oakDeep = OotdOakDeep

    // 衣服被摘下进行 3D 立体细看：呈现浅橡木空衣架虚线轮廓 + 「已摘下细看」微标签，强化物理离位感
    if (isDetached) {
        Box(modifier = modifier, contentAlignment = Alignment.TopCenter) {
            Canvas(modifier = Modifier.fillMaxSize()) {
                val cx = size.width * 0.5f
                val hookColor = if (highContrast) Color(0xFFFFD60A) else Color(0xFF9C9387)
                // 挂钩
                drawLine(
                    color = hookColor,
                    start = Offset(cx, 0f),
                    end = Offset(cx, 16.dp.toPx()),
                    strokeWidth = 2.dp.toPx(),
                    cap = StrokeCap.Round
                )
                // 空浅橡木衣架肩梁
                val shoulderW = (size.width * 0.56f).coerceAtMost(112.dp.toPx())
                val shoulderTop = 15.dp.toPx()
                val shoulderBot = 36.dp.toPx()
                val hangerPath = Path().apply {
                    moveTo(cx, shoulderTop)
                    lineTo(cx - shoulderW * 0.5f, shoulderBot)
                    lineTo(cx + shoulderW * 0.5f, shoulderBot)
                    close()
                }
                drawPath(
                    path = hangerPath,
                    color = if (highContrast) Color(0xFFFFD60A) else oakMid,
                    style = Stroke(width = 2.6.dp.toPx(), cap = StrokeCap.Round)
                )
                // 浅橡木衣架下方虚线成衣离位轮廓
                val dashColor = if (highContrast) Color(0xFFFFD60A).copy(alpha = 0.85f) else oakDeep.copy(alpha = 0.52f)
                val outlinePadX = size.width * 0.16f
                drawRoundRect(
                    color = dashColor,
                    topLeft = Offset(outlinePadX, shoulderBot + 8.dp.toPx()),
                    size = Size(
                        (size.width - outlinePadX * 2f).coerceAtLeast(24f),
                        (size.height - shoulderBot - 38.dp.toPx()).coerceAtLeast(60f)
                    ),
                    cornerRadius = CornerRadius(20.dp.toPx(), 20.dp.toPx()),
                    style = Stroke(
                        width = 1.6.dp.toPx(),
                        pathEffect = PathEffect.dashPathEffect(floatArrayOf(12f, 10f), 0f)
                    )
                )
            }
            LiquidGlassSurface(
                elevation = 4.dp,
                modifier = Modifier
                    .align(Alignment.Center)
                    .padding(top = 12.dp)
            ) {
                Text(
                    text = "查看中",
                    fontSize = 11.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = if (highContrast) MaterialTheme.colorScheme.onSurface else OotdInkMuted,
                    modifier = Modifier.padding(horizontal = 11.dp, vertical = 5.dp)
                )
            }
        }
        return
    }

    var frontBmp by remember(item.rackFrontAsset) { mutableStateOf<ImageBitmap?>(null) }
    var backBmp by remember(item.rackBackAsset) { mutableStateOf<ImageBitmap?>(null) }

    LaunchedEffect(item.rackFrontAsset, item.rackBackAsset) {
        frontBmp = item.rackFrontAsset?.let { RackBitmapLoader.loadAsset(context, it) }
        backBmp = item.rackBackAsset?.let { RackBitmapLoader.loadAsset(context, it) }
    }

    val showBack = flipAngle > 90f
    val activeBmp = if (showBack) (backBmp ?: frontBmp) else frontBmp

    Box(modifier = modifier, contentAlignment = Alignment.TopCenter) {
        // 实木衣架金属挂钩 + 浅橡木肩架（精准搭在上方横杆上）
        Canvas(
            modifier = Modifier
                .size(width = 72.dp, height = 34.dp)
                .align(Alignment.TopCenter)
        ) {
            val cx = size.width * 0.5f
            val hookColor = if (highContrast) Color(0xFFFFD60A) else Color(0xFF8C867C)
            drawLine(
                color = hookColor,
                start = Offset(cx, 0f),
                end = Offset(cx, size.height * 0.45f),
                strokeWidth = 2.dp.toPx(),
                cap = StrokeCap.Round
            )
            if (activeBmp == null) {
                val shoulder = Path().apply {
                    moveTo(cx, size.height * 0.40f)
                    lineTo(size.width * 0.06f, size.height * 0.96f)
                    lineTo(size.width * 0.94f, size.height * 0.96f)
                    close()
                }
                drawPath(shoulder, color = oakMid)
                drawLine(
                    color = oakDeep,
                    start = Offset(size.width * 0.08f, size.height * 0.94f),
                    end = Offset(size.width * 0.92f, size.height * 0.94f),
                    strokeWidth = 2.dp.toPx(),
                    cap = StrokeCap.Round
                )
            }
        }

        // 3D Y 轴正反翻转舞台（背面过 90° 自动反旋 180° 确保文字与剪裁非镜像）
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(top = if (activeBmp != null) 4.dp else 28.dp)
                .graphicsLayer {
                    rotationY = flipAngle
                    cameraDistance = 14f * density
                },
            contentAlignment = Alignment.TopCenter
        ) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .graphicsLayer {
                        rotationY = if (showBack) 180f else 0f
                    },
                contentAlignment = Alignment.TopCenter
            ) {
                if (activeBmp != null) {
                    Image(
                        bitmap = activeBmp,
                        contentDescription = item.title,
                        contentScale = ContentScale.Fit,
                        modifier = Modifier.fillMaxSize()
                    )
                } else {
                    GarmentThumbnailWell(
                        assetId = item.assetId,
                        meta = item.visualMeta,
                        customThumbPath = item.customThumbPath,
                        catalogVersion = catalogVersion,
                        garmentLabel = item.title,
                        wellColor = Color.Transparent,
                        imagePadding = 6.dp,
                        modifier = Modifier.fillMaxSize()
                    )
                }
            }
        }

        // 混搭锚点小角标（「试穿新款」）
        if (item.isPinnedOnMannequin) {
            Surface(
                color = OotdAccentIndigo,
                shape = RoundedCornerShape(OotdRadius.Pill),
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .padding(top = 24.dp, end = 6.dp)
            ) {
                Text(
                    text = "试穿新款",
                    fontSize = 10.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = OotdOnInk,
                    modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp)
                )
            }
        }

        // 居中成衣下方 60% 液态玻璃微胶囊：「立体细看 3D」（摘衣破屏悬浮）+ 可选「正/背面 ↻」
        if (showCenteredActions) {
            Row(
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .padding(bottom = 2.dp),
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                LiquidGlassSurface(
                    tone = LiquidGlassTone.OBSIDIAN_CTA,
                    elevation = 5.dp,
                    modifier = Modifier
                        .clip(RoundedCornerShape(OotdRadius.Pill))
                        .clickable(onClick = onInspect3dClick)
                        .semantics { contentDescription = "3D 细看 ${item.title}" }
                ) {
                    Text(
                        text = "3D 细看",
                        fontSize = 10.5.sp,
                        fontWeight = FontWeight.Bold,
                        color = if (highContrast) MaterialTheme.colorScheme.onPrimary else Color.White,
                        maxLines = 1,
                        modifier = Modifier.padding(horizontal = 11.dp, vertical = 6.dp)
                    )
                }

                if (hasBackFace) {
                    LiquidGlassSurface(
                        elevation = 4.dp,
                        modifier = Modifier
                            .clip(RoundedCornerShape(OotdRadius.Pill))
                            .clickable(onClick = onFlipClick)
                            .semantics { contentDescription = "翻转查看正面或背面" }
                    ) {
                        Text(
                            text = if (showBack) "背面 ↻" else "正面 ↻",
                            fontSize = 10.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = if (highContrast) MaterialTheme.colorScheme.onSurface else OotdAccentIndigo,
                            maxLines = 1,
                            modifier = Modifier.padding(horizontal = 9.dp, vertical = 6.dp)
                        )
                    }
                }
            }
        }
    }
}
