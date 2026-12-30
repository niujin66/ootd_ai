package com.ootd.ai.ui.components

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.Stable
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.PointerEvent
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.util.VelocityTracker
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.node.ModifierNodeElement
import androidx.compose.ui.node.PointerInputModifierNode
import androidx.compose.ui.platform.InspectorInfo
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.data.RackBitmapLoader
import com.ootd.ai.ui.GarmentVisualMeta
import com.ootd.ai.ui.spatial.FloatingDragDamping
import com.ootd.ai.ui.spatial.FloatingDragDampingState
import com.ootd.ai.ui.spatial.FloatingGarmentPhase
import com.ootd.ai.ui.spatial.FloatingGarmentPhysics
import com.ootd.ai.ui.spatial.FloatingGarmentPose
import com.ootd.ai.ui.spatial.FloatingGarmentState
import com.ootd.ai.ui.spatial.FloatingRectPx
import com.ootd.ai.ui.spatial.FloatingSourceOrigin
import com.ootd.ai.ui.theme.LocalOotdHighContrast
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdOnInk
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdTouchTarget
import kotlin.math.roundToInt

/**
 * 零重组高频悬浮运动状态载体（含指数阻尼拖拽追随 + 真实 3D 视口与同步归一化宽高比）：
 * - 严禁在 Composable 函数体顶层读取其状态字段；仅在 `Modifier.graphicsLayer { ... }`（Draw 阶段）
 *   与 `SceneView.onFrame { ... }` 中读取，实现全程 **0 Compose 重组、0 重新布局**；
 * - 拖拽时仅更新 `targetUserYawDeg / targetUserPitchDeg`，由 `stepDamping(dt)` 按 `1 - exp(-dt * 12)` 丝滑追随，
 *   松手后水平角平滑惯性衰减、俯仰角按 `1 - exp(-dt * 4.8)` 温柔回正至 `0°`。
 */
@Stable
class FloatingLiveMotionState {
    var progress by mutableFloatStateOf(0f)
    var breathSec by mutableFloatStateOf(0f)

    // 拖拽目标角与指数阻尼实际渲染角
    var isUserDragging: Boolean = false
    var targetUserYawDeg: Float = 0f
    var targetUserPitchDeg: Float = 0f
    var displayUserYawDeg by mutableFloatStateOf(0f)
    var displayUserPitchDeg by mutableFloatStateOf(0f)
    var yawInertiaVelDegPerSec: Float = 0f

    // 3D 舞台实测视口像素尺寸、垂直视场角与当前成衣同步预归一化宽高比
    var stageViewportW: Float = 0f
    var stageViewportH: Float = 0f
    var stageVerticalFovRad: Double = FloatingGarmentPhysics.DEFAULT_VERTICAL_FOV_RAD
    var garmentAspectRatio: Float = 0.72f

    fun updateStageMetrics(viewportW: Float, viewportH: Float, verticalFovRad: Double) {
        if (viewportW > 32f && viewportH > 32f) {
            stageViewportW = viewportW
            stageViewportH = viewportH
        }
        if (verticalFovRad in 0.25..2.2) {
            stageVerticalFovRad = verticalFovRad
        }
    }

    fun onDragStart() {
        isUserDragging = true
        yawInertiaVelDegPerSec = 0f
    }

    fun addDragDelta(deltaYawDeg: Float, deltaPitchDeg: Float) {
        targetUserYawDeg += deltaYawDeg
        targetUserPitchDeg = (targetUserPitchDeg + deltaPitchDeg)
            .coerceIn(-FloatingDragDamping.MAX_PITCH_DEG, FloatingDragDamping.MAX_PITCH_DEG)
    }

    fun onDragRelease(velocityYawDegPerSec: Float) {
        isUserDragging = false
        yawInertiaVelDegPerSec = velocityYawDegPerSec.coerceIn(
            -FloatingDragDamping.MAX_INERTIA_VEL_DEG_S,
            FloatingDragDamping.MAX_INERTIA_VEL_DEG_S
        )
    }

