# OOTD AI 项目现状与下一阶段走向决策报告（截至 2026-12-08）

> **编制日期**：2026-12-08（距 `12/15` 竞赛提交节点剩余 **7 天**）  
> **主干基线**：`main @ 08e513f`（完整 SHA：`08e513fc0f4ad64ab4c41aefa546dcbeff917b48`）  
> **团队四岗**：队长 `@niujin66` ｜ A 岗（3D 重建与资产）`@VowVole` ｜ B 岗（Android / Web 客户端）`@Journey668` ｜ C 岗（服务端、校验门禁与集成测试）`@uniquebugle-stack`  
> **口径说明**：本文所有工程指标、PR/Issue 状态、测试数据与缺口盘点均基于截至 `2026-12-08` 的仓库主干、GitHub PR/Issue 与本地实测日志整理，供项目下一阶段路线决策使用。

---

## 一、 全局进度红绿灯总览

| 维度 | 当前状态 | 关键进展与已验证基线 | 当前卡点 / 待决定事项 |
| :--- | :---: | :--- | :--- |
| **1. 4K 水密人物与 3D 重建** | 🟢 突破完成 | `fullbody-2dgs-v5-head4k-r3` 完成：头顶破洞归零（`loops=1`）、右脸颊断层消除、解剖颈部无缝嫁接、`outer-001` 去青绿偏色 | 产物目前位于本地 `outputs/fullbody-2dgs-v5-head4k/`，尚未打包更新至 Git LFS `shared-models/` 与共享云端 |
| **2. 衣物扩充与接缝管线** | 🟡 待审合 | PR `#65`（焊接单点化与色差修复）已合入；A 岗 PR `#66` 已提交 6 件新衣（2 件 2DGS 点云重建 + 4 件程序化兜底）并 `mergeable=True` | PR `#66` 尚未审查合并；缺少新增实衣 360° 采集视频，现有部分内搭/裤装存在轻微条纹/摩尔纹 |
| **3. UV 接缝与资产门禁** | 🟢 已闭环 | 服务端 `asset_validation.py` 上线 UV 接缝闭合（`< 0.5 mm`）/退化面/孤立面门禁；生成端接入 `mesh_weld.py` 焊接与 `check_package_seams.py` | 历史非扫描基础件依赖既有度量兼容性参数（`--seam-gate` 需配合无损或白名单策略统一口径） |
| **4. 第二模特 `person-002`** | 🟡 链路半通 | 服务端多模特隔离（`#63`）与 `person002/` 测量脚手架（7/7 单测）就绪；A 岗已制出比例变形 `stand-in` 预览版 | 缺真实 `person-002` 采集视频与 `SMPLX_NEUTRAL_2020.npz` 授权权重；Web/Android 尚未落地 `/v1/persons` 模特切换 UI |
| **5. 服务端与 AI 推荐评测** | 🟡 接口稳 / Prompt 偏 | 异步重建队列+取消+回滚（`#62`）已入库；`capture/guide` 20/20 真实模型全绿；`server/tests` 134 项全过 | `Q04-ai` 在 `fullbody-2dgs-v4` 下实测 `25/30`（**深色通勤召回/槽位违反 5 条**），需调整 Prompt/标签后复测 |
| **6. Web 与 Android 端侧** | 🟢 主干稳定 | Web Vite 构建 0 报错、`1440×900` 360° 视觉验收 0 报错；Android 排版精简与 3D 视口隔离（`#64`）已合入，99 项单测全过 | 缺 `/v1/persons` 前端切换器；尚未出 `arm64-v8a` 瘦身 Release APK，且真机需在终稿包合龙后最终录屏 |
| **7. 竞赛交付物（`competition/`）** | 🔴 严重滞后 | Word 报告仅同步至近期文风微调（`#60`）与 `v4` 以前评测记录 | 6 份 Word 仍带 `待填-` 前缀、PPT 仍为 `20261129` 初稿、源码 ZIP 停留在 `11/16`，完全未反映 `v5` 4K 水密头与多衣新成果 |

