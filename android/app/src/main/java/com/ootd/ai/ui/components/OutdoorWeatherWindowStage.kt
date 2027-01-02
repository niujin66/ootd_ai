package com.ootd.ai.ui.components

import android.graphics.RenderEffect
import android.graphics.RuntimeShader
import android.os.Build
import androidx.annotation.RequiresApi
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.Stable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.asComposeRenderEffect
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.ootd.ai.ui.spatial.GoOutWeatherEngine
import com.ootd.ai.ui.spatial.RaindropFieldSimulation
import com.ootd.ai.ui.spatial.WeatherMood
import com.ootd.ai.ui.spatial.WindowParallaxLayer
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.roundToInt
import kotlin.math.sin

/**
 * 与 `LiquidGlass.kt` 同源的 AGSL 液态玻璃雨珠折射片元着色器（Android 13+ / API 33+）：
 * - 直接套在已绘制好的雨景窗面层上，驱动 18 颗液态雨珠（7 颗蓄力-滑落-融合-停顿珠 + 11 颗静止微挂珠）与 7 条细长湿润折射水痕；
 * - 基于重力水滴 SDF 计算凸透镜法线折射 `content.eval(fragCoord - dropNormal * refractStrength)`，让每颗水珠真实折射窗外雨云与天色；
 * - 严格保留水珠内部纯净零脏污，左上 1px 珍珠高光弧与肩部晶莹小亮点，右下微弱折射焦散边光与一丝极克制的焦散外沿色散；
 * - 水珠与水痕经过窗底薄冷雾时将其擦清，呈现真实雨珠滑过雾玻璃的立体通透反差。
 */
internal const val LIQUID_RAINDROP_GLASS_AGSL = """
    uniform shader content;
    uniform float2 size;
    uniform float intensity;
    uniform float mistBottom;
    uniform float4 uDrops[18];
    uniform float4 uTrails[7];

    half4 main(float2 fragCoord) {
        float2 safeSize = max(size, float2(4.0));
        float2 maxPos = safeSize - float2(0.5);
        float2 uv = fragCoord / safeSize;

        float mistBand = smoothstep(0.76, 1.0, uv.y) * mistBottom * intensity;
        float2 lightDir = float2(-0.7071, -0.7071);

        float2 totalRefract = float2(0.0);
        float dropCoverage = 0.0;
        float specHighlight = 0.0;
        float causticRim = 0.0;
        float meniscusShade = 0.0;
        float edgeDisp = 0.0;
        float2 edgeNormal = float2(0.0, 1.0);

        for (int t = 0; t < 7; t++) {
            float4 tr = uTrails[t];
            float tAlpha = tr.w * intensity;
            if (tAlpha > 0.01) {
                float tx = tr.x * safeSize.x;
                float headY = tr.y * safeSize.y;
                float tailY = tr.z * safeSize.y;
                float span = max(headY - tailY, 1.0);
                if (fragCoord.y >= tailY && fragCoord.y <= headY) {
                    float along = clamp((fragCoord.y - tailY) / span, 0.0, 1.0);
                    float halfW = mix(1.0, 2.5, along);
                    float dx = fragCoord.x - tx;
                    if (abs(dx) < halfW + 1.2) {
                        float nx = clamp(dx / max(halfW, 0.8), -1.0, 1.0);
                        float mask = (1.0 - smoothstep(halfW - 0.8, halfW + 0.8, abs(dx))) * along * tAlpha;
                        totalRefract += float2(-nx * 2.8, -0.8) * mask;
                        dropCoverage = max(dropCoverage, mask * 0.72);
                        specHighlight += max(0.0, -nx) * mask * 0.20;
                        causticRim += max(0.0, nx) * mask * 0.14;
                    }
                }
            }
        }

        for (int i = 0; i < 18; i++) {
            float4 d = uDrops[i];
            float radPx = d.z * safeSize.x;
            if (radPx > 1.2) {
                float2 centerPx = float2(d.x * safeSize.x, d.y * safeSize.y);
                float stretch = max(d.w, 1.0);
                float2 q = fragCoord - centerPx;
                if (abs(q.x) < radPx * 1.45 && abs(q.y) < radPx * stretch * 1.45) {
                    float yNorm = clamp(q.y / max(radPx * stretch, 1.0), -1.0, 1.0);
                    float taper = mix(1.0, 0.76 + 0.24 * smoothstep(-0.95, 0.45, yNorm), clamp((stretch - 1.0) * 1.7, 0.0, 1.0));
                    float2 p = float2(q.x / max(taper, 0.65), q.y / stretch);
                    float dist = length(p) - radPx;
                    float mask = (1.0 - smoothstep(-1.15, 1.15, dist)) * intensity;
                    if (mask > 0.005) {
                        float2 n = p / max(radPx, 1.0);
                        float r2 = clamp(dot(n, n), 0.0, 1.0);
                        float rLen = sqrt(r2);

                        float lensCurve = 0.65 + 0.85 * pow(max(rLen, 0.0001), 1.4);
                        float refractStrength = radPx * 1.38 * lensCurve;
                        totalRefract = mix(totalRefract, -n * refractStrength, mask);
                        dropCoverage = max(dropCoverage, mask);

                        float rimBand = smoothstep(0.66, 0.96, rLen) * (1.0 - smoothstep(0.95, 1.04, rLen));
                        float tlDot = clamp(dot(n, lightDir), 0.0, 1.0);
                        float tlArc = rimBand * pow(max(tlDot, 0.0001), 2.2) * 0.92;
                        float2 glPos = n - float2(-0.38, -0.40);
                        float glint = exp(-dot(glPos, glPos) * 26.0) * 0.78;
                        specHighlight = max(specHighlight, (tlArc + glint) * mask);

                        float brDot = clamp(dot(n, -lightDir), 0.0, 1.0);
                        float caustic = smoothstep(0.42, 0.94, rLen) * pow(max(brDot, 0.0001), 2.4) * 0.44;
                        causticRim = max(causticRim, caustic * mask);

                        float bottomRim = smoothstep(0.74, 1.0, rLen) * smoothstep(-0.1, 0.85, n.y) * 0.16;
                        meniscusShade = max(meniscusShade, bottomRim * mask);

                        float localDisp = rimBand * pow(max(brDot, 0.0001), 2.8) * mask;
                        if (localDisp > edgeDisp) {
                            edgeDisp = localDisp;
                            edgeNormal = n / max(rLen, 0.001);
                        }
                    }
                }
            }
        }

        float2 sampleUv = clamp(fragCoord + totalRefract, float2(0.5), maxPos);
        float3 col = content.eval(sampleUv).rgb;

        if (edgeDisp > 0.02) {
            float2 disp = edgeNormal * (1.25 * edgeDisp);
            float rCh = content.eval(clamp(sampleUv - disp, float2(0.5), maxPos)).r;
            float bCh = content.eval(clamp(sampleUv + disp, float2(0.5), maxPos)).b;
            col.r = mix(col.r, rCh, edgeDisp * 0.45);
            col.b = mix(col.b, bCh, edgeDisp * 0.45);
        }

        float effectiveMist = mistBand * (1.0 - dropCoverage * 0.85);
        col = mix(col, float3(0.90, 0.94, 0.97), effectiveMist * 0.24);

        col *= (1.0 - meniscusShade);
        col += float3(0.98, 0.99, 1.00) * specHighlight;
        col += float3(0.86, 0.95, 1.00) * causticRim;

        return half4(clamp(col, 0.0, 1.0), 1.0);
    }
"""

@RequiresApi(Build.VERSION_CODES.TIRAMISU)
private fun buildRaindropGlassRenderEffect(
    shader: RuntimeShader,
    widthPx: Float,
    heightPx: Float,
    intensity: Float,
    mistBottom: Float,
    dropsUniform: FloatArray,
    trailsUniform: FloatArray
): androidx.compose.ui.graphics.RenderEffect {
    shader.setFloatUniform("size", widthPx.coerceAtLeast(4f), heightPx.coerceAtLeast(4f))
    shader.setFloatUniform("intensity", intensity.coerceIn(0f, 1f))
    shader.setFloatUniform("mistBottom", mistBottom.coerceIn(0f, 1f))
    shader.setFloatUniform("uDrops", dropsUniform)
    shader.setFloatUniform("uTrails", trailsUniform)
    return RenderEffect.createRuntimeShaderEffect(shader, "content").asComposeRenderEffect()
}

/**
 * 共享室外窗景与室内气象氛围的同步状态载体（单份 600ms 切天气交叉溶变 + 单份 60fps 零重组时钟 + 单份雨珠物理场）：
 * - 保证落地窗（位于淡黄折页屏风之后，便于折页真实拉合遮挡玻璃）与室内光影联动层（位于折页屏风之前，让整房同吃昼夜光影）
 *   共享同一相位与交叉权重，零重复计算。
 */
@Stable
class OutdoorWeatherAtmosphereState internal constructor(
    internal val rainSim: RaindropFieldSimulation,
    initialMood: WeatherMood
) {
    var elapsedSec by mutableFloatStateOf(0f)
        internal set
    var frameTick by mutableIntStateOf(0)
        internal set
    var activeMood by mutableStateOf(initialMood)
        internal set
    var prevMood by mutableStateOf<WeatherMood?>(null)
        internal set
    var dissolveProgress by mutableFloatStateOf(1f)
        internal set

    fun weightOf(mood: WeatherMood): Float {
        val b = dissolveProgress.coerceIn(0f, 1f)
        val cur = if (activeMood == mood) b else 0f
        val old = if (prevMood == mood) (1f - b) else 0f
        return (cur + old).coerceIn(0f, 1f)
    }
}

