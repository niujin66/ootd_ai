# 下一阶段团队详细任务分工：`fullbody-2dgs-v5`（高清头部 × 接缝根治 × 多件真实衣物 × 新模特 `person-002`）

> **发布日期**：2026-12-06  
> **适用主干基线**：`main`（已包含 `fullbody-2dgs-v4` 全套 7 件 GLB、2DGS 扫描源件与点云权重、异步 `POST /v1/reconstruct/jobs`、以及 `reconstruction/person002/` 脚手架）  
> **团队四岗制**（参见 [统一开发与协作规范](team-standards.md)）：队长 `@niujin66` ｜ A 岗（3D 重建与资产）`@VowVole` ｜ B 岗（Android / Web 客户端）`@Journey668` ｜ C 岗（服务端、校验门禁与集成测试）`@uniquebugle-stack`

---

## 一、 现状基线与共享模型/权重拉取说明

本轮主干已将当前真实人物头像、真实衣物资产包、2DGS 扫描源码/权重与 `person-002` 脚手架全部纳入仓库，队友拉取后可直接基于同一份权重与基线展开协同优化：

### 1. 拉取 Git LFS 模型与权重

仓库已启用 **Git LFS** 托管 [shared-models/](../shared-models/README.md)（共 30 个文件、约 `61.4 MB`，单文件均 `< 13 MB`）：

```bash
git pull origin main
git lfs install
git lfs pull
```

包含资产：
- `shared-models/fullbody-2dgs-v4/`：`person-001.glb`（70,191 面真人 2DGS 头像嫁接体）、`outer-001.glb`（实拍投影藏青连帽卫衣）、`top-001/002`、`bottom-001/002`、`outer-002`、`manifest.json`。
- `shared-models/2dgs-scans/`：`capture-me-upperbody-v9/` 与 `capture-me-v9-head/` 的 `.glb`、`albedo_2048.png`、`normal_2048.png` 与 SfM 统计。
- `shared-models/2dgs-checkpoints/`：`garment-hoodie-v2` 与 `garment-hanger-v1` 的 `point_cloud_iter10000.ply`、`refined_poses.json` 与 `train_stats.json`。

### 2. 一键自检 / 拉取第三方预训练权重

SegFormer、Depth-Anything-V2、SuperPoint/LightGlue、PIXIE/SMPL-X 等开源大模型总计超 `3.2 GB`，由 [download_pretrained_weights.py](../reconstruction/download_pretrained_weights.py) 统一管理：

```powershell
python -u reconstruction/download_pretrained_weights.py --dry-run
python -u reconstruction/download_pretrained_weights.py
```

---

## 二、 下一阶段四大核心攻关目标（`fullbody-2dgs-v5`）

针对当前试穿体验仍存在的四类不足，下一阶段明确锁定以下 4 项工程目标：

### 目标 1：彻底根治未焊接 UV 接缝撕裂与侧腰过渡色差
- **问题定位**：`xatlas` 或 Blender 导出时同一 3D 坐标在 UV 接缝处会拆分为多顶点索引；直接跑平滑、法向插值或外推清障时会将接缝拉开形成裂缝（`fullbody-2dgs-v4` 已在 `fit_2dgs_garment_to_avatar.py` 中通过 `_weld_positions` 修复）。同时实拍正背面投影在腋下侧腰区仍有轻微曝光过渡差。
- **攻关方案**：
  1. 将 `_weld_positions` 拓扑焊接逻辑抽为公共工具，覆盖 Blender 减面/平滑脚本与全部衣物处理工具；
  2. 优化 `project_real_hoodie_onto_outerwear` 侧向法线过渡混合曲线（增大软过渡带宽并引入色相/亮度双边对齐），消除侧腰接缝色差；
  3. 在自动化门禁中增加 **UV 接缝闭合检测**：检查同 3D 位置分组或相邻 UV 岛接缝最大偏移 `< 0.5 mm`，防止未焊接接缝再次流向客户端。

