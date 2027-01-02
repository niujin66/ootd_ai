package com.ootd.ai.ui.spatial

import com.ootd.ai.data.GlbByteLruBuffer
import com.ootd.ai.ui.TurntableCameraManipulator
import dev.romainguy.kotlin.math.Float3
import dev.romainguy.kotlin.math.lookAt
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * 破框第 0 帧真 3D 悬浮成衣纯 Kotlin 单元测试：
 * 1. 完整状态机流转（IDLE → PREPARING → LAUNCHING → FLOATING → RETURNING / TOSSING_TO_MANNEQUIN / HANGING_TO_RACK）；
 * 2. 缓存命中第 0 帧即真 3D 破框而出；未缓存先留在原卡片 PREPARING 蓄力，就绪后再破框（彻底消灭 2D 半空跳 3D）；
 * 3. `FLOATING` 态点击衣物外任意坐标（含下方另一商品框图坐标）仅进入 `RETURNING` 收回当前成衣，绝不连弹新衣；
 * 4. 44% 黑幕 + 双向纵深背景微退（`1.0f → 0.96f → 1.0f`）+ `±52° → 0°` 先快后慢转正姿态；
 * 5. 抛衣上台（Toss-to-TryOn）垂直位移 > 72dp 且速度 < -1400 px/s 边界校验；
 * 6. 视口原始字节 LRU 预热缓存（`GlbByteLruBuffer`）容量与淘汰校验；
 * 7. 连续弹出/收回 10 次单品，验证每次均精确触发 destroyModel，显存存活数恒 <= 1（零泄露）。
 */
class FloatingGarmentEngineTest {

    private fun sampleTarget(
        idx: Int,
        glb: String? = "models/item_$idx.glb",
        origin: FloatingSourceOrigin = FloatingSourceOrigin.SHOP_GRID
    ) = FloatingGarmentTarget(
        id = "grid-item-$idx",
        assetId = "asset-$idx",
        title = "单品 $idx",
        slot = if (idx % 2 == 0) "outerwear" else "inner_top",
        glbPath = glb,
        isShopNew = origin == FloatingSourceOrigin.SHOP_GRID,
        sourceOrigin = origin
    )