@Composable
fun rememberOutdoorWeatherAtmosphereState(
    weatherMood: WeatherMood,
    retractProgress: Float,
    animateClock: Boolean
): OutdoorWeatherAtmosphereState {
    val state = remember { OutdoorWeatherAtmosphereState(RaindropFieldSimulation(), initialMood = weatherMood) }
    val dissolveAnim = remember { Animatable(1f) }
    val lifecycleOwner = LocalLifecycleOwner.current
    var isLifecycleResumed by remember(lifecycleOwner) {
        mutableStateOf(lifecycleOwner.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED))
    }

    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_RESUME -> isLifecycleResumed = true
                Lifecycle.Event.ON_PAUSE, Lifecycle.Event.ON_STOP -> isLifecycleResumed = false
                else -> Unit
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    // 600ms 切天气平滑交叉溶变（绝不生硬一帧跳色）
    LaunchedEffect(weatherMood) {
        if (weatherMood != state.activeMood) {
            state.prevMood = state.activeMood
            state.activeMood = weatherMood
            state.dissolveProgress = 0f
            dissolveAnim.snapTo(0f)
            dissolveAnim.animateTo(
                targetValue = 1f,
                animationSpec = tween(durationMillis = 600, easing = FastOutSlowInEasing)
            ) {
                state.dissolveProgress = value
            }
            state.dissolveProgress = 1f
            state.prevMood = null
        }
    }

    // 60fps 零重组驱动时钟：仅在「出门」开窗、前台可见且未切离时运行
    val shouldRunClock = animateClock && isLifecycleResumed && retractProgress > 0.015f
    LaunchedEffect(shouldRunClock) {
        if (!shouldRunClock) return@LaunchedEffect
        var lastNanos = withFrameNanos { it }
        while (true) {
            val now = withFrameNanos { it }
            val dt = ((now - lastNanos) / 1_000_000_000f).coerceIn(0f, 0.05f)
            lastNanos = now
            state.elapsedSec += dt
            if (state.weightOf(WeatherMood.RAINY) > 0.01f) {
                state.rainSim.step(dt)
            }
            state.frameTick++
        }
    }

    return state
}

/** 预分配只读固定参数数组（零帧内分配、零 GC 抖动）。 */
private object OutdoorWeatherSpecs {
    // 晴天两层薄云（xBase, yFrac, rxFrac, ryFrac, speedFracPerSec, alpha）
    val SUNNY_FAR_CLOUDS = floatArrayOf(
        0.16f, 0.20f, 0.34f, 0.065f, 0.011f, 0.38f,
        0.64f, 0.14f, 0.38f, 0.055f, 0.009f, 0.32f,
        0.95f, 0.27f, 0.30f, 0.050f, 0.013f, 0.30f
    )
    val SUNNY_MID_CLOUDS = floatArrayOf(
        0.25f, 0.33f, 0.28f, 0.060f, 0.022f, 0.44f,
        0.78f, 0.39f, 0.26f, 0.052f, 0.019f, 0.36f
    )
    // 晴天室内丁达尔光柱 14 粒微尘（xFrac, yFrac, radiusDp, driftSpeed, phase）
    val SUNNY_DUST_MOTES = floatArrayOf(
        0.16f, 0.22f, 1.3f, 0.016f, 0.4f,
        0.24f, 0.38f, 1.8f, 0.012f, 1.7f,
        0.31f, 0.19f, 1.1f, 0.019f, 2.9f,
        0.38f, 0.46f, 1.5f, 0.014f, 0.8f,
        0.44f, 0.29f, 1.9f, 0.011f, 3.6f,
        0.51f, 0.56f, 1.2f, 0.017f, 5.1f,
        0.57f, 0.34f, 1.6f, 0.013f, 2.2f,
        0.63f, 0.62f, 1.4f, 0.015f, 4.3f,
        0.29f, 0.64f, 1.2f, 0.018f, 1.1f,
        0.47f, 0.72f, 1.5f, 0.012f, 5.7f,
        0.69f, 0.45f, 1.3f, 0.016f, 0.2f,
        0.74f, 0.68f, 1.7f, 0.011f, 3.1f,
        0.35f, 0.52f, 1.1f, 0.020f, 4.9f,
        0.60f, 0.24f, 1.4f, 0.014f, 1.9f
    )
    // 晴天右下虚化阔叶树枝叶片簇（dxFrac, dyFrac, rxDp, ryDp, swayWeight）
    val SUNNY_LEAF_CLUSTERS = floatArrayOf(
        -0.06f, -0.05f, 24f, 12f, 0.6f,
        -0.14f, -0.10f, 20f, 10f, 0.9f,
        -0.21f, -0.16f, 17f, 8.5f, 1.15f,
        -0.09f, -0.17f, 22f, 11f, 1.0f,
        -0.17f, -0.24f, 15f, 7.5f, 1.35f,
        -0.04f, -0.12f, 18f, 9f, 0.75f
    )

    // 下雨两层倾斜雨幕（24 根远景细密 + 12 根近景快疏；每条存 xSeed, ySeed, speed, lenDp）
    val RAIN_FAR_CURTAIN = floatArrayOf(
        0.04f, 0.12f, 0.72f, 16f, 0.09f, 0.64f, 0.68f, 14f, 0.13f, 0.35f, 0.74f, 18f,
        0.18f, 0.82f, 0.66f, 15f, 0.22f, 0.19f, 0.76f, 17f, 0.27f, 0.51f, 0.70f, 14f,
        0.31f, 0.91f, 0.72f, 16f, 0.36f, 0.28f, 0.68f, 18f, 0.40f, 0.73f, 0.75f, 15f,
        0.45f, 0.07f, 0.69f, 17f, 0.49f, 0.44f, 0.73f, 14f, 0.54f, 0.86f, 0.67f, 16f,
        0.58f, 0.23f, 0.76f, 18f, 0.63f, 0.61f, 0.71f, 15f, 0.67f, 0.09f, 0.69f, 17f,
        0.72f, 0.48f, 0.74f, 14f, 0.76f, 0.79f, 0.67f, 16f, 0.81f, 0.31f, 0.75f, 18f,
        0.85f, 0.66f, 0.70f, 15f, 0.90f, 0.15f, 0.73f, 17f, 0.94f, 0.53f, 0.68f, 14f,
        0.98f, 0.88f, 0.72f, 16f, 0.25f, 0.77f, 0.71f, 15f, 0.61f, 0.39f, 0.74f, 17f
    )
    val RAIN_NEAR_CURTAIN = floatArrayOf(
        0.08f, 0.24f, 1.28f, 28f, 0.17f, 0.71f, 1.36f, 32f, 0.26f, 0.11f, 1.24f, 26f,
        0.35f, 0.58f, 1.40f, 30f, 0.44f, 0.89f, 1.30f, 28f, 0.53f, 0.33f, 1.34f, 33f,
        0.62f, 0.76f, 1.26f, 27f, 0.71f, 0.19f, 1.38f, 31f, 0.80f, 0.62f, 1.32f, 29f,
        0.89f, 0.41f, 1.29f, 26f, 0.95f, 0.83f, 1.35f, 30f, 0.39f, 0.05f, 1.31f, 28f
    )
    val RAIN_LOW_CLOUDS = floatArrayOf(
        0.15f, 0.16f, 0.44f, 0.11f, 0.018f, 0.36f,
        0.58f, 0.23f, 0.48f, 0.12f, 0.024f, 0.32f,
        0.88f, 0.12f, 0.42f, 0.10f, 0.015f, 0.30f
    )

    // 大风三层疾走高空层云（xBase, yFrac, rxFrac, ryFrac, speed, alpha, layerIdx）
    val WIND_CLOUDS = floatArrayOf(
        0.10f, 0.12f, 0.46f, 0.055f, 0.065f, 0.36f, 0f,
        0.65f, 0.18f, 0.42f, 0.048f, 0.058f, 0.32f, 0f,
        0.24f, 0.31f, 0.38f, 0.045f, 0.115f, 0.42f, 1f,
        0.78f, 0.38f, 0.40f, 0.042f, 0.105f, 0.38f, 1f,
        0.18f, 0.52f, 0.35f, 0.036f, 0.165f, 0.30f, 2f,
        0.72f, 0.58f, 0.32f, 0.034f, 0.155f, 0.26f, 2f
    )
    // 大风气流风丝（yFrac, periodSec, phaseOffset, ampDp）
    val WIND_WISPS = floatArrayOf(
        0.26f, 2.5f, 0.0f, 14f,
        0.49f, 2.9f, 1.15f, 18f,
        0.71f, 2.7f, 2.05f, 12f
    )
    // 大风偶发失焦秋叶/银杏（periodSec, phaseOffset, yStart, slopeY, sizeDp, warmVariant）
    val WIND_LEAVES = floatArrayOf(
        4.6f, 0.9f, 0.22f, 0.34f, 9.5f, 0f,
        6.2f, 3.4f, 0.42f, 0.28f, 8.0f, 1f
    )

    // 下雪三层景深飘雪：
    // 14 枚远景极小慢飘雪尘（xSeed, ySeed, rDp, fallSpeed, swayAmp, phase）
    val SNOW_FAR = floatArrayOf(
        0.06f, 0.14f, 1.4f, 0.055f, 0.014f, 0.4f, 0.14f, 0.62f, 1.7f, 0.048f, 0.012f, 1.6f,
        0.21f, 0.33f, 1.3f, 0.058f, 0.016f, 2.8f, 0.29f, 0.81f, 1.8f, 0.051f, 0.013f, 0.9f,
        0.36f, 0.19f, 1.5f, 0.054f, 0.015f, 4.1f, 0.44f, 0.49f, 1.3f, 0.049f, 0.011f, 5.2f,
        0.52f, 0.74f, 1.6f, 0.057f, 0.014f, 2.1f, 0.59f, 0.08f, 1.4f, 0.052f, 0.015f, 3.4f,
        0.67f, 0.41f, 1.8f, 0.047f, 0.012f, 0.7f, 0.74f, 0.86f, 1.3f, 0.056f, 0.016f, 4.8f,
        0.81f, 0.25f, 1.6f, 0.050f, 0.013f, 1.9f, 0.88f, 0.57f, 1.5f, 0.053f, 0.014f, 5.9f,
        0.94f, 0.12f, 1.4f, 0.055f, 0.012f, 3.0f, 0.48f, 0.93f, 1.7f, 0.048f, 0.015f, 1.2f
    )
    // 10 枚中景正弦风摆雪片（xSeed, ySeed, rDp, fallSpeed, swayAmp, swayFreq, phase）
    val SNOW_MID = floatArrayOf(
        0.10f, 0.22f, 3.0f, 0.095f, 0.036f, 1.15f, 0.3f,
        0.22f, 0.68f, 3.6f, 0.088f, 0.042f, 0.95f, 1.8f,
        0.34f, 0.11f, 2.8f, 0.104f, 0.032f, 1.28f, 3.1f,
        0.46f, 0.52f, 3.9f, 0.084f, 0.045f, 0.90f, 4.5f,
        0.57f, 0.84f, 3.2f, 0.098f, 0.038f, 1.12f, 0.9f,
        0.68f, 0.30f, 3.5f, 0.090f, 0.040f, 1.05f, 2.4f,
        0.79f, 0.73f, 2.9f, 0.102f, 0.035f, 1.22f, 5.1f,
        0.89f, 0.16f, 3.7f, 0.086f, 0.044f, 0.92f, 3.7f,
        0.17f, 0.43f, 3.1f, 0.094f, 0.037f, 1.10f, 1.3f,
        0.63f, 0.59f, 3.4f, 0.091f, 0.039f, 1.02f, 4.0f
    )
    // 4 枚近景奶油虚化前景雪斑 Bokeh（xSeed, ySeed, rDp, fallSpeed, swayAmp, phase）
    val SNOW_NEAR_BOKEH = floatArrayOf(
        0.19f, 0.28f, 15.0f, 0.135f, 0.052f, 0.8f,
        0.51f, 0.74f, 18.5f, 0.120f, 0.046f, 2.6f,
        0.78f, 0.16f, 13.0f, 0.145f, 0.058f, 4.3f,
        0.37f, 0.55f, 16.0f, 0.128f, 0.049f, 1.7f
    )

