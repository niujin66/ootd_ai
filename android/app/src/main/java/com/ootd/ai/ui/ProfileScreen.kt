package com.ootd.ai.ui

import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.data.AppSettingsState
import com.ootd.ai.data.LegalDocType
import com.ootd.ai.data.LocalSecureAccountEngine
import com.ootd.ai.data.StoredAuthSession
import com.ootd.ai.data.UserAvatarSpec
import com.ootd.ai.data.UserAvatarStore
import com.ootd.ai.ui.components.AvatarPickerDialog
import com.ootd.ai.ui.components.LiquidGlassCircleButton
import com.ootd.ai.ui.components.LiquidGlassTone
import com.ootd.ai.ui.components.NordicEditorialHeader
import com.ootd.ai.ui.components.OotdSettingsGearIcon
import com.ootd.ai.ui.components.OotdShieldIcon
import com.ootd.ai.ui.components.OotdVoiceWaveIcon
import com.ootd.ai.ui.components.UserAvatarBadge
import com.ootd.ai.ui.theme.LocalOotdBottomDockInset
import com.ootd.ai.ui.theme.LocalOotdLayoutMetrics
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdAlabaster
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdJade
import com.ootd.ai.ui.theme.OotdJadeSoft
import com.ootd.ai.ui.theme.OotdOnInk
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdRose
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdTouchTarget
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * 底部导航栏最右侧「我的」个人主页：
 * - 个人身份与安全评分卡（登录/注册直达、硬件加密状态徽章）
 * - 个人数据概览（衣橱单品 / 收藏搭配 / 安全评分 / 无障碍状态）
 * - 盲人语音穿搭助手醒目快捷卡（总开关 + 直达语音穿搭台）
 * - 苹果设置级清爽分组入口：账号与安全、隐私保护中心、系统设置、完整法律与隐私协议
 */
