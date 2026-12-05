# 全身统一建模 + 分层穿衣系统 7 天团队重构方案（11/30–12/07）

## 1. 架构转向原因与分支保底策略

### 1.1 为什么要推翻“照片头拼素模假人”旧方案
- **旧方案痛点**：将高分辨率照片风 2DGS 头部模型（`head-v9`）硬拼接到无纹理素色 SMPL-X T-pose 假人躯干上，导致头部与身体材质、光照、色温与细节密度天然处在**两个完全割裂的视觉图层**上，同时颈部接合与头顶封口易产生漂浮感或穿洞，难以达到评审演示水准。
- **新方案核心升级**：
  1. **全身统一建模**：以用户**身高、体重及三围（胸围/腰围/臀围）**约束 SMPL-X 参数化人体（采用自然放松的 30° 站姿 **A-pose**），并生成头部、颈部、躯干与四肢共享同一套 `2048×2048` PBR 纹理图集的全身模型（`person-001.glb`），从根源上消除“头身双图层撕裂感”；同时在纹理生成管道中预留 `--multiview-dir` 接口，便于接入真实用户全身多视角环拍烘焙。
  2. **2 层 × 3 槽位服装分层覆盖**：建立严格有序的穿搭图层协议：
     - **Layer 1**：`inner_top`（内搭上衣：`top-001` 白色印花短袖、`top-002` 炭黑打底长袖）与 `bottom`（下装：`bottom-001` 深蓝修身牛仔裤、`bottom-002` 卡其休闲长裤）。
     - **Layer 2**：`outerwear`（外搭：`outer-001` 藏青开衫夹克、`outer-002` 浅灰套头卫衣），声明 `covers_slots: ["inner_top"]`。
     - 通过几何层间间隙强约束（L1 vs Body `>= 4.0–5.0 mm`，L2 vs Body `>= 12.1 mm`，L2 vs L1 `>= 5.0 mm`）保证外层完整覆盖或从门襟自然露出内层且 **零穿模**。

### 1.2 双分支保底机制
- **`main` 分支（固定基线 `6090470`）**：保持原单槽位流程与可演示 APK 不变，**禁止在未验收前覆盖 `main`**，确保任何情况下都有稳定保底版本。
- **`feat/fullbody-layered-tryon` 分支（新重构开发主线）**：服务端协议（`db.py`、`asset_validation.py`、`importer.py`、`app.py`、`recommender.py`）、Android 多槽位分层渲染（`LayeredOutfitState.kt`、`TryOnScreen.kt`）、纯 numpy 重建器（`reconstruction/build_fullbody_layered_avatar.py`）均已在本分支完成基础联调，团队未来 7 天全部基于本分支推进，并在 **12/07 冻结前** 完成合入审批。

---

## 2. 冻结前 7 天团队分工计划（2026-11-30 至 2026-12-07）

> 里程碑节点：**12-03 中期联调验收**（真实全身纹理 + 真机 6 件服装联调通畅）；**12-07 功能冻结**（全套包体、文档与演示视频定稿）。

### A（3D 资产与人体采集）
- **核心职责**：全身标准采集规范落地 + 真实服装版型与贴图向 A-pose 分层模板迁移。
- **排期与交付**：
  - **11/30–12/01**：组织真人穿紧身/修身纯色衣裤拍摄 **全身 360° 环拍视频**（正面、侧面、背面、头顶覆盖完整），精确软尺实测并记录**身高、体重、胸围、腰围、臀围**。
  - **12/02–12/04**：将真拍多视角纹理整理为标准化输入（`--multiview-dir`），配合组长完成真人皮肤与发型色温一致性校正；收集并裁剪 **6 件真实服装**的正/背面高清纹理图替换合成底图，按 `inner_top` / `bottom` / `outerwear` 对齐 `Front+Back UV` 图集。
  - **12/05–12/07**：使用 `export_glb_guard.py` 与 `validate_asset_package.py --expected-garments 6` 完成最终 7 件资产（1 人体 + 6 服装）质检，核查开衫门襟露出度、袖长及腋下无穿模后打包交付联调包。