    @Test
    fun `state machine supports preparing wait, frame-0 true 3D launch, hang-to-rack, return, and toss-to-mannequin`() {
        val rect1 = FloatingRectPx(40f, 360f, 480f, 920f)
        val rackTabRect = FloatingRectPx(40f, 110f, 280f, 200f)
        val item1 = sampleTarget(1, origin = FloatingSourceOrigin.SHOP_GRID)
        val item2 = sampleTarget(2, glb = null, origin = FloatingSourceOrigin.MY_WARDROBE_GRID)

        // 1. 远端大 GLB 未就绪 -> 先停在原卡片内 PREPARING 轻压蓄力（不占黑幕、不以 2D 纸片起飞）
        var st = FloatingGarmentState()
        assertEquals(FloatingGarmentPhase.IDLE, st.phase)
        assertNull(st.detachedItemId)
        assertNull(st.preparingItemId)

        st = FloatingGarmentReducer.launch(st, item1, rect1, hasValidGlb = true, isGlbAlreadyReady = false)
        assertEquals(FloatingGarmentPhase.PREPARING, st.phase)
        assertEquals(item1.id, st.preparingItemId)
        assertNull("蓄力期间衣服仍在原卡片里，未离位", st.detachedItemId)
        assertFalse(st.isActive)

        // 真 3D 就绪刹那 -> 一步晋升为 LAUNCHING 且第 0 帧 model3dReady == true
        st = FloatingGarmentReducer.onPreparedModelReady(st)
        assertEquals(FloatingGarmentPhase.LAUNCHING, st.phase)
        assertTrue("第 0 帧破框即真 3D，绝不走 2D 半空跳变", st.model3dReady)
        assertFalse(st.using2dFallback)
        assertEquals(item1.id, st.detachedItemId)

        st = FloatingGarmentReducer.onLaunchCompleted(st)
        assertEquals(FloatingGarmentPhase.FLOATING, st.phase)

        // 2. 逛新衣弹出态点击「挂进衣架」-> HANGING_TO_RACK -> 落地返回挂架目标并回到 IDLE
        st = FloatingGarmentReducer.requestHangToRack(st, rackTabRect)
        assertEquals(FloatingGarmentPhase.HANGING_TO_RACK, st.phase)
        assertEquals(rackTabRect, st.hangTargetRect)

        val hangPoseMid = FloatingGarmentPhysics.computePose(st.copy(progress = 0.5f), 1080f, 2200f, 0f)
        assertTrue("挂进衣架期间黑幕应同步淡出", hangPoseMid.scrimAlpha < FloatingGarmentPhysics.SCRIM_MAX_ALPHA)
        assertTrue("挂进衣架期间成衣应向顶栏缩放收小", hangPoseMid.scale < 0.7f)

        val hangResult = FloatingGarmentReducer.onHangToRackCompleted(st)
        assertEquals(item1, hangResult.hungTarget)
        assertEquals(FloatingGarmentPhase.IDLE, hangResult.nextState.phase)
        assertNull(hangResult.nextState.detachedItemId)

        // 3. 彻底离线无 GLB 单品直接走纯 2D 透视翻转检视（全程不跳变），并支持「抛衣上台」
        st = FloatingGarmentReducer.launch(hangResult.nextState, item2, rect1, hasValidGlb = false, isGlbAlreadyReady = false)
        assertEquals(FloatingGarmentPhase.LAUNCHING, st.phase)
        assertTrue(st.using2dFallback)
        st = FloatingGarmentReducer.onLaunchCompleted(st)
        st = FloatingGarmentReducer.requestTossToMannequin(st)
        assertEquals(FloatingGarmentPhase.TOSSING_TO_MANNEQUIN, st.phase)

        val tossResult = FloatingGarmentReducer.onTossCompleted(st)
        assertEquals(item2, tossResult.landedTarget)
        assertEquals(FloatingGarmentPhase.IDLE, tossResult.nextState.phase)

        // 4. 盲人语音播报按入口自然播报动作选项
        val shopCue = FloatingGarmentNarrator.announceDetached(item1.title, FloatingSourceOrigin.SHOP_GRID)
        assertTrue(shopCue.contains("挂进衣架") && shopCue.contains("上台试穿"))
        val wardCue = FloatingGarmentNarrator.announceDetached(item2.title, FloatingSourceOrigin.MY_WARDROBE_GRID)
        assertTrue(wardCue.contains("放回衣橱") && wardCue.contains("上台试穿"))
    }

    @Test
    fun `already-ready GLB breaks out in true 3D on frame 0 and preparing state can be cancelled or fall back cleanly`() {
        val rect1 = FloatingRectPx(40f, 360f, 480f, 920f)
        val item1 = sampleTarget(1)

        // 预热已完成（isGlbAlreadyReady = true）：跳过 PREPARING 直接第 0 帧真 3D 破框
        val instant = FloatingGarmentReducer.launch(
            FloatingGarmentState(),
            item1,
            rect1,
            hasValidGlb = true,
            isGlbAlreadyReady = true
        )
        assertEquals(FloatingGarmentPhase.LAUNCHING, instant.phase)
        assertTrue(instant.model3dReady)
        assertFalse(instant.using2dFallback)

        // 蓄力中取消 -> 干净回 IDLE
        val prep = FloatingGarmentReducer.launch(
            FloatingGarmentState(),
            item1,
            rect1,
            hasValidGlb = true,
            isGlbAlreadyReady = false
        )
        assertEquals(FloatingGarmentPhase.PREPARING, prep.phase)
        val cancelled = FloatingGarmentReducer.cancelPreparing(prep)
        assertEquals(FloatingGarmentPhase.IDLE, cancelled.phase)
        assertNull(cancelled.preparingItemId)

        // 蓄力中解码失败 -> 切入纯 2D 透视翻转且全程不跳变
        val failedFallback = FloatingGarmentReducer.onPreparedModelFailed(prep)
        assertEquals(FloatingGarmentPhase.LAUNCHING, failedFallback.phase)
        assertTrue(failedFallback.using2dFallback)
        assertFalse(failedFallback.model3dReady)
    }

