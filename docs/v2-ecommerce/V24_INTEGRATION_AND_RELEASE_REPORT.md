# 衣序 OOTD AI V2.3.4 封板与 V2.4 拆分支合入、安全整改及全端验收总报告

> **报告日期**：`2027-01-02`
> **主分支基线**：`origin/main @ 640721a`（起点 `origin/main @ 21a17b8`，经 6 步可独立回滚的 `--no-ff` 合入推进）
> **状态结论**：**工程与安全门禁全线 `PASS`**（V2.3.4 封板 + V2.4 四分支拆合完成、三项 P0 与全部中危安全隐患清零、Server / Web / Android / 资产 / AI 评测均实测通过）；**真实一手商户访谈、真人试穿主观量表及 V2.4 新版真机长稳签名包仍诚实标注待补项，绝不夸大或编造**。

---

## 一、主分支 6 步拆分支合入拓扑（每层独立过测、可精准回滚）

遵循 [`V234_AUTH_PRIVACY_REVIEW.md`](V234_AUTH_PRIVACY_REVIEW.md) 第三节「拆分支准入顺序」建议，将原先混杂近 4 万行改动的预研分支拆解为边界清晰、各自可独立构建与过测的模块分支，在先完成 V2.3.4 封板基线后依次合入 `main`：

| 步序 | 独立源分支（已推送远端） | 合入 `main` 节点 | 文件与行数统计 | 核心变更边界 | 该步独立验收结果 |
| :---: | --- | :---: | :---: | --- | --- |
| **0a** | `origin/fix/v2-b-tryon-polish`（PR #95，`bc07c76`） | `541a39d` | `4` 文件，`+55 / -13` | 8-SKU 名称对齐、暗调状态栏反白、重试成功清空旧红字及单测 | CI `5/5` + B-5 正式签名包小米真机复核 **`PASS`** |
| **0b** | `origin/integration/v2.3.4-release-readiness`（PR #94，`9981ea7`） | `b34a39c` | `23` 文件，`+2,669 / -110` | Web 尺码表可视化与类型校验、18 组 Mock ADB CI、V2.3.4 验收全套报告 | CI `10/10` + 01/02 Android 独立核验 **`PASS`** |
| **1（PR-A）** | `origin/feat/v24-auth-server-core`（`43a1738`） | `9ecbf81` | `6` 文件，`+3,778 / -27` | 纯后端认证/隐私/安全核心：`scrypt`、会话轮转重放熔断、TOTP 2FA Fail-Closed、商家邀请码门禁（默认 `OOTD_AI_MERCHANT`）防抢注、Cookie CSRF、反代头可信校验、Windows 重命名重试、12 项安全单测 | 后端认证 + RBAC + V5 旧库无损迁移 **`23/23 PASS`** |
| **2（PR-B）** | `origin/feat/v24-auth-client-ui`（`04067db`） | `0a7bd74` | `23` 文件，`+8,082 / -35` | 纯 Web + Android 认证/隐私/设置/盲人无障碍 UI 接线：登录注册邀请码框、隐私协议/数据导出/注销、设置页、盲人高对比语音穿搭、本机加密保险箱（零视觉改版耦合） | Web `7/7` + `vite build` 0 错；Android JVM 单测 + `:app:assembleDebug` **`PASS`** |
| **3（PR-C）** | `origin/feat/v24-spatial-gallery-ui`（`3dedb61`） | `b419630` | `115` 文件，`+23,333 / -2,091` | Android 北欧空间画廊（单 Filament 引擎 + 3 入口悬浮玻璃坞）、60% 雾面石英 AGSL 液态玻璃、数字衣架展厅（48 PNG）、5 档建筑落地窗天气（含 API 33+ AGSL 雨珠与陀螺仪视差）、破框第 0 帧真 3D 悬浮成衣、V5 8-SKU 自动同步、Web 3D 悬浮成衣与自然中文文案 | Web `7/7` + `vite build` 0 错；Android **33 组 176 例（0 失败）** + Debug **0 警告** |
| **4（PR-D）** | `origin/feat/v24-download-portal`（`5b59b9e`） | `640721a` | `26` 文件，`+7,717 / -0` | 100% 脱敏浅橡木双开衣柜官网下载页（`download/`，0 个 `.glb`）、`floating-garment-demo.html`、后端同源静态托管路由与开发日志 | 与终验快照 **0 字节差异**；全路由冒烟 + 后端核心 **`39/39 PASS`** |
| **合计** | `21a17b8..640721a` | `640721a` | `178` 文件，`+45,358 / -2,000` | 完整 V2.3.4 封板 + V2.4 四大模块全部合龙上主干 | 见第四节全端验收矩阵 |

