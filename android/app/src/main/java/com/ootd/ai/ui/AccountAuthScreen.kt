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
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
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
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.data.AuthApi
import com.ootd.ai.data.AuthApiException
import com.ootd.ai.data.AuthDeviceSession
import com.ootd.ai.data.AuthPrivacySettings
import com.ootd.ai.data.AuthSecurityEvent
import com.ootd.ai.data.AuthSessionStore
import com.ootd.ai.data.LegalDocType
import com.ootd.ai.data.LocalSecureAccountEngine
import com.ootd.ai.data.LoginOutcome
import com.ootd.ai.data.PasswordStrengthEvaluator
import com.ootd.ai.data.StoredAuthSession
import com.ootd.ai.data.TotpSetupInfo
import com.ootd.ai.data.UnifiedAuthGateway
import com.ootd.ai.ui.components.OotdShieldIcon
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdJade
import com.ootd.ai.ui.theme.OotdJadeSoft
import com.ootd.ai.ui.theme.OotdRose
import com.ootd.ai.ui.theme.OotdRoseSoft
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

enum class AccountCenterTab(val index: Int, val label: String) {
    OVERVIEW(0, "安全"),
    PRIVACY(1, "隐私"),
    MFA(2, "两步验证"),
    DEVICES(3, "设备")
}

/**
 * 旗舰级「衣序 ID」登录注册页 + 账号安全与隐私中心（对标 Apple ID / 微信 / 小红书体验）：
 * - 零开发味界面（不暴露服务端 URL，彻底隐藏于系统设置高级栏）；
 * - 云端优先 + 旧服 404/离线自动切入本机硬件加密保险箱，永不出现 "Not Found" 死胡同；
 * - 正式三份法务协议弹窗 + 未勾选协议一键同意确认框 + 游客自由浏览出口；
 * - 6 格苹果风两步验证输入页 + 8 组一次性恢复码；
 * - 已登录状态下完整 4 栏：账号安全与改密 / 隐私中心与数据导出注销 / 两步验证 / 在线设备与安全日志。
 */
