package com.ootd.ai.ui.spatial

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.sin

/**
 * 窗外陀螺仪视差三层纵深倍率（严格按建筑空间透视分级）：
 * - [FRAME]：建筑窗框与前景玻璃附着层（±3dp）；
 * - [MIDGROUND]：中景天气元素（雨幕、飘雪中层、气流风丝、中景云、树枝，±8dp）；
 * - [BACKGROUND]：远景天空、太阳/银月、高空云层与城市天际线（±14dp）。
 */
enum class WindowParallaxLayer(val maxShiftDp: Float) {
    FRAME(3f),
    MIDGROUND(8f),
    BACKGROUND(14f)
}

/** 归一化陀螺仪视差输出，`tiltX / tiltY ∈ [-1f, 1f]`。 */
data class WindowParallaxOffset(
    val tiltX: Float = 0f,
    val tiltY: Float = 0f
) {
    fun shiftDpX(layer: WindowParallaxLayer): Float = tiltX * layer.maxShiftDp
    fun shiftDpY(layer: WindowParallaxLayer): Float = tiltY * layer.maxShiftDp
}

/**
 * 手机陀螺仪窗外视差低通滤波与限幅器（纯 Kotlin，零 Android 依赖，便于 JVM 单测）：
 * - 首次采样自动记录自然握持基准角（`baselineRollRad` / `baselinePitchRad`），避免竖屏握持倾角直接打满极限；
 * - 对相对倾角施加角度环绕归一化、微死区去抖、`[-maxTiltRad, maxTiltRad]` 限幅与一阶指数低通滤波；
 * - 保证输出恒在 `[-1f, 1f]` 区间，轻微倾斜手机即呈现丝滑的室内向外望空间纵深。
 */
class WindowGyroParallaxFilter(
    private val smoothingAlpha: Float = 0.14f,
    private val maxTiltRad: Float = 0.34f,
    private val deadzoneRad: Float = 0.004f
) {
    private var hasBaseline = false
    private var baselineRollRad = 0f
    private var baselinePitchRad = 0f

    var currentX: Float = 0f
        private set
    var currentY: Float = 0f
        private set

    fun reset() {
        hasBaseline = false
        baselineRollRad = 0f
        baselinePitchRad = 0f
        currentX = 0f
        currentY = 0f
    }

    /** 喂入绝对姿态角（弧度），首次调用自动锁存当前握持姿态作为中立零点。 */
    fun updateFromAbsoluteOrientation(rollRad: Float, pitchRad: Float): WindowParallaxOffset {
        if (!hasBaseline) {
            baselineRollRad = rollRad
            baselinePitchRad = pitchRad
            hasBaseline = true
            return WindowParallaxOffset(currentX, currentY)
        }
        val dRoll = wrapAngleRad(rollRad - baselineRollRad)
        val dPitch = wrapAngleRad(pitchRad - baselinePitchRad)
        return updateFromRelativeAngles(dRoll, dPitch)
    }

    /** 喂入相对中立姿态的偏转弧度，执行死区、限幅与一阶低通平滑。 */
    fun updateFromRelativeAngles(deltaRollRad: Float, deltaPitchRad: Float): WindowParallaxOffset {
        val cleanRoll = if (abs(deltaRollRad) < deadzoneRad) 0f else deltaRollRad
        val cleanPitch = if (abs(deltaPitchRad) < deadzoneRad) 0f else deltaPitchRad
        val safeMax = maxTiltRad.coerceAtLeast(0.05f)
        val targetX = (cleanRoll / safeMax).coerceIn(-1f, 1f)
        val targetY = (cleanPitch / safeMax).coerceIn(-1f, 1f)
        val a = smoothingAlpha.coerceIn(0.02f, 1f)
        currentX = (currentX + (targetX - currentX) * a).coerceIn(-1f, 1f)
        currentY = (currentY + (targetY - currentY) * a).coerceIn(-1f, 1f)
        return WindowParallaxOffset(currentX, currentY)
    }

    /** 关闭传感器或离场时向 `(0, 0)` 平滑衰减归零。 */
    fun decayTowardZero(factor: Float = 0.16f): WindowParallaxOffset {
        val k = factor.coerceIn(0.02f, 1f)
        currentX *= (1f - k)
        currentY *= (1f - k)
        if (abs(currentX) < 0.002f) currentX = 0f
        if (abs(currentY) < 0.002f) currentY = 0f
        return WindowParallaxOffset(currentX, currentY)
    }

    companion object {
        fun wrapAngleRad(angleRad: Float): Float {
            var a = angleRad
            val twoPi = (2.0 * PI).toFloat()
            val pi = PI.toFloat()
            while (a > pi) a -= twoPi
            while (a < -pi) a += twoPi
            return a
        }
    }
}

