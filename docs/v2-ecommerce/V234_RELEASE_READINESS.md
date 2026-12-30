# 衣序 OOTD AI V2.3.4 — 封板前全量集成与发布就绪度总报告

> 更新日期：`2026-12-30`｜目标封板日：`2027-01-02`
> 主线基线：`origin/main @ 21a17b853e7357d3ad0f2f77dc4f5f15550b6925`｜PR #94 分支：`integration/v2.3.4-release-readiness`｜关联 PR #95：`fix/v2-b-tryon-polish @ bc07c76`
> **综合决策：`CONDITIONAL GO`（建议按先 PR #94 后 PR #95 的顺序经人工复核合并并冻结 V2.3.4 代码基线；外部阻塞项如实披露，不得冒充已验收）**

---

## 一、本轮 Codex 独立复核整改闭环状态

| 复核项 | 状态 | 实际证据 |
| --- | :---: | --- |
| Web 切换模型/视频建档/重复编辑未保存保护 | **`PASS`** | Commit `8d436dc` + 浏览器回归 `7/7 PASS`（`r1_cross_slot_cancel.png`、`r4`） |
| 非法尺码 JSON 类型（如 `[108]`）严格拦截 + `step="0.1"` + `badInput` | **`PASS`** | `sizeChartEditor.ts` 严格白名单 + 正则；`r2_array_json_rejected.png` |
| Web 单测接入 GitHub Actions Node 20 CI | **`PASS`** | `web/scripts/run-unit-tests.mjs`（esbuild 零新增依赖）`7/7 PASS`，已接入 `.github/workflows/ci.yml` |
| Android 真机验收脚本修复与自测 | **`PASS`** | `android/tools/run_android_device_acceptance.ps1`：`PARSE_ERRORS=0`、6 场景 mock ADB 与未连机实测全部通过 |
| PR #95 独立代码审查 | **`PASS WITH MINOR NOTES`** | 仅改 4 个 Android 文件；指出 `bottom-003`「九分」/ `top-002` `shortName` 与状态栏 `onDispose` 恢复前态两处非阻塞微优化 |
| PR #95 正式签名 APK 与小米真机证据核查 | **`BLOCKED`** | 本地 9 个 APK 均不匹配 `224B426B...`，Actions Artifacts 为 0；已列最小非机密核验清单 |
| 联合分支（PR #94 + #95 @ `8dae410`）**全量实际重跑** | **`PASS`** | GLB 门禁、Web、Android `142` 例、HTTP `12/12` 双跑、`96/24/288`、19 组光栅、Case 07/08 均已实际重新执行 |
| `body-generation-fit-report.md` 第 99 行过时表述 | **`PASS`** | 已修正为 `/v1/garments/adapt` + `cache-v2.3.3` 运行时自适应真实说明 |

---

## 二、联合验证全量实跑汇总（`verify/v2.3.4-joint-pr94-pr95 @ 8dae410`）

| 测试/门禁 | 状态 | 本轮实测结果（`outputs/v234-joint-regression/`） |
| --- | :---: | --- |
| GLB LFS / Guard / Validate / 候选死字节 | `PASS` | `checked=19 errors=0`；8-SKU `9/9`、body `3/3`、cand `4/4`；`CANDIDATE_MANIFEST_SHA_DEADBYTE_OK (4/4)` |
| Web 单测 / TS / 生产构建 | `PASS` | `npm run test:unit` **`7/7 PASS`**、`tsc=0`、`vite build=0` |
| Android Debug 构建 & JVM 单测 | `PASS` | `BUILD SUCCESSFUL in 1m 15s`；27 文件 **`142` 例（`132 PASS / 0 FAIL / 10 SKIP`）** |
| Server 全量单测（233 例） | `PASS`（注） | 并发高负载下 `test_cancel_running_subprocess_tree...` 出现 1 例时序抖动（其余 232 例 `ok`），**单跑复测 `test_reconstruct_jobs_api.py` `14/14 OK (4.955s)`**；以 PR #94 Ubuntu CI 233 例再核验 |
| Reconstruction CPU 单测 | `PARTIAL`（本地） | 本地 7 个无 PIL 模块 **`Ran 39 tests — OK (skipped=1)`**（含 `test_bottom_spike_guard` & `test_interview_summary` 7/7）；`test_layered_outfit_math` 本地缺 PIL 标 `NOT_TESTED`，由 Ubuntu CI 实跑 `ok` |
| 12 组严格 HTTP 双跑 | `PASS` | 鉴权 `401/401/200`；`orig` `12/12 MATCH`；`cand` `12/12 MATCH` |
| 96 组单件适配 / 24 组推荐（`--reparse-glb`） | `PASS` | `MATRIX-96` 均值 `1.15%`；`RECOMMENDED-24` 均值 `0.72%`、最大 `2.36%`（`>5%=0, low=0`），`report_vs_reparse_diff=0.0%` |
| 288 组叠穿双跑 & Case 07 / 08 | `PASS` | 原版 `105/97/86`；候选 **`110/89/89`**；Case 07 `1.12% → 1.88% none`；Case 08 `5.97% incompatible` |
| 19 组八视角光栅验证 | `PASS` | 19/19 `worst_inner_saer ≤ 0.00020`（`0.02%`，其中 16 组 `0.00000`） |
| AI 搭配推荐与引导闭环 | `PASS` | 离线单测 `56/56 OK`；mock `54/54` & `20/20`；溯源 `12/27` 真实 `hy4-flash` `90/90`（P95 `3.74s`） |
| **Android 真机与正式签名 APK 独立核验** | **`BLOCKED`** | 无连接设备且未取得队友 `224B426B...` APK 实物 |
| **一手商户访谈与真人试穿主观评价** | **`BLOCKED`** | 淘宝触达 6 家有效样本 `0`（`TOUCH-LOG.md`）；`simulated/` 均标 `SIMULATED` |
| **认证与隐私分支（`236e615`）** | **`BLOCKED`** | 范围混杂 155 文件 + 3 项高危安全隐患，暂缓至 V2.4 拆分支 |

---

## 三、推荐合并顺序与封板判断

1. **先复核合并 PR #94**（`integration/v2.3.4-release-readiness` → `main`），确认 GitHub Actions 5/5 全绿且 Node 20 实跑 `npm run test:unit` 7/7 PASS；合入后归档关闭重复的 PR #91。
2. **再复核合并 PR #95**（`fix/v2-b-tryon-polish` → `main`，已验证与 PR #94 零冲突、联合全量回归通过；后续小补丁统一 `bottom-003`「九分」/ `top-002` `shortName` 与状态栏恢复前态）。
3. **继续隔离 `feat/v2-auth-privacy-system`** 至 V2.4 拆分准入。
4. **建议在 PR #94 与 PR #95 合并后冻结 V2.3.4 代码基线**（现场演示可使用 Web 或已验证 Debug APK；正式签名包对外分发与比赛真实调研材料仍须按阻塞清单补齐后方可去除 `CONDITIONAL` 限定）。