@Composable
fun AccountAuthScreen(
    initialBaseUrl: String,
    accountMode: String = "auto",
    initialTab: AccountCenterTab = AccountCenterTab.OVERVIEW,
    sessionStore: AuthSessionStore,
    onBack: () -> Unit,
    onOpenSettings: () -> Unit = {},
    onSessionChanged: (StoredAuthSession?) -> Unit,
    onSpeakCue: (String) -> Unit = {}
) {
    val context = LocalContext.current
    val cs = MaterialTheme.colorScheme
    val scope = rememberCoroutineScope()
    val localEngine = remember(context) { LocalSecureAccountEngine(context) }
    val gateway = remember(initialBaseUrl, accountMode, localEngine) {
        UnifiedAuthGateway(initialBaseUrl, accountMode, localEngine)
    }

    var stored by remember { mutableStateOf(sessionStore.load()) }
    var isRegisterMode by remember { mutableStateOf(false) }
    var mfaChallenge by remember { mutableStateOf<Pair<LoginOutcome.MfaRequired, String>?>(null) }
    var mfaUseRecoveryMode by remember { mutableStateOf(false) }

    // 表单输入
    var accountInput by remember { mutableStateOf("") }
    var passwordInput by remember { mutableStateOf("") }
    var displayNameInput by remember { mutableStateOf("") }
    var registerRole by remember { mutableStateOf("consumer") }
    var agreeLegal by remember { mutableStateOf(false) }
    var showPassword by remember { mutableStateOf(false) }
    var mfaCodeInput by remember { mutableStateOf("") }

    // 协议弹窗与未勾选一键确认弹窗
    var viewingLegalDoc by remember { mutableStateOf<LegalDocType?>(null) }
    var showConsentConfirmDialog by remember { mutableStateOf(false) }

    // 已登录 4 页签
    var centerTab by remember(initialTab) { mutableIntStateOf(initialTab.index) }
    var busy by remember { mutableStateOf(false) }
    var bannerText by remember { mutableStateOf<String?>(null) }
    var bannerIsError by remember { mutableStateOf(false) }

    // 已登录页签子状态
    var editNickInput by remember(stored?.user?.displayName) { mutableStateOf(stored?.user?.displayName.orEmpty()) }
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
        if (!msg.isNullOrBlank()) onSpeakCue(msg)
    }

    fun copyText(label: String, text: String) {
        val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
        cm?.setPrimaryClip(ClipData.newPlainText(label, text))
        Toast.makeText(context, "已复制$label", Toast.LENGTH_SHORT).show()
    }

    suspend fun <T> runAuthed(
        cloudBlock: (AuthApi, String) -> T,
        localBlock: (LocalSecureAccountEngine, String) -> T
    ): T {
        val current = stored ?: throw IllegalStateException("请先登录衣序账号")
        if (gateway.isLocal(current.baseUrl)) {
            return withContext(Dispatchers.IO) { localBlock(localEngine, current.session.accessToken) }
        }
        val api = AuthApi(current.baseUrl)
        return try {
            withContext(Dispatchers.IO) { cloudBlock(api, current.session.accessToken) }
        } catch (e: AuthApiException) {
            if (e.statusCode == 401 && current.session.refreshToken.isNotBlank()) {
                try {
                    val refreshed = withContext(Dispatchers.IO) { api.refresh(current.session.refreshToken) }
                    val updated = StoredAuthSession(current.baseUrl, refreshed.user, refreshed.session)
                    sessionStore.save(updated)
                    stored = updated
                    onSessionChanged(updated)
                    withContext(Dispatchers.IO) { cloudBlock(api, updated.session.accessToken) }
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
                val freshUser = runAuthed(
                    cloudBlock = { api, tok -> api.fetchMe(tok) },
                    localBlock = { eng, tok -> eng.fetchMe(tok) }
                )
                val latest = stored ?: current
                val merged = latest.copy(user = freshUser)
                sessionStore.save(merged)
                stored = merged
                onSessionChanged(merged)
                if (centerTab == AccountCenterTab.DEVICES.index) {
                    deviceSessions = runAuthed(
                        cloudBlock = { api, tok -> api.listSessions(tok) },
                        localBlock = { eng, tok -> eng.listSessions(tok) }
                    )
                    securityEvents = runAuthed(
                        cloudBlock = { api, tok -> api.listSecurityEvents(tok) },
                        localBlock = { eng, tok -> eng.listSecurityEvents(tok) }
                    )
                }
            }.onFailure { err ->
                setStatus(err.message ?: "刷新账号状态失败", isError = true)
            }
        }
    }

    fun executePrimaryAuth() {
        if (accountInput.isBlank() || passwordInput.isBlank()) {
            setStatus("请填写账号和密码", isError = true)
            return
        }
        if (isRegisterMode) {
            val st = PasswordStrengthEvaluator.evaluate(passwordInput, accountInput)
            if (!st.valid) {
                setStatus(st.issues.joinToString("；"), isError = true)
                return
            }
        }
        busy = true
        setStatus(null)
        scope.launch {
            runCatching {
                if (isRegisterMode) {
                    val res = withContext(Dispatchers.IO) {
                        gateway.register(accountInput, passwordInput, displayNameInput, registerRole, true)
                    }
                    val saved = StoredAuthSession(res.effectiveBaseUrl, res.value.user, res.value.session)
                    sessionStore.save(saved)
                    stored = saved
                    passwordInput = ""
                    onSessionChanged(saved)
                    val modeNote = if (res.usedLocalFallback) "（本机硬件加密保险箱已启用）" else "（云端加密同步已启用）"
                    setStatus("欢迎加入衣序$modeNote")
                } else {
                    val res = withContext(Dispatchers.IO) {
                        gateway.login(accountInput, passwordInput)
                    }
                    when (val out = res.value) {
                        is LoginOutcome.MfaRequired -> {
                            mfaChallenge = out to res.effectiveBaseUrl
                            mfaUseRecoveryMode = false
                            mfaCodeInput = ""
                            passwordInput = ""
                            setStatus("密码已验证，请输入 6 位两步验证码")
                        }
                        is LoginOutcome.Authenticated -> {
                            val saved = StoredAuthSession(res.effectiveBaseUrl, out.user, out.session)
                            sessionStore.save(saved)
                            stored = saved
                            passwordInput = ""
                            onSessionChanged(saved)
                            val modeNote = if (res.usedLocalFallback) "（本机硬件保险箱）" else "（云端安全同步）"
                            setStatus("登录成功$modeNote")
                        }
                    }
                }
            }.onFailure { err ->
                setStatus(err.message ?: "登录失败，请重试", isError = true)
            }
            busy = false
        }
    }

    LaunchedEffect(stored?.user?.userId, centerTab) {
        if (stored != null) refreshSignedInState()
    }

    // 正式协议阅读弹窗
    viewingLegalDoc?.let { doc ->
        LegalDocumentDialog(
            docType = doc,
            onDismiss = { viewingLegalDoc = null },
            onAgreeAndDismiss = {
                agreeLegal = true
                viewingLegalDoc = null
            }
        )
    }

    // 苹果/微信式「阅读并同意协议」一键确认弹窗
    if (showConsentConfirmDialog) {
        AlertDialog(
            onDismissRequest = { showConsentConfirmDialog = false },
            containerColor = cs.surface,
            title = {
                Text("服务协议与隐私保护提示", fontWeight = FontWeight.Bold, color = cs.onSurface)
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        text = "登录或注册衣序账号前，请您阅读并同意《衣序用户服务协议》与《衣序隐私保护政策》。",
                        fontSize = 13.sp,
                        color = cs.onSurfaceVariant
                    )
                    Text(
                        text = "• 我们采用高强度慢哈希与手机硬件密钥库保护您的密码和登录状态；\n• 绝不向第三方出售数据，随时可一键导出数据或永久注销。",
                        fontSize = 12.5.sp,
                        lineHeight = 19.sp,
                        color = cs.onSurfaceVariant
                    )
                    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        Text(
                            text = "阅读用户协议",
                            color = OotdAccentIndigo,
                            fontSize = 12.5.sp,
                            textDecoration = TextDecoration.Underline,
                            modifier = Modifier.clickable {
                                showConsentConfirmDialog = false
                                viewingLegalDoc = LegalDocType.USER_AGREEMENT
                            }
                        )
                        Text(
                            text = "阅读隐私政策",
                            color = OotdAccentIndigo,
                            fontSize = 12.5.sp,
                            textDecoration = TextDecoration.Underline,
                            modifier = Modifier.clickable {
                                showConsentConfirmDialog = false
                                viewingLegalDoc = LegalDocType.PRIVACY_POLICY
                            }
                        )
                    }
                }
            },
            dismissButton = {
                TextButton(onClick = { showConsentConfirmDialog = false }) {
                    Text("暂不同意", color = cs.onSurfaceVariant)
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        agreeLegal = true
                        showConsentConfirmDialog = false
                        executePrimaryAuth()
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = cs.primary, contentColor = cs.onPrimary),
                    shape = RoundedCornerShape(10.dp)
                ) {
                    Text("同意并继续")
                }
            }
        )
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(
                Brush.verticalGradient(
                    colors = listOf(cs.background, cs.surfaceVariant.copy(alpha = 0.45f), cs.background)
                )
            )
            .statusBarsPadding()
    ) {
        // 顶栏
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 12.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            TextButton(
                onClick = onBack,
                modifier = Modifier.semantics { contentDescription = "返回上一页" }
            ) {
                Text("← 返回", color = cs.onBackground, fontWeight = FontWeight.Medium)
            }
            Text(
                text = if (stored != null) "账号安全与隐私中心" else if (mfaChallenge != null) "两步验证" else "衣序 ID",
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
                color = cs.onBackground
            )
            TextButton(
                onClick = { viewingLegalDoc = LegalDocType.PRIVACY_POLICY },
                modifier = Modifier.semantics { contentDescription = "查看衣序隐私保护政策" }
            ) {
                Text("隐私说明", color = cs.primary, fontSize = 13.sp)
            }
        }
        HorizontalDivider(color = cs.outline.copy(alpha = 0.35f))

        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp, vertical = 18.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            // 顶部状态提示条
            if (!bannerText.isNullOrBlank()) {
                Surface(
                    shape = RoundedCornerShape(14.dp),
                    color = if (bannerIsError) OotdRoseSoft else OotdJadeSoft,
                    border = BorderStroke(1.dp, if (bannerIsError) OotdRose.copy(alpha = 0.4f) else OotdJade.copy(alpha = 0.4f))
                ) {
                    Text(
                        text = bannerText.orEmpty(),
                        color = if (bannerIsError) OotdRose else OotdJade,
                        fontSize = 13.sp,
                        lineHeight = 19.sp,
                        modifier = Modifier.padding(horizontal = 14.dp, vertical = 11.dp)
                    )
                }
            }

            val currentSession = stored
            if (currentSession == null) {
                val activeMfa = mfaChallenge
                if (activeMfa != null) {
                    // ==================== 旗舰 6 格苹果风两步验证页 ====================
                    val (challenge, effBaseUrl) = activeMfa
                    Column(
                        modifier = Modifier.fillMaxWidth().padding(top = 12.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(14.dp)
                    ) {
                        Box(
                            modifier = Modifier
                                .size(64.dp)
                                .clip(CircleShape)
                                .background(cs.primaryContainer),
                            contentAlignment = Alignment.Center
                        ) {
                            OotdShieldIcon(tint = cs.primary, modifier = Modifier.size(32.dp))
                        }
                        Text(
                            text = "输入两步验证码",
                            style = MaterialTheme.typography.headlineSmall,
                            fontWeight = FontWeight.Bold,
                            color = cs.onBackground
                        )
                        Text(
                            text = "正在保护账号 ${challenge.accountMasked}\n请打开 Apple 密码或 Google Authenticator 查看 6 位动态码",
                            fontSize = 13.sp,
                            lineHeight = 20.sp,
                            color = cs.onSurfaceVariant,
                            textAlign = TextAlign.Center
                        )

                        if (!mfaUseRecoveryMode) {
                            // 6 格视觉验证码框
                            val digits = mfaCodeInput.filter { it.isDigit() }.take(6)
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally)
                            ) {
                                for (i in 0 until 6) {
                                    val ch = digits.getOrNull(i)?.toString() ?: ""
                                    val focused = i == digits.length.coerceAtMost(5)
                                    Surface(
                                        modifier = Modifier.size(width = 46.dp, height = 56.dp),
                                        shape = RoundedCornerShape(14.dp),
                                        color = cs.surface,
                                        border = BorderStroke(
                                            width = if (focused) 2.dp else 1.dp,
                                            color = if (focused) cs.primary else cs.outline
                                        )
                                    ) {
                                        Box(contentAlignment = Alignment.Center) {
                                            Text(
                                                text = ch,
                                                fontSize = 22.sp,
                                                fontWeight = FontWeight.Bold,
                                                color = cs.onSurface
                                            )
                                        }
                                    }
                                }
                            }
                            OutlinedTextField(
                                value = digits,
                                onValueChange = { mfaCodeInput = it.filter { c -> c.isDigit() }.take(6) },
                                label = { Text("输入 6 位数字验证码") },
                                singleLine = true,
                                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                                shape = RoundedCornerShape(14.dp),
                                modifier = Modifier.fillMaxWidth()
                            )
                        } else {
                            OutlinedTextField(
                                value = mfaCodeInput,
                                onValueChange = { mfaCodeInput = it.uppercase().take(12) },
                                label = { Text("输入 8 位一次性恢复码（如 XXXX-XXXX）") },
                                singleLine = true,
                                shape = RoundedCornerShape(14.dp),
                                modifier = Modifier.fillMaxWidth()
                            )
                        }

                        Button(
                            enabled = !busy && mfaCodeInput.length >= 6,
                            colors = ButtonDefaults.buttonColors(containerColor = cs.primary, contentColor = cs.onPrimary),
                            shape = RoundedCornerShape(16.dp),
                            modifier = Modifier.fillMaxWidth().height(52.dp),
                            onClick = {
                                busy = true
                                setStatus(null)
                                scope.launch {
                                    runCatching {
                                        val auth = withContext(Dispatchers.IO) {
                                            gateway.verifyMfa(effBaseUrl, challenge.challengeToken, mfaCodeInput)
                                        }
                                        val saved = StoredAuthSession(effBaseUrl, auth.user, auth.session)
                                        sessionStore.save(saved)
                                        stored = saved
                                        mfaChallenge = null
                                        mfaCodeInput = ""
                                        onSessionChanged(saved)
                                        setStatus("两步验证通过，已安全进入衣序")
                                    }.onFailure { err ->
                                        setStatus(err.message ?: "验证码不正确，请重试", isError = true)
                                    }
                                    busy = false
                                }
                            }
                        ) {
                            Text(if (busy) "正在验证…" else "验证并进入衣序", fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
                        }

                        Row(horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                            TextButton(onClick = {
                                mfaUseRecoveryMode = !mfaUseRecoveryMode
                                mfaCodeInput = ""
                            }) {
                                Text(if (mfaUseRecoveryMode) "改用 6 位验证器动态码" else "手机不在身边？使用恢复码", color = cs.primary)
                            }
                            TextButton(onClick = {
                                mfaChallenge = null
                                mfaCodeInput = ""
                                setStatus(null)
                            }) {
                                Text("返回登录", color = cs.onSurfaceVariant)
                            }
                        }
                    }
                } else {
                    // ==================== 旗舰消费级登录 / 注册页 ====================
                    // 1. 品牌视觉抬头
                    Column(
                        modifier = Modifier.fillMaxWidth().padding(top = 6.dp, bottom = 4.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        Surface(
                            modifier = Modifier.size(62.dp),
                            shape = RoundedCornerShape(18.dp),
                            color = cs.primary,
                            shadowElevation = 6.dp
                        ) {
                            Box(contentAlignment = Alignment.Center) {
                                Text(
                                    text = "衣序",
                                    color = cs.onPrimary,
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 20.sp,
                                    letterSpacing = 1.sp
                                )
                            }
                        }
                        Text(
                            text = if (isRegisterMode) "创建你的衣序 ID" else "欢迎来到衣序",
                            style = MaterialTheme.typography.headlineSmall,
                            fontWeight = FontWeight.Bold,
                            color = cs.onBackground
                        )
                        Text(
                            text = "随身 3D 私人试衣间 · 端到端隐私守护",
                            fontSize = 13.sp,
                            color = cs.onSurfaceVariant
                        )
                    }

                    // 2. 极简圆角登录/注册卡片
                    Surface(
                        shape = RoundedCornerShape(22.dp),
                        color = cs.surface,
                        border = BorderStroke(1.dp, cs.outline.copy(alpha = 0.55f)),
                        shadowElevation = 2.dp
                    ) {
                        Column(
                            modifier = Modifier.fillMaxWidth().padding(18.dp),
                            verticalArrangement = Arrangement.spacedBy(14.dp)
                        ) {
                            // 模式分段胶囊
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clip(RoundedCornerShape(14.dp))
                                    .background(cs.surfaceVariant)
                                    .padding(4.dp),
                                horizontalArrangement = Arrangement.spacedBy(6.dp)
                            ) {
                                ModePill("账密登录", !isRegisterMode, Modifier.weight(1f)) {
                                    isRegisterMode = false
                                    setStatus(null)
                                }
                                ModePill("注册账号", isRegisterMode, Modifier.weight(1f)) {
                                    isRegisterMode = true
                                    setStatus(null)
                                }
                            }

                            OutlinedTextField(
                                value = accountInput,
                                onValueChange = { accountInput = it },
                                label = { Text("邮箱或用户名") },
                                placeholder = { Text("如 name@example.com 或 studio_01") },
                                singleLine = true,
                                shape = RoundedCornerShape(14.dp),
                                modifier = Modifier.fillMaxWidth()
                            )

                            if (isRegisterMode) {
                                OutlinedTextField(
                                    value = displayNameInput,
                                    onValueChange = { displayNameInput = it },
                                    label = { Text("称呼 / 昵称（可选）") },
                                    placeholder = { Text("你想在衣序里怎么被称呼") },
                                    singleLine = true,
                                    shape = RoundedCornerShape(14.dp),
                                    modifier = Modifier.fillMaxWidth()
                                )
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                                ) {
                                    RoleChip("个人穿搭用户", registerRole == "consumer", Modifier.weight(1f)) {
                                        registerRole = "consumer"
                                    }
                                    RoleChip("品牌商家入驻", registerRole == "merchant", Modifier.weight(1f)) {
                                        registerRole = "merchant"
                                    }
                                }
                            }

                            OutlinedTextField(
                                value = passwordInput,
                                onValueChange = { passwordInput = it },
                                label = { Text(if (isRegisterMode) "设置安全密码（至少 10 位）" else "登录密码") },
                                singleLine = true,
                                shape = RoundedCornerShape(14.dp),
                                visualTransformation = if (showPassword) VisualTransformation.None else PasswordVisualTransformation(),
                                trailingIcon = {
                                    TextButton(onClick = { showPassword = !showPassword }) {
                                        Text(if (showPassword) "隐藏" else "显示", fontSize = 12.5.sp, color = cs.primary)
                                    }
                                },
                                modifier = Modifier.fillMaxWidth()
                            )

                            if (isRegisterMode) {
                                FlagshipPasswordStrengthBar(passwordInput, accountInput)
                            }

                            // 主操作大按钮
                            Button(
                                enabled = !busy,
                                colors = ButtonDefaults.buttonColors(containerColor = cs.primary, contentColor = cs.onPrimary),
                                shape = RoundedCornerShape(16.dp),
                                modifier = Modifier.fillMaxWidth().height(54.dp),
                                onClick = {
                                    if (!agreeLegal) {
                                        showConsentConfirmDialog = true
                                    } else {
                                        executePrimaryAuth()
                                    }
                                }
                            ) {
                                if (busy) {
                                    CircularProgressIndicator(
                                        modifier = Modifier.size(20.dp),
                                        strokeWidth = 2.dp,
                                        color = cs.onPrimary
                                    )
                                    Spacer(Modifier.width(8.dp))
                                    Text("正在安全加密验证…", fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
                                } else {
                                    Text(
                                        text = if (isRegisterMode) "创建衣序账号" else "立即安全登录",
                                        fontSize = 15.5.sp,
                                        fontWeight = FontWeight.SemiBold
                                    )
                                }
                            }

                            // 协议勾选行（对标微信 / 小红书 / 苹果）
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                verticalAlignment = Alignment.Top
                            ) {
                                Checkbox(
                                    checked = agreeLegal,
                                    onCheckedChange = { agreeLegal = it },
                                    modifier = Modifier.size(24.dp).padding(top = 2.dp)
                                )
                                Spacer(Modifier.width(8.dp))
                                Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                    Text(
                                        text = "我已阅读并同意以下隐私与服务条款：",
                                        fontSize = 12.sp,
                                        color = cs.onSurfaceVariant
                                    )
                                    Row(
                                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                                        modifier = Modifier.fillMaxWidth()
                                    ) {
                                        Text(
                                            text = "《用户服务协议》",
                                            fontSize = 12.sp,
                                            fontWeight = FontWeight.Medium,
                                            color = OotdAccentIndigo,
                                            textDecoration = TextDecoration.Underline,
                                            modifier = Modifier.clickable { viewingLegalDoc = LegalDocType.USER_AGREEMENT }
                                        )
                                        Text(
                                            text = "《隐私保护政策》",
                                            fontSize = 12.sp,
                                            fontWeight = FontWeight.Medium,
                                            color = OotdAccentIndigo,
                                            textDecoration = TextDecoration.Underline,
                                            modifier = Modifier.clickable { viewingLegalDoc = LegalDocType.PRIVACY_POLICY }
                                        )
                                        Text(
                                            text = "《信息清单》",
                                            fontSize = 12.sp,
                                            fontWeight = FontWeight.Medium,
                                            color = OotdAccentIndigo,
                                            textDecoration = TextDecoration.Underline,
                                            modifier = Modifier.clickable { viewingLegalDoc = LegalDocType.DATA_CHECKLIST }
                                        )
                                    }
                                }
                            }
                        }
                    }

                    // 3. 苹果级隐私信任背书卡
                    Surface(
                        shape = RoundedCornerShape(16.dp),
                        color = cs.surfaceVariant.copy(alpha = 0.65f),
                        border = BorderStroke(1.dp, cs.outline.copy(alpha = 0.4f))
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth().padding(14.dp),
                            horizontalArrangement = Arrangement.spacedBy(12.dp),
                            verticalAlignment = Alignment.Top
                        ) {
                            OotdShieldIcon(tint = cs.primary, modifier = Modifier.size(22.dp))
                            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Text(
                                    text = "Apple & Google 级隐私保护承诺",
                                    fontSize = 13.sp,
                                    fontWeight = FontWeight.SemiBold,
                                    color = cs.onSurface
                                )
                                Text(
                                    text = "口令永不存明文 · 手机端采用硬件密钥库 AES-256 加密 · 离线自动启用本机加密保险箱 · 随时可一键导出数据或永久注销。",
                                    fontSize = 11.5.sp,
                                    lineHeight = 17.sp,
                                    color = cs.onSurfaceVariant
                                )
                            }
                        }
                    }

                    // 4. 底部游客出口 + 高级设置快捷入口
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        TextButton(onClick = onBack) {
                            Text("暂不登录，先游客逛逛", color = cs.onSurfaceVariant, fontSize = 13.sp)
                        }
                        TextButton(onClick = onOpenSettings) {
                            Text("服务器与无障碍设置 →", color = cs.primary, fontSize = 13.sp)
                        }
                    }
                }
            } else {
                // ==================== 已登录：4 栏账号安全与隐私保护中心 ====================
                val u = currentSession.user
                val isLocalVault = gateway.isLocal(currentSession.baseUrl)

                Surface(
                    shape = RoundedCornerShape(18.dp),
                    color = cs.surface,
                    border = BorderStroke(1.dp, cs.outline.copy(alpha = 0.5f))
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth().padding(16.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(14.dp)
                    ) {
                        Box(
                            modifier = Modifier.size(48.dp).clip(CircleShape).background(cs.primary),
                            contentAlignment = Alignment.Center
                        ) {
                            Text(
                                text = (u.displayName.trim().firstOrNull() ?: '衣').uppercase(),
                                color = cs.onPrimary,
                                fontWeight = FontWeight.Bold,
                                fontSize = 19.sp
                            )
                        }
                        Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                Text(u.displayName, fontWeight = FontWeight.Bold, fontSize = 16.sp, color = cs.onSurface)
                                Surface(
                                    shape = RoundedCornerShape(99.dp),
                                    color = if (isLocalVault) OotdJadeSoft else cs.primaryContainer
                                ) {
                                    Text(
                                        text = if (isLocalVault) "本机硬件加密" else "云端安全同步",
                                        fontSize = 10.5.sp,
                                        fontWeight = FontWeight.SemiBold,
                                        color = if (isLocalVault) OotdJade else cs.onPrimaryContainer,
                                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp)
                                    )
                                }
                            }
                            Text("${u.accountMasked} · ${if (u.role == "merchant") "商家账号" else "个人用户"}", fontSize = 12.5.sp, color = cs.onSurfaceVariant)
                            Text("匿名主体：${u.userId} · 两步验证：${if (u.mfaEnabled) "已保护" else "未开启"}", fontSize = 11.sp, color = cs.onSurfaceVariant)
                        }
                    }
                }

                // 4 页签栏
                Row(
                    modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(cs.surfaceVariant).padding(4.dp),
                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    AccountCenterTab.entries.forEach { tab ->
                        ModePill(tab.label, centerTab == tab.index, Modifier.weight(1f)) {
                            centerTab = tab.index
                            setStatus(null)
                        }
                    }
                }

                when (centerTab) {
                    AccountCenterTab.OVERVIEW.index -> {
                        CenterCard("个人资料") {
                            OutlinedTextField(
                                value = editNickInput,
                                onValueChange = { editNickInput = it },
                                label = { Text("显示昵称") },
                                singleLine = true,
                                shape = RoundedCornerShape(12.dp),
                                modifier = Modifier.fillMaxWidth()
                            )
                            OutlinedButton(
                                enabled = !busy && editNickInput.isNotBlank() && editNickInput != u.displayName,
                                shape = RoundedCornerShape(12.dp),
                                modifier = Modifier.fillMaxWidth(),
                                onClick = {
                                    busy = true
                                    scope.launch {
                                        runCatching {
                                            val updatedUser = runAuthed(
                                                cloudBlock = { api, tok -> api.updateDisplayName(tok, editNickInput) },
                                                localBlock = { eng, tok -> eng.updateDisplayName(tok, editNickInput) }
                                            )
                                            val latest = stored ?: return@runCatching
                                            val merged = latest.copy(user = updatedUser)
                                            sessionStore.save(merged)
                                            stored = merged
                                            onSessionChanged(merged)
                                            setStatus("昵称已更新")
                                        }.onFailure { setStatus(it.message ?: "更新失败", isError = true) }
                                        busy = false
                                    }
                                }
                            ) { Text("保存昵称") }
                        }

                        CenterCard("修改密码", "修改成功后将自动下线其他所有已登录设备") {
                            OutlinedTextField(
                                value = curPwInput,
                                onValueChange = { curPwInput = it },
                                label = { Text("当前密码") },
                                visualTransformation = PasswordVisualTransformation(),
                                singleLine = true,
                                shape = RoundedCornerShape(12.dp),
                                modifier = Modifier.fillMaxWidth()
                            )
                            OutlinedTextField(
                                value = newPwInput,
                                onValueChange = { newPwInput = it },
                                label = { Text("新密码（至少 10 位）") },
                                visualTransformation = PasswordVisualTransformation(),
                                singleLine = true,
                                shape = RoundedCornerShape(12.dp),
                                modifier = Modifier.fillMaxWidth()
                            )
                            FlagshipPasswordStrengthBar(newPwInput, u.accountMasked)
                            Button(
                                enabled = !busy && curPwInput.isNotBlank() && newPwInput.isNotBlank(),
                                colors = ButtonDefaults.buttonColors(containerColor = cs.primary, contentColor = cs.onPrimary),
                                shape = RoundedCornerShape(12.dp),
                                modifier = Modifier.fillMaxWidth().height(48.dp),
                                onClick = {
                                    busy = true
                                    scope.launch {
                                        runCatching {
                                            val kicked = runAuthed(
                                                cloudBlock = { api, tok -> api.changePassword(tok, curPwInput, newPwInput) },
                                                localBlock = { eng, tok -> eng.changePassword(tok, curPwInput, newPwInput) }
                                            )
                                            curPwInput = ""
                                            newPwInput = ""
                                            setStatus("密码已安全更新，并已自动下线其他 $kicked 台设备")
                                        }.onFailure { setStatus(it.message ?: "修改失败", isError = true) }
                                        busy = false
                                    }
                                }
                            ) { Text("确认修改密码") }
                        }

                        OutlinedButton(
                            enabled = !busy,
                            shape = RoundedCornerShape(14.dp),
                            modifier = Modifier.fillMaxWidth().height(48.dp),
                            onClick = {
                                busy = true
                                scope.launch {
                                    runCatching {
                                        runAuthed(
                                            cloudBlock = { api, tok -> api.logout(tok) },
                                            localBlock = { eng, tok -> eng.logout(tok) }
                                        )
                                    }
                                    sessionStore.clear()
                                    stored = null
                                    onSessionChanged(null)
                                    setStatus("已安全退出当前设备")
                                    busy = false
                                }
                            }
                        ) { Text("退出当前账号登录", color = OotdRose, fontWeight = FontWeight.SemiBold) }
                    }

                    AccountCenterTab.PRIVACY.index -> {
                        val p = u.privacy
                        fun togglePrivacy(transform: (AuthPrivacySettings) -> AuthPrivacySettings) {
                            val next = transform(p)
                            scope.launch {
                                runCatching {
                                    val savedPriv = runAuthed(
                                        cloudBlock = { api, tok -> api.updatePrivacy(tok, next) },
                                        localBlock = { eng, tok -> eng.updatePrivacy(tok, next) }
                                    )
                                    val latest = stored ?: return@runCatching
                                    val updated = latest.copy(user = latest.user.copy(privacy = savedPriv))
                                    sessionStore.save(updated)
                                    stored = updated
                                    setStatus("隐私设置已保存并即时生效")
                                }.onFailure { setStatus(it.message ?: "保存隐私设置失败", isError = true) }
                            }
                        }

                        CenterCard("细粒度隐私控制（即时生效）", "同意版本 ${p.consentVersion} · 所有开关均真实生效") {
                            FlagshipPrivacySwitch("允许 AI 记住穿衣偏好", "关闭后 AI 仅按当次场景推荐，不读取历史色系偏好", p.allowAiPreferenceMemory) {
                                togglePrivacy { s -> s.copy(allowAiPreferenceMemory = it) }
                            }
                            FlagshipPrivacySwitch("允许按城市查询实时天气", "关闭后不对外发起位置天气查询", p.allowWeatherLocation) {
                                togglePrivacy { s -> s.copy(allowWeatherLocation = it) }
                            }
                            FlagshipPrivacySwitch("允许匿名商品试穿统计", "关闭后试穿行为不计入商家热度统计", p.allowTryonAnalytics) {
                                togglePrivacy { s -> s.copy(allowTryonAnalytics = it) }
                            }
                            FlagshipPrivacySwitch("允许生成公开穿搭分享卡", "关闭后禁止创建新的公开分享链接", p.allowPublicShare) {
                                togglePrivacy { s -> s.copy(allowPublicShare = it) }
                            }
                            FlagshipPrivacySwitch("公开分享禁止带个人人台", "默认关闭暴露个人身材，强烈建议保持关闭", p.allowPersonalBodyInShare) {
                                togglePrivacy { s -> s.copy(allowPersonalBodyInShare = it) }
                            }
                            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                TextButton(onClick = { viewingLegalDoc = LegalDocType.PRIVACY_POLICY }) {
                                    Text("查看隐私政策全文", fontSize = 12.5.sp)
                                }
                                TextButton(onClick = { viewingLegalDoc = LegalDocType.DATA_CHECKLIST }) {
                                    Text("个人信息收集清单", fontSize = 12.5.sp)
                                }
                            }
                        }

                        CenterCard("个人数据副本导出（Takeout 模式）", "验证当前密码后一键导出全部个人数据 JSON，绝不含密码和令牌") {
                            OutlinedTextField(
                                value = exportPw,
                                onValueChange = { exportPw = it },
                                label = { Text("输入当前密码以确认身份") },
                                visualTransformation = PasswordVisualTransformation(),
                                singleLine = true,
                                shape = RoundedCornerShape(12.dp),
                                modifier = Modifier.fillMaxWidth()
                            )
                            OutlinedButton(
                                enabled = !busy && exportPw.isNotBlank(),
                                shape = RoundedCornerShape(12.dp),
                                modifier = Modifier.fillMaxWidth(),
                                onClick = {
                                    busy = true
                                    scope.launch {
                                        runCatching {
                                            val json = runAuthed(
                                                cloudBlock = { api, tok -> api.exportDataJson(tok, exportPw) },
                                                localBlock = { eng, tok -> eng.exportDataJson(tok, exportPw) }
                                            )
                                            exportPw = ""
                                            exportedPreview = json
                                            copyText("个人数据副本 JSON", json)
                                            setStatus("已生成完整个人数据副本并复制到剪贴板")
                                        }.onFailure { setStatus(it.message ?: "导出失败", isError = true) }
                                        busy = false
                                    }
                                }
                            ) { Text("导出并复制个人数据 JSON") }
                            if (!exportedPreview.isNullOrBlank()) {
                                Text(
                                    text = exportedPreview!!.take(280) + "…",
                                    fontFamily = FontFamily.Monospace,
                                    fontSize = 11.sp,
                                    color = cs.onSurfaceVariant
                                )
                            }
                        }

                        CenterCard("永久注销并擦除账号（不可恢复）", "立即清空账号、全部会话、偏好设置与名下分享链接") {
                            OutlinedTextField(
                                value = deletePw,
                                onValueChange = { deletePw = it },
                                label = { Text("当前密码") },
                                visualTransformation = PasswordVisualTransformation(),
                                singleLine = true,
                                shape = RoundedCornerShape(12.dp),
                                modifier = Modifier.fillMaxWidth()
                            )
                            OutlinedTextField(
                                value = deletePhrase,
                                onValueChange = { deletePhrase = it },
                                label = { Text("请输入大写 DELETE 确认永久注销") },
                                singleLine = true,
                                shape = RoundedCornerShape(12.dp),
                                modifier = Modifier.fillMaxWidth()
                            )
                            if (u.mfaEnabled) {
                                OutlinedTextField(
                                    value = deleteMfa,
                                    onValueChange = { deleteMfa = it },
                                    label = { Text("6 位两步验证码或恢复码") },
                                    singleLine = true,
                                    shape = RoundedCornerShape(12.dp),
                                    modifier = Modifier.fillMaxWidth()
                                )
                            }
                            Button(
                                enabled = !busy && deletePw.isNotBlank() && deletePhrase == "DELETE",
                                colors = ButtonDefaults.buttonColors(containerColor = OotdRose, contentColor = Color.White),
                                shape = RoundedCornerShape(12.dp),
                                modifier = Modifier.fillMaxWidth().height(48.dp),
                                onClick = {
                                    busy = true
                                    scope.launch {
                                        runCatching {
                                            runAuthed(
                                                cloudBlock = { api, tok -> api.deleteAccount(tok, deletePw, deletePhrase, deleteMfa) },
                                                localBlock = { eng, tok -> eng.deleteAccount(tok, deletePw, deletePhrase, deleteMfa) }
                                            )
                                            sessionStore.clear()
                                            stored = null
                                            onSessionChanged(null)
                                            setStatus("账号及全部个人数据已永久擦除")
                                        }.onFailure { setStatus(it.message ?: "注销失败", isError = true) }
                                        busy = false
                                    }
                                }
                            ) { Text("永久注销并擦除全部数据") }
                        }
                    }

                    AccountCenterTab.MFA.index -> {
                        if (!u.mfaEnabled) {
                            CenterCard("开启两步验证（2FA）", "兼容 Apple 密码与 Google Authenticator，防止密码泄露后被盗号") {
                                val setup = totpSetupInfo
                                if (setup == null) {
                                    OutlinedTextField(
                                        value = totpSetupPw,
                                        onValueChange = { totpSetupPw = it },
                                        label = { Text("输入当前密码以生成密钥") },
                                        visualTransformation = PasswordVisualTransformation(),
                                        singleLine = true,
                                        shape = RoundedCornerShape(12.dp),
                                        modifier = Modifier.fillMaxWidth()
                                    )
                                    Button(
                                        enabled = !busy && totpSetupPw.isNotBlank(),
                                        colors = ButtonDefaults.buttonColors(containerColor = cs.primary, contentColor = cs.onPrimary),
                                        shape = RoundedCornerShape(12.dp),
                                        modifier = Modifier.fillMaxWidth().height(48.dp),
                                        onClick = {
                                            busy = true
                                            scope.launch {
                                                runCatching {
                                                    totpSetupInfo = runAuthed(
                                                        cloudBlock = { api, tok -> api.setupTotp(tok, totpSetupPw) },
                                                        localBlock = { eng, tok -> eng.setupTotp(tok, totpSetupPw) }
                                                    )
                                                    totpSetupPw = ""
                                                    setStatus("密钥已生成，请录入验证器并提交 6 位动态码")
                                                }.onFailure { setStatus(it.message ?: "生成密钥失败", isError = true) }
                                                busy = false
                                            }
                                        }
                                    ) { Text("开始配置两步验证") }
                                } else {
                                    Text(setup.note, fontSize = 12.5.sp, color = cs.onSurfaceVariant)
                                    Surface(shape = RoundedCornerShape(12.dp), color = cs.surfaceVariant) {
                                        Row(
                                            modifier = Modifier.fillMaxWidth().padding(12.dp),
                                            verticalAlignment = Alignment.CenterVertically,
                                            horizontalArrangement = Arrangement.SpaceBetween
                                        ) {
                                            Text(setup.manualEntryKey, fontFamily = FontFamily.Monospace, fontSize = 13.sp, color = cs.onSurface)
                                            TextButton(onClick = { copyText("两步验证密钥", setup.secret) }) {
                                                Text("复制")
                                            }
                                        }
                                    }
                                    OutlinedTextField(
                                        value = totpEnableCode,
                                        onValueChange = { totpEnableCode = it.filter { c -> c.isDigit() }.take(6) },
                                        label = { Text("输入验证器显示的 6 位数字") },
                                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                                        singleLine = true,
                                        shape = RoundedCornerShape(12.dp),
                                        modifier = Modifier.fillMaxWidth()
                                    )
                                    Button(
                                        enabled = !busy && totpEnableCode.length == 6,
                                        colors = ButtonDefaults.buttonColors(containerColor = cs.primary, contentColor = cs.onPrimary),
                                        shape = RoundedCornerShape(12.dp),
                                        modifier = Modifier.fillMaxWidth().height(48.dp),
                                        onClick = {
                                            busy = true
                                            scope.launch {
                                                runCatching {
                                                    val codes = runAuthed(
                                                        cloudBlock = { api, tok -> api.enableTotp(tok, totpEnableCode) },
                                                        localBlock = { eng, tok -> eng.enableTotp(tok, totpEnableCode) }
                                                    )
                                                    latestRecoveryCodes = codes
                                                    totpSetupInfo = null
                                                    totpEnableCode = ""
                                                    refreshSignedInState()
                                                    setStatus("两步验证已正式开启，请立刻保存下方 8 组恢复码")
                                                }.onFailure { setStatus(it.message ?: "激活失败", isError = true) }
                                                busy = false
                                            }
                                        }
                                    ) { Text("确认激活两步验证") }
                                }
                            }
                        } else {
                            CenterCard("两步验证已开启（高安全等级）", "当前剩余可用一次性恢复码：${u.remainingRecoveryCodes} 组") {
                                if (latestRecoveryCodes.isNotEmpty()) {
                                    Surface(shape = RoundedCornerShape(12.dp), color = cs.surfaceVariant) {
                                        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                            Text("请妥善离线保存这 8 组一次性恢复码（关闭后不再显示）：", fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = cs.onSurface)
                                            Text(
                                                text = latestRecoveryCodes.joinToString("   "),
                                                fontFamily = FontFamily.Monospace,
                                                fontSize = 13.sp,
                                                color = cs.primary
                                            )
                                            OutlinedButton(
                                                onClick = { copyText("8 组恢复码", latestRecoveryCodes.joinToString("\n")) },
                                                modifier = Modifier.fillMaxWidth()
                                            ) { Text("一键复制全部恢复码") }
                                        }
                                    }
                                }
                                OutlinedTextField(
                                    value = totpDisablePw,
                                    onValueChange = { totpDisablePw = it },
                                    label = { Text("当前密码") },
                                    visualTransformation = PasswordVisualTransformation(),
                                    singleLine = true,
                                    shape = RoundedCornerShape(12.dp),
                                    modifier = Modifier.fillMaxWidth()
                                )
                                OutlinedTextField(
                                    value = totpDisableCode,
                                    onValueChange = { totpDisableCode = it },
                                    label = { Text("6 位动态码或恢复码") },
                                    singleLine = true,
                                    shape = RoundedCornerShape(12.dp),
                                    modifier = Modifier.fillMaxWidth()
                                )
                                OutlinedButton(
                                    enabled = !busy && totpDisablePw.isNotBlank() && totpDisableCode.isNotBlank(),
                                    shape = RoundedCornerShape(12.dp),
                                    modifier = Modifier.fillMaxWidth(),
                                    onClick = {
                                        busy = true
                                        scope.launch {
                                            runCatching {
                                                runAuthed(
                                                    cloudBlock = { api, tok -> api.disableTotp(tok, totpDisablePw, totpDisableCode) },
                                                    localBlock = { eng, tok -> eng.disableTotp(tok, totpDisablePw, totpDisableCode) }
                                                )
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
                        CenterCard("已登录设备（${deviceSessions.size}）") {
                            OutlinedButton(
                                enabled = !busy,
                                shape = RoundedCornerShape(12.dp),
                                modifier = Modifier.fillMaxWidth(),
                                onClick = {
                                    busy = true
                                    scope.launch {
                                        runCatching {
                                            val cnt = runAuthed(
                                                cloudBlock = { api, tok -> api.revokeOtherSessions(tok) },
                                                localBlock = { eng, tok -> eng.revokeOtherSessions(tok) }
                                            )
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
                                        .clip(RoundedCornerShape(12.dp))
                                        .background(cs.surfaceVariant)
                                        .padding(12.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.SpaceBetween
                                ) {
                                    Column(modifier = Modifier.weight(1f)) {
                                        Text(
                                            text = s.deviceLabel + if (s.isCurrent) "（当前设备）" else "",
                                            fontWeight = FontWeight.SemiBold,
                                            fontSize = 13.sp,
                                            color = cs.onSurface
                                        )
                                        Text(
                                            text = "网络：${s.ipMasked} · ${s.lastSeenAt.replace("T", " ").replace("Z", "")}",
                                            fontSize = 11.5.sp,
                                            color = cs.onSurfaceVariant
                                        )
                                    }
                                    if (!s.isCurrent) {
                                        TextButton(onClick = {
                                            scope.launch {
                                                runCatching {
                                                    runAuthed(
                                                        cloudBlock = { api, tok -> api.revokeSession(tok, s.sessionId) },
                                                        localBlock = { eng, tok -> eng.revokeSession(tok, s.sessionId) }
                                                    )
                                                    setStatus("已移出设备 ${s.deviceLabel}")
                                                    refreshSignedInState()
                                                }.onFailure { setStatus(it.message ?: "移出失败", isError = true) }
                                            }
                                        }) { Text("下线", color = OotdRose) }
                                    }
                                }
                            }
                        }

                        CenterCard("近期安全活动") {
                            if (securityEvents.isEmpty()) {
                                Text("暂无记录", fontSize = 12.5.sp, color = cs.onSurfaceVariant)
                            } else {
                                securityEvents.take(12).forEach { e ->
                                    val dot = when (e.severity) {
                                        "critical" -> OotdRose
                                        "warning" -> Color(0xFFD97706)
                                        else -> OotdAccentIndigo
                                    }
                                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.Top) {
                                        Box(Modifier.padding(top = 5.dp).size(8.dp).clip(CircleShape).background(dot))
                                        Column {
                                            Text(e.summary, fontSize = 13.sp, color = cs.onSurface)
                                            Text("${e.createdAt.replace("T", " ").replace("Z", "")} · ${e.ipMasked.ifBlank { "脱敏网络" }}", fontSize = 11.sp, color = cs.onSurfaceVariant)
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            Spacer(Modifier.height(20.dp))
        }
    }
}

@Composable
private fun CenterCard(
    title: String,
    subtitle: String? = null,
    content: @Composable () -> Unit
) {
    val cs = MaterialTheme.colorScheme
    Surface(
        shape = RoundedCornerShape(18.dp),
        color = cs.surface,
        border = BorderStroke(1.dp, cs.outline.copy(alpha = 0.5f))
    ) {
        Column(
            modifier = Modifier.fillMaxWidth().padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(11.dp)
        ) {
            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(title, fontWeight = FontWeight.Bold, fontSize = 14.5.sp, color = cs.onSurface)
                if (!subtitle.isNullOrBlank()) {
                    Text(subtitle, fontSize = 12.sp, color = cs.onSurfaceVariant)
                }
            }
            content()
        }
    }
}

@Composable
private fun ModePill(
    label: String,
    selected: Boolean,
    modifier: Modifier = Modifier,
    onClick: () -> Unit
) {
    val cs = MaterialTheme.colorScheme
    Box(
        modifier = modifier
            .clip(RoundedCornerShape(11.dp))
            .background(if (selected) cs.surface else Color.Transparent)
            .clickable(onClick = onClick)
            .heightIn(min = 40.dp),
        contentAlignment = Alignment.Center
    ) {
        Text(
            text = label,
            fontSize = 13.sp,
            fontWeight = if (selected) FontWeight.Bold else FontWeight.Medium,
            color = if (selected) cs.onSurface else cs.onSurfaceVariant
        )
    }
}

@Composable
private fun RoleChip(
    label: String,
    selected: Boolean,
    modifier: Modifier = Modifier,
    onClick: () -> Unit
) {
    val cs = MaterialTheme.colorScheme
    Surface(
        modifier = modifier.clip(RoundedCornerShape(12.dp)).clickable(onClick = onClick),
        shape = RoundedCornerShape(12.dp),
        color = if (selected) cs.primaryContainer else cs.surface,
        border = BorderStroke(1.dp, if (selected) cs.primary else cs.outline)
    ) {
        Box(modifier = Modifier.padding(vertical = 10.dp), contentAlignment = Alignment.Center) {
            Text(
                text = label,
                fontSize = 12.5.sp,
                fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
                color = if (selected) cs.onPrimaryContainer else cs.onSurfaceVariant
            )
        }
    }
}

@Composable
private fun FlagshipPasswordStrengthBar(password: String, account: String) {
    val cs = MaterialTheme.colorScheme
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
            .clip(RoundedCornerShape(12.dp))
            .background(cs.surfaceVariant)
            .padding(11.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(modifier = Modifier.weight(1f), horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                for (idx in 1..4) {
                    Box(
                        modifier = Modifier
                            .weight(1f)
                            .height(6.dp)
                            .clip(RoundedCornerShape(99.dp))
                            .background(if (idx <= activeBars) barColor else cs.outline.copy(alpha = 0.45f))
                    )
                }
            }
            Text(
                text = if (password.isEmpty()) "密码强度" else "${st.label} (${st.score})",
                fontSize = 12.sp,
                fontWeight = FontWeight.Bold,
                color = if (password.isEmpty()) cs.onSurfaceVariant else barColor
            )
        }
        val checkLine = listOf(
            (if (st.lengthOk) "✓" else "○") + " 10位以上",
            (if (st.classesOk) "✓" else "○") + " 多类字符",
            (if (st.notCommonOk) "✓" else "○") + " 非弱口令",
            (if (st.noAccountOk) "✓" else "○") + " 不含账号"
        ).joinToString("  ")
        Text(checkLine, fontSize = 11.5.sp, color = cs.onSurfaceVariant)
    }
}

@Composable
private fun FlagshipPrivacySwitch(
    title: String,
    subtitle: String,
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit
) {
    val cs = MaterialTheme.colorScheme
    Row(
        modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Column(modifier = Modifier.weight(1f).padding(end = 10.dp)) {
            Text(title, fontSize = 13.5.sp, fontWeight = FontWeight.Medium, color = cs.onSurface)
            Text(subtitle, fontSize = 11.5.sp, color = cs.onSurfaceVariant, lineHeight = 16.sp)
        }
        Switch(checked = checked, onCheckedChange = onCheckedChange)
    }
}
