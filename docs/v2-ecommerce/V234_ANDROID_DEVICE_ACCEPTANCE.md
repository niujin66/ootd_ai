# 衣序 OOTD AI V2.3.4 — Android 真机验收、脚本自测与 PR #95 独立审查报告

> 更新日期：`2026-12-30`｜PR #94 集成分支：`integration/v2.3.4-release-readiness`｜关联 PR #95：`fix/v2-b-tryon-polish @ bc07c76`（CI Run #112 `5/5 success`）
> 总体状态：Debug 构建与 JVM 单测（联合 `142` 例）**`PASS`** ｜ 真机验收脚本与 mock 自测 **`PASS`** ｜ PR #95 独立代码审查 **`PASS WITH MINOR NOTES`** ｜ 本地真机实测与正式签名包独立核验 **`BLOCKED`**

---

## 一、Android 真机验收脚本误报修复与 18 组 Mock ADB 自动测试（`PASS`）

Codex 于 `2027-01-02` 独立复核发现旧版脚本在 `health_status=UNREACHABLE`、`pidof` 为空、`gfxinfo` 失败、`logcat` 未按 PID 限定时仍返回 `PASS (0)`，且首轮临时目录 `mock_adb_test/` 因 ASCII `.cmd` 中文路径编码损坏导致 6 组原始 JSON 为 `FAIL`。

本轮已彻底重写通用参数化脚本 **`android/tools/run_android_device_acceptance.ps1`**（兼容 Windows PowerShell 5.1 与 Ubuntu `pwsh`，同步副本至 `outputs/v234-release-readiness/run_android_device_acceptance.ps1`），并保留原失败现场（标注 `SUPERSEDED_BY_V2.md`）：

### 已落实的关键修复
- 区分 `-Mode online / offline`：`online` 下本机 `/health` 不可达立即 **`BLOCKED (exit 2)`**；记录 `api_config_source = "cli_parameter_unverified_in_apk"`；`localhost` 配置并验证 `adb reverse` 后尝试设备侧探测，如实区分本机健康与设备侧可达；
- 完整 Activity 类名统一拼接为 `package/activity` 并正则校验；严格检验 `am start -W` 退出码与输出；轮询有效数字 PID 并做短时闪退检测，失败立即停止，**严禁仅凭截图成功判启动成功**；
- `dumpsys meminfo` / `gfxinfo` 严禁 `-AllowFailure` 吞错并校验有效指标；
- 无有效 PID 严禁跑 `logcat`（禁止退化为全设备日志），必传 `--pid` 与 `-t` 且不清空全局日志，失败必报 `FAIL`；
- 统一四级状态：`PASS (0)`（含人工确认/`-ManualChecksCompleted`）、`PARTIAL (4)`（自动采样完成但 `-NonInteractive` 未完成人工压力与视觉验收）、`BLOCKED (2)`、`FAIL (1)`（多设备未指定 `-Serial` 为 `3`）。

### 18 组可复现 Mock ADB 测试（`outputs/v234-release-readiness/mock_adb_v2_18cases/`）
- 测试脚本已入仓：**`android/tools/test_android_device_acceptance.ps1`**，并已接入 **`.github/workflows/ci.yml` 的 `android-build-and-test` job**（Ubuntu `pwsh` 真实执行）；
- 汇总报告 `summary_report.json` / `summary_report.md` **100% 由各场景原始 JSON 与实际退出码自动聚合生成**；
- Windows PowerShell 5.1 实测：**Parser `0` 错误**、**`18/18 PASS (failed=0)`**：
  - `01_no_device (2/BLOCKED)`、`02_offline (2/BLOCKED)`、`03_unauthorized (2/BLOCKED)`、`04_multi_device (3/FAIL)`、`05_install_fail (1/FAIL)`、`06_pkg_mismatch (1/FAIL)`、`07_full_activity_name (0/PASS, com.ootd.ai/com.ootd.ai.MainActivity)`、`08_backend_unreachable (2/BLOCKED)`、`09_reverse_fail (1/FAIL)`、`10_no_pid_after_start (1/FAIL, 无 logcat/dumpsys)`、`11_crash_after_start (1/FAIL, 无 logcat/dumpsys)`、`12_gfxinfo_fail (1/FAIL)`、`13_meminfo_fail (1/FAIL)`、`14_logcat_fail (1/FAIL)`、`15_log_redaction (0/PASS, noLeak/hasPid/noClear)`、`16_chinese_and_space_path (0/PASS, png_magic=True)`、`17_full_pass_with_manual (0/PASS)`、`18_noninteractive_partial (4/PARTIAL, auto=True/stress=False/manual=False)`。

