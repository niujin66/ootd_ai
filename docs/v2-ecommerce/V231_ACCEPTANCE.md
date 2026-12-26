# 衣序 OOTD AI V2.3.1 返工与复验验收报告

- **分支**：`feat/v2.3-visual-quality`（基于 `a486ff5`；**未推送、未合并 `main`、未部署**）
- **原始 8-SKU 资产包**：`shared-models/fullbody-2dgs-v5-ecommerce-8sku/`（**零改动**，`git diff --name-only origin/main -- shared-models/fullbody-2dgs-v5-ecommerce-8sku` 为空）
- **独立可撤回候选目录**：`shared-models/candidates/v23-visual-fixes/`（含 `outer-002.glb` 领口重塑+深灰材质校准+自身法线柔化、`top-003.glb` 领口重塑及 `manifest.json`）
- **本轮证据根目录**：`outputs/v231-acceptance/`（`run01/` 与最终 `run02/`）
- **验收日期**：2026-12-25

---

## 1. 独立验收结论

| 评估维度 | 结论 | 依据 |
| --- | :---: | --- |
| **Codex 返工项（P0 1–5）** | **全部完成并已复验** | 升级缓存失效（`garment-adapt-v2.3.1` / `cache-v2.3.1` + 跨版本内搭拒接）、候选包严格 HTTP 验收双跑 `exit=0`、`top-003` 遮脸修复与仅人台基准三维度检测、公开分享页独立公共人台适配（胸部严重穿插消除 + 撤销/无效全 404 + 无 `Authorization`）。 |
| **能否内部演示** | **有条件通过** | 须启用 `--candidate-overlay-dir shared-models/candidates/v23-visual-fixes`（顶栏显示 `已连云端 · v23-visual-fixes`），推荐展示 07 号、11/12 号正常/推荐码及公开分享页；需避开极端负余量 `Case 11 S`（内搭袖片穿出夹克）并说明 `top-003`/`bottom-003` 实拍原资产颜色与袖长局限。 |
| **能否正式发布** | **不通过** | 存在明确未解决的原始实拍资产与工程阻塞：① `top-003` 实拍网格袖长包住双手且颜色偏浅灰（非雾霾蓝），`bottom-003` 实拍网格呈浅灰斜纹（非深咖色）且裤脚边缘毛刺；② `Case 11 S` 负余量（`-9 cm / -2 cm`）可见内搭袖片刺出外套；③ 视口 `961×917 → 1440×900` 切换后相机未自动重框、原贴图自带斜纹噪声；④ 远端 CI、Android 真机实显、正式 Release 签名、线上真实 AI 评测及真人实验仍为待验/阻塞。 |

---

## 2. 本轮本地提交清单（基于 `a486ff5`，未推送）

| 提交 | 任务 | 摘要 |
| --- | :---: | --- |
| `e4b0679` | 1 | 升级 `ADAPTATION_ALGO_VERSION="garment-adapt-v2.3.1"` 与 `CACHE_SCHEMA_VERSION="cache-v2.3.1"`；`resolve_cached_adapted_glb` 拒绝过期跨版本内搭引用；新增 TDD 测试 `server/tests/test_v231_cache_upgrade_invalidation.py` |
| `446a2a3` | 2 | `reconcile_v22_offline_and_api.py` 增加 `--garments-dir`/`--catalog-spec`、8 文件 GLB 校验、`effective_assets.json` 与 `cross_version_asset_diff.{json,md}`，强化严格模式缺失摘要与损坏下载门禁；`run_v22_http_acceptance.py` 显式传参；补正 `V23_ACCEPTANCE.md` 命令示例；新增 `server/tests/test_v231_acceptance_tool.py` |
| `ac07146` | 4 | 公开分享改为针对公共标准人台（`preset-m` 优先）独立适配并按 `inner_top→bottom→outerwear` 交付，禁止静默退回未适配模型；前端透传 `garment_sizes` 与失败提示；新增 `server/tests/test_v231_public_share_adaptation.py` |
| `e99fcf5` | 3 | `face_occlusion_eval.py` 改为仅人台基准并分别记录内搭/外套/整套（像素并集去重）眼鼻口遮挡；新增 `build_v231_top003_candidate.py` 生成 `top-003.glb`（`Y_max 1.5186→1.3977m`，`y<=1.32m` 零位移）；扩充 `test_v23_face_occlusion.py` |
| `f800255` | 5A | `collision.py` 分高度切片（`0.06m`）径向外推并保留底端 `3cm` 露踝区；`audit_8sku_visual_and_mesh.py` 支持 `--output-dir` 与 5 分区统计；`outer-002.glb` 校准深灰 `baseColorFactor=[0.44,0.46,0.49,1.0]` 与自身 `normalTexture.scale=0.18`；`viewer.ts` 取消全局 `<=0.22` 法线压低；`/v1/health` 与 Web 顶栏透出资产版本标签 |
| *本提交* | 5B | 新增本修订验收报告 `docs/v2-ecommerce/V231_ACCEPTANCE.md` |

