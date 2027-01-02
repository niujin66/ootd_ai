package com.ootd.ai.ui.spatial

/**
 * 同房双焦点画廊当前主视觉焦点：
 * - [MANNEQUIN_FRONT]：前景 3D 试衣人台（100% 锐利）+ 斜后方左翼柔焦待命衣架；
 * - [RACK_FRONT]：前景选衣工作区（默认进入核心招牌「我的衣架」，顶栏可切「逛新衣」宫格流）+ 斜后方左翼退深虚化人台。
 */
enum class StageFocusMode {
    MANNEQUIN_FRONT,
    RACK_FRONT
}

/**
 * 切离人台后的顶部分段模式（默认进入核心招牌「我的衣架」）：
 * - [MY_WARDROBE_AI]：「我的衣架」（100% 保留核心浅橡木实体挂衣杆，并支持右上角 `⊞ 宫格 / ⌒ 衣架` 双视图）；
 * - [SHOP_NEW]：「逛新衣」（模拟网购平台双列商品宫格流，点击卡片触发 2D → 3D 破屏悬浮检视）。
 */
enum class RackContextMode {
    MY_WARDROBE_AI,
    SHOP_NEW
}

/**
 * 「我的衣架」内部双视图模式：
 * - [RACK_RAIL]：核心招牌浅橡木实体挂衣杆（`⌒ 衣架`，默认）；
 * - [GRID]：双列个人衣服总览宫格（`⊞ 宫格`，含录入新衣与清空待试新款）。
 */
enum class MyRackViewMode {
    RACK_RAIL,
    GRID
}

/**
 * 实体浅橡木挂衣杆内部双轨切换（滑到杆头右拉过 30% 屏宽丝滑惯性切态）：
 * - [MY_WARDROBE]：我的旧衣杆（个人数字衣橱）；
 * - [PENDING_NEW_AND_AI]：待试新款 & AI 推荐杆（承接从「逛新衣」挂进衣架的待试新款与 AI 精选混搭）。
 */
enum class PhysicalRailSource {
    MY_WARDROBE,
    PENDING_NEW_AND_AI
}

/**
 * 手势所有权严格隔离分区：
 * - [TURNTABLE_3D]：仅 3D 人台旋转与双指缩放（绝不触发衣架滑动/切态）；
 * - [RACK_RAIL]：仅浅橡木挂衣杆物理惯性横滑与边界过冲切杆；
 * - [GARMENT_GRID]：双列商品/衣橱宫格流纵向滚动与卡片点选；
 * - [LOCKED_TRANSITION]：环绕切换动画进行中，暂锁冲突手势。
 */
enum class GestureOwner {
    TURNTABLE_3D,
    RACK_RAIL,
    GARMENT_GRID,
    LOCKED_TRANSITION
}

/**
 * 同房双焦点空间画廊纯 Kotlin 不可变状态（零 Android Context 依赖，供 JVM 单测与 Compose 共享）。
 */
data class SpatialGalleryState(
    val focusMode: StageFocusMode = StageFocusMode.MANNEQUIN_FRONT,
    val rackMode: RackContextMode = RackContextMode.MY_WARDROBE_AI,
    val myRackViewMode: MyRackViewMode = MyRackViewMode.RACK_RAIL,
    val physicalRailSource: PhysicalRailSource = PhysicalRailSource.MY_WARDROBE,
    val pinnedShopGarmentIds: Set<String> = emptySet(),
    val pinnedShopSlotToAssetId: Map<String, String> = emptyMap(),
    val hungToRackShopIds: Set<String> = emptySet(),
    val orbitProgress: Float = 0f,
    val isOrbitTransitioning: Boolean = false,
    val rackFocusedIndex: Int = 0,
    val isBackFace: Boolean = false,
    val shopSearchQuery: String = "",
    val shopCategoryFilter: String = "all",
    val aiOccasion: String = "通勤"
) {
    val hasPinnedShopGarments: Boolean
        get() = pinnedShopGarmentIds.isNotEmpty()

    val hasHungShopGarments: Boolean
        get() = hungToRackShopIds.isNotEmpty()

    val totalPendingNewCount: Int
        get() = (pinnedShopGarmentIds + hungToRackShopIds).size

    val isShowingPhysicalRail: Boolean
        get() = focusMode == StageFocusMode.RACK_FRONT &&
            rackMode == RackContextMode.MY_WARDROBE_AI &&
            myRackViewMode == MyRackViewMode.RACK_RAIL
}