    // 夜晚 12 颗错开相位轻缓闪烁的高空微星（xFrac, yFrac, rDp, freq, phase）
    val NIGHT_STARS = floatArrayOf(
        0.12f, 0.11f, 1.2f, 1.1f, 0.3f,
        0.24f, 0.19f, 1.0f, 1.4f, 1.9f,
        0.35f, 0.08f, 1.4f, 0.9f, 3.2f,
        0.46f, 0.25f, 1.1f, 1.6f, 4.7f,
        0.56f, 0.14f, 1.3f, 1.2f, 0.8f,
        0.64f, 0.29f, 0.9f, 1.5f, 2.5f,
        0.19f, 0.34f, 1.1f, 1.0f, 5.1f,
        0.41f, 0.37f, 1.0f, 1.3f, 3.8f,
        0.73f, 0.36f, 1.2f, 1.1f, 1.4f,
        0.87f, 0.28f, 1.3f, 0.95f, 4.1f,
        0.93f, 0.12f, 1.0f, 1.45f, 2.2f,
        0.29f, 0.44f, 0.9f, 1.25f, 5.7f
    )
    // 夜晚低饱和失焦城市天际线建筑（xFrac, widthFrac, heightFrac）
    val NIGHT_SKYLINE = floatArrayOf(
        0.00f, 0.14f, 0.16f,
        0.12f, 0.11f, 0.23f,
        0.22f, 0.15f, 0.14f,
        0.35f, 0.12f, 0.27f,
        0.46f, 0.16f, 0.19f,
        0.60f, 0.13f, 0.25f,
        0.72f, 0.15f, 0.17f,
        0.85f, 0.17f, 0.21f
    )
    // 夜晚失焦呼吸城市灯斑 Bokeh（xFrac, yFrac, rDp, phase, isWarm）
    val NIGHT_CITY_BOKEH = floatArrayOf(
        0.16f, 0.82f, 16f, 0.4f, 1f,
        0.34f, 0.77f, 12f, 1.8f, 0f,
        0.49f, 0.86f, 20f, 3.1f, 1f,
        0.66f, 0.79f, 14f, 4.4f, 0f,
        0.81f, 0.84f, 18f, 2.3f, 1f,
        0.26f, 0.90f, 11f, 5.2f, 1f,
        0.73f, 0.91f, 13f, 0.9f, 0f
    )
    // 夜晚地平线高度平稳划过的 2 道车灯流光（periodSec, phaseOffset, yFrac, dirRight, isRedTail）
    val NIGHT_CAR_STREAKS = floatArrayOf(
        5.8f, 0.6f, 0.92f, 1f, 0f,
        7.4f, 3.8f, 0.95f, -1f, 1f
    )
}

/**
 * 「出门」模式三层景深建筑落地窗舞台（位于淡黄折页屏风之后，随折页拉开真实展露窗景）：
 * - 落地窗左边界拓宽至 `w * 0.42f`，所有窗外天空、雨幕、雨珠、气流、飘雪、夜景均严格裁切在玻璃窗框内，绝不越界遮挡中间 3D 人台与成衣；
 * - 支持 `600ms` 切换天气平滑交叉溶变（旧天气淡出、新天气淡入，零一帧跳色）；
 * - Android 13+ 下雨态套用同源 `LIQUID_RAINDROP_GLASS_AGSL` 实时折射液态雨珠着色器；API 24–32 自动降级为同款物理节奏的 Canvas 光学玻璃珠；
 * - 接入手机陀螺仪三层视差（窗框 ±3dp、中景 ±8dp、远景 ±14dp）与早晚时间轴全光影色温演变。
 */
