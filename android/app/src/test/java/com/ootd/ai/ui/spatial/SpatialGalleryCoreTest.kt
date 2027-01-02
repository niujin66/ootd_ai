package com.ootd.ai.ui.spatial

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs

/**
 * 空间画廊核心交互纯 Kotlin 单元测试（覆盖模块二 & 模块四）：
 * 1. 双焦点状态机互锁与手势所有权严格隔离（含宫格流 vs 实体衣架分区）；
 * 2. 「我的衣架」默认核心态、`⊞ 宫格 / ⌒ 衣架` 双视图、木杆内部「我的旧衣杆 ⇄ 待试新款 & AI 推荐杆」切态与挂进衣架；
 * 3. 新旧混搭锚点穿透保留与一键清空（同步清空待试挂架新款）；
 * 4. 互补弧线环绕数学与 12°–15° 背景视差连续性；
 * 5. 单杆物理惯性摆角限幅、30% 屏宽边界过冲阈值与可见裁剪。
 */
class SpatialGalleryCoreTest {

    @Test
    fun `focus mode interlocks during active orbit transition and isolates gesture ownership`() {
        val initial = SpatialGalleryState()
        assertEquals(StageFocusMode.MANNEQUIN_FRONT, initial.focusMode)
        assertEquals("切离人台后默认先进入核心招牌「我的衣架」", RackContextMode.MY_WARDROBE_AI, initial.rackMode)
        assertEquals(MyRackViewMode.RACK_RAIL, initial.myRackViewMode)
        assertEquals(PhysicalRailSource.MY_WARDROBE, initial.physicalRailSource)
        assertEquals(GestureOwner.TURNTABLE_3D, SpatialGalleryReducer.gestureOwnerFor(initial))

        // 发起切到衣架 -> 进入过渡锁定期，手势被锁定，拒绝重复触发
        val orbiting = SpatialGalleryReducer.requestFocusMode(initial, StageFocusMode.RACK_FRONT)
        assertEquals(StageFocusMode.RACK_FRONT, orbiting.focusMode)
        assertTrue(orbiting.isOrbitTransitioning)
        assertEquals(GestureOwner.LOCKED_TRANSITION, SpatialGalleryReducer.gestureOwnerFor(orbiting))

        // 过渡期内默认互锁不响应二次切回
        val blocked = SpatialGalleryReducer.requestFocusMode(orbiting, StageFocusMode.MANNEQUIN_FRONT)
        assertEquals(StageFocusMode.RACK_FRONT, blocked.focusMode)
        assertTrue(blocked.isOrbitTransitioning)

        // 落位后解锁，默认在「我的衣架 · 实体挂衣杆」，手势所有权归属衣架横杆
        val settledRack = SpatialGalleryReducer.onOrbitSettled(orbiting)
        assertFalse(settledRack.isOrbitTransitioning)
        assertEquals(1f, settledRack.orbitProgress, 1e-4f)
        assertTrue(settledRack.isShowingPhysicalRail)
        assertEquals(GestureOwner.RACK_RAIL, SpatialGalleryReducer.gestureOwnerFor(settledRack))

        // 切到「⊞ 宫格」视图 -> 手势所有权切为 GARMENT_GRID，与木杆横滑隔离
        val myGrid = SpatialGalleryReducer.toggleMyRackViewMode(settledRack)
        assertEquals(MyRackViewMode.GRID, myGrid.myRackViewMode)
        assertFalse(myGrid.isShowingPhysicalRail)
        assertEquals(GestureOwner.GARMENT_GRID, SpatialGalleryReducer.gestureOwnerFor(myGrid))

        // 切到「逛新衣」网购双列宫格流 -> 手势所有权同为 GARMENT_GRID
        val shopGrid = SpatialGalleryReducer.switchRackMode(myGrid, RackContextMode.SHOP_NEW)
        assertEquals(RackContextMode.SHOP_NEW, shopGrid.rackMode)
        assertEquals(GestureOwner.GARMENT_GRID, SpatialGalleryReducer.gestureOwnerFor(shopGrid))

        // 再次切回人台并落位
        val backToMannequin = SpatialGalleryReducer.onOrbitSettled(
            SpatialGalleryReducer.toggleFocusMode(shopGrid)
        )
        assertEquals(StageFocusMode.MANNEQUIN_FRONT, backToMannequin.focusMode)
        assertEquals(0f, backToMannequin.orbitProgress, 1e-4f)
        assertEquals(GestureOwner.TURNTABLE_3D, SpatialGalleryReducer.gestureOwnerFor(backToMannequin))
    }

