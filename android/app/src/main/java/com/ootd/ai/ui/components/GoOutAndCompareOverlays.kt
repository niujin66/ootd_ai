package com.ootd.ai.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.ui.spatial.CompareMetricDelta
import com.ootd.ai.ui.spatial.DiurnalTimelineSnapshot
import com.ootd.ai.ui.spatial.GoOutWeatherEngine
import com.ootd.ai.ui.spatial.MannequinCompareState
import com.ootd.ai.ui.spatial.WarmSensitivity
import com.ootd.ai.ui.spatial.WeatherMood
import com.ootd.ai.ui.theme.LocalOotdHighContrast
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdJade
import com.ootd.ai.ui.theme.OotdLinen
import com.ootd.ai.ui.theme.OotdMistBlue
import com.ootd.ai.ui.theme.OotdOnInk
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdRose
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdTouchTarget
import kotlin.math.roundToInt

/**
 * 「出门（Go-Out）」左侧 60% 液态玻璃气象穿搭卡（替换室内 FIT 卡位）：
 * - 点击顶部天气符号支持离线/答辩演示一键轮切「晴天 / 下雨 / 大风 / 下雪 / 夜晚」五档天气；
 * - 体感三态胶囊（怕冷 | 正常 | 怕热）直连 `server/weather.py` 阈值并触发重推；
 * - 展示 AI 简短推荐理由、「换一套」按钮与 4 颗出门目的芯片（通勤 / 约会 / 逛街 / 校园）；
 * - 盲人高对比模式自动降级为 100% 不透明纯黑×亮黄实体卡，兼容 1.5×–2.0× 大字号无裁切。
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun GoOutWeatherGlassCard(
    mood: WeatherMood,
    timeline: DiurnalTimelineSnapshot,
    sensitivity: WarmSensitivity,
    purpose: String,
    aiReason: String,
    busy: Boolean,
    isDarkStage: Boolean,
    onCycleWeatherMood: () -> Unit,
    onSelectSensitivity: (WarmSensitivity) -> Unit,
    onSelectPurpose: (String) -> Unit,
    onRefreshOutfit: () -> Unit,
    modifier: Modifier = Modifier
) {
    val highContrast = LocalOotdHighContrast.current
    val fontScale = LocalDensity.current.fontScale
    val isLargeFont = fontScale >= 1.45f
    val ink = if (highContrast) MaterialTheme.colorScheme.onSurface else if (isDarkStage) Color(0xFFF4F2EE) else OotdInk
    val muted = if (highContrast) MaterialTheme.colorScheme.onSurfaceVariant else if (isDarkStage) Color(0xFFC2C9D4) else OotdInkMuted
    val activeBg = if (highContrast) MaterialTheme.colorScheme.primary else OotdAccentIndigo
    val activeFg = if (highContrast) MaterialTheme.colorScheme.onPrimary else Color.White

    LiquidGlassSurface(
        shape = RoundedCornerShape(18.dp),
        cornerRadius = 18.dp,
        darkSurface = isDarkStage,
        elevation = 8.dp,
        modifier = modifier
            .widthIn(min = 166.dp, max = if (isLargeFont) 232.dp else 188.dp)
            .heightIn(max = if (isLargeFont) 360.dp else 320.dp)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 12.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            // 1. 城市 · 温度 · 可点轮切天气符号（离线/答辩演示零报错）
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = if (highContrast || isLargeFont) 48.dp else 36.dp)
                    .clip(RoundedCornerShape(10.dp))
                    .clickable(role = Role.Button, onClick = onCycleWeatherMood)
                    .padding(vertical = 2.dp)
                    .semantics {
                        contentDescription = "${mood.defaultCity}，${timeline.tempC.roundToInt()}度，${mood.displayName}，点按切换晴天、下雨、大风、下雪、夜晚"
                    },
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Surface(
                    shape = CircleShape,
                    color = if (highContrast) activeBg else activeBg.copy(alpha = 0.14f),
                    modifier = Modifier.size(30.dp)
                ) {
                    Box(contentAlignment = Alignment.Center) {
                        Text(
                            text = mood.symbol,
                            fontSize = 14.sp,
                            color = if (highContrast) activeFg else activeBg
                        )
                    }
                }
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = "${mood.defaultCity} · ${timeline.tempC.roundToInt()}°C",
                        fontSize = 12.5.sp,
                        fontWeight = FontWeight.Bold,
                        color = ink,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                    Text(
                        text = "${mood.displayName} · 切换天气",
                        fontSize = 10.sp,
                        color = muted,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }
            }

            // 2. 体感三态胶囊（怕冷 | 正常 | 怕热 -> cold / normal / hot）
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(OotdRadius.Pill))
                    .background(if (highContrast) Color(0xFF1C1C22) else ink.copy(alpha = 0.08f))
                    .padding(2.dp),
                horizontalArrangement = Arrangement.spacedBy(2.dp)
            ) {
                WarmSensitivity.entries.forEach { item ->
                    val on = item == sensitivity
                    Box(
                        modifier = Modifier
                            .weight(1f)
                            .heightIn(min = if (highContrast || isLargeFont) 44.dp else 32.dp)
                            .clip(RoundedCornerShape(OotdRadius.Pill))
                            .background(if (on) activeBg else Color.Transparent)
                            .clickable(role = Role.Tab) { onSelectSensitivity(item) }
                            .padding(horizontal = 4.dp, vertical = 4.dp),
                        contentAlignment = Alignment.Center
                    ) {
                        Text(
                            text = item.label,
                            fontSize = 10.5.sp,
                            fontWeight = if (on) FontWeight.Bold else FontWeight.Medium,
                            color = if (on) activeFg else ink,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                }
            }

            // 3. AI 天气穿搭建议
            Text(
                text = if (busy) "正在按今天天气帮你重配…" else aiReason,
                fontSize = 11.sp,
                lineHeight = 15.5.sp,
                color = muted,
                maxLines = if (isLargeFont) 4 else 3,
                overflow = TextOverflow.Ellipsis
            )

            // 4. 4 颗出门目的芯片（通勤 / 约会 / 逛街 / 校园）
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(5.dp),
                verticalArrangement = Arrangement.spacedBy(5.dp)
            ) {
                GoOutWeatherEngine.PURPOSE_OPTIONS.forEach { opt ->
                    val on = opt == purpose
                    Surface(
                        shape = RoundedCornerShape(OotdRadius.Pill),
                        color = when {
                            on -> activeBg
                            highContrast -> Color(0xFF1A1A20)
                            isDarkStage -> Color.White.copy(alpha = 0.12f)
                            else -> OotdPaper.copy(alpha = 0.85f)
                        },
                        border = BorderStroke(
                            width = 0.8.dp,
                            color = if (on) activeBg else if (highContrast) MaterialTheme.colorScheme.outline else OotdHairline
                        ),
                        modifier = Modifier
                            .clip(RoundedCornerShape(OotdRadius.Pill))
                            .clickable { onSelectPurpose(opt) }
                    ) {
                        Text(
                            text = opt,
                            fontSize = 10.5.sp,
                            fontWeight = if (on) FontWeight.Bold else FontWeight.Medium,
                            color = if (on) activeFg else ink,
                            maxLines = 1,
                            modifier = Modifier.padding(horizontal = 9.dp, vertical = 5.dp)
                        )
                    }
                }
            }

            // 5. 「换一套」主操作胶囊
            Surface(
                shape = RoundedCornerShape(OotdRadius.Pill),
                color = activeBg,
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = if (highContrast || isLargeFont) 48.dp else 38.dp)
                    .clip(RoundedCornerShape(OotdRadius.Pill))
                    .clickable(enabled = !busy, onClick = onRefreshOutfit)
                    .semantics { contentDescription = "按当前天气换一套 AI 推荐出门搭配" }
            ) {
                Box(contentAlignment = Alignment.Center, modifier = Modifier.padding(horizontal = 10.dp, vertical = 7.dp)) {
                    Text(
                        text = if (busy) "搭配中…" else "换一套 ↻",
                        fontSize = 11.5.sp,
                        fontWeight = FontWeight.Bold,
                        color = activeFg,
                        maxLines = 1
                    )
                }
            }
        }
    }
}

/**
 * 底部极细 50% 液态玻璃昼夜温差穿脱时间轴（`08:00 (最低温) — 14:00 (最高温) — 21:00 (晚间温)`）：
 * 拖动滑块平滑改变窗光投影角度与天色，并在跨越体感阈值时自动隐藏或叠穿 `outerwear` 外套。
 */