---

## 3. 五项返工实测结果与对比

### 3.1 任务 1：升级后命中旧缓存修复
- **复现与验证证据**：`outputs/v231-acceptance/run01/cache_upgrade_verify.json`（不依赖检出历史 commit，使用独立临时目录注入合法 `cache-v2.2` / `garment-adapt-v2.2` 缓存）。
- **结果（`preset-l bottom-002 L`）**：
  - 旧 `v2.2` 缓存键：`35e98ceb9ad2989201bb5058be97972698a2fce6`（**旧文件保留未删**）
  - 升级后首次请求：`cache_key = 637d9dfcc56ccf4888c6529506c21bbcc3713713`，**`cached = false`**，下载 SHA-256 = `033914185e116f190e905a409b566c2eb99db3010733aabd14d80119acc9c4bd`
  - 全新空目录重算：`cache_key = 637d9dfcc56ccf4888c6529506c21bbcc3713713`，**SHA-256 逐字节一致**
  - 升级后第二次请求：**`cached = true`**，SHA-256 一致
  - 跨版本 `inner_adaptation_key` 引用：抛出 `ValueError`（HTTP 返回 `422`）
  - 客户端核查：Android（`AdaptiveAssetCache.kt`）与 Web（`v2ConsumerBar.ts` / `viewer.ts`）均以服务端返回的 `cache_key`（含新版本）作为本地索引键。

### 3.2 任务 2：候选包验收工具与双跑严格验收退出码
- **run01 实测**：`original` 退出码 **`0`**（`12/12 MATCH`），`candidate` 退出码 **`0`**（`12/12 MATCH`），`auth_check = {'missing_token': 401, 'invalid_token': 401, 'valid_token': 200}`。
- **run02 最终实测（双候选 `outer-002.glb` + `top-003.glb`）**：
  - `outputs/v231-acceptance/run02/original`：**`RUN02_ORIG_EXIT=0`**，`12/12 MATCH`
  - `outputs/v231-acceptance/run02/candidate`：**`RUN02_CAND_EXIT=0`**，`12/12 MATCH`
  - 跨版本差异表 `outputs/v231-acceptance/run02/candidate/cross_version_asset_diff.md`：准确列出 `top-003.glb`（`595cec31374efd3b → c8764e810cac05e0`）与 `outer-002.glb`（`76f9fcacd1ee535f → d0368787c05236f7`）。
- **4 类严格负例验证**（`server/tests/test_v231_acceptance_tool.py`）：两端 SHA 不一致、缺失单侧摘要、下载文件损坏（`glb_magic_ok=False`）、遗漏用例均返回非零退出码。

### 3.3 任务 3：面部遮挡检测扩展与 `top-003` 四组消融
- **证据目录**：`outputs/v231-acceptance/run01/face-ablation/`（`ablation_results.json`、`top003_outer001_48combo.json` 与 6 视角叠图）。
- **四组消融实测（仅标准人台基准，眼/鼻/口并集去重）**：

