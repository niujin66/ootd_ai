package com.ootd.ai.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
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
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.ui.components.GarmentThumbnailWell
import com.ootd.ai.ui.components.OotdCube3DIcon
import com.ootd.ai.ui.components.OotdScanIcon
import com.ootd.ai.ui.theme.AndroidTheme
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdInkSubtle
import com.ootd.ai.ui.theme.OotdLinen
import com.ootd.ai.ui.theme.OotdPaper

/**
 * 灵感首页（画廊杂志风 · 暖白静奢影棚）。
 *
 * 严格保留 #27 全部体验与可访问性要求：
 * - 小屏或 2 倍大字号下内容完整可滚动，且底部主入口「进入试衣」固定悬浮始终可达；
 * - 完整展示三步上手引导（选择场合与偏好 → 查看推荐并换衣 → 拖动查看正侧背）；
 * - 前台零工程黑话，直接展示真实 3D 成衣抠图精选组合与场景一键试穿入口。
 */
@Composable
fun HomeScreen(
    onEnterTryOn: () -> Unit = {},
    onEnterCaptureGuide: () -> Unit = {},
    onLaunchTryOnWithConfig: (TryOnLaunchConfig) -> Unit = { onEnterTryOn() },
    onOpenWardrobe: () -> Unit = {},
    activeAssets: ActiveAssets? = null,
    savedLookCount: Int = 3,
    modifier: Modifier = Modifier
) {
    val garmentCount = activeAssets?.garments?.size ?: 6
    val heroGarmentIds = listOf("top-002", "outer-001", "bottom-002")
    val garmentsById = remember(activeAssets) {
        activeAssets?.garments?.associateBy { it.assetId }.orEmpty()
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
    ) {
        Column(
            modifier = Modifier
                .weight(1f)
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(start = 20.dp, end = 20.dp, top = 14.dp, bottom = 16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            // 1. 极简画廊报头栏（移除重复按钮，仅保留品牌字标与衣橱快捷入口）
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier.weight(1f)
                ) {
                    Text(
                        text = "衣序",
                        style = MaterialTheme.typography.headlineLarge,
                        color = OotdInk
                    )
                    Spacer(Modifier.width(10.dp))
                    Box(
                        modifier = Modifier
                            .width(1.dp)
                            .height(14.dp)
                            .background(OotdHairlineStrong)
                    )
                    Spacer(Modifier.width(10.dp))
                    Text(
                        text = "OOTD ATELIER",
                        style = MaterialTheme.typography.labelMedium,
                        letterSpacing = 2.sp,
                        color = OotdInkMuted,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }

                Text(
                    text = "衣橱 $garmentCount 件 ›",
                    style = MaterialTheme.typography.labelMedium,
                    color = OotdInkMuted,
                    modifier = Modifier
                        .clip(RoundedCornerShape(50))
                        .clickable(onClick = onOpenWardrobe)
                        .padding(horizontal = 8.dp, vertical = 4.dp)
                )
            }

            // 2. Hero 主体精选卡：突出 3D 成衣质感，整卡可点击直达这套三件叠穿
            Surface(
                color = OotdPaper,
                shape = RoundedCornerShape(18.dp),
                border = BorderStroke(1.dp, OotdHairline),
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(18.dp))
                    .clickable {
                        onLaunchTryOnWithConfig(
                            TryOnLaunchConfig(
                                initialScene = "上班",
                                initialPreference = "优先浅色",
                                autoRecommend = false,
                                initialGarmentIds = heroGarmentIds,
                                openAiTab = false
                            )
                        )
                    }
            ) {
                Column(
                    modifier = Modifier.padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = "今日精选叠穿",
                            style = MaterialTheme.typography.titleLarge,
                            color = OotdInk
                        )
                        Surface(
                            color = OotdLinen,
                            shape = RoundedCornerShape(50)
                        ) {
                            Text(
                                text = "360° 立体试穿",
                                style = MaterialTheme.typography.labelSmall,
                                color = OotdInkMuted,
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
                            )
                        }
                    }

                    // 3 列大画幅 3D 离屏棚拍单品缩略图（视觉核心主体）
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        heroGarmentIds.forEach { gid ->
                            val option = garmentsById[gid] ?: GarmentOption(gid, gid, "")
                            val meta = GarmentUiCatalog.resolveVisualMeta(option)
                            Surface(
                                color = OotdLinen,
                                shape = RoundedCornerShape(12.dp),
                                modifier = Modifier.weight(1f)
                            ) {
                                Column(
                                    horizontalAlignment = Alignment.CenterHorizontally,
                                    modifier = Modifier.padding(8.dp)
                                ) {
                                    GarmentThumbnailWell(
                                        assetId = gid,
                                        meta = meta,
                                        imagePadding = 6.dp,
                                        modifier = Modifier
                                            .fillMaxWidth()
                                            .aspectRatio(0.95f)
                                    )
                                    Spacer(Modifier.height(6.dp))
                                    Text(
                                        text = meta.miniName,
                                        style = MaterialTheme.typography.labelSmall,
                                        color = OotdInk,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis
                                    )
                                }
                            }
                        }
                    }

                    Text(
                        text = "点击卡片即刻试穿这套三件叠穿 · 已收录 $savedLookCount 套灵感造型",
                        style = MaterialTheme.typography.bodySmall,
                        color = OotdInkSubtle,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }
            }

            // 3. 场景速搭（紧凑 2×2 网格，首屏完整呈现）
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text("场景速搭", style = MaterialTheme.typography.titleMedium, color = OotdInk)
                    Text("一键换装", style = MaterialTheme.typography.labelSmall, color = OotdInkSubtle)
                }

                val rows = GarmentUiCatalog.OCCASION_PRESETS.chunked(2)
                rows.forEach { pair ->
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        pair.forEach { preset ->
                            OccasionCard(
                                preset = preset,
                                onClick = {
                                    onLaunchTryOnWithConfig(
                                        TryOnLaunchConfig(
                                            initialScene = preset.scene,
                                            initialPreference = preset.preference,
                                            autoRecommend = false,
                                            initialGarmentIds = preset.garmentIds,
                                            openAiTab = true
                                        )
                                    )
                                },
                                modifier = Modifier.weight(1f)
                            )
                        }
                    }
                }
            }

            // 4. 三步使用引导卡（紧凑低噪排版，完整保留 #27 引导文案）
            Surface(
                color = OotdPaper,
                shape = RoundedCornerShape(14.dp),
                border = BorderStroke(1.dp, OotdHairline),
                modifier = Modifier.fillMaxWidth()
            ) {
                Column(
                    modifier = Modifier.padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    Text(
                        text = "三步完成 3D 试衣",
                        style = MaterialTheme.typography.titleSmall,
                        color = OotdInk
                    )
                    GuideStep(
                        index = 1,
                        title = "选择场合与偏好",
                        detail = "挑选上班、约会或休闲，点选偏好的色系风格"
                    )
                    GuideStep(
                        index = 2,
                        title = "查看推荐并换衣",
                        detail = "一键套用 AI 整套方案，或按内搭、外套与下装自由叠穿"
                    )
                    GuideStep(
                        index = 3,
                        title = "拖动查看正侧背",
                        detail = "单指 360° 环视领口、袖管与廓形，满意可收藏进灵感集"
                    )
                }
            }
        }

        // 底部实底固定主操作栏：保证小屏或 2 倍字号下核心入口始终可达，且不遮挡场景卡片（#27）
        Surface(
            modifier = Modifier.fillMaxWidth(),
            color = OotdPaper,
            border = BorderStroke(1.dp, OotdHairline)
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 20.dp, vertical = 10.dp),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                OutlinedButton(
                    onClick = onEnterCaptureGuide,
                    shape = RoundedCornerShape(10.dp),
                    border = BorderStroke(1.dp, OotdHairlineStrong),
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = OotdInk),
                    modifier = Modifier.heightIn(min = 48.dp)
                ) {
                    OotdScanIcon(tint = OotdInk, modifier = Modifier.size(16.dp))
                    Spacer(Modifier.width(5.dp))
                    Text("3D 采集", maxLines = 1)
                }
                Button(
                    onClick = onEnterTryOn,
                    shape = RoundedCornerShape(10.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = OotdInk,
                        contentColor = Color.White
                    ),
                    modifier = Modifier.weight(1f).heightIn(min = 48.dp)
                ) {
                    OotdCube3DIcon(tint = Color.White, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.width(7.dp))
                    Text("进入 3D 试衣", fontWeight = FontWeight.SemiBold, maxLines = 1)
                }
            }
        }
    }
}

