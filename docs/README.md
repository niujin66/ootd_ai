# OOTD AI 文档中心索引（`docs/`）

本目录沉淀「衣序 OOTD AI」全周期的架构设计、算法实验、工程审查、自动化与真机验收记录及竞赛归档。为避免历史草稿与当前终版口径混淆，以下按**维护状态与时效**分类索引。

---

## 一、 现行核心文档（2026-12 主干真实口径，优先阅读）

| 文档 | 更新日期 | 核心内容与用途 |
|---|---|---|
| **[v2-ecommerce/V24_INTEGRATION_AND_RELEASE_REPORT.md](v2-ecommerce/V24_INTEGRATION_AND_RELEASE_REPORT.md)** | `2027-01-02` | **V2.3.4 封板 + V2.4 拆分支合入、安全整改与全端验收总报告（最新主干口径）**：记录 PR #95/#94 与 PR-A/B/C/D 六步合入拓扑、默认商家邀请码 `OOTD_AI_MERCHANT`、全端测试实测矩阵、回滚方案与诚实能力边界 |
| **[v2-ecommerce/V234_AUTH_PRIVACY_REVIEW.md](v2-ecommerce/V234_AUTH_PRIVACY_REVIEW.md)** | `2027-01-02` | **认证与隐私分支安全审查及 P0/中危整改闭环报告**：MFA Fail-Closed、RBAC 防抢注、Cookie CSRF、可信反代头与 12 项安全单测闭环记录 |
| **[v2-ecommerce/V234_RELEASE_READINESS.md](v2-ecommerce/V234_RELEASE_READINESS.md)** | `2027-01-02` | **V2.3.4 封板集成就绪度总表**（配套 [Android 真机核验](v2-ecommerce/V234_ANDROID_DEVICE_ACCEPTANCE.md) · [Web 验收](v2-ecommerce/V234_WEB_ACCEPTANCE.md) · [视觉回归](v2-ecommerce/V234_VISUAL_REGRESSION.md) · [证据真实性审查](v2-ecommerce/V234_COMPETITION_EVIDENCE.md) · [移交手册](v2-ecommerce/V234_FINAL_HANDOVER.md)） |
| **[sprint-tasks-20261221-v2-ecommerce.md](sprint-tasks-20261221-v2-ecommerce.md)** | `2026-12-23` | **二期 B2B2C 电商化 13 天冲刺任务分工书（目标 `2027-01-03` 基本完成）**：四岗实时进度总览、M1–M3 里程碑、8 件示范商品与多体型尺码、验证计划及范围红线 |
| **[v2-ecommerce/01-wave0-1-audit.md](v2-ecommerce/01-wave0-1-audit.md)** | `2026-12-21` | **二期底座体检实测核实报告**：精确到行号的安全/显存/流式 IO/SQLite WAL/XSS/AI 矛盾与 GLB 死字节真相（配套 [演进方案](v2-ecommerce/02-b2b2c-roadmap.md) · [增量架构与数据协议](v2-ecommerce/03-b2b2c-architecture-protocol.md) · [8 件商品与 S/M/L 人台规格](v2-ecommerce/04-v2-catalog-and-body-spec.md)） |
| **[v2-ecommerce/interviews/merchant-interview-kit.md](v2-ecommerce/interviews/merchant-interview-kit.md)** | `2026-12-23` | **L-3/L-4 实证验证工具包（空白待填，零虚构数据）**：店主 15 分钟访谈提纲与 3 份空白记录表 + [网购试衣交叉对照问卷](v2-ecommerce/user-study/crossover-study-protocol-and-survey.md) / [`responses-template.csv`](v2-ecommerce/user-study/responses-template.csv) / [`analyze_user_study.py`](v2-ecommerce/user-study/analyze_user_study.py)（含 [`catalog-v2-8products.json`](v2-ecommerce/catalog-v2-8products.json) · [`body-presets-v2.json`](v2-ecommerce/body-presets-v2.json)） |
| **[final-acceptance-20261214/FINAL_ACCEPTANCE_REPORT.md](final-acceptance-20261214/FINAL_ACCEPTANCE_REPORT.md)** | `2026-12-14` | **初审前最终工程验收报告总览**：汇总 `0.72` 修复、B 岗 `12/13` 实机交付核验、P0-4 接缝热点、P1 跨文档校对与 P2 源码复验（目录含 [`FINAL_TEST_RESULTS.md`](final-acceptance-20261214/FINAL_TEST_RESULTS.md) / [`DOCUMENT_CONSISTENCY_AUDIT.md`](final-acceptance-20261214/DOCUMENT_CONSISTENCY_AUDIT.md) / [`SUBMISSION_CHECKLIST.md`](final-acceptance-20261214/SUBMISSION_CHECKLIST.md) / [`HUMAN_ACTION_REQUIRED.md`](final-acceptance-20261214/HUMAN_ACTION_REQUIRED.md)） |
| **[project-status-20261213.md](project-status-20261213.md)** | `2026-12-13` | **阶段全局进度红绿灯**：汇总 CI 5/5 全绿、Android 三屏改版+展示台、初审 8 件准备与全端实测基线 |
| **[closing-tasks-20261209.md](closing-tasks-20261209.md)** | `2026-12-14` | **校赛阶段收尾任务书（T1–T6）**：明确已封口基线、剩余外部实测/录屏/终签排期与禁止范围蔓延事项 |
| **[architecture.md](architecture.md)** | `2026-12-13` | **全系统总体架构与接口契约**：端云边界、`/v1/*` 协议、v5 多模特与异步重建增量、12/13 Android 三屏与展示台增量 |
| **[v5-final-release-notes.md](v5-final-release-notes.md)** | `2026-12-09` | **`fullbody-2dgs-v5-final` 定稿发布说明**：唯一参考人模、6 衣来源、`content_digest` 与回退策略 |
| **[android-ui-redesign-and-turntable.md](android-ui-redesign-and-turntable.md)** | `2026-12-13` | **Android 三屏改版与 3D 旋转展示台说明**：信息架构、圆台固定脚底旋转数学模型、静态预览治理与单测矩阵 |
| **[demo-and-defense-kit.md](demo-and-defense-kit.md)** | `2026-12-13` | **真机 2m30s 录屏分镜、12 页 PPT 大纲与终版冻结清单**：以 `v5-final` 与新前端口径替换旧版草稿 |
| **[preliminary-submission-guide.md](preliminary-submission-guide.md)** | `2026-12-13` | **初审材料规范整理与源码复验指南**：8 份竞赛文件命名规则、洁净源码排除红线与空白目录四端验证口径 |

