# 衣序 OOTD AI V2.3.4 — 交付移交与回滚手册

> 更新日期：`2026-12-30`｜PR #94 工作区：`C:\ootd_v234_release`｜本地联合验证 worktree：`C:\ootd_v234_joint_verify`（**绝不推送**）
> 主仓库：`D:\软创文件\ootd_ai`（`main @ 21a17b853e7357d3ad0f2f77dc4f5f15550b6925`，工作区干净）

---

## 一、PR #94 提交清单（相对 `origin/main @ 21a17b8`）

1. **`5cdaae2`** — `feat(v2-b): 美化 Web 商家工作台与试衣间布局，尺码表可视化并清理技术代码文案`（cherry-pick PR #91 `00894e1`，保留原作者 `Journey668`）
2. **`047a83c`** — `fix(web): harden merchant size chart validation, dirty guard, and user-facing copy`
3. **`24bd0f6`** — `docs(v2.3.4): add release readiness, web/3D/SML/AI/auth/competition acceptance reports`
4. **`8d436dc`** — `fix(web): harden size chart type validation, badInput, asset/edit dirty guards and wire CI tests`
5. **`24a0eb1`** — `chore(android): add parameterized device acceptance script with parser/mock verification`
6. **Commit C（本次）** — `docs(v2.3.4): update acceptance reports with PR #95 review, joint regression, and S/M/L fix`

---

## 二、Worktree 与派生证据目录

| 路径 | 分支 / Commit | 状态 | 处置建议 |
| --- | --- | :---: | --- |
| `C:\ootd_v234_release` | `integration/v2.3.4-release-readiness` | 当前 PR #94 源分支 | 保留至合并完成 |
| `C:\ootd_v234_joint_verify` | `verify/v2.3.4-joint-pr94-pr95 @ 8dae410` | 仅本地联合验证（未推送） | 复核后可清理 |
| `C:\ootd_v232_integration` | `7d14159`（`ahead 0 / behind 29`） | 干净 | 可归档清理（未删） |
| `C:\ootd_v233_recovery` | `52e509c`（`ahead 0 / behind 13`） | 干净 | 可归档清理（未删） |
| `C:\ootd_v233_integration` | `154c0ee`（`ahead 6 / behind 28`） | 干净 | 历史对照暂保留（未删） |

- 本轮联合回归输出：`D:\软创文件\ootd_ai\outputs\v234-joint-regression\`（GLB/Web/Recon 日志、Android 142 例日志、HTTP 12 组双跑、`bench-96-24`、`orig-288`、`cand-288`、`summary_288_and_changed_rasters.json`、Server 全量日志）。
- PR #94 专项证据：`D:\软创文件\ootd_ai\outputs\v234-release-readiness\`（22 张 Web 截图、S/M/L 报告、三大实验、PS1 自测日志 `ps1_self_test.log`、CI 下载日志）。

---

## 三、回滚与 V2.4 待办归档（仅归档，本轮不开发）

- **零资产/零数据库风险回滚**：PR #94 未修改 `server/`、`reconstruction/`、`shared-models/`，必要时 `git revert` 对应提交即可无损回滚。
- **V2.4 待办（10 项）**：
  1. `bottom-003` 裤腰局部收缩实验（`-10 mm` 候选）；
  2. `top-002` 大码腋下人体穿出修复；
  3. `outer-002` 限幅平滑；
  4. Android 和 Web 个别商品名称统一；
  5. Android 状态栏原始状态恢复；
  6. Windows 后台任务资源释放（消除 `test_reconstruct_jobs_api.py` `ResourceWarning`）；
  7. ~~认证与隐私系统拆分及安全整改（继续隔离 `feat/v2-auth-privacy-system`）~~ → **已于 `2027-01-02` 完成整改并按 PR-A / PR-B / PR-C / PR-D 顺序独立验收集成至 `main @ 640721a`**；
  8. 真实商户调研；
  9. 真人试穿评价；
  10. 正式签名包与真机压力验证（V2.3.4 签名包已完成小米真机验收；V2.4 空间画廊新版待补签与补测）。

---

## 四、2027-01-02 主分支封板与 V2.4 拆分支合入移交摘要

- **V2.3.4 封板已合入 `origin/main`**：PR #95（`541a39d`）与 PR #94（`b34a39c`）均已无冲突合入 `main`。
- **V2.4 四分支拆合已合入 `origin/main @ 640721a`**：按 `PR-A (feat/v24-auth-server-core)` → `PR-B (feat/v24-auth-client-ui)` → `PR-C (feat/v24-spatial-gallery-ui)` → `PR-D (feat/v24-download-portal)` 依次以 `--no-ff` 合入，每层均可单独审查或 `git revert -m 1` 精准回滚。
- **完整验收、测试矩阵、环境变量（含默认商家邀请码 `OOTD_AI_MERCHANT`）与剩余诚实边界**：详见 **[`V24_INTEGRATION_AND_RELEASE_REPORT.md`](V24_INTEGRATION_AND_RELEASE_REPORT.md)**。
