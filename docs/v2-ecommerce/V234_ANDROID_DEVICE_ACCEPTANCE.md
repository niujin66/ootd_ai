# 衣序 OOTD AI V2.3.4 — Android 真机验收、脚本自测与 PR #95 独立审查报告

> 更新日期：`2026-12-30`｜PR #94 集成分支：`integration/v2.3.4-release-readiness`｜关联 PR #95：`fix/v2-b-tryon-polish @ bc07c76`（CI Run #112 `5/5 success`）
> 总体状态：Debug 构建与 JVM 单测（联合 `142` 例）**`PASS`** ｜ 真机验收脚本与 mock 自测 **`PASS`** ｜ PR #95 独立代码审查 **`PASS WITH MINOR NOTES`** ｜ 本地真机实测与正式签名包独立核验 **`BLOCKED`**

---

## 一、Android 真机验收脚本修复与三项自测（`PASS`）

Codex 复核指出原临时脚本 `run_android_device_acceptance.ps1` 第 70 行存在 7 条 PowerShell 正则解析错误。本轮已彻底重写为通用参数化脚本并归档入仓：**`android/tools/run_android_device_acceptance.ps1`**（零硬编码个人路径，同时同步副本至 `outputs/v234-release-readiness/run_android_device_acceptance.ps1`）。

### 已落实的关键能力
- 单引号正则零引号转义错误；自动发现 `adb.exe`（`-AdbPath` → `PATH` → `ANDROID_HOME` → `ANDROID_SDK_ROOT` → `%LOCALAPPDATA%\Android\Sdk\platform-tools`）；
- 检测 `offline`、`unauthorized`、`no permissions`、多设备（未传 `-Serial` 拒退 exit `3`）及无设备（exit `2` + `BLOCKED` 摘要）；
- 所有关键 ADB 调用严格校验 `$LASTEXITCODE`；`install -r` 未返回 `Success` 立即中止；
- 校验 APK 字节数、SHA-256、包名与入口 Activity（自动查找 `aapt2` 或回退 `resolve-activity`）；
- 检查后端 `/health`；针对 `127.0.0.1`/`localhost` 配置 `adb reverse` 并经 `adb reverse --list` 验证真实端口；
- 二进制安全截图（`Process.StandardOutput.BaseStream` 直写 PNG 并校验 `89 50 4E 47` 魔数）；
- 冷启动前 `am force-stop` 并确认进程已退出；**不清空全局设备 logcat**，按启动时间与 PID 采集并在内存脱敏（`Bearer` / `Authorization` / `api_key` / `token` / `password` / `secret` / `Cookie`）；
- 自动输出 `acceptance_summary.json` 与 `acceptance_summary.md`。

### 三项实测结果（日志：`outputs/v234-release-readiness/ps1_self_test.log`）
1. **PowerShell Parser 校验**：仓库版与副本均为 **`PARSE_ERRORS=0`**。
2. **真实未连机退出路径**：`REAL_UNPLUGGED | exit=2 | overall=BLOCKED | reason=未检测到已授权的 Android 真机`。
3. **Mock ADB 6 场景实测**：
   | 场景 | 退出码 | 判定状态 | 关键核验 |
   | --- | :---: | :---: | --- |
   | `none` | `2` | `BLOCKED` | 未检测到已授权的 Android 真机 |
   | `offline` | `2` | `BLOCKED` | 检测到 offline 设备：`DEV001` |
   | `unauthorized` | `2` | `BLOCKED` | 检测到未授权设备：`DEV001` |
   | `multi` | `3` | `FAIL` | 检测到多台在线设备，拒绝盲选 |
   | `install_fail` | `1` | `FAIL` | `INSTALL_FAILED_USER_RESTRICTED` 立即中止 |
   | `success` | `0` | `PASS` | `png_magic=True (70B)`、`reverse=VERIFIED_tcp:8000`、`log_no_leak=True` |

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
