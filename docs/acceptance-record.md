# 验收记录

## 2026-12-09：v5 工程加固、多模特全链路、Release APK 与 Web E2E 综合验收记录

> **验证分支**：`feat/v5-engineering-hardening`  
> **诚实口径声明**：本记录严格区分「自动化工程与模拟/合成测试通过」与「线上真实模型 / 第二真人采集 / Xiaomi 真机实体验收」。

### 1. 终版资产包 `fullbody-2dgs-v5-final`（P0-3 / P1-4）

- **唯一版本**：`shared-models/fullbody-2dgs-v5-final`（V5 协调版 `person-001` 4K 水密头身融合模型 + 6 件统一坐标系分层衣物，已吸收 A 岗 `v5-g12` 5 件接缝修色基础衣物并淘汰 6 件破损新衣与 `v4` 拉伸版 `person-002`；保留 `fullbody-2dgs-v4` 回退包未覆盖）。
- **`content_digest`**：`681623f0fc562485ee73a3f3deecc9e70c55b14a981585a130b33edad250c0bb`
- **资产明细与 4K 显存 / 穿模实测**（7 个 GLB 磁盘合计 `27.91 MiB` / `29,261,908 B`，解压 RGBA 仍共 `136.0 MB`，含 Mipmap 约 `181.3 MB`）：
  - `person-001.glb`（`2dgs-4k-closeup-head-graft-v5-harmonized`）：`12,947,640 B`（`12.35 MiB`，`2048²` + `4096²` 等 4 张贴图、`100.0 MB` RGBA；头身肤色中位 `ΔE2000: 12.16 → 4.53`）
  - `top-001.glb`：`3,965,336 B`，共线法线切平面穿模占比 `3.7%`（接缝 `dE_max = 15.16`）
  - `top-002.glb`：`1,783,428 B`，双面加厚壳切平面穿模占比 `6.2%`（`dE_max = 11.11`，色差门禁通过）
  - `bottom-001.glb`：`2,314,504 B`，穿模占比 `11.7%`（`dE_max = 25.93`）
  - `bottom-002.glb`：`1,934,920 B`，穿模占比 `10.9%`（`dE_max = 11.91`，色差门禁通过）
  - `outer-001.glb`（2DGS 实拍连帽卫衣）：`3,032,980 B`，穿模占比 **`1.6%`**，`open_seam_pairs = 0`，`nonmanifold_edges = 0`
  - `outer-002.glb`：`3,283,100 B`，穿模占比 **`1.6%`**，`open_seam_pairs = 0`，`nonmanifold_edges = 0`（`dE_max = 7.23`，色差门禁通过）
- **机器门禁结果**：`export_glb_guard.py check` **7/7 clean**；`validate_asset_package.py --expected-garments 6` **exit 0**；`check_package_seams.py --head-scan` 头扫（`welded_loops=2, nonman=0, dE_max=33.89`）vs 融合人物（`welded_loops=171, dE_max=83.85`）对比归档；`shared-models/SHA256SUMS.txt` 全量 38 项校验通过。

### 2. 全端自动化回归测试汇总

| 测试域 | 执行命令 / 环境 | 实测结果 |
| --- | --- | --- |
| **服务端全部单测** | `.\server\.venv\Scripts\python.exe -m unittest discover -s server\tests -v` | **144 tests OK（skipped=1 [Windows symlink]）** |
| **核心重建单测** | `dl_env` + `D:\gsscan\envs\gs\Lib\site-packages`：`unittest discover -s reconstruction\tests -v` | **50 tests OK（skipped=1 [host 无 Blender]）**（含头身协调 7 项测试） |
| **`person-002` 实权重** | 设置 `OOTD_SMPLX_NPZ` 指向本地 `SMPLX_NEUTRAL_2020.npz`：`unittest discover -s reconstruction\person002\tests -v` | **12/12 tests OK（0 skipped）** |
| **`person-002` 无权重** | `OOTD_SMPLX_NPZ=""`（CI 纯单测口径） | **8 passed, 4 skipped**（缺失权重显式报错，不回退个人路径） |
| **Web 构建与类型检查** | `cd web && npx tsc --noEmit && npm run build` | **0 error**，`vite build 765 ms` |
| **Android 单元测试** | `.\gradlew.bat :app:assembleDebug :app:compileDebugUnitTestKotlin "-Pandroid.overridePathCheck=true"` + JBR `JUnitCore` | **19 类 100 tests OK**（`0.349 s`） |
| **Android `arm64-v8a` Release** | `.\gradlew.bat :app:assembleRelease "-Pandroid.overridePathCheck=true"` + `zipalign` + `apksigner` | **BUILD SUCCESSFUL & Verifies (v2+v3)**，签名产物 `51.13 MiB`（`53,617,965 B`），`SHA-256 = e1c475b6e3af5eb8bb69b92bb846cc58eafc67638038718f9cc49aded0d932cc`，内嵌协调版 `v5-final`，仅含 `arm64-v8a` ABI |

### 3. AI 评测与 Web 360° + 双人物切换 E2E 实测

- **54+20 批量评测（`eval_ai_benchmark.py --package-dir shared-models/fullbody-2dgs-v5-final`）**：
  - 本机未配置 `OOTD_AI_BASE_URL` / `OOTD_AI_API_KEY`，本次跑通 `OOTD_AI_MODE=mock`（54 条推荐 **54/54 100.0%**，P50 `3.94 ms`；20 条采集引导 **20/20 100.0%**，P50 `3.5 ms`），并经 `test_recommender.py` 离线 `httpx.MockTransport` 验证全部 5 类历史错误纠偏；详见 [`docs/ai-eval-v5-final-20261209.md`](ai-eval-v5-final-20261209.md)。
- **Web 浏览器 E2E（`http://127.0.0.1:5173` 连接隔离后端 `outputs/e2e-v5/e2e.db`）**：
  - `person-001`（`fullbody-2dgs-v5-final`，`168.0cm / 60.0kg`）6 件衣物缩略图、分级叠穿、细节/侧面/背面/全身视角及 360° 旋转正常，AI「深色稳重」返回 `200` 并上身 `bottom-002 + top-001`；
  - 切换至 `person-002 (Stand-in 工程验证)` 后体测动态更新为 `175.0cm / 66.0kg`，目录切至 `p2top-001`，原 `person-001` 选中衣物清空无串用；切回 `person-001` 恢复 6 件目录；**0 console errors、0 HTTP 4xx/5xx 失败请求**。

