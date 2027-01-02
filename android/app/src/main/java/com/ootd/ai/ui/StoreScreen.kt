package com.ootd.ai.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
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
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.BuildConfig
import com.ootd.ai.R
import com.ootd.ai.data.CatalogApi
import com.ootd.ai.data.FitEvaluateResponse
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.data.ServerEndpointPrefs
import com.ootd.ai.data.StoreFavoriteStore
import com.ootd.ai.data.StoreProduct
import com.ootd.ai.ui.components.IvoryLeatherSurface
import com.ootd.ai.ui.components.LiquidGlassCircleButton
import com.ootd.ai.ui.components.LiquidGlassSurface
import com.ootd.ai.ui.components.LiquidGlassTone
import com.ootd.ai.ui.components.NordicEditorialHeader
import com.ootd.ai.ui.components.NordicGalleryStageBackdrop
import com.ootd.ai.ui.components.NordicOakHangerWell
import com.ootd.ai.ui.components.NordicStageVariant
import com.ootd.ai.ui.components.OotdShopBagIcon
import com.ootd.ai.ui.theme.LocalOotdBottomDockInset
import com.ootd.ai.ui.theme.LocalOotdHighContrast
import com.ootd.ai.ui.theme.LocalOotdLayoutMetrics
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdAccentIndigoSoft
import com.ootd.ai.ui.theme.OotdAlabaster
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdLinen
import com.ootd.ai.ui.theme.OotdMistBlue
import com.ootd.ai.ui.theme.OotdNavy
import com.ootd.ai.ui.theme.OotdOnInk
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdRose
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdTouchTarget
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * 衣序 V2 发现商城页（北欧原木画廊风，严格对齐概念图 03）：
 * - 全部商品数据来自真实 GET /v1/store/products，严禁硬编码商品名称/价格；
 * - 浅暖白画布 + `DISCOVER / 买手画廊 •` 衬线页头 + 胶囊搜索框 + 深牛仔蓝分类胶囊；
 * - 顶部「大理石 × 淡黄折页 × 浅橡木圆台」本季精选 3D 横幅卡；
 * - 双列纯白原木衣架商品卡（右上 `3D` 轻雾角标 + 面料小签 + 价格 + 收藏与一键试穿）。
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun StoreScreen(
    currentPresetId: String,
    onTryOnProduct: (StoreProduct) -> Unit,
    onBack: (() -> Unit)? = null,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val favoriteStore = remember(context) { StoreFavoriteStore(context) }

    var products by remember { mutableStateOf<List<StoreProduct>>(emptyList()) }
    var favorites by remember { mutableStateOf(favoriteStore.loadAll()) }
    var loading by remember { mutableStateOf(true) }
    var errorMsg by remember { mutableStateOf<String?>(null) }
    var searchQuery by remember { mutableStateOf("") }
    var selectedCategory by remember { mutableStateOf("all") }
    var selectedShop by remember { mutableStateOf("all") }
    var detailProduct by remember { mutableStateOf<StoreProduct?>(null) }
    var detailFit by remember { mutableStateOf<FitEvaluateResponse?>(null) }
    var detailFitLoading by remember { mutableStateOf(false) }

    fun fetchProducts() {
        loading = true
        errorMsg = null
        scope.launch {
            val endpoint = ServerEndpointPrefs.load(context, BuildConfig.OOTD_API_BASE_URL, BuildConfig.OOTD_API_TOKEN)
            val api = CatalogApi(endpoint.baseUrl, endpoint.token)
            val result = withContext(Dispatchers.IO) {
                runCatching { api.storeProducts() }
            }
            result.onSuccess { list ->
                products = list
                loading = false
            }.onFailure { err ->
                loading = false
                errorMsg = err.message ?: "无法连接到商城服务，请检查网络或后端地址"
            }
        }
    }

    LaunchedEffect(Unit) { fetchProducts() }

    val shops = remember(products) {
        listOf("all" to "全部店铺") + products.map { it.merchantId to it.shopName }.distinctBy { it.first }
    }
    val categories = listOf(
        "all" to "全部",
        "outerwear" to "外套",
        "inner_top" to "上衣",
        "bottom" to "下装",
        "fav" to "已收藏"
    )
    val filtered = remember(products, searchQuery, selectedCategory, selectedShop, favorites) {
        val q = searchQuery.trim().lowercase()
        products.filter { p ->
            val matchCat = when (selectedCategory) {
                "all" -> true
                "fav" -> favorites.contains(p.productId)
                else -> p.slot == selectedCategory
            }
            val matchShop = selectedShop == "all" || p.merchantId == selectedShop
            val matchQ = q.isEmpty() ||
                p.displayName.lowercase().contains(q) ||
                p.fabric.lowercase().contains(q) ||
                p.brand.lowercase().contains(q) ||
                p.shopName.lowercase().contains(q)
            matchCat && matchShop && matchQ
        }
    }

    val layoutMetrics = LocalOotdLayoutMetrics.current
    val bottomDockInset = LocalOotdBottomDockInset.current

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(OotdAlabaster)
            .padding(horizontal = layoutMetrics.screenMargin)
    ) {
        Spacer(Modifier.height(OotdSpacing.Space150))

        // 1. DISCOVER / 买手画廊 • 衬线页头 + 可选返回圆钮 + 购物袋/刷新轻雾圆钮
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(OotdSpacing.Space150)
        ) {
            if (onBack != null) {
                LiquidGlassCircleButton(
                    onClick = onBack,
                    size = OotdTouchTarget.Min,
                    elevation = 5.dp,
                    accessibilityLabel = "返回上一页"
                ) {
                    Text("‹", color = OotdInk, fontSize = 22.sp)
                }
            }
            NordicEditorialHeader(
                englishTitle = "DISCOVER",
                subtitle = "买手画廊",
                showPeachDot = true,
                modifier = Modifier.weight(1f),
                trailing = {
                    LiquidGlassCircleButton(
                        onClick = { fetchProducts() },
                        tone = LiquidGlassTone.CLEAR,
                        size = OotdTouchTarget.Min,
                        elevation = 6.dp,
                        accessibilityLabel = "刷新买手画廊商品"
                    ) {
                        OotdShopBagIcon(tint = OotdInk, modifier = Modifier.size(20.dp))
                    }
                }
            )
        }

        Spacer(Modifier.height(12.dp))

        // 2. 纯白胶囊搜索框（搜索风格、版型或单品）
        OutlinedTextField(
            value = searchQuery,
            onValueChange = { searchQuery = it },
            placeholder = { Text("搜索风格、版型或单品", fontSize = 13.sp, color = OotdInkMuted) },
            singleLine = true,
            shape = RoundedCornerShape(OotdRadius.Pill),
            colors = OutlinedTextFieldDefaults.colors(
                focusedContainerColor = OotdPaper,
                unfocusedContainerColor = OotdPaper,
                focusedBorderColor = OotdAccentIndigo,
                unfocusedBorderColor = OotdHairlineStrong,
                focusedTextColor = OotdInk,
                unfocusedTextColor = OotdInk
            ),
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 48.dp)
        )

        Spacer(Modifier.height(12.dp))

        // 3. 分类胶囊（深牛仔蓝激活态）
        LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            items(categories) { (key, label) ->
                val active = selectedCategory == key
                Surface(
                    shape = RoundedCornerShape(OotdRadius.Pill),
                    color = if (active) OotdAccentIndigo else OotdPaper,
                    border = BorderStroke(1.dp, if (active) OotdAccentIndigo else OotdHairlineStrong),
                    modifier = Modifier
                        .clip(RoundedCornerShape(OotdRadius.Pill))
                        .clickable { selectedCategory = key }
                ) {
                    Text(
                        text = label,
                        fontSize = 12.5.sp,
                        fontWeight = if (active) FontWeight.SemiBold else FontWeight.Medium,
                        color = if (active) OotdOnInk else OotdInk,
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp)
                    )
                }
            }
        }

        if (shops.size > 2) {
            Spacer(Modifier.height(8.dp))
            LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                items(shops) { (id, name) ->
                    val active = selectedShop == id
                    Surface(
                        shape = RoundedCornerShape(OotdRadius.Pill),
                        color = if (active) OotdAccentIndigoSoft else OotdPaper,
                        border = BorderStroke(1.dp, if (active) OotdAccentIndigo else OotdHairline),
                        modifier = Modifier
                            .clip(RoundedCornerShape(OotdRadius.Pill))
                            .clickable { selectedShop = id }
                    ) {
                        Text(
                            text = name,
                            fontSize = 11.sp,
                            color = if (active) OotdAccentIndigo else OotdInkMuted,
                            modifier = Modifier.padding(horizontal = 11.dp, vertical = 5.dp)
                        )
                    }
                }
            }
        }

        Spacer(Modifier.height(12.dp))

        when {
            loading -> {
                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        CircularProgressIndicator(color = OotdAccentIndigo)
                        Spacer(Modifier.height(8.dp))
                        Text("正在加载真实商品目录…", color = OotdInkMuted, fontSize = 13.sp)
                    }
                }
            }
            errorMsg != null -> {
                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        Text(errorMsg ?: "加载失败", color = OotdRose, fontSize = 13.sp)
                        Spacer(Modifier.height(10.dp))
                        OutlinedButton(onClick = { fetchProducts() }) { Text("重新连接") }
                    }
                }
            }
            filtered.isEmpty() -> {
                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    Text(
                        if (selectedCategory == "fav") "还没有收藏商品，点击卡片收藏角标加入心愿单" else "暂无符合条件的商品",
                        color = OotdInkMuted,
                        fontSize = 13.sp
                    )
                }
            }
            else -> {
                val cols = layoutMetrics.wardrobeColumns
                val featuredProduct = filtered.first()
                LazyVerticalGrid(
                    columns = GridCells.Fixed(cols),
                    verticalArrangement = Arrangement.spacedBy(OotdSpacing.GridGutter),
                    horizontalArrangement = Arrangement.spacedBy(OotdSpacing.GridGutter),
                    contentPadding = PaddingValues(bottom = bottomDockInset + OotdSpacing.Space250),
                    modifier = Modifier.fillMaxSize()
                ) {
                    // 4. 顶部「大理石 × 淡黄折页 × 浅橡木圆台」本季精选 3D 横幅卡（复刻概念图 03）
                    item(span = { GridItemSpan(cols) }, key = "season-featured-banner") {
                        StoreSeasonFeaturedBanner(
                            product = featuredProduct,
                            onTryOn = { onTryOnProduct(featuredProduct) }
                        )
                    }

                    // 5. 双列纯白原木衣架商品卡
                    items(filtered, key = { it.productId }) { item ->
                        val isFav = favorites.contains(item.productId)
                        ProductCard(
                            product = item,
                            isFav = isFav,
                            onToggleFav = { favorites = favoriteStore.toggle(item.productId) },
                            onOpenDetail = {
                                detailProduct = item
                                detailFit = null
                                detailFitLoading = true
                                scope.launch {
                                    val endpoint = ServerEndpointPrefs.load(context, BuildConfig.OOTD_API_BASE_URL, BuildConfig.OOTD_API_TOKEN)
                                    val api = CatalogApi(endpoint.baseUrl, endpoint.token)
                                    val res = withContext(Dispatchers.IO) {
                                        runCatching { api.evaluateFit(item.productId, presetId = currentPresetId) }
                                    }
                                    detailFit = res.getOrNull()
                                    detailFitLoading = false
                                }
                            },
                            onTryOn = { onTryOnProduct(item) }
                        )
                    }
                }
            }
        }
    }

    val activeDetail = detailProduct
    if (activeDetail != null) {
        val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
        ModalBottomSheet(
            onDismissRequest = { detailProduct = null },
            sheetState = sheetState,
            containerColor = OotdPaper
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 20.dp)
                    .padding(bottom = 28.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Column(Modifier.weight(1f)) {
                        Text(activeDetail.displayName, fontSize = 18.sp, fontWeight = FontWeight.Bold, color = OotdInk)
                        Text("${activeDetail.shopName} · 3D 可试穿", fontSize = 12.sp, color = OotdInkMuted)
                    }
                    Text(activeDetail.formattedPrice(), fontSize = 18.sp, fontWeight = FontWeight.Bold, color = OotdAccentIndigo)
                }

                if (activeDetail.fabric.isNotBlank()) {
                    Text("面料：${activeDetail.fabric}", fontSize = 13.sp, color = OotdInk)
                }
                if (activeDetail.styleTip.isNotBlank()) {
                    Text("搭配建议：${activeDetail.styleTip}", fontSize = 12.sp, color = OotdInkMuted)
                }
                if (activeDetail.careTip.isNotBlank()) {
                    Text("护洗提示：${activeDetail.careTip}", fontSize = 12.sp, color = OotdInkMuted)
                }

                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(12.dp))
                        .background(OotdAccentIndigoSoft)
                        .border(1.dp, OotdHairline, RoundedCornerShape(12.dp))
                        .padding(12.dp)
                ) {
                    when {
                        detailFitLoading -> Text("正在按当前体型评估推荐尺码…", fontSize = 12.sp, color = OotdInkMuted)
                        detailFit != null -> {
                            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Text(
                                    "当前体型推荐尺码：${detailFit!!.recommendedSize} 码",
                                    fontSize = 13.sp,
                                    fontWeight = FontWeight.SemiBold,
                                    color = OotdInk
                                )
                                Text(detailFit!!.explanation, fontSize = 12.sp, color = OotdInkMuted)
                                Text(detailFit!!.disclaimer, fontSize = 11.sp, color = OotdInkMuted)
                            }
                        }
                        else -> Text("尺码建议暂不可用（可进入试衣间查看 3D 效果）", fontSize = 12.sp, color = OotdInkMuted)
                    }
                }

                if (activeDetail.sizeChart.isNotEmpty()) {
                    Text("平铺尺码表 (cm)", fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = OotdInk)
                    activeDetail.sizeChart.forEach { (sz, dims) ->
                        val summary = dims.entries.joinToString(" · ") { (k, v) -> "${k.removeSuffix("_cm")} ${v.toInt()}" }
                        Text("$sz：$summary", fontSize = 12.sp, color = OotdInkMuted)
                    }
                }

                Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                    OutlinedButton(
                        onClick = { favorites = favoriteStore.toggle(activeDetail.productId) },
                        shape = RoundedCornerShape(OotdRadius.Pill),
                        border = BorderStroke(1.dp, OotdHairlineStrong),
                        modifier = Modifier.weight(1f).heightIn(min = 48.dp)
                    ) {
                        Text(
                            if (favorites.contains(activeDetail.productId)) "已收藏" else "收藏",
                            color = OotdInk,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                    Button(
                        onClick = {
                            detailProduct = null
                            onTryOnProduct(activeDetail)
                        },
                        shape = RoundedCornerShape(OotdRadius.Pill),
                        colors = ButtonDefaults.buttonColors(containerColor = OotdAccentIndigo, contentColor = OotdOnInk),
                        modifier = Modifier.weight(1.4f).heightIn(min = 48.dp)
                    ) {
                        Text("一键加入试衣间", maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
            }
        }
    }
}

