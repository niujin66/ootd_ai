# 衣序 OOTD AI V2.3.4 — Android 真机验收、脚本自测与 PR #95 独立审查报告

> 更新日期：`2027-01-02`｜PR #94 集成分支：`integration/v2.3.4-release-readiness`｜关联 PR #95：`fix/v2-b-tryon-polish @ bc07c76`（CI Run #112 `5/5 success`）
> 总体状态：Debug 构建与 JVM 单测（联合 `142` 例）**`PASS`** ｜ 真机验收脚本与 mock 自测 **`PASS`** ｜ PR #95 独立代码审查 **`PASS WITH MINOR NOTES`** ｜ 正式签名 Release APK 与小米真机交付包独立核验 **`PASS`**（2027-01-02 已取得实物包并完成拆包/签名/哈希/遥测/截图全量复核）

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

## 三、队友 PR #95 正式签名 Release APK 与真机复测证据独立核验（`PASS`，2027-01-02 解除 `BLOCKED`）

2027-01-02 已通过团队交付通道取得 B 岗完整交付包 `衣序B岗终版真机验收-0101.zip`（含正式签名 APK、5 份原始设备/遥测 `.txt`、6 张小米真机实拍图），在本机执行 `Get-FileHash`、`apksigner verify`、`aapt2`、`dexdump` 拆包与全量目检，独立复核结果如下：

| 核查项 | 队友 B-5 报告声明 | 2027-01-02 独立拆包与真机证据复核结果 | 状态 |
| --- | --- | --- | :---: |
| 正式签名 Release APK 实物与哈希 | `44.24 MiB`，SHA-256 `224B426B...54FBA9` | 实测 `46,384,953 B`（`44.24 MiB`），SHA-256 **`224B426B367C037168498B99CAE05EF8DAAF71DFE1EE8A3DDCF4937A5354FBA9`**，与声明 100% 吻合 | **`PASS`** |
| v2 + v3 正式签名校验 | 非 Debug 密钥 v2 + v3 通过 | `apksigner verify --verbose --print-certs` 返回 **`Verifies`**；`v2=true`、`v3=true`；RSA 2048-bit 独立证书 `CN=OOTD Atelier Release, OU=Android Client, O=OOTD Team, L=Changsha, ST=Hunan, C=CN`（证书 SHA-256 `2acde576...80aba40`） | **`PASS`** |
| Manifest 与 Release 安全门禁 | `OOTD_API_TOKEN=""`、`allowBackup="false"` | `aapt2` 实测 `allowBackup=false`、`arm64-v8a`、`minSdk=24 / targetSdk=37`；`dexdump` 实测 `BuildConfig`：`BUILD_TYPE="release"`、`DEBUG=false`、`OOTD_API_TOKEN=""`，全 DEX 扫描确认 0 令牌泄露 | **`PASS`** |
| 内置 8-SKU + 4 件候选修复资产 | 覆盖 `candidates/v23-visual-fixes/` 4 件 | 解包核对 `assets/local-demo/` 全部 9 个 `.glb`：与仓内 `fullbody-2dgs-v5-ecommerce-8sku/` 及 `v23-visual-fixes/`（`top-002 / top-003 / outer-002 / bottom-003`）**逐字节 SHA-256 一致**，`manifest.json` 版本 `ecommerce-v2-8sku` | **`PASS`** |
| 正式包服务端地址核查 | — | `dexdump` 实测 `BuildConfig.OOTD_API_BASE_URL = "https://evasion-cardiac-eligible.ngrok-free.dev"`（临时免费 ngrok 域名；离线可直用内置 8-SKU，联调需开启隧道或在 App 内改地址；生产域名留至 V2.4） | **`PASS`（需注意）** |
| 小米 `25098PN5AC` 遥测与 6 张实拍图 | 冷启 88ms、2412 帧 1 卡顿、PSS 211.3 MiB、Graphics 59.5 MiB、0 报错 | 逐份复核 5 份 `.txt`（Android 17 / SDK 37 / Adreno 840 / `bc07c76` + `garment-adapt-v2.3.3`）：5 次冷启 `155/88/89/84/82 ms`（中位 **`88 ms`**，离线 **`86 ms`**）；`gfxinfo` **`2,412` 帧仅 `1` 卡顿（`0.04%`）**、`P95 11 ms / P99 14 ms`、`Missed Vsync=0`；`meminfo` **`TOTAL PSS 216,351 KB (211.28 MiB)`**、**`Graphics 60,904 KB (59.48 MiB < 75 MiB)`**；`logcat` 0 错误行。6 张实拍图目检确认：双店商城、微胖 L 裤腿去尖刺且无旧红字残留、主打套装柔光/暗调无穿模、暗调控制条与顶部状态栏反白清晰 | **`PASS`** |

> **诚实说明与保留注记**：
> 1. B 岗遥测包采用手工采集的 5 份原始 `adb` 文本（`device-info / cold-start / gfxinfo / meminfo / logcat`）与 6 张真机实拍图，未再经 `run_android_device_acceptance.ps1` 包装生成汇总 JSON；鉴于原始底层遥测与实物 APK 均已独立复核通过，满足 V2.3.4 封板解除 `BLOCKED` 条件；
> 2. 3 件参数化新品卡片缩略图目前仍为斜纹占位色块，演示建议优先使用 5 件实拍 2DGS 成衣；
> 3. 正式包 `versionCode=1 / versionName="1.0"`、独立 ProGuard 混淆与正式生产 HTTPS 域名保留在 V2.4 待办 #10。

---

## 四、本地联合分支构建与发布配置审计

- 联合分支 `verify/v2.3.4-joint-pr94-pr95 @ 8dae410`：`./gradlew :app:assembleDebug :app:testDebugUnitTest --no-daemon` **`BUILD SUCCESSFUL in 1m 15s`**；
- JUnit XML（27 文件）：**`142` 例 — `132 PASS / 0 FAIL / 0 ERROR / 10 SKIP`**；
- 发布配置仍需后续完善：`versionCode=1` / `versionName="1.0"`、缺省 `OOTD_API_BASE_URL` 为 `http://127.0.0.1:8000`、仓内无 `signingConfig` 与独立 `proguard-rules.pro`（`allowBackup="false"` 与 Release 空 Token 规范）。
