package com.ootd.ai.data

import android.os.Build
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

/** 认证接口错误，保留 HTTP 状态码与机器错误码（如 rate_limited / token_reuse_detected）。 */
class AuthApiException(
    val statusCode: Int,
    val errorCode: String,
    message: String
) : IOException(message)

/**
 * 衣序 ID 账号与隐私中心 HTTP 客户端（纯 JDK HttpURLConnection，零额外依赖）。
 */
class AuthApi(private val baseUrl: String) {

    private fun normalizedBase(): String = baseUrl.trim().trimEnd('/')

    private fun deviceLabel(): String {
        val brand = runCatching { Build.BRAND }.getOrNull().orEmpty().trim()
        val model = runCatching { Build.MODEL }.getOrNull().orEmpty().trim()
        val name = listOf(brand, model).filter { it.isNotBlank() }.distinct().joinToString(" ")
        return if (name.isNotBlank()) "Android · $name" else "Android · 衣序 App"
    }

    private fun requestJson(
        path: String,
        method: String,
        token: String? = null,
        body: JSONObject? = null
    ): JSONObject {
        val url = URL(normalizedBase() + path)
        val conn = url.openConnection() as HttpURLConnection
        conn.requestMethod = method
        conn.connectTimeout = 8000
        conn.readTimeout = 20000
        conn.setRequestProperty("Accept", "application/json")
        conn.setRequestProperty("ngrok-skip-browser-warning", "true")
        if (!token.isNullOrBlank()) {
            conn.setRequestProperty("Authorization", "Bearer $token")
        }
        if (body != null) {
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/json; charset=utf-8")
            conn.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
        }
        try {
            val status = conn.responseCode
            val stream = if (status in 200..299) conn.inputStream else conn.errorStream
            val text = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() } ?: "{}"
            val parsed = runCatching { JSONObject(text) }.getOrElse { JSONObject() }
            if (status !in 200..299) {
                val errObj = parsed.optJSONObject("error")
                val code = errObj?.optString("code")?.ifBlank { "http_$status" } ?: "http_$status"
                val msg = errObj?.optString("message")?.ifBlank { null }
                    ?: parsed.optString("detail").ifBlank { null }
                    ?: "请求失败（HTTP $status）"
                throw AuthApiException(status, code, msg)
            }
            return parsed
        } finally {
            conn.disconnect()
        }
    }

    fun register(
        account: String,
        password: String,
        displayName: String = "",
        role: String = "consumer",
        acceptPrivacy: Boolean = true,
        merchantInviteCode: String? = null
    ): LoginOutcome.Authenticated {
        val body = JSONObject().apply {
            put("account", account.trim())
            put("password", password)
            put("display_name", displayName.trim())
            put("role", role)
            if (role == "merchant" && !merchantInviteCode.isNullOrBlank()) {
                put("merchant_invite_code", merchantInviteCode.trim())
            }
            put("device_label", deviceLabel())
            put("client_type", "android")
            put("accept_privacy", acceptPrivacy)
            put("use_cookie", false)
        }
        val res = requestJson("/v1/auth/register", "POST", body = body)
        return LoginOutcome.Authenticated(
            user = AuthJsonCodec.parseUser(res.getJSONObject("user")),
            session = AuthJsonCodec.parseSession(res.getJSONObject("session"))
        )
    }

    fun login(account: String, password: String): LoginOutcome {
        val body = JSONObject().apply {
            put("account", account.trim())
            put("password", password)
            put("device_label", deviceLabel())
            put("client_type", "android")
            put("use_cookie", false)
        }
        val res = requestJson("/v1/auth/login", "POST", body = body)
        return AuthJsonCodec.parseLoginOutcome(res)
    }

    fun verifyMfa(challengeToken: String, code: String): LoginOutcome.Authenticated {
        val body = JSONObject().apply {
            put("mfa_challenge_token", challengeToken.trim())
            put("code", code.trim())
        }
        val res = requestJson("/v1/auth/login/mfa", "POST", body = body)
        return LoginOutcome.Authenticated(
            user = AuthJsonCodec.parseUser(res.getJSONObject("user")),
            session = AuthJsonCodec.parseSession(res.getJSONObject("session"))
        )
    }

    fun refresh(refreshToken: String): LoginOutcome.Authenticated {
        val body = JSONObject().apply {
            put("refresh_token", refreshToken.trim())
            put("use_cookie", false)
        }
        val res = requestJson("/v1/auth/refresh", "POST", body = body)
        return LoginOutcome.Authenticated(
            user = AuthJsonCodec.parseUser(res.getJSONObject("user")),
            session = AuthJsonCodec.parseSession(res.getJSONObject("session"))
        )
    }

    fun logout(accessToken: String) {
        requestJson("/v1/auth/logout", "POST", token = accessToken)
    }

    fun fetchMe(accessToken: String): AuthUserProfile {
        val res = requestJson("/v1/auth/me", "GET", token = accessToken)
        return AuthJsonCodec.parseUser(res.getJSONObject("user"))
    }

    fun updateDisplayName(accessToken: String, displayName: String): AuthUserProfile {
        val body = JSONObject().apply { put("display_name", displayName.trim()) }
        val res = requestJson("/v1/auth/me", "PATCH", token = accessToken, body = body)
        return AuthJsonCodec.parseUser(res.getJSONObject("user"))
    }

    fun changePassword(accessToken: String, currentPassword: String, newPassword: String): Int {
        val body = JSONObject().apply {
            put("current_password", currentPassword)
            put("new_password", newPassword)
        }
        val res = requestJson("/v1/auth/password/change", "POST", token = accessToken, body = body)
        return res.optInt("revoked_other_sessions", 0)
    }

    fun listSessions(accessToken: String): List<AuthDeviceSession> {
        val res = requestJson("/v1/auth/sessions", "GET", token = accessToken)
        val arr = res.optJSONArray("sessions") ?: return emptyList()
        return buildList {
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                add(
                    AuthDeviceSession(
                        sessionId = o.getString("session_id"),
                        deviceLabel = o.optString("device_label", "未知设备"),
                        clientType = o.optString("client_type", "web"),
                        ipMasked = o.optString("ip_masked", ""),
                        createdAt = o.optString("created_at", ""),
                        lastSeenAt = o.optString("last_seen_at", ""),
                        isCurrent = o.optBoolean("is_current", false)
                    )
                )
            }
        }
    }

    fun revokeSession(accessToken: String, sessionId: String) {
        requestJson("/v1/auth/sessions/$sessionId", "DELETE", token = accessToken)
    }

    fun revokeOtherSessions(accessToken: String): Int {
        val res = requestJson("/v1/auth/sessions/revoke-others", "POST", token = accessToken)
        return res.optInt("revoked_count", 0)
    }

    fun setupTotp(accessToken: String, currentPassword: String): TotpSetupInfo {
        val body = JSONObject().apply { put("current_password", currentPassword) }
        val res = requestJson("/v1/auth/mfa/totp/setup", "POST", token = accessToken, body = body)
        return TotpSetupInfo(
            secret = res.getString("secret"),
            manualEntryKey = res.optString("manual_entry_key", res.getString("secret")),
            otpauthUri = res.optString("otpauth_uri", ""),
            note = res.optString("note", "")
        )
    }

    fun enableTotp(accessToken: String, code: String): List<String> {
        val body = JSONObject().apply { put("code", code.trim()) }
        val res = requestJson("/v1/auth/mfa/totp/enable", "POST", token = accessToken, body = body)
        val arr = res.optJSONArray("recovery_codes") ?: return emptyList()
        return List(arr.length()) { i -> arr.getString(i) }
    }

    fun disableTotp(accessToken: String, currentPassword: String, code: String) {
        val body = JSONObject().apply {
            put("current_password", currentPassword)
            put("code", code.trim())
        }
        requestJson("/v1/auth/mfa/totp/disable", "POST", token = accessToken, body = body)
    }

    fun updatePrivacy(accessToken: String, privacy: AuthPrivacySettings): AuthPrivacySettings {
        val body = JSONObject().apply {
            put("allow_ai_preference_memory", privacy.allowAiPreferenceMemory)
            put("allow_weather_location", privacy.allowWeatherLocation)
            put("allow_tryon_analytics", privacy.allowTryonAnalytics)
            put("allow_public_share", privacy.allowPublicShare)
            put("allow_personal_body_in_share", privacy.allowPersonalBodyInShare)
        }
        val res = requestJson("/v1/auth/privacy", "PUT", token = accessToken, body = body)
        return AuthJsonCodec.parsePrivacy(res.optJSONObject("privacy"))
    }

    fun exportDataJson(accessToken: String, currentPassword: String): String {
        val body = JSONObject().apply { put("current_password", currentPassword) }
        val res = requestJson("/v1/auth/privacy/export", "POST", token = accessToken, body = body)
        return res.toString(2)
    }

    fun listSecurityEvents(accessToken: String): List<AuthSecurityEvent> {
        val res = requestJson("/v1/auth/security-events?limit=25", "GET", token = accessToken)
        val arr = res.optJSONArray("events") ?: return emptyList()
        return buildList {
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                add(
                    AuthSecurityEvent(
                        eventId = o.getString("event_id"),
                        eventType = o.optString("event_type", ""),
                        severity = o.optString("severity", "info"),
                        summary = o.optString("summary", ""),
                        deviceLabel = o.optString("device_label", ""),
                        ipMasked = o.optString("ip_masked", ""),
                        createdAt = o.optString("created_at", "")
                    )
                )
            }
        }
    }

    fun deleteAccount(accessToken: String, currentPassword: String, confirmPhrase: String, mfaCode: String = "") {
        val body = JSONObject().apply {
            put("current_password", currentPassword)
            put("confirm_phrase", confirmPhrase.trim())
            if (mfaCode.isNotBlank()) put("mfa_code", mfaCode.trim())
        }
        requestJson("/v1/auth/account/delete", "POST", token = accessToken, body = body)
    }
}