| Case | 模式 | 状态 | 内搭遮挡 | 外套遮挡 | 整套并集 | 层间等级 | `extIO` / `extOI` |
| :---: | :---: | :---: | ---: | ---: | ---: | :---: | :---: |
| 01 | `orig` | `PASS` | `0.0%` | `0.0%` | `0.0%` | `none` | `1.41% / 0.25%` |
| 07 | `orig` | `FAIL` | `0.0%` | `100.0%` | `100.0%` | `none` | `1.12% / 1.07%` |
| 07 | `both_fixed` | **`PASS`** | **`0.0%`** | **`0.0%`** | **`0.0%`** | `none` | `1.14% / 1.21%` |
| 11 | `orig` | `FAIL` | **`100.0%`** | `100.0%` | `100.0%` | `warning` | `5.08% / 0.98%` |
| 11 | `outer_only` | `FAIL` | **`100.0%`** | `0.0%` | `100.0%` | `warning` | `3.29% / 1.54%` |
| 11 | `inner_only` | `FAIL` | `0.0%` | `100.0%` | `100.0%` | `warning` | `3.99% / 1.35%` |
| 11 | `both_fixed` | **`PASS`** | **`0.0%`** | **`0.0%`** | **`0.0%`** | **`warning`** | `3.96% / 1.48%` |
| 12 | `orig` | `FAIL` | `100.0%` | `100.0%` | `100.0%` | `warning` | `5.17% / 1.28%` |
| 12 | `both_fixed` | **`PASS`** | **`0.0%`** | **`0.0%`** | **`0.0%`** | **`warning`** | `3.78% / 1.30%` |
| M179 | `orig` | `FAIL` | `100.0%` | `100.0%` | `100.0%` | `none` | `1.90% / 2.13%` |
| M179 | `both_fixed` | **`PASS`** | **`0.0%`** | **`0.0%`** | **`0.0%`** | `none` | `1.09% / 0.76%` |

- **`top-003 + outer-001` 48 组叠穿根因说明**：
  - 变化统计：`incompatible->incompatible: 28`, `warning->warning: 9`, `none->warning: 8`, `warning->incompatible: 3`（共 11 组变化，不放宽阈值、不微缩躯干）。
  - 实测根因：`orig_top003` 因 `1.519 m` 超高领口把基于 `y_max` 的垂直锚点拉偏至 `y_shift_mm = 126.64 mm`；修复领口后 `cand_top003` 恢复至 `y_shift_mm = 116.56 mm`（与正常内搭 `top-002` 的 `116.98 mm` 仅差 `0.42 mm`），暴露了此前被异常锚点掩盖的真实躯干贴合告警。
- **`export_glb_guard.py check`**：`outer-002.glb`、`top-003.glb` **2/2 clean**。

### 3.4 任务 4：公开分享页独立公共适配与未登录验证
- **后端行为**：对 `merchant_products` 商品按 `inner_top→bottom→outerwear` 针对公共 `preset-m` 调用 `adapt_and_cache(..., owner_scope="public_share")`，隔离私人缓存/五围/扫描体；下架返回 `404`、适配失败返回 `409` 且**绝不静默返回未适配原模型**。
- **未登录无凭据真浏览器验证（`token=""`）**：
  - 网络层核实 `/v1/share/{sid}`、`/body`、`/assets/*` **零 `Authorization` 头**；
  - `SHARE_1`（`top-002 M + bottom-001 M`）在 `961×917`（`step_16_shot_1_share1_961x917_front.png`、`side`、`back`）下**胸部严重黑 T 穿插已彻底消除**，顶部横幅与左下 `LOOK` 胶囊零重叠（仅下摆/袖口极细深色边点）；
  - `SHARE_2`（含深灰 `outer-002`）`step_26_shot_1_share2_1440x900_front.png` 完全露脸、无穿插；
  - 撤销与无效链接实测：`/v1/share/{sid}`、`/body`、`/assets/top-002` 及 `/v1/share/invalid_id_000` 全部返回 **`404`**。
  - 注：本地截图横幅标题中出现的 `???` 乱码系本地 PowerShell 5.1 `Invoke-RestMethod` 默认 ANSI 编码发送中文请求体所致，非后端 UTF-8 存储缺陷。

