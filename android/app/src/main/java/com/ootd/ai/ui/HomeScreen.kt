package com.ootd.ai.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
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
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.R
import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.GarmentOption
import androidx.compose.foundation.layout.PaddingValues
import com.ootd.ai.ui.components.GarmentThumbnailWell
import com.ootd.ai.ui.components.LiquidGlassPillButton
import com.ootd.ai.ui.components.LiquidGlassSurface
import com.ootd.ai.ui.components.LiquidGlassTone
import com.ootd.ai.ui.components.OotdChevronIcon
import com.ootd.ai.ui.components.OotdGuideBookIcon
import com.ootd.ai.ui.components.OotdScanIcon
import com.ootd.ai.ui.components.OotdVoiceWaveIcon
import com.ootd.ai.ui.theme.AndroidTheme
import com.ootd.ai.ui.theme.LocalOotdLayoutMetrics
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdAlabaster
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdLinen
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdStudioColors
import com.ootd.ai.ui.theme.OotdTouchTarget

/**
 * 「衣序」灵感首页：
 * 1. 页头：衣序 OOTD ATELIER + 右上 3D 采集
 * 2. 封面：真实匹配当前人物与目录的整套穿搭（点封面或主按钮穿同一套进入试衣间）
 * 3. 换个场合：2×2 轻量分隔线网格（右接「全部搭配」切换至搭配页）
 * 4. 可展开「三步学会试穿」：保留 #27 全部引导文案与可达性
 */