### B（Android 端渲染与交互）
- **核心职责**：基于 `feat/fullbody-layered-tryon` 打磨多槽位分层试穿体验与真机性能验证。
- **排期与交付**：
  - **11/30–12/01**：真机安装本分支分层 Demo APK（小米 17 Pro / 旗舰真机），核对 `TryOnScreen` 多 `ModelNode` 同屏渲染光影、默认组合与单手旋转流畅度。
  - **12/02–12/04**：完善 `内搭 L1` / `外套 L2` / `裤装 L1` 槽位选择器视觉动效、`"脱掉外套" / "不穿外套"` 一键切换反馈及 `coverageNotice` 提示文案；联调后端 `/v1/recommendations` 返回的 `outfit_garment_ids` 整套推荐一键穿戴。
  - **12/05–12/07**：接入真拍+真实服装最终数据包完成整机端到端回归，记录真机冷启动耗时、60fps 帧率区间及内存峰值，输出真机测试截图与录屏。

### C（后端服务与 AI 穿搭推荐）
- **核心职责**：服务端分层资产托管、固定 ngrok 隧道发布及多层穿搭推荐评测回归。
- **排期与交付**：
  - **11/30–12/01**：部署 `feat/fullbody-layered-tryon` 分支 `server/` 至服务机，开放固定 ngrok 端点，确认 `/v1/health` 与 `ngrok-skip-browser-warning` 联调正常。
  - **12/02–12/04**：使用 `validate_asset_package.py --expected-garments 6` 导入最新 6 件分层资产包，验证 `/v1/catalog` 正确返回 `slot`、`layer`、`covers_slots`，且 `/v1/recommendations` 正确返回含 `inner_top + bottom (+ optional outerwear)` 的 `outfit_garment_ids` 整套方案（无同槽重复推荐）。
  - **12/05–12/07**：针对分层穿搭场景更新并复跑 AI 推荐 **30+20 基准评测集**（校验多层搭配合理性、槽位合法性及响应耗时），汇总服务端接口压测与评测指标供文档同步。

### 组长（技术统筹 / 全身纹理烘焙 / 答辩收口）
- **核心职责**：真实环拍视频到全身 UV 的贴图烘焙接入、全端阻塞统筹与赛前冻结收敛。
- **排期与交付**：
  - **11/30–12/02**：基于 `reconstruction/build_fullbody_layered_avatar.py` 中预留的 `multiview_dir` 钩子，接入多视角投影纹理烘焙与接缝羽化，实现“真拍面部/发型/肤色一键映射至定制尺寸 SMPL-X 统一 `2048×2048` UV 图集”。
  - **12/03–12/05**：主持中期端到端联调验收；统筹解决真拍纹理与真实服装在真机 SceneView 中的色差、阴影与加载性能问题；决定是否将 `feat/fullbody-layered-tryon` 合并回 `main`。
  - **12/06–12/07**：录制 **1080p 完整端到端演示视频**（展示体测定制全身像 → 穿内搭与裤装 → 一键加穿/脱掉外套清晰展示层覆盖 → AI 整套穿搭推荐）；执行比赛文档同步脚本更新 5 份 `competition/待填-*.docx` 与答辩 PPT，按期完成 12/07 功能冻结。

---

## 3. 统一验收门槛清单

1. **几何与门禁**：`export_glb_guard.py check` 必须 `7/7 clean, 0 blocked`；`validate_asset_package.py --expected-garments 6` 必须返回 `"ok": true`（退出码 `0`）；所有分层服装间隙均严格 `> 0 mm`。
2. **视觉与图层**：头部、颈部与躯干四肢同属一张 `2048×2048` PBR 纹理图层；`outer-001` 开衫需在胸前清晰露出 `top-001` 内搭；`outer-002` 套头卫衣需完整包覆 L1 上衣无透穿。
3. **测试与仓库洁净**：`server/tests`、`reconstruction/tests/test_layered_outfit_math.py` 与 Android 全部 JUnit 单元测试均为 0 failed；`git status` 严禁跟踪任何 `.glb`、`outputs/`、`local-data/`、`assets/local-demo/` 或个人影像文件。
