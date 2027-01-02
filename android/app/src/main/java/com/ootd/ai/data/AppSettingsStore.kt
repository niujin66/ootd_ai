package com.ootd.ai.data

import android.content.Context
import org.json.JSONObject
import java.io.File

/** 全 App 通用设置状态（每项均真实持久化并联动 UI / 3D / 盲人模式 / 账号连接）。 */
data class AppSettingsState(
    // 外观与显示
    val themeMode: String = "light",            // "light" | "dark" | "high_contrast"
    val fontScale: Float = 1.0f,                // 1.0f | 1.15f | 1.30f | 1.45f
    val defaultStudioBackdrop: String = "gallery", // "gallery" | "mist" | "obsidian"
    val powerSaver3d: Boolean = false,

    // 无障碍与盲人语音模式
    val blindModeEnabled: Boolean = false,
    val blindAutoAnnounce: Boolean = true,
    val blindSpeechRate: Float = 1.0f,          // 0.75f | 1.0f | 1.25f
    val blindHapticLevel: String = "strong",    // "off" | "light" | "strong"
    val blindHighContrast: Boolean = true,

    // 穿搭与 AI 助手偏好
    val defaultBodyPreset: String = "preset-m", // "preset-s" | "preset-m" | "preset-l" | "person-001"
    val warmSensitivity: String = "normal",     // "cold" | "normal" | "hot"
    val fitPreference: String = "合身",         // "修身" | "合身" | "微宽松" | "宽松"
    val autoWeatherEnabled: Boolean = true,

    // 通知与体验
    val dailyInspirationNotify: Boolean = true,
    val securityAlertNotify: Boolean = true,
    val hapticFeedbackEnabled: Boolean = true,
    val wifiOnlyModelDownload: Boolean = true,

    // 账号连接模式
    val accountMode: String = "auto"            // "auto" (云端优先+离线自动转本机加密) | "local_only"
) {
    /** 当前视觉主题是否处于超高对比度无障碍模式。 */
    val effectiveHighContrast: Boolean
        get() = themeMode == "high_contrast" || (blindModeEnabled && blindHighContrast)

    /** 当前是否暗夜主题。 */
    val effectiveDarkTheme: Boolean
        get() = themeMode == "dark" && !effectiveHighContrast

    /** 盲人模式自动确保至少 1.20x 易读字号。 */
    val effectiveFontScale: Float
        get() = if (blindModeEnabled) maxOf(fontScale, 1.20f) else fontScale
}

data class CacheStats(
    val totalBytes: Long,
    val cacheDirBytes: Long,
    val adaptedBytes: Long
) {
    fun formattedSize(): String {
        val mb = totalBytes / (1024.0 * 1024.0)
        return when {
            totalBytes < 1024L -> "${totalBytes} B"
            totalBytes < 1024L * 1024L -> String.format("%.1f KB", totalBytes / 1024.0)
            else -> String.format("%.2f MB", mb)
        }
    }
}

object AppSettingsCodec {
    fun encode(s: AppSettingsState): String = JSONObject().apply {
        put("theme_mode", s.themeMode)
        put("font_scale", s.fontScale.toDouble())
        put("default_studio_backdrop", s.defaultStudioBackdrop)
        put("power_saver_3d", s.powerSaver3d)
        put("blind_mode_enabled", s.blindModeEnabled)
        put("blind_auto_announce", s.blindAutoAnnounce)
        put("blind_speech_rate", s.blindSpeechRate.toDouble())
        put("blind_haptic_level", s.blindHapticLevel)
        put("blind_high_contrast", s.blindHighContrast)
        put("default_body_preset", s.defaultBodyPreset)
        put("warm_sensitivity", s.warmSensitivity)
        put("fit_preference", s.fitPreference)
        put("auto_weather_enabled", s.autoWeatherEnabled)
        put("daily_inspiration_notify", s.dailyInspirationNotify)
        put("security_alert_notify", s.securityAlertNotify)
        put("haptic_feedback_enabled", s.hapticFeedbackEnabled)
        put("wifi_only_model_download", s.wifiOnlyModelDownload)
        put("account_mode", s.accountMode)
    }.toString()