- **单模块精准回滚方式**：每一步均为独立 `--no-ff` 合并节点；若上线或联调需回退单一模块（如仅回退官网下载页或仅回退空间画廊），执行 `git revert -m 1 <merge_sha>` 即可精准撤销对应层，不影响其余层与数据库核心数据。

---

## 二、安全与隐私 P0 / 中危隐患整改闭环（100% 清零）

逐项对照 [`V234_AUTH_PRIVACY_REVIEW.md`](V234_AUTH_PRIVACY_REVIEW.md) 第二节 12 维度审查清单：

| 审查项 | 原风险 | 最终实装修复 | 对应代码 / 测试证据 | 状态 |
| --- | :---: | --- | --- | :---: |
| **#2 MFA 密钥静态加密** | **高（P0）** | 新增 `MIN_MFA_PEPPER_LEN = 16`；`OOTD_AUTH_PEPPER` 缺失或不足 16 位时 `seal_mfa_secret()` 硬拒绝（`503 mfa_encryption_key_missing`），**彻底移除 `plain$` 明文回退**；`unseal_mfa_secret()` 拒绝读取任何 `plain$` 或非 `sealed1$` 记录（`500 mfa_plaintext_rejected`）；Android `shouldFallbackToLocal()` 禁止将 `mfa_encryption_key_missing` 静默降级至离线库 | `server/auth_service.py`、`LocalSecureAccountEngine.kt`、`test_08`、`PLAIN_MFA_RETURN_HITS=0` | **`PASS`** |
| **#5 硬编码私人路径脚本** | **高（P0）** | 执行 `git rm 启动小队公网链接.bat` 彻底删除含个人用户路径的临时批处理；对主干全部文本变更执行私人路径与密钥正则扫描 | `test_12`、`BAT_EXISTS=False`、`PRIVATE_PATH_HITS=0` | **`PASS`** |
| **#6 RBAC 与商家自注册越权** | **高（P0）** | 公开自注册严格限定 `consumer`；普通用户带 `merchant_id` 直接 `403 merchant_privilege_forbidden`；注册 `merchant` 必须提供匹配服务端 `OOTD_MERCHANT_INVITE_CODE`（**默认 `OOTD_AI_MERCHANT`**，恒定时间 `hmac.compare_digest` 比对，支持环境变量覆盖或设 `""` 关闭）；`BEGIN IMMEDIATE` 事务内严禁认领任何既有 `merchants.merchant_id` 或已被占用的 `merchant_id`（`403 merchant_id_already_claimed`）；Web/Android 登录页同步接入邀请码框，Android 离线保险箱禁止自建商家 | `server/auth_service.py`、`server/app.py`、`web/src/authPanel.ts`、`AccountAuthScreen.kt`、`LocalSecureAccountEngine.kt`、`test_06`、`test_09` | **`PASS`** |
| **#3 Web Cookie CSRF** | 中 | 新增 `_enforce_cookie_csrf()`，对使用 `ootd_access_token` / `ootd_refresh_token` Cookie 鉴权的全部写操作强制拦截 `Sec-Fetch-Site: cross-site`、`Origin: null` 与跨源 `Origin`（返回 `403`） | `server/app.py`、`test_10` | **`PASS`** |
| **#4 反代头防伪造** | 中 | `AuthConfig.trust_proxy_headers`（`OOTD_TRUST_PROXY_HEADERS`）默认 `false`；默认忽略客户端伪造的 `X-Forwarded-Proto` / `X-Forwarded-For`，仅显式开启且 peer 为 loopback（`127.0.0.1 / ::1 / localhost`）时采信 | `server/auth_service.py`、`server/app.py`、`test_11` | **`PASS`** |
| **#8 / #9 注销擦除与旧库迁移** | 中 | 复核确认 `product_tryon_events` 无 PII、`4` 张 `auth_*` 子表具备 `ON DELETE CASCADE`、`delete_user_account()` 原子擦除偏好/分享/失败日志并匿名化安全审计事件；实测旧版 V5 SQLite 自动无损升级；`server/importer.py` 补充 Windows 目录重命名重试消除偶发 `[WinError 5]` | `server/db.py`、`server/importer.py`、`test_06`、`test_v2_c1_migration_and_gates.py` | **`PASS`** |
| **#11 负面安全单测** | 中 | 补齐 `test_08`～`test_12` 共 5 项负面用例（空/短 pepper、商家越权/既有店铺抢注/默认邀请码 `OOTD_AI_MERCHANT`、Cookie CSRF、反代头隔离、私人脚本禁入库） | `server/tests/test_v2_auth_privacy_system.py`（`12/12 PASS`） | **`PASS`** |
| **#12 拆分支控制爆炸半径** | **高（P0）** | 拆分为 PR-A / PR-B / PR-C / PR-D 四条独立分支逐一过测并 `--no-ff` 合入 `main` | 见第一节合入拓扑 | **`PASS`** |

