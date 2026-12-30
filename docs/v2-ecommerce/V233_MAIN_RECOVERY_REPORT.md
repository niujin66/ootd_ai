# 衣序 OOTD AI V2.3.3 主线回归修复报告

> 工作区：`C:\ootd_v233_recovery`
> 修复分支：`integration/v2.3.3-main-recovery`（基于 `origin/main @ bbf76b2f20fcf93fb8b971bd8b8ad387a8b8e0d3`）
> 对照工作区（保持未动）：`C:\ootd_v233_integration`（`integration/v2.3.3-team-review @ 154c0ee`）
> 状态：**本地修复与验证已完成，待 Codex 统一审查；未推送远端、未创建/合并/关闭任何 GitHub PR**

---

## 1. 失败原因

2026-12-28 队友 `Unique Bugle` 将 PR #84（`0aae548`）、PR #85（`8a42a3a`）、PR #86（`e77be01`）、PR #87（`bbf76b2`）合入 GitHub `main` 后，PR #84 中的提交 `bdbf156` 对 `shared-models/candidates/v23-visual-fixes/outer-002.glb` 施加了 `8 mm` 腰段永久外扩（SHA `0b93259b...`），使核心叠穿门禁 **Case 07**（`preset-m + top-002 M + outer-002 M`）的 `ext_inner_outside_outer_rate` 从 **`1.88%`**（`none`）升高至 **`3.15%`**（`warning`），超过 **`2.5%`** 阈值；同时 PR #84 对 `top-003.glb` 的 `16 mm` 永久外扩（SHA `d7ba87f4...`）损害了 `outer-001` 48 组叠穿兼容性并连带膨胀袖口。

---

## 2. GitHub Actions Run #81 失败摘要

- 失败运行：`https://github.com/niujin66/ootd_ai/actions/runs/52192936068`（`main @ bbf76b2`）
- 失败任务：`Server Unit Tests & AI Eval Smoke`（229 项，2 项失败，1 项跳过）
- 本地复现日志：`outputs/v233-main-recovery/before_recovery_fail.log`（`Ran 12 tests in 159.208s — FAILED (failures=2)`，`BEFORE_RECOVERY_EXIT=1`）：
  1. `test_public_share_cases_01_02_07_08_enforce_layered_conflicts (case='07')`: `AssertionError: 'warning' != 'none'`
  2. `test_first_start_reuse_shares_health_no_token_leak_and_originals_intact`: `AssertionError: 'warning' != 'none' : SHARE_07`

---

## 3. 四象限交叉实验与上装/外套严格隔离验证

在 `7174357` 中，修复早期 `39f4afa` 无条件改写 `collision.py` 更新顺序的问题：仅 `use_leg_axes=True`（`bottom` 槽位）走同步累积 `step_disp` + `_smooth_displacement_field`；**所有上装与外套路径（`not use_leg_axes`）严格恢复 V2.3.2 顺序更新（Gauss-Seidel）**。

复测数据（`outputs/v233-main-recovery/cross_experiment_v233_fixed.json`）：

| 算法 × `outer-002.glb` 版本 | `ext_inner_outside_outer` | 冲突级别 | 推荐动作 | 外套几何摘要 | 内搭几何摘要 |
|---|---:|---|---|---|---|
| `v2.3.3_fixed` + 回退版 `392d2e63` | **`1.88%`** | **`none`** | **`render`** | `1a8c08c05f42584dba786eae` | `6b7051d54570b92b5f2cdd84` |
| `v2.3.3_fixed` + PR #84 外扩版 `0b93259b` | **`3.15%`** | **`warning`** | **`render_with_warning`** | `48eb81c21df496074640b1d5` | `6b7051d54570b92b5f2cdd84` |

结论：精确命中 Codex 四象限预期数值，证实修复后的裤腿算法对上装/外套叠穿判定**零间接影响**，Run #81 失败 100% 由 PR #84 的 `outer-002.glb` 8 mm 永久外扩引起。

---

## 4. 精确回退资产与 SHA-256 核验（提交 `430ba6f`）

