# 衣序 2.0（OOTD ATELIER）全仓技术审计报告

> **审计基线 Commit**：`main @ dff579553a042f1130523afa04d7ef0d2faa97ed`  
> **工作分支**：`feat/v2-integration-and-optimization`  
> **审计日期**：`2026-12-24`  
> **审计方式**：全仓源码静态核实、路由/调用图分析、GLB 资产校验与自动化测试实测

---

## 一、系统总体架构图

```mermaid
flowchart LR
    subgraph Client_Web["Web 端 (TypeScript + Vite + Three.js)"]
        W_Main["main.ts (1643L)"]
        W_WB["merchantWorkbench.ts (939L)"]
        W_Up["merchantUpload.ts (266L)"]
        W_API["merchantApi.ts (437L)"]
        W_Viewer["viewer.ts (911L)"]
    end

    subgraph Client_Android["Android 端 (Kotlin + Compose + Filament)"]
        A_Main["MainActivity.kt (562L)"]
        A_TryOn["TryOnScreen.kt (1891L)"]
        A_VM["TryOnViewModel.kt (341L)"]
        A_Stage["FilamentTryOnStage.kt (505L)"]
        A_API["CatalogApi.kt (315L)"]
    end

    subgraph Backend["FastAPI 服务端 (server/)"]
        S_App["app.py (1371L / 28 routes)"]
        S_DB["db.py (915L / SQLite WAL)"]
        S_Fit["fit_evaluator.py (358L)"]
        S_Body["body_generator.py (569L)"]
        S_Rec["recommender.py (712L)"]
        S_Jobs["reconstruct_jobs.py (931L)"]
    end

    subgraph Recon["3D 重建与资产 (reconstruction/ + shared-models/)"]
        R_Core["garment_pipeline_core.py / sdf_garment.py"]
        R_Opt["glb_optimize.py / mesh_weld.py"]
        R_Assets["v5-final (7 GLB) + ecommerce-8sku (9 GLB)"]
    end

    W_WB --> W_API --> S_App
    W_Up --> S_App
    A_Main --> A_TryOn --> A_VM
    A_TryOn --> A_Stage
    A_Main --> A_API --> S_App
    S_App --> S_DB
    S_App --> S_Fit
    S_App --> S_Body
    S_App --> S_Rec
    S_App --> S_Jobs
    S_Body -.-> R_Assets
```

---

## 二、前后端接口对应矩阵（实测调用图）

| 后端路由（`server/app.py`） | 行号 | Web `merchantApi.ts` | Web 实际调用方 | Android `CatalogApi.kt` | 状态判断 |
| :--- | :---: | :---: | :--- | :--- | :--- |
| `GET /v1/health` | L428 | — | `catalog.ts` | `health()` | 已完整实现 |
| `GET /v1/persons` | L432 | — | `catalog.ts` | `persons()` | 已完整实现 |
| `POST /v1/persons/generate-body` | L440 | `generateCustomBody` | **无（0 调用）** | **无** | **P0 孤岛接口** |
| `GET /v1/catalog` | L570 | — | `catalog.ts` | `catalog()` | 已完整实现 |
| `POST /v1/assets/upload` | L581 | — | `main.ts` | `uploadAsset()` | 已完整实现 |
| `DELETE /v1/assets/{person_id}/{asset_id}` | L615 | — | `main.ts` | `deleteAsset()` | 已完整实现 |
| `POST /v1/recommendations` | L654 | — | `main.ts` | `recommend()` | 已完整实现 |
| `GET/PUT/DELETE /v1/preferences/{user_key}` | L785–827 | **无** | **无** | **无** | 仅后端实现 |
| `POST /v1/share/outfits` | L841 | `createOutfitShare` | **无（0 调用）** | **无** | **P0/P1 孤岛接口** |
| `GET /v1/share/{share_id}` | L887 | `fetchPublicOutfitShare` | **无（0 调用）** | **无** | **P0/P1 孤岛接口** |
| `GET /v1/share/{share_id}/assets/{asset_id}` | L929 | — | — | — | 仅后端实现 |
| `POST /v1/capture/guide` | L952 | — | — | `CaptureGuideApi.kt` | 已完整实现 |
| `GET /v1/presets/bodies` | L1053 | `fetchBodyPresets` | **无（0 调用）** | **无** | **P0 孤岛接口** |
| `GET /v1/presets/bodies/{preset_id}/asset` | L1093 | — | **无** | **无** | **P0 未接入客户端** |
| `GET /v1/store/products` | L1108 | `fetchStoreProducts` | `merchantWorkbench.ts` | **无** | **P0 Android 未接入** |
| `POST /v1/store/products/{product_id}/tryon` | L1145 | `recordProductTryOn` | **无（0 调用）** | **无** | **P0 孤岛 + 缺幂等** |
| `POST /v1/merchants` | L1157 | `upsertMerchant` | `merchantWorkbench.ts` | — | 已接入 Web |
| `GET /v1/merchant/products` | L1176 | **缺导出函数** | **无（错用 store/products）** | — | **P0 商家草稿不同步** |
| `POST /v1/merchant/products` | L1199 | `createMerchantProduct` | `merchantWorkbench.ts` | — | 已接入 Web |
| `PATCH /v1/merchant/products/{product_id}` | L1243 | `patchMerchantProduct` | `merchantWorkbench.ts` | — | 已接入，缺商家越权校验 |
| `GET /v1/merchant/overview` | L1259 | `fetchMerchantOverview` | `merchantWorkbench.ts` | — | 已接入 Web |
| `POST /v1/fit/evaluate` | L1271 | `evaluateProductFit` | **无（0 调用）** | **无** | **P0 孤岛接口** |
| `POST/GET /v1/reconstruct/jobs*` | L1313–1358 | — | `merchantUpload.ts` | `ReconstructUploadCard.kt` | 已完整实现 |

