package com.ootd.ai.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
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
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.MutableIntState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ootd.ai.BuildConfig
import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.ApiException
import com.ootd.ai.data.CatalogApi
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.data.LocalAssetRepository
import com.ootd.ai.data.RecommendationRequest
import com.ootd.ai.data.RemotePackage
import com.ootd.ai.data.RemotePackageRepository
import com.ootd.ai.data.ServerEndpoint
import com.ootd.ai.data.ServerEndpointConfig
import com.ootd.ai.data.ServerEndpointPrefs
import com.ootd.ai.data.runCatchingNotCancelling
import com.ootd.ai.data.toActiveAssets
import dev.romainguy.kotlin.math.Float3
import io.github.sceneview.ModelLoadState
import io.github.sceneview.SceneView
import io.github.sceneview.node.ModelNode
import io.github.sceneview.rememberEngine
import io.github.sceneview.rememberFillLightNode
import io.github.sceneview.rememberMainLightNode
import io.github.sceneview.rememberModelLoadState
import io.github.sceneview.rememberModelLoader
import io.github.sceneview.loaders.ModelLoader
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * 加载模型：APK 内的资产（相对路径）走 SceneView 的资产加载；
 * 服务端下载到磁盘的包是绝对路径，必须用 File 直接读，
 * 否则 Filament 会把它当成 asset 名去查，必然失败。
 */
@Composable
private fun rememberModelState(modelLoader: ModelLoader, path: String?): ModelLoadState? {
    if (path.isNullOrEmpty()) return null
    if (!path.startsWith("/")) return rememberModelLoadState(modelLoader, path)

    var state by remember(path) { mutableStateOf<ModelLoadState?>(null) }
    LaunchedEffect(path) {
        state = null
        // Filament 引擎只能在它创建的那个线程（主线程）上用，放后台线程会直接 native 崩溃。
        state = runCatching { modelLoader.createModelInstance(java.io.File(path)) }
            .fold(
                onSuccess = { ModelLoadState.Ready(it) },
                onFailure = { ModelLoadState.Failed(it) }
            )
    }
    return state
}

/**
 * 三维试衣页。
 *
 * B02：从 assets/local-demo 加载本地包，手指拖动旋转、两件衣物切换。
 * B03：在旁边加远端目录入口 —— 拉 /v1/catalog、下载整包、校验 size 与 sha256，
 *      整版通过才切换；再接 /v1/recommendations 驱动换衣，展示理由与模式。
 */
/**
 * 把底层异常翻译成用户能看懂的一句话。
 *
 * 直接展示 t.message 会把 okhttp 内部对象名（如 Address@eeea04995）铺满屏幕，
 * 用户看不懂也帮不上忙。这里按类型分：网络类给中文结论，业务类保留服务端原话。
 */
private fun readableSyncError(t: Throwable): String = when (t) {
    // 业务错误：服务端明确回了状态码，原话有信息量，保留
    is ApiException -> t.message?.takeIf { it.isNotBlank() } ?: "服务端返回 HTTP ${t.code}"
    is java.net.UnknownHostException -> "找不到服务端地址，请检查网络"
    is java.net.ConnectException -> "连不上服务端"
    is java.net.SocketTimeoutException -> "连接服务端超时"
    is javax.net.ssl.SSLException -> "和服务端的安全连接建立失败"
    is java.io.IOException -> "网络连接中断"
    // 下载后的校验失败（缺文件、大小或哈希不符）自带可读说明
    is IllegalStateException -> t.message?.takeIf { it.isNotBlank() } ?: "资产校验没通过"
    else -> t.message?.trim()?.takeIf { it.isNotBlank() }
        ?.let { if (it.length > 60) it.take(60) + "…" else it }
        ?: "未知错误"
}

