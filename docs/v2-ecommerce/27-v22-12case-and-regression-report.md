# V2.2 叠穿遮挡修复：12 组前后对照、96/24 回归、288 组扩展与交接报告

- **分支**：`feat/v2.2-layered-occlusion-and-fix`（从 `59000ca` 切出；未推送、未合并、未触碰 `main`）
- **核心提交**：
  - `a015c2f`：第一阶段 8 方位离线深度/物体 ID 光栅评估器与 V2.1 失败基线诊断（`26-v22-stage1-failure-diagnosis.md`）
  - `53e7f45`：最小通用几何修复（`garment-adapt-v2.2` / `metric-v2.2`）与单元测试
  - 本报告随 Commit 3 提交（含 `diagnose_layered_occlusion.py` 的 `--geom-only` 与 `--raster-suspicious-max` 扩展）
- **边界合规声明**：仅修改/新增 `reconstruction/garment_adaptation/*`、`reconstruction/tools/*`、`reconstruction/tests/*`、`docs/v2-ecommerce/26-v22-*.md`、`docs/v2-ecommerce/27-v22-*.md`。**零修改** `shared-models/`（A 岗）、`web/` & `android/`（B 岗）、`server/` & `.github/`（C 岗）；未提交任何派生 GLB/PNG/CSV/JSON（均保留在 `outputs/v22-*/`）。

---

## 一、修改文件与改动说明

| 文件 | 改动摘要 |
| --- | --- |
| `reconstruction/garment_adaptation/deformation.py` | 新增 `BASE_BODY_HEIGHT_M = 1.6834` 与 `compute_vertical_anchor_shift()`（护栏 `[-0.10, +0.16] m`），将服装顶部锚点按目标身高比例对齐至目标人台，并在对齐后的高度上采样截面中心线 `C(y)`。零 SKU 硬编码。 |
| `reconstruction/garment_adaptation/collision.py` | 新增 `extract_exterior_surface()` 在构建 `inner_tree` 前过滤双面厚度壳内衬顶点（保留比例 `< 20%` 时安全回退）；放宽碰撞捕捉下界（body `-0.08m` / inner `-0.06m`，严格保留总位移上限不撑爆服装）；新增双向检测 `measure_layered_interference()`。 |
| `reconstruction/garment_adaptation/pipeline.py` | 升级 `garment-adapt-v2.2` / `metric-v2.2`（V2.1 字段全量向后兼容）；新增可选 `inner_size_chart` 参数与 `_evaluate_layer_compatibility()`，仅依物理尺寸差（cm）与导出 GLB 双向几何残留分级（绝不比较字母尺码），新增 `layer_metrics`、`layer_conflict_level`、`layer_conflict_reasons`、`recommended_client_action`、`vertical_anchor_shift_mm`；严重冲突时收紧位移上限并降级 `confidence_level="low"`。 |
| `reconstruction/tools/layered_raster_eval.py` | 新增纯 NumPy/SciPy + `zlib` PNG 的 8 方位 Z-buffer + 物体 ID 光栅评估器（向量化单像素三角面加速）、精确 SAER 定义、合法露边掩码、背面剔除孔洞率对照与 `a_zone_annotation_template.json` 生成。 |
| `reconstruction/tools/diagnose_layered_occlusion.py` | 新增可复现诊断与回归入口（支持 `3cases`/`12cases`/`288cases`、`--resume`、`--save-glb`、`--save-png`、`--include-bottom-on-03`、`--zone-annotations`、`--geom-only`、`--raster-suspicious-max K`）。 |
| `reconstruction/tests/test_v22_layered_occlusion.py` | 新增 5 项单测：内衬过滤、双面内层碰撞求解、身高比例锚点对齐、纯物理 cm 冲突判定（反字母测试）、端到端 V2.2 字段与防撑爆护栏。 |

---

## 二、全部测试与基准命令及退出码

