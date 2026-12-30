# 衣序 OOTD AI V2.3.3 资产回归与裤腿尖刺修复报告

> 工作区：`C:\ootd_v233_recovery`（分支：`integration/v2.3.3-main-recovery`，基于 `origin/main @ bbf76b2`）
> 算法与缓存版本：`ADAPTATION_ALGO_VERSION = "garment-adapt-v2.3.3"`，`CACHE_SCHEMA_VERSION = "cache-v2.3.3"`
> 原始资产目录：`shared-models/fullbody-2dgs-v5-ecommerce-8sku/`（**零改动**，`ORIG_8SKU_UNCHANGED=True`）

## 一、裤腿网格尖刺修复与上装隔离（提交 `7174357`）

### 1.1 根因定位
来自历史诊断证据（`outputs/v233-team-integration/spike_diagnosis_before.json`）：`1_deformed` 变形阶段全部 **0 尖刺、0 翻转、0 跨中线**，爆炸源于碰撞与平滑阶段的五重耦合缺陷（双面壳内衬误匹配、点云中位数腿中轴跳变、硬切 `x=0` 跨腿撕扯、UV 碎片岛位移场断开、绝对坐标 Taubin 平滑反弹）。

### 1.2 核心修复与上装/外套严格隔离
- **仅对下装路径（`use_leg_axes=True`）启用**：
  - 连续平滑插值双腿中轴（`_build_leg_aware_centers`）。
  - 同腿与径向角度交叉校验（`rad_cos > 0.35`）。
  - UV 焊缝同步相对位移场平滑（`_smooth_displacement_field`）与同步累积 `step_disp`。
- **上装/外套路径（`not use_leg_axes`）严格隔离**：
  - 在 `collision.py` 的 `detect_and_resolve_collisions` 与 `resolve_residual_collisions` 中，当 `not use_leg_axes` 时**严格恢复 V2.3.2 顺序更新（Gauss-Seidel）**，彻底消除早期 `39f4afa` 对上装/外套的间接影响。

### 1.3 四象限交叉实验精确核验（`outputs/v233-main-recovery/cross_experiment_v233_fixed.json`）

| 算法 × 资产组合 | `ext_inner_outside_outer` | 冲突等级 | 客户端建议动作 | 外套几何摘要 | 内搭几何摘要 |
|---|---:|---|---|---|---|
| `v2.3.3_fixed` + **回退版 `outer-002`** (`392d2e63`) | **`1.88%`** | **`none`** | **`render`** | `1a8c08c05f42584dba786eae` | `6b7051d54570b92b5f2cdd84` |
| `v2.3.3_fixed` + **PR #84 8mm 外扩 `outer-002`** (`0b93259b`) | **`3.15%`** | **`warning`** | **`render_with_warning`** | `48eb81c21df496074640b1d5` | `6b7051d54570b92b5f2cdd84` |

### 1.4 下装修复收益与外表面穿透副作用权衡（最终重解析 GLB）

| 组合 | 最大尖刺 (mm) | 翻转三角面（修前参考 → 修后） | 外表面穿模（修前参考 → 修后） | 接缝间隙 (mm) | 置信度 |
|---|---:|---:|---:|---:|---|
| `preset-l + bottom-001 S` | `8.67` | `2559 → 533` | `2.06% → 2.82%` | `0.000` | `low` |
| `preset-l + bottom-001 M` | `7.58` | `1968 → 323` | `0.89% → 1.75%` | `0.000` | `low` |
| `preset-l + bottom-001 L` | `9.03` | `1574 → 240` | `0.40% → 1.61%` | `0.000` | `medium` |
| `preset-l + bottom-001 XL` | `8.97` | `1420 → 185` | `0.43% → 1.11%` | `0.000` | `high` |
| `preset-m + bottom-001 M` | `8.38` | `1735 → 282` | `0.44% → 1.60%` | `0.000` | `medium` |
| `preset-s + bottom-001 M` | `6.04` | `1667 → 147` | `0.27% → 0.53%` | `0.000` | `high` |
| `preset-l + bottom-002 L` | `7.94` | `1547 → 218` | `0.64% → 1.40%` | `0.000` | `high` |
| `preset-l + bottom-003 L` | `18.15` | `639 → 27` | `0.09% → 0.67%` | `0.000` | `high` |