@Composable
fun OutdoorWeatherWindowStage(
    atmosphere: OutdoorWeatherAtmosphereState,
    timelineProgress: Float,
    retractProgress: Float,
    roomParallaxOffset: Float,
    cameraPitchNormalized: Float,
    parallaxState: WindowParallaxState?,
    isDarkStage: Boolean,
    modifier: Modifier = Modifier
) {
    val retract = retractProgress.coerceIn(0f, 1f)
    if (retract <= 0.01f) return

    val density = LocalDensity.current
    val scratchPath = remember { Path() }
    val raindropShader = remember {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            runCatching { RuntimeShader(LIQUID_RAINDROP_GLASS_AGSL) }.getOrNull()
        } else {
            null
        }
    }

    val timelineP = timelineProgress.coerceIn(0f, 1f)
    val winAlpha = ((retract - 0.01f) / 0.56f).coerceIn(0f, 1f)

    BoxWithConstraints(modifier = modifier.fillMaxSize()) {
        val w = constraints.maxWidth.toFloat().coerceAtLeast(1f)
        val h = constraints.maxHeight.toFloat().coerceAtLeast(1f)
        val wallShiftX = -roomParallaxOffset.coerceIn(-1.2f, 1.2f) * w * 0.085f
        val horizonY = h * (0.658f + cameraPitchNormalized.coerceIn(-1f, 1f) * 0.042f)

        // 落地窗左边界拓宽至 w * 0.42f，延伸至人台右后方
        val winLeft = (w * 0.42f + wallShiftX).coerceIn(w * 0.34f, w * 0.84f)
        val winW = (w - winLeft).coerceAtLeast(4f)
        val winH = horizonY.coerceAtLeast(4f)
        val winWDp = with(density) { winW.toDp() }
        val winHDp = with(density) { winH.toDp() }

        val supportsAgsl = Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU && raindropShader != null

        // ==================== 1. 严格裁切在建筑玻璃窗框内的室外三层气象画布 ====================
        Box(
            modifier = Modifier
                .offset { IntOffset(winLeft.roundToInt(), 0) }
                .size(width = winWDp, height = winHDp)
                .clipToBounds()
        ) {
            // 1A. 室外远/中景气象画布（Android 13+ 下雨时整窗套用 AGSL 液态玻璃雨珠光学折射着色器）
            Canvas(
                modifier = Modifier
                    .fillMaxSize()
                    .graphicsLayer {
                        val rainyW = atmosphere.weightOf(WeatherMood.RAINY)
                        val shader = raindropShader
                        if (shader != null && rainyW > 0.01f && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                            if (atmosphere.frameTick >= 0) {
                                renderEffect = buildRaindropGlassRenderEffect(
                                    shader = shader,
                                    widthPx = size.width,
                                    heightPx = size.height,
                                    intensity = rainyW * winAlpha,
                                    mistBottom = 1.0f,
                                    dropsUniform = atmosphere.rainSim.dropsUniformBuffer,
                                    trailsUniform = atmosphere.rainSim.trailsUniformBuffer
                                )
                            }
                        } else {
                            renderEffect = null
                        }
                    }
            ) {
                val tSec = atmosphere.elapsedSec
                val blend = atmosphere.dissolveProgress.coerceIn(0f, 1f)
                val tiltX = parallaxState?.tiltX ?: 0f
                val tiltY = parallaxState?.tiltY ?: 0f
                val bgDx = (tiltX * WindowParallaxLayer.BACKGROUND.maxShiftDp).dp.toPx()
                val bgDy = (tiltY * WindowParallaxLayer.BACKGROUND.maxShiftDp).dp.toPx()
                val midDx = (tiltX * WindowParallaxLayer.MIDGROUND.maxShiftDp).dp.toPx()
                val midDy = (tiltY * WindowParallaxLayer.MIDGROUND.maxShiftDp).dp.toPx()
                val frameDx = (tiltX * WindowParallaxLayer.FRAME.maxShiftDp).dp.toPx()
                val frameDy = (tiltY * WindowParallaxLayer.FRAME.maxShiftDp).dp.toPx()

                fun renderMoodPane(mood: WeatherMood, weight: Float) {
                    val alpha = (weight * winAlpha).coerceIn(0f, 1f)
                    if (alpha <= 0.004f) return
                    when (mood) {
                        WeatherMood.SUNNY -> drawSunnyWindowPane(
                            tSec = tSec,
                            timelineP = timelineP,
                            alpha = alpha,
                            bgDx = bgDx, bgDy = bgDy,
                            midDx = midDx, midDy = midDy,
                            scratchPath = scratchPath
                        )
                        WeatherMood.RAINY -> drawRainyWindowPane(
                            tSec = tSec,
                            timelineP = timelineP,
                            alpha = alpha,
                            bgDx = bgDx, bgDy = bgDy,
                            midDx = midDx, midDy = midDy
                        )
                        WeatherMood.COLD_WIND -> drawColdWindWindowPane(
                            tSec = tSec,
                            timelineP = timelineP,
                            alpha = alpha,
                            bgDx = bgDx, bgDy = bgDy,
                            midDx = midDx, midDy = midDy,
                            scratchPath = scratchPath
                        )
                        WeatherMood.SNOWY -> drawSnowyWindowPane(
                            tSec = tSec,
                            timelineP = timelineP,
                            alpha = alpha,
                            bgDx = bgDx, bgDy = bgDy,
                            midDx = midDx, midDy = midDy,
                            frameDx = frameDx, frameDy = frameDy
                        )
                        WeatherMood.NIGHT -> drawNightWindowPane(
                            tSec = tSec,
                            timelineP = timelineP,
                            alpha = alpha,
                            bgDx = bgDx, bgDy = bgDy,
                            midDx = midDx, midDy = midDy
                        )
                    }
                }

                atmosphere.prevMood?.let { old -> renderMoodPane(old, 1f - blend) }
                renderMoodPane(atmosphere.activeMood, blend)
            }

            // 1B. API 24–32（或着色器不可用时）同款表面张力物理节奏的 Canvas 光学玻璃雨珠降级层
            if (!supportsAgsl) {
                Canvas(modifier = Modifier.fillMaxSize()) {
                    val rainyW = atmosphere.weightOf(WeatherMood.RAINY)
                    val tick = atmosphere.frameTick
                    if (tick >= 0 && rainyW > 0.01f) {
                        drawCanvasOpticalRaindropsFallback(
                            rainSim = atmosphere.rainSim,
                            alpha = (rainyW * winAlpha).coerceIn(0f, 1f)
                        )
                    }
                }
            }

            // 1C. 玻璃表面微质感（夜灯玻璃微反光 / 大风四角冰晶薄霜 / 下雪窗台积雪柔光）+ 金属细竖棂/横棂（±3dp 窗框视差）
            Canvas(modifier = Modifier.fillMaxSize()) {
                val tiltX = parallaxState?.tiltX ?: 0f
                val tiltY = parallaxState?.tiltY ?: 0f
                val frameDx = (tiltX * WindowParallaxLayer.FRAME.maxShiftDp).dp.toPx()
                val frameDy = (tiltY * WindowParallaxLayer.FRAME.maxShiftDp).dp.toPx()
                val pw = size.width
                val ph = size.height

                // 大风四角极克制冰晶薄霜边
                val windW = atmosphere.weightOf(WeatherMood.COLD_WIND) * winAlpha
                if (windW > 0.01f) {
                    val frostR = minOf(pw, ph) * 0.42f
                    val frostCol = Color(0xFFEAF4FF)
                    drawCornerFrost(Offset(0f, 0f), frostR, frostCol, 0.22f * windW)
                    drawCornerFrost(Offset(pw, 0f), frostR, frostCol, 0.24f * windW)
                    drawCornerFrost(Offset(0f, ph), frostR * 0.85f, frostCol, 0.16f * windW)
                    drawCornerFrost(Offset(pw, ph), frostR * 0.90f, frostCol, 0.18f * windW)
                }

                // 下雪窗台底沿柔和白雪积光
                val snowW = atmosphere.weightOf(WeatherMood.SNOWY) * winAlpha
                if (snowW > 0.01f) {
                    val sillSnowH = 18.dp.toPx()
                    drawRect(
                        brush = Brush.verticalGradient(
                            colors = listOf(
                                Color.Transparent,
                                Color(0xFFF4F8FC).copy(alpha = 0.42f * snowW),
                                Color.White.copy(alpha = 0.72f * snowW)
                            ),
                            startY = ph - sillSnowH,
                            endY = ph
                        ),
                        topLeft = Offset(0f, ph - sillSnowH),
                        size = Size(pw, sillSnowH)
                    )
                }

                // 夜晚玻璃表层极淡室内暖灯反光
                val nightW = atmosphere.weightOf(WeatherMood.NIGHT) * winAlpha
                if (nightW > 0.01f) {
                    drawCircle(
                        brush = Brush.radialGradient(
                            colors = listOf(
                                Color(0xFFFFE1B3).copy(alpha = 0.14f * nightW),
                                Color(0xFFFFD394).copy(alpha = 0.04f * nightW),
                                Color.Transparent
                            ),
                            center = Offset(pw * 0.34f - frameDx * 0.6f, ph * 0.22f - frameDy * 0.6f),
                            radius = pw * 0.42f
                        ),
                        radius = pw * 0.42f,
                        center = Offset(pw * 0.34f - frameDx * 0.6f, ph * 0.22f - frameDy * 0.6f)
                    )
                }

                // 极简建筑金属细竖棂与横棂（响应 ±3dp 窗框陀螺仪视差，随昼夜平滑调色）
                val nightMix = (atmosphere.weightOf(WeatherMood.NIGHT) + if (isDarkStage) 0.55f else 0f).coerceIn(0f, 1f)
                val mullionBase = lerp(Color(0xFFC8C5BC), Color(0xFF3E4859), nightMix)
                val mullionHighlight = lerp(Color.White.copy(alpha = 0.55f), Color(0xFF7B8CA6).copy(alpha = 0.34f), nightMix)

                val vMullionX = pw * 0.52f + frameDx
                val hMullionY = ph * 0.44f + frameDy
                val barW = 2.6.dp.toPx()

                drawRect(
                    color = mullionBase.copy(alpha = 0.88f * winAlpha),
                    topLeft = Offset(vMullionX, 0f),
                    size = Size(barW, ph)
                )
                drawLine(
                    color = mullionHighlight.copy(alpha = mullionHighlight.alpha * winAlpha),
                    start = Offset(vMullionX + 0.6f, 0f),
                    end = Offset(vMullionX + 0.6f, ph),
                    strokeWidth = 0.8.dp.toPx()
                )

                drawRect(
                    color = mullionBase.copy(alpha = 0.86f * winAlpha),
                    topLeft = Offset(0f, hMullionY),
                    size = Size(pw, barW)
                )
                drawLine(
                    color = mullionHighlight.copy(alpha = mullionHighlight.alpha * winAlpha),
                    start = Offset(0f, hMullionY + 0.6f),
                    end = Offset(pw, hMullionY + 0.6f),
                    strokeWidth = 0.8.dp.toPx()
                )
            }
        }

        // ==================== 2. 建筑窗框左壁凹槽暗面 + 窗台微反光（紧贴窗洞结构） ====================
        Canvas(modifier = Modifier.fillMaxSize()) {
            val tiltX = parallaxState?.tiltX ?: 0f
            val frameDx = (tiltX * WindowParallaxLayer.FRAME.maxShiftDp).dp.toPx()
            val nightWeight = atmosphere.weightOf(WeatherMood.NIGHT)
            val rainyW = atmosphere.weightOf(WeatherMood.RAINY)
            val windWeight = atmosphere.weightOf(WeatherMood.COLD_WIND)
            val snowWeight = atmosphere.weightOf(WeatherMood.SNOWY)

            val recessW = 11.dp.toPx()
            val frameX = winLeft + frameDx * 0.35f
            val darkMix = (nightWeight + if (isDarkStage) 0.5f else 0f).coerceIn(0f, 1f)
            val recessDark = lerp(Color(0xFF8C867B), Color(0xFF0A0D14), darkMix)
            drawRect(
                brush = Brush.horizontalGradient(
                    colors = listOf(
                        Color.Transparent,
                        recessDark.copy(alpha = 0.22f * winAlpha),
                        recessDark.copy(alpha = 0.42f * winAlpha)
                    ),
                    startX = frameX - recessW,
                    endX = frameX
                ),
                topLeft = Offset(frameX - recessW, 0f),
                size = Size(recessW, horizonY)
            )
            val mainFrameW = 4.2.dp.toPx()
            val frameColor = lerp(Color(0xFFDAD6CE), Color(0xFF354052), darkMix)
            drawRect(
                color = frameColor.copy(alpha = 0.94f * winAlpha),
                topLeft = Offset(frameX, 0f),
                size = Size(mainFrameW, horizonY)
            )
            drawLine(
                color = Color.White.copy(alpha = (if (darkMix > 0.5f) 0.20f else 0.72f) * winAlpha),
                start = Offset(frameX + 0.8f, 0f),
                end = Offset(frameX + 0.8f, horizonY),
                strokeWidth = 1.dp.toPx()
            )

            // 落地窗窗台金属底轨 + 窗台落向白大理石地面的天光微反光
            val sillH = 3.2.dp.toPx()
            drawRect(
                color = frameColor.copy(alpha = 0.92f * winAlpha),
                topLeft = Offset(frameX, horizonY - sillH),
                size = Size((size.width - frameX).coerceAtLeast(0f), sillH)
            )
            val sillReflectColor = when {
                nightWeight > 0.5f -> Color(0xFF425C8F)
                snowWeight > 0.5f -> Color(0xFFEAF3FC)
                rainyW > 0.5f -> Color(0xFFC5D5E4)
                windWeight > 0.5f -> Color(0xFFC9DBEC)
                else -> Color(0xFFFFF4DC)
            }
            val sillBounceH = 44.dp.toPx()
            drawRect(
                brush = Brush.verticalGradient(
                    colors = listOf(
                        sillReflectColor.copy(alpha = 0.30f * winAlpha),
                        sillReflectColor.copy(alpha = 0.08f * winAlpha),
                        Color.Transparent
                    ),
                    startY = horizonY,
                    endY = horizonY + sillBounceH
                ),
                topLeft = Offset(frameX, horizonY),
                size = Size((size.width - frameX).coerceAtLeast(0f), sillBounceH)
            )
        }
    }
}

/**
 * 室内五档建筑光影联动覆盖层（绘制在淡黄折页屏风之前，使整间画廊与收折后的屏风共享一致的丁达尔光柱、微尘、树影、冷灰反射、雪地反光与夜间暖廊顶光）。
 */