@Composable
fun TryOnScreen(onBack: () -> Unit) {

    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    val localRepository = remember { LocalAssetRepository(context) }
    var serverEndpoint by remember {
        mutableStateOf(
            ServerEndpointPrefs.load(
                context,
                BuildConfig.OOTD_API_BASE_URL,
                BuildConfig.OOTD_API_TOKEN
            )
        )
    }
    val api = remember(serverEndpoint) { CatalogApi(serverEndpoint.baseUrl, serverEndpoint.token) }
    val remoteRepository = remember(api) { RemotePackageRepository(context, api) }
    var showServerDialog by remember { mutableStateOf(false) }

    // 本地包：读不到就保持 null，不阻塞远端流程
    var localAssets by remember { mutableStateOf<ActiveAssets?>(null) }
    var localError by remember { mutableStateOf<String?>(null) }

    // 远端包
    var remoteAssets by remember { mutableStateOf<ActiveAssets?>(null) }
    var syncing by remember { mutableStateOf(false) }
    var syncStatus by remember { mutableStateOf<String?>(null) }
    var syncError by remember { mutableStateOf<String?>(null) }

    // 当前生效的一套资源
    var active by remember { mutableStateOf<ActiveAssets?>(null) }

    // 启动时落到内置素材的提示；远端同步成功后清空
    var offlineNotice by remember { mutableStateOf<String?>(null) }

    // E04：刚同步下来、还没确认上屏的包。上屏成功后才把它记成生效版本，
    // 否则一个「哈希对但解不开」的包会被记成生效版本，下次冷启动继续恢复它。
    var publishPending by remember { mutableStateOf<RemotePackage?>(null) }

    // E04：当前画面是不是「从本机恢复出来的」那一套。
    // 恢复出来的包如果解码失败，要允许退一次内置素材，不能把人晾在坏画面上。
    var usingRestored by remember { mutableStateOf(false) }

    // E04（P0-1 补完）：切新包之前手里那一套。新包要是画不出来，就回退到它。
    // 「失败保留旧人物、衣物、视角」不是靠祈祷，是靠真留着这一套。
    var previousActive by remember { mutableStateOf<ActiveAssets?>(null) }

    // R01：操作序号。手动换衣、切换目录都会让它 +1；
    // 在途的推荐响应回来后序号对不上就整条丢弃，不许改写当前画面。
    val operationSeq = remember { mutableIntStateOf(0) }

    LaunchedEffect(Unit) {
        // R04：先试离线冷启动恢复。走本地文件，不发任何网络请求，
        // 飞行模式下也能把上次生效的素材还原出来。
        // P0-2：用取消安全版 —— 页面被销毁时取消要能真正中止，不能被当成「没有可恢复的包」
        val restored = runCatchingNotCancelling { remoteRepository.restoreLast() }.getOrNull()
        if (restored != null) {
            val assets = restored.toActiveAssets()
            remoteAssets = assets
            active = assets
            usingRestored = true
            offlineNotice =
                "已从本机恢复上次生效的素材（${restored.catalog.catalogVersion}）。点「拉取目录」可检查更新"
            return@LaunchedEffect
        }

        // 没有可恢复的远端包，退回内置素材
        runCatching { localRepository.loadActiveAssets() }
            .onSuccess {
                localAssets = it
                if (active == null) {
                    active = it
                    // 启动这一轮不自动连服务端，先如实说明用的是内置素材，
                    // 免得用户看到一张陌生的人脸还不知道为什么
                    offlineNotice = "当前使用手机内置素材。连上服务端后，点「拉取目录」可切换为服务端素材"
                }
            }
            .onFailure { localError = it.message ?: "本地资产包读取失败" }
    }

    fun syncRemote(overrideRepo: RemotePackageRepository = remoteRepository) {
        if (syncing) return
        syncing = true
        syncError = null
        syncStatus = "准备中…"
        scope.launch {
            runCatchingNotCancelling {
                overrideRepo.sync(personId = "person-001") { syncStatus = it }
            }.onSuccess { pkg ->
                val assets = pkg.toActiveAssets()
                // E04：覆盖之前先把当前这套收好 —— 新包画不出来时要退回来。
                // 已经有待确认包时不覆盖：那说明手里这套本身就是没确认过的，
                // 拿它当「上一套可用素材」等于把坏的收藏起来。
                if (publishPending == null) previousActive = active
                remoteAssets = assets
                active = assets
                usingRestored = false
                offlineNotice = null
                // E04：先挂起「待确认」，等这一版真的上屏（人物 Ready）再落生效指针
                publishPending = pkg
                // R01：目录换了，之前发出去的推荐一律作废，避免旧目录的结果落到新画面上
                operationSeq.intValue++
                syncStatus = "已加载远端目录 ${pkg.catalog.catalogVersion}"
            }.onFailure { t ->
                // 失败：保留上一套资源与当前画面
                syncError = readableSyncError(t)
                syncStatus = null
            }
            syncing = false
        }
    }

    /** E04：人物和默认衣物都真的画出来了，才承认它是生效版本。重复调用无副作用。 */
    fun confirmVisible() {
        val pkg = publishPending ?: return
        publishPending = null
        // 这版已经确认，没有待回的旧版了
        previousActive = null
        scope.launch {
            runCatchingNotCancelling { remoteRepository.publishActive(pkg) }
                .onFailure { t ->
                    // P0-2：「提交失败不报同步成功」。
                    // 素材本身是好的（已经上屏了），失败的是「记住这一版」这件事，
                    // 所以画面不用回滚，但绝不能装作一切正常 —— 如实说清楚：
                    // 下次冷启动可能会回到上一版。
                    offlineNotice =
                        "素材已上屏，但记录生效版本失败（${t.message ?: "未知原因"}）。下次启动可能回到上一版"
                }
        }
    }

    /**
     * E04：这一套画不出来时，回到上一套能用的。
     *
     * 两种来源分开处理：
     * - 刚从本机恢复出来的包坏了 → 退手机内置素材（复核意见第 2 条）
     * - 刚同步下来、还没确认生效的包坏了 → 退同步之前那一套（P0-1）
     *
     * 两种情况都不写生效指针，所以下次冷启动仍然恢复上一版。
     * 已经确认生效的包不因一次渲染失败就丢弃 —— 那属于运行期问题，不是包的问题。
     */
    fun rollbackToSafe(reason: String) {
        if (publishPending == null && !usingRestored) return
        val previous = previousActive
        publishPending = null
        usingRestored = false
        previousActive = null
        scope.launch {
            val fallback = previous ?: runCatching { localRepository.loadActiveAssets() }.getOrNull()
            if (fallback == null) {
                localError = "$reason，而且没有可用的备用素材"
                return@launch
            }
            if (previous != null) {
                remoteAssets = previous
            } else {
                remoteAssets = null
                localAssets = fallback
            }
            active = fallback
            offlineNotice = "这套素材打不开（$reason），已回到上一套可用素材。点「拉取目录」可重新下载"
        }
    }

    val current = active

    Box(modifier = Modifier.fillMaxSize()) {
        when {
            current == null && localError != null && !syncing ->
                ManifestError(
                    message = localError ?: "",
                    onRetry = { syncRemote() },
                    onBack = onBack
                )

            current == null ->
                CenteredStatus(text = syncStatus ?: "正在读取资产…")

            else -> TryOnContent(
                assets = current,
                operationSeq = operationSeq,
                onBack = onBack,
                onSyncRemote = { syncRemote() },
                onOpenServerSettings = { showServerDialog = true },
                syncing = syncing,
                syncStatus = syncStatus,
                syncError = syncError,
                offlineNotice = offlineNotice,
                onSceneReady = { confirmVisible() },
                onSceneBroken = { rollbackToSafe(it) },
                onRecommend = { requestId, scene, preference, onResult ->
                    scope.launch {
                        // 网络请求必须离开主线程，否则 NetworkOnMainThreadException
                        val outcome = withContext(Dispatchers.IO) {
                            runCatching {
                                api.recommend(
                                    RecommendationRequest(
                                        requestId = requestId,
                                        personId = current.personId,
                                        catalogVersion = current.catalogVersion,
                                        scene = scene,
                                        preference = preference
                                    )
                                )
                            }
                        }
                        onResult(outcome)
                    }
                }
            )
        }

        if (showServerDialog) {
            ServerEndpointDialog(
                current = serverEndpoint,
                defaultUrl = BuildConfig.OOTD_API_BASE_URL,
                onDismiss = { showServerDialog = false },
                onSave = { rawUrl, rawToken, syncNow ->
                    val next = ServerEndpointPrefs.save(
                        context = context,
                        rawUrl = rawUrl,
                        rawToken = rawToken,
                        defaultUrl = BuildConfig.OOTD_API_BASE_URL,
                        defaultToken = BuildConfig.OOTD_API_TOKEN
                    )
                    serverEndpoint = next
                    showServerDialog = false
                    syncStatus = "已更新服务器地址：${next.baseUrl}"
                    syncError = null
                    if (syncNow) {
                        val nextRepo = RemotePackageRepository(
                            context,
                            CatalogApi(next.baseUrl, next.token)
                        )
                        syncRemote(nextRepo)
                    }
                },
                onReset = {
                    val next = ServerEndpointPrefs.reset(
                        context = context,
                        defaultUrl = BuildConfig.OOTD_API_BASE_URL,
                        defaultToken = BuildConfig.OOTD_API_TOKEN
                    )
                    serverEndpoint = next
                    showServerDialog = false
                    syncStatus = "已恢复默认服务器地址：${next.baseUrl}"
                    syncError = null
                }
            )
        }
    }
}