@Composable
fun DiurnalTimelineGlassBar(
    mood: WeatherMood,
    timeline: DiurnalTimelineSnapshot,
    isDarkStage: Boolean,
    onProgressChange: (Float) -> Unit,
    modifier: Modifier = Modifier
) {
    val highContrast = LocalOotdHighContrast.current
    val ink = if (highContrast) MaterialTheme.colorScheme.onSurface else if (isDarkStage) Color(0xFFF4F2EE) else OotdInk
    val muted = if (highContrast) MaterialTheme.colorScheme.onSurfaceVariant else if (isDarkStage) Color(0xFFC2C9D4) else OotdInkMuted
    val accent = if (highContrast) MaterialTheme.colorScheme.primary else OotdAccentIndigo

    LiquidGlassSurface(
        shape = RoundedCornerShape(20.dp),
        cornerRadius = 20.dp,
        darkSurface = isDarkStage,
        elevation = 8.dp,
        modifier = modifier.fillMaxWidth()
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = OotdSpacing.Space200, vertical = OotdSpacing.Space100),
            verticalArrangement = Arrangement.spacedBy(2.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "早晚温差 · ${timeline.timeLabel}（${timeline.tempC.roundToInt()}°C）",
                    fontSize = 11.5.sp,
                    fontWeight = FontWeight.Bold,
                    color = ink,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f)
                )
                Spacer(Modifier.width(6.dp))
                Surface(
                    shape = RoundedCornerShape(OotdRadius.Pill),
                    color = if (timeline.shouldWearOuterwear) accent else (if (highContrast) Color(0xFF1A1A20) else OotdMistBlue.copy(alpha = 0.24f))
                ) {
                    Text(
                        text = if (timeline.shouldWearOuterwear) "建议加外套" else "单穿正好",
                        fontSize = 10.sp,
                        fontWeight = FontWeight.Bold,
                        color = if (timeline.shouldWearOuterwear) {
                            if (highContrast) MaterialTheme.colorScheme.onPrimary else Color.White
                        } else ink,
                        maxLines = 1,
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp)
                    )
                }
            }

            Slider(
                value = timeline.progress,
                onValueChange = onProgressChange,
                valueRange = 0f..1f,
                colors = SliderDefaults.colors(
                    thumbColor = accent,
                    activeTrackColor = accent,
                    inactiveTrackColor = if (highContrast) Color(0xFF3A3A44) else OotdMistBlue.copy(alpha = 0.35f)
                ),
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = 36.dp)
                    .semantics {
                        contentDescription = "早晚温差时间轴，现在是${timeline.timeLabel}，大概${timeline.tempC.roundToInt()}度，${if (timeline.shouldWearOuterwear) "建议加外套" else "单穿正好"}"
                    }
            )

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(4.dp)
            ) {
                Text(
                    text = "08:00 (${mood.minTempC.roundToInt()}°)",
                    fontSize = 10.sp,
                    color = muted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f)
                )
                Text(
                    text = "14:00 (${mood.maxTempC.roundToInt()}°)",
                    fontSize = 10.sp,
                    color = muted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
                Box(modifier = Modifier.weight(1f), contentAlignment = Alignment.CenterEnd) {
                    Text(
                        text = "21:00 (${mood.eveningTempC.roundToInt()}°)",
                        fontSize = 10.sp,
                        color = muted,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }
            }
        }
    }
}