> **诚实权衡说明**：尖刺修复与翻转面大幅下降（降幅约 `79%–96%`）的同时，因停止了对双面壳反法线内衬的假穿透猛推，部分组合的外表面几何穿模率出现小幅回升（如 `preset-m + bottom-001 M`：`0.44% → 1.60%`；`preset-l + bottom-002 L`：`0.64% → 1.40%`）。经本轮 WebGL 实显肉眼复核（`outputs/v233-main-recovery/webgl_screenshots/01_b01_L.png`、`03_b01_m_M.png`、`04_b02_L.png`、`05_b03_L.png`），正面均**无明显可见皮肤穿肉**。

---

## 二、PR #84 资产选择性回退与 4 个候选 GLB 核验（提交 `430ba6f`）

| 文件 | 处理动作 | 修复前（`main @ bbf76b2`）SHA-256 | 当前 SHA-256 | 大小 (B) | 核验状态 |
|---|---|---|---|---:|---|
| `outer-002.glb` | **回退 8mm 腰段外扩** | `0b93259b80d2508e66f0ab5b600252f3954fc07dcf5db4bc4e876cf334aaa022` | `392d2e6374d1aca3f805da90b045edfba2c6c434dcf6eb32240d05f767904290` | `1,958,804` | **PASS**（已备份至 `pr84_expanded_backup/`） |
| `top-003.glb` | **回退 16mm 腰段外扩** | `d7ba87f4472c72757d3cd84af5b445b98e1ea3207dbf550d5e6e81a698f60f7c` | `5127a00726a964e3d025a6647ac0a1fa0af0578376742730c934af3931712e90` | `2,138,260` | **PASS**（已备份至 `pr84_expanded_backup/`） |
| `bottom-003.glb` | **保留死字节清理** | `979d3e534ab39b31d31fe59e2dcee5e3c08e8b7092d1d3b8b5713c529aeffa11` | `979d3e534ab39b31d31fe59e2dcee5e3c08e8b7092d1d3b8b5713c529aeffa11` | `2,260,968` | **PASS**（`unused_bv=0`，省 `1,415,484 B`） |
| `top-002.glb` | **保留现状** | `7346abcf66cf2f2ea3633955a95d1852261113ace550f9dc586ae92d51d712d1` | `7346abcf66cf2f2ea3633955a95d1852261113ace550f9dc586ae92d51d712d1` | `1,858,300` | **PASS** |

- 回退原因汇总（结合历史 20 组扫描 `outputs/v233-team-integration/pr84_sweep/pr84_sweep_20.json`）：
  1. `outer-002` +8mm 永久外扩在 `main @ bbf76b2` 上使 Case 07 由 `1.88% (none)` 退化为 `3.15% (warning)`，直接触发 GitHub Actions Run #81 失败。
  2. `top-003` +8/+12/+16mm 永久外扩使 `outer-001` 48 组叠穿分别有 `5 / 9 / 11` 组从 `warning` 恶化为 `incompatible`，且未按 `|x|` 排除袖口区域导致袖口同步膨胀 `8–16 mm`。
- `manifest.json` 校验、`export_glb_guard.py check` `4/4 clean`、纯标准库门禁 `STDLIB_ASSET_GATE_OK 4`。

---

## 三、本轮综合回归实测（基于 `C:\ootd_v233_recovery @ d2568a8`）

