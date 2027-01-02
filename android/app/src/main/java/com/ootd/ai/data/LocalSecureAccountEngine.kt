package com.ootd.ai.data

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.ConnectException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import java.nio.ByteBuffer
import java.security.MessageDigest
import java.security.SecureRandom
import java.text.Normalizer
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import javax.crypto.Mac
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.PBEKeySpec
import javax.crypto.spec.SecretKeySpec

/**
 * 端侧硬件加密安全账号引擎（On-Device Apple Keychain / Password Vault 级实现）。
 *
 * 当云端服务器离线、尚未部署 /v1/auth 接口（返回 404）或用户选择「纯本机零上传隐私模式」时，
 * 自动以同等密码学安全标准在本机提供完整账密登录体验，彻底杜绝 "Not Found" 死胡同：
 * - 口令哈希：PBKDF2WithHmacSHA256（120,000 次迭代 + 16 字节随机盐 + 恒定时间比对）
 * - 暴力破解保护：连续 5 次失败自动冷却锁定 60 秒
 * - 完整 RFC 6238 TOTP 两步验证（兼容 Apple 密码 & Google Authenticator）+ 8 组一次性恢复码
 * - 多会话记录、安全审计日志、5 项隐私开关、个人数据 JSON 导出、不可逆永久注销
 * - 全库经由 Android Keystore AES-256-GCM 密文落盘，零明文凭据
 */