@Composable
fun OutdoorWeatherIndoorAtmosphere(
    atmosphere: OutdoorWeatherAtmosphereState,
    timelineProgress: Float,
    retractProgress: Float,
    roomParallaxOffset: Float,
    cameraPitchNormalized: Float,
    isDarkStage: Boolean,
    modifier: Modifier = Modifier
) {
    val retract = retractProgress.coerceIn(0f, 1f)
    if (retract <= 0.01f) return

    val indoorScratchPath = remember { Path() }
    val timelineP = timelineProgress.coerceIn(0f, 1f)
    val winAlpha = ((retract - 0.01f) / 0.56f).coerceIn(0f, 1f)

    Canvas(modifier = modifier.fillMaxSize()) {
        val w = size.width
        val h = size.height
        val tSec = atmosphere.elapsedSec
        val wallShiftX = -roomParallaxOffset.coerceIn(-1.2f, 1.2f) * w * 0.085f
        val horizonY = h * (0.658f + cameraPitchNormalized.coerceIn(-1f, 1f) * 0.042f)
        val winLeft = (w * 0.42f + wallShiftX).coerceIn(w * 0.34f, w * 0.84f)

        val sunnyWeight = atmosphere.weightOf(WeatherMood.SUNNY)
        val rainyW = atmosphere.weightOf(WeatherMood.RAINY)
        val windWeight = atmosphere.weightOf(WeatherMood.COLD_WIND)
        val snowWeight = atmosphere.weightOf(WeatherMood.SNOWY)
        val nightWeight = atmosphere.weightOf(WeatherMood.NIGHT)

        if (sunnyWeight > 0.005f) {
            drawSunnyIndoorLightAndMotes(
                tSec = tSec,
                timelineP = timelineP,
                alpha = sunnyWeight * winAlpha,
                winLeft = winLeft,
                horizonY = horizonY,
                scratchPath = indoorScratchPath
            )
        }
        if (rainyW > 0.005f) {
            val a = rainyW * winAlpha
            drawRect(Color(0xFFD5E1EE).copy(alpha = (if (isDarkStage) 0.10f else 0.24f) * a))
            drawRect(
                brush = Brush.verticalGradient(
                    colors = listOf(
                        Color(0xFFC8D7E6).copy(alpha = 0.20f * a),
                        Color.Transparent
                    ),
                    startY = horizonY,
                    endY = h
                ),
                topLeft = Offset(0f, horizonY),
                size = Size(w, (h - horizonY).coerceAtLeast(0f))
            )
        }
        if (windWeight > 0.005f) {
            val a = windWeight * winAlpha
            drawRect(Color(0xFFD3E2F2).copy(alpha = (if (isDarkStage) 0.09f else 0.20f) * a))
            drawRect(
                brush = Brush.horizontalGradient(
                    colors = listOf(
                        Color.Transparent,
                        Color(0xFFFFE4BE).copy(alpha = 0.18f * a)
                    ),
                    startX = w * 0.62f,
                    endX = w
                )
            )
        }
        if (snowWeight > 0.005f) {
            val a = snowWeight * winAlpha
            drawRect(Color(0xFFE2ECF6).copy(alpha = (if (isDarkStage) 0.12f else 0.22f) * a))
            drawRect(
                brush = Brush.verticalGradient(
                    colors = listOf(
                        Color.Transparent,
                        Color(0xFFF0F7FF).copy(alpha = 0.24f * a),
                        Color.White.copy(alpha = 0.32f * a)
                    ),
                    startY = horizonY * 0.72f,
                    endY = h
                ),
                topLeft = Offset(0f, horizonY * 0.72f),
                size = Size(w, (h - horizonY * 0.72f).coerceAtLeast(0f))
            )
        }
        if (nightWeight > 0.005f) {
            val a = nightWeight * winAlpha
            drawRect(Color(0xFF0E1626).copy(alpha = (if (isDarkStage) 0.34f else 0.56f) * a))
            drawRect(
                brush = Brush.radialGradient(
                    colors = listOf(
                        Color(0xFFFFD8A3).copy(alpha = 0.30f * a),
                        Color(0xFFFFC884).copy(alpha = 0.11f * a),
                        Color.Transparent
                    ),
                    center = Offset(w * 0.45f, h * 0.18f),
                    radius = maxOf(w, h) * 0.74f
                )
            )
        }
    }
}

// =========================================================================
// 1. ☀ 晴天（SUNNY）：早晚时间轴色温演变 + 双层慢漂薄云 + 太阳弧光晕 + 摇曳阔叶剪影 + 室内丁达尔微尘与斑驳树影
// =========================================================================

private fun DrawScope.drawSunnyWindowPane(
    tSec: Float,
    timelineP: Float,
    alpha: Float,
    bgDx: Float,
    bgDy: Float,
    midDx: Float,
    midDy: Float,
    scratchPath: Path
) {
    val w = size.width
    val h = size.height
    // 早晚时间轴全联动：清晨浅蓝 (0.0) -> 正午清透暖白 (0.5) -> 傍晚蜜桃晚霞 (1.0)
    val morningW = (1f - timelineP * 2f).coerceIn(0f, 1f)
    val eveningW = ((timelineP - 0.5f) * 2f).coerceIn(0f, 1f)
    val noonW = (1f - morningW - eveningW).coerceIn(0f, 1f)

    val topSky = blendTriColor(
        Color(0xFFB5D4EE), morningW,
        Color(0xFFA2CCEE), noonW,
        Color(0xFF7B87AE), eveningW
    ).copy(alpha = 0.96f * alpha)
    val midSky = blendTriColor(
        Color(0xFFEAF4FC), morningW,
        Color(0xFFF6FBFF), noonW,
        Color(0xFFF6C6A2), eveningW
    ).copy(alpha = 0.96f * alpha)
    val lowSky = blendTriColor(
        Color(0xFFFFF8E8), morningW,
        Color(0xFFFFFDF6), noonW,
        Color(0xFFFAD8B2), eveningW
    ).copy(alpha = 0.98f * alpha)

    drawRect(
        brush = Brush.verticalGradient(
            0.00f to topSky,
            0.55f to midSky,
            1.00f to lowSky,
            startY = 0f,
            endY = h
        )
    )

    // 随时间轴弧线移动的柔和太阳大气光晕（零卡通圆盘）
    val sunX = w * (0.20f + timelineP * 0.62f) + bgDx
    val sunArc = sin(timelineP * PI).toFloat()
    val sunY = h * (0.44f - sunArc * 0.28f) + bgDy
    val sunCoreColor = lerp(Color(0xFFFFFAF0), Color(0xFFFFD1A1), eveningW)
    val sunRadius = minOf(w, h) * 0.52f
    drawCircle(
        brush = Brush.radialGradient(
            colors = listOf(
                sunCoreColor.copy(alpha = 0.58f * alpha),
                sunCoreColor.copy(alpha = 0.20f * alpha),
                Color.Transparent
            ),
            center = Offset(sunX, sunY),
            radius = sunRadius
        ),
        radius = sunRadius,
        center = Offset(sunX, sunY)
    )

    // 两层不同速度慢漂的柔和薄云（远层 ±14dp、中层 ±8dp）
    val cloudTint = lerp(Color.White, Color(0xFFFFE4CA), eveningW * 0.72f)
    drawSoftCloudBank(
        specs = OutdoorWeatherSpecs.SUNNY_FAR_CLOUDS,
        stride = 6,
        tSec = tSec,
        dx = bgDx,
        dy = bgDy,
        tint = cloudTint,
        alphaMul = alpha
    )
    drawSoftCloudBank(
        specs = OutdoorWeatherSpecs.SUNNY_MID_CLOUDS,
        stride = 6,
        tSec = tSec,
        dx = midDx,
        dy = midDy,
        tint = cloudTint,
        alphaMul = alpha
    )

    // 右下角随微风轻摆的虚化阔叶树枝剪影（与室内树影严格同频）
    val breeze = (sin(tSec * 0.78) + 0.35 * sin(tSec * 1.45)).toFloat()
    val branchBaseX = w * 1.02f + midDx * 0.85f
    val branchBaseY = h * 0.99f + midDy * 0.6f
    val tipX = w * 0.72f + breeze * 7.dp.toPx() + midDx * 0.85f
    val tipY = h * 0.70f + breeze * 4.dp.toPx() + midDy * 0.6f
    val leafColor = lerp(Color(0xFF7B8C7E), Color(0xFF5A5250), eveningW * 0.65f)

    scratchPath.reset()
    scratchPath.moveTo(branchBaseX, branchBaseY)
    scratchPath.quadraticTo(
        w * 0.88f + breeze * 3.dp.toPx() + midDx * 0.85f,
        h * 0.84f + midDy * 0.6f,
        tipX,
        tipY
    )
    drawPath(
        path = scratchPath,
        color = leafColor.copy(alpha = 0.24f * alpha),
        style = Stroke(width = 3.2.dp.toPx(), cap = StrokeCap.Round)
    )

    val clusters = OutdoorWeatherSpecs.SUNNY_LEAF_CLUSTERS
    var idx = 0
    while (idx < clusters.size) {
        val lx = w + clusters[idx] * w + breeze * clusters[idx + 4] * 5.dp.toPx() + midDx * 0.85f
        val ly = h + clusters[idx + 1] * h + breeze * clusters[idx + 4] * 3.dp.toPx() + midDy * 0.6f
        val rx = clusters[idx + 2].dp.toPx()
        val ry = clusters[idx + 3].dp.toPx()
        drawOval(
            brush = Brush.radialGradient(
                colors = listOf(
                    leafColor.copy(alpha = 0.26f * alpha),
                    leafColor.copy(alpha = 0.10f * alpha),
                    Color.Transparent
                ),
                center = Offset(lx, ly),
                radius = maxOf(rx, ry) * 1.15f
            ),
            topLeft = Offset(lx - rx, ly - ry),
            size = Size(rx * 2f, ry * 2f)
        )
        idx += 5
    }
}

