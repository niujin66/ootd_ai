package com.ootd.ai.ui.components

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.grid.rememberLazyGridState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.boundsInWindow
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.data.GlbByteWarmupCache
import com.ootd.ai.data.RackBitmapLoader
import com.ootd.ai.ui.spatial.FloatingRectPx
import com.ootd.ai.ui.theme.LocalOotdHighContrast
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdAccentIndigoSoft
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdJade
import com.ootd.ai.ui.theme.OotdLinen
import com.ootd.ai.ui.theme.OotdOakMid
import com.ootd.ai.ui.theme.OotdOnInk
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdRose
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdTouchTarget

/**
 * 「逛新衣」网购双列商品宫格流：
 * - 自动预热当前滚入视口的 4–6 件可见成衣 `.glb` 原始字节流（不提前占 GPU 显存）；
 * - 每张卡片监听 `awaitFirstDown` 按下抢跑解码 3D 模型；若首次未缓存大 `.glb` 尚未就绪，卡片轻压 `0.97×` 并沿边扫光蓄力；
 * - 真正弹出后原位转为极简空槽「查看中」。
 */
@Composable
fun ShopECommerceGrid(
    items: List<SpatialRackItem>,
    favoriteProductIds: Set<String>,
    hungToRackAssetIds: Set<String>,
    detachedItemId: String?,
    preparingItemId: String? = null,
    catalogVersion: String,
    stageRootOffset: Offset,
    isDarkStage: Boolean,
    topPadding: Dp,
    bottomPadding: Dp,
    horizontalPadding: Dp,
    resolveGlbPath: (SpatialRackItem) -> String? = { null },
    onPressPreload: (SpatialRackItem) -> Unit = {},
    onTapProductCard: (item: SpatialRackItem, originRectInStage: FloatingRectPx) -> Unit,
    onToggleFavorite: (SpatialRackItem) -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val highContrast = LocalOotdHighContrast.current
    val ink = if (highContrast) MaterialTheme.colorScheme.onSurface else if (isDarkStage) Color(0xFFF4F2EE) else OotdInk
    val muted = if (highContrast) MaterialTheme.colorScheme.onSurfaceVariant else if (isDarkStage) Color(0xFFB8C0CC) else OotdInkMuted
    val gridState = rememberLazyGridState()

    // 视口可见 4–6 件商品后台预读 .glb 原始字节流（轻量 LRU，不占 GPU 纹理显存）
    val visibleGlbPaths by remember(items) {
        derivedStateOf {
            val visibleIndices = gridState.layoutInfo.visibleItemsInfo.map { it.index }
            val pick = if (visibleIndices.isEmpty()) items.take(6) else visibleIndices.mapNotNull { items.getOrNull(it) }.take(6)
            pick.mapNotNull { resolveGlbPath(it) }
        }
    }
    LaunchedEffect(visibleGlbPaths) {
        if (visibleGlbPaths.isNotEmpty()) {
            GlbByteWarmupCache.warmPaths(context, visibleGlbPaths)
        }
    }

    if (items.isEmpty()) {
        Box(
            modifier = modifier
                .fillMaxSize()
                .padding(top = topPadding, bottom = bottomPadding, start = horizontalPadding, end = horizontalPadding),
            contentAlignment = Alignment.Center
        ) {
            Surface(
                shape = RoundedCornerShape(20.dp),
                color = if (highContrast) MaterialTheme.colorScheme.surface else OotdPaper.copy(alpha = 0.90f),
                border = BorderStroke(1.dp, if (highContrast) MaterialTheme.colorScheme.outline else OotdHairline)
            ) {
                Text(
                    text = "没有找到符合条件的衣服，换个分类或关键词试试",
                    style = MaterialTheme.typography.bodySmall,
                    color = muted,
                    modifier = Modifier.padding(horizontal = 20.dp, vertical = 16.dp)
                )
            }
        }
        return
    }

    LazyVerticalGrid(
        state = gridState,
        columns = GridCells.Fixed(2),
        contentPadding = PaddingValues(
            start = horizontalPadding,
            end = horizontalPadding,
            top = topPadding,
            bottom = bottomPadding
        ),
        horizontalArrangement = Arrangement.spacedBy(OotdSpacing.GridGutter),
        verticalArrangement = Arrangement.spacedBy(OotdSpacing.GridGutter),
        modifier = modifier.fillMaxSize()
    ) {
        items(items, key = { it.id }) { item ->
            val isFavorite = item.storeProduct?.productId?.let { favoriteProductIds.contains(it) } == true
            val isHungOnRack = hungToRackAssetIds.contains(item.assetId)
            val isDetached = detachedItemId == item.id
            val isPreparing = preparingItemId == item.id
            ShopWaterfallProductCard(
                item = item,
                isFavorite = isFavorite,
                isHungOnRack = isHungOnRack,
                isDetached = isDetached,
                isPreparing = isPreparing,
                catalogVersion = catalogVersion,
                stageRootOffset = stageRootOffset,
                isDarkStage = isDarkStage,
                ink = ink,
                muted = muted,
                onPressPreload = { onPressPreload(item) },
                onTapCard = { rect -> onTapProductCard(item, rect) },
                onToggleFavorite = { onToggleFavorite(item) }
            )
        }
    }
}