@Composable
fun HomeScreen(
    onEnterTryOn: () -> Unit = {},
    onEnterCaptureGuide: () -> Unit = {},
    onOpenRackShowroom: () -> Unit = {},
    onOpenBlindAssistant: () -> Unit = {},
    blindModeEnabled: Boolean = false,
    onLaunchTryOnWithConfig: (TryOnLaunchConfig) -> Unit = { onEnterTryOn() },
    onOpenWardrobe: () -> Unit = {},
    onOpenLookbook: () -> Unit = {},
    onRetryLoad: () -> Unit = {},
    activeAssets: ActiveAssets? = null,
    customThumbMap: Map<String, String> = emptyMap(),
    customMetaMap: Map<String, GarmentVisualMeta> = emptyMap(),
    assetsLoading: Boolean = activeAssets == null,
    syncError: String? = null,
    savedLookCount: Int = 0,
    modifier: Modifier = Modifier
) {
    val scrollState = rememberScrollState()
    var guideExpanded by remember { mutableStateOf(false) }
    var lastLaunchMs by remember { mutableLongStateOf(0L) }

    val featured = remember(activeAssets, customMetaMap) {
        HomeFeaturedLookResolver.resolveFeaturedLook(activeAssets, customMetaMap)
    }
    val occasions = remember(activeAssets, customMetaMap) {
        HomeFeaturedLookResolver.resolveOccasions(activeAssets, customMetaMap)
    }

    LaunchedEffect(guideExpanded) {
        if (guideExpanded) {
            scrollState.animateScrollTo(scrollState.maxValue)
        }
    }

    BoxWithConstraints(
        modifier = modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
    ) {
        val layoutMetrics = LocalOotdLayoutMetrics.current
        val fontScale = LocalDensity.current.fontScale
        val isCompactWidth = maxWidth < 340.dp
        val isLargeFont = fontScale >= 1.45f
        val stackedLayout = isCompactWidth || isLargeFont
        val horizontalPad = layoutMetrics.screenMargin

        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(scrollState)
                .padding(bottom = OotdSpacing.Space300)
        ) {
            // 1. 画廊页头（56–60 dp）
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = 58.dp)
                    .padding(horizontal = horizontalPad, vertical = OotdSpacing.Space075),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier.weight(1f)
                ) {
                    Image(
                        painter = painterResource(id = R.drawable.mascot_bunny),
                        contentDescription = "衣序吉祥物",
                        modifier = Modifier
                            .size(28.dp)
                            .clip(CircleShape)
                            .border(0.8.dp, OotdHairlineStrong, CircleShape),
                        contentScale = ContentScale.Crop
                    )
                    Spacer(Modifier.width(OotdSpacing.Space100))
                    Text(
                        text = "衣序",
                        style = MaterialTheme.typography.headlineLarge,
                        color = OotdInk,
                        maxLines = 1
                    )
                    if (!isCompactWidth && fontScale < 1.35f) {
                        Spacer(Modifier.width(OotdSpacing.Space150))
                        Text(
                            text = "OOTD ATELIER",
                            style = MaterialTheme.typography.labelMedium,
                            letterSpacing = 2.sp,
                            color = OotdInkMuted,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                }

                LiquidGlassPillButton(
                    onClick = onEnterCaptureGuide,
                    tone = LiquidGlassTone.FROSTED,
                    minHeight = OotdTouchTarget.Min,
                    elevation = 6.dp,
                    contentPadding = PaddingValues(horizontal = OotdSpacing.Space150, vertical = OotdSpacing.Space100),
                    accessibilityLabel = "打开 3D 采集引导"
                ) {
                    OotdScanIcon(tint = OotdInk, modifier = Modifier.size(18.dp))
                    Text(
                        text = "3D 采集",
                        style = MaterialTheme.typography.labelLarge,
                        color = OotdInk,
                        maxLines = 1
                    )
                }
            }

            // 盲人模式开启时在首页顶部展示醒目超大语音穿搭台入口
            if (blindModeEnabled) {
                Surface(
                    shape = RoundedCornerShape(16.dp),
                    color = MaterialTheme.colorScheme.primary,
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = horizontalPad, vertical = 6.dp)
                        .clip(RoundedCornerShape(16.dp))
                        .clickable(onClick = onOpenBlindAssistant)
                        .semantics { contentDescription = "打开盲人语音穿搭台，收听当前穿搭、手感摸衣指南和一键语音配搭" }
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        OotdVoiceWaveIcon(tint = MaterialTheme.colorScheme.onPrimary, modifier = Modifier.size(26.dp))
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "盲人语音穿搭助手（点此进入）",
                                fontSize = 15.sp,
                                fontWeight = FontWeight.ExtraBold,
                                color = MaterialTheme.colorScheme.onPrimary
                            )
                            Text(
                                text = "听全身搭配 · 摸衣找衣指南 · 一键语音配搭",
                                fontSize = 12.sp,
                                color = MaterialTheme.colorScheme.onPrimary.copy(alpha = 0.85f)
                            )
                        }
                    }
                }
            }

            // 2. 封面区域（暖白自然过渡，无外层白卡）
            when {
                featured == null && assetsLoading -> {
                    HeroSkeletonPlaceholder(horizontalPad = horizontalPad)
                }

                featured == null -> {
                    HeroLoadFallback(
                        horizontalPad = horizontalPad,
                        syncError = syncError,
                        onRetry = onRetryLoad,
                        onEnterTryOn = onEnterTryOn
                    )
                }

                featured.coverKind == HeroCoverKind.EMPTY_WARDROBE -> {
                    HeroEmptyWardrobe(
                        horizontalPad = horizontalPad,
                        onOpenWardrobe = onOpenWardrobe,
                        onEnterTryOn = onEnterTryOn
                    )
                }

                else -> {
                    val launchFeatured: () -> Unit = {
                        val now = System.currentTimeMillis()
                        if (now - lastLaunchMs > 450L) {
                            lastLaunchMs = now
                            onLaunchTryOnWithConfig(
                                TryOnLaunchConfig(
                                    initialPersonId = featured.personId,
                                    initialGarmentIds = featured.garmentIds,
                                    initialScene = featured.scene,
                                    initialPreference = featured.preference,
                                    autoRecommend = false,
                                    openAiTab = false
                                )
                            )
                        }
                    }

                    HeroLookShowcase(
                        featured = featured,
                        customThumbMap = customThumbMap,
                        customMetaMap = customMetaMap,
                        stacked = stackedLayout,
                        horizontalPad = horizontalPad,
                        onLaunch = launchFeatured
                    )
                }
            }

            Spacer(Modifier.height(OotdSpacing.Space200))

            // 2.5 On-the-Rack 数字衣架展厅入口卡（70% 晴川蓝液态玻璃特色卡）
            LiquidGlassSurface(
                shape = RoundedCornerShape(OotdRadius.Medium),
                tone = LiquidGlassTone.SKY_TINT,
                elevation = 8.dp,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = horizontalPad)
                    .clip(RoundedCornerShape(OotdRadius.Medium))
                    .clickable(onClick = onOpenRackShowroom)
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = OotdSpacing.Space200, vertical = OotdSpacing.Space150),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(OotdSpacing.Space150),
                        modifier = Modifier.weight(1f)
                    ) {
                        Surface(
                            shape = RoundedCornerShape(OotdRadius.Small),
                            color = Color(0xFFEAF5FD),
                            border = BorderStroke(1.dp, Color(0xFF8CCCF4).copy(alpha = 0.7f)),
                            modifier = Modifier.size(42.dp)
                        ) {
                            Box(contentAlignment = Alignment.Center) {
                                Image(
                                    painter = painterResource(id = R.drawable.mascot_bunny),
                                    contentDescription = null,
                                    modifier = Modifier.size(34.dp).clip(RoundedCornerShape(8.dp)),
                                    contentScale = ContentScale.Crop
                                )
                            }
                        }
                        Column(verticalArrangement = Arrangement.spacedBy(OotdSpacing.Space025)) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(OotdSpacing.Space075)
                            ) {
                                Text(
                                    text = "数字衣架展厅",
                                    style = MaterialTheme.typography.titleSmall,
                                    fontWeight = FontWeight.Bold,
                                    color = OotdInk
                                )
                                Surface(
                                    shape = RoundedCornerShape(4.dp),
                                    color = Color(0xFF8CCCF4).copy(alpha = 0.28f)
                                ) {
                                    Text(
                                        text = "ON-THE-RACK",
                                        fontSize = 9.5.sp,
                                        fontWeight = FontWeight.Bold,
                                        letterSpacing = 1.sp,
                                        color = Color(0xFF172540),
                                        modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp)
                                    )
                                }
                            }
                            Text(
                                text = "拨开金属衣架 · 3D 正反翻面 · 羽化试色 · 支持 2D 挂衣",
                                style = MaterialTheme.typography.bodySmall,
                                color = OotdInkMuted,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                        }
                    }
                    LiquidGlassSurface(
                        shape = RoundedCornerShape(OotdRadius.Pill),
                        tone = LiquidGlassTone.FROSTED,
                        elevation = 3.dp
                    ) {
                        Text(
                            text = "进入 ›",
                            style = MaterialTheme.typography.labelLarge,
                            fontWeight = FontWeight.SemiBold,
                            color = OotdAccentIndigo,
                            modifier = Modifier.padding(horizontal = OotdSpacing.Space150, vertical = OotdSpacing.Space075)
                        )
                    }
                }
            }

            Spacer(Modifier.height(20.dp))

            // 3. 换个场合
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = horizontalPad),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = "换个场合",
                        style = MaterialTheme.typography.titleLarge,
                        color = OotdInk
                    )
                    Row(
                        modifier = Modifier
                            .clip(RoundedCornerShape(8.dp))
                            .clickable(onClick = onOpenLookbook)
                            .heightIn(min = 40.dp)
                            .padding(horizontal = 6.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = "全部搭配 ›",
                            style = MaterialTheme.typography.labelLarge,
                            color = OotdInkMuted
                        )
                    }
                }

                if (occasions.isEmpty()) {
                    Text(
                        text = "同步完整衣橱后即可按场合一键试穿整套搭配。",
                        style = MaterialTheme.typography.bodySmall,
                        color = OotdInkMuted
                    )
                } else if (stackedLayout) {
                    occasions.forEachIndexed { idx, occ ->
                        OccasionMinimalRow(
                            occasion = occ,
                            onClick = {
                                onLaunchTryOnWithConfig(
                                    TryOnLaunchConfig(
                                        initialPersonId = activeAssets?.personId,
                                        initialScene = occ.preset.scene,
                                        initialPreference = occ.preset.preference,
                                        autoRecommend = false,
                                        initialGarmentIds = occ.preset.garmentIds,
                                        openAiTab = false
                                    )
                                )
                            }
                        )
                        if (idx < occasions.lastIndex) {
                            HorizontalDivider(thickness = 0.8.dp, color = OotdHairline)
                        }
                    }
                } else {
                    val cols = if (layoutMetrics.wardrobeColumns >= 4) 4 else 2
                    val rows = occasions.chunked(cols)
                    rows.forEachIndexed { rowIdx, pair ->
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(OotdSpacing.Space200)
                        ) {
                            pair.forEach { occ ->
                                OccasionMinimalRow(
                                    occasion = occ,
                                    onClick = {
                                        onLaunchTryOnWithConfig(
                                            TryOnLaunchConfig(
                                                initialPersonId = activeAssets?.personId,
                                                initialScene = occ.preset.scene,
                                                initialPreference = occ.preset.preference,
                                                autoRecommend = false,
                                                initialGarmentIds = occ.preset.garmentIds,
                                                openAiTab = false
                                            )
                                        )
                                    },
                                    modifier = Modifier.weight(1f)
                                )
                            }
                            repeat(cols - pair.size) {
                                Spacer(Modifier.weight(1f))
                            }
                        }
                        if (rowIdx < rows.lastIndex) {
                            HorizontalDivider(thickness = 0.8.dp, color = OotdHairline)
                        }
                    }
                }
            }

            Spacer(Modifier.height(14.dp))
            HorizontalDivider(
                modifier = Modifier.padding(horizontal = horizontalPad),
                thickness = 0.8.dp,
                color = OotdHairline
            )

            // 4. 三步学会试穿（原地展开）
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = horizontalPad)
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = 52.dp)
                        .clickable { guideExpanded = !guideExpanded },
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        OotdGuideBookIcon(tint = OotdInkMuted, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(8.dp))
                        Text(
                            text = "三步学会试穿",
                            style = MaterialTheme.typography.titleSmall,
                            color = OotdInk
                        )
                    }
                    OotdChevronIcon(
                        tint = OotdInkMuted,
                        pointDown = !guideExpanded,
                        modifier = Modifier.size(15.dp)
                    )
                }

                AnimatedVisibility(visible = guideExpanded) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(top = 4.dp, bottom = 10.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        GuideStepRow(
                            index = 1,
                            title = "选择场合与偏好",
                            detail = "选上班或休闲，再挑喜欢的配色。"
                        )
                        GuideStepRow(
                            index = 2,
                            title = "查看推荐并换衣",
                            detail = "试一整套，也可以只换一件。"
                        )
                        GuideStepRow(
                            index = 3,
                            title = "拖动查看正侧背",
                            detail = "双指放大看细节，满意后收藏。"
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun HeroLookShowcase(
    featured: FeaturedLookUi,
    customThumbMap: Map<String, String>,
    customMetaMap: Map<String, GarmentVisualMeta>,
    stacked: Boolean,
    horizontalPad: androidx.compose.ui.unit.Dp,
    onLaunch: () -> Unit
) {
    val talkBackDesc = "${featured.title}，${featured.subtitle}，3D 试穿这套"
    val backdropBrush = Brush.verticalGradient(
        colors = listOf(OotdAlabaster, OotdStudioColors.GalleryBottom.copy(alpha = 0.72f))
    )

    Box(
        modifier = Modifier
            .fillMaxWidth()
            .background(backdropBrush)
            .clickable(role = Role.Button, onClick = onLaunch)
            .semantics(mergeDescendants = true) { contentDescription = talkBackDesc }
    ) {
        if (stacked) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = horizontalPad, vertical = 14.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                HeroVisualMedia(
                    featured = featured,
                    customThumbMap = customThumbMap,
                    customMetaMap = customMetaMap,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(250.dp)
                )
                HeroTextAndAction(
                    featured = featured,
                    customThumbMap = customThumbMap,
                    customMetaMap = customMetaMap
                )
            }
        } else {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(408.dp)
                    .padding(start = horizontalPad, end = 6.dp, top = 8.dp, bottom = 14.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                HeroTextAndAction(
                    featured = featured,
                    customThumbMap = customThumbMap,
                    customMetaMap = customMetaMap,
                    modifier = Modifier
                        .weight(0.45f)
                        .padding(end = 6.dp)
                )
                HeroVisualMedia(
                    featured = featured,
                    customThumbMap = customThumbMap,
                    customMetaMap = customMetaMap,
                    modifier = Modifier
                        .weight(0.55f)
                        .fillMaxHeight()
                )
            }
        }
    }
}