### 3.5 任务 5：下装五分区审计、深灰校准、回归与性能
- **下装五分区穿出核验（`outputs/v231-acceptance/run01/bottom-audit/8sku_audit.md`）**：
  - 改进为 `0.06 m` 分高度切片径向外推并保留底端 `3 cm` 露踝区后：
    - `preset-l bottom-002(L)` 体→裤穿出：`5.16% (773) → 3.86% (578)`
    - `preset-l bottom-001(L)` 体→裤穿出：`5.94% (894) → 5.59% (841)`
    - `preset-m bottom-003(M)`：`8.83% (1928) → 7.13% (1557)`（**`knee=0, calf=0`**，`lower_calf=213, shoe_ankle=1217`）
    - `preset-l bottom-003(L)`：`9.39% (2044) → 7.60% (1655)`（**`knee=0, calf=0`**，`lower_calf=258, shoe_ankle=1274`）
  - （透明说明：开发过程中曾有一次运行 `audit_8sku_visual_and_mesh.py` 未带 `--output-dir` 更新了 `outputs/v23-acceptance/stage2-audit/8sku_audit.md`；现已支持 `--output-dir` 避免今后混写。）
- **`run02` 96 / 24 / 288 全量回归（`outputs/v231-acceptance/run02/regression/`）**：
  - 96 单件：原版均穿 `0.89%`（`>5%` 4 组），V2.3.1 双候选 **`0.88%`**（`>5%` **3 组**，`top-003 preset-l S` `5.72%→4.56%`），`non_finite=0`、`seam_exceed=0`、`max_diff=0.0%`；
  - 24 推荐码：原版与候选均保持 **`0.42%`**（`max=2.36%`、`>5%` 0 组），`non_finite=0`、`seam_exceed=0`、`max_diff=0.0%`；
  - 288 组叠穿（原版 vs V2.3.1 双候选）：
    - 总体：`none 105→113`、`warning 101→90`、`incompatible 82→85`、`mean_extIO 9.45%→9.12%`、`mean_extOI 7.44%→7.23%`、`mean_OBody 0.18%→0.14%`、`seam_exceed=0`；
    - `outer-001`（144 组）：`none 67→59`、`warning 31→36`、`incompatible 46→49`、`mean_extIO 13.56%→13.25%`、`mean_extOI 10.46%→9.98%`；
    - `outer-002`（144 组）：`none 38→54`、`warning 70→54`、`incompatible 36→36`、`mean_extIO 5.33%→4.99%`、`mean_extOI 4.43%→4.49%`、`mean_OBody 0.32%→0.25%`；
  - 正常组 8 视角离线光栅：原版 **105/105 全覆盖**（本轮补齐 75 组），V2.3.1 候选新增 **18 组** 全部复核。
- **性能基准（`outputs/v231-acceptance/run02/perf/` 与 `perf-cand/`）**：
  - 原版 8-SKU：冷未缓存 P50 `404.86 ms` / **P95 `650.07 ms`** / Max `691.55 ms`；热缓存 P50 `37.45 ms` / **P95 `49.80 ms`**
  - V2.3.1 双候选：冷未缓存 P50 `408.15 ms` / **P95 `722.16 ms`** / Max `742.51 ms`；热缓存 P50 `37.66 ms` / **P95 `48.15 ms`**
  - 均远低于目标（冷 `< 1500 ms`、热 `< 1000 ms`）。
- **Web 真浏览器耗时（`outputs/v231-acceptance/run02/web/web_timing.json`）**：
  - 公开分享首帧：`542 ms`（复测 `405 ms`）；`SHARE_2` 三件套首帧：`571 ms`；试衣间 `1440×900` 首帧：`747 ms`；
  - 单次换码：`2145–3059 ms`；含多槽位连续切换校验：`6926–17952 ms`。

---

## 4. 全量测试四分类统计