    @Test
    fun `tapping outside garment including over another card in FLOATING strictly enters RETURNING and never launches another item`() {
        val stageW = 1080f
        val stageH = 2200f
        val hitBox = FloatingGarmentPhysics.computeInspectHitBox(stageW, stageH)
        val card1Rect = FloatingRectPx(40f, 360f, 510f, 940f)
        val card2Rect = FloatingRectPx(570f, 1580f, 1040f, 2060f)
        assertFalse(FloatingGarmentPhysics.isPointInsideGarmentHitBox(card2Rect.centerX, card2Rect.centerY, hitBox))

        val item1 = sampleTarget(1)
        val item2 = sampleTarget(2)

        var st = FloatingGarmentReducer.launch(
            FloatingGarmentState(),
            item1,
            card1Rect,
            hasValidGlb = true,
            isGlbAlreadyReady = true
        )
        st = FloatingGarmentReducer.onLaunchCompleted(st)
        assertEquals(FloatingGarmentPhase.FLOATING, st.phase)

        // 点击成衣包围盒内部 -> 保持 FLOATING 不误收回
        val tappedInside = FloatingGarmentReducer.onTapScreenAt(st, hitBox.centerX, hitBox.centerY, hitBox)
        assertEquals(FloatingGarmentPhase.FLOATING, tappedInside.phase)
        assertEquals(item1.id, tappedInside.target?.id)

        // 点击衣物外任意坐标（正好落在下方另一商品框图 card2 中心）-> 仅进入 RETURNING，绝不弹新衣
        val tappedOtherCardArea = FloatingGarmentReducer.onTapScreenAt(st, card2Rect.centerX, card2Rect.centerY, hitBox)
        assertEquals(FloatingGarmentPhase.RETURNING, tappedOtherCardArea.phase)
        assertEquals("收回期间仍保持原单品，绝不切换为新衣", item1.id, tappedOtherCardArea.target?.id)

        // 即使底层误派发了第二张卡片的 launch 调用，处于 FLOATING 态也严格只收回当前成衣，绝不连弹 item2
        val directSecondLaunch = FloatingGarmentReducer.launch(st, item2, card2Rect, hasValidGlb = true, isGlbAlreadyReady = true)
        assertEquals(FloatingGarmentPhase.RETURNING, directSecondLaunch.phase)
        assertEquals(item1.id, directSecondLaunch.target?.id)

        // 收回完成后严格回到 IDLE，绝不自动弹出第二件衣服
        val afterReturn = FloatingGarmentReducer.onReturnCompleted(directSecondLaunch)
        assertEquals(FloatingGarmentPhase.IDLE, afterReturn.phase)
        assertNull(afterReturn.target)
        assertNull(afterReturn.detachedItemId)
    }

