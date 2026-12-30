# 衣序 OOTD AI V2.3.4 — 交付移交与回滚手册

> 交付日期：`2026-12-30`｜唯一主集成工作区：`C:\ootd_v234_release`｜分支：`integration/v2.3.4-release-readiness`
> 主仓库：`D:\软创文件\ootd_ai`（`main` 已 ff 至 `21a17b853e7357d3ad0f2f77dc4f5f15550b6925`，工作区干净）

---

## 一、提交清单（相对 `origin/main @ 21a17b8`）

1. **`5cdaae2`** — `feat(v2-b): 美化 Web 商家工作台与试衣间布局，尺码表可视化并清理技术代码文案`（cherry-pick 自 PR #91 `00894e1`，保留原作者 `Journey668`）
2. **`047a83c`** — `fix(web): harden merchant size chart validation, dirty guard, and user-facing copy`（尺码表可靠性加固、快照恢复修复、`1024×768` 重叠修复及 `sizeChartEditor.test.ts`）
3. **Commit 3（本次）** — `docs(v2.3.4): add release readiness, web/3D/SML/AI/auth/competition acceptance reports`（9 份 `docs/v2-ecommerce/V234_*.md` 正式验收报告）

---

## 二、旧 Worktree 归档条件审计（均未删除，保留现场）

| Worktree 路径 | 当前 Commit | 相对 `main @ 21a17b8` | 工作区状态 | 归档建议 |
| --- | --- | --- | :---: | --- |
| `C:\ootd_v232_integration` | `7d14159` | `ahead 0 / behind 29` | 干净零未跟踪 | **可归档清理**（有效提交均已合入 `main`） |
| `C:\ootd_v233_recovery` | `52e509c` | `ahead 0 / behind 13` | 干净零未跟踪 | **可归档清理**（PR #90 已合入 `main`） |
| `C:\ootd_v233_integration` | `154c0ee` | `ahead 6 / behind 28` | 干净零未跟踪 | **暂保留**（含 6 个历史对照提交，确认无需回溯后再清理） |

---

## 三、本地派生证据目录（未入 Git）

- `D:\软创文件\ootd_ai\outputs\v234-release-readiness\`
  - `web_screenshots\`（18 张 PNG，含 3 张修复复测图 `fix1_invalid_json.png`、`fix1_recovered.png`、`fix2_vp_1024x768.png`）
  - `sml_reality\sml_reality_report.json` + 24 份适配导出 GLB
  - `visual_8view\`（10 张 8 视角离线光栅拼图）
  - `experiments\bottom003_waist\`（对比图 + 3 份实验 GLB）
  - `experiments\top002_armpit\`（人体穿出诊断图）
  - `experiments\outer002_smooth\`（平滑实验 GLB + Case 07 对比 JSON）
  - `http-orig-12\`、`http-cand-12\`（严格 HTTP 12 组双跑证据）
  - `server_tests_full.log`、`android_build.log`、`recon_cpu_8mods.log`
  - `run_android_device_acceptance.ps1`（真机一键采样脚本）

---

## 四、可验证回滚方案

- 若本 PR 合入后需紧急回滚 Web 商家工作台改版与尺码表加固，仅需 `git revert` 对应提交（算法、服务端接口、数据库表结构与所有 3D GLB 模型资产均 **`ZERO_CHANGES`**，回滚零数据迁移风险）。
- 本轮验证启动的临时进程（`8024` / `5184`）已全部关闭释放。

---

## 五、V2.4 后续演进建议（不阻塞本轮封板）

1. 按 `V234_AUTH_PRIVACY_REVIEW.md` 拆解并安全加固 `feat/v2-auth-privacy-system`；
2. 评估将 `bottom-003` `-10 mm` 收腰候选制作为独立新资产并经 WebGL/真机复验；
3. 为 `outer-002` 平滑实验引入单步位移限幅与离群顶点保护（解决 `143.9 mm` 极端位移）；
4. 修正 `docs/v2-ecommerce/body-generation-fit-report.md` 第 99 行过时表述；
5. 为 Android 正式发布补充 `versionCode/versionName` 升级、正式签名配置与 ProGuard 验证。
