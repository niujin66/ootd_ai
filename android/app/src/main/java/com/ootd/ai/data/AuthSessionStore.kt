package com.ootd.ai.data

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import org.json.JSONObject
import java.security.KeyStore
import java.text.Normalizer
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/** 细粒度隐私开关，与服务端 /v1/auth/privacy 字段完全对齐。 */
data class AuthPrivacySettings(
    val allowAiPreferenceMemory: Boolean = true,
    val allowWeatherLocation: Boolean = true,
    val allowTryonAnalytics: Boolean = true,
    val allowPublicShare: Boolean = true,
    val allowPersonalBodyInShare: Boolean = false,
    val consentVersion: String = "2026-12-v1",
    val privacyUpdatedAt: String? = null
)

/** 登录用户公开资料（零明文敏感凭据）。 */
data class AuthUserProfile(
    val userId: String,
    val accountMasked: String,
    val accountType: String,
    val displayName: String,
    val role: String,
    val merchantId: String?,
    val mfaEnabled: Boolean,
    val status: String,
    val privacy: AuthPrivacySettings,
    val createdAt: String,
    val passwordUpdatedAt: String,
    val lastLoginAt: String?,
    val remainingRecoveryCodes: Int = 0
)

data class AuthSessionTokens(
    val sessionId: String,
    val accessToken: String,
    val refreshToken: String,
    val expiresIn: Int,
    val refreshExpiresIn: Int,
    val accessExpiresAt: String,
    val refreshExpiresAt: String,
    val deviceLabel: String,
    val ipMasked: String
)

data class StoredAuthSession(
    val baseUrl: String,
    val user: AuthUserProfile,
    val session: AuthSessionTokens
)

data class AuthDeviceSession(
    val sessionId: String,
    val deviceLabel: String,
    val clientType: String,
    val ipMasked: String,
    val createdAt: String,
    val lastSeenAt: String,
    val isCurrent: Boolean
)

data class AuthSecurityEvent(
    val eventId: String,
    val eventType: String,
    val severity: String,
    val summary: String,
    val deviceLabel: String,
    val ipMasked: String,
    val createdAt: String
)

data class TotpSetupInfo(
    val secret: String,
    val manualEntryKey: String,
    val otpauthUri: String,
    val note: String
)

sealed interface LoginOutcome {
    data class Authenticated(
        val user: AuthUserProfile,
        val session: AuthSessionTokens
    ) : LoginOutcome

    data class MfaRequired(
        val challengeToken: String,
        val accountMasked: String,
        val expiresIn: Int
    ) : LoginOutcome
}

data class PasswordStrengthResult(
    val valid: Boolean,
    val score: Int,
    val level: String, // "weak" | "fair" | "good" | "strong"
    val label: String,
    val lengthOk: Boolean,
    val classesOk: Boolean,
    val notCommonOk: Boolean,
    val noAccountOk: Boolean,
    val issues: List<String>
)

/** 纯 JVM 零延迟本地密码强度评估器（与服务端 NIST SP 800-63B 策略一致，绝不外发键入内容）。 */
object PasswordStrengthEvaluator {
    private val banned = setOf(
        "1234567890", "0123456789", "123456789012",
        "password123", "password1234", "qwerty1234", "qwertyuiop",
        "abcd123456", "admin12345", "admin123456", "letmein123",
        "welcome123", "ootd123456", "1q2w3e4r5t",
        "0000000000", "1111111111", "8888888888"
    )

