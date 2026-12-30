package com.ootd.ai.ui

import android.net.Uri
import android.widget.Toast
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.ContentTransform
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.blur
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.graphics.BlendMode
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.CompositingStrategy
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.TransformOrigin
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.R
import com.ootd.ai.data.RackBitmapLoader
import com.ootd.ai.data.RackColorwaySpec
import com.ootd.ai.data.RackGarmentSpec
import com.ootd.ai.data.RackShowroomCatalog
import com.ootd.ai.ui.components.LiquidGlassBackdropHost
import com.ootd.ai.ui.components.IvoryLeatherBottomSheet
import com.ootd.ai.ui.components.LiquidGlassCircleButton
import com.ootd.ai.ui.components.LiquidGlassPillButton
import com.ootd.ai.ui.components.LiquidGlassSurface
import com.ootd.ai.ui.components.LiquidGlassTone
import com.ootd.ai.ui.components.NordicGalleryStageBackdrop
import com.ootd.ai.ui.components.NordicLightOakRail
import com.ootd.ai.ui.components.NordicStageVariant
import com.ootd.ai.ui.theme.LocalOotdDarkTheme
import com.ootd.ai.ui.theme.LocalOotdHighContrast
import com.ootd.ai.ui.theme.LocalOotdLayoutMetrics
import com.ootd.ai.ui.theme.OotdAccentIndigo
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdHairlineStrong
import com.ootd.ai.ui.theme.OotdInk
import com.ootd.ai.ui.theme.OotdLinen
import com.ootd.ai.ui.theme.OotdOnInk
import com.ootd.ai.ui.theme.OotdPaper
import com.ootd.ai.ui.theme.OotdRadius
import com.ootd.ai.ui.theme.OotdSpacing
import com.ootd.ai.ui.theme.OotdTouchTarget
import com.ootd.ai.ui.theme.OotdWarmPeach
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlin.math.roundToInt

private enum class NativeRackMode {
    RACK_OVERVIEW,
    ITEM_FOCUS,
    PDP_VIEW
}

// 严格复刻参考视频的旗舰阻尼曲线，完整响应默认暖白画廊 / 暗夜曜石 / 盲人高对比纯黑×亮黄三态主题
private val RackEditorialEase = CubicBezierEasing(0.22f, 1f, 0.36f, 1f)
private val RackWallTop: Color @Composable get() = when {
    LocalOotdHighContrast.current -> Color(0xFF000000)
    LocalOotdDarkTheme.current -> Color(0xFF141922)
    else -> Color(0xFFF6F5F1)
}
private val RackWallMid: Color @Composable get() = when {
    LocalOotdHighContrast.current -> Color(0xFF000000)
    LocalOotdDarkTheme.current -> Color(0xFF0F131B)
    else -> Color(0xFFEFEFEC)
}
private val RackWallEdge: Color @Composable get() = when {
    LocalOotdHighContrast.current -> Color(0xFF0A0A0D)
    LocalOotdDarkTheme.current -> Color(0xFF0A0D12)
    else -> Color(0xFFE3E1DB)
}
private val RackInk: Color @Composable get() = when {
    LocalOotdHighContrast.current -> Color(0xFFFFFFFF)
    LocalOotdDarkTheme.current -> Color(0xFFF3F1EC)
    else -> Color(0xFF111317)
}
private val RackInkMuted: Color @Composable get() = when {
    LocalOotdHighContrast.current -> Color(0xFFFFEA75)
    LocalOotdDarkTheme.current -> Color(0xFFA6B0BD)
    else -> Color(0xFF6B7078)
}
private val RackSkyAccent: Color @Composable get() = when {
    LocalOotdHighContrast.current -> Color(0xFFFFD60A)
    else -> Color(0xFF8CCCF4)
}
private val RackIndigoInk: Color @Composable get() = when {
    LocalOotdHighContrast.current -> Color(0xFF000000)
    else -> Color(0xFF172540)
}
private val RackActionText: Color @Composable get() = when {
    LocalOotdHighContrast.current -> Color(0xFFFFD60A)
    LocalOotdDarkTheme.current -> Color(0xFF7CC2EC)
    else -> Color(0xFF172540)
}

/**
 * 衣序「On-the-Rack」原生数字衣架展厅（Jetpack Compose 60/120Hz）：
 * 1. RACK_OVERVIEW：拉丝银金属挂杆 + 7 件高清影棚抠图成衣侧面垂挂 + 手指点触/扫滑 340ms 手风琴拨开；
 * 2. ITEM_FOCUS：同画布浅景深虚化（背景衣架 scale 0.92 + blur 14dp + 同步横移）、420ms 真 3D Y 轴正反面翻转、
 *    错落垂吊配色挂签 + 400ms 自下而上羽化幕布换色（连点零闪烁）；
 * 3. PDP_VIEW：上下 50/50 高对比分屏详情页（纯黑 #0A0A0A 展示区 + 暖白 #F4F4F2 规格区），一键联动 3D 试衣间；
 * 4. 内置相册「+ 2D 挂衣」入口，用户可随时挑选手机里的 2D 衣服图即时挂上金属衣架。
 */
