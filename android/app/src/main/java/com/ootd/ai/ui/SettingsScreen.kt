package com.ootd.ai.ui

import android.widget.Toast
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
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.BuildConfig
import com.ootd.ai.data.AppSettingsState
import com.ootd.ai.data.AppSettingsStore
import com.ootd.ai.data.LegalDocType
import com.ootd.ai.data.ServerEndpointConfig
import com.ootd.ai.data.ServerEndpointPrefs
import com.ootd.ai.ui.components.LiquidGlassCircleButton
import com.ootd.ai.ui.theme.LocalOotdLayoutMetrics
import com.ootd.ai.ui.theme.OotdAlabaster
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdJade
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdTouchTarget

/**
 * 独立完整的「系统设置」页面（覆盖主流消费级 App 全部常见设置，且全部持久化并实时生效）：
 * 1. 外观与显示（浅色 / 暗夜 / 高对比无障碍主题、全局字体大小、默认 3D 灯光、省电渲染）
 * 2. 无障碍与盲人模式（总开关、自动语音播报、语速试听、触觉震动强度、高对比联动、直达语音台）
 * 3. 穿搭与 AI 助手（默认身材、怕冷怕热体感、默认版型松紧、自动城市天气）
 * 4. 通知与交互反馈（灵感提醒、安全提醒、按键震动）
 * 5. 存储与缓存管理（仅 Wi-Fi 下载 3D 模型、真实计算缓存占用、一键清理缓存）
 * 6. 隐私合规与高级连接（隐私中心、完整三份法律协议、云端/纯本机账号模式、可折叠服务器地址配置）
 * 7. 关于衣序（版本号、安全加密架构说明、检查更新）
 */