@Composable
private fun ShopWaterfallProductCard(
    item: SpatialRackItem,
    isFavorite: Boolean,
    isHungOnRack: Boolean,
    isDetached: Boolean,
    isPreparing: Boolean,
    catalogVersion: String,
    stageRootOffset: Offset,
    isDarkStage: Boolean,
    ink: Color,
    muted: Color,
    onPressPreload: () -> Unit,
    onTapCard: (FloatingRectPx) -> Unit,
    onToggleFavorite: () -> Unit
) {
    val context = LocalContext.current
    val highContrast = LocalOotdHighContrast.current
    val isLargeFont = LocalDensity.current.fontScale >= 1.45f
    var cardRectInStage by remember(item.id) { mutableStateOf<FloatingRectPx?>(null) }
    var rackFrontBmp by remember(item.rackFrontAsset) { mutableStateOf<ImageBitmap?>(null) }

    LaunchedEffect(item.rackFrontAsset) {
        rackFrontBmp = item.rackFrontAsset?.let { RackBitmapLoader.loadAsset(context, it) }
    }

    val pressScale by animateFloatAsState(
        targetValue = if (isPreparing) 0.97f else 1.0f,
        animationSpec = tween(durationMillis = 160),
        label = "shopCardPreparePress"
    )

    val cardBg = when {
        highContrast -> MaterialTheme.colorScheme.surface
        isDarkStage -> Color(0xFF1A202B).copy(alpha = 0.82f)
        else -> OotdPaper.copy(alpha = 0.90f)
    }
    val borderColor = when {
        isDetached || isPreparing -> OotdAccentIndigo
        highContrast -> MaterialTheme.colorScheme.outline
        isDarkStage -> Color.White.copy(alpha = 0.14f)
        else -> OotdHairline
    }

    val isTightFit = item.subtitle.contains("偏紧") || item.fabric.contains("修身")
    val fitDotColor = if (isTightFit) OotdRose else OotdJade
    val fitLabel = if (isTightFit) "偏修身" else "合身"

    Surface(
        shape = RoundedCornerShape(18.dp),
        color = cardBg,
        border = if (isDetached) null else BorderStroke(if (highContrast) 1.5.dp else 1.dp, borderColor),
        shadowElevation = if (highContrast || isDetached) 0.dp else 3.dp,
        modifier = Modifier
            .fillMaxWidth()
            .graphicsLayer {
                scaleX = pressScale
                scaleY = pressScale
            }
            .onGloballyPositioned { coords ->
                val b = coords.boundsInWindow()
                cardRectInStage = FloatingRectPx(
                    left = b.left - stageRootOffset.x,
                    top = b.top - stageRootOffset.y,
                    right = b.right - stageRootOffset.x,
                    bottom = b.bottom - stageRootOffset.y
                )
            }
            .clip(RoundedCornerShape(18.dp))
            .pointerInput(item.id) {
                // 手指刚按下即刻抢跑预载 3D 模型（利用按下到抬手 70–120ms 窗口），不消费事件
                awaitEachGesture {
                    awaitFirstDown(requireUnconsumed = false)
                    onPressPreload()
                }
            }
            .clickable(role = Role.Button) {
                val rect = cardRectInStage ?: FloatingRectPx(180f, 360f, 520f, 820f)
                onTapCard(rect)
            }
            .semantics {
                contentDescription = "${item.title}，${item.shopName}，${item.priceText}，点击看 3D 细节"
            }
    ) {
        Box(modifier = Modifier.fillMaxWidth()) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(10.dp),
                verticalArrangement = Arrangement.spacedBy(7.dp)
            ) {
                // 4:5 高清成衣框图（真正弹出后才切空槽；蓄力中留在原卡内不动）
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .aspectRatio(0.80f)
                        .clip(RoundedCornerShape(14.dp))
                        .background(
                            if (highContrast) Color(0xFF141418)
                            else if (isDarkStage) Color(0xFF232B38)
                            else garmentWellColorFor(item.visualMeta)
                        ),
                    contentAlignment = Alignment.Center
                ) {
                    if (isDetached) {
                        DetachedGridEmptySlot(label = "查看中", darkSurface = isDarkStage)
                    } else {
                        if (rackFrontBmp != null) {
                            Image(
                                bitmap = rackFrontBmp!!,
                                contentDescription = item.title,
                                contentScale = ContentScale.Fit,
                                modifier = Modifier
                                    .fillMaxSize()
                                    .padding(8.dp)
                            )
                        } else {
                            GarmentThumbnailWell(
                                assetId = item.assetId,
                                meta = item.visualMeta,
                                customThumbPath = item.customThumbPath,
                                catalogVersion = catalogVersion,
                                garmentLabel = item.title,
                                wellColor = Color.Transparent,
                                imagePadding = 10.dp,
                                modifier = Modifier.fillMaxSize()
                            )
                        }

                        Surface(
                            shape = RoundedCornerShape(OotdRadius.Pill),
                            color = if (isHungOnRack) OotdAccentIndigo else Color.White.copy(alpha = 0.78f),
                            modifier = Modifier
                                .align(Alignment.TopStart)
                                .padding(7.dp)
                        ) {
                            Text(
                                text = if (isHungOnRack) "已挂衣架" else "3D",
                                fontSize = 9.5.sp,
                                fontWeight = FontWeight.Bold,
                                color = if (isHungOnRack) Color.White else OotdAccentIndigo,
                                modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp)
                            )
                        }

                        Box(
                            modifier = Modifier
                                .align(Alignment.TopEnd)
                                .padding(6.dp)
                                .size(if (highContrast) 36.dp else 30.dp)
                                .clip(CircleShape)
                                .background(
                                    if (highContrast) MaterialTheme.colorScheme.surface
                                    else Color.White.copy(alpha = 0.78f)
                                )
                                .clickable(role = Role.Button, onClick = onToggleFavorite)
                                .semantics { contentDescription = if (isFavorite) "取消收藏${item.title}" else "收藏${item.title}" },
                            contentAlignment = Alignment.Center
                        ) {
                            Text(
                                text = if (isFavorite) "★" else "☆",
                                fontSize = 14.sp,
                                color = if (isFavorite) OotdAccentIndigo else OotdInkMuted
                            )
                        }
                    }
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(5.dp)
                ) {
                    Text(
                        text = item.title,
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.Bold,
                        color = ink,
                        maxLines = if (isLargeFont) 2 else 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f)
                    )
                    Box(
                        modifier = Modifier
                            .size(7.dp)
                            .clip(CircleShape)
                            .background(fitDotColor)
                    )
                }

                Text(
                    text = item.shopName.ifBlank { "衣序精选" },
                    fontSize = 10.5.sp,
                    color = muted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(5.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    if (item.fabric.isNotBlank()) {
                        Surface(
                            shape = RoundedCornerShape(6.dp),
                            color = if (highContrast) Color(0xFF1F1F26) else if (isDarkStage) Color.White.copy(alpha = 0.10f) else OotdLinen,
                            modifier = Modifier.weight(1f, fill = false)
                        ) {
                            Text(
                                text = item.fabric,
                                fontSize = 9.5.sp,
                                color = muted,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp)
                            )
                        }
                    }
                    Text(
                        text = fitLabel,
                        fontSize = 9.5.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = fitDotColor,
                        maxLines = 1
                    )
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = item.priceText.ifBlank { "新款" },
                        fontSize = 14.sp,
                        fontWeight = FontWeight.Bold,
                        color = if (highContrast) MaterialTheme.colorScheme.primary else ink,
                        maxLines = 1
                    )
                    Text(
                        text = if (isPreparing) "加载中…" else "看细节 ›",
                        fontSize = 10.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = if (highContrast) MaterialTheme.colorScheme.primary else OotdAccentIndigo,
                        maxLines = 1
                    )
                }
            }

            if (isPreparing) {
                PreparingCardBorderShimmer(
                    cornerRadius = 18.dp,
                    modifier = Modifier.matchParentSize()
                )
            }

            if (isDetached) {
                val dashColor = OotdAccentIndigo.copy(alpha = 0.72f)
                Canvas(modifier = Modifier.matchParentSize()) {
                    drawRoundRect(
                        color = dashColor,
                        cornerRadius = CornerRadius(18.dp.toPx(), 18.dp.toPx()),
                        style = Stroke(
                            width = 1.6.dp.toPx(),
                            pathEffect = PathEffect.dashPathEffect(floatArrayOf(12f, 8f), 0f)
                        )
                    )
                }
            }
        }
    }
}