    fun decode(raw: String?): AppSettingsState {
        if (raw.isNullOrBlank()) return AppSettingsState()
        return runCatching {
            val o = JSONObject(raw)
            AppSettingsState(
                themeMode = o.optString("theme_mode", "light").ifBlank { "light" },
                fontScale = o.optDouble("font_scale", 1.0).toFloat().coerceIn(0.9f, 1.55f),
                defaultStudioBackdrop = o.optString("default_studio_backdrop", "gallery"),
                powerSaver3d = o.optBoolean("power_saver_3d", false),
                blindModeEnabled = o.optBoolean("blind_mode_enabled", false),
                blindAutoAnnounce = o.optBoolean("blind_auto_announce", true),
                blindSpeechRate = o.optDouble("blind_speech_rate", 1.0).toFloat().coerceIn(0.6f, 1.5f),
                blindHapticLevel = o.optString("blind_haptic_level", "strong"),
                blindHighContrast = o.optBoolean("blind_high_contrast", true),
                defaultBodyPreset = o.optString("default_body_preset", "preset-m"),
                warmSensitivity = o.optString("warm_sensitivity", "normal"),
                fitPreference = o.optString("fit_preference", "合身"),
                autoWeatherEnabled = o.optBoolean("auto_weather_enabled", true),
                dailyInspirationNotify = o.optBoolean("daily_inspiration_notify", true),
                securityAlertNotify = o.optBoolean("security_alert_notify", true),
                hapticFeedbackEnabled = o.optBoolean("haptic_feedback_enabled", true),
                wifiOnlyModelDownload = o.optBoolean("wifi_only_model_download", true),
                accountMode = o.optString("account_mode", "auto")
            )
        }.getOrElse { AppSettingsState() }
    }
}

class AppSettingsStore(private val context: Context) {
    private val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    fun load(): AppSettingsState = AppSettingsCodec.decode(prefs.getString(KEY_STATE, null))

    fun save(state: AppSettingsState) {
        prefs.edit().putString(KEY_STATE, AppSettingsCodec.encode(state)).apply()
    }

    fun computeCacheStats(): CacheStats {
        val cacheBytes = dirSize(context.cacheDir)
        val adaptedDir = File(context.filesDir, "adapted_cache")
        val adaptedBytes = dirSize(adaptedDir)
        return CacheStats(
            totalBytes = cacheBytes + adaptedBytes,
            cacheDirBytes = cacheBytes,
            adaptedBytes = adaptedBytes
        )
    }

    /** 安全清理临时缓存与 3D 适配缓存，绝不影响账号保险箱、收藏搭配与设置。 */
    fun clearCaches(): Long {
        val before = computeCacheStats().totalBytes
        context.cacheDir.listFiles()?.forEach { deleteRecursivelySafe(it) }
        val adaptedDir = File(context.filesDir, "adapted_cache")
        if (adaptedDir.exists()) {
            adaptedDir.listFiles()?.forEach { deleteRecursivelySafe(it) }
        }
        val after = computeCacheStats().totalBytes
        return (before - after).coerceAtLeast(0L)
    }

    private fun dirSize(file: File?): Long {
        if (file == null || !file.exists()) return 0L
        if (file.isFile) return file.length()
        return file.listFiles()?.sumOf { dirSize(it) } ?: 0L
    }

    private fun deleteRecursivelySafe(file: File) {
        runCatching {
            if (file.isDirectory) {
                file.listFiles()?.forEach { deleteRecursivelySafe(it) }
            }
            file.delete()
        }
    }

    companion object {
        private const val PREFS_NAME = "ootd_app_settings_v1"
        private const val KEY_STATE = "settings_json"
    }
}
