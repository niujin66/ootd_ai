package com.ootd.ai.ui.spatial

import com.ootd.ai.data.WeatherRequestPayload
import com.ootd.ai.ui.LayeredOutfitSelection
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.roundToInt

/**
 * 「出门（Go-Out）」五档克制高定建筑光影气象态（严禁卡通图标与土味特效）：
 * - [SUNNY]：晴天 5200K，左上斜切暖白日光 + 丁达尔光柱微尘 + 摇曳树影；
 * - [RAINY]：下雨 6600K，清冷漫射天光 + 倾斜雨幕 + AGSL 光学折射液态玻璃雨珠；
 * - [COLD_WIND]：大风 7000K，冷调疾走云层 + 气流风丝 + 右侧淡暖轮廓边光强化厚外套立体感；
 * - [SNOWY]：下雪 6800K，清冷漫射雪空 + 三层景深飘雪 + 自下而上冷白雪地反光补光；
 * - [NIGHT]：夜晚 3600K，暖廊主光 + 深靛蓝银月微星夜空 + 失焦城市灯斑与车灯流光。
 */
enum class WeatherMood(
    val displayName: String,
    val shortLabel: String,
    val symbol: String,
    val kelvin: Int,
    val defaultCity: String,
    val minTempC: Float,
    val maxTempC: Float,
    val eveningTempC: Float,
    val rainProb: Float,
    val conditionText: String
) {
    SUNNY(
        displayName = "晴天",
        shortLabel = "晴",
        symbol = "☀",
        kelvin = 5200,
        defaultCity = "杭州",
        minTempC = 13f,
        maxTempC = 23f,
        eveningTempC = 16f,
        rainProb = 0.05f,
        conditionText = "晴间多云"
    ),
    RAINY(
        displayName = "下雨",
        shortLabel = "雨",
        symbol = "☂",
        kelvin = 6600,
        defaultCity = "杭州",
        minTempC = 12f,
        maxTempC = 17f,
        eveningTempC = 13f,
        rainProb = 0.78f,
        conditionText = "小到中雨"
    ),
    COLD_WIND(
        displayName = "大风",
        shortLabel = "风",
        symbol = "༄",
        kelvin = 7000,
        defaultCity = "北京",
        minTempC = 7f,
        maxTempC = 14f,
        eveningTempC = 9f,
        rainProb = 0.15f,
        conditionText = "多云大风"
    ),
    SNOWY(
        displayName = "下雪",
        shortLabel = "雪",
        symbol = "❄",
        kelvin = 6800,
        defaultCity = "哈尔滨",
        minTempC = -6f,
        maxTempC = 1f,
        eveningTempC = -4f,
        rainProb = 0.65f,
        conditionText = "小到中雪"
    ),
    NIGHT(
        displayName = "夜晚",
        shortLabel = "夜",
        symbol = "☾",
        kelvin = 3600,
        defaultCity = "上海",
        minTempC = 11f,
        maxTempC = 19f,
        eveningTempC = 13f,
        rainProb = 0.10f,
        conditionText = "晴朗夜空"
    );

    /** 离线与现场答辩演示一键轮切：晴天 -> 下雨 -> 大风 -> 下雪 -> 夜晚 -> 晴天。 */
    fun next(): WeatherMood = when (this) {
        SUNNY -> RAINY
        RAINY -> COLD_WIND
        COLD_WIND -> SNOWY
        SNOWY -> NIGHT
        NIGHT -> SUNNY
    }
}

/**
 * 体感敏感度三态：与 `server/weather.py` 的 `_BASE_OUTERWEAR_TEMP_C = 18.0` 及
 * `_SENSITIVITY_OFFSET_C = {"cold": +4.0, "normal": 0.0, "hot": -3.0}` 100% 严格对齐。
 */
enum class WarmSensitivity(
    val apiValue: String,
    val label: String,
    val offsetC: Float
) {
    COLD("cold", "怕冷", 4.0f),
    NORMAL("normal", "正常", 0.0f),
    HOT("hot", "怕热", -3.0f);

    companion object {
        fun fromApiValue(raw: String?): WarmSensitivity = when (raw?.lowercase()) {
            "cold" -> COLD
            "hot" -> HOT
            else -> NORMAL
        }
    }
}

