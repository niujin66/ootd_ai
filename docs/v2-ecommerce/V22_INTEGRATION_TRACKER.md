# 衣序 OOTD AI V2.2 全项目集成与质量攻坚追踪表

- **基准分支与起点**：`feat/v2.2-layered-occlusion-and-fix @ 5c6de92`
- **当前集成工作分支**：`feat/v2.2-integration-acceptance`
- **任务书来源**：`D:\软创文件\衣序2.0-电商升级方案\07_衣序V2.2_Antigravity全项目执行任务书.md`
- **外部环境现状（2026-12-25 核实）**：`adb devices` 为空（无已连接 Android 真机）；无授权 Release 签名私钥（`release.jks`/`keystore.properties` 均不存在）；无线上真实 LLM API Key（`OOTD_AI_API_KEY`/`GEMINI_API_KEY`/`OPENAI_API_KEY`/`DEEPSEEK_API_KEY` 均未配置）；无真实商家访谈/受试者数据。
- **状态图例**：`DONE`（软件与自动化/WebGL/离线证据完成）/ `BLOCKED`（受外部硬件、签名凭据、线上 API Key 或真人实验数据阻塞，已完成全部可做准备）

## 一、T01–T30 最终状态总表

| 编号 | 模块 / 优先级 | 任务简述 | 状态 | 提交号 | 验证命令 / 证据路径 | 剩余问题 / 备注 |
| :---: | --- | --- | :---: | :---: | --- | --- |
| T01 | P0 服务端 | 可重复隔离 HTTP 验收脚本（临时库/资产/缓存） | DONE | `2d664df` | `server/tools/run_v22_http_acceptance.py`；修复前 `outputs/v22-integration/t01-before-fix/`（`BEFORE_FIX_EXIT=1, 2/5 match`） | — |
| T02 | P0 工具 | 修复 `reconcile_v22_offline_and_api.py`（`cached`/双 SHA/`--strict`） | DONE | `2d664df` | `test_v22_reconciliation.py` 5/5 通过（`REC_EXIT=0`） | — |
| T03 | P0 服务端 | `app.py` 保留已校验内搭元数据并透传 `inner_size_chart` | DONE | `2d664df` | `server/tests/test_v22_layered_contract.py`（含尺码变更/删除/下架 422、旧客户端 `unverified`） | — |
| T04 | P0 服务端 | 缓存键纳入内搭尺寸行/版本/归属并 fail-closed | DONE | `2d664df` | `cache-v2.2` + `test_v22_layered_contract.py`（并发同键合并、损坏元数据 fail-closed） | — |
| T05 | P0 服务端 | 12 组隔离 HTTP 与离线冷热/摘要 12/12 对齐 | DONE | `2d664df` | `outputs/v22-integration/t05-after-fix/reconcile_compare.md`（`T05_EXIT=0, 12/12 match`） | — |
| T06 | P0 双端 | 双快照状态机与请求顺序约定 | DONE | `6238e66` | Web `v2ConsumerBar.ts` (`lastCommitted` vs `staged`)；Android `TryOnViewModel.kt` (`CommittedTryOnSnapshot`) | — |
| T07 | P0 Web | 接入动作解析、AbortController、过期清理与缺字段提示 | DONE | `6238e66` | `web/src/merchantApi.ts`, `v2ConsumerBar.ts`, `main.ts`；`tsc --noEmit` & `vite build` 退出码 `0` | — |
| T08 | P0 Android | 接入 `StoreModels/TryOnViewModel/TryOnScreen` 整套暂存提交 | DONE | `6238e66` | `StoreModels.kt`, `TryOnViewModel.kt`, `TryOnScreen.kt`, `V22LayeredConflictAndRollbackTest.kt`；`GRADLE_EXIT=0` | 真机实测见 T25（`BLOCKED`） |
| T09 | P0 双端 | 三种交互（`render` / `render_with_warning` / `keep_previous_and_prompt` 三按钮） | DONE | `6238e66`, `8f14173` | Web 冲突条与警告态隐藏三按钮均经浏览器复验；Android `TryOnV2ControlsBar.kt` 通过单测 | — |
| T10 | P0 双端 | 试穿事件仅渲染确认后上报，拦截/失败/取消不增计数 | DONE | `6238e66`, `8f14173` | Web E2E 验证 02 取消回滚后试穿计数未增、`?share=` 零默认 `/tryon` | — |
| T11 | P0 双端 | 12 组及失败/乱序/恢复双端必测 | DONE | `8f14173` | Web 真实本地服务验证 01/02/取消/L 码恢复/06 警告/07→08 拦截/S→M→L→XL→M 乱序收敛（`outputs/v22-integration/web-e2e/`） | Android 真机部分见 T25（`BLOCKED`） |
| T12 | P0 全链路 | 商家草稿→上架→检索→混搭→自定义人台→下架提示 | DONE | `8f14173` | Web 实测两店 8 商品（`merchant-csu-atelier` 4 件/15 试穿、`merchant-urban-craft` 4 件/10 试穿）与操作按钮 | 默认店铺 ID 为 `shop-atelier-demo`，缺多店下拉选择器 |
| T13 | P0 视觉 | 定位 `top-003/outer-002/bottom-001,002` 资产问题与留旧图 | DONE | `2f89aa9` | `top-003 Y_max=1.519m`（高于 `top-002` 11.6cm）、`outer-002 Y_max=1.560m`（高于 `outer-001` 13.3cm）；`bottom-001/002` 距地 6.8/7.1cm | 裤长待 A 岗确认是否为九分设计 |
| T14 | P0 资产 | 生成独立目录可撤回候选资产（不覆盖原资产） | DONE | `2f89aa9` | `shared-models/candidates/v22-asset-fixes/`（Git LFS，`export_glb_guard.py` 2/2 clean，原 8-SKU 零修改） | 建议先单独合入 `outer-002`，暂缓 `top-003` 整体竖压 |
| T15 | P0 评估 | 区域标注模板实例化与 `2.5%/1.8%/1.5%` 阈值对照 | DONE | `2f89aa9` | `a_zone_annotation_auto_candidate.json`（标待人工审阅）；`2.5%` 误升 `0/105` vs `1.8%` `30.5%` vs `1.5%` `38.1%` -> 保持 `2.5%` | 人工真值掩码待 A 岗审阅 |
| T16 | P0 回归 | 原/候选 96/24/288 回归与补抽未测正常组 8 视角光栅 | DONE | `2f89aa9` | 候选 96/24 均穿 `0.86%/0.35%`（diff 0.0%）；候选 288 `113/94/81`（原 `105/101/82`），`outer-002` 改善但 `top-003+outer-001` 退化 10 组；正常组补抽至 `30/105` | 剩余 75 组未测正常组清单已留档 |
| T17 | P0 证据 | 固定机位 WebGL PBR 多场景截图、清理破图 | DONE | `8f14173` | `outputs/v22-integration/web-e2e/`（14 张截图，含 `compare_A_only` 无破图、`compare_AB` 差值 `6.29/5.41/2.32cm`） | 与离线光栅/真机实拍严格分列 |
| T18 | P1 分享 | 公开分享隐私、只读、过期/撤销/下架回归 | DONE | `6238e66`, `8f14173` | `test_v22_rbac_share_ai.py` 通过 + Web `?share=5b2e4ad9a7aa` 复验（无默认 `/tryon`、LOOK 显示 `top-001`、隐藏侧栏/编辑/随机/收藏） | `961px` 窄视口横幅与左侧 LOOK 胶囊轻微重叠 |
| T19 | P1 权限 | 两商家+两消费者+匿名 RBAC 全路径回归 | DONE | `6238e66` | `server/app.py` 补 `/v1/merchant/overview` 与分享撤销归属校验 + `test_v22_rbac_share_ai.py`（199/199 server tests ok） | 静态令牌仅限受控测试环境 |
| T20 | P1 AI | AI 导购规则回归与降级（真实线上评测视凭据情况） | BLOCKED | `6238e66` | Mock 规则回归 + 无 API Key 诚实 `503` 降级通过 | 环境无真实 LLM API Key，线上实测阻塞 |
| T21 | P1 CI | 更新 `.github/workflows/ci.yml` 与环境依赖说明 | DONE | 待提交 C5 | `.github/workflows/ci.yml` 新增 `test_v22_layered_occlusion.py`、`test_v22_reconciliation.py` 及依赖/LFS 注释 | 未在远端触发 CI，不宣称远端全绿 |
| T22 | P1 性能 | 服务端/下载/Web 首帧 P50/P95 采集；真机 10 分钟压测视设备 | DONE | `8f14173` | `outputs/v22-integration/t22-perf/perf_summary.md`（`cold_p50=623.87ms`, `cold_p95=1715.72ms`, `warm_p50=33.58ms`, `warm_p95=47.99ms`, `dl_p95=34.44ms`, `reparse_p95=8.58ms`） | 冷启动 P95 超 1500ms（瓶颈：`top-003`/`outer-002` 高面数）；真机压测 `BLOCKED` |
| T23 | P1 构建 | 全量后端/几何/Web/Android Debug 构建与安全检查 | DONE | 待提交 C5 | `server/tests` 199/199（1 skipped）、`reconstruction` V2.2 CPU 25/25、`web` 构建 0 错、`android` Debug & JVM 单测 `GRADLE_EXIT=0`；APK 摘要写入 `t23-build/apk_summary.json` | 无 Release keystore，签名 Release 与 `apksigner` 标 `BLOCKED` |
| T24 | P1 审查 | 提交审查、PR 草稿、回退步骤与隐私扫描 | DONE | 待提交 C5 | 26 变更文件静态扫描 `SCAN_HITS=0`；原 8-SKU 零修改；提交列表与 PR 草稿见 `29-v22-release-review-and-delivery.md` | 未获授权前不推送、不合并 `main` |
| T25 | 现场/设备 | Android 真机调试准备与操作手册 | BLOCKED | 待提交 C5 | `29-v22-release-review-and-delivery.md` 第 6 节含完整安装/12 组点击路径/FPS&PSS/脱敏日志命令 | `adb devices` 为空，待 B 岗连接真机执行 |
| T26 | 外部/真人 | 商家访谈演练包与成本表核验 | BLOCKED | 待提交 C5 | 核实 `docs/v2-ecommerce/interviews/merchant-interview-kit.md` 可用（零虚构数据） | 待 A/C 岗完成 2–3 家真实访谈 |
| T27 | 外部/真人 | 用户实验协议、AB/BA 轮换与分析脚本核验 | BLOCKED | 待提交 C5 | 核实 `docs/v2-ecommerce/user-study/`（协议+空白 CSV+分析脚本）可用 | 待队长组织 4 人试运行及 30–50 人正式实验 |
| T28 | 交付 | 150 秒连贯演示脚本与技术边界说明 | DONE | 待提交 C5 | 见 `29-v22-release-review-and-delivery.md` 第 8 节 | 实机录屏待真机就绪后补录 |
| T29 | 交付 | 更新 `README.md` 入口、命令、V2.2 字段与报告索引 | DONE | 待提交 C5 | `README.md` 已同步 V2.2 入口、命令、字段与总报告链接 | — |
| T30 | 封版评审 | 最终综合交付报告 `29-v22-release-review-and-delivery.md` | DONE | 待提交 C5 | `docs/v2-ecommerce/29-v22-release-review-and-delivery.md` | 供队长最终合并决策，不替代人工签核 |

## 二、分支提交记录

- `2d664df`：阶段 1（T01–T05）服务端契约、`cache-v2.2`、严格对照与 12/12 对齐
- `6238e66`：阶段 2（T06–T10, T18–T20）双端回滚状态机、RBAC 与分享漏洞修补、单测回归
- `8f14173`：阶段 3（T11, T12, T17, T18, T22）隔离联调/性能工具与 Web 只读分享/警告按钮条修复
- `2f89aa9`：阶段 4（T13–T16）独立可撤回候选资产、阈值研究、288/96/24 回归与正常组补抽至 30/105
- C5（本次提交）：阶段 5（T21, T23–T30）CI 更新、README、追踪表与 29 号封版评审交付报告
