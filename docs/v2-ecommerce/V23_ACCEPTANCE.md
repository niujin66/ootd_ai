# 衣序 OOTD AI V2.3 视觉质量与发布验收报告

- **分支**：`feat/v2.3-visual-quality`（基于 `origin/main @ 856ac12`；**未推送、未合并 `main`**）
- **原 8-SKU 资产包**：`shared-models/fullbody-2dgs-v5-ecommerce-8sku/`（**零改动**，`git diff --name-only origin/main -- shared-models/fullbody-2dgs-v5-ecommerce-8sku` 为空）
- **独立可撤回候选目录**：`shared-models/candidates/v23-visual-fixes/`（仅含修复后的 `outer-002.glb` 及 `manifest.json`，未混入 `top-003`）
- **验收日期**：2026-12-25

---

## 1. 独立验收结论

| 评估维度 | 结论 | 依据与前提 |
| --- | :---: | --- |
| **能否进行内部演示** | **有条件通过** | 须启用 `--candidate-overlay-dir shared-models/candidates/v23-visual-fixes` 并避免在公开演示中直接展示 `top-003` 高领叠加及未适配的公开分享页 `top-002 + preset-m` 组合。07 号（`outer-002`）已从严重遮脸（100.0%）修复至完全露脸（0.0%），06 号 `bottom-002` 腿部白斑已大幅缓解，斜向强条纹已明显柔化，冷启动 P95 已降至 `569.60 ms`（候选包 `533.60 ms`）。 |
| **能否正式发布** | **不通过** | 存在明确未解决视觉缺陷与外部验收阻塞：① 公开分享页 `/v1/share/{sid}` 直接叠加未适配 `top-002.glb` 与烘焙黑 T 的 `preset-m` 造成胸部穿插；② `top-003` 内搭衬衫领口本身包覆下巴/唇下；③ `bottom-003` 在小腿段仍有 `8.83%–10.93%` 人台外露（`bottom-001/002` 残余 `3.70%–5.94%`）；④ 远端 GitHub Actions CI（含 `open3d`/`PIL` CPU 套件）、Android 真机实显与 Release 签名、线上真实 AI 评测、真人试穿/商家访谈均为待完成/阻塞项。 |

---

## 2. 本轮本地提交清单（未推送）

| 提交 | 阶段 | 内容摘要 |
| --- | :---: | --- |
| `eae31e9` | A1 | 修复 `.github/workflows/ci.yml` 的 `lfs: true` 并接入 `server/tools/check_glb_lfs_assets.py`（19 个 GLB 预检）；前置 `reconcile_v22_offline_and_api.py` 参数校验；修复鉴权环境变量误用（`OOTD_AUTH_TOKEN` / `OOTD_AI_MODE`），实测 `401/401/200`；新增 `test_v23_lfs_and_auth_preflight.py` |
| `e39eb70` | A2 | 新增 `build_v23_outer002_candidate.py` 生成独立候选 `outer-002.glb`（`Y_max 1.560 → 1.418m`）；新增 `face_occlusion_eval.py` 与 2 项单测；`web/src/viewer.ts` 软化阴影并将 `normalScale` 限幅至 `<=0.22`；归档 12 张同机位 WebGL 修复前后截图 |
| `504e012` | B2 | 新增 RBAC `GET /v1/merchants` 与商家工作台授权店铺下拉 `#merchantShopSelect`；修复 `961×917` 只读分享页横幅重叠；将 `#v2AdaptDetail` 技术参数折叠进 `<details>`；完成 12 组原/候 HTTP 与 12 组稳定 WebGL 回归 |
| `d54e2b1` | B1 | `collision.py` / `pipeline.py` 新增 `resolve_bottom_body_protrusion`（按左右腿局部中轴水平径向外推，避免信任单面扫描裤装绕序法线）；完成 8-SKU 审计、原/候 `96/24/288` 回归与 `105/105` 原版正常组 + 14 组候选新增正常组 8 视角离线光栅 |
| `ba90647` | 第三阶段 | 单次 `adapt_garment_glb` 调用内复用 `body_tree` / `inner_tree`（零跨请求预热作弊），`cKDTree.query` 开启 `workers=-1`，向量化 `measure_seam_continuity`（对比旧实现 `EXACT MATCH`） |
| *本提交* | 收尾 | 将 `reconstruction/tests/test_v23_face_occlusion.py` 接入 `.github/workflows/ci.yml`，新增本验收报告 `docs/v2-ecommerce/V23_ACCEPTANCE.md` |