/**
 * 落地窗玻璃表面液态雨珠物理模拟（纯 Kotlin、零 GC 固定原始数组，供 API 33+ AGSL 折射着色器与 API 24–32 Canvas 共用）：
 * - 共 18 颗液态雨珠：
 *   - 索引 `0..6`（7 颗滑落雨珠）：按真实表面张力循环执行 **蓄力停顿（STICK）→ 加速滑落一段（SLIP）→ 融合微珠微涨（MERGE）→ 短暂停顿（PAUSE）**，并留下细长湿润折射水痕；
 *   - 索引 `7..17`（11 颗静止微挂珠）：附着于玻璃表面，被滑落雨珠擦过吸收后缓慢重新凝结恢复。
 * - 所有坐标均为窗面归一化坐标：`x ∈ [0, 1]`、`y ∈ [0, 1]`、`radius` 为相对窗宽比例。
 */
class RaindropFieldSimulation {

    companion object {
        const val RUNNER_COUNT = 7
        const val STATIC_COUNT = 11
        const val TOTAL_DROPS = RUNNER_COUNT + STATIC_COUNT

        const val PHASE_STATIC = 0
        const val PHASE_STICK = 1
        const val PHASE_SLIP = 2
        const val PHASE_PAUSE = 3

        // 7 颗滑落雨珠初始固定配置（零 GC 只读表）
        private val RUNNER_INIT_X = floatArrayOf(0.14f, 0.27f, 0.41f, 0.56f, 0.69f, 0.81f, 0.91f)
        private val RUNNER_INIT_Y = floatArrayOf(0.08f, 0.34f, 0.18f, 0.52f, 0.26f, 0.64f, 0.12f)
        private val RUNNER_BASE_R = floatArrayOf(0.025f, 0.029f, 0.023f, 0.031f, 0.026f, 0.028f, 0.024f)
        private val RUNNER_STICK_DUR = floatArrayOf(0.85f, 1.15f, 0.75f, 1.05f, 0.92f, 1.22f, 0.88f)
        private val RUNNER_SLIP_DUR = floatArrayOf(0.95f, 1.10f, 0.85f, 1.18f, 0.98f, 1.06f, 0.90f)
        private val RUNNER_PAUSE_DUR = floatArrayOf(0.55f, 0.72f, 0.48f, 0.66f, 0.58f, 0.74f, 0.52f)
        private val RUNNER_SEED = floatArrayOf(0.7f, 1.9f, 3.1f, 4.4f, 5.6f, 2.5f, 3.9f)

        // 11 颗静止微挂珠初始固定配置
        private val STATIC_X = floatArrayOf(
            0.13f, 0.21f, 0.28f, 0.36f, 0.42f, 0.51f,
            0.57f, 0.68f, 0.75f, 0.82f, 0.90f
        )
        private val STATIC_Y = floatArrayOf(
            0.29f, 0.72f, 0.58f, 0.21f, 0.46f, 0.79f,
            0.35f, 0.52f, 0.19f, 0.44f, 0.63f
        )
        private val STATIC_BASE_R = floatArrayOf(
            0.014f, 0.016f, 0.015f, 0.013f, 0.017f, 0.015f,
            0.016f, 0.014f, 0.013f, 0.017f, 0.015f
        )
    }

    val dropX = FloatArray(TOTAL_DROPS)
    val dropY = FloatArray(TOTAL_DROPS)
    val dropRadius = FloatArray(TOTAL_DROPS)
    val dropStretch = FloatArray(TOTAL_DROPS)
    val dropPhase = IntArray(TOTAL_DROPS)

    // 7 颗滑落雨珠专属动力学状态
    val runnerBaseX = FloatArray(RUNNER_COUNT)
    val runnerVelY = FloatArray(RUNNER_COUNT)
    val runnerPhaseTimer = FloatArray(RUNNER_COUNT)
    val runnerMergeBoost = FloatArray(RUNNER_COUNT)
    val trailTailY = FloatArray(RUNNER_COUNT)
    val trailAlpha = FloatArray(RUNNER_COUNT)
    private val runnerCycleCount = IntArray(RUNNER_COUNT)

    // 11 颗静止微挂珠的凝结恢复进度 [0.22..1.0]（被吸收时骤缩并缓慢重凝）
    val staticCondense = FloatArray(STATIC_COUNT)