    fun evaluate(rawPassword: String, rawAccount: String = ""): PasswordStrengthResult {
        val pw = Normalizer.normalize(rawPassword, Normalizer.Form.NFKC)
        val lower = pw.lowercase()
        val hasLower = pw.any { it in 'a'..'z' }
        val hasUpper = pw.any { it in 'A'..'Z' }
        val hasDigit = pw.any { it.isDigit() }
        val hasSymbol = pw.any { !it.isLetterOrDigit() }
        val classes = listOf(hasLower, hasUpper, hasDigit, hasSymbol).count { it }

        val lengthOk = pw.length in 10..128 && pw.trim() == pw
        val classesOk = if (pw.length >= 14) classes >= 2 else classes >= 3
        val uniqueChars = lower.toSet().size
        val notCommonOk = pw.isNotEmpty() && lower !in banned && uniqueChars > 2

        val acctClean = Normalizer.normalize(rawAccount, Normalizer.Form.NFKC).trim().lowercase()
        val acctLocal = acctClean.substringBefore('@')
        val noAccountOk = acctLocal.length < 3 || !lower.contains(acctLocal)

        val issues = mutableListOf<String>()
        if (pw.length < 10) issues += "至少 10 位字符"
        if (pw.trim() != pw) issues += "首尾不能有空格"
        if (!notCommonOk && pw.isNotEmpty()) issues += "不能使用常见弱口令"
        if (!noAccountOk) issues += "不能包含账号或邮箱前缀"
        if (pw.length >= 10 && !classesOk) {
            issues += if (pw.length >= 14) "至少含 2 种字符类型" else "10–13 位需含大小写/数字/符号至少 3 类"
        }

        var score = minOf(40, pw.length * 3) + classes * 12 +
            ((uniqueChars.toDouble() / maxOf(1, pw.length)) * 12).toInt()
        if (issues.isNotEmpty()) score = minOf(score, 45)
        score = score.coerceIn(0, 100)

        val (level, label) = when {
            score >= 80 && issues.isEmpty() -> "strong" to "很强"
            score >= 60 && issues.isEmpty() -> "good" to "良好"
            score >= 40 -> "fair" to "一般"
            else -> "weak" to "较弱"
        }

        return PasswordStrengthResult(
            valid = issues.isEmpty() && lengthOk && classesOk && notCommonOk && noAccountOk,
            score = score,
            level = level,
            label = label,
            lengthOk = lengthOk,
            classesOk = classesOk,
            notCommonOk = notCommonOk,
            noAccountOk = noAccountOk,
            issues = issues
        )
    }
}

/** 可注入的令牌加密接口（生产使用 Android Keystore AES-256-GCM，JVM 单测可注入内存实现）。 */
interface SessionTokenCipher {
    fun encrypt(plaintext: String): String
    fun decrypt(ciphertext: String): String?
}

/**
 * Android 硬件/TEE Keystore AES-256-GCM 认证加密器：
 * - 密钥由系统 AndroidKeyStore 生成并锁在设备安全区域内，不可导出；
 * - 每次加密使用 12 字节随机 IV + 128 位 GCM 认证标签，防篡改、防拖库。
 */
internal object AndroidKeystoreAesGcmCipher : SessionTokenCipher {
    private const val KEYSTORE_PROVIDER = "AndroidKeyStore"
    private const val KEY_ALIAS = "ootd_id_session_aes256_gcm_v1"
    private const val TRANSFORMATION = "AES/GCM/NoPadding"
    private const val GCM_TAG_BITS = 128
    private const val PREFIX = "ksgcm1:"

