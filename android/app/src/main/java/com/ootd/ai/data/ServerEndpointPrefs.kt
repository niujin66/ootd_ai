package com.ootd.ai.data

import android.content.Context

/** 运行时生效的后端连接配置（不含任何硬编码密钥）。 */
data class ServerEndpoint(
    val baseUrl: String,
    val token: String,
    val isCustomUrl: Boolean,
    val isCustomToken: Boolean
)

/** 纯 JVM 逻辑：地址归一化、校验与默认值解析，便于单元测试。 */
object ServerEndpointConfig {
    fun normalizeBaseUrl(raw: String?): String =
        raw?.trim()?.trimEnd('/') ?: ""

    /**
     * 校验用户输入的服务端地址：
     * - 空字符串表示「恢复编译期默认地址」，允许；
     * - 非空必须以 http:// 或 https:// 开头，且包含合法主机名。
     * 返回 null 表示合法，非 null 为中文提示。
     */
    fun validateBaseUrl(raw: String?): String? {
        val trimmed = normalizeBaseUrl(raw)
        if (trimmed.isEmpty()) return null
        val lower = trimmed.lowercase()
        val afterScheme = when {
            lower.startsWith("https://") -> trimmed.substring(8)
            lower.startsWith("http://") -> trimmed.substring(7)
            else -> return "地址需要以 http:// 或 https:// 开头"
        }
        val hostPart = afterScheme.substringBefore('/').substringBefore('?').trim()
        if (hostPart.isEmpty() || hostPart.any { it.isWhitespace() }) {
            return "地址格式不正确，请填写完整域名或 IP（如 https://example.ngrok-free.dev）"
        }
        return null
    }

    fun resolve(
        savedUrl: String?,
        savedToken: String?,
        defaultUrl: String,
        defaultToken: String,
        fallbackCustomUrl: String? = null
    ): ServerEndpoint {
        val cleanSavedUrl = normalizeBaseUrl(savedUrl)
        val cleanFallbackUrl = normalizeBaseUrl(fallbackCustomUrl)
        val cleanDefaultUrl = normalizeBaseUrl(defaultUrl)
        val (effectiveUrl, customUrl) = when {
            cleanSavedUrl.isNotEmpty() -> cleanSavedUrl to true
            cleanFallbackUrl.isNotEmpty() -> cleanFallbackUrl to true
            else -> cleanDefaultUrl to false
        }

        val cleanSavedToken = savedToken?.trim() ?: ""
        val cleanDefaultToken = defaultToken.trim()
        val (effectiveToken, customToken) = if (cleanSavedToken.isNotEmpty()) {
            cleanSavedToken to true
        } else {
            cleanDefaultToken to false
        }

        return ServerEndpoint(
            baseUrl = effectiveUrl,
            token = effectiveToken,
            isCustomUrl = customUrl,
            isCustomToken = customToken
        )
    }
}

/**
 * 试衣页运行时服务端地址与令牌持久化（仅存应用私有 SharedPreferences，绝不进入仓库）。
 */
object ServerEndpointPrefs {
    private const val PREFS_NAME = "ootd_server_endpoint"
    private const val KEY_BASE_URL = "server_base_url"
    private const val KEY_API_TOKEN = "server_api_token"
    private const val LEGACY_CAPTURE_PREFS = "ootd_capture_debug"
    private const val LEGACY_CUSTOM_SERVER_URL = "custom_server_base_url"

    fun load(context: Context, defaultUrl: String, defaultToken: String): ServerEndpoint {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val savedUrl = prefs.getString(KEY_BASE_URL, null)
        val savedToken = prefs.getString(KEY_API_TOKEN, null)
        val captureUrl = context
            .getSharedPreferences(LEGACY_CAPTURE_PREFS, Context.MODE_PRIVATE)
            .getString(LEGACY_CUSTOM_SERVER_URL, null)
        return ServerEndpointConfig.resolve(
            savedUrl = savedUrl,
            savedToken = savedToken,
            defaultUrl = defaultUrl,
            defaultToken = defaultToken,
            fallbackCustomUrl = captureUrl
        )
    }

    fun save(
        context: Context,
        rawUrl: String,
        rawToken: String,
        defaultUrl: String,
        defaultToken: String
    ): ServerEndpoint {
        val normalizedUrl = ServerEndpointConfig.normalizeBaseUrl(rawUrl)
        val normalizedToken = rawToken.trim()
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_BASE_URL, normalizedUrl)
            .putString(KEY_API_TOKEN, normalizedToken)
            .apply()
        // 同步到采集页的自定义后端地址，避免两处各填一遍
        context.getSharedPreferences(LEGACY_CAPTURE_PREFS, Context.MODE_PRIVATE)
            .edit()
            .putString(LEGACY_CUSTOM_SERVER_URL, normalizedUrl)
            .apply()
        return ServerEndpointConfig.resolve(
            savedUrl = normalizedUrl,
            savedToken = normalizedToken,
            defaultUrl = defaultUrl,
            defaultToken = defaultToken
        )
    }

    fun reset(context: Context, defaultUrl: String, defaultToken: String): ServerEndpoint =
        save(context, "", "", defaultUrl, defaultToken)
}
