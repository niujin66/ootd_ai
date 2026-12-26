package com.ootd.ai.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.OutlinedTextField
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.data.GenerateBodyRequest
import com.ootd.ai.data.StoreParser
import com.ootd.ai.ui.LayeredConflictPromptState
import com.ootd.ai.ui.SlotAdaptStatus
import com.ootd.ai.ui.SlotAdaptationState
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdAccentIndigoSoft
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdLinen
import com.ootd.ai.ui.theme.OotdNavy
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdRose
import com.ootd.ai.ui.theme.OotdRoseSoft
import com.ootd.ai.ui.theme.OotdSpacing

/**
 * 试衣间 2.1 真实自适应控制条：
 * - 体型预设切换（S / M / L / 我的形象）+ 自定义五围生成弹窗；
 * - 按当前激活槽位独立展示实际可用尺码（S / M / L / XL）+ 真实服务端适配状态与可展开松量详情；
 * - 撤销 / 清空 / 分享操作；失败时提供明确重试入口。
 */
@Composable
fun TryOnV2ControlsBar(
    selectedPresetId: String,
    selectedSize: String,
    canUndo: Boolean,
    fitSummary: String?,
    onSelectPreset: (String) -> Unit,
    onSelectSize: (String) -> Unit,
    onUndo: () -> Unit,
    onClearAll: () -> Unit,
    onShare: () -> Unit,
    onGenerateCustomBody: (GenerateBodyRequest) -> Unit,
    modifier: Modifier = Modifier,
    activeSlotLabel: String = "上衣",
    availableSizes: List<String> = listOf("S", "M", "L", "XL"),
    slotAdaptState: SlotAdaptationState? = null,
    onRetryAdapt: (() -> Unit)? = null,
    conflictPrompt: LayeredConflictPromptState? = null,
    onConflictUpsizeOuter: ((String) -> Unit)? = null,
    onConflictRemoveOuter: (() -> Unit)? = null,
    onConflictCancel: (() -> Unit)? = null
) {
    var showBodyDialog by remember { mutableStateOf(false) }
    var expandDetails by remember { mutableStateOf(false) }

    val presets = listOf(
        "preset-s" to "偏瘦 S",
        "preset-m" to "标准 M",
        "preset-l" to "微胖 L",
        "person-001" to "我的形象"
    )
    val sizes = if (availableSizes.isNotEmpty()) availableSizes else listOf("S", "M", "L", "XL")

    Column(
        modifier = modifier
            .fillMaxWidth()
            .padding(vertical = 4.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        LazyRow(
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            items(presets) { (id, label) ->
                val active = selectedPresetId.equals(id, ignoreCase = true)
                CapsuleChip(label = label, active = active, onClick = { onSelectPreset(id) })
            }
            item {
                CapsuleChip(
                    label = "+ 自定义身材",
                    active = false,
                    accent = true,
                    onClick = { showBodyDialog = true }
                )
            }
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Row(
                horizontalArrangement = Arrangement.spacedBy(4.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "$activeSlotLabel:",
                    fontSize = 11.sp,
                    color = OotdInkMuted,
                    fontWeight = FontWeight.Medium
                )
                sizes.forEach { sz ->
                    CapsuleChip(
                        label = sz,
                        active = selectedSize.equals(sz, ignoreCase = true),
                        onClick = { onSelectSize(sz) }
                    )
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(
                    text = "撤销",
                    fontSize = 11.sp,
                    color = if (canUndo) OotdAccentIndigo else OotdInkMuted.copy(alpha = 0.45f),
                    fontWeight = FontWeight.Medium,
                    modifier = Modifier
                        .clip(RoundedCornerShape(6.dp))
                        .clickable(enabled = canUndo) { onUndo() }
                        .padding(horizontal = 4.dp, vertical = 2.dp)
                )
                Text(
                    text = "清空",
                    fontSize = 11.sp,
                    color = OotdInkMuted,
                    modifier = Modifier
                        .clip(RoundedCornerShape(6.dp))
                        .clickable { onClearAll() }
                        .padding(horizontal = 4.dp, vertical = 2.dp)
                )
                Text(
                    text = "分享",
                    fontSize = 11.sp,
                    color = OotdAccentIndigo,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier
                        .clip(RoundedCornerShape(6.dp))
                        .clickable { onShare() }
                        .padding(horizontal = 4.dp, vertical = 2.dp)
                )
            }
        }

        val detailBanner = when (slotAdaptState?.status) {
            SlotAdaptStatus.ADAPTING -> "正在按 $activeSlotLabel ${selectedSize} 码计算三维网格…"
            SlotAdaptStatus.DOWNLOADING -> "正在下载并校验 ${selectedSize} 码 GLB…"
            SlotAdaptStatus.ERROR -> "适配失败：${slotAdaptState.errorMessage ?: "请检查网络"}"
            else -> fitSummary
        }
        val isError = slotAdaptState?.status == SlotAdaptStatus.ERROR
        if (!detailBanner.isNullOrBlank()) {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(8.dp))
                    .background(if (isError) OotdRoseSoft else OotdAccentIndigoSoft)
                    .border(1.dp, if (isError) OotdRose else OotdHairline, RoundedCornerShape(8.dp))
                    .clickable {
                        if (isError && onRetryAdapt != null) onRetryAdapt()
                        else expandDetails = !expandDetails
                    }
                    .padding(horizontal = 10.dp, vertical = 5.dp)
            ) {
                Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = detailBanner,
                            fontSize = 11.sp,
                            color = if (isError) OotdRose else OotdInk,
                            modifier = Modifier.weight(1f)
                        )
                        if (isError && onRetryAdapt != null) {
                            Text("重试", fontSize = 11.sp, color = OotdRose, fontWeight = FontWeight.SemiBold)
                        } else if (slotAdaptState?.status == SlotAdaptStatus.READY) {
                            Text(if (expandDetails) "收起" else "详情", fontSize = 10.sp, color = OotdAccentIndigo)
                        }
                    }
                    if (expandDetails && slotAdaptState?.status == SlotAdaptStatus.READY) {
                        val easeText = slotAdaptState.easeCm.entries.joinToString(" · ") { (k, v) ->
                            val lbl = when (k) {
                                "chest_cm" -> "胸围"
                                "shoulder_cm" -> "肩宽"
                                "waist_cm" -> "腰围"
                                "hip_cm" -> "臀围"
                                else -> k
                            }
                            "$lbl ${if (v >= 0) "+" else ""}${v}cm"
                        }
                        val clipText = slotAdaptState.outerClipRate?.let { " · 外表面近似穿模 ${(it * 100).toInt()}%" }.orEmpty()
                        val warnText = if (slotAdaptState.fitWarnings.isNotEmpty()) "\n提示：${slotAdaptState.fitWarnings.joinToString("；")}" else ""
                        Text(
                            text = "松量：$easeText$clipText（计算质量：${slotAdaptState.confidenceLevel ?: "medium"}）$warnText",
                            fontSize = 10.sp,
                            color = OotdInkMuted
                        )
                    }
                }
            }
        }

        if (conflictPrompt != null) {
            val isBlocking = conflictPrompt.isBlocking
            val isUnverified = conflictPrompt.level == "unverified"
            val bg = when {
                isBlocking -> OotdRoseSoft
                isUnverified -> OotdLinen
                else -> OotdAccentIndigoSoft
            }
            val bd = when {
                isBlocking -> OotdRose
                isUnverified -> OotdHairline
                else -> OotdAccentIndigo
            }
            val fg = when {
                isBlocking -> OotdRose
                isUnverified -> OotdInkMuted
                else -> OotdInk
            }
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(8.dp))
                    .background(bg)
                    .border(1.dp, bd, RoundedCornerShape(8.dp))
                    .padding(horizontal = 10.dp, vertical = 7.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp)
            ) {
                Text(text = conflictPrompt.title, fontSize = 11.sp, fontWeight = FontWeight.SemiBold, color = fg)
                conflictPrompt.reasons.forEach { reason ->
                    Text(text = "• $reason", fontSize = 10.sp, color = fg)
                }
                if (isBlocking) {
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        val recSz = conflictPrompt.recommendedOuterSize
                        if (!recSz.isNullOrBlank() && onConflictUpsizeOuter != null) {
                            CapsuleChip(label = "换外套 $recSz 码", active = false, accent = true, onClick = { onConflictUpsizeOuter(recSz) })
                        }
                        if (onConflictRemoveOuter != null) {
                            CapsuleChip(label = "移除冲突外套", active = false, onClick = onConflictRemoveOuter)
                        }
                        if (onConflictCancel != null) {
                            CapsuleChip(label = "取消", active = false, onClick = onConflictCancel)
                        }
                    }
                }
            }
        }
    }

    if (showBodyDialog) {
        CustomBodyGeneratorDialog(
            onDismiss = { showBodyDialog = false },
            onSubmit = { req ->
                showBodyDialog = false
                onGenerateCustomBody(req)
            }
        )
    }
}