@Composable
private fun HeroTextAndAction(
    featured: FeaturedLookUi,
    customThumbMap: Map<String, String>,
    customMetaMap: Map<String, GarmentVisualMeta>,
    modifier: Modifier = Modifier
) {
    Column(
        modifier = modifier,
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        if (featured.eyebrow != null) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(
                    modifier = Modifier
                        .width(18.dp)
                        .height(1.8.dp)
                        .background(OotdAccentIndigo)
                )
                Spacer(Modifier.width(7.dp))
                Text(
                    text = featured.eyebrow,
                    style = MaterialTheme.typography.labelLarge,
                    color = OotdAccentIndigo
                )
            }
        }

        Text(
            text = featured.title,
            fontFamily = FontFamily.Serif,
            fontWeight = FontWeight.SemiBold,
            fontSize = 29.sp,
            lineHeight = 35.sp,
            color = OotdInk,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis
        )

        Text(
            text = featured.subtitle,
            style = MaterialTheme.typography.bodySmall,
            color = OotdInkMuted,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis
        )

        if (featured.items.isNotEmpty()) {
            Row(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                featured.items.take(2).forEach { g ->
                    val meta = GarmentUiCatalog.resolveVisualMeta(g, customMetaMap, featured.catalogVersion)
                    GarmentThumbnailWell(
                        assetId = g.assetId,
                        meta = meta,
                        customThumbPath = customThumbMap[g.assetId],
                        catalogVersion = featured.catalogVersion,
                        garmentLabel = g.label,
                        imagePadding = 5.dp,
                        modifier = Modifier
                            .size(58.dp)
                            .clip(RoundedCornerShape(10.dp))
                    )
                }
                if (featured.items.size > 2) {
                    Surface(
                        color = OotdPaper.copy(alpha = 0.85f),
                        shape = RoundedCornerShape(10.dp),
                        border = BorderStroke(1.dp, OotdHairline)
                    ) {
                        Text(
                            text = "+${featured.items.size - 2}",
                            style = MaterialTheme.typography.labelMedium,
                            color = OotdInkMuted,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 6.dp)
                        )
                    }
                }
            }
        }

        Spacer(Modifier.height(4.dp))

        // 主按钮外观（70% 深曜石液态玻璃胶囊；语义与整块封面合并，防止 TalkBack 重复朗读）
        LiquidGlassSurface(
            tone = LiquidGlassTone.OBSIDIAN_CTA,
            shape = RoundedCornerShape(OotdRadius.Pill),
            elevation = 10.dp,
            contentAlignment = Alignment.Center,
            modifier = Modifier
                .heightIn(min = OotdTouchTarget.Min)
                .clearAndSetSemantics { }
        ) {
            Row(
                modifier = Modifier.padding(horizontal = OotdSpacing.Space250, vertical = OotdSpacing.Space150),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "3D 试穿这套",
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = FontWeight.SemiBold,
                    color = Color.White,
                    maxLines = 1
                )
                Spacer(Modifier.width(OotdSpacing.Space100))
                Text(
                    text = "→",
                    color = Color.White,
                    fontSize = 15.sp,
                    fontWeight = FontWeight.Medium
                )
            }
        }
    }
}