private fun DrawScope.drawSunnyIndoorLightAndMotes(
    tSec: Float,
    timelineP: Float,
    alpha: Float,
    winLeft: Float,
    horizonY: Float,
    scratchPath: Path
) {
    val w = size.width
    val h = size.height
    val sunAngleDeg = GoOutWeatherEngine.sunBeamAngleDeg(timelineP)
    val eveningW = ((timelineP - 0.55f) / 0.45f).coerceIn(0f, 1f)
    val slantShift = ((sunAngleDeg - 35f) / 18f) * w * 0.16f
    val beamWarm = lerp(Color(0xFFFFFBF0), Color(0xFFFFDFB8), eveningW)

    // 斜切穿过落地窗铺到白大理石地面的丁达尔柔光柱
    scratchPath.reset()
    scratchPath.moveTo(winLeft * 0.88f, h * 0.04f)
    scratchPath.lineTo(w, 0f)
    scratchPath.lineTo(w * 0.84f - slantShift * 0.4f, h * 0.92f)
    scratchPath.lineTo((w * 0.06f - slantShift).coerceAtLeast(0f), h * 0.84f)
    scratchPath.close()
    drawPath(
        path = scratchPath,
        brush = Brush.linearGradient(
            colors = listOf(
                beamWarm.copy(alpha = (0.28f + eveningW * 0.06f) * alpha),
                beamWarm.copy(alpha = 0.12f * alpha),
                Color.Transparent
            ),
            start = Offset(w * 0.85f, h * 0.08f),
            end = Offset(w * 0.14f - slantShift * 0.6f, h * 0.86f)
        )
    )

    // 随窗外树枝与太阳角度同步偏转摇曳的斑驳树影（木漏れ日）
    val breeze = (sin(tSec * 0.78) + 0.35 * sin(tSec * 1.45)).toFloat()
    val shadowTilt = 1f + eveningW * 0.45f
    val shadowCol = lerp(Color(0xFFA89982), Color(0xFF8C7362), eveningW)
    for (barIdx in 0..3) {
        val sway = breeze * (3.5f + barIdx * 1.8f).dp.toPx()
        val y0 = horizonY * (0.28f + barIdx * 0.21f) + sway
        val x0 = (w * (0.34f + barIdx * 0.11f) - slantShift * 0.75f).coerceIn(0f, w)
        val rx = (34f + barIdx * 9f).dp.toPx() * shadowTilt
        val ry = (11f + barIdx * 2.5f).dp.toPx()
        drawOval(
            brush = Brush.radialGradient(
                colors = listOf(
                    shadowCol.copy(alpha = 0.095f * alpha),
                    shadowCol.copy(alpha = 0.03f * alpha),
                    Color.Transparent
                ),
                center = Offset(x0, y0),
                radius = rx
            ),
            topLeft = Offset(x0 - rx, y0 - ry),
            size = Size(rx * 2f, ry * 2f)
        )
    }

    // 丁达尔光柱内缓缓浮动的 14 粒极细暖金微尘（零 GC）
    val motes = OutdoorWeatherSpecs.SUNNY_DUST_MOTES
    val moteColor = lerp(Color(0xFFFFF2CF), Color(0xFFFFD8A6), eveningW)
    var i = 0
    while (i < motes.size) {
        val baseX = motes[i]
        val baseY = motes[i + 1]
        val radPx = motes[i + 2].dp.toPx()
        val speed = motes[i + 3]
        val phase = motes[i + 4]
        val mx = ((baseX - tSec * speed * 0.45f + sin((tSec * 0.6f + phase).toDouble()).toFloat() * 0.018f) % 1f + 1f) % 1f
        val my = ((baseY - tSec * speed + 1f) % 0.84f + 0.84f) % 0.84f + 0.06f
        val twinkle = 0.35f + 0.65f * (0.5f + 0.5f * sin((tSec * 1.6f + phase).toDouble()).toFloat())
        val px = mx * w
        val py = my * h
        drawCircle(
            color = moteColor.copy(alpha = 0.48f * twinkle * alpha),
            radius = radPx,
            center = Offset(px, py)
        )
        i += 5
    }
}

// =========================================================================
// 2. 🌧 下雨（RAINY）：双层 ~12° 倾斜雨幕 + 慢移柔灰低云 + 底部薄雾（前景由 AGSL 液态雨珠折射）
// =========================================================================

private fun DrawScope.drawRainyWindowPane(
    tSec: Float,
    timelineP: Float,
    alpha: Float,
    bgDx: Float,
    bgDy: Float,
    midDx: Float,
    midDy: Float
) {
    val w = size.width
    val h = size.height
    val noonFactor = (1f - kotlin.math.abs(timelineP - 0.5f) * 2f).coerceIn(0f, 1f)
    val duskFactor = ((timelineP - 0.60f) / 0.40f).coerceIn(0f, 1f)

    val topSky = lerp(
        lerp(Color(0xFF97ABC0), Color(0xFFB3C3D4), noonFactor),
        Color(0xFF708094),
        duskFactor
    ).copy(alpha = 0.96f * alpha)
    val midSky = lerp(
        lerp(0xFFC2D0DE.toColor(), 0xFFD4DFE9.toColor(), noonFactor),
        0xFF97A6B6.toColor(),
        duskFactor
    ).copy(alpha = 0.95f * alpha)
    val lowSky = lerp(
        lerp(0xFFD9E3EC.toColor(), 0xFFE6EDF3.toColor(), noonFactor),
        0xFFB5C1CE.toColor(),
        duskFactor
    ).copy(alpha = 0.96f * alpha)

    drawRect(
        brush = Brush.verticalGradient(
            0.00f to topSky,
            0.55f to midSky,
            1.00f to lowSky,
            startY = 0f,
            endY = h
        )
    )

    // 缓缓横移的柔灰低云（给前景 AGSL 液态雨珠提供真实层次丰富的折射内容）
    val cloudColor = lerp(Color(0xFF7C8FA3), Color(0xFF566678), duskFactor)
    drawSoftCloudBank(
        specs = OutdoorWeatherSpecs.RAIN_LOW_CLOUDS,
        stride = 6,
        tSec = tSec,
        dx = bgDx,
        dy = bgDy,
        tint = cloudColor,
        alphaMul = alpha
    )

    // 两层带 ~12° 风向倾斜的灰蓝细雨幕（tan(12°) ≈ 0.212）
    val slantRatio = 0.212f
    val farColor = Color(0xFFE6F0FA).copy(alpha = 0.26f * alpha)
    val farArr = OutdoorWeatherSpecs.RAIN_FAR_CURTAIN
    val farStroke = 0.95.dp.toPx()
    var i = 0
    while (i < farArr.size) {
        val travel = (farArr[i + 1] + tSec * farArr[i + 2]) % 1.15f
        val y0 = (travel - 0.08f) * h + bgDy * 0.4f
        val len = farArr[i + 3].dp.toPx()
        val x0 = ((farArr[i] - travel * slantRatio * 0.6f) % 1.12f + 1.12f) % 1.12f * w + bgDx * 0.7f
        drawLine(
            color = farColor,
            start = Offset(x0, y0),
            end = Offset(x0 - len * slantRatio, y0 + len),
            strokeWidth = farStroke,
            cap = StrokeCap.Round
        )
        i += 4
    }

    val nearColor = Color(0xFFF2F8FF).copy(alpha = 0.42f * alpha)
    val nearArr = OutdoorWeatherSpecs.RAIN_NEAR_CURTAIN
    val nearStroke = 1.35.dp.toPx()
    i = 0
    while (i < nearArr.size) {
        val travel = (nearArr[i + 1] + tSec * nearArr[i + 2]) % 1.18f
        val y0 = (travel - 0.10f) * h + midDy * 0.5f
        val len = nearArr[i + 3].dp.toPx()
        val x0 = ((nearArr[i] - travel * slantRatio * 0.7f) % 1.15f + 1.15f) % 1.15f * w + midDx
        drawLine(
            color = nearColor,
            start = Offset(x0, y0),
            end = Offset(x0 - len * slantRatio, y0 + len),
            strokeWidth = nearStroke,
            cap = StrokeCap.Round
        )
        i += 4
    }

    // 玻璃底沿极薄冷雾水汽
    drawRect(
        brush = Brush.verticalGradient(
            colors = listOf(
                Color.Transparent,
                Color(0xFFE5EFF8).copy(alpha = 0.24f * alpha)
            ),
            startY = h * 0.78f,
            endY = h
        ),
        topLeft = Offset(0f, h * 0.78f),
        size = Size(w, h * 0.22f)
    )
}

/** API 24–32 Canvas 光学液态玻璃雨珠优雅降级渲染（同源停顿-滑落-融合微珠物理数据）。 */
private fun DrawScope.drawCanvasOpticalRaindropsFallback(
    rainSim: RaindropFieldSimulation,
    alpha: Float
) {
    val w = size.width
    val h = size.height

    // 1. 7 条细长湿润反光水痕
    for (i in 0 until RaindropFieldSimulation.RUNNER_COUNT) {
        val ta = rainSim.trailAlpha[i] * alpha
        if (ta <= 0.02f) continue
        val x = rainSim.dropX[i] * w
        val headY = rainSim.dropY[i] * h
        val tailY = rainSim.trailTailY[i] * h
        if (headY <= tailY + 2f) continue
        drawLine(
            brush = Brush.verticalGradient(
                colors = listOf(
                    Color.Transparent,
                    Color(0xFFEAF4FF).copy(alpha = 0.36f * ta),
                    Color.White.copy(alpha = 0.56f * ta)
                ),
                startY = tailY,
                endY = headY
            ),
            start = Offset(x, tailY),
            end = Offset(x, headY),
            strokeWidth = 1.6.dp.toPx(),
            cap = StrokeCap.Round
        )
    }

    // 2. 18 颗光学玻璃珠（左上亮弧 + 右下焦散亮边 + 内部暗月牙折射）
    for (i in 0 until RaindropFieldSimulation.TOTAL_DROPS) {
        val r = (rainSim.dropRadius[i] * w).coerceAtLeast(1.8f)
        val stretch = rainSim.dropStretch[i].coerceIn(1.0f, 1.55f)
        val cx = rainSim.dropX[i] * w
        val cy = rainSim.dropY[i] * h
        val ry = r * stretch
        val topLeft = Offset(cx - r, cy - ry)
        val ovalSize = Size(r * 2f, ry * 2f)

        // 内部微折射渐变（上侧微暗月牙 + 下侧聚光通透）
        drawOval(
            brush = Brush.linearGradient(
                colors = listOf(
                    Color(0xFF4F6478).copy(alpha = 0.22f * alpha),
                    Color(0xFFCDE0F0).copy(alpha = 0.14f * alpha),
                    Color(0xFFF3FAFF).copy(alpha = 0.38f * alpha)
                ),
                start = Offset(cx - r * 0.6f, cy - ry * 0.7f),
                end = Offset(cx + r * 0.7f, cy + ry * 0.8f)
            ),
            topLeft = topLeft,
            size = ovalSize
        )
        // 右下焦散微光弧 + 下缘极轻接触轮廓
        drawOval(
            brush = Brush.linearGradient(
                colors = listOf(
                    Color.White.copy(alpha = 0.82f * alpha),
                    Color(0xFF566B80).copy(alpha = 0.22f * alpha),
                    Color(0xFFDFF4FF).copy(alpha = 0.62f * alpha)
                ),
                start = Offset(cx - r, cy - ry),
                end = Offset(cx + r, cy + ry)
            ),
            topLeft = topLeft,
            size = ovalSize,
            style = Stroke(width = 1.dp.toPx())
        )
        // 左上肩部珍珠高光点
        drawCircle(
            color = Color.White.copy(alpha = 0.86f * alpha),
            radius = (r * 0.26f).coerceAtLeast(1.1f),
            center = Offset(cx - r * 0.34f, cy - ry * 0.36f)
        )
    }
}

