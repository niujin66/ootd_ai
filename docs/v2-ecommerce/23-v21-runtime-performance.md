# 衣序 2.1 运行时性能与预计算策略

> **测量环境**：Windows / Python 3.12（`server/.venv` + `scipy 1.18.1` + `numpy 2.5.4`）

## 一、几何适配耗时统计（含最终 GLB 重新解析）

| 场景 | P50 (ms) | P95 (ms) | Max (ms) | 建议目标 | 状态 |
|---|---:|---:|---:|---|---|
| V2.1 优化前（Python 接缝循环，`v21-after` 96 组） | `794.2` | `1223.0` | `2155.1` | P95 < 1.5s | 达标 |
| **V2.1 向量化后（`v21-final` 96 组）** | **`554.8`** | **`1066.2`** | **`1186.2`** | P95 < 1.5s | **达标** |
| **V2.1 向量化后（`v21-final` 24 组推荐）** | **`520.0`** | **`978.4`** | **`992.3`** | P95 < 1.5s | **达标** |

- 向量化 `pack_seam_index` + `np.add.at` 将接缝同步循环耗时降低约 30%–45%（单次最差值从 `2155.1ms` 降至 `1186.2ms`）。
- 未连接 Android 物理真机前，端侧 30 FPS / 10 分钟稳定性 / 内存峰值标记为 `BLOCKED`。

## 二、离线预计算工具

- 工具路径：[`server/tools/precompute_garment_adaptations.py`](../../server/tools/precompute_garment_adaptations.py)
- 策略：仅针对标准人台（`preset-s / preset-m / preset-l`）× 独立单件商品 × 尺码表预计算（共 96 个任务），自定义人台与多层外套组合按需实时计算并原子缓存，**不覆盖原始 GLB**。
- `--dry-run` 实测输出：`{"mode": "dry-run", "total_tasks": 96, "output_dir": "outputs/precomputed-adapt-cache"}`（exit 0）。