@Composable
fun SettingsScreen(
    settings: AppSettingsState,
    settingsStore: AppSettingsStore,
    onUpdateSettings: (AppSettingsState) -> Unit,
    onBack: () -> Unit,
    onOpenBlindAssistant: () -> Unit,
    onOpenPrivacyCenter: () -> Unit,
    onTestBlindVoice: (Float) -> Unit
) {
    val context = LocalContext.current
    val cs = MaterialTheme.colorScheme

    var cacheStats by remember { mutableStateOf(settingsStore.computeCacheStats()) }
    var viewingDoc by remember { mutableStateOf<LegalDocType?>(null) }
    var showServerAdvanced by remember { mutableStateOf(false) }

    val loadedEndpoint = remember {
        ServerEndpointPrefs.load(context, BuildConfig.OOTD_API_BASE_URL, BuildConfig.OOTD_API_TOKEN)
    }
    var serverUrlDraft by remember { mutableStateOf(loadedEndpoint.baseUrl) }
    var serverSaveNotice by remember { mutableStateOf<String?>(null) }

    viewingDoc?.let { doc ->
        LegalDocumentDialog(docType = doc, onDismiss = { viewingDoc = null })
    }

    val layoutMetrics = LocalOotdLayoutMetrics.current

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(OotdAlabaster)
            .statusBarsPadding()
    ) {
        // 顶栏（V2 浅瓷暖白画廊 + 50% 液态玻璃返回圆钮）
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = layoutMetrics.screenMargin, vertical = OotdSpacing.Space150),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            LiquidGlassCircleButton(
                onClick = onBack,
                size = OotdTouchTarget.Min,
                elevation = 5.dp,
                accessibilityLabel = "返回上一页"
            ) {
                Text("‹", color = OotdInk, fontSize = 22.sp)
            }
            Text(
                text = "系统设置",
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.Bold,
                color = cs.onBackground
            )
            Spacer(Modifier.width(OotdTouchTarget.Min))
        }
        HorizontalDivider(color = OotdHairline)

        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = layoutMetrics.screenMargin, vertical = OotdSpacing.Space200),
            verticalArrangement = Arrangement.spacedBy(OotdSpacing.Space200)
        ) {
            // 1. 外观与显示
            SettingsSection("外观与显示") {
                SettingChoiceRow(
                    title = "外观主题",
                    options = listOf("light" to "浅色画廊", "dark" to "暗夜护眼", "high_contrast" to "高对比"),
                    selected = settings.themeMode
                ) { onUpdateSettings(settings.copy(themeMode = it)) }

                HorizontalDivider(color = cs.outline.copy(alpha = 0.3f))
                SettingChoiceRow(
                    title = "全局字体大小",
                    options = listOf("1.0" to "标准", "1.15" to "偏大", "1.3" to "特大", "1.45" to "超大"),
                    selected = when {
                        settings.fontScale >= 1.4f -> "1.45"
                        settings.fontScale >= 1.25f -> "1.3"
                        settings.fontScale >= 1.1f -> "1.15"
                        else -> "1.0"
                    }
                ) { onUpdateSettings(settings.copy(fontScale = it.toFloat())) }

                HorizontalDivider(color = cs.outline.copy(alpha = 0.3f))
                SettingChoiceRow(
                    title = "默认 3D 影棚灯光",
                    options = listOf("gallery" to "柔光暖白", "mist" to "雾面冷灰", "obsidian" to "暗调画廊"),
                    selected = settings.defaultStudioBackdrop
                ) { onUpdateSettings(settings.copy(defaultStudioBackdrop = it)) }

                HorizontalDivider(color = cs.outline.copy(alpha = 0.3f))
                SettingSwitchRow(
                    title = "3D 省电流畅模式",
                    subtitle = "减少后台自动旋转渲染，延长老机型续航",
                    checked = settings.powerSaver3d
                ) { onUpdateSettings(settings.copy(powerSaver3d = it)) }
            }

            // 2. 无障碍与盲人模式
            SettingsSection("无障碍与盲人语音模式") {
                SettingSwitchRow(
                    title = "开启盲人语音穿搭模式",
                    subtitle = "启用全程中文语音引导、触觉震动与摸衣手感指南",
                    checked = settings.blindModeEnabled
                ) { onUpdateSettings(settings.copy(blindModeEnabled = it)) }

                HorizontalDivider(color = cs.outline.copy(alpha = 0.3f))
                SettingSwitchRow(
                    title = "切页与选衣自动朗读",
                    subtitle = "切换底部栏目或搭配衣物时自动语音播报当前状态",
                    checked = settings.blindAutoAnnounce
                ) { onUpdateSettings(settings.copy(blindAutoAnnounce = it)) }

                HorizontalDivider(color = cs.outline.copy(alpha = 0.3f))
                SettingSwitchRow(
                    title = "盲人模式自动启用超高对比度",
                    subtitle = "纯黑底色配亮黄纯白大字，辅助低视力用户清晰辨识",
                    checked = settings.blindHighContrast
                ) { onUpdateSettings(settings.copy(blindHighContrast = it)) }

                HorizontalDivider(color = cs.outline.copy(alpha = 0.3f))
                SettingChoiceRow(
                    title = "语音播报语速",
                    options = listOf("0.75" to "慢速清晰", "1.0" to "标准", "1.25" to "快速高效"),
                    selected = when {
                        settings.blindSpeechRate <= 0.85f -> "0.75"
                        settings.blindSpeechRate >= 1.15f -> "1.25"
                        else -> "1.0"
                    }
                ) {
                    val rate = it.toFloat()
                    onUpdateSettings(settings.copy(blindSpeechRate = rate))
                    onTestBlindVoice(rate)
                }

                HorizontalDivider(color = cs.outline.copy(alpha = 0.3f))
                SettingChoiceRow(
                    title = "无障碍震动触觉反馈",
                    options = listOf("off" to "关闭", "light" to "轻柔", "strong" to "强触觉"),
                    selected = settings.blindHapticLevel
                ) { onUpdateSettings(settings.copy(blindHapticLevel = it)) }

                HorizontalDivider(color = cs.outline.copy(alpha = 0.3f))
                Row(
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 10.dp),
                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    OutlinedButton(
                        onClick = { onTestBlindVoice(settings.blindSpeechRate) },
                        shape = RoundedCornerShape(12.dp),
                        modifier = Modifier.weight(1f)
                    ) { Text("试听当前语速") }
                    Button(
                        onClick = onOpenBlindAssistant,
                        colors = ButtonDefaults.buttonColors(containerColor = cs.primary, contentColor = cs.onPrimary),
                        shape = RoundedCornerShape(12.dp),
                        modifier = Modifier.weight(1f)
                    ) { Text("打开语音穿搭台") }
                }
            }

            // 3. 穿搭与 AI 助手偏好
            SettingsSection("穿搭与 AI 搭配师偏好") {
                SettingChoiceRow(
                    title = "默认试穿身材人台",
                    options = listOf("preset-s" to "偏瘦 S", "preset-m" to "标准 M", "preset-l" to "微胖 L", "person-001" to "个人"),
                    selected = settings.defaultBodyPreset
                ) { onUpdateSettings(settings.copy(defaultBodyPreset = it)) }

                HorizontalDivider(color = cs.outline.copy(alpha = 0.3f))
                SettingChoiceRow(
                    title = "穿衣体感偏好",
                    options = listOf("cold" to "偏怕冷", "normal" to "正常", "hot" to "偏怕热"),
                    selected = settings.warmSensitivity
                ) { onUpdateSettings(settings.copy(warmSensitivity = it)) }

                HorizontalDivider(color = cs.outline.copy(alpha = 0.3f))
                SettingChoiceRow(
                    title = "默认版型松紧习惯",
                    options = listOf("修身" to "修身", "合身" to "合身", "微宽松" to "微宽松", "宽松" to "宽松"),
                    selected = settings.fitPreference
                ) { onUpdateSettings(settings.copy(fitPreference = it)) }

                HorizontalDivider(color = cs.outline.copy(alpha = 0.3f))
                SettingSwitchRow(
                    title = "AI 推荐自动结合实时天气",
                    subtitle = "根据当日温度智能推荐加减外套（可随时在隐私中心关闭定位）",
                    checked = settings.autoWeatherEnabled
                ) { onUpdateSettings(settings.copy(autoWeatherEnabled = it)) }
            }

            // 4. 通知与触觉体验
            SettingsSection("消息通知与交互反馈") {
                SettingSwitchRow(
                    title = "每日穿搭灵感提醒",
                    subtitle = "结合天气与收藏推送今日出门穿搭建议",
                    checked = settings.dailyInspirationNotify
                ) { onUpdateSettings(settings.copy(dailyInspirationNotify = it)) }

                HorizontalDivider(color = cs.outline.copy(alpha = 0.3f))
                SettingSwitchRow(
                    title = "账号安全与陌生设备提醒",
                    subtitle = "新设备登录、改密或令牌异常时第一时间通知",
                    checked = settings.securityAlertNotify
                ) { onUpdateSettings(settings.copy(securityAlertNotify = it)) }

                HorizontalDivider(color = cs.outline.copy(alpha = 0.3f))
                SettingSwitchRow(
                    title = "按钮轻触震动反馈",
                    subtitle = "切换衣物、保存搭配时提供细腻触感",
                    checked = settings.hapticFeedbackEnabled
                ) { onUpdateSettings(settings.copy(hapticFeedbackEnabled = it)) }
            }

            // 5. 存储与缓存管理
            SettingsSection("网络与存储空间") {
                SettingSwitchRow(
                    title = "仅在 Wi-Fi 下下载高清 3D 模型",
                    subtitle = "避免消耗手机移动蜂窝流量",
                    checked = settings.wifiOnlyModelDownload
                ) { onUpdateSettings(settings.copy(wifiOnlyModelDownload = it)) }

                HorizontalDivider(color = cs.outline.copy(alpha = 0.3f))
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp, vertical = 12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("本地临时与 3D 适配缓存", fontSize = 14.sp, fontWeight = FontWeight.Medium, color = cs.onSurface)
                        Text(
                            text = "当前占用：${cacheStats.formattedSize()}（清理不影响账号、收藏与设置）",
                            fontSize = 12.sp,
                            color = cs.onSurfaceVariant
                        )
                    }
                    OutlinedButton(
                        onClick = {
                            val freed = settingsStore.clearCaches()
                            cacheStats = settingsStore.computeCacheStats()
                            val freedText = if (freed >= 1024 * 1024) String.format("%.2f MB", freed / (1024.0 * 1024.0)) else "${freed / 1024} KB"
                            Toast.makeText(context, "已清理缓存，释放 $freedText", Toast.LENGTH_SHORT).show()
                        },
                        shape = RoundedCornerShape(10.dp)
                    ) { Text("一键清理") }
                }
            }

            // 6. 隐私合规与高级连接
            SettingsSection("隐私保护与账号连接") {
                SettingActionRow("隐私保护中心", "细粒度隐私开关、导出个人数据 JSON、永久注销账号") {
                    onOpenPrivacyCenter()
                }
                HorizontalDivider(color = cs.outline.copy(alpha = 0.3f))
                SettingActionRow("《衣序隐私保护政策》", "版本 2026-12-v2 · 完整 8 章") {
                    viewingDoc = LegalDocType.PRIVACY_POLICY
                }
                HorizontalDivider(color = cs.outline.copy(alpha = 0.3f))
                SettingActionRow("《衣序用户服务协议》", "使用规范与 3D 尺码免责说明") {
                    viewingDoc = LegalDocType.USER_AGREEMENT
                }
                HorizontalDivider(color = cs.outline.copy(alpha = 0.3f))
                SettingActionRow("《个人信息收集与权限清单》", "逐项列明数据与系统权限用途") {
                    viewingDoc = LegalDocType.DATA_CHECKLIST
                }
                HorizontalDivider(color = cs.outline.copy(alpha = 0.3f))
                SettingChoiceRow(
                    title = "账号存储模式",
                    options = listOf("auto" to "云端优先（离线自动本机加密）", "local_only" to "纯本机零上传保险箱"),
                    selected = settings.accountMode
                ) { onUpdateSettings(settings.copy(accountMode = it)) }

                HorizontalDivider(color = cs.outline.copy(alpha = 0.3f))
                SettingActionRow(
                    title = if (showServerAdvanced) "收起服务器连接设置 ▲" else "高级 · 服务端地址配置 ▼",
                    subtitle = "当前地址：${serverUrlDraft.ifBlank { "默认本机" }}"
                ) { showServerAdvanced = !showServerAdvanced }

                if (showServerAdvanced) {
                    Column(
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 10.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        OutlinedTextField(
                            value = serverUrlDraft,
                            onValueChange = { serverUrlDraft = it },
                            label = { Text("服务端 Base URL（留空恢复默认）") },
                            singleLine = true,
                            shape = RoundedCornerShape(12.dp),
                            modifier = Modifier.fillMaxWidth()
                        )
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedButton(
                                onClick = {
                                    serverUrlDraft = "http://127.0.0.1:8000"
                                },
                                modifier = Modifier.weight(1f)
                            ) { Text("填本机 8000") }
                            Button(
                                onClick = {
                                    val err = ServerEndpointConfig.validateBaseUrl(serverUrlDraft)
                                    if (err != null) {
                                        serverSaveNotice = err
                                    } else {
                                        val cur = ServerEndpointPrefs.load(context, BuildConfig.OOTD_API_BASE_URL, BuildConfig.OOTD_API_TOKEN)
                                        val saved = ServerEndpointPrefs.save(
                                            context,
                                            rawUrl = serverUrlDraft,
                                            rawToken = cur.token,
                                            defaultUrl = BuildConfig.OOTD_API_BASE_URL,
                                            defaultToken = BuildConfig.OOTD_API_TOKEN
                                        )
                                        serverUrlDraft = saved.baseUrl
                                        serverSaveNotice = "已保存服务端地址：${saved.baseUrl}"
                                    }
                                },
                                colors = ButtonDefaults.buttonColors(containerColor = cs.primary, contentColor = cs.onPrimary),
                                modifier = Modifier.weight(1f)
                            ) { Text("保存地址") }
                        }
                        if (!serverSaveNotice.isNullOrBlank()) {
                            Text(serverSaveNotice!!, fontSize = 12.sp, color = OotdJade)
                        }
                    }
                }
            }

            // 7. 关于衣序
            SettingsSection("关于衣序") {
                SettingActionRow(
                    title = "当前版本 v2.3.0（衣序画廊 3D 试衣与无障碍版）",
                    subtitle = "Android Keystore AES-256 硬件加密 · WCAG AAA 无障碍支持"
                ) {
                    Toast.makeText(context, "当前已是最新版本 v2.3.0", Toast.LENGTH_SHORT).show()
                }
            }

            Spacer(Modifier.height(18.dp))
        }
    }
}

