# 衣序 2.1 可复现基准与算法消融实验报告

> **复现脚本**：[`reconstruction/tools/benchmark_garment_adaptation.py`](../../reconstruction/tools/benchmark_garment_adaptation.py)  
> **复现命令**：`server/.venv/Scripts/python.exe reconstruction/tools/benchmark_garment_adaptation.py --mode all --reparse-glb --tag v21-final --output-dir outputs/v21-final`

## 一、A–E 消融实验（同输入、同尺码表、同测量工具、最终 GLB 重解析）

- **A**：原始未变形衣物（`A_original`）
- **B**：仅分区域变形
- **C**：分区域变形 + 一阶段碰撞修正
- **D**：分区域变形 + 一阶段碰撞修正 + 普通 Laplacian 平滑
- **E**：**V2.1 完整方案**（截面驱动变形 + 一阶段碰撞 + 防收缩 Taubin 切向平滑 + UV 接缝同步 + 二阶段轻量复查）

| 样本 | A 原衣 | B 区域变形 | C +一阶段碰撞 | D +普通平滑（回穿+撕裂） | **E V2.1 完整方案** | E 耗时 (ms) |
|---|---:|---:|---:|---:|---:|---:|
| `sku-top-002 + preset-l + L` | `61.02%` (seam 0) | `27.61%` (0) | `8.60%` (53) | `8.89%` (**3239**) | **`7.44%` (0)** | `457.6` |
| `sku-outer-001 + preset-l + L` | `31.95%` (0) | `17.56%` (0) | `7.98%` (0) | `8.10%` (**1153**) | **`6.06%` (0)** | `337.2` |
| `sku-top-003 + preset-l + L` | `27.22%` (0) | `15.98%` (0) | `6.24%` (0) | `6.65%` (**6482**) | **`4.32%` (0)** | `768.8` |
| `sku-top-001 + preset-l + L` | `57.76%` (0) | `24.11%` (0) | `6.08%` (0) | `6.43%` (**1767**) | **`5.14%` (0)** | `291.9` |
| `sku-top-002 + preset-m + M` | `43.00%` (0) | `39.62%` (0) | `5.68%` (103) | `6.23%` (**3197**) | **`3.52%` (0)** | `410.5` |

**核心结论**：
1. 传统普通 Laplacian 平滑（D）在 **全部 5 组样本上均使穿模率反弹（+0.12% ~ +0.55%）并制造 `1,153 ~ 6,482` 组 UV 接缝撕裂**，这正是旧版 v1.0 报告失真与渲染白色缝隙的根本原因；
2. V2.1 方案（E）在 **全部 5 组样本上均取得最低穿模率与 0 组接缝撕裂**，同时保持中位间隙基本不变（无异常膨胀）。

## 二、原始输出产物（保存在本地忽略目录 `outputs/`）

- 旧版基线：`outputs/v21-baseline/{matrix-96,recommended-24,multilayer,ablation}.{csv,json,md}`
- V2.1 中间轮：`outputs/v21-after/...`
- V2.1 最终轮：`outputs/v21-final/...`
