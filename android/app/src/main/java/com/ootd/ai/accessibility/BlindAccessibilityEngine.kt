package com.ootd.ai.accessibility

import android.content.Context
import android.os.Build
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.speech.tts.TextToSpeech
import com.ootd.ai.data.GarmentOption
import java.util.Locale

enum class HapticCue {
    TAP,       // 轻触确认
    SUCCESS,   // 双轻快震动（配搭完成 / 登录成功）
    SWITCH,    // 切页 / 切换单品
    WARNING    // 长震警告（缺下装 / 撞色 / 报错）
}

/** 盲人衣物手感辨识档案：教视障用户用手摸就能从衣柜里找出对应这件衣服。 */
data class TactileGarmentProfile(
    val displayName: String,
    val colorName: String,
    val colorTone: String,       // "dark" | "light" | "neutral" | "blue"
    val tactileCue: String,      // 摸衣识别法
    val styleSummary: String,
    val seasonHint: String
)

/** 纯 JVM 盲人穿搭口述与配色体检引擎（便于单元测试，零外部依赖）。 */
object OutfitAudioNarrator {

    fun tactileProfileFor(garment: GarmentOption): TactileGarmentProfile {
        val id = garment.assetId.lowercase(Locale.ROOT)
        val name = garment.label.ifBlank { garment.assetId }
        return when {
            id == "top-001" || name.contains("炭黑") -> TactileGarmentProfile(
                displayName = "炭黑重磅短袖",
                colorName = "深炭黑色",
                colorTone = "dark",
                tactileCue = "厚实纯棉布料，短袖，表面光滑没有印花凹凸，领口罗纹比较紧实厚重",
                styleSummary = "利落百搭、沉稳显瘦",
                seasonHint = "春夏单穿或秋冬打底"
            )
            id == "top-002" || name.contains("印花") || name.contains("白") -> TactileGarmentProfile(
                displayName = "浅灰白印花短袖",
                colorName = "浅灰白色",
                colorTone = "light",
                tactileCue = "柔软轻薄双纱纯棉，短袖，胸前摸上去能感觉到轻微的印花图案质感",
                styleSummary = "清爽干净、提亮气色",
                seasonHint = "春夏单穿或叠穿内搭"
            )
            id == "top-003" || name.contains("衬衫") -> TactileGarmentProfile(
                displayName = "雾霾蓝牛津纺长袖衬衫",
                colorName = "柔和雾霾蓝色",
                colorTone = "blue",
                tactileCue = "长袖，领口有硬挺翻领，胸前正中有一排纽扣，布料有细密的牛津纺颗粒手感",
                styleSummary = "斯文知性、通勤正式",
                seasonHint = "春秋单穿或作冬季内搭"
            )
            id == "outer-001" || name.contains("卫衣") -> TactileGarmentProfile(
                displayName = "藏青连帽卫衣",
                colorName = "深藏青色",
                colorTone = "blue",
                tactileCue = "厚实柔软卫衣棉，背后能摸到连体帽子，领口有抽绳，下摆和袖口带松紧罗纹",
                styleSummary = "休闲有层次感、保暖舒适",
                seasonHint = "微凉天气或秋冬外穿"
            )
            id == "outer-002" || name.contains("夹克") -> TactileGarmentProfile(
                displayName = "深灰立领拉链夹克",
                colorName = "哑光深灰色",
                colorTone = "dark",
                tactileCue = "面料微滑防风、偏挺括，正中间有冰凉的金属拉链，领口是直立的立领，背后没有帽子",
                styleSummary = "干练利落、都市通勤",
                seasonHint = "早晚起风或春秋防风外穿"
            )
            id == "bottom-001" || name.contains("工装") || name.contains("米白") -> TactileGarmentProfile(
                displayName = "米白直筒工装长裤",
                colorName = "温暖米白色",
                colorTone = "light",
                tactileCue = "偏厚实的水洗斜纹棉布，裤腿宽松直筒，腰头挺括",
                styleSummary = "松弛自然、明亮柔和",
                seasonHint = "四季百搭"
            )
            id == "bottom-002" || name.contains("牛仔") -> TactileGarmentProfile(
                displayName = "深靛蓝直筒牛仔裤",
                colorName = "复古深靛蓝色",
                colorTone = "blue",
                tactileCue = "粗粝硬挺的丹宁牛仔布，缝线摸上去有明显的立体凸起棱感，腰部有金属纽扣",
                styleSummary = "经典耐看、休闲有型",
                seasonHint = "四季百搭"
            )
            id == "bottom-003" || name.contains("西裤") -> TactileGarmentProfile(
                displayName = "炭灰九分微阔西裤",
                colorName = "沉稳炭灰色",
                colorTone = "dark",
                tactileCue = "布料顺滑垂坠、摸起来细腻微凉，腰头平直，裤长略短到脚踝上方",
                styleSummary = "修长挺拔、正式得体",
                seasonHint = "通勤约会优选"
            )
            else -> TactileGarmentProfile(
                displayName = name,
                colorName = if (name.contains("浅") || name.contains("白") || name.contains("米")) "浅色系" else "百搭中性色",
                colorTone = "neutral",
                tactileCue = "槽位属于${slotChinese(garment.slot)}，可在衣柜对应分区按长度摸取",
                styleSummary = "日常百搭",
                seasonHint = "按当日气温选择"
            )
        }
    }