/** Filament 主光与补光的平滑插值目标快照（纯数值，零 Android 依赖）。 */
data class FilamentLightTarget(
    val mainR: Float,
    val mainG: Float,
    val mainB: Float,
    val mainIntensity: Float,
    val mainDirX: Float,
    val mainDirY: Float,
    val mainDirZ: Float,
    val fillR: Float,
    val fillG: Float,
    val fillB: Float,
    val fillIntensity: Float,
    val fillDirX: Float,
    val fillDirY: Float,
    val fillDirZ: Float
)

/** 昼夜温差时间轴计算结果。 */
data class DiurnalTimelineSnapshot(
    val progress: Float,
    val timeLabel: String,
    val tempC: Float,
    val thresholdC: Float,
    val shouldWearOuterwear: Boolean,
    val sunAngleDeg: Float
)

/**
 * 纯 Kotlin「出门」气象光影与昼夜温差穿脱判定引擎：
 * - 严格镜像 `server/weather.py` 的体感穿脱阈值（怕冷 22°C / 正常 18°C / 怕热 15°C）；
 * - 驱动 `08:00 (最低温) — 14:00 (最高温) — 21:00 (晚间温)` 滑块实时计算气温、窗光角度与是否自动隐藏/叠穿外套；
 * - 驱动 Filament 3D 灯光在室内画廊与四档建筑气象态之间平滑插值。
 */
object GoOutWeatherEngine {

    const val BASE_OUTERWEAR_TEMP_C = 18.0f

    val PURPOSE_OPTIONS = listOf("通勤", "约会", "逛街", "校园")

    fun outerwearThresholdC(sensitivity: WarmSensitivity): Float =
        BASE_OUTERWEAR_TEMP_C + sensitivity.offsetC

    /**
     * `progress ∈ [0f, 1f]`：
     * - `0.0f` = 08:00（早间最低温）
     * - `0.5f` = 14:00（午后最高温）
     * - `1.0f` = 21:00（晚间降温）
     */
    fun timeLabelFor(progress: Float): String {
        val p = progress.coerceIn(0f, 1f)
        val totalMinutes = if (p <= 0.5f) {
            8 * 60 + (p / 0.5f) * (6 * 60)
        } else {
            14 * 60 + ((p - 0.5f) / 0.5f) * (7 * 60)
        }.roundToInt()
        val hh = (totalMinutes / 60).coerceIn(0, 23)
        val mm = (totalMinutes % 60).coerceIn(0, 59)
        return "${hh.toString().padStart(2, '0')}:${mm.toString().padStart(2, '0')}"
    }

    fun temperatureAt(
        progress: Float,
        minTempC: Float,
        maxTempC: Float,
        eveningTempC: Float
    ): Float {
        val p = progress.coerceIn(0f, 1f)
        val temp = if (p <= 0.5f) {
            val t = p / 0.5f
            val ease = (1.0 - cos(t * PI)) * 0.5
            minTempC + (maxTempC - minTempC) * ease.toFloat()
        } else {
            val t = (p - 0.5f) / 0.5f
            val ease = (1.0 - cos(t * PI)) * 0.5
            maxTempC + (eveningTempC - maxTempC) * ease.toFloat()
        }
        return (temp * 10f).roundToInt() / 10f
    }

    /**
     * 决定当前气温下是否需要穿戴 `outerwear` 外套槽位：
     * - 晴天 / 大风 / 夜晚：`tempC <= thresholdC`（怕冷 22°C、正常 18°C、怕热 15°C）；
     * - 下雨：因降雨与湿度体感偏凉，舒适阈值宽容上浮 `+2.5°C` 建议穿防风外套；
     * - 下雪：雪天风寒湿冷偏置 `+6.0°C`，强建议穿厚大衣或羽绒外套。
     */
    fun shouldWearOuterwear(
        tempC: Float,
        sensitivity: WarmSensitivity,
        mood: WeatherMood
    ): Boolean {
        val threshold = outerwearThresholdC(sensitivity)
        val effectiveThreshold = when (mood) {
            WeatherMood.RAINY -> threshold + 2.5f
            WeatherMood.SNOWY -> threshold + 6.0f
            else -> threshold
        }
        return tempC <= effectiveThreshold
    }