    private fun getOrCreateKey(): SecretKey {
        val ks = KeyStore.getInstance(KEYSTORE_PROVIDER).apply { load(null) }
        val existing = ks.getKey(KEY_ALIAS, null) as? SecretKey
        if (existing != null) return existing
        val keyGen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE_PROVIDER)
        val spec = KeyGenParameterSpec.Builder(
            KEY_ALIAS,
            KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
        )
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256)
            .setRandomizedEncryptionRequired(true)
            .build()
        keyGen.init(spec)
        return keyGen.generateKey()
    }

    override fun encrypt(plaintext: String): String {
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey())
        val iv = cipher.iv
        val encrypted = cipher.doFinal(plaintext.toByteArray(Charsets.UTF_8))
        val ivB64 = Base64.encodeToString(iv, Base64.NO_WRAP)
        val ctB64 = Base64.encodeToString(encrypted, Base64.NO_WRAP)
        return "$PREFIX$ivB64:$ctB64"
    }

    override fun decrypt(ciphertext: String): String? {
        if (!ciphertext.startsWith(PREFIX)) return null
        val rest = ciphertext.removePrefix(PREFIX)
        val sep = rest.indexOf(':')
        if (sep <= 0) return null
        return runCatching {
            val iv = Base64.decode(rest.substring(0, sep), Base64.NO_WRAP)
            val ct = Base64.decode(rest.substring(sep + 1), Base64.NO_WRAP)
            val cipher = Cipher.getInstance(TRANSFORMATION)
            cipher.init(Cipher.DECRYPT_MODE, getOrCreateKey(), GCMParameterSpec(GCM_TAG_BITS, iv))
            String(cipher.doFinal(ct), Charsets.UTF_8)
        }.getOrNull()
    }
}

/** 纯 JSON 序列化/反序列化，便于 JVM 单元测试覆盖。 */
object AuthJsonCodec {
    fun parsePrivacy(obj: JSONObject?): AuthPrivacySettings {
        if (obj == null) return AuthPrivacySettings()
        return AuthPrivacySettings(
            allowAiPreferenceMemory = obj.optBoolean("allow_ai_preference_memory", true),
            allowWeatherLocation = obj.optBoolean("allow_weather_location", true),
            allowTryonAnalytics = obj.optBoolean("allow_tryon_analytics", true),
            allowPublicShare = obj.optBoolean("allow_public_share", true),
            allowPersonalBodyInShare = obj.optBoolean("allow_personal_body_in_share", false),
            consentVersion = obj.optString("consent_version", "2026-12-v1"),
            privacyUpdatedAt = obj.optString("privacy_updated_at").ifBlank { null }
        )
    }

    fun encodePrivacy(p: AuthPrivacySettings): JSONObject = JSONObject().apply {
        put("allow_ai_preference_memory", p.allowAiPreferenceMemory)
        put("allow_weather_location", p.allowWeatherLocation)
        put("allow_tryon_analytics", p.allowTryonAnalytics)
        put("allow_public_share", p.allowPublicShare)
        put("allow_personal_body_in_share", p.allowPersonalBodyInShare)
        put("consent_version", p.consentVersion)
        if (p.privacyUpdatedAt != null) put("privacy_updated_at", p.privacyUpdatedAt)
    }

    fun parseUser(obj: JSONObject): AuthUserProfile = AuthUserProfile(
        userId = obj.getString("user_id"),
        accountMasked = obj.optString("account_masked", "***"),
        accountType = obj.optString("account_type", "username"),
        displayName = obj.optString("display_name", "衣序用户"),
        role = obj.optString("role", "consumer"),
        merchantId = obj.optString("merchant_id").takeIf { it.isNotBlank() && it != "null" },
        mfaEnabled = obj.optBoolean("mfa_enabled", false),
        status = obj.optString("status", "active"),
        privacy = parsePrivacy(obj.optJSONObject("privacy")),
        createdAt = obj.optString("created_at", ""),
        passwordUpdatedAt = obj.optString("password_updated_at", ""),
        lastLoginAt = obj.optString("last_login_at").takeIf { it.isNotBlank() && it != "null" },
        remainingRecoveryCodes = obj.optInt("remaining_recovery_codes", 0)
    )

    fun encodeUser(u: AuthUserProfile): JSONObject = JSONObject().apply {
        put("user_id", u.userId)
        put("account_masked", u.accountMasked)
        put("account_type", u.accountType)
        put("display_name", u.displayName)
        put("role", u.role)
        if (u.merchantId != null) put("merchant_id", u.merchantId)
        put("mfa_enabled", u.mfaEnabled)
        put("status", u.status)
        put("privacy", encodePrivacy(u.privacy))
        put("created_at", u.createdAt)
        put("password_updated_at", u.passwordUpdatedAt)
        if (u.lastLoginAt != null) put("last_login_at", u.lastLoginAt)
        put("remaining_recovery_codes", u.remainingRecoveryCodes)
    }

