# 衣序 OOTD AI V2.2 全项目集成与质量攻坚追踪表

- **基准分支与起点**：`feat/v2.2-layered-occlusion-and-fix @ 5c6de92`
- **当前集成工作分支**：`feat/v2.2-integration-acceptance`
- **任务书来源**：`D:\软创文件\衣序2.0-电商升级方案\07_衣序V2.2_Antigravity全项目执行任务书.md`
- **外部环境现状（2026-12-25 启动核实）**：`adb devices` 为空（无已连接 Android 真机）；未配置线上真实 LLM API Key / Release 签名私钥 / 真人实验数据。
- **状态图例**：`TODO`（待做）/ `IN_PROGRESS`（进行中）/ `DONE`（已完成并有真实证据）/ `BLOCKED`（受外部硬件/凭据/真人数据阻塞，已做足软件准备）

## 一、T01–T30 总表

| 编号 | 模块 / 优先级 | 任务简述 | 状态 | 提交号 | 验证命令 / 证据路径 | 剩余问题 / 下一步 |
| :---: | --- | --- | :---: | :---: | --- | --- |
| T01 | P0 服务端 | 可重复隔离 HTTP 验收脚本（临时库/资产/缓存） | DONE | `2d664df` | `server/tools/run_v22_http_acceptance.py`；修复前 `outputs/v22-integration/t01-before-fix/`（`BEFORE_FIX_EXIT=1, 2/5 match`） | — |
| T02 | P0 工具 | 修复 `reconcile_v22_offline_and_api.py`（`cached`/双 SHA/`--strict`） | DONE | `2d664df` | `test_v22_reconciliation.py` 5/5 通过（`REC_EXIT=0`） | — |
| T03 | P0 服务端 | `app.py` 保留已校验内搭元数据并透传 `inner_size_chart` | DONE | `2d664df` | `server/tests/test_v22_layered_contract.py` | 含尺码表变更/删除/下架 422 拒绝、旧客户端 `unverified` |
| T04 | P0 服务端 | 缓存键纳入内搭尺寸行/版本/归属并 fail-closed | DONE | `2d664df` | `cache-v2.2` + `test_v22_layered_contract.py` | 并发同键合并、缺失/损坏元数据 fail-closed |
| T05 | P0 服务端 | 12 组隔离 HTTP 与离线冷热/摘要 12/12 对齐 | DONE | `2d664df` | `outputs/v22-integration/t05-after-fix/reconcile_compare.md`（`T05_EXIT=0, 12/12 match`） | — |
| T06 | P0 双端 | 双快照状态机与请求顺序约定 | DONE | `6238e66` | Web `v2ConsumerBar.ts` (`lastCommitted` vs `staged`)；Android `TryOnViewModel.kt` (`CommittedTryOnSnapshot`) | — |
| T07 | P0 Web | 接入动作解析、AbortController、过期清理与缺字段提示 | DONE | `6238e66` | `web/src/merchantApi.ts`, `v2ConsumerBar.ts`, `main.ts`；`tsc --noEmit` & `vite build` 退出码 `0` | — |
| T08 | P0 Android | 接入 `StoreModels/TryOnViewModel/TryOnScreen` 整套暂存提交 | DONE | `6238e66` | `StoreModels.kt`, `TryOnViewModel.kt`, `TryOnScreen.kt`, `V22LayeredConflictAndRollbackTest.kt`；`assembleDebug` & `testDebugUnitTest` 退出码 `0` | 无真机连接（见 T25） |
| T09 | P0 双端 | 三种交互（`render` / `render_with_warning` / `keep_previous_and_prompt` 三按钮） | DONE | `6238e66` + C3 | Web 冲突条/警告框复验通过（修 `.v2-conflict-actions[hidden]`）；Android `TryOnV2ControlsBar.kt` 通过单测 | — |
| T10 | P0 双端 | 试穿事件仅渲染确认后上报，拦截/失败/取消不增计数 | DONE | `6238e66` + C3 | Web E2E 验证 02 取消回滚后试穿计数未增（保持 7 次请求）、`?share=` 零默认 `/tryon` | — |
| T11 | P0 双端 | 12 组及失败/乱序/恢复双端必测 | DONE | 待提交 C3 | Web 真实本地服务 (`127.0.0.1:18082`+`5174`) 验证 01/02/取消/L码恢复/06警告/07→08拦截/S→M→L→XL→M 乱序收敛（`outputs/v22-integration/web-e2e/`） | Android 真机实测见 T25（`BLOCKED`） |
| T12 | P0 全链路 | 商家草稿→上架→检索→混搭→自定义人台→下架提示 | DONE | 待提交 C3 | Web 真实验证两店 8 商品（`merchant-csu-atelier` 4 件/15 试穿、`merchant-urban-craft` 4 件/10 试穿）与操作按钮 | 发现默认店铺 ID 为 `shop-atelier-demo` 缺多店下拉选择器（待后续 UX 增强） |
| T13 | P0 视觉 | 定位 `top-003/outer-002/bottom-001,002` 资产问题与留旧图 | DONE | 待提交 C4 | 实测 `top-003 Y_max=1.519m`（高出 `top-002` 11.6cm）、`outer-002 Y_max=1.560m`（高出 `outer-001` 13.3cm）；`bottom-001/002` 距地 6.8/7.1cm 属九分露踝设计确认项；已留 `compare-orig` 9 组旧图 | `bottom-001/002` 裤长待 A 岗确认 |
| T14 | P0 资产 | 生成独立目录可撤回候选资产（不覆盖原资产） | DONE | 待提交 C4 | `reconstruction/tools/build_v22_asset_candidates.py` -> `shared-models/candidates/v22-asset-fixes/`（`export_glb_guard.py` 2/2 clean，原 8-SKU 零修改） | 建议仅独立合入 `outer-002`，暂缓 `top-003` 整体竖压 |
| T15 | P0 评估 | 区域标注模板实例化与 `2.5%/1.8%/1.5%` 阈值对照 | DONE | 待提交 C4 | `a_zone_annotation_auto_candidate.json`（标 `auto_candidate_pending_human_review`）；`2.5%` 误升 `0/105`，`1.8%` `30.5%`，`1.5%` `38.1%` -> 保持 `2.5%` | 人工真值掩码待 A 岗审阅 |
| T16 | P0 回归 | 原/候选 96/24/288 回归与补抽未测正常组 8 视角光栅 | DONE | 待提交 C4 | `t15_t16_summary.md`：候选 96/24 均穿 `0.86%/0.35%`（diff 0.0%）；候选 288 `113/94/81`（原 `105/101/82`），`outer-002` 改善但 `top-003+outer-001` 退化 10 组已如实披露；正常组光栅覆盖 `18→30/105` | 剩余 75 组未测正常组 ID 已留档 |
| T17 | P0 证据 | 固定机位 WebGL PBR 多场景截图、清理破图 | DONE | 待提交 C3 | `outputs/v22-integration/web-e2e/`（14 张截图含 `compare_A_only` 无破图、`compare_AB` 差值 `6.29/5.41/2.32cm` 顶点变化 `729e26→9fe187`） | 离线光栅与 Android 实拍分列 |
| T18 | P1 分享 | 公开分享隐私、只读、过期/撤销/下架回归 | DONE | `6238e66` + C3 | `test_v22_rbac_share_ai.py` 通过 + Web `?share=5b2e4ad9a7aa` 复验（无默认 `/tryon`、LOOK 显示 `top-001`、隐藏侧栏/编辑/随机/收藏） | `961px` 窄视口下横幅与左侧 LOOK 胶囊轻微水平重叠 |
| T19 | P1 权限 | 两商家+两消费者+匿名 RBAC 全路径回归 | DONE | `6238e66` | `server/app.py` 补 `/v1/merchant/overview` 与分享撤销归属校验 + `test_v22_rbac_share_ai.py`（199/199 server tests ok） | 静态令牌仅限受控测试 |
| T20 | P1 AI | AI 导购规则回归与降级（真实线上评测视凭据情况） | BLOCKED | `6238e66` | Mock 规则回归 + 无 API Key 诚实 `503` 降级通过（`test_v22_rbac_share_ai.py`） | 环境无 `OOTD_AI_API_KEY`/`GEMINI_API_KEY`/`OPENAI_API_KEY`/`DEEPSEEK_API_KEY`，真实线上评测阻塞 |
| T21 | P1 CI | 更新 `.github/workflows/ci.yml` 与环境依赖说明 | TODO | — | — | 待执行 |
| T22 | P1 性能 | 服务端/下载/Web 首帧 P50/P95 采集；真机 10 分钟压测视设备 | DONE | 待提交 C3 | `server/tools/bench_v22_perf.py` -> `outputs/v22-integration/t22-perf/perf_summary.md`（`cold_p50=623.87ms`, `cold_p95=1715.72ms`, `warm_p50=33.58ms`, `warm_p95=47.99ms`, `dl_p95=34.44ms`, `reparse_p95=8.58ms`） | 冷启动 P95 超 1500ms（瓶颈：`top-003` 40k 面/`outer-002` 35k 面）；真机 10 分钟压测 `BLOCKED` |
| T23 | P1 构建 | 全量后端/几何/Web/Android Debug 构建与安全检查 | TODO | — | — | 待执行 |
| T24 | P1 审查 | 提交审查、PR 草稿、回退步骤与隐私扫描 | TODO | — | — | 待执行 |
| T25 | 现场/设备 | Android 真机调试准备与操作手册 | TODO | — | — | `adb devices` 为空，待准备手册后标 `BLOCKED` |
| T26 | 外部/真人 | 商家访谈演练包与成本表核验 | TODO | — | — | 无真实访谈数据，待核查模板后标 `BLOCKED` |
| T27 | 外部/真人 | 用户实验协议、AB/BA 轮换与分析脚本核验 | TODO | — | — | 无真实受试者数据，待核查模板后标 `BLOCKED` |
| T28 | 交付 | 150 秒连贯演示脚本与技术边界说明 | TODO | — | — | 待执行 |
| T29 | 交付 | 更新 `README.md` 入口、命令、V2.2 字段与报告索引 | TODO | — | — | 待执行 |
| T30 | 封版评审 | 最终综合交付报告 `29-v22-release-review-and-delivery.md` | TODO | — | — | 待执行 |

