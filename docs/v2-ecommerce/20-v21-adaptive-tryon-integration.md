# 衣序 2.1 全链路真实自适应试衣集成说明

> **分支**：`feat/v2.1-real-adaptive-tryon`（基于 `feat/v2-integration-and-optimization @ 4e5e7ec`）  
> **提交链**：`4094225` → `8aa03fb` → `5b8afa4` → `3bbd01c` → `cd7702f`

## 一、核心数据流（已全端源码打通）

```text
用户操作（切体型 / 切尺码 / 商城选款 / 生成自定义人台）
  → 构造不可变请求快照 + 递增 generationSeq（取消旧任务 / AbortController）
  → 人体 GLB 就绪（预设 /v1/presets/bodies/{id}/asset 或自定义 gen.asset_url，禁止自动归一化高度）
  → 并行适配独立基础层：inner_top || bottom（POST /v1/garments/adapt）
  → 外套依赖内层适配完成后调用：传 inner_adaptation_key（服务端严格校验归属/人体/槽位/尺码/完整性）
  → 客户端下载 GLB + 校验 glTF magic / SHA-256 + 原子缓存落盘
  → Three.js / Filament 单层无闪烁替换（保留相机/灯光/旋转角度/其他槽位）
  → 首帧渲染推进确认后，以稳定 event_id 幂等上报试穿事件（CREATED→LOADING→RENDERED→REPORTED）
```

## 二、Web 端关键改动（Commit `8aa03fb`）

- [`web/src/viewer.ts`](../../web/src/viewer.ts)：按 `personUrl` 检测人台变更并禁用预设自动归一化；新增 `getStageDiagnostics()`（暴露 `window.__ootdStageDiagnostics` 含 `objectUuid / vertexCount / positionDigest / bboxSize / rendererInfo.memory`）与 `awaitRenderedFrame()`。
- [`web/src/v2ConsumerBar.ts`](../../web/src/v2ConsumerBar.ts)：接通 `adaptGarmentForBody()`；维护 `sizeBySlot` 独立尺码、`adaptStateBySlot` 状态机、`AbortController` + `generationSeq` 竞态保护、同机位 A/B 对比（真实截图 + `positionDigest` + BBox 差值）与稳定 `event_id` 渲染后上报。
- [`web/src/main.ts`](../../web/src/main.ts)：修复 `bootstrap()` 远端成功提前 `return` 跳过 `?share=` 路由的 Bug；支持匿名访问 `/v1/share/{id}` 与 `/v1/share/{id}/body` 还原只读 3D 搭配。

## 三、Android 端关键改动（Commit `5b8afa4`）

- [`AdaptiveAssetCache.kt`](../../android/app/src/main/java/com/ootd/ai/data/AdaptiveAssetCache.kt)：管理 `adaptive_cache/`、`body_cache/`、`store_garments/` 三类派生 GLB 原子缓存（`glTF` magic + SHA-256 校验 + 损坏自愈 + LRU 裁剪）。
- [`StoreModels.kt`](../../android/app/src/main/java/com/ootd/ai/data/StoreModels.kt) & [`CatalogApi.kt`](../../android/app/src/main/java/com/ootd/ai/data/CatalogApi.kt)：新增 `StoreGarmentRef`（保留商家/来源/尺码表支持跨店混搭）、`GarmentAdaptRequest/Response`、`TryOnEventState`、`adaptGarment()`、`downloadGlbBytes()`。
- [`TryOnViewModel.kt`](../../android/app/src/main/java/com/ootd/ai/ui/TryOnViewModel.kt)：升级为 `selectedSizeBySlot`、`storeGarmentRefBySlot`、`slotAdaptationState`、`slotPathOverrides`、`activeBodyLocalPathOverride`、递增 `adaptationGeneration` 及待确认试穿事件账本。
- [`FilamentTryOnStage.kt`](../../android/app/src/main/java/com/ootd/ai/ui/components/FilamentTryOnStage.kt)：外层 `key(assets, sceneRetry)` 解耦为 `key(sceneRetry)`，实现单槽位与人台无闪烁替换且保留相机/旋转/灯光；新增 `onLayerRenderConfirmed` 在 `withFrameNanos` 推进后通知上层确认试穿。
- [`MainActivity.kt`](../../android/app/src/main/java/com/ootd/ai/MainActivity.kt) & [`TryOnScreen.kt`](../../android/app/src/main/java/com/ootd/ai/ui/TryOnScreen.kt)：移除点击商品瞬间提前埋点；打通自定义人台生成后自动下载载入与级联重适配。

## 四、服务端关键改动（Commit `cd7702f`）

- [`server/garment_fit_service.py`](../../server/garment_fit_service.py)：40 位规范化 SHA-256 缓存键（纳入 `size_chart / body_measurements / slot / reference_size / adaptation_config / metric_version / asset_version`）+ 每键 `threading.Lock` 合并并发 + `.tmp` + `fsync` + `os.replace` 原子发布 + 损坏自愈 + `resolve_cached_adapted_glb()` 多层严格校验。
- [`server/app.py`](../../server/app.py)：新增 `PrincipalContext` 静态令牌映射（**非数字签名验签**，保留 `dev_shared_token` / `dev_open` 模式并在 `/v1/health` 暴露 `auth_mode`）；强化 `/v1/garments/adapt` 的 `inner_adaptation_key` 校验与 `/v1/garments/adapted/{key}` 作用域隔离；新增公开只读人台路由 `GET /v1/share/{share_id}/body`（严禁泄露 `person-*.glb` 与身体测量隐私）。
- [`server/tools/precompute_garment_adaptations.py`](../../server/tools/precompute_garment_adaptations.py)：支持标准人台单件离线预计算（`--dry-run` 已验证 96 任务）。