---

## 3. 分阶段验收结果与证据

### 3.1 A1：Git LFS / 预检 / 鉴权修复
- **GLB 预检**：`python server/tools/check_glb_lfs_assets.py` -> `[GLB-PREFLIGHT-OK] checked=19 errors=0`（覆盖 `8sku`、`body-presets`、`v5-final`）。
- **鉴权真实 Bug 修复**：旧脚本错误设置 `OOTD_API_TOKEN` / `OOTD_LLM_MODE`，而 `server/app.py` 实际读取 `OOTD_AUTH_TOKEN` / `OOTD_AI_MODE`，导致此前匿名请求放行。修复后隔离 HTTP 冒烟与 12 组核验均实测 `{'missing_token': 401, 'invalid_token': 401, 'valid_token': 200}`。
- **证据目录**：`outputs/v23-acceptance/stage1-a1-http-smoke/`。
- **外部待复验**：由于本轮不推送分支，远端 GitHub Actions CI（`lfs: true` 修复效果）需在获批推送后在远端核实。

### 3.2 A2：`outer-002` 遮脸修复与斜纹柔化
- **候选资产**：`shared-models/candidates/v23-visual-fixes/outer-002.glb`（`Y_max 1.560 → 1.418 m`，`collar Z_max → 0.090 m`，`y <= 1.34 m` 最大位移 `0.0000 mm`，`export_glb_guard.py` `1/1 clean`）。
- **定量面部遮挡检测（`face_occlusion_eval.py`）**：
  - 原版 `outer-002`（07 号）：`FAIL`，`max_frontal_region_occlusion = 100.0%`
  - 对照 `outer-001`（01 号）：`PASS`，`max_frontal_region_occlusion = 0.0%`
  - V2.3 候选 `outer-002`（S/M/L）：全部 `PASS`，`max_frontal_region_occlusion = 0.0%`
  - 叠加抽检 `top-001/002/003`（M/L）× `preset-m/preset-l`（共 12 组）：**`outer-002` 本身 12/12 `PASS (0.0%)`**（汇总见 `outputs/v23-acceptance/stage2-regression/face_occ_combo_check.json`）；**但人工目检叠图确认 `top-003` 内搭衬衫领口本身包覆下巴/唇下**（非 `outer-002` 所致）。
- **斜向条纹根因与缓解**：排查确认主因并非 Shadow Acne，而是 `web/src/viewer.ts` 原先将法线贴图强度强制放大为 `1.05`；现已限幅至 `<=0.22` 并软化阴影（`normalBias=0.025`，`receiveShadow=false`）。修复后高反差条纹大幅柔化，剩余轻度斜纹为 `grey_twill_base` 等原始纹理自带。
- **WebGL 同机位对比证据**：`outputs/v23-acceptance/stage1-outer002/web/`（含修前 `step_34_shot_1_orig_07_M_front.png` 与修后 `step_86_shot_1_v23_07_M_front_smooth.png`、`step_90_shot_1_v23_07_M_upper_smooth_settled.png`）。

### 3.3 B1：8-SKU 审计、裤装白斑缓解与 96/24/288 + 105/105 回归
- **06 号 `bottom-002` 白斑根因**：旧单向 `garment→body` 仅报 `0.34%`，反向检测发现 `preset-l bottom-002(L)` 有 **`12.59%`（1,885 顶点）人台白裤穿出高达 `29.6 mm`**。改为左右腿局部中轴水平径向外推（`resolve_bottom_body_protrusion`）后（`outputs/v23-acceptance/stage2-audit/8sku_audit.md`）：
  - `preset-s bottom-002(S)`：`10.38% → 4.44% (675)`
  - `preset-m bottom-002(M)`：`11.43% → 3.70% (552)`
  - `preset-l bottom-002(L)`：`12.59% → 5.16% (773)`
  - `preset-l bottom-001(L)`：`14.54% → 5.94% (894)`
  - `bottom-003` 小腿段仍有 `8.83%–10.93%`（`1,928–2,522` 顶点）人台外露，待后续专项修补。
