# OOTD AI 项目现状总览（截至 2026-12-04 17:12 UTC+8）

> **口径说明**：本文档汇总当前时间节点的工程代码、资产包定稿、服务端/端侧联调、真机实测与竞赛材料状态；所有二进制资产包（`.glb` / `.zip` / `.apk`）均不入 Git 仓库，仅在此留档校验指标与 SHA-256。

---

## 1. 项目整体进度红绿灯总览

| 维度 | 当前状态 | 关键进展与结论 | 下一步收口事项 |
| :--- | :---: | :--- | :--- |
| **3D 资产与分层模型** | 🟢 已定稿 | `fullbody-real-03-fixed`（7 件资产）完成体素 SDF 外套重建、`top-001` 腋下补缝、`top-002` 领袖遮盖及贴图 JPEG 无损瘦身，三重门禁全过 | 经内部渠道发给 C 替换服务端，给 B 复测确认 |
| **Android 端侧应用** | 🟢 联调通过 | 分层目录缓存 Bug 修复 + 工作室渐变光影 + 默认全身构图调优已完成；内置定稿包重编 `app-debug.apk` 并通过 91 项单测 | 等 B 今晚推送 `feat/b-fullbody-polish` 后合入 `main` 并收口 PR #55（ABI 瘦身） |
| **服务端与 AI 推荐** | 🟡 待换新包 | 共享后端已切至分层目录并开放 ngrok 公网；30+20 真实模型评测已跑完，但当前部署的是 A 原包 `fullbody-real-03-refined` | C 使用内部渠道发出的 `fullbody-real-03-fixed.zip` 重新导入并通知 B 终验 |
| **Git 仓库与 PR** | 🟡 待合分支 | PR #57（C 侧评测表）已合入 `main` @ `5b1f661`；`feat/fullbody-layered-tryon` 已推至 `8654152` | B 合入端侧优化与 PR #55，随后将 `feat/fullbody-layered-tryon` 统一并入 `main` |
| **竞赛文档与 PPT** | 🟠 待同步更新 | C 已填完测试文档表 F/G/H；其余 Word 文档与答辩 PPT（11/29 初稿）仍停留在上半身单件版口径 | 升级 `competition/` 下 Word 文档与 PPT 至全身 L1/L2 分层架构、SDF 重建及新实测数据 |

---

## 2. 定稿资产包 `fullbody-real-03-fixed` 实测指标与门禁

在 @VowVole（A）的 `fullbody-real-03-refined`（已验证 `top-002` Solidify 封边白 T 与 `bottom-002` 靛蓝斜纹牛仔合格）基础上，由队长侧使用 `reconstruction/fix_v3_outerwear_and_pack.py` 完成最终修复与贴图压缩：

- **外发交付包（内部渠道传输）**：`fullbody-real-03-fixed.zip`
  - 压缩包体积：`9,981,753 B`（`9.52 MiB`）
  - 压缩包 SHA-256：`D24769D379F763CDD8427E20D3E4F35F95CAE7F57140E30568BD48212C32EF1B`
  - 目录版本号：`catalog_version = fullbody-real-03-fixed`（7 件 GLB 原始合计 `11,923,548 B` / `11.37 MiB`，较 `fullbody-real-03-refined` 的 `20.60 MB` 减重约 45%）

### 2.1 7 件 GLB 逐项清单