---

## 二、 已完成工程成果与实测基线

### 2.1 4K 水密头模、无缝颈部与服装修复（`main @ 08e513f` / 本地包 `fullbody-2dgs-v5-head4k-r3`）

针对先前版本存在的**头顶破洞与尖刺、耳后黑色锯齿边与圆柱化颈部、右脸颊斜向贴图断层、以及外套侧面青绿偏色带**，已完成源码级治本修改并合入 `main`：

- **源头 3D 网格封顶与分区光顺**（`reconstruction/reconstruct_head_v9.py`）：
  - 在 `stage_mesh` 限定泊松离群裁剪仅作用于底部躯干封口，并新增定向半边同心微隆封洞函数 `_seal_upper_crown_holes`；
  - 对头发与后脑勺（`sem_v == 2`）施加 `18~32` 步分区 `Taubin` 保体积光顺及顶部尖帽柔和压平，同时保护五官、鼻梁、唇颌与双耳（`sem_v == 1`）保持锐利立体；
  - **拓扑实测**：`head_2dgs_mesh` 由原本 `14` 处边界环收敛为 **`loops = 1, nonmanifold_edges = 0`**（`43,239` 顶点 / 焊接 `34,006`，`67,588` 三角面，头顶开孔数 **0**）。
- **4096 贴图断层消除与穹顶填充**（`reconstruction/reconstruct_head_v9.py`）：
  - 在 `stage_bake` 收紧 `Hero eye UV blend` 至真实眼眶区域（`rx * 1.05` / `ry * 1.08`，上限 `1.12`），加入与 `C_base` 色差一致性守卫（`<= 0.14`），彻底消除右脸颊弧形断层；
  - 对头顶俯视未直接命中相机的头发纹素，采用最近 `16` 个已观测发色纹素反距离加权填充并叠加微弱发丝调制。
- **解剖颈部嫁接与防 UV 撕裂**（`reconstruction/graft_2dgs_upperbody_to_standing.py`）：
  - 将切缝锚定至纯裸颈等宽区间（`y_body_top = 1.415 m`、`y_head_bot_m = 1.4375 m`），`icp_fitness = 1.0`、`icp_rmse_m = 0.00648`，生成 `person-001.glb` 体积 `12.21 MB`（`12,804,168 B`）；
  - 在 `_build_uv_textured_neck_bridge` 加入中段微腰线（`-3.5%`）与前喉微凹（`-2.5 mm`），生成 `128×128` 2D（极角 × 高度）渐变贴图并复制跨 `±π` 缝三角形顶点防拉丝，叠加 `_compute_welded_smooth_normals` 焊接法线；
  - 修复 `_smooth_crown_spikes` 在未焊接顶点上拉扯导致撕裂 `119` 组 UV 接缝的缺陷（改为先按 `1e-5 m` 焊接位置组再散射回顶点）。
- **外套去青绿偏色**（`reconstruction/fix_seam_color.py`）：
  - 新增 `--despill-cyan` 处理，使 `outer-001.glb` 右侧腹部/腋下青绿溢色带平滑收敛为均匀深藏青（`3,032,980 B` / `2.89 MiB`）。

### 2.2 已合并 PR（`#59`–`#65`）与待审 PR（`#66`）