    // 供 AGSL RuntimeShader 直接消费的预分配 Uniform 缓冲（0 帧内分配）
    val dropsUniformBuffer = FloatArray(TOTAL_DROPS * 4)
    val trailsUniformBuffer = FloatArray(RUNNER_COUNT * 4)

    var mergeEventsCount: Int = 0
        private set

    init {
        reset()
    }

    fun reset() {
        mergeEventsCount = 0
        for (i in 0 until RUNNER_COUNT) {
            runnerBaseX[i] = RUNNER_INIT_X[i]
            dropX[i] = RUNNER_INIT_X[i]
            dropY[i] = RUNNER_INIT_Y[i]
            dropRadius[i] = RUNNER_BASE_R[i]
            dropStretch[i] = 1.12f
            dropPhase[i] = when (i % 3) {
                0 -> PHASE_STICK
                1 -> PHASE_SLIP
                else -> PHASE_PAUSE
            }
            runnerVelY[i] = if (dropPhase[i] == PHASE_SLIP) 0.08f else 0f
            runnerPhaseTimer[i] = (i * 0.21f) % 0.65f
            runnerMergeBoost[i] = 0f
            trailTailY[i] = (dropY[i] - 0.04f).coerceAtLeast(0f)
            trailAlpha[i] = if (dropPhase[i] == PHASE_SLIP) 0.55f else 0.18f
            runnerCycleCount[i] = 0
        }
        for (j in 0 until STATIC_COUNT) {
            val idx = RUNNER_COUNT + j
            dropX[idx] = STATIC_X[j]
            dropY[idx] = STATIC_Y[j]
            dropRadius[idx] = STATIC_BASE_R[j]
            dropStretch[idx] = 1.05f
            dropPhase[idx] = PHASE_STATIC
            staticCondense[j] = 1.0f
        }
        packUniformBuffers()
    }

