# V2.2 离线复核、服务端参数差异对照与正常组分层视觉抽样报告

- **基线核实**：当前分支 `feat/v2.2-layered-occlusion-and-fix` 包含 `4a64ba6`（`a015c2f` → `53e7f45` → `4a64ba6`）。
- **范围与边界**：仅修改/新增 `reconstruction/tools/reconcile_v22_offline_and_api.py`、`reconstruction/tests/test_v22_reconciliation.py`、`docs/v2-ecommerce/27-v22-12case-and-regression-report.md`、`docs/v2-ecommerce/28-v22-offline-reconciliation-and-normal-audit.md`。**零修改** `server/`、`web/`、`android/`、`shared-models/`、`.github/` 或正式数据；未推送、未合并；派生产物仅存放于 `outputs/v22-reconcile/` 与 `outputs/v22-normal-audit/`（未入 Git）。
- **诚实口径声明**：
  - 离线 `report.recommended_client_action` **仅代表算法建议动作**，绝不代表真实弹窗或客户端已执行回滚；
  - 图像均为纯 CPU 离线几何深度/物体 ID 光栅图，**不是** WebGL PBR 或 Android Filament 真机截屏；
  - HTTP / Web / Android 尚未连接修复后的 C/B 服务与真机，全部诚实标为 **待测**。

---

## 一、核查脚本与三种对照模式 + 测试命令

独立脚本：[`reconstruction/tools/reconcile_v22_offline_and_api.py`](../../reconstruction/tools/reconcile_v22_offline_and_api.py)

```powershell
# 1) 仅离线复算（A: 完整带 inner_size_chart vs B: 当前服务端未传 inner_size_chart）+ 核对 summary.csv
& "D:\软创文件\ootd_ai\server\.venv\Scripts\python.exe" `
  reconstruction/tools/reconcile_v22_offline_and_api.py `
  --mode offline --cases 12cases --output-dir outputs/v22-reconcile

# 2) 读取 B/C 交付响应 JSON（缺字段按「叠穿尚未校验」处理；支持 cold/warm 一致性检查）
& "D:\软创文件\ootd_ai\server\.venv\Scripts\python.exe" `
  reconstruction/tools/reconcile_v22_offline_and_api.py `
  --mode compare-files --cases 12cases --responses-json <path_to_bc_responses.json> `
  --output-dir outputs/v22-reconcile-compare

# 3) 连接已授权的隔离测试服务（需显式传入 --server-url）
& "D:\软创文件\ootd_ai\server\.venv\Scripts\python.exe" `
  reconstruction/tools/reconcile_v22_offline_and_api.py `
  --mode http --cases 12cases --server-url http://127.0.0.1:<port> --token <test_token> `
  --check-warm-cache --output-dir outputs/v22-reconcile-http

# 4) 从 105 个 normal (none) 组确定性分层抽样并跑 8 方位离线光栅复核
& "D:\软创文件\ootd_ai\server\.venv\Scripts\python.exe" `
  reconstruction/tools/reconcile_v22_offline_and_api.py `
  --mode normal-audit --sample-size 12 --output-dir outputs/v22-normal-audit