@Composable
fun ProfileScreen(
    authSession: StoredAuthSession?,
    settings: AppSettingsState,
    garmentCount: Int,
    savedLookCount: Int,
    avatarRefreshTick: Int = 0,
    currentBodyDisplayName: String = "标准 M",
    onAvatarUpdated: () -> Unit = {},
    onOpenLoginOrAccount: (AccountCenterTab) -> Unit,
    onOpenSettings: () -> Unit,
    onOpenBlindAssistant: () -> Unit,
    onToggleBlindMode: (Boolean) -> Unit,
    onOpenCaptureGuide: () -> Unit = {},
    onOpenTryOn: () -> Unit = {},
    onOpenStore: () -> Unit = {},
    onOpenWardrobe: () -> Unit,
    onOpenLookbook: () -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val cs = MaterialTheme.colorScheme
    val avatarStore = remember(context) { UserAvatarStore(context) }
    val avatarUserKey = authSession?.user?.userId
    var avatarSpec by remember(avatarUserKey, avatarRefreshTick) {
        mutableStateOf(avatarStore.load(avatarUserKey))
    }
    var showAvatarPicker by remember { mutableStateOf(false) }
    var viewingDoc by remember { mutableStateOf<LegalDocType?>(null) }

    val galleryAvatarPicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) {
            scope.launch {
                val res = withContext(Dispatchers.IO) {
                    avatarStore.saveFromGalleryUri(avatarUserKey, uri)
                }
                res.onSuccess { saved ->
                    avatarSpec = saved
                    onAvatarUpdated()
                    showAvatarPicker = false
                    Toast.makeText(context, "头像已更换", Toast.LENGTH_SHORT).show()
                }.onFailure { err ->
                    Toast.makeText(context, err.message ?: "头像保存失败", Toast.LENGTH_SHORT).show()
                }
            }
        }
    }

    if (showAvatarPicker) {
        AvatarPickerDialog(
            displayName = authSession?.user?.displayName ?: "衣序",
            currentSpec = avatarSpec,
            onPickFromGallery = { galleryAvatarPicker.launch("image/*") },
            onSelectMascot = {
                avatarSpec = avatarStore.setMascotPreset(avatarUserKey)
                onAvatarUpdated()
                showAvatarPicker = false
                Toast.makeText(context, "已切换为衣序小蓝兔头像", Toast.LENGTH_SHORT).show()
            },
            onResetDefault = {
                avatarSpec = avatarStore.resetToDefault(avatarUserKey)
                onAvatarUpdated()
                showAvatarPicker = false
                Toast.makeText(context, "已恢复默认字母头像", Toast.LENGTH_SHORT).show()
            },
            onDismiss = { showAvatarPicker = false }
        )
    }

    viewingDoc?.let { doc ->
        LegalDocumentDialog(docType = doc, onDismiss = { viewingDoc = null })
    }

    val securityScore = remember(authSession) {
        when {
            authSession == null -> 60
            authSession.user.mfaEnabled -> 100
            else -> 88
        }
    }
    val securityGrade = when {
        securityScore >= 95 -> "极高"
        securityScore >= 85 -> "优秀"
        else -> "待登录"
    }

    val layoutMetrics = LocalOotdLayoutMetrics.current
    val bottomDockInset = LocalOotdBottomDockInset.current

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(OotdAlabaster)
            .verticalScroll(rememberScrollState())
            .padding(bottom = bottomDockInset + OotdSpacing.Space400)
    ) {
        // V2 画廊衬线页头：PROFILE / 我的衣序 • + 50% 胶囊液态玻璃设置圆钮
        NordicEditorialHeader(
            englishTitle = "我的",
            subtitle = "衣序 · OOTD",
            showPeachDot = true,
            modifier = Modifier.padding(
                start = layoutMetrics.screenMargin,
                end = layoutMetrics.screenMargin,
                top = OotdSpacing.Space200,
                bottom = OotdSpacing.Space150
            ),
            trailing = {
                LiquidGlassCircleButton(
                    onClick = onOpenSettings,
                    tone = LiquidGlassTone.CLEAR,
                    size = OotdTouchTarget.Min,
                    elevation = 6.dp,
                    accessibilityLabel = "打开系统设置"
                ) {
                    OotdSettingsGearIcon(tint = OotdInk, modifier = Modifier.size(20.dp))
                }
            }
        )

        Column(
            modifier = Modifier.fillMaxWidth().padding(horizontal = layoutMetrics.screenMargin),
            verticalArrangement = Arrangement.spacedBy(OotdSpacing.Space200)
        ) {
            // 1. 顶部个人身份大卡片
            Surface(
                shape = RoundedCornerShape(22.dp),
                color = cs.surface,
                border = BorderStroke(1.dp, cs.outline.copy(alpha = 0.55f)),
                shadowElevation = 2.dp
            ) {
                if (authSession == null) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(
                                Brush.horizontalGradient(
                                    listOf(cs.surface, cs.surfaceVariant.copy(alpha = 0.6f))
                                )
                            )
                            .padding(18.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(14.dp)
                        ) {
                            UserAvatarBadge(
                                displayName = "衣序",
                                avatarSpec = avatarSpec,
                                size = 56.dp,
                                showEditBadge = true,
                                onClick = { showAvatarPicker = true }
                            )
                            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                Text(
                                    text = "登录 / 注册",
                                    fontSize = 18.sp,
                                    fontWeight = FontWeight.Bold,
                                    color = cs.onSurface
                                )
                                Text(
                                    text = "用手机硬件加密存好你的身材、衣橱和隐私设置",
                                    fontSize = 12.5.sp,
                                    color = cs.onSurfaceVariant
                                )
                            }
                        }
                        Button(
                            onClick = { onOpenLoginOrAccount(AccountCenterTab.OVERVIEW) },
                            colors = ButtonDefaults.buttonColors(containerColor = cs.primary, contentColor = cs.onPrimary),
                            shape = RoundedCornerShape(14.dp),
                            modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                        ) {
                            Text("立即登录或创建账号", fontWeight = FontWeight.SemiBold, fontSize = 14.5.sp)
                        }
                    }
                } else {
                    val u = authSession.user
                    val isLocal = authSession.baseUrl == LocalSecureAccountEngine.LOCAL_BASE_URL
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable { onOpenLoginOrAccount(AccountCenterTab.OVERVIEW) }
                            .padding(18.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(14.dp)
                        ) {
                            UserAvatarBadge(
                                displayName = u.displayName,
                                avatarSpec = avatarSpec,
                                size = 58.dp,
                                showEditBadge = true,
                                onClick = { showAvatarPicker = true }
                            )
                            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                    Text(u.displayName, fontSize = 18.sp, fontWeight = FontWeight.Bold, color = cs.onSurface)
                                    Surface(
                                        shape = RoundedCornerShape(99.dp),
                                        color = OotdJadeSoft
                                    ) {
                                        Text(
                                            text = if (isLocal) "硬件加密" else "云端同步",
                                            fontSize = 10.5.sp,
                                            fontWeight = FontWeight.SemiBold,
                                            color = OotdJade,
                                            modifier = Modifier.padding(horizontal = 7.dp, vertical = 2.dp)
                                        )
                                    }
                                }
                                Text("${u.accountMasked} · ${if (u.role == "merchant") "品牌商家" else "个人穿搭用户"}", fontSize = 12.5.sp, color = cs.onSurfaceVariant)
                                Text(
                                    text = "安全评分 $securityScore 分（$securityGrade）· ${if (u.mfaEnabled) "已开两步验证" else "建议开启两步验证"}",
                                    fontSize = 11.5.sp,
                                    color = if (u.mfaEnabled) OotdJade else cs.primary
                                )
                            }
                            Text("›", fontSize = 22.sp, color = cs.onSurfaceVariant)
                        }
                    }
                }
            }

            // 2. 四宫格快捷数据概览
            Surface(
                shape = RoundedCornerShape(18.dp),
                color = cs.surface,
                border = BorderStroke(1.dp, cs.outline.copy(alpha = 0.45f))
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth().padding(vertical = 14.dp),
                    horizontalArrangement = Arrangement.SpaceEvenly
                ) {
                    StatTile("$garmentCount", "衣橱单品", onClick = onOpenWardrobe)
                    StatTile("$savedLookCount", "收藏搭配", onClick = onOpenLookbook)
                    StatTile("${securityScore}分", "安全评分", onClick = { onOpenLoginOrAccount(AccountCenterTab.MFA) })
                    StatTile(
                        value = if (settings.blindModeEnabled) "已开启" else "未开启",
                        label = "盲人模式",
                        highlight = settings.blindModeEnabled,
                        onClick = onOpenBlindAssistant
                    )
                }
            }

            // 3. 醒目的「盲人语音穿搭模式」专属关怀卡
            Surface(
                shape = RoundedCornerShape(20.dp),
                color = if (settings.blindModeEnabled) cs.primaryContainer else cs.surface,
                border = BorderStroke(
                    width = if (settings.blindModeEnabled) 2.dp else 1.dp,
                    color = if (settings.blindModeEnabled) cs.primary else cs.outline.copy(alpha = 0.55f)
                )
            ) {
                Column(
                    modifier = Modifier.fillMaxWidth().padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                            modifier = Modifier.weight(1f)
                        ) {
                            Box(
                                modifier = Modifier
                                    .size(40.dp)
                                    .clip(RoundedCornerShape(12.dp))
                                    .background(cs.primary),
                                contentAlignment = Alignment.Center
                            ) {
                                OotdVoiceWaveIcon(tint = cs.onPrimary, modifier = Modifier.size(22.dp))
                            }
                            Column {
                                Text("盲人语音穿搭模式", fontWeight = FontWeight.Bold, fontSize = 15.sp, color = cs.onSurface)
                                Text("全程中文语音播报 + 触觉震动 + 摸衣手感指南", fontSize = 12.sp, color = cs.onSurfaceVariant)
                            }
                        }
                        Switch(
                            checked = settings.blindModeEnabled,
                            onCheckedChange = onToggleBlindMode
                        )
                    }
                    Button(
                        onClick = onOpenBlindAssistant,
                        colors = ButtonDefaults.buttonColors(containerColor = cs.primary, contentColor = cs.onPrimary),
                        shape = RoundedCornerShape(14.dp),
                        contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 16.dp, vertical = 12.dp),
                        modifier = Modifier.fillMaxWidth().heightIn(min = 50.dp)
                    ) {
                        Text("进入语音穿搭台（听搭配 / 摸衣找衣 / 一键配搭）", fontWeight = FontWeight.SemiBold, fontSize = 13.5.sp)
                    }
                }
            }

            // 3.5 分组卡片：拍衣与身材管理
            ProfileGroupCard(title = "拍衣与身材管理") {
                ProfileMenuRow(
                    title = "拍视频做 3D 衣服和人台",
                    subtitle = "绕着拍 1 分钟视频，用 2DGS 生成可 360° 试穿的 3D 模型",
                    badge = "3D 建模",
                    onClick = onOpenCaptureGuide
                )
                HorizontalDivider(color = OotdHairline)
                ProfileMenuRow(
                    title = "切换身材与我的人台",
                    subtitle = "现在用的是：$currentBodyDisplayName · 可切换 S/M/L 或填自己三围",
                    onClick = onOpenTryOn
                )
                HorizontalDivider(color = OotdHairline)
                ProfileMenuRow(
                    title = "我的衣橱",
                    subtitle = "查看已存的 $garmentCount 件衣服，也可以拍照添加新衣",
                    onClick = onOpenWardrobe
                )
                HorizontalDivider(color = OotdHairline)
                ProfileMenuRow(
                    title = "逛新款衣服",
                    subtitle = "买前先穿到自己人台上，提前看清合不合身",
                    onClick = onOpenStore
                )
            }

            // 4. 分组卡片一：账号安全与隐私保护（Apple / Google 模式）
            ProfileGroupCard(title = "账号安全与隐私") {
                ProfileMenuRow(
                    title = "更换个人头像",
                    subtitle = "支持相册选图、衣序小蓝兔预设或默认字母头像",
                    onClick = { showAvatarPicker = true }
                )
                HorizontalDivider(color = cs.outline.copy(alpha = 0.28f), modifier = Modifier.padding(horizontal = 16.dp))
                ProfileMenuRow(
                    title = "账号与安全中心",
                    subtitle = if (authSession == null) "登录、注册、修改密码" else "改密码 · 两步验证 · 在线设备与安全日志",
                    badge = if (authSession?.user?.mfaEnabled == true) "2FA已开" else null,
                    onClick = { onOpenLoginOrAccount(AccountCenterTab.OVERVIEW) }
                )
                HorizontalDivider(color = cs.outline.copy(alpha = 0.35f))
                ProfileMenuRow(
                    title = "隐私保护中心",
                    subtitle = "AI 记忆开关 · 天气定位 · 个人数据导出 · 永久注销",
                    onClick = { onOpenLoginOrAccount(AccountCenterTab.PRIVACY) }
                )
                HorizontalDivider(color = cs.outline.copy(alpha = 0.35f))
                ProfileMenuRow(
                    title = "两步验证与一次性恢复码",
                    subtitle = "兼容 Apple 密码与 Google Authenticator",
                    onClick = { onOpenLoginOrAccount(AccountCenterTab.MFA) }
                )
                HorizontalDivider(color = cs.outline.copy(alpha = 0.35f))
                ProfileMenuRow(
                    title = "已登录设备与安全活动日志",
                    subtitle = "查看脱敏网络登录记录、一键踢出陌生设备",
                    onClick = { onOpenLoginOrAccount(AccountCenterTab.DEVICES) }
                )
            }

            // 5. 分组卡片二：通用设置与法律合规
            ProfileGroupCard(title = "通用设置与合规") {
                ProfileMenuRow(
                    title = "系统设置",
                    subtitle = "主题外观 · 字体大小 · 3D 灯光 · 穿搭偏好 · 缓存清理",
                    onClick = onOpenSettings
                )
                HorizontalDivider(color = cs.outline.copy(alpha = 0.35f))
                ProfileMenuRow(
                    title = "衣序隐私保护政策",
                    subtitle = "完整 8 章隐私承诺，3D 身材模型最小化保护说明",
                    onClick = { viewingDoc = LegalDocType.PRIVACY_POLICY }
                )
                HorizontalDivider(color = cs.outline.copy(alpha = 0.35f))
                ProfileMenuRow(
                    title = "用户服务协议与信息收集清单",
                    subtitle = "透明公开所有权限用途与用户法定权利",
                    onClick = { viewingDoc = LegalDocType.DATA_CHECKLIST }
                )
            }

            // 底部隐私护盾脚注
            Row(
                modifier = Modifier.fillMaxWidth().padding(top = 4.dp),
                horizontalArrangement = Arrangement.Center,
                verticalAlignment = Alignment.CenterVertically
            ) {
                OotdShieldIcon(tint = cs.onSurfaceVariant, modifier = Modifier.size(14.dp))
                Spacer(Modifier.width(6.dp))
                Text(
                    text = "衣序 · OOTD · 身材照片仅锁在本机",
                    fontSize = 11.5.sp,
                    color = cs.onSurfaceVariant
                )
            }
        }
    }
}