---

## 三、V2.4 核心产品与工程交付亮点（跨端一致）

1. **账号安全与隐私中心（Server + Web + Android）**：
   - `scrypt` 抗 GPU 密码哈希、弱密码黑名单、渐进冷却锁、防账号枚举、短时 Access Token + Refresh Token 轮转与重放熔断；
   - RFC 6238 TOTP 两步验证（含防 30s 窗口重放 + 一次性恢复码）、多设备会话查看与一键下线、细粒度隐私开关、一键导出个人数据副本（不含密钥/哈希）与二次确认永久注销擦除；
   - Android 端内置 `AndroidKeyStore AES-256-GCM` 硬件加密凭证存储与离线加密保险箱（无网络时普通个人账号仍可安全使用）。
2. **Android「北欧白大理石 × 浅橡木」空间画廊与单引擎 3D 体验**：
   - 底部 60% 雾面石英 AGSL 液态玻璃悬浮坞收拢为 3 入口（画廊 / 搭配集 / 我的），主画廊内部补通 `LiquidGlassBackdropHost` 实时折射模糊；
   - 全 App 严守唯一 `FilamentTryOnStage`（`SurfaceType.TextureSurface`）单引擎红线与 `destroyModel` 及时回收，支持「人台 ⇄ 挂衣架」1350ms 柔和环绕、出门 5 档建筑落地窗气象动画（晴/雨/大风/下雪/夜晚 + API 33+ `LIQUID_RAINDROP_GLASS_AGSL` 液态雨珠 + 陀螺仪视差 + 早晚温差自动穿脱外套时间轴）以及纯净舞台 1:1 零重影尺码对比工作台；
   - 破框第 0 帧真 3D 悬浮成衣（视口 LRU 预热 + 按下抢跑 + 独立平视相机 + 同步 `boundingBox` 预归一化 + 单重线性缓动对齐 `floating-garment-demo.html`）；Gradle `syncLatestLocalDemoAssets` 任务自动同步 V5 8-SKU 与 4 件终验修复件；
   - 全局 WCAG 2.1 AAA 盲人高对比纯黑×亮黄模式 + 语音穿搭播报与触觉反馈，支持 1.5×–2.0× 全局字号缩放。
3. **Web 试衣工作台与脱敏官网下载页**：
   - Web 端保留 V2.3.4 商家尺码表可视化编辑器与 7 项单元测试，新增账号隐私弹窗（含商家邀请码框）、盲人语音高对比开关、破框真 3D 悬浮成衣与 60% 液态玻璃样式；
   - 官网下载页（`download/`）100% 脱敏（0 个 `.glb`、零内部模型暴露），采用浅白橡木双开衣柜门推开动效、三大核心卖点悬浮屏与 5 张北欧画廊拖甩功能卡，由 FastAPI 同源托管在 `/` 与 `/download/`。

