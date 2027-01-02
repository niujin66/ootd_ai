# 衣序 OOTD AI V2.3.4 — S/M/L 人体与尺码几何真实性审计报告

> 审计日期：`2026-12-30`｜审计脚本：`outputs/v234-release-readiness/audit_sml_reality.py`｜原始报告：`outputs/v234-release-readiness/sml_reality/sml_reality_report.json`（耗时 `11.15s`，退出码 `0`）
> 审计结论：**`PASS`**（所有人体与尺码切换均对应真实独立的 3D 网格与逐顶点几何变形，**绝非标签切换或相机缩放假象**；同时明确指出预计算压缩包 `ecommerce-8sku-fitted-SML.zip` **不在**仓库中）

---

## 一、预计算包存在性核查

- 核查对象：`ecommerce-8sku-fitted-SML.zip`
- 核查结果：**`fitted_sml_zip_in_repo = false`**（Git 仓库、本地磁盘及 LFS 对象中均不存在）。
- 对外口径约束：**禁止**对外宣称「已内置 S/M/L 预计算压缩包」，应如实说明当前采用「**真实独立三档人体 GLB + 运行时 `POST /v1/garments/adapt` 逐顶点动态自适应 + 服务端隔离缓存**」。

---

## 二、四档人体 GLB 独立网格核实

| 人体标识 | 资产路径 | 资产来源口径 | 顶点数 | 三角面数 | 实测身高 | 实测肩宽 | SHA-256 前 12 位 |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| `preset-s` | `shared-models/body-presets/preset-S.glb` | `preset-standin` | `78,146` | `112,402` | `165.33 cm` | `40.62 cm` | `66eba9ee758c` |
| `preset-m` | `shared-models/body-presets/preset-M.glb` | `preset-standin` | `78,151` | `112,402` | `175.35 cm` | `42.45 cm` | `ce4b066364dd` |
| `preset-l` | `shared-models/body-presets/preset-L.glb` | `preset-standin` | `78,152` | `112,402` | `182.37 cm` | `44.70 cm` | `c0a4a814f379` |
| `person-001` | `shared-models/fullbody-2dgs-v5-final-v2a/person-001.glb` | `2dgs-4k-closeup-head-graft-v5-harmonized` | `77,754` | `112,402` | `168.34 cm` | `41.52 cm` | `430d6d8c6501` |

- `preset-s`、`preset-m`、`preset-l` 顶点数各不相同（`78,146 / 78,151 / 78,152`），身高梯度 `165.33 → 175.35 → 182.37 cm`，肩宽梯度 `40.62 → 42.45 → 44.70 cm`，全部为独立真实 3D 人体模型。
- 严格区分：`preset-*` 为参数化/预设参考人体（`preset-standin`），**不得**描述为三位不同真人扫描重建。

---

## 三、24 份适配导出 GLB 几何变化实测

测试矩阵：4 件代表衣物（`top-001` / `top-002` / `outer-002` / `bottom-001`）×（`preset-m` 下 S/M/L/XL 尺码变化 + 固定 M 码下 `preset-s/m/l` 体型变化），共导出 24 份真实 GLB 并重新解析顶点与截面指标（穿模率采用真实字段 **`outer_surface_visible_clip_rate`**）：

- **20/20 跨尺码/跨体型对比**：相对基线 `preset-m_M`，**100% 满足 `sha_diff = True`**；
- **真实平均顶点位移**：**`15.84 – 84.57 mm`**（最大单点位移达 **`96.0 mm`**）。

| 衣物 | `preset-m` 下 S / M / L / XL 实测衣长/裤长 (cm) | 关键截面宽 (cm) | 实测外表面穿模率 `outer_surface_visible_clip_rate` |
| --- | --- | --- | --- |
| `top-001`（炭黑短袖） | `58.8 / 62.4 / 66.1 / 67.8` | 下摆 `36.14 / 37.48 / 39.53 / 41.11` | `2.12% / 0.21% / 0.10% / 0.29%` |
| `top-002`（印花白 T） | `61.7 / 66.1 / 69.3 / 71.2` | 下摆 `35.84 / 37.01 / 38.89 / 40.45` | `5.08% / 0.42% / 0.60% / 0.98%` |
| `outer-002`（深灰夹克） | `75.9 / 80.6 / 85.4 / 87.8` | — | `0.37% / 0.08% / 0.01% / 0.03%` |
| `bottom-001`（米白工装裤） | `71.7 / 74.4 / 77.4 / 78.9` | 腰臀 `39.47 / 40.65 / 42.15 / 43.30` | `1.74% / 1.60% / 0.75% / 0.76%` |

> **诚实观察**：`top-002` 在 `preset-m` 上强穿偏紧 `S` 码时，实测外表面穿模率为 `5.08%`（属于小码紧身物理边界），与推荐引擎提示合理匹配；而 `M/L/XL` 均在 `≤ 0.98%` 范围。

---

## 四、缓存隔离审计

- `server/garment_fit_service.py` 当前缓存 schema 版本为 **`CACHE_SCHEMA_VERSION = "cache-v2.3.3"`**；
- 缓存 key 已显式纳入 **`size`**、**`body_measurements`** 归一化字典、内搭引用摘要及资产哈希，确保不会发生跨体型/跨尺码串缓存。

---

## 五、旧文档过时表述已修正

- 经核查，`docs/v2-ecommerce/body-generation-fit-report.md` 第 99 行原保留早期表述「当前 Web/Android 只有"换人台"逻辑、没有"换衣物"逻辑」。**已于本轮修正**为当前双端已接入 `/v1/garments/adapt` 动态重拟合 + `cache-v2.3.3` 隔离缓存的实现说明，并保留 `ecommerce-8sku-fitted-SML.zip` 未入仓事实。
- Codex 独立复算 24 份导出 GLB 确认 20 组对比均保持三角面索引一致，平均顶点位移 `15.84–84.57 mm`、最大约 `96 mm`。
