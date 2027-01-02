# 衣序 OOTD AI V2.3.4 — 封板前全量集成与发布就绪度总报告

> 更新日期：`2027-01-02`｜目标封板日：`2027-01-02`
> 主线基线：`origin/main @ 21a17b853e7357d3ad0f2f77dc4f5f15550b6925`｜PR #94 分支：`integration/v2.3.4-release-readiness`｜关联 PR #95：`fix/v2-b-tryon-polish @ bc07c76`
> **综合决策：按最终封板指令合入 PR #94 → 关闭重复 PR #91 → 合入 PR #95 → 冻结 V2.3.4 代码基线（代码冻结不等同于正式商业发布；外部阻塞项诚实保留）**

---

## 一、本轮 Codex 独立复核整改闭环状态

| 复核项 | 状态 | 实际证据 |
| --- | :---: | --- |
| Web 切换模型/视频建档/重复编辑未保存保护 | **`PASS`** | Commit `8d436dc` + 浏览器回归 `7/7 PASS`（`r1_cross_slot_cancel.png`、`r4`） |
| 非法尺码 JSON 类型（如 `[108]`）严格拦截 + `step="0.1"` + `badInput` | **`PASS`** | `sizeChartEditor.ts` 严格白名单 + 正则；`r2_array_json_rejected.png` |
| Web 单测接入 GitHub Actions Node 20 CI | **`PASS`** | `web/scripts/run-unit-tests.mjs`（esbuild 零新增依赖）`7/7 通过`，CI Node v20.20.2 实跑 `# pass 7 / # fail 0` |
| Android 真机验收脚本误报修复与 18 组 Mock ADB 测试 | **`PASS`** | `android/tools/run_android_device_acceptance.ps1` + `test_android_device_acceptance.ps1`：`PARSE_ERRORS=0`、本地 **`18/18 PASS`**（`outputs/v234-release-readiness/mock_adb_v2_18cases/`），已接入 CI `android-build-and-test` |
| PR #95 独立代码审查 | **`PASS`** | 仅改 4 个 Android 文件；非阻塞微瑕归入 V2.4 待办 |
| PR #95 正式签名 APK 与小米真机证据核查 | **`PASS`** | 2027-01-02 已取得 B-5 交付包独立复核：APK SHA-256 `224B426B...54FBA9`、`apksigner` v2+v3 正式证书、`OOTD_API_TOKEN=""`、`allowBackup="false"`、9/9 内置 GLB 逐字节匹配、小米 `25098PN5AC` 5 份遥测与 6 张实拍图全项属实 |
| 联合分支（PR #94 + #95 @ `8dae410`）全量实跑（复用说明） | **`PASS`** | 本轮仅改 `android/tools/`、`ci.yml` 与文档；算法/服务端/Web/正式模型相对 `8dae410` **零新增修改** |
| `body-generation-fit-report.md` 第 99 行过时表述 | **`PASS`** | 已修正为 `/v1/garments/adapt` + `cache-v2.3.3` 运行时自适应真实说明 |

---

## 二、联合验证全量实跑口径（精准区分通过/跳过/兼容分级）

