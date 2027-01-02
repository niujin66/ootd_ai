package com.ootd.ai.ui.components

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.expandHorizontally
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkHorizontally
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.layout.boundsInWindow
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.data.FitEvaluateResponse
import com.ootd.ai.ui.SlotAdaptationState
import com.ootd.ai.ui.spatial.FloatingRectPx
import com.ootd.ai.ui.spatial.MyRackViewMode
import com.ootd.ai.ui.spatial.PhysicalRailSource
import com.ootd.ai.ui.spatial.RackContextMode
import com.ootd.ai.ui.theme.LocalOotdHighContrast
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdAccentIndigoSoft
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdMistBlue
import com.ootd.ai.ui.theme.OotdOnInk
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdRose
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdTouchTarget
import com.ootd.ai.ui.theme.OotdWarmPeach

/**
 * 人台前景顶栏（拆分自 SpatialGalleryScreen.kt）：
 * 左侧 `OOTD •` 衬线标识 + 中央 60% 液态玻璃 `S | M | L | 我的/标准`（点击展开 3D 定制人台弹出层）+ 右上 `☀ 出门`。
 */
@Composable
fun MannequinFrontTopBar(
    selectedSize: String,
    selectedPresetId: String,
    bodySheetOpen: Boolean,
    goOutActive: Boolean,
    goOutBadgeText: String,
    isDarkStage: Boolean,
    onSelectSize: (String) -> Unit,
    onToggleBodySheet: () -> Unit,
    onToggleGoOut: () -> Unit
) {
    val highContrast = LocalOotdHighContrast.current
    val isLargeFont = LocalDensity.current.fontScale >= 1.45f
    val ink = if (highContrast) MaterialTheme.colorScheme.onSurface else if (isDarkStage) Color(0xFFF4F2EE) else OotdInk
    val activeBg = if (highContrast) MaterialTheme.colorScheme.primary else OotdAccentIndigo
    val activeFg = if (highContrast) MaterialTheme.colorScheme.onPrimary else Color.White
    val goOutTextColor = if (goOutActive) {
        if (highContrast) MaterialTheme.colorScheme.onPrimary else Color.White
    } else ink

    @Composable
    fun SizeAndBodyCapsule() {
        LiquidGlassSurface(
            darkSurface = isDarkStage,
            elevation = 6.dp
        ) {
            Row(
                modifier = Modifier.padding(horizontal = 4.dp, vertical = 3.dp),
                horizontalArrangement = Arrangement.spacedBy(2.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                listOf("S", "M", "L").forEach { sz ->
                    val on = selectedSize.equals(sz, ignoreCase = true)
                    Box(
                        modifier = Modifier
                            .heightIn(min = if (highContrast || isLargeFont) 40.dp else 30.dp)
                            .widthIn(min = if (isLargeFont) 36.dp else 28.dp)
                            .clip(CircleShape)
                            .background(if (on) activeBg else Color.Transparent)
                            .clickable { onSelectSize(sz) }
                            .padding(horizontal = 6.dp, vertical = 4.dp)
                            .semantics { contentDescription = "切换尺码 $sz 码" },
                        contentAlignment = Alignment.Center
                    ) {
                        Text(
                            text = sz,
                            fontSize = 11.5.sp,
                            fontWeight = if (on) FontWeight.Bold else FontWeight.Medium,
                            color = if (on) activeFg else ink,
                            maxLines = 1
                        )
                    }
                }
                val isMine = selectedPresetId.equals("person-001", ignoreCase = true)
                val bodyPillActive = isMine || bodySheetOpen
                Box(
                    modifier = Modifier
                        .heightIn(min = if (highContrast || isLargeFont) 40.dp else 30.dp)
                        .clip(RoundedCornerShape(OotdRadius.Pill))
                        .background(
                            when {
                                bodySheetOpen -> activeBg
                                isMine && highContrast -> MaterialTheme.colorScheme.primaryContainer
                                isMine -> activeBg.copy(alpha = 0.14f)
                                else -> Color.Transparent
                            }
                        )
                        .clickable(onClick = onToggleBodySheet)
                        .padding(horizontal = 8.dp, vertical = 4.dp)
                        .semantics { contentDescription = "切换我的专属人台或标准身材" },
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = if (isMine) "我的人台▾" else "标准▾",
                        fontSize = 10.5.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = when {
                            bodySheetOpen -> activeFg
                            bodyPillActive -> activeBg
                            else -> ink
                        },
                        maxLines = 1
                    )
                }
            }
        }
    }

    @Composable
    fun GoOutPill() {
        LiquidGlassPillButton(
            onClick = onToggleGoOut,
            tone = if (goOutActive) LiquidGlassTone.OBSIDIAN_CTA else LiquidGlassTone.CLEAR,
            darkSurface = isDarkStage,
            minHeight = if (highContrast || isLargeFont) OotdTouchTarget.Min else 40.dp,
            elevation = 6.dp,
            contentPadding = PaddingValues(horizontal = 11.dp, vertical = 6.dp),
            accessibilityLabel = if (goOutActive) "返回室内试衣间并保留出门穿搭" else "按今天天气看怎么穿"
        ) {
            Text(
                text = if (goOutActive) "回室内" else goOutBadgeText,
                fontSize = 11.5.sp,
                fontWeight = FontWeight.Bold,
                color = goOutTextColor,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )
        }
    }

    if (isLargeFont) {
        Column(
            modifier = Modifier.fillMaxWidth(),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(5.dp)
                ) {
                    Text(
                        text = "衣序",
                        fontFamily = FontFamily.Serif,
                        fontSize = 19.sp,
                        letterSpacing = 1.sp,
                        color = ink,
                        maxLines = 1
                    )
                    Box(
                        modifier = Modifier
                            .size(6.dp)
                            .clip(CircleShape)
                            .background(OotdWarmPeach)
                    )
                }
                GoOutPill()
            }
            SizeAndBodyCapsule()
        }
    } else {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(5.dp)
            ) {
                Text(
                    text = "衣序",
                    fontFamily = FontFamily.Serif,
                    fontSize = 22.sp,
                    letterSpacing = 1.sp,
                    color = ink,
                    maxLines = 1
                )
                Box(
                    modifier = Modifier
                        .size(6.dp)
                        .clip(CircleShape)
                        .background(OotdWarmPeach)
                )
            }
            SizeAndBodyCapsule()
            GoOutPill()
        }
    }
}

