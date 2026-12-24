# 衣序 2.0 工程集成与优化追踪表

> **开发分支**：`feat/v2-integration-and-optimization`（基于 `main @ dff5795`）  
> **状态口径**：仅经实际运行测试/构建验证后才标 `VERIFIED`；缺外部资源/设备标 `BLOCKED`。

| ID | 优先级 | 任务 | 状态 | 涉及文件 | 验证证据 | 阻塞原因 |
| :---: | :---: | :--- | :---: | :--- | :--- | :--- |
| P0-01 | P0 | 最新主干代码审计与开发基线确认 | VERIFIED | `docs/v2-ecommerce/05-current-technical-audit.md` | 静态路由/调用图/CI 核查完成 | — |
| P0-02 | P0 | Web 商家工作台权威同步 `/v1/merchant/products` 与 6 个孤岛 API 闭环 | TODO | `web/src/merchantApi.ts`, `web/src/merchantWorkbench.ts`, `web/src/main.ts`, `web/index.html` | — | — |
| P0-03 | P0 | Android 消费者发现商城与商品详情页 | TODO | `android/.../StoreModels.kt`, `StoreFavoriteStore.kt`, `CatalogApi.kt`, `StoreScreen.kt` | — | — |
| P0-04 | P0 | Android 商城商品一键试穿与试穿事件上报 | TODO | `android/.../MainActivity.kt`, `StoreScreen.kt`, `TryOnScreen.kt` | — | — |
| P0-05 | P0 | Android S/M/L 与个人人体切换 | TODO | `android/.../TryOnViewModel.kt`, `TryOnScreen.kt` | — | — |
| P0-06 | P0 | 在线个性化人体生成 + 截面测量 + 双端接入 | TODO | `server/body_generator.py`, `web/src/main.ts`, `android/.../TryOnScreen.kt` | — | — |
| P0-07 | P0 | 尺码推荐升级（版型/弹性/偏好/可解释）与双端页面接入 | TODO | `server/fit_evaluator.py`, `web/src/main.ts`, `android/.../StoreScreen.kt`, `TryOnScreen.kt` | — | — |
| P0-08 | P0 | 跨店商品与个人衣物混搭 + 撤销/清空 | TODO | `android/.../TryOnViewModel.kt`, `TryOnScreen.kt` | — | — |
| P0-09 | P0 | 分区域服装自适应变形最小可行算法与缓存接口 | TODO | `reconstruction/garment_adaptation/*`, `server/garment_fit_service.py`, `server/app.py` | — | — |
| P0-10 | P0 | 统一穿模检测口径（全顶点 vs 可见外表面） | TODO | `reconstruction/garment_adaptation/collision.py`, `docs/v2-ecommerce/15-asset-quality-report.md` | — | — |
| P0-11 | P0 | 8 件商品资产包纳入 CI 门禁与质量矩阵报告 | TODO | `.github/workflows/ci.yml`, `docs/v2-ecommerce/15-asset-quality-report.md` | — | — |
| P0-12 | P0 | 端到端业务联调（商家→商城→试穿→尺码→混搭→分享） | TODO | `server/tests/`, `web/`, `android/` | — | — |
| P0-13 | P0 | 试穿幂等、跨商家隔离、分享取消与自定义人体删除 | TODO | `server/db.py`, `server/app.py`, `server/tests/test_v2_security_and_fit_upgrade.py` | — | — |
| P0-14 | P0 | 构建与核心自动化测试全绿 | TODO | CI / Server / Recon / Web / Android | — | — |
| P1-01 | P1 | AI 推荐真实在线大模型评测 | BLOCKED | `server/recommender.py`, `docs/ai-eval-v2-live.md` | mock 评测已过 | 缺少线上 `OOTD_AI_API_KEY` |
| P1-02 | P1 | Android 真机 30 FPS / 10 分钟稳定性压测 | BLOCKED | `android/` | 仅 JVM 单测与构建 | 当前无连接 Android 真机 |
| P1-03 | P1 | 2–10 家真实商家访谈与 30–50 人网购对照实验 | BLOCKED | `docs/v2-ecommerce/interviews/`, `docs/v2-ecommerce/user-study/` | 模板与分析脚本就绪 | 需真人线下实地采集 |
| P2-01 | P2 | SMPL-X 真实权重拟合人体替换 `preset-standin` | BLOCKED | `server/body_generator.py` | 双轨接口已实现 | 受限权重 `SMPLX_NEUTRAL_2020.npz` 不入库 |
