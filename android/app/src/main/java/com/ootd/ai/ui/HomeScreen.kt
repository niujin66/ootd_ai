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
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.R
import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.ui.components.GarmentThumbnailWell
import com.ootd.ai.ui.components.IvoryLeatherSurface
import com.ootd.ai.ui.components.LiquidGlassCircleButton
import com.ootd.ai.ui.components.LiquidGlassSurface
import com.ootd.ai.ui.components.LiquidGlassTone
import com.ootd.ai.ui.components.NordicEditorialHeader
import com.ootd.ai.ui.components.NordicGalleryStageBackdrop
import com.ootd.ai.ui.components.NordicLightOakRail
import com.ootd.ai.ui.components.NordicOakHangerWell
import com.ootd.ai.ui.components.NordicStageVariant
import com.ootd.ai.ui.components.OotdChevronIcon
import com.ootd.ai.ui.components.OotdGuideBookIcon
import com.ootd.ai.ui.components.OotdScanIcon
import com.ootd.ai.ui.components.OotdVoiceWaveIcon
import com.ootd.ai.ui.theme.AndroidTheme
import com.ootd.ai.ui.theme.LocalOotdBottomDockInset
import com.ootd.ai.ui.theme.LocalOotdHighContrast
import com.ootd.ai.ui.theme.LocalOotdLayoutMetrics
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdAlabaster
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdLinen
import com.ootd.ai.ui.theme.OotdNavy
import com.ootd.ai.ui.theme.OotdOnInk
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdTouchTarget

/**
 * 「衣序」V2 灵感首页（浅暖白 × 北欧原木画廊风，严格对齐概念图 01）：
 * 1. 浅白极简衬线页头：`OOTD` / `ATELIER •` + 右上悬浮轻雾玻璃扫描入口；
 * 2. 高屏占比大理石 × 淡黄折页 × 浅橡木圆台 3D 展示台（左上 `LOOK 01` + 深牛仔蓝 `3D TRY-ON`，右下轻雾玻璃 `360° · S/M/L`）；
 * 3. 紧接原木衣杆与纯白 `ON-THE-RACK` 数字衣架展厅预览卡；
 * 4. 完整保留既有「换个场合」切换、「三步学会试穿」引导与盲人语音穿搭助手快捷入口。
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
            .background(OotdAlabaster)
    ) {
        val layoutMetrics = LocalOotdLayoutMetrics.current
        val bottomDockInset = LocalOotdBottomDockInset.current
        val fontScale = LocalDensity.current.fontScale
        val isCompactWidth = maxWidth < 340.dp
        val isLargeFont = fontScale >= 1.45f
        val stackedLayout = isCompactWidth || isLargeFont
        val horizontalPad = layoutMetrics.screenMargin

        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(scrollState)
                .padding(bottom = bottomDockInset + OotdSpacing.Space300)
        ) {
            // 1. 浅白极简衬线页头（OOTD / ATELIER • + 扫描入口）
            NordicEditorialHeader(
                englishTitle = "OOTD",
                subtitle = "ATELIER",
                showPeachDot = true,
                modifier = Modifier.padding(
                    start = horizontalPad,
                    end = horizontalPad,
                    top = OotdSpacing.Space150,
                    bottom = OotdSpacing.Space100
                ),
                trailing = {
                    LiquidGlassCircleButton(
                        onClick = onEnterCaptureGuide,
                        tone = LiquidGlassTone.CLEAR,
                        size = OotdTouchTarget.Min,
                        elevation = 6.dp,
                        accessibilityLabel = "打开 3D 采集引导"
                    ) {
                        OotdScanIcon(tint = OotdInk, modifier = Modifier.size(20.dp))
                    }
                }
            )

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

            // 2. 高屏占比北欧画廊 3D 展示台（白色大理石 + 淡黄折页 + 浅橡木圆台 + 雾蓝 360° 弧线）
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

                    NordicHeroGalleryStage(
                        featured = featured,
                        customThumbMap = customThumbMap,
                        customMetaMap = customMetaMap,
                        isLargeFont = isLargeFont,
                        onLaunch = launchFeatured
                    )
                }
            }

            Spacer(Modifier.height(OotdSpacing.Space150))

            // 3. ON-THE-RACK 原木衣杆预览 + 纯白入口卡（复刻概念图 01 下半部分）
            HomeOnTheRackPreviewSection(
                assets = activeAssets,
                customThumbMap = customThumbMap,
                customMetaMap = customMetaMap,
                horizontalPad = horizontalPad,
                onOpenRackShowroom = onOpenRackShowroom
            )

            Spacer(Modifier.height(OotdSpacing.Space250))

            // 4. 换个场合（保留原有场合快速试穿网格）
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
                            color = OotdAccentIndigo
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

            // 5. 三步学会试穿（保留 #27 全部引导文案与可达性）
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
                        GuideStepRow(1, "选择场合与偏好", "选上班或休闲，再挑喜欢的配色。")
                        GuideStepRow(2, "查看推荐并换衣", "试一整套，也可以只换一件。")
                        GuideStepRow(3, "拖动查看正侧背", "双指放大看细节，满意后收藏。")
                    }
                }
            }
        }
    }
}

/**
 * 概念图 01 核心舞台：满宽白色大理石 + 右侧淡黄折页 + 浅橡木圆台 + 模特立于台面 + 左上 LOOK 01 / 3D TRY-ON + 右下轻雾玻璃 360° · S/M/L。
 */