@Composable
private fun TryOnContent(
    assets: ActiveAssets,
    operationSeq: MutableIntState,
    onBack: () -> Unit,
    onSyncRemote: () -> Unit,
    onOpenServerSettings: () -> Unit,
    syncing: Boolean,
    syncStatus: String?,
    syncError: String?,
    offlineNotice: String?,
    /** E04：人物和默认衣物都真的画上屏了 —— 只有这时候才承认这一版资源生效。 */
    onSceneReady: () -> Unit,
    /** E04：这一套画不出来（人物或首件衣物）—— 由上层决定回到哪一套。 */
    onSceneBroken: (reason: String) -> Unit,
    onRecommend: (
        requestId: String,
        scene: String,
        preference: String,
        onResult: (Result<com.ootd.ai.data.RecommendationResult>) -> Unit
    ) -> Unit
) {
    val engine = rememberEngine()
    val modelLoader = rememberModelLoader(engine)
    val mainLightNode = rememberMainLightNode(engine) {
        intensity = 16_000f
        lightDirection = Float3(-0.35f, -0.55f, -0.75f)
    }
    val fillLightNode = rememberFillLightNode(engine) {
        intensity = 9_000f
        lightDirection = Float3(0.55f, -0.25f, 0.80f)
    }

    val garments = assets.garments
    val multiSlot = remember(garments) { LayeredOutfitState.isMultiSlot(garments) }
    val availableSlots = remember(garments) {
        LayeredOutfitState.SLOT_ORDER.filter { slot -> garments.any { it.slot == slot } }
    }

    var selection by remember(assets) { mutableStateOf(LayeredOutfitState.initialSelection(garments)) }
    var appliedSelection by remember(assets) { mutableStateOf(selection) }
    var activeSlot by remember(assets) {
        mutableStateOf(availableSlots.firstOrNull() ?: LayeredOutfitState.SLOT_INNER_TOP)
    }
    var garmentError by remember { mutableStateOf<String?>(null) }
    var rollbackGuard by remember { mutableStateOf(false) }
    var sceneRetry by remember { mutableIntStateOf(0) }

    // 推荐状态
    var sceneText by remember { mutableStateOf("上班") }
    var preferenceText by remember { mutableStateOf("优先浅色") }
    var recommending by remember { mutableStateOf(false) }
    var recommendation by remember { mutableStateOf<com.ootd.ai.data.RecommendationResult?>(null) }
    var recommendationError by remember { mutableStateOf<String?>(null) }

    val garmentsById = remember(garments) { garments.associateBy { it.assetId } }

    key(assets, sceneRetry) {
        val personState = rememberModelState(modelLoader, assets.personPath)
        val innerReq = selection.idFor(LayeredOutfitState.SLOT_INNER_TOP)?.let { garmentsById[it] }
        val bottomReq = selection.idFor(LayeredOutfitState.SLOT_BOTTOM)?.let { garmentsById[it] }
        val outerReq = selection.idFor(LayeredOutfitState.SLOT_OUTERWEAR)?.let { garmentsById[it] }
        val fallbackSingleReq = if (!multiSlot) {
            selection.slotAssignments.values.firstOrNull()?.let { garmentsById[it] }
        } else null

        val innerState = rememberModelState(modelLoader, (innerReq ?: fallbackSingleReq)?.path)
        val bottomState = rememberModelState(modelLoader, bottomReq?.path)
        val outerState = rememberModelState(modelLoader, outerReq?.path)

        // R02：按槽位记住已生效衣物模型实例，切换加载期间保留当前层衣物，防闪烁。
        var appliedStates by remember { mutableStateOf<Map<String, ModelLoadState.Ready>>(emptyMap()) }

        // E04（P0-1 补完）：判据是「真的画出来了」，人物和至少一件衣物 Ready 才承认生效。
        var garmentVerified by remember { mutableStateOf(false) }

        LaunchedEffect(personState) {
            when (personState) {
                is ModelLoadState.Failed -> onSceneBroken("人物模型解不开")
                else -> Unit
            }
        }

        // 两条都成立才放行：人物 Ready + 衣物 Ready
        LaunchedEffect(personState, garmentVerified) {
            val personReady = personState is ModelLoadState.Ready
            if (PublishGate.shouldPublish(personReady = personReady, garmentReady = garmentVerified)) {
                onSceneReady()
            }
        }

        @Composable
        fun ObserveSlotState(slotKey: String, reqGarment: GarmentOption?, state: ModelLoadState?) {
            LaunchedEffect(state, reqGarment?.assetId) {
                if (rollbackGuard) return@LaunchedEffect
                if (reqGarment == null) {
                    appliedStates = appliedStates - slotKey
                    appliedSelection = LayeredOutfitState.clearSlot(appliedSelection, slotKey)
                    return@LaunchedEffect
                }
                when (state) {
                    is ModelLoadState.Ready -> {
                        garmentError = null
                        appliedStates = appliedStates + (slotKey to state)
                        appliedSelection = LayeredOutfitState.selectGarment(appliedSelection, reqGarment)
                        garmentVerified = true
                    }

                    is ModelLoadState.Failed -> {
                        val prevId = appliedSelection.idFor(slotKey)
                        if (prevId != null && prevId != reqGarment.assetId) {
                            garmentError = "${reqGarment.label} 加载失败（已保留当前衣物）：" +
                                (state.error.message ?: "无法识别的 glTF 错误")
                            rollbackGuard = true
                            val prevGarment = garmentsById[prevId]
                            if (prevGarment != null) {
                                selection = LayeredOutfitState.selectGarment(selection, prevGarment)
                            }
                        } else if (appliedStates.isEmpty()) {
                            onSceneBroken("衣物模型解不开")
                        } else {
                            garmentError = "${reqGarment.label} 加载失败：" +
                                (state.error.message ?: "无法识别的 glTF 错误")
                            selection = LayeredOutfitState.clearSlot(selection, slotKey)
                        }
                    }

                    else -> Unit
                }
            }
        }

        if (multiSlot) {
            ObserveSlotState(LayeredOutfitState.SLOT_INNER_TOP, innerReq, innerState)
            ObserveSlotState(LayeredOutfitState.SLOT_BOTTOM, bottomReq, bottomState)
            ObserveSlotState(LayeredOutfitState.SLOT_OUTERWEAR, outerReq, outerState)
        } else {
            val singleSlot = fallbackSingleReq?.slot ?: LayeredOutfitState.SLOT_INNER_TOP
            ObserveSlotState(singleSlot, fallbackSingleReq, innerState)
        }

        LaunchedEffect(selection) {
            if (rollbackGuard) rollbackGuard = false
        }

        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(
                    Brush.verticalGradient(
                        colors = listOf(
                            Color(0xFF2B313D),
                            Color(0xFF1E232D),
                            Color(0xFF141820)
                        )
                    )
                )
        ) {
            SceneView(
                modifier = Modifier.fillMaxSize(),
                engine = engine,
                modelLoader = modelLoader,
                isOpaque = false,
                framingPadding = 0.08f,
                contentPadding = PaddingValues(top = 64.dp, bottom = 256.dp),
                mainLightNode = mainLightNode,
                fillLightNode = fillLightNode
            ) {
                (personState as? ModelLoadState.Ready)?.let { ModelNode(modelInstance = it.instance) }
                // 按 layer 升序（L1 内搭/下装 -> L2 外套）挂载分层模型
                val renderOrder = if (multiSlot) {
                    listOf(
                        Triple(LayeredOutfitState.SLOT_BOTTOM, bottomReq, bottomState),
                        Triple(LayeredOutfitState.SLOT_INNER_TOP, innerReq, innerState),
                        Triple(LayeredOutfitState.SLOT_OUTERWEAR, outerReq, outerState)
                    )
                } else {
                    val singleSlot = fallbackSingleReq?.slot ?: LayeredOutfitState.SLOT_INNER_TOP
                    listOf(Triple(singleSlot, fallbackSingleReq, innerState))
                }
                renderOrder.forEach { (slotKey, reqG, slotState) ->
                    val nodeState = if (reqG != null) {
                        (slotState as? ModelLoadState.Ready) ?: appliedStates[slotKey]
                    } else {
                        null
                    }
                    nodeState?.let { ModelNode(modelInstance = it.instance) }
                }
            }

            if (personState is ModelLoadState.Loading || personState == null) {
                CenteredCard(text = "正在加载人物…")
            }

            (personState as? ModelLoadState.Failed)?.let { failed ->
                FailedCard(
                    title = "人物加载失败",
                    detail = failed.error.message ?: "无法读取 person 的 glb",
                    onRetry = { sceneRetry++ },
                    onBack = onBack
                )
            }

            OutlinedButton(
                onClick = onBack,
                shape = RoundedCornerShape(50),
                border = BorderStroke(1.dp, Color.White.copy(alpha = 0.55f)),
                colors = ButtonDefaults.outlinedButtonColors(contentColor = Color.White),
                contentPadding = PaddingValues(horizontal = 18.dp, vertical = 8.dp),
                modifier = Modifier.align(Alignment.TopStart).statusBarsPadding().padding(horizontal = 16.dp, vertical = 8.dp)
            ) { Text("返回", fontSize = 13.sp) }

            // 顶部右侧：资源来源 + 调试菜单。「拉取目录」这类入口原来是底部第三个按钮，
            // 衣服一多就被挤没了，现在收进右上角。
            var menuExpanded by remember { mutableStateOf(false) }
            Column(
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .padding(top = 44.dp, end = 12.dp),
                horizontalAlignment = Alignment.End
            ) {
                Text(
                    text = "${assets.sourceLabel} · ${assets.catalogVersion} · ${assets.poseId}",
                    color = Color.White,
                    style = MaterialTheme.typography.labelMedium,
                    modifier = Modifier
                        .background(Color.Black.copy(alpha = 0.45f))
                        .padding(horizontal = 8.dp, vertical = 4.dp)
                )
                Spacer(Modifier.height(6.dp))
                Box {
                    OutlinedButton(
                        onClick = { menuExpanded = true },
                        shape = RoundedCornerShape(50),
                        border = BorderStroke(1.dp, Color.White.copy(alpha = 0.55f)),
                        colors = ButtonDefaults.outlinedButtonColors(contentColor = Color.White),
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                        modifier = Modifier.background(Color.Black.copy(alpha = 0.45f))
                    ) { Text("⋯", fontSize = 15.sp, fontWeight = FontWeight.Bold) }
                    DropdownMenu(
                        expanded = menuExpanded,
                        onDismissRequest = { menuExpanded = false }
                    ) {
                        DropdownMenuItem(
                            text = { Text(if (syncing) "同步中…" else "拉取目录") },
                            enabled = !syncing,
                            onClick = {
                                menuExpanded = false
                                onSyncRemote()
                            }
                        )
                        DropdownMenuItem(
                            text = { Text("设置服务器地址") },
                            onClick = {
                                menuExpanded = false
                                onOpenServerSettings()
                            }
                        )
                        DropdownMenuItem(
                            text = { Text("返回首页") },
                            onClick = {
                                menuExpanded = false
                                onBack()
                            }
                        )
                    }
                }
            }

            Column(
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(topStart = 22.dp, topEnd = 22.dp))
                    .background(Color.Black.copy(alpha = 0.55f))
                    .padding(horizontal = 14.dp, vertical = 16.dp)
            ) {
                syncError?.let {
                    Text("远端同步失败：$it（已保留当前资源）",
                        color = Color(0xFFFF8A80), style = MaterialTheme.typography.bodySmall)
                    Spacer(Modifier.height(6.dp))
                }
                // 没有报错但用的是内置素材时，也要说清楚，别让用户以为是服务端的人
                if (syncError == null) {
                    offlineNotice?.let {
                        Text(it, color = Color(0xFFFFD54F), style = MaterialTheme.typography.bodySmall)
                        Spacer(Modifier.height(6.dp))
                    }
                }
                syncStatus?.let {
                    Text(it, color = Color.White.copy(alpha = 0.85f),
                        style = MaterialTheme.typography.bodySmall)
                    Spacer(Modifier.height(6.dp))
                }

                garmentError?.let {
                    Text(it, color = Color(0xFFFFD54F), style = MaterialTheme.typography.bodySmall)
                    Spacer(Modifier.height(6.dp))
                }

                // 推荐：场合 + 偏好
                val fieldColors = OutlinedTextFieldDefaults.colors(
                    focusedTextColor = Color.White,
                    unfocusedTextColor = Color.White,
                    cursorColor = Color.White,
                    focusedBorderColor = Color.White.copy(alpha = 0.85f),
                    unfocusedBorderColor = Color.White.copy(alpha = 0.45f),
                    focusedLabelColor = Color.White.copy(alpha = 0.9f),
                    unfocusedLabelColor = Color.White.copy(alpha = 0.72f)
                )
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    OutlinedTextField(
                        value = sceneText,
                        onValueChange = { sceneText = it },
                        label = { Text("场合") },
                        singleLine = true,
                        colors = fieldColors,
                        modifier = Modifier.weight(1f)
                    )
                    OutlinedTextField(
                        value = preferenceText,
                        onValueChange = { preferenceText = it },
                        label = { Text("偏好") },
                        singleLine = true,
                        colors = fieldColors,
                        modifier = Modifier.weight(1f)
                    )
                    Button(
                        onClick = {
                            // R01：发请求前把序号与目录版本钉下来，回来时对不上就整条丢弃
                            val seqAtStart = operationSeq.intValue
                            val versionAtStart = assets.catalogVersion
                            val requestId = "req-" + java.util.UUID.randomUUID().toString().take(8)
                            recommending = true
                            recommendationError = null
                            onRecommend(requestId, sceneText, preferenceText) { result ->
                                recommending = false
                                // 期间手动换过衣、或切过目录 —— 这条结果已经失效
                                if (seqAtStart != operationSeq.intValue) {
                                    recommendationError =
                                        "这条推荐回来晚了（期间换过衣或目录），已忽略"
                                    return@onRecommend
                                }
                                result.onSuccess { r ->
                                    // 服务端回显了 request_id 就核对一遍，没回显则靠上面的序号兜底
                                    if (r.requestId.isNotBlank() && r.requestId != requestId) {
                                        recommendationError = "收到一条不匹配的推荐结果，已忽略"
                                        return@onSuccess
                                    }
                                    if (r.catalogVersion.isNotBlank() &&
                                        r.catalogVersion != versionAtStart
                                    ) {
                                        recommendationError =
                                            "推荐基于目录 ${r.catalogVersion}，当前已是 $versionAtStart，已忽略"
                                        return@onSuccess
                                    }
                                    recommendation = r
                                    if (r.isNoMatch) {
                                        recommendationError = r.reason.ifBlank { "没有合适的衣物" }
                                    } else {
                                        // P1：衣物是否在这次目录里，由 RecommendationGuard 统一判断，
                                        // 免得「这里查一遍、别处又查一遍」两套规则慢慢跑偏
                                        val reject = com.ootd.ai.data.RecommendationGuard.rejectReason(
                                            r,
                                            garments.map { it.assetId }.toSet()
                                        )
                                        if (reject != null) {
                                            recommendationError = "$reject，保持当前衣物"
                                        } else {
                                            garmentError = null
                                            rollbackGuard = false
                                            selection = LayeredOutfitState.applyRecommendation(
                                                selection,
                                                r,
                                                garments
                                            )
                                        }
                                    }
                                }.onFailure { t ->
                                    recommendationError = readableSyncError(t)
                                }
                            }
                        },
                        enabled = !recommending,
                        shape = RoundedCornerShape(12.dp),
                        contentPadding = PaddingValues(horizontal = 20.dp),
                        modifier = Modifier.height(56.dp)
                    ) {
                        if (recommending) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(18.dp),
                                strokeWidth = 2.dp,
                                color = Color.White
                            )
                        } else {
                            Text("推荐", fontSize = 14.sp, fontWeight = FontWeight.Medium)
                        }
                    }
                }

                recommendation?.let { r ->
                    Spacer(Modifier.height(6.dp))
                    Text(
                        text = (if (r.isMock) "【模拟推荐】" else "【AI 推荐】") + r.reason,
                        color = if (r.isMock) Color(0xFFFFD54F) else Color(0xFF80D8FF),
                        style = MaterialTheme.typography.bodySmall
                    )
                }
                recommendationError?.let {
                    Spacer(Modifier.height(6.dp))
                    Text(it, color = Color(0xFFFF8A80), style = MaterialTheme.typography.bodySmall)
                }

                Spacer(Modifier.height(8.dp))

                if (multiSlot) {
                    LayeredOutfitState.coverageNotice(selection, garments)?.let { notice ->
                        Text(
                            text = "分层覆盖：$notice",
                            color = Color(0xFFA5F3FC),
                            style = MaterialTheme.typography.bodySmall
                        )
                        Spacer(Modifier.height(6.dp))
                    }
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        availableSlots.forEach { slot ->
                            val isActiveTab = slot == activeSlot
                            val title = LayeredOutfitState.slotDisplayTitle(slot)
                            val mod = Modifier.weight(1f).heightIn(min = 36.dp)
                            if (isActiveTab) {
                                Button(
                                    onClick = { },
                                    shape = RoundedCornerShape(50),
                                    contentPadding = PaddingValues(horizontal = 8.dp, vertical = 4.dp),
                                    modifier = mod
                                ) { Text(title, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis) }
                            } else {
                                OutlinedButton(
                                    onClick = { activeSlot = slot },
                                    shape = RoundedCornerShape(50),
                                    border = BorderStroke(1.dp, Color.White.copy(alpha = 0.45f)),
                                    colors = ButtonDefaults.outlinedButtonColors(
                                        contentColor = Color.White.copy(alpha = 0.9f)
                                    ),
                                    contentPadding = PaddingValues(horizontal = 8.dp, vertical = 4.dp),
                                    modifier = mod
                                ) { Text(title, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis) }
                            }
                        }
                    }
                    Spacer(Modifier.height(8.dp))
                }

                val shownOptions = if (multiSlot) {
                    garments.filter { it.slot == activeSlot }
                } else {
                    garments
                }

                // 3 件及以上衣物走横向滚动：每件固定宽度，不再按数量均分把文字挤断。
                // 「拉取目录」是调试入口，已收进右上角菜单。
                LazyRow(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    if (multiSlot && activeSlot == LayeredOutfitState.SLOT_OUTERWEAR) {
                        item(key = "clear-outerwear") {
                            val noOuter = selection.idFor(LayeredOutfitState.SLOT_OUTERWEAR) == null
                            val mod = Modifier.width(120.dp).heightIn(min = 46.dp)
                            if (noOuter) {
                                Button(
                                    onClick = { },
                                    shape = RoundedCornerShape(12.dp),
                                    contentPadding = PaddingValues(horizontal = 6.dp),
                                    modifier = mod
                                ) {
                                    Text("不穿外套", maxLines = 2, fontSize = 12.sp,
                                        fontWeight = FontWeight.SemiBold, textAlign = TextAlign.Center)
                                }
                            } else {
                                OutlinedButton(
                                    onClick = {
                                        operationSeq.intValue++
                                        garmentError = null
                                        rollbackGuard = false
                                        selection = LayeredOutfitState.clearSlot(
                                            selection,
                                            LayeredOutfitState.SLOT_OUTERWEAR
                                        )
                                    },
                                    shape = RoundedCornerShape(12.dp),
                                    border = BorderStroke(1.dp, Color.White.copy(alpha = 0.45f)),
                                    colors = ButtonDefaults.outlinedButtonColors(
                                        contentColor = Color.White.copy(alpha = 0.92f)
                                    ),
                                    contentPadding = PaddingValues(horizontal = 6.dp),
                                    modifier = mod
                                ) {
                                    Text("脱掉外套", maxLines = 2, fontSize = 12.sp,
                                        textAlign = TextAlign.Center)
                                }
                            }
                        }
                    }
                    items(shownOptions, key = { it.assetId }) { g ->
                        val isCurrent = selection.idFor(g.slot) == g.assetId
                        val buttonModifier = Modifier
                            .width(132.dp)
                            .heightIn(min = 46.dp)
                        if (isCurrent) {
                            Button(
                                onClick = { },
                                shape = RoundedCornerShape(12.dp),
                                contentPadding = PaddingValues(horizontal = 6.dp),
                                modifier = buttonModifier
                            ) {
                                Text(g.label, maxLines = 3, overflow = TextOverflow.Ellipsis,
                                    fontSize = 12.sp, fontWeight = FontWeight.SemiBold,
                                    textAlign = TextAlign.Center)
                            }
                        } else {
                            OutlinedButton(
                                onClick = {
                                    // R01：手动换衣立刻作废在途的推荐，避免响应回来又把你选的换回去
                                    operationSeq.intValue++
                                    garmentError = null
                                    rollbackGuard = false
                                    selection = LayeredOutfitState.selectGarment(selection, g)
                                },
                                shape = RoundedCornerShape(12.dp),
                                border = BorderStroke(1.dp, Color.White.copy(alpha = 0.45f)),
                                colors = ButtonDefaults.outlinedButtonColors(
                                    contentColor = Color.White.copy(alpha = 0.92f)),
                                contentPadding = PaddingValues(horizontal = 6.dp),
                                modifier = buttonModifier
                            ) { Text(g.label, maxLines = 3, overflow = TextOverflow.Ellipsis,
                                fontSize = 12.sp, textAlign = TextAlign.Center) }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun CenteredStatus(text: String) {
    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            CircularProgressIndicator(modifier = Modifier.width(20.dp).height(20.dp))
            Spacer(Modifier.width(12.dp))
            Text(text)
        }
    }
}

@Composable
private fun CenteredCard(text: String) {
    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier
                .background(Color.Black.copy(alpha = 0.5f))
                .padding(horizontal = 16.dp, vertical = 12.dp)
        ) {
            CircularProgressIndicator(modifier = Modifier.width(18.dp).height(18.dp))
            Spacer(Modifier.width(10.dp))
            Text(text, color = Color.White)
        }
    }
}

