package com.ootd.ai

import android.app.Activity
import android.graphics.BitmapFactory
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.ootd.ai.data.ActiveAssets
import com.ootd.ai.data.CatalogApi
import com.ootd.ai.data.CustomAssetStore
import com.ootd.ai.data.GarmentOption
import com.ootd.ai.data.LocalAssetRepository
import com.ootd.ai.data.OutfitLookbookStore
import com.ootd.ai.data.RemotePackageRepository
import com.ootd.ai.data.ServerEndpointPrefs
import com.ootd.ai.data.runCatchingNotCancelling
import com.ootd.ai.data.toActiveAssets
import com.ootd.ai.ui.CaptureGuideScreen
import com.ootd.ai.ui.HomeScreen
import com.ootd.ai.ui.LayeredOutfitState
import com.ootd.ai.ui.LookbookScreen
import com.ootd.ai.ui.TryOnLaunchConfig
import com.ootd.ai.ui.TryOnScreen
import com.ootd.ai.ui.WardrobeScreen
import com.ootd.ai.ui.components.OotdBookmarkIcon
import com.ootd.ai.ui.components.OotdCompassIcon
import com.ootd.ai.ui.components.OotdHangerIcon
import com.ootd.ai.ui.theme.AndroidTheme
import com.ootd.ai.ui.theme.OotdChampagneSoft
import com.ootd.ai.ui.theme.OotdHairline
import com.ootd.ai.ui.theme.OotdInkMuted
import com.ootd.ai.ui.theme.OotdNavy
import com.ootd.ai.ui.theme.OotdPaper
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

/**
 * 「衣序」主入口与三 Tab 工作室壳层：
 * - 灵感首页（场景卡 + 3D 入口 + 三步引导）
 * - 数字衣橱（L1/L2 分槽位成衣展示与一键试穿）
 * - 搭配灵感集（精选与收藏穿搭一键上身）
 * - 全屏 3D 试衣工作室（TryOnScreen）与 3D 采集引导（CaptureGuideScreen）
 */
private sealed interface AppRoute {
    data object MainShell : AppRoute
    data class TryOn(val config: TryOnLaunchConfig = TryOnLaunchConfig()) : AppRoute
    data object CaptureGuide : AppRoute
}

private enum class MainTab(val title: String) {
    HOME("灵感"),
    WARDROBE("衣橱"),
    LOOKBOOK("搭配")
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            AndroidTheme {
                OotdAppRoot()
            }
        }
    }
}

