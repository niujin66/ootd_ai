# 衣序 2.1（OOTD AI V2.1）分层证据开发追踪表

> **分支**：`feat/v2.1-real-adaptive-tryon`（基于 `feat/v2-integration-and-optimization @ 4e5e7ec`）  
> **更新日期**：`2026-12-24`  
> **证据层级**：
> - `Level 1`：源码实现（`IMPLEMENTED`）
> - `Level 2`：类型检查与编译通过
> - `Level 3`：单元测试通过（`UNIT_VERIFIED`）
> - `Level 4`：真实后端/接口集成测试通过（`INTEGRATION_VERIFIED`）
> - `Level 5`：真实 3D 模型 WebGL 渲染验证（`RENDER_VERIFIED`）
> - `Level 6`：Android 真机或完整浏览器业务验收（`DEVICE_VERIFIED`）
> - `Level 7`：真人用户与真实商家验证
>
> **严禁**以低层级证据宣称高层级通过。

| ID | 任务 | 状态 | 最高已达证据层级 | 关键文件 | 验证证据 / 备注 | 阻塞原因 |
|---|---|---|---|---|---|---|
| V21-01 | 依赖隔离安装 `scipy` + 锁定旧版 v1.0 几何基线 | `INTEGRATION_VERIFIED` | Level 4 | `server/requirements.txt`, `reconstruction/tools/benchmark_garment_adaptation.py`, `docs/v2-ecommerce/19-v21-runtime-gap-audit.md` | `scipy 1.18.1` 已装入 `server\.venv`；旧版 96+24+18+5 重解析基线完成（`58s`） | — |
| V21-02 | Web 真实尺码切换（独立槽位 + `/v1/garments/adapt` + 对比） | `IN_PROGRESS` | Level 2 | `web/src/viewer.ts`, `web/src/v2ConsumerBar.ts`, `web/src/main.ts`, `web/src/merchantApi.ts`, `web/index.html`, `web/src/styles.css` | 正在构建与真实 WebGL 联调 | — |
| V21-03 | Web 真实人体切换 & 自定义五围人台载入 | `IN_PROGRESS` | Level 2 | `web/src/viewer.ts`, `web/src/v2ConsumerBar.ts` | 支持 `personUrl` 检测与不自动归一化预设高度 | — |
| V21-04 | Web 只读公开三维分享页（`?share=` / `/share/`） | `IN_PROGRESS` | Level 2 | `web/src/main.ts`, `web/src/v2ConsumerBar.ts`, `server/app.py` | 前端已修复提前 return，待后端补 `/v1/share/{id}/body` 并联调 | — |
| V21-05 | Android `StoreGarmentRef`、多槽位尺码、适配 API 与本地原子缓存 | `TODO` | — | `StoreModels.kt`, `CatalogApi.kt`, `AdaptiveAssetCache.kt` | 待实施 | — |
| V21-06 | Android `FilamentTryOnStage` 无闪烁单层替换与人体切换 | `TODO` | — | `FilamentTryOnStage.kt`, `TryOnViewModel.kt`, `TryOnScreen.kt`, `MainActivity.kt` | 待实施 | — |
| V21-07 | 几何算法升级：最终 GLB 重测、截面驱动、防收缩平滑、UV 接缝保护 | `TODO` | — | `reconstruction/garment_adaptation/*` | 旧版基线显示接缝裂开 `432,724` 处、报告差异 `4.66%` | — |
| V21-08 | 多层适配 `inner_adaptation_key` 严格校验与级联重适配 | `TODO` | — | `server/garment_fit_service.py`, `server/app.py`, 双端 | 待实施 | — |
| V21-09 | 服务端缓存键完整规范化、并发每键锁与原子写入自愈 | `TODO` | — | `server/garment_fit_service.py` | 待实施 | — |
| V21-10 | 服务端 P1-02 `PrincipalContext` 可信静态令牌映射权限隔离 | `TODO` | — | `server/app.py` | 采用方案 A，保留开发单 Token 模式并诚实标注非数字签名验签 | — |
| V21-11 | 预计算脚本 `precompute_garment_adaptations.py` | `TODO` | — | `server/tools/precompute_garment_adaptations.py` | 待实施 | — |
| V21-12 | 真实端到端测试 + CI 接入 + 96/24/多层/消融复测 | `TODO` | — | `server/tests/test_v21_end_to_end_tryon.py`, `V21AdaptiveTryOnTest.kt`, `.github/workflows/ci.yml` | 待实施 | — |
| V21-13 | Android 真机 30 FPS / 10 分钟稳定与实显验收 | `BLOCKED` | — | `android/` | `adb devices` 当前无连接设备 | 缺少 Android 物理真机 |
| V21-14 | 真人/真实商家访谈与 30–50 人网购对照实验 | `BLOCKED` | — | `docs/v2-ecommerce/interviews/`, `user-study/` | 已移交 A/C 岗，空白模板与脚本就绪 | 需真人线下采集 |
| V21-15 | 真实在线大模型 AI 推荐评测 | `BLOCKED` | — | `server/recommender.py` | mock 规则评测通过 | 缺少线上 `OOTD_AI_API_KEY` |