    /** 窗光投影角度（08:00 晨光低斜 26° -> 14:00 午后高斜 44° -> 21:00 暮色低角 20°）。 */
    fun sunBeamAngleDeg(progress: Float): Float {
        val p = progress.coerceIn(0f, 1f)
        return if (p <= 0.5f) {
            26f + (p / 0.5f) * 18f
        } else {
            44f - ((p - 0.5f) / 0.5f) * 24f
        }
    }

    fun evaluateTimeline(
        progress: Float,
        mood: WeatherMood,
        sensitivity: WarmSensitivity
    ): DiurnalTimelineSnapshot {
        val p = progress.coerceIn(0f, 1f)
        val temp = temperatureAt(p, mood.minTempC, mood.maxTempC, mood.eveningTempC)
        val threshold = outerwearThresholdC(sensitivity)
        return DiurnalTimelineSnapshot(
            progress = p,
            timeLabel = timeLabelFor(p),
            tempC = temp,
            thresholdC = threshold,
            shouldWearOuterwear = shouldWearOuterwear(temp, sensitivity, mood),
            sunAngleDeg = sunBeamAngleDeg(p)
        )
    }

    fun buildWeatherPayload(
        mood: WeatherMood,
        timelineProgress: Float
    ): WeatherRequestPayload {
        val currentTemp = temperatureAt(timelineProgress, mood.minTempC, mood.maxTempC, mood.eveningTempC)
        return WeatherRequestPayload(
            city = mood.defaultCity,
            tempC = currentTemp.toDouble(),
            tempMinC = mood.minTempC.toDouble(),
            tempMaxC = mood.maxTempC.toDouble(),
            rainProb = mood.rainProb.toDouble(),
            condition = mood.conditionText
        )
    }

    /** 离线或本地旧衣对比时的尺码余量步进基准（有服务端 `/v1/fit/evaluate` 或 `easeCm` 时优先使用真实值）。 */
    fun estimateSizeEaseMetrics(size: String): CompareEaseMetrics = when (size.uppercase()) {
        "S" -> CompareEaseMetrics(shoulderCm = 1.2, chestCm = 2.8, waistHipCm = 2.2)
        "L" -> CompareEaseMetrics(shoulderCm = 2.6, chestCm = 6.2, waistHipCm = 5.2)
        "XL" -> CompareEaseMetrics(shoulderCm = 3.3, chestCm = 8.2, waistHipCm = 6.8)
        else -> CompareEaseMetrics(shoulderCm = 1.8, chestCm = 4.2, waistHipCm = 3.4)
    }

    private fun lerp(a: Float, b: Float, t: Float): Float = a + (b - a) * t

