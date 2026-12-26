# 衣序 OOTD AI V2.3.2 分享一致性、实显修复与收尾验收报告

> 唯一开发仓库：`D:\软创文件\ootd_ai`｜分支：`feat/v2.3-visual-quality`｜基线：`origin/main @ 856ac12`（PR #81 已合入）
> 算法 / 缓存版本：`garment-adapt-v2.3.2` / `cache-v2.3.2`
> 独立候选覆盖目录：`shared-models/candidates/v23-visual-fixes/`（原 `shared-models/fullbody-2dgs-v5-ecommerce-8sku/` 相对 `856ac12` **零字节改动**）
> 本地约束：未推送、未合并 `main`、未合并 PR #80/#82、未部署；所有新证据存放于 `outputs/v232-acceptance/`。

---

## 1. `02 / 08` 修前修后对照与公开分享一致性全量验证

> 数据来源：修前取自 Codex 复测 `outputs/v231-acceptance/codex-4230561/share-compare.json`；修后取自 **4 件候选全量叠加**复跑 `outputs/v232-acceptance/run02/share/share_consistency_report.json`（与 `outputs/v232-acceptance/codex-align-3fafd24/share.json` 一致）。注意历史 `run01/share/` 仅含 2 件候选（`outer-002`/`top-003`），已废弃作参考。

### 1.1 核心四组与真实 `warning` 对照表（公共标准人台 `preset-m`，无登录读取）

| 用例 | 内搭 / 外套 | 修前（V2.3.1 `4230561`）分享表现 | 试衣间决策（V2.3.2） | 公开分享决策（V2.3.2） | `garments` 清单 | 内搭 / 外套 HTTP | 页面断言 & 截图 |
| :---: | --- | --- | --- | --- | --- | :---: | --- |
| **01** | `top-002 M + outer-001 M` | `render` / `200` | `none` / `render` | `none` / `render` | `['top-002', 'outer-001']` | `200 / 200` | 正常展示 3 件成衣，无冲突条（`step_26_shot_1_share_01_1440.png`） |
| **02** | `top-002 XL + outer-001 M` | 算法拦截，**分享却下发外套 `200`** | `incompatible` / `keep_previous_and_prompt` | `incompatible` / `keep_previous_and_prompt` | `['top-002']`（冲突外套已剔除） | `200 / 409` | 红色 `#shareDecisionBanner` 明示「这件外套与内搭尺码冲突，暂未展示」、无编辑按钮、画面无藏青卫衣（`step_184_shot_1_share_02_clean.png`） |
| **07** | `top-002 M + outer-002 M` | `render` / `200` | `none` / `render` | `none` / `render` | `['top-002', 'outer-002']` | `200 / 200` | 正常展示 3 件成衣，无冲突条（`step_29_shot_1_share_07_1440.png`） |
| **08** | `top-002 XL + outer-002 M` | 算法拦截，**分享却下发外套 `200`** | `incompatible` / `keep_previous_and_prompt` | `incompatible` / `keep_previous_and_prompt` | `['top-002']`（冲突外套已剔除） | `200 / 409` | 红色 `#shareDecisionBanner` 明示「这件外套与内搭尺码冲突，暂未展示」、无编辑按钮、画面无深灰夹克（`step_184_shot_2_share_08_clean.png`） |
| **WARN-1** | `top-001 L + outer-001 M` | 未单测透出 | `warning` / `render_with_warning` | `warning` / `render_with_warning` | `['top-001', 'outer-001']` | `200 / 200` | 琥珀色 `#shareDecisionBanner` 显示只读提醒、保留 3 件成衣、无编辑按钮（`step_184_shot_3_share_warn_clean.png`） |
| **WARN-2** | `top-001 M + outer-002 S` | 未单测透出 | `warning` / `render_with_warning` | `warning` / `render_with_warning` | `['top-001', 'outer-002']` | `200 / 200` | 后端与试衣间严格一致透出 `warning` 与原因 |