@Composable
fun RackShowroomScreen(
    onBack: () -> Unit,
    onTryOnGarment: (linkedAssetId: String) -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var items by remember { mutableStateOf(RackShowroomCatalog.defaultItems) }
    var mode by remember { mutableStateOf(NativeRackMode.RACK_OVERVIEW) }
    var expandedIndex by remember { mutableStateOf<Int?>(1) }
    var focusedIndex by remember { mutableIntStateOf(1) }
    var isBackFace by remember { mutableStateOf(false) }
    var selectedSize by remember { mutableStateOf("M") }
    var quantity by remember { mutableIntStateOf(1) }
    var bagCount by remember { mutableIntStateOf(0) }
    var addedFeedback by remember { mutableStateOf(false) }
    var showUpload2dDialog by remember { mutableStateOf(false) }
    var pendingUploadFrontUri by remember { mutableStateOf<Uri?>(null) }
    var pendingUploadBackUri by remember { mutableStateOf<Uri?>(null) }
    var pendingUploadTitle by remember { mutableStateOf("") }
    var pendingUploadSlot by remember { mutableStateOf("outerwear") }

    // 每件单品当前选中的配色下标
    val activeColorIndexMap = remember {
        mutableStateMapOf<String, Int>().apply {
            RackShowroomCatalog.defaultItems.forEach { put(it.id, 0) }
        }
    }

    // 底部自下而上羽化换色状态（支持连点无闪烁）
    var wipeBaseColorIdx by remember { mutableIntStateOf(0) }
    var wipeIncomingColorIdx by remember { mutableStateOf<Int?>(null) }
    val wipeProgress = remember { Animatable(0f) }

    // 轮播侧转 + 景深同步平移状态
    val carouselTwist = remember { Animatable(0f) }
    val carouselSlideX = remember { Animatable(0f) }
    val carouselAlpha = remember { Animatable(1f) }
    var carouselBusy by remember { mutableStateOf(false) }

    val frontPhotoPicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) pendingUploadFrontUri = uri
    }
    val backPhotoPicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) pendingUploadBackUri = uri
    }

    fun currentItem(): RackGarmentSpec = items[focusedIndex.coerceIn(0, items.lastIndex)]
    fun currentColorIndex(item: RackGarmentSpec): Int = (activeColorIndexMap[item.id] ?: 0).coerceIn(0, item.colorways.lastIndex)

    fun enterFocus(index: Int) {
        val safe = index.coerceIn(0, items.lastIndex)
        focusedIndex = safe
        expandedIndex = safe
        isBackFace = false
        val cwIdx = currentColorIndex(items[safe])
        wipeBaseColorIdx = cwIdx
        wipeIncomingColorIdx = null
        scope.launch { wipeProgress.snapTo(0f) }
        mode = NativeRackMode.ITEM_FOCUS
    }

    fun triggerColorWipe(targetIdx: Int) {
        val item = currentItem()
        val prevIdx = currentColorIndex(item)
        if (targetIdx == prevIdx || targetIdx !in item.colorways.indices) return
        scope.launch {
            // 若上一次羽化尚未结束，先立即提升为底图，保证连续快点零闪烁
            wipeIncomingColorIdx?.let { inFlight ->
                wipeBaseColorIdx = inFlight
            }
            activeColorIndexMap[item.id] = targetIdx
            wipeIncomingColorIdx = targetIdx
            wipeProgress.snapTo(0f)
            wipeProgress.animateTo(
                targetValue = 1f,
                animationSpec = tween(durationMillis = 400, easing = RackEditorialEase)
            )
            wipeBaseColorIdx = targetIdx
            wipeIncomingColorIdx = null
            wipeProgress.snapTo(0f)
        }
    }

    fun stepCarousel(direction: Int) {
        if (mode != NativeRackMode.ITEM_FOCUS || carouselBusy || items.size <= 1) return
        carouselBusy = true
        scope.launch {
            // 1. 当前主单品向侧边微转（±58°）并轻移淡出
            val exitJob1 = launch { carouselTwist.animateTo(direction * 58f, tween(210, easing = RackEditorialEase)) }
            val exitJob2 = launch { carouselSlideX.animateTo(-direction * 110f, tween(210, easing = RackEditorialEase)) }
            val exitJob3 = launch { carouselAlpha.animateTo(0f, tween(180)) }
            exitJob1.join(); exitJob2.join(); exitJob3.join()

            // 2. 切换焦点索引（背景虚化衣架会自动同步平移一格）
            val nextIdx = (focusedIndex + direction + items.size) % items.size
            focusedIndex = nextIdx
            expandedIndex = nextIdx
            isBackFace = false
            val cwIdx = currentColorIndex(items[nextIdx])
            wipeBaseColorIdx = cwIdx
            wipeIncomingColorIdx = null
            wipeProgress.snapTo(0f)

            // 3. 新单品从对侧带倾角滑入并回正对焦
            carouselTwist.snapTo(-direction * 58f)
            carouselSlideX.snapTo(direction * 110f)
            val enterJob1 = launch { carouselTwist.animateTo(0f, tween(340, easing = RackEditorialEase)) }
            val enterJob2 = launch { carouselSlideX.animateTo(0f, tween(340, easing = RackEditorialEase)) }
            val enterJob3 = launch { carouselAlpha.animateTo(1f, tween(280)) }
            enterJob1.join(); enterJob2.join(); enterJob3.join()
            carouselBusy = false
        }
    }

    BackHandler {
        when (mode) {
            NativeRackMode.PDP_VIEW -> mode = NativeRackMode.ITEM_FOCUS
            NativeRackMode.ITEM_FOCUS -> mode = NativeRackMode.RACK_OVERVIEW
            NativeRackMode.RACK_OVERVIEW -> onBack()
        }
    }

    val isFocus = mode == NativeRackMode.ITEM_FOCUS
    val isPdp = mode == NativeRackMode.PDP_VIEW

    // 共享空间画布动画参数
    val headerAlpha by animateFloatAsState(if (mode == NativeRackMode.RACK_OVERVIEW) 1f else 0f, tween(340, easing = RackEditorialEase), label = "hdrAlpha")
    val closeAlpha by animateFloatAsState(if (isFocus) 1f else 0f, tween(340, easing = RackEditorialEase), label = "closeAlpha")
    val railAlpha by animateFloatAsState(if (mode == NativeRackMode.RACK_OVERVIEW) 1f else 0f, tween(420, easing = RackEditorialEase), label = "railAlpha")
    val bgRackScale by animateFloatAsState(if (isFocus) 0.92f else 1f, tween(560, easing = RackEditorialEase), label = "bgScale")
    val bgRackAlpha by animateFloatAsState(if (isFocus) 0.30f else if (isPdp) 0f else 1f, tween(520, easing = RackEditorialEase), label = "bgAlpha")
    val bgRackBlur by animateDpAsState(if (isFocus) 14.dp else 0.dp, tween(540, easing = RackEditorialEase), label = "bgBlur")
    val bokehPanDp by animateDpAsState(
        targetValue = if (isFocus) ((items.lastIndex / 2f - focusedIndex) * 52f).dp else 0.dp,
        animationSpec = tween(480, easing = RackEditorialEase),
        label = "bokehPan"
    )
    val flipAngle by animateFloatAsState(
        targetValue = if (isBackFace) 180f else 0f,
        animationSpec = tween(420, easing = RackEditorialEase),
        label = "flip3d"
    )

    val rackIsDark = LocalOotdDarkTheme.current || LocalOotdHighContrast.current

    // 整个展厅外壳：V2 浅景深虚化白色大理石 + 右侧淡黄手风琴折页画廊背景（复刻概念图 05）
    Box(modifier = modifier.fillMaxSize()) {
        NordicGalleryStageBackdrop(
            variant = NordicStageVariant.RACK_BOKEH,
            show2dOakTurntable = false,
            showContactShadow = false,
            showRotationArc = false,
            modifier = Modifier.fillMaxSize()
        )

        // ================================================================
        // 主展厅空间画布（通过 LiquidGlassBackdropHost 为顶部轻雾化玻璃浮钮提供实时折射）
        // ================================================================
        LiquidGlassBackdropHost(
            modifier = Modifier
                .fillMaxSize()
                .navigationBarsPadding(),
            overlay = {
                // 1. 顶部画廊悬浮栏（复刻概念图 05：左侧轻雾玻璃返回圆钮 + 中央衬线 ON-THE-RACK + 右侧轻雾玻璃 正面 | 背面 胶囊）
                if (!isPdp) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .statusBarsPadding()
                            .padding(horizontal = OotdSpacing.Space200, vertical = OotdSpacing.Space150),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        LiquidGlassCircleButton(
                            onClick = {
                                if (isFocus) mode = NativeRackMode.RACK_OVERVIEW else onBack()
                            },
                            darkSurface = rackIsDark,
                            size = 44.dp,
                            elevation = 6.dp,
                            accessibilityLabel = if (isFocus) "返回衣架总览" else "返回上一页"
                        ) {
                            Text(
                                text = "‹",
                                fontSize = 22.sp,
                                fontWeight = FontWeight.Normal,
                                color = RackInk
                            )
                        }

                        Text(
                            text = "ON-THE-RACK",
                            fontFamily = FontFamily.Serif,
                            fontSize = 20.sp,
                            letterSpacing = 1.4.sp,
                            color = RackInk,
                            maxLines = 1
                        )

                        // 右上角轻雾玻璃「正面 | 背面」切换胶囊（概念图 05）
                        NordicFrontBackTopPill(
                            isBack = isBackFace,
                            darkSurface = rackIsDark,
                            onSelectBack = { backFlag ->
                                if (mode == NativeRackMode.RACK_OVERVIEW) {
                                    enterFocus(expandedIndex ?: focusedIndex)
                                }
                                isBackFace = backFlag
                            }
                        )
                    }
                }
            }
        ) {

            // 3. 共享浅橡木原木横杆 + 悬挂衣物层（在 Focus 态退至后景做真实浅景深虚化 + 同步平移）
            BoxWithConstraints(modifier = Modifier.fillMaxSize()) {
                val railTopY = maxHeight * 0.24f

                // 温润浅橡木水平衣杆（复刻概念图 05）
                if (railAlpha > 0.01f) {
                    NordicLightOakRail(
                        barHeight = 11.dp,
                        showShadow = true,
                        modifier = Modifier
                            .fillMaxWidth()
                            .offset(y = railTopY)
                            .alpha(railAlpha)
                    )
                }

                // 挂衣队列（支持手指左右横扫拨开 + 点选展开 + 再次点击进入聚焦）
                val scrollState = rememberScrollState()
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .offset(y = railTopY - 4.dp)
                        .graphicsLayer {
                            scaleX = bgRackScale
                            scaleY = bgRackScale
                            translationX = with(density) { bokehPanDp.toPx() }
                            alpha = bgRackAlpha
                        }
                        .blur(bgRackBlur),
                    contentAlignment = Alignment.TopCenter
                ) {
                    Row(
                        modifier = Modifier
                            .horizontalScroll(scrollState)
                            .padding(horizontal = 24.dp),
                        horizontalArrangement = Arrangement.spacedBy(4.dp, Alignment.CenterHorizontally),
                        verticalAlignment = Alignment.Top
                    ) {
                        items.forEachIndexed { idx, item ->
                            val cw = item.colorways[currentColorIndex(item)]
                            val isExpanded = mode == NativeRackMode.RACK_OVERVIEW && expandedIndex == idx
                            val hideFocusedOnBg = isFocus && focusedIndex == idx
                            RackSlotItem(
                                item = item,
                                colorway = cw,
                                isExpanded = isExpanded,
                                hiddenForFocus = hideFocusedOnBg,
                                onTap = {
                                    if (mode != NativeRackMode.RACK_OVERVIEW) return@RackSlotItem
                                    if (expandedIndex == idx) {
                                        enterFocus(idx)
                                    } else {
                                        expandedIndex = idx
                                        focusedIndex = idx
                                    }
                                }
                            )
                        }
                    }
                }

                // Overview 底部纯白圆角详情卡（概念图 05：分页点胶囊 + 标题·暖桃点 + 价格 + 版型标签 + 「加入衣橱」/「上台 3D 试穿」+ 保留 2D 挂衣入口）
                if (mode == NativeRackMode.RACK_OVERVIEW) {
                    val activeIdx = (expandedIndex ?: focusedIndex).coerceIn(0, items.lastIndex)
                    val activeItem = items[activeIdx]
                    val activeCw = activeItem.colorways[currentColorIndex(activeItem)]
                    Column(
                        modifier = Modifier
                            .align(Alignment.BottomCenter)
                            .fillMaxWidth(),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        // 分页小圆点胶囊 + 轻巧「+ 2D 挂衣」入口
                        Row(
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            LiquidGlassSurface(
                                darkSurface = rackIsDark,
                                elevation = 4.dp
                            ) {
                                Row(
                                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
                                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    items.indices.forEach { dotIdx ->
                                        val sel = dotIdx == activeIdx
                                        Box(
                                            modifier = Modifier
                                                .size(if (sel) 7.dp else 5.dp)
                                                .clip(CircleShape)
                                                .background(if (sel) OotdAccentIndigo else RackInkMuted.copy(alpha = 0.42f))
                                                .clickable {
                                                    expandedIndex = dotIdx
                                                    focusedIndex = dotIdx
                                                }
                                        )
                                    }
                                }
                            }
                            LiquidGlassPillButton(
                                onClick = { showUpload2dDialog = true },
                                darkSurface = rackIsDark,
                                minHeight = 28.dp,
                                elevation = 4.dp,
                                contentPadding = PaddingValues(horizontal = 11.dp, vertical = 4.dp),
                                accessibilityLabel = "上传 2D 衣物图挂上衣架"
                            ) {
                                Text(
                                    text = "+ 2D 挂衣",
                                    fontSize = 11.sp,
                                    fontWeight = FontWeight.SemiBold,
                                    color = RackInk
                                )
                            }
                        }

                        // 底部 V3 白色头层真皮软包单品详情卡（暖象牙白微渐变 + 26dp 柔和圆角 + 内嵌 1px 压线滚边）
                        IvoryLeatherBottomSheet(
                            topCornerRadius = 26.dp,
                            pipingInset = 5.dp,
                            elevation = 12.dp,
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Column(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(horizontal = 20.dp, vertical = 14.dp),
                                verticalArrangement = Arrangement.spacedBy(10.dp)
                            ) {
                                // 顶栏拖拽小横条
                                Box(
                                    modifier = Modifier
                                        .align(Alignment.CenterHorizontally)
                                        .width(34.dp)
                                        .height(4.dp)
                                        .clip(RoundedCornerShape(50))
                                        .background(OotdHairlineStrong)
                                )
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.Top
                                ) {
                                    Column(
                                        modifier = Modifier.weight(1f),
                                        verticalArrangement = Arrangement.spacedBy(3.dp)
                                    ) {
                                        Row(
                                            verticalAlignment = Alignment.CenterVertically,
                                            horizontalArrangement = Arrangement.spacedBy(6.dp)
                                        ) {
                                            Text(
                                                text = activeItem.title,
                                                fontSize = 17.sp,
                                                fontWeight = FontWeight.Bold,
                                                color = OotdInk,
                                                maxLines = 1,
                                                overflow = TextOverflow.Ellipsis
                                            )
                                            Box(
                                                modifier = Modifier
                                                    .size(6.dp)
                                                    .clip(CircleShape)
                                                    .background(OotdWarmPeach)
                                            )
                                        }
                                        Text(
                                            text = "${selectedSize} 码 · ${activeCw.name} · ${activeItem.subtitle}",
                                            fontSize = 12.sp,
                                            color = RackInkMuted,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis
                                        )
                                    }
                                    Spacer(Modifier.width(10.dp))
                                    Text(
                                        text = activeItem.price,
                                        fontSize = 17.sp,
                                        fontWeight = FontWeight.Bold,
                                        color = OotdInk
                                    )
                                }

                                // 工艺/版型轻灰标签胶囊
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    listOf("适中版型", "微挺括", "春秋适穿").forEach { tag ->
                                        Surface(
                                            shape = RoundedCornerShape(OotdRadius.Pill),
                                            color = OotdLinen
                                        ) {
                                            Text(
                                                text = tag,
                                                fontSize = 11.sp,
                                                color = RackInkMuted,
                                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
                                            )
                                        }
                                    }
                                }

                                // 双按钮：左描边「加入衣橱」+ 右深牛仔蓝「上台 3D 试穿」
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                                ) {
                                    OutlinedButton(
                                        onClick = {
                                            focusedIndex = activeIdx
                                            val cwIdx = currentColorIndex(activeItem)
                                            wipeBaseColorIdx = cwIdx
                                            wipeIncomingColorIdx = null
                                            mode = NativeRackMode.PDP_VIEW
                                        },
                                        shape = RoundedCornerShape(OotdRadius.Pill),
                                        border = BorderStroke(1.dp, OotdHairlineStrong),
                                        modifier = Modifier
                                            .weight(1f)
                                            .height(48.dp)
                                    ) {
                                        Text(
                                            text = "加入衣橱",
                                            fontSize = 13.sp,
                                            fontWeight = FontWeight.SemiBold,
                                            color = OotdInk
                                        )
                                    }
                                    Button(
                                        onClick = { onTryOnGarment(activeItem.linkedAssetId) },
                                        shape = RoundedCornerShape(OotdRadius.Pill),
                                        colors = ButtonDefaults.buttonColors(
                                            containerColor = OotdAccentIndigo,
                                            contentColor = OotdOnInk
                                        ),
                                        modifier = Modifier
                                            .weight(1.15f)
                                            .height(48.dp)
                                    ) {
                                        Text(
                                            text = "上台 3D 试穿",
                                            fontSize = 13.sp,
                                            fontWeight = FontWeight.SemiBold
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // ================================================================
            // 4. ITEM_FOCUS 前景主角层（居中放大 + 3D Y轴翻面 + 错落吊牌 + 自下而上羽化换色）
            // ================================================================
            if (isFocus) {
                val item = currentItem()
                val activeCwIdx = currentColorIndex(item)
                val activeCw = item.colorways[activeCwIdx]
                val baseCw = item.colorways[wipeBaseColorIdx.coerceIn(0, item.colorways.lastIndex)]
                val incomingCw = wipeIncomingColorIdx?.let { item.colorways.getOrNull(it) }

                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .pointerInput(items.size) {
                            var totalDrag = 0f
                            detectHorizontalDragGestures(
                                onDragStart = { totalDrag = 0f },
                                onHorizontalDrag = { _, dragAmount -> totalDrag += dragAmount },
                                onDragEnd = {
                                    if (totalDrag < -72f) stepCarousel(1)
                                    else if (totalDrag > 72f) stepCarousel(-1)
                                }
                            )
                        }
                ) {
                    // 右上方错落垂吊配色挂签（细绳直连屏幕顶边 + 钟摆微摆）
                    if (item.colorways.size > 1) {
                        Row(
                            modifier = Modifier
                                .align(Alignment.TopEnd)
                                .padding(end = 22.dp),
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                            verticalAlignment = Alignment.Top
                        ) {
                            val dropHeights = listOf(88.dp, 108.dp, 126.dp)
                            item.colorways.forEachIndexed { cwIdx, cw ->
                                HangingSwatchTag(
                                    colorway = cw,
                                    selected = cwIdx == activeCwIdx,
                                    stringHeight = dropHeights[cwIdx % dropHeights.size],
                                    onClick = { triggerColorWipe(cwIdx) }
                                )
                            }
                        }
                    }

                    // 左右极简光学液态玻璃圆形轮播箭头按钮（48dp 标准无障碍热区）
                    LiquidGlassCircleButton(
                        onClick = { stepCarousel(-1) },
                        accessibilityLabel = "切换上一件成衣",
                        darkSurface = rackIsDark,
                        size = OotdTouchTarget.Min,
                        elevation = 8.dp,
                        modifier = Modifier
                            .align(Alignment.CenterStart)
                            .padding(start = OotdSpacing.Space150)
                    ) {
                        Text("←", fontSize = 17.sp, fontWeight = FontWeight.Medium)
                    }

                    LiquidGlassCircleButton(
                        onClick = { stepCarousel(1) },
                        accessibilityLabel = "切换下一件成衣",
                        darkSurface = rackIsDark,
                        size = OotdTouchTarget.Min,
                        elevation = 8.dp,
                        modifier = Modifier
                            .align(Alignment.CenterEnd)
                            .padding(end = OotdSpacing.Space150)
                    ) {
                        Text("→", fontSize = 17.sp, fontWeight = FontWeight.Medium)
                    }

                    // 中央 3D 翻面单品展示 + 底部错峰控件
                    Column(
                        modifier = Modifier
                            .align(Alignment.Center)
                            .fillMaxWidth()
                            .padding(horizontal = 56.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(14.dp)
                    ) {
                        val density = LocalDensity.current.density
                        val showBackContent = flipAngle > 90f
                        val totalRotY = flipAngle + carouselTwist.value

                        Box(
                            modifier = Modifier
                                .fillMaxWidth()
                                .height(390.dp)
                                .graphicsLayer {
                                    rotationY = totalRotY
                                    translationX = carouselSlideX.value
                                    alpha = carouselAlpha.value
                                    cameraDistance = 14f * density
                                }
                                .clickable(
                                    indication = null,
                                    interactionSource = remember { MutableInteractionSource() }
                                ) { isBackFace = !isBackFace },
                            contentAlignment = Alignment.Center
                        ) {
                            // 背面旋转过 90° 时反旋 180° 确保文字与图案非镜像正向显示
                            Box(
                                modifier = Modifier
                                    .fillMaxSize()
                                    .graphicsLayer {
                                        rotationY = if (showBackContent) 180f else 0f
                                    },
                                contentAlignment = Alignment.Center
                            ) {
                                FeatheredColorWipeGarment(
                                    baseColorway = baseCw,
                                    incomingColorway = incomingCw,
                                    wipeProgress = wipeProgress.value,
                                    showBack = showBackContent,
                                    modifier = Modifier.fillMaxSize()
                                )
                            }
                        }

                        // 标题 + 配色
                        Text(
                            text = "${item.title}\n${activeCw.name} · ${item.price}",
                            fontSize = 13.5.sp,
                            fontWeight = FontWeight.ExtraBold,
                            letterSpacing = 1.4.sp,
                            lineHeight = 20.sp,
                            color = RackInk,
                            textAlign = TextAlign.Center
                        )

                        // FRONT / BACK 滑块胶囊
                        FrontBackSegmentedPill(
                            isBack = isBackFace,
                            onSelectBack = { isBackFace = it }
                        )

                        // SEE AVAILABILITY & 3D TRY-ON 光学液态玻璃操作胶囊
                        Row(
                            horizontalArrangement = Arrangement.spacedBy(OotdSpacing.Space150),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            LiquidGlassPillButton(
                                onClick = { mode = NativeRackMode.PDP_VIEW },
                                tone = LiquidGlassTone.CLEAR,
                                darkSurface = rackIsDark,
                                minHeight = OotdTouchTarget.CompactButton,
                                elevation = 6.dp,
                                contentPadding = PaddingValues(horizontal = OotdSpacing.Space200, vertical = OotdSpacing.Space100)
                            ) {
                                Text(
                                    text = "查看详情 ↗",
                                    fontSize = 11.5.sp,
                                    fontWeight = FontWeight.Bold,
                                    letterSpacing = 1.sp
                                )
                            }
                            LiquidGlassPillButton(
                                onClick = { onTryOnGarment(item.linkedAssetId) },
                                tone = LiquidGlassTone.OBSIDIAN_CTA,
                                darkSurface = rackIsDark,
                                minHeight = OotdTouchTarget.CompactButton,
                                elevation = 8.dp,
                                contentPadding = PaddingValues(horizontal = OotdSpacing.Space200, vertical = OotdSpacing.Space100)
                            ) {
                                Text(
                                    text = "3D 上身试穿 ↗",
                                    fontSize = 11.5.sp,
                                    fontWeight = FontWeight.Bold,
                                    letterSpacing = 1.sp
                                )
                            }
                        }
                    }
                }
            }

            // ================================================================
            // 5. PDP_VIEW 50/50 高对比分屏单品详情页（M3 自适应：宽屏左右 55/45 分屏，手机上下分屏）
            // ================================================================
            if (isPdp) {
                val layoutMetrics = LocalOotdLayoutMetrics.current
                val item = currentItem()
                val activeCwIdx = currentColorIndex(item)
                val activeCw = item.colorways[activeCwIdx]
                val baseCw = item.colorways[wipeBaseColorIdx.coerceIn(0, item.colorways.lastIndex)]
                val incomingCw = wipeIncomingColorIdx?.let { item.colorways.getOrNull(it) }

                @Composable
                fun PdpHeroPane(paneModifier: Modifier) {
                    Box(
                        modifier = paneModifier.background(Color(0xFF0A0A0A)),
                        contentAlignment = Alignment.Center
                    ) {
                        FeatheredColorWipeGarment(
                            baseColorway = baseCw,
                            incomingColorway = incomingCw,
                            wipeProgress = wipeProgress.value,
                            showBack = isBackFace,
                            modifier = Modifier
                                .fillMaxSize()
                                .padding(horizontal = OotdSpacing.Space300, vertical = OotdSpacing.Space150)
                        )
                        LiquidGlassSurface(
                            shape = RoundedCornerShape(OotdRadius.Pill),
                            darkSurface = true,
                            elevation = 8.dp,
                            modifier = Modifier
                                .align(Alignment.BottomCenter)
                                .padding(bottom = OotdSpacing.Space150)
                        ) {
                            Row {
                                listOf("正面" to false, "背面" to true).forEach { (lbl, backFlag) ->
                                    val active = isBackFace == backFlag
                                    Box(
                                        modifier = Modifier
                                            .clip(RoundedCornerShape(OotdRadius.Pill))
                                            .background(if (active) Color(0xFFF4F4F2) else Color.Transparent)
                                            .clickable { isBackFace = backFlag }
                                            .padding(horizontal = OotdSpacing.Space200, vertical = OotdSpacing.Space075)
                                    ) {
                                        Text(
                                            text = lbl,
                                            fontSize = 11.sp,
                                            fontWeight = FontWeight.Bold,
                                            color = if (active) Color(0xFF0A0A0A) else Color.White.copy(alpha = 0.8f)
                                        )
                                    }
                                }
                            }
                        }
                    }
                }

                @Composable
                fun PdpSpecPane(paneModifier: Modifier) {
                    val pdpSpecBg = if (LocalOotdHighContrast.current) Color(0xFF0E0E12)
                        else if (LocalOotdDarkTheme.current) Color(0xFF151A22)
                        else Color(0xFFF4F4F2)
                    val pdpActiveBg = if (LocalOotdHighContrast.current) Color(0xFFFFD60A)
                        else if (LocalOotdDarkTheme.current) Color(0xFFF3F1EC)
                        else Color(0xFF0A0A0A)
                    val pdpActiveFg = if (LocalOotdHighContrast.current || LocalOotdDarkTheme.current) Color(0xFF000000) else Color.White
                    Column(
                        modifier = paneModifier
                            .background(pdpSpecBg)
                            .verticalScroll(rememberScrollState())
                            .padding(horizontal = OotdSpacing.Space250, vertical = OotdSpacing.Space250),
                        verticalArrangement = Arrangement.spacedBy(OotdSpacing.Space200)
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.Top
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text("${item.skuCode} · ${item.category}", fontSize = 10.sp, letterSpacing = 1.5.sp, color = RackInkMuted)
                                Spacer(Modifier.height(3.dp))
                                Text(item.title, fontSize = 17.sp, fontWeight = FontWeight.ExtraBold, color = RackInk)
                                Text(item.subtitle, fontSize = 12.sp, color = RackInkMuted)
                            }
                            Text(item.price, fontSize = 17.sp, fontWeight = FontWeight.Bold, color = RackInk)
                        }

                        HorizontalDivider(color = RackInk.copy(alpha = 0.12f))

                        // COLOUR 矩形按钮组
                        Column(verticalArrangement = Arrangement.spacedBy(OotdSpacing.Space100)) {
                            Text("COLOUR — ${activeCw.name}", fontSize = 10.5.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.4.sp, color = RackInkMuted)
                            Row(
                                modifier = Modifier.horizontalScroll(rememberScrollState()),
                                horizontalArrangement = Arrangement.spacedBy(OotdSpacing.Space100)
                            ) {
                                item.colorways.forEachIndexed { idx, cw ->
                                    val sel = idx == activeCwIdx
                                    Surface(
                                        color = if (sel) pdpActiveBg else Color.Transparent,
                                        border = BorderStroke(1.dp, if (sel) pdpActiveBg else RackInk.copy(alpha = 0.28f)),
                                        modifier = Modifier.clickable { triggerColorWipe(idx) }
                                    ) {
                                        Row(
                                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                                            verticalAlignment = Alignment.CenterVertically,
                                            horizontalArrangement = Arrangement.spacedBy(6.dp)
                                        ) {
                                            Box(
                                                modifier = Modifier
                                                    .size(10.dp)
                                                    .clip(CircleShape)
                                                    .background(Color(cw.swatchHex))
                                                    .border(0.6.dp, Color.Gray.copy(alpha = 0.5f), CircleShape)
                                            )
                                            Text(
                                                text = cw.shortLabel,
                                                fontSize = 11.sp,
                                                fontWeight = FontWeight.Bold,
                                                color = if (sel) pdpActiveFg else RackInk
                                            )
                                        }
                                    }
                                }
                            }
                        }

                        // SIZE 网格 + 数量步进器
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(OotdSpacing.Space150),
                            verticalAlignment = Alignment.Bottom
                        ) {
                            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(OotdSpacing.Space100)) {
                                Text("SIZE", fontSize = 10.5.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.4.sp, color = RackInkMuted)
                                Row(horizontalArrangement = Arrangement.spacedBy(OotdSpacing.Space075)) {
                                    item.sizes.forEach { sz ->
                                        val sel = sz == selectedSize
                                        Box(
                                            modifier = Modifier
                                                .weight(1f)
                                                .height(40.dp)
                                                .background(if (sel) pdpActiveBg else Color.Transparent)
                                                .border(1.dp, if (sel) pdpActiveBg else RackInk.copy(alpha = 0.28f))
                                                .clickable { selectedSize = sz },
                                            contentAlignment = Alignment.Center
                                        ) {
                                            Text(sz, fontSize = 11.sp, fontWeight = FontWeight.Bold, color = if (sel) pdpActiveFg else RackInk)
                                        }
                                    }
                                }
                            }
                            Row(
                                modifier = Modifier
                                    .height(40.dp)
                                    .border(1.dp, RackInk.copy(alpha = 0.28f)),
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Box(Modifier.size(36.dp).clickable { quantity = (quantity - 1).coerceAtLeast(1) }, contentAlignment = Alignment.Center) {
                                    Text("−", fontWeight = FontWeight.Bold, color = RackInk)
                                }
                                Text("$quantity", fontSize = 12.5.sp, fontWeight = FontWeight.Bold, color = RackInk, modifier = Modifier.padding(horizontal = 8.dp))
                                Box(Modifier.size(36.dp).clickable { quantity = (quantity + 1).coerceAtMost(9) }, contentAlignment = Alignment.Center) {
                                    Text("+", fontWeight = FontWeight.Bold, color = RackInk)
                                }
                            }
                        }

                        // 全宽主操作 ADD TO CART + 一键 3D 试穿按钮
                        Button(
                            onClick = {
                                bagCount += quantity
                                addedFeedback = true
                                Toast.makeText(context, "已加入清单：${item.title} · ${activeCw.shortLabel} · $selectedSize × $quantity", Toast.LENGTH_SHORT).show()
                                scope.launch {
                                    delay(1400)
                                    addedFeedback = false
                                }
                            },
                            shape = RoundedCornerShape(2.dp),
                            colors = ButtonDefaults.buttonColors(
                                containerColor = if (addedFeedback) RackSkyAccent else pdpActiveBg,
                                contentColor = if (addedFeedback) RackIndigoInk else pdpActiveFg
                            ),
                            modifier = Modifier.fillMaxWidth().height(48.dp)
                        ) {
                            Text(
                                text = if (addedFeedback) "已加入心愿清单 ($quantity) ✓" else "加入穿搭清单 · ADD TO BAG",
                                fontSize = 12.sp,
                                fontWeight = FontWeight.Bold,
                                letterSpacing = 1.4.sp
                            )
                        }

                        OutlinedButton(
                            onClick = { onTryOnGarment(item.linkedAssetId) },
                            shape = RoundedCornerShape(2.dp),
                            border = BorderStroke(1.dp, RackInk.copy(alpha = 0.36f)),
                            modifier = Modifier.fillMaxWidth().height(46.dp)
                        ) {
                            Text(
                                text = "进入 3D 试衣间上身试穿 ↗",
                                fontSize = 11.5.sp,
                                fontWeight = FontWeight.Bold,
                                letterSpacing = 1.2.sp,
                                color = RackActionText
                            )
                        }

                        Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
                            Text("工艺与 3D 适配说明", fontSize = 10.5.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp, color = RackInkMuted)
                            item.details.forEach { d ->
                                Text("•  $d", fontSize = 12.sp, lineHeight = 18.sp, color = RackInk.copy(alpha = 0.88f))
                            }
                        }
                    }
                }

                Column(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(Color(0xFF0A0A0A))
                ) {
                    // 极简哑黑顶栏（返回按钮采用暗色 70% 液态玻璃）
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .statusBarsPadding()
                            .padding(horizontal = OotdSpacing.Space150, vertical = OotdSpacing.Space100),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        LiquidGlassPillButton(
                            onClick = { mode = NativeRackMode.ITEM_FOCUS },
                            darkSurface = true,
                            minHeight = OotdTouchTarget.CompactButton,
                            elevation = 6.dp,
                            contentPadding = PaddingValues(horizontal = OotdSpacing.Space150, vertical = OotdSpacing.Space075)
                        ) {
                            Text("← 返回衣架", color = Color(0xFFF4F4F2), fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold)
                        }
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            Image(
                                painter = painterResource(id = R.drawable.mascot_bunny),
                                contentDescription = null,
                                modifier = Modifier.size(20.dp).clip(CircleShape),
                                contentScale = ContentScale.Crop
                            )
                            Surface(color = RackSkyAccent, shape = RoundedCornerShape(3.dp)) {
                                Text(
                                    text = "OOTD",
                                    color = RackIndigoInk,
                                    fontSize = 10.sp,
                                    fontWeight = FontWeight.Black,
                                    letterSpacing = 1.6.sp,
                                    modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp)
                                )
                            }
                        }
                        Text(
                            text = "清单 ($bagCount)",
                            color = Color(0xFFF4F4F2),
                            fontSize = 11.sp,
                            fontWeight = FontWeight.SemiBold,
                            modifier = Modifier.padding(end = 6.dp)
                        )
                    }

                    if (layoutMetrics.useDualPane) {
                        Row(modifier = Modifier.fillMaxWidth().weight(1f)) {
                            PdpHeroPane(Modifier.weight(0.55f).fillMaxHeight())
                            PdpSpecPane(Modifier.weight(0.45f).fillMaxHeight())
                        }
                    } else {
                        PdpHeroPane(Modifier.fillMaxWidth().weight(0.47f))
                        PdpSpecPane(Modifier.fillMaxWidth().weight(0.53f))
                    }
                }
            }
        }

        // 仅在 PDP_VIEW 保留细条品牌标记，Overview / Focus 按概念图 05 保持干净纯白底卡与画廊留白
        if (isPdp) {
            PersistentRackMarquee(
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .navigationBarsPadding()
            )
        }
    }

    // 「+ 2D 挂衣」本地选图弹窗（支持用户用自己的 2D 衣服图直接挂上软件里的金属衣架！）
    if (showUpload2dDialog) {
        AlertDialog(
            onDismissRequest = { showUpload2dDialog = false },
            title = { Text("上传 2D 衣服图挂上衣架", fontWeight = FontWeight.Bold, fontSize = 16.sp) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(
                        text = "选择相册里的透明底 PNG 或干净纯色衣服照（正面必填、背面可选），会立刻挂到衣架展厅支持拨开、3D 翻面与试穿。",
                        fontSize = 12.5.sp,
                        lineHeight = 18.sp,
                        color = RackInkMuted
                    )
                    OutlinedTextField(
                        value = pendingUploadTitle,
                        onValueChange = { pendingUploadTitle = it },
                        label = { Text("单品名称（如 MY HOODIE）") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth()
                    )
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf("outerwear" to "外套", "inner_top" to "内搭", "bottom" to "下装").forEach { (slotVal, lbl) ->
                            val sel = pendingUploadSlot == slotVal
                            Surface(
                                color = if (sel) RackInk else Color.Transparent,
                                border = BorderStroke(1.dp, RackInk.copy(alpha = 0.25f)),
                                shape = RoundedCornerShape(8.dp),
                                modifier = Modifier.weight(1f).clickable { pendingUploadSlot = slotVal }
                            ) {
                                Box(Modifier.padding(vertical = 8.dp), contentAlignment = Alignment.Center) {
                                    Text(lbl, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = if (sel) Color.White else RackInk)
                                }
                            }
                        }
                    }
                    OutlinedButton(
                        onClick = { frontPhotoPicker.launch("image/*") },
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Text(if (pendingUploadFrontUri != null) "已选正面 2D 图 ✓（点此重选）" else "选择正面 2D 衣服图（必填）")
                    }
                    OutlinedButton(
                        onClick = { backPhotoPicker.launch("image/*") },
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Text(if (pendingUploadBackUri != null) "已选背面 2D 图 ✓（点此重选）" else "选择背面 2D 衣服图（可选）")
                    }
                }
            },
            confirmButton = {
                Button(
                    enabled = pendingUploadFrontUri != null,
                    onClick = {
                        val frontUri = pendingUploadFrontUri ?: return@Button
                        val linkedId = when (pendingUploadSlot) {
                            "bottom" -> "bottom-001"
                            "inner_top" -> "top-002"
                            else -> "outer-001"
                        }
                        val nextIdx = items.size
                        val newItem = RackGarmentSpec(
                            id = "custom-2d-${System.currentTimeMillis()}",
                            skuCode = "2D-0${nextIdx + 1}",
                            title = pendingUploadTitle.trim().ifBlank { "MY 2D GARMENT" }.uppercase(),
                            subtitle = "用户相册上传 2D 挂衣",
                            category = pendingUploadSlot.uppercase(),
                            price = "CUSTOM",
                            linkedAssetId = linkedId,
                            linkedSlot = pendingUploadSlot,
                            details = listOf(
                                "由用户本机相册上传的 2D 衣服图实时挂载到衣架",
                                if (pendingUploadBackUri != null) "已配置双面 2D 图片，支持 3D Y 轴真实翻面" else "单面 2D 图模式，随时可补充背面图片",
                                "支持一键跳转至 Filament 3D 试衣间进行全身搭配"
                            ),
                            colorways = listOf(
                                RackColorwaySpec(
                                    id = "orig",
                                    name = "ORIGINAL 2D",
                                    shortLabel = "2D",
                                    swatchHex = 0xFF242830,
                                    inkHex = 0xFFFFFFFF,
                                    customFrontUri = frontUri,
                                    customBackUri = pendingUploadBackUri
                                )
                            ),
                            isUserUploaded = true
                        )
                        items = items + newItem
                        activeColorIndexMap[newItem.id] = 0
                        pendingUploadFrontUri = null
                        pendingUploadBackUri = null
                        pendingUploadTitle = ""
                        showUpload2dDialog = false
                        enterFocus(nextIdx)
                        Toast.makeText(context, "已挂上金属衣架：${newItem.title}", Toast.LENGTH_SHORT).show()
                    }
                ) { Text("挂上衣架") }
            },
            dismissButton = {
                TextButton(onClick = { showUpload2dDialog = false }) { Text("取消") }
            }
        )
    }
}