    @Test
    fun `bidirectional depth push-back scales backdrop 1_0 to 0_96 to 1_0, 44 percent scrim syncs, and yaw turns 62 deg to 0 without double easing`() {
        val stageW = 1080f
        val stageH = 2200f
        val leftOrigin = FloatingRectPx(60f, 400f, 480f, 920f)
        val item1 = sampleTarget(1)

        // 校验与 floating-garment-demo.html 严格对齐的时长与起始侧身角
        assertEquals(1120, FloatingGarmentPhysics.LAUNCH_DURATION_MS)
        assertEquals(800, FloatingGarmentPhysics.RETURN_DURATION_MS)
        assertEquals(720, FloatingGarmentPhysics.TOSS_DURATION_MS)
        assertEquals(680, FloatingGarmentPhysics.HANG_TO_RACK_DURATION_MS)
        assertEquals(62.0f, FloatingGarmentPhysics.START_SIDE_YAW_DEG, 1e-3f)

        val idlePose = FloatingGarmentPhysics.computePose(FloatingGarmentState(), stageW, stageH, 0f)
        assertEquals(0f, idlePose.scrimAlpha, 1e-4f)
        assertEquals(1.0f, idlePose.backdropScale, 1e-4f)

        val launchStart = FloatingGarmentState(
            phase = FloatingGarmentPhase.LAUNCHING,
            target = item1,
            originRect = leftOrigin,
            progress = 0f,
            model3dReady = true
        )
        val p0 = FloatingGarmentPhysics.computePose(launchStart, stageW, stageH, 0f)
        assertEquals(62.0f, p0.yawDeg, 1e-3f)
        assertEquals(0f, p0.scrimAlpha, 1e-4f)
        assertEquals(1.0f, p0.backdropScale, 1e-4f)

        // 核心回归断言：在线性时间 u = 0.25 处，单重缓动应处于流畅中前段（绝非 95%+ 瞬移完成）
        val e25 = FloatingGarmentPhysics.easeOutWeighted(0.25f)
        val eRot25 = FloatingGarmentPhysics.easeOutRotation(0.25f)
        assertTrue("u=0.25 位移缓出应在流畅中前段(0.55..0.72)，实际=$e25", e25 in 0.55f..0.72f)
        assertTrue("u=0.25 旋转缓出应略舒缓于位移(0.50..0.66)，实际=$eRot25", eRot25 in 0.50f..0.66f)
        val p25 = FloatingGarmentPhysics.computePose(
            launchStart.copy(progress = 0.25f),
            stageW,
            stageH,
            0f,
            reducedMotion = false
        )
        assertTrue("u=0.25 时 62° 侧身转正应清晰处于中途(20°..32°)，实际=${p25.yawDeg}", p25.yawDeg in 20f..32f)

        // 收回阶段使用对称 easeInOutCubic：u=0.25 平缓起步，u=0.5 过中点，u=1.0 回正
        assertEquals(0.0625f, FloatingGarmentPhysics.easeInOutCubic(0.25f), 1e-4f)
        assertEquals(0.5f, FloatingGarmentPhysics.easeInOutCubic(0.5f), 1e-4f)
        assertEquals(1.0f, FloatingGarmentPhysics.easeInOutCubic(1.0f), 1e-4f)

        val pFloatingNormal = FloatingGarmentPhysics.computePose(
            launchStart.copy(phase = FloatingGarmentPhase.FLOATING, progress = 1f),
            stageW,
            stageH,
            0f,
            reducedMotion = false
        )
        assertEquals(1.0f, pFloatingNormal.scale, 1e-3f)
        assertEquals(FloatingGarmentPhysics.SCRIM_MAX_ALPHA, pFloatingNormal.scrimAlpha, 1e-4f)
        assertEquals(FloatingGarmentPhysics.BACKDROP_MIN_SCALE, pFloatingNormal.backdropScale, 1e-4f)

        val pFloatingReduced = FloatingGarmentPhysics.computePose(
            launchStart.copy(phase = FloatingGarmentPhase.FLOATING, progress = 1f),
            stageW,
            stageH,
            0f,
            reducedMotion = true
        )
        assertEquals(0f, pFloatingReduced.yawDeg, 1e-3f)
        assertEquals(1.0f, pFloatingReduced.backdropScale, 1e-4f)

        val pReturnEnd = FloatingGarmentPhysics.computePose(
            launchStart.copy(phase = FloatingGarmentPhase.RETURNING, progress = 1f),
            stageW,
            stageH,
            0f,
            reducedMotion = false
        )
        assertEquals(0f, pReturnEnd.scrimAlpha, 1e-4f)
        assertEquals(1.0f, pReturnEnd.backdropScale, 1e-4f)
    }

    @Test
    fun `toss-to-tryon enforces strictly greater than 72dp upward displacement and faster than -1400 px per sec`() {
        val density = 3.0f // 72dp = 216px

        assertFalse(
            FloatingGarmentPhysics.shouldTriggerToss(
                deltaYPx = -210f,
                velocityYPxPerSec = -2200f,
                density = density
            )
        )
        assertFalse(
            FloatingGarmentPhysics.shouldTriggerToss(
                deltaYPx = -320f,
                velocityYPxPerSec = -1200f,
                density = density
            )
        )
        assertFalse(
            FloatingGarmentPhysics.shouldTriggerToss(
                deltaYPx = 280f,
                velocityYPxPerSec = 2000f,
                density = density
            )
        )
        assertTrue(
            FloatingGarmentPhysics.shouldTriggerToss(
                deltaYPx = -240f,
                velocityYPxPerSec = -1650f,
                density = density
            )
        )
    }