- **共享判定函数**：`server/layered_decision.py::evaluate_layered_decision` 与 `web/src/v2ConsumerBar.ts::resolveLayeredDecision` 1:1 对齐，零商品编号特判。
- **零登录直开 `?api=` 审查加固**：`inspectShareFromUrl()` 仅允许相对路径（`/` 非 `//`）、同源 URL 或本机环回地址（`127.0.0.1` / `localhost` / `[::1]`），拒绝任意第三方外域 `https://` 注入；公开分享请求绝不携带私人凭据。

### 1.2 负例、UTF-8 中文标题与按需解析验证（全部 PASS）

| 验证项 | 实测结果 | 证据 |
| --- | --- | --- |
| 显式指定尺码缺失（`XXL`） | `top-002` 列入 `unavailable_garments`（`"指定尺码 XXL 已下架或不存在"`），**绝不默默回退 `M`**，文件路由返回 **`409`**；有效件 `bottom-001` 仍为 `200` | `run02/share/share_consistency_report.json` |
| 历史分享未传 `garment_sizes` | 兼容旧记录默认取 `M` | 同上 |
| 内搭适配失败 | `top-002` 与依赖它的 `outer-001` 均被拦截（清单为空，两文件均 **`409`**），不按“无内搭”静默绕过 | 同上 |
| 商品下架 | 下架 `top-002` 后 `top-002` 返回 **`404`**，依赖外套 `outer-001` 返回 **`409`**，独立下装 `bottom-001` 保持 **`200`**；`test_v22_rbac_share_ai.py` T18 已按完整公开字段约定断言 `[{"asset_id": "top-001", "slot": "inner_top", "reason": "商品已下架"}]` 并校验隐私字段零泄漏 | `run02/share/` + T18 |
| 有效分享撤销 | `DELETE /v1/share/{sid}` 返回 `200` 后，清单 / 人台 / 资产 3 个路由全部返回 **`404`** | 同上 |
| 真实 UTF-8 中文标题 & 隐私隔离 | `"秋日叠穿实测·雾霾蓝与深灰夹克（公开分享）"` 与预置分享标题原样一致，零 `?` 乱码；响应不含 `tok-c1`、`person-001`、`_garment_sizes`、`_owner_principal_id`、`body_measurements`、`.adapted_cache` | 同上 |
| 按需单件解析（消除每资源重算整套） | 下载 `bottom-001` 仅调 `['bottom:sku-bottom-001']`（1 次）；下载 `top-002` 仅调 `['inner_top:sku-top-002']`（1 次）；下载 `outer-001` 仅调 `['inner_top:sku-top-002', 'outerwear:sku-outer-001']`（2 次） | 同上 |
| 失效分享页负例 | `?share=NOT_EXIST_999` 友好提示错误、页面不崩溃 | `step_33_shot_4_share_invalid.png` |

---

## 2. `11` 号搭配正面/侧面对照与几何、材质修复

### 2.1 关键根因定位与 4 件候选修复（`reconstruction/tools/build_v232_visual_candidates.py`）

1. **`bottom-003.glb`（本次核心破案项）**：原 `RAW bottom-003.glb` 在腰胯两侧（`|x| > 0.228 m, y > 0.62 m`）错误包裹了人台下垂的前臂与双手（宽度 `±0.357 m`），正是 V2.3.1 `step_46` 中「浅灰手套包住双手」及 `step_58` 外套 `S` 两侧浅灰刺出的主要源头。
   - **修复**：拓扑切除 **7,545** 个手部/前臂寄生囊肿三角形 + **2,460** 个底部毛边三角形（顶点 `34,887 → 27,128`，面 `49,804 → 39,799`），bbox 从 `[-0.355, -0.0068, -0.187]..[0.3573, 1.027, 0.1738]` 收敛为 `[-0.2537, 0.055, -0.187]..[0.2459, 1.027, 0.1738]`；法线柔化 `normalTexture.scale = 0.12`，炭灰校准 `[0.42, 0.43, 0.46, 1.0]`。