@Composable
private fun RackSlotItem(
    item: RackGarmentSpec,
    colorway: RackColorwaySpec,
    isExpanded: Boolean,
    hiddenForFocus: Boolean,
    onTap: () -> Unit
) {
    val context = LocalContext.current
    var sideBmp by remember(colorway.sideAsset, colorway.customFrontUri) { mutableStateOf<ImageBitmap?>(null) }
    var frontBmp by remember(colorway.frontAsset, colorway.customFrontUri) { mutableStateOf<ImageBitmap?>(null) }

    LaunchedEffect(colorway.sideAsset, colorway.frontAsset, colorway.customFrontUri) {
        frontBmp = when {
            colorway.customFrontUri != null -> RackBitmapLoader.loadUri(context, colorway.customFrontUri)
            colorway.frontAsset != null -> RackBitmapLoader.loadAsset(context, colorway.frontAsset)
            else -> null
        }
        sideBmp = when {
            colorway.sideAsset != null -> RackBitmapLoader.loadAsset(context, colorway.sideAsset)
            else -> frontBmp
        }
    }

    val slotWidth by animateDpAsState(
        targetValue = if (isExpanded) 186.dp else 52.dp,
        animationSpec = tween(durationMillis = 340, easing = RackEditorialEase),
        label = "slotW"
    )
    val sideAlpha by animateFloatAsState(
        targetValue = if (isExpanded) 0f else 1f,
        animationSpec = tween(durationMillis = 150, easing = RackEditorialEase),
        label = "sideA"
    )
    val frontAlpha by animateFloatAsState(
        targetValue = if (isExpanded) 1f else 0f,
        animationSpec = tween(durationMillis = 240, delayMillis = 60, easing = RackEditorialEase),
        label = "frontA"
    )
    val frontScaleX by animateFloatAsState(
        targetValue = if (isExpanded) 1f else 0.35f,
        animationSpec = tween(durationMillis = 340, easing = RackEditorialEase),
        label = "frontSX"
    )

    Column(
        modifier = Modifier
            .width(slotWidth)
            .alpha(if (hiddenForFocus) 0f else 1f)
            .clickable(
                indication = null,
                interactionSource = remember { MutableInteractionSource() },
                onClick = onTap
            ),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(290.dp),
            contentAlignment = Alignment.TopCenter
        ) {
            sideBmp?.let { bmp ->
                Image(
                    bitmap = bmp,
                    contentDescription = item.title,
                    contentScale = ContentScale.Fit,
                    alignment = Alignment.TopCenter,
                    modifier = Modifier
                        .fillMaxSize()
                        .alpha(sideAlpha)
                )
            }
            frontBmp?.let { bmp ->
                Image(
                    bitmap = bmp,
                    contentDescription = item.title,
                    contentScale = ContentScale.Fit,
                    alignment = Alignment.TopCenter,
                    modifier = Modifier
                        .fillMaxSize()
                        .graphicsLayer {
                            scaleX = frontScaleX
                            alpha = frontAlpha
                        }
                )
            }
        }

        // 展开后的精致标题与配色价签
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(top = 6.dp)
                .alpha(frontAlpha),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Text(
                text = item.title,
                fontSize = 10.sp,
                fontWeight = FontWeight.ExtraBold,
                letterSpacing = 1.sp,
                color = RackInk,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )
            Text(
                text = "${colorway.shortLabel} · ${item.price}",
                fontSize = 9.5.sp,
                fontWeight = FontWeight.Medium,
                letterSpacing = 1.sp,
                color = RackInkMuted,
                maxLines = 1
            )
        }
    }
}