- PR #84 原外扩 GLB 已备份至 `outputs/v233-main-recovery/pr84_expanded_backup/`（不提交 Git）。
- **4 个候选 GLB 最终状态**：
  - `outer-002.glb`（**已回退**）：`0b93259b...` → **`392d2e6374d1aca3f805da90b045edfba2c6c434dcf6eb32240d05f767904290`**（`1,958,804 B`）
  - `top-003.glb`（**已回退**）：`d7ba87f4...` → **`5127a00726a964e3d025a6647ac0a1fa0af0578376742730c934af3931712e90`**（`2,138,260 B`）
  - `bottom-003.glb`（**保留死字节清理**）：**`979d3e534ab39b31d31fe59e2dcee5e3c08e8b7092d1d3b8b5713c529aeffa11`**（`2,260,968 B`，`unused_bv=0`，`unused_bytes=0`）
  - `top-002.glb`（**保留**）：**`7346abcf66cf2f2ea3633955a95d1852261113ace550f9dc586ae92d51d712d1`**（`1,858,300 B`）
- 原始 `shared-models/fullbody-2dgs-v5-ecommerce-8sku/`：**零变动**（`ORIG_8SKU_UNCHANGED=True`）。
- 尚未引入裤腿算法时独立复跑两个失败测试（`after_stage1_asset_revert.log`）：`Ran 12 tests in 148.667s — OK`（`STAGE1_REVERT_EXIT=0`）。

---

## 5. 保留的团队成果

- **PR #84（`VowVole`）**：完整保留 `bottom-003.glb` 死字节清理（`670cefa`，节省 `1,415,484 B`）、`top-002.glb`、原始贴图与材质、`reconstruction/edit_glb_positions.py` 工具。
- **PR #85（`Journey668`）**：完整保留体型切换与摘要状态修复（零改动）。
- **PR #86（`Journey668`）**：完整保留三主题、无障碍与 `/share/:id` 分享能力（零改动，真实浏览器复测通过）。
- **PR #87（`uniquebugle-stack`）**：完整保留实时大模型评测与推理参数控制（零改动，未调用付费 API）。
- **历史 `feat/v2-auth-privacy-system @ ffa309a`**：保持只读，未合入。

---

## 6. 裤腿尖刺修复收益与穿透副作用权衡（提交 `7174357`）

- **收益**：`preset-l + bottom-001` 全尺码（S/M/L/XL）最大尖刺 `7.58–9.03 mm`（历史修前 `33.0–38.8 mm`），翻转三角面 `185–533`（历史修前 `1420–2559`），接缝间隙 `0.000 mm`；`preset-l + bottom-002 L` `spike=7.94 mm`、`flip=218`（修前 `1547`）；`preset-l + bottom-003 L` `spike=18.15 mm`、`flip=27`（修前 `639`）。
- **副作用（诚实披露）**：停止对反法线内衬的假穿透猛推后，部分下装几何外表面穿模率小幅上升（如 `preset-m + bottom-001 M`：`0.44% → 1.60%`；`preset-l + bottom-002 L`：`0.64% → 1.40%`；`preset-l + bottom-001 L`：`0.40% → 1.61%`）。WebGL 正面截图复核（`01_b01_L.png`、`03_b01_m_M.png`、`04_b02_L.png`、`05_b03_L.png`）**均未见明显可见皮肤穿肉**。
- 阶段 2 回归（`after_stage2_spike_fix.log`）：`Ran 18 tests in 180.924s — OK`（`STAGE2_EXIT=0`）。

---

## 7. 完整测试统计（严格四类划分）

