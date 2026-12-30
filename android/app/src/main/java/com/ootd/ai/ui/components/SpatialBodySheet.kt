package com.ootd.ai.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.ui.theme.LocalOotdHighContrast
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdAccentIndigoSoft
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdOnInk
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdTouchTarget

private data class SpatialBodyOption(
    val presetId: String,
    val title: String,
    val subtitle: String
)

private val STANDARD_BODY_OPTIONS = listOf(
    SpatialBodyOption("preset-s", "标准 S", "偏瘦纤细"),
    SpatialBodyOption("preset-m", "标准 M", "匀称标准"),
    SpatialBodyOption("preset-l", "标准 L", "舒展微胖")
)

/**
 * 首页「3D 定制人台」60% 雾面石英液态玻璃身材弹出层：
 * - 点击顶栏「我的 / 标准」即刻展开，把原本藏在「我的」深处的 3D 定制人台拉到首页一眼可见；
 * - 支持一键切换「标准体型（S / M / L）」与「我的专属 3D 人台（person-001）」；
 * - 内置醒目主按钮「+ 拍摄定制我的 3D 人台」，直达 `CaptureGuideScreen` 采集流程；
 * - 盲人高对比模式自动降级为 100% 实体描边，1.5×–2.0× 大字号自动折行零裁切。
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun SpatialBodyPopover(
    selectedPresetId: String,
    topOffset: Dp,
    isDarkStage: Boolean,
    onSelectPreset: (String) -> Unit,
    onOpenCaptureCustomAvatar: () -> Unit,
    onDismiss: () -> Unit,
    modifier: Modifier = Modifier
) {
    val highContrast = LocalOotdHighContrast.current
    val isLargeFont = LocalDensity.current.fontScale >= 1.45f
    val ink = if (highContrast) MaterialTheme.colorScheme.onSurface else if (isDarkStage) Color(0xFFF4F2EE) else OotdInk
    val muted = if (highContrast) MaterialTheme.colorScheme.onSurfaceVariant else if (isDarkStage) Color(0xFFC2C9D4) else OotdInkMuted
    val activeBg = if (highContrast) MaterialTheme.colorScheme.primary else OotdAccentIndigo
    val activeFg = if (highContrast) MaterialTheme.colorScheme.onPrimary else OotdOnInk

    Box(
        modifier = modifier
            .fillMaxSize()
            .clickable(
                indication = null,
                interactionSource = remember { MutableInteractionSource() },
                onClick = onDismiss
            )
    ) {
        LiquidGlassSurface(
            shape = RoundedCornerShape(22.dp),
            cornerRadius = 22.dp,
            darkSurface = isDarkStage,
            elevation = 12.dp,
            modifier = Modifier
                .align(Alignment.TopCenter)
                .padding(top = topOffset, start = OotdSpacing.Space200, end = OotdSpacing.Space200)
                .widthIn(max = 360.dp)
                .fillMaxWidth()
                .clickable(
                    indication = null,
                    interactionSource = remember { MutableInteractionSource() },
                    onClick = {}
                )
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp, vertical = 14.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        Text(
                            text = "选择试穿身材",
                            fontSize = 14.sp,
                            fontWeight = FontWeight.Bold,
                            color = ink,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                        Text(
                            text = "按你的真实身材试穿，胖瘦一看便知",
                            fontSize = 11.sp,
                            color = muted,
                            maxLines = if (isLargeFont) 2 else 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                    Text(
                        text = "收起",
                        fontSize = 11.5.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = activeBg,
                        modifier = Modifier
                            .clip(RoundedCornerShape(OotdRadius.Pill))
                            .clickable(role = Role.Button, onClick = onDismiss)
                            .padding(horizontal = 8.dp, vertical = 6.dp)
                    )
                }

                // 1. 我的专属 3D 人台（核心卖点优先展示）
                val isPersonal = selectedPresetId.equals("person-001", ignoreCase = true)
                Surface(
                    shape = RoundedCornerShape(16.dp),
                    color = when {
                        isPersonal && highContrast -> MaterialTheme.colorScheme.primaryContainer
                        isPersonal -> OotdAccentIndigoSoft
                        highContrast -> Color(0xFF141418)
                        isDarkStage -> Color.White.copy(alpha = 0.08f)
                        else -> OotdPaper.copy(alpha = 0.86f)
                    },
                    border = BorderStroke(
                        width = if (isPersonal || highContrast) 1.5.dp else 1.dp,
                        color = if (isPersonal) activeBg else if (highContrast) MaterialTheme.colorScheme.outline else OotdHairline
                    ),
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(16.dp))
                        .clickable(role = Role.RadioButton) {
                            onSelectPreset("person-001")
                            onDismiss()
                        }
                        .semantics { contentDescription = "切换为我的专属 3D 定制人台" }
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 14.dp, vertical = 11.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                            Text(
                                text = "我的专属人台",
                                fontSize = 13.sp,
                                fontWeight = FontWeight.Bold,
                                color = if (isPersonal) activeBg else ink,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                            Text(
                                text = "按你的身高三围生成，提前看清合不合身",
                                fontSize = 10.5.sp,
                                color = muted,
                                maxLines = if (isLargeFont) 2 else 1,
                                overflow = TextOverflow.Ellipsis
                            )
                        }
                        if (isPersonal) {
                            Surface(
                                shape = RoundedCornerShape(OotdRadius.Pill),
                                color = activeBg
                            ) {
                                Text(
                                    text = "使用中",
                                    fontSize = 10.sp,
                                    fontWeight = FontWeight.Bold,
                                    color = activeFg,
                                    modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp)
                                )
                            }
                        }
                    }
                }

                // 2. 标准体型快速切换（S / M / L）
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(
                        text = "标准参考体型",
                        fontSize = 11.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = muted
                    )
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        STANDARD_BODY_OPTIONS.forEach { opt ->
                            val selected = selectedPresetId.equals(opt.presetId, ignoreCase = true)
                            Surface(
                                shape = RoundedCornerShape(14.dp),
                                color = when {
                                    selected -> activeBg
                                    highContrast -> Color(0xFF141418)
                                    isDarkStage -> Color.White.copy(alpha = 0.08f)
                                    else -> OotdPaper.copy(alpha = 0.86f)
                                },
                                border = BorderStroke(
                                    width = if (highContrast) 1.5.dp else 1.dp,
                                    color = if (selected) activeBg else if (highContrast) MaterialTheme.colorScheme.outline else OotdHairline
                                ),
                                modifier = Modifier
                                    .heightIn(min = OotdTouchTarget.Min)
                                    .clip(RoundedCornerShape(14.dp))
                                    .clickable(role = Role.RadioButton) {
                                        onSelectPreset(opt.presetId)
                                        onDismiss()
                                    }
                            ) {
                                Column(
                                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 8.dp),
                                    horizontalAlignment = Alignment.CenterHorizontally
                                ) {
                                    Text(
                                        text = opt.title,
                                        fontSize = 12.sp,
                                        fontWeight = FontWeight.Bold,
                                        color = if (selected) activeFg else ink,
                                        maxLines = 1
                                    )
                                    Text(
                                        text = opt.subtitle,
                                        fontSize = 10.sp,
                                        color = if (selected) activeFg.copy(alpha = 0.86f) else muted,
                                        maxLines = 1
                                    )
                                }
                            }
                        }
                    }
                }

                // 3. 醒目主操作：+ 拍摄定制我的 3D 人台 -> 直达 CaptureGuideScreen
                Button(
                    onClick = {
                        onDismiss()
                        onOpenCaptureCustomAvatar()
                    },
                    shape = RoundedCornerShape(OotdRadius.Pill),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = activeBg,
                        contentColor = activeFg
                    ),
                    contentPadding = PaddingValues(horizontal = 16.dp, vertical = 12.dp),
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = OotdTouchTarget.Min)
                        .semantics { contentDescription = "拍摄定制我的专属 3D 人台" }
                ) {
                    Text(
                        text = "+ 拍视频定制我的人台",
                        fontSize = 13.sp,
                        fontWeight = FontWeight.Bold,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }
            }
        }
    }
}
