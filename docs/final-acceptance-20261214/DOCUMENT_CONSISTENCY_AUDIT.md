# 跨文档一致性审计报告（`DOCUMENT_CONSISTENCY_AUDIT.md`）

> **审计对象**：初审 8 份待交材料原件（**原文件本地完整保留未覆盖**）  
> **修正产物**：本地 V2 一致性修正版（含规范命名 Word、Excel 复制件与 `309` 文件洁净源码 ZIP）

---

## 一、 P1 七大核查要点逐条结论

| # | 核查点 | 核查发现与证据 | 处置状态 |
|---|---|---|---|
| **1** | **创新性分析报告第 2.4 节及图 3（`outer-001`）** | 导出原图（图 3 左图为蓝色开襟外套、右图为藏青连帽卫衣）并与 [`shared-models/fullbody-2dgs-v4/manifest.json`](../../shared-models/fullbody-2dgs-v4/manifest.json) 与 [`fullbody-2dgs-v5-final/manifest.json`](../../shared-models/fullbody-2dgs-v5-final/manifest.json) 对照：**发现冲突**——正式 V4 与正式 V5 的 `outer-001` **均为连帽卫衣**（`2DGS 藏青连帽卫衣` / `2DGS 实拍藏青连帽卫衣`），开襟外套仅存于客户端历史回退图与单元测试构造样例，而原文误写为「旧版对应开襟外套」。 | ✅ **已在 V2 修正**：改写创新报告 `2.4` 节正文与图 3 题注 |
| **2** | **项目测试文档第 2.4 节缩略图版本说明** | 原表将对照说明写为「比较两版 outer-001」「区分卫衣与开襟外套」，易让评审误会正式 V4 `outer-001` 为开襟外套。 | ✅ **已在 V2 修正**：明确标注开襟外套为单测构造与历史回退样例，正式 V4/V5 均为连帽卫衣 |
| **3** | **`top-003` 首轮 V9 与 V9.1 实验数据区别** | 交叉对照 [`modeling-comparison-top003.md`](../modeling-comparison-top003.md) 与 `README.md`：`90/90` 配准（`1.359 px`）与 `32.439 dB` 前景 PSNR、`1,021` 连通块、`7.91 MB` 均出自 **11 月 26 日 V9.1 调优实验**（`DA2 + Taubin 12`）；计划书 V1.1 将首轮 90 帧配准与 V9.1 并列叙述，研究报告亦未显式注明 V9.1。 | ✅ **已在 V2 修正**：明确区分初版 V9（暴露遮挡/拓扑碎裂）→ 11/26 V9.1（90 帧 / 1.359 px / 32.439 dB）→ 11/27 v1（7,735 顶点）→ 11/29 v2（7,248 顶点） |
| **4** | **V5 模拟评测不同记录中的 P50 耗时差异** | 核查《项目测试文档》与《项目计划书 V1.1》表 8：两者均已明确区分日期与目录（12/09 V5 独立基线 `3.90 ms`、12/13 V5 `1592e25` 复跑 `5.24 ms`、CI Run #19 临时 3 件套 `3.48 ms`），未混为一谈。 | ✅ **核实一致，V2 追加 12/14 复跑对照（`4.75 ms`）** |
| **5** | **单件衣物实际制作工时（人工/机器/等待/返工区分）** | 核查《项目计划书 V1.1》表 12 及《技术研究报告》：`88 分 45 秒` 明确按非重叠文件时间戳分三段列示，**明确声明文件时间戳无法拆分人工操作与机器等待、队长侧 2DGS 等待未计时、11/29 返工另计**，且头部 7,000 步 RTX 5070 训练耗时（`148.03 s` / `170.61 s`）单独列出不混入上衣工时。 | ✅ **口径诚实一致，无需修改** |
| **6** | **脚本路径、SQLite 字段、模型依赖、许可与交付范围** | ① **发现笔误**：《AI辅助编程交互记录文档》存在 `server/tools/make_fault_package.pyserver/tools/fault_server.py` 缺失分隔符错误；② **发现文档漂移**：仓库 [`server/README.md`](../../server/README.md#L118) 将视频 TTL 写为 `86400 s`（实际 [`reconstruct_jobs.py`](../../server/reconstruct_jobs.py) 为 `3600 s`，而申报书已写 `3,600 秒`）；③ **SQLite 核对**：[`server/db.py`](../../server/db.py) 为 `catalog_versions`（8 列）、`assets`（14 列）、`recommender_usage`（2 列），与表 7 及开发文档一致；④ **源码路径全检**：6 份 Word 引用的全部相对路径除笔误外**在洁净源码 ZIP 中唯一缺项为有意排除的 `android/app/src/main/assets/studio/`**（文档已说明获取途径）；⑤ **许可**：计划书引用的 `LICENSE.md` 指上游 2DGS 开源库条款（源码根目录本身无此文件）。 | ✅ **已修正 `server/README.md` 与《AI交互记录》笔误，并记录全部对照明细** |
| **7** | **测试结果、Commit SHA、0.72 修复及 ZIP 文件数匹配** | 原档统一引用 `12/13 main @ 1592e25`、`304` 文件、Android `115` 项单测与 `0.72` 存在 `0.18 m` 跳变（当时事实一致）。本轮修复 `0.72` 并脱敏提交至 `a189187` 后，Android 单测增至 **`116`** 项、源码 ZIP 为 **`309`** 文件。 | ✅ **已在 V2 修正**：保留 `12/13` 历史快照同时补充 `12/14` 修复后最新基线与状态；`项目计划书` 规范去 `-V1.1` 后缀 |

---

## 二、 额外核查发现的重大潜在问题（已解决 / 待提醒）

1. **报名表信息缺失**：通过单元格核查发现仅队伍名称（`A3 = ootd队`）及第 6 行（`队员1` `C6:I6`）有内容，`指导老师1`（Row 3）、`指导老师2`（Row 4）、`队长`（Row 5）、`队员2`（Row 7）、`队员3`（Row 8）其余字段为空（待人工填齐）。
2. **洁净源码包脱敏扫描发现的隐蔽风险（已在 `a189187` 修复并重打 ZIP）**：
   - [`docs/c-connect-troubleshooting-1201.md`](../c-connect-troubleshooting-1201.md) 原文包含团队测试隧道 URL 及开发口令示例；
   - [`reconstruction/build_fullbody_layered_avatar.py`](../../reconstruction/build_fullbody_layered_avatar.py)、[`download_pretrained_weights.py`](../../reconstruction/download_pretrained_weights.py)、[`graft_2dgs_upperbody_to_standing.py`](../../reconstruction/graft_2dgs_upperbody_to_standing.py) 原包含个人电脑默认路径；
   - 新版 `309` 文件 ZIP 已复检 **0 敏感模式、0 私人代码路径**。
