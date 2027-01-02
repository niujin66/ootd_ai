package com.ootd.ai.ui.spatial

import com.ootd.ai.ui.TurntableCameraManipulator
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs

/**
 * 环绕切换深度景深反差与真 3D 机位参数单元测试：
 * 1. 验证人台退至后景的深度缩放（0.48f）、13.0dp 高斯虚化、0.68f 透明度、16% 空气透视薄雾、避让坐标 (-0.30, -0.14)；
 * 2. 验证衣架待命态缩放（0.56f）与严格分层（前景 z=3f > 雾层 z=2f > 后景 z=1f）；
 * 3. 验证真 3D 环绕偏航角（0f -> -20f）与机位拉远倍率（1.0f -> 1.18f）平滑插值；
 * 4. 验证 TurntableCameraManipulator 外部注入偏航与拉远倍率绝不篡改用户自身旋转角与双指缩放习惯。
 */
class OrbitalSwapMathTest {

    @Test
    fun `mannequin front frame keeps sharp foreground z=3 and standby rack at 0_56x z=1`() {
        val f0 = OrbitalSwapMath.computeFrame(0f)

        assertEquals(0f, f0.mannequin.offsetXFraction, 1e-4f)
        assertEquals(0f, f0.mannequin.offsetYFraction, 1e-4f)
        assertEquals(1.0f, f0.mannequin.scale, 1e-4f)
        assertEquals(0f, f0.mannequin.blurDp, 1e-4f)
        assertEquals(1.0f, f0.mannequin.alpha, 1e-4f)
        assertEquals(OrbitalSwapMath.LAYER_FOREGROUND_Z, f0.mannequin.zIndex, 1e-4f)

        assertEquals(OrbitalSwapMath.RACK_BG_SCALE, f0.rack.scale, 1e-4f)
        assertEquals(0.56f, f0.rack.scale, 1e-4f)
        assertEquals(OrbitalSwapMath.LAYER_BACKGROUND_Z, f0.rack.zIndex, 1e-4f)

        assertEquals(0f, f0.mannequinOrbitYawDeg, 1e-4f)
        assertEquals(1.0f, f0.cameraDistanceScale, 1e-4f)
        assertEquals(0f, f0.backgroundMistAlpha, 1e-4f)
        assertEquals(0f, f0.roomParallaxOffset, 1e-4f)
    }

    @Test
    fun `rack front frame pushes mannequin strictly to deep blurred background with 3D orbit yaw and pull-back`() {
        val f1 = OrbitalSwapMath.computeFrame(1f)

        // 衣架严格前景 zIndex=3f，完全压过人台后景 zIndex=1f
        assertEquals(0f, f1.rack.offsetXFraction, 1e-4f)
        assertEquals(0f, f1.rack.offsetYFraction, 1e-4f)
        assertEquals(1.0f, f1.rack.scale, 1e-4f)
        assertEquals(0f, f1.rack.blurDp, 1e-4f)
        assertEquals(1.0f, f1.rack.alpha, 1e-4f)
        assertEquals(3f, f1.rack.zIndex, 1e-4f)

        // 人台严格退深至左上视觉空白区，且带有真实 13dp 散景、0.68 透明度与 16% 空气透视薄雾
        assertEquals(0.48f, f1.mannequin.scale, 1e-4f)
        assertEquals(-0.30f, f1.mannequin.offsetXFraction, 1e-4f)
        assertEquals(-0.14f, f1.mannequin.offsetYFraction, 1e-4f)
        assertEquals(13.0f, f1.mannequin.blurDp, 1e-4f)
        assertEquals(0.68f, f1.mannequin.alpha, 1e-4f)
        assertEquals(1f, f1.mannequin.zIndex, 1e-4f)
        assertTrue(f1.rack.zIndex > OrbitalSwapMath.LAYER_MIST_VEIL_Z)
        assertTrue(OrbitalSwapMath.LAYER_MIST_VEIL_Z > f1.mannequin.zIndex)

        assertEquals(-20.0f, f1.mannequinOrbitYawDeg, 1e-4f)
        assertEquals(1.18f, f1.cameraDistanceScale, 1e-4f)
        assertEquals(0.16f, f1.backgroundMistAlpha, 1e-4f)
        assertEquals(OrbitalSwapMath.MAX_ROOM_PARALLAX_OFFSET, f1.roomParallaxOffset, 1e-4f)
    }