---

## 二、PR #95（`fix/v2-b-tryon-polish @ bc07c76`）独立代码审查

PR #95 仅修改 4 个 Android 文件（`+55 / -13`），未触及 `server/`、`reconstruction/`、`web/`、`docs/` 或 LFS 资产；CI Run #112 已 `5/5 success`。

### 2.1 Android 与 Web 8-SKU 商品名称逐项对照
基准：`docs/v2-ecommerce/catalog-v2-8products.json` vs `web/src/catalog.ts` vs PR #95 `GarmentUiCatalog.kt`。

| `asset_id` | 官方商城名 (`catalog-v2-8products.json`) | Web `shortName` (`miniName`) | PR #95 Android `shortName` (`miniName`) | 一致性备注 |
| --- | --- | --- | --- | --- |
| `top-001` | 炭黑重磅高密短袖 T 恤 | 炭黑重磅短袖 (`炭黑短袖`) | 炭黑重磅短袖 (`炭黑短袖`) | 一致 |
| `top-002` | 浅灰白极简印花圆领短袖 | 浅灰印花 T (`印花白 T`) | **印花白 T** (`印花白 T`) | 轻微差异（`shortName`） |
| `top-003` | 雾霾蓝牛津纺长袖休闲衬衫 | 雾霾蓝牛津纺衬衫 (`雾霾蓝衬衫`) | 雾霾蓝牛津纺衬衫 (`雾霾蓝衬衫`) | 一致（修复旧名） |
| `outer-001` | 藏青重磅连帽套头卫衣 | 藏青连帽卫衣 (`藏青卫衣`) | 藏青连帽卫衣 (`藏青卫衣`) | 一致（去 `2DGS` 标签） |
| `outer-002` | 深灰防风立领拉链工装夹克 | 深灰拉链夹克 (`深灰夹克`) | 深灰拉链夹克 (`深灰夹克`) | 一致 |
| `bottom-001` | 米白直筒多袋工装长裤 | 米白工装裤 (`米白工装`) | 米白工装裤 (`米白工装`) | 一致 |
| `bottom-002` | 深靛蓝水洗直筒牛仔裤 | 靛蓝牛仔裤 (`靛蓝牛仔`) | 靛蓝牛仔裤 (`靛蓝牛仔`) | 一致 |
| `bottom-003` | 炭灰垂感九分微阔休闲西裤 | **炭灰九分休闲西裤** (`炭灰西裤`) | **炭灰休闲西裤** (`炭灰西裤`) | **轻微差异**：少「九分」二字 |

### 2.2 关键代码风险核查
1. **`outer-001` 旧目录回归评估**：`isV5Catalog` 新增 `catalogVersion.contains("ecommerce", ignoreCase = true)`。对于旧版 V4 开襟外套目录（不含 `v5`、`ecommerce` 且 label 不含「卫衣/连帽/2DGS」），仍走 `else` 分支显示「藏青开襟外套」，**无旧目录回归**。
2. **`TryOnScreen.kt` 状态栏 `DisposableEffect`**：`onDispose` 硬编码恢复 `isAppearanceLightStatusBars = true`，**未保存并恢复进入页面前的真实状态**（如若宿主前页为深色主题，离开时会闪回深色图标）。建议后续微优化为 `val previous = insetsController?.isAppearanceLightStatusBars; onDispose { previous?.let { insetsController.isAppearanceLightStatusBars = it } }`；当前浅色主框架下功能正常。
3. **`TryOnViewModel.kt` 清理 `garmentError`**：`commitStagedOutfit` 仅在整套原子提交成功且 `expectedGen == adaptationGeneration` 时置 `garmentError = null`，不会误清其他独立页面的错误，也不会在过期异步回调中清错；唯一需留意的是若存在「并发非阻塞警告提示」共用 `garmentError`，成功提交会一并清掉。
4. **新增单测 `commitStagedOutfitClearsStaleGarmentErrorAfterRetry`**：确实覆盖了「失败产生 `garmentError` → 重试成功整套提交 → `garmentError == null` 且摘要更新」路径，联合分支已实跑通过（**142 例：`132 PASS / 0 FAIL / 0 ERROR / 10 SKIP`**）。