// =========================================================================
// 3. 🌬 大风（COLD_WIND）：三层疾走高空层云 + 周期性弧形气流风丝 + 偶发失焦秋叶掠过
// =========================================================================

private fun DrawScope.drawColdWindWindowPane(
    tSec: Float,
    timelineP: Float,
    alpha: Float,
    bgDx: Float,
    bgDy: Float,
    midDx: Float,
    midDy: Float,
    scratchPath: Path
) {
    val w = size.width
    val h = size.height
    val noonFactor = (1f - kotlin.math.abs(timelineP - 0.5f) * 2f).coerceIn(0f, 1f)
    val duskFactor = ((timelineP - 0.60f) / 0.40f).coerceIn(0f, 1f)

    val topSky = lerp(
        lerp(Color(0xFF9FB7D0), Color(0xFFB4CBE0), noonFactor),
        Color(0xFF778BA3),
        duskFactor
    ).copy(alpha = 0.96f * alpha)
    val midSky = lerp(
        lerp(Color(0xFFCEDCEB), Color(0xFFDCE7F2), noonFactor),
        Color(0xFFA2B3C5),
        duskFactor
    ).copy(alpha = 0.95f * alpha)
    val lowSky = lerp(
        lerp(Color(0xFFE3EBF2), Color(0xFFEDF2F7), noonFactor),
        Color(0xFFC0CCD8),
        duskFactor
    ).copy(alpha = 0.96f * alpha)

    drawRect(
        brush = Brush.verticalGradient(
            0.00f to topSky,
            0.55f to midSky,
            1.00f to lowSky,
            startY = 0f,
            endY = h
        )
    )

    // 三层较快横向疾走且带拉伸感的高空层云
    val clouds = OutdoorWeatherSpecs.WIND_CLOUDS
    val cloudColor = lerp(Color(0xFFF6FAFE), Color(0xFFD0DCE8), duskFactor)
    var i = 0
    while (i < clouds.size) {
        val xBase = clouds[i]
        val yFrac = clouds[i + 1]
        val rx = clouds[i + 2] * w
        val ry = clouds[i + 3] * h
        val speed = clouds[i + 4]
        val cAlpha = clouds[i + 5] * alpha
        val layer = clouds[i + 6]
        val px = if (layer < 0.5f) bgDx else midDx
        val py = if (layer < 0.5f) bgDy else midDy
        val travel = ((xBase + tSec * speed) % 1.65f) - 0.32f
        val cx = travel * w + px
        val cy = yFrac * h + py
        drawOval(
            brush = Brush.radialGradient(
                colors = listOf(
                    cloudColor.copy(alpha = cAlpha),
                    cloudColor.copy(alpha = cAlpha * 0.38f),
                    Color.Transparent
                ),
                center = Offset(cx, cy),
                radius = rx
            ),
            topLeft = Offset(cx - rx, cy - ry),
            size = Size(rx * 2f, ry * 2f)
        )
        i += 7
    }

    // 每隔 2–3 秒掠过 2–3 条轻薄半透明白色弧形气流风丝（复用 scratchPath 零 GC）
    val wisps = OutdoorWeatherSpecs.WIND_WISPS
    val wispStroke = 1.6.dp.toPx()
    i = 0
    while (i < wisps.size) {
        val yFrac = wisps[i]
        val period = wisps[i + 1]
        val phase = wisps[i + 2]
        val amp = wisps[i + 3].dp.toPx()
        val u = ((tSec + phase) % period) / period
        if (u < 0.52f) {
            val p = u / 0.52f
            val env = sin(p * PI).toFloat()
            val startX = (-0.28f + p * 1.15f) * w + midDx
            val endX = startX + w * 0.44f
            val baseY = yFrac * h + midDy
            scratchPath.reset()
            scratchPath.moveTo(startX, baseY + amp * 0.35f)
            scratchPath.cubicTo(
                startX + (endX - startX) * 0.35f, baseY - amp,
                startX + (endX - startX) * 0.70f, baseY + amp * 0.85f,
                endX, baseY - amp * 0.25f
            )
            drawPath(
                path = scratchPath,
                brush = Brush.horizontalGradient(
                    colors = listOf(
                        Color.Transparent,
                        Color.White.copy(alpha = 0.42f * env * alpha),
                        Color(0xFFEAF4FF).copy(alpha = 0.26f * env * alpha),
                        Color.Transparent
                    ),
                    startX = startX,
                    endX = endX
                ),
                style = Stroke(width = wispStroke, cap = StrokeCap.Round)
            )
        }
        i += 4
    }

    // 偶发 1–2 片失焦秋叶/银杏斜掠飞过窗框
    val leaves = OutdoorWeatherSpecs.WIND_LEAVES
    i = 0
    while (i < leaves.size) {
        val period = leaves[i]
        val phase = leaves[i + 1]
        val yStart = leaves[i + 2]
        val slopeY = leaves[i + 3]
        val sz = leaves[i + 4].dp.toPx()
        val isGinkgo = leaves[i + 5] > 0.5f
        val u = ((tSec + phase) % period) / period
        if (u < 0.34f) {
            val p = u / 0.34f
            val env = sin(p * PI).toFloat()
            val lx = (-0.12f + p * 1.24f) * w + midDx
            val ly = (yStart + p * slopeY + sin(p * 9.0 + phase).toFloat() * 0.045f) * h + midDy
            val wobbleRx = sz * (0.65f + 0.35f * kotlin.math.abs(cos(p * 11.0).toFloat()))
            val leafCol = if (isGinkgo) Color(0xFFD5B16A) else Color(0xFFB57C58)
            drawOval(
                brush = Brush.radialGradient(
                    colors = listOf(
                        leafCol.copy(alpha = 0.46f * env * alpha),
                        leafCol.copy(alpha = 0.16f * env * alpha),
                        Color.Transparent
                    ),
                    center = Offset(lx, ly),
                    radius = sz * 1.15f
                ),
                topLeft = Offset(lx - wobbleRx, ly - sz * 0.55f),
                size = Size(wobbleRx * 2f, sz * 1.10f)
            )
        }
        i += 6
    }
}

// =========================================================================
// 4. ❄ 下雪（SNOWY）：冷银灰雪空 + 14 远景雪尘 + 10 中景风摆雪片 + 4 近景奶油虚化雪斑 Bokeh
// =========================================================================

private fun DrawScope.drawSnowyWindowPane(
    tSec: Float,
    timelineP: Float,
    alpha: Float,
    bgDx: Float,
    bgDy: Float,
    midDx: Float,
    midDy: Float,
    frameDx: Float,
    frameDy: Float
) {
    val w = size.width
    val h = size.height
    val noonFactor = (1f - kotlin.math.abs(timelineP - 0.5f) * 2f).coerceIn(0f, 1f)
    val duskFactor = ((timelineP - 0.62f) / 0.38f).coerceIn(0f, 1f)

    val topSky = lerp(
        lerp(Color(0xFFB0BECB), Color(0xFFC8D4E0), noonFactor),
        Color(0xFF8392A4),
        duskFactor
    ).copy(alpha = 0.96f * alpha)
    val midSky = lerp(
        lerp(Color(0xFFD2DCE5), Color(0xFFE3EAF1), noonFactor),
        Color(0xFFAAB7C5),
        duskFactor
    ).copy(alpha = 0.96f * alpha)
    val lowSky = lerp(
        lerp(Color(0xFFE9EFF5), Color(0xFFF3F6FA), noonFactor),
        Color(0xFFC9D4DF),
        duskFactor
    ).copy(alpha = 0.97f * alpha)

    drawRect(
        brush = Brush.verticalGradient(
            0.00f to topSky,
            0.54f to midSky,
            1.00f to lowSky,
            startY = 0f,
            endY = h
        )
    )

    // 远景 14 枚极小慢飘雪尘（±14dp 视差）
    val far = OutdoorWeatherSpecs.SNOW_FAR
    var i = 0
    while (i < far.size) {
        val xSeed = far[i]
        val ySeed = far[i + 1]
        val rPx = far[i + 2].dp.toPx()
        val speed = far[i + 3]
        val swayAmp = far[i + 4]
        val phase = far[i + 5]
        val yNorm = (ySeed + tSec * speed) % 1.06f - 0.03f
        val xNorm = (xSeed + sin((tSec * 0.7f + phase).toDouble()).toFloat() * swayAmp + 1f) % 1f
        drawCircle(
            color = Color.White.copy(alpha = 0.52f * alpha),
            radius = rPx,
            center = Offset(xNorm * w + bgDx, yNorm * h + bgDy)
        )
        i += 6
    }

    // 中景 10 枚正弦风摆雪片（±8dp 视差）
    val mid = OutdoorWeatherSpecs.SNOW_MID
    i = 0
    while (i < mid.size) {
        val xSeed = mid[i]
        val ySeed = mid[i + 1]
        val rPx = mid[i + 2].dp.toPx()
        val speed = mid[i + 3]
        val swayAmp = mid[i + 4]
        val swayFreq = mid[i + 5]
        val phase = mid[i + 6]
        val yNorm = (ySeed + tSec * speed) % 1.08f - 0.04f
        val xNorm = (xSeed + sin((tSec * swayFreq + phase).toDouble()).toFloat() * swayAmp + 1f) % 1f
        val cx = xNorm * w + midDx
        val cy = yNorm * h + midDy
        drawCircle(
            brush = Brush.radialGradient(
                colors = listOf(
                    Color.White.copy(alpha = 0.86f * alpha),
                    Color(0xFFF0F7FF).copy(alpha = 0.36f * alpha),
                    Color.Transparent
                ),
                center = Offset(cx, cy),
                radius = rPx * 1.45f
            ),
            radius = rPx * 1.45f,
            center = Offset(cx, cy)
        )
        i += 7
    }

    // 近景 4 枚大号奶油虚化前景雪斑 Bokeh 缓擦玻璃飘过（±3dp 前景视差，无单粒子模糊滤波器）
    val near = OutdoorWeatherSpecs.SNOW_NEAR_BOKEH
    i = 0
    while (i < near.size) {
        val xSeed = near[i]
        val ySeed = near[i + 1]
        val rPx = near[i + 2].dp.toPx()
        val speed = near[i + 3]
        val swayAmp = near[i + 4]
        val phase = near[i + 5]
        val yNorm = (ySeed + tSec * speed) % 1.18f - 0.09f
        val xNorm = (xSeed + sin((tSec * 0.65f + phase).toDouble()).toFloat() * swayAmp + 1f) % 1f
        val cx = xNorm * w + frameDx
        val cy = yNorm * h + frameDy
        drawCircle(
            brush = Brush.radialGradient(
                colors = listOf(
                    Color(0xFFFFFEFA).copy(alpha = 0.34f * alpha),
                    Color(0xFFF2F7FC).copy(alpha = 0.14f * alpha),
                    Color.Transparent
                ),
                center = Offset(cx, cy),
                radius = rPx
            ),
            radius = rPx,
            center = Offset(cx, cy)
        )
        i += 6
    }
}

