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
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdNavy

/**
 * 试衣间 2.0 轻量控件条（P0-05 / P0-06 / P0-07 / P0-08）：
 * - 体型预设切换（S / M / L / 我的形象）+ 自定义五围生成弹窗；
 * - 尺码胶囊（S / M / L / XL）+ 撤销 / 清空 / 分享操作；
 * - 可选尺码推荐摘要条。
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
    modifier: Modifier = Modifier
) {
    var showBodyDialog by remember { mutableStateOf(false) }

    val presets = listOf(
        "preset-s" to "偏瘦 S",
        "preset-m" to "标准 M",
        "preset-l" to "微胖 L",
        "person-001" to "我的形象"
    )
    val sizes = listOf("S", "M", "L", "XL")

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
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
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

        if (!fitSummary.isNullOrBlank()) {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(8.dp))
                    .background(Color(0xFFF3F6FA))
                    .border(1.dp, Color(0xFFDDE6EE), RoundedCornerShape(8.dp))
                    .padding(horizontal = 10.dp, vertical = 5.dp)
            ) {
                Text(text = fitSummary, fontSize = 11.sp, color = Color(0xFF365B7D))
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
    val bg = when {
        active -> OotdNavy
        accent -> Color(0xFFEAF0F6)
        else -> Color.White
    }
    val border = when {
        active -> OotdNavy
        accent -> OotdAccentIndigo
        else -> OotdHairline
    }
    val fg = when {
        active -> Color.White
        accent -> OotdAccentIndigo
        else -> OotdNavy
    }
    Box(
        modifier = Modifier
            .clip(RoundedCornerShape(14.dp))
            .background(bg)
            .border(1.dp, border, RoundedCornerShape(14.dp))
            .clickable { onClick() }
            .padding(horizontal = 9.dp, vertical = 4.dp)
    ) {
        Text(text = label, fontSize = 11.sp, color = fg, fontWeight = if (active || accent) FontWeight.SemiBold else FontWeight.Normal)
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
