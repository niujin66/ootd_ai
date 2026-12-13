# OOTD AI「衣序」真机演示分镜、答辩 PPT 大纲与终版打包清单

> **更新于 2026-12-13（基于 `main` + `fullbody-2dgs-v5-final` + Android「衣序」三屏改版与 3D 展示台）**，供 `12/14–12/15` 校赛演示视频录制、答辩 PPT 融合定稿（衔接 PR #70 视觉版式与新版实测口径）及终版提交打包直接执行。所有脱敏图表位于 [`docs/figures/`](figures/)。

---

## 一、2 分 30 秒真机全链路 Demo 录屏分镜与口播台词

- **录制前提**：
  1. C 岗共享测试后端以 `OOTD_AI_MODE=ai` 运行并已导入 `fullbody-2dgs-v5-final`（6 件分层衣物 + 协调版 V5 `person-001.glb`，保留 `v4` 不覆盖）；
  2. 安装集成「衣序 OOTD ATELIER」三屏前端 + 3D 圆形旋转展示台 + PR #69 云端重建闭环 + PR #71 兔兔图标的最新签名 `arm64-v8a` Release APK；
  3. Xiaomi 真机开启 1080p 系统录屏并连接共享测试后端。

| 时段 | 镜头画面操作 | 核心展示点 | 建议口播词（白话直出） |
| --- | --- | --- | --- |
| **0:00–0:25** | 展示桌面「衣序」兔兔新图标点击启动；在「灵感」首页展示「黑与米白」V5 全身主视觉、场合入口与「3D 试穿这套 →」 | 首页即试穿、单一事实源封面校验、多场合速配 | 「大家好，这是我们设计的三维虚拟试衣系统『衣序 OOTD Atelier』。应用采用三主屏设计，首页直接呈现当前人物与实穿套装『黑与米白』，并支持一键进入对应场合搭配。」 |
| **0:25–0:55** | 进入全屏「3D 试衣间」：单指 360° 拖动圆形旋转展示台展示正/侧/背/斜侧头身融合效果；切换内搭（`top-001/002`）、外套（`outer-001/002`，自动覆盖内搭）、下装（`bottom-001/002`），点击视角回正/柔光按钮 | `v5-final` 4K 头身协调、圆形展示台固定脚底旋转、L1/L2 分槽位互盖防闪屏 | 「进入全屏 3D 试衣间，人物与多层衣物站立在圆形展示台上，可任意角度查看经过通用头身协调管线优化的 4K 头颅与颈部无缝过渡。底层通过『内搭 / 外套 / 下装』L1/L2 状态机控制穿脱互盖与双状态防闪烁门禁。」 |
| **0:55–1:25** | 在试衣间点击 `⋯` 切换远端模特（展示 `person-002` `Stand-in` 动态切换并清空旧衣选中），再切回 `person-001` 运行「AI 搭配」与「正式西装」拒答演示 | 真多模特与体测下发、大模型规则护栏与 `no_match` 拒答 | 「系统支持多模特切换与独立体测同步，其中 `person-002` 目前用于多模特技术验证闭环。在推荐环节，输入『上班、清爽简约』可匹配具体单品并给出理由；遇到不存在的『正式西装』则触发确定性约束拒答并保持原衣。」 |
| **1:25–2:05** | 进入「衣橱」与右上角「3D 采集」：展示 CameraX + 光流防扭手腕门控与 12 扇区引导，以及选中实拍视频提交 `/v1/reconstruct/jobs`、查看排队/进度或取消，并在成功后自动同步跳回试穿 | 两段式采集门控、64 KiB 流式直传、原子锁取消与自动回显闭环 | 「针对普通用户拍照难的问题，端侧提供光流防扭手腕与曝光质检引导；录制的环拍视频可直接流式上传触发云端 2DGS 异步重建，支持安全取消或成功后自动同步并跳转回试穿间。」 |
| **2:05–2:30** | 展示「搭配」灵感集恢复套装、以及断网冷启动秒级恢复缓存资产的稳定画面（可辅以口播总结工程校验门禁） | 离线恢复、SHA-256/`GlbSanitizer`/`GlbProbe` 全链路门禁 | 「全部资产在端侧经过 SHA-256 校验、禁用扩展净化、真解码探测与原子切目录保护，即使断网重启也可秒级恢复上次试穿状态。」 |

---

## 二、12 页答辩 PPT 逐页框架与真实数据口径

> **统一数据红线**：合并 **PR #70** 的版式/配图时，**必须全部替换**其中过时的「毕业设计答辩」标题、`fullbody-2dgs-v4` 口径、30 条推荐旧数据及 134 项旧单测数字；严禁将 `person-002 Stand-in` 写为真人建模，严禁将 `mock` 评测写为线上大模型实测。