// =========================================================================
// 5. 🌙 夜晚（NIGHT）：深靛蓝夜空 + 极细银月 + 12 颗微星 + 失焦城市天际线呼吸灯斑 + 车灯流光拖尾
// =========================================================================

private fun DrawScope.drawNightWindowPane(
    tSec: Float,
    timelineP: Float,
    alpha: Float,
    bgDx: Float,
    bgDy: Float,
    midDx: Float,
    midDy: Float
) {
    val w = size.width
    val h = size.height
    val deepNight = (0.35f + timelineP * 0.65f).coerceIn(0f, 1f)

    val topSky = lerp(Color(0xFF14213D), Color(0xFF0A1122), deepNight).copy(alpha = 0.98f * alpha)
    val midSky = lerp(Color(0xFF1E3054), Color(0xFF14213D), deepNight).copy(alpha = 0.97f * alpha)
    val lowSky = lerp(Color(0xFF2E4266), Color(0xFF21314F), deepNight).copy(alpha = 0.96f * alpha)

    drawRect(
        brush = Brush.verticalGradient(
            0.00f to topSky,
            0.58f to midSky,
            1.00f to lowSky,
            startY = 0f,
            endY = h
        )
    )

    // 12 颗错开相位轻缓闪烁的高空微星（±14dp 远景视差）
    val stars = OutdoorWeatherSpecs.NIGHT_STARS
    var i = 0
    while (i < stars.size) {
        val sx = stars[i] * w + bgDx
        val sy = stars[i + 1] * h + bgDy
        val rPx = stars[i + 2].dp.toPx()
        val freq = stars[i + 3]
        val phase = stars[i + 4]
        val twinkle = 0.34f + 0.66f * (0.5f + 0.5f * sin((tSec * freq + phase).toDouble()).toFloat())
        drawCircle(
            color = Color(0xFFEAF3FF).copy(alpha = 0.72f * twinkle * alpha),
            radius = rPx,
            center = Offset(sx, sy)
        )
        i += 5
    }

    // 右上空一弯极细银月（大气微晕 + 几何月牙遮罩）
    val moonCx = w * 0.78f + bgDx
    val moonCy = h * 0.16f + bgDy
    val moonR = 11.dp.toPx()
    drawCircle(
        brush = Brush.radialGradient(
            colors = listOf(
                Color(0xFFDCEBFF).copy(alpha = 0.24f * alpha),
                Color(0xFFA8C6F0).copy(alpha = 0.08f * alpha),
                Color.Transparent
            ),
            center = Offset(moonCx, moonCy),
            radius = moonR * 3.1f
        ),
        radius = moonR * 3.1f,
        center = Offset(moonCx, moonCy)
    )
    drawCircle(
        color = Color(0xFFF3F7FF).copy(alpha = 0.90f * alpha),
        radius = moonR,
        center = Offset(moonCx, moonCy)
    )
    // 用夜空同色微偏移遮出一弯纤细银月
    drawCircle(
        color = lerp(topSky, midSky, 0.24f).copy(alpha = 0.98f * alpha),
        radius = moonR * 0.92f,
        center = Offset(moonCx - moonR * 0.34f, moonCy - moonR * 0.12f)
    )

    // 低饱和失焦城市天际线（±14dp 远景视差）
    val skyline = OutdoorWeatherSpecs.NIGHT_SKYLINE
    val buildingCol = Color(0xFF0E172A).copy(alpha = 0.74f * alpha)
    i = 0
    while (i < skyline.size) {
        val bx = skyline[i] * w + bgDx * 0.85f
        val bw = skyline[i + 1] * w
        val bh = skyline[i + 2] * h
        drawRect(
            color = buildingCol,
            topLeft = Offset(bx, h - bh + bgDy * 0.35f),
            size = Size(bw + 1f, bh + 18.dp.toPx())
        )
        i += 3
    }

    // 呼吸城市灯斑 Bokeh（±8dp 中景视差）
    val bokehs = OutdoorWeatherSpecs.NIGHT_CITY_BOKEH
    i = 0
    while (i < bokehs.size) {
        val cx = bokehs[i] * w + midDx * 0.7f
        val cy = bokehs[i + 1] * h + midDy * 0.4f
        val rPx = bokehs[i + 2].dp.toPx()
        val phase = bokehs[i + 3]
        val isWarm = bokehs[i + 4] > 0.5f
        val pulse = 0.74f + 0.26f * sin((tSec * 0.85f + phase).toDouble()).toFloat()
        val bCol = if (isWarm) Color(0xFFFFD599) else Color(0xFF9ACCF2)
        drawCircle(
            brush = Brush.radialGradient(
                colors = listOf(
                    bCol.copy(alpha = 0.36f * pulse * alpha),
                    bCol.copy(alpha = 0.11f * pulse * alpha),
                    Color.Transparent
                ),
                center = Offset(cx, cy),
                radius = rPx
            ),
            radius = rPx,
            center = Offset(cx, cy)
        )
        i += 5
    }

    // 地平线高度每隔几秒平稳划过的 1–2 道失焦车灯暖红/暖白流光拖尾
    val streaks = OutdoorWeatherSpecs.NIGHT_CAR_STREAKS
    i = 0
    while (i < streaks.size) {
        val period = streaks[i]
        val phase = streaks[i + 1]
        val yFrac = streaks[i + 2]
        val dirRight = streaks[i + 3] > 0f
        val isRedTail = streaks[i + 4] > 0.5f
        val u = ((tSec + phase) % period) / period
        if (u < 0.48f) {
            val p = u / 0.48f
            val env = sin(p * PI).toFloat()
            val len = w * 0.26f
            val headX = if (dirRight) (-0.18f + p * 1.38f) * w else (1.18f - p * 1.38f) * w
            val tailX = if (dirRight) headX - len else headX + len
            val sy = yFrac * h + midDy * 0.3f
            val coreCol = if (isRedTail) Color(0xFFFF7A6B) else Color(0xFFFFF0D1)
            val xLeft = minOf(headX, tailX) + midDx * 0.5f
            val xRight = maxOf(headX, tailX) + midDx * 0.5f
            drawLine(
                brush = Brush.horizontalGradient(
                    colors = if (dirRight) {
                        listOf(Color.Transparent, coreCol.copy(alpha = 0.52f * env * alpha), Color.White.copy(alpha = 0.72f * env * alpha))
                    } else {
                        listOf(Color.White.copy(alpha = 0.72f * env * alpha), coreCol.copy(alpha = 0.52f * env * alpha), Color.Transparent)
                    },
                    startX = xLeft,
                    endX = xRight
                ),
                start = Offset(xLeft, sy),
                end = Offset(xRight, sy),
                strokeWidth = 3.2.dp.toPx(),
                cap = StrokeCap.Round
            )
        }
        i += 5
    }
}

private fun DrawScope.drawSoftCloudBank(
    specs: FloatArray,
    stride: Int,
    tSec: Float,
    dx: Float,
    dy: Float,
    tint: Color,
    alphaMul: Float
) {
    val w = size.width
    val h = size.height
    var i = 0
    while (i < specs.size) {
        val xBase = specs[i]
        val yFrac = specs[i + 1]
        val rx = specs[i + 2] * w
        val ry = specs[i + 3] * h
        val speed = specs[i + 4]
        val baseAlpha = specs[i + 5] * alphaMul
        val travel = ((xBase + tSec * speed) % 1.56f) - 0.28f
        val cx = travel * w + dx
        val cy = yFrac * h + dy
        drawOval(
            brush = Brush.radialGradient(
                colors = listOf(
                    tint.copy(alpha = baseAlpha),
                    tint.copy(alpha = baseAlpha * 0.42f),
                    Color.Transparent
                ),
                center = Offset(cx, cy),
                radius = rx
            ),
            topLeft = Offset(cx - rx, cy - ry),
            size = Size(rx * 2f, ry * 2f)
        )
        i += stride
    }
}

private fun DrawScope.drawCornerFrost(
    center: Offset,
    radius: Float,
    color: Color,
    alpha: Float
) {
    drawCircle(
        brush = Brush.radialGradient(
            colors = listOf(
                color.copy(alpha = alpha),
                color.copy(alpha = alpha * 0.32f),
                Color.Transparent
            ),
            center = center,
            radius = radius
        ),
        radius = radius,
        center = center
    )
}

private fun blendTriColor(
    c0: Color, w0: Float,
    c1: Color, w1: Float,
    c2: Color, w2: Float
): Color {
    val sum = (w0 + w1 + w2).coerceAtLeast(0.0001f)
    return Color(
        red = ((c0.red * w0 + c1.red * w1 + c2.red * w2) / sum).coerceIn(0f, 1f),
        green = ((c0.green * w0 + c1.green * w1 + c2.green * w2) / sum).coerceIn(0f, 1f),
        blue = ((c0.blue * w0 + c1.blue * w1 + c2.blue * w2) / sum).coerceIn(0f, 1f),
        alpha = 1f
    )
}

private fun Long.toColor(): Color = Color(this)