### 4. 待外部真机/数据/凭据配合的保留项（未宣称完成）

1. **Xiaomi 真机实装与录屏**：`adb devices` 当前无连接设备，新版 `arm64-v8a` Release APK 需在目标 Xiaomi 真机实装并录制连续换衣/人物切换流程；
2. **`person-002` 真人重建**：缺少 `person-002` 真人实测身高/三围与全身/V9 头部采集视频，当前仅为真实 SMPL-X 权重的 `tech_verify_only` 与客户端 `stand-in` 切换验收；
3. **线上真实大模型 54+20 复跑**：待部署并配置 `OOTD_AI_*` 凭据后以 `--mode ai` 复测 `54+20` 数据集。

## 2026-11-27：共享测试后端上线（鉴权 + AI 模式）与 AI 接口 30+20 真实模型评测（C 侧）

- 共享测试后端：`server/app.py` 以 `OOTD_AI_MODE=ai` 运行，开启 Bearer 令牌鉴权（`OOTD_AUTH_TOKEN`），经 Cloudflare 隧道对外提供免 `adb reverse` 的地址，供全队手机直接联调；模型为 Hy4-flash（腾讯云 TokenHub），评测对数均为真实模型返回（观测 `mode=ai`），非 mock 死规则。
- 评测工具：主干已合入的 `server/tools/eval_ai_benchmark.py`（30 条推荐 Q04-ai + 20 条采集补拍指导边界用例），对隔离库 `fixture-face-03b`（两衣：top-001 浅色印花短袖、top-002 深蓝翻领 POLO）实跑。
- 结果（2026-11-27）：
  - `POST /v1/recommendations`（Q04-ai 30 条：10 浅色 / 10 深色 / 7 无匹配 / 3 抗注入·边界）：HTTP 200 与协议有效率 30/30（100%），条件违反 0 条（0.0%），P50 6257.88 ms / P95 8237.01 ms / Max 8435.51 ms。
  - `POST /v1/capture/guide`（20 条三态边界：pass 3 / invalid_retake 5 / needs_reshoot 12）：协议有效率 20/20（100%），readiness 判定全中、条件违反 0 条，非法 `can_reuse_existing=true` 0 次、502/503 均为 0，P50 8657.49 ms / P95 15033.41 ms / Max 17940.37 ms。
- 与 mock 基线对照：mock 规则层耗时毫秒级（P50 3.87 ms / 3.61 ms），真实模型升至秒级，属真实语义推理与 12 扇区质检上下文组装的代价，量级可接受；协议一致性、硬约束（invalid_retake 不得复用）与条件满足率在真实模型下全部达标、零违反。
- 说明：本轮为 `fixture-face-04` 交付前的 `fixture-face-03b` 两衣库预跑；待 A 交付三衣全身包（含 top-003）后，将按任务卡以 `--expected-garments 3` 导入 `fixture-face-04`，用同一脚本补跑一次横向对比。完整统计已回填《项目测试文档》（表 C/D/E）。

## 2026-11-23 晚：无引导 vs App 引导头部消融实验（COLMAP + 2DGS）与 1080p 录像升级

基于同一人体头部目标在相同室内环境下实拍两组对比视频（无引导原生相机 `19.65 s` vs App 两段式实时引导 `69.78 s`，原片及抽帧严格留存于隔离目录，不进入仓库），采用完全一致的参数等间隔抽 `60` 帧并运行 `pycolmap 4.2.1`（`SINGLE / SIMPLE_RADIAL / max_num_features=8000`）、`DeepLabV3` 分段质检与 `2DGS`（RTX 5070，`-r 2 --iterations 7000 --eval`）对比：

| 对比指标 | 无引导对照组 | App 实时引导组 | 结论 / 差异说明 |
| --- | --- | --- | --- |
| 原片规格 | `19.65 s`，`1080×2384`（缩至 `580×1280`） | `69.78 s`，`720×1280`（`Quality.HD`） | 引导组更稳但原版录像仅 720p |
| COLMAP 相机配准率 | `48 / 60`（**80.0%**） | `55 / 60`（**91.7%**） | **+11.7%**，单一模型完整对齐 |
| COLMAP 稀疏 3D 点云 | `4,071` 点（重投影 `0.910 px`） | `6,093` 点（重投影 `1.009 px`） | 点云密度 **+49.7%** |
| COLMAP 真实 3D 空间覆盖 | `8 / 12` 扇区（最大缺口 `120°`） | `9 / 12` 扇区（最大缺口 `90°`） | 空间覆盖改善，但实证“手机朝向≠走满空间一圈” |
| 阶段 1 远景占比（前 70%） | 中位 `66.6%` / 峰值 `85.8%` | 中位 `55.5%` / 峰值 `65.2%` | 拉回安全范围；丢帧率由 `2.4%` 降至 `0.0%` |
| 阶段 1 裁切帧比例 | `37 / 41`（**90.2%**） | `21 / 42`（**50.0%**） | 裁剪帧率砍半 |
| 单眼有效像素（`roi_detail_px`） | `52.0 px`（贴近换得但丢了 120° 空间） | 全片 `34.2 px` / 阶段 2 **`42.6 px`** | 相对第 65 轮 `2–3 px` 提升十余倍，稳超 `>= 20 px` |
| 清晰度中位数 `sharpness_p50` | `141.27` | `84.79` | 引导组受限于 720p 录像分辨率 |
| `2DGS` 7k 步测试集 **PSNR** ↑ | `19.710 dB`（`6` 张留出视角） | **`23.751 dB`**（`7` 张留出视角） | **+4.041 dB**（在 720p 吃亏条件下显著反超） |
| `2DGS` 7k 步测试集 **SSIM** ↑ | `0.8413` | **`0.8665`** | **+0.0252** |
| `2DGS` 7k 步测试集 **LPIPS** ↓ | `0.1999` | **`0.1601`** | 感知失真降低 **19.9%** |
| `2DGS` 最终高斯面元数 / 耗时 | `342,462` / `148.03 s` | `371,470` / `170.61 s` | — |

