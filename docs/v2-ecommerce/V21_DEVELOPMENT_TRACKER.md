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
| V21-01 | 依赖隔离安装 `scipy` + 锁定旧版 v1.0 几何基线 | `INTEGRATION_VERIFIED` | Level 4 | `server/requirements.txt`, `reconstruction/tools/benchmark_garment_adaptation.py`, `docs/v2-ecommerce/19-v21-runtime-gap-audit.md` | `scipy 1.18.1` 已装入 `server\.venv`；旧版 96+24+18+5 重解析基线完成 | — |
| V21-02 | Web 真实尺码切换（独立槽位 + `/v1/garments/adapt` + 同机位对比） | `RENDER_VERIFIED` | Level 5 | `web/src/viewer.ts`, `web/src/v2ConsumerBar.ts`, `web/src/main.ts`, `web/src/merchantApi.ts`, `web/index.html`, `web/src/styles.css` | `tsc+build` 0 错；真实 WebGL M→XL BBox `宽+5.74cm 高+5.76cm 深+2.05cm`、`1143f9→8f1ec2`、0 Console/HTTP 错 | — |
| V21-03 | Web 真实人体切换 & 自定义五围人台自动入场 | `RENDER_VERIFIED` | Level 5 | `web/src/viewer.ts`, `web/src/v2ConsumerBar.ts` | 真实 WebGL 验证 `preset-s/m/l` 及 `175/70/96/80/95` 生成并自动入场（`1.29%`） | — |
| V21-04 | Web 只读公开三维分享页（`?share=` / `/share/` + `/v1/share/{id}/body`） | `RENDER_VERIFIED` | Level 5 | `web/src/main.ts`, `web/src/v2ConsumerBar.ts`, `server/app.py` | 真实浏览器打开 `?share=3129f5fb4723` 完整还原 3D 搭配且隐藏私有人台；单测验证 404 隐私隔离 | — |
| V21-05 | Android `StoreGarmentRef`、多槽位尺码、适配 API 与本地原子缓存 | `UNIT_VERIFIED` | Level 3 | `StoreModels.kt`, `CatalogApi.kt`, `AdaptiveAssetCache.kt`, `V21AdaptiveTryOnTest.kt` | `:app:assembleDebug :app:testDebugUnitTest` 通过（含 V21AdaptiveTryOnTest 5/5） | 无连接 Android 真机 |
| V21-06 | Android `FilamentTryOnStage` 无闪烁单层替换与渲染后试穿统计 | `UNIT_VERIFIED` | Level 3 | `FilamentTryOnStage.kt`, `TryOnViewModel.kt`, `TryOnScreen.kt`, `MainActivity.kt` | 编译与 JVM 状态机/取消/失败保旧/稳定 event_id 单测通过 | 无连接 Android 真机 |
| V21-07 | 几何算法升级：最终 GLB 重测、截面驱动、防收缩平滑、UV 接缝保护 | `RENDER_VERIFIED` | Level 5 | `reconstruction/garment_adaptation/*` | `MATRIX-96` `3.96%→2.10%`、`REC-24` `3.77%→1.71%`、`>10%` `2→0`、接缝 `432,724→0`、报告差异 `0.0%`；WebGL 实景验证白裂纹消失 | `preset-l` 外套领肩仍有 `6.36%` 深色穿模斑块 |
| V21-08 | 多层适配 `inner_adaptation_key` 严格校验与级联重适配 | `INTEGRATION_VERIFIED` | Level 4 | `server/garment_fit_service.py`, `server/app.py`, `server/tests/test_v21_end_to_end_tryon.py` | 校验归属/人体/槽位/尺码/商品；多层 18 组实测 `outer_vs_inner` `1.77%→0.86%` | — |
| V21-09 | 服务端缓存键完整规范化、并发每键锁与原子写入自愈 | `INTEGRATION_VERIFIED` | Level 4 | `server/garment_fit_service.py`, `server/tests/test_v21_end_to_end_tryon.py` | 40 位规范化键 + 并发 4 线程合并 + 损坏 GLB/JSON 自愈 + 尺码表变更失效 + 删除尺码 422 全过 | — |
| V21-10 | 服务端 P1-02 `PrincipalContext` 静态令牌映射权限隔离 | `INTEGRATION_VERIFIED` | Level 4 | `server/app.py`, `server/tests/test_v21_end_to_end_tryon.py` | 多商家/消费者 401/403 与私有缓存隔离全过；诚实标注非数字签名验签，保留开发模式 | 生产正式账号体系待后续阶段 |
| V21-11 | 预计算脚本 `precompute_garment_adaptations.py` | `INTEGRATION_VERIFIED` | Level 4 | `server/tools/precompute_garment_adaptations.py` | `--dry-run` 规划 96 项标准人台单件任务 exit 0 | — |
| V21-12 | 全量回归测试（Server 191 + Recon 15 + Web 构建 + Android 构建单测） | `INTEGRATION_VERIFIED` | Level 4 | `server/tests/`, `reconstruction/tests/`, `web/`, `android/` | Server 191 passed (1 skipped)、Garment 5/5、Weld 10/10、Web 0 错、Android 0 错 | 本地 `test_layered_outfit_math.py` 缺 `PIL`/`trimesh` 交叉依赖（CI 已覆盖） |
| V21-13 | Android 真机 30 FPS / 10 分钟稳定与 Filament 实显验收 | `BLOCKED` | — | `android/` | `adb devices` 当前无连接设备 | 缺少 Android 物理真机 |
| V21-14 | 真人/真实商家访谈与 30–50 人网购对照实验 | `BLOCKED` | — | `docs/v2-ecommerce/interviews/`, `user-study/` | 已移交 A/C 岗，模板与脚本就绪 | 需真人线下采集 |
| V21-15 | 真实在线大模型 AI 推荐评测 | `BLOCKED` | — | `server/recommender.py` | mock 规则评测通过 | 缺少线上 `OOTD_AI_API_KEY` |