| 任务 | 命令（`server\.venv\Scripts\python.exe`） | 退出码 | 结果 |
| --- | --- | :---: | --- |
| 重建单元回归 | `-m unittest reconstruction/tests/test_garment_adaptation.py reconstruction/tests/test_v22_layered_occlusion.py reconstruction/tests/test_mesh_weld.py -v` | `0` | **20/20 通过**（0.33s） |
| 后端只读回归 | `-m unittest discover -s server/tests` | `0` | **191 passed / 0 failed / 1 skipped**（24.37s） |
| V2.1 基线 3 组 | `diagnose_layered_occlusion.py --cases 3cases --tag v21-baseline --include-bottom-on-03 --save-glb --save-png --output-dir outputs/v22-baseline-3cases` | `0` | 3/3 完成，122.67s |
| V2.1 基线 12 组 | `diagnose_layered_occlusion.py --cases 12cases --tag v21-baseline --include-bottom-on-03 --save-png --output-dir outputs/v22-baseline-12cases` | `0` | 12/12 完成，526.74s |
| V2.2 修复后 3 组 | `diagnose_layered_occlusion.py --cases 3cases --tag v22-after --include-bottom-on-03 --save-glb --save-png --output-dir outputs/v22-after-3cases` | `0` | 3/3 完成，120.73s |
| V2.2 修复后 12 组 | `diagnose_layered_occlusion.py --cases 12cases --tag v22-after --include-bottom-on-03 --save-png --output-dir outputs/v22-after-12cases` | `0` | 12/12 完成，526.04s |
| 96/24/多层/消融回归 | `benchmark_garment_adaptation.py --mode all --reparse-glb --tag v22-final --output-dir outputs/v22-final` | `0` | 96 + 24 + 18 + 25 全部完成 |
| 288 组全量 + Top-6 疑似光栅 | `diagnose_layered_occlusion.py --cases 288cases --tag v22-288 --geom-only --raster-suspicious-max 6 --resume --output-dir outputs/v22-288cases` | `0` | **288/288 完成，0 失败**，613.76s |

---

## 三、3 组与 12 组修复前后同机位对照（V2.1 → V2.2）

> 诚实口径：所有图像均为纯 CPU 离线几何深度/物体 ID 光栅图，**不是** WebGL PBR 或 Filament 真实截图。`outer-002` 为短袖口立领廓形，侧视图 `90°/270°` 中前臂与手掌合法垂在夹克躯干前方，会导致 `SAER_body` 虚高（非肩领穿模）。