    /** 推进一帧雨珠表面张力滑落与融合微珠模拟（零分配）。 */
    fun step(dtSecRaw: Float) {
        val dt = dtSecRaw.coerceIn(0f, 0.05f)
        if (dt <= 0f) return

        // 1. 静止微挂珠缓慢重新凝结恢复
        for (j in 0 until STATIC_COUNT) {
            val idx = RUNNER_COUNT + j
            if (staticCondense[j] < 1.0f) {
                staticCondense[j] = (staticCondense[j] + dt * 0.11f).coerceAtMost(1.0f)
            }
            dropRadius[idx] = STATIC_BASE_R[j] * staticCondense[j]
            dropStretch[idx] = 1.04f + 0.05f * staticCondense[j]
        }

        // 2. 7 颗滑落雨珠按表面张力 STICK -> SLIP -> PAUSE 节奏下滑
        for (i in 0 until RUNNER_COUNT) {
            runnerPhaseTimer[i] += dt
            val baseR = RUNNER_BASE_R[i]

            when (dropPhase[i]) {
                PHASE_STICK -> {
                    // 蓄力停顿：收集薄雾缓慢微胀，等待重力突破玻璃表面张力
                    val dur = RUNNER_STICK_DUR[i]
                    val u = (runnerPhaseTimer[i] / dur).coerceIn(0f, 1f)
                    runnerVelY[i] = 0f
                    dropRadius[i] = baseR * (0.94f + 0.14f * u) + runnerMergeBoost[i]
                    dropStretch[i] = 1.08f + 0.22f * u
                    trailAlpha[i] = (trailAlpha[i] - dt * 0.24f).coerceAtLeast(0f)
                    if (runnerPhaseTimer[i] >= dur) {
                        dropPhase[i] = PHASE_SLIP
                        runnerPhaseTimer[i] = 0f
                        runnerVelY[i] = 0.035f
                        trailTailY[i] = (dropY[i] - 0.015f).coerceAtLeast(0f)
                    }
                }

                PHASE_SLIP -> {
                    // 突破表面张力：先加速滑落一段，再受阻尼减速准备停顿
                    val dur = RUNNER_SLIP_DUR[i]
                    val u = (runnerPhaseTimer[i] / dur).coerceIn(0f, 1f)
                    val accel = if (u < 0.58f) 0.34f else -0.22f
                    val nextVel = (runnerVelY[i] + accel * dt).coerceIn(0.03f, 0.24f)
                    runnerVelY[i] = nextVel
                    val dy = nextVel * dt
                    dropY[i] += dy

                    // 真实玻璃滑落时的细微表面张力蜿蜒路径
                    val wobble = sin((dropY[i] * 17.5f + RUNNER_SEED[i]).toDouble()).toFloat() * 0.014f
                    dropX[i] = (runnerBaseX[i] + wobble).coerceIn(0.05f, 0.95f)

                    // 水痕尾端缓慢追赶收束
                    val maxTrailSpan = 0.19f
                    if (dropY[i] - trailTailY[i] > maxTrailSpan) {
                        trailTailY[i] = dropY[i] - maxTrailSpan
                    } else {
                        trailTailY[i] += dy * 0.26f
                    }
                    trailAlpha[i] = (trailAlpha[i] + dt * 1.4f).coerceAtMost(0.76f)

                    // 检测是否擦过静止微挂珠并融合微涨
                    for (j in 0 until STATIC_COUNT) {
                        if (staticCondense[j] < 0.65f) continue
                        val sIdx = RUNNER_COUNT + j
                        val dx = dropX[i] - dropX[sIdx]
                        val distY = dropY[i] - dropY[sIdx]
                        val captureR = (dropRadius[i] + dropRadius[sIdx]) * 1.35f
                        if (abs(dx) <= captureR && abs(distY) <= captureR * 1.6f) {
                            staticCondense[j] = 0.20f
                            dropRadius[sIdx] = STATIC_BASE_R[j] * 0.20f
                            runnerMergeBoost[i] = (runnerMergeBoost[i] + 0.0055f).coerceAtMost(0.011f)
                            runnerVelY[i] = (runnerVelY[i] + 0.045f).coerceAtMost(0.26f)
                            mergeEventsCount++
                        }
                    }

                    // 融合微涨后随滑落铺水膜略微回落，保持真实体量
                    runnerMergeBoost[i] = (runnerMergeBoost[i] - dt * 0.0022f).coerceAtLeast(0f)
                    dropRadius[i] = baseR * 1.06f + runnerMergeBoost[i]
                    dropStretch[i] = (1.24f + nextVel * 1.15f).coerceIn(1.18f, 1.52f)

                    if (runnerPhaseTimer[i] >= dur) {
                        dropPhase[i] = PHASE_PAUSE
                        runnerPhaseTimer[i] = 0f
                        runnerVelY[i] = 0f
                    }
                }

                PHASE_PAUSE -> {
                    // 短暂停顿：表面张力重新钉住雨珠，水痕柔和淡出，随后重新蓄力滑落
                    val dur = RUNNER_PAUSE_DUR[i]
                    val u = (runnerPhaseTimer[i] / dur).coerceIn(0f, 1f)
                    runnerVelY[i] = 0f
                    dropStretch[i] = 1.24f - 0.14f * u
                    dropRadius[i] = baseR * 1.02f + runnerMergeBoost[i] * (1f - 0.3f * u)
                    trailTailY[i] = (trailTailY[i] + (dropY[i] - trailTailY[i]) * dt * 1.2f)
                    trailAlpha[i] = (trailAlpha[i] - dt * 0.42f).coerceAtLeast(0f)
                    if (runnerPhaseTimer[i] >= dur) {
                        dropPhase[i] = PHASE_STICK
                        runnerPhaseTimer[i] = 0f
                    }
                }
            }

            // 滑出玻璃下沿后于顶部平滑重新凝结
            if (dropY[i] > 1.08f) {
                runnerCycleCount[i]++
                val shift = ((runnerCycleCount[i] * 0.037f) % 0.09f) - 0.045f
                runnerBaseX[i] = (RUNNER_INIT_X[i] + shift).coerceIn(0.08f, 0.93f)
                dropX[i] = runnerBaseX[i]
                dropY[i] = 0.03f + ((i * 0.029f + runnerCycleCount[i] * 0.023f) % 0.14f)
                runnerMergeBoost[i] = 0f
                dropRadius[i] = baseR * 0.88f
                dropStretch[i] = 1.06f
                dropPhase[i] = PHASE_STICK
                runnerPhaseTimer[i] = 0f
                runnerVelY[i] = 0f
                trailTailY[i] = dropY[i]
                trailAlpha[i] = 0f
            }
        }

        packUniformBuffers()
    }

    private fun packUniformBuffers() {
        for (i in 0 until TOTAL_DROPS) {
            val base = i * 4
            dropsUniformBuffer[base] = dropX[i]
            dropsUniformBuffer[base + 1] = dropY[i]
            dropsUniformBuffer[base + 2] = dropRadius[i]
            dropsUniformBuffer[base + 3] = dropStretch[i]
        }
        for (i in 0 until RUNNER_COUNT) {
            val base = i * 4
            trailsUniformBuffer[base] = dropX[i]
            trailsUniformBuffer[base + 1] = dropY[i]
            trailsUniformBuffer[base + 2] = trailTailY[i]
            trailsUniformBuffer[base + 3] = trailAlpha[i]
        }
    }
}