### 目标 2：解决头部建模不够高清问题（2048 广角裁切 → 4K 五官特写重建）
- **问题定位**：当前 `person-001.glb` 头部裁切自上半身广角视频（脸部有效像素较低、仅 2048 贴图），放大后五官锐度、发丝与耳廓细节不足。
- **攻关方案**：
  1. **专拍高精头部采集**：按 50–70 cm 近距离采集 4K 环绕视频（平视 + 轻俯仰 + 五官特写，均匀漫射光避免头顶过曝），抽 80–96 帧；
  2. **2DGS 精训与 4K 烘焙**：在重建阶段升至 `15,000–20,000` 步与 `4096×4096` Albedo/Normal 烘焙（或局部重划 UV 优先分配脸部/眉眼高像素占比）；
  3. **局部高模嫁接**：优化 `graft_2dgs_upperbody_to_standing.py` 中头部区域网格分辨率（保留 `35,000–45,000` 面脸部/头发细节、减面仅限于后脑与衣领过渡）、发际线/耳背暗角修补与皮肤 Roughness 细调。

### 目标 3：扩充真实 2DGS 衣物库（6 件 → 10–12 件）
- **问题定位**：现阶段仅 `outer-001` 完成了实拍重建投影，其余内搭、裤装与外套仍偏少。
- **攻关方案**：
  1. **严格采集规范**：优先采用**充气人台或硬质立体撑架** 360° 均匀拍摄（严禁软衣架扁平塌缩悬挂及真人穿戴大幅晃动）；
  2. **首批扩充清单（新增 4–6 件真衣服）**：
     - `outer-003`：实拍机能冲锋衣 / 夹克（立体立领与门襟）
     - `outer-004`：实拍针织开衫 / 毛衣（粗织肌理）
     - `top-003`：实拍纯棉休闲长袖 / 衬衫（翻领与袖口）
     - `top-004`：实拍印花重磅短袖（多角度清晰胸标）
     - `bottom-003`：实拍束脚工装裤 / 运动卫裤
     - `bottom-004`：实拍深色直筒西裤 / 垂坠长裤
  3. 统一通过 `reconstruct_garment_v9.py` + `fit_2dgs_garment_to_avatar.py` + `export_glb_guard.py check` 导出并控制单件 GLB `< 4 MB`。

### 目标 4：再建模一位全新模特 `person-002` 并打通双端切换
- **基线现状**：仓库已并入 `reconstruction/person002/`（测量、坐标校验、PIXIE/SMPL-X 适配、7/7 单元测试通过）与审查报告 [docs/person-002-audit.md](person-002-audit.md)。
- **攻关方案**：
  1. 选定区别于 `person-001`（`168 cm / 60 kg`）的全新标准模特（例如 `175 cm` 标准身型或女性/运动体型 `person-002`）；
  2. 使用 `reconstruction/person002/fit_body_person002.py` + Blender 构建光滑标准站姿身体，并嫁接经目标 2 升级的 4K 真实 2DGS 头部；
  3. 为现有及新增衣物生成 `person-002` 专属目录包（跨体型参数化套用 `fit_2dgs_garment_to_avatar.py` 清障与比例缩放），打通后端 `/v1/persons` + Web/Android 模特切换器。

---

## 三、 四岗详细任务分工表

