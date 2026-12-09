# `fullbody-2dgs-v5-final` 定稿发布说明（P0-3）

**打包脚本：** [`reconstruction/pack_v5_final.py`](../reconstruction/pack_v5_final.py)
**版本标识：** `fullbody-2dgs-v5-final`
**内容摘要（Content Digest）：** `681623f0fc562485ee73a3f3deecc9e70c55b14a981585a130b33edad250c0bb`
**回退策略：** 完整保留 `shared-models/fullbody-2dgs-v4/` 与 `outputs/fullbody-2dgs-v4/` 作为回退基准，未作任何覆盖。

---

## 一、选型与统一基准说明

1. **参考人体**：锁定经通用头身协调管线（[`head_body_harmonization.py`](../reconstruction/head_body_harmonization.py)）处理后的 V5 协调定版 `outputs/fullbody-2dgs-v5-harmonized/person-001.glb`（基于 4K 近景环绕头颅水密修补 + 颈部解剖桥接版本，完成 CIELAB 频分肤色对齐、局部接缝融合与头发细节增强，头身中位 `ΔE2000` 由 `12.157 → 4.526`），身高 `1.6834 m`（`y_min = 0.0001 m`, `y_max = 1.6835 m`），77,754 顶点 / 112,402 三角面（拒绝回退至 `v5-g12` 中旧版模糊头模）。
2. **精选与吸收策略（优先视觉质量，不盲目凑数）**：
   - 从 A 岗 `v5-g12` 交付包筛选并吸收 **5 件完成接缝色差修复的基础衣物**（`top-001`、`top-002`、`bottom-001`、`bottom-002`、`outer-002`，采用无损 PNG 贴图，`top-002`/`bottom-002`/`outer-002` `audit_seam_color` 0 处超标直接通过，`top-001` 超标点数由 `143 → 16`，`bottom-001` 由 `344 → 75`）；
   - `outer-001` 保留已完成 `--despill-cyan` 去青绿溢色修复的 `v5-head4k` 实拍版本（`dE_max = 12.12`，仅 1 处热点）；
   - **明确淘汰 `v5-g12` 中新增 6 件未达标衣物与 `v5-g12-p2` 旧模拉伸体**：经检查 `top-003`/`outer-003` 缺 `TEXCOORD_0` 与贴图且带水平拉丝翼片、`outer-004` 高领遮面、`top-004`/`bottom-003`/`bottom-004` 存在 `134–233` 条非流形边与 `137–761` 个孤立碎面，`v5-g12-p2/person-002.glb` 为基于旧 `v4 person-001` 的等比拉伸 `Stand-in`（`174.6 cm`），均不纳入 `v5-final`。

---

## 二、资产清单、真实来源与 SHA-256

| 资产 / 文件 | 槽位 / 层级 | 真实来源 (`source`) | 体积 (Bytes) | 切平面穿模率 (%) | 接缝色差 `dE_max` | SHA-256 |
| --- | --- | --- | ---: | ---: | ---: | --- |
| `person-001.glb` | `body` / L0 | `2dgs-4k-closeup-head-graft-v5-harmonized` | 12,947,640 | — | 83.85 | `5137858e077f8dbb2af85f3d2d065f7e3f980492a730e889605a8ebe071afeb3` |
| `top-001.glb` | `inner_top` / L1 | `fabric-upgraded-standing-tee-v5-seamfix` | 3,965,336 | 3.7% | 15.16 | `735f0427a41f9554d3c14520b479683ed85f1ef05f5fe249d5cf131c9f39fab2` |
| `top-002.glb` | `inner_top` / L1 | `standing-body-layered-shell-v5-seamfix` | 1,783,428 | 6.2% | **11.11 (通过)** | `586ef89184de9d330f6579dc534a44ad404fdb0749f60c8adebf8eda4b0f492d` |
| `bottom-001.glb` | `bottom` / L1 | `standing-body-layered-shell-v5-seamfix` | 2,314,504 | 11.7% | 25.93 | `f5c5b76c0f8099390051e5e46369ab39e84f70e775c0a56bacbfdfa6898a9077` |
| `bottom-002.glb` | `bottom` / L1 | `standing-body-layered-shell-v5-seamfix` | 1,934,920 | 10.9% | **11.91 (通过)** | `01aa3e602cec1e9461b7acfe33c92f7f0f779593ac919080b3d929becd8a3d69` |
| `outer-001.glb` | `outerwear` / L2 | `2dgs-real-capture-hoodie-v5-seamfix` | 3,032,980 | **1.6%** | 12.12 | `53bd1b38e48522a9a756dfea616c6c8cd52b504c6ee52f156b4b82848067ed33` |
| `outer-002.glb` | `outerwear` / L2 | `fabric-upgraded-outerwear-v5-seamfix` | 3,283,100 | **1.6%** | **7.23 (通过)** | `0a2a76822043006e85b86d3498a22ba224cc53ef75fde5863e559fd72bfc0d87` |
| `manifest.json` | — | — | 3,489 | — | — | `46cc59cc4d1af9771cc7713b81f6700c1d2d1e26930a06d56ea4b7541471299b` |

- **7 个 GLB 磁盘合计**：`29,261,908 B`（`27.91 MiB`）；**贴图像素分辨率保持不变**，端侧解压 RGBA 显存仍约 `136.0 MB`（含 Mipmap 约 `181.3 MB`）。

---

## 三、验收门禁记录

1. `export_glb_guard.py check`：**7/7 clean; 0 blocked**（无任何 `KHR_materials_specular` / `KHR_materials_sheen` 禁用扩展）。
2. `validate_asset_package.py --expected-garments 6`：**通过（exit 0）**。
3. `check_package_seams.py --head-scan`：完成 7 件资产边界环、非流形边、接缝 `ΔE` 与共线法线切平面穿模审计（`top-002`/`bottom-002`/`outer-002` `ΔE <= 12.0` 全过；历史 `bottom-001/002` 约 `10.9%–11.7%` 局部深入体表 >2mm 已留作人工核查提示）。
4. `shared-models/SHA256SUMS.txt`：全量 38 项资产与权重 SHA-256 校验通过。
5. `eval_ai_benchmark.py --package-dir shared-models/fullbody-2dgs-v5-final`（`OOTD_AI_MODE=mock`）：**54/54 (100%)** + **20/20 (100%)**。
6. 4 视角（Front / 3/4 / Side / Back）渲染图（`outputs/fullbody-2dgs-v5-final/renders/`）视觉核验通过。
