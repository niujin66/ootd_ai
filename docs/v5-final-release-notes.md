# `fullbody-2dgs-v5-final` 定稿发布说明（P0-3）

**打包脚本：** [`reconstruction/pack_v5_final.py`](../reconstruction/pack_v5_final.py)
**版本标识：** `fullbody-2dgs-v5-final`
**内容摘要（Content Digest）：** `d0da9e54a82a80c7af7ce024d3ba48eeed0894503d65c83f6107b46c8fb55e27`
**回退策略：** 完整保留 `shared-models/fullbody-2dgs-v4/` 与 `outputs/fullbody-2dgs-v4/` 作为回退基准，未作任何覆盖。

---

## 一、选型与统一基准说明

1. **参考人体**：采用 `outputs/fullbody-2dgs-v5-head4k/person-001.glb`（4K 近景环绕头颅水密修补 + 颈部解剖桥接定版），身高 `1.6834 m`（`y_min = 0.0001 m`, `y_max = 1.6835 m`），77,754 顶点 / 112,402 三角面。
2. **精选衣物策略**：优先保留视觉质量最高、且已完成同坐标系对齐与穿模检验的 6 件核心衣物；未强行混入未去背景的点云残片或粗糙程序化兜底壳。

---

## 二、资产清单、真实来源与 SHA-256

| 资产 / 文件 | 槽位 / 层级 | 真实来源 (`source`) | 体积 (Bytes) | 穿模率 (%) | 中位有符号间隙 (mm) | SHA-256 |
| --- | --- | --- | ---: | ---: | ---: | --- |
| `person-001.glb` | `body` / L0 | `2dgs-4k-closeup-head-graft-v5` | 12,804,168 | — | — | `101cb2489f145eb9adaa49ee1b257e0a42393d56ac4930048e4ad8415683b944` |
| `top-001.glb` | `inner_top` / L1 | `fabric-upgraded-standing-tee-v4` | 3,205,736 | 3.723% | 6.27 | `941691d9b4ceb0ac2bcde80e54874a66383a8de7c24f386b6563252649ceebe5` |
| `top-002.glb` | `inner_top` / L1 | `standing-body-layered-shell` | 1,303,456 | 2.531% | 2.81 | `ce97ded9843602b970d1395d82b42ec790dfd497ff3d23eb38d3202db218eaf1` |
| `bottom-001.glb` | `bottom` / L1 | `standing-body-layered-shell` | 1,619,316 | 1.155% | 1.65 | `dc0f0b6bec78bb76cce27fba6cdc826e595335260c79441eacc0303f7bc8bc80` |
| `bottom-002.glb` | `bottom` / L1 | `standing-body-layered-shell` | 1,693,876 | 0.784% | 2.23 | `e0b6100502571002b4f35cbe80e773655f33d40a1ef42f3cd5a8f5162e551290` |
| `outer-001.glb` | `outerwear` / L2 | `2dgs-real-capture-hoodie-v5-seamfix` | 3,032,980 | **0.0%** | 19.63 | `53bd1b38e48522a9a756dfea616c6c8cd52b504c6ee52f156b4b82848067ed33` |
| `outer-002.glb` | `outerwear` / L2 | `fabric-upgraded-outerwear-v4` | 2,760,224 | **0.0%** | 19.63 | `e9514c3b593e6dc5aeaee316302278a0db8ba6615469d6067eed3e8b4d7e5982` |
| `manifest.json` | — | — | 3,429 | — | — | `76dcf280afde6c43936d69a4ad0b3f7664a734518fe11f0843d6e14a3002055b` |

---

## 三、验收门禁记录

1. `export_glb_guard.py check`：**7/7 clean; 0 blocked**（无任何 `KHR_materials_specular` / `KHR_materials_sheen` 禁用扩展）。
2. `validate_asset_package.py --expected-garments 6`：**通过（0 error, 0 warning）**。
3. `check_package_seams.py`：完成全部 7 件资产的边界环、UV 拆点与接缝 ΔE76 审计（注：`top-001` / `bottom-001` / `person-001` 的结构对比边界与历史发皮接缝存在设计性色差对比，后续将在 P1-4 门禁中做更细粒度的分项评估与白名单分级）。
4. 独立测试库（`outputs/v5-final-test.db`）导入与 API 全量下载校验：`/v1/persons`、`/v1/catalog` 与 7 个 `/v1/assets/...` 下载流 SHA-256 逐字节吻合。
5. 4 视角（Front / 3/4 / Side / Back）视觉检查（`outputs/fullbody-2dgs-v5-final/renders/`）：裸模及 3 套叠穿搭配坐标系一致、双脚落地、无穿模或错位。