@Composable
private fun FailedCard(
    title: String,
    detail: String,
    onRetry: () -> Unit,
    onBack: () -> Unit
) {
    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            modifier = Modifier
                .fillMaxWidth(0.85f)
                .background(Color.Black.copy(alpha = 0.75f))
                .padding(20.dp)
        ) {
            Text(title, color = Color.White, style = MaterialTheme.typography.titleMedium)
            Spacer(Modifier.height(8.dp))
            Text(
                text = detail,
                color = Color.White.copy(alpha = 0.85f),
                style = MaterialTheme.typography.bodySmall,
                textAlign = TextAlign.Center
            )
            Spacer(Modifier.height(16.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Button(
                    onClick = onRetry,
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier.height(46.dp)
                ) { Text("重试", fontSize = 14.sp) }
                OutlinedButton(
                    onClick = onBack,
                    shape = RoundedCornerShape(12.dp),
                    border = BorderStroke(1.dp, Color.White.copy(alpha = 0.45f)),
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = Color.White),
                    modifier = Modifier.height(46.dp)
                ) { Text("返回", fontSize = 14.sp) }
            }
        }
    }
}

@Composable
private fun ManifestError(
    message: String,
    onRetry: () -> Unit,
    onBack: () -> Unit
) {
    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            modifier = Modifier.fillMaxWidth(0.9f).padding(24.dp)
        ) {
            Text("没有找到三维资产", style = MaterialTheme.typography.titleMedium)
            Spacer(Modifier.height(8.dp))
            Text(
                text = message,
                style = MaterialTheme.typography.bodySmall,
                textAlign = TextAlign.Center
            )
            Spacer(Modifier.height(16.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Button(
                    onClick = onRetry,
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier.height(46.dp)
                ) { Text("拉取服务端目录", fontSize = 14.sp) }
                OutlinedButton(
                    onClick = onBack,
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier.height(46.dp)
                ) { Text("返回", fontSize = 14.sp) }
            }
        }
    }
}