| Case | 组合 | `OBody` (前→后) | `extOI` (前→后) | `extIO` (前→后) | `SAER mean8` (前→后) | `SAER worst` (前→后) | `V2.2` 分级 / 动作 | 分类 |
| :---: | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| **01** | M + `top-002(M)` + `outer-001(M)` | `0.65% → 0.02%` | `0.98% → 0.25%` | `0.95% → 1.41%` | `1.15% → 0.28%` | `2.78% → 1.12%` | `high / none / render` | **改善** |
| **02** | M + `top-002(XL)` + `outer-001(M)` | `0.56% → 0.00%` | `20.66% → 26.00%` | `21.99% → 25.13%` | `19.51% → 20.13%` | `33.78% → 35.11%` | `low / incompatible / keep_previous_and_prompt` | **无法可靠适配**（算法建议拦截；客户端真实弹窗与回滚待 B/C 联调验收） |
| **03** | L + `top-002(L)` + `outer-001(L)` | `6.02% → 0.01%` | `0.69% → 0.08%` | `1.09% → 1.40%` | `3.88% → 0.70%` | `7.47% → 2.29%` | `high / none / render` | **改善** |
| **04** | L + `top-002(XL)` + `outer-001(L)` | `6.36% → 0.01%` | `1.57% → 0.08%` | `0.81% → 3.21%` | `4.22% → 0.46%` | `8.35% → 1.58%` | `medium / warning / render_with_warning` | **改善** |
| **05** | L + `top-001(L)` + `outer-001(L)` | `6.11% → 0.01%` | `0.51% → 0.13%` | `0.99% → 1.05%` | `3.65% → 0.44%` | `6.82% → 1.53%` | `high / none / render` | **改善** |
| **06** | L + `top-001(XL)` + `outer-001(L)` | `6.16% → 0.01%` | `0.71% → 0.31%` | `0.90% → 1.57%` | `3.54% → 0.45%` | `6.68% → 1.55%` | `medium / warning / render_with_warning` | **改善** |
| **07** | M + `top-002(M)` + `outer-002(M)` | `0.01% → 0.15%` | `0.78% → 1.07%` | `1.56% → 1.12%` | `2.33% → 2.69%` | `6.21% → 6.17%` | `high / none / render` | **轻微数值波动 / 需 PBR 复核**（立领内侧贴颈不可见，前臂为合法遮挡） |
| **08** | M + `top-002(XL)` + `outer-002(M)` | `0.02% → 0.13%` | `2.79% → 4.25%` | `3.98% → 4.76%` | `2.32% → 2.60%` | `5.92% → 5.95%` | `low / incompatible / keep_previous_and_prompt` | **无法可靠适配**（算法建议拦截；客户端真实弹窗与回滚待 B/C 联调验收） |
| **09** | S + `top-002(S)` + `outer-001(L)` | `0.00% → 0.04%` | `0.94% → 0.72%` | `0.47% → 0.82%` | `0.38% → 0.36%` | `1.35% → 1.30%` | `high / none / render` | **改善** |
| **10** | S + `top-002(M)` + `outer-001(L)` | `0.02% → 0.11%` | `0.84% → 0.21%` | `0.10% → 1.80%` | `0.39% → 0.43%` | `1.36% → 1.46%` | `high / none / render` | **基本持平** |
| **11** | L + `top-003(L)` + `outer-002(L)` | `1.57% → 0.04%` | `1.18% → 0.98%` | `4.88% → 5.08%` | `4.19% → 2.47%` | `8.39% → 4.93%` | `medium / warning / render_with_warning` | **改善**（肩部下坠目视完全消除） |
| **12** | L + `top-003(XL)` + `outer-002(L)` | `1.58% → 0.06%` | `1.43% → 1.28%` | `6.24% → 5.17%` | `4.23% → 2.54%` | `8.44% → 4.91%` | `medium / warning / render_with_warning` | **改善**（肩部下坠目视消除；`inner=0.62%` 为长袖口露出于短袖外套下方） |

- **12 组四分类统计**：
  - **改善**：**8 组**（`01, 03, 04, 05, 06, 09, 11, 12`；其中 `preset-l` + `outer-001` 肩部穿透从 `6.0%–6.4%` 骤降至 **`0.01%`**，`-73.48 mm → -12.41 mm`）
  - **基本持平 / 轻微数值波动**：**2 组**（`07, 10`；`07` 的 `OBody=0.15%` 源自立领内侧贴颈，侧视目视无肩/内搭穿模）
  - **无法可靠适配（算法建议拦截）**：**2 组**（`02`：`110 vs 115 cm`；`08`：`108 vs 115 cm`；离线完整参数下均返回 `low / incompatible / keep_previous_and_prompt` 并给出精确 cm 与几何残留原因，未撑爆外套；注意当前未透传 `inner_size_chart` 的服务端参数仍会降级为 `warning`，且客户端真实弹窗与回滚待 B/C 联调验收）
  - **未验证（WebGL PBR 与 Android 真机）**：12 组均待 B 岗 PBR 截屏与团队真机核验。
- **03 组 `bottom-002(L)` 专项核查**：`body_clip_rate` 由 `0.41%` 改善至 **`0.34%`**，`min_sd` 由 `-38.81 mm` 改善至 **`-21.53 mm`**；膝盖无皮肤穿出。因原 `bottom-002.glb` 裤长起点为 `Y=0.071 m`、顶锚 `0.811 m`，对齐至 `preset-l` 后视觉略呈九分露踝效果，已列入 A 岗资产核查清单。

---

## 四、96 组与 24 组最终导出 GLB 重解析回归

