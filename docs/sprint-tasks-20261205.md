# 12/05–12/06 冲刺收尾任务分工（主干合拢后最新安排）

> **更新时间**：2026-12-05 10:50（UTC+8）  
> **适用基线**：`main`（已合并 `feat/fullbody-layered-tryon` 与 PR #58）

---

## 一、 最新合拢与验证进展

1. **分支与 PR 合拢状态**
   - **PR #58**（`feat/b-fullbody-polish` → `feat/fullbody-layered-tryon`）已合入并推送（`2dfca3c`），合并了 B 岗的 `PersistentCatalogStore` 离线分层字段缓存修复、试衣页暗灰渐变背景/打光/默认全身构图调优，以及 cherry-pick 自 PR #55 的 ABI 分包瘦身；
   - **`feat/fullbody-layered-tryon` 已合入 `main`**（`73eb979`，已解决 `CatalogApi.kt` 与 `competition/待填-项目测试文档.docx` 冲突），使 `main` 正式同步至全身 7 件 L1/L2 分层架构、服务端增量校验、3D 重建与贴图瘦身脚本、以及最新端侧 ABI 分包构建配置；
   - **关于 PR #55 与 PR #56**：
     - **PR #55**（`work/abi-slim`）核心提交已通过 `df9b3e0` 合入主干，已覆盖；
     - **PR #56**（`feat/runtime-server-url`）运行时修改服务端地址功能已被主干中的 `ServerEndpointPrefs.kt` 完全覆盖，无需再合，建议后续在 GitHub 直接 Close。
2. **主干合入后全量门禁与单测通过**
   - Python 重建单测（`test_layered_outfit_math` + `test_multiview_baker`）：**8/8 OK**；
   - Android 全量单元测试（含 B 新增的 `PersistentCatalogStoreTest`，共 17 个测试类）：**92/92 OK**；
   - Android ABI 分包调试产物验证：`app-arm64-v8a-debug.apk`（`49,135,163 B` / `46.86 MiB`，内置最新 `fullbody-real-03-fixed` 全套 8 个 `assets/local-demo/` 文件），`app-x86_64-debug.apk`（`50,937,478 B` / `48.58 MiB`）。

---

## 二、 12/05–12/06 四岗精准分工表

