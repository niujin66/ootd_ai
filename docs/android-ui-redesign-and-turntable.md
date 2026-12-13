# Android「衣序 OOTD ATELIER」三屏重构与 3D 圆形旋转展示台设计说明

> **合入日期**：2026-12-13（合入分支 `feat/android-atelier-redesign-turntable` → `main`）  
> **覆盖文件**：`MainActivity.kt`、`HomeScreen.kt`、`HomeFeaturedLook.kt`、`TryOnScreen.kt`、`TurntableStageController.kt`、`WardrobeScreen.kt`、`LookbookScreen.kt`、`GarmentUiCatalog.kt`、`GarmentThumbnail.kt`、`OotdIcons.kt`、`Color.kt`、`Theme.kt`、`OutfitLookbookStore.kt`、`assets/studio/turntable_{base,rotor}.glb`、`drawable-nodpi/*.png` 与 `FrontendRedesignAndTurntableTest.kt`。

---

## 一、 设计目标与信息架构（三主屏 + 全屏工作室）

围绕**「把试穿效果放在第一眼」**的设计原则，对原 Android 客户端视觉层级与交互流程进行统一重构：

1. **三 Tab 主工作室壳层（[`MainActivity.kt`](../android/app/src/main/java/com/ootd/ai/MainActivity.kt)）**：
   - **`HOME`（灵感首页，[`HomeScreen.kt`](../android/app/src/main/java/com/ootd/ai/ui/HomeScreen.kt)）**：头部展示「衣序 OOTD ATELIER」品牌标识与右上「3D 采集」快捷入口；首屏重点呈现当前推荐套装全身主视觉、单品徽章与「3D 试穿这套 →」按钮，下方提供「换个场合」卡片与折叠式「三步学会试穿」新手引导。
   - **`WARDROBE`（数字衣橱，[`WardrobeScreen.kt`](../android/app/src/main/java/com/ootd/ai/ui/WardrobeScreen.kt)）**：按「全部 / 内搭 / 外套 / 下装」分类展示成衣卡片，支持一键试穿跳转、云端目录同步与 `+ 上传`（接入 `ReconstructUploadCard` 相册选片直传云端 2DGS 重建与端侧平铺照烘焙）。
   - **`LOOKBOOK`（搭配灵感集，[`LookbookScreen.kt`](../android/app/src/main/java/com/ootd/ai/ui/LookbookScreen.kt)）**：严格区分个人收藏与内置精选搭配（不把预设混入个人收藏），并透传 `catalogVersion` 与单品完整性校验，缺件时拒绝静默错穿并提示原因。
2. **全屏沉浸式页面**：
   - **3D 试衣间（[`TryOnScreen.kt`](../android/app/src/main/java/com/ootd/ai/ui/TryOnScreen.kt)）**：全屏 SceneView/Filament 舞台搭配顶部轻量功能条（柔光开关、视角回正/自动旋转、收藏、`⋯` 菜单含多模特切换与运行时服务端地址设置）和底部抽屉式三槽位换衣/AI 搭配面板。
   - **3D 采集引导（[`CaptureGuideScreen.kt`](../android/app/src/main/java/com/ootd/ai/ui/CaptureGuideScreen.kt)）**：两段式实时质检引导与端上重建任务管理。

---

## 二、 单一事实源封面校验（`HomeFeaturedLook.kt`）

为防止首页视觉封面与试衣间实际可穿资产割裂（例如切换人物或版本后首页仍写死「黑与米白」），[`HomeFeaturedLook.kt`](../android/app/src/main/java/com/ootd/ai/ui/HomeFeaturedLook.kt) 通过 `HomeFeaturedLookResolver` 对 `ActiveAssets` 执行严格校验：

| 条件 | `HeroCoverKind` | 行为策略 |
|---|---|---|
| `assets == null` | 加载态 (`null`) | 不展示虚假衣物数量或占位主图 |
| `assets.garments.isEmpty()` | `EMPTY_WARDROBE` | 提示空衣橱，禁用直接试穿按钮并引导上传 |
| `person-001` + `fullbody-2dgs-v5-final` 且同时存在 `top-001`、`bottom-001` | `V5_PERSON001_DARK_CARGO` | 展示 V5 实穿全身海报 [`hero_v5_person001_dark_cargo.png`](../android/app/src/main/res/drawable-nodpi/hero_v5_person001_dark_cargo.png)（「黑与米白」），一键同步加载同人同套 |
| 其他人物（如 `person-002`）、`v4` 或缺件目录 | `GARMENT_STILL_LIFE` | 自动降级为当前目录真实存在的单品静物组合 |