> 说明：V2.1 参照数据直接核自 `outputs/v21-final/matrix-96-summary.md` 与 `outputs/v21-final/recommended-24-summary.md`（Git Commit `5b8afa4`，`garment-adapt-v2.1`）。该指标为外向表面顶点近似穿透率，**不衡量**屏幕可见穿出面积，**不代表**真人合身率。

| 数据集 | 指标 | V2.1 参照（同口径） | V2.2 实测 | 说明 |
| --- | --- | ---: | ---: | --- |
| **MATRIX-96** | 外向穿模均值 / 中位 / P95 / 最大 | `2.10%` / `0.49%` / `9.66%` / `17.56%` | **`0.88%`** / `0.26%` / `4.17%` / `14.19%` | 均值降低 **58%**（复算精确均值 `0.881875%`） |
| **MATRIX-96** | `>10%` / `>5%` / `Non-low >3%` | **`5`** / **`15`** / — | `1` / `4` / **`0`** | V2.1 实测 `>10%=5, >5%=15`（已据原表修正）；V2.2 唯一 `>10%` 为负余量物理不适配样本（见下） |
| **MATRIX-96** | 中位间隙 / P95 间隙 / 最大 P95 拉伸 | `20.31 mm` / `40.66 mm` / `1.8593x` | `20.37 mm` / `34.33 mm` / `1.8388x` | — |
| **MATRIX-96** | 接缝 >0.5mm / 报告 vs 重解析差异 | `0` / `0.0%` | **`0`** / **`0.0%`** | 零撕裂、零虚报 |
| **MATRIX-96** | 耗时 P50 / P95 / Max | `554.8 / 1066.2 / 1186.2 ms` | `554.4 / 1135.5 / 1217.9 ms` | 性能基本持平 |
| **RECOMMENDED-24** | 外向穿模均值 / 中位 / 最大 | `1.71%` / `0.50%` / `7.44%` | **`0.36%`** / `0.22%` / **`2.36%`** | 均值降低 **79%**（复算精确均值 `0.364167%`） |
| **RECOMMENDED-24** | `>10%` / `>5%` / `low` 置信度 | `0` / **`3`** / **`1`** | **`0`** / **`0`** / **`0`** | V2.1 实测 `>5%=3, low=1`（已据原表修正） |
| **RECOMMENDED-24** | 中位间隙 / P95 间隙 / 最大 P95 拉伸 | `17.34 mm` / `37.13 mm` / `1.5246x` | `17.52 mm` / `28.13 mm` / `1.4056x` | — |
| **RECOMMENDED-24** | 接缝 >0.5mm / 报告 vs 重解析差异 | `0` / `0.0%` | **`0`** / **`0.0%`** | 零撕裂、零虚报 |
| **RECOMMENDED-24** | 耗时 P50 / P95 / Max | `520.0 / 978.4 / 992.3 ms` | `516.4 / 970.1 / 1084.8 ms` | 稳定亚秒级 |

> **最差样本诚实说明（`sku-top-002 + preset-l + S`，`14.19%`，`p95_stretch=1.8388x`）**：`top-002 S` 胸围仅 `90 cm`，而 `preset-l` 胸围 `102 cm`（负余量 **`-12 cm`**），系统已标为 `confidence=low`、`warnings=2`。在 V2.2 修正垂直锚点后，该 S 码真实落在 `preset-l` 宽胸肩位置且因负余量收紧位移护栏（`total_cap=0.016m`），因此诚实暴露 `14.19%` 穿透而不通过撑爆 S 码掩盖。**所有非 `low` 样本（`75/96`）穿模率均 ≤ 3.0%。**

---

## 五、288 组全量叠穿验证（诚实分层口径）

因纯 CPU 软件光栅 `288 × 8` 视角需约 3 小时，本轮采用诚实分层验证：
- **全量几何 + 物理冲突层**：`288/288`（`3 内搭 × 2 外套 × 3 人台 × 4 内码 × 4 外码`），全部执行真实链式 GLB 适配（内搭→外套）+ 最终 GLB 重解析，**0 失败**，耗时 `613.76 s`。**288 组仅为几何计算与物理冲突分级数，不代表 288 组全部经过光栅或真机验收。**
- **8 方位离线光栅 SAER 层**：本报告撰写时仅覆盖 **18 组**（`12` 组标准矩阵 + Top-6 警告级疑似样本 = `144` 个视角）；WebGL PBR 与 Android 真机需分别验收。