    /**
     * 平滑插值室内画廊灯光与五档高定建筑气象灯光（同步结合早晚时间轴日照角与明暗变化）。
     */
    fun resolveFilamentLight(
        goOutProgress: Float,
        mood: WeatherMood,
        timelineProgress: Float,
        isDarkIndoor: Boolean = false
    ): FilamentLightTarget {
        val t = goOutProgress.coerceIn(0f, 1f)
        val p = timelineProgress.coerceIn(0f, 1f)

        val indoor = if (isDarkIndoor) {
            FilamentLightTarget(
                mainR = 1.00f, mainG = 0.96f, mainB = 0.90f, mainIntensity = 16_000f,
                mainDirX = 0.40f, mainDirY = -0.52f, mainDirZ = -0.75f,
                fillR = 0.78f, fillG = 0.89f, fillB = 1.00f, fillIntensity = 8_600f,
                fillDirX = -0.56f, fillDirY = -0.20f, fillDirZ = 0.80f
            )
        } else {
            FilamentLightTarget(
                mainR = 1.00f, mainG = 0.975f, mainB = 0.935f, mainIntensity = 19_500f,
                mainDirX = 0.46f, mainDirY = -0.56f, mainDirZ = -0.69f,
                fillR = 0.90f, fillG = 0.955f, fillB = 1.00f, fillIntensity = 11_200f,
                fillDirX = -0.54f, fillDirY = -0.22f, fillDirZ = 0.81f
            )
        }

        // 时间轴驱动日光高度、斜度与色温变化（清晨清冷偏低 → 正午通透高斜 → 傍晚蜜桃暮暖）
        val noonFactor = (1f - kotlin.math.abs(p - 0.5f) * 2f).coerceIn(0f, 1f)
        val eveningFactor = ((p - 0.55f) / 0.45f).coerceIn(0f, 1f)
        val sunDirY = lerp(-0.46f, -0.68f, noonFactor)
        val sunDirX = lerp(0.56f, 0.34f, p)

        val outdoor = when (mood) {
            WeatherMood.SUNNY -> FilamentLightTarget(
                // 5200K 左上斜切暖白日光，傍晚带蜜桃晚霞余温
                mainR = 1.00f,
                mainG = lerp(0.95f, 0.97f, noonFactor) - eveningFactor * 0.06f,
                mainB = lerp(0.89f, 0.92f, noonFactor) - eveningFactor * 0.14f,
                mainIntensity = lerp(19_400f, 23_200f, noonFactor) - eveningFactor * 1_600f,
                mainDirX = sunDirX, mainDirY = sunDirY, mainDirZ = -0.64f,
                fillR = lerp(0.88f, 0.94f, eveningFactor),
                fillG = lerp(0.95f, 0.90f, eveningFactor),
                fillB = lerp(1.00f, 0.88f, eveningFactor),
                fillIntensity = lerp(9_800f, 11_000f, noonFactor),
                fillDirX = -0.52f, fillDirY = -0.24f, fillDirZ = 0.82f
            )
            WeatherMood.RAINY -> FilamentLightTarget(
                // 6600K 清冷柔和漫射天光（早晚偏暮灰，午间更通透）
                mainR = lerp(0.84f, 0.89f, noonFactor),
                mainG = lerp(0.91f, 0.95f, noonFactor),
                mainB = 1.00f,
                mainIntensity = lerp(15_200f, 17_800f, noonFactor),
                mainDirX = 0.34f, mainDirY = lerp(-0.56f, -0.66f, noonFactor), mainDirZ = -0.68f,
                fillR = 0.84f, fillG = 0.92f, fillB = 1.00f,
                fillIntensity = lerp(12_200f, 14_000f, noonFactor),
                fillDirX = -0.48f, fillDirY = -0.32f, fillDirZ = 0.81f
            )
            WeatherMood.COLD_WIND -> FilamentLightTarget(
                // 7000K 大风多云主光 + 右侧淡暖轮廓边光，强化厚外套立体廓形
                mainR = lerp(0.81f, 0.86f, noonFactor),
                mainG = lerp(0.90f, 0.94f, noonFactor),
                mainB = 1.00f,
                mainIntensity = lerp(16_800f, 19_400f, noonFactor),
                mainDirX = 0.44f, mainDirY = lerp(-0.48f, -0.58f, noonFactor), mainDirZ = -0.71f,
                fillR = 1.00f, fillG = 0.90f, fillB = 0.78f,
                fillIntensity = lerp(12_400f, 13_800f, noonFactor),
                fillDirX = -0.68f, fillDirY = -0.18f, fillDirZ = 0.71f
            )
            WeatherMood.SNOWY -> FilamentLightTarget(
                // 6800K 清冷漫射雪天主光 + 自下而上柔和冷白雪地反光补光（fillDirY > 0），强化大衣/羽绒服立体感
                mainR = lerp(0.85f, 0.89f, noonFactor),
                mainG = lerp(0.92f, 0.95f, noonFactor),
                mainB = 1.00f,
                mainIntensity = lerp(16_600f, 19_400f, noonFactor),
                mainDirX = lerp(0.42f, 0.30f, p), mainDirY = lerp(-0.54f, -0.66f, noonFactor), mainDirZ = -0.66f,
                fillR = 0.91f, fillG = 0.96f, fillB = 1.00f,
                fillIntensity = lerp(13_400f, 15_200f, noonFactor),
                fillDirX = -0.36f, fillDirY = 0.46f, fillDirZ = -0.81f
            )
            WeatherMood.NIGHT -> FilamentLightTarget(
                // 3600K 暖廊主光 + 深靛蓝远景微冷补光，检验夜间出街深浅色穿搭
                mainR = 1.00f, mainG = 0.83f, mainB = 0.64f,
                mainIntensity = 16_400f,
                mainDirX = 0.38f, mainDirY = -0.50f, mainDirZ = -0.78f,
                fillR = 0.46f, fillG = 0.58f, fillB = 0.92f, fillIntensity = 7_600f,
                fillDirX = -0.58f, fillDirY = -0.16f, fillDirZ = 0.80f
            )
        }

        return FilamentLightTarget(
            mainR = lerp(indoor.mainR, outdoor.mainR, t),
            mainG = lerp(indoor.mainG, outdoor.mainG, t),
            mainB = lerp(indoor.mainB, outdoor.mainB, t),
            mainIntensity = lerp(indoor.mainIntensity, outdoor.mainIntensity, t),
            mainDirX = lerp(indoor.mainDirX, outdoor.mainDirX, t),
            mainDirY = lerp(indoor.mainDirY, outdoor.mainDirY, t),
            mainDirZ = lerp(indoor.mainDirZ, outdoor.mainDirZ, t),
            fillR = lerp(indoor.fillR, outdoor.fillR, t),
            fillG = lerp(indoor.fillG, outdoor.fillG, t),
            fillB = lerp(indoor.fillB, outdoor.fillB, t),
            fillIntensity = lerp(indoor.fillIntensity, outdoor.fillIntensity, t),
            fillDirX = lerp(indoor.fillDirX, outdoor.fillDirX, t),
            fillDirY = lerp(indoor.fillDirY, outdoor.fillDirY, t),
            fillDirZ = lerp(indoor.fillDirZ, outdoor.fillDirZ, t)
        )
    }