针对本轮定位到的 720p 清晰度差距、起手对焦跳变与“扭手腕假点亮扇区”三处工程问题，已立即完成端侧升级并重测：
- **代码改动**：[CaptureGuideScreen.kt](../android/app/src/main/java/com/ootd/ai/ui/CaptureGuideScreen.kt) 将 CameraX 录像升级为优先 `Quality.FHD`（1080p，支持回退 `HD`）、新增 `1200 ms` 起录自动对焦稳像缓冲，并在端侧与 [LiveFrameQualityAnalyzer.kt](../android/app/src/main/java/com/ootd/ai/capture/LiveFrameQualityAnalyzer.kt) 强调「连人带手机迈步绕行、勿原地扭手腕」。
- **构建与单测**：`.\gradlew.bat :app:assembleDebug`（附 `-Pandroid.overridePathCheck=true`）返回 `BUILD SUCCESSFUL`，产出新版 `app-debug.apk`（`82.06 MB`）；全量 12 个测试类 **66 项**单元测试经 Gradle 编译产物 + `JUnitCore` 运行全部通过（`OK (66 tests)`，`0.24 s`）。1080p 新包真机复拍待后续验证。

## 2026-11-22 晚：Android 实时采集引导分支构建、单测与鸿蒙初装（`feat/android-capture-guide`）

本轮基于 `main@4dfd825` 分支开发，未改动 `TryOnScreen.kt` 试衣渲染核心与 `RemotePackageRepository.kt`。本地配置 Android SDK（`cmdline-tools 23.0.0`、`platform-tools 37.0.3`、`platforms;android-37.0`、`build-tools 36.0.0 / 37.0.0`）后完成构建与测试：

| 检查 | 实际结果 | 备注 / 未覆盖边界 |
| --- | --- | --- |
| 后端回归复跑 | `.\server\.venv\Scripts\python.exe -m unittest discover -s server/tests -p "test_*.py"` 执行 **102 项**：101 通过、0 失败、1 跳过（`test_symlink_escape_rejected`），耗时 4.707 s | 覆盖推荐 + 采集质检接口 |
| Android Debug 编译打包 | `.\gradlew.bat :app:assembleDebug`（附 `-Pandroid.overridePathCheck=true`）返回 `BUILD SUCCESSFUL`，产出 `app-debug.apk`（`82.06 MB`，含 CameraX 1.4.1 与 ML Kit `libface_detector_v2_jni.so`） | 中文仓库路径下须加 `overridePathCheck` |
| Android 端全量单测 | 12 个测试类共 **66 项**（原有 49 项 + 新增采集引导与直连 DeepSeek 测试 17 项）通过 Gradle 编译产物 + Studio JBR `JUnitCore` 运行：**66 通过、0 失败**（0.225 s） | 中文路径下 Gradle 自带 `TestWorker` `@argfile` 会触发 `ClassNotFoundException`，已用 Gradle 同一份 `.class`/`.jar` 产物在 JVM 全量运行验证 |
| 华为鸿蒙真机初装与界面交互 | 队长在自有华为鸿蒙手机安装首版 `app-debug.apk` 进入采集引导页无闪退；随后据此反馈优化了 3 步进度条、中央虚线框、白话行动提示与手机直连 DeepSeek 调试入口，并重新产出新版 APK | 尚未完成装新版 APK 后的带 Key 实拍直连 DeepSeek 全流程与录影补拍验收 |

## 2026-11-22 T02 四视角真机预检（B 侧，待 A×C 判定）

设备为 B 的 Xiaomi 17 Pro（`25098PN5AC`，adb `fe474c80`，Android 17），被测包由 `c92c65f` 构建，SHA-256 `d4402052545991ed93a3c335532f7b2d77d38700364817d6feaca2bd22ea863a`，47,958,154 B。服务端为 `fixture-face-03b`，pose `pose-001`。

**本节是 B 侧预检，不是验收判定。** 判定权在 A（@VowVole）× C（@uniquebugle-stack），判定栏留空。

### 四条前置判据

| 判据 | 实测 |
| --- | --- |
| 生效指针 `filesDir/ootd-packages/active.json` 指向 `fixture-face-03b` | 通过 |
| 三份 glb 的 sha256 与 manifest 一致 | 通过：`person-001` `f3dbe4c8…2354`（419,572 B）、`top-001` `45301ea0…5d15b5`（981,408 B）、`top-002` `8502d846…5e82`（671,540 B） |
| 顶栏显示 `服务端 · fixture-face-03b · pose-001` | 通过 |
| 底部黄字恢复提示出现 | 通过 |

### 四视角截图（10 张）

`top-001` 浅色印花短袖（圆领）：[正面](evidence/T02-20261122/top-001-正面.webp) · [正面斜角](evidence/T02-20261122/top-001-正面斜角.webp) · [侧面](evidence/T02-20261122/top-001-侧面.webp) · [斜后 34°](evidence/T02-20261122/top-001-斜后34.webp) · [背面](evidence/T02-20261122/top-001-背面.webp)

`top-002` 深蓝翻领 POLO：[正面](evidence/T02-20261122/top-002-正面.webp) · [斜侧 60°](evidence/T02-20261122/top-002-斜侧60.webp) · [侧面 90°](evidence/T02-20261122/top-002-侧面90.webp) · [斜角](evidence/T02-20261122/top-002-斜角.webp) · [背面](evidence/T02-20261122/top-002-c.webp)

### B 侧观察（粗粒度）

- `top-001` 圆领：领圈整圈贴脖根，正面与斜角可见领口上沿压向颈部，偏**紧**。
- `top-002` POLO：领子翻开成 V，与颈部之间留有空隙，偏**松**。
- 两件领口方向相反。
- 袖口贴合、下摆落到大腿中部无悬空、未见明显穿模。

2–4 mm 级别的贴合判定截图无法承载，需 A×C 现场对光复核。