| 维度 | 统计 |
| --- | --- |
| 完成数 / 失败数 / 接缝裂开 | **`288/288`** / **`0`** / **`0`** |
| 冲突等级分布 | `none`: **105** (36.5%)、`warning`: **101** (35.1%)、`incompatible`: **82** (28.5%) |
| 按外套拆分 | `outer-001` (n=144): `none=67 / warning=31 / incomp=46`，`mean OBody=0.03%`<br>`outer-002` (n=144): `none=38 / warning=70 / incomp=36`，`mean OBody=0.32%` |
| 按内搭拆分 | `top-001` (n=96): `mean extIO=6.07%`、`top-002` (n=96): `mean extIO=5.39%`、`top-003` (n=96): `mean extIO=16.87%`（43 例算法建议拦截 `incompatible`） |
| `none` 级最差 3 例 | `M258` (`extIO=2.49%, OBody=0.00%`)、`M145` (`extIO=2.48%, OBody=0.70%`)、`M163` (`extIO=2.45%, OBody=0.00%`) |
| 全量最差 5 例（算法建议拦截） | `M269, M270, M173, M265, M174`（均为 `top-003 L/XL` 硬塞入 `outer-001 S/M`，`extIO=95.4%–96.5%`，算法均输出 **`incompatible / keep_previous_and_prompt`**；客户端真实拦截待 B/C 联调验收） |

- **Top-6 非 `incompatible` 疑似样本 8 方位 SAER 复核（全部为 `warning` 级，无 `none` 级漏检）**：
  1. `M116` (`preset-m top-001(S)+outer-002(XL)`)：`SAER_inner=0.00%`, `body=5.09%`（短袖前臂合法遮挡）。
  2. `M081` (`preset-s top-003(S)+outer-002(S)`)：`SAER_inner=0.22%`, `body=6.47%`。
  3. **`M268` (`preset-l top-003(L)+outer-001(XL)`)**：`SAER_inner=4.42%@0°`, `body=0.02%`。目视发现**上游 `top-003.glb` 原始高领到达 `Y=1.519 m`（比普通 T 恤高 +12 cm）并遮挡嘴部，且偏厚下摆外扩穿透卫衣下摆**——已纳入 A 岗资产整改清单。
  4. **`M273` (`preset-l top-003(S)+outer-002(S)`)**：`SAER_inner=0.60%`, `body=7.13%`（`outer-002` 原始立领 `Y=1.560 m` 偏高盖及下巴，前臂合法露出）。
  5. `M182` (`preset-m top-003(M)+outer-002(M)`)：`SAER_inner=0.16%`, `body=5.65%`。
  6. `M172` (`preset-m top-003(L)+outer-001(XL)`)：`SAER_inner=4.11%@180°`, `body=0.00%`。
- **漏检结论（边界修正）**：本轮 Top-6 疑似样本**全部来自 `warning` 级**（`SAER_inner ≤ 4.42%`），**不能据此断言 `105` 个 `none` 正常组零漏检**；`none` 组的分层抽样视觉复核（含 `M258 / M145 / M163`）已独立补充至 [28-v22-offline-reconciliation-and-normal-audit.md](28-v22-offline-reconciliation-and-normal-audit.md)。

---

## 六、演示推荐与拦截建议（基于实测证据）