@Composable
private fun CapsuleChip(
    label: String,
    active: Boolean,
    accent: Boolean = false,
    onClick: () -> Unit
) {
    val tone = when {
        active -> LiquidGlassTone.OBSIDIAN_CTA
        accent -> LiquidGlassTone.SKY_TINT
        else -> LiquidGlassTone.FROSTED
    }
    LiquidGlassPillButton(
        onClick = onClick,
        tone = tone,
        minHeight = 32.dp,
        elevation = if (active) 6.dp else 3.dp,
        contentPadding = androidx.compose.foundation.layout.PaddingValues(
            horizontal = OotdSpacing.Space150,
            vertical = OotdSpacing.Space050
        )
    ) {
        Text(
            text = label,
            fontSize = 11.sp,
            fontWeight = if (active || accent) FontWeight.SemiBold else FontWeight.Medium
        )
    }
}

@Composable
private fun CustomBodyGeneratorDialog(
    onDismiss: () -> Unit,
    onSubmit: (GenerateBodyRequest) -> Unit
) {
    var quickMode by remember { mutableStateOf(true) }
    var heightStr by remember { mutableStateOf("175") }
    var weightStr by remember { mutableStateOf("66") }
    var chestStr by remember { mutableStateOf("92") }
    var waistStr by remember { mutableStateOf("76") }
    var hipStr by remember { mutableStateOf("92") }
    var errText by remember { mutableStateOf<String?>(null) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("自定义全身人台", fontSize = 17.sp, fontWeight = FontWeight.Bold, color = OotdNavy) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    CapsuleChip(label = "快速估算(身高/体重)", active = quickMode, onClick = { quickMode = true })
                    CapsuleChip(label = "精确五围", active = !quickMode, onClick = { quickMode = false })
                }
                Text(
                    text = if (quickMode) "提示：快速模式根据身高/体重估算三围，仅供试穿参考。" else "有效区间：身高140-210 / 体重35-150 / 胸65-140 / 腰50-135 / 臀70-145 cm。",
                    fontSize = 11.sp,
                    color = OotdInkMuted
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = heightStr, onValueChange = { heightStr = it },
                        label = { Text("身高 cm", fontSize = 11.sp) }, singleLine = true, modifier = Modifier.weight(1f)
                    )
                    OutlinedTextField(
                        value = weightStr, onValueChange = { weightStr = it },
                        label = { Text("体重 kg", fontSize = 11.sp) }, singleLine = true, modifier = Modifier.weight(1f)
                    )
                }
                if (!quickMode) {
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        OutlinedTextField(
                            value = chestStr, onValueChange = { chestStr = it },
                            label = { Text("胸围", fontSize = 10.sp) }, singleLine = true, modifier = Modifier.weight(1f)
                        )
                        OutlinedTextField(
                            value = waistStr, onValueChange = { waistStr = it },
                            label = { Text("腰围", fontSize = 10.sp) }, singleLine = true, modifier = Modifier.weight(1f)
                        )
                        OutlinedTextField(
                            value = hipStr, onValueChange = { hipStr = it },
                            label = { Text("臀围", fontSize = 10.sp) }, singleLine = true, modifier = Modifier.weight(1f)
                        )
                    }
                }
                if (errText != null) {
                    Text(errText ?: "", fontSize = 11.sp, color = Color(0xFFB64444))
                }
            }
        },
        confirmButton = {
            Button(
                colors = ButtonDefaults.buttonColors(containerColor = OotdNavy),
                onClick = {
                    val h = heightStr.toDoubleOrNull()
                    val w = weightStr.toDoubleOrNull()
                    if (h == null || h !in 140.0..210.0 || w == null || w !in 35.0..150.0) {
                        errText = "请输入有效的身高(140-210 cm)与体重(35-150 kg)"
                        return@Button
                    }
                    if (quickMode) {
                        onSubmit(StoreParser.estimateBodyFromHeightWeight(h, w))
                    } else {
                        val c = chestStr.toDoubleOrNull()
                        val wa = waistStr.toDoubleOrNull()
                        val hi = hipStr.toDoubleOrNull()
                        if (c == null || c !in 65.0..140.0 || wa == null || wa !in 50.0..135.0 || hi == null || hi !in 70.0..145.0) {
                            errText = "三围数值超出合法范围，请检查输入"
                            return@Button
                        }
                        onSubmit(
                            GenerateBodyRequest(
                                displayName = "自定义五围 (${h.toInt()}cm)",
                                heightCm = h, weightKg = w, chestCm = c, waistCm = wa, hipCm = hi
                            )
                        )
                    }
                }
            ) {
                Text("生成人台")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("取消") }
        }
    )
}