    @Test
    fun `my rack dual view, internal rail dual mode, and hang-to-rack state transitions work cleanly`() {
        var state = SpatialGalleryState(
            focusMode = StageFocusMode.RACK_FRONT,
            rackMode = RackContextMode.SHOP_NEW
        )

        // 从「逛新衣」宫格挂两件新款进衣架
        state = SpatialGalleryReducer.hangShopItemToRack(state, "outer-002")
        state = SpatialGalleryReducer.hangShopItemToRack(state, "top-002")
        assertTrue(state.hasHungShopGarments)
        assertEquals(setOf("outer-002", "top-002"), state.hungToRackShopIds)
        assertEquals(2, state.totalPendingNewCount)

        // 切到「我的衣架」默认核心实体衣架态，保留挂进来的待试新款
        state = SpatialGalleryReducer.switchRackMode(state, RackContextMode.MY_WARDROBE_AI)
        assertEquals(MyRackViewMode.RACK_RAIL, state.myRackViewMode)
        assertEquals(PhysicalRailSource.MY_WARDROBE, state.physicalRailSource)
        assertEquals(setOf("outer-002", "top-002"), state.hungToRackShopIds)

        // 在木杆上右滑过 30% 过冲切入「待试新款 & AI 推荐杆」
        state = SpatialGalleryReducer.updateRackFocusedIndex(state, 2)
        state = SpatialGalleryReducer.togglePhysicalRailSource(state)
        assertEquals(PhysicalRailSource.PENDING_NEW_AND_AI, state.physicalRailSource)
        assertEquals(0, state.rackFocusedIndex)
        assertFalse(state.isBackFace)

        // 点右上角「⊞ 宫格」切入双列宫格总览，再点「⌒ 衣架」切回实体衣架，不丢挂架数据
        state = SpatialGalleryReducer.toggleMyRackViewMode(state)
        assertEquals(MyRackViewMode.GRID, state.myRackViewMode)
        assertEquals(setOf("outer-002", "top-002"), state.hungToRackShopIds)

        state = SpatialGalleryReducer.toggleMyRackViewMode(state)
        assertEquals(MyRackViewMode.RACK_RAIL, state.myRackViewMode)

        // 一键清空待试新款：同时清空挂架列表并将杆轨恢复至「我的旧衣杆」
        val cleared = SpatialGalleryReducer.clearPinnedShopGarments(state)
        assertFalse(cleared.state.hasHungShopGarments)
        assertEquals(0, cleared.state.totalPendingNewCount)
        assertEquals(setOf("outer-002", "top-002"), cleared.clearedHungIds)
        assertEquals(PhysicalRailSource.MY_WARDROBE, cleared.state.physicalRailSource)
    }

    @Test
    fun `pinned shop garments persist across rack mode switch and support cross-slot mix and clear`() {
        var state = SpatialGalleryState(
            focusMode = StageFocusMode.RACK_FRONT,
            rackMode = RackContextMode.SHOP_NEW
        )
        // 买衣态试穿外套与内搭两件商城新款
        state = SpatialGalleryReducer.pinShopGarment(state, slot = "outerwear", assetId = "outer-002")
        state = SpatialGalleryReducer.pinShopGarment(state, slot = "inner_top", assetId = "top-002")
        assertTrue(state.hasPinnedShopGarments)
        assertEquals(setOf("outer-002", "top-002"), state.pinnedShopGarmentIds)

        // 切入「我的衣架」：两件新款锚点完整保留穿透
        state = SpatialGalleryReducer.switchRackMode(state, RackContextMode.MY_WARDROBE_AI)
        assertEquals(RackContextMode.MY_WARDROBE_AI, state.rackMode)
        assertEquals(setOf("outer-002", "top-002"), state.pinnedShopGarmentIds)
        assertEquals(0, state.rackFocusedIndex)

        // 在旧衣态换上自己的下装（bottom）：不影响外套与内搭的新款锚点
        state = SpatialGalleryReducer.applyWardrobeGarment(state, slot = "bottom")
        assertEquals(setOf("outer-002", "top-002"), state.pinnedShopGarmentIds)

        // 在旧衣态换上自己的内搭（inner_top）：仅解除内搭锚点，保留外套新款继续新旧混搭
        state = SpatialGalleryReducer.applyWardrobeGarment(state, slot = "inner_top")
        assertEquals(setOf("outer-002"), state.pinnedShopGarmentIds)
        assertEquals(mapOf("outerwear" to "outer-002"), state.pinnedShopSlotToAssetId)

        // 一键清空新款：回归纯自家旧衣并准确返回需还原的槽位
        val cleared = SpatialGalleryReducer.clearPinnedShopGarments(state)
        assertFalse(cleared.state.hasPinnedShopGarments)
        assertTrue(cleared.state.pinnedShopGarmentIds.isEmpty())
        assertEquals(setOf("outerwear"), cleared.clearedSlots)
        assertEquals(setOf("outer-002"), cleared.clearedAssetIds)
    }