/**
 * 「我的衣架」右上角 `⊞ 宫格` 视图（双列个人衣服总览 + 录入新衣 + 清空待试新款）：
 * 同步支持视口 `.glb` 字节预热、`awaitFirstDown` 按下抢跑与未就绪原卡扫光蓄力。
 */
@Composable
fun MyWardrobeGarmentGrid(
    wardrobeItems: List<SpatialRackItem>,
    pendingShopItems: List<SpatialRackItem>,
    detachedItemId: String?,
    preparingItemId: String? = null,
    catalogVersion: String,
    stageRootOffset: Offset,
    isDarkStage: Boolean,
    topPadding: Dp,
    bottomPadding: Dp,
    horizontalPadding: Dp,
    resolveGlbPath: (SpatialRackItem) -> String? = { null },
    onPressPreload: (SpatialRackItem) -> Unit = {},
    onTapGarmentCard: (item: SpatialRackItem, originRectInStage: FloatingRectPx) -> Unit,
    onAddNewGarment: () -> Unit,
    onClearPendingShopItems: () -> Unit,
    onSwitchBackToRail: () -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val highContrast = LocalOotdHighContrast.current
    val ink = if (highContrast) MaterialTheme.colorScheme.onSurface else if (isDarkStage) Color(0xFFF4F2EE) else OotdInk
    val muted = if (highContrast) MaterialTheme.colorScheme.onSurfaceVariant else if (isDarkStage) Color(0xFFB8C0CC) else OotdInkMuted
    val gridState = rememberLazyGridState()

    val combinedForWarmup = remember(pendingShopItems, wardrobeItems) {
        (pendingShopItems + wardrobeItems).take(6)
    }
    val visibleGlbPaths by remember(combinedForWarmup) {
        derivedStateOf {
            combinedForWarmup.mapNotNull { resolveGlbPath(it) }
        }
    }
    LaunchedEffect(visibleGlbPaths) {
        if (visibleGlbPaths.isNotEmpty()) {
            GlbByteWarmupCache.warmPaths(context, visibleGlbPaths)
        }
    }

    LazyVerticalGrid(
        state = gridState,
        columns = GridCells.Fixed(2),
        contentPadding = PaddingValues(
            start = horizontalPadding,
            end = horizontalPadding,
            top = topPadding,
            bottom = bottomPadding
        ),
        horizontalArrangement = Arrangement.spacedBy(OotdSpacing.GridGutter),
        verticalArrangement = Arrangement.spacedBy(OotdSpacing.GridGutter),
        modifier = modifier.fillMaxSize()
    ) {
        if (pendingShopItems.isNotEmpty()) {
            item(span = { GridItemSpan(2) }, key = "pending-new-header") {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 2.dp, bottom = 2.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = "待试新款 · ${pendingShopItems.size} 件",
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = FontWeight.Bold,
                        color = if (highContrast) MaterialTheme.colorScheme.primary else OotdAccentIndigo
                    )
                    Text(
                        text = "清空新款",
                        style = MaterialTheme.typography.labelMedium,
                        fontWeight = FontWeight.SemiBold,
                        color = OotdRose,
                        modifier = Modifier
                            .clip(RoundedCornerShape(OotdRadius.Pill))
                            .clickable(onClick = onClearPendingShopItems)
                            .padding(horizontal = 8.dp, vertical = 4.dp)
                    )
                }
            }
            items(pendingShopItems, key = { "pending-${it.id}" }) { item ->
                WardrobeOverviewGridCard(
                    item = item,
                    badgeLabel = "待试",
                    isDetached = detachedItemId == item.id,
                    isPreparing = preparingItemId == item.id,
                    catalogVersion = catalogVersion,
                    stageRootOffset = stageRootOffset,
                    isDarkStage = isDarkStage,
                    ink = ink,
                    muted = muted,
                    onPressPreload = { onPressPreload(item) },
                    onTapCard = { rect -> onTapGarmentCard(item, rect) }
                )
            }
        }

        item(span = { GridItemSpan(2) }, key = "my-wardrobe-header") {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = if (pendingShopItems.isNotEmpty()) 6.dp else 2.dp, bottom = 2.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "我的衣服 · ${wardrobeItems.size} 件",
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = FontWeight.Bold,
                    color = ink
                )
                Text(
                    text = "切回衣架 ⌒",
                    style = MaterialTheme.typography.labelMedium,
                    fontWeight = FontWeight.SemiBold,
                    color = if (highContrast) MaterialTheme.colorScheme.primary else OotdAccentIndigo,
                    modifier = Modifier
                        .clip(RoundedCornerShape(OotdRadius.Pill))
                        .clickable(onClick = onSwitchBackToRail)
                        .padding(horizontal = 8.dp, vertical = 4.dp)
                )
            }
        }

        if (wardrobeItems.isEmpty()) {
            item(span = { GridItemSpan(2) }, key = "wardrobe-empty") {
                Surface(
                    shape = RoundedCornerShape(18.dp),
                    color = if (highContrast) MaterialTheme.colorScheme.surface else OotdPaper.copy(alpha = 0.90f),
                    border = BorderStroke(1.dp, if (highContrast) MaterialTheme.colorScheme.outline else OotdHairline)
                ) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(20.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        Text("衣橱里还没有衣服", style = MaterialTheme.typography.titleSmall, color = ink)
                        Button(
                            onClick = onAddNewGarment,
                            shape = RoundedCornerShape(OotdRadius.Pill),
                            colors = ButtonDefaults.buttonColors(containerColor = OotdAccentIndigo, contentColor = OotdOnInk),
                            modifier = Modifier.heightIn(min = OotdTouchTarget.Min)
                        ) {
                            Text("+ 添加衣服", fontWeight = FontWeight.Bold)
                        }
                    }
                }
            }
        } else {
            items(wardrobeItems, key = { it.id }) { item ->
                WardrobeOverviewGridCard(
                    item = item,
                    badgeLabel = if (item.isPinnedOnMannequin) "在穿" else "3D",
                    isDetached = detachedItemId == item.id,
                    isPreparing = preparingItemId == item.id,
                    catalogVersion = catalogVersion,
                    stageRootOffset = stageRootOffset,
                    isDarkStage = isDarkStage,
                    ink = ink,
                    muted = muted,
                    onPressPreload = { onPressPreload(item) },
                    onTapCard = { rect -> onTapGarmentCard(item, rect) }
                )
            }
        }
    }
}