| 岗位 | 分支建议 | 核心负责模块与交付物 | 具体子任务拆解 | 量化验收门槛 |
| :--- | :--- | :--- | :--- | :--- |
| **队长**<br>`@niujin66` | `main`<br>`feat/2dgs-head-4k` | 1. **目标 2（4K 高清头部重建）**<br>2. **真实物料统筹采集与版本发布** | 1. 拍摄并校验 `person-001` 近景 4K 头部与 `person-002` 头部视频 + 4–6 件充气人台真衣服 360° 视频（纯 ASCII 路径入组）；<br>2. 升级 `reconstruct_garment_v9.py` / 头部脚本支持 `4096×4096` 烘焙与面部 UV 权重倾斜；<br>3. 优化 `graft_2dgs_upperbody_to_standing.py` 头部精简保真度与肤质光影；<br>4. 组织 `fullbody-2dgs-v5` 定稿评审、Git LFS 更新与竞赛汇报材料定版。 | 1. 新头部 `head` 贴图 `4096×4096`、五官放大无糊块/过曝，颈部接缝肉眼不可见；<br>2. 采集视频全部通过 `capture_analyzer.py`；<br>3. Git LFS 目录整洁可一键复现。 |
| **A 岗**<br>`@VowVole` | `feat/a-seam-garments-p2` | 1. **目标 1（UV 接缝零撕裂规范化）**<br>2. **目标 3（新增 4–6 件真实衣物）**<br>3. **目标 4（`person-002` 身体构建与衣物跨体型拟合）** | 1. 排查所有已有衣物与 Blender 导出管线，统一接入 `_weld_positions` 与侧腰软混合（修复 `outer-001` 右侧腋下轻微色差过渡）；<br>2. 运行 `reconstruct_garment_v9.py` + `fit_2dgs_garment_to_avatar.py` 重建并配准 `top-003/004`、`outer-003/004`、`bottom-003/004`（含裤装拟合分支扩展）；<br>3. 基于 `reconstruction/person002/fit_body_person002.py` 生成 `person-002` 站姿身体骨架与网格，完成 2DGS 头部嫁接与全部 10+ 件衣物跨体型拟合、出图自检。 | 1. 每件衣物单件 GLB `<= 4 MB`、`export_glb_guard.py` 0 禁用扩展；<br>2. 三视角正交渲染无臂/胸穿模、无 UV 裂缝；<br>3. `person-002` 胸围/腰围/臀围实测误差满足 `person002/tests` 门禁。 |
| **B 岗**<br>`@Journey668` | `feat/b-multi-avatar-pbr` | 1. **Web & Android 多模特切换（`person-001` / `person-002`）**<br>2. **4K 贴图内存优化与 PBR 光影精调** | 1. Web（`web/src/main.ts`、`catalog.ts`、`viewer.ts`）与 Android（`CatalogViewModel` / UI 列表）新增模特选择下拉/切换栏，支持从 `/v1/persons` 动态拉取并切换 `person-001` 与 `person-002` 目录；<br>2. 适配 10–12 件成衣缩略图与分类筛选（`GarmentUiCatalog.kt` + Web `resolveGarmentMeta` 动态元数据映射，避免硬编码新增 ID 丢失）；<br>3. 优化 Filament / Three.js 对 4K 头部贴图 + 多层衣服加载时的显存占用与 Mipmap 清晰度，实机验证 `3DGS 视频扫描` 任务状态轮询并录制验收图/视频。 | 1. Web `tsc --noEmit && vite build` 0 错误，Playwright/浏览器 0 控制台报错；<br>2. Android Debug/Release `arm64-v8a` APK 实机切换两模特 + 连续试穿 10+ 件衣服无 OOM、无闪烁；<br>3. Android 单元测试（99+ tests）全绿。 |
| **C 岗**<br>`@uniquebugle-stack` | `feat/c-seam-gate-v5-ci` | 1. **目标 1（自动化 UV 接缝 & 资产门禁）**<br>2. **多模特 `/v1/persons` 联调与 `fullbody-2dgs-v5` 部署验证** | 1. 在 `server/asset_validation.py` 与 `reconstruction/tests/` 新增 **UV 接缝裂边/孤立面片/穿模边界** 自动化检查项，防止未焊接接缝合入打包流程；<br>2. 验证 `server/reconstruct_jobs.py` 在真视频并发入队、取消、失败回滚与多模特（`person-002`）上传上架场景下的稳定性；<br>3. 完善 `validate_asset_package.py` 对 10–12 件衣物及多模特目录包的兼容，部署 `fullbody-2dgs-v5` 至测试后端并输出全链路压测与验收报告。 | 1. 新增接缝校验规则覆盖正反测试样例；<br>2. `server/tests`（117+ tests）全通过；<br>3. `person-001` 与 `person-002` 两套目录均成功导入并通过接口自动化回归。 |