/**
 * 像素锁定 + 自下而上羽化幕布换色渲染器（CompositingStrategy.Offscreen + BlendMode.DstIn）。
 * 从下摆（y=1.0）柔和羽化扫至领口（y=0.0），彻底还原原视频的丝滑染色过渡。
 */
@Composable
private fun FeatheredColorWipeGarment(
    baseColorway: RackColorwaySpec,
    incomingColorway: RackColorwaySpec?,
    wipeProgress: Float,
    showBack: Boolean,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    var baseBmp by remember(baseColorway, showBack) { mutableStateOf<ImageBitmap?>(null) }
    var incBmp by remember(incomingColorway, showBack) { mutableStateOf<ImageBitmap?>(null) }

    LaunchedEffect(baseColorway, showBack) {
        baseBmp = loadFaceBitmap(context, baseColorway, showBack)
    }
    LaunchedEffect(incomingColorway, showBack) {
        incBmp = incomingColorway?.let { loadFaceBitmap(context, it, showBack) }
    }

    Box(modifier = modifier, contentAlignment = Alignment.Center) {
        baseBmp?.let { bmp ->
            Image(
                bitmap = bmp,
                contentDescription = baseColorway.name,
                contentScale = ContentScale.Fit,
                modifier = Modifier.fillMaxSize()
            )
        }
        if (incomingColorway != null && incBmp != null && wipeProgress > 0.001f) {
            Image(
                bitmap = incBmp!!,
                contentDescription = incomingColorway.name,
                contentScale = ContentScale.Fit,
                modifier = Modifier
                    .fillMaxSize()
                    .graphicsLayer(compositingStrategy = CompositingStrategy.Offscreen)
                    .drawWithContent {
                        drawContent()
                        // 自下而上羽化遮罩：进度 0 -> 1 使透明/不透明边界从底部 1.14 升至顶部 -0.14
                        val feather = 0.14f
                        val edgeY = (1f + feather) - wipeProgress * (1f + feather * 2f)
                        val startStop = (edgeY - feather).coerceIn(0f, 1f)
                        val endStop = (edgeY + feather).coerceIn(0f, 1f)
                        drawRect(
                            brush = Brush.verticalGradient(
                                0f to Color.Transparent,
                                startStop to Color.Transparent,
                                endStop to Color.Black,
                                1f to Color.Black
                            ),
                            blendMode = BlendMode.DstIn
                        )
                    }
            )
        }
    }
}