    @Test
    fun `viewport glb raw-byte LRU buffer enforces entry and byte caps cleanly without GPU allocations`() {
        val lru = GlbByteLruBuffer(maxEntries = 3, maxTotalBytes = 100)
        lru.put("a.glb", ByteArray(30))
        lru.put("b.glb", ByteArray(30))
        lru.put("c.glb", ByteArray(30))
        assertEquals(3, lru.entryCount())
        assertEquals(90L, lru.totalCachedBytes())

        // 访问 a.glb 刷新热度，再插入 d.glb（30B）应优先淘汰最久未用的 b.glb
        assertTrue(lru.get("a.glb") != null)
        lru.put("d.glb", ByteArray(30))
        assertTrue(lru.contains("a.glb"))
        assertFalse(lru.contains("b.glb"))
        assertTrue(lru.contains("d.glb"))
        assertTrue(lru.totalCachedBytes() <= 100L)
        assertTrue(lru.entryCount() <= 3)

        lru.clear()
        assertEquals(0, lru.entryCount())
        assertEquals(0L, lru.totalCachedBytes())
    }

    @Test
    fun `popping out and dismissing 10 consecutive garments destroys every model with zero VRAM accumulation`() {
        val ledger = FloatingModelVramLedger()
        val destroyedLog = mutableListOf<String>()

        for (i in 1..10) {
            val path = "models/floating_sku_$i.glb"
            ledger.onModelLoaded(path) { prev -> destroyedLog.add(prev) }
            assertEquals("任何时刻临时悬浮模型最多只允许存活 1 份", 1, ledger.activeCount)
            ledger.onModelDisposed(path) { disposed -> destroyedLog.add(disposed) }
            assertEquals("收回后应立即释放该临时模型显存", 0, ledger.activeCount)
            assertEquals(i, ledger.destroyedCount)
        }

        assertEquals(0, ledger.activeCount)
        assertEquals(10, ledger.destroyedCount)
        assertEquals(10, destroyedLog.distinct().size)
    }