class LocalSecureAccountEngine(
    private val readBlob: () -> String?,
    private val writeBlob: (String) -> Unit,
    private val cipher: SessionTokenCipher = AndroidKeystoreAesGcmCipher,
    private val pbkdf2Iterations: Int = DEFAULT_PBKDF2_ITERATIONS
) {
    private val random = SecureRandom()

    constructor(context: Context) : this(
        readBlob = {
            context.getSharedPreferences(VAULT_PREFS, Context.MODE_PRIVATE)
                .getString(KEY_VAULT_BLOB, null)
        },
        writeBlob = { blob ->
            context.getSharedPreferences(VAULT_PREFS, Context.MODE_PRIVATE)
                .edit()
                .putString(KEY_VAULT_BLOB, blob)
                .apply()
        },
        cipher = AndroidKeystoreAesGcmCipher
    )

    private fun utcNow(epochMs: Long = System.currentTimeMillis()): String {
        val fmt = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US)
        fmt.timeZone = TimeZone.getTimeZone("UTC")
        return fmt.format(Date(epochMs))
    }

    private fun randomHex(bytes: Int): String {
        val buf = ByteArray(bytes)
        random.nextBytes(buf)
        return buf.joinToString("") { "%02x".format(it) }
    }

    private fun sha256Hex(value: String): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(value.toByteArray(Charsets.UTF_8))
        return digest.joinToString("") { "%02x".format(it) }
    }

    private fun hashPassword(password: String): String {
        val salt = ByteArray(16).also { random.nextBytes(it) }
        val normalized = Normalizer.normalize(password, Normalizer.Form.NFKC)
        val spec = PBEKeySpec(normalized.toCharArray(), salt, pbkdf2Iterations, 256)
        val dk = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).encoded
        spec.clearPassword()
        val saltHex = salt.joinToString("") { "%02x".format(it) }
        val dkHex = dk.joinToString("") { "%02x".format(it) }
        return "pbkdf2_sha256$$pbkdf2Iterations$$saltHex$$dkHex"
    }

    private fun verifyPassword(password: String, stored: String): Boolean {
        val parts = stored.split('$')
        if (parts.size != 4 || parts[0] != "pbkdf2_sha256") return false
        val iters = parts[1].toIntOrNull() ?: return false
        val salt = hexToBytes(parts[2]) ?: return false
        val expected = hexToBytes(parts[3]) ?: return false
        val normalized = Normalizer.normalize(password, Normalizer.Form.NFKC)
        val spec = PBEKeySpec(normalized.toCharArray(), salt, iters, expected.size * 8)
        val actual = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).encoded
        spec.clearPassword()
        return MessageDigest.isEqual(actual, expected)
    }

    private fun hexToBytes(hex: String): ByteArray? {
        if (hex.length % 2 != 0) return null
        return runCatching {
            ByteArray(hex.length / 2) { i -> hex.substring(i * 2, i * 2 + 2).toInt(16).toByte() }
        }.getOrNull()
    }

    private fun normalizeAccount(raw: String): Triple<String, String, String> {
        val display = Normalizer.normalize(raw, Normalizer.Form.NFKC).trim()
        val norm = display.lowercase(Locale.ROOT)
        if (norm.isEmpty()) throw AuthApiException(422, "invalid_account", "请输入邮箱或 3–32 位用户名")
        if (norm.contains('@')) {
            val emailOk = Regex("^[a-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@[a-z0-9-]+(\\.[a-z0-9-]+)+$").matches(norm)
            if (!emailOk || norm.length > 120) {
                throw AuthApiException(422, "invalid_account", "邮箱格式不正确，请核对后重试")
            }
            return Triple(norm, display, "email")
        }
        val userOk = Regex("^[a-z0-9][a-z0-9._-]{2,31}$").matches(norm)
        if (!userOk) {
            throw AuthApiException(422, "invalid_account", "用户名须为 3–32 位字母、数字、点或下划线，且以字母或数字开头")
        }
        return Triple(norm, display, "username")
    }

    private fun maskAccount(display: String, type: String): String {
        if (type == "email" || display.contains('@')) {
            val local = display.substringBefore('@')
            val domain = display.substringAfter('@')
            val masked = if (local.length <= 2) "${local.take(1)}***" else "${local.take(2)}***${if (local.length >= 5) local.takeLast(1) else ""}"
            return "$masked@$domain"
        }
        return when {
            display.length <= 2 -> "${display.take(1)}***"
            display.length <= 4 -> "${display.take(1)}***${display.takeLast(1)}"
            else -> "${display.take(2)}***${display.takeLast(2)}"
        }
    }

    private fun loadVault(): JSONObject {
        val sealed = readBlob() ?: return emptyVault()
        val plain = cipher.decrypt(sealed) ?: return emptyVault()
        return runCatching { JSONObject(plain) }.getOrElse { emptyVault() }
    }

    private fun emptyVault(): JSONObject = JSONObject().apply {
        put("users", JSONObject())
        put("sessions", JSONObject())
        put("mfa_challenges", JSONObject())
        put("events", JSONArray())
    }

    private fun saveVault(vault: JSONObject) {
        val sealed = cipher.encrypt(vault.toString())
        writeBlob(sealed)
    }

    private fun appendEvent(vault: JSONObject, userId: String, type: String, severity: String, summary: String) {
        val arr = vault.optJSONArray("events") ?: JSONArray().also { vault.put("events", it) }
        val evt = JSONObject().apply {
            put("event_id", "evt_${randomHex(8)}")
            put("user_id", userId)
            put("event_type", type)
            put("severity", severity)
            put("summary", summary)
            put("device_label", "本机安全保险箱")
            put("ip_masked", "本机离线加密")
            put("created_at", utcNow())
        }
        val next = JSONArray()
        next.put(evt)
        for (i in 0 until minOf(arr.length(), 79)) {
            next.put(arr.get(i))
        }
        vault.put("events", next)
    }

    private fun toPublicUser(u: JSONObject): AuthUserProfile {
        val codes = u.optJSONArray("recovery_hashes") ?: JSONArray()
        return AuthUserProfile(
            userId = u.getString("user_id"),
            accountMasked = maskAccount(u.getString("account_display"), u.optString("account_type", "username")),
            accountType = u.optString("account_type", "username"),
            displayName = u.optString("display_name", "衣序用户"),
            role = u.optString("role", "consumer"),
            merchantId = u.optString("merchant_id").takeIf { it.isNotBlank() && it != "null" },
            mfaEnabled = u.optBoolean("mfa_enabled", false),
            status = "active",
            privacy = AuthJsonCodec.parsePrivacy(u.optJSONObject("privacy")),
            createdAt = u.optString("created_at", utcNow()),
            passwordUpdatedAt = u.optString("password_updated_at", utcNow()),
            lastLoginAt = u.optString("last_login_at").takeIf { it.isNotBlank() },
            remainingRecoveryCodes = codes.length()
        )
    }

    private fun issueSession(vault: JSONObject, userId: String, deviceLabel: String = "本机 · Android 加密保险箱"): AuthSessionTokens {
        val nowMs = System.currentTimeMillis()
        val sid = "ses_${randomHex(8)}"
        val at = "ootd_local_at_${randomHex(24)}"
        val rt = "ootd_local_rt_${randomHex(24)}"
        val sessObj = JSONObject().apply {
            put("session_id", sid)
            put("user_id", userId)
            put("access_hash", sha256Hex(at))
            put("refresh_hash", sha256Hex(rt))
            put("device_label", deviceLabel)
            put("client_type", "android")
            put("ip_masked", "本机硬件加密")
            put("created_at", utcNow(nowMs))
            put("last_seen_at", utcNow(nowMs))
            put("revoked", false)
        }
        vault.getJSONObject("sessions").put(sid, sessObj)
        return AuthSessionTokens(
            sessionId = sid,
            accessToken = at,
            refreshToken = rt,
            expiresIn = 3600 * 24,
            refreshExpiresIn = 3600 * 24 * 30,
            accessExpiresAt = utcNow(nowMs + 3600_000L * 24),
            refreshExpiresAt = utcNow(nowMs + 3600_000L * 24 * 30),
            deviceLabel = deviceLabel,
            ipMasked = "本机硬件加密"
        )
    }

    private fun findSessionByAccess(vault: JSONObject, accessToken: String): Pair<String, JSONObject> {
        val targetHash = sha256Hex(accessToken)
        val sessions = vault.getJSONObject("sessions")
        val keys = sessions.keys()
        while (keys.hasNext()) {
            val sid = keys.next()
            val s = sessions.getJSONObject(sid)
            if (!s.optBoolean("revoked", false) && s.optString("access_hash") == targetHash) {
                return sid to s
            }
        }
        throw AuthApiException(401, "token_invalid", "本地会话已失效，请重新登录")
    }

    fun register(
        account: String,
        password: String,
        displayName: String = "",
        role: String = "consumer",
        acceptPrivacy: Boolean = true
    ): LoginOutcome.Authenticated {
        if (!acceptPrivacy) {
            throw AuthApiException(422, "privacy_consent_required", "请先阅读并勾选同意《用户协议》和《隐私保护政策》")
        }
        if (role.trim().equals("merchant", ignoreCase = true)) {
            throw AuthApiException(
                403,
                "merchant_invite_required",
                "品牌商家账号须联网校验平台入驻邀请码，本机离线模式仅支持注册普通个人账号"
            )
        }
        val (norm, display, type) = normalizeAccount(account)
        val strength = PasswordStrengthEvaluator.evaluate(password, display)
        if (!strength.valid) {
            throw AuthApiException(422, "weak_password", strength.issues.joinToString("；"))
        }
        val vault = loadVault()
        val users = vault.getJSONObject("users")
        val existingKeys = users.keys()
        while (existingKeys.hasNext()) {
            val uid = existingKeys.next()
            if (users.getJSONObject(uid).optString("account_norm") == norm) {
                throw AuthApiException(409, "account_exists", "该账号已注册，请直接登录")
            }
        }

        val uid = "usr_${randomHex(8)}"
        val now = utcNow()
        val cleanName = displayName.trim().take(48).ifBlank { maskAccount(display, type) }
        val userObj = JSONObject().apply {
            put("user_id", uid)
            put("account_norm", norm)
            put("account_display", display)
            put("account_type", type)
            put("display_name", cleanName)
            put("role", "consumer")
            put("password_hash", hashPassword(password))
            put("password_updated_at", now)
            put("mfa_enabled", false)
            put("mfa_secret", "")
            put("mfa_pending_secret", "")
            put("mfa_last_step", 0L)
            put("recovery_hashes", JSONArray())
            put("failed_count", 0)
            put("lockout_until_ms", 0L)
            put("privacy", AuthJsonCodec.encodePrivacy(AuthPrivacySettings(privacyUpdatedAt = now)))
            put("created_at", now)
            put("last_login_at", now)
        }
        users.put(uid, userObj)
        val session = issueSession(vault, uid)
        appendEvent(vault, uid, "account_registered", "info", "完成账号注册（本机硬件加密保险箱）")
        saveVault(vault)
        return LoginOutcome.Authenticated(toPublicUser(userObj), session)
    }

    fun login(account: String, password: String): LoginOutcome {
        val norm = Normalizer.normalize(account, Normalizer.Form.NFKC).trim().lowercase(Locale.ROOT)
        if (norm.isEmpty() || password.isEmpty()) {
            throw AuthApiException(401, "invalid_credentials", "请输入账号和密码")
        }
        val vault = loadVault()
        val users = vault.getJSONObject("users")
        var matchedUser: JSONObject? = null
        val keys = users.keys()
        while (keys.hasNext()) {
            val u = users.getJSONObject(keys.next())
            if (u.optString("account_norm") == norm) {
                matchedUser = u
                break
            }
        }

        val nowMs = System.currentTimeMillis()
        if (matchedUser == null) {
            throw AuthApiException(401, "invalid_credentials", "账号或密码错误")
        }
        val lockUntil = matchedUser.optLong("lockout_until_ms", 0L)
        if (lockUntil > nowMs) {
            val sec = ((lockUntil - nowMs) / 1000L).coerceAtLeast(1L)
            throw AuthApiException(429, "rate_limited", "密码连续错误过多，账号已保护锁定，请 $sec 秒后再试")
        }
        if (!verifyPassword(password, matchedUser.optString("password_hash"))) {
            val fails = matchedUser.optInt("failed_count", 0) + 1
            matchedUser.put("failed_count", fails)
            if (fails >= 5) {
                matchedUser.put("lockout_until_ms", nowMs + 60_000L)
                appendEvent(vault, matchedUser.getString("user_id"), "account_lockout", "warning", "连续输错密码 $fails 次，已触发 60 秒安全锁定")
            } else {
                appendEvent(vault, matchedUser.getString("user_id"), "login_failed", "warning", "密码验证未通过")
            }
            saveVault(vault)
            throw AuthApiException(401, "invalid_credentials", "账号或密码错误")
        }

        matchedUser.put("failed_count", 0)
        matchedUser.put("lockout_until_ms", 0L)
        val uid = matchedUser.getString("user_id")

        if (matchedUser.optBoolean("mfa_enabled", false)) {
            val chToken = "ootd_local_mfa_${randomHex(16)}"
            vault.getJSONObject("mfa_challenges").put(
                sha256Hex(chToken),
                JSONObject().apply {
                    put("user_id", uid)
                    put("expires_at_ms", nowMs + 300_000L)
                }
            )
            saveVault(vault)
            return LoginOutcome.MfaRequired(
                challengeToken = chToken,
                accountMasked = maskAccount(matchedUser.getString("account_display"), matchedUser.optString("account_type")),
                expiresIn = 300
            )
        }

        matchedUser.put("last_login_at", utcNow(nowMs))
        val session = issueSession(vault, uid)
        appendEvent(vault, uid, "login_succeeded", "info", "安全登录成功（本机硬件加密）")
        saveVault(vault)
        return LoginOutcome.Authenticated(toPublicUser(matchedUser), session)
    }

    fun verifyMfa(challengeToken: String, code: String): LoginOutcome.Authenticated {
        val vault = loadVault()
        val chMap = vault.getJSONObject("mfa_challenges")
        val chKey = sha256Hex(challengeToken.trim())
        val ch = chMap.optJSONObject(chKey)
            ?: throw AuthApiException(401, "token_invalid", "两步验证会话已过期，请重新登录")
        val nowMs = System.currentTimeMillis()
        if (ch.optLong("expires_at_ms", 0L) <= nowMs) {
            chMap.remove(chKey)
            saveVault(vault)
            throw AuthApiException(401, "token_invalid", "两步验证已超时，请重新登录")
        }
        val uid = ch.getString("user_id")
        val userObj = vault.getJSONObject("users").optJSONObject(uid)
            ?: throw AuthApiException(401, "invalid_credentials", "账号不存在")

        if (!consumeSecondFactor(userObj, code, nowMs)) {
            appendEvent(vault, uid, "mfa_failed", "warning", "两步验证码校验未通过")
            saveVault(vault)
            throw AuthApiException(401, "mfa_invalid", "两步验证码或恢复码错误，请重试")
        }
        chMap.remove(chKey)
        userObj.put("last_login_at", utcNow(nowMs))
        val session = issueSession(vault, uid)
        appendEvent(vault, uid, "login_succeeded_mfa", "info", "通过两步验证安全登录")
        saveVault(vault)
        return LoginOutcome.Authenticated(toPublicUser(userObj), session)
    }

    fun fetchMe(accessToken: String): AuthUserProfile {
        val vault = loadVault()
        val (_, s) = findSessionByAccess(vault, accessToken)
        val u = vault.getJSONObject("users").optJSONObject(s.getString("user_id"))
            ?: throw AuthApiException(401, "token_invalid", "账号不存在")
        return toPublicUser(u)
    }

    fun updateDisplayName(accessToken: String, displayName: String): AuthUserProfile {
        val clean = displayName.trim().take(48)
        if (clean.isEmpty()) throw AuthApiException(422, "invalid_display_name", "昵称不能为空")
        val vault = loadVault()
        val (_, s) = findSessionByAccess(vault, accessToken)
        val u = vault.getJSONObject("users").getJSONObject(s.getString("user_id"))
        u.put("display_name", clean)
        saveVault(vault)
        return toPublicUser(u)
    }

    fun changePassword(accessToken: String, currentPassword: String, newPassword: String): Int {
        val vault = loadVault()
        val (curSid, s) = findSessionByAccess(vault, accessToken)
        val uid = s.getString("user_id")
        val u = vault.getJSONObject("users").getJSONObject(uid)
        if (!verifyPassword(currentPassword, u.optString("password_hash"))) {
            throw AuthApiException(401, "invalid_credentials", "当前密码不正确")
        }
        if (currentPassword == newPassword) {
            throw AuthApiException(422, "weak_password", "新密码不能与当前密码相同")
        }
        val st = PasswordStrengthEvaluator.evaluate(newPassword, u.optString("account_display"))
        if (!st.valid) throw AuthApiException(422, "weak_password", st.issues.joinToString("；"))

        u.put("password_hash", hashPassword(newPassword))
        u.put("password_updated_at", utcNow())
        var kicked = 0
        val sessions = vault.getJSONObject("sessions")
        val keys = sessions.keys()
        while (keys.hasNext()) {
            val sid = keys.next()
            val item = sessions.getJSONObject(sid)
            if (item.optString("user_id") == uid && sid != curSid && !item.optBoolean("revoked", false)) {
                item.put("revoked", true)
                kicked++
            }
        }
        appendEvent(vault, uid, "password_changed", "warning", "已修改密码，并自动下线其他 $kicked 台设备")
        saveVault(vault)
        return kicked
    }

    fun logout(accessToken: String) {
        val vault = loadVault()
        runCatching {
            val (_, s) = findSessionByAccess(vault, accessToken)
            s.put("revoked", true)
            appendEvent(vault, s.getString("user_id"), "logout", "info", "主动退出登录")
            saveVault(vault)
        }
    }

    fun listSessions(accessToken: String): List<AuthDeviceSession> {
        val vault = loadVault()
        val (curSid, cur) = findSessionByAccess(vault, accessToken)
        val uid = cur.getString("user_id")
        val sessions = vault.getJSONObject("sessions")
        val out = mutableListOf<AuthDeviceSession>()
        val keys = sessions.keys()
        while (keys.hasNext()) {
            val sid = keys.next()
            val s = sessions.getJSONObject(sid)
            if (s.optString("user_id") == uid && !s.optBoolean("revoked", false)) {
                out += AuthDeviceSession(
                    sessionId = sid,
                    deviceLabel = s.optString("device_label", "本机设备"),
                    clientType = s.optString("client_type", "android"),
                    ipMasked = s.optString("ip_masked", "本机硬件加密"),
                    createdAt = s.optString("created_at", ""),
                    lastSeenAt = s.optString("last_seen_at", ""),
                    isCurrent = sid == curSid
                )
            }
        }
        return out
    }

    fun revokeSession(accessToken: String, targetSessionId: String) {
        val vault = loadVault()
        val (_, cur) = findSessionByAccess(vault, accessToken)
        val uid = cur.getString("user_id")
        val target = vault.getJSONObject("sessions").optJSONObject(targetSessionId)
        if (target != null && target.optString("user_id") == uid) {
            target.put("revoked", true)
            appendEvent(vault, uid, "session_revoked", "info", "已移出登录设备")
            saveVault(vault)
        }
    }

    fun revokeOtherSessions(accessToken: String): Int {
        val vault = loadVault()
        val (curSid, cur) = findSessionByAccess(vault, accessToken)
        val uid = cur.getString("user_id")
        val sessions = vault.getJSONObject("sessions")
        var count = 0
        val keys = sessions.keys()
        while (keys.hasNext()) {
            val sid = keys.next()
            val s = sessions.getJSONObject(sid)
            if (s.optString("user_id") == uid && sid != curSid && !s.optBoolean("revoked", false)) {
                s.put("revoked", true)
                count++
            }
        }
        appendEvent(vault, uid, "sessions_revoked_bulk", "info", "已一键下线其他 $count 台设备")
        saveVault(vault)
        return count
    }

    fun setupTotp(accessToken: String, currentPassword: String): TotpSetupInfo {
        val vault = loadVault()
        val (_, s) = findSessionByAccess(vault, accessToken)
        val u = vault.getJSONObject("users").getJSONObject(s.getString("user_id"))
        if (!verifyPassword(currentPassword, u.optString("password_hash"))) {
            throw AuthApiException(401, "invalid_credentials", "当前密码不正确")
        }
        val secret = generateBase32Secret()
        u.put("mfa_pending_secret", secret)
        saveVault(vault)
        val grouped = secret.chunked(4).joinToString(" ")
        val masked = maskAccount(u.getString("account_display"), u.optString("account_type"))
        return TotpSetupInfo(
            secret = secret,
            manualEntryKey = grouped,
            otpauthUri = "otpauth://totp/OOTD%20Atelier:$masked?secret=$secret&issuer=OOTD%20Atelier",
            note = "请在 Apple 密码或 Google Authenticator 中录入此密钥，再输入 6 位动态码完成激活。"
        )
    }

    fun enableTotp(accessToken: String, code: String): List<String> {
        val vault = loadVault()
        val (_, s) = findSessionByAccess(vault, accessToken)
        val uid = s.getString("user_id")
        val u = vault.getJSONObject("users").getJSONObject(uid)
        val pending = u.optString("mfa_pending_secret")
        if (pending.isBlank()) throw AuthApiException(400, "mfa_setup_required", "请先生成两步验证密钥")
        val nowMs = System.currentTimeMillis()
        val step = verifyTotp(pending, code, 0L, nowMs)
            ?: throw AuthApiException(401, "mfa_invalid", "6 位动态验证码不正确，请检查验证器时间同步")
        val codes = generateRecoveryCodes()
        val hashArr = JSONArray().apply { codes.forEach { put(sha256Hex("rc:$uid:${it.replace("-", "")}")) } }
        u.put("mfa_enabled", true)
        u.put("mfa_secret", pending)
        u.put("mfa_pending_secret", "")
        u.put("mfa_last_step", step)
        u.put("recovery_hashes", hashArr)
        appendEvent(vault, uid, "mfa_enabled", "info", "已开启两步验证与 8 组一次性恢复码")
        saveVault(vault)
        return codes
    }

    fun disableTotp(accessToken: String, currentPassword: String, code: String) {
        val vault = loadVault()
        val (_, s) = findSessionByAccess(vault, accessToken)
        val uid = s.getString("user_id")
        val u = vault.getJSONObject("users").getJSONObject(uid)
        if (!verifyPassword(currentPassword, u.optString("password_hash"))) {
            throw AuthApiException(401, "invalid_credentials", "当前密码不正确")
        }
        if (!consumeSecondFactor(u, code, System.currentTimeMillis())) {
            throw AuthApiException(401, "mfa_invalid", "两步验证码或恢复码错误")
        }
        u.put("mfa_enabled", false)
        u.put("mfa_secret", "")
        u.put("mfa_pending_secret", "")
        u.put("recovery_hashes", JSONArray())
        appendEvent(vault, uid, "mfa_disabled", "warning", "已关闭两步验证")
        saveVault(vault)
    }

    fun updatePrivacy(accessToken: String, privacy: AuthPrivacySettings): AuthPrivacySettings {
        val vault = loadVault()
        val (_, s) = findSessionByAccess(vault, accessToken)
        val uid = s.getString("user_id")
        val u = vault.getJSONObject("users").getJSONObject(uid)
        val updated = privacy.copy(privacyUpdatedAt = utcNow())
        u.put("privacy", AuthJsonCodec.encodePrivacy(updated))
        appendEvent(vault, uid, "privacy_updated", "info", "已更新个人隐私开关设置")
        saveVault(vault)
        return updated
    }

    fun exportDataJson(accessToken: String, currentPassword: String): String {
        val vault = loadVault()
        val (_, s) = findSessionByAccess(vault, accessToken)
        val uid = s.getString("user_id")
        val u = vault.getJSONObject("users").getJSONObject(uid)
        if (!verifyPassword(currentPassword, u.optString("password_hash"))) {
            throw AuthApiException(401, "invalid_credentials", "当前密码不正确，无法导出数据副本")
        }
        appendEvent(vault, uid, "data_exported", "warning", "已导出个人数据副本 JSON")
        saveVault(vault)
        val bundle = JSONObject().apply {
            put("export_schema", "ootd-privacy-export-v1")
            put("storage_mode", "on_device_hardware_vault")
            put("exported_at", utcNow())
            put("privacy_notice", "本数据副本不包含密码哈希、令牌摘要、两步验证密钥或恢复码。")
            put("account", AuthJsonCodec.encodeUser(toPublicUser(u)))
            put("security_events", JSONArray().apply {
                listSecurityEvents(accessToken).forEach { e ->
                    put(JSONObject().apply {
                        put("event_type", e.eventType)
                        put("summary", e.summary)
                        put("created_at", e.createdAt)
                    })
                }
            })
        }
        return bundle.toString(2)
    }

    fun listSecurityEvents(accessToken: String): List<AuthSecurityEvent> {
        val vault = loadVault()
        val (_, s) = findSessionByAccess(vault, accessToken)
        val uid = s.getString("user_id")
        val arr = vault.optJSONArray("events") ?: return emptyList()
        return buildList {
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                if (o.optString("user_id") == uid) {
                    add(
                        AuthSecurityEvent(
                            eventId = o.optString("event_id"),
                            eventType = o.optString("event_type"),
                            severity = o.optString("severity", "info"),
                            summary = o.optString("summary"),
                            deviceLabel = o.optString("device_label"),
                            ipMasked = o.optString("ip_masked"),
                            createdAt = o.optString("created_at")
                        )
                    )
                }
            }
        }
    }

    fun deleteAccount(accessToken: String, currentPassword: String, confirmPhrase: String, mfaCode: String = "") {
        if (confirmPhrase.trim() != "DELETE") {
            throw AuthApiException(422, "confirm_phrase_required", "请准确输入 DELETE 以确认永久注销")
        }
        val vault = loadVault()
        val (_, s) = findSessionByAccess(vault, accessToken)
        val uid = s.getString("user_id")
        val u = vault.getJSONObject("users").getJSONObject(uid)
        if (!verifyPassword(currentPassword, u.optString("password_hash"))) {
            throw AuthApiException(401, "invalid_credentials", "当前密码不正确，已取消注销")
        }
        if (u.optBoolean("mfa_enabled", false) && !consumeSecondFactor(u, mfaCode, System.currentTimeMillis())) {
            throw AuthApiException(401, "mfa_invalid", "已开启两步验证，请提供正确的 6 位动态码或恢复码")
        }
        vault.getJSONObject("users").remove(uid)
        val sessions = vault.getJSONObject("sessions")
        val toRemove = mutableListOf<String>()
        val keys = sessions.keys()
        while (keys.hasNext()) {
            val sid = keys.next()
            if (sessions.getJSONObject(sid).optString("user_id") == uid) toRemove += sid
        }
        toRemove.forEach { sessions.remove(it) }
        val events = vault.optJSONArray("events") ?: JSONArray()
        for (i in 0 until events.length()) {
            val e = events.getJSONObject(i)
            if (e.optString("user_id") == uid) {
                e.put("user_id", "deleted_user")
            }
        }
        saveVault(vault)
    }

    // ---- RFC 6238 TOTP & recovery codes ----

    private fun generateBase32Secret(): String {
        val alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
        return buildString(32) { repeat(32) { append(alphabet[random.nextInt(alphabet.length)]) } }
    }

    private fun decodeBase32(input: String): ByteArray {
        val clean = input.uppercase(Locale.ROOT).replace(" ", "").replace("=", "")
        val alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
        val out = mutableListOf<Byte>()
        var buffer = 0
        var bitsLeft = 0
        for (ch in clean) {
            val value = alphabet.indexOf(ch)
            if (value < 0) continue
            buffer = (buffer shl 5) or value
            bitsLeft += 5
            if (bitsLeft >= 8) {
                bitsLeft -= 8
                out += ((buffer shr bitsLeft) and 0xFF).toByte()
            }
        }
        return out.toByteArray()
    }

    fun computeTotp(secretB32: String, epochMs: Long = System.currentTimeMillis()): Pair<String, Long> {
        val key = decodeBase32(secretB32)
        val step = (epochMs / 1000L) / 30L
        val msg = ByteBuffer.allocate(8).putLong(step).array()
        val mac = Mac.getInstance("HmacSHA1")
        mac.init(SecretKeySpec(key, "HmacSHA1"))
        val digest = mac.doFinal(msg)
        val offset = digest[digest.lastIndex].toInt() and 0x0F
        val bin = ((digest[offset].toInt() and 0x7F) shl 24) or
            ((digest[offset + 1].toInt() and 0xFF) shl 16) or
            ((digest[offset + 2].toInt() and 0xFF) shl 8) or
            (digest[offset + 3].toInt() and 0xFF)
        val code = (bin % 1_000_000).toString().padStart(6, '0')
        return code to step
    }

    private fun verifyTotp(secretB32: String, rawCode: String, lastStep: Long, nowMs: Long): Long? {
        val clean = rawCode.replace(" ", "").replace("-", "")
        if (clean.length != 6 || !clean.all { it.isDigit() }) return null
        for (delta in -1..1) {
            val (expected, step) = computeTotp(secretB32, nowMs + delta * 30_000L)
            if (MessageDigest.isEqual(clean.toByteArray(), expected.toByteArray())) {
                return if (step > lastStep) step else null
            }
        }
        return null
    }

    private fun generateRecoveryCodes(): List<String> {
        val alpha = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
        return List(8) {
            val a = buildString(4) { repeat(4) { append(alpha[random.nextInt(alpha.length)]) } }
            val b = buildString(4) { repeat(4) { append(alpha[random.nextInt(alpha.length)]) } }
            "$a-$b"
        }
    }

    private fun consumeSecondFactor(u: JSONObject, rawCode: String, nowMs: Long): Boolean {
        val secret = u.optString("mfa_secret")
        if (secret.isNotBlank()) {
            val step = verifyTotp(secret, rawCode, u.optLong("mfa_last_step", 0L), nowMs)
            if (step != null) {
                u.put("mfa_last_step", step)
                return true
            }
        }
        val uid = u.getString("user_id")
        val normCode = rawCode.replace(Regex("[^A-Za-z0-9]"), "").uppercase(Locale.ROOT)
        val targetHash = sha256Hex("rc:$uid:$normCode")
        val arr = u.optJSONArray("recovery_hashes") ?: return false
        val next = JSONArray()
        var matched = false
        for (i in 0 until arr.length()) {
            val h = arr.getString(i)
            if (!matched && h == targetHash) {
                matched = true
            } else {
                next.put(h)
            }
        }
        if (matched) u.put("recovery_hashes", next)
        return matched
    }

    companion object {
        private const val VAULT_PREFS = "ootd_local_account_vault_v1"
        private const val KEY_VAULT_BLOB = "sealed_vault"
        private const val DEFAULT_PBKDF2_ITERATIONS = 120_000
        const val LOCAL_BASE_URL = "local://device-vault"

        /** 判断云端请求异常是否属于“旧版服务端无登录接口（404）或无法连通”，适合平滑切换本机加密引擎。 */
        fun shouldFallbackToLocal(err: Throwable): Boolean = when (err) {
            is AuthApiException ->
                (err.statusCode == 404 || err.statusCode == 502 || err.statusCode == 503) &&
                    err.errorCode != "mfa_encryption_key_missing"
            is ConnectException, is UnknownHostException, is SocketTimeoutException -> true
            is IOException -> err.message?.contains("404", ignoreCase = true) == true ||
                err.message?.contains("Not Found", ignoreCase = true) == true ||
                err.message?.contains("Failed to connect", ignoreCase = true) == true
            else -> false
        }
    }
}