    /** 两个 Filament 灯光目标之间的线性插值（供 600ms 切换天气平滑溶变复用）。 */
    fun lerpFilamentLight(a: FilamentLightTarget, b: FilamentLightTarget, t: Float): FilamentLightTarget {
        val k = t.coerceIn(0f, 1f)
        return FilamentLightTarget(
            mainR = lerp(a.mainR, b.mainR, k),
            mainG = lerp(a.mainG, b.mainG, k),
            mainB = lerp(a.mainB, b.mainB, k),
            mainIntensity = lerp(a.mainIntensity, b.mainIntensity, k),
            mainDirX = lerp(a.mainDirX, b.mainDirX, k),
            mainDirY = lerp(a.mainDirY, b.mainDirY, k),
            mainDirZ = lerp(a.mainDirZ, b.mainDirZ, k),
            fillR = lerp(a.fillR, b.fillR, k),
            fillG = lerp(a.fillG, b.fillG, k),
            fillB = lerp(a.fillB, b.fillB, k),
            fillIntensity = lerp(a.fillIntensity, b.fillIntensity, k),
            fillDirX = lerp(a.fillDirX, b.fillDirX, k),
            fillDirY = lerp(a.fillDirY, b.fillDirY, k),
            fillDirZ = lerp(a.fillDirZ, b.fillDirZ, k)
        )
    }
}

/**
 * 轻量人台「M/L 码 & 混搭对比」状态机（零双 3D 渲染管线、零显存翻倍）：
 * - 冻结快照 A（尺码、衣物组合、肩/胸/腰臀三项数值及纯净舞台静态帧）；
 * - 支持左右拖细线分割对照（`splitFraction ∈ [0.10f, 0.90f]`）、顶部秒切尺码、不退出对比更换对照单品、
 *   按住全屏看 A 与一键决策「就选 A / 就选 B」。
 */
data class CompareEaseMetrics(
    val shoulderCm: Double = 1.8,
    val chestCm: Double = 4.2,
    val waistHipCm: Double = 3.4
)

data class CompareMetricDelta(
    val label: String,
    val aCm: Double,
    val bCm: Double,
    val deltaCm: Double,
    val verdict: String,
    val isTightWarning: Boolean
)

enum class CompareChoice {
    SNAPSHOT_A,
    CURRENT_B
}