    fun stepDamping(dtSec: Float) {
        val next = FloatingDragDamping.step(
            state = FloatingDragDampingState(
                targetYawDeg = targetUserYawDeg,
                targetPitchDeg = targetUserPitchDeg,
                displayYawDeg = displayUserYawDeg,
                displayPitchDeg = displayUserPitchDeg,
                yawInertiaVelDegPerSec = yawInertiaVelDegPerSec,
                isDragging = isUserDragging
            ),
            dtSecRaw = dtSec
        )
        targetUserYawDeg = next.targetYawDeg
        targetUserPitchDeg = next.targetPitchDeg
        displayUserYawDeg = next.displayYawDeg
        displayUserPitchDeg = next.displayPitchDeg
        yawInertiaVelDegPerSec = next.yawInertiaVelDegPerSec
    }

    fun resetAngles() {
        isUserDragging = false
        targetUserYawDeg = 0f
        targetUserPitchDeg = 0f
        displayUserYawDeg = 0f
        displayUserPitchDeg = 0f
        yawInertiaVelDegPerSec = 0f
    }
}

/**
 * 悬浮 3D 成衣正下方的「随呼吸反向缩放悬空椭圆柔影」（位于 44% 黑幕之上、3D 成衣之下）：
 * - 零 Blur 滤波器，纯径向渐变椭圆 + GPU `graphicsLayer` 驱动；
 * - 弹出 `u ∈ [0.30, 1.0]` 柔和淡入，收回/抛衣时淡出；
 * - 停稳悬浮后随 `breathBobNorm` 反向缩放与明暗微调（衣浮高时影微缩变淡，衣下沉时影微扩加深），复刻实体悬空重量感。
 */
@Composable
fun FloatingGarmentShadowLayer(
    hitBox: FloatingRectPx,
    poseProvider: () -> FloatingGarmentPose,
    modifier: Modifier = Modifier
) {
    val highContrast = LocalOotdHighContrast.current
    if (highContrast) return

    val density = LocalDensity.current
    val shadowW = (hitBox.width * 0.88f).coerceAtLeast(160f)
    val shadowH = (shadowW * 0.28f).coerceAtLeast(46f)
    val shadowWDp = with(density) { shadowW.toDp() }
    val shadowHDp = with(density) { shadowH.toDp() }
    val leftPx = (hitBox.centerX - shadowW * 0.5f).roundToInt()
    val topPx = (hitBox.bottom - shadowH * 0.12f).roundToInt()

    Box(modifier = modifier.fillMaxSize()) {
        Canvas(
            modifier = Modifier
                .offset { IntOffset(leftPx, topPx) }
                .size(width = shadowWDp, height = shadowHDp)
                .graphicsLayer {
                    val pose = poseProvider()
                    scaleX = pose.shadowScale
                    scaleY = pose.shadowScale
                    alpha = pose.shadowAlpha
                }
        ) {
            val rx = size.width * 0.5f
            val ry = size.height * 0.5f
            drawOval(
                brush = Brush.radialGradient(
                    0.00f to Color(0xFF060A12).copy(alpha = 0.44f),
                    0.42f to Color(0xFF080D18).copy(alpha = 0.22f),
                    0.76f to Color(0xFF0A101E).copy(alpha = 0.06f),
                    1.00f to Color.Transparent,
                    center = Offset(rx, ry),
                    radius = rx
                ),
                topLeft = Offset.Zero,
                size = Size(size.width, size.height)
            )
        }
    }
}

/**
 * 允许高 `zIndex` 悬浮容器（如悬浮 3D 透明舞台）在不阻断同级命中测试的前提下与下层兄弟节点共享指针输入。
 */
fun Modifier.sharePointerInputWithSiblings(enabled: Boolean): Modifier =
    this.then(SharePointerInputWithSiblingsElement(enabled))

private data class SharePointerInputWithSiblingsElement(
    val enabled: Boolean
) : ModifierNodeElement<SharePointerInputWithSiblingsNode>() {
    override fun create(): SharePointerInputWithSiblingsNode = SharePointerInputWithSiblingsNode(enabled)

    override fun update(node: SharePointerInputWithSiblingsNode) {
        node.enabled = enabled
    }

    override fun InspectorInfo.inspectableProperties() {
        name = "sharePointerInputWithSiblings"
        properties["enabled"] = enabled
    }
}