## 二、阶段断点记录

- **阶段 1（Commit `2d664df`）**：已完成 T01–T05，`outputs/v22-integration/t05-after-fix` 实现 12/12 冷热缓存与声明/下载/离线 GLB SHA 全一致。
- **阶段 2（Commit `6238e66`）**：已完成 T06–T10、T18–T19 与 T20（规则/降级已过，线上真实模型评测因无 API Key 标 `BLOCKED`）。`server/tests` 199 passed (1 skipped)；`web` `tsc`+`vite build` 退出码 `0`；`android` `:app:assembleDebug :app:testDebugUnitTest` 退出码 `0`。
- **阶段 3（Commit `8f14173`）**：已完成 T11、T12、T17、T18（Web 复验通过）与 T22 服务端性能采集（冷启动 P95=1715.72ms 瓶颈已定位，热缓存 P95=47.99ms）。已终止临时 uvicorn 与 Vite 进程。
- **阶段 4（待提交 Commit 4）**：已完成 T13–T16。候选资产 `v22-asset-fixes` 保持独立可撤回（未覆盖原 8-SKU）；发现 `outer-002` 显著改善但 `top-003+outer-001` 因垂直压缩影响固定锚点有 10 组 `none→warning` 退化；阈值保持 `2.5%`；正常组 8 视角光栅覆盖提升至 `30/105`。
- **下一步**：阶段 5（T21 更新 `.github/workflows/ci.yml`、T23/T24 全量构建与隐私扫描、T29 更新 `README.md`、T24–T30 撰写 `29-v22-release-review-and-delivery.md`）并提交 Commit 5。