```

| 验证项 | 退出码 | 结果 |
| --- | :---: | --- |
| `unittest`：`test_garment_adaptation` + `test_v22_layered_occlusion` + `test_v22_reconciliation` + `test_mesh_weld` | `0` | **24/24 通过**（9.49s） |
| 只读 `server/tests` 全量回归 | `0` | **191 passed / 0 failed / 1 skipped**（23.37s） |
| `--mode offline --cases 12cases` | `0` | `12/12` 与 `summary.csv` 一致；复现 `conflict_diff=['02','06','08']`、`glb_diff=['02','08']` |
| `--mode normal-audit --sample-size 12` | `0` | `12/105` 完成（`93/105` 未光栅），强制纳入 `M258 / M145 / M163` |

> B/C 交付响应模板已生成至 `outputs/v22-reconcile/bc_response_template.json`。

---

## 二、12 组 ×（离线完整参数 / 当前服务端参数 / HTTP / Web / Android）对照总表

> **差异根因**：当前 `server/garment_fit_service.py` 未向 `adapt_garment_glb()` 透传 `inner_size_chart`。同一份真实适配内搭 GLB 下，这直接导致 **`02 / 06 / 08` 三组分级不同**，且 **`02 / 08` 导出的外套 GLB 字节不同**（缺少内搭胸围提前预判改变了碰撞位移上限与路径）。以下均为算法调用层复算，**缓存命中离线为 `N/A_offline`**，HTTP/Web/Android 均待联调。

| Case | 人台 / 内搭(胸围cm) / 外套(胸围cm) | 算法版本 | 离线完整参数（分级 / 动作 / SHA16） | 当前服务端参数（分级 / 动作 / SHA16） | GLB 字节差 | `summary.csv` 核对 | HTTP | Web | Android | 差异原因 |
| :---: | --- | --- | --- | --- | :---: | :---: | :---: | :---: | :---: | --- |
| **01** | M / `top-002 M(98.0)` / `outer-001 M(110.0)` | `garment-adapt-v2.2` | `none` / `render` / `2f791436ec3c8a14` | `none` / `render` / `2f791436ec3c8a14` | 否 | 一致 | 待测 | 待测 | 待测 | — |
| **02** | M / `top-002 XL(115.0)` / `outer-001 M(110.0)` | `garment-adapt-v2.2` | **`incompatible` / `keep_previous_and_prompt`** / `a059fda27849192c` | **`warning` / `render_with_warning`** / `167f1219436e9728` | **是** | 一致 | 待测 | 待测 | 待测 | 未传 `inner_size_chart`：胸围负差 `-5.0 cm` 漏判，碰撞上限与路径改变 |
| **03** | L / `top-002 L(108.0)` / `outer-001 L(120.0)` | `garment-adapt-v2.2` | `none` / `render` / `086bf8e5261d2c8c` | `none` / `render` / `086bf8e5261d2c8c` | 否 | 一致 | 待测 | 待测 | 待测 | — |
| **04** | L / `top-002 XL(115.0)` / `outer-001 L(120.0)` | `garment-adapt-v2.2` | `warning` / `render_with_warning` / `aeb0e71474c0e2fa` | `warning` / `render_with_warning` / `aeb0e71474c0e2fa` | 否 | 一致 | 待测 | 待测 | 待测 | — |
| **05** | L / `top-001 L(109.0)` / `outer-001 L(120.0)` | `garment-adapt-v2.2` | `none` / `render` / `72c86724d21f047c` | `none` / `render` / `72c86724d21f047c` | 否 | 一致 | 待测 | 待测 | 待测 | — |
| **06** | L / `top-001 XL(116.0)` / `outer-001 L(120.0)` | `garment-adapt-v2.2` | **`warning` / `render_with_warning`** / `395056c80c3d4e74` | **`none` / `render`** / `395056c80c3d4e74` | 否 | 一致 | 待测 | 待测 | 待测 | 未传 `inner_size_chart`：胸围差仅 `+4.0 cm`（`<6.0 cm`）未告警 |
| **07** | M / `top-002 M(98.0)` / `outer-002 M(108.0)` | `garment-adapt-v2.2` | `none` / `render` / `ff9b685df971d3ff` | `none` / `render` / `ff9b685df971d3ff` | 否 | 一致 | 待测 | 待测 | 待测 | — |
| **08** | M / `top-002 XL(115.0)` / `outer-002 M(108.0)` | `garment-adapt-v2.2` | **`incompatible` / `keep_previous_and_prompt`** / `1b89626842ce792c` | **`warning` / `render_with_warning`** / `47c49992ee2ca415` | **是** | 一致 | 待测 | 待测 | 待测 | 未传 `inner_size_chart`：胸围负差 `-7.0 cm` 漏判，碰撞上限与路径改变 |
| **09** | S / `top-002 S(90.0)` / `outer-001 L(120.0)` | `garment-adapt-v2.2` | `none` / `render` / `c8ff417398a09109` | `none` / `render` / `c8ff417398a09109` | 否 | 一致 | 待测 | 待测 | 待测 | — |
| **10** | S / `top-002 M(98.0)` / `outer-001 L(120.0)` | `garment-adapt-v2.2` | `none` / `render` / `a868423df5f56626` | `none` / `render` / `a868423df5f56626` | 否 | 一致 | 待测 | 待测 | 待测 | — |
| **11** | L / `top-003 L(110.0)` / `outer-002 L(118.0)` | `garment-adapt-v2.2` | `warning` / `render_with_warning` / `7b058e2239acaaff` | `warning` / `render_with_warning` / `7b058e2239acaaff` | 否 | 一致 | 待测 | 待测 | 待测 | — |
| **12** | L / `top-003 XL(118.0)` / `outer-002 L(118.0)` | `garment-adapt-v2.2` | `warning` / `render_with_warning` / `21bca607f73a753f` | `warning` / `render_with_warning` / `21bca607f73a753f` | 否 | 一致 | 待测 | 待测 | 待测 | — |

---

## 三、105 个正常组（`layer_conflict_level == "none"`）分层抽样视觉复核

抽样策略：强制纳入 `M258 / M145 / M163`，覆盖全部 **3 个人台 × 3 件内搭 × 2 件外套**，并优先抽取各分层内几何残留最高样本（共 **12/105** 组执行 8 方位离线深度/ID 光栅；其余 **93/105** 组未光栅）。

| 序号 | 用例 | 组合 | `extOI` | `extIO` | `OBody` | `SAER mean8` | `SAER worst @ az`（`inner` / `body`） | 最大连片 px | 人工目视复核结论 |
| :---: | :---: | --- | ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1\* | **M258** | `preset-l` `top-003(S)` + `outer-001(M)` | 0.32% | 2.49% | 0.00% | 1.29% | 2.20% @ 0° (**2.20%** / 0.01%) | 270 | **边界误判/资产问题（已目视）**：正面内袖弯两侧与下摆可见局部白斑，`top-003` 高领盖住嘴部（`extIO=2.49%` 紧贴 `2.5%` 阈值下方） |
| 2\* | **M145** | `preset-m` `top-002(S)` + `outer-002(S)` | 0.79% | 2.48% | 0.70% | 3.32% | 6.59% @ 270° (0.00% / 6.59%) | 939 | **无内搭穿出（已目视）**：侧视橙区为短袖前臂合法遮挡；`outer-002` 立领偏高盖至下巴 |
| 3\* | **M163** | `preset-m` `top-003(S)` + `outer-001(L)` | 0.79% | 2.45% | 0.00% | 1.16% | 2.11% @ 0° (**2.11%** / 0.00%) | 244 | **边界误判/资产问题（已目视）**：同 `M258`，正面可见内袖弯与下摆局部白斑，`top-003` 高领盖嘴 |
| 4 | M038 | `preset-s` `top-002(M)` + `outer-001(M)` | 0.08% | 2.27% | 0.00% | 0.40% | 1.52% @ 90° (0.00% / 1.52%) | 194 | 无内搭穿出，仅袖口手腕露出（指标干净） |
| 5 | M052 | `preset-s` `top-002(S)` + `outer-002(XL)` | 2.27% | 0.45% | 0.01% | 2.12% | 4.63% @ 270° (0.00% / 4.63%) | 1107 | 无内搭穿出；侧视橙区系 `outer-002` 短袖前臂 |
| 6 | M129 | `preset-m` `top-002(S)` + `outer-001(S)` | 0.48% | 1.87% | 0.03% | 0.32% | 1.24% @ 270° (0.01% / 1.23%) | 140 | 无内搭穿出，干净 |
| 7 | M119 | `preset-m` `top-001(M)` + `outer-002(L)` | 2.28% | 0.23% | 0.01% | 2.43% | 5.46% @ 270° (0.00% / 5.46%) | 1149 | **无内搭穿出（已目视）**：侧视橙区为合法短袖前臂；立领盖至下巴 |
| 8 | **M264** | `preset-l` `top-003(M)` + `outer-001(XL)` | 0.67% | 2.05% | 0.00% | 1.03% | 1.87% @ 0° (**1.84%** / 0.03%) | 356 | **边界误判/资产问题（已目视）**：正面内袖弯两侧可见白斑、下摆轻微白点，`top-003` 高领盖嘴 |
| 9 | M279 | `preset-l` `top-003(M)` + `outer-002(L)` | 1.46% | 2.38% | 0.14% | 2.45% | 4.98% @ 270° (0.00% / 4.98%) | 1080 | **无内搭穿出（已目视）**：侧视橙区为合法短袖前臂；立领盖至下巴 |
| 10 | M084 | `preset-s` `top-003(S)` + `outer-002(XL)` | 1.27% | 2.23% | 0.01% | 2.11% | 4.61% @ 270° (0.00% / 4.61%) | 1107 | 无内搭穿出；侧视橙区系 `outer-002` 短袖前臂 |
| 11 | M024 | `preset-s` `top-001(M)` + `outer-002(XL)` | 2.13% | 0.18% | 0.01% | 2.18% | 4.67% @ 270° (0.00% / 4.67%) | 1107 | 无内搭穿出；侧视橙区系 `outer-002` 短袖前臂 |
| 12 | M179 | `preset-m` `top-003(S)` + `outer-002(L)` | 2.13% | 1.90% | 0.01% | 2.43% | 5.46% @ 270° (0.00% / 5.46%) | 1149 | 无内搭穿出；侧视橙区系 `outer-002` 短袖前臂 |

> **关键发现（诚实披露误判）**：
> - 在 `12` 个抽样正常组中，**`3/12` 组（`M258 / M163 / M264`，均为 `top-003 + outer-001`）正面可见局部内搭白斑（`SAER_inner = 1.84%–2.20%`）**，且 `top-003` 高领遮挡嘴部。
> - 原因：`top-003.glb` 上游网格偏厚/外扩且领高 `Y_max=1.519 m`，同时当前 `extIO >= 2.5%` 的 `warning` 阈值放过了 `2.05%–2.49%` 的边界组合。建议 A 岗先修整 `top-003.glb` 廓形与领高，并在后续版本评估将 `extIO` 警告阈值从 `2.5%` 收紧至 `1.5%–1.8%`（待与 A 岗候选资产联测后确定）。
> - 其余 `9/12` 组（含 `top-001/002 + outer-001/002` 与 `top-003 + outer-002`）的 `SAER_inner` 全部为 **`0.00%–0.01%`**，未见内搭穿出。

---

## 四、已测与未测分母总表

| 验证维度 | 已测 / 总量 | 未测分母 | 状态与说明 |
| --- | :---: | :---: | --- |
| 288 组几何与物理冲突分级 | `288 / 288` | `0` | 全量完成（仅几何计算与分级，非光栅/真机验收） |
| 8 方位离线深度/ID 光栅（全矩阵） | `30 / 288` | `258 / 288` | 含 `12` 标准矩阵 + `6` 警告组 Top-6 + `12` 正常组分层抽样（经脚本去重核实三者 **零重叠**，精确独立 `30/288`） |
| 正常组（`none`）8 方位离线光栅 | `12 / 105` | `93 / 105` | 已强制包含 `M258 / M145 / M163` 并覆盖 `3×3×2` 分层；**发现 3 例边界白斑误判** |
| HTTP 隔离测试服务（冷/热缓存与契约） | `0 / 12` | `12 / 12` | **待 C 岗交付修复后用 `--mode http` 验收** |
| WebGL PBR 实景截屏与客户端回滚交互 | `0 / 12` | `12 / 12` | **待 B 岗按 `b_handoff_manifest.json` 验收** |
| Android Filament 真机实显与录屏 | `0 / 12` | `12 / 12` | **待真机到场验收** |

> 严正声明：本报告中的 `recommended_client_action` 仅是离线算法返回字段，在 C/B 完成真服务与双端联调前，**不得将 `02 / 08` 表述为“客户端已真实弹窗或已成功回滚”**。
