# 衣序 OOTD AI V2.3.3 主线状态与团队成果审查报告

> 工作区：`C:\ootd_v233_recovery`（分支：`integration/v2.3.3-main-recovery`）
> 基线：`origin/main @ bbf76b2f20fcf93fb8b971bd8b8ad387a8b8e0d3`（PR #84–#87 已由 `Unique Bugle` 合入主线）
> 对照基线（保留未动）：`C:\ootd_v233_integration`（`integration/v2.3.3-team-review @ 154c0ee`）
> 状态：**本地主线回归修复与验证完成；未推送远端、未创建/合并/关闭任何 GitHub PR，等待 Codex 独立审查**

## 一、主线已合入 PR 与本轮处置总览

| PR / 分支 | 作者 | 主线状态（`bbf76b2`） | 本轮主线回归修复处置 |
|---|---|---|---|
| **PR #84** `feat/v2-a-v232` | `VowVole` | 已合入 `0aae548`（含 `670cefa` / `bdbf156` / `c93e454`） | **选择性回退**：保留 `670cefa`（`bottom-003.glb` 死字节清理，-1,415,484 B、`unused_bv=0`）、`top-002.glb`、`reconstruction/edit_glb_positions.py` 及原始贴图；**精确回退 `bdbf156` 对 `top-003.glb` 与 `outer-002.glb` 的腰段永久外扩**（提交 `430ba6f`），恢复 Actions Run #81 失败的 Case 07 |
| **PR #85** `fix/b-preset-fit-summary` | `Journey668` | 已合入 `8a42a3a`（源 `a2b7128`） | **完整保留**（零改动）；所附小米 `25098PN5AC` `preset-l + bottom-001` 裤腿尖刺缺陷已通过 `7174357` 集成修复 |
| **PR #86** `feat/v2-b4-theme-a11y-share` | `Journey668` | 已合入 `e77be01`（源 `c525c9c`） | **完整保留**（零改动）；三主题切换、公开分享拦截与整页刷新已在真实浏览器复测通过 |
| **PR #87** `feat/v2-c5-live-llm-eval-and-latency` | `uniquebugle-stack` | 已合入 `bbf76b2`（源 `5b56fa6`） | **完整保留**（零改动）；AI mock 冒烟与全量单测通过，本轮未调用任何付费大模型 API |
| 只读分支 `feat/v2-auth-privacy-system` | 团队分支 | 未合入（`ffa309a`） | **严禁本轮合入（保持只读）**，待修复安全项后按 4 个独立 PR 拆分推进 |

---

## 二、保留的团队成果明细

### 2.1 PR #84 A 项死字节清理（`VowVole`，保留）
- 资产：`shared-models/candidates/v23-visual-fixes/bottom-003.glb`
- 当前 SHA-256：`979d3e534ab39b31d31fe59e2dcee5e3c08e8b7092d1d3b8b5713c529aeffa11`（`2,260,968 B`，剥除 4 个未引用 `bufferView` 共 `1,415,484 B` ≈ `1,382.31 KiB`，`unused_bv=0`、`unused_bytes=0`）。
- 工具 `reconstruction/edit_glb_positions.py` 及 `top-002.glb`（`7346abcf66cf2f2ea3633955a95d1852261113ace550f9dc586ae92d51d712d1`）均完整保留。
- 回退部分仅限 `top-003.glb` 与 `outer-002.glb` 的 `bdbf156` 腰段永久外扩（原因见 [`V233_MAIN_RECOVERY_REPORT.md`](V233_MAIN_RECOVERY_REPORT.md) 与 [`V233_ASSET_REGRESSION_REPORT.md`](V233_ASSET_REGRESSION_REPORT.md)）。

### 2.2 PR #85（`Journey668`，完整保留）
- 涉及 `TryOnScreen.kt`、`TryOnViewModel.kt`、`V22LayeredConflictAndRollbackTest.kt`。
- 六项体型切换与摘要状态核查持续有效（切换体型加载提示消失、`focusSlot` 为空时摘要刷新、代次防过期、失败回滚、清空重置、断网不滞留加载态）。
- 附带问题（小米 `25098PN5AC` 上 `preset-l + bottom-001` 裤腿网格尖刺）已在 `7174357` 集成修复并升级缓存版本为 `cache-v2.3.3`；因未连接真机，真机端到端复测仍标为 `BLOCKED`。