/** 概念图 03 顶部「大理石 × 淡黄折页 × 浅橡木圆台」本季精选 3D 横幅卡。 */
@Composable
private fun StoreSeasonFeaturedBanner(
    product: StoreProduct,
    onTryOn: () -> Unit
) {
    Surface(
        shape = RoundedCornerShape(20.dp),
        color = OotdPaper,
        border = BorderStroke(1.dp, OotdHairline),
        shadowElevation = if (LocalOotdHighContrast.current) 0.dp else 3.dp,
        modifier = Modifier
            .fillMaxWidth()
            .height(198.dp)
            .clip(RoundedCornerShape(20.dp))
            .clickable(onClick = onTryOn)
            .semantics { contentDescription = "3D 试穿本季精选：${product.displayName}" }
    ) {
        Box(modifier = Modifier.fillMaxSize()) {
            NordicGalleryStageBackdrop(
                variant = NordicStageVariant.GALLERY_STAGE,
                show2dOakTurntable = true,
                showContactShadow = true,
                showRotationArc = false,
                turntableCenterYFraction = 0.86f,
                modifier = Modifier.fillMaxSize()
            )
            Image(
                painter = painterResource(id = R.drawable.hero_v5_person001_dark_cargo),
                contentDescription = null,
                contentScale = ContentScale.Fit,
                alignment = Alignment.BottomCenter,
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .fillMaxHeight(0.92f)
                    .padding(bottom = 20.dp)
            )
            LiquidGlassSurface(
                tone = LiquidGlassTone.CLEAR,
                elevation = 4.dp,
                modifier = Modifier
                    .align(Alignment.BottomStart)
                    .padding(start = 12.dp, bottom = 12.dp)
            ) {
                Text(
                    text = "3D 试穿 · 本季精选",
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = FontWeight.SemiBold,
                    color = OotdInk,
                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 7.dp)
                )
            }
        }
    }
}