| 岗位 | 优先级 & 截止节点 | 核心任务（直接交付物） | 验收标准 |
| :--- | :---: | :--- | :--- |
| **C 岗**<br>（`@uniquebugle-stack`） | **P0**<br>12/05 15:00 前 | 1. 使用群内已发定稿包 `fullbody-real-03-fixed.zip`（`9.52 MiB`，SHA-256 `D24769D379F763CDD8427E20D3E4F35F95CAE7F57140E30568BD48212C32EF1B`）按 `--expected-garments 6` 隔离导入并重启共享后端，保持开机并通知 B；<br>2. 快速复验新包下 `/v1/catalog`（`catalog_version = fullbody-real-03-fixed`，7 件带 `slot/layer/covers_slots`）与 `/v1/recommendations`（返回 `outfit_garment_ids`）各 2 条；<br>3. 更新 Issue #1 总表，复核 `competition/待填-项目测试文档.docx` 与《项目开发文档》中的后端架构及评测口径。 | 后端切换为 `fullbody-real-03-fixed` 且公网可用；在群内/Issue 通知 B 启动真机终验 |
| **B 岗**<br>（`@Journey668`） | **P0**<br>12/05 21:00 前 | 1. C 换包开机后，基于最新 `main` 代码在 Xiaomi 真机上完成**最终端到端验收**：拉取远端 `fullbody-real-03-fixed` 目录 → 复核 `outer-001`/`outer-002`（无波纹/无台阶）及 `top-001` 腋下（零露点） → 实测「一键应用 AI 整套推荐」与冷启动恢复；<br>2. **录制 1 段 30–60 秒高清真机演示视频**（覆盖首页引导 → 拉目录/一键推荐 → 360° 叠穿切换）并截取 **5–6 张高清真机截图**（暗灰光影全身构图、L1/L2 叠穿效果、AI 推荐结果）发到群里；<br>3. 输出最终签名 `arm64-v8a` Release APK 存档（本地留档，不入仓库）。 | 真机终验零阻断缺陷；演示视频 + 5–6 张高清真机图交付入群 |
| **队长**<br>（`@niujin66`） | **P0 / P1**<br>12/05–12/06 | 1. 已完成 PR #58 与 `feat/fullbody-layered-tryon` 合入 `main`；待确认后顺手关闭 PR #55 / #56；<br>2. **升级竞赛文档与答辩 PPT（12/05 下午–12/06）**：将 `competition/` 下 Word 文档（《技术研究报告》《项目开发文档》《作品创新性分析报告》《AI辅助编程交互记录文档》）与《OOTD-AI-答辩PPT》从 11/29 上半身单件口径升级为「全身 7 件 L1/L2 分层试衣 + 体素 SDF 重建 + 贴图无损瘦身 + 30+20 实测」定稿版，并嵌入 B 交付的真机图；<br>3. 主干最终定版后重新打包 `competition/待填-作品应用程序源代码.zip`。 | 竞赛全套 Word 文档、答辩 PPT 与源码压缩包定稿可交 |
| **A 岗**<br>（`@VowVole`） | **P1**<br>12/06 12:00 前 | 1. 配合跟踪 B 今日在 `fullbody-real-03-fixed` 上的真机复测结论，确认无穿模后即宣告 6 件基础服饰建模结项（无需再返工）；<br>2. 整理 1 组 **3D 资产演进对比数据与工艺说明**（上半身单件 → 全身 7 件分层 → Solidify 封边白 T / 3/1 斜纹牛仔 / SDF 外套重制与门禁数据），发给队长补入《技术研究报告》与 PPT；<br>3. 收尾关闭已完结的历史建模 Issue（`#13`、`#16`）。 | 建模演进材料交付；`#13`/`#16` 结项关闭 |

---

## 三、 关键依赖顺序

```text
[已完成：PR #58 & feat/fullbody-layered-tryon 合入 main]
                          +
      [C 换部署 fullbody-real-03-fixed.zip 并开机]
                          ↓
    [B 用最新 main 真机终验一键 AI 推荐 + 录视频 + 交截图]
                          ↓
 [队长 + A + C 同步升级 competition/ Word、答辩 PPT 与源码 zip 定稿]
```

---

## 四、 群内直接转发消息模板

> 【主干已合拢｜12/05–12/06 收尾分工通知】
> @Journey668 (B) 的 PR #58 已合并，同时已把全部分层试衣代码、重建脚本、端侧调优与 ABI 分包统一并入 `main`（Python 8/8 + Android 92/92 单测全过）。今明两天各岗只需要完成最后收口动作：
> 1. **@uniquebugle-stack (C)（今天 15:00 前）**：用内部群发的 `fullbody-real-03-fixed.zip`（9.52 MiB，SHA-256 `D24769D3…C32EF1B`）按 `--expected-garments 6` 重导并重启共享后端，抽检 `/v1/catalog` 与 `/v1/recommendations` 后立刻喊 B；
> 2. **@Journey668 (B)（今天 21:00 前）**：直接拉最新 `main` 代码 + 等 C 换完包后做最后一轮真机终验（一键 AI 推荐、外套 & `top-001` 腋下复核），**录 1 段 30–60 秒演示视频 + 截 5–6 张高清真机图**发群里给我做 PPT 和报告；PR #55/#56 已被主干完整覆盖，稍后可直接关闭；
> 3. **@VowVole (A)（明天 12:00 前）**：等 B 终验确认即可结项 6 件建模，麻烦整理一段「单件→全身分层精修与门禁演进」对比数据供我写进《技术研究报告》和 PPT，并把历史 Issue #13/#16 关掉；
> 4. **我这边（队长）**：今天下午起同步升级 `competition/` 全套 Word 报告和答辩 PPT，等 B 截图/视频一到就出终版源码 zip 与答辩材料。