| PR 编号 | 提交人 | 状态 | 核心交付与现状说明 |
| :---: | :--- | :---: | :--- |
| **PR #59 / #60** | A / C | ✅ 已合并 | 资产演进工艺说明（`docs/asset-evolution-report-1206.md`）与竞赛文档团队统一书面语微调 |
| **PR #61** | C 岗 | ✅ 已合并 | `server/asset_validation.py` 落地 UV 接缝闭合（`< 0.5 mm`）、退化面与孤立面自动门禁（`test_uv_seam_gate.py` 7/7） |
| **PR #62** | C 岗 | ✅ 已合并 | `server/reconstruct_jobs.py` 支持重建任务取消（`POST .../cancel`）、并发隔离与失败回滚 |
| **PR #63** | C 岗 | ✅ 已合并 | 多模特 `/v1/persons`、`catalog`、资产下载与推荐接口隔离回归（`test_multiperson_catalog.py` 4/4 + 双模特集成 14/14） |
| **PR #64** | B 岗 | ✅ 已合并 | Android `OOTD Atelier` 排版精简、试衣页 3D 视口隔离与系统返回键拦截（#58 已先行合入 ABI 分包瘦身） |
| **PR #65** | A 岗 | ✅ 已合并 | `mesh_weld.py` 焊接单点化、`audit_seam_color.py`、`check_package_seams.py`、4 件贴图色差修复及 `person-002` `stand-in` 方案（见 [v5-a-report-1207.md](v5-a-report-1207.md)） |
| **PR #66** | A 岗 | 🟡 **Open** | **新增 6 件衣物**（`+785/-2`，`mergeable=True`）：`top-003`（`0.97 MB`，穿模 `0.0%`）与 `outer-003`（`1.09 MB`，射线重定位将穿模由 `40.4% -> 0.0%`）来自 2DGS 点云重建；`top-004`/`outer-004`/`bottom-003`/`bottom-004` 为 `procedural-template-v5` 程序化兜底（穿模 `0.1%~0.4%`），形成 13 件候选包 `fullbody-2dgs-v5-g12`（`34.44 MB`），`export_glb_guard` 13/13 clean |

### 2.3 C 岗 2026-12-08 真实大模型评测快照（Issue #1）

- **目标服务与配置**：`http://127.0.0.1:8000`，`catalog_version = fullbody-2dgs-v4`（7 件），`OOTD_AI_MODE = ai`（Hy4-flash）。
- **`POST /v1/capture/guide`（20 条）**：**20/20（100%）**，0 条件违反，三态判定全中（P50 `12,193.57 ms` / P95 `16,201.97 ms`）。
- **`POST /v1/recommendations`（`Q04-ai` 30 条）**：HTTP 200 与协议有效 **30/30（100%）**，条件符合 **25/30（83.3%）**，**违反 5 条**：
  - `rec-13 / rec-19 / rec-20`：深色通勤偏好误返 `no_match`；
  - `rec-17`：深色请求误返下装 `bottom-002`；
  - `rec-24`：无匹配边界场景误返 `outer-001`；
  - 耗时：P50 `9,085.76 ms` / P95 `14,893.55 ms`。

### 2.4 全端最新自动化测试与构建矩阵（基于 `main @ 08e513f`）

| 模块 / 端 | 检查内容与命令口径 | 最新实测结果 |
| :--- | :--- | :--- |
| **3D 资产门禁** | `export_glb_guard.py check` + `validate_asset_package.py` + `import_package.py`（`v5-head4k-r3`） | **7/7 clean; 0 blocked**，导入 SQLite 成功，`GET /v1/catalog` 返回 `200` |
| **核心重构单测** | `reconstruction/tests` (`unittest discover`) | **Ran 31 tests in 31.979s — OK** |
| **第二模特单测** | `reconstruction/person002/tests` (`unittest discover`) | **Ran 7 tests in 20.140s — OK** |
| **服务端单测** | `server/tests` (`unittest discover`) | **Ran 134 tests in 7.522s — OK (skipped=1)**（Windows 符号链接权限用例） |
| **Web 前端构建** | `web/`: `npx tsc --noEmit && npm.cmd run build` | **0 错误**，`vite build` `873ms` |
| **Android 打包与单测** | `:app:assembleDebug :app:compileDebugUnitTestKotlin` + JBR `JUnitCore`（19 类） | **BUILD SUCCESSFUL (10s)**；**OK (99 tests)**；产物 `arm64-v8a` `67.79 MB` / `x86_64` `69.51 MB` |
| **Web 360° E2E** | 无头浏览器 `1440×900`（`r3` 正面/细节/侧面/背面 + `outer-001` 试穿） | **0 console errors**，**24/24 请求 HTTP 200** |