data class CompareDecisionResult(
    val choice: CompareChoice,
    val appliedSelection: LayeredOutfitSelection?,
    val appliedSizesBySlot: Map<String, String>?,
    val nextState: MannequinCompareState
)

data class CompareSnapshotA(
    val label: String,
    val sizeLabel: String,
    val easeSummary: String,
    val selection: LayeredOutfitSelection,
    val sizesBySlot: Map<String, String>,
    val shoulderCm: Double = 1.8,
    val chestCm: Double = 4.2,
    val waistHipCm: Double = 3.4
) {
    val easeMetrics: CompareEaseMetrics
        get() = CompareEaseMetrics(shoulderCm = shoulderCm, chestCm = chestCm, waistHipCm = waistHipCm)
}

data class MannequinCompareState(
    val active: Boolean = false,
    val snapshotA: CompareSnapshotA? = null,
    val showingSnapshotAOnLiveStage: Boolean = false,
    val splitFraction: Float = 0.50f,
    val garmentPickerOpen: Boolean = false
)

object MannequinCompareReducer {

    private fun round1(v: Double): Double = kotlin.math.round(v * 10.0) / 10.0

    fun captureAndStart(
        label: String,
        sizeLabel: String,
        easeSummary: String,
        selection: LayeredOutfitSelection,
        sizesBySlot: Map<String, String>,
        shoulderCm: Double = 1.8,
        chestCm: Double = 4.2,
        waistHipCm: Double = 3.4
    ): MannequinCompareState = MannequinCompareState(
        active = true,
        snapshotA = CompareSnapshotA(
            label = label,
            sizeLabel = sizeLabel,
            easeSummary = easeSummary,
            selection = selection,
            sizesBySlot = sizesBySlot.toMap(),
            shoulderCm = round1(shoulderCm),
            chestCm = round1(chestCm),
            waistHipCm = round1(waistHipCm)
        ),
        showingSnapshotAOnLiveStage = false,
        splitFraction = 0.50f,
        garmentPickerOpen = false
    )

    fun updateSplit(state: MannequinCompareState, fraction: Float): MannequinCompareState =
        if (!state.active) state else state.copy(splitFraction = fraction.coerceIn(0.10f, 0.90f))

    fun setPeekingA(state: MannequinCompareState, peeking: Boolean): MannequinCompareState =
        if (!state.active || state.snapshotA == null) state
        else state.copy(showingSnapshotAOnLiveStage = peeking)

    fun toggleGarmentPicker(state: MannequinCompareState, open: Boolean? = null): MannequinCompareState =
        if (!state.active) state
        else state.copy(garmentPickerOpen = open ?: !state.garmentPickerOpen)

    /** 计算快照 A 与当前 B 的肩宽 / 胸围 / 腰臀余量差值及直观中文决策结论。 */
    fun computeEaseDeltas(
        snapshotA: CompareSnapshotA,
        currentB: CompareEaseMetrics
    ): List<CompareMetricDelta> {
        fun buildItem(label: String, a: Double, b: Double, tightFloor: Double): CompareMetricDelta {
            val ra = round1(a)
            val rb = round1(b)
            val d = round1(rb - ra)
            val tight = rb < tightFloor || d <= -0.3
            val verdict = when {
                rb < tightFloor -> "偏紧"
                d >= 0.3 -> "更舒展"
                d <= -0.3 -> "偏紧"
                else -> "基本一致"
            }
            return CompareMetricDelta(
                label = label,
                aCm = ra,
                bCm = rb,
                deltaCm = d,
                verdict = verdict,
                isTightWarning = tight
            )
        }
        return listOf(
            buildItem("肩宽", snapshotA.shoulderCm, currentB.shoulderCm, tightFloor = 0.6),
            buildItem("胸围", snapshotA.chestCm, currentB.chestCm, tightFloor = 1.4),
            buildItem("腰臀", snapshotA.waistHipCm, currentB.waistHipCm, tightFloor = 1.2)
        )
    }

