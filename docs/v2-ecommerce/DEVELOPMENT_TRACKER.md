# 衣序 2.0 工程集成与优化追踪表

> **开发分支**：`feat/v2-integration-and-optimization`（基于 `main @ dff5795`）  
> **更新日期**：`2026-12-24`  
> **状态口径（V2.1 复核修订）**：本表为 V2.0 历史基线记录；V2.1 已引入 Level 1–7 分层证据口径（详见 [V21_DEVELOPMENT_TRACKER.md](./V21_DEVELOPMENT_TRACKER.md)）。凡仅通过单测/构建但尚未完成端到端真实渲染替换的项已校准为实际层级。

| ID | 优先级 | 任务 | 状态 | 涉及文件 | 验证证据 | 阻塞原因 |
| :---: | :---: | :--- | :---: | :--- | :--- | :--- |
| P0-01 | P0 | 最新主干代码审计与开发基线确认 | VERIFIED | `docs/v2-ecommerce/05-current-technical-audit.md` | 提交 `f72b3c8`，28 条路由与全仓调用图核实 | — |
| P0-02 | P0 | Web 商家工作台权威同步 `/v1/merchant/products` 与孤岛 API 闭环 | INTEGRATION_VERIFIED | `web/src/merchantApi.ts`, `merchantWorkbench.ts`, `v2ConsumerBar.ts`, `main.ts`, `index.html`, `styles.css` | 构建通过；`adaptGarmentForBody()` 在 V2.0 实为 0 调用，由 V2.1 补齐 | — |
| P0-03 | P0 | Android 消费者发现商城与商品详情页 | UNIT_VERIFIED | `StoreModels.kt`, `StoreFavoriteStore.kt`, `CatalogApi.kt`, `StoreScreen.kt` | `StoreParserTest` + `:app:assembleDebug :app:testDebugUnitTest` 通过 | — |
| P0-04 | P0 | Android 商城商品一键试穿与幂等试穿事件上报 | UNIT_VERIFIED | `MainActivity.kt`, `StoreScreen.kt`, `CatalogApi.kt` | V2.0 仅传 `assetId` 且点击即上报，由 V2.1 整改 | — |
| P0-05 | P0 | Android S/M/L 与个人人体切换 | UNIT_VERIFIED | `TryOnViewModel.kt`, `TryOnV2ControlsBar.kt`, `TryOnScreen.kt` | V2.0 仅改状态变量未替换 Filament GLB，由 V2.1 整改 | — |
| P0-06 | P0 | 在线个性化人体生成 + 截面测量 + 双端接入 | UNIT_VERIFIED | `server/body_generator.py`, `web/src/v2ConsumerBar.ts`, `TryOnV2ControlsBar.kt` | 后端生成已验证；Android 端未自动下载载入，由 V2.1 整改 | — |
| P0-07 | P0 | 尺码推荐升级（版型/弹性/偏好/可解释）与双端接入 | INTEGRATION_VERIFIED | `server/fit_evaluator.py`, `web/src/v2ConsumerBar.ts`, `StoreScreen.kt` | `test_v2_security_and_fit_upgrade.py` 全过 | — |
| P0-08 | P0 | 跨店商品与个人衣物混搭 + 撤销/清空/分享 | UNIT_VERIFIED | `TryOnViewModel.kt`, `TryOnV2ControlsBar.kt`, `TryOnScreen.kt` | 仅 JVM 单测通过；跨目录加载与分享 3D 还原由 V2.1 补齐 | — |
| P0-09 | P0 | 分区域服装自适应变形最小可行算法与缓存接口 | UNIT_VERIFIED | `reconstruction/garment_adaptation/*`, `server/garment_fit_service.py`, `server/app.py` | 缓存键缺失字段与非原子写入由 V2.1 整改 | — |
| P0-10 | P0 | 统一穿模检测口径（全顶点 vs 可见外表面） | UNIT_VERIFIED | `reconstruction/garment_adaptation/collision.py`, `docs/v2-ecommerce/15-asset-quality-report.md` | V2.0 报告为平滑前快照（`2.82%`），重测最终 GLB 实为 `3.96%`（最大偏差 `4.66%`），由 V2.1 修复 | — |
| P0-11 | P0 | 8 件商品资产包纳入 CI 门禁与质量矩阵报告 | VERIFIED | `.github/workflows/ci.yml`, `docs/v2-ecommerce/15-asset-quality-report.md` | `export_glb_guard` 12/12 clean，`8sku`/`v5-final` exit 0 | — |
| P0-12 | P0 | 端到端业务联调（生成→下载→嫁接→适配→缓存→分享） | UNIT_VERIFIED | `server/tests/test_v2_*.py`, `web/`, `android/` | 仅接口级通过，缺真实客户端全链路渲染替换，由 V2.1 补齐 | — |
| P0-13 | P0 | 试穿幂等、跨商家隔离、分享取消与自定义人体删除 | UNIT_VERIFIED | `server/db.py`, `server/app.py`, `server/tests/test_v2_security_and_fit_upgrade.py` | V2.0 仅单 Token + 可选 `X-Merchant-Id`，非可信多租户，由 V2.1 升级 | — |
| P0-14 | P0 | 构建与核心自动化测试全绿 | VERIFIED | CI / Server / Recon / Asset / Web / Android | 敏感扫描 474 文件 0 命中 | — |
| P1-01 | P1 | AI 推荐真实在线大模型评测 | BLOCKED | `server/recommender.py`, `docs/ai-eval-v2-live.md` | mock 规则评测已过 | 缺少线上 `OOTD_AI_API_KEY` |
| P1-02 | P1 | Android 真机 30 FPS / 10 分钟稳定性压测 | BLOCKED | `android/` | JVM 单测与 Debug APK 通过 | 当前无连接 Android 真机 |
| P1-03 | P1 | 2–3 家真实商家访谈（已移交 A 岗 `@VowVole` 主责 / C 岗 `@uniquebugle-stack` 协助）与 30–50 人网购对照实验 | BLOCKED | `docs/v2-ecommerce/interviews/`, `docs/v2-ecommerce/user-study/` | 空白模板与零依赖统计脚本就绪（店主访谈 2026-12-24 移交 A/C 岗） | 需真人线下实地采集 |
| P2-01 | P2 | SMPL-X 真实权重拟合人体替换 `preset-standin` | BLOCKED | `server/body_generator.py` | 双轨接口已实现 | 受限权重 `SMPLX_NEUTRAL_2020.npz` 不入库 |