| 资产 ID | 槽位 / 层级 | 体积（Bytes / MiB） | 顶点 / 三角面 | 贴图分辨率与格式 | 关键处理与实测间隙 |
| :--- | :--- | :---: | :---: | :--- | :--- |
| `person-001` | `body` / L0 | `4,733,960`（4.51） | 42,382 / 52,945 | 2048² JPEG + PNG 法线 | 保留 A 侧底模几何，Albedo 转原生 JPEG |
| `top-001` | `inner_top` / L1 | `1,111,800`（1.06） | 9,106 / 12,852 | 1024² JPEG + PNG 法线 | 针对 12/03 反馈：腋下区推挤至距底模 ≥5.5 mm 并扇形补封 **27 处内部碎缝**，保留胸前印花 UV |
| `top-002` | `inner_top` / L1 | `1,303,456`（1.24） | 18,172 / 27,430 | 1024² JPEG + PNG 法线 | 保留 A 的 Solidify 封边白 T，上提领缘与外展短袖口以完全遮盖底模深蓝领/袖边 |
| `bottom-001` | `bottom` / L1 | `1,619,316`（1.54） | 17,917 / 22,519 | 1024² JPEG + PNG 法线 | 保留几何，Albedo 转原生 JPEG |
| `bottom-002` | `bottom` / L1 | `1,693,876`（1.62） | 23,481 / 22,524 | 512² JPEG + PNG 法线 | 保留 A 的 3/1 靛蓝斜纹牛仔质感，Albedo 转原生 JPEG |
| `outer-001` | `outerwear` / L2 | `749,668`（0.71） | 11,248 / 16,477 | 1024² JPEG + PNG 法线 | 体素 SDF + 单调平滑袖筒 + Marching Cubes 重建：根治 UV 撕裂/斜向波纹/手肘台阶，补齐立领与开襟厚度；`vs Body p05=8.5 / med=17.0 mm`，`vs top-002 p05=3.4 / med=13.7 mm` |
| `outer-002` | `outerwear` / L2 | `711,472`（0.68） | 9,907 / 16,204 | 1024² JPEG + PNG 法线 | 同上体素 SDF 重建：真深炭黑斜纹 + 笔直中线金属拉链 + 立领；`vs Body p05=10.1 / med=17.1 mm`，`vs top-002 p05=5.5 / med=13.8 mm` |

### 2.2 门禁与渲染目检结果

| 检查项 | 执行命令 / 检查方式 | 结果 |
| :--- | :--- | :--- |
| KHR 材质扩展门禁 | `server/tools/export_glb_guard.py check` | **7/7 clean; 0 blocked**（exit 0，Filament 零扩展报错风险） |
| 资产包结构与清单校验 | `server/validate_asset_package.py --expected-garments 6` | **通过（可导入）**（exit 0） |
| 二进制与贴图解码核验 | `trimesh` 逐件加载 + GLB chunk/bufferView/MIME 检查 | **7/7 OK** |
| 视觉目检（4 态 + 特写 + 腋下） | `v3_fixed_4states.png` / `v3_fixed_closeups.png` / `v3_fixed_top001_armpits.png` | 两件外套零破洞无台阶、`top-001` 左右腋下零肤色露点、`top-002`/`bottom-002` 整洁 |

---

## 3. 端侧、服务端、真机测试与评测汇总

### 3.1 Android 端侧最新产物与单测
- **已同步最新包并重编 Debug APK**：`app-debug.apk`（`51,262,715 B` / `48.89 MiB`，ABI：`arm64-v8a`，SHA-256：`11D6DC427EE651E35600F8E55E51389DD2E9953C16FDB65F1D34719352053E4E`），内置 `assets/local-demo/` 全套 8 个最新文件。
- **自动化单元测试全部通过**：
  - Python 重建测试（`test_layered_outfit_math.py` + `test_multiview_baker.py`）：**8/8 OK**
  - Android 全套 `JUnitCore`（16 个测试类）：**91/91 OK**

### 3.2 B 岗（`@Journey668`）12/03 端侧调优与真机联调进展
- **端侧 Bug 修复（本地分支 `feat/b-fullbody-polish` @ `d6931f3`）**：定位并修复 `PersistentCatalogStore` 落盘时漏存/漏读 `slot`、`layer`、`covers_slots` 导致冷启动退回单层展示的缺陷，并补充 `PersistentCatalogStoreTest` 单测；`RemotePackageRepository` 同版本复用时优先合并服务端最新分层字段。
- **真机性能基线**：Xiaomi 真机冷启动约 `421 ms`，全套 6 件基础服饰分层切换与 360° 拖动无崩溃、Filament 零报错，全套切换后 `TOTAL PSS` 约 `244 MiB`。
- **视觉与 UI 调优**：改用暗灰工作室渐变背景 + 3/4 主光与背侧轮廓补光、调整默认相机距离避免裤脚/鞋面被面板遮挡、提升「场合 / 偏好」输入框文字对比度并补全状态栏安全边距与推荐错误提示。
- **远端联调对齐说明**：B 12/03 实测所用的后端资产是 A 原包 `fullbody-real-03-refined`，其反馈的外套问题与 `top-001` 腋下露点均已在第 2 节的 `fullbody-real-03-fixed` 中解决。