@Composable
private fun NordicHeroGalleryStage(
    featured: FeaturedLookUi,
    customThumbMap: Map<String, String>,
    customMetaMap: Map<String, GarmentVisualMeta>,
    isLargeFont: Boolean,
    onLaunch: () -> Unit
) {
    val highContrast = LocalOotdHighContrast.current
    val talkBackDesc = "LOOK 01，${featured.title}，${featured.subtitle}，进入 3D 试穿"
    val stageHeight = if (isLargeFont) 420.dp else 460.dp

    Box(
        modifier = Modifier
            .fillMaxWidth()
            .height(stageHeight)
            .clickable(role = Role.Button, onClick = onLaunch)
            .semantics(mergeDescendants = true) { contentDescription = talkBackDesc }
    ) {
        // 1. 白色大理石 × 淡黄手风琴折页 × 浅橡木圆台 × 雾蓝 360° 弧线
        NordicGalleryStageBackdrop(
            variant = NordicStageVariant.GALLERY_STAGE,
            show2dOakTurntable = true,
            showContactShadow = true,
            showRotationArc = true,
            turntableCenterYFraction = 0.845f,
            modifier = Modifier.fillMaxSize()
        )

        // 2. 模特或单品主次视觉立于浅橡木圆台中心（四周留足深邃画廊留白，绝不逼仄遮字）
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(top = 56.dp, bottom = 68.dp),
            contentAlignment = Alignment.BottomCenter
        ) {
            if (featured.coverKind == HeroCoverKind.V5_PERSON001_DARK_CARGO) {
                Image(
                    painter = painterResource(id = R.drawable.hero_v5_person001_dark_cargo),
                    contentDescription = null,
                    contentScale = ContentScale.Fit,
                    alignment = Alignment.BottomCenter,
                    modifier = Modifier.fillMaxHeight(0.84f)
                )
            } else {
                val mainItem = featured.items.firstOrNull { it.slot == LayeredOutfitState.SLOT_OUTERWEAR }
                    ?: featured.items.firstOrNull()
                val sideItem = featured.items.firstOrNull { it.assetId != mainItem?.assetId }
                Row(
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                    verticalAlignment = Alignment.Bottom,
                    modifier = Modifier.padding(horizontal = 24.dp)
                ) {
                    if (mainItem != null) {
                        val mainMeta = GarmentUiCatalog.resolveVisualMeta(mainItem, customMetaMap, featured.catalogVersion)
                        GarmentThumbnailWell(
                            assetId = mainItem.assetId,
                            meta = mainMeta,
                            customThumbPath = customThumbMap[mainItem.assetId],
                            catalogVersion = featured.catalogVersion,
                            garmentLabel = mainItem.label,
                            wellColor = Color.Transparent,
                            imagePadding = 6.dp,
                            modifier = Modifier.size(width = 160.dp, height = 240.dp)
                        )
                    }
                    if (sideItem != null) {
                        val sideMeta = GarmentUiCatalog.resolveVisualMeta(sideItem, customMetaMap, featured.catalogVersion)
                        GarmentThumbnailWell(
                            assetId = sideItem.assetId,
                            meta = sideMeta,
                            customThumbPath = customThumbMap[sideItem.assetId],
                            catalogVersion = featured.catalogVersion,
                            garmentLabel = sideItem.label,
                            wellColor = Color.Transparent,
                            imagePadding = 6.dp,
                            modifier = Modifier.size(width = 112.dp, height = 168.dp)
                        )
                    }
                }
            }
        }

        // 3. 左上角：LOOK 01 微标签 + 深牛仔蓝「3D TRY-ON」主行动胶囊
        Column(
            modifier = Modifier
                .align(Alignment.TopStart)
                .padding(start = 18.dp, top = 18.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Text(
                text = "LOOK 01",
                style = MaterialTheme.typography.labelLarge,
                letterSpacing = 1.6.sp,
                color = if (highContrast) OotdInk else Color(0xFF2B3440)
            )
            Surface(
                color = OotdAccentIndigo,
                shape = RoundedCornerShape(OotdRadius.Pill),
                shadowElevation = if (highContrast) 0.dp else 4.dp,
                border = if (highContrast) BorderStroke(1.5.dp, OotdHairlineStrong) else null
            ) {
                Text(
                    text = "3D TRY-ON",
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = FontWeight.SemiBold,
                    letterSpacing = 0.8.sp,
                    color = OotdOnInk,
                    modifier = Modifier.padding(horizontal = 16.dp, vertical = 9.dp)
                )
            }
        }

        // 4. 右下角：轻雾化高通透液态玻璃「360° · S/M/L」悬浮胶囊
        LiquidGlassSurface(
            tone = LiquidGlassTone.CLEAR,
            elevation = 6.dp,
            contentAlignment = Alignment.Center,
            modifier = Modifier
                .align(Alignment.BottomEnd)
                .padding(end = 16.dp, bottom = 92.dp)
        ) {
            Text(
                text = "360° · S/M/L",
                style = MaterialTheme.typography.labelMedium,
                fontWeight = FontWeight.SemiBold,
                letterSpacing = 0.6.sp,
                color = OotdInk,
                modifier = Modifier.padding(horizontal = 14.dp, vertical = 8.dp)
            )
        }
    }
}