---

## 二、 专项算法、工程审计与技术深化

| 文档 | 日期 | 核心内容 |
|---|---|---|
| [head-body-harmonization-audit.md](head-body-harmonization-audit.md) | `2026-12-09` | **头身协调基线审计**：量化拆解颈部色差、接缝几何/法线/材质与头发细节失真来源 |
| [head-body-harmonization-report.md](head-body-harmonization-report.md) | `2026-12-09` | **通用头身协调管线验收报告**：V5 4K（`ΔE2000: 12.157 → 4.526`）与 V4 2K 跨版本量化消融结果 |
| [audit-report-20261208.md](audit-report-20261208.md) | `2026-12-08` | 全仓工程审查报告（梳理 PR #66、异步重建任务竞态、多模特断链等 P0/P1 缺陷清单） |
| [person-002-audit.md](person-002-audit.md) | `2026-12-09` | `person-002` SMPL-X 真实权重闭环（12/12）与校赛 `Stand-in + tech_verify_only` 边界审计 |
| [technical-notes.md](technical-notes.md) | `2026-12-09` | 技术状态纪要：端侧光流视差防扭手腕、Scan-to-Template 多视角纹理迁移与 v5 加固汇总 |
| [capture-guidance-design.md](capture-guidance-design.md) | `2026-11-26` | 360° 两段式实时采集引导、三色扇区与 AI 缺口诊断设计文档 |
| [fullbody-layered-refactor-plan.md](fullbody-layered-refactor-plan.md) | `2026-12-05` | 分层试穿状态机（`inner_top` / `outerwear` / `bottom` 槽位与 `covers_slots`）重构方案 |
| [layered-6-manifest-template.md](layered-6-manifest-template.md) | `2026-12-05` | `v5` 六件分层衣物 `manifest.json` 字段规范与示例模板 |
| [c-connect-troubleshooting-1201.md](c-connect-troubleshooting-1201.md) | `2026-12-05` | Android 与共享测试后端联调排雷（运行时地址修改、隧道域名与证书校验） |

---

## 三、 验收记录与 AI 评测

| 文档 | 状态 | 说明 |
|---|---|---|
| **[acceptance-record.md](acceptance-record.md)** | **持续维护（含 T4 待签表）** | 全周期工程与视觉验收总账，第 4 节包含 `v5-final` T4 人工 360° 终签空白登记表及 `person-002` 冻结声明 |
| **[ai-eval-v5-final-20261209.md](ai-eval-v5-final-20261209.md)** | `mock` 基线 | `fullbody-2dgs-v5-final` 54 条推荐 + 20 条采集引导批量评测汇总（`mock` 模式 `100%`）；线上真实 AI 实测将单独输出至 `ai-eval-v5-final-live.md` |
| [v5-a-report-1207.md](v5-a-report-1207.md) | 阶段报告 | A 岗 `v5-g12` 12 件衣物修整、穿模预检与渲染对照报告 |
| [asset-evolution-report-1206.md](asset-evolution-report-1206.md) | 阶段报告 | 资产从 `v4` 演进至 `v5` 的迭代对比与淘汰清单 |
| [modeling-comparison-top003.md](modeling-comparison-top003.md) | 专项实验 | `top-003` 手工建模 vs 手机扫描重建耗时与视觉取舍对比 |
| [evidence/](evidence/) | 证据目录 | APK 瘦身（`-34.2%`）、采集引导回归与 `fixture-face-04` 阶段性实测证据 |

---

## 四、 历史归档与早期记录（2026-11 至 12-08，仅供追溯，冲突以现行核心文档为准）

- 状态快照历史：[project-status-20261211.md](project-status-20261211.md) · [project-status-20261208.md](project-status-20261208.md) · [project-status-20261204.md](project-status-20261204.md)
- 早期冲刺与规范：[first-week.md](first-week.md) · [sprint-tasks-20261205.md](sprint-tasks-20261205.md) · [sprint-tasks-20261207-2dgs-v5.md](sprint-tasks-20261207-2dgs-v5.md) · [team-standards.md](team-standards.md) · [repo-asset-cleanup-plan-1129.md](repo-asset-cleanup-plan-1129.md)
- 早期算法与开发底稿：[head-texture-pipeline.md](head-texture-pipeline.md) · [garment-gaussian-mesh.md](garment-gaussian-mesh.md) · [method-research.md](method-research.md) · [implementation-plan.md](implementation-plan.md) · [ai-development-log.md](ai-development-log.md) · [a-1130-fullbody-capture-spec.md](a-1130-fullbody-capture-spec.md) · [a-scan-modeling-trial-guide.md](a-scan-modeling-trial-guide.md) · [review-pr29-20261115.md](review-pr29-20261115.md)