    @Test
    fun `mid-orbit smoothly interpolates 3D yaw, camera pull-back, mist, and horizontal separation`() {
        val fHalf = OrbitalSwapMath.computeFrame(0.5f)
        assertEquals(-10.0f, fHalf.mannequinOrbitYawDeg, 1e-4f)
        assertEquals(1.09f, fHalf.cameraDistanceScale, 1e-4f)
        assertEquals(0.08f, fHalf.backgroundMistAlpha, 1e-4f)
        assertTrue(
            "Rack must clear mannequin horizontally at mid-orbit",
            fHalf.rack.offsetXFraction > fHalf.mannequin.offsetXFraction + 0.15f
        )

        // 越界输入被安全裁剪
        val under = OrbitalSwapMath.computeFrame(-0.5f)
        val over = OrbitalSwapMath.computeFrame(1.8f)
        assertEquals(OrbitalSwapMath.computeFrame(0f), under)
        assertEquals(OrbitalSwapMath.computeFrame(1f), over)
    }

    @Test
    fun `turntable manipulator layers external orbital yaw and distance without altering user yaw or zoom`() {
        var appliedYaw = -999f
        val manipulator = TurntableCameraManipulator(
            onYawApplied = { appliedYaw = it }
        )

        // 模拟用户先手动转了角度并双击放大
        manipulator.grabBegin(500, 500, strafe = false)
        manipulator.grabUpdate(680, 500)
        manipulator.grabEnd()
        manipulator.doubleTapZoom(500, 500, zoomIn = true)

        val userYawBefore = manipulator.yawDeg
        val userZoomBefore = manipulator.userZoomFactor
        val baseMatrixBefore = manipulator.getTransform()

        // 外部环绕动画注入 -20° 偏航与 1.18x 拉远
        manipulator.orbitalYawOffsetDeg = OrbitalSwapMath.MANNEQUIN_BG_ORBIT_YAW_DEG
        manipulator.orbitalDistanceMultiplier = OrbitalSwapMath.MANNEQUIN_BG_CAMERA_DIST_SCALE

        // 用户自身角度与缩放状态纹丝不动
        assertEquals(userYawBefore, manipulator.yawDeg, 1e-4f)
        assertEquals(userZoomBefore, manipulator.userZoomFactor, 1e-4f)

        // 合成渲染偏航角精准叠加了 -20° 且触发了回调
        val expectedEffective = ((userYawBefore - 20f) % 360f + 360f) % 360f
        assertEquals(expectedEffective, manipulator.effectiveYawDeg, 1e-4f)
        assertEquals(expectedEffective, appliedYaw, 1e-4f)

        // 机位矩阵随 1.18x 拉远产生真实 3D 距离变化
        val pulledBackMatrix = manipulator.getTransform()
        assertTrue(
            "Camera Z translation must pull back when orbitalDistanceMultiplier=1.18",
            abs(pulledBackMatrix.position.z - baseMatrixBefore.position.z) > 0.2f
        )

        // 环绕回到前景（归零）后完美恢复到用户原有视角矩阵
        manipulator.orbitalYawOffsetDeg = 0f
        manipulator.orbitalDistanceMultiplier = 1.0f
        assertEquals(userYawBefore, manipulator.effectiveYawDeg, 1e-4f)
        assertEquals(baseMatrixBefore.position.z, manipulator.getTransform().position.z, 1e-3f)
    }

    @Test
    fun `turntable interactionLocked freezes rotation, pinch zoom, double tap, and auto rotate during compare`() {
        val manipulator = TurntableCameraManipulator()
        manipulator.autoRotateEnabled = true
        manipulator.grabBegin(500, 500, strafe = false)
        manipulator.grabUpdate(620, 540)
        manipulator.grabEnd()

        val frozenYaw = manipulator.yawDeg
        val frozenPitch = manipulator.pitchDeg
        val frozenZoom = manipulator.userZoomFactor

        // 进入对比态：锁定相机交互
        manipulator.interactionLocked = true
        assertTrue(!manipulator.isFrameActive)

        manipulator.grabBegin(500, 500, strafe = false)
        manipulator.grabUpdate(800, 700)
        manipulator.grabEnd()
        manipulator.scrollBegin(500, 500, 200f)
        manipulator.scrollUpdate(500, 500, 200f, 320f)
        manipulator.scrollEnd()
        manipulator.doubleTapZoom(500, 500, zoomIn = true)
        manipulator.update(0.05f)

        assertEquals(frozenYaw, manipulator.yawDeg, 1e-4f)
        assertEquals(frozenPitch, manipulator.pitchDeg, 1e-4f)
        assertEquals(frozenZoom, manipulator.userZoomFactor, 1e-4f)

        // 退出对比态解锁后恢复正常交互
        manipulator.interactionLocked = false
        manipulator.doubleTapZoom(500, 500, zoomIn = true)
        assertTrue(manipulator.userZoomFactor < frozenZoom)
    }
}