> **审查结论**：**`PASS WITH MINOR NOTES`**（无阻塞性缺陷，建议后续小补丁统一 `bottom-003`「九分」/ `top-002` `shortName` 并保存状态栏进入前真实状态）。

---

## 三、队友 PR #95 正式签名 Release APK 与真机复测证据核查

在本地工作区、交付归档目录（`D:\软创文件` 递归扫描全部 `.apk`）及 GitHub Actions Artifacts（`ARTIFACTS_COUNT=0`）中排查结果如下：

| 核查项 | 队友 PR #95 报告声明 | 本地 / GitHub 独立核查结果 | 状态 |
| --- | --- | --- | :---: |
| 小米 `25098PN5AC` 真机复测 | 领口正常、暗调状态栏反白、0 报错 | 本机无连接设备，仓库与 Actions 无截图/录屏/logcat 附件 | **`BLOCKED`** |
| 正式签名 Release APK | `44.24 MiB`，SHA-256 `224B426B367C037168498B99CAE05EF8DAAF71DFE1EE8A3DDCF4937A5354FBA9` | 本地递归找到 9 个 APK，**均不匹配**该 SHA-256（最新本地归档为 `12/14` `54,679,200 B` `EA005449...`） | **`BLOCKED`** |
| v2 + v3 签名校验 | 声明通过 | 未获得 APK 文件，无法执行 `apksigner verify` 独立复验 | **`NOT_TESTED`** |
| 打包所用 Git SHA / 内置 4 件候选资产 | 声明内置 `candidates/v23-visual-fixes/` | 未获得 APK 文件，无法解包核对 `assets/` 哈希 | **`NOT_TESTED`** |
| 正式包服务端地址与网络可达性 | 未在 PR 正文披露 | 待队友提供非机密配置说明 | **`NOT_TESTED`** |

> **诚实边界**：严禁将队友 PR 描述自述直接升级为独立验收 `PASS`。**如需完成独立复验，请队友仅提供以下最小非机密证据**（严禁索要或上传 `.jks` 私钥、keystore 密码或 API Key）：
> 1. 正式签名 APK 文件（通过团队安全共享通道）；
> 2. 打包时的 `git rev-parse HEAD` 输出与 `apksigner verify --verbose --print-certs` 文本输出；
> 3. Release 包内置 `OOTD_API_BASE_URL` 域名及一次 `/health` 返回示例；
> 4. 真机运行 `android/tools/run_android_device_acceptance.ps1` 生成的 `acceptance_summary.md`、截图与脱敏 `logcat_redacted.txt`。

---

## 四、本地联合分支构建与发布配置审计

- 联合分支 `verify/v2.3.4-joint-pr94-pr95 @ 8dae410`：`./gradlew :app:assembleDebug :app:testDebugUnitTest --no-daemon` **`BUILD SUCCESSFUL in 1m 15s`**；
- JUnit XML（27 文件）：**`142` 例 — `132 PASS / 0 FAIL / 0 ERROR / 10 SKIP`**；
- 发布配置仍需后续完善：`versionCode=1` / `versionName="1.0"`、缺省 `OOTD_API_BASE_URL` 为 `http://127.0.0.1:8000`、仓内无 `signingConfig` 与独立 `proguard-rules.pro`（`allowBackup="false"` 与 Release 空 Token 规范）。