### 3.1 96 单件与 24 推荐尺码矩阵
| 指标 | 原版 8-SKU (`v233rec-orig`) | 恢复候选包 (`v233rec-cand`) |
|---|---:|---:|
| 96 例外表面穿模均值 / 中位 / P95 / 最大 | `1.15% / 0.57% / 4.12% / 14.19%` | **`1.07% / 0.51% / 3.60% / 13.41%`** |
| 96 例 `>5%` / `>10%` 数量 | `4 / 1` | **`3 / 1`** |
| 96 例非有限数 / 接缝超 0.5mm / 报告vs重解析差 | `0 / 0 / 0.0%` | **`0 / 0 / 0.0%`** |
| 96 例置信度（high / med / low） | `52 / 23 / 21` | `48 / 27 / 21` |
| 96 例单次耗时 P50 / P95 / Max | `451.6 / 2020.8 / 2343.1 ms` | `492.0 / 1664.3 / 1732.9 ms` |
| 24 推荐尺码外表面穿模均值 / 中位 / P95 / 最大 | `0.72% / 0.58% / 1.61% / 2.36%` | **`0.63% / 0.40% / 1.59% / 1.61%`** |
| 24 推荐尺码 `>5%` / `low` 数量 | `0 / 0` | **`0 / 0`** |
| 24 推荐尺码置信度（high / med / low） | `14 / 10 / 0` | `11 / 13 / 0` |
| 24 推荐尺码单次耗时 P50 / P95 / Max | `484.3 / 1938.2 / 1990.4 ms` | `467.7 / 1606.4 / 1683.9 ms` |

### 3.2 288 叠穿回归（Geom-Only）与子集统计

| 版本 / 子集 | 总数 | `none` | `warning` | `incompatible` | 均 `extIO` | 均 `extOI` | 均 `OBody` |
|---|---:|---:|---:|---:|---:|---:|---:|
| 原版 8-SKU 全部 | 288 | 105 | 97 | 86 | `9.44%` | `7.44%` | `0.18%` |
| 恢复候选包全部 | 288 | **110** | 89 | 89 | **`9.18%`** | **`7.23%`** | **`0.14%`** |
| 原版 `outer-001` | 144 | 67 | 31 | 46 | `13.56%` | `10.46%` | `0.03%` |
| 恢复候选 `outer-001` | 144 | 58 | 37 | 49 | `13.25%` | `9.98%` | `0.03%` |
| 原版 `outer-002` | 144 | 38 | 66 | 40 | `5.33%` | `4.43%` | `0.32%` |
| 恢复候选 `outer-002` | 144 | 52 | 52 | 40 | `5.10%` | `4.48%` | `0.25%` |
| 原版 `top-003 + outer-001` | 48 | 8 | 12 | 28 | `23.90%` | `16.91%` | `0.03%` |
| 恢复候选 `top-003 + outer-001` | 48 | 0 | 17 | 31 | `22.80%` | `15.37%` | `0.03%` |

- 分级变更（共 `36` 组）：`warning → none` **`18`** 组、`none → warning` **`13`** 组、`warning → incompatible` **`4`** 组、`incompatible → warning` **`1`** 组。
- 核心用例：
  - Case 07（`preset-m top-002 M + outer-002 M`）：原版 `none (1.12%)`；恢复候选 **`none (1.88% < 2.5%)`**。
  - Case 08（`preset-m top-002 XL + outer-002 M`）：原版 `incompatible (4.76%)`；恢复候选 **`incompatible (5.97%)`**。
- 新增 `warning → none` 18 组 + Case 07（共 `19` 组、`152` 视角）的 8 视角离线光栅复核：**PASS**（`raster_max_worst_inner_saer = 0.0002`，即 `0.02%`；总耗时 `1199.1 s`，`PAIR_288_EXIT=0`，详见 `outputs/v233-main-recovery/regression-96-24-288/summary_288_and_changed_rasters.json`）。

### 3.3 12 组严格 HTTP 双跑与 Case 11/12 面部遮挡
- 原版 8-SKU：`total=12 match=12 mismatch=0 errors=0`（`[AUTH-CHECK] 401/401/200`）
- 恢复候选包：`total=12 match=12 mismatch=0 errors=0`（`[AUTH-CHECK] 401/401/200`）
- Case 11（`preset-l + top-003 L + outer-002 L`）与 Case 12（`preset-l + top-003 XL + outer-002 L`）面部遮挡检测：均为 **`PASS`（`max_inner=0.0%`, `max_outer=0.0%`, `max_combined=0.0%`, `layer_conflict_level=warning`）**。
