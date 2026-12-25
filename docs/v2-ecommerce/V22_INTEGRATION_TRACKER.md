# 衣序 OOTD AI V2.2 全项目集成与质量攻坚追踪表

- **基准分支与起点**：`feat/v2.2-layered-occlusion-and-fix @ 5c6de92`
- **当前集成工作分支**：`feat/v2.2-integration-acceptance`
- **任务书来源**：`D:\软创文件\衣序2.0-电商升级方案\07_衣序V2.2_Antigravity全项目执行任务书.md`
- **外部环境现状（2026-12-25 启动核实）**：`adb devices` 为空（无已连接 Android 真机）；未配置线上真实 LLM API Key / Release 签名私钥 / 真人实验数据。
- **状态图例**：`TODO`（待做）/ `IN_PROGRESS`（进行中）/ `DONE`（已完成并有真实证据）/ `BLOCKED`（受外部硬件/凭据/真人数据阻塞，已做足软件准备）

## 一、T01–T30 总表

| 编号 | 模块 / 优先级 | 任务简述 | 状态 | 提交号 | 验证命令 / 证据路径 | 剩余问题 / 下一步 |
| :---: | --- | --- | :---: | :---: | --- | --- |
| T01 | P0 服务端 | 可重复隔离 HTTP 验收脚本（临时库/资产/缓存） | DONE | 待提交 C1 | `server/tools/run_v22_http_acceptance.py`；修复前 `outputs/v22-integration/t01-before-fix/`（`BEFORE_FIX_EXIT=1, 2/5 match`） | — |
| T02 | P0 工具 | 修复 `reconcile_v22_offline_and_api.py`（`cached`/双 SHA/`--strict`） | DONE | 待提交 C1 | `test_v22_reconciliation.py` 5/5 通过（`REC_EXIT=0`） | — |
| T03 | P0 服务端 | `app.py` 保留已校验内搭元数据并透传 `inner_size_chart` | DONE | 待提交 C1 | `server/tests/test_v22_layered_contract.py` | 含尺码表变更/删除/下架 422 拒绝、旧客户端 `unverified` |
| T04 | P0 服务端 | 缓存键纳入内搭尺寸行/版本/归属并 fail-closed | DONE | 待提交 C1 | `cache-v2.2` + `test_v22_layered_contract.py` | 并发同键合并、缺失/损坏元数据 fail-closed |
| T05 | P0 服务端 | 12 组隔离 HTTP 与离线冷热/摘要 12/12 对齐 | DONE | 待提交 C1 | `outputs/v22-integration/t05-after-fix/reconcile_compare.md`（`T05_EXIT=0, 12/12 match`） | — |
| T06 | P0 双端 | 双快照状态机与请求顺序约定 | TODO | — | — | 待执行 |
| T07 | P0 Web | 接入动作解析、AbortController、过期清理与缺字段提示 | TODO | — | — | 待执行 |
| T08 | P0 Android | 接入 `StoreModels/CatalogApi/TryOnViewModel/TryOnScreen` 整套暂存提交 | TODO | — | — | 待执行 |
| T09 | P0 双端 | 三种交互（`render` / `render_with_warning` / `keep_previous_and_prompt` 三按钮） | TODO | — | — | 待执行 |
| T10 | P0 双端 | 试穿事件仅渲染确认后上报，拦截/失败/取消不增计数 | TODO | — | — | 待执行 |
| T11 | P0 双端 | 12 组及失败/乱序/恢复双端必测 | TODO | — | — | 待执行 |
| T12 | P0 全链路 | 商家草稿→上架→检索→混搭→自定义人台→下架提示 | TODO | — | — | 待执行 |
| T13 | P0 视觉 | 定位 `top-003/outer-002/bottom-001,002` 资产问题与留旧图 | TODO | — | — | 待执行 |
| T14 | P0 资产 | 生成独立目录可撤回候选资产（不覆盖原资产） | TODO | — | — | 待执行 |
| T15 | P0 评估 | 区域标注模板实例化与 `2.5%/1.8%/1.5%` 阈值对照 | TODO | — | — | 待执行 |
| T16 | P0 回归 | 原/候选 96/24/288 回归与补抽未测正常组 8 视角光栅 | TODO | — | — | 待执行 |
| T17 | P0 证据 | 固定机位 WebGL PBR 多场景截图、清理破图 | TODO | — | — | 待执行 |
| T18 | P1 分享 | 公开分享隐私、只读、过期/撤销/下架回归 | TODO | — | — | 待执行 |
| T19 | P1 权限 | 两商家+两消费者+匿名 RBAC 全路径回归 | TODO | — | — | 待执行 |
| T20 | P1 AI | AI 导购规则回归与降级（真实线上评测视凭据情况） | TODO | — | — | 待执行 |
| T21 | P1 CI | 更新 `.github/workflows/ci.yml` 与环境依赖说明 | TODO | — | — | 待执行 |
| T22 | P1 性能 | 服务端/下载/Web 首帧 P50/P95 采集；真机 10 分钟压测视设备 | TODO | — | — | 待执行 |
| T23 | P1 构建 | 全量后端/几何/Web/Android Debug 构建与安全检查 | TODO | — | — | 待执行 |
| T24 | P1 审查 | 提交审查、PR 草稿、回退步骤与隐私扫描 | TODO | — | — | 待执行 |
| T25 | 现场/设备 | Android 真机调试准备与操作手册 | TODO | — | — | `adb devices` 为空，待准备手册后标 `BLOCKED` |
| T26 | 外部/真人 | 商家访谈演练包与成本表核验 | TODO | — | — | 无真实访谈数据，待核查模板后标 `BLOCKED` |
| T27 | 外部/真人 | 用户实验协议、AB/BA 轮换与分析脚本核验 | TODO | — | — | 无真实受试者数据，待核查模板后标 `BLOCKED` |
| T28 | 交付 | 150 秒连贯演示脚本与技术边界说明 | TODO | — | — | 待执行 |
| T29 | 交付 | 更新 `README.md` 入口、命令、V2.2 字段与报告索引 | TODO | — | — | 待执行 |
| T30 | 封版评审 | 最终综合交付报告 `29-v22-release-review-and-delivery.md` | TODO | — | — | 待执行 |

## 二、阶段断点记录

- 当前阶段：阶段 1（T01–T05）启动中。
- 下一步：修复 `reconcile_v22_offline_and_api.py`（T02）、编写 `server/tools/run_v22_http_acceptance.py`（T01）并跑修复前红灯基线。