| 页码 | 幻灯片标题 | 本页核心内容与最新口径（全部可溯源） | 推荐插入配图 / 素材 |
| --- | --- | --- | --- |
| **P1** | 封面页 | 项目名称「衣序 OOTD Atelier」——端云协同 2DGS 三维数字人试衣与智能采集系统（中南大学软创竞赛） | V5 实穿全身渲染主视觉 |
| **P2** | 痛点与场景定义 | 解决 2D 纸片感试衣失真、普通用户乱拍导致 3DGS 崩溃、以及移动端大模型贴图显存/安全风险三大痛点 | 对比示意图 |
| **P3** | 端云协同总体架构 | Android（三屏交互 + 3D 圆台展示 + 采集引导）↔ Web 工作台 ↔ FastAPI（`v1` 多模特 + 异步重建队列 + 双模 AI）↔ 离线 2DGS + 协调管线 | [`fig1_system_architecture.png`](figures/fig1_system_architecture.png) |
| **P4** | 核心技术 1：2DGS 重建与通用头身协调 | `SuperPoint+LightGlue` 前景 SfM + `SegFormer` 掩码 + 2DGS；自研通用头身协调管线将 V5 头身中位 `ΔE2000` 由 `12.157 → 4.526`（降幅 `62.8%`），纯面部法线零渗漏 | [`fig2_v9_reconstruction_pipeline.png`](figures/fig2_v9_reconstruction_pipeline.png) + 协调前后 7 视角对比图 |
| **P5** | 创新实证 1：App 引导采集消融对照 | 同目标实拍 60 帧：`pycolmap` 配准率 `80.0% → 91.7%`，点云 `+49.7%`，2DGS PSNR `19.710 → 23.751 dB (+4.041 dB)`，LPIPS 降 `19.9%` | [`fig3_capture_ablation_trajectory.png`](figures/fig3_capture_ablation_trajectory.png) |
| **P6** | 核心技术 2：`v5-final` 六衣分层试穿与质量门禁 | `fullbody-2dgs-v5-final`（`27.91 MiB`，`person-001` + L1/L2 互盖 6 衣）；PR #66 修复有符号 SDF 与多轴拟合；`export_glb_guard` 7/7 clean，切平面穿模统计 `1.6%–11.7%` | [`fig5_modeling_comparison_tradeoff.png`](figures/fig5_modeling_comparison_tradeoff.png) |
| **P7** | 创新升级：端侧质控与无位姿增量补拍闭环 | 稀疏光流防扭手腕门控 + AI 诊断一键局部补拍 + `top-003` 背面 41 帧补拍验证（13 帧无位姿 `LightGlue+PnP` 100% 配准，背面命中 `34.6% → 91.1%`） | [`fig7_incremental_reshoot_and_quality_gate.png`](figures/fig7_incremental_reshoot_and_quality_gate.png) |
| **P8** | 创新实证 2：54+20 AI 推荐与引导评测 | `recommender.py` 5 条硬规则 + 确定性护栏：`v5-final` `mock` 冒烟 **54/54 + 20/20 (100%)**；T2 完成后嵌入共享后端真实 `OOTD_AI_MODE=ai` 实测表（明确区分 mock 与实测） | [`fig4_ai_benchmark_30_20.png`](figures/fig4_ai_benchmark_30_20.png) |
| **P9** | 工程质量与 CI：全链路门禁与 5/5 全绿 CI | `SHA-256` → `GlbSanitizer` → `GlbProbe` → 原子切换；服务端 **144**、Android **22 类 115 项**、Web `tsc/build` 全过，GitHub Actions **5/5 Job 全绿**（Run #18） | [`fig6_reliability_engineering.png`](figures/fig6_reliability_engineering.png) |
| **P10** | 真机实测演示视频与三屏界面 | 嵌入「衣序」三屏界面、3D 展示台、多模特切换及云端重建闭环实拍真机截图与 2m30s 1080p Demo | `12/14` 真机截图与 MP4 演示视频 |
| **P11** | 诚实能力边界与实测结论 | 如实披露：`person-002` 为真实 SMPL-X 权重闭环（12/12）+ 客户端 `Stand-in` 验证而非第二真人重建；`bottom` 重建明确返回 `422` 拦截；裤装壳内层穿模与外表面人工终签分离报告 | 对照汇总表（引自《验收记录》与《项目测试文档》） |
| **P12** | 总结与未来规划 | 总结四大成果与后续二期计划（真人 `person-002` 采集建档、SMPL-X 骨骼动画与布料仿真、KTX2 压缩纹理与生产级任务队列） | Q&A 致谢页 |

---

## 三、终版定稿与 12/14 冻结打包清单

1. **12/13–12/14 定稿动作（T2–T6）**：
   - **T2 / T3-2 / T4 回填**：把 C 岗线上真实 Key `54+20` 实测数据（`docs/ai-eval-v5-final-live.md`）、Xiaomi 真机性能/显存与远端 GPU 闭环结果、T4 360° 人工终签表回填进 [docs/acceptance-record.md](acceptance-record.md) 与竞赛文档；
   - **PPT 融合与 Word 去前缀**：将 **PR #70** 美化版排版与 `competition/OOTD-AI-答辩PPT-20261209.pptx` 最新口径融合定稿（移除过时 `OOTD-AI-答辩PPT初稿-20261129.pptx`），并补齐报名表与计划书人工项后统一去掉 `待填-` 前缀；
   - **纯净源码包冻结**：`12/14` 按 [初审材料整理与复验指南](preliminary-submission-guide.md) 规范，基于最终 `main` 重新打洁净源码 ZIP（严格排除 `.glb`/`.ply`/`.npz`/`.mp4`/密钥/`.env`/`.jks`/缓存）并在空白纯 ASCII 目录完成四端复验。

<details>
<summary>历史归档：2026-11-28 fixture-face-04 排雷备忘（已由 fullbody-2dgs-v5-final 取代）</summary>

1. **原 `6090470` UI 收口（11/29）**：将底部 3 件衣物按钮改为横向滚动 `LazyRow`、配置 `splits.abi` 拆分 `arm64-v8a`，后续已由 12/09 PR #67（12 件动态目录与多模特）及 12/13 三屏重构+3D 展示台全面升级。
2. **历史 `fixture-face-04` 导入命令（`--expected-garments 3`）**：该过渡包已被当前主推 6 衣终版包 `fullbody-2dgs-v5-final`（`--expected-garments 6`）取代，保留仅供查阅历史提交。

</details>