    fun slotChinese(slot: String): String = when (slot) {
        "inner_top" -> "上身内搭"
        "outerwear" -> "外套"
        "bottom" -> "下装裤子"
        else -> "衣物"
    }

    /** 完整播报当前搭配（颜色 + 层次 + 配色协调体检）。 */
    fun narrateCurrentOutfit(worn: List<GarmentOption>): String {
        if (worn.isEmpty()) {
            return "你当前还没有穿选任何衣服。可以点击下方的「一键语音配搭」，由衣序直接为你配好一整套并告诉你怎么摸出每一件。"
        }
        val inner = worn.firstOrNull { it.slot == "inner_top" }
        val outer = worn.firstOrNull { it.slot == "outerwear" }
        val bottom = worn.firstOrNull { it.slot == "bottom" }

        val parts = mutableListOf<String>()
        parts += "为你播报当前全身穿搭，一共 ${worn.size} 件单品。"
        if (inner != null) {
            val p = tactileProfileFor(inner)
            parts += "上身内搭是${p.colorName}的${p.displayName}，风格${p.styleSummary}。"
        }
        if (outer != null) {
            val p = tactileProfileFor(outer)
            parts += "外搭一件${p.colorName}的${p.displayName}，风格${p.styleSummary}。"
        }
        if (bottom != null) {
            val p = tactileProfileFor(bottom)
            parts += "下装搭配${p.colorName}的${p.displayName}。"
        }

        // 配色和谐度与完整性体检
        val warnings = mutableListOf<String>()
        if (inner == null && outer == null) warnings += "注意，当前缺少上衣"
        if (bottom == null) warnings += "注意，当前还没有搭配下装裤子，出门前请补选一条长裤"

        if (warnings.isNotEmpty()) {
            parts += warnings.joinToString("；") + "。"
        } else {
            val tones = worn.map { tactileProfileFor(it).colorTone }.toSet()
            val harmony = when {
                "light" in tones && ("dark" in tones || "blue" in tones) ->
                    "配色体检优秀：深浅明暗对比非常协调，清爽耐看，出门完全不会出错。"
                tones.size == 1 && "dark" in tones ->
                    "配色体检良好：全深色极简同色系，沉稳利落、显高显瘦，如果想更柔和可以把内搭或裤子换成浅色。"
                tones.size == 1 && "light" in tones ->
                    "配色体检良好：整体浅色系柔和明亮，适合晴朗日常，注意防污。"
                else ->
                    "配色体检良好：中性色与蓝灰系过渡自然，日常通勤和出门都很得体。"
            }
            parts += harmony
        }
        return parts.joinToString("")
    }

    /** 独创「摸衣手感指南」：告诉盲人如何仅凭双手触感从衣柜中找出每一件。 */
    fun narrateTactileFindingGuide(worn: List<GarmentOption>): String {
        if (worn.isEmpty()) {
            return "当前还没有选定搭配。请先选一套衣服，我再逐件告诉你怎么用手摸出来。"
        }
        val sb = StringBuilder("为你播报衣柜摸衣手感指南，按穿衣顺序找这 ${worn.size} 件：")
        val ordered = worn.sortedBy {
            when (it.slot) {
                "inner_top" -> 1
                "bottom" -> 2
                "outerwear" -> 3
                else -> 4
            }
        }
        ordered.forEachIndexed { idx, g ->
            val p = tactileProfileFor(g)
            sb.append("第 ${idx + 1} 件，${slotChinese(g.slot)}，${p.displayName}。手感特征：${p.tactileCue}。")
        }
        sb.append("全部播报完毕，你可以点下方按钮重新收听。")
        return sb.toString()
    }