@Composable
private fun WardrobeOverviewGridCard(
    item: SpatialRackItem,
    badgeLabel: String,
    isDetached: Boolean,
    isPreparing: Boolean,
    catalogVersion: String,
    stageRootOffset: Offset,
    isDarkStage: Boolean,
    ink: Color,
    muted: Color,
    onPressPreload: () -> Unit,
    onTapCard: (FloatingRectPx) -> Unit
) {
    val context = LocalContext.current
    val highContrast = LocalOotdHighContrast.current
    var cardRectInStage by remember(item.id) { mutableStateOf<FloatingRectPx?>(null) }
    var rackFrontBmp by remember(item.rackFrontAsset) { mutableStateOf<ImageBitmap?>(null) }

    LaunchedEffect(item.rackFrontAsset) {
        rackFrontBmp = item.rackFrontAsset?.let { RackBitmapLoader.loadAsset(context, it) }
    }

    val pressScale by animateFloatAsState(
        targetValue = if (isPreparing) 0.97f else 1.0f,
        animationSpec = tween(durationMillis = 160),
        label = "wardrobeCardPreparePress"
    )

    val cardBg = when {
        highContrast -> MaterialTheme.colorScheme.surface
        isDarkStage -> Color(0xFF1A202B).copy(alpha = 0.82f)
        else -> OotdPaper.copy(alpha = 0.90f)
    }

    Surface(
        shape = RoundedCornerShape(18.dp),
        color = cardBg,
        border = if (isDetached) null else BorderStroke(
            if (highContrast) 1.5.dp else 1.dp,
            if (isPreparing) OotdAccentIndigo else if (highContrast) MaterialTheme.colorScheme.outline else if (isDarkStage) Color.White.copy(alpha = 0.14f) else OotdHairline
        ),
        shadowElevation = if (highContrast || isDetached) 0.dp else 2.5.dp,
        modifier = Modifier
            .fillMaxWidth()
            .graphicsLayer {
                scaleX = pressScale
                scaleY = pressScale
            }
            .onGloballyPositioned { coords ->
                val b = coords.boundsInWindow()
                cardRectInStage = FloatingRectPx(
                    left = b.left - stageRootOffset.x,
                    top = b.top - stageRootOffset.y,
                    right = b.right - stageRootOffset.x,
                    bottom = b.bottom - stageRootOffset.y
                )
            }
            .clip(RoundedCornerShape(18.dp))
            .pointerInput(item.id) {
                awaitEachGesture {
                    awaitFirstDown(requireUnconsumed = false)
                    onPressPreload()
                }
            }
            .clickable(role = Role.Button) {
                val rect = cardRectInStage ?: FloatingRectPx(180f, 360f, 520f, 820f)
                onTapCard(rect)
            }
            .semantics { contentDescription = "${item.title}，点击看 3D 细节" }
    ) {
        Box(modifier = Modifier.fillMaxWidth()) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(10.dp),
                verticalArrangement = Arrangement.spacedBy(7.dp)
            ) {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .aspectRatio(0.84f)
                        .clip(RoundedCornerShape(14.dp))
                        .background(
                            if (highContrast) Color(0xFF141418)
                            else if (isDarkStage) Color(0xFF232B38)
                            else garmentWellColorFor(item.visualMeta)
                        ),
                    contentAlignment = Alignment.Center
                ) {
                    if (isDetached) {
                        DetachedGridEmptySlot(label = "查看中", darkSurface = isDarkStage)
                    } else {
                        if (rackFrontBmp != null) {
                            Image(
                                bitmap = rackFrontBmp!!,
                                contentDescription = item.title,
                                contentScale = ContentScale.Fit,
                                modifier = Modifier
                                    .fillMaxSize()
                                    .padding(8.dp)
                            )
                        } else {
                            GarmentThumbnailWell(
                                assetId = item.assetId,
                                meta = item.visualMeta,
                                customThumbPath = item.customThumbPath,
                                catalogVersion = catalogVersion,
                                garmentLabel = item.title,
                                wellColor = Color.Transparent,
                                imagePadding = 10.dp,
                                modifier = Modifier.fillMaxSize()
                            )
                        }

                        Surface(
                            shape = RoundedCornerShape(OotdRadius.Pill),
                            color = if (badgeLabel == "待试") OotdAccentIndigo else OotdAccentIndigoSoft,
                            modifier = Modifier
                                .align(Alignment.TopStart)
                                .padding(7.dp)
                        ) {
                            Text(
                                text = badgeLabel,
                                fontSize = 9.5.sp,
                                fontWeight = FontWeight.Bold,
                                color = if (badgeLabel == "待试") Color.White else OotdAccentIndigo,
                                modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp)
                            )
                        }
                    }
                }

                Text(
                    text = item.title,
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.Bold,
                    color = ink,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = item.fabric.ifBlank { item.subtitle },
                        fontSize = 10.5.sp,
                        color = muted,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f)
                    )
                    Text(
                        text = if (isPreparing) "加载中…" else "看细节 ›",
                        fontSize = 10.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = if (highContrast) MaterialTheme.colorScheme.primary else OotdAccentIndigo
                    )
                }
            }

            if (isPreparing) {
                PreparingCardBorderShimmer(
                    cornerRadius = 18.dp,
                    modifier = Modifier.matchParentSize()
                )
            }

            if (isDetached) {
                val dashColor = OotdAccentIndigo.copy(alpha = 0.72f)
                Canvas(modifier = Modifier.matchParentSize()) {
                    drawRoundRect(
                        color = dashColor,
                        cornerRadius = CornerRadius(18.dp.toPx(), 18.dp.toPx()),
                        style = Stroke(
                            width = 1.6.dp.toPx(),
                            pathEffect = PathEffect.dashPathEffect(floatArrayOf(12f, 8f), 0f)
                        )
                    )
                }
            }
        }
    }
}