---

## 四、 研发依赖与联调里程碑

```mermaid
flowchart LR
    M1["M1: 接缝门禁落地 + 4K头部与人台衣服新采集 (Day 1)"] --> M2["M2: 4K头部重烘 + 新增真衣服 + person-002出模 (Day 2-3)"]
    M2 --> M3["M3: Web/Android 多模特切换 + 4K显存调优 (Day 3-4)"]
    M3 --> M4["M4: fullbody-2dgs-v5 联调回归 + 真机/浏览器终验 (Day 5)"]
```

- **M1（基线对齐）**：全员执行 `git pull && git lfs pull` 拉通 `shared-models/` 与第三方权重；C 提交 UV 接缝门禁 PR；队长完成 4K 头部与人台衣服新视频采集分发。
- **M2（资产出包）**：A 产出 `person-002` 基础体型 + 修复色差的 `outer-001` + 4–6 件新增 2DGS 真衣物；队长产出 4K 头部并合入 `fullbody-2dgs-v5` 候选包。
- **M3（端侧联调）**：C 导入 `person-001` & `person-002` 的 `fullbody-2dgs-v5` 包至共享服务；B 完成 Web + Android 多模特切换与 10+ 件衣物列表兼容。
- **M4（终验封板）**：B 完成真机与浏览器全流程截屏/录屏验收；队长汇总验收结论，生成最终压缩包与 Git LFS 更新。

---

## 五、 群内可直接转发的协作指令模板

> 【`fullbody-2dgs-v4` 已推主干（含模型与权重）｜`v5` 团队攻坚分工启动】
> 1. 所有人请先执行：`git pull origin main && git lfs install && git lfs pull` 拉取最新代码与 [shared-models/](../shared-models/README.md)（含 2DGS 全套 GLB、头部/上身扫描与卫衣 `.ply` 权重，共 61.4 MB）；第三方开源权重运行 `python -u reconstruction/download_pretrained_weights.py` 检查/拉取。
> 2. 下一阶段 `fullbody-2dgs-v5` 重点攻克 4 件事：**① 根治 UV 接缝撕裂与侧腰过渡色差**、**② 4K 高清重烘人物头部**、**③ 扩充 4–6 件人台实拍真衣服**、**④ 完成第二位模特 `person-002` 建模与多模特切换**。
> 3. **具体分工**（详情见 `docs/sprint-tasks-20261207-2dgs-v5.md`）：
>    - **@VowVole (A 岗)**：基于 `shared-models/` 与新入库的 `reconstruction/person002/` 推进 `person-002` 体型拟合与 2DGS 头部嫁接；把 `_weld_positions` 焊接逻辑推到全部衣物/Blender 导出管线并修复 `outer-001` 右腋下轻微色差；批量重建与拟合新增 4–6 件实拍衣物（扩至 `top-003/004`、`outer-003/004`、`bottom-003/004`）。
>    - **@Journey668 (B 岗)**：Web 与 Android 新增多模特切换（`person-001` / `person-002`）与动态多件单品展示，调优 4K 头部贴图与多层试穿显存/Mipmap 清晰度，联调 `3DGS 视频扫描` 接口并输出新真机验收。
>    - **@uniquebugle-stack (C 岗)**：在 `asset_validation.py` 落地 UV 接缝闭合自动化检测门禁，回归 `reconstruct_jobs` 异步重建队列与多模特接口，负责 `fullbody-2dgs-v5` 双模特入库部署与终验记录。
>    - **我这边（队长）**：补充采集 4K 近景头部与人台真衣服素材，升级 4K 烘焙与肤质细节，统筹 `v5` 合拢定稿。