private suspend fun loadFaceBitmap(
    context: android.content.Context,
    cw: RackColorwaySpec,
    showBack: Boolean
): ImageBitmap? {
    if (cw.customFrontUri != null) {
        val targetUri = if (showBack && cw.customBackUri != null) cw.customBackUri else cw.customFrontUri
        return RackBitmapLoader.loadUri(context, targetUri)
    }
    val path = if (showBack) (cw.backAsset ?: cw.frontAsset) else cw.frontAsset
    return path?.let { RackBitmapLoader.loadAsset(context, it) }
}

/**
 * 物理垂吊色卡吊牌：1dp 细绳直连顶边 + 顶孔 + 错落垂落高度 + 选中弹簧微摆。
 */
@Composable
private fun HangingSwatchTag(
    colorway: RackColorwaySpec,
    selected: Boolean,
    stringHeight: Dp,
    onClick: () -> Unit
) {
    val swayDeg by animateFloatAsState(
        targetValue = if (selected) 2.8f else 0f,
        animationSpec = spring(dampingRatio = 0.45f, stiffness = 260f),
        label = "tagSway"
    )
    Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        modifier = Modifier.graphicsLayer {
            rotationZ = swayDeg
            transformOrigin = TransformOrigin(0.5f, 0f)
        }
    ) {
        Box(
            modifier = Modifier
                .width(1.dp)
                .height(stringHeight)
                .background(RackInk.copy(alpha = 0.28f))
        )
        Box(
            modifier = Modifier
                .size(width = 34.dp, height = 74.dp)
                .clip(RoundedCornerShape(7.dp))
                .background(Color(colorway.swatchHex))
                .border(
                    width = if (selected) 2.dp else 1.dp,
                    color = if (selected) RackInk else RackInk.copy(alpha = 0.28f),
                    shape = RoundedCornerShape(7.dp)
                )
                .clickable(onClick = onClick),
            contentAlignment = Alignment.TopCenter
        ) {
            // 顶部圆孔
            Box(
                modifier = Modifier
                    .padding(top = 6.dp)
                    .size(5.5.dp)
                    .clip(CircleShape)
                    .background(RackWallMid)
                    .border(0.8.dp, RackInk.copy(alpha = 0.35f), CircleShape)
            )
            // 垂直简称色标
            Text(
                text = colorway.shortLabel.take(5),
                fontSize = 8.sp,
                fontWeight = FontWeight.ExtraBold,
                letterSpacing = 0.6.sp,
                color = Color(colorway.inkHex),
                maxLines = 1,
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .padding(bottom = 8.dp)
            )
        }
    }
}