---

## 四、主分支 `main @ 640721a` 全端实测验收矩阵

> 所有数据均来自 `2027-01-02` 在本机与 `main @ 640721a` 上的真实执行记录，精准区分通过、跳过与失败，绝不将跳过计入通过。

| 验证维度 | 执行命令 / 范围 | 精确结果 | 状态 |
| --- | --- | --- | :---: |
| **后端全量自动化测试** | `python -m unittest discover -s server/tests -v`（全部 29 个测试文件） | **`245` 例 = `244 PASS / 1 SKIP / 0 FAIL / 0 ERROR`**（1 项 `test_symlink_escape_rejected` 为 Windows 无符号链接权限跳过；含 `test_v2_auth_privacy_system` 12/12 与 `test_reconstruct_jobs_api` 14/14） | **`PASS`** |
| **重建几何与适配 CPU 单测** | `reconstruction/tests/`（6 套非 PIL 核心适配/穿模/焊接/尖刺守卫模块） | **`31 PASS / 1 SKIP / 0 FAIL`**（`test_normal_audit_sampler` 因本地无 `v22-288cases` 跳过；另 3 套依赖 `PIL` 模块及 `person002` 由 Ubuntu CI 安装 `pillow/cv2/open3d` 覆盖，本轮未改动 `reconstruction/` 算法代码） | **`PASS`** |
| **后端静态语法与同源路由冒烟** | `python -m compileall -q server reconstruction`；`TestClient` 实测 `/`、`/download/`、`/floating-garment-demo.html`、`/v1/auth/policy` | `compileall` 退出码 `0`；4 条关键路由全部 `200 OK` 且 `merchant_invite_required=True` | **`PASS`** |
| **Web 单元测试与生产构建** | `npm run test:unit` + `npx tsc --noEmit && npm run build` | **`7/7 PASS`**（`0 fail`），`tsc` 0 错，`vite build` 745ms 0 错（产物 `index.js 839.67 kB / gzip 230.53 kB`） | **`PASS`** |
| **Android JVM 单测与 Debug 构建** | `.\gradlew.bat :app:testDebugUnitTest :app:assembleDebug --no-configuration-cache` | **`33` 组 `176` 例 = `169 PASS / 7 SKIP / 0 FAIL / 0 ERROR`**（7 项为既有需在线服务跳过用例）；Kotlin 编译 **0 警告** | **`PASS`** |
| **Android 真机脚本 18 组 Mock CI** | `android/tools/test_android_device_acceptance.ps1` | **`18/18 PASS (failed=0)`** | **`PASS`** |
| **Git LFS & GLB 资产与候选包门禁** | `check_glb_lfs_assets.py`、`export_glb_guard.py check`、`validate_asset_package.py`（8-SKU） | LFS 预检 **`19/19 (errors=0)`**；Filament 守卫 **`16/16 clean (0 blocked)`**；8-SKU 校验 `exit 0`；`download/` `.glb` 数量 `0` | **`PASS`** |
| **AI 推荐与引导协议冒烟（mock）** | `python server/tools/eval_ai_benchmark.py` | 推荐 **`54/54 (100.0%)`**（P50 `6.97 ms` / P95 `10.05 ms`）；引导 **`20/20 (100.0%)`**（P50 `7.39 ms` / P95 `8.76 ms`）；条件违反率 `0.0%` | **`PASS`** |
| **V2.3.4 正式签名包与小米真机证据** | B-5 `ootd-ai-v234-arm64-v8a-release-signed-0101.apk`（`224B426B...54FBA9`）拆包与真机遥测复核 | `apksigner` v2+v3 非 Debug 证书通过、`OOTD_API_TOKEN=""`、`allowBackup="false"`、9/9 GLB 匹配；小米 `25098PN5AC` 冷启 88ms、2412 帧 1 卡顿（0.04%）、PSS 211.28 MiB、Graphics 59.48 MiB、0 报错（见 [`V234_ANDROID_DEVICE_ACCEPTANCE.md`](V234_ANDROID_DEVICE_ACCEPTANCE.md)） | **`PASS`** |
| **安全卫生与树一致性检查** | 全分支私人路径 / 明文 MFA / 暂存区密钥扫描 + `git diff main 8d70605` | `PRIVATE_PATH_HITS=0`、`PLAIN_MFA_RETURN_HITS=0`、`BAT_EXISTS=False`、`GOLDEN_TREE_DIFF_LINES=0` | **`PASS`** |