@Composable
private fun StatTile(
    value: String,
    label: String,
    highlight: Boolean = false,
    onClick: () -> Unit
) {
    val cs = MaterialTheme.colorScheme
    Column(
        modifier = Modifier
            .clip(RoundedCornerShape(10.dp))
            .clickable(onClick = onClick)
            .padding(horizontal = 10.dp, vertical = 4.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(3.dp)
    ) {
        Text(
            text = value,
            fontSize = 16.sp,
            fontWeight = FontWeight.Bold,
            color = if (highlight) OotdJade else cs.onSurface
        )
        Text(text = label, fontSize = 11.5.sp, color = cs.onSurfaceVariant)
    }
}

@Composable
private fun ProfileGroupCard(
    title: String,
    content: @Composable () -> Unit
) {
    val cs = MaterialTheme.colorScheme
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(
            text = title,
            fontSize = 12.5.sp,
            fontWeight = FontWeight.SemiBold,
            color = cs.onSurfaceVariant,
            modifier = Modifier.padding(start = 6.dp)
        )
        Surface(
            shape = RoundedCornerShape(18.dp),
            color = cs.surface,
            border = BorderStroke(1.dp, cs.outline.copy(alpha = 0.45f))
        ) {
            Column(modifier = Modifier.fillMaxWidth()) {
                content()
            }
        }
    }
}

@Composable
private fun ProfileMenuRow(
    title: String,
    subtitle: String,
    badge: String? = null,
    danger: Boolean = false,
    onClick: () -> Unit
) {
    val cs = MaterialTheme.colorScheme
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .heightIn(min = 60.dp)
            .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Column(modifier = Modifier.weight(1f).padding(end = 10.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(
                    text = title,
                    fontSize = 14.5.sp,
                    fontWeight = FontWeight.Medium,
                    color = if (danger) OotdRose else cs.onSurface
                )
                if (!badge.isNullOrBlank()) {
                    Surface(shape = RoundedCornerShape(99.dp), color = OotdJadeSoft) {
                        Text(
                            text = badge,
                            fontSize = 10.sp,
                            fontWeight = FontWeight.Bold,
                            color = OotdJade,
                            modifier = Modifier.padding(horizontal = 6.dp, vertical = 1.dp)
                        )
                    }
                }
            }
            Text(text = subtitle, fontSize = 12.sp, color = cs.onSurfaceVariant)
        }
        Text("›", fontSize = 20.sp, color = cs.onSurfaceVariant)
    }
}