---

## 三、关键技术与资产问题核查（P0 / P1 / P2）

### P0（必须优先解决）
1. **Web 商家工作台权威同步断裂**：`web/src/merchantWorkbench.ts:571` 仍调用 `fetchStoreProducts` 并叠加 `localStorage`（`REMOTE_DRAFT_CACHE_KEY`）拼接草稿/下架商品，而后端已有 `GET /v1/merchant/products`（`server/app.py:1176`），导致跨设备/刷新页面草稿状态不可信。
2. **Web `merchantApi.ts` 存在 6 个 0 调用孤岛函数**：`fetchBodyPresets`、`recordProductTryOn`、`evaluateProductFit`、`createOutfitShare`、`fetchPublicOutfitShare`、`generateCustomBody` 在 `web/src/` 中均无调用方。
3. **Android 缺失完整电商消费闭环**：`MainActivity.kt` 当前仅 3 个 Tab（`HOME` / `WARDROBE` / `LOOKBOOK`）；`CatalogApi.kt` 与 UI 未接入商品商城、商品详情、S/M/L 体型切换、自定义五围生成、尺码松紧评估与试穿埋点；`TryOnViewModel.kt` 中已预留 `selectedPresetId` / `catalogSourceFilter` / `fitEvaluationSummary` 字段但尚未接入交互。
4. **缺少分区域服装自适应变形与统一穿模检测口径**：`reconstruction/` 具备 `garment_pipeline_core.py`、`sdf_garment.py`、`conform_to_body.py` 与 `mesh_weld.py`，但缺少统一的可复用 `garment_adaptation` 分区域变形管线及服务端 `/v1/garments/adapt` 缓存接口；既有资产报告中存在“全顶点含双面内壳”与“可见外表面”穿模口径差异。
5. **安全、隐私与试穿幂等缺口**：
   - `POST /v1/store/products/{product_id}/tryon` 无 `event_id` 幂等防重；
   - `PATCH /v1/merchant/products/{product_id}` 无可选商家归属 `X-Merchant-Id` 校验；
   - 缺少 `DELETE /v1/share/{share_id}` 取消分享与默认私有人体保护；
   - 缺少 `DELETE /v1/persons/{person_id}` 删除自定义人体与数据。
6. **CI 遗漏新版 8-SKU 资产包**：`.github/workflows/ci.yml` 的 `asset-gates` 仅校验 `v5-final` 与 `v4`，未校验 `shared-models/fullbody-2dgs-v5-ecommerce-8sku`。

### P1（重点提升）
- `server/body_generator.py` 仅校验目标/实测身高与颈部接缝，未提供胸/腰/臀横截面求交周长近似测量；
- `server/fit_evaluator.py` 缺少版型（`slim/regular/relaxed/oversized`）、弹性（`none/low/medium/high`）、用户偏好、缺失字段、数据完整度与可解释理由字段；
- `server/app.py`（1371L）、`web/src/main.ts`（1643L）、`android/.../TryOnScreen.kt`（1891L）体量偏大，后续应继续增量解耦。

### P2（外部依赖 / 后续演进）
- 受限 `SMPLX_NEUTRAL_2020.npz` 权重不在公开仓库，S/M/L 预设当前诚实标注为 `preset-standin`；
- 线上真实大模型评测（需 `OOTD_AI_API_KEY`）、真实 Android 设备帧率/显存压测、2–3 家店主访谈与 30–50 人网购试衣交叉实验属外部资源/真人阻塞项，已备好工具包待采集。

---

## 四、三维算法能力边界（事实口径）
- 当前 `person-001.glb` 为双 mesh Y-up（`body_mesh` 34,515 顶点 + `head_2dgs_mesh` 43,239 顶点，颈部 `y = 1.4375 m`）；
- `ecommerce-v2-8sku` 资产包 9 个 GLB 全部通过 `validate_asset_package.py --expected-garments 8` 且 `unusedBV = 0`；`outer-001`（`9,907v`）与 `outer-002`（`27,164v`）已实现完全独立拓扑；
- `POST /v1/persons/generate-body` 默认走 `parametric-deform`（纯 NumPy 实测 `~20 ms`，颈部接缝误差 `0.016 mm`）；不伪造 SMPL-X 拟合结果。
