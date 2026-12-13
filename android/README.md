# 衣序 Android 端（OOTD ATELIER）

「衣序」的 Android 客户端。基于 Jetpack Compose + SceneView（Filament）实现 **3 Tab 工作室壳层 + 全屏 3D 旋转展示台试衣 + 360° 采集引导与端云异步 2DGS 重建闭环**，支持 6 件多槽位分层试穿、远端多模特动态切换、AI 推荐与离线故障自动恢复。

> **架构与展示台专项说明**：详见 [`docs/android-ui-redesign-and-turntable.md`](../docs/android-ui-redesign-and-turntable.md)。

## 目录结构

```text
android/
├── app/src/main/
│   ├── java/com/ootd/ai/
│   │   ├── MainActivity.kt                     三 Tab 主壳层（灵感 / 衣橱 / 搭配）+ 路由跳转
│   │   ├── capture/                            CameraX + ML Kit 人脸与视差防抖实时采集引导
│   │   ├── data/
│   │   │   ├── ActiveAssets.kt                 当前人物与分层衣物运行态快照
│   │   │   ├── AssetManifest.kt                v4 / v5 manifest.json 解析（含体测/槽位/层序）
│   │   │   ├── AtomicFileWrite.kt              原子写盘与损坏隔离
│   │   │   ├── CancellationSafe.kt             协程取消安全工具
│   │   │   ├── CatalogApi.kt                   目录/多模特/推荐/64 KiB 流式重建任务接口
│   │   │   ├── CatalogModels.kt                RemotePerson、bodyMeasurements、slot/layer 模型
│   │   │   ├── CustomAssetStore.kt             本地自定义成衣与贴图持久化
│   │   │   ├── CustomGlbGarmentBuilder.kt      端侧平铺照片转轻量成衣 GLB 构造器
│   │   │   ├── GarmentPhotoAtlasBaker.kt       移动端成衣照片纹理解算烘焙
│   │   │   ├── GlbProbe.kt                     Filament/SceneView 真解码探测门禁
│   │   │   ├── GlbSanitizer.kt                 禁用 glTF 扩展剥离与安全校验
│   │   │   ├── LocalAssetRepository.kt         assets/local-demo 离线内置资产读取
│   │   │   ├── OutfitLookbookStore.kt          预设搭配与个人收藏持久存储
│   │   │   ├── PackageDirSwap.kt               缓存包原子目录切换与回滚
│   │   │   ├── PersistentCatalogStore.kt       按激活 personId 离线恢复目录与体测
│   │   │   ├── RemotePackageRepository.kt      SHA-256 校验、净化、探测与整包切换
│   │   │   └── ServerEndpointPrefs.kt          运行时自定义服务端地址持久化
│   │   └── ui/
│   │       ├── HomeScreen.kt                   灵感首页（首屏 V5 搭配、场合入口、三步引导）
│   │       ├── HomeFeaturedLook.kt             首页封面单一事实源解析与降级策略
│   │       ├── TryOnScreen.kt                  全屏 3D 试衣间（圆台展示、多槽位换衣、多模特切换）
│   │       ├── TurntableStageController.kt     圆形旋转展示台数学构图与手势/回正控制源
│   │       ├── WardrobeScreen.kt               数字衣橱（分槽位筛选、云端同步、视频/照片上传）
│   │       ├── LookbookScreen.kt               搭配灵感集（收藏区分与缺件校验恢复）
│   │       ├── CaptureGuideScreen.kt           两段式 3D 采集引导与端云重建联动
│   │       ├── GarmentUiCatalog.kt             V5 精选单品视觉映射与色标目录
│   │       ├── LayeredOutfitState.kt           inner_top / outerwear / bottom 互盖状态机
│   │       ├── components/                     缩略图容器、品牌矢量图标、ReconstructUploadCard 等
│   │       └── theme/                          衣序 Studio 暖白/墨黑/靛蓝主题色板
│   ├── assets/
│   │   ├── studio/
│   │   │   ├── turntable_base.glb              圆形旋转展示台底座（35.7 KB，已入库）
│   │   │   └── turntable_rotor.glb             圆形旋转展示台转盘面（48.1 KB，已入库）
│   │   └── local-demo/                         私有离线演示包（已 gitignore，不入库）
│   ├── res/
│   │   ├── mipmap-*/                           「衣序」蓝色衣柜兔兔图标及自适应图标（PR #71）
│   │   └── drawable-nodpi/                     V5 实穿首页封面与缩略图静态资源
│   └── test/java/com/ootd/ai/                  22 个 JVM 单元测试类（115 项用例）
├── app/build.gradle.kts                        ABI 分包（arm64-v8a / x86_64）与签名配置
├── gradle/libs.versions.toml                   依赖版本目录
└── README.md
```

## 核心能力（2026-12-13 主干基线）

1. **「衣序 OOTD ATELIER」三主屏视觉重构 + 3D 圆形旋转展示台**（`19ee95d`）：
   - 底部 3 Tab（灵感 / 衣橱 / 搭配）配合全屏 3D 试衣间与采集引导页，将 3D 试穿体验放在第一眼；
   - 圆形旋转展示台（`0.96 m` 盘面、`0.075 m` 底座）将人物与衣物绑定至固定脚底旋转中心同步转动，支持惯性滑行、仰俯角安全限位（`2°–19°`）、`0.34 s` 平滑回正与 `14 s/圈` 自动巡航；缺少 `studio/` 资产时优雅退化为人模脚底平面模式。
