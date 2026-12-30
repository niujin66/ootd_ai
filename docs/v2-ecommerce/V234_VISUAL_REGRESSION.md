# 衣序 OOTD AI V2.3.4 — 三维视觉回归与三大遗留缺陷独立实验报告

> 验收日期：`2026-12-30`｜脚本：`outputs/v234-release-readiness/run_visual_8view_and_experiments.py`（耗时 `395.3s`，退出码 `0`）
> **只读红线**：本轮未修改任何 `shared-models/` 正式 8-SKU 或候选 4 件 GLB 模型；所有实验 GLB 与对比图仅保存在 `outputs/v234-release-readiness/` 下。
> 总体状态：几何防回归与无遮脸 **`PASS`** ｜ 三大历史视觉缺陷诊断 **`PASS`**（**已定位根因与候选参数，尚未修改正式资产**）

---

## 一、几何算法与资产零变动声明

经执行 `git diff --name-only origin/main..HEAD -- reconstruction/ server/ shared-models/`，输出为 **空（`ZERO_CHANGES`）**。因此：
- **本轮实测**：12 组原版/候选 HTTP 双跑（`12/12 MATCH`、`mismatch=0`、`errors=0`，鉴权 `401/401/200`）、S/M/L 24 份 GLB 真实性审计、10 组 × 8 视角离线光栅（80 帧）与三大遗留问题独立实验；
- **引用同算法同资产 V2.3.3 基线**（`d2568a8` / `52e509c`，归档位于 `outputs/v233-main-recovery/regression-96-24-288/`）：Case 07 `1.88% none`、Case 08 `5.97% incompatible`、96 组单件均值 `1.07%`、24 组均值 `0.63%`、288 组叠穿 `110 / 89 / 89`、19 组光栅 `0.02%`。（本轮未重复耗时全矩阵重跑，由 Ubuntu CI 同步核验关键门禁。）

---

## 二、10 组关键组合 × 8 视角离线光栅验收（诚实口径：几何对象 ID 光栅，非 PBR 截图）

产物目录：`outputs/v234-release-readiness/visual_8view/`（每组 8 方位角 `0°/45°/90°/135°/180°/225°/270°/315°`）：

| 编号 | 组合 | 体型 | 实测穿模率 (`outer_surface_visible_clip_rate`) | 层级决策 | 8 视角目视观察 |
| --- | --- | --- | --- | :---: | --- |
| 01 | `top-002` M | `preset-m` | `0.42%` | `none` | 8 视角无遮脸，背部/下侧零星微点透出 |
| 02 | `top-003` L | `preset-l` | `0.69%` | `none` | 8 视角无遮脸 |
| 03 | `outer-001` M | `preset-m` | `0.00%` | `none` | 8 视角无遮脸，轮廓完整 |
| 04 | `outer-002` M | `preset-m` | `0.08%` | `none` | 无遮脸，但边缘与下摆可见历史已知重建凹凸毛边 |
| 05 | `bottom-001` L | `preset-l` | `1.61%` | `none` | **裤腿 8 视角彻底无网格尖刺**（`05_bottom-001_L_L.png`） |
| 06 | `bottom-002` L | `preset-l` | `1.40%` | `none` | 裤腿平滑无尖刺 |
| 07 | `bottom-003` L | `preset-l` | `0.09%` | `none` | 整体平滑 |
| 08 | `top-003` M + `bottom-003` M | `preset-m` | 内搭 `0.79%` / 下装 `0.18%` | `none` | **确认缺陷**：`bottom-003` 深灰腰带整圈穿透 `top-003` 下摆（`08_top-003_bottom-003_M_M.png`） |
| 09 | `top-002` M + `outer-002` M | `preset-m` | 内搭 `0.42%` / 外套 `0.13%` | `none` | 无遮脸，领口仅极细微 `25 px` 内搭露出（`09_top-002_outer-002_M_M.png`） |
| 10 | `top-002` S + `outer-001` S | `preset-s` | 内搭 `1.39%` / 外套 `0.02%` | `none` | **S 码极干净**，正面内搭仅 `6 px`，零袖片穿出（`10_top-002_outer-001_S_S.png`） |

---

## 三、三大历史遗留视觉缺陷独立实验结论

### 实验 A：`bottom-003` 裤腰收紧（`0 / -6 / -10 / -14 mm`）
- 对比图：`outputs/v234-release-readiness/experiments/bottom003_waist/compare_bottom003_waist_pull.png`
| 收腰量 (mm) | 腰带异常露出像素 | 露出占比 | 下装穿模率 | 接缝最大间隙 (mm) |
| ---: | ---: | ---: | ---: | ---: |
| `0.0` | `1,411` | `34.93%` | `0.18%` | `0.0` |
| `6.0` | `574` | `14.24%` | `0.09%` | `0.0` |
| **`10.0`（推荐候选）** | **`313`** | **`7.78%`** | **`0.06%`** | **`0.0`** |
| `14.0` | `200` | `4.99%` | `0.14%`（轻微反弹） | `0.0` |
- **结论**：**`-10 mm`** 为最佳候选参数——露出面积减少 **78%**，同时下装穿模率反而降至 `0.06%`，接缝保持 `0.0 mm`。建议 V2.4 立项制作新候选版本并在 WebGL/Android 真机复验后切换。

### 实验 B：`top-002` XL 腋下黑边诊断
- 诊断图：`outputs/v234-release-readiness/experiments/top002_armpit/diag_top002_xl_body_vs_garment.png`
- 实测数据：`top002_outer_clip_pct = 0.98%`；正面躯干框内 `body` 异常露出像素 **`1,715 px`** vs `inner` **`14,540 px`**。
- **结论**：对照 WebGL 真实分享截图 `15_share02_1440.png` 与纯几何对象 ID 图 `diag_top002_xl_body_vs_garment.png`，已实锤左右腋下对称黑块正是 **`preset-m` 人体模型在袖口下缘与胸侧之间的真实几何穿模缺口（叠加上原人体暗色贴图）**。
- 注：本地 `server\.venv` 未安装 PIL/cv2，未对人体内嵌 PNG/JPEG 做亮度直方图统计（已在 JSON 中如实标注 `cv2/PIL not installed`）。

### 实验 C：`outer-002` 局部拉普拉斯平滑（`lambda=0.35, 3 iters`，保护 `10,604` 边界顶点）
- 实测数据：表面粗糙度 **`6.346 mm → 3.339 mm`（降幅 47.4%）**，平均位移 **`2.924 mm`**，Case 07 冲突率由 `1.88% none` 进一步改善至 **`1.59% none`**。
- **风险警示（严禁盲目覆盖）**：**`max_disp_mm = 143.937 mm`**，表明局部存在极端异常长边/离群顶点拉扯。因此**暂不将实验 GLB 合入候选资产**，V2.4 需先增加单步位移限幅与离群顶点保护后再验证 PBR 表面观感。