/**
 * 选衣前景顶栏（模块四）：
 * - 左：60% 液态玻璃分段胶囊 **`我的衣架` | `逛新衣`**（默认进入「我的衣架」，附待试新款计数角标并回传像素锚点供「挂进衣架」飞入）；
 * - 右：在「我的衣架」态提供轻量 60% 玻璃双视图切换钮 **`⊞ 宫格` ⇄ `⌒ 衣架`**，以及 **`转回人台 ↻`**（逛新衣态并保留 `☀ 出门`）。
 */
@Composable
fun RackFrontTopBar(
    rackMode: RackContextMode,
    myRackViewMode: MyRackViewMode,
    hungShopCount: Int,
    goOutBadgeText: String,
    isDarkStage: Boolean,
    onSelectRackMode: (RackContextMode) -> Unit,
    onToggleMyRackViewMode: () -> Unit,
    onMyRackTabPositioned: (FloatingRectPx) -> Unit = {},
    onEnterGoOut: () -> Unit,
    onReturnToMannequin: () -> Unit
) {
    val highContrast = LocalOotdHighContrast.current
    val isLargeFont = LocalDensity.current.fontScale >= 1.45f
    val ink = if (highContrast) MaterialTheme.colorScheme.onSurface else if (isDarkStage) Color(0xFFF4F2EE) else OotdInk
    val activeBg = if (highContrast) MaterialTheme.colorScheme.primary else OotdAccentIndigo
    val activeFg = if (highContrast) MaterialTheme.colorScheme.onPrimary else Color.White

    @Composable
    fun ModeSegmentedPill() {
        LiquidGlassSurface(
            darkSurface = isDarkStage,
            elevation = 7.dp
        ) {
            Row(
                modifier = Modifier.padding(4.dp),
                horizontalArrangement = Arrangement.spacedBy(2.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                listOf(
                    RackContextMode.MY_WARDROBE_AI to "我的衣架",
                    RackContextMode.SHOP_NEW to "逛新衣"
                ).forEach { (mode, label) ->
                    val on = rackMode == mode
                    val isMyRack = mode == RackContextMode.MY_WARDROBE_AI
                    Box(
                        modifier = Modifier
                            .then(
                                if (isMyRack) {
                                    Modifier.onGloballyPositioned { coords ->
                                        val b = coords.boundsInWindow()
                                        onMyRackTabPositioned(FloatingRectPx(b.left, b.top, b.right, b.bottom))
                                    }
                                } else Modifier
                            )
                            .heightIn(min = if (highContrast || isLargeFont) 44.dp else 36.dp)
                            .clip(RoundedCornerShape(OotdRadius.Pill))
                            .background(if (on) activeBg else Color.Transparent)
                            .clickable(role = Role.Tab) { onSelectRackMode(mode) }
                            .padding(horizontal = if (isLargeFont) 10.dp else 12.dp, vertical = 6.dp),
                        contentAlignment = Alignment.Center
                    ) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(4.dp)
                        ) {
                            Text(
                                text = label,
                                fontSize = 11.5.sp,
                                fontWeight = if (on) FontWeight.Bold else FontWeight.Medium,
                                color = if (on) activeFg else ink,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                            if (isMyRack && hungShopCount > 0) {
                                Surface(
                                    shape = CircleShape,
                                    color = if (on) activeFg.copy(alpha = 0.24f) else OotdAccentIndigo
                                ) {
                                    Text(
                                        text = "+$hungShopCount",
                                        fontSize = 9.sp,
                                        fontWeight = FontWeight.Bold,
                                        color = Color.White,
                                        modifier = Modifier.padding(horizontal = 5.dp, vertical = 1.dp)
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    @Composable
    fun RightActions() {
        Row(
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            if (rackMode == RackContextMode.MY_WARDROBE_AI) {
                val isGrid = myRackViewMode == MyRackViewMode.GRID
                LiquidGlassPillButton(
                    onClick = onToggleMyRackViewMode,
                    darkSurface = isDarkStage,
                    minHeight = if (highContrast || isLargeFont) OotdTouchTarget.Min else 40.dp,
                    elevation = 6.dp,
                    contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp),
                    accessibilityLabel = if (isGrid) "切换回实体浅橡木衣架" else "切换为双列宫格总览全部衣服"
                ) {
                    Text(
                        text = if (isGrid) "⌒ 衣架" else "⊞ 宫格",
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Bold,
                        color = if (highContrast) MaterialTheme.colorScheme.primary else OotdAccentIndigo,
                        maxLines = 1
                    )
                }
            } else {
                LiquidGlassPillButton(
                    onClick = onEnterGoOut,
                    darkSurface = isDarkStage,
                    minHeight = if (highContrast || isLargeFont) OotdTouchTarget.Min else 40.dp,
                    elevation = 6.dp,
                    contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp),
                    accessibilityLabel = "先环绕回人台再进入出门气象模式"
                ) {
                    Text(
                        text = goOutBadgeText,
                        fontSize = 11.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = ink,
                        maxLines = 1
                    )
                }
            }
            LiquidGlassPillButton(
                onClick = onReturnToMannequin,
                darkSurface = isDarkStage,
                minHeight = if (highContrast || isLargeFont) OotdTouchTarget.Min else 40.dp,
                elevation = 7.dp,
                contentPadding = PaddingValues(horizontal = 11.dp, vertical = 6.dp),
                accessibilityLabel = "回到 3D 人台看试穿效果"
            ) {
                Text(
                    text = "看试穿",
                    fontSize = 11.5.sp,
                    fontWeight = FontWeight.Bold,
                    color = ink,
                    maxLines = 1
                )
            }
        }
    }

    if (isLargeFont) {
        Column(
            modifier = Modifier.fillMaxWidth(),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            ModeSegmentedPill()
            RightActions()
        }
    } else {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            ModeSegmentedPill()
            RightActions()
        }
    }
}

/**
 * 减负版衣架逛新款筛选条：
 * 将原本常驻且偏厚的搜索框收拢为行首一颗 60% 液态玻璃搜索图标圆钮，点击后横向展开极轻输入框，
 * 释放约 50dp+ 顶部垂直空间，确保浅橡木挂衣横杆永远舒展不被顶栏压住。
 */
@Composable
fun ShopQuickFilterStrip(
    query: String,
    category: String,
    isDarkStage: Boolean,
    onQueryChange: (String) -> Unit,
    onCategoryChange: (String) -> Unit
) {
    val highContrast = LocalOotdHighContrast.current
    var searchExpanded by remember { mutableStateOf(query.isNotBlank()) }
    val ink = if (highContrast) MaterialTheme.colorScheme.onSurface else if (isDarkStage) Color(0xFFF4F2EE) else OotdInk
    val muted = if (highContrast) MaterialTheme.colorScheme.onSurfaceVariant else if (isDarkStage) Color(0xFFC2C9D4) else OotdInkMuted

    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(OotdSpacing.Space100),
        verticalAlignment = Alignment.CenterVertically
    ) {
        if (!searchExpanded && query.isBlank()) {
            LiquidGlassCircleButton(
                onClick = { searchExpanded = true },
                accessibilityLabel = "展开新款搜索输入框",
                size = if (highContrast) OotdTouchTarget.Min else 38.dp,
                darkSurface = isDarkStage,
                elevation = 5.dp
            ) {
                Text(
                    text = "⌕",
                    fontSize = 18.sp,
                    fontWeight = FontWeight.Bold,
                    color = ink
                )
            }
        }

        AnimatedVisibility(
            visible = searchExpanded || query.isNotBlank(),
            enter = expandHorizontally() + fadeIn(),
            exit = shrinkHorizontally() + fadeOut()
        ) {
            LiquidGlassSurface(
                darkSurface = isDarkStage,
                elevation = 5.dp,
                modifier = Modifier
                    .widthIn(min = 152.dp, max = 220.dp)
                    .heightIn(min = if (highContrast) OotdTouchTarget.Min else 38.dp)
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    Text("⌕", fontSize = 14.sp, color = muted)
                    Box(modifier = Modifier.weight(1f)) {
                        if (query.isEmpty()) {
                            Text("搜新款/面料", fontSize = 11.5.sp, color = muted, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        }
                        BasicTextField(
                            value = query,
                            onValueChange = onQueryChange,
                            singleLine = true,
                            textStyle = TextStyle(color = ink, fontSize = 12.sp),
                            cursorBrush = SolidColor(OotdAccentIndigo),
                            modifier = Modifier.fillMaxWidth()
                        )
                    }
                    Text(
                        text = "×",
                        fontSize = 15.sp,
                        fontWeight = FontWeight.Bold,
                        color = muted,
                        modifier = Modifier
                            .clip(CircleShape)
                            .clickable(role = Role.Button) {
                                onQueryChange("")
                                searchExpanded = false
                            }
                            .padding(horizontal = 4.dp)
                    )
                }
            }
        }

        LazyRow(
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            modifier = Modifier.weight(1f)
        ) {
            items(
                listOf(
                    "all" to "全部",
                    "outerwear" to "外套",
                    "inner_top" to "上衣",
                    "bottom" to "下装"
                )
            ) { (key, label) ->
                val active = category == key
                LiquidGlassSurface(
                    tone = if (active) LiquidGlassTone.OBSIDIAN_CTA else LiquidGlassTone.CLEAR,
                    darkSurface = isDarkStage,
                    elevation = if (active) 5.dp else 3.dp,
                    modifier = Modifier
                        .clip(RoundedCornerShape(OotdRadius.Pill))
                        .clickable { onCategoryChange(key) }
                ) {
                    Text(
                        text = label,
                        fontSize = 11.5.sp,
                        fontWeight = if (active) FontWeight.Bold else FontWeight.Medium,
                        color = if (active) {
                            if (highContrast) MaterialTheme.colorScheme.onPrimary else Color.White
                        } else ink,
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 7.dp)
                    )
                }
            }
        }
    }
}

/**
 * 「我的衣架」顶部轻工具栏：
 * - 实体衣架态：显示当前杆轨指示胶囊（`我的旧衣杆 ⇄ 待试新款 & AI 杆`，支持点击或滑到杆头右拉 30% 过冲切杆）+ `+ 录入新衣` + `清空待试新款`；
 * - 宫格态：显示 `+ 录入新衣` 与 `清空待试新款`。
 */
@Composable
fun WardrobeMixHeaderStrip(
    myRackViewMode: MyRackViewMode,
    railSource: PhysicalRailSource,
    pendingNewCount: Int,
    isDarkStage: Boolean,
    onToggleRailSource: () -> Unit,
    onAddNewGarment: () -> Unit,
    onClearShopPins: () -> Unit
) {
    val highContrast = LocalOotdHighContrast.current
    val ink = if (highContrast) MaterialTheme.colorScheme.onSurface else if (isDarkStage) Color(0xFFF4F2EE) else OotdInk
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Row(
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            LiquidGlassPillButton(
                onClick = onAddNewGarment,
                darkSurface = isDarkStage,
                minHeight = if (highContrast) OotdTouchTarget.Min else 34.dp,
                elevation = 4.dp,
                contentPadding = PaddingValues(horizontal = 11.dp, vertical = 5.dp),
                accessibilityLabel = "录入一件新衣到衣橱"
            ) {
                Text(
                    text = "+ 录入新衣",
                    fontSize = 11.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = if (highContrast) MaterialTheme.colorScheme.primary else OotdAccentIndigo,
                    maxLines = 1
                )
            }

            if (myRackViewMode == MyRackViewMode.RACK_RAIL) {
                val onPending = railSource == PhysicalRailSource.PENDING_NEW_AND_AI
                LiquidGlassPillButton(
                    onClick = onToggleRailSource,
                    tone = if (onPending) LiquidGlassTone.OBSIDIAN_CTA else LiquidGlassTone.CLEAR,
                    darkSurface = isDarkStage,
                    minHeight = if (highContrast) OotdTouchTarget.Min else 34.dp,
                    elevation = 4.dp,
                    contentPadding = PaddingValues(horizontal = 10.dp, vertical = 5.dp),
                    accessibilityLabel = if (onPending) "当前在看待试新款，点击切回我的旧衣" else "当前在看我的旧衣，点击切到待试新款和 AI 推荐"
                ) {
                    Text(
                        text = if (onPending) "待试新款 ⇄" else "我的旧衣 ⇄",
                        fontSize = 10.5.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = if (onPending) {
                            if (highContrast) MaterialTheme.colorScheme.onPrimary else Color.White
                        } else ink,
                        maxLines = 1
                    )
                }
            }
        }

        if (pendingNewCount > 0) {
            LiquidGlassPillButton(
                onClick = onClearShopPins,
                darkSurface = isDarkStage,
                minHeight = if (highContrast) OotdTouchTarget.Min else 34.dp,
                elevation = 4.dp,
                contentPadding = PaddingValues(horizontal = 10.dp, vertical = 5.dp),
                accessibilityLabel = "清空全部待试新款"
            ) {
                Text(
                    text = "清空新款($pendingNewCount)",
                    fontSize = 10.5.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = if (highContrast) ink else OotdRose,
                    maxLines = 1
                )
            }
        }
    }
}

/**
 * 人台前景左侧悬浮 60% 雾面石英液态玻璃合身度卡（肩宽 / 胸围 / 腰臀余量 + 过紧一键换大一码 + 盲人点按语音播报）。
 */
@Composable
fun SpatialFitGlassCard(
    fitEval: FitEvaluateResponse?,
    slotAdaptState: SlotAdaptationState?,
    currentSize: String,
    hasOuterwear: Boolean,
    isDarkStage: Boolean,
    onUpsizeOne: (String) -> Unit,
    onSpeakFitDetail: (statusLabel: String, shoulderCm: Double, chestCm: Double, waistHipCm: Double, isTight: Boolean) -> Unit
) {
    val highContrast = LocalOotdHighContrast.current
    val isLargeFont = LocalDensity.current.fontScale >= 1.45f
    val fallback = com.ootd.ai.ui.spatial.GoOutWeatherEngine.estimateSizeEaseMetrics(currentSize)
    val shoulderEase = slotAdaptState?.easeCm?.get("shoulder_cm")
        ?: fitEval?.details?.firstOrNull { it.region.contains("shoulder", true) || it.region.contains("肩") }?.easeCm
        ?: fallback.shoulderCm
    val chestEase = slotAdaptState?.easeCm?.get("chest_cm")
        ?: fitEval?.details?.firstOrNull { it.region.contains("chest", true) || it.region.contains("胸") }?.easeCm
        ?: fallback.chestCm
    val waistHipEase = slotAdaptState?.easeCm?.get("waist_cm")
        ?: fitEval?.details?.firstOrNull {
            it.region.contains("waist", true) || it.region.contains("hip", true) || it.region.contains("腰") || it.region.contains("臀")
        }?.easeCm
        ?: fallback.waistHipCm

    val isTight = slotAdaptState?.layerConflictLevel == "incompatible" || chestEase < 1.2 || shoulderEase < 0.4
    val statusLabel = when {
        isTight -> "偏紧"
        chestEase > 8.0 -> "偏宽松"
        else -> "合身"
    }
    val nextBigger = when (currentSize.uppercase()) {
        "S" -> "M"
        "M" -> "L"
        "L" -> "XL"
        else -> null
    }
    val ink = if (highContrast) MaterialTheme.colorScheme.onSurface else if (isDarkStage) Color(0xFFF4F2EE) else OotdInk
    val muted = if (highContrast) MaterialTheme.colorScheme.onSurfaceVariant else if (isDarkStage) Color(0xFFB8C0CC) else OotdInkMuted
    val barColor = if (isTight) OotdRose else if (highContrast) MaterialTheme.colorScheme.primary else OotdAccentIndigo
    val trackColor = if (highContrast) Color(0xFF2B2B32) else OotdMistBlue.copy(alpha = 0.28f)

    LiquidGlassSurface(
        shape = RoundedCornerShape(16.dp),
        cornerRadius = 16.dp,
        darkSurface = isDarkStage,
        elevation = 8.dp,
        modifier = Modifier
            .widthIn(min = 128.dp, max = if (isLargeFont) 196.dp else 142.dp)
            .clip(RoundedCornerShape(16.dp))
            .clickable {
                onSpeakFitDetail(statusLabel, shoulderEase, chestEase, waistHipEase, isTight)
            }
            .semantics {
                contentDescription = "试穿$statusLabel，${if (hasOuterwear) "正穿着外套" else "单穿"}，点一下听各部位松紧"
            }
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 11.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Text(
                text = statusLabel,
                fontSize = 12.sp,
                fontWeight = FontWeight.Bold,
                color = if (isTight) OotdRose else ink,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )
            SpatialEaseBar("肩宽", shoulderEase, 4.0, ink, muted, barColor, trackColor)
            SpatialEaseBar("胸围", chestEase, 8.0, ink, muted, barColor, trackColor)
            SpatialEaseBar("腰臀", waistHipEase, 7.0, ink, muted, barColor, trackColor)

            if (isTight && nextBigger != null) {
                Surface(
                    shape = RoundedCornerShape(OotdRadius.Pill),
                    color = OotdAccentIndigo,
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = 34.dp)
                        .clip(RoundedCornerShape(OotdRadius.Pill))
                        .clickable { onUpsizeOne(nextBigger) }
                ) {
                    Box(contentAlignment = Alignment.Center, modifier = Modifier.padding(horizontal = 8.dp, vertical = 5.dp)) {
                        Text(
                            text = "换大一码 $nextBigger ↑",
                            fontSize = 10.5.sp,
                            fontWeight = FontWeight.Bold,
                            color = OotdOnInk,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun SpatialEaseBar(
    label: String,
    easeCm: Double,
    maxCm: Double,
    ink: Color,
    muted: Color,
    barColor: Color,
    trackColor: Color
) {
    val text = "${if (easeCm >= 0) "+" else ""}${String.format("%.1f", easeCm)}cm"
    val fill = ((easeCm / maxCm).toFloat()).coerceIn(0.16f, 0.96f)
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Text(label, fontSize = 10.sp, color = muted)
            Text(text, fontSize = 10.sp, fontWeight = FontWeight.SemiBold, color = ink)
        }
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(3.5.dp)
                .clip(RoundedCornerShape(50))
                .background(trackColor)
        ) {
            Box(
                modifier = Modifier
                    .fillMaxWidth(fill)
                    .fillMaxHeight()
                    .clip(RoundedCornerShape(50))
                    .background(barColor)
            )
        }
    }
}
