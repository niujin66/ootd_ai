# 最终测试与验证结果总表（`FINAL_TEST_RESULTS.md`）

> **原则声明**：严格遵守「历史测试与新增测试分别保存」「不把 mock 当线上实测」「如实标出跳过与阻塞项」。所有 12 月 14 日结果均来自本轮真实执行并保存于本地验收证据目录。

---

## 一、 历史基线记录（仅作溯源对照，不替代本轮复测）

| 批次日期 | 提交 / 环境 | 实测摘要 | 来源文件 |
|---|---|---|---|
| `2026-11-27` | Xiaomi 17 Pro 调试包（`fixture-face-01`，旧 UI） | 冷启动 5 次中位 `363 ms`；2 衣切换 20 次无崩溃；共享后端 `Hy4-flash` 在 `fixture-face-03b` 上 `ai` 模式推荐 `30/30`（P50 `6.258 s`）、引导 `20/20`（P50 `8.657 s`） | [`docs/acceptance-record.md`](../acceptance-record.md) |
| `2026-12-08` | 共享后端（`Hy4-flash`，`ai` 模式，`fullbody-2dgs-v4`） | 推荐条件符合 `25/30`（协议 `30/30`），引导 `20/20` | [`docs/project-status-20261208.md`](../project-status-20261208.md) |
| `2026-12-09` | 本地完整环境（V5 + `SMPLX_NEUTRAL_2020.npz`） | `reconstruction/tests` `50` 项通过 `49`（缺 Blender 跳 `1`）；`person002/tests` `12/12` 通过；V5 `mock` 基准 P50 推荐 `3.90 ms`、引导 `3.36 ms` | [`docs/ai-eval-v5-final-20261209.md`](../ai-eval-v5-final-20261209.md) |
| `2026-12-13` | `main @ 1592e25` / GitHub Actions Run #19 | 远端 5/5 Job 全绿；空白目录复验 `304` 文件、`server` `144`、`android` `115`（`22` 类）；V5 `mock` P50 推荐 `5.24 ms`、引导 `4.48 ms` | [Run #19](https://github.com/niujin66/ootd_ai/actions/runs/49106475521) |

---

## 二、 2026-12-14 最终验收新增修复与全端实测（`main @ a189187`）