| 测试/门禁 | 状态 | 实测精确结果（`outputs/v234-joint-regression/` & CI） |
| --- | :---: | --- |
| GLB LFS / Guard / Validate / 候选死字节 | `PASS` | `checked=19 errors=0`；8-SKU `9/9`、body `3/3`、cand `4/4`；`CANDIDATE_MANIFEST_SHA_DEADBYTE_OK (4/4)` |
| Web 尺码单测 / TS / 生产构建 | `PASS` | **`7/7 通过`**、`tsc=0`、`vite build=0` |
| Android 联合版 Debug 构建 & JVM 单测 | `PASS` | `BUILD SUCCESSFUL in 1m 15s`；共 **`142` 例 = `132 通过` + `10 跳过` + `0 失败`**（不把跳过计入通过） |
| GitHub Actions Server 全量单测 | `PASS` | 共 **`233` 例 = `232 通过` + `1 跳过` + `0 失败`**（PR #94 Run #114） |
| 本地联合 Server 原始全量日志 | `PARTIAL` | 并发高负载下为 **`1 failure / 1 error / 1 skipped`**（failure/error 均来自 `test_cancel_running_subprocess_tree_and_cleanup_work_dir_and_ttl` 同一用例）；单跑 `test_reconstruct_jobs_api.py` **`14/14 通过`，但存在 `ResourceWarning`**（已列入 V2.4 技术债） |
| Reconstruction CPU 单测 | `PASS`（CI） | Ubuntu CI `Ran 53 tests — OK (skipped=3)`（`test_bottom_spike_guard` 与 `test_layered_outfit_math` 实跑 `ok`）；本地 7 个无 PIL 模块 `39` 例（`38 通过 / 1 跳过`） |
| 12 组严格 HTTP 双跑 | `PASS` | 鉴权 `401/401/200`；`orig` `12/12 MATCH`；`cand` `12/12 MATCH` |
| 96 组单件适配（原版 8-SKU，`--reparse-glb`） | `PASS` | 平均穿模率 **`1.15%`**，其中 **`4` 组超过 `5%`**，最大 **`14.19%`**，`report_vs_reparse_diff=0.0%` |
| 24 组推荐尺码（原版 8-SKU，`--reparse-glb`） | `PASS` | 平均穿模率 **`0.72%`**，最大 **`2.36%`**（`>5%=0`），`report_vs_reparse_diff=0.0%` |
| 288 组叠穿双跑 & Case 07 / 08 | `PASS` | 原版 `105/97/86`；候选 **`110 正常 / 89 警告 / 89 不兼容`**（成功执行不代表全部兼容）；Case 07 `1.12% → 1.88% none`；Case 08 `5.97% incompatible` |
| 19 组八视角光栅验证 | `PASS` | 19/19 `worst_inner_saer ≤ 0.00020`（`0.02%`，16 组 `0.00000`） |
| AI 搭配推荐与引导闭环 | `PASS` | 离线单测 `56/56 通过`；mock `54/54` & `20/20`；溯源 `12/27` 真实 `hy4-flash` `90/90`（P95 `3.74s`） |
| **Android 真机与正式签名 APK 独立核验** | **`PASS`** | 2027-01-02 拆包与真机证据复核通过（`224B426B...54FBA9`、冷启 88ms/离线 86ms、2412 帧 1 卡顿 0.04%、P95 11ms、PSS 211.28 MiB、Graphics 59.48 MiB、0 报错；详见 `V234_ANDROID_DEVICE_ACCEPTANCE.md` 第三节；临时 ngrok 默认域名与 ProGuard 保留至 V2.4 #10） |
| **一手商户访谈与真人试穿主观评价** | **`BLOCKED`** | 淘宝触达 6 家有效样本 `0`（`TOUCH-LOG.md`）；`simulated/` 均标 `SIMULATED` |
| **认证与隐私分支（`feat/v2-auth-privacy-system`）** | **`PASS`（2027-01-02 V2.4 拆分支已闭环）** | 三项 P0 与全部中危安全隐患已修复并补齐 `test_08..test_12`，默认商家邀请码 `OOTD_AI_MERCHANT`，已拆分为 PR-A/B/C/D 逐一过测合并至 `main @ 640721a`（详见 [`V24_INTEGRATION_AND_RELEASE_REPORT.md`](V24_INTEGRATION_AND_RELEASE_REPORT.md)） |

---

## 三、V2.4 待办事项归档（本轮不开发）

1. `bottom-003` 裤腰局部收缩实验（`-10 mm` 候选）。
2. `top-002` 大码（XL）腋下人体穿出修复。
3. `outer-002` 限幅平滑（解决 `143.937 mm` 异常位移）。
4. Android 和 Web 个别商品名称统一（`bottom-003`「九分」、`top-002` `shortName`）。
5. Android 状态栏原始状态恢复（`DisposableEffect` 保存进入前状态）。
6. Windows 后台任务资源释放（消除 `test_reconstruct_jobs_api.py` `ResourceWarning` 与高负载时序抖动）。
7. ~~认证与隐私系统拆分及安全整改（继续隔离 `feat/v2-auth-privacy-system`）~~ → **已于 `2027-01-02` 完成 P0/中危整改并拆分为 PR-A/B/C/D 合并至 `main @ 640721a`**（详见 [`V24_INTEGRATION_AND_RELEASE_REPORT.md`](V24_INTEGRATION_AND_RELEASE_REPORT.md) 与 [`V234_AUTH_PRIVACY_REVIEW.md`](V234_AUTH_PRIVACY_REVIEW.md) 第四节）。
8. 真实商户调研（线下实体店/熟人转介 ≥ 3 份）。
9. 真人试穿评价（≥ 5 名志愿者主观量表）。
10. 正式签名包与真机压力验证（含 `versionCode/versionName`、ProGuard、真实 HTTPS 服务地址）。