@Composable
private fun HeroVisualMedia(
    featured: FeaturedLookUi,
    customThumbMap: Map<String, String>,
    customMetaMap: Map<String, GarmentVisualMeta>,
    modifier: Modifier = Modifier
) {
    Box(
        modifier = modifier,
        contentAlignment = Alignment.BottomCenter
    ) {
        if (featured.coverKind == HeroCoverKind.V5_PERSON001_DARK_CARGO) {
            Image(
                painter = painterResource(id = R.drawable.hero_v5_person001_dark_cargo),
                contentDescription = null,
                contentScale = ContentScale.Fit,
                alignment = Alignment.BottomCenter,
                modifier = Modifier.fillMaxSize()
            )
        } else {
            // 非 V5 默认搭配时，使用真实单品主次陈列（不复用错人脸或虚构造型图）
            val mainItem = featured.items.firstOrNull { it.slot == LayeredOutfitState.SLOT_OUTERWEAR }
                ?: featured.items.firstOrNull()
            val sideItem = featured.items.firstOrNull { it.assetId != mainItem?.assetId }
            Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                if (sideItem != null) {
                    val sideMeta = GarmentUiCatalog.resolveVisualMeta(sideItem, customMetaMap, featured.catalogVersion)
                    GarmentThumbnailWell(
                        assetId = sideItem.assetId,
                        meta = sideMeta,
                        customThumbPath = customThumbMap[sideItem.assetId],
                        catalogVersion = featured.catalogVersion,
                        garmentLabel = sideItem.label,
                        imagePadding = 8.dp,
                        modifier = Modifier
                            .align(Alignment.BottomStart)
                            .padding(start = 8.dp, bottom = 12.dp)
                            .size(width = 112.dp, height = 140.dp)
                            .clip(RoundedCornerShape(14.dp))
                    )
                }
                if (mainItem != null) {
                    val mainMeta = GarmentUiCatalog.resolveVisualMeta(mainItem, customMetaMap, featured.catalogVersion)
                    GarmentThumbnailWell(
                        assetId = mainItem.assetId,
                        meta = mainMeta,
                        customThumbPath = customThumbMap[mainItem.assetId],
                        catalogVersion = featured.catalogVersion,
                        garmentLabel = mainItem.label,
                        imagePadding = 10.dp,
                        modifier = Modifier
                            .align(Alignment.TopEnd)
                            .padding(end = 6.dp, top = 12.dp)
                            .size(width = 152.dp, height = 216.dp)
                            .clip(RoundedCornerShape(16.dp))
                    )
                }
            }
        }
    }
}