| 测试类别 / 环境 | 通过 | 失败 | 跳过 | 未执行 | 明细 / 原因说明 |
| --- | ---: | ---: | ---: | ---: | --- |
| **GLB LFS 预检**（本地） | 19 | 0 | 0 | 0 | `check_glb_lfs_assets.py`（覆盖 `8sku`/`body-presets`/`v5-final`） |
| **Server 单测**（本地 `server/.venv`） | 209 | 0 | 1 | 0 | 共 210 项；跳过 1 项：`test_asset_validation.PackageValidationTests.test_symlink_escape_rejected`（Windows 非提权环境无法创建 symlink） |
| **Reconstruction CPU 单测**（本地 `server/.venv`） | 29 | 0 | 0 | 3 个模块 | 已跑通：`test_mesh_weld`、`test_garment_adaptation`、`test_v22_layered_occlusion`、`test_v22_reconciliation`、`test_v23_face_occlusion`；未执行 3 个模块：`test_pr66_garment_pipeline`、`test_head_body_harmonization`、`test_layered_outfit_math`（本地各 conda 环境均未装 `open3d`/`PIL`，待远端 Linux CI 复验） |
| **Web 构建与类型检查**（本地） | 1 | 0 | 0 | 0 | `npx tsc --noEmit && npm run build`（`752 ms`） |
| **Android Debug + JVM 单测**（本地纯 ASCII 镜像） | 125 | 0 | 10 | 0 | 26 测试类共 135 项；10 项跳过为 `GlbProbeTest`（5 项）与 `GlbSanitizerTest`（5 项），因本地镜像未含故障样例/内置素材触发 `AssumptionViolatedException` |
| **远端 GitHub Actions CI** | — | — | — | 全部 | 本轮未推送分支，待获批推送后在远端核验 |
| **Android 真机实显 / 压测** | — | — | — | 全部 | `adb devices` 为空（`BLOCKED`） |
| **正式 Release 签名 APK** | — | — | — | 全部 | 无授权 keystore，仅交付并保留 Debug APK |

- **已保留可安装 Debug APK**（`outputs/v231-acceptance/run02/android/`，临时构建目录 `C:\ootd_android_v231_build` 已清理）：
  - `app-arm64-v8a-debug.apk`：`68,032,458` 字节（`64.88 MiB`），SHA-256 `525ab606f8a60b780bc960b1830a11479f9be77a8c80e0e445ff841dade5ae29`
  - `app-x86_64-debug.apk`：`69,834,773` 字节（`66.60 MiB`），SHA-256 `348c75428c74201ac8123665c87f7b20d5e92149e29dd863d4ef55d75608f2ec`

---

## 5. 候选版本启用与一键回退

- **启用 V2.3.1 双候选（`outer-002.glb` + `top-003.glb`，顶栏显示 `v23-visual-fixes`）**：
  - 隔离演示服务：`.\server\.venv\Scripts\python.exe server/tools/serve_v22_isolated.py --port 18083 --candidate-overlay-dir shared-models/candidates/v23-visual-fixes`
  - 严格 HTTP 验收：`.\server\.venv\Scripts\python.exe -B server/tools/run_v22_http_acceptance.py --cases 12cases --candidate-overlay-dir shared-models/candidates/v23-visual-fixes --output-dir outputs/v231-acceptance/run02/candidate`
- **一键回退至原版只读 8-SKU（顶栏显示 `original-8sku`）**：
  - 移除 `--candidate-overlay-dir` 参数即可；原 `shared-models/fullbody-2dgs-v5-ecommerce-8sku/` 从未被修改。

---

## 6. 遗留风险与待办

1. **实拍原资产材质/廓形局限（需源资产重拍/重绘）**：`top-003` 原网格袖长包住双手且颜色偏浅灰（非雾霾蓝），`bottom-003` 为浅灰斜纹（非深咖色）且裤脚边缘毛刺，原 512×512 `baseColorTexture` 自带斜向阴影纹理无法仅靠法线缩放消除。
2. **极端负余量叠穿穿模**：`Case 11 S` 码（`top-003 S` 胸围余量 `-9 cm`、`outer-002 S` `-2 cm`）在真浏览器中可见内搭袖片刺出外套袖面。
3. **Web 交互细节**：`961×917 → 1440×900` 视口尺寸突变后相机未自动重新取景；快速连续点击切换未等待前一轮完成会触发 `ERR_ABORTED`；`SHARE_1` 下摆/袖口仍存在极细深色边点；`bottom-003` 鞋踝区（`y < 0.10 m`）仍报大量几何距离外露。
4. **外部待验 / 阻塞**：远端 CI（含 `open3d`/`PIL` 3 个 CPU 测试模块）、Android 真机 20 次换装 / 10 分钟 FPS & PSS 压测、正式签名 Release APK、线上真实 AI 54+20 评测、真实用户试穿与商家访谈。