/**
 * 极简人台「尺码 & 混搭对比工作台」HUD（零 HUD 重影、毫米级对齐、聚焦选码决策）：
 * - 纯净静态快照 A 位图已在底层舞台层与 `FilamentTryOnStage` 1:1 同坐标渲染，本层仅绘制：
 *   1. 顶部单行 60% 液态玻璃对比栏：`← 退出对比` | `S | M | L` 秒切尺码 | `换件对比`；
 *   2. 舞台通高 `1.5dp` 珠光分割线 + 中央 60% 液态玻璃 `⇄` 圆形拖柄 + 胸腰侧方极简微标 `A · M码` / `B · L码`（绝不遮脸）；
 *   3. 底部单一 60% 液态玻璃「选码决策卡」（肩/胸/腰臀三项余量及清晰 `Δ` 差值 + `按住全屏看 A` / `就选 A` / `就选 B`），
 *      点 `换件对比` 时在决策卡正上方轻弹单排横向单品切换条。
 * - 盲人高对比模式 100% 实体化降级 + 1.5×–2.0× 大字号自动折行零裁切 + 点按语音播报三项差值。
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun LightweightMannequinCompareOverlay(
    compareState: MannequinCompareState,
    currentBSize: String,
    currentBLabel: String,
    deltas: List<CompareMetricDelta>,
    isDarkStage: Boolean,
    topPadding: Dp,
    bottomPadding: Dp,
    horizontalMargin: Dp,
    onSelectSizeForB: (String) -> Unit,
    onToggleGarmentPicker: () -> Unit,
    onSplitChanged: (Float) -> Unit,
    onPeekAChanged: (Boolean) -> Unit,
    onChooseA: () -> Unit,
    onChooseB: () -> Unit,
    onExitCompare: () -> Unit,
    onSpeakDeltas: () -> Unit,
    modifier: Modifier = Modifier,
    garmentPickerContent: @Composable () -> Unit = {}
) {
    val snapA = compareState.snapshotA ?: return
    val highContrast = LocalOotdHighContrast.current
    val isLargeFont = LocalDensity.current.fontScale >= 1.45f
    val ink = if (highContrast) MaterialTheme.colorScheme.onSurface else if (isDarkStage) Color(0xFFF4F2EE) else OotdInk
    val muted = if (highContrast) MaterialTheme.colorScheme.onSurfaceVariant else if (isDarkStage) Color(0xFFC2C9D4) else OotdInkMuted
    val accent = if (highContrast) MaterialTheme.colorScheme.primary else OotdAccentIndigo
    val onAccent = if (highContrast) MaterialTheme.colorScheme.onPrimary else Color.White
    val isGarmentSwapCompare = snapA.label.isNotBlank() && currentBLabel.isNotBlank() && snapA.label != currentBLabel
    val leftTagText = if (isGarmentSwapCompare) snapA.label else snapA.sizeLabel
    val rightTagText = if (isGarmentSwapCompare) currentBLabel else "$currentBSize 码"

    BoxWithConstraints(modifier = modifier.fillMaxSize()) {
        val fullW = constraints.maxWidth.toFloat().coerceAtLeast(320f)
        val fullH = constraints.maxHeight.toFloat().coerceAtLeast(560f)
        val splitX = fullW * compareState.splitFraction

        // 1. 舞台通高 1.5dp 珠光分割线 + 中央 60% 液态玻璃 ⇄ 圆形拖柄 + 胸腰侧方 A/B 极简微标（不遮脸）
        if (!compareState.showingSnapshotAOnLiveStage) {
            Box(
                modifier = Modifier
                    .fillMaxHeight()
                    .padding(top = topPadding + 52.dp, bottom = bottomPadding + 148.dp)
                    .width(44.dp)
                    .offset { IntOffset((splitX - 22.dp.toPx()).roundToInt(), 0) }
                    .pointerInput(fullW) {
                        detectHorizontalDragGestures { change, dragAmount ->
                            change.consume()
                            onSplitChanged((splitX + dragAmount) / fullW)
                        }
                    }
                    .semantics { contentDescription = "左右拖动对比分割线，原方案占${(compareState.splitFraction * 100).roundToInt()}%" },
                contentAlignment = Alignment.Center
            ) {
                Box(
                    modifier = Modifier
                        .width(if (highContrast) 2.5.dp else 1.5.dp)
                        .fillMaxHeight()
                        .background(if (highContrast) accent else Color.White.copy(alpha = 0.90f))
                )
                LiquidGlassSurface(
                    shape = CircleShape,
                    darkSurface = isDarkStage,
                    elevation = 6.dp,
                    contentAlignment = Alignment.Center,
                    modifier = Modifier.size(34.dp)
                ) {
                    Text(
                        text = "⇄",
                        fontSize = 14.sp,
                        fontWeight = FontWeight.Bold,
                        color = if (highContrast) accent else ink
                    )
                }
            }

            // 紧贴分割线左右两侧、置于胸腰高度（~44% 高度处，绝不遮挡人物面部）的极简微型浮标 A · M码 / B · L码
            val badgeY = (fullH * 0.44f).roundToInt()
            val badgeLeftX = (splitX - with(LocalDensity.current) { 86.dp.toPx() })
                .coerceAtLeast(with(LocalDensity.current) { 12.dp.toPx() })
                .roundToInt()
            val badgeRightX = (splitX + with(LocalDensity.current) { 14.dp.toPx() })
                .coerceAtMost(fullW - with(LocalDensity.current) { 88.dp.toPx() })
                .roundToInt()

            LiquidGlassSurface(
                darkSurface = isDarkStage,
                elevation = 5.dp,
                modifier = Modifier.offset { IntOffset(badgeLeftX, badgeY) }
            ) {
                Text(
                    text = leftTagText,
                    fontSize = 10.5.sp,
                    fontWeight = FontWeight.Bold,
                    color = ink,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.padding(horizontal = 9.dp, vertical = 4.dp)
                )
            }

            LiquidGlassSurface(
                darkSurface = isDarkStage,
                elevation = 5.dp,
                modifier = Modifier.offset { IntOffset(badgeRightX, badgeY) }
            ) {
                Text(
                    text = rightTagText,
                    fontSize = 10.5.sp,
                    fontWeight = FontWeight.Bold,
                    color = accent,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.padding(horizontal = 9.dp, vertical = 4.dp)
                )
            }
        } else {
            // 长按看原方案时的极轻顶部角标提示
            LiquidGlassSurface(
                tone = LiquidGlassTone.OBSIDIAN_CTA,
                elevation = 6.dp,
                modifier = Modifier
                    .align(Alignment.TopCenter)
                    .padding(top = topPadding + 58.dp)
            ) {
                Text(
                    text = "正在看原方案 · $leftTagText（松手返回）",
                    fontSize = 11.5.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = onAccent,
                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 6.dp)
                )
            }
        }

        // 2. 顶部单行 60% 液态玻璃对比栏：← 退出对比 | S | M | L | 换件对比
        LiquidGlassSurface(
            darkSurface = isDarkStage,
            elevation = 8.dp,
            modifier = Modifier
                .align(Alignment.TopCenter)
                .padding(top = topPadding, start = horizontalMargin, end = horizontalMargin)
                .fillMaxWidth()
        ) {
            @Composable
            fun ExitButton() {
                Box(
                    modifier = Modifier
                        .heightIn(min = if (highContrast || isLargeFont) 44.dp else 36.dp)
                        .clip(RoundedCornerShape(OotdRadius.Pill))
                        .clickable(role = Role.Button, onClick = onExitCompare)
                        .padding(horizontal = 10.dp, vertical = 6.dp)
                        .semantics { contentDescription = "退出尺码与混搭对比" },
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = "← 退出",
                        fontSize = 11.5.sp,
                        fontWeight = FontWeight.Bold,
                        color = ink,
                        maxLines = 1
                    )
                }
            }

            @Composable
            fun SizeRow() {
                Row(
                    horizontalArrangement = Arrangement.spacedBy(2.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    listOf("S", "M", "L").forEach { sz ->
                        val on = currentBSize.equals(sz, ignoreCase = true)
                        Box(
                            modifier = Modifier
                                .heightIn(min = if (highContrast || isLargeFont) 40.dp else 30.dp)
                                .widthIn(min = if (isLargeFont) 36.dp else 28.dp)
                                .clip(CircleShape)
                                .background(if (on) accent else Color.Transparent)
                                .clickable { onSelectSizeForB(sz) }
                                .padding(horizontal = 6.dp, vertical = 4.dp)
                                .semantics { contentDescription = "切换成 $sz 码对比" },
                            contentAlignment = Alignment.Center
                        ) {
                            Text(
                                text = sz,
                                fontSize = 11.5.sp,
                                fontWeight = if (on) FontWeight.Bold else FontWeight.Medium,
                                color = if (on) onAccent else ink,
                                maxLines = 1
                            )
                        }
                    }
                }
            }

            @Composable
            fun SwapGarmentButton() {
                Box(
                    modifier = Modifier
                        .heightIn(min = if (highContrast || isLargeFont) 44.dp else 34.dp)
                        .clip(RoundedCornerShape(OotdRadius.Pill))
                        .background(if (compareState.garmentPickerOpen) accent else Color.Transparent)
                        .clickable(role = Role.Button, onClick = onToggleGarmentPicker)
                        .padding(horizontal = 10.dp, vertical = 6.dp)
                        .semantics { contentDescription = "不退出对比直接更换对照单品" },
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = if (compareState.garmentPickerOpen) "收起" else "换件对比",
                        fontSize = 11.5.sp,
                        fontWeight = FontWeight.Bold,
                        color = if (compareState.garmentPickerOpen) onAccent else accent,
                        maxLines = 1
                    )
                }
            }

            if (isLargeFont) {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 8.dp, vertical = 6.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        ExitButton()
                        SwapGarmentButton()
                    }
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.Center
                    ) {
                        SizeRow()
                    }
                }
            } else {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 6.dp, vertical = 4.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    ExitButton()
                    SizeRow()
                    SwapGarmentButton()
                }
            }
        }

        // 3. 底部单一 60% 液态玻璃「选码决策卡」（含可选单排横向「换件对比」选择条）
        Column(
            modifier = Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .padding(start = horizontalMargin, end = horizontalMargin, bottom = bottomPadding),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            if (compareState.garmentPickerOpen) {
                garmentPickerContent()
            }

            LiquidGlassSurface(
                shape = RoundedCornerShape(22.dp),
                cornerRadius = 22.dp,
                darkSurface = isDarkStage,
                elevation = 10.dp,
                modifier = Modifier.fillMaxWidth()
            ) {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 14.dp, vertical = 11.dp),
                    verticalArrangement = Arrangement.spacedBy(9.dp)
                ) {
                    // 摘要头（点按播报盲人中文对比差值）
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(10.dp))
                            .clickable(onClick = onSpeakDeltas)
                            .padding(vertical = 2.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = "原方案 · ${snapA.sizeLabel} · ${snapA.label}",
                            fontSize = 11.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = muted,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f)
                        )
                        Text(
                            text = " 对比 ",
                            fontSize = 10.5.sp,
                            color = muted
                        )
                        Text(
                            text = "当前 · $currentBSize 码 · $currentBLabel",
                            fontSize = 11.sp,
                            fontWeight = FontWeight.Bold,
                            color = ink,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f)
                        )
                    }

                    // 三项余量与清晰 Δ 差值（肩宽 / 胸围 / 腰臀）
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        deltas.forEach { metric ->
                            val sign = if (metric.deltaCm >= 0.0) "+" else ""
                            val deltaStr = "${sign}${String.format("%.1f", metric.deltaCm)}cm"
                            val chipAccent = when {
                                metric.isTightWarning -> OotdRose
                                metric.deltaCm >= 0.3 -> OotdJade
                                else -> accent
                            }
                            Surface(
                                shape = RoundedCornerShape(12.dp),
                                color = if (highContrast) Color(0xFF141418) else OotdPaper.copy(alpha = 0.78f),
                                border = BorderStroke(
                                    width = if (highContrast) 1.5.dp else 0.8.dp,
                                    color = if (highContrast) MaterialTheme.colorScheme.outline else OotdHairline
                                )
                            ) {
                                Row(
                                    modifier = Modifier.padding(horizontal = 9.dp, vertical = 6.dp),
                                    horizontalArrangement = Arrangement.spacedBy(4.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Text(
                                        text = "${metric.label} $deltaStr",
                                        fontSize = 11.sp,
                                        fontWeight = FontWeight.Bold,
                                        color = ink,
                                        maxLines = 1
                                    )
                                    Text(
                                        text = "· ${metric.verdict}",
                                        fontSize = 10.5.sp,
                                        fontWeight = FontWeight.SemiBold,
                                        color = chipAccent,
                                        maxLines = 1
                                    )
                                }
                            }
                        }
                    }

                    // 底部三颗等高胶囊决策按钮：按住全屏看 A / 就选 A / 就选 B
                    val btnMinH = if (highContrast || isLargeFont) OotdTouchTarget.Min else 42.dp
                    if (isLargeFont) {
                        Column(
                            modifier = Modifier.fillMaxWidth(),
                            verticalArrangement = Arrangement.spacedBy(6.dp)
                        ) {
                            Surface(
                                shape = RoundedCornerShape(OotdRadius.Pill),
                                color = if (compareState.showingSnapshotAOnLiveStage) accent else OotdPaper,
                                border = BorderStroke(if (highContrast) 1.5.dp else 1.dp, accent),
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .heightIn(min = btnMinH)
                                    .clip(RoundedCornerShape(OotdRadius.Pill))
                                    .pointerInput(compareState.showingSnapshotAOnLiveStage) {
                                        detectTapGestures(
                                            onPress = {
                                                onPeekAChanged(true)
                                                tryAwaitRelease()
                                                onPeekAChanged(false)
                                            }
                                        )
                                    }
                            ) {
                                Box(contentAlignment = Alignment.Center, modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp)) {
                                    Text(
                                        text = if (compareState.showingSnapshotAOnLiveStage) "正在看原方案…" else "按住看原方案",
                                        fontSize = 12.sp,
                                        fontWeight = FontWeight.Bold,
                                        color = if (compareState.showingSnapshotAOnLiveStage) onAccent else accent,
                                        maxLines = 1
                                    )
                                }
                            }
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.spacedBy(8.dp)
                            ) {
                                OutlinedButton(
                                    onClick = onChooseA,
                                    shape = RoundedCornerShape(OotdRadius.Pill),
                                    border = BorderStroke(if (highContrast) 1.5.dp else 1.dp, OotdHairlineStrong),
                                    modifier = Modifier
                                        .weight(1f)
                                        .heightIn(min = btnMinH)
                                ) {
                                    Text("选这套", color = ink, fontWeight = FontWeight.Bold, maxLines = 1)
                                }
                                Button(
                                    onClick = onChooseB,
                                    shape = RoundedCornerShape(OotdRadius.Pill),
                                    colors = ButtonDefaults.buttonColors(containerColor = accent, contentColor = onAccent),
                                    modifier = Modifier
                                        .weight(1f)
                                        .heightIn(min = btnMinH)
                                ) {
                                    Text("就选这套", fontWeight = FontWeight.Bold, maxLines = 1)
                                }
                            }
                        }
                    } else {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(7.dp)
                        ) {
                            Surface(
                                shape = RoundedCornerShape(OotdRadius.Pill),
                                color = if (compareState.showingSnapshotAOnLiveStage) accent else (if (highContrast) Color(0xFF141418) else OotdPaper.copy(alpha = 0.90f)),
                                border = BorderStroke(if (highContrast) 1.5.dp else 1.dp, accent),
                                modifier = Modifier
                                    .weight(1.32f)
                                    .heightIn(min = btnMinH)
                                    .clip(RoundedCornerShape(OotdRadius.Pill))
                                    .pointerInput(compareState.showingSnapshotAOnLiveStage) {
                                        detectTapGestures(
                                            onPress = {
                                                onPeekAChanged(true)
                                                tryAwaitRelease()
                                                onPeekAChanged(false)
                                            }
                                        )
                                    }
                            ) {
                                Box(contentAlignment = Alignment.Center, modifier = Modifier.padding(horizontal = 8.dp, vertical = 6.dp)) {
                                    Text(
                                        text = if (compareState.showingSnapshotAOnLiveStage) "正在看原方案…" else "按住看原方案",
                                        fontSize = 11.5.sp,
                                        fontWeight = FontWeight.Bold,
                                        color = if (compareState.showingSnapshotAOnLiveStage) onAccent else accent,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis
                                    )
                                }
                            }

                            OutlinedButton(
                                onClick = onChooseA,
                                shape = RoundedCornerShape(OotdRadius.Pill),
                                border = BorderStroke(if (highContrast) 1.5.dp else 1.dp, if (highContrast) MaterialTheme.colorScheme.outline else OotdHairlineStrong),
                                contentPadding = PaddingValues(horizontal = 8.dp, vertical = 6.dp),
                                modifier = Modifier
                                    .weight(0.84f)
                                    .heightIn(min = btnMinH)
                            ) {
                                Text("选这套", fontSize = 12.sp, color = ink, fontWeight = FontWeight.Bold, maxLines = 1)
                            }

                            Button(
                                onClick = onChooseB,
                                shape = RoundedCornerShape(OotdRadius.Pill),
                                colors = ButtonDefaults.buttonColors(
                                    containerColor = accent,
                                    contentColor = if (highContrast) onAccent else OotdOnInk
                                ),
                                contentPadding = PaddingValues(horizontal = 8.dp, vertical = 6.dp),
                                modifier = Modifier
                                    .weight(0.84f)
                                    .heightIn(min = btnMinH)
                            ) {
                                Text("就选这套", fontSize = 12.sp, fontWeight = FontWeight.Bold, maxLines = 1)
                            }
                        }
                    }
                }
            }
        }
    }
}