2. **`top-003.glb`**：保留 V2.3.1 领口重塑（`Y_max = 1.3977 m`，躯干零位移）；收细前臂袖口并将下垂袖口提齐至腕骨上沿；`normalTexture.scale = 0.12`，雾霾蓝校准 `[0.68, 0.78, 0.92, 1.0]`。
3. **`outer-002.glb`**：保留 V2.3.1 领口重塑（`Y_max = 1.418 m`）与深灰 `[0.44, 0.46, 0.49, 1.0]`，`normalTexture.scale` 由 `0.18` 进一步降至 `0.10`。
4. **`top-002.glb`**：经下摆延展扫描（`0/8/12/16/20 mm`），选定下摆延展 `12 mm` + 袖口延展 `12 mm` + `3 mm` 外余量（兼顾 `Case 07` 保持 `none` 且胸前印花零位移）。
5. **错名对齐（`web/src/catalog.ts`）**：`top-003` 由旧错名 `"实拍挂版卫衣 T / 挂版卫衣"` 修正为 `"雾霾蓝牛津纺衬衫 / 雾霾蓝衬衫"`；`bottom-003` 由旧错名 `"深咖直筒西裤 / 深咖西裤"` 修正为 `"炭灰九分休闲西裤 / 炭灰西裤"`。
6. **小码外套负余量拦截（`reconstruction/garment_adaptation/pipeline.py`）**：新增通用规则——外套胸围与肩宽相对当前体型**均为负余量**且存在显著内穿外风险（`ext_io >= 3.5%` 或 `max_protrude >= 50 mm`）时判为 `incompatible / keep_previous_and_prompt` 并给出升码建议（零商品编号特判），同步升级版本至 `garment-adapt-v2.3.2` / `cache-v2.3.2`。

### 2.2 左右手可见性、眼鼻口面部遮挡与 `export_glb_guard`

- **`server/tools/export_glb_guard.py check`**：4 件候选全部 **`PASS (1/1 clean; 0 blocked)`**。
- **手部可见性与袖口位置（`outputs/v232-acceptance/run01/geometry/hand_cuff_report.json`）**：

| 体型预设 | 估算腕部 Y | `top-003` 袖口 Y | 袖口高于腕部 | `bottom-003` 手部区顶点数 | 双手清晰露出 |
| :---: | :---: | :---: | :---: | :---: | :---: |
| `preset-s` (S) | `0.8350 m` | `0.9229 m` | `+87.9 mm` | **0** | `true` |
| `preset-m` (M) | `0.8856 m` | `0.9803 m` | `+94.7 mm` | **0** | `true` |
| `preset-l` (L) | `0.9211 m` | `1.0187 m` | `+97.7 mm` | **0** | `true` |

- **眼鼻口面部遮挡（`outputs/v232-acceptance/run01/face_eval/v232_case11_face_occlusion.json`）**：
  - `preset-m top-003(L)+outer-002(L)`：**`PASS`（`in=0.0%`, `out=0.0%`, `cmb=0.0%`）**
  - `preset-l top-003(L)+outer-002(L)`：**`PASS`（`in=0.0%`, `out=0.0%`, `cmb=0.0%`）**

### 2.3 Case 11 多视角实显截图与外套 `S` 变体（`outputs/v232-acceptance/run02/web/`）

| 视角 / 用例 | 截图文件 | 核查结论 |
| --- | --- | --- |
| Case 11 正面 | `step_60_shot_1_case11_front.png` | **浅灰手套彻底消失**，左右双手清晰露出，粗斜纹消除，领口不遮脸，裤脚整洁露出球鞋，错名已修正 |
| Case 11 侧面 | `step_60_shot_2_case11_side.png` | 侧面廓形与鞋脚自然，双手可见，无裤腰寄生块 |
| Case 11 背面 | `step_60_shot_3_case11_back.png` | 背面完整无破洞、无斜纹条纹 |
| Case 11 右 / 左 45° | `step_60_shot_4_case11_45_right.png` / `step_60_shot_5_case11_45_left.png` | 斜侧稳定，领口与双臂比例清晰 |
| `top-003` 单穿正面 | `step_60_shot_6_case11_top003_solo_front.png` | 双手完全露出，雾霾蓝衬衫颜色准确；**已知限制**：腹部可见 `bottom-003` 高腰带露出（见第 3 节） |
| Case 11 外套 `S` 变体（`preset-l top-003 S + outer-002 S`） | `step_67_shot_1_case11_outer_s_blocked.png` | **成功拦截并保留上一套 L 码搭配**，弹窗明示「外套胸围与肩宽相对当前体型均为负余量且存在显著内穿外风险（内穿外 5.9%，最大穿出 63.6 mm），建议升码重试」并提供 3 个操作按钮，画面无手套/袖片刺出 |

- **`top-003 + outer-001` 48 组子集（`outputs/v232-acceptance/run02/regression/top003_outer001_48cases.json`）**：`warning = 17`（平均 `ext_io=4.94%`, `ext_oi=0.61%`），`incompatible = 31`（平均 `ext_io=32.60%`, `ext_oi=23.47%`），`none = 0`。

---

## 3. 分享页实显截图与已知视觉局限（诚实留档）

- **公开分享洁净视图（零登录 `?api=` 直开、Toast 与顶部横幅零重叠）**：
  - `SHARE_02`：`outputs/v232-acceptance/run02/web/step_184_shot_1_share_02_clean.png`
  - `SHARE_08`：`outputs/v232-acceptance/run02/web/step_184_shot_2_share_08_clean.png`
  - `SHARE_WARN`：`outputs/v232-acceptance/run02/web/step_184_shot_3_share_warn_clean.png`
  - `SHARE_WHITE` 正 / 侧 / 背：`step_33_shot_1_share_white_front.png`、`step_48_shot_1_share_white_side.png`、`step_33_shot_3_share_white_back.png`
- **白 T `top-002` 下摆与腋下残余黑边（待后续素体改造根治）**：
  - 实测 `preset-M.glb` 将人台原穿炭黑短袖烘焙至 `Y ≈ 0.77 m`，而 `top-002 M` 适配后下摆停在 `Y ≈ 0.800 m`。参数扫描表明若强行将 `top-002` 下摆拉长至 `16–20 mm`，会使 `Case 07`（`top-002 M + outer-002 M`）的 `ext_io` 由 `1.09%` 恶化至 `2.68%`（触发 `warning`）。在不篡改原人台贴图且保持 `Case 07 = none` 的前提下，本轮取最优平衡值 `12 mm`，并在本报告中明确登记：**残余黑边仍存在，需后续构建无衣素体人台或重采白 T 网格彻底消除**。
- **其他诚实已知视觉局限**：
  - `top-003` 单穿配 `bottom-003` 时腹部露灰高腰带（尚未实现“塞衣 / 盖腰”分层互斥渲染）；
  - `outer-002` 与 `bottom-003` 原参数化网格表面仍带有一定低频褶皱起伏感，去除了 45° 斜纹噪声但非精修时尚商业摄影棚级布料。

---

## 4. 视口自适应取景（`961×917 ↔ 1440×900`）与 21 次单次换码计时

### 4.1 视口切换取景验收
- `web/src/viewer.ts` 基于垂直 + 水平 FOV 计算安全全身镜距，并引入 `userAdjustedOrbit` 保留用户手动/预设视角；`web/src/styles.css` 将 `.toast-banner` 移至安全区上方（试衣间 `bottom: 84px`，分享页 `bottom: 126px`）。
- 实显截图：
  - `961×917` 全身：`step_42_shot_1_viewport_961_full.png`（头顶/双手/双脚/圆盘完整不裁剪，横幅与底栏零重叠）
  - `961×917` 侧面：`step_42_shot_2_viewport_961_side.png`
  - 切至 `1440×900` 保持侧面：`step_42_shot_3_viewport_1440_side_kept.png`（**依然保持侧面视角**且头脚不裁）
  - `1440×900` 全身：`step_42_shot_4_viewport_1440_full.png`
  - 试衣间 Toast 布局：`step_82_shot_1_toast_layout_check.png`（左下角位于底栏上方，零遮挡）

### 4.2 21 次串行单次换码计时与五阶段分解（`outputs/v232-acceptance/run02/web/switch_bench_20.json`）

- 搭配：`top-002 + bottom-001`（Chromium 本地 Vite `5179` + FastAPI `8019`，增量复用生效：每次仅请求 1 个变更槽位，另一槽位命中 `reused_slots`）。
- **冷启动（`n = 11`, 失败 `0`）**：`total_ms` P50 = **`902.0 ms`** / P95 = **`984.0 ms`**（范围 `782–1033 ms`）；`request_ms` P50 = `679.0 ms` / P95 = `752.5 ms`。
- **热缓存（`n = 10`, 失败 `0`）**：`total_ms` P50 = **`496.5 ms`** / P95 = **`559.0 ms`**（范围 `419–573 ms`）；`request_ms` P50 = `260.0 ms` / P95 = `305.1 ms`。
- **4 次五阶段 `[data-last-perf]` 拆解实测（`preset-l`，`reused_slots=["bottom"]`）**：

| 类型 | 尺码 | `request_ms` | `queue_ms` | `download_ms` | `parse_ms` | `render_ms` | `cache_hits` | `total_ms` |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 冷 | S | 53.8 | 53.8 | 17.8 | 12.4 | 2.8 | 2 | 1990.4 |
| 冷 | XL | 66.6 | 66.6 | 19.4 | 13.3 | 2.5 | 2 | 2086.5 |
| 热 | S | 67.4 | 67.5 | 0.0 | 0.0 | 0.5 | 3 | 1090.1 |
| 热 | XL | 58.0 | 58.0 | 0.0 | 0.0 | 0.4 | 3 | 1078.2 |

> 注：以上 4 条为包含浏览器沙盒 DOM 观测与完整 `awaitRenderedFrame` 的单次日志值（`total_ms` 高于 21 次基线是因首次切入 `preset-l` 触发了 `debug`/事件上报等同步观测开销）；核心趋势明确：热缓存下 `download_ms = 0`、`parse_ms = 0`、`render_ms = 0.4–0.5 ms`。

---

## 5. 12 组严格 HTTP 双跑、96/288 几何回归与多视角核查范围

### 5.1 09 号正式入口 12 组严格 HTTP 双跑（`garment-adapt-v2.3.2`）

| 版本 | 输出目录 | 退出码 | 结果 | 鉴权负例检查 |
| --- | --- | :---: | :---: | --- |
| 原版 8-SKU | `outputs/v232-acceptance/run02/original` | **`0`** | **`12/12 MATCH`**（mismatch=0, errors=0） | 缺/错 Token=`401`，有效=`200` |
| 4 件候选版 | `outputs/v232-acceptance/run02/candidate` | **`0`** | **`12/12 MATCH`**（mismatch=0, errors=0） | 缺/错 Token=`401`，有效=`200` |

关键用例对照：
- `01/03/05/07/09/10`：`none / render`（冷热一致 True）
- `04/06/11/12`：`warning / render_with_warning`（冷热一致 True）
- `02/08`：`incompatible / keep_previous_and_prompt`（冷热一致 True）

### 5.2 96 组单件与 288 组叠穿全矩阵（`outputs/v232-acceptance/run02/regression/`）

| 维度 | 原版 8-SKU（`bench-orig` / `orig-288`） | 4 件候选版（`bench-v23_cand` / `cand-288`） |
| --- | :---: | :---: |
| 96 组平均外表面穿模率 | `0.89%`（P95 `3.92%`, max `14.19%`） | **`0.86%`**（P95 `3.57%`, max `13.41%`） |
| 96 组 >5% 样本数 / 非有限数 / 接缝超限 | `4` / `0` / `0` | **`3`** / `0` / `0` |
| 288 组完成 / 失败 | `288/288` / `0` | `288/288` / `0` |
| 288 组 `none / warning / incompatible` | `105 / 97 / 86` | `110 / 89 / 89` |
| 288 组均值 `ext_oi / ext_io / obody` | `7.44% / 9.44% / 0.18%` | **`7.23% / 9.18% / 0.14%`** |
| 288 组接缝超限（>0.5mm） | `0` | `0` |

- **分级变化汇总（`v232_changed_multiview_summary.json`）**：共 **36 组**分级变化（`warning→none`: 18，`none→warning`: 13，`warning→incompatible`: 4，`incompatible→warning`: 1）。关键拦截升级包括 `M076`/`M172`/`M268`（`top-003 L + outer-001 XL`，`io` 约 `8.1–8.6%`）及 `M209`（`preset-l top-001 S + outer-002 S`，负余量规则拦截）。
- **严格区分核查范围**：**288 组几何回归已全量运行 ≠ 288 组人工视觉通过**。本轮多视角实际核查分为三层：
  1. 几何全矩阵：`96/96`（双版本）+ `288/288`（双版本）自动运行完毕；
  2. 眼鼻口面部遮挡离线渲染：`v232_case11`（`preset-m`/`preset-l` 共 2 张 PNG，0.0% PASS）；
  3. 人工 WebGL 浏览器实显核查：**24 张** PNG（`outputs/v232-acceptance/run02/web/`）。
  > 注：`run_v23_regression_and_105normal.py` 的 18 例新增正常样本离线 8 视角光栅审计步骤因本地单进程渲染耗时过长在收尾前被主动中止，**不计入“已完成 105 张离线光栅”**；本轮仅陈述实际落盘证据。

---

## 6. Git LFS 候选资产核对与可复跑演示启动 / 回退入口

### 6.1 LFS OID 与 `manifest.json` 核对（全部 `match = True`，`check_glb_lfs_assets.py` `checked=19 errors=0`）

| 候选 GLB | SHA-256（与 disk / LFS OID / manifest 一致） |
| --- | --- |
| `shared-models/candidates/v23-visual-fixes/outer-002.glb` | `392d2e6374d1aca3f805da90b045edfba2c6c434dcf6eb32240d05f767904290` |
| `shared-models/candidates/v23-visual-fixes/top-003.glb` | `5127a00726a964e3d025a6647ac0a1fa0af0578376742730c934af3931712e90` |
| `shared-models/candidates/v23-visual-fixes/bottom-003.glb` | `b42f2f02061de6c37c912675c663d18af84f4a94dacf9de280b4ccab32db5c75` |
| `shared-models/candidates/v23-visual-fixes/top-002.glb` | `7346abcf66cf2f2ea3633955a95d1852261113ace550f9dc586ae92d51d712d1` |

### 6.2 可复跑候选演示启动命令（Windows PowerShell）

```powershell
# 终端 1：启动隔离候选演示后端（不打印明文 token，可改用 $env:OOTD_DEMO_TOKEN 覆盖）
cd D:\软创文件\ootd_ai
.\server\.venv\Scripts\python.exe server/scripts/start_v232_candidate_demo.py --host 127.0.0.1 --port 8019 --candidate-overlay-dir shared-models/candidates/v23-visual-fixes

# 终端 2：启动 Web 前端
cd D:\软创文件\ootd_ai\web
npx vite --host 127.0.0.1 --port 5179 --strictPort
```

- **零登录直开公开分享示例**：`http://127.0.0.1:5179/?share=SHARE_02&api=http://127.0.0.1:8019`（支持 `SHARE_01`、`SHARE_02`、`SHARE_07`、`SHARE_08`、`SHARE_WARN`、`SHARE_WHITE`）
- **一键回退原始 8-SKU**：将启动参数改为 `--candidate-overlay-dir ""`（显式空字符串），后端即仅加载原版 8-SKU 并在 `/v1/health` 显示 `asset_overlay: "original-8sku"`。

---

## 7. 测试分类、待推送提交清单、PR 协同建议与剩余阻塞项

### 7.1 四分类测试状态（区分本次实测与沿用/未执行）