@Composable
private fun HeroSkeletonPlaceholder(horizontalPad: androidx.compose.ui.unit.Dp) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .height(400.dp)
            .padding(horizontal = horizontalPad, vertical = 20.dp),
        horizontalArrangement = Arrangement.spacedBy(16.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Column(modifier = Modifier.weight(0.45f), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Box(Modifier.width(72.dp).height(14.dp).clip(RoundedCornerShape(6.dp)).background(OotdLinen))
            Box(Modifier.width(120.dp).height(34.dp).clip(RoundedCornerShape(8.dp)).background(OotdLinen))
            Box(Modifier.width(140.dp).height(14.dp).clip(RoundedCornerShape(6.dp)).background(OotdLinen))
            Box(Modifier.width(138.dp).height(48.dp).clip(RoundedCornerShape(11.dp)).background(OotdLinen))
        }
        Box(
            modifier = Modifier
                .weight(0.55f)
                .fillMaxHeight()
                .clip(RoundedCornerShape(16.dp))
                .background(OotdLinen)
        )
    }
}

@Composable
private fun HeroLoadFallback(
    horizontalPad: androidx.compose.ui.unit.Dp,
    syncError: String?,
    onRetry: () -> Unit,
    onEnterTryOn: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = horizontalPad, vertical = 24.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Text("今日搭配暂未就绪", style = MaterialTheme.typography.titleLarge, color = OotdInk)
        Text(
            text = syncError ?: "请检查网络或打开试衣间加载本地模特",
            style = MaterialTheme.typography.bodySmall,
            color = OotdInkMuted
        )
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Button(
                onClick = onRetry,
                shape = RoundedCornerShape(10.dp),
                colors = ButtonDefaults.buttonColors(containerColor = OotdInk, contentColor = Color.White),
                modifier = Modifier.heightIn(min = 48.dp)
            ) { Text("重新加载") }
            OutlinedButton(
                onClick = onEnterTryOn,
                shape = RoundedCornerShape(10.dp),
                border = BorderStroke(1.dp, OotdHairlineStrong),
                modifier = Modifier.heightIn(min = 48.dp)
            ) { Text("打开试衣间", color = OotdInk) }
        }
    }
}