    @Test
    fun `originRect unprojects accurately to 3D world coordinates with parabolic arcZ toward camera and inverse breathing shadow`() {
        val vpW = 1080f
        val vpH = 2000f
        val topLeftCard = FloatingRectPx(left = 60f, top = 260f, right = 480f, bottom = 760f)
        val bottomRightCard = FloatingRectPx(left = 600f, top = 1240f, right = 1020f, bottom = 1740f)
        val visH0 = FloatingGarmentPhysics.visibleHeightAtZ(0f)

        // 1. 卡片精确反投影到 z=0 平面：左上卡片 worldX < 0, worldY > 0；右下卡片 worldX > 0, worldY < 0
        val startTL = FloatingGarmentPhysics.unprojectRectToWorld(topLeftCard, vpW, vpH)
        val startBR = FloatingGarmentPhysics.unprojectRectToWorld(bottomRightCard, vpW, vpH)
        assertTrue("左上卡片反投影 X 应为负值", startTL.x < -0.25f)
        assertTrue("左上卡片反投影 Y 应为正值", startTL.y > 0.50f)
        assertEquals(0f, startTL.z, 1e-4f)
        assertEquals((topLeftCard.height / vpH) * visH0, startTL.scale, 1e-4f)
        assertTrue("右下卡片反投影 X 应为正值", startBR.x > 0.25f)
        assertTrue("右下卡片反投影 Y 应为负值", startBR.y < -0.50f)

        // 2. 第 0 帧起点与卡片反投影完全像素级对齐；终点位于 targetZ=0.42、居中偏上、体量落在 58%–64%（宽衣安全限幅）
        val launchState = FloatingGarmentState(
            phase = FloatingGarmentPhase.LAUNCHING,
            target = sampleTarget(1),
            originRect = topLeftCard,
            progress = 0f,
            model3dReady = true
        )
        val pose0 = FloatingGarmentPhysics.computePose(launchState, vpW, vpH, 0f, garmentAspectRatio = 0.65f)
        assertEquals(startTL.x, pose0.worldX, 1e-4f)
        assertEquals(startTL.y, pose0.worldY, 1e-4f)
        assertEquals(0f, pose0.worldZ, 1e-4f)
        assertEquals(startTL.scale, pose0.worldScale, 1e-4f)
        assertEquals(0f, pose0.shadowAlpha, 1e-4f)

        val targetWorld = FloatingGarmentPhysics.computeFloatingTargetWorld(vpW, vpH, garmentAspectRatio = 0.65f)
        val planeHTarget = FloatingGarmentPhysics.visibleHeightAtZ(FloatingGarmentPhysics.TARGET_WORLD_Z)
        val planeWTarget = planeHTarget * (vpW / vpH)
        assertEquals(0f, targetWorld.x, 1e-4f)
        assertTrue("悬浮终点 Y 应略居中偏上避让底部按钮条", targetWorld.y > 0f)
        assertEquals(FloatingGarmentPhysics.TARGET_WORLD_Z, targetWorld.z, 1e-4f)
        val heightFrac = targetWorld.scale / planeHTarget
        val widthFrac = (targetWorld.scale * 0.65f) / planeWTarget
        assertTrue("竖屏悬浮高度应舒适落在 40%–48% 视口高度内不顶边，实际=$heightFrac", heightFrac in 0.40f..0.48f)
        assertTrue("竖屏悬浮宽度应严格 <= 68% 视口宽度防止左右出界，实际=$widthFrac", widthFrac <= 0.68f)

        val wideTarget = FloatingGarmentPhysics.computeFloatingTargetWorld(vpW, vpH, garmentAspectRatio = 1.25f)
        val wideWidthFrac = (wideTarget.scale * 1.25f) / planeWTarget
        assertTrue("宽廓形外套应受宽高比安全限幅防止左右裁切", wideTarget.scale < targetWorld.scale)
        assertTrue("宽廓形外套水平占比仍应 <= 68%，实际=$wideWidthFrac", wideWidthFrac <= 0.68f)

        // 3. 弹出中段（p=0.5）具备显著真 3D 迎面 Z 弧突（arcZ > 0）与向上抛物线抬升（arcY > 0）
        val poseMid = FloatingGarmentPhysics.computePose(
            launchState.copy(progress = 0.5f),
            vpW,
            vpH,
            0f,
            garmentAspectRatio = 0.65f
        )
        val eMid = FloatingGarmentPhysics.easeOutWeighted(0.5f)
        val linearZMid = FloatingGarmentPhysics.TARGET_WORLD_Z * eMid
        val linearYMid = startTL.y + (targetWorld.y - startTL.y) * eMid
        assertTrue("弹出中段应有迎面 Z 弧突 (arcZ ≈ 0.22)", poseMid.worldZ > linearZMid + 0.19f)
        assertTrue("弹出中段应有向上 3D 抛物线抬升", poseMid.worldY > linearYMid + visH0 * 0.075f)
        assertTrue("弹出过 0.30 后底部柔影应柔和淡入", poseMid.shadowAlpha > 0.10f)

        // 4. 悬浮停稳后，椭圆柔影随呼吸反向缩放与明暗微调（衣浮高 -> 影微缩变淡；衣下沉 -> 影微扩加深）
        val floatState = launchState.copy(phase = FloatingGarmentPhase.FLOATING, progress = 1f)
        val poseHigh = FloatingGarmentPhysics.computePose(floatState, vpW, vpH, breathTimeSec = 1.35f, garmentAspectRatio = 0.65f)
        val poseLow = FloatingGarmentPhysics.computePose(floatState, vpW, vpH, breathTimeSec = 4.60f, garmentAspectRatio = 0.65f)
        assertTrue("采样应覆盖一高一低呼吸相位", poseHigh.breathBobNorm > 0.25f && poseLow.breathBobNorm < -0.25f)
        assertTrue("衣服浮高时影子应比下沉时更小", poseHigh.shadowScale < poseLow.shadowScale)
        assertTrue("衣服浮高时影子应比下沉时更淡", poseHigh.shadowAlpha < poseLow.shadowAlpha)

        // 5. 收回终点影子完全淡出且回到卡片 3D 世界坐标
        val poseRetEnd = FloatingGarmentPhysics.computePose(
            floatState.copy(phase = FloatingGarmentPhase.RETURNING, progress = 1f),
            vpW,
            vpH,
            0f,
            garmentAspectRatio = 0.65f
        )
        assertEquals(startTL.x, poseRetEnd.worldX, 1e-4f)
        assertEquals(startTL.y, poseRetEnd.worldY, 1e-4f)
        assertEquals(0f, poseRetEnd.worldZ, 1e-4f)
        assertEquals(0f, poseRetEnd.shadowAlpha, 1e-4f)
    }