@Composable
private fun ProductCard(
    product: StoreProduct,
    isFav: Boolean,
    onToggleFav: () -> Unit,
    onOpenDetail: () -> Unit,
    onTryOn: () -> Unit
) {
    val highContrast = LocalOotdHighContrast.current
    val resolvedMeta = remember(product.assetId, product.displayName, product.slot) {
        GarmentUiCatalog.resolveVisualMeta(
            garment = GarmentOption(
                assetId = product.assetId,
                label = product.displayName,
                path = "",
                slot = product.slot,
                layer = if (product.slot == LayeredOutfitState.SLOT_OUTERWEAR) 2 else 1
            ),
            customMetaMap = emptyMap(),
            catalogVersion = HomeFeaturedLookResolver.V5_FINAL_CATALOG_VERSION
        )
    }

    IvoryLeatherSurface(
        cornerRadius = 22.dp,
        pipingInset = 4.dp,
        elevation = 6.dp,
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(22.dp))
            .clickable { onOpenDetail() }
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(11.dp),
            verticalArrangement = Arrangement.spacedBy(7.dp)
        ) {
            // 原木衣架陈列图龛 + 右上角 3D 轻雾角标 + 左上角收藏星标
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .aspectRatio(0.92f)
            ) {
                NordicOakHangerWell(
                    assetId = product.assetId,
                    meta = resolvedMeta,
                    catalogVersion = HomeFeaturedLookResolver.V5_FINAL_CATALOG_VERSION,
                    garmentLabel = product.displayName,
                    show3dBadge = true,
                    showTopRail = true,
                    modifier = Modifier.fillMaxSize()
                )
                Box(
                    modifier = Modifier
                        .align(Alignment.TopStart)
                        .padding(6.dp)
                        .size(28.dp)
                        .clip(CircleShape)
                        .background(OotdPaper.copy(alpha = 0.85f))
                        .semantics {
                            contentDescription = if (isFav) "取消收藏 ${product.displayName}" else "收藏 ${product.displayName}"
                            role = Role.Button
                        }
                        .clickable { onToggleFav() },
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = if (isFav) "★" else "☆",
                        fontSize = 13.sp,
                        color = when {
                            !isFav -> OotdInkMuted
                            highContrast -> OotdAccentIndigo
                            else -> Color(0xFFB57B32)
                        }
                    )
                }
            }

            Text(
                text = product.displayName,
                fontSize = 13.5.sp,
                fontWeight = FontWeight.SemiBold,
                color = OotdInk,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )

            // 面料/店铺极简灰白小签
            val chipLabel = product.fabric.ifBlank { product.shopName }
            if (chipLabel.isNotBlank()) {
                Surface(
                    shape = RoundedCornerShape(6.dp),
                    color = OotdLinen
                ) {
                    Text(
                        text = chipLabel,
                        fontSize = 10.5.sp,
                        color = OotdInkMuted,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp)
                    )
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = product.formattedPrice(),
                    fontSize = 14.5.sp,
                    fontWeight = FontWeight.Bold,
                    color = OotdInk
                )
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    Box(
                        modifier = Modifier
                            .size(7.dp)
                            .clip(CircleShape)
                            .background(OotdMistBlue)
                    )
                    Surface(
                        shape = RoundedCornerShape(OotdRadius.Pill),
                        color = OotdAccentIndigo,
                        modifier = Modifier
                            .clip(RoundedCornerShape(OotdRadius.Pill))
                            .clickable { onTryOn() }
                    ) {
                        Text(
                            text = "试穿",
                            fontSize = 11.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = OotdOnInk,
                            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
                        )
                    }
                }
            }
        }
    }
}
