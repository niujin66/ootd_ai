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

    Box(
        modifier = modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(start = 20.dp, end = 20.dp, top = 16.dp, bottom = 108.dp),
            verticalArrangement = Arrangement.spacedBy(18.dp)
        ) {
            // 1. 极简画廊报头栏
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

                Spacer(Modifier.width(8.dp))
                OutlinedButton(
                    onClick = onEnterCaptureGuide,
                    shape = RoundedCornerShape(50),
                    border = BorderStroke(1.dp, OotdHairlineStrong),
                    contentPadding = PaddingValues(horizontal = 13.dp, vertical = 8.dp),
                    colors = ButtonDefaults.outlinedButtonColors(
                        containerColor = OotdPaper,
                        contentColor = OotdInk
                    )
                ) {
                    OotdScanIcon(tint = OotdInk, modifier = Modifier.size(15.dp))
                    Spacer(Modifier.width(6.dp))
                    Text("3D 采集", style = MaterialTheme.typography.labelLarge)
                }
            }

            // 2. Hero 纯白画廊杂志卡（内嵌 3 列真实 3D 成衣抠图预览）
            Surface(
                color = OotdPaper,
                shape = RoundedCornerShape(16.dp),
                border = BorderStroke(1.dp, OotdHairline),
                modifier = Modifier.fillMaxWidth()
            ) {
                Column(
                    modifier = Modifier.padding(18.dp),
                    verticalArrangement = Arrangement.spacedBy(14.dp)
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Surface(
                            color = OotdLinen,
                            shape = RoundedCornerShape(50)
                        ) {
                            Text(
                                text = "LOOKBOOK · 今日精选",
                                style = MaterialTheme.typography.labelSmall,
                                color = OotdInk,
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
                            )
                        }
                        Text(
                            text = "$garmentCount 件成衣 · $savedLookCount 套灵感",
                            style = MaterialTheme.typography.labelMedium,
                            color = OotdInkSubtle
                        )
                    }

                    Text(
                        text = "立体试衣工作室已就绪",
                        style = MaterialTheme.typography.headlineMedium,
                        color = OotdInk
                    )
                    Text(
                        text = "内搭、外套与下装自由叠穿搭配，360° 环视面料质感与垂坠廓形，一键匹配日常通勤造型。",
                        style = MaterialTheme.typography.bodyMedium,
                        color = OotdInkMuted
                    )

                    // 3 列真实 3D 离屏棚拍单品缩略图预览
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        heroGarmentIds.forEach { gid ->
                            val option = garmentsById[gid] ?: GarmentOption(gid, gid, "")
                            val meta = GarmentUiCatalog.resolveVisualMeta(option)
                            Surface(
                                color = OotdLinen,
                                shape = RoundedCornerShape(10.dp),
                                modifier = Modifier.weight(1f)
                            ) {
                                Column(
                                    horizontalAlignment = Alignment.CenterHorizontally,
                                    modifier = Modifier.padding(vertical = 8.dp, horizontal = 6.dp)
                                ) {
                                    GarmentThumbnailWell(
                                        assetId = gid,
                                        meta = meta,
                                        imagePadding = 2.dp,
                                        modifier = Modifier.size(64.dp)
                                    )
                                    Spacer(Modifier.height(4.dp))
                                    Text(
                                        text = meta.miniName,
                                        style = MaterialTheme.typography.labelSmall,
                                        color = OotdInkMuted,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis
                                    )
                                }
                            }
                        }
                    }

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        Button(
                            onClick = onEnterTryOn,
                            shape = RoundedCornerShape(10.dp),
                            colors = ButtonDefaults.buttonColors(
                                containerColor = OotdInk,
                                contentColor = Color.White
                            ),
                            contentPadding = PaddingValues(horizontal = 16.dp, vertical = 12.dp),
                            modifier = Modifier.weight(1f).heightIn(min = 46.dp)
                        ) {
                            OotdCube3DIcon(tint = Color.White, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.width(7.dp))
                            Text("进入 3D 试衣", fontWeight = FontWeight.SemiBold)
                        }
                        OutlinedButton(
                            onClick = onOpenWardrobe,
                            shape = RoundedCornerShape(10.dp),
                            border = BorderStroke(1.dp, OotdHairlineStrong),
                            colors = ButtonDefaults.outlinedButtonColors(
                                containerColor = OotdPaper,
                                contentColor = OotdInk
                            ),
                            contentPadding = PaddingValues(horizontal = 16.dp, vertical = 12.dp),
                            modifier = Modifier.heightIn(min = 46.dp)
                        ) {
                            Text("逛衣橱", style = MaterialTheme.typography.labelLarge)
                        }
                    }
                }
            }

            // 3. 今日场景一键搭配（2×2 纯白杂志卡片网格）
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Column {
                    Text("今日场景 · 一键试穿", style = MaterialTheme.typography.titleLarge, color = OotdInk)
                    Text("轻点场合卡片，直接试穿整套精选搭配", style = MaterialTheme.typography.bodySmall, color = OotdInkMuted)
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

            // 4. 三步使用引导卡（满足 #27）
            Surface(
                color = OotdPaper,
                shape = RoundedCornerShape(14.dp),
                border = BorderStroke(1.dp, OotdHairline),
                modifier = Modifier.fillMaxWidth()
            ) {
                Column(
                    modifier = Modifier.padding(18.dp),
                    verticalArrangement = Arrangement.spacedBy(14.dp)
                ) {
                    Text(
                        text = "三步完成 3D 试衣",
                        style = MaterialTheme.typography.titleMedium,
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

        // 底部固定主操作栏：保证小屏或 2 倍字号下核心入口始终可达（#27）
        Surface(
            modifier = Modifier.align(Alignment.BottomCenter).fillMaxWidth(),
            color = OotdPaper.copy(alpha = 0.96f),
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
                    Text("进入试衣", fontWeight = FontWeight.SemiBold, maxLines = 1)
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
        modifier = modifier.clickable(onClick = onClick)
    ) {
        Column(
            modifier = Modifier.padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Box(
                    modifier = Modifier
                        .size(10.dp)
                        .clip(CircleShape)
                        .background(Color(preset.accentArgb))
                )
                Surface(
                    color = OotdLinen,
                    shape = RoundedCornerShape(50)
                ) {
                    Text(
                        text = "${preset.garmentIds.size} 件搭",
                        style = MaterialTheme.typography.labelSmall,
                        color = OotdInkMuted,
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp)
                    )
                }
            }
            Text(
                text = preset.title,
                style = MaterialTheme.typography.titleMedium,
                color = OotdInk,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )
            Text(
                text = preset.subtitle,
                style = MaterialTheme.typography.bodySmall,
                color = OotdInkMuted,
                maxLines = 2,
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
                .size(24.dp)
                .clip(CircleShape)
                .background(OotdInk),
            contentAlignment = Alignment.Center
        ) {
            Text(
                text = index.toString(),
                style = MaterialTheme.typography.labelLarge,
                color = Color.White,
                fontSize = 11.5.sp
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