@Composable
private fun OccasionCard(
    preset: OccasionPreset,
    onClick: () -> Unit,
    modifier: Modifier = Modifier
) {
    Surface(
        color = OotdPaper,
        shape = RoundedCornerShape(12.dp),
        border = BorderStroke(1.dp, OotdHairline),
        modifier = modifier
            .clip(RoundedCornerShape(12.dp))
            .clickable(onClick = onClick)
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 13.dp, vertical = 11.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = preset.title,
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.SemiBold,
                    color = OotdInk,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f)
                )
                Text(
                    text = "${preset.garmentIds.size} 件",
                    style = MaterialTheme.typography.labelSmall,
                    color = OotdInkSubtle
                )
            }
            Text(
                text = preset.subtitle,
                style = MaterialTheme.typography.bodySmall,
                color = OotdInkMuted,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )
        }
    }
}

@Composable
private fun GuideStep(
    index: Int,
    title: String,
    detail: String
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.Top
    ) {
        Box(
            modifier = Modifier
                .size(20.dp)
                .clip(CircleShape)
                .background(OotdInk),
            contentAlignment = Alignment.Center
        ) {
            Text(
                text = index.toString(),
                style = MaterialTheme.typography.labelSmall,
                color = Color.White,
                fontSize = 10.5.sp
            )
        }
        Spacer(Modifier.width(12.dp))
        Column(modifier = Modifier.weight(1f)) {
            Text(text = title, style = MaterialTheme.typography.titleSmall, color = OotdInk)
            Spacer(Modifier.height(2.dp))
            Text(text = detail, style = MaterialTheme.typography.bodySmall, color = OotdInkMuted)
        }
    }
}

@Preview(showBackground = true, name = "正常字号")
@Composable
fun HomeScreenPreview() {
    AndroidTheme {
        HomeScreen()
    }
}

/** 大字号预览：验证字号放大到 2 倍时按钮仍在、内容可滚。 */
@Preview(showBackground = true, name = "大字号", fontScale = 2f, heightDp = 480)
@Composable
fun HomeScreenLargeFontPreview() {
    AndroidTheme {
        HomeScreen()
    }
}
