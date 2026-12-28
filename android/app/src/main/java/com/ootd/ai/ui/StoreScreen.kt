package com.ootd.ai.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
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
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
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
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.BuildConfig
import com.ootd.ai.data.CatalogApi
import com.ootd.ai.data.FitEvaluateResponse
import com.ootd.ai.data.ServerEndpointPrefs
import com.ootd.ai.data.StoreFavoriteStore
import com.ootd.ai.data.StoreProduct
import com.ootd.ai.ui.theme.LocalOotdBottomDockInset
import com.ootd.ai.ui.theme.LocalOotdHighContrast
import com.ootd.ai.ui.theme.LocalOotdLayoutMetrics
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdAccentIndigoSoft
import com.ootd.ai.ui.theme.OotdAlabaster
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdNavy
import com.ootd.ai.ui.theme.OotdOnInk
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRose
import com.ootd.ai.ui.theme.OotdSpacing
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * 衣序 2.0 发现商城页（P0-03 / P0-04）：
 * - 全部商品数据来自真实 GET /v1/store/products，严禁硬编码 8 件商品名称/价格。
 * - 支持搜索、分类（全部 / 上衣 / 下装 / 外套 / 已收藏）、店铺筛选、详情弹窗与实时尺码评估。
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun StoreScreen(
    currentPresetId: String,
    onTryOnProduct: (StoreProduct) -> Unit,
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
        "inner_top" to "上衣",
        "bottom" to "下装",
        "outerwear" to "外套",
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
        Spacer(Modifier.height(14.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Column {
                Text("发现 · 3D 商城", fontSize = 20.sp, fontWeight = FontWeight.Bold, color = OotdNavy)
                Text("一次数字化建档，多体型免费试穿与跨店混搭", fontSize = 12.sp, color = OotdInkMuted)
            }
            TextButton(onClick = { fetchProducts() }) {
                Text("刷新", color = OotdAccentIndigo, fontSize = 13.sp)
            }
        }

        Spacer(Modifier.height(10.dp))
        OutlinedTextField(
            value = searchQuery,
            onValueChange = { searchQuery = it },
            placeholder = { Text("搜索商品名称、面料或店铺…", fontSize = 13.sp) },
            singleLine = true,
            modifier = Modifier.fillMaxWidth()
        )

        Spacer(Modifier.height(10.dp))
        LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            items(categories) { (key, label) ->
                val active = selectedCategory == key
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(18.dp))
                        .background(if (active) OotdNavy else OotdPaper)
                        .border(1.dp, if (active) OotdNavy else OotdHairline, RoundedCornerShape(18.dp))
                        .clickable { selectedCategory = key }
                        .padding(horizontal = 14.dp, vertical = 7.dp)
                ) {
                    Text(label, fontSize = 12.sp, color = if (active) OotdOnInk else OotdNavy)
                }
            }
        }

        if (shops.size > 2) {
            Spacer(Modifier.height(8.dp))
            LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                items(shops) { (id, name) ->
                    val active = selectedShop == id
                    Box(
                        modifier = Modifier
                            .clip(RoundedCornerShape(12.dp))
                            .background(if (active) OotdAccentIndigoSoft else OotdPaper)
                            .border(1.dp, if (active) OotdAccentIndigo else OotdHairline, RoundedCornerShape(12.dp))
                            .clickable { selectedShop = id }
                            .padding(horizontal = 10.dp, vertical = 5.dp)
                    ) {
                        Text(name, fontSize = 11.sp, color = if (active) OotdAccentIndigo else OotdInkMuted)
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
                        if (selectedCategory == "fav") "还没有收藏商品，点击卡片右上角收藏" else "暂无符合条件的商品",
                        color = OotdInkMuted,
                        fontSize = 13.sp
                    )
                }
            }
            else -> {
                LazyVerticalGrid(
                    columns = GridCells.Fixed(layoutMetrics.wardrobeColumns),
                    verticalArrangement = Arrangement.spacedBy(OotdSpacing.GridGutter),
                    horizontalArrangement = Arrangement.spacedBy(OotdSpacing.GridGutter),
                    contentPadding = PaddingValues(bottom = bottomDockInset + OotdSpacing.Space200),
                    modifier = Modifier.fillMaxSize()
                ) {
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
                        Text(activeDetail.displayName, fontSize = 18.sp, fontWeight = FontWeight.Bold, color = OotdNavy)
                        Text("${activeDetail.shopName} · 3D 可试穿", fontSize = 12.sp, color = OotdInkMuted)
                    }
                    Text(activeDetail.formattedPrice(), fontSize = 18.sp, fontWeight = FontWeight.Bold, color = OotdAccentIndigo)
                }

                if (activeDetail.fabric.isNotBlank()) {
                    Text("面料：${activeDetail.fabric}", fontSize = 13.sp, color = OotdNavy)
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
                        .clip(RoundedCornerShape(10.dp))
                        .background(OotdAccentIndigoSoft)
                        .border(1.dp, OotdHairline, RoundedCornerShape(10.dp))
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
                                    color = OotdNavy
                                )
                                Text(detailFit!!.explanation, fontSize = 12.sp, color = OotdInkMuted)
                                Text(detailFit!!.disclaimer, fontSize = 11.sp, color = OotdInkMuted)
                            }
                        }
                        else -> Text("尺码建议暂不可用（可进入试衣间查看 3D 效果）", fontSize = 12.sp, color = OotdInkMuted)
                    }
                }

                if (activeDetail.sizeChart.isNotEmpty()) {
                    Text("平铺尺码表 (cm)", fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = OotdNavy)
                    activeDetail.sizeChart.forEach { (sz, dims) ->
                        val summary = dims.entries.joinToString(" · ") { (k, v) -> "${k.removeSuffix("_cm")} ${v.toInt()}" }
                        Text("$sz：$summary", fontSize = 12.sp, color = OotdInkMuted)
                    }
                }

                Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                    OutlinedButton(
                        onClick = { favorites = favoriteStore.toggle(activeDetail.productId) },
                        modifier = Modifier.weight(1f)
                    ) {
                        Text(
                            if (favorites.contains(activeDetail.productId)) "已收藏" else "收藏",
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                    Button(
                        onClick = {
                            detailProduct = null
                            onTryOnProduct(activeDetail)
                        },
                        colors = ButtonDefaults.buttonColors(containerColor = OotdNavy, contentColor = OotdOnInk),
                        modifier = Modifier.weight(1.4f)
                    ) {
                        Text("一键加入试衣间", maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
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
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(OotdPaper)
            .border(1.dp, OotdHairline, RoundedCornerShape(14.dp))
            .clickable { onOpenDetail() }
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Box(
                modifier = Modifier
                    .clip(RoundedCornerShape(6.dp))
                    .background(OotdAccentIndigoSoft)
                    .padding(horizontal = 6.dp, vertical = 2.dp)
            ) {
                Text("3D 可试穿", fontSize = 11.sp, color = OotdAccentIndigo, fontWeight = FontWeight.Medium)
            }
            Text(
                text = if (isFav) "★" else "☆",
                fontSize = 16.sp,
                color = when {
                    !isFav -> OotdInkMuted
                    LocalOotdHighContrast.current -> OotdAccentIndigo
                    else -> Color(0xFF9A5B00)
                },
                modifier = Modifier
                    .semantics {
                        contentDescription = if (isFav) "取消收藏 ${product.displayName}" else "收藏 ${product.displayName}"
                        role = Role.Button
                    }
                    .clickable { onToggleFav() }
                    .padding(6.dp)
            )
        }
        Text(product.displayName, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = OotdNavy, maxLines = 2, overflow = TextOverflow.Ellipsis)
        Text(product.shopName, fontSize = 11.sp, color = OotdInkMuted, maxLines = 1, overflow = TextOverflow.Ellipsis)
        if (product.fabric.isNotBlank()) {
            Text(product.fabric, fontSize = 11.sp, color = OotdInkMuted, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        Spacer(Modifier.height(2.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(product.formattedPrice(), fontSize = 14.sp, fontWeight = FontWeight.Bold, color = OotdNavy)
            Spacer(Modifier.width(4.dp))
            Box(
                modifier = Modifier
                    .clip(RoundedCornerShape(8.dp))
                    .background(OotdNavy)
                    .clickable { onTryOn() }
                    .padding(horizontal = 10.dp, vertical = 5.dp)
            ) {
                Text("试穿", fontSize = 11.sp, color = OotdOnInk, fontWeight = FontWeight.Medium)
            }
        }
    }
}