### 2.1 Android 修复回归单元测试（独立纯 ASCII 目录实测）
- **修复内容**：[`TurntableStageController.kt`](../../android/app/src/main/java/com/ootd/ai/ui/TurntableStageController.kt#L109-L115) Smoothstep 平滑插值 + [`FrontendRedesignAndTurntableTest.kt`](../../android/app/src/test/java/com/ootd/ai/ui/FrontendRedesignAndTurntableTest.kt#L159-L189) 第 7 项测试。
- **执行命令**：`.\gradlew.bat :app:assembleDebug :app:testDebugUnitTest --no-daemon`
- **实测结果**：`BUILD SUCCESSFUL in 46s`，**`22` 个测试类共 `116` 项测试：`106` 通过、`10` 跳过、`0` 失败、`0` 错误**。
  - `FrontendRedesignAndTurntableTest`：**`7/7` 通过**（`0` 跳过）；
  - `skipped=10` 全部来自未打入 `assets/local-demo` 二进制模型时的 `GlbProbeTest`（`5` 跳过 / `2` 通过）与 `GlbSanitizerTest`（`5` 跳过 / `1` 通过）。

### 2.2 服务端与 54+20 模拟基准回归（`server/.venv`）
- **服务端全量单测**：
  - `.\server\.venv\Scripts\python.exe -m unittest discover -s server/tests -p "test_*.py" -v`
  - 结果：**`Ran 144 tests in 23.391s — OK (skipped=1)`**（Windows 符号链接权限跳过 1 项）。
- **54+20 规则对照评测（`OOTD_AI_MODE=mock`，目标 `shared-models/fullbody-2dgs-v5-final`）**：
  - 推荐接口（54 条）：HTTP 200 & 协议有效 `54/54 (100.0%)`、条件符合 `54/54 (100.0%)`、P50 **`4.75 ms`**、P95 `5.71 ms`、Max `16.93 ms`（**仅作 mock 规则对照**）。
  - 采集指导（20 条）：HTTP 200 & 协议有效 `20/20 (100.0%)`、条件符合 `20/20 (100.0%)`、P50 **`3.97 ms`**、P95 `5.09 ms`、Max `5.48 ms`。

### 2.3 候选签名 Release APK 产出与签名校验
- **构建命令**：`.\gradlew.bat :app:assembleRelease "-Pandroid.overridePathCheck=true" --no-daemon` -> `BUILD SUCCESSFUL in 1m 31s`
- **候选包（本地归档）**：`ootd-atelier-arm64-v8a-release-candidate-20261214.apk`
- **体积与校验**：**`54,679,200 B`**（`52.15 MiB`），`SHA-256 = ea0054492af1288d2059de03e2c48a590f90e4c71e624b026245cf8698164eb1`，`apksigner verify --verbose` **v2 + v3 签名验证通过**。
- **包内结构**：`lib/` 仅含 **`arm64-v8a`**；`assets/studio/` 含 `turntable_base.glb` 与 `turntable_rotor.glb`；`assets/local-demo/` 含 V5-final 全套 `8` 个文件。

### 2.4 远端重建全链路 HTTP + GPU 探针实测（`P0-3`）
- **实测结果**：
  - 隔离导入 `fullbody-2dgs-v5-final`：`exit 0`；`/v1/catalog?person_id=person-001` 与 `/v1/persons` 返回 `200 OK`；
  - `slot=bottom` 上传返回 **`422`**；`person-002`（无身体资产）头部嫁接返回 **`422`**；缺 `OOTD_2DGS_ROOT` 返回 **`503`**；
  - `RTX 5070 Laptop GPU` + `gs` Python 探测 `check_gpu_environment`: **`ok=True`**；
  - 真实 `17.5 MB` 环拍视频上传（`200 OK`）→ 观测任务进入 `running (stage=prepare, progress=5)` → `POST /cancel` 返回 `200 OK`，终态 `cancelled` 且**未发布任何半成品资产**；
  - 完整全流程推进任务在子进程调用 `reconstruct_head_v9.py` 创建 `raw_frames` 目录时触发 Windows `[WinError 5] 拒绝访问`（`status=failed`，未污染已发布目录），**完整出模+发布+真机试穿标为阻塞**。

### 2.5 模型资产与接缝色差深度核查（`P0-4`）
- **资产门禁**：[`export_glb_guard.py`](../../server/tools/export_glb_guard.py) -> V5-final 7 件 + studio 圆台 2 件共 **`9/9 clean`**；[`validate_asset_package.py`](../../server/validate_asset_package.py) -> `exit 0`；V5 `SHA256SUMS.txt` `8/8` 匹配。
- **展示台几何实测**：
  - `turntable_base.glb`：`962` 顶点 / `1,920` 面，直径 `0.906 m` × 高 `0.015 m`（`y ∈ [-0.075, -0.060]`）；
  - `turntable_rotor.glb`：`1,286` 顶点 / `2,562` 面，直径 `0.960 m` × 高 `0.060 m`（`y ∈ [-0.060, 0.000]`）；与控制器常量 `0.96 m` / `0.075 m` 精确吻合。
- **接缝与色差热点量化**：
  - **`top-001.glb`**：均值 `ΔE=3.35`、P95 `8.52`、Max **`15.16`**（超 12.0 共 `16/1907` 组），热点集中于左袖口/下摆（`[0.287, 1.129, 0.001]`）与左腋下（`[0.173, 1.246, 0.042]`）；另有 `16` 条非流形边、`17` 退化面。
  - **`bottom-001.glb`**：均值 `ΔE=2.88`、P95 `8.79`、Max **`25.93`**（超 12.0 共 `75/4461` 组），热点集中于左裤脚翻折缘（`[-0.180, 0.109, -0.002]`）、腰胯侧缝（`[-0.147, 0.775, 0.074]`）及大腿侧缝；法线穿入比例 `11.7%`（含双面加厚壳内层）。
  - **`outer-001.glb`**：均值 `ΔE=2.82`、P95 `8.82`、Max **`12.12`**（超 12.0 仅 **`1/1466`** 组），唯一轻微超限点位于左袖口过渡（`[0.244, 0.835, 0.022]`）；法线穿入比例 `1.6%`、`0` 非流形边。
  - **`person-001.glb`**：均值 `ΔE=3.27`、P95 `9.55`、Max `83.85`（高差主因是腰线 `y≈0.77 m` 皮肤/长裤及鞋面 UV 交界，而非颈部融合缝）。

### 2.6 新版洁净源码 ZIP 独立空白目录全栈复验（`P2`）
- **压缩包产物（本地初审归档）**：`ootd队-作品应用程序源代码.zip`（`309` 文件，`8,706,253 B`，`SHA-256 = bd714bf025afd1a56fe2ad8c684d03faa303cb9543f7c58fb710d32baaace302`）。
- **复验结论**：
  - `testzip()`：`None`（无损坏）；禁用后缀：`0`；敏感口令正则：`0` 命中；源码 `.py/.kt/.ts/.kts/.yml/.xml` 个人绝对路径硬编码：**`0` 命中**。
  - 独立空白纯 ASCII 目录实测：
    1. `python -m compileall -q server reconstruction` -> 退出码 **`0`**；
    2. `server/tests` -> **`Ran 144 tests in 9.253s — OK (skipped=2)`**（symlink + LFS GLB）；
    3. `web`: `npm ci && npx tsc --noEmit && npm run build` -> **`0` 错，built in 744ms**；
    4. `android`: `.\gradlew.bat :app:assembleDebug :app:testDebugUnitTest --no-daemon` -> **`BUILD SUCCESSFUL in 37s`**，**`22` 类 `116` 项测试、`0` 失败、`0` 错误、`10` 跳过**。

### 2.7 B 岗 `2026-12-13` 真机交付包逐项核查结果
- **交付压缩包**：B 岗 `12/13` 交付归档（`83,602,029 B`）。
- **APK 核验（`12/13` 版，早于 `12/14` `0.72` 修复）**：`54,679,200 B`，`SHA-256 = fc594e879076ab30cfa613491d72b91d116958ec6336b65a56a83a8938105a62`，`apksigner` v2+v3 通过；内置仅 `arm64-v8a`、`assets/studio/`（2 个圆台 GLB）及 `assets/local-demo/` V5-final 全套（SHA-256 逐位吻合）。
- **6 张 `1220×2656` 真机截图视觉审查结论**：
  1. `01_home_redesign.png`：灵感首页「黑与米白」实穿全身封面、单品小图与 4 个场合卡片展示清晰；
  2. `02_wardrobe_redesign.png`：数字衣橱 `6` 件分类筛选正常，`outer-001` 正确显示为「藏青连帽卫衣」V5 实拍图；
  3. `03_tryon_turntable_front.png` & `04_tryon_turntable_34view.png`：全屏试衣间圆台与脚底影棚接触影自然，正面/3/4 斜侧共轴旋转连贯，`outer-001` 正确遮盖内搭；细查 `04` 卫衣领口左侧微贴颈部阴影区（未见大块撕裂）；
  4. `05_ai_stylist_live.png`：展示搭配面板与推荐理由，但画面卡片未打印 `mock/ai` 模式标识，且理由文本提及「深蓝通勤牛仔裤」而人物所穿为米白工装裤；
  5. `06_lookbook_or_t3.png`：搭配灵感集清晰区分「我的收藏（1 套）」与「精选搭配（3 套）」。
- **真机演示录屏元数据与 7 帧关键帧审查**：
  - 参数：`1080×2400`，`74.121 fps`，`10,912` 帧，`147.22 s`（`2 分 27 秒`），`SHA-256 = a22acbd1d3a29a854b50cf98e6ebcdd51e6f61eb9d996d255aeedf50384deeff`；
  - 7 个等间隔关键帧实证覆盖：首页 → 衣橱 → 纯侧面头身与圆台轮廓 → 换 `top-002`（白色印花短袖，袖口有轻微锯齿边）→ 换 `outer-002`（深灰立领夹克）+ `bottom-002`（深蓝牛仔裤）→ 切换「暗调」深色背景 → 搭配推荐生成；未覆盖断网重启与上传云端重建过程。

### 2.8 明确阻塞与待补齐项
1. **`2026-12-14` `0.72` 修复版 APK 真机复测及遥测（`logcat`/10 分钟 PSS/断网恢复）**：`BLOCKED`（`12/13` 真机交付未附 `logcat`/`meminfo` 日志，且 `12/14` 候选 APK 待真机重测）；
2. **V5 正式目录线上真模型 `54+20` 评测（P0-2）**：`BLOCKED`（缺有效在线 `API Key` / 共享线上后端地址）；
3. **远端 GPU 完整出模并下载到手机端试穿闭环（P0-3 后半）**：`BLOCKED`（Windows `gs` 子进程 `[WinError 5]` 权限阻塞 + 录屏未覆盖 `T3`）。