/**
 * 概念图 01 下半部分：浅橡木水平衣杆 + 纯白圆角 ON-THE-RACK 挂衣预览卡（点击直达数字衣架展厅）。
 */
@Composable
private fun HomeOnTheRackPreviewSection(
    assets: ActiveAssets?,
    customThumbMap: Map<String, String>,
    customMetaMap: Map<String, GarmentVisualMeta>,
    horizontalPad: Dp,
    onOpenRackShowroom: () -> Unit
) {
    val previewGarments = remember(assets) {
        assets?.garments?.take(3).orEmpty()
    }
    val catalogVersion = assets?.catalogVersion.orEmpty()

    Column(
        modifier = Modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        // 满宽浅橡木展示衣杆
        NordicLightOakRail(
            barHeight = 9.dp,
            showShadow = true,
            modifier = Modifier.fillMaxWidth()
        )

        IvoryLeatherSurface(
            cornerRadius = 24.dp,
            pipingInset = 4.5.dp,
            elevation = 8.dp,
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = horizontalPad)
                .clip(RoundedCornerShape(24.dp))
                .clickable(onClick = onOpenRackShowroom)
                .semantics { contentDescription = "进入 ON-THE-RACK 数字衣架展厅" }
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 18.dp, vertical = 16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        Text(
                            text = "ON-THE-RACK",
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.Bold,
                            letterSpacing = 1.2.sp,
                            color = OotdInk
                        )
                        Text(
                            text = "数字衣架展厅 · 拨开原木衣架与 3D 翻面试色",
                            style = MaterialTheme.typography.bodySmall,
                            color = OotdInkMuted,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                    Text(
                        text = "进入 ›",
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = FontWeight.SemiBold,
                        color = OotdAccentIndigo
                    )
                }

                if (previewGarments.isNotEmpty()) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        previewGarments.forEach { g ->
                            val meta = GarmentUiCatalog.resolveVisualMeta(g, customMetaMap, catalogVersion)
                            NordicOakHangerWell(
                                assetId = g.assetId,
                                meta = meta,
                                customThumbPath = customThumbMap[g.assetId],
                                catalogVersion = catalogVersion,
                                garmentLabel = g.label,
                                show3dBadge = false,
                                showTopRail = true,
                                modifier = Modifier
                                    .weight(1f)
                                    .aspectRatio(0.92f)
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun HeroSkeletonPlaceholder(horizontalPad: Dp) {
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .height(420.dp)
            .padding(horizontal = horizontalPad, vertical = 12.dp)
            .clip(RoundedCornerShape(20.dp))
            .background(OotdLinen)
    )
}

@Composable
private fun HeroLoadFallback(
    horizontalPad: Dp,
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
                shape = RoundedCornerShape(OotdRadius.Pill),
                colors = ButtonDefaults.buttonColors(containerColor = OotdNavy, contentColor = OotdOnInk),
                modifier = Modifier.heightIn(min = 48.dp)
            ) { Text("重新加载") }
            OutlinedButton(
                onClick = onEnterTryOn,
                shape = RoundedCornerShape(OotdRadius.Pill),
                border = BorderStroke(1.dp, OotdHairlineStrong),
                modifier = Modifier.heightIn(min = 48.dp)
            ) { Text("打开试衣间", color = OotdInk) }
        }
    }
}

@Composable
private fun HeroEmptyWardrobe(
    horizontalPad: Dp,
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
                shape = RoundedCornerShape(OotdRadius.Pill),
                colors = ButtonDefaults.buttonColors(containerColor = OotdNavy, contentColor = OotdOnInk),
                modifier = Modifier.heightIn(min = 48.dp)
            ) { Text("去衣橱添加衣物") }
            OutlinedButton(
                onClick = onEnterTryOn,
                shape = RoundedCornerShape(OotdRadius.Pill),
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
                .background(OotdNavy),
            contentAlignment = Alignment.Center
        ) {
            Text(
                text = index.toString(),
                style = MaterialTheme.typography.labelSmall,
                color = OotdOnInk,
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