### 2.3 PR #86（`Journey668`，完整保留）
- 涉及 `StoreScreen.kt`、`TryOnScreen.kt`、`TryOnV2ControlsBar.kt`、`Color.kt`、`AccessibilityContrastAndBrandTokensTest.kt`、`web/src/styles.css`、`web/vite.config.ts`。
- 本轮主线恢复版浏览器复测：
  - `柔光暖白` / `雾面冷灰` / `暗调画廊` 三主题背景、圆台、灯光与提示条对比度全部正常联动。
  - `SHARE_01` 正常还原 3 件成衣、`SHARE_07` 恢复 normal 无 warning 横幅、`SHARE_WARN` 琥珀色警告条正常、`?share=SHARE_02` 与 `SHARE_08` 红色冲突拦截条正常（不叠穿冲突外套）。
  - `SHARE_07` 首次访问与整页刷新均 HTTP 200 无 404，控制台零 JS Error。
- 生产注意：`web/vite.config.ts` 的 `/share/:id` 重写仅对 Vite dev/preview 生效；`server/app.py` 不托管前端静态文件，生产需配 Nginx/Caddy SPA 回退（见 [`V233_RELEASE_READINESS.md`](V233_RELEASE_READINESS.md)）。

### 2.4 PR #87（`uniquebugle-stack`，完整保留）
- 涉及 `server/capture_guide.py`、`server/recommender.py`、`server/tests/test_capture_guide.py`、`server/tests/test_recommender.py`、`docs/v2-ecommerce/ai-eval-v232-8sku-live-20261227.md`。
- 未设置 `OOTD_AI_REASONING_EFFORT` 时请求体零副作用；本轮未调用任何付费大模型 API。
- 本轮 mock 冒烟：`POST /v1/recommendations` `54/54`（P50 `5.86 ms` / P95 `6.75 ms`），`POST /v1/capture/guide` `20/20`（P50 `5.81 ms` / P95 `6.46 ms`）。

---

## 三、只读审查：`feat/v2-auth-privacy-system @ ffa309a`（未合入）

> 以下结论继承自只读安全审查（详见 `C:\ootd_v233_integration` 基线），本轮继续严禁合入主线。

- **体量**：领先 `main` 13 commits、109 个文件（`+19,479 / -733` 行），含账户/2FA/会话轮换/隐私中心、盲人语音模式、衣架展厅（48 PNG `5.84 MiB`）、独立 `download/` 官网（8 PNG `7.99 MiB`）与 `启动小队公网链接.bat`。
- **与 PR #85/#86/#87 重叠 10 个文件**（`StoreScreen.kt`、`TryOnScreen.kt`、`TryOnV2ControlsBar.kt`、`Color.kt`、`ai-eval-v232-8sku-live-20261227.md`、`capture_guide.py`、`recommender.py`、`test_capture_guide.py`、`test_recommender.py`、`web/src/styles.css`）。
- **主要阻塞安全项**：
  1. `server/auth_service.py` 中 `seal_mfa_secret()` 在未配置 `OOTD_AUTH_PEPPER` 时退化为 `plain$<secret>` 明文入库（**高危阻塞**）。
  2. `hash_ip_for_rate_limit()` 无 pepper 时回退硬编码 `"ootd-ip-rl-v1"`（中）。
  3. `web/src/authApi.ts` 勾选“信任设备”时将 `access_token` / `refresh_token` 存入 `localStorage`（**高危**，建议改为 `HttpOnly + Secure + SameSite=Lax` Cookie + CSRF Token）。
  4. `启动小队公网链接.bat` 硬编码个人路径 `C:\Users\34429\cloudflared\cloudflared.exe`（中）。
  5. `rack_showroom/`（5.84 MiB）与 `download/assets/`（7.99 MiB）PNG 体积膨胀（中）。
- **建议拆 PR 路线**：PR-A（后端认证隐私核心，修 TOTP 明文与 IP hash）→ PR-B（Web 登录隐私，去 `localStorage` token）→ PR-C（Android 账户/隐私/无障碍，基于含 #85/#86 的 `main` rebase）→ PR-D（衣架展厅转 WebP/CDN 与 `download/` 独立部署，剔除硬编码 bat）。