---

## 三、 当前客观存在的 5 大核心缺口

1. **三套资产版本尚未合龙，Git LFS 与云端仍是旧版 `v4`**：
   - 队长本地拥有最新 4K 水密人物包 `fullbody-2dgs-v5-head4k-r3`；
   - PR `#66` 里有新增 6 件衣服的 `fullbody-2dgs-v5-g12`（基于旧 `person-001`）；
   - `shared-models/`（Git LFS，约 `61.4 MB`）与共享后端目前实际运行的仍是 `fullbody-2dgs-v4`；
   - 两边必须合龙为**单一终稿资产包**，全队和评审才看到同一套最佳效果。
2. **第二模特 `person-002` 尚未完全真人化，且双端缺少切换 UI**：
   - `person-002` 缺乏真人 360° 采集视频与 `SMPLX_NEUTRAL_2020.npz` 授权模型文件，当前仅有 A 岗的比例缩放 `stand-in`（未入库）；
   - Web 与 Android 端虽已具备 `personId` 数据字段，但尚无面向用户的 `/v1/persons` **多模特切换控件**，即使用户导入两个模特也无法在界面上切换预览。
3. **AI 推荐 `Q04-ai` 深色通勤场景回归下滑（5 条违反）**：
   - 在 `v4` 目录实测中，深色分组命中率从早期 `8/10` 降至 `6/10`（共 5 条条件违反），说明当前推荐 Prompt 对多槽位深色标签识别和 `no_match` 边界不够稳健。
4. **除实拍扫描件外的衣物视觉逼真度仍有上限**：
   - 目前真正经 2DGS 实拍点云投影重建的衣物仅 `outer-001`（及 PR `#66` 的 `top-003`、`outer-003`）；其余模板件与程序化件放大后仍有较明显的规律网格/摩尔纹或袖口锯齿感。
5. **竞赛文档与答辩材料全面滞后**：
   - `competition/` 目录中 6 份 Word（仍以 `待填-` 命名，最后批量更新停留在 `12/07` 前口径）、`OOTD-AI-答辩PPT初稿-20261129.pptx` 及 `待填-作品应用程序源代码.zip`（`11/16`）均未收录 `2DGS v5 4K 水密头模`、`UV 接缝自动门禁`、`多模特隔离`、`新衣物射线防穿模`及最新端侧截图与实测表。

---

## 四、 下一阶段三条候选走向对比

```mermaid
flowchart TD
    Now["当前基线: main@08e513f<br/>4K水密头模 + 无缝颈部 + 全端99+172单测全绿<br/>距 12/15 节点 7 天"] --> OptA["路线 A (推荐): 务实封板冲刺 12/15<br/>合包 + 修AI + 轻量补齐 + 全力交付文档/Demo"]
    Now --> OptB["路线 B: 补拍提质再合龙<br/>12/09-10 补拍人台真衣 & 真人person-002<br/>高视觉上限但挤压文档与验收时间"]
    Now --> OptC["路线 C: 长期产品化与引擎级重构<br/>SMPL-X 骨骼蒙皮 + nvdiffrast 秒级烘焙 + PBR 织物"]
```