| 检查项 | 通过 | 失败 | 跳过 | 未执行 | 备注 |
|---|---:|---:|---:|---:|---|
| 阶段 0：修复前复现 Run #81 | 10 | **2** | 0 | 0 | `before_recovery_fail.log`（Case 07 & SHARE_07） |
| 阶段 1：仅回退 GLB 复跑 | **12** | 0 | 0 | 0 | `after_stage1_asset_revert.log` |
| 阶段 2：裤腿算法集成复跑 | **18** | 0 | 0 | 0 | `after_stage2_spike_fix.log` |
| 新增完整性与回归测试 | **4** | 0 | 0 | 0 | `test_v233_candidate_integrity_and_regression.py` |
| Server 全量单元测试 | **232** | 0 | **1** | 0 | 跳过：`test_symlink_escape_rejected` |
| AI Mock 冒烟测试 | **74** | 0 | 0 | 0 | `recommendations 54/54` + `capture/guide 20/20` |
| Reconstruction CPU（可运行 6 模块） | **31** | 0 | **1** | 0 | 跳过：`test_normal_audit_sampler_covers_strata_and_forced_ids` |
| Reconstruction CPU（缺 PIL 8 模块） | 0 | 0 | 0 | **8 模块** | `server\.venv` 缺 `PIL`，须 CI Ubuntu 执行 |
| 资产与 LFS 预检 | **3 项** | 0 | 0 | 0 | `check_glb_lfs_assets` 19/19、`export_glb_guard` 4/4、标准库门禁 4/4 |
| `.github/workflows/ci.yml` YAML 校验 | 0 | 0 | 0 | **1 项** | 本地缺 `pyyaml`（已实跑 Python 片段验证） |
| Case 11/12 面部遮挡检测 | **2** | 0 | 0 | 0 | 均 `PASS`（`0.0%`） |
| 12 组严格 HTTP 双跑（原版 + 候选） | **24** | 0 | 0 | 0 | 原版 `12/12` + 候选 `12/12`（`401/401/200`） |
| 96 单件 + 24 推荐尺码（原版 + 候选） | **240** | 0 | 0 | 0 | 均 `0` 非有限 / `0` 接缝超限 / `0.0%` 差 |
| 288 叠穿（Geom-Only，原版 + 候选） | **576** | 0 | 0 | 0 | 原版 `105/97/86`；候选 `110/89/89` |
| 19 组 8 视角离线光栅复核 | **19** | 0 | 0 | 0 | 18 组 `warning→none` + Case 07，`max_worst_inner_saer = 0.0002`（`0.02%`），`PAIR_288_EXIT=0` |
| Web `tsc` + `vite build` | **2** | 0 | 0 | 0 | `WEB_TSC=0`, `WEB_BUILD=0` (`893 ms`) |
| WebGL 浏览器验收截图 | **18** | 0 | 0 | 0 | `10` 张 `8022` + `8` 张 `5179`；0 JS Error |
| Android JVM 单元测试（27 XML） | **131** | 0 | **10** | 0 | 跳过：`GlbProbeTest`/`GlbSanitizerTest` 缺故障包 |
| Android Debug 构建（arm64 + x86_64） | **2** | 0 | 0 | 0 | `BUILD SUCCESSFUL in 1m 1s` |
| Android 真机验收（`25098PN5AC` 等） | 0 | 0 | 0 | **BLOCKED** | `adb devices -l` 为空 |
| 真实付费大模型在线评测 | 0 | 0 | 0 | **未执行** | 按任务纪律禁止调用付费 API |

---

## 8. 本地修复分支与 `main` 差异

- `origin/main`：`bbf76b2f20fcf93fb8b971bd8b8ad387a8b8e0d3`
- 本地修复分支：`integration/v2.3.3-main-recovery`（4 笔独立提交）：
  1. `430ba6f226a1fc2dba7f23513751c27bf0ed660c` — `fix(assets): revert top-003 and outer-002 permanent waist expansion while keeping bottom-003 dead-byte strip`
  2. `71743573f7f3ba73ed5b1c1042b6cb4efa927f60` — `fix(adaptation): integrate bottom leg spike fix with strict upper-body/outerwear isolation (cache-v2.3.3)`
  3. `d2568a86c05ba764accf69123071331fac307b47` — `ci(tests): add bottom spike guard, candidate integrity/SHA gate, and synthetic sampler fixture`
  4. 第 4 笔（本提交）— `docs(v2.3.3): add main recovery report and update V2.3.3 acceptance docs`
- 工程检查：`git diff --check origin/main..HEAD` 退出码 `0`；敏感凭据扫描 `0` 命中；原始 8-SKU `0` 改动。

---

## 9. 剩余风险与原始资产缺陷