    @Test
    fun `orbital swap math produces complementary arcs, deep background contrast, and 3D orbit params`() {
        val f0 = OrbitalSwapMath.computeFrame(0f)
        assertEquals(0f, f0.mannequin.offsetXFraction, 1e-4f)
        assertEquals(1.0f, f0.mannequin.scale, 1e-4f)
        assertEquals(0f, f0.mannequin.blurDp, 1e-4f)
        assertEquals(OrbitalSwapMath.LAYER_FOREGROUND_Z, f0.mannequin.zIndex, 1e-4f)
        assertEquals(OrbitalSwapMath.LAYER_BACKGROUND_Z, f0.rack.zIndex, 1e-4f)
        assertEquals(OrbitalSwapMath.RACK_BG_SCALE, f0.rack.scale, 1e-4f)
        assertTrue(f0.rack.blurDp > 4f)
        assertEquals(0f, f0.roomParallaxOffset, 1e-4f)
        assertEquals(0f, f0.mannequinOrbitYawDeg, 1e-4f)
        assertEquals(1.0f, f0.cameraDistanceScale, 1e-4f)

        val fMid = OrbitalSwapMath.computeFrame(0.5f)
        assertTrue(
            "Expected rack to swing right of mannequin at mid-orbit: rackX=${fMid.rack.offsetXFraction}, manX=${fMid.mannequin.offsetXFraction}",
            fMid.rack.offsetXFraction > fMid.mannequin.offsetXFraction + 0.15f
        )

        val f1 = OrbitalSwapMath.computeFrame(1f)
        assertEquals(0f, f1.rack.offsetXFraction, 1e-4f)
        assertEquals(1.0f, f1.rack.scale, 1e-4f)
        assertEquals(0f, f1.rack.blurDp, 1e-4f)
        assertEquals(OrbitalSwapMath.LAYER_FOREGROUND_Z, f1.rack.zIndex, 1e-4f)
        assertEquals(OrbitalSwapMath.LAYER_BACKGROUND_Z, f1.mannequin.zIndex, 1e-4f)
        assertEquals(OrbitalSwapMath.MANNEQUIN_BG_SCALE, f1.mannequin.scale, 1e-4f)
        assertEquals(13.0f, f1.mannequin.blurDp, 1e-4f)
        assertEquals(0.68f, f1.mannequin.alpha, 1e-4f)
        assertEquals(-20.0f, f1.mannequinOrbitYawDeg, 1e-4f)
        assertEquals(1.18f, f1.cameraDistanceScale, 1e-4f)
        assertEquals(0.16f, f1.backgroundMistAlpha, 1e-4f)
        assertEquals(OrbitalSwapMath.MAX_ROOM_PARALLAX_OFFSET, f1.roomParallaxOffset, 1e-4f)
    }

    @Test
    fun `rack inertia physics clamps tilt within plus minus 6 deg and enforces 30 percent overshoot switch`() {
        assertEquals(0f, RackInertiaPhysics.velocityToTiltDeg(0f), 1e-4f)
        val fastRight = RackInertiaPhysics.velocityToTiltDeg(9000f)
        val fastLeft = RackInertiaPhysics.velocityToTiltDeg(-9000f)
        assertTrue(fastRight in 5.8f..6.0f)
        assertTrue(fastLeft in -6.0f..-5.8f)
        assertEquals(-fastLeft, fastRight, 1e-4f)

        val viewportW = 1000f
        val under = RackInertiaPhysics.evaluateBoundaryPull(
            rawPullPx = 295f,
            viewportWidthPx = viewportW,
            wasArmed = false
        )
        assertFalse(under.thresholdArmed)
        assertFalse(under.justCrossedThreshold)
        assertTrue(under.dampedPullPx in 1f..under.rawPullPx)
        assertEquals(OvershootReleaseAction.SPRING_BACK, RackInertiaPhysics.evaluateReleaseAction(under))

        val crossed = RackInertiaPhysics.evaluateBoundaryPull(
            rawPullPx = 305f,
            viewportWidthPx = viewportW,
            wasArmed = false
        )
        assertTrue(crossed.thresholdArmed)
        assertTrue(crossed.justCrossedThreshold)
        assertEquals(OvershootReleaseAction.TRIGGER_MODE_SWITCH, RackInertiaPhysics.evaluateReleaseAction(crossed))

        val held = RackInertiaPhysics.evaluateBoundaryPull(
            rawPullPx = 360f,
            viewportWidthPx = viewportW,
            wasArmed = true
        )
        assertTrue(held.thresholdArmed)
        assertFalse(held.justCrossedThreshold)

        assertTrue(RackInertiaPhysics.isSlotVisibleOnRail(slotIndex = 3, centeredFloatIndex = 3.0f))
        assertTrue(RackInertiaPhysics.isSlotVisibleOnRail(slotIndex = 5, centeredFloatIndex = 3.0f))
        assertFalse(RackInertiaPhysics.isSlotVisibleOnRail(slotIndex = 6, centeredFloatIndex = 3.0f))
        assertFalse(RackInertiaPhysics.isSlotVisibleOnRail(slotIndex = 0, centeredFloatIndex = 3.0f))
        assertTrue(abs(RackInertiaPhysics.dampedOverscrollPx(0f, viewportW)) < 1e-4f)
    }
}