- **8-SKU 拓扑实测**：`top-002` 95 条非流形边，`bottom-001/002` 约 `1,967/1,974` 条边界边（开放单面壳）及 `16/22` 个退化面，`bottom-003` 水密。
- **96 / 24 几何适配矩阵（`reparse_glb=True`）**：
  - 原版 96 组：外向表面穿模均值 `0.89%`，报告与重解析最大差异 `0.0%`，接缝误差 `>0.5mm` 组数 `0`。
  - V2.3 候选 96 组：外向表面穿模均值 `0.88%`，报告与重解析最大差异 `0.0%`，接缝误差 `>0.5mm` 组数 `0`；推荐码 24 组均值均为 `0.42%`（最大 `2.36%`）。
- **288 组叠穿总体与按外套分列对比**：

| 版本 / 外套 | 总数 | none | warning | incompatible | mean extIO | mean extOI | mean OBody |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 原版（全部） | 288 | 105 | 101 | 82 | 9.45% | 7.44% | 0.18% |
| V2.3 候选（全部，仅 `outer-002`） | 288 | 118 | 88 | 82 | 9.52% | 7.83% | 0.14% |
| 原版 `outer-001` | 144 | 67 | 31 | 46 | 13.56% | 10.46% | 0.03% |
| V2.3 候选 `outer-001` | 144 | 67 | 31 | 46 | 13.56% | 10.46% | 0.03% |
| 原版 `outer-002` | 144 | 38 | 70 | 36 | 5.33% | 4.43% | 0.32% |
| V2.3 候选 `outer-002` | 144 | 51 | 57 | 36 | 5.48% | 5.21% | 0.25% |

  - 等级变化共 15 组：`warning→none` 14 组，`none→warning` 1 组（`M179`: `preset-m top-003(S)+outer-002(L)`）。
- **正常组 8 视角离线光栅覆盖**：
  - 原版正常池 **105/105 全覆盖**（此前 30 组 + 本轮补齐 75 组，本轮 75 组 `mean_8view_saer = 0.96%`、`max_worst_view_saer = 6.24%`）。
  - V2.3 候选新增 14 组 `none` 全部复核完毕：`worst_inner_saer` 几乎全为 `0.0%`（最高仅 `0.02%`），侧视 `90°/270°` 的 `worst_body_saer`（`5.85%–8.56%`）集中于长袖侧袖口/手腕区域（启发式掩码未人工剔除）。
  - 说明：离线光栅仅作几何深度/ID 诊断，不等同于 WebGL/Filament PBR 真机视觉验收。
- **证据目录**：`outputs/v23-acceptance/stage2-regression/`（`b1_regression_summary.md`、`b1_regression_summary.json`、`normal_105_supplement.jsonl`、`cand_new_normal.jsonl`）。

### 3.4 B2：12 组 HTTP / 稳定 WebGL 回归与体验优化
- **功能改进**：新增 RBAC `GET /v1/merchants`（consumer 403、merchant 仅本店、admin/单令牌返回全部）与 `#merchantShopSelect`；修复 `961×917` 分享页顶部横幅与左下 `LOOK` 胶囊重叠；`#v2AdaptDetail` 默认展示通俗中文摘要，技术字段收进折叠 `<details>`。
- **12 组隔离 HTTP 严格核验**：
  - 原版（`outputs/v23-acceptance/stage2-http-orig/reconcile_compare.md`）：`401/401/200`，**12/12 `MATCH`**（冷热 SHA 100% 一致）。
  - V2.3 候选（`outputs/v23-acceptance/stage2-http-cand/reconcile_compare.md`）：`401/401/200`，**12/12 等级/动作/冷热一致**；8 组 `outer-001` SHA 严格 `MATCH`，仅 07/08/11/12 四组 `outer-002` 因叠加候选资产出现预期 SHA 差异。
