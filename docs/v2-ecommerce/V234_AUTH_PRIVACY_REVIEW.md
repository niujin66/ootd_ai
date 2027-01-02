# 衣序 OOTD AI V2.3.4 — 认证与隐私分支只读安全审查报告

> 审查日期：`2026-12-30`｜审查对象：`origin/feat/v2-auth-privacy-system @ 236e615`（已 `fetch` 远端引用，**未 checkout、未 merge**）
> 相对主线差异：`merge-base = 21a17b8`，共 **`155` 个文件，`+38,997 / -1,869` 行**
> 审查结论：**`BLOCKED`（暂缓合并主分支，需拆分支并修复关键安全/隐私/耦合问题后再按模块准入）**

---

## 一、核心发现：严重的范围混杂（Scope Creep）

该分支已远超「认证与隐私系统」范围，混合了 **4 条完全独立的变更线**：
1. 账户认证、会话轮转、TOTP 2FA 与隐私中心（`server/auth_service.py` 1,803 行、`server/db.py` 7 张新表、`web/src/authApi.ts`、`authPanel.ts`、`android/.../AuthApi.kt`、`AuthSessionStore.kt`、`LocalSecureAccountEngine.kt`）；
2. 大规模 Android/Web 视觉改版（`SpatialGallery`、`LiquidGlass`、`RackShowroom` 及 **48 张 AI 棚拍 PNG**）；
3. 独立下载官网门户（`download/`、`floating-garment-demo.html`）；
4. 本机临时公网预览脚本（`启动小队公网链接.bat`）。

> 若整包合入 `main`，将在封板前引入近 4 万行未经协同回归的改动，极易破坏当前稳定的 V2.3.3/V2.3.4 试衣与商家核心链路。

---

## 二、12 维度只读安全风险分级

| # | 审查维度 | 实测代码证据 | 风险等级 | 说明 |
| --- | --- | --- | :---: | --- |
| 1 | 密码哈希与抗枚举 | `server/auth_service.py` 使用 `scrypt` + 随机盐 + NFKC + `_dummy_verify`；Android 本地库使用 `PBKDF2WithHmacSHA256`（120,000 次） | 低 | 密码学原语选型规范，具备常见弱密码黑名单与恒定时间比对 |
| 2 | **MFA 密钥静态加密** | `seal_mfa_secret()` 在 `OOTD_AUTH_PEPPER` 为空时直接返回 **`plain${plain_base32}`** 明文存储 | **高（阻塞）** | 默认无 pepper 时 TOTP 种子明文落盘；生产模式必须 fail-closed 禁止空 pepper |
| 3 | 会话令牌与轮转 | 支持短时 Access Token + Refresh Token 轮转与重放熔断（`TokenReuseError`）；Web 默认 `sessionStorage`、勾选信任才写 `localStorage` | 中 | 机制扎实，但建议 Web Cookie 模式下明确 CSRF 防护（当前依赖 `SameSite=Lax` + Origin 校验未显式列出） |
| 4 | Cookie 安全属性 | `set_cookie` 已设置 `httponly=True`、`samesite="lax"`、`secure=is_https`、`path="/v1/auth"` | 低–中 | 需确认反代环境下 `X-Forwarded-Proto` 可信来源校验，避免 HTTP 降级 |
| 5 | **硬编码本机私人路径** | `启动小队公网链接.bat` 硬编码 **`C:\Users\34429\cloudflared\cloudflared.exe`** | **高（阻塞）** | 泄露队友本机用户名路径且不可跨机复现，不应入主分支 |
| 6 | **RBAC 与多商家自注册风险** | `/v1/auth/register` 模型 `AuthRegisterRequest` 允许客户端直接提交 `role: "merchant"` 和 `merchant_id` | **高（阻塞）** | **必须**在注册端核查是否允许普通用户任意声明 `merchant` 身份并绑定既有 `merchant_id`，否则存在越权风险 |
| 7 | Android 端侧密钥存储 | `AuthSessionStore.kt` 使用 `AndroidKeyStore` + `AES/GCM/NoPadding`（`ootd_id_session_aes256_gcm_v1`），无明文回退 | 低 | 硬件级 Keystore 方案规范 |
| 8 | 隐私数据与导出/注销 | 新增 `export_user_data`、`delete_user_account`、`mask_account`、`mask_ip`、`hash_ip_for_rate_limit` | 中 | 需人工复核注销是否级联清理 `outfit_shares`、试穿记录及本地缓存副本 |
| 9 | 数据库迁移兼容性 | `server/db.py` 新增 7 张 `CREATE TABLE IF NOT EXISTS auth_*` 表 | 中 | 需在真实旧版 SQLite 库上验证迁移与回滚无数据损坏（当前为纯新表，回滚需注意旧代码忽略额外表） |
| 10 | 凭据与密钥扫描 | `git diff` 未发现真实 API Key / Token / `.jks` 泄露；测试中使用 `pepper="unit-test-pepper-secret"` | 低 | 测试常量可接受，未见真实生产密钥入仓 |
| 11 | **单测覆盖与 CI 接线** | `server/tests/test_v2_auth_privacy_system.py` 含 7 个集成测试方法（`test_01..test_07`） | 中 | 尚缺对「空 pepper 禁明文」、「跨店伪造 `merchant_id` 注册拦截」、「反代 HTTPS 判定」的负面用例 |
| 12 | **变更耦合与回滚成本** | `155` 文件 `+38,997 / -1,869`，同步修改 `server/app.py` (+806)、`web/src/main.ts`、`merchantWorkbench.ts`、`TryOnScreen.kt` | **高（阻塞）** | 回滚爆炸半径过大，**不具备封板前整包合入条件** |