### 3.3 C 岗（`@uniquebugle-stack`）服务端部署与 30+20 真实模型评测
- **分层服务端就绪**：共享后端已运行 `feat/fullbody-layered-tryon` 的 `server/`（公网联调地址见 Issue #12 置顶连接卡，鉴权凭证请走内部渠道或复用团队联调配置），`GET /v1/catalog` 正常返回 7 资产分层元数据，`POST /v1/recommendations` 稳定返回 `outfit_garment_ids`。
- **30+20 真实大模型评测（`OOTD_AI_MODE=ai`，Hy4-flash，基于 7 件架构，已合入 `main`《项目测试文档》表 F/G/H）**：
  - `Q04-ai`（30 条）：HTTP 200 与协议有效 **30/30（100%）**，条件遵从 **28/30（93.3%，仅 2 条深色通勤漏召回为 `no_match`）**，耗时 P50 `9,828 ms` / P95 `13,842 ms`；
  - `capture/guide`（20 条）：**20/20（100%）**，0 条件违反，非法 `can_reuse = 0`，耗时 P50 `15,425 ms` / P95 `20,790 ms`；
  - 分组表现：浅色 `10/10`、深色 `8/10`、`no_match` `7/7`、防注入 `3/3`。

---

## 4. Git 仓库分支、PR 与 Issue 状态

| 对象 | 状态 | 说明 |
| :--- | :--- | :--- |
| **`main`** | `5b1f661` | 已合并 PR #57（C 侧 30+20 评测文档，修订 0.6）与历史排查/规范文档 |
| **`feat/fullbody-layered-tryon`** | `8654152`（已推远端） | 包含全身 7 件分层后端/端侧基线、运行时服务器地址配置与全部 6 个 3D 重建/修补 Python 脚本（工作区干净） |
| **`feat/b-fullbody-polish`**（B 本地） | `d6931f3` | 含 `PersistentCatalogStore` 缓存修补与真机镜头/打光/UI 调优，待 B 推至远端 |
| **PR #57** | 已合并关闭 | `docs/c-eval-doc-1203 -> main`（`competition/待填-项目测试文档.docx`） |
| **PR #55**（`work/abi-slim`） | Open | ABI 分包瘦身（`arm64-v8a` / `x86_64`，release 包压至 `26.6 MiB`），留给 B 今晚合并收口 |
| **PR #56**（`feat/runtime-server-url`） | Open | C 早前代 B 提交的运行时改地址 PR；因 `feat/fullbody-layered-tryon` 已涵盖相关能力，待合主干时评估去重关闭 |
| **Open Issues** | `#1` `#13` `#16` `#27` | `#1` 为 C 总表（日更进度）；`#12` 已关但仍作为近期联调信息锚点；`#13/#16/#27` 为前期历史追踪项待收尾 |

---

## 5. 竞赛交付物现状（`competition/` 目录）

目前 `competition/` 下仅 `待填-项目测试文档.docx` 已合入 12/03 真实模型评测表（修订 0.6）；其余材料仍停留在 11/29 上半身单件口径，需统一升级为「全身 L1/L2 分层试衣」终版口径：
- `OOTD-AI-答辩PPT初稿-20261129.pptx`（及构建脚本 `build_defense_pptx.py`）
- `待填-技术研究报告.docx`、`待填-项目开发文档.docx`、`待填-作品创新性分析报告.docx`、`待填-AI辅助编程交互记录文档.docx`（及插图同步脚本 `embed_figures_and_sync_docs.py`）
- `待填-作品应用程序源代码.zip`（需在主干分支合拢后重新打包）

---

## 6. 12/04–12/06 下一步行动清单

1. **内部发包与服务端换包（立即可做）**：
   - 将 `fullbody-real-03-fixed.zip`（9.52 MiB）与最新 `app-debug.apk`（48.89 MiB）经内部渠道发出；
   - **C 岗**：以 `fullbody-real-03-fixed.zip` + `--expected-garments 6` 隔离重导并重启共享服务端，通知 B 验证远端目录切换与一键 AI 推荐。
2. **端侧收口与分支合并（今晚）**：
   - **B 岗**：装机验证新包外衣（无波纹/无台阶/`top-001` 腋下零露点）及远端一键推荐，随后推送 `feat/b-fullbody-polish` 并合入 PR #55（ABI 瘦身）；
   - **队长侧**：协调将 `feat/fullbody-layered-tryon` + B 侧分支统一并入 `main`，评审去重关闭 PR #56，打最终瘦身版 Release APK。
3. **竞赛材料升级与定稿（12/05–12/06）**：
   - 将全身分层架构、体素 SDF + Marching Cubes 重建与贴图无损瘦身指标、最新 4 态/特写图、C 侧 30+20 评测与 B 侧真机录屏/截图更新到全部 Word 文档、答辩 PPT 与源码压缩包，关闭收尾 Issue。