    @Test
    fun `exponential drag damping smoothly follows target angles and relaxes pitch to zero with yaw inertia on release`() {
        // 拖动阶段：仅更新目标角，display 角按 1 - exp(-dt * 12) 平滑追随，绝不生硬跳变
        var st = FloatingDragDampingState(
            targetYawDeg = 90f,
            targetPitchDeg = 22f,
            displayYawDeg = 0f,
            displayPitchDeg = 0f,
            isDragging = true
        )
        val firstStep = FloatingDragDamping.step(st, dtSecRaw = 1f / 60f)
        assertTrue("单帧指数追随应只推进约 15%–22%，避免生硬跟手，实际=${firstStep.displayYawDeg}", firstStep.displayYawDeg in 13f..20f)
        assertTrue(firstStep.displayPitchDeg in 3f..5f)

        st = firstStep
        var prevYaw = st.displayYawDeg
        repeat(60) {
            st = FloatingDragDamping.step(st, dtSecRaw = 1f / 60f)
            assertTrue("指数阻尼追随应单调收敛不震荡", st.displayYawDeg >= prevYaw - 1e-4f)
            prevYaw = st.displayYawDeg
        }
        assertEquals(90f, st.displayYawDeg, 0.25f)
        assertEquals(22f, st.displayPitchDeg, 0.25f)

        // 松手阶段：水平角带平滑惯性继续滑行并指数衰减，俯仰角按 1 - exp(-dt * 4.8) 温柔回正至 0°
        val yawAtRelease = st.displayYawDeg
        st = st.copy(isDragging = false, yawInertiaVelDegPerSec = 180f)
        repeat(120) {
            st = FloatingDragDamping.step(st, dtSecRaw = 1f / 60f)
        }
        assertTrue("松手后水平角应沿惯性方向继续平滑滑行一段", st.displayYawDeg > yawAtRelease + 30f)
        assertTrue("2 秒后水平惯性速度应自然衰减殆尽", kotlin.math.abs(st.yawInertiaVelDegPerSec) < 1.0f)
        assertEquals("松手后俯仰角应温柔回正至 0°", 0f, st.displayPitchDeg, 0.35f)
    }

    @Test
    fun `turntable manipulator honors floatingCameraOverride and invokes onBeforeRenderFloatingFrame even when interactionLocked`() {
        val manipulator = TurntableCameraManipulator()
        val floatingCam = lookAt(
            eye = Float3(0f, 0f, FloatingGarmentPhysics.FLOATING_CAMERA_Z),
            target = Float3(0f, 0f, 0f),
            up = Float3(0f, 1f, 0f)
        )
        val turntableCam = manipulator.getTransform()
        assertFalse("默认人台相机与悬浮 z=5.2 相机矩阵必须区分", turntableCam == floatingCam)

        manipulator.interactionLocked = true
        manipulator.floatingAnimationActive = true
        manipulator.floatingCameraOverride = floatingCam
        assertEquals(
            "SceneView onBeforeRender 调用 getTransform() 时必须返回悬浮平视相机而非被 3.16m 人台相机覆盖",
            floatingCam,
            manipulator.getTransform()
        )

        var beforeRenderCalls = 0
        var lastDt = 0f
        manipulator.onBeforeRenderFloatingFrame = { dt ->
            beforeRenderCalls++
            lastDt = dt
        }
        manipulator.update(1f / 60f)
        assertEquals("即使 interactionLocked=true，悬浮渲染前回调也必须在 renderFrame 前执行", 1, beforeRenderCalls)
        assertEquals(1f / 60f, lastDt, 1e-5f)

        manipulator.floatingCameraOverride = null
        manipulator.floatingAnimationActive = false
        assertEquals("退出悬浮态后应立即恢复人台相机矩阵", turntableCam, manipulator.getTransform())
    }
}