2. **多模特切换与 6 件分层试穿**（PR #67）：
   - `CatalogApi.persons()` 读取 `/v1/persons`，`RemotePersonPickerDialog` 切换云端模特并清空旧衣物选中态，支持按激活 `personId` 离线恢复；
   - `LayeredOutfitState` 管理 `inner_top`（L1）、`outerwear`（L2 覆盖内搭）、`bottom`（L1）互不串扰切换与发布双状态门禁。
3. **端上 360° 采集与 2DGS 云端重建闭环**（PR #69）：
   - CameraX + ML Kit 人脸与稀疏光流防扭手腕门控 + `CaptureGuideScreen` 引导录制；
   - `ReconstructUploadCard` + `CatalogApi.submitReconstructJob`（64 KiB 分块流式上传、拦截 `bottom` 与 `> 512 MiB`、轮询进度/取消 `POST /cancel`、成功自动同步并跳入试穿界面）。
4. **工程可靠性与包体优化**：
   - `SHA-256` 校验 + `GlbSanitizer`（剥离禁用扩展）+ `GlbProbe`（真解码门禁）+ `PackageDirSwap`（原子切目录，失败保留旧版）；
   - 通过 `splits.abi` 按 `arm64-v8a` / `x86_64` 分包产出轻量化 Release APK（不再打包双套原生 Filament/ML Kit JNI 库）。

## 构建环境

| 项 | 版本 / 说明 |
| --- | --- |
| AGP | `9.5.1` |
| Kotlin | `2.4.21`（SceneView `4.67.0` 要求） |
| JVM target | `21`（推荐使用 Android Studio 内置 JBR） |
| compileSdk / targetSdk | `37` |
| minSdk | `24` |
| 渲染引擎 | `io.github.sceneview:sceneview:4.67.0`（Filament） |

## 本地离线资产配置（不入库）

将 `shared-models/fullbody-2dgs-v5-final/*` 复制到 `android/app/src/main/assets/local-demo/`（该目录已在根目录 `.gitignore` 忽略）。缺少该目录时应用仍可启动并展示友好缺资产提示与指引，不会崩溃。

如需自定义默认构建服务器地址，可在 `android/local.properties`（同样已忽略，严禁提交）配置：

```properties
ootd.apiBaseUrl=http://127.0.0.1:8000
ootd.apiToken=你的访问令牌
```

此外，在试衣间右上角 `⋯` 菜单支持**运行时直接修改服务端地址**并持久化保存（无需重新打包）。

## 构建与单元测试命令

> **Windows 中文路径重要提示**：若仓库位于含中文字符的路径（如 `d:\软创文件\ootd_ai`），Gradle 打包需附带 `-Pandroid.overridePathCheck=true`；**JVM 单元测试（`:app:testDebugUnitTest`）的 Gradle `TestWorker` 在非 ASCII 路径下可能报 `ClassNotFoundException`，请在纯 ASCII 目录或 CI Linux Runner 下运行**。

```powershell
# 1) 编译 Debug APK（在仓库 android/ 目录）
Set-Location 'd:\软创文件\ootd_ai\android'
.\gradlew.bat :app:assembleDebug -Pandroid.overridePathCheck=true --no-daemon

# 2) 编译 arm64-v8a / x86_64 ABI 分包 Release APK
.\gradlew.bat :app:assembleRelease -Pandroid.overridePathCheck=true --no-daemon

# 3) 在纯 ASCII 目录执行全部 JVM 单元测试
.\gradlew.bat :app:assembleDebug :app:testDebugUnitTest --no-daemon
```

- **2026-12-13 最新验证结果**：
  - 在纯 ASCII 临时目录运行 `:app:assembleDebug :app:testDebugUnitTest`：**`BUILD SUCCESSFUL in 54s`**，全部 **`22` 个测试类共 `115` 项单测 `0` 失败、`0` 错误**（其中 `GlbProbeTest` 5 项与 `GlbSanitizerTest` 5 项因测试临时副本未包含私有 `local-demo` 模型自动跳过，新增 `FrontendRedesignAndTurntableTest` 6 项 `6/6` 通过）。
  - GitHub Actions `Android Debug Build & JVM Unit Tests` Job：Run #18 绿色通过。

## 历史真机排雷备忘与待复测项

### 真机联调必读（adb reverse 与线程约束）

1. **USB 直连 `adb reverse`**：
   ```bash
   adb reverse tcp:8000 tcp:8000
   adb reverse --list
   ```
   Debug 构建允许明文 HTTP，Release 构建强制 HTTPS 或使用有效隧道域名。
2. **Filament 引擎主线程亲和性**：`SceneView` 的 `createModelInstance(File)` 必须留在主线程调用，严禁切入后台线程触发 native 崩溃；所有网络调用必须离开主线程，避免 `NetworkOnMainThreadException`。
3. **小米设备手势测试约束**：`adb shell input swipe` 受 `INJECT_EVENTS` 权限限制，3D 转盘手势交互须真机人工滑动实测；安装失败若遇 `INSTALL_FAILED_USER_RESTRICTED`，请开启开发者选项中的「USB 安装」。

### 诚实待验证项（2026-12-13）

- 已合并的「衣序」三屏改版 + 3D 圆形旋转展示台代码目前已通过 **Gradle 构建 + `22` 类 `115` 项 JVM 单元测试**；新版合并后重新签名的 `arm64-v8a` Release APK 在 **Xiaomi 真机上的冷启动、20 次连续换衣峰值 PSS/显存观察、远端 GPU 重建完整闭环及 `2m30s` 1080p Demo 录屏**待连接设备与共享后端后补充实测登记至 [`docs/acceptance-record.md`](../docs/acceptance-record.md)。