- **12 组真实浏览器稳定 WebGL 回归**：`outputs/v23-acceptance/stage2-web-12cases/`（均在 `#stageLoader` 消失后截图）：
  - 01–12 全部 12 组提示条分级与三按钮显隐与接口 100% 一致；`02`/`08` 拦截不增 `/tryon` 计数；「换外套 L 码重试」「移除冲突外套」均通过。
  - `step_32_shot_1_case_06.png` 确认 06 号稳定无遮罩、`bottom-002` 白斑大幅减少。
  - `step_61_shot_1_share_readonly_961x917.png` 确认横幅与 `LOOK` 胶囊零重叠、不遮发梢，**同时诚实暴露公开分享页未对 `preset-m` 适配 `top-002` 导致的胸部穿插缺陷**。

### 3.5 第三阶段：首次适配性能优化（零跨请求预热作弊）
在 `server/tools/bench_v22_perf.py` 同机同数据（12 组固定叠穿用例，隔离 SQLite + 临时目录）下实测：

| 指标项 | V2.2 优化前（原版） | V2.3 优化后（原版） | 降幅 | V2.3 候选包（仅 `outer-002`） | 目标 |
| --- | ---: | ---: | ---: | ---: | --- |
| 冷未缓存适配 P50（全部槽位, n=22） | `623.87 ms` | **`317.61 ms`** | -49.1% | `319.72 ms` | — |
| **冷未缓存适配 P95（全部槽位, n=22）** | `1715.72 ms` | **`569.60 ms`** | **-66.8%** | **`533.60 ms`** | `< 1500 ms`（通过） |
| 冷未缓存适配 Max（全部槽位） | `1941.97 ms` | **`572.51 ms`** | -70.5% | — | — |
| 冷未缓存外套 P95（n=12） | `1820.91 ms` | **`571.74 ms`** | -68.6% | — | 参考 |
| 热缓存命中 P50（全部槽位, n=24） | `33.58 ms` | `33.56 ms` | -0.1% | `32.72 ms` | — |
| **热缓存命中 P95（全部槽位, n=24）** | `47.99 ms` | **`37.89 ms`** | **-21.0%** | **`37.39 ms`** | `< 1000 ms`（通过） |
| 外套 GLB 本机下载 P95 | `34.44 ms` | `33.72 ms` | -2.1% | `31.18 ms` | loopback |
| trimesh 重解析 P95 | `8.58 ms` | `7.35 ms` | -14.3% | `7.13 ms` | — |

- 证据目录：`outputs/v23-acceptance/stage3-perf/`、`outputs/v23-acceptance/stage3-perf-cand/`。

### 3.6 Android Debug 构建与单元测试
- **真机验收状态**：`BLOCKED`（`adb devices` 为空，未连接 Android 真机）。可复跑命令：连接设备开启 USB 调试后执行 `adb install -r <apk>` 并按 20 次换装、10 分钟 FPS/PSS、断网冷启动流程采集日志。
- **构建与单测**（通过纯 ASCII 临时镜像 `C:\ootd_android_v23_build` 执行，结束后已清理；无授权签名密钥，**仅交付 Debug 摘要**）：
  - 命令：`.\gradlew.bat :app:assembleDebug :app:testDebugUnitTest --no-daemon` -> `BUILD SUCCESSFUL in 57s`
  - JUnit：26 个测试类，**`135 tests, 0 failures, 0 errors, 10 skipped`**（`outputs/v23-acceptance/stage3-android/junit_summary.json`）
  - Debug APK（`outputs/v23-acceptance/stage3-android/apk_summary.json`）：
    - `app-arm64-v8a-debug.apk`：`68,032,458` 字节（`64.88 MiB`），SHA-256 `525ab606f8a60b780bc960b1830a11479f9be77a8c80e0e445ff841dade5ae29`
    - `app-x86_64-debug.apk`：`69,834,773` 字节（`66.60 MiB`），SHA-256 `348c75428c74201ac8123665c87f7b20d5e92149e29dd863d4ef55d75608f2ec`

---

## 4. 全量复验汇总