    fun parseSession(obj: JSONObject): AuthSessionTokens = AuthSessionTokens(
        sessionId = obj.getString("session_id"),
        accessToken = obj.getString("access_token"),
        refreshToken = obj.getString("refresh_token"),
        expiresIn = obj.optInt("expires_in", 900),
        refreshExpiresIn = obj.optInt("refresh_expires_in", 2592000),
        accessExpiresAt = obj.optString("access_expires_at", ""),
        refreshExpiresAt = obj.optString("refresh_expires_at", ""),
        deviceLabel = obj.optString("device_label", "Android · 衣序 App"),
        ipMasked = obj.optString("ip_masked", "")
    )

    fun encodeSession(s: AuthSessionTokens): JSONObject = JSONObject().apply {
        put("session_id", s.sessionId)
        put("access_token", s.accessToken)
        put("refresh_token", s.refreshToken)
        put("expires_in", s.expiresIn)
        put("refresh_expires_in", s.refreshExpiresIn)
        put("access_expires_at", s.accessExpiresAt)
        put("refresh_expires_at", s.refreshExpiresAt)
        put("device_label", s.deviceLabel)
        put("ip_masked", s.ipMasked)
    }

    fun parseLoginOutcome(root: JSONObject): LoginOutcome {
        return if (root.optString("status") == "mfa_required") {
            LoginOutcome.MfaRequired(
                challengeToken = root.getString("mfa_challenge_token"),
                accountMasked = root.optString("account_masked", "***"),
                expiresIn = root.optInt("expires_in", 300)
            )
        } else {
            LoginOutcome.Authenticated(
                user = parseUser(root.getJSONObject("user")),
                session = parseSession(root.getJSONObject("session"))
            )
        }
    }

    fun encodeStoredSession(stored: StoredAuthSession): String = JSONObject().apply {
        put("base_url", stored.baseUrl)
        put("user", encodeUser(stored.user))
        put("session", encodeSession(stored.session))
    }.toString()

    fun decodeStoredSession(rawJson: String): StoredAuthSession? = runCatching {
        val root = JSONObject(rawJson)
        StoredAuthSession(
            baseUrl = root.getString("base_url"),
            user = parseUser(root.getJSONObject("user")),
            session = parseSession(root.getJSONObject("session"))
        )
    }.getOrNull()
}

/**
 * 本地硬件加密会话仓库：
 * Access Token 与 Refresh Token 绝不以明文落盘，统一通过 Android Keystore AES-256-GCM 密文存储。
 */
class AuthSessionStore(
    context: Context,
    private val cipher: SessionTokenCipher = AndroidKeystoreAesGcmCipher
) {
    private val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    fun save(stored: StoredAuthSession) {
        val raw = AuthJsonCodec.encodeStoredSession(stored)
        val sealed = runCatching { cipher.encrypt(raw) }.getOrNull()
            ?: throw IllegalStateException("设备硬件密钥库加密会话失败，拒绝明文落盘")
        prefs.edit().putString(KEY_SEALED_SESSION, sealed).apply()
    }

    fun load(): StoredAuthSession? {
        val sealed = prefs.getString(KEY_SEALED_SESSION, null) ?: return null
        val plain = cipher.decrypt(sealed) ?: return null
        return AuthJsonCodec.decodeStoredSession(plain)
    }

    fun clear() {
        prefs.edit().remove(KEY_SEALED_SESSION).apply()
    }

    companion object {
        private const val PREFS_NAME = "ootd_id_secure_vault_v1"
        private const val KEY_SEALED_SESSION = "sealed_session_blob"
    }
}