@Composable
private fun HeroEmptyWardrobe(
    horizontalPad: androidx.compose.ui.unit.Dp,
    onOpenWardrobe: () -> Unit,
    onEnterTryOn: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = horizontalPad, vertical = 24.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Text("衣橱还没有收录成衣", style = MaterialTheme.typography.titleLarge, color = OotdInk)
        Text("添加或同步个人服装后，即可在这里预览整套穿搭效果。", style = MaterialTheme.typography.bodySmall, color = OotdInkMuted)
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Button(
                onClick = onOpenWardrobe,
                shape = RoundedCornerShape(10.dp),
                colors = ButtonDefaults.buttonColors(containerColor = OotdInk, contentColor = Color.White),
                modifier = Modifier.heightIn(min = 48.dp)
            ) { Text("去衣橱添加衣物") }
            OutlinedButton(
                onClick = onEnterTryOn,
                shape = RoundedCornerShape(10.dp),
                border = BorderStroke(1.dp, OotdHairlineStrong),
                modifier = Modifier.heightIn(min = 48.dp)
            ) { Text("打开试衣间", color = OotdInk) }
        }
    }
}

@Composable
private fun OccasionMinimalRow(
    occasion: ResolvedOccasionUi,
    onClick: () -> Unit,
    modifier: Modifier = Modifier
) {
    Row(
        modifier = modifier
            .clip(RoundedCornerShape(10.dp))
            .clickable(onClick = onClick)
            .heightIn(min = 64.dp)
            .padding(vertical = 8.dp, horizontal = 2.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Box(modifier = Modifier.width(34.dp).height(34.dp)) {
            Box(
                modifier = Modifier
                    .size(width = 21.dp, height = 27.dp)
                    .align(Alignment.TopStart)
                    .clip(RoundedCornerShape(4.dp))
                    .background(Color(occasion.primarySwatchArgb))
                    .border(0.6.dp, OotdHairlineStrong, RoundedCornerShape(4.dp))
            )
            Box(
                modifier = Modifier
                    .size(width = 21.dp, height = 27.dp)
                    .align(Alignment.BottomEnd)
                    .offset(x = (-1).dp, y = (-1).dp)
                    .clip(RoundedCornerShape(4.dp))
                    .background(Color(occasion.secondarySwatchArgb))
                    .border(0.8.dp, OotdPaper, RoundedCornerShape(4.dp))
            )
        }
        Spacer(Modifier.width(10.dp))
        Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(
                text = occasion.title,
                style = MaterialTheme.typography.titleSmall,
                color = OotdInk,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )
            Text(
                text = occasion.subtitle,
                style = MaterialTheme.typography.bodySmall,
                color = OotdInkMuted,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )
        }
    }
}