private class SharePointerInputWithSiblingsNode(
    var enabled: Boolean
) : Modifier.Node(), PointerInputModifierNode {
    override fun sharePointerInputWithSiblings(): Boolean = enabled

    override fun onPointerEvent(
        pointerEvent: PointerEvent,
        pass: PointerEventPass,
        bounds: IntSize
    ) = Unit

    override fun onCancelPointerInput() = Unit
}

/**
 * 2D → 3D 破框悬浮成衣交互层（彻底消除 2D 先飞出再跳 3D）：
 * 1. **第 0 帧即真 3D 破框**：绝不再用 2D 纸片抢飞后半空切换 3D；仅当彻底离线且完全无 `.glb` 时走纯 2D 透视翻转，全程无跳变；
 * 2. **44% 半透明黑幕 + 点外侧仅收回绝不连弹**：全屏拦截底层点击与列表滚动，点衣物外或按返回键只收回当前成衣；
 * 3. **底部极简 60% 液态玻璃双按钮条**：通俗直给文案（`挂进衣架` / `放回衣橱` / `挂回衣架` + `上台试穿`）。
 */
@Composable
fun FloatingGarmentOverlay(
    state: FloatingGarmentState,
    hitBox: FloatingRectPx,
    poseProvider: () -> FloatingGarmentPose,
    catalogVersion: String,
    visualMeta: GarmentVisualMeta?,
    isDarkStage: Boolean,
    bottomPadding: Dp,
    horizontalMargin: Dp,
    renderVisualScrim: Boolean = false,
    onDragStart: () -> Unit = {},
    onDragRotate: (deltaYawDeg: Float, deltaPitchDeg: Float) -> Unit,
    onDragMomentumRelease: (velocityYawDegPerSec: Float) -> Unit,
    onTossToMannequin: () -> Unit,
    onHangToRack: () -> Unit = {},
    onDismissByScrimTap: () -> Unit,
    modifier: Modifier = Modifier
) {
    val target = state.target ?: return
    val context = LocalContext.current
    val density = LocalDensity.current
    val highContrast = LocalOotdHighContrast.current
    val isLargeFont = density.fontScale >= 1.45f

    BackHandler(enabled = state.isActive) {
        onDismissByScrimTap()
    }

    val ink = if (highContrast) MaterialTheme.colorScheme.onSurface else if (isDarkStage) Color(0xFFF4F2EE) else OotdInk
    val muted = if (highContrast) MaterialTheme.colorScheme.onSurfaceVariant else if (isDarkStage) Color(0xFFC2C9D4) else OotdInkMuted
    val accent = if (highContrast) MaterialTheme.colorScheme.primary else OotdAccentIndigo
    val onAccent = if (highContrast) MaterialTheme.colorScheme.onPrimary else OotdOnInk

    // 仅当彻底离线且完全无 GLB 时才载入纯 2D 透视翻转图（全程无 2D→3D 半空跳变）
    var frontBmp by remember(target.rackFrontAsset, state.using2dFallback) { mutableStateOf<ImageBitmap?>(null) }
    var backBmp by remember(target.rackBackAsset, state.using2dFallback) { mutableStateOf<ImageBitmap?>(null) }
    LaunchedEffect(target.rackFrontAsset, target.rackBackAsset, state.using2dFallback) {
        if (!state.using2dFallback) return@LaunchedEffect
        frontBmp = target.rackFrontAsset?.let { RackBitmapLoader.loadAsset(context, it) }
        backBmp = target.rackBackAsset?.let { RackBitmapLoader.loadAsset(context, it) }
    }

    val showingBack by remember(poseProvider) {
        derivedStateOf {
            val normYaw = ((poseProvider().yawDeg % 360f) + 360f) % 360f
            normYaw in 90f..270f
        }
    }

    val allowInteraction = state.phase == FloatingGarmentPhase.FLOATING || state.phase == FloatingGarmentPhase.LAUNCHING
    val boxWidthDp = with(density) { hitBox.width.toDp() }
    val boxHeightDp = with(density) { hitBox.height.toDp() }
    val staticOffsetX = hitBox.left.roundToInt()
    val staticOffsetY = hitBox.top.roundToInt()

    Box(modifier = modifier.fillMaxSize()) {
        // 1. 全屏黑幕触摸拦截层（点外侧仅收回绝不连弹）
        Box(
            modifier = Modifier
                .fillMaxSize()
                .then(
                    if (renderVisualScrim) {
                        Modifier
                            .graphicsLayer {
                                val raw = poseProvider().scrimAlpha
                                alpha = if (highContrast) {
                                    (raw / FloatingGarmentPhysics.SCRIM_MAX_ALPHA).coerceIn(0f, 1f) * 0.90f
                                } else raw
                            }
                            .background(Color.Black)
                    } else Modifier
                )
                .pointerInput(target.id, state.phase) {
                    detectTapGestures(
                        onTap = {
                            if (allowInteraction) onDismissByScrimTap()
                        }
                    )
                }
                .pointerInput(target.id, state.phase) {
                    detectDragGestures { change, _ -> change.consume() }
                }
                .semantics {
                    contentDescription = "点空白处收起「${target.title}」"
                }
        )

        // 2. 固定布局的悬浮成衣包围盒（0 重新布局），仅在离线无 GLB 时渲染纯 2D 透视翻转
        Box(
            modifier = Modifier
                .offset { IntOffset(staticOffsetX, staticOffsetY) }
                .size(width = boxWidthDp, height = boxHeightDp)
                .then(
                    if (allowInteraction) {
                        Modifier
                            .pointerInput(target.id, "hitTapGuard") {
                                detectTapGestures(onTap = { })
                            }
                            .pointerInput(target.id, density.density) {
                                var velocityTracker: VelocityTracker? = null
                                var totalDeltaY = 0f

                                detectDragGestures(
                                    onDragStart = {
                                        velocityTracker = VelocityTracker()
                                        totalDeltaY = 0f
                                        onDragStart()
                                    },
                                    onDrag = { change, dragAmount ->
                                        change.consume()
                                        velocityTracker?.addPosition(change.uptimeMillis, change.position)
                                        totalDeltaY += dragAmount.y
                                        val dYaw = (dragAmount.x / hitBox.width.coerceAtLeast(180f)) * 220f
                                        val dPitch = (-dragAmount.y / hitBox.height.coerceAtLeast(220f)) * 55f
                                        onDragRotate(dYaw, dPitch)
                                    },
                                    onDragCancel = {
                                        velocityTracker = null
                                        totalDeltaY = 0f
                                        onDragMomentumRelease(0f)
                                    },
                                    onDragEnd = {
                                        val vel = velocityTracker?.calculateVelocity()
                                        velocityTracker = null
                                        val vy = vel?.y ?: 0f
                                        val vx = vel?.x ?: 0f
                                        if (FloatingGarmentPhysics.shouldTriggerToss(totalDeltaY, vy, density.density)) {
                                            onTossToMannequin()
                                        } else {
                                            val yawVel = (vx / hitBox.width.coerceAtLeast(180f)) * 180f
                                            onDragMomentumRelease(yawVel.coerceIn(-420f, 420f))
                                        }
                                        totalDeltaY = 0f
                                    }
                                )
                            }
                    } else {
                        Modifier
                    }
                )
                .semantics {
                    contentDescription = "正在看${target.title}，左右拖动可以转着看，往上滑直接试穿"
                },
            contentAlignment = Alignment.Center
        ) {
            if (state.using2dFallback) {
                val activeBmp = if (showingBack) (backBmp ?: frontBmp) else frontBmp

                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .graphicsLayer {
                            val p = poseProvider()
                            translationX = p.translationX
                            translationY = p.translationY
                            scaleX = p.scale
                            scaleY = p.scale
                            rotationY = p.yawDeg
                            rotationX = p.pitchDeg
                            rotationZ = p.rollDeg
                            alpha = p.alpha.coerceIn(0f, 1f)
                            cameraDistance = 16f * density.density
                        },
                    contentAlignment = Alignment.Center
                ) {
                    Box(
                        modifier = Modifier
                            .fillMaxSize()
                            .graphicsLayer {
                                rotationY = if (showingBack) 180f else 0f
                            },
                        contentAlignment = Alignment.Center
                    ) {
                        if (activeBmp != null) {
                            Image(
                                bitmap = activeBmp,
                                contentDescription = target.title,
                                contentScale = ContentScale.Fit,
                                modifier = Modifier.fillMaxSize()
                            )
                        } else if (visualMeta != null) {
                            GarmentThumbnailWell(
                                assetId = target.assetId,
                                meta = visualMeta,
                                customThumbPath = target.customThumbPath,
                                catalogVersion = catalogVersion,
                                garmentLabel = target.title,
                                wellColor = Color.Transparent,
                                imagePadding = 8.dp,
                                modifier = Modifier.fillMaxSize()
                            )
                        }
                    }
                }
            }
        }

        // 3. 底部极简 60% 液态玻璃双按钮条（通俗动作名）
        if (allowInteraction) {
            val isFromShopGrid = target.sourceOrigin == FloatingSourceOrigin.SHOP_GRID
            val leftBtnLabel = when (target.sourceOrigin) {
                FloatingSourceOrigin.SHOP_GRID -> "挂进衣架"
                FloatingSourceOrigin.MY_WARDROBE_GRID -> "放回衣橱"
                FloatingSourceOrigin.RACK_RAIL -> "挂回衣架"
            }
            val leftBtnAction = if (isFromShopGrid) onHangToRack else onDismissByScrimTap

            LiquidGlassSurface(
                shape = RoundedCornerShape(22.dp),
                cornerRadius = 22.dp,
                darkSurface = isDarkStage,
                elevation = 8.dp,
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .padding(start = horizontalMargin, end = horizontalMargin, bottom = bottomPadding)
                    .fillMaxWidth()
                    .pointerInput("bottomBarGuard") {
                        detectTapGestures(onTap = { })
                    }
            ) {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 14.dp, vertical = 10.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = target.title,
                            fontSize = 13.sp,
                            fontWeight = FontWeight.Bold,
                            color = ink,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f)
                        )
                        Text(
                            text = if (state.using2dFallback) "拖动翻看正反面" else "拖动转着看 · 上滑试穿",
                            fontSize = 10.5.sp,
                            color = muted,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }

                    val btnH = if (highContrast || isLargeFont) OotdTouchTarget.Min else 42.dp
                    if (isLargeFont) {
                        Column(
                            modifier = Modifier.fillMaxWidth(),
                            verticalArrangement = Arrangement.spacedBy(6.dp)
                        ) {
                            Button(
                                onClick = onTossToMannequin,
                                shape = RoundedCornerShape(OotdRadius.Pill),
                                colors = ButtonDefaults.buttonColors(containerColor = accent, contentColor = onAccent),
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .heightIn(min = btnH)
                            ) {
                                Text("上台试穿", fontWeight = FontWeight.Bold, maxLines = 1)
                            }
                            OutlinedButton(
                                onClick = leftBtnAction,
                                shape = RoundedCornerShape(OotdRadius.Pill),
                                border = BorderStroke(if (highContrast) 1.5.dp else 1.dp, OotdHairlineStrong),
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .heightIn(min = btnH)
                            ) {
                                Text(leftBtnLabel, color = ink, fontWeight = FontWeight.SemiBold, maxLines = 1)
                            }
                        }
                    } else {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            OutlinedButton(
                                onClick = leftBtnAction,
                                shape = RoundedCornerShape(OotdRadius.Pill),
                                border = BorderStroke(
                                    if (highContrast) 1.5.dp else 1.dp,
                                    if (highContrast) MaterialTheme.colorScheme.outline else OotdHairlineStrong
                                ),
                                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                                modifier = Modifier
                                    .weight(0.42f)
                                    .heightIn(min = btnH)
                            ) {
                                Text(leftBtnLabel, fontSize = 12.sp, color = ink, fontWeight = FontWeight.SemiBold, maxLines = 1)
                            }
                            Button(
                                onClick = onTossToMannequin,
                                shape = RoundedCornerShape(OotdRadius.Pill),
                                colors = ButtonDefaults.buttonColors(containerColor = accent, contentColor = onAccent),
                                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 6.dp),
                                modifier = Modifier
                                    .weight(0.58f)
                                    .heightIn(min = btnH)
                            ) {
                                Text("上台试穿", fontSize = 12.5.sp, fontWeight = FontWeight.Bold, maxLines = 1)
                            }
                        }
                    }
                }
            }
        }
    }
}