| 对比维度 | 路线 A：务实封板冲刺 `12/15`（⭐ 推荐） | 路线 B：补拍真衣 + 真 `person-002` 再封板 | 路线 C：长期产品化与渲染架构升级 |
| :--- | :--- | :--- | :--- |
| **核心目标** | 零风险按时高质量交付竞赛终版（完整闭环、零破绽 Demo、文档齐全） | 追求极致写实上限：全套真衣服 + 第二个真实人体模特端到端展示 | 脱离 `12/15` 期限约束，打磨商用级 3D 试衣与秒级重建体验 |
| **资产策略** | 1. 审合 PR `#66`；<br>2. 把 `v5-head4k-r3` 的 4K 水密 `person-001` + `outer-001` 与精选衣物合并为 `fullbody-2dgs-v5-final`（剔除视觉粗糙件或精挑 8–10 件高品件），同步进 LFS & 云端 | 在路线 A 基础上，`12/09` 立即补拍人台真实衣服 360° 视频与第二位真人全身/头部视频，重跑 2DGS + 拟合并入包 | 放弃静态刚体套壳，接入 `SMPL-X` 骨骼绑定、布料物理/神经服饰变形（Draping）与全 GPU 可微烘焙（`nvdiffrast`） |
| **研发重点** | • C 岗调优 `recommender.py` Prompt 消除 `Q04-ai` 5 条违反并复跑 `30+20` 达标；<br>• B 岗决定是否补一个极简 `/v1/persons` 切换按钮 + 打 `arm64-v8a` Release APK + 真机录屏；<br>• 全力更新 6 份竞赛 Word、答辩 PPT 与纯净 `git archive` 源码 ZIP | • A + 队长高强度跑 `reconstruct_garment_v9` / `reconstruct_head_v9`（`mesh+bake` 单模约 14 分钟）；<br>• B 岗必须完成 Web/Android 双端 `/v1/persons` 切换 UI 与 10+ 衣物显存调优；<br>• C 岗重跑全包门禁与压测 | • 把 `stage_bake`（当前 CPU 约 12.6 分钟）迁移至 CUDA/PyTorch3D/`nvdiffrast`（压缩至 `< 30 s`）；<br>• 升级 Web/Android PBR 法线与织物各向异性高光 Shader；<br>• 补齐真实用户账户、云端存储与自动化运维流水线 |
| **预期收益** | **确定性最高**：功能全链路真实跑通、3D 头模达到 360° 无洞水密高清水准、留足 `12/11–14` 联调/真机/文档/互审窗口 | **作品呈现最震撼**：全部展示单品均为真拍重建，双真人模特同台对比；但无明显余量，任意一件建模返工都会压缩文档时间 | **商业价值与真实度突破代差**，真正解决大动作换姿与静态服装贴图感 |
| **主要风险** | `person-002` 若仅保留接口级与 stand-in 验收（未上真实第二人），评委追问时需明确交代技术边界 | `12/09–11` 若采集光线不均或服饰褶皱穿模返工，可能导致 `12/14` 竞赛材料来不及润色与复验 | **无法赶上 `12/15` 竞赛交付**，不适合作为本周主线（适合评奖后或二期孵化） |

---

## 五、 需要你拍板决定的 5 个关键问题

为锁定接下来 7 天（`12/09 – 12/15`）的执行清单，请确认以下 5 项决策：

1. **主线选择**：接下来优先走 **路线 A（现有高水准成果合并封板、保文档与稳定交付）**，还是 **路线 B（先花 1–2 天补拍真衣与真人 `person-002` 再封板）**？
2. **PR `#66` 处理与终稿衣物规模**：
   - 是否立即审查并合并 A 岗的 **PR `#66`**（将基础 `top-003/outer-003` 等 6 件新衣合入主干）？
   - 终稿包中是保留 **全部 12 件衣物**，还是剔除早期摩尔纹较重的模板件、精选外观最佳的 **8 件核心衣物**（保证 Demo 中“点开每一件都好看”）？
3. **`person-002` 定位**：在 `12/15` 前，你倾向于：
   - **方案 3a**：快速补拍一位真实模特视频 + 跑通 4K 头部嫁接，并在 Web/Android 做出切换按钮；
   - **方案 3b**：用当前接口回归 + `stand-in` 作为框架验证留档，真机主流程重点展示高精 `person-001` 与多线程/多模特工程能力？