@Composable
private fun GuideStepRow(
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

private fun previewDemoAssets(): ActiveAssets = ActiveAssets(
    sourceLabel = "Preview",
    personId = "person-001",
    catalogVersion = HomeFeaturedLookResolver.V5_FINAL_CATALOG_VERSION,
    poseId = "standing-001",
    personPath = null,
    garments = listOf(
        GarmentOption("top-001", "炭黑高密短袖 T 恤", "", slot = LayeredOutfitState.SLOT_INNER_TOP, layer = 1),
        GarmentOption("top-002", "浅灰白印花短袖", "", slot = LayeredOutfitState.SLOT_INNER_TOP, layer = 1),
        GarmentOption("bottom-001", "米白直筒工装裤", "", slot = LayeredOutfitState.SLOT_BOTTOM, layer = 1),
        GarmentOption("bottom-002", "深蓝直筒牛仔裤", "", slot = LayeredOutfitState.SLOT_BOTTOM, layer = 1),
        GarmentOption("outer-001", "2DGS 实拍藏青连帽卫衣", "", slot = LayeredOutfitState.SLOT_OUTERWEAR, layer = 2, coversSlots = listOf("inner_top")),
        GarmentOption("outer-002", "深灰立领拉链夹克", "", slot = LayeredOutfitState.SLOT_OUTERWEAR, layer = 2, coversSlots = listOf("inner_top"))
    )
)

@Preview(showBackground = true, name = "正常字号", widthDp = 390, heightDp = 844)
@Composable
fun HomeScreenPreview() {
    AndroidTheme {
        HomeScreen(activeAssets = previewDemoAssets(), assetsLoading = false, savedLookCount = 3)
    }
}

@Preview(showBackground = true, name = "大字号", fontScale = 2f, widthDp = 390, heightDp = 640)
@Composable
fun HomeScreenLargeFontPreview() {
    AndroidTheme {
        HomeScreen(activeAssets = previewDemoAssets(), assetsLoading = false, savedLookCount = 3)
    }
}