@Composable
private fun NordicFrontBackTopPill(
    isBack: Boolean,
    darkSurface: Boolean,
    onSelectBack: (Boolean) -> Unit
) {
    val activeBg = if (LocalOotdHighContrast.current) Color(0xFFFFD60A) else OotdAccentIndigo
    val activeFg = if (LocalOotdHighContrast.current) Color.Black else Color.White
    LiquidGlassSurface(
        darkSurface = darkSurface,
        elevation = 6.dp
    ) {
        Row(
            modifier = Modifier.padding(3.dp),
            horizontalArrangement = Arrangement.spacedBy(2.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            listOf("正面" to false, "背面" to true).forEach { (label, backFlag) ->
                val active = isBack == backFlag
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(OotdRadius.Pill))
                        .background(if (active) activeBg else Color.Transparent)
                        .clickable { onSelectBack(backFlag) }
                        .padding(horizontal = 11.dp, vertical = 6.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = label,
                        fontSize = 11.5.sp,
                        fontWeight = if (active) FontWeight.Bold else FontWeight.Medium,
                        color = if (active) activeFg else RackInk
                    )
                }
            }
        }
    }
}

@Composable
private fun FrontBackSegmentedPill(
    isBack: Boolean,
    onSelectBack: (Boolean) -> Unit
) {
    val thumbOffset by animateDpAsState(
        targetValue = if (isBack) 86.dp else 0.dp,
        animationSpec = spring(dampingRatio = 0.72f, stiffness = 460f),
        label = "fbThumb"
    )
    val darkSurface = LocalOotdDarkTheme.current || LocalOotdHighContrast.current
    val thumbBg = if (LocalOotdHighContrast.current) Color(0xFFFFD60A) else RackInk
    val thumbFg = if (LocalOotdHighContrast.current || LocalOotdDarkTheme.current) Color(0xFF000000) else Color.White
    LiquidGlassSurface(
        shape = RoundedCornerShape(OotdRadius.Pill),
        cornerRadius = OotdRadius.Pill,
        darkSurface = darkSurface,
        elevation = 8.dp,
        modifier = Modifier
            .width(178.dp)
            .height(40.dp)
    ) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(3.dp)
        ) {
            Box(
                modifier = Modifier
                    .offset { IntOffset(thumbOffset.roundToPx(), 0) }
                    .width(86.dp)
                    .fillMaxHeight()
                    .clip(RoundedCornerShape(OotdRadius.Pill))
                    .background(thumbBg)
            )
            Row(modifier = Modifier.fillMaxSize()) {
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .fillMaxHeight()
                        .clickable(
                            indication = null,
                            interactionSource = remember { MutableInteractionSource() }
                        ) { onSelectBack(false) },
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = "FRONT",
                        fontSize = 10.5.sp,
                        fontWeight = FontWeight.Bold,
                        letterSpacing = 1.6.sp,
                        color = if (!isBack) thumbFg else RackInk
                    )
                }
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .fillMaxHeight()
                        .clickable(
                            indication = null,
                            interactionSource = remember { MutableInteractionSource() }
                        ) { onSelectBack(true) },
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = "BACK",
                        fontSize = 10.5.sp,
                        fontWeight = FontWeight.Bold,
                        letterSpacing = 1.6.sp,
                        color = if (isBack) thumbFg else RackInk
                    )
                }
            }
        }
    }
}