@Composable
private fun SettingsSection(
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
private fun SettingSwitchRow(
    title: String,
    subtitle: String,
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit
) {
    val cs = MaterialTheme.colorScheme
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 60.dp)
            .padding(horizontal = 16.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Column(modifier = Modifier.weight(1f).padding(end = 10.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(title, fontSize = 14.sp, fontWeight = FontWeight.Medium, color = cs.onSurface)
            Text(subtitle, fontSize = 12.sp, color = cs.onSurfaceVariant, lineHeight = 16.sp)
        }
        Switch(checked = checked, onCheckedChange = onCheckedChange)
    }
}

@Composable
private fun SettingChoiceRow(
    title: String,
    options: List<Pair<String, String>>,
    selected: String,
    onSelect: (String) -> Unit
) {
    val cs = MaterialTheme.colorScheme
    Column(
        modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        Text(title, fontSize = 14.sp, fontWeight = FontWeight.Medium, color = cs.onSurface)
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            options.forEach { (key, label) ->
                val isSel = key == selected
                Surface(
                    shape = RoundedCornerShape(10.dp),
                    color = if (isSel) cs.primary else cs.surfaceVariant,
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(10.dp))
                        .clickable { onSelect(key) }
                ) {
                    Box(
                        modifier = Modifier.padding(horizontal = 6.dp, vertical = 9.dp),
                        contentAlignment = Alignment.Center
                    ) {
                        Text(
                            text = label,
                            fontSize = 11.5.sp,
                            fontWeight = if (isSel) FontWeight.Bold else FontWeight.Medium,
                            color = if (isSel) cs.onPrimary else cs.onSurfaceVariant,
                            maxLines = 2
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun SettingActionRow(
    title: String,
    subtitle: String,
    onClick: () -> Unit
) {
    val cs = MaterialTheme.colorScheme
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .heightIn(min = 58.dp)
            .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Column(modifier = Modifier.weight(1f).padding(end = 8.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(title, fontSize = 14.sp, fontWeight = FontWeight.Medium, color = cs.onSurface)
            Text(subtitle, fontSize = 12.sp, color = cs.onSurfaceVariant)
        }
        Text("›", fontSize = 20.sp, color = cs.onSurfaceVariant)
    }
}