4. **Git LFS（`shared-models/`）是否升级至 `v5`**：是否要把最新验证通过的 **`fullbody-2dgs-v5-head4k-r3`（含 4K 水密 `person-001.glb` 与修复后 `outer-001.glb`）** 及合包结果同步推上 Git LFS 并部署到共享测试后端，供 B/C 立即全员对齐？
5. **AI 推荐与竞赛文档收口节奏**：是否今日起即要求 C 岗针对 `Q04-ai` 深色通勤 5 条偏差修改 Prompt 复测达标（≥ 95%），并确定 `competition/` 最终去 `待填-` 定稿日（建议不晚于 `12/13` 晚完成全部 Word/PPT/源码包互审）？

---

## 六、 2026-12-09 全仓工程审查与完善收口对照

按上述决策基线推进工程加固（分支 `feat/v5-engineering-hardening`），截至 `2026-12-09` 实际完成与诚实边界如下：

| 原 12/08 缺口 / 任务书项 | 2026-12-09 实际落地状态 | 实测结果与客观限制 |
| :--- | :---: | :--- |
| **P0-1 PR #66 衣物管线缺陷** | ✅ 已修复 | 提取 `garment_pipeline_core.py`，修复 PLY EOF/UV 焊接/有符号 SDF/同向射线/下肢分叉拟合；`reconstruction/tests` **43 项全过（skipped=1[Blender]）** |
| **P0-2 异步重建任务与上传** | ✅ 已修复 | `bottom` 返回 422、禁止跨人物回退、`publishing` 原子锁 `409`、进程树强杀与 TTL、流式 `413` 限流、环境变量配置与 Web 取消态 |
| **P0-3 `v5-final` 终版统一包** | ✅ 已发布 | `shared-models/fullbody-2dgs-v5-final`（7 件，LFS + `SHA256SUMS.txt`），保留 `v4` 不覆盖；`export_glb_guard` 7/7 clean，隔离 DB API 下载 SHA-256 全一致 |
| **P1-1 全端多模特动态切换** | ✅ 已打通 | `/v1/persons` 与 `body_measurements`/`source` 打通；Web `#remotePersonBar` 与 Android `RemotePersonPickerDialog` 可动态切换，移除 `168/60` 硬编码 |
| **P1-2 `person-002` SMPL-X 拟合** | 🟡 工程就绪（非真人完成） | `kintree_table`（`uint32` 哨兵规范化）、正侧面联合拟合与统一平面跑通实权重 **12/12（0 skipped）**；缺真人采集素材，诚实标记 `tech_verify_only` |
| **P1-3 AI 推荐（>=95%）** | 🟢 规则与测试全过（mock + 模拟LLM） | `recommender.py` 5 条 Prompt 规则 + 确定性护栏 + 54 条推荐/20 条引导评测集；`v5-final` `mock` 评测 **54/54 (100%)**，离线 LLM 纠偏全过；线上真 Key 复测待配环境变量执行 |
| **P1-4 资产质量门禁** | ✅ 已增强 | 非流形边、焊后破洞环、UV 异常、GLB 禁用扩展与材质、共线法线切平面穿模统计及 `--head-scan` 头扫对比；区分自动过检与人工外观验收 |
| **P1-5 Release APK & Web E2E** | 🟡 APK+Web 完成（待真机录屏） | `arm64-v8a` Release APK（`48.38 MB`，`SHA-256 = 23a8883d...`）+ JUnit **19 类 100 项**通过；Web E2E 全 6 件 + 双人物切换 `0 error`；本机未接 Xiaomi 真机，真机录屏待补 |
| **P1-6 自动化 CI** | ✅ 已建立 | 新增 `.github/workflows/ci.yml`（5 个 Job），YAML 校验及本地全部非 Android 命令复跑通过 |
| **P1-7 文档与竞赛材料** | ✅ 已同步 | 同步更新全仓 Markdown、5 份竞赛 Word、2026-12-09 版 PPT 及重建并解压复验干净源码 ZIP |