@Composable
private fun PersistentRackMarquee(modifier: Modifier = Modifier) {
    val transition = rememberInfiniteTransition(label = "rackMarquee")
    val scrollFrac by transition.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 18000, easing = LinearEasing),
            repeatMode = RepeatMode.Restart
        ),
        label = "marqueeShift"
    )
    val tickerChunk = "OOTD ATELIER SHOWROOM  •  ON-THE-RACK 3D GARMENT ARCHIVE  •  TAP TO PART & FLIP  •  2D PNG DROP-IN READY  •  "

    Box(
        modifier = modifier
            .fillMaxWidth()
            .height(28.dp)
            .background(RackSkyAccent)
            .clipToBounds(),
        contentAlignment = Alignment.CenterStart
    ) {
        val density = LocalDensity.current
        val unitPx = with(density) { 640.dp.toPx() }
        Row(
            modifier = Modifier.graphicsLayer {
                translationX = -(scrollFrac * unitPx)
            },
            verticalAlignment = Alignment.CenterVertically
        ) {
            repeat(3) {
                Text(
                    text = tickerChunk,
                    fontFamily = FontFamily.Monospace,
                    fontSize = 10.5.sp,
                    fontWeight = FontWeight.Bold,
                    letterSpacing = 1.5.sp,
                    color = RackIndigoInk,
                    maxLines = 1,
                    softWrap = false,
                    modifier = Modifier.width(640.dp)
                )
            }
        }
    }
}