    /** 选码决策「就选 A」：返回快照 A 的造型与尺码映射，并干净退出对比态。 */
    fun chooseA(state: MannequinCompareState): CompareDecisionResult = CompareDecisionResult(
        choice = CompareChoice.SNAPSHOT_A,
        appliedSelection = state.snapshotA?.selection,
        appliedSizesBySlot = state.snapshotA?.sizesBySlot,
        nextState = MannequinCompareState()
    )

    /** 选码决策「就选 B」：保留当前 B 造型与尺码，并干净退出对比态。 */
    fun chooseB(state: MannequinCompareState): CompareDecisionResult = CompareDecisionResult(
        choice = CompareChoice.CURRENT_B,
        appliedSelection = null,
        appliedSizesBySlot = null,
        nextState = MannequinCompareState()
    )

    fun exit(): MannequinCompareState = MannequinCompareState()
}

/**
 * 语音播报脚本生成器（纯 Kotlin，便于单测验证无障碍语义完整性）。
 */
object SpatialAccessibilityNarrator {

    fun announceFocusMode(mode: StageFocusMode, rackMode: RackContextMode): String = when (mode) {
        StageFocusMode.MANNEQUIN_FRONT -> "回到试衣人台了，单指滑动就能转着看全身。"
        StageFocusMode.RACK_FRONT -> when (rackMode) {
            RackContextMode.SHOP_NEW -> "现在在逛新衣，点喜欢的衣服可以 3D 细看，也能直接上台试穿。"
            RackContextMode.MY_WARDROBE_AI -> "现在在我的衣架，左右滑动挑衣服，滑到头往右拉还能看待试新款和 AI 推荐。"
        }
    }

    fun announceGoOutEntered(
        mood: WeatherMood,
        snapshot: DiurnalTimelineSnapshot,
        sensitivity: WarmSensitivity,
        outfitSummary: String
    ): String {
        val layerAdvice = when {
            mood == WeatherMood.SNOWY && snapshot.shouldWearOuterwear -> "下雪偏冷，建议穿厚外套保暖。"
            snapshot.shouldWearOuterwear -> "有点凉，建议加件外套。"
            else -> "温度挺舒服，单穿正好。"
        }
        return "已打开出门天气试穿，${mood.defaultCity}${mood.displayName}，${snapshot.timeLabel}大概${snapshot.tempC.roundToInt()}度，按你选的${sensitivity.label}来算，$layerAdvice 现在穿的是：$outfitSummary。"
    }

    fun announceTimelineOuterwearChange(
        snapshot: DiurnalTimelineSnapshot,
        outerwearName: String?
    ): String = if (snapshot.shouldWearOuterwear) {
        val name = outerwearName?.takeIf { it.isNotBlank() } ?: "外套"
        "调到${snapshot.timeLabel}了，气温降到${snapshot.tempC.roundToInt()}度，已经帮你穿上$name。"
    } else {
        "调到${snapshot.timeLabel}了，气温升到${snapshot.tempC.roundToInt()}度，单穿正好，先帮你收起外套了。"
    }

    fun announceFitEase(
        statusLabel: String,
        shoulderCm: Double,
        chestCm: Double,
        waistHipCm: Double,
        hasOuterwear: Boolean
    ): String {
        val layerText = if (hasOuterwear) "现在穿着外套" else "现在是单穿"
        val tip = if (statusLabel == "偏紧") "，有点紧，建议换大一码更舒服。" else "，穿起来比较舒服。"
        return "这身试穿$statusLabel。肩宽留了${String.format("%.1f", shoulderCm)}厘米，胸围留了${String.format("%.1f", chestCm)}厘米，腰臀留了${String.format("%.1f", waistHipCm)}厘米。$layerText$tip"
    }

    fun announceCompareDelta(
        snapshotA: CompareSnapshotA,
        currentBSizeLabel: String,
        deltas: List<CompareMetricDelta>
    ): String {
        val detail = deltas.joinToString("，") { item ->
            val sign = if (item.deltaCm >= 0) "多出" else "少了"
            "${item.label}余量${String.format("%.1f", item.bCm)}厘米，比原方案$sign${String.format("%.1f", kotlin.math.abs(item.deltaCm))}厘米（${item.verdict}）"
        }
        return "两套对比：原方案是${snapshotA.sizeLabel}，现在是${currentBSizeLabel}。$detail。"
    }
}
