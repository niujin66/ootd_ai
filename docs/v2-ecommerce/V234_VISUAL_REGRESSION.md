# 衣序 OOTD AI V2.3.4 — 三维视觉回归与三大遗留缺陷独立实验报告

> 更新日期：`2026-12-30`｜**只读红线**：本轮未修改任何 `shared-models/` 正式 8-SKU 或候选 4 件 GLB 模型；所有实验 GLB、对比图与联合回归输出仅保存在 `outputs/` 下。
> 总体状态：联合分支全量回归与无遮脸 **`PASS`** ｜ 三大历史视觉缺陷独立实验诊断 **`PASS`**（归档为 V2.4 候选/诊断依据，**均不进入 V2.3.4 生产资产**）

---

## 一、联合分支（PR #94 + PR #95 @ `8dae410`）本轮实际重跑结果

本轮在临时本地联合验证分支 `verify/v2.3.4-joint-pr94-pr95 @ 8dae410`（`C:\ootd_v234_joint_verify`）上**全部实际重新执行**（输出目录：`outputs/v234-joint-regression/`，**绝非引用 V2.3.3 历史数据**）：

### 1.1 GLB 完整性、SHA、manifest 与零死字节门禁（`PASS`）
- `check_glb_lfs_assets.py`：`[GLB-PREFLIGHT-OK] checked=19 errors=0`（exit `0`）
- `export_glb_guard.py`：8-SKU **`9/9 clean`**、body-presets **`3/3 clean`**、candidates **`4/4 clean`**
- `validate_asset_package.py --expected-garments 8`：通过（exit `0`）
- 候选 4 件 SHA + manifest + `bottom-003.glb` 死字节检查：**`CANDIDATE_MANIFEST_SHA_DEADBYTE_OK (4/4)`**

### 1.2 12 组原版 & 候选严格 HTTP 双跑（`PASS`）
- 鉴权检查：`{'missing_token': 401, 'invalid_token': 401, 'valid_token': 200}`
- `orig`：**`12/12 MATCH`**（`mismatch=0, errors=0`，`http-orig-12.log`）
- `cand`：**`12/12 MATCH`**（`mismatch=0, errors=0`，`http-cand-12.log`）

### 1.3 96 组单件适配 + 24 组尺码推荐（`--reparse-glb`，原版 8-SKU，`PASS`）
- 工具：`reconstruction/tools/benchmark_garment_adaptation.py`（耗时 `2m 12s`，exit `0`）
| 矩阵 | 用例数 | 外表面穿模均值 | 中位 / P95 / 最大 | `>5%` / `>10%` | `non_finite` / `seam_exceed` | 报告与重解析最大差 | 耗时 P50 / P95 / Max (ms) | 置信度 (`H/M/L`) |
| --- | ---: | ---: | --- | :---: | :---: | ---: | --- | :---: |
| **`MATRIX-96`** | `96` | **`1.15%`** | `0.57% / 4.12% / 14.19%` | `4 / 1` | `0 / 0` | **`0.0%`** | `616.3 / 2130.5 / 2201.1` | `52 / 23 / 21` |
| **`RECOMMENDED-24`** | `24` | **`0.72%`** | `0.58% / 1.61% / 2.36%` | **`0 / 0`** | `0 / 0` | **`0.0%`** | `506.6 / 1586.7 / 1713.4` | `14 / 10 / 0` |
> 说明：唯一 `>10%` 为 `top-002` 在 `preset-l` 强穿偏紧 `S` 码（`14.19%`, `low` 置信度）；所有 24 组自然推荐尺码均 `≤ 2.36%`、`low = 0`。

### 1.4 288 组叠穿双跑 + Case 07/08 + 19 组八视角光栅验证（`PASS`）
- 工具：`outputs/v234-joint-regression/run_joint_288_and_19rasters.py`（执行时间 `2026-12-30T11:44:23Z`，耗时 `1204.8s`，exit `0`）
| 指标 | 原版 288 组 (`189.07s`) | 候选 288 组 (`169.83s`) |
| --- | :---: | :---: |
| 分级 (`none / warning / incompatible`) | `105 / 97 / 86` | **`110 / 89 / 89`** |
| `mean_ext_io_pct` / `max_ext_io_pct` | `9.44% / 96.48%` | **`9.18% / 83.03%`** |
| `mean_ext_oi_pct` / `mean_obody_pct` | `7.44% / 0.18%` | **`7.23% / 0.14%`** |
| 失败数 | `0` | **`0`** |
- **说明**：`288` 组叠穿成功执行完毕（`failed=0`）**不代表**全部搭配均兼容——其中候选 `110` 组正常（`none`）、`89` 组警告（`warning`）、`89` 组不兼容（`incompatible`）。
- **基线复用说明**：`2027-01-02` 最终封板修复仅修改 `android/tools/`、`.github/workflows/ci.yml` 与 `docs/v2-ecommerce/`，**相对联合验证基线 `8dae410`，`reconstruction/`、`server/`、`web/`、`shared-models/` 零新增改动**，因此合规复用上述实跑结果。
- **Case 07（`preset-m + top-002 M + outer-002 M`）**：原版 `1.12% none` → 候选 **`1.88% none`**。
- **Case 08（`preset-m + top-002 XL + outer-002 M`）**：候选 **`5.97% incompatible`**。
- **19 组八视角光栅验证（18 组 `warning→none` + Case 07）**：**19/19 全部 `worst_inner_saer ≤ 0.00020`（`0.02%`）**（16 组 `0.00000`，仅 `M118 / M178 / M150` 为 `0.00020`）。

---

## 二、10 组关键组合 × 8 视角离线光栅（PR #94 专项视觉基线）

产物目录：`outputs/v234-release-readiness/visual_8view/`（几何对象 ID 光栅，非 PBR 截图，8 方位角 `0°–315°`）：
- 80 帧全部无遮脸；`bottom-001 L/L`（`1.61%`）与 `bottom-002 L/L`（`1.40%`）裤腿彻底无网格尖刺；`top-002 S + outer-001 S` 正面内搭露出仅 `6 px`（`outer-001 clip=0.02%`）。
- 确认遗留缺陷：`top-003 M + bottom-003 M` 腰带穿透下摆、`outer-002 M` 重建凹凸毛边。

---

## 三、三大历史遗留视觉缺陷独立实验（**均不进入 V2.3.4 生产资产**）

| 实验对象 | 核心数据 | 归档处置 |
| --- | --- | --- |
| **`bottom-003` 局部收裤腰** | `0 / -6 / -10 / -14 mm`：腰带外露 `34.93% → 14.24% → 7.78% → 4.99%`；`-10 mm` 时穿模率由 `0.18%` 降至 **`0.06%`**，接缝 `0.0 mm` | **归档为 V2.4 优先候选**（未修改正式资产） |
| **`top-002` XL 腋下黑边** | `clip=0.98%`，正面躯干框内 `body` 露出 `1,715 px` vs `inner` `14,540 px`；对照 WebGL `15_share02_1440.png` 实锤为 `preset-m` 人体几何穿出 + 暗色贴图 | 保留诊断证据，待 V2.4 局部几何修复 |
| **`outer-002` 局部平滑** | 粗糙度 `6.346 → 3.339 mm`（`-47.4%`）、Case 07 `1.88% → 1.59% none`，**但 `max_disp_mm = 143.937 mm`** | **严禁进入正式模型**（需先限幅防拉扯） |