| 场景类别 | 代表组合 | 建议 | 实测依据 |
| --- | --- | --- | --- |
| **强烈推荐演示** | `preset-m` / `preset-l` + `top-001`/`top-002` + `outer-001` 同码或外套大一码（如 `01, 03, 05, 09, 10`） | **直接主舞台演示** | `OBody ≤ 0.11%`、`SAER_inner = 0.00%`、`seam = 0`、`high / none / render` |
| **可演示（带提示）** | `preset-l` + `top-002(XL)/top-001(XL)` + `outer-001(L)`（`04, 06`） | 可演示，展示「偏紧叠穿」提示 | `OBody = 0.01%`、`SAER_inner ≤ 0.03%`、`medium / warning` |
| **演示拦截能力（反面教材）** | `preset-m` + `top-002(XL)` + `outer-001(M)`（`02`）；`top-003(XL)` + `outer-001(S/M)` | **作为冲突拦截弹窗演示**，严禁当正常穿搭展示 | `incompatible / keep_previous_and_prompt`，展示精确 cm 差值与几何残留原因 |
| **暂缓作为主视觉演示** | 含 `top-003` 与 `outer-002` 的高位立领组合（`11, 12, M268, M273`） | 待 A 岗修整原始领高/下摆后再作主推 | `top-003 Y_max=1.519m`、`outer-002 Y_max=1.560m` 偏高盖及下巴/嘴部 |

---

## 七、给 A / B / C 三岗的交接清单

### 给 A 岗（3D 资产负责人）
1. 审阅并填写 `outputs/v22-baseline-3cases/a_zone_annotation_template.json`，补充 `outer-001` / `outer-002` 覆盖区与袖口/领口/前臂遮挡豁免阈值，供 `--zone-annotations` 正式回归。
2. 优先核查 **3 处原始资产高度/廓形问题**（本轮未修改 `shared-models/`）：
   - `top-003.glb`：`Y=[0.740, 1.519]`（领高比 `top-001/002` 高 `+12 cm`，叠加至 `preset-l` 遮盖嘴部且下摆外扩穿透 `outer-001 XL`）。
   - `outer-002.glb`：`Y=[0.612, 1.560]`（立领偏高且袖长偏短导致前臂外露于侧视躯干前）。
   - `bottom-001/002.glb`：`Y=[0.068, 0.813] / [0.071, 0.811]`（与 `bottom-003 [-0.007, 1.027]` 不一致，在 `preset-l` 上呈九分露踝）。

### 给 B 岗（Web / Android 客户端负责人）
1. 使用 `outputs/v22-baseline-3cases/b_handoff_manifest.json` 与 `outputs/v22-after-3cases/b_handoff_manifest.json` 中的**固定相机参数、8 方位角与独立 GLB SHA-256**，在真实 WebGL PBR 场景补拍核验截屏（重点确认 `01/02/03` 及 `07` 组材质与光影）。
2. 对接 V2.2 冲突分级交互策略：
   - `recommended_client_action == "render"`：正常渲染；
   - `"render_with_warning"`：允许渲染并展示轻量提醒条（透出 `layer_conflict_reasons`）；
   - `"keep_previous_and_prompt"`：**保持上一套可用模型不替换**，弹窗展示中文原因并引导用户切换外套尺码或脱去冲突层。

### 给 C 岗（后端 / CI 负责人）
1. 在 `server/` 服装适配接口调用 `adapt_garment_glb()` 时，传入 `inner_size_chart`（当前选定内搭尺码的物理 cm 字典）。
2. 将报告新增字段透出至响应 JSON：`layer_metrics`、`layer_conflict_level`、`layer_conflict_reasons`、`recommended_client_action`、`vertical_anchor_shift_mm`；缓存键版本随算法自动升级至 `garment-adapt-v2.2`（避免命中旧缓存）。
3. 在 `.github/workflows/ci.yml` 的 CPU 重建单测命令中加入 `reconstruction/tests/test_v22_layered_occlusion.py`。

---

## 八、未完成 / 外部阻塞项

- **WebGL PBR 实景截屏**：待 B 岗按 `b_handoff_manifest.json` 完成（本轮仅完成离线深度/ID 光栅验证）。
- **Android Filament 真机实显**：保持阻塞（需连接真机验收），不可由离线光栅或 WebGL 代替。
- **真人上身相似度与满意度研究**：由团队按既定方案另行组织执行。