/** 首次未缓存远端 `.glb` 蓄力中：沿卡片轮廓扫过一道克制珍珠蓝柔光，成衣留在原卡内不动，待真 3D 就绪瞬间破框飞出。 */
@Composable
fun PreparingCardBorderShimmer(
    cornerRadius: Dp,
    modifier: Modifier = Modifier
) {
    val accent = OotdAccentIndigo
    val transition = rememberInfiniteTransition(label = "cardPrepareShimmer")
    val sweep by transition.animateFloat(
        initialValue = -0.35f,
        targetValue = 1.35f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 820, easing = LinearEasing),
            repeatMode = RepeatMode.Restart
        ),
        label = "shimmerSweep"
    )
    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val startX = w * (sweep - 0.35f)
        val endX = w * (sweep + 0.35f)
        val brush = Brush.linearGradient(
            colors = listOf(
                accent.copy(alpha = 0.14f),
                Color.White.copy(alpha = 0.92f),
                accent.copy(alpha = 0.85f),
                accent.copy(alpha = 0.14f)
            ),
            start = Offset(startX, 0f),
            end = Offset(endX, h)
        )
        drawRoundRect(
            brush = brush,
            cornerRadius = CornerRadius(cornerRadius.toPx(), cornerRadius.toPx()),
            style = Stroke(width = 2.2.dp.toPx())
        )
    }
}

@Composable
private fun DetachedGridEmptySlot(
    label: String,
    darkSurface: Boolean
) {
    val accent = if (LocalOotdHighContrast.current) MaterialTheme.colorScheme.primary else OotdOakMid
    Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(6.dp),
        modifier = Modifier.padding(12.dp)
    ) {
        Surface(
            shape = RoundedCornerShape(OotdRadius.Pill),
            color = if (darkSurface) Color.White.copy(alpha = 0.12f) else OotdPaper.copy(alpha = 0.90f),
            border = BorderStroke(1.dp, accent.copy(alpha = 0.70f))
        ) {
            Text(
                text = label,
                fontSize = 10.5.sp,
                fontWeight = FontWeight.SemiBold,
                color = if (darkSurface) Color.White else OotdInkMuted,
                modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp)
            )
        }
    }
}