---

## 五、团队联调与部署配置速查

### 1. 服务端关键环境变量
| 环境变量 | 默认值 | 说明 |
| --- | :---: | --- |
| `OOTD_MERCHANT_INVITE_CODE` | **`OOTD_AI_MERCHANT`** | 受邀商家注册邀请码；生产环境可覆盖为高熵自定义值，或设为 `""` 彻底关闭公开商家注册 |
| `OOTD_AUTH_PEPPER` | `""`（空） | 启用 TOTP 两步验证时**必填（≥ 16 位随机密钥）**；未配置时普通账密登录注册照常运行，但 2FA 设置接口安全拒绝（`503`），绝不落盘明文 |
| `OOTD_TRUST_PROXY_HEADERS` | `0`（关闭） | 仅当服务部署在 Nginx / Cloudflare Tunnel 等本机反代之后终止 TLS 时设为 `1` |
| `OOTD_API_TOKEN` | `""`（开发开放） | 服务端兼容旧版静态令牌模式的选配口令；账号会话模式由 `/v1/auth/*` 签发短期令牌接管 |

### 2. 队友拉取最新主干与快速复验命令（Windows PowerShell）
```powershell
git fetch --all --prune
git checkout main
git pull --ff-only origin main
git lfs pull

# 后端核心验证
$py = '.\server\.venv\Scripts\python.exe'
& $py server/tools/check_glb_lfs_assets.py
& $py -m unittest server/tests/test_v2_auth_privacy_system.py server/tests/test_server.py -v

# Web 验证
Push-Location web; npm run test:unit; npm run build; Pop-Location

# Android 验证
Push-Location android; .\gradlew.bat :app:testDebugUnitTest :app:assembleDebug --no-configuration-cache; Pop-Location
```

---

## 六、诚实能力边界与后续待办（绝不夸大）

以下事项尚未闭环，对外答辩与后续迭代须保持透明口径：
1. **V2.4 空间画廊新版真机压力与正式签名封包**：目前已完成小米 `25098PN5AC` 真机 2,412 帧遥测与正式签名核验的是 **V2.3.4 封板版 APK（`bc07c76`）**；包含空间画廊、AGSL 液态玻璃与 5 档天气窗的 **V2.4 `main @ 640721a` 新版**已通过 Pixel 10 Pro XL 模拟器视觉实测与 176 项 JVM 单测，但尚未在小米真机补录 10 分钟 FPS/PSS 压力遥测与新签 Release APK（含 ProGuard、正式生产 HTTPS 域名及新 `versionCode/versionName`）。
2. **真实一手商业与用户实证（外部阻塞）**：一手商家访谈有效样本仍为 `0`（6 家触达记录见 `interviews/records/TOUCH-LOG.md`，`simulated/` 仅作模板），真人试穿主观评价量表尚未采集（见 [`V234_COMPETITION_EVIDENCE.md`](V234_COMPETITION_EVIDENCE.md)）。
3. **几何细节与低优先级技术债（原 V2.4 待办 #1–#6）**：`bottom-003` 裤腰收缩微调、`top-002` XL 腋下穿出修复、`outer-002` 限幅平滑、Android/Web 2 处商品短名微差对齐、旧版 `TryOnScreen` 状态栏进入前值保存、Windows `test_reconstruct_jobs_api.py` `ResourceWarning` 清理。
4. **3 件参数化新品缩略图**：演示与录屏建议优先展示 5 件 2DGS 实拍成衣，视觉观感最自然。