@Composable
private fun OotdAppRoot() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var route by remember { mutableStateOf<AppRoute>(AppRoute.MainShell) }
    var currentTab by remember { mutableStateOf(MainTab.HOME) }

    val lookbookStore = remember(context) { OutfitLookbookStore(context) }
    val localRepo = remember(context) { LocalAssetRepository(context) }
    val customStore = remember(context) { CustomAssetStore(context) }

    var activeAssets by remember { mutableStateOf<ActiveAssets?>(null) }
    var customThumbMap by remember { mutableStateOf(customStore.thumbnailFileMap()) }
    var customMetaMap by remember { mutableStateOf(customStore.visualMetaMap()) }
    var customPersons by remember { mutableStateOf(customStore.loadAll().filter { it.assetType == "person" }) }
    var lookbookOutfits by remember { mutableStateOf(lookbookStore.loadAll()) }
    var syncing by remember { mutableStateOf(false) }
    var syncMsg by remember { mutableStateOf<String?>(null) }
    var syncErr by remember { mutableStateOf<String?>(null) }

    fun refreshShellSnapshot() {
        lookbookOutfits = lookbookStore.loadAll()
        customThumbMap = customStore.thumbnailFileMap()
        customMetaMap = customStore.visualMetaMap()
        customPersons = customStore.loadAll().filter { it.assetType == "person" }
        scope.launch {
            val endpoint = ServerEndpointPrefs.load(context, BuildConfig.OOTD_API_BASE_URL, BuildConfig.OOTD_API_TOKEN)
            val remoteRepo = RemotePackageRepository(context, CatalogApi(endpoint.baseUrl, endpoint.token))
            val restored = runCatchingNotCancelling { remoteRepo.restoreLast() }.getOrNull()
            val base = restored?.toActiveAssets()
                ?: runCatching { localRepo.loadActiveAssets() }.getOrNull()
            activeAssets = base?.let { customStore.mergeInto(it) }
        }
    }

    LaunchedEffect(Unit) {
        refreshShellSnapshot()
    }

    var lastBackPressMs by remember { mutableLongStateOf(0L) }
    BackHandler {
        when {
            route !is AppRoute.MainShell -> {
                route = AppRoute.MainShell
                refreshShellSnapshot()
            }
            currentTab != MainTab.HOME -> {
                currentTab = MainTab.HOME
            }
            else -> {
                val now = System.currentTimeMillis()
                if (now - lastBackPressMs < 2000L) {
                    (context as? Activity)?.finish()
                } else {
                    lastBackPressMs = now
                    Toast.makeText(context, "再按一次返回退出衣序", Toast.LENGTH_SHORT).show()
                }
            }
        }
    }

    fun syncRemoteFromShell() {
        if (syncing) return
        syncing = true
        syncErr = null
        syncMsg = "正在连接服务端…"
        scope.launch {
            val endpoint = ServerEndpointPrefs.load(context, BuildConfig.OOTD_API_BASE_URL, BuildConfig.OOTD_API_TOKEN)
            val repo = RemotePackageRepository(context, CatalogApi(endpoint.baseUrl, endpoint.token))
            runCatchingNotCancelling {
                repo.sync(personId = "person-001") { syncMsg = it }
            }.onSuccess { pkg ->
                activeAssets = customStore.mergeInto(pkg.toActiveAssets())
                syncMsg = "已同步云端衣橱（共 ${pkg.catalog.garments.size} 件）"
            }.onFailure { t ->
                syncErr = t.message?.takeIf { it.isNotBlank() } ?: "连接服务端失败"
                syncMsg = null
            }
            syncing = false
        }
    }

    when (val r = route) {
        is AppRoute.TryOn -> TryOnScreen(
            onBack = {
                route = AppRoute.MainShell
                refreshShellSnapshot()
            },
            launchConfig = r.config
        )

        is AppRoute.CaptureGuide -> CaptureGuideScreen(
            onBack = {
                route = AppRoute.MainShell
                refreshShellSnapshot()
            }
        )

        is AppRoute.MainShell -> Scaffold(
            modifier = Modifier.fillMaxSize(),
            bottomBar = {
                Column {
                    HorizontalDivider(
                        thickness = 1.dp,
                        color = OotdHairline
                    )
                    NavigationBar(
                        containerColor = OotdPaper,
                        tonalElevation = 0.dp
                    ) {
                        MainTab.entries.forEach { tab ->
                            val selected = tab == currentTab
                            val iconColor = if (selected) OotdNavy else OotdInkMuted
                            NavigationBarItem(
                                selected = selected,
                                onClick = { currentTab = tab },
                                colors = NavigationBarItemDefaults.colors(
                                    selectedIconColor = OotdNavy,
                                    selectedTextColor = OotdNavy,
                                    indicatorColor = OotdChampagneSoft,
                                    unselectedIconColor = OotdInkMuted,
                                    unselectedTextColor = OotdInkMuted
                                ),
                                icon = {
                                    when (tab) {
                                        MainTab.HOME -> OotdCompassIcon(iconColor, Modifier.size(22.dp))
                                        MainTab.WARDROBE -> OotdHangerIcon(iconColor, Modifier.size(22.dp))
                                        MainTab.LOOKBOOK -> OotdBookmarkIcon(iconColor, filled = selected, modifier = Modifier.size(22.dp))
                                    }
                                },
                                label = { Text(tab.title) }
                            )
                        }
                    }
                }
            }
        ) { innerPadding ->
            when (currentTab) {
                MainTab.HOME -> HomeScreen(
                    onEnterTryOn = { route = AppRoute.TryOn(TryOnLaunchConfig()) },
                    onEnterCaptureGuide = { route = AppRoute.CaptureGuide },
                    onLaunchTryOnWithConfig = { cfg -> route = AppRoute.TryOn(cfg) },
                    onOpenWardrobe = { currentTab = MainTab.WARDROBE },
                    activeAssets = activeAssets,
                    savedLookCount = lookbookOutfits.size,
                    modifier = Modifier.padding(innerPadding)
                )

                MainTab.WARDROBE -> WardrobeScreen(
                    assets = activeAssets,
                    customThumbMap = customThumbMap,
                    customMetaMap = customMetaMap,
                    customPersons = customPersons,
                    syncing = syncing,
                    syncMessage = syncMsg,
                    syncError = syncErr,
                    onSyncRemote = { syncRemoteFromShell() },
                    onTryGarment = { g ->
                        route = AppRoute.TryOn(
                            TryOnLaunchConfig(
                                initialGarmentIds = listOf(g.assetId),
                                openAiTab = false
                            )
                        )
                    },
                    onOpenTryOn = { route = AppRoute.TryOn(TryOnLaunchConfig()) },
                    onCreateFromPhoto = { templateId, slot, displayName, chestOnly, photoUri, syncToServer ->
                        withContext(Dispatchers.IO) {
                            runCatching {
                                val base = activeAssets
                                    ?: throw IllegalStateException("请先等待衣橱基础资产加载完成")
                                val templatePath = base.garments.firstOrNull { it.assetId == templateId }?.path
                                    ?: base.garments.firstOrNull()?.path
                                    ?: throw IllegalStateException("找不到基础 3D 成衣模板")
                                val bmp = context.contentResolver.openInputStream(photoUri)?.use {
                                    BitmapFactory.decodeStream(it)
                                } ?: throw IllegalStateException("无法解码选择的衣服照片")

                                val created = customStore.createGarmentFromPhoto(
                                    templatePath = templatePath,
                                    photoBitmap = bmp,
                                    displayName = displayName,
                                    slot = slot,
                                    chestPrintOnly = chestOnly
                                )
                                bmp.recycle()
                                if (syncToServer) {
                                    val endpoint = ServerEndpointPrefs.load(context, BuildConfig.OOTD_API_BASE_URL, BuildConfig.OOTD_API_TOKEN)
                                    val api = CatalogApi(endpoint.baseUrl, endpoint.token)
                                    api.uploadAsset(
                                        personId = base.personId,
                                        assetType = "garment",
                                        displayName = displayName,
                                        slot = slot,
                                        tags = listOf("custom"),
                                        glbBytes = File(created.glbPath).readBytes()
                                    )
                                }
                                refreshShellSnapshot()
                                GarmentOption(
                                    assetId = created.assetId,
                                    label = created.displayName,
                                    path = created.glbPath,
                                    slot = created.slot,
                                    layer = if (created.slot == LayeredOutfitState.SLOT_OUTERWEAR) 2 else 1
                                )
                            }
                        }
                    },
                    onImportCustomGlb = { assetType, slot, displayName, glbUri, syncToServer ->
                        withContext(Dispatchers.IO) {
                            runCatching {
                                val raw = context.contentResolver.openInputStream(glbUri)?.use { it.readBytes() }
                                    ?: throw IllegalStateException("无法读取所选 .glb 文件")
                                val item = customStore.importCustomGlb(
                                    rawBytes = raw,
                                    assetType = assetType,
                                    displayName = displayName,
                                    slot = slot
                                )
                                if (syncToServer) {
                                    val endpoint = ServerEndpointPrefs.load(context, BuildConfig.OOTD_API_BASE_URL, BuildConfig.OOTD_API_TOKEN)
                                    val api = CatalogApi(endpoint.baseUrl, endpoint.token)
                                    val pid = activeAssets?.personId ?: "person-001"
                                    api.uploadAsset(
                                        personId = pid,
                                        assetType = assetType,
                                        displayName = displayName,
                                        slot = slot,
                                        tags = listOf("custom"),
                                        glbBytes = File(item.glbPath).readBytes()
                                    )
                                }
                                refreshShellSnapshot()
                                item.assetId
                            }
                        }
                    },
                    onActivateCustomPerson = { pid ->
                        customStore.setActivePerson(pid)
                        refreshShellSnapshot()
                    },
                    onDeleteCustomAsset = { aid ->
                        customStore.deleteItem(aid)
                        refreshShellSnapshot()
                    },
                    modifier = Modifier.padding(innerPadding)
                )

                MainTab.LOOKBOOK -> LookbookScreen(
                    outfits = lookbookOutfits,
                    assets = activeAssets,
                    customThumbMap = customThumbMap,
                    customMetaMap = customMetaMap,
                    onApplyOutfit = { outfit ->
                        route = AppRoute.TryOn(
                            TryOnLaunchConfig(
                                initialScene = outfit.scene.ifBlank { "上班" },
                                initialPreference = outfit.preference.ifBlank { "优先浅色" },
                                initialGarmentIds = outfit.garmentIds,
                                openAiTab = false
                            )
                        )
                    },
                    onDeleteOutfit = { id ->
                        lookbookOutfits = lookbookStore.deleteCustomOutfit(id)
                    },
                    onEnterTryOn = { route = AppRoute.TryOn(TryOnLaunchConfig()) },
                    modifier = Modifier.padding(innerPadding)
                )
            }
        }
    }
}