### 判定栏（A 侧已签收 2026-11-24，C 已会签 2026-11-27）

| 项 | 结论 |
| --- | --- |
| `top-001` 四视角 | **通过**（A 侧 11/24 签收、C 侧 11/27 会签）；领圈滚边 ≤3.7 mm 局部贴合登记为遗留项（A04 拍板口径：不改几何、不覆盖 03b） |
| `top-002` 四视角（首次独立判定，不继承 top-001） | **通过**（A 侧 11/24 签收、C 侧 11/27 会签）；领圈 ≤2.3 mm 同上登记；领偏松为版型特征，非缺陷 |

**A 侧签收依据（@VowVole，2026-11-24）**：基于 B 侧 10 张真机四视角截图（Xiaomi 17 Pro `25098PN5AC`，包 `d4402052545991ed…`，服务端 `fixture-face-03b · pose-001`，四前置判据全绿）逐张复核，结合 A 侧静态几何预检（躯干 / 袖 / 下摆无穿入、最小间隙 7.12 mm；领圈滚边 top-001 ≤3.7 mm、top-002 ≤2.3 mm，集中 y≈1.53 m）与队长 11/22 16:52 A04 方案 B 拍板综合判定。两件在可判定宏观项（衣身覆盖完整、袖口贴合、下摆落位无悬空、无破面 / 明显穿模、领型方向正确）均通过；**2–4 mm 级领圈微贴合不据截图判定**（B 已注明截图无法承载），按拍板口径登记为遗留项、不修不改几何，冻结前如有真机时段顺带对光复核。

**C 侧会签（@uniquebugle-stack，2026-11-27）：同意，闭合。** 复核依据：①11/24 已完成 03b 四来源一致闭合（`server/import_package.py` 隔离导入 `fixture-face-03b`，`content_digest = f0c05a0d8b86a8bfbbb5b314692af66cc5468f252c957bae6e6490b4f7388ca0`，person-001 `f3dbe4c8…`419572 B / top-001_v2 `45301ea0…`981408 B / top-002_v1 `8502d846…`671540 B 磁盘实算与 validation-report 逐项命中）；②B 侧 10 张真机四视角截图四前置判据全绿，A 侧静态几何预检最小间隙 7.12 mm、无穿入无破面；③认同 A04 方案 B 口径下 2–4 mm 领圈微贴合「截图不承载、登记为遗留项、不改几何不覆盖 03b」。对 A 侧结论无异议，以双签合并结论为准；遗留项（印花照片级平面投影、背印压侧缝、领圈滚边 2–4 mm 局部压脖根）如实登记，不算不通过。

## 2026-11-22 后端回归与真实 AI 推荐验证（Q04-ai）

本机基线 `main@9c3451d`，Windows / `server/.venv`（Python 3.12）。服务端代码相对 `80de331` 未改动，所有测试均在隔离临时数据库或默认单测环境执行，凭据仅通过临时环境变量注入，未写入仓库。

| 检查 | 实际结果 |
| --- | --- |
| Q05 后端自动化 | `.\server\.venv\Scripts\python.exe -m unittest discover -s server/tests -p "test_*.py"` 新增采集质检与补拍指导 10 项单测后，共执行 **91 项**，**90 通过、0 失败、1 跳过**（Windows 无符号链接权限跳过 `test_symlink_escape_rejected`），耗时 4.129 s；覆盖既有 81 项（R06/R10/502/503）及新增 `/v1/capture/guide`。 |
| Q04-ai（有效选择 1：`q04-ai-01`） | 隔离导入 `fixture-face-03b` 后经 FastAPI `POST /v1/recommendations` 实测（模型 `deepseek-flash`）：输入「下午上课 / 优先浅色」→ HTTP 200，`status=ok`，`garment_id=top-001`，`mode=ai`，服务端耗时 1.5541 s（281 tokens），理由符合浅色短袖。 |
| Q04-ai（有效选择 2：`q04-ai-02`） | 同环境输入「晚上聚会 / 优先深色」→ HTTP 200，`status=ok`，`garment_id=top-002`，`mode=ai`，服务端耗时 1.9276 s（301 tokens），理由符合深蓝翻领 POLO。 |
| Q04-ai（无匹配：`q04-ai-03`） | 同环境输入「运动 / 优先红色或粉色」→ HTTP 200，`status=no_match`，`garment_id=null`，`mode=ai`，服务端耗时 3.3126 s（408 tokens），理由明确说明无红/粉色运动款衣物。 |
| 采集质检与补拍指导（`POST /v1/capture/guide`） | 运行 `server/tools/demo_capture_guide.py`（`OOTD_AI_MODE=ai`，`deepseek-flash`）：① 头部缺口样例（180° 覆盖、81° 翻滚、单眼 3 px、配准 8.8%）→ HTTP 200（8.455 s），判定 `invalid_retake`、`can_reuse_existing=false`，输出 4 条重拍步骤；② 服装缺口样例（缺 180°–240° 扇区、上下留白 21 px、连续性 0.291）→ HTTP 200（5.394 s），判定 `needs_reshoot`、`can_reuse_existing=true`，输出 4 条补拍步骤。 |
| Q04-ai 端到端边界 | 真实模型服务端路径（推荐 + 补拍指导）均已通过；Android 真机在 `OOTD_AI_MODE=ai` 下的联调驱动换衣待后续真机时段一并复测。 |

## 2026-11-21 卫衣网格与 Android 复核