| 检查项 | 命令 / 范围 | 实测结果 |
| --- | --- | --- |
| GLB LFS 二进制预检 | `server/tools/check_glb_lfs_assets.py` | **19/19 通过**（`errors=0`） |
| Server 全量单测 | `unittest discover -s server/tests -v` | **202/202 通过**（`skipped=1`：`test_symlink_escape_rejected`，Windows 权限限制） |
| Reconstruction CPU 单测（本地 `server/.venv`） | `test_mesh_weld`、`test_garment_adaptation`、`test_v22_layered_occlusion`、`test_v22_reconciliation`、`test_v23_face_occlusion` | **27/27 通过**（注：`test_pr66_garment_pipeline`、`test_head_body_harmonization`、`test_layered_outfit_math` 因本地各环境未装 `open3d`/`PIL` 待远端 Linux CI 复验） |
| Web 类型检查与构建 | `npx tsc --noEmit && npm run build` | **0 错误，构建耗时 `804 ms`** |
| Android Debug + JUnit | `:app:assembleDebug :app:testDebugUnitTest --no-daemon` | **135/135 通过**（0 失败 / 0 错误 / 10 跳过） |
| 原 8-SKU 完整性 | `git diff --name-only origin/main -- shared-models/fullbody-2dgs-v5-ecommerce-8sku` | **空（零改动）** |
| Diff 密钥/隐私扫描 | `git diff origin/main..HEAD` 正则扫描 | **NO_SECRET_HITS** |

---

## 5. 候选资产启用与一键回退

- **启用 V2.3 候选 `outer-002`（内部演示推荐）**：
  - 隔离验证服务：`.\server\.venv\Scripts\python.exe server/tools/serve_v22_isolated.py --candidate-overlay-dir shared-models/candidates/v23-visual-fixes`
  - 隔离 12 组 HTTP 核验：`.\server\.venv\Scripts\python.exe -B server/tools/run_v22_http_acceptance.py --cases 12cases --candidate-overlay-dir shared-models/candidates/v23-visual-fixes --output-dir outputs/v231-acceptance/run01/candidate`
- **一键回退至原版 8-SKU**：
  - 移除 `--candidate-overlay-dir` 参数即可；原 `shared-models/fullbody-2dgs-v5-ecommerce-8sku/` 从未被修改。

---

## 6. 剩余问题与外部阻塞

1. **公开分享页 `top-002` 与 `preset-m` 躯干穿插（中/高）**：`/v1/share/{sid}` 当前直接加载未适配 `top-002.glb` 叠放于烘焙黑 T 的 `preset-m` 上，胸部区域明显穿插；建议后续在分享快照生成阶段绑定适配后 GLB 或使用中性无袖人台。
2. **`top-003` 内搭衬衫领口偏高（中）**：人工目检叠图确认 `top-003`（雾霾蓝牛津纺衬衫）自身领口高达 `1.519 m`，包覆下巴/唇下（11/12 号可见淡蓝遮挡）；本轮未混入 `top-003` 改动，建议后续单独重塑领口并扩大面部遮挡检测器覆盖 `inner_top`。
3. **`bottom-003` 小腿段人台外露 & 开放单面裤壳拓扑（中）**：`bottom-003` 小腿仍有 `8.83%–10.93%` 外露，`bottom-001/002` 仍有 `3.70%–5.94%` 残余，且两者为开放单面壳（约 1,970 条边界边）。
4. **残余轻度斜纹纹理（低）**：`normalScale` 限幅后高反差搓衣板纹路已消失，剩余轻度斜纹源于 `grey_twill_base` 等原始 512×512 材质贴图。
5. **外部阻塞 / 待复验**：
   - 远端 GitHub Actions CI（待获批推送分支后复验 `lfs: true` 及含 `open3d`/`PIL` 的 3 项 CPU 单测）；
   - Android 真机 20 次换装 / 10 分钟 FPS & PSS 压测与正式签名 Release APK（无真机连接、无授权 keystore）；
   - 线上真实大模型 54+20 评测（本轮全部为 mock/本地）；
   - 真实用户试穿满意度、建档工时与商家访谈数据（无实验数据前不得宣称降低退货率或提升转化率）。
