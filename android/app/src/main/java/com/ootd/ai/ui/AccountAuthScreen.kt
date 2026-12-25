package com.ootd.ai.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.widget.Toast
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.data.AuthApi
import com.ootd.ai.data.AuthApiException
import com.ootd.ai.data.AuthDeviceSession
import com.ootd.ai.data.AuthPrivacySettings
import com.ootd.ai.data.AuthSecurityEvent
import com.ootd.ai.data.AuthSessionStore
import com.ootd.ai.data.LoginOutcome
import com.ootd.ai.data.PasswordStrengthEvaluator
import com.ootd.ai.data.ServerEndpointConfig
import com.ootd.ai.data.StoredAuthSession
import com.ootd.ai.data.TotpSetupInfo
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdAccentIndigoSoft
import com.ootd.ai.ui.theme.OotdAlabaster
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdJade
import com.ootd.ai.ui.theme.OotdJadeSoft
import com.ootd.ai.ui.theme.OotdLinen
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRose
import com.ootd.ai.ui.theme.OotdRoseSoft
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * 衣序 ID 账号登录与隐私安全中心（对标 Apple ID / Google 账号模式）：
 * - 本地 Android Keystore AES-256-GCM 硬件加密会话存储（零明文令牌落盘）
 * - 实时本地密码强度条（NIST SP 800-63B，零网络键入泄露）
 * - 刷新令牌自动轮换 + 异常重放熔断自动清理
 * - 两步验证（TOTP 兼容 Apple 密码 / Google Authenticator + 8 组一次性恢复码）
 * - 细粒度隐私开关 + 个人数据副本导出 + 永久注销擦除 + 多设备与安全活动日志
 */