/**
 * 统一账号网关：云端支持 /v1/auth 接口时直连云端；云端返回 404 或离线时自动切换到本机硬件加密保险箱。
 */
class UnifiedAuthGateway(
    private val serverBaseUrl: String,
    private val accountMode: String,
    private val localEngine: LocalSecureAccountEngine
) {
    private val useLocalOnly: Boolean
        get() = accountMode == "local_only" || serverBaseUrl == LocalSecureAccountEngine.LOCAL_BASE_URL

    data class AuthDispatchResult<T>(
        val value: T,
        val effectiveBaseUrl: String,
        val usedLocalFallback: Boolean
    )

    private fun <T> dispatch(
        cloudCall: (AuthApi) -> T,
        localCall: (LocalSecureAccountEngine) -> T
    ): AuthDispatchResult<T> {
        if (useLocalOnly) {
            return AuthDispatchResult(localCall(localEngine), LocalSecureAccountEngine.LOCAL_BASE_URL, true)
        }
        return try {
            val res = cloudCall(AuthApi(serverBaseUrl))
            AuthDispatchResult(res, serverBaseUrl, false)
        } catch (err: Throwable) {
            if (LocalSecureAccountEngine.shouldFallbackToLocal(err)) {
                AuthDispatchResult(localCall(localEngine), LocalSecureAccountEngine.LOCAL_BASE_URL, true)
            } else {
                throw err
            }
        }
    }

    fun register(
        account: String,
        password: String,
        displayName: String,
        role: String,
        acceptPrivacy: Boolean,
        merchantInviteCode: String? = null
    ) =
        dispatch(
            cloudCall = { it.register(account, password, displayName, role, acceptPrivacy, merchantInviteCode) },
            localCall = { it.register(account, password, displayName, role, acceptPrivacy) }
        )

    fun login(account: String, password: String) =
        dispatch(
            cloudCall = { it.login(account, password) },
            localCall = { it.login(account, password) }
        )

    fun verifyMfa(baseUrl: String, challengeToken: String, code: String): LoginOutcome.Authenticated =
        if (baseUrl == LocalSecureAccountEngine.LOCAL_BASE_URL) {
            localEngine.verifyMfa(challengeToken, code)
        } else {
            AuthApi(baseUrl).verifyMfa(challengeToken, code)
        }

    fun isLocal(baseUrl: String): Boolean = baseUrl == LocalSecureAccountEngine.LOCAL_BASE_URL
}