    /** 针对四大日常场景一键智能选出最稳妥的搭配（优先匹配现有目录真实单品）。 */
    fun recommendPresetForOccasion(occasionKey: String, available: List<GarmentOption>): Pair<List<GarmentOption>, String> {
        fun pick(vararg preferredIds: String, fallbackSlot: String): GarmentOption? {
            for (pid in preferredIds) {
                val hit = available.firstOrNull { it.assetId.equals(pid, ignoreCase = true) }
                if (hit != null) return hit
            }
            return available.firstOrNull { it.slot == fallbackSlot }
        }

        val chosen = mutableListOf<GarmentOption>()
        val intro = when (occasionKey) {
            "commute" -> {
                pick("top-003", "top-001", fallbackSlot = "inner_top")?.let { chosen += it }
                pick("outer-002", "outer-001", fallbackSlot = "outerwear")?.let { chosen += it }
                pick("bottom-003", "bottom-002", fallbackSlot = "bottom")?.let { chosen += it }
                "已为你配好「上班通勤」方案：干练稳重、深浅有度。"
            }
            "casual" -> {
                pick("top-002", "top-001", fallbackSlot = "inner_top")?.let { chosen += it }
                pick("bottom-002", "bottom-001", fallbackSlot = "bottom")?.let { chosen += it }
                "已为你配好「轻松出门」方案：清爽舒服、零出错日常感。"
            }
            "warm" -> {
                pick("top-001", "top-002", fallbackSlot = "inner_top")?.let { chosen += it }
                pick("outer-001", "outer-002", fallbackSlot = "outerwear")?.let { chosen += it }
                pick("bottom-001", "bottom-002", fallbackSlot = "bottom")?.let { chosen += it }
                "已为你配好「天凉保暖」方案：厚实叠穿，领口和前襟有层次不臃肿。"
            }
            else -> {
                pick("top-002", "top-003", fallbackSlot = "inner_top")?.let { chosen += it }
                pick("outer-001", "outer-002", fallbackSlot = "outerwear")?.let { chosen += it }
                pick("bottom-001", "bottom-003", fallbackSlot = "bottom")?.let { chosen += it }
                "已为你配好「体面约会」方案：柔和明亮、气质大方。"
            }
        }
        return chosen to (intro + narrateCurrentOutfit(chosen))
    }
}

/**
 * 原生 Android 盲人语音 + 分级震动控制器（封装 TextToSpeech 与 Vibrator，纯离线零延迟）。
 */
class BlindModeController(context: Context) {
    private val appContext = context.applicationContext
    private var ttsReady = false
    private var speechRate = 1.0f
    private var pendingSpeech: String? = null
    private var tts: TextToSpeech? = null

    init {
        runCatching {
            tts = TextToSpeech(appContext) { status ->
                if (status == TextToSpeech.SUCCESS) {
                    val engine = tts ?: return@TextToSpeech
                    val zhRes = engine.setLanguage(Locale.SIMPLIFIED_CHINESE)
                    if (zhRes == TextToSpeech.LANG_MISSING_DATA || zhRes == TextToSpeech.LANG_NOT_SUPPORTED) {
                        engine.setLanguage(Locale.CHINA)
                    }
                    engine.setSpeechRate(speechRate)
                    ttsReady = true
                    pendingSpeech?.let { msg ->
                        pendingSpeech = null
                        engine.speak(msg, TextToSpeech.QUEUE_FLUSH, null, "ootd_blind_init")
                    }
                }
            }
        }
    }

    fun setSpeechRate(rate: Float) {
        speechRate = rate.coerceIn(0.6f, 1.5f)
        runCatching { tts?.setSpeechRate(speechRate) }
    }

    fun speak(text: String, flush: Boolean = true) {
        if (text.isBlank()) return
        if (!ttsReady) {
            pendingSpeech = text
            return
        }
        val mode = if (flush) TextToSpeech.QUEUE_FLUSH else TextToSpeech.QUEUE_ADD
        runCatching {
            tts?.setSpeechRate(speechRate)
            tts?.speak(text, mode, null, "ootd_blind_${System.currentTimeMillis()}")
        }
    }

    fun stopSpeaking() {
        pendingSpeech = null
        runCatching { tts?.stop() }
    }

    fun vibrate(cue: HapticCue, strength: String) {
        if (strength == "off") return
        val ampScale = if (strength == "light") 0.45f else 1.0f
        runCatching {
            val vibrator: Vibrator? = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                val vm = appContext.getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as? VibratorManager
                vm?.defaultVibrator
            } else {
                @Suppress("DEPRECATION")
                appContext.getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator
            }
            if (vibrator == null || !vibrator.hasVibrator()) return
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                val amp = (220 * ampScale).toInt().coerceIn(40, 255)
                val effect = when (cue) {
                    HapticCue.TAP -> VibrationEffect.createOneShot(25L, amp)
                    HapticCue.SWITCH -> VibrationEffect.createOneShot(42L, amp)
                    HapticCue.SUCCESS -> VibrationEffect.createWaveform(longArrayOf(0, 35, 55, 50), intArrayOf(0, amp, 0, amp), -1)
                    HapticCue.WARNING -> VibrationEffect.createOneShot(130L, 255)
                }
                vibrator.vibrate(effect)
            } else {
                @Suppress("DEPRECATION")
                vibrator.vibrate(if (cue == HapticCue.WARNING) 120L else 35L)
            }
        }
    }

    fun shutdown() {
        runCatching {
            tts?.stop()
            tts?.shutdown()
        }
        tts = null
        ttsReady = false
    }
}