@Composable
fun AccountAuthScreen(
    initialBaseUrl: String,
    sessionStore: AuthSessionStore,
    onBack: () -> Unit,
    onSessionChanged: (StoredAuthSession?) -> Unit
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var stored by remember { mutableStateOf(sessionStore.load()) }
    var serverUrl by remember { mutableStateOf(stored?.baseUrl ?: initialBaseUrl) }
    var isRegisterMode by remember { mutableStateOf(false) }
    var mfaChallenge by remember { mutableStateOf<LoginOutcome.MfaRequired?>(null) }

    // 表单状态
    var accountInput by remember { mutableStateOf("") }
    var passwordInput by remember { mutableStateOf("") }
    var displayNameInput by remember { mutableStateOf("") }
    var registerRole by remember { mutableStateOf("consumer") }
    var acceptPrivacy by remember { mutableStateOf(true) }
    var showPassword by remember { mutableStateOf(false) }
    var mfaCodeInput by remember { mutableStateOf("") }

    // 已登录 4 页签：0 概览改密 / 1 隐私中心 / 2 两步验证 / 3 设备日志
    var centerTab by remember { mutableIntStateOf(0) }
    var busy by remember { mutableStateOf(false) }
    var bannerText by remember { mutableStateOf<String?>(null) }
    var bannerIsError by remember { mutableStateOf(false) }

    // 已登录子表单状态
    var curPwInput by remember { mutableStateOf("") }
    var newPwInput by remember { mutableStateOf("") }
    var totpSetupPw by remember { mutableStateOf("") }
    var totpSetupInfo by remember { mutableStateOf<TotpSetupInfo?>(null) }
    var totpEnableCode by remember { mutableStateOf("") }
    var latestRecoveryCodes by remember { mutableStateOf<List<String>>(emptyList()) }
    var totpDisablePw by remember { mutableStateOf("") }
    var totpDisableCode by remember { mutableStateOf("") }
    var exportPw by remember { mutableStateOf("") }
    var exportedPreview by remember { mutableStateOf<String?>(null) }
    var deletePw by remember { mutableStateOf("") }
    var deletePhrase by remember { mutableStateOf("") }
    var deleteMfa by remember { mutableStateOf("") }
    var deviceSessions by remember { mutableStateOf<List<AuthDeviceSession>>(emptyList()) }
    var securityEvents by remember { mutableStateOf<List<AuthSecurityEvent>>(emptyList()) }

    fun setStatus(msg: String?, isError: Boolean = false) {
        bannerText = msg
        bannerIsError = isError
    }

    fun copyToClipboard(label: String, text: String) {
        val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
        cm?.setPrimaryClip(ClipData.newPlainText(label, text))
        Toast.makeText(context, "已复制$label", Toast.LENGTH_SHORT).show()
    }

    suspend fun <T> withAutoRefresh(block: (AuthApi, String) -> T): T {
        val current = stored ?: throw IllegalStateException("请先登录衣序账号")
        val api = AuthApi(current.baseUrl)
        return try {
            withContext(Dispatchers.IO) { block(api, current.session.accessToken) }
        } catch (e: AuthApiException) {
            if (e.statusCode == 401 && current.session.refreshToken.isNotBlank()) {
                try {
                    val refreshed = withContext(Dispatchers.IO) { api.refresh(current.session.refreshToken) }
                    val updated = StoredAuthSession(current.baseUrl, refreshed.user, refreshed.session)
                    sessionStore.save(updated)
                    stored = updated
                    onSessionChanged(updated)
                    withContext(Dispatchers.IO) { block(api, updated.session.accessToken) }
                } catch (refErr: Exception) {
                    sessionStore.clear()
                    stored = null
                    onSessionChanged(null)
                    throw refErr
                }
            } else {
                throw e
            }
        }
    }

    fun refreshSignedInState() {
        val current = stored ?: return
        scope.launch {
            runCatching {
                val freshUser = withAutoRefresh { api, tok -> api.fetchMe(tok) }
                val latest = stored ?: current
                val merged = latest.copy(user = freshUser)
                sessionStore.save(merged)
                stored = merged
                onSessionChanged(merged)
                if (centerTab == 3) {
                    deviceSessions = withAutoRefresh { api, tok -> api.listSessions(tok) }
                    securityEvents = withAutoRefresh { api, tok -> api.listSecurityEvents(tok) }
                }
            }.onFailure { err ->
                setStatus(err.message ?: "刷新账号状态失败", isError = true)
            }
        }
    }

    LaunchedEffect(stored?.user?.userId, centerTab) {
        if (stored != null) refreshSignedInState()
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(OotdAlabaster)
            .statusBarsPadding()
    ) {
        // 顶栏
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            TextButton(onClick = onBack) {
                Text("← 返回", color = OotdInk, fontWeight = FontWeight.Medium)
            }
            Text(
                text = if (stored != null) "衣序账号与隐私中心" else "衣序 ID 安全登录",
                style = MaterialTheme.typography.titleMedium,
                color = OotdInk,
                fontWeight = FontWeight.SemiBold
            )
            Spacer(Modifier.width(56.dp))
        }
        HorizontalDivider(color = OotdHairline)

        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 18.dp, vertical = 16.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            if (!bannerText.isNullOrBlank()) {
                Surface(
                    shape = RoundedCornerShape(12.dp),
                    color = if (bannerIsError) OotdRoseSoft else OotdJadeSoft,
                    border = BorderStroke(1.dp, if (bannerIsError) OotdRose.copy(alpha = 0.35f) else OotdJade.copy(alpha = 0.35f))
                ) {
                    Text(
                        text = bannerText.orEmpty(),
                        color = if (bannerIsError) OotdRose else OotdJade,
                        fontSize = 13.sp,
                        modifier = Modifier.padding(12.dp)
                    )
                }
            }

            val currentSession = stored
            if (currentSession == null) {
                val activeChallenge = mfaChallenge
                if (activeChallenge != null) {
                    // 两步验证挑战界面
                    AuthSectionCard(title = "两步验证确认") {
                        Text(
                            text = "正在保护账号 ${activeChallenge.accountMasked}，请输入验证器里的 6 位动态码或 8 位一次性恢复码。",
                            fontSize = 13.sp,
                            color = OotdInkMuted
                        )
                        OutlinedTextField(
                            value = mfaCodeInput,
                            onValueChange = { mfaCodeInput = it },
                            label = { Text("6 位动态码 / 8 位恢复码") },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth()
                        )
                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                            OutlinedButton(
                                onClick = {
                                    mfaChallenge = null
                                    mfaCodeInput = ""
                                    setStatus(null)
                                },
                                modifier = Modifier.weight(1f)
                            ) { Text("返回") }
                            Button(
                                enabled = !busy && mfaCodeInput.isNotBlank(),
                                colors = ButtonDefaults.buttonColors(containerColor = OotdInk),
                                modifier = Modifier.weight(1f),
                                onClick = {
                                    busy = true
                                    setStatus(null)
                                    scope.launch {
                                        runCatching {
                                            val cleanUrl = ServerEndpointConfig.normalizeBaseUrl(serverUrl)
                                            val auth = withContext(Dispatchers.IO) {
                                                AuthApi(cleanUrl).verifyMfa(activeChallenge.challengeToken, mfaCodeInput)
                                            }
                                            val saved = StoredAuthSession(cleanUrl, auth.user, auth.session)
                                            sessionStore.save(saved)
                                            stored = saved
                                            mfaChallenge = null
                                            mfaCodeInput = ""
                                            onSessionChanged(saved)
                                            setStatus("两步验证通过，会话已硬件加密保存")
                                        }.onFailure { err ->
                                            setStatus(err.message ?: "两步验证失败", isError = true)
                                        }
                                        busy = false
                                    }
                                }
                            ) { Text(if (busy) "验证中…" else "确认登录") }
                        }
                    }
                } else {
                    // 登录 / 注册切换条
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(12.dp))
                            .background(OotdLinen)
                            .padding(4.dp),
                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        AuthPillTab("账密登录", !isRegisterMode, Modifier.weight(1f)) {
                            isRegisterMode = false
                            setStatus(null)
                        }
                        AuthPillTab("创建新账号", isRegisterMode, Modifier.weight(1f)) {
                            isRegisterMode = true
                            setStatus(null)
                        }
                    }

                    AuthSectionCard(
                        title = if (isRegisterMode) "注册衣序 ID" else "登录衣序 ID",
                        subtitle = "密码采用抗破解 scrypt 加盐存储 · 本地会话经 Android Keystore AES-256 硬件加密"
                    ) {
                        OutlinedTextField(
                            value = accountInput,
                            onValueChange = { accountInput = it },
                            label = { Text("账号（邮箱或 3–32 位用户名）") },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth()
                        )
                        if (isRegisterMode) {
                            OutlinedTextField(
                                value = displayNameInput,
                                onValueChange = { displayNameInput = it },
                                label = { Text("昵称（可选）") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth()
                            )
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                                AuthPillTab("个人穿搭用户", registerRole == "consumer", Modifier.weight(1f)) {
                                    registerRole = "consumer"
                                }
                                AuthPillTab("品牌商家账号", registerRole == "merchant", Modifier.weight(1f)) {
                                    registerRole = "merchant"
                                }
                            }
                        }

                        OutlinedTextField(
                            value = passwordInput,
                            onValueChange = { passwordInput = it },
                            label = { Text(if (isRegisterMode) "密码（至少 10 位）" else "密码") },
                            singleLine = true,
                            visualTransformation = if (showPassword) VisualTransformation.None else PasswordVisualTransformation(),
                            trailingIcon = {
                                TextButton(onClick = { showPassword = !showPassword }) {
                                    Text(if (showPassword) "隐藏" else "显示", fontSize = 12.sp)
                                }
                            },
                            modifier = Modifier.fillMaxWidth()
                        )

                        if (isRegisterMode) {
                            PasswordStrengthBar(passwordInput, accountInput)
                            Surface(
                                shape = RoundedCornerShape(10.dp),
                                color = OotdAccentIndigoSoft,
                                border = BorderStroke(1.dp, OotdAccentIndigo.copy(alpha = 0.2f))
                            ) {
                                Column(Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                    Text("衣序隐私保护承诺", fontWeight = FontWeight.SemiBold, fontSize = 12.5.sp, color = OotdInk)
                                    Text("• 账号与身材数据通过匿名编号隔离，公开分享绝不暴露邮箱或个人身材", fontSize = 11.5.sp, color = OotdInkMuted)
                                    Text("• 手机端登录令牌由系统硬件密钥库加密保护，不留明文", fontSize = 11.5.sp, color = OotdInkMuted)
                                    Text("• 随时可一键关闭 AI 偏好记忆、导出个人数据或永久注销", fontSize = 11.5.sp, color = OotdInkMuted)
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Checkbox(checked = acceptPrivacy, onCheckedChange = { acceptPrivacy = it })
                                        Text("我已阅读并同意衣序隐私保护原则", fontSize = 12.sp, color = OotdInk)
                                    }
                                }
                            }
                        }

                        OutlinedTextField(
                            value = serverUrl,
                            onValueChange = { serverUrl = it },
                            label = { Text("服务端地址（如 http://127.0.0.1:8000）") },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth()
                        )

                        Button(
                            enabled = !busy && accountInput.isNotBlank() && passwordInput.isNotBlank(),
                            colors = ButtonDefaults.buttonColors(containerColor = OotdInk),
                            modifier = Modifier.fillMaxWidth().height(48.dp),
                            onClick = {
                                val urlErr = ServerEndpointConfig.validateBaseUrl(serverUrl)
                                if (urlErr != null) {
                                    setStatus(urlErr, isError = true)
                                    return@Button
                                }
                                val cleanUrl = ServerEndpointConfig.normalizeBaseUrl(serverUrl)
                                busy = true
                                setStatus(null)
                                scope.launch {
                                    runCatching {
                                        val api = AuthApi(cleanUrl)
                                        if (isRegisterMode) {
                                            val auth = withContext(Dispatchers.IO) {
                                                api.register(accountInput, passwordInput, displayNameInput, registerRole, acceptPrivacy)
                                            }
                                            val saved = StoredAuthSession(cleanUrl, auth.user, auth.session)
                                            sessionStore.save(saved)
                                            stored = saved
                                            passwordInput = ""
                                            onSessionChanged(saved)
                                            setStatus("注册成功，已使用硬件密钥库加密保存会话")
                                        } else {
                                            when (val out = withContext(Dispatchers.IO) { api.login(accountInput, passwordInput) }) {
                                                is LoginOutcome.MfaRequired -> {
                                                    mfaChallenge = out
                                                    passwordInput = ""
                                                    setStatus("密码正确，请输入两步验证码完成登录")
                                                }
                                                is LoginOutcome.Authenticated -> {
                                                    val saved = StoredAuthSession(cleanUrl, out.user, out.session)
                                                    sessionStore.save(saved)
                                                    stored = saved
                                                    passwordInput = ""
                                                    onSessionChanged(saved)
                                                    setStatus("登录成功，已启用本地硬件加密会话")
                                                }
                                            }
                                        }
                                    }.onFailure { err ->
                                        setStatus(err.message ?: "请求失败，请确认服务端在线", isError = true)
                                    }
                                    busy = false
                                }
                            }
                        ) {
                            Text(if (busy) "正在安全验证…" else if (isRegisterMode) "创建账号并登录" else "安全登录")
                        }
                    }
                }
            } else {
                // 已登录：用户信息头 + 4 栏目
                val u = currentSession.user
                Surface(
                    shape = RoundedCornerShape(14.dp),
                    color = OotdPaper,
                    border = BorderStroke(1.dp, OotdHairline)
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth().padding(14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        Box(
                            modifier = Modifier.size(44.dp).clip(CircleShape).background(OotdAccentIndigo),
                            contentAlignment = Alignment.Center
                        ) {
                            Text(
                                text = (u.displayName.trim().firstOrNull() ?: '衣').uppercase(),
                                color = Color.White,
                                fontWeight = FontWeight.Bold,
                                fontSize = 18.sp
                            )
                        }
                        Column(modifier = Modifier.weight(1f)) {
                            Text(u.displayName, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, color = OotdInk)
                            Text("${u.accountMasked} · ${if (u.role == "merchant") "商家" else "个人用户"}", fontSize = 12.sp, color = OotdInkMuted)
                            Text(
                                "匿名主体：${u.userId} · 两步验证：${if (u.mfaEnabled) "已开启" else "未开启"}",
                                fontSize = 11.sp,
                                color = OotdInkMuted
                            )
                        }
                    }
                }

                Row(
                    modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(OotdLinen).padding(4.dp),
                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    AuthPillTab("概览", centerTab == 0, Modifier.weight(1f)) { centerTab = 0; setStatus(null) }
                    AuthPillTab("隐私", centerTab == 1, Modifier.weight(1f)) { centerTab = 1; setStatus(null) }
                    AuthPillTab("两步验证", centerTab == 2, Modifier.weight(1f)) { centerTab = 2; setStatus(null) }
                    AuthPillTab("设备", centerTab == 3, Modifier.weight(1f)) { centerTab = 3; setStatus(null) }
                }

                when (centerTab) {
                    0 -> {
                        AuthSectionCard("修改密码", "修改后自动下线其他全部已登录设备") {
                            OutlinedTextField(
                                value = curPwInput,
                                onValueChange = { curPwInput = it },
                                label = { Text("当前密码") },
                                visualTransformation = PasswordVisualTransformation(),
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth()
                            )
                            OutlinedTextField(
                                value = newPwInput,
                                onValueChange = { newPwInput = it },
                                label = { Text("新密码（至少 10 位）") },
                                visualTransformation = PasswordVisualTransformation(),
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth()
                            )
                            PasswordStrengthBar(newPwInput, u.accountMasked)
                            Button(
                                enabled = !busy && curPwInput.isNotBlank() && newPwInput.isNotBlank(),
                                colors = ButtonDefaults.buttonColors(containerColor = OotdInk),
                                modifier = Modifier.fillMaxWidth(),
                                onClick = {
                                    busy = true
                                    scope.launch {
                                        runCatching {
                                            val kicked = withAutoRefresh { api, tok -> api.changePassword(tok, curPwInput, newPwInput) }
                                            curPwInput = ""
                                            newPwInput = ""
                                            setStatus("密码已更新，并自动下线其他 $kicked 台设备")
                                        }.onFailure { setStatus(it.message ?: "改密失败", isError = true) }
                                        busy = false
                                    }
                                }
                            ) { Text("确认修改密码") }
                        }

                        OutlinedButton(
                            enabled = !busy,
                            modifier = Modifier.fillMaxWidth(),
                            onClick = {
                                busy = true
                                scope.launch {
                                    runCatching {
                                        withContext(Dispatchers.IO) {
                                            AuthApi(currentSession.baseUrl).logout(currentSession.session.accessToken)
                                        }
                                    }
                                    sessionStore.clear()
                                    stored = null
                                    onSessionChanged(null)
                                    setStatus("已安全退出当前设备")
                                    busy = false
                                }
                            }
                        ) { Text("退出当前设备登录", color = OotdInk) }
                    }

                    1 -> {
                        val p = u.privacy
                        fun updatePrivacyToggle(transform: (AuthPrivacySettings) -> AuthPrivacySettings) {
                            val next = transform(p)
                            scope.launch {
                                runCatching {
                                    val savedPriv = withAutoRefresh { api, tok -> api.updatePrivacy(tok, next) }
                                    val latest = stored ?: return@launch
                                    val updated = latest.copy(user = latest.user.copy(privacy = savedPriv))
                                    sessionStore.save(updated)
                                    stored = updated
                                    setStatus("隐私设置已即时生效")
                                }.onFailure { setStatus(it.message ?: "保存隐私设置失败", isError = true) }
                            }
                        }

                        AuthSectionCard("细粒度隐私控制", "参考 Apple / Google 隐私中心，每一项开关即时在服务端生效") {
                            PrivacySwitchRow("允许 AI 记住穿衣偏好", "关闭后 AI 仅按当前输入推荐", p.allowAiPreferenceMemory) {
                                updatePrivacyToggle { s -> s.copy(allowAiPreferenceMemory = it) }
                            }
                            PrivacySwitchRow("允许按城市查询实时天气", "关闭后不对外请求位置天气", p.allowWeatherLocation) {
                                updatePrivacyToggle { s -> s.copy(allowWeatherLocation = it) }
                            }
                            PrivacySwitchRow("允许匿名商品试穿统计", "关闭后试穿不计入商家热度", p.allowTryonAnalytics) {
                                updatePrivacyToggle { s -> s.copy(allowTryonAnalytics = it) }
                            }
                            PrivacySwitchRow("允许生成公开分享卡", "关闭后禁止创建新分享链接", p.allowPublicShare) {
                                updatePrivacyToggle { s -> s.copy(allowPublicShare = it) }
                            }
                            PrivacySwitchRow("允许分享附带个人人台", "默认关闭，保护身材隐私", p.allowPersonalBodyInShare) {
                                updatePrivacyToggle { s -> s.copy(allowPersonalBodyInShare = it) }
                            }
                        }

                        AuthSectionCard("个人数据副本导出", "核验密码后生成个人数据 JSON（不含密码与令牌）") {
                            OutlinedTextField(
                                value = exportPw,
                                onValueChange = { exportPw = it },
                                label = { Text("输入当前密码确认") },
                                visualTransformation = PasswordVisualTransformation(),
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth()
                            )
                            OutlinedButton(
                                enabled = !busy && exportPw.isNotBlank(),
                                modifier = Modifier.fillMaxWidth(),
                                onClick = {
                                    busy = true
                                    scope.launch {
                                        runCatching {
                                            val json = withAutoRefresh { api, tok -> api.exportDataJson(tok, exportPw) }
                                            exportPw = ""
                                            exportedPreview = json
                                            copyToClipboard("个人数据 JSON", json)
                                            setStatus("已生成个人数据副本并复制到剪贴板")
                                        }.onFailure { setStatus(it.message ?: "导出失败", isError = true) }
                                        busy = false
                                    }
                                }
                            ) { Text("导出并复制个人数据 JSON") }
                            if (!exportedPreview.isNullOrBlank()) {
                                Text(
                                    text = exportedPreview!!.take(260) + "…",
                                    fontFamily = FontFamily.Monospace,
                                    fontSize = 11.sp,
                                    color = OotdInkMuted
                                )
                            }
                        }

                        AuthSectionCard("永久注销并擦除账号", "将彻底删除账号、偏好、分享与在线会话（不可恢复）") {
                            OutlinedTextField(
                                value = deletePw,
                                onValueChange = { deletePw = it },
                                label = { Text("当前密码") },
                                visualTransformation = PasswordVisualTransformation(),
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth()
                            )
                            OutlinedTextField(
                                value = deletePhrase,
                                onValueChange = { deletePhrase = it },
                                label = { Text("输入 DELETE 确认永久注销") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth()
                            )
                            if (u.mfaEnabled) {
                                OutlinedTextField(
                                    value = deleteMfa,
                                    onValueChange = { deleteMfa = it },
                                    label = { Text("6 位两步验证码或恢复码") },
                                    singleLine = true,
                                    modifier = Modifier.fillMaxWidth()
                                )
                            }
                            Button(
                                enabled = !busy && deletePw.isNotBlank() && deletePhrase == "DELETE",
                                colors = ButtonDefaults.buttonColors(containerColor = OotdRose),
                                modifier = Modifier.fillMaxWidth(),
                                onClick = {
                                    busy = true
                                    scope.launch {
                                        runCatching {
                                            withAutoRefresh { api, tok -> api.deleteAccount(tok, deletePw, deletePhrase, deleteMfa) }
                                            sessionStore.clear()
                                            stored = null
                                            onSessionChanged(null)
                                            setStatus("账号及全部个人数据已永久擦除")
                                        }.onFailure { setStatus(it.message ?: "注销失败", isError = true) }
                                        busy = false
                                    }
                                }
                            ) { Text("永久注销账号") }
                        }
                    }

                    2 -> {
                        if (!u.mfaEnabled) {
                            AuthSectionCard("开启两步验证（2FA）", "兼容 Apple 密码与 Google Authenticator") {
                                val setup = totpSetupInfo
                                if (setup == null) {
                                    OutlinedTextField(
                                        value = totpSetupPw,
                                        onValueChange = { totpSetupPw = it },
                                        label = { Text("验证当前密码以生成密钥") },
                                        visualTransformation = PasswordVisualTransformation(),
                                        singleLine = true,
                                        modifier = Modifier.fillMaxWidth()
                                    )
                                    Button(
                                        enabled = !busy && totpSetupPw.isNotBlank(),
                                        colors = ButtonDefaults.buttonColors(containerColor = OotdInk),
                                        modifier = Modifier.fillMaxWidth(),
                                        onClick = {
                                            busy = true
                                            scope.launch {
                                                runCatching {
                                                    totpSetupInfo = withAutoRefresh { api, tok -> api.setupTotp(tok, totpSetupPw) }
                                                    totpSetupPw = ""
                                                    setStatus("密钥已生成，请录入验证器并提交 6 位动态码")
                                                }.onFailure { setStatus(it.message ?: "生成失败", isError = true) }
                                                busy = false
                                            }
                                        }
                                    ) { Text("生成两步验证密钥") }
                                } else {
                                    Text(setup.note, fontSize = 12.sp, color = OotdInkMuted)
                                    Surface(shape = RoundedCornerShape(10.dp), color = OotdLinen) {
                                        Row(
                                            modifier = Modifier.fillMaxWidth().padding(10.dp),
                                            verticalAlignment = Alignment.CenterVertically,
                                            horizontalArrangement = Arrangement.SpaceBetween
                                        ) {
                                            Text(setup.manualEntryKey, fontFamily = FontFamily.Monospace, fontSize = 13.sp, color = OotdInk)
                                            TextButton(onClick = { copyToClipboard("两步验证密钥", setup.secret) }) {
                                                Text("复制")
                                            }
                                        }
                                    }
                                    OutlinedTextField(
                                        value = totpEnableCode,
                                        onValueChange = { totpEnableCode = it },
                                        label = { Text("输入验证器 6 位动态码") },
                                        singleLine = true,
                                        modifier = Modifier.fillMaxWidth()
                                    )
                                    Button(
                                        enabled = !busy && totpEnableCode.length >= 6,
                                        colors = ButtonDefaults.buttonColors(containerColor = OotdInk),
                                        modifier = Modifier.fillMaxWidth(),
                                        onClick = {
                                            busy = true
                                            scope.launch {
                                                runCatching {
                                                    val codes = withAutoRefresh { api, tok -> api.enableTotp(tok, totpEnableCode) }
                                                    latestRecoveryCodes = codes
                                                    totpSetupInfo = null
                                                    totpEnableCode = ""
                                                    refreshSignedInState()
                                                    setStatus("两步验证已开启，请妥善保存 8 组一次性恢复码")
                                                }.onFailure { setStatus(it.message ?: "激活失败", isError = true) }
                                                busy = false
                                            }
                                        }
                                    ) { Text("确认开启两步验证") }
                                }
                            }
                        } else {
                            AuthSectionCard("两步验证已开启", "剩余可用一次性恢复码：${u.remainingRecoveryCodes} 组") {
                                if (latestRecoveryCodes.isNotEmpty()) {
                                    Text("请立刻保存下方 8 组恢复码（仅显示一次）：", fontSize = 12.sp, fontWeight = FontWeight.Medium, color = OotdInk)
                                    Text(
                                        latestRecoveryCodes.joinToString("   "),
                                        fontFamily = FontFamily.Monospace,
                                        fontSize = 12.5.sp,
                                        color = OotdAccentIndigo
                                    )
                                    OutlinedButton(
                                        onClick = { copyToClipboard("一次性恢复码", latestRecoveryCodes.joinToString("\n")) },
                                        modifier = Modifier.fillMaxWidth()
                                    ) { Text("复制全部恢复码") }
                                }
                                OutlinedTextField(
                                    value = totpDisablePw,
                                    onValueChange = { totpDisablePw = it },
                                    label = { Text("当前密码") },
                                    visualTransformation = PasswordVisualTransformation(),
                                    singleLine = true,
                                    modifier = Modifier.fillMaxWidth()
                                )
                                OutlinedTextField(
                                    value = totpDisableCode,
                                    onValueChange = { totpDisableCode = it },
                                    label = { Text("6 位动态码或恢复码") },
                                    singleLine = true,
                                    modifier = Modifier.fillMaxWidth()
                                )
                                OutlinedButton(
                                    enabled = !busy && totpDisablePw.isNotBlank() && totpDisableCode.isNotBlank(),
                                    modifier = Modifier.fillMaxWidth(),
                                    onClick = {
                                        busy = true
                                        scope.launch {
                                            runCatching {
                                                withAutoRefresh { api, tok -> api.disableTotp(tok, totpDisablePw, totpDisableCode) }
                                                totpDisablePw = ""
                                                totpDisableCode = ""
                                                latestRecoveryCodes = emptyList()
                                                refreshSignedInState()
                                                setStatus("两步验证已关闭")
                                            }.onFailure { setStatus(it.message ?: "关闭失败", isError = true) }
                                            busy = false
                                        }
                                    }
                                ) { Text("验证并关闭两步验证") }
                            }
                        }
                    }

                    else -> {
                        AuthSectionCard("已登录设备（${deviceSessions.size}）") {
                            OutlinedButton(
                                enabled = !busy,
                                modifier = Modifier.fillMaxWidth(),
                                onClick = {
                                    busy = true
                                    scope.launch {
                                        runCatching {
                                            val cnt = withAutoRefresh { api, tok -> api.revokeOtherSessions(tok) }
                                            setStatus("已一键下线其他 $cnt 台设备")
                                            refreshSignedInState()
                                        }.onFailure { setStatus(it.message ?: "操作失败", isError = true) }
                                        busy = false
                                    }
                                }
                            ) { Text("一键下线其他全部设备") }

                            deviceSessions.forEach { s ->
                                Row(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clip(RoundedCornerShape(10.dp))
                                        .background(OotdLinen)
                                        .padding(10.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.SpaceBetween
                                ) {
                                    Column(modifier = Modifier.weight(1f)) {
                                        Text(
                                            text = s.deviceLabel + if (s.isCurrent) "（当前设备）" else "",
                                            fontWeight = FontWeight.Medium,
                                            fontSize = 13.sp,
                                            color = OotdInk
                                        )
                                        Text("网络：${s.ipMasked} · ${s.lastSeenAt.replace("T", " ").replace("Z", "")}", fontSize = 11.sp, color = OotdInkMuted)
                                    }
                                    if (!s.isCurrent) {
                                        TextButton(onClick = {
                                            scope.launch {
                                                runCatching {
                                                    withAutoRefresh { api, tok -> api.revokeSession(tok, s.sessionId) }
                                                    setStatus("已将 ${s.deviceLabel} 移出登录列表")
                                                    refreshSignedInState()
                                                }.onFailure { setStatus(it.message ?: "踢出失败", isError = true) }
                                            }
                                        }) { Text("下线", color = OotdRose) }
                                    }
                                }
                            }
                        }

                        AuthSectionCard("近期安全活动") {
                            if (securityEvents.isEmpty()) {
                                Text("暂无记录", fontSize = 12.sp, color = OotdInkMuted)
                            } else {
                                securityEvents.take(10).forEach { e ->
                                    val dotColor = when (e.severity) {
                                        "critical" -> OotdRose
                                        "warning" -> Color(0xFFD97706)
                                        else -> OotdAccentIndigo
                                    }
                                    Row(
                                        verticalAlignment = Alignment.Top,
                                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                                    ) {
                                        Box(
                                            modifier = Modifier
                                                .padding(top = 5.dp)
                                                .size(8.dp)
                                                .clip(CircleShape)
                                                .background(dotColor)
                                        )
                                        Column {
                                            Text(e.summary, fontSize = 12.5.sp, color = OotdInk)
                                            Text("${e.createdAt.replace("T", " ").replace("Z", "")} · ${e.ipMasked.ifBlank { "脱敏网络" }}", fontSize = 11.sp, color = OotdInkMuted)
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun AuthSectionCard(
    title: String,
    subtitle: String? = null,
    content: @Composable () -> Unit
) {
    Surface(
        shape = RoundedCornerShape(14.dp),
        color = OotdPaper,
        border = BorderStroke(1.dp, OotdHairline)
    ) {
        Column(
            modifier = Modifier.fillMaxWidth().padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(title, fontWeight = FontWeight.SemiBold, fontSize = 14.sp, color = OotdInk)
                if (!subtitle.isNullOrBlank()) {
                    Text(subtitle, fontSize = 11.5.sp, color = OotdInkMuted)
                }
            }
            content()
        }
    }
}

@Composable
private fun AuthPillTab(
    label: String,
    selected: Boolean,
    modifier: Modifier = Modifier,
    onClick: () -> Unit
) {
    Box(
        modifier = modifier
            .clip(RoundedCornerShape(9.dp))
            .background(if (selected) OotdPaper else Color.Transparent)
            .clickable(onClick = onClick)
            .padding(vertical = 8.dp),
        contentAlignment = Alignment.Center
    ) {
        Text(
            text = label,
            fontSize = 12.5.sp,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
            color = if (selected) OotdInk else OotdInkMuted
        )
    }
}

@Composable
private fun PasswordStrengthBar(password: String, account: String) {
    val st = remember(password, account) { PasswordStrengthEvaluator.evaluate(password, account) }
    val activeBars = when {
        password.isEmpty() -> 0
        st.level == "strong" -> 4
        st.level == "good" -> 3
        st.level == "fair" -> 2
        else -> 1
    }
    val barColor = when (st.level) {
        "strong" -> OotdJade
        "good" -> OotdAccentIndigo
        "fair" -> Color(0xFFD97706)
        else -> OotdRose
    }
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(10.dp))
            .background(OotdLinen)
            .padding(10.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Row(modifier = Modifier.weight(1f), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                for (idx in 1..4) {
                    Box(
                        modifier = Modifier
                            .weight(1f)
                            .height(5.dp)
                            .clip(RoundedCornerShape(99.dp))
                            .background(if (idx <= activeBars) barColor else OotdHairline)
                    )
                }
            }
            Text(
                text = if (password.isEmpty()) "待输入" else "${st.label} (${st.score})",
                fontSize = 11.5.sp,
                fontWeight = FontWeight.SemiBold,
                color = if (password.isEmpty()) OotdInkMuted else barColor
            )
        }
        val checkLine = listOf(
            (if (st.lengthOk) "✓" else "○") + " 10位以上",
            (if (st.classesOk) "✓" else "○") + " 多类字符",
            (if (st.notCommonOk) "✓" else "○") + " 非弱口令",
            (if (st.noAccountOk) "✓" else "○") + " 不含账号"
        ).joinToString("  ")
        Text(checkLine, fontSize = 11.sp, color = OotdInkMuted)
    }
}

@Composable
private fun PrivacySwitchRow(
    title: String,
    subtitle: String,
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Column(modifier = Modifier.weight(1f).padding(end = 10.dp)) {
            Text(title, fontSize = 13.sp, fontWeight = FontWeight.Medium, color = OotdInk)
            Text(subtitle, fontSize = 11.5.sp, color = OotdInkMuted)
        }
        Switch(checked = checked, onCheckedChange = onCheckedChange)
    }
}