@Composable
private fun ServerEndpointDialog(
    current: ServerEndpoint,
    defaultUrl: String,
    onDismiss: () -> Unit,
    onSave: (rawUrl: String, rawToken: String, syncNow: Boolean) -> Unit,
    onReset: () -> Unit
) {
    var urlText by remember(current) { mutableStateOf(if (current.isCustomUrl) current.baseUrl else "") }
    var tokenText by remember(current) { mutableStateOf(if (current.isCustomToken) current.token else "") }
    var validationError by remember { mutableStateOf<String?>(null) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("设置服务器地址") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text(
                    text = "当前生效：${current.baseUrl}",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                OutlinedTextField(
                    value = urlText,
                    onValueChange = {
                        urlText = it
                        validationError = null
                    },
                    label = { Text("后端地址（留空用默认）") },
                    placeholder = { Text(defaultUrl.ifBlank { "https://example.ngrok-free.dev" }) },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = tokenText,
                    onValueChange = { tokenText = it },
                    label = { Text("访问令牌 Token（留空用默认）") },
                    placeholder = { Text("Bearer Token") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                validationError?.let { err ->
                    Text(
                        text = err,
                        color = MaterialTheme.colorScheme.error,
                        style = MaterialTheme.typography.bodySmall
                    )
                }
            }
        },
        confirmButton = {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                TextButton(onClick = onReset) { Text("恢复默认") }
                OutlinedButton(onClick = {
                    val err = ServerEndpointConfig.validateBaseUrl(urlText)
                    if (err != null) {
                        validationError = err
                    } else {
                        onSave(urlText, tokenText, false)
                    }
                }) { Text("仅保存") }
                Button(onClick = {
                    val err = ServerEndpointConfig.validateBaseUrl(urlText)
                    if (err != null) {
                        validationError = err
                    } else {
                        onSave(urlText, tokenText, true)
                    }
                }) { Text("保存并拉取") }
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("取消") }
        }
    )
}