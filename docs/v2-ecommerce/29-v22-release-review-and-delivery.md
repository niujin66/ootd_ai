# 衣序 OOTD AI V2.2 封版评审与最终交付报告（T24–T30）

- **交付日期**：2026-12-25
- **候选分支**：`feat/v2.2-integration-acceptance`（基于 `feat/v2.2-layered-occlusion-and-fix @ 5c6de92`，共 5 个小步本地提交）
- **远端状态**：**未推送（`git push`）、未合并 `main`、未触碰生产数据库、未覆盖 `shared-models/fullbody-2dgs-v5-ecommerce-8sku/`**
- **任务追踪表**：[`V22_INTEGRATION_TRACKER.md`](V22_INTEGRATION_TRACKER.md)

---

## 一、阻塞发布项摘要（放于报告最前，供队长评审）

### 1.1 受外部硬件 / 凭据 / 真人数据阻塞（`BLOCKED`）
1. **Android 真机验收与 10 分钟压测（T25 / T22 真机部分）**：本机 `adb devices` 为空，无法执行真机 Filament 实显、20 次连续切换、10 分钟 FPS 与峰值 PSS 采样及录屏。已完成 Debug APK 构建、JVM 单测与交接手册（见第 6 节）。
2. **Release 签名 APK 与 `apksigner` 验证（T23 签名部分）**：仓内及本机均无授权 `release.jks` / `keystore.properties`；已生成可复验 Debug 测试包并留存摘要，**禁止用 Debug 包替代正式发布包**。
3. **线上真实大模型评测（T20 线上部分）**：环境未配置 `OOTD_AI_API_KEY` / `GEMINI_API_KEY` / `OPENAI_API_KEY` / `DEEPSEEK_API_KEY`。已完成 Mock 规则回归及无 Key 诚实 `503` 降级单测，**未将 Mock 记为线上通过**。
4. **商家访谈与 30–50 人用户交叉实验（T26 / T27）**：尚无授权真实访谈与受试者作答；已核验模板与零依赖统计脚本可用（严禁虚构数据或以离线指标宣称降低退货率）。

### 1.2 软件已发现并保留披露的工程限制（建议下一迭代收口）
1. **冷启动几何适配 P95 偏高（T22）**：隔离服务端 `cold_p95 = 1715.72 ms`（超参考线 `1500 ms`），瓶颈为高面数 `top-003.glb`（40,054 面）与 `outer-002.glb`（34,776 面）；热缓存命中 P95 为 **`47.99 ms`**（远优于 `1000 ms` 目标）。
2. **候选资产 `v22-asset-fixes` 局部权衡（T14 / T16）**：在 288 组对比中全局平均指标正向改善（`none 105→113`, `mean_ext_io 9.45%→9.08%`），但分款式呈现明显分化：`outer-002` 组合显著改善（18 组 `warning→none`），而 `top-003 + outer-001` 有 10 组 `none→warning` 退化（垂直压缩改变了肩胸截面与固定锚点对齐）。**因此保持独立可撤回候选状态，未合并入默认 8-SKU 目录**；建议仅独立推进 `outer-002` 领高修整，另行保持躯干锚点重修 `top-003`。
3. **Web 端两处轻微 UX 瑕疵（T12 / T18）**：
   - 「商家上新」Tab 默认店铺 ID 为 `shop-atelier-demo`（无多店下拉选择器），需手动修改「店铺 ID」并保存后查看 `merchant-csu-atelier` / `merchant-urban-craft`；
   - `961×917` 窄视口下，`?share=` 只读分享页顶部居中横幅与左侧 `LOOK` 胶囊右半段存在轻微水平重叠（不再遮挡 3D 人台发梢）。
4. **远端 GitHub Actions CI（T21）**：`.github/workflows/ci.yml` 已补齐 V2.2 专项 CPU 测试与 LFS/依赖说明，因未获授权推送分支，**尚未触发远端 Runner，不宣称远端 CI 全绿**。

### 1.3 已彻底修复并完成真实闭环验证项（`DONE`）
- **T01–T05**：修复 `server/app.py` 与 `garment_fit_service.py`（`cache-v2.2`、透传服务端权威 `inner_size_chart`、fail-closed 缓存归属、下架/改码 422 拒绝），修复 `reconcile_v22_offline_and_api.py`（兼容 `cached`、双 SHA 独立比对、`--strict`）；12 组隔离 HTTP 与离线实现 **12/12 冷热缓存与声明/下载/离线 GLB SHA 全一致**（修前红灯 `2/5 match, exit=1` → 修后 `12/12 match, exit=0`）。
- **T06–T10, T11, T17, T18, T19**：完成 Web 与 Android 双快照原子提交与三按钮冲突回滚状态机；修补分享撤销 `owner_principal_id` RBAC、私有键清洗、商品下架提示及 `/v1/merchant/overview` 店铺作用域隔离；修复 Web 警告态按钮未隐藏（`.v2-conflict-actions[hidden]`）与 `?share=` 页并发触发默认 `/tryon` 竞态；通过真实本地 FastAPI + 浏览器 WebGL E2E 复验。
- **T13–T16**：量化定位 `top-003`/`outer-002` 异常领高与 `bottom-001/002` 露踝设计确认项；输出独立可撤回候选包（`export_glb_guard.py` 2/2 clean，Git LFS 托管）；验证默认警示阈值应保持 **`2.5%`**；正常组 8 视角离线光栅覆盖从 `18/105` 补抽至 **`30/105`**（剩余 75 组 ID 已留档）。

---

## 二、证据类别严格区分

| 证据类别 | 覆盖范围 | 当前状态 | 所在路径 / 依据 |
| --- | --- | --- | --- |
| **软件单测与构建** | 服务端 `199/199`（1 skipped）、几何/V2.2 CPU `25/25`、Web `tsc`+`vite build`、Android Debug & JVM 单测 | **通过** | 本文第 5 节与 `outputs/v22-integration/t23-build/apk_summary.json` |
| **隔离 HTTP 契约** | 12 组固定用例冷/热缓存、双 SHA 核验、严格负例 | **12/12 MATCH** | `outputs/v22-integration/t05-after-fix/reconcile_compare.md` |
| **离线几何与 8 视角光栅** | 288 组原 vs 候选几何、96/24 候选基准、9 组关键对比图、30/105 正常组光栅、阈值对照 | **已完成（非 PBR 真机渲染）** | `outputs/v22-integration/t15-t16/t15_t16_summary.md` |
| **真实 WebGL 浏览器 E2E** | 01/02/取消/L 码恢复/06 警告/07→08 拦截/乱序/AB 对比无破图/商家两店/只读分享复验 | **已通过（14 张截图）** | `outputs/v22-integration/web-e2e/` |
| **Android 真机实拍与压测** | Filament 实显、20 次切换、10 分钟 FPS/PSS、录屏 | **`BLOCKED`（无设备）** | 见第 6 节交接手册 |
| **商家访谈与用户实验** | 2–3 家商家访谈、4 人试运行、30–50 人交叉实验 | **`BLOCKED`（无真人数据）** | 见第 7 节就绪清单 |

---

## 三、12 组固定用例逐行验收对照表（原 8-SKU 基线）

> **说明**：HTTP 列来自真实隔离 FastAPI 服务（`outputs/v22-integration/t05-after-fix/`）；Web 列来自 `127.0.0.1:18082` + `127.0.0.1:5174` 浏览器 E2E 实测抽检与状态机核验；Android 真机实测均待设备连接后按第 6 节补测。

| 用例 | 体型与组合 | 离线预期（分级/动作） | HTTP 首次/重复结果 | GLB SHA 一致（声明=下载=离线） | Web 实测行为 | Android 状态（单测/真机） | 试穿计数规则 | 证据 / 备注 |
| :---: | --- | --- | :---: | :---: | --- | :---: | --- | --- |
| 01 | M: `top-002(M)+outer-001(M)` | `none` / `render` | MATCH（冷未命中/热命中） | 一致 (`2f791436ec3c8a14`) | 正常渲染、无冲突条 | 单测通过 / 真机 `BLOCKED` | 渲染确认后 +1 | `step_16_shot_1_01_normal.png` |
| 02 | M: `top-002(XL)+outer-001(M)` | `incompatible` / `keep_previous_and_prompt` | MATCH（修前 `warning` → 修后 `incompatible`） | 一致 (`a059fda27849192c`) | 弹红条三按钮、保留 01；取消回 M；换 L 码恢复成功 | 单测通过 / 真机 `BLOCKED` | 拦截/取消均不增 | `step_18_shot_1_02_conflict_block.png`, `step_24` |
| 03 | L: `top-002(L)+outer-001(L)` | `none` / `render` | MATCH（冷未命中/热命中） | 一致 (`086bf8e5261d2c8c`) | 契约一致（状态机覆盖） | 单测通过 / 真机 `BLOCKED` | 渲染确认后 +1 | `t05-after-fix` |
| 04 | L: `top-002(XL)+outer-001(L)` | `warning` / `render_with_warning` | MATCH（冷未命中/热命中） | 一致 (`aeb0e71474c0e2fa`) | 契约一致（状态机覆盖） | 单测通过 / 真机 `BLOCKED` | 警告放行后 +1 | `t05-after-fix` |
| 05 | L: `top-001(L)+outer-001(L)` | `none` / `render` | MATCH（冷未命中/热命中） | 一致 (`72c86724d21f047c`) | 契约一致（状态机覆盖） | 单测通过 / 真机 `BLOCKED` | 渲染确认后 +1 | `t05-after-fix` |
| 06 | L: `top-001(XL)+outer-001(L)` | `warning` / `render_with_warning` | MATCH（修前 `none` → 修后 `warning`） | 一致 (`395056c80c3d4e74`) | 弹黄条放行、三按钮已彻底隐藏（复验通过） | 单测通过 / 真机 `BLOCKED` | 警告放行后 +1 | `step_74_shot_1_retest_06_warning_btns_hidden.png` |
| 07 | M: `top-002(M)+outer-002(M)` | `none` / `render` | MATCH（冷未命中/热命中） | 一致 (`ff9b685df971d3ff`) | 正常渲染、无冲突条 | 单测通过 / 真机 `BLOCKED` | 渲染确认后 +1 | `web-e2e` |
| 08 | M: `top-002(XL)+outer-002(M)` | `incompatible` / `keep_previous_and_prompt` | MATCH（修前 `warning` → 修后 `incompatible`） | 一致 (`1b89626842ce792c`) | 弹红条三按钮、保留 07 | 单测通过 / 真机 `BLOCKED` | 拦截不增计数 | `step_32_shot_1_08_recheck_outer002_M_top002_XL.png` |
| 09 | S: `top-002(S)+outer-001(L)` | `none` / `render` | MATCH（冷未命中/热命中） | 一致 (`c8ff417398a09109`) | 契约一致（状态机覆盖） | 单测通过 / 真机 `BLOCKED` | 渲染确认后 +1 | `t05-after-fix` |
| 10 | S: `top-002(M)+outer-001(L)` | `none` / `render` | MATCH（冷未命中/热命中） | 一致 (`a868423df5f56626`) | 契约一致（状态机覆盖） | 单测通过 / 真机 `BLOCKED` | 渲染确认后 +1 | `t05-after-fix` |
| 11 | L: `top-003(L)+outer-002(L)` | `warning` / `render_with_warning` | MATCH（冷未命中/热命中） | 一致 (`7b058e2239acaaff`) | 契约一致（另附原/候 8 视角对比） | 单测通过 / 真机 `BLOCKED` | 警告放行后 +1 | `t15_t16_summary.md` |
| 12 | L: `top-003(XL)+outer-002(L)` | `warning` / `render_with_warning` | MATCH（冷未命中/热命中） | 一致 (`21bca607f73a753f`) | 契约一致（另附原/候 8 视角对比） | 单测通过 / 真机 `BLOCKED` | 警告放行后 +1 | `t15_t16_summary.md` |

---

## 四、候选资产、阈值对照与性能基准（T13–T16、T22）

### 4.1 资产高度诊断与候选包（T13 / T14）
- 原资产包围盒核查（对比 `person-001.glb` `Y=[0.000, 1.683]`）：
  - `top-003.glb`：`Y=[0.740, 1.519]`（领顶高于 `top-002` `1.403m` 达 **11.6 cm**，易遮嘴/挤压下巴）；候选版压至 `1.425m`（`mean_disp=11.19mm`），并微收内袖弯与下摆。
  - `outer-002.glb`：`Y=[0.612, 1.560]`（立领高于 `outer-001` `1.427m` 达 **13.3 cm**）；候选版压至 `1.470m`（`mean_disp=8.71mm`）。
  - `bottom-001.glb`（`Y_min=0.068m`）、`bottom-002.glb`（`Y_min=0.071m`）：距地面约 6.8/7.1 cm，与九分露踝版型一致，**未盲目拉长**，列为待 A 岗/产品确认项。
- 候选包路径：`shared-models/candidates/v22-asset-fixes/`（Git LFS 托管，`export_glb_guard.py` `2/2 clean`，回退只需删除该目录）。

### 4.2 288 组与 96/24 基准对比（T16）
| 评估项 | 原资产 (`8sku`) | 候选资产 (`v22-asset-fixes`) | 说明 |
| --- | --- | --- | --- |
| 288 组 `none / warning / incompatible` | `105 / 101 / 82` | `113 / 94 / 81` | 共 29 组变化：`warning→none: 18`, `none→warning: 10`, `incompatible→warning: 1` |
| 288 组 `mean extIO / extOI / OBody` | `9.45% / 7.44% / 0.18%` | `9.08% / 7.16% / 0.14%` | 全局均改善，但 `top-003+outer-001` 局部退化 |
| 96 单件平均外表面穿模率 | `0.88%` | `0.86%` | `max_report_vs_reparse_diff_pct = 0.0%`, `seam_exceed_total = 0` |
| 24 推荐尺码平均外表面穿模率 | `0.36%` | `0.35%` | `low = 0`, `max = 2.36%`, `non_finite_total = 0` |
| 正常组 8 视角光栅去重覆盖 | `18 / 105` | **`30 / 105`**（原资产补抽 12 组） | 剩余 75 组未测正常组清单见 `outputs/v22-integration/t15-t16/t15_t16_summary.json` |

### 4.3 `extIO` 警示阈值对照（T15，原资产 288 组，验证/留出 50/50 切分）
| 阈值 | 全集正常误升警示 | 全集误升率 | 验证集误升率 | 留出集误升率 | 冲突漏报数 |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **`2.5%`（推荐维持）** | `0/105` | `0.0%` | `0.0%` | `0.0%` | `0/82` |
| `1.8%` | `32/105` | `30.5%` | `33.3%` | `28.6%` | `0/82` |
| `1.5%` | `40/105` | `38.1%` | `42.9%` | `34.9%` | `0/82` |

### 4.4 服务端性能基准（T22，`outputs/v22-integration/t22-perf/perf_summary.md`）
- **未缓存几何适配（全部 22 次冷请求）**：P50 `623.87 ms`，**P95 `1715.72 ms`**，Max `1941.97 ms`（超出 `1500 ms` 参考目标；高面数 `top-003`/`outer-002` 单次达 `1182–1942 ms`，而 `outer-001` 仅 `412–747 ms`）。
- **热缓存命中（24 次）**：P50 `33.58 ms`，**P95 `47.99 ms`**，Max `51.77 ms`（远优于 `1000 ms` 目标）。
- **本机 loopback 下载 / trimesh 重解析**：下载 P95 `34.44 ms`；CPU 重解析 P95 `8.58 ms`。

---

## 五、构建、测试、隐私扫描与 PR 草稿（T21 / T23 / T24）

### 5.1 本分支实跑构建与测试结果
- `server/tests`：`199 tests OK (skipped=1)`（`SERVER_EXIT=0`）
- `reconstruction` V2.2 CPU 套件（`test_garment_adaptation.py`, `test_mesh_weld.py`, `test_v22_layered_occlusion.py`, `test_v22_reconciliation.py`）：`25 tests OK`（`RECON_EXIT=0`）
- `web`：`npx tsc --noEmit && npm run build`（`TSC_EXIT=0 BUILD_EXIT=0`, `781ms`）
- `android`：`:app:assembleDebug :app:testDebugUnitTest --no-daemon`（`GRADLE_EXIT=0`, `BUILD SUCCESSFUL in 49s`）
  - **Debug ABI 分包摘要**（`outputs/v22-integration/t23-build/apk_summary.json`，**非正式签名 Release**）：
    - `app-arm64-v8a-debug.apk`：`64.88 MiB`，SHA-256 `525ab606f8a60b780bc960b1830a11479f9be77a8c80e0e445ff841dade5ae29`
    - `app-x86_64-debug.apk`：`66.60 MiB`，SHA-256 `348c75428c74201ac8123665c87f7b20d5e92149e29dd863d4ef55d75608f2ec`
- **静态隐私与密钥扫描（T24）**：扫描 `5c6de92..HEAD` 共 26 个变更非二进制文件，`SCAN_HITS=0`（无个人绝对路径、API Key、私钥、`.jks`）；原 8-SKU 目录 `git diff` 为空。

### 5.2 推荐合并顺序、提交列表与 PR 草稿
- **推荐合并顺序**：`2d664df` → `6238e66` → `8f14173` → `2f89aa9` → C5（本报告与 CI/README 提交）。
- **PR 标题草稿**：`feat(v2.2): close layered occlusion contract, add dual-end rollback, RBAC fixes, and candidate asset evaluation`
- **PR 说明草稿要点**：
  1. 修复服务端叠穿契约（`inner_size_chart` 透传 + `cache-v2.2` + fail-closed）达成 12/12 冷热与双 SHA 对齐；
  2. 接入 Web/Android 双快照原子提交、三按钮冲突拦截与渲染确认后试穿计次；
  3. 补齐公开分享撤销 `owner_principal_id` RBAC、私有键清洗、下架提示与 `/v1/merchant/overview` 作用域校验；
  4. 新增独立可撤回候选资产 `v22-asset-fixes`（不覆盖原 8-SKU）、阈值对照（保持 `2.5%`）及正常组补抽（`30/105`）；
  5. 明示阻塞项：Android 真机压测、Release 签名、线上真实 LLM 评测、商家访谈与用户实验。
- **回退步骤**：
  - 服务端/双端代码回退：在 `main` 之外直接 `git revert <commit>`（或切回基线 `5c6de92`），无需改写历史；
  - 候选资产回退：删除 `shared-models/candidates/v22-asset-fixes/` 即可（默认目录未受影响）。

---

## 六、T25 Android 真机交接操作手册（待 B 岗执行，`BLOCKED`）

1. **连接检查与安装**：
   ```powershell
   adb devices -l
   # 若已授权签名环境，请先用 apksigner 校验 Release 包；仅调试时安装 Debug 包：
   adb install -r <path-to-app-arm64-v8a-debug.apk>
   ```
2. **12 组必测点击路径**：依次连接本机/测试服（使用隔离库），逐条点击 01–12 组，重点录屏：① `01 → 02 → 取消 → 01`（确认 3D 未穿模、试穿计数未增）；② `02 → 换外套 L 码重试`；③ `06` 黄色警告放行（无三按钮）；④ `07 → 08` 拦截保留 `07`；⑤ 快速连点 `S→M→L→XL→M`；⑥ 断网/人台切换失败回滚。
3. **20 次切换与 10 分钟 FPS/PSS 采样**：
   ```powershell
   adb shell dumpsys meminfo com.ootd.ai > outputs/v22-android-mem-start.txt
   adb shell dumpsys gfxinfo com.ootd.ai reset
   # 持续切换与 360° 旋转 10 分钟后：
   adb shell dumpsys gfxinfo com.ootd.ai > outputs/v22-android-gfx-end.txt
   adb shell dumpsys meminfo com.ootd.ai > outputs/v22-android-mem-end.txt
   ```
4. **脱敏日志导出（切勿粘贴令牌或个人数据）**：
   ```powershell
   adb logcat -d -v time com.ootd.ai:V AndroidRuntime:E Filament:W *:S > outputs/v22-android-logcat.txt
   ```

---

## 七、T26 / T27 商家访谈与用户实验就绪清单（`BLOCKED`）

- **T26 商家访谈（A/C 岗，2–3 家）**：复用 [`interviews/merchant-interview-kit.md`](interviews/merchant-interview-kit.md)，按“拍摄 / 计算 / 人工修复 / 总耗时”分项记录真实成本；**未获授权不外联、严禁代填**。
- **T27 用户交叉实验（队长组织，4 人试运行 + 30–50 人正式）**：复用 [`user-study/crossover-study-protocol-and-survey.md`](user-study/crossover-study-protocol-and-survey.md) 与空白表 [`responses-template.csv`](user-study/responses-template.csv)；复制为 `responses-real.csv` 后执行零依赖统计分析：
  ```powershell
  .\server\.venv\Scripts\python.exe docs/v2-ecommerce/user-study/analyze_user_study.py --input docs/v2-ecommerce/user-study/responses-real.csv
  ```
  无实体试穿对照前，不得宣称“选码准确率提升”或“退货率下降”。

---

## 八、T28 150 秒连贯演示脚本与技术边界说明

| 时间段 | 画面操作 | 讲解要点 |
| --- | --- | --- |
| 0–25 s | Web 商家上新工作台（`merchant-csu-atelier` / `merchant-urban-craft`） | 一次 3D 建档、两店 8 件 SKU 与尺码表、累计试穿看板 |
| 25–45 s | Android/Web 商城发现与检索 | 消费者免扫描逛店，按分类/风格浏览跨店商品 |
| 45–75 s | 切换 S/M/L 标准人台与 `top-001` M→XL（或展示同机位 A/B） | 网格真实变形（宽 `+6.29cm` / 高 `+5.41cm`）、顶点摘要变化可追溯 |
| 75–110 s | 演示 `01 → 02` 冲突拦截 → 取消回滚 → 换外套 L 码恢复 | 物理尺寸 + 导后 GLB 双向残留判定，拦截时保留上一整套且不误计试穿 |
| 110–135 s | 展示尺码松紧余量说明与受约束 AI 推荐（明确标注 Mock/规则模式） | 基于实测五围与版型余量给出可解释建议，严禁幻觉商品 ID |
| 135–150 s | 生成只读公开分享 `?share=<id>` 并在无痕/新标签页旋转预览 | 自动切换公共标准人台、隐藏私有人体/体测/侧栏编辑区 |

**技术边界声明（演示时必述）**：当前标准人台为 `preset-standin` 近似几何体；服装自适应为基于解剖区域的纯几何变形与阻尼碰撞修正，**非有限元/实时物理布料仿真**；商业价值指标（降退货、提转化）须待真实实验验证。