1. `top-003 + bottom-003` 单穿腰带外露（`06_t3_b3.png` 清晰可见）——回退永久外扩后的已知视觉缺陷，后续需通过运行时条件外扩或修整 `bottom-003` 腰部解决。
2. `top-002` 白 T 下摆偏右黑斑与两侧腋下内侧残余黑边（`15_share02_conflict_white_tee.png`、`16_share08_conflict.png`）。
3. `bottom-001` 裤腰顶部黑色人台短裤几何轻度穿腰及正面原始 UV 接缝褶皱；`outer-002` 表面凹凸法线噪声。
4. Android 真机验收 `BLOCKED`（无连接设备）；未运行付费大模型在线评测；本地缺 `pyyaml` 与 `PIL` 完整 CI 环境。

---

## 10. 回退方案

- **回退候选包**：服务启动时不传候选覆盖目录（或 `--candidate-overlay-dir ""`）即可恢复原始 8-SKU。
- **回退裤腿算法**：`git revert 71743573f7f3ba73ed5b1c1042b6cb4efa927f60` 恢复 `garment-adapt-v2.3.2` / `cache-v2.3.2`。
- **回退 CI 门禁或文档**：分别单独 `git revert` `d2568a8` 或文档提交。

---

## 11. 建议的 GitHub PR 标题与正文（待负责人批准推送后使用）

**建议 PR 标题**：
`fix(v2.3.3): recover main CI by reverting PR #84 waist expansion and integrating isolated bottom spike fix`

**建议 PR 正文**：
```markdown
## 背景
PR #84–#87 合入 `main`（`bbf76b2`）后，GitHub Actions Run #81 `Server Unit Tests & AI Eval Smoke` 失败（229 项，2 失败，1 跳过），原因为 PR #84 `bdbf156` 对 `outer-002.glb` 施加 8 mm 腰段永久外扩，导致 Case 07 由 `none`（1.88%）退化为 `warning`（3.15% > 2.5%）。

## 主要变更（4 笔独立提交）
1. **精确资产回退（`430ba6f`）**：仅回退 `top-003.glb`（`5127a007...`）与 `outer-002.glb`（`392d2e63...`）腰段永久外扩；保留 `bottom-003.glb` 死字节清理（-1,415,484 B、`unused_bv=0`）、`top-002.glb`、`edit_glb_positions.py` 及全部 PR #85/#86/#87 成果。
2. **裤腿尖刺修复与上装严格隔离（`7174357`）**：集成 `garment-adapt-v2.3.3` / `cache-v2.3.3`，仅对 `bottom`（`use_leg_axes=True`）启用同步位移与相对位移平滑；上装/外套路径严格恢复 V2.3.2 顺序更新，消除间接影响（四象限验证回退版 Case 07 = `1.88% none`、8mm 外扩版 = `3.15% warning`）。
3. **CI 防回归门禁（`d2568a8`）**：`ci.yml` 加入 `test_bottom_spike_guard.py`、修正 `preset-m.glb` 大小写、增加候选目录 `export_glb_guard` 与纯标准库 SHA/manifest/`bottom-003` 零死字节校验；新增 `server/tests/test_v233_candidate_integrity_and_regression.py`。
4. **文档更新**：新增 `V233_MAIN_RECOVERY_REPORT.md` 并更新四份 V2.3.3 验收报告。

## 验证摘要
- Server 全量：`233` 例（`232` PASS / `0` FAIL / `1` skipped）
- 12 组严格 HTTP 双跑：原版 `12/12 MATCH`、候选 `12/12 MATCH`（`401/401/200`）
- 96 单件 / 24 推荐尺码 / 288 叠穿 / Case 11&12 面部遮挡（`0.0% PASS`）：全部完成
- Web 构建与 18 张 WebGL 真实浏览器截图：0 JS Error
- Android Debug 构建与 JVM 单测：`141` 例（`131` PASS / `0` FAIL / `10` SKIP）；真机验收 `BLOCKED`（无连接设备）
- 原始 8-SKU 资产零改动

## 已知遗留
- 回退永久外扩后 `top-003 + bottom-003` 单穿仍有腰带外露，后续拟通过运行时条件外扩解决。
- `top-002` 白 T 下摆黑斑与腋下黑边、`bottom-001` 裤腰轻度穿腰、Android 真机复测待后续迭代完成。
```