| 分类 | 状态 | 说明 |
| --- | --- | --- |
| **本地本次实测通过** | Server 全量 `214 passed / 1 skipped (symlink) / 0 failed`；Web `tsc --noEmit && vite build`（`0` 错）；Reconstruction CPU `test_mesh_weld.py`（10/10）+ `test_garment_adaptation.py` / `test_v22_layered_occlusion.py` / `test_v22_reconciliation.py` / `test_v23_face_occlusion.py`（19/19）；4 候选分享一致性 & 12 组严格 HTTP 双跑 `exit=0` | 本报告与 `outputs/v232-acceptance/` |
| **独立干净副本复测** | **全部通过（基于 `a009ce0` 独立 worktree `C:\ootd_v232_clean_verify`）**：GLB LFS 预检 `checked=19 errors=0`；Server 核心回归 `16/16 OK`（122.8s）；Reconstruction CPU 回归 `29/29 OK`；Web `tsc --noEmit && vite build` 退出码 `0`；演示入口 `start_v232_candidate_demo.py` 同 `--work-dir` 连续 2 次启动冒烟通过（`health=200 v2.3.2-cand(4files)`、`SHARE_01=200`、`SHARE_02` 外套 `409`、`SHARE_08` 外套 `409`、`SHARE_WARN=200 warning`、中文标题零乱码、日志无明文 token） | `outputs/v232-acceptance/run03-clean-copy/`（`clean_copy_verify.log`、`demo_smoke_result.log`、`demo_run1.out.log`） |
| **环境缺依赖未本地执行** | Reconstruction 含 `open3d`/`PIL` 的 3 个模块（`test_pr66_garment_pipeline.py`、`test_head_body_harmonization.py`、`test_layered_outfit_math.py`） | 本地 venv 未安装 `open3d`/`PIL`，待远端 Linux CI 执行 |
| **外部条件阻塞（严禁用本地构建替代）** | **远端 GitHub Actions CI**（未推送同名分支）、**Android 真机验证与性能遥测**（未连接真机）、**正式签名 Release APK**（无正式签名 keystore）、**真人上身实穿对照实验** | 各自独立追踪 |

### 7.2 领先 `origin/main`（`856ac12`）的提交清单（发布时**仅推送同名分支 `feat/v2.3-visual-quality`，禁止直推 `main`**）

- **V2.3（6 个提交）**：`eae31e9`、`e39eb70`、`504e012`、`d54e2b1`、`ba90647`、`a486ff5`
- **V2.3.1（6 个提交）**：`e4b0679`、`446a2a3`、`ac07146`、`e99fcf5`、`f800255`、`4230561`
- **V2.3.2（本轮）**：
  - `96bb40b` `fix(share): enforce layered conflict decisions, explicit size checks, and on-demand asset resolution`
  - `0a0c6f7` `fix(assets): strip bottom-003 hand artifacts, refine top-003/top-002/outer-002 candidates, align catalog names, and bump v2.3.2`
  - `3fafd24` `feat(web): auto-frame camera across viewports, fix toast overlap, and skip unchanged slot adaptations`
  - `a009ce0` `fix(v2.3.2): finalize share readonly banner, demo runner, and V2.3.2 acceptance report`
  - 本最终文档提交（回填 `a009ce0` 独立干净副本复测结果）

### 7.3 云端 PR #80 与 PR #82 协同建议（当前均**未合并**）

- **PR #80（穿模检测，`5dfad0e`，基于 `dff5795`）**：文本预演零冲突（`server/asset_validation.py`、`server/tests/test_uv_seam_gate.py`、`docs/v2-ecommerce/a4-8sku-delivery-report.md`）。属入库静态测量环节，建议在本分支推送并过远端 CI 后单独变基验证。
- **PR #82（多店切换与分享横幅，`2295977`，基于 `856ac12`）**：与本地 `504e012` 及本轮修改在 `web/src/merchantWorkbench.ts`、`web/src/styles.css`、`web/index.html` **存在文本冲突且功能重复**。**禁止直接合并**；建议保留本地按 RBAC 权限加载的店铺列表与分享决策条，人工逐项挑选吸收 PR 独有的演示店铺数据与主题细节。

### 7.4 剩余阻塞项清单

1. **白 T `top-002` 下摆/腋下黑边**：源于 `preset-M.glb` 烘焙深色底衣高于 `top-002` 下摆约 `3 cm`，需无衣素体人台或重采白 T 根治。
2. **单穿 `top-003 + bottom-003` 腹部高腰带露出**及参数化网格表面原生低频褶皱感。
3. **18 例新增正常候选的离线 8 视角光栅审计**（本轮未完成，待后续按需批跑）。
4. **远端 Linux CI、Android 真机验证、正式签名 Release APK**（未执行，需独立证据）。
5. **PR #80/#82 团队协同集成**（等待 Codex 统一审查及负责人确认远端推送）。