| 对象与环境 | 已有证据 | 待验项 |
| --- | --- | --- |
| 卫衣离线网格，第 45 轮 | 回读 GLB 得到 203,560 个顶点、396,240 面。帽缝两侧的同向边由 225 降至 74，单侧边仍有 92 条。[实验记录与文件指纹](garment-gaussian-mesh.md) | 衣身侧接缝、下摆原片边界及后续穿着适配 |
| B，Xiaomi 25098PN5AC，PR #41 的 `c92c65f` | 重打包 APK 的 SHA-256 为 `d4402052545991ed93a3c335532f7b2d77d38700364817d6feaca2bd22ea863a`。字号 1.0 与 1.45 均能启动、恢复 `fixture-face-03` 并显示人物与衣物。1.45 下推荐卡片名称被截断。[B 的真机记录](https://github.com/niujin66/ootd_ai/pull/41#issuecomment-7041167205) | 同包 03b 四视角、第二件失败与中断恢复 |
| C，Android 17 / API 37 模拟器，`e5b6423` | 在故障服务上，E04 拒绝坏 GLB 并保留旧衣；X01 强停后断网冷启动，恢复 `fixture-face-03`，两衣可切换。[C 的复测记录](https://github.com/niujin66/ootd_ai/issues/1#issuecomment-7004290573) | C 用 B 的 APK 和正式服务独立跑真机；另在故障服务验证 E01–E03 与 X02 |

## 2026-11-19 卫衣高斯转网格实验

| 检查 | 实际结果 |
| --- | --- |
| Q03-gs-pose 相机对齐 | 第 32 轮单一模型登记 199/199 帧，前、侧、背进入同一重建。稀疏点重投影误差中位 0.977 px。 |
| Q03-gs-export 网格导出 | 第 33 轮与第 36 轮的 GLB 可重新读取。第 33 轮通过同角度对照确认衣摆下方的长条杂面已去除，保留为实验底版。 |
| Q03-gs-cuff 袖口补全 | 第 36 轮同一局部与工作遮罩的 IoU 在两帧分别由 0.697 升至 0.886、由 0.682 升至 0.856。这两帧参与外侧补面构建，分数仅用于对照。独立复核发现面片没有共用接缝边，斜侧有尖片和碎片。腕口中央射线通过，近边缘 8 条中有 3 条被补面挡住。外观和拓扑验收未通过。 |
| Q03-gs-release 交付范围 | 第 36 轮保留为实验候选。帽缘、下摆、贴图、人体适配和 Android 整包验收待验证。 |

同角度对照、数据来源和下一轮判据见[服装高斯转网格记录](garment-gaussian-mesh.md)。03b 的既有验收范围单独记录如下。

## 2026-11-19 03b 尺寸复测与静态预检

| 检查 | 已登记结果 |
| --- | --- |
| Q03-fit 胸宽口径 | 首件平铺胸宽 W_flat 53.0 cm，模型固定 y=1.30 m 截面半围 C_half 54.35 cm，差 +1.35 cm（W_proj 39.48 cm 仅记录不判定）。2026-11-22 队长拍板采用**方案 B（成衣外轮廓现状）**、**成对登记 + 固定 y=1.30 m**、**容差 +1.5 / −0.5 cm**；理由：+1.35 cm 为几何必然项且静态仿真表明改胸宽不解决领圈穿入，保持 03b 现状不挤占真机窗口（数值在容差内，两衣真机外观仍待实际核对）。 |
| Q03-fit 领口静态预检 | 短袖和翻领上衣的领口最大局部穿入分别约 3.7 mm 和 2.3 mm。两衣的合并版 APK 四视角验收仍待登记。 |
| Q03-gltf 导出兼容 | 发布前可用 `server/tools/export_glb_guard.py` 检查并清理材质扩展。Android 最终表现仍按实机验收。 |

## 2026-11-18 兼容包导入与后端回归

本机基线 `main@80de331`，Windows / Python 3.12.13。#37–#39 均已合入，检查点见[11/18–21 任务卡](first-week.md)。

| 检查 | 实际结果 |
| --- | --- |
| 03b 正式入口 | `server/import_package.py` 在独立 SQLite 与资源目录首次导入成功。目录 `fixture-face-03b`、姿势 `pose-001`，数据库登记一个版本、三项资产。相同包第二次导入返回已存在并跳过，两个命令均 exit 0。 |
| 交付文件核对 | 人物、短袖、POLO 的源 GLB、`validation-report.json` 与导入副本 SHA-256 三方一致。`content_digest` 为 `f0c05a0d8b86a8bfbbb5b314692af66cc5468f252c957bae6e6490b4f7388ca0`，与 C 的标准库导入记录一致。 |
| Q05 后端回归 | `python -m unittest discover -s server/tests -p 'test_*.py'` 共执行 81 项，80 通过、0 失败、1 跳过。 |
| Android 与外观 | B 在开发分支的真机记录覆盖越界 GLB 被拒、旧素材保留，以及原始实衣包加载后无闪退。合并版 APK、第二件加载失败、两衣四视角贴合、最后远端包离线恢复和 C 独立真机结果待登记。 |
| Q04-ai | 真实模型调用未测，配置与网络条件见 #26。 |

复跑时给 `server/import_package.py` 显式传 `--db-path` 和 `--assets-root`，将候选库和演示库隔离。包路径为 [`local-data/handoff/T02-candidate-20261117/`](../local-data/handoff/T02-candidate-20261117/)。

证据见 [C 的导入记录](https://github.com/niujin66/ootd_ai/issues/19#issuecomment-6948440976)、[B 的真机记录](https://github.com/niujin66/ootd_ai/issues/12#issuecomment-6975814951)和[模型配置记录](https://github.com/niujin66/ootd_ai/issues/26#issuecomment-6948441584)。

## 2026-11-17 仓库核查

基线 `main@cfdc3d4` 与 GitHub 一致。PR #29/#30/#31 已合入；下文 PR #29“不建议合并”为 11/15 历史意见，E04 坏 GLB 提前登记生效仍按合入后缺陷处理。fixture-face-03 接收与导入记录继续有效，不再写第二件未交付；top-002 外观/真机 fit、Q04-ai 和完整 Q06 仍待验收。11/16 参赛 Word/ZIP 草稿已合入，不等于定稿或解压复验通过。

本轮检查代码、Git 历史和 Issue 评论，未新增真机通过项。下一检查点见 [当前任务卡](first-week.md)，历史测试数和通过范围不自动扩展到当前版本。

## 2026-11-13 验收快照

维护人 C（uniquebugle-stack）。以下为按 #1/#12/#13/#19 留存的历史状态与旧检查点。开发者真机、C 模拟器、证据复核和 C 独立真机分别登记。

| 编号 | 检查项 | 当前证据与结论 | 下一步 |
| --- | --- | --- | --- |
| Q01 | 两件衣物的照片和尺寸 | C 在总表 #1 登记素材验收通过；原图、尺寸与模型包的接收记录分别保留 | 缺少的原图交接由 A/C 明确接收方，不由模型包推断齐全 |
| Q02-1 | Android 首页启动 | B 运行、C 在总表 #1 登记通过 | 保留原记录 |
| Q02-2 | 手机旋转与两衣切换 | B 真机开发记录通过；C 的 Medium Phone 37.0 模拟器复测通过，仅覆盖测试资产交互 | 新实衣包真机独立复测，补失败回滚 |
| Q03-body | 本人体型 | 本人确认 B 版体型基本合适 | 使用固定基准做衣物适配 |
| Q03-look | 面部、头发、固定下装 | 头部完成相机恢复及轮廓体积、PIXIE、UV、多视角拟合和 MICA 对照；留出帧下巴偏差降到 4.3/4.4 px，耳位与颌线仍偏离本人，外观未通过。头发和下装仍是近似 | 11/15 前不新增实验，保留身体基准；之后根据耳位/眼睑对应点与采集缺口另定小样，不重复 MICA 已做实验 |
| Q03-fit | 两件真实衣物贴合 | top-001 v1 失败；v2 于 11/12 经 C 复核四处版型、贴图与穿模通过，仅限首件；胸宽口径仍待定版。top-002 尚无独立通过记录 | A 11/14 12:00 灰模、16:00 贴图；C 19:00 真机两衣分别验，缺件保持未测 |
| Q04-mock | 后端推荐编号 | B/C 复现三场景；B 有手机联调记录，C 11/12 用 fixture-face-02 模拟器复现目录及推荐，已复核 B 证据 | C 11/14 19:00 独立操作真机并使用实衣包；POLO 按实际标签测试 |
| Q04-ai | 真实 AI 推荐 | 未测；#15 mock 完成不等于真实模型验证完成 | C 11/14 12:00 明确配置缺项，11/15 16:00 交真实调用记录或阻塞；本地模拟错误单独登记 |
| Q05 | 后端自动化 | 队长本机 73 项、72 通过、1 跳过。C 于 2026-11-10 13:19 在本机（Windows、Python 3.13）复跑 73 项、72 通过、1 跳过，与基线一致 | 通过，保留 `Ran 73 / OK (skipped=1)` 输出。11/15 晚新增 R06/R10 改动与测试，尚未在 C 的 Python 3.13 环境复跑，复跑后再更新数量 |
| Q06 | 缓存、旧响应、失败恢复 | B 11/12 真机降级、恢复和缓存命中通过，C 复核证据；离线冷启动落回 APK 内置人物。C 独立真机、恢复最后远端包、旧响应、损坏/解码失败与提交中断仍未完成 | 11/15 晚已备好故障注入工具（`server/tools/`），待真机连上后按 E02/E03/E04 复测；其余用例后续另记 |

## 11 月 15 日晚：C 后端改动与故障注入工具

只动了仓库里的代码，没碰 C 盘任何原有文件。改动都还没在真机上跑，等连上真机和 C 的 Python 3.13 环境再复测。

**R06（推荐解析严格）**：`server/recommender.py` 的 `validate_model_output` 原来用 `get` 读 `garment_id`，模型少给这个字段时会当成「没匹配到」。现在改成：字段缺失、类型不是字符串、ID 不在候选里，都直接报协议错误；只有明确给了 `null` 且理由合法，才算「没匹配到」。这样模型输出不合规时 App 收到的是 502，而不是假装没事。

**R10（超时与额度）**：服务端默认超时从 20 秒降到 12 秒，短于 Android 的 20 秒读超时，保证服务端先返回 503、客户端能收到明确提示。额度占用改成先写数据库再返回调用数，超了立刻回退并报错，多个连接之间也能看到同一份占用，不会超用。AI 调用失败（超时、上游出错、输出不对）现在也会记一条日志，带耗时，方便事后排查。

**新增测试**：`server/tests/test_recommender.py` 补了 8 个用例，覆盖缺字段、类型错、空理由、默认超时短于客户端、跨连接额度、以及接口层的 502/503 和失败日志。这些测试本机跑不了（这台机器没装 fastapi），要拿到 C 的 Python 3.13 环境跑。

**故障注入工具**：新增 `server/tools/`，纯 Python 标准库，不用装东西。

- `make_fault_package.py` 生成「正常 / 哈希错 / 坏文件」三份候选包。默认拿 `local-data/handoff/T02-candidate-20261113` 里的真实 GLB 当素材（没有才用占位字节），三份的 `catalog_version` 故意不一样，方便区分。
- `fault_server.py` 把候选包当成假后端跑起来，接口和真后端一致，支持 `--delay` 复现「延迟旧响应被丢弃」、`--token` 鉴权、`--recommend` 指定推荐结果。
- `import_candidate.py` 在没有 trimesh 的机器上做「校验 + 导入」：真解 GLB 头（版本、JSON chunk、accessor 范围、顶点/三角面数），核对体积和 sha256，再写进数据库和 `assets_root`。

这些工具等真机连上后用来跑 E02/E03/E04。

## 11 月 15 日晚：候选包校验导入（fixture-face-03）

A 11/13 交的两件实衣候选包已在这台机器上校验并导入，结果是：

- `catalog_version` = `fixture-face-03`
- `content_digest` = `466d567d6f54089667a359db870cd88fd27c255d17b8dd0cb3ef0ffb8a6d8b77`
- person-001.glb：419572 字节，sha256 `f3dbe4c875dafb73…`，10475 顶点 / 20908 三角面
- top-001_v2.glb：981688 字节，sha256 `64bca93f973f1956…`，6369 顶点 / 10692 三角面
- top-002_v1.glb：672096 字节，sha256 `ceda31dc18e2ee21…`，6503 顶点 / 12616 三角面

顶点和三角面数与 A 的 `validation-report.json` 完全一致，说明包没被改过。导入写进了本机 `outputs/ootd.db`，资源落在 `outputs/server-assets/person-001/fixture-face-03/`。原来那份库备份在 `outputs/ootd.db.bak`。

**还没做的**：这是在本机导入，不是真机；B 那边要用的新 `catalog_version` 和三个文件的哈希还没发到 issue 里；真机两衣切换、fit、Q04/Q06 的独立复测也还没做。

## 11 月 15 日晚：PR #29 复核

B 的 R01–R04 复核完了，结论是**先别合并**：`isValid()` 只看哈希不看能不能解码，哈希对但 GLB 坏的包会被存成生效版本、冷启动还会反复恢复，正好违反 E04。详细问题和复测建议见 [PR #29 复核意见](review-pr29-20261115.md)。

## 11 月 13 日状态同步来源

- [C 11/12 总表](https://github.com/niujin66/ootd_ai/issues/1#issuecomment-6821867569)：首件 v2 通过、B03 基础范围已验收、第二件与独立真机未完成。
- [首件 v2 复核](https://github.com/niujin66/ootd_ai/issues/13#issuecomment-6812670611)：只覆盖 top-001，尺寸口径保留待办。
- [B 真机降级恢复记录](https://github.com/niujin66/ootd_ai/issues/12#issuecomment-6813309921)：缓存命中与回落内置包；未测新版本隔离。
- [C 模拟器与证据复核](https://github.com/niujin66/ootd_ai/issues/19#issuecomment-6821880885)：top-002 同哈希占位、清单名称乱码、独立真机/断网未测。
- [PR #25](https://github.com/niujin66/ootd_ai/pull/25)：降级提示和错误文案已改；其复网后提示消失仍待实际复测。

## 11 月 11 日状态来源

- [C 总表更新](https://github.com/niujin66/ootd_ai/issues/1#issuecomment-6797011638)：模拟器交互结论、首件失败、11/12 检查点。
- [C 首件衣物复核](https://github.com/niujin66/ootd_ai/issues/13#issuecomment-6791071735)：四处版型问题与尺寸疑问。
- [B 项目 FastAPI 复现](https://github.com/niujin66/ootd_ai/issues/15#issuecomment-6798898921)：鉴权、目录、三文件哈希、mock 三场景、72通过/1跳过；明确真机联调与真实模型未完成。
- [B03 PR #24](https://github.com/niujin66/ootd_ai/pull/24) 与 [Android README](../android/README.md)：实现及等价桩服务真机记录。

[方法调研](method-research.md)和[架构 v0.3](architecture.md)是设计产物；[实施清单](implementation-plan.md)中的预算及异常用例尚非测试结果。

## 匿名源码包复测

2026-11-10 从源码 ZIP 解压目录复跑，Windows、Python 3.12。73 项中 72 通过、0 失败、1 项因符号链接权限跳过。匿名包 fixture-anonymous-01 首次导入成功，相同内容重复导入安全跳过。HTTP 健康、鉴权及目录检查通过，三份 GLB 下载长度和 SHA-256 匹配。模拟推荐按浅色、深色、红色偏好依次返回 top-001、top-002、no_match。匿名模型的 Android 真机效果待单独复测。

从匿名源码 ZIP 解压后，使用 JDK 25 和 Android SDK 37 执行 gradlew.bat :app:assembleDebug，构建成功。比对 APK 中的清单和三件 GLB，四份文件均与 ZIP 内对应文件逐字节一致。该结果覆盖构建和打包，匿名样例的真机画面待复测。

## E04 缺口修复（针对 PR #29 复核意见）

2026-11-16，B（Journey668），本机 Windows / JDK 25 / Android SDK 37。

[PR #31](https://github.com/niujin66/ootd_ai/pull/31) 附带的 `docs/review-pr29-20261115.md` 给出的结论是「不建议现在合并」，其中第 1 条是阻塞项：`isValid()` 只查大小与 sha256、不查能不能解码，一个「哈希完全正确、GLB 内部是坏的」包会被当成正常版本存下、标成生效版本、上屏失败，并且下次冷启动还会被再次恢复出来。PR #29 已经合并，这条缺口随 main 保留，本次单独修。

**改动（仅 Android 端，未动服务端）**

| 文件 | 改动 |
|---|---|
| `data/GlbProbe.kt`（新增） | 按 glTF 2.0 容器格式做结构探测：magic/version/声明长度、第一个 chunk 必须是 JSON、JSON 可解析、`asset.version` 是 2.x、至少一个 mesh 且有图元。不通过即抛带中文原因的异常。 |
| `data/RemotePackageRepository.kt` | `isValid()` 在大小与哈希之后加真解码探测；`sync()` 不再写生效指针，新增 `publishActive()` 由上屏成功后调用；`sync` 与 `restoreLast` 用同一把 `Mutex` 互斥。 |
| `data/PersistentCatalogStore.kt` | `versionsOf()` 改按 manifest 的 `saved_at` 倒序（原按目录 mtime，跨目录 rename 后不准），新增 `readSavedAt()`。 |
| `ui/TryOnScreen.kt` | 远端包「人物 Ready」后才 `publishActive`；恢复出来的包解码失败时退回内置素材（只退一次，避免死循环）。 |

**已验证（本机实际执行）**

- `:app:compileDebugKotlin` 构建成功。
- `:app:testDebugUnitTest` 中 `GlbProbeTest` 5 项全部执行、0 跳过、0 失败：真模型通过；改一个字节的同长度坏包被拦；截断包被拦；随机字节被拦；空文件被拦。
- 覆盖的是「结构探测」这一段。它挡住的是结构坏、非模型这两类；它不做几何与 accessor 数值的完整解码，这一点在 `GlbProbe` 的注释里写明。

**真机复测（E04，2026-11-16 晚）**

- 设备：Xiaomi `25098PN5AC`（`fe474c80`），APK 指向 `127.0.0.1:8003`，假后端 `--fixtures outputs/fault-fixtures/corrupt-glb`。
- 第一轮**没有通过**：只把探测挂在 `isValid()` 上，`sync()` 下载完只查了 size 和 sha256。结果坏包一路过：切目录 → 人物（好文件）上屏 → 衣物报 `Failed to parse glTF model from buffer` → 人物一变，`publishActive` 又把生效指针写成了 corrupt 版本。表现是标题变成 `服务端 · fixture-face-03-corrupt`、人物被换掉、衣服没了。**这正是复核意见第 1 条描述的场景，说明只修恢复侧不够。**
- 补 `probeDecodable()`：下载每个资产后立刻探测，坏包在切目录之前就失败。
- 第二轮**通过**，三个检查点逐条：
  1. **冷启动不恢复坏包** —— 上一轮已经把 corrupt 版本写进缓存和生效指针；新包冷启动后顶部是「本地包 · fixture-face-03」，退回内置素材，没恢复坏版本。
  2. **同步阶段就拦住** —— 点「拉取目录」后报「远端同步失败：top-001 解不开（GLB 头不对：magic 不是 glTF），已保留上一套素材」，没有切目录、标题没变。
  3. **旧素材保留** —— 人物和衣物都还是原来那套，画面没有空档。

**未验证**

- X01 离线冷启动恢复两衣、E02 延迟旧响应被丢弃：本次只跑了 E04，这两条还没在真机上跑过。

## 每次检查填写

```text
任务/验收编号
检查人和时间
代码提交、资产目录版本、设备与运行环境
输入编号
操作步骤
预期结果
实际结果
结论（通过 / 失败 / 未测）
内部证据索引
缺项、负责人、下次检查时间
```

一次检查只能登记实际执行的范围。素材已验收、素材已送达、电脑预览通过、Android 通过分别记录。将具体异常交给对应负责人，公开记录用编号定位，个人影像和运行凭据保存在内部。


### 4. T4 · 360° 人工外观终签（12/11 现场执行，证据已就绪）

> 本节区分两件事：**自动化门禁**（已跑完，见 §1 与下方前置结论）与**人工视觉判定**（需队长 + A 岗在 12/11 现场看，本节只预置表格与证据索引，不代填结论）。

**前置自动化结论（2026-12-09 复跑，可复现）**

| 检查项 | 命令 | 结果 |
|---|---|---|
| GLB 容器与禁用扩展 | `python server/tools/export_glb_guard.py check shared-models/fullbody-2dgs-v5-final` | **7/7 clean，0 blocked**（exit 0） |
| 包结构与件数 | `python server/validate_asset_package.py shared-models/fullbody-2dgs-v5-final --expected-garments 6` | **exit 0**（7 件：1 人 + 6 衣） |
| 包指纹 | 按 `manifest + 逐件 sha256` 复算 | `content_digest = 681623f0fc56…c0bb`，与任务书一致 |
| 接缝 / 穿模 / 色差 | `python reconstruction/check_package_seams.py shared-models/fullbody-2dgs-v5-final` | 见下表（与 §1 记录一致） |

| 资产 | 切平面穿模占比 | 接缝 `dE_max` | 非流形边 | 最小有符号间隙 |
|---|---|---|---|---|
| `top-001` | 3.7% | 15.16 | 16 | −18.4 mm |
| `top-002` | 6.2% | 11.11 | 95 | −42.9 mm |
| `bottom-001` | **11.7%** | 25.93 | 0 | −56.0 mm |
| `bottom-002` | **10.9%** | 11.91 | 0 | −51.8 mm |
| `outer-001` | **1.6%** | 12.12 | 0 | −39.5 mm |
| `outer-002` | **1.6%** | 7.23 | 0 | −39.5 mm |

> 口径说明：`bottom-001/002` 的 10.9%–11.7% 与负的"最小有符号间隙"来自**双面加厚壳的内层表面**（内层本就落在人体内），不等于外表面可见穿模；这正是本节必须由人工在四视角上判定的原因，不能只凭该指标下结论。

**证据索引（内部渠道，不入公开仓库）**

- 四视角渲染：`local-data/v5-final-acceptance/acc_<asset>_{front,threequarter,side,back}.png`（`person-001` 与 6 件衣物各 4 张，共 28 张，1024×1400）；
- 联系表：`contact-all-garments.png`（6 件 × 4 视角一张看全）、`contact-person.png`（人物四视角）；
- 口径：相机正交、三点布光、AgX Base Contrast，与 `v5-g12` 预览一致，便于对比。

**人工终签表（12/11 现场逐行填写）**

判定口径：`通过` / `失败` / `未测`（未测须写缺什么、谁补、何时补）；缺陷必须附视角与帧号，不接受"看起来还行"。

| 资产 | 正面（颜色/版型/领口） | 侧面（腋下/侧腰/下摆） | 背面（肩胛/后领） | 斜侧（整体轮廓） | 与本人相似度 | 结论 |
|---|---|---|---|---|---|---|
| `person-001`（4K 协调头部） | | | | | | 未测 |
| `top-001` | | | | | — | 未测 |
| `top-002` | | | | | — | 未测 |
| `bottom-001` | | | | | — | 未测 |
| `bottom-002` | | | | | — | 未测 |
| `outer-001` | | | | | — | 未测 |
| `outer-002` | | | | | — | 未测 |

- 检查人：__________　时间：2026-12-11 ____:____　设备/环境：Web（____ 浏览器）+ Xiaomi `25098PN5AC`
- 与自动化的差异说明：______________________________________________
- 遗留项（附负责人与下次检查时间）：______________________________________________

**person-002 口径冻结（T4 第 2 项）**

自本节起，校赛阶段 `person-002` 固定为「真实 SMPL-X 权重工程闭环（`tech_verify_only`，12/12 用例）+ 全栈多模特 `Stand-in` 动态切换验收」，不再排入真人采集与 4K 头部嫁接。对外材料与答辩口径统一写「`person-002` 为 Stand-in 工程验证，非真人重建」；任何文档不得表述为"第二位真人已重建"。

**A 岗待办（本节未完成部分）**

1. 12/11 前把上述 28 张渲染图与两张联系表发到内部群，供队长预看；
2. 现场按上表逐行记录，若判"失败"，当场定位到"几何 / 贴图 / 绑定"哪一类并给出修复口径；
3. 人工结论与本节自动化结论**分别登记**，不得用自动化结果代替人工视觉判定。