data class ClearShopPinsResult(
    val state: SpatialGalleryState,
    val clearedSlots: Set<String>,
    val clearedAssetIds: Set<String>,
    val clearedHungIds: Set<String> = emptySet()
)

/**
 * 同房双焦点画廊纯函数状态机：
 * 负责焦态切换互锁、手势所有权隔离、「我的衣架」双视图与木杆内部双模式、以及新旧混搭锚点与挂进衣架管理。
 */
object SpatialGalleryReducer {

    fun gestureOwnerFor(state: SpatialGalleryState): GestureOwner = when {
        state.isOrbitTransitioning -> GestureOwner.LOCKED_TRANSITION
        state.focusMode == StageFocusMode.MANNEQUIN_FRONT -> GestureOwner.TURNTABLE_3D
        state.rackMode == RackContextMode.MY_WARDROBE_AI &&
            state.myRackViewMode == MyRackViewMode.RACK_RAIL -> GestureOwner.RACK_RAIL
        else -> GestureOwner.GARMENT_GRID
    }

    /**
     * 触发「人台 ⇄ 选衣」环绕切态：
     * - 若已处于目标焦态且未在动画中，返回原状态（幂等）；
     * - 若正在环绕过渡中，默认互锁拒绝重入（避免状态撕裂）。
     */
    fun requestFocusMode(
        state: SpatialGalleryState,
        target: StageFocusMode,
        allowInterrupt: Boolean = false
    ): SpatialGalleryState {
        if (state.focusMode == target && !state.isOrbitTransitioning) return state
        if (state.isOrbitTransitioning && !allowInterrupt) return state
        return state.copy(
            focusMode = target,
            isOrbitTransitioning = true,
            isBackFace = if (target == StageFocusMode.MANNEQUIN_FRONT) false else state.isBackFace
        )
    }

    fun toggleFocusMode(
        state: SpatialGalleryState,
        allowInterrupt: Boolean = false
    ): SpatialGalleryState {
        val next = if (state.focusMode == StageFocusMode.MANNEQUIN_FRONT) {
            StageFocusMode.RACK_FRONT
        } else {
            StageFocusMode.MANNEQUIN_FRONT
        }
        return requestFocusMode(state, next, allowInterrupt = allowInterrupt)
    }

    fun onOrbitProgressChanged(state: SpatialGalleryState, progress: Float): SpatialGalleryState =
        state.copy(orbitProgress = progress.coerceIn(0f, 1f))

    fun onOrbitSettled(state: SpatialGalleryState): SpatialGalleryState {
        val settled = if (state.focusMode == StageFocusMode.RACK_FRONT) 1f else 0f
        return state.copy(
            orbitProgress = settled,
            isOrbitTransitioning = false
        )
    }

    /**
     * 顶栏切态（我的衣架 ⇄ 逛新衣）：
     * - 严格保留 [SpatialGalleryState.pinnedShopGarmentIds] 与 [SpatialGalleryState.hungToRackShopIds]；
     * - 重置木杆焦点索引与正反翻面。
     */
    fun switchRackMode(
        state: SpatialGalleryState,
        target: RackContextMode
    ): SpatialGalleryState {
        if (state.rackMode == target) return state
        return state.copy(
            rackMode = target,
            rackFocusedIndex = 0,
            isBackFace = false
        )
    }

    /** 「我的衣架」右上角双视图切换（`⌒ 衣架` ⇄ `⊞ 宫格`）。 */
    fun setMyRackViewMode(
        state: SpatialGalleryState,
        viewMode: MyRackViewMode
    ): SpatialGalleryState {
        if (state.myRackViewMode == viewMode) return state
        return state.copy(
            myRackViewMode = viewMode,
            isBackFace = false
        )
    }

    fun toggleMyRackViewMode(state: SpatialGalleryState): SpatialGalleryState {
        val next = if (state.myRackViewMode == MyRackViewMode.RACK_RAIL) {
            MyRackViewMode.GRID
        } else {
            MyRackViewMode.RACK_RAIL
        }
        return setMyRackViewMode(state, next)
    }