同时 `resolveOccasions(assets)` 自动过滤缺件的场合卡片（例如目录缺少外套时仅保留仅需内搭+下装的「周末出街」），`resolveBuiltinGarmentThumb()` 自动区分 V5「2DGS 实拍藏青连帽卫衣」（[`garment_outer_001_v5.png`](../android/app/src/main/res/drawable-nodpi/garment_outer_001_v5.png)）与旧版 `v4` 藏青开襟外套。

---

## 三、 3D 圆形旋转展示台控制架构（`TurntableStageController.kt`）

1. **轻量级影棚圆台资产**（总计 `83.8 KB`）：
   - [`turntable_base.glb`](../android/app/src/main/assets/studio/turntable_base.glb)（`35,712 B`）
   - [`turntable_rotor.glb`](../android/app/src/main/assets/studio/turntable_rotor.glb)（`48,136 B`）
   - 几何规范：盘面直径 `0.96 m`（`TURNTABLE_DIAMETER_M`）、底座总厚 `0.075 m`（`TURNTABLE_TOTAL_THICKNESS_M`）、转盘顶面 `y = 0`。若设备缺少该静态目录，舞台自动降级为人模脚底无台展示，不中断渲染。
2. **纯 Kotlin 数学构图（`TurntableFramingMath`）**：
   - `computePivot(personBounds)` 取人物水平中心 `(minX+maxX)/2, (minZ+maxZ)/2` 与脚底接触面 `minY` 作为固定旋转中心 `P`；
   - `computeFraming(...)` 根据有效视口宽高、垂直视场角（28mm 焦距等价 `DEFAULT_VERTICAL_FOV_RAD`）与 `includeTurntable` 计算基准镜距，保证旋转、换衣或面板收起时人物与盘面不裁边且发顶留有稳定呼吸余量。
3. **单指盘面旋转与手势协同（`TurntableCameraManipulator`）**：
   - 水平滑屏驱动旋转父节点 `yawDeg`（人模、衣物、转盘随 `onYawApplied` 同转，禁止相机重复水平绕轨导致滑移割裂）；
   - 垂直滑屏限幅调整俯角 `pitchDeg ∈ [2.0°, 19.0°]`（默认 `5.5°`），防止镜头钻入圆台底部；
   - 双指捏合缩放倍率 `userZoomFactor ∈ [0.45f, 1.45f]`，双击快速在 `1.0f` 与 `0.64f` 间切换；
   - **惯性与回正**：松手后按 `exp(-4.8f * dt)` 衰减角速度；开启 `autoRotateEnabled` 后以 `360° / 14s` 匀速巡航，触控立即暂停、释放恢复；点击回正按钮触发 `resetViewSmooth()`，通过 `normalizeShortestDeltaDeg` 保证 `359° → 0°` 按最短 1° 弧度在 `0.34 s` 内平滑回正，绝不改变当前穿着衣物。

---

## 四、 单元测试验证矩阵（`FrontendRedesignAndTurntableTest.kt`）

在纯 ASCII 目录执行 `:app:assembleDebug :app:testDebugUnitTest`（`2026-12-13`），`FrontendRedesignAndTurntableTest` 全部 **6 项用例 0 失败 0 跳过**：

1. `home resolver picks V5 dark cargo hero only for matching person and catalog` — 校验仅 `person-001` + `v5-final` 返回实穿大图，切换 `person-002` 或 `v4` 自动降级；
2. `home resolver handles null loading, empty wardrobe, partial degrade, and single slot` — 校验加载态/空衣橱/缺失裤装/单衣退化路径；
3. `resolveOccasions filters out incomplete presets when garments are missing` — 校验无外套目录仅保留「周末出街」；
4. `outer-001 thumbnail distinguishes V5 hoodie vs legacy cardigan and falls back for unknown` — 校验 V5 卫衣与 `v4` 缩略图及浅/深色判定（`isLightGarmentColor`）；
5. `orderedForReading puts inner, outer, bottom while render order keeps layer1 before layer2` — 校验文案阅读顺序（内搭→外套→下装）与 3D 渲染层级顺序（L1 先于 L2）解耦；
6. `turntable framing computes foot pivot, stable distances, and shortest yaw wrap` — 校验脚底固定轴心、视口构图镜距与 `359° → 0°` 最短角差收敛。

---

## 五、 真机待复测闭环（`T3-2`）

本轮已通过全量 `22` 类 `115` 项 JVM 单元测试与 Debug 构建；下一步需基于合入后的 `main` 重新签署最新 `arm64-v8a` Release APK，并在目标 Xiaomi 真机完成以下实装验收：
- 圆台底座加载无 `Filament:E` 报错与单指/双指跟手流畅度确认；
- 6 件动态成衣连续切换 20 次峰值 PSS 与 4K 贴图显存稳定性复测；
- 配合 C 岗共享 GPU 后端复测端云重建闭环并录制 `2m30s` 1080p 演示视频。