---

## 三、推荐整改与拆分支准入顺序（V2.4 路线）

1. **立即移除敏感/临时文件**：删除 `启动小队公网链接.bat` 或改为无私人路径的模板；确认不把 `download/` 与临时 HTML 混入认证 PR。
2. **修复三项 P0 安全隐患**：
   - `OOTD_AUTH_PEPPER` 缺失时在非显式 dev 模式下拒绝启动或禁止启用 TOTP（消除 `plain$` 明文落盘）；
   - 关闭/审核制限制 `/v1/auth/register` 自选 `role="merchant"` 与任意 `merchant_id` 绑定（必须通过服务端邀请码或管理员审核）；
   - 补齐上述负面安全单测。
3. **拆分为 3 个独立 PR 依次评审**：
   - PR-A：`server` + `db` 认证与隐私核心（含安全加固与迁移回归测试）；
   - PR-B：`web` / `android` 认证与隐私 UI 接线；
   - PR-C：视觉改版（`SpatialGallery` / `LiquidGlass` / `RackShowroom`）独立评审与真机性能验证。

---

## 四、2027-01-02 安全与隐私 P0 / 中危整改闭环记录（`feat/v2-auth-privacy-system`）

> 整改日期：`2027-01-02`｜作用分支：`feat/v2-auth-privacy-system`（已同步合入 `main`、PR #95 与 PR #94）
> 代码安全门禁状态：**三项 P0 阻塞安全/卫生缺陷与全部中危加固项已修复并通过自动化回归验证**；分支合并至 `main` 时仍建议按上方「PR-A / PR-B / PR-C」拆分以控制回滚爆炸半径。