    /**
     * 浅橡木实体衣架内部过冲切杆（我的旧衣杆 ⇄ 待试新款 & AI 推荐杆）：
     * - 完整保留已穿新款混搭锚点与挂进衣架的待试新款；
     * - 重置木杆焦点索引与正反翻面。
     */
    fun switchPhysicalRailSource(
        state: SpatialGalleryState,
        target: PhysicalRailSource
    ): SpatialGalleryState {
        if (state.physicalRailSource == target) return state
        return state.copy(
            physicalRailSource = target,
            rackFocusedIndex = 0,
            isBackFace = false
        )
    }

    fun togglePhysicalRailSource(state: SpatialGalleryState): SpatialGalleryState {
        val next = if (state.physicalRailSource == PhysicalRailSource.MY_WARDROBE) {
            PhysicalRailSource.PENDING_NEW_AND_AI
        } else {
            PhysicalRailSource.MY_WARDROBE
        }
        return switchPhysicalRailSource(state, next)
    }

    /** 从「逛新衣」3D 悬浮态点击「挂进衣架」：将该新款挂入实体衣架的待试新款杆。 */
    fun hangShopItemToRack(
        state: SpatialGalleryState,
        assetId: String
    ): SpatialGalleryState {
        if (assetId.isBlank() || state.hungToRackShopIds.contains(assetId)) return state
        return state.copy(hungToRackShopIds = state.hungToRackShopIds + assetId)
    }

    /** 在买衣态试穿某件商城新款：写入对应槽位的混搭锚点。 */
    fun pinShopGarment(
        state: SpatialGalleryState,
        slot: String,
        assetId: String
    ): SpatialGalleryState {
        if (slot.isBlank() || assetId.isBlank()) return state
        val nextMap = state.pinnedShopSlotToAssetId.toMutableMap()
        nextMap[slot] = assetId
        return state.copy(
            pinnedShopSlotToAssetId = nextMap,
            pinnedShopGarmentIds = nextMap.values.toSet()
        )
    }

    /**
     * 在「我的旧衣」态换上某件个人旧衣：
     * - 若该旧衣占用与某件已穿商城新款相同的槽位，则仅移除该槽位的新款锚点；
     * - 其他槽位的商城新款锚点完整保留，实现真正跨槽新旧混搭。
     */
    fun applyWardrobeGarment(
        state: SpatialGalleryState,
        slot: String
    ): SpatialGalleryState {
        if (!state.pinnedShopSlotToAssetId.containsKey(slot)) return state
        val nextMap = state.pinnedShopSlotToAssetId - slot
        return state.copy(
            pinnedShopSlotToAssetId = nextMap,
            pinnedShopGarmentIds = nextMap.values.toSet()
        )
    }

    /** 一键清空全部试穿与挂架待试新款，回归纯自家旧衣日常穿搭。 */
    fun clearPinnedShopGarments(state: SpatialGalleryState): ClearShopPinsResult {
        val clearedSlots = state.pinnedShopSlotToAssetId.keys.toSet()
        val clearedIds = state.pinnedShopGarmentIds
        val clearedHung = state.hungToRackShopIds
        val next = state.copy(
            pinnedShopGarmentIds = emptySet(),
            pinnedShopSlotToAssetId = emptyMap(),
            hungToRackShopIds = emptySet(),
            physicalRailSource = if (state.physicalRailSource == PhysicalRailSource.PENDING_NEW_AND_AI && clearedHung.isNotEmpty()) {
                PhysicalRailSource.MY_WARDROBE
            } else state.physicalRailSource
        )
        return ClearShopPinsResult(
            state = next,
            clearedSlots = clearedSlots,
            clearedAssetIds = clearedIds,
            clearedHungIds = clearedHung
        )
    }

    fun updateRackFocusedIndex(state: SpatialGalleryState, index: Int): SpatialGalleryState =
        if (state.rackFocusedIndex == index) state
        else state.copy(rackFocusedIndex = index.coerceAtLeast(0), isBackFace = false)

    fun toggleBackFace(state: SpatialGalleryState): SpatialGalleryState =
        state.copy(isBackFace = !state.isBackFace)
}