| 原编号 | 整改项 | 实装改动与位置 | 验证结果 |
| :---: | --- | --- | :---: |
| **#2（P0）** | **MFA 密钥静态加密（Fail-Closed）** | `server/auth_service.py` 新增 `MIN_MFA_PEPPER_LEN = 16`：`seal_mfa_secret()` 在 `OOTD_AUTH_PEPPER` 为空或不足 16 位时直接拒绝（`503 mfa_encryption_key_missing`），彻底移除 `plain$` 明文落盘回退；`unseal_mfa_secret()` 拒绝读取任何 `plain$` 或非 `sealed1$` 记录（`500 mfa_plaintext_rejected`）；`/v1/auth/policy` 显式暴露 `mfa_configured`；Android `LocalSecureAccountEngine.shouldFallbackToLocal()` 禁止将 `mfa_encryption_key_missing` 静默降级为本机引擎 | **PASS**（`test_08` + 静态扫描 `PLAIN_MFA_RETURN_HITS=0`） |
| **#5（P0）** | **移除硬编码私人路径脚本** | `git rm 启动小队公网链接.bat`，并对 `origin/main..HEAD` 全量文本文件执行私人路径扫描 | **PASS**（`test_12` + `PRIVATE_PATH_HITS=0`、`BAT_EXISTS=False`） |
| **#6（P0）** | **关闭公开自注册商家越权与既有店铺抢注** | `server/auth_service.py` + `server/app.py`：`ALLOWED_SELF_REGISTER_ROLES = ("consumer",)`；普通用户传 `merchant_id` 直接 `403 merchant_privilege_forbidden`；注册 `role="merchant"` 强制要求服务端配置 `OOTD_MERCHANT_INVITE_CODE` 并经恒定时间 `hmac.compare_digest` 校验（否则 `403 merchant_invite_required`）；`BEGIN IMMEDIATE` 事务内严禁认领任何既有 `merchants.merchant_id` 或已被其他账号绑定的 `merchant_id`（`403 merchant_id_already_claimed`）；Web（`web/src/authApi.ts` / `authPanel.ts`）与 Android（`AuthApi.kt` / `AccountAuthScreen.kt` / `LocalSecureAccountEngine.kt`）同步支持邀请码输入，离线本机保险箱严禁自注册商家 | **PASS**（`test_06` + `test_09` + Android/Web 构建通过） |
| **#3（中危）** | **Web HttpOnly Cookie 显式 CSRF 防护** | `server/app.py` 新增 `_enforce_cookie_csrf()`，对经 `ootd_access_token` / `ootd_refresh_token` Cookie 鉴权的全部写操作（`POST/PUT/PATCH/DELETE`）校验 `Sec-Fetch-Site != cross-site` 且非空 `Origin`（含 `Origin: null`）必须与当前请求同源，否则 `403` | **PASS**（`test_10`） |
| **#4（中危）** | **反代 `X-Forwarded-Proto/For` 可信来源校验** | `server/app.py` + `AuthConfig.trust_proxy_headers`（环境变量 `OOTD_TRUST_PROXY_HEADERS`，默认 `false`）：默认忽略伪造的 `X-Forwarded-Proto` / `X-Forwarded-For`，仅在显式开启且来源为本机可信反代（`127.0.0.1 / ::1 / localhost`）时采信 | **PASS**（`test_11`） |
| **#8 / #9（中危）** | **注销级联擦除与旧库无损迁移复核** | 复核 `server/db.py` 与 `delete_user_account()`：`product_tryon_events` 不存任何 PII/`user_id`，4 张 `auth_*` 子表具备 `ON DELETE CASCADE`，注销同步清除 `user_preferences`、用户自有 `outfit_shares`、`auth_login_attempts` 并匿名化 `auth_security_events`；回归验证旧版 V5 SQLite 自动无损升级与 Windows 原子目录重命名重试加固（`server/importer.py`） | **PASS**（`test_06` + `test_v2_c1_migration_and_gates.py` 8/8） |
| **#11（中危）** | **补齐 5 项负面安全集成单测** | `server/tests/test_v2_auth_privacy_system.py` 新增 `test_08..test_12`，覆盖空/短 pepper 禁明文、跨店抢注与商家越权拦截、Cookie CSRF 拦截、反代头默认不信任/可信放行与无私人路径脚本校验 | **PASS**（`12/12` 全绿） |
| **#12（流程项）** | **合入 `main` 拆分支策略** | 本轮代码级安全隐患已全部清零；后续正式合入 `main` 时仍遵循 PR-A / PR-B / PR-C 分批准入策略，不直接将近 4 万行视觉改版与认证核心混为一单合入 | **待合入 `main` 时执行** |

### 生产/联调环境变量说明
- `OOTD_AUTH_PEPPER`：启用 TOTP 两步验证前必须配置长度 **`≥ 16` 位**的随机高熵密钥；未配置时登录注册照常可用，但开启两步验证接口将安全拒绝（`503 mfa_encryption_key_missing`），绝不落盘明文。
- `OOTD_MERCHANT_INVITE_CODE`：默认值为 `OOTD_AI_MERCHANT`（支持生产环境通过环境变量覆盖为自定义密钥，或显式设为空字符串 `""` 彻底关闭商家自助注册）；无论邀请码是否正确，公开注册均禁止认领库内既有 `merchant_id`。
- `OOTD_TRUST_PROXY_HEADERS`：默认关闭（`0`）；仅在 Nginx / Cloudflare Tunnel 等本机反代终止 TLS 后按需设为 `1`。
