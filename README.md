# OOTD ATELIER · 衣序 2.0 / 2.4

**一句话定位**：面向中小服装商家与年轻消费者的 **B2B2C 三维电商试衣与跨店混搭平台**——商家低成本完成一次商品 3D 数字化上新，消费者按 S/M/L 标准人台或自定义五围人体免费逛店、360° 混搭新旧衣物、获取可解释尺码建议并分享搭配。

> 核心商业价值（降退货、提转化、省棚拍成本）属于**待实地实验验证目标**；未采集真实用户与商家数据前，不作已验证结论宣称。

## 最新主干进展：V2.3.4 封板 + V2.4 拆分支合入（`main`，`2027-01-02`）

- **主干按模块拆分支完成合入**：在无冲突合入 V2.3.4 封板基线（PR #95 `541a39d` + PR #94 `b34a39c`）后，已按安全审查建议拆分为 4 条独立分支逐一过测并以 `--no-ff` 合并至 `main`：
  1. **PR-A（`feat/v24-auth-server-core` → `9ecbf81`）**：后端账号认证、隐私中心、TOTP 2FA（`OOTD_AUTH_PEPPER` ≥ 16 位 Fail-Closed，零明文回退）、商家入驻邀请码门禁（默认 `OOTD_AI_MERCHANT`，禁止抢注既有店铺）、HttpOnly Cookie CSRF 与反代头可信来源校验；
  2. **PR-B（`feat/v24-auth-client-ui` → `0a7bd74`）**：Web 与 Android 端登录/注册邀请码、隐私协议与导出注销、系统设置与盲人高对比语音穿搭模式接线；
  3. **PR-C（`feat/v24-spatial-gallery-ui` → `b419630`）**：Android 北欧空间画廊、60% 雾面石英 AGSL 液态玻璃、数字衣架展厅（48 PNG）、5 档建筑落地窗气象动画与破框第 0 帧真 3D 悬浮成衣（同步 Web 端 3D 悬浮）；
  4. **PR-D（`feat/v24-download-portal` → `640721a`）**：100% 脱敏浅橡木双开衣柜官网下载页（`download/`，0 个 `.glb`）、`floating-garment-demo.html` 与同源静态托管路由。
- **详细报告与验收总账**：见 **[`V24_INTEGRATION_AND_RELEASE_REPORT.md`](docs/v2-ecommerce/V24_INTEGRATION_AND_RELEASE_REPORT.md)** · **[`V234_AUTH_PRIVACY_REVIEW.md`](docs/v2-ecommerce/V234_AUTH_PRIVACY_REVIEW.md)** · **[`V234_RELEASE_READINESS.md`](docs/v2-ecommerce/V234_RELEASE_READINESS.md)**。

## 衣序 2.2 分层叠穿与全项目集成验收（历史里程碑）

- **叠穿契约与缓存一致性（T01–T05）**：`server/app.py` 保留已校验内搭元数据并向 `adapt_garment_glb(inner_size_chart=...)` 透传服务端权威尺寸行；缓存升级 `cache-v2.2`（纳入内搭商品/版本/尺寸行/归属并 fail-closed）；12 组固定用例隔离 HTTP 实测实现 **12/12 冷热缓存与声明/下载/离线 GLB SHA 全一致**（`outputs/v22-integration/t05-after-fix`）。
- **双端原子提交与三态冲突回滚（T06–T10）**：Web（`web/src/v2ConsumerBar.ts`）与 Android（`TryOnViewModel.kt`）均引入双快照状态机（`lastCommitted` vs `staged`），实现 `none / render`、`warning / render_with_warning`、`incompatible / keep_previous_and_prompt` 三按钮拦截与缺字段「叠穿尚未校验」提示；冲突/失败/取消不增加试穿计数。
- **权限、公开分享与性能基准（T18–T22）**：补齐公开分享撤销 `owner_principal_id` 校验、私有键清洗、商品下架提示及 `/v1/merchant/overview` 店铺作用域隔离（`server/tests` 199/199 通过，1 skipped）；Web `?share=` 只读页跳过默认试穿并隐藏侧栏/编辑/上传入口；采集服务端性能基准（热缓存 P95 **`47.99 ms`**，未缓存冷启动 P95 **`1715.72 ms`**，瓶颈定位在高面数 `top-003`/`outer-002`）。
- **可撤回候选资产与阈值研究（T13–T16）**：在独立目录 `shared-models/candidates/v22-asset-fixes/`（未覆盖原 8-SKU 资产）产出 `top-003.glb` / `outer-002.glb` 领高修整候选；288 组对比显示 `outer-002` 显著改善但 `top-003 + outer-001` 有 10 组 `none→warning` 退化，故保持独立候选状态；阈值研究确认维持 **`2.5%`** 默认警示阈值。
- **当前明确阻塞项**：Android 真机实测与 10 分钟 FPS/PSS 压测（`adb devices` 为空）、Release 签名 APK 与 `apksigner` 验证（无授权 `release.jks`）、线上真实大模型评测（无 API Key）、商家访谈（T26）与 30–50 人用户实验（T27）。详见 [`29-v22-release-review-and-delivery.md`](docs/v2-ecommerce/29-v22-release-review-and-delivery.md)。

### V2.2 常用本地复验命令（Windows PowerShell）

```powershell
$py = '.\server\.venv\Scripts\python.exe'
# 1) 隔离 HTTP 12 组冷热缓存 + 双 SHA 严格验收（自动建临时库并关闭服务）
& $py server/tools/run_v22_http_acceptance.py --cases 12cases --output-dir outputs/v22-integration/t05-recheck
# 2) 服务端全量测试 & 几何/V2.2 专项 CPU 测试
& $py -m unittest discover -s server/tests -v
& $py -m unittest reconstruction/tests/test_garment_adaptation.py reconstruction/tests/test_mesh_weld.py reconstruction/tests/test_v22_layered_occlusion.py reconstruction/tests/test_v22_reconciliation.py -v
# 3) 服务端适配/缓存/下载性能基准
& $py server/tools/bench_v22_perf.py --output-dir outputs/v22-integration/t22-perf
# 4) Web 类型检查与构建
Push-Location web; npx tsc --noEmit; npm run build; Pop-Location
```

**V2.2 新增/关键 `report` 响应字段**：`layer_conflict_level`（`none | warning | incompatible | unverified`）、`recommended_client_action`（`render | render_with_warning | keep_previous_and_prompt`）、`layer_validation_status`（`verified | unverified`）、`layer_conflict_reasons`、`layer_metrics`、`vertical_anchor_shift_mm`。

## 衣序 2.0 核心能力闭环（`feat/v2-integration-and-optimization`）

- **B 端商家 3D 上新工作台（`web/`）**：直接以 `GET /v1/merchant/products` 为权威数据源同步草稿/上架/下架状态，支持 1 分钟视频重建上传、GLB 检查、尺码表录入、概览看板与明确错误分级（401/403/404/500/离线演示）。
- **C 端消费者商城与混搭试衣（`android/` + `web/`）**：
  - Android 新增「发现」商城 Tab（`StoreScreen.kt`）、双列商品卡片、搜索/分类/店铺/收藏筛选、商品详情与实时尺码建议、`StoreProduct` 一键试穿并上报幂等试穿埋点（`event_id`）；
  - 试衣间支持 S/M/L 预设与个人五围人体切换、跨店商品 × 个人旧衣叠穿、撤销/清空与公开只读搭配分享（`DELETE /v1/share/{id}` 取消分享、默认不公开私有人体）。
- **在线个性化全身生成（`POST /v1/persons/generate-body`）**：脱离外部手工工具，双轨支持 `smplx-fitted`（需本地授权权重 `OOTD_SMPLX_MODEL_DIR`）与默认零依赖 `parametric-deform`（纯 NumPy 实测 `~20 ms`，颈部接缝 `0.016 mm`），内置躯干水平截面周长近似自检（`measure_body_circumferences`）。
- **分区域服装自适应与统一穿模口径（`reconstruction/garment_adaptation/` + `POST /v1/garments/adapt`）**：按解剖区域平滑变形、区分全顶点与可见外表面两套穿模口径、阻尼多层碰撞修正与焊接法线重建，带磁盘缓存与过紧低可信告警。
- **可解释尺码推荐（`server/fit_evaluator.py`）**：支持版型（`slim/regular/relaxed/oversized`）、面料弹性（`none/low/medium/high`）、穿衣偏好、备选码、风险提示与数据完整度。

## 快速文档导航（衣序 2.0 – 2.4）

| 模块 | 文档入口 | 说明 |
|---|---|---|
| **V2.4 拆分支合入与全端验收总报告** | [V24_INTEGRATION_AND_RELEASE_REPORT.md](docs/v2-ecommerce/V24_INTEGRATION_AND_RELEASE_REPORT.md) · [V234_AUTH_PRIVACY_REVIEW.md](docs/v2-ecommerce/V234_AUTH_PRIVACY_REVIEW.md) | 2027-01-02 主干 6 步合入拓扑、安全 P0/中危闭环、默认商家邀请码 `OOTD_AI_MERCHANT`、全端测试矩阵与诚实边界 |
| **V2.3.4 封板与真机独立核验** | [V234_RELEASE_READINESS.md](docs/v2-ecommerce/V234_RELEASE_READINESS.md) · [V234_ANDROID_DEVICE_ACCEPTANCE.md](docs/v2-ecommerce/V234_ANDROID_DEVICE_ACCEPTANCE.md) · [V234_FINAL_HANDOVER.md](docs/v2-ecommerce/V234_FINAL_HANDOVER.md) | V2.3.4 封板门禁、B-5 正式签名 APK + 小米真机拆包核验与移交回滚手册 |
| **V2.2 封版评审与交付总报告** | [29-v22-release-review-and-delivery.md](docs/v2-ecommerce/29-v22-release-review-and-delivery.md) · [V22_INTEGRATION_TRACKER.md](docs/v2-ecommerce/V22_INTEGRATION_TRACKER.md) | T01–T30 状态总表、12 组对照、候选资产与阈值研究、PR 草稿、真机手册与 150s 演示脚本 |
| **最新全仓审计与进度** | [05-current-technical-audit.md](docs/v2-ecommerce/05-current-technical-audit.md) · [DEVELOPMENT_TRACKER.md](docs/v2-ecommerce/DEVELOPMENT_TRACKER.md) | 架构图、28 条路由调用矩阵、P0/P1/P2 问题与验证证据 |
| **8 件商品与 S/M/L 规格** | [04-v2-catalog-and-body-spec.md](docs/v2-ecommerce/04-v2-catalog-and-body-spec.md) · [catalog-v2-8products.json](docs/v2-ecommerce/catalog-v2-8products.json) | 单一事实源清单、尺码表与 `preset-standin` 口径说明 |
| **96 组几何适配质量报告** | [15-asset-quality-report.md](docs/v2-ecommerce/15-asset-quality-report.md) | 8 商品 × 3 体型 × 4 尺码真实双口径穿模与可信度实测 |
| **实地验证工具包** | [店主访谈包](docs/v2-ecommerce/interviews/merchant-interview-kit.md) · [用户交叉实验问卷与脚本](docs/v2-ecommerce/user-study/crossover-study-protocol-and-survey.md) | 空白模板 + 零依赖统计脚本（无虚构数据） |

<details>
<summary>衣序 1.0 校赛阶段验收归档（2026-12-09 至 2026-12-14）</summary>

## 2026-12-14 初审前工程验收快照（`main @ a189187` 基准 + 文档同步）

- **最新主干修复与脱敏进展（`main`）**：
  - 已在 **[`TurntableStageController.kt`](android/app/src/main/java/com/ootd/ai/ui/TurntableStageController.kt#L109-L115)** 修复视口宽高比 `0.72` 附近镜距阶跃突变（`aspect ∈ [0.64, 0.80]` 改为 Smoothstep 平滑插值，并在 [`FrontendRedesignAndTurntableTest.kt`](android/app/src/test/java/com/ootd/ai/ui/FrontendRedesignAndTurntableTest.kt#L159-L189) 新增第 7 项连续扫描单测），同步对齐 [`server/README.md`](server/README.md) 视频 TTL（`3600 s`），彻底清理 [`docs/c-connect-troubleshooting-1201.md`](docs/c-connect-troubleshooting-1201.md) 测试隧道/开发口令示例与 3 份 `reconstruction/*.py` 个人路径默认值；
  - 已完成 **P0-1 ～ P2 初审前最终工程验收**，全部公开脱敏报告已发布至 **[`docs/final-acceptance-20261214/`](docs/final-acceptance-20261214/FINAL_ACCEPTANCE_REPORT.md)**（含测试总表、跨文档一致性审计、初审 8 件核对表及队长/真人待办清单）；
  - 已合并 **`feat/ci-open3d-runtime`（`3e97ec0`）**（GitHub Actions Run #19 [49106475521](https://github.com/niujin66/ootd_ai/actions/runs/49106475521) **5/5 Job 全绿**）、**`feat/android-atelier-redesign-turntable`（`19ee95d`）**（三屏工作室 + 圆形展示台）与 **PR #67 / #68 / #69 / #71**；**PR #66** 已关闭，**PR #70**（美化版 PPT）待口径融合。
- **2026-12-14 最新回归实测与真机核验**：
  - 后端服务 `server/tests`：**`144 tests OK`**（`skipped=1 [Windows symlink]`）；AI 推荐与引导模拟对照（`OOTD_AI_MODE=mock`，`v5-final`）：推荐 **`54/54`**（P50 **`4.75 ms`**）、引导 **`20/20`**（P50 **`3.97 ms`**），**仅作 mock 规则对照**；
  - 资产与展示台核查（`P0-4`）：`v5-final` 7 GLB + 展示台 2 GLB 共 **`9/9 clean`**，`SHA256SUMS.txt` `8/8` 匹配，精细定位 `top-001`（`max ΔE 15.16`）、`bottom-001`（`max ΔE 25.93`）、`outer-001`（`max ΔE 12.12`，仅 1 处）热点；
  - Android 端与洁净源码 ZIP 复验：新版 **`309` 文件**洁净源码 ZIP 敏感扫描 `0` 命中，在空白纯 ASCII 目录通过四端构建：`compileall` 退出码 `0`、`server/tests` `144 tests OK (skipped=2)`、`web` `tsc --noEmit && vite build` `0` 错（`744ms`）、`android` **`22` 类 `116` 项单测 `0` 失败、`0` 错误**（`skipped=10` 为无二进制 GLB 时的 `GlbProbeTest` 5 + `GlbSanitizerTest` 5；`FrontendRedesignAndTurntableTest` **`7/7` 全过**）；
  - B 岗 `12/13` 真机证据核验：已核实 `12/13` 签名 Release APK（`fc594e87...`）在真机上录制的 `147.22 s`（`1080×2400`，`74.121 fps`）演示视频及 6 张 `1220×2656` 截图，实证三屏切换、V5 六衣、圆台共轴旋转与柔光/暗调切换；**`12/14` 修复版候选 APK（`ea005449...`）仍待真机补测与遥测留存**。
- **初审提交前必做待办（详见 [`HUMAN_ACTION_REQUIRED.md`](docs/final-acceptance-20261214/HUMAN_ACTION_REQUIRED.md)）**：
  1. **【最高优先】** 人工补齐初审报名表 `ootd队.xlsx`（当前仅填 `A3` 队名与「队员 1」，指导老师 1/2、队长、队员 2/3 仍空）并确认采用本地 V2 一致性修正版 8 份材料；
  2. **【真人外部验证】** 连接 Xiaomi 真机补测 `12/14` 候选 APK（`0.72` 平滑 + `logcat` + 10 分钟峰值 PSS + 断网冷启动）、在共享在线后端补跑 `OOTD_AI_MODE=ai` `54+20` 评测、在无 Windows 写限环境/GPU 端完成完整出模试穿闭环，并签署 `T4` 人工终签表。

## 快速文档导航

| 模块 / 主题 | 文档入口 | 说明 |
|---|---|---|
| **项目全局文档索引** | [docs/README.md](docs/README.md) | 全部 35+ 份技术、验收、状态与归档文档分类总览 |
| **最新进度与收尾计划** | [2026-12-13 进度总结](docs/project-status-20261213.md) · [校赛收尾任务书](docs/closing-tasks-20261209.md) | 当前红绿灯总览、实测数据、T2–T6 倒排推进表 |
| **整体架构与数据契约** | [docs/architecture.md](docs/architecture.md) · [docs/v5-final-release-notes.md](docs/v5-final-release-notes.md) | 端云系统边界、`/v1/*` 接口、V5-final 资产规范与 12/13 终端增量 |
| **Android 与展示台** | [android/README.md](android/README.md) · [三屏改版与展示台设计](docs/android-ui-redesign-and-turntable.md) | 三 Tab+全屏试衣/采集、圆台旋转控制、`arm64-v8a` 分包与真机联调 |
| **Web 工作台** | [web/README.md](web/README.md) | Three.js 影棚渲染、16 模型 LRU 显存回收、多模特与重建状态管理 |
| **服务端与评测** | [server/README.md](server/README.md) · [ai-eval-v5-final-20261209.md](docs/ai-eval-v5-final-20261209.md) | FastAPI 目录/鉴权/重建队列、双模 AI 推荐与 54+20 批量评测脚本 |
| **三维重建与资产仓库** | [reconstruction/README.md](reconstruction/README.md) · [shared-models/README.md](shared-models/README.md) | 2DGS V9 头/衣重建、通用头身协调、`person-002` 与 Git LFS 拉取校验 |
| **演示、答辩与初审打包** | [demo-and-defense-kit.md](docs/demo-and-defense-kit.md) · [初审材料整理与复验指南](docs/preliminary-submission-guide.md) | 1080p 录屏分镜、12 页 PPT 大纲、8 份初审文件与洁净源码复验步骤 |

## 2026-12-09 全仓工程审查与最终版收口（`fullbody-2dgs-v5-final`）

- **统一终版资产包 [`shared-models/fullbody-2dgs-v5-final`](shared-models/fullbody-2dgs-v5-final)**：由经通用头身协调管线（[`head_body_harmonization.py`](reconstruction/head_body_harmonization.py)）融合优化的 V5 4K `person-001.glb`（`12.35 MiB`，含 4K 头部与 2K 躯干贴图，头身中位 `ΔE2000: 12.16 → 4.53`）与 6 件统一坐标系的精选衣物组成（去青绿 `outer-001` + 吸收 `v5-g12` 接缝修色版 `top-001`/`top-002`/`bottom-001`/`bottom-002`/`outer-002`，全包 `27.91 MiB`，解压 RGBA 显存约 `136.0 MB` / 含 Mipmap 约 `181.3 MB`，`content_digest = 681623f0fc562485ee73a3f3deecc9e70c55b14a981585a130b33edad250c0bb`）；**完整保留 [`shared-models/fullbody-2dgs-v4`](shared-models/fullbody-2dgs-v4) 回退包不覆盖**。
- **全端真实多模特切换**：打通 `GET /v1/persons` + `display_name` + `body_measurements` + `source` 全链路，Web（`#remotePersonBar`）与 Android（`CatalogApi.persons()` / `RemotePersonPickerDialog`）均可独立切换人物与目录，清除旧人物选中衣物、不再硬编码 `168/60`。
- **衣物管线、异步重建与推荐可靠性**：加固 PR #66 有符号 SDF 穿模/多轴拟合与 PLY/UV 焊接；重构 `/v1/reconstruct/jobs`（`bottom` 明确拒绝返回 422、取消/发布原子锁 409 冲突、进程树清理、视频 TTL、`413` 上传限流与环境变量化）；强化 `recommender.py` 5 条硬规则与确定性护栏，在 `v5-final` 上跑通 **54 条推荐 + 20 条采集引导评测**（`mock` 模式 `100%` 命中与零违规，离线模拟 LLM 异常纠偏回归全过）。
- **资产质量门禁与自动化 CI**：`server/asset_validation.py`、`reconstruction/mesh_weld.py`、`check_package_seams.py` 新增非流形边、焊接边界环、GLB 禁用扩展与共线法线切平面穿模检查（`v5-final` 全部衣物实测穿模率 `1.6%–11.7%`）；新增 [`.github/workflows/ci.yml`](.github/workflows/ci.yml)（5 个 CI Job）。
- **诚实能力边界声明**：
  1. `person-002` 因缺少真人 360° 采集与实测数据，**仅完成真实 SMPL-X 权重的 `tech_verify_only` 工程闭环与客户端 `stand-in` 切换验证**，不宣称真人第二模特已完成；
  2. 当前仓库实测报告中 `54+20` 批量评测口径为 `OOTD_AI_MODE=mock` 与离线模拟 LLM 纠偏回归；线上真实大模型实测待 C 岗在共享测试后端补全；
  3. 新合入的 Android 三屏改版与 3D 展示台 APK 的 Xiaomi 真机长稳性能与远端 GPU 录屏待连接目标设备补齐；
  4. 本仓库仅公开源码与脱敏文档，个人原图/视频/API Key/未授权第三方权重（`SMPLX_NEUTRAL_2020.npz` 等）均已严格隔离排除。

<details>
<summary>历史进度归档（2026-11-13 至 2026-11-26）</summary>

### 2026-11-26 晚收口进度

- **`top-003` V9.1 实拍出模与「写实全身 Demo」合龙排期落地**：在隔离工作区完成 `top-003` 全流程 V9.1 重建（`90/90` 一次性纯衣注册 `1.359 px`、`analyze_capture.py --sparse` 12/12 扇区 100% 覆盖、开启 `DA2` + `Taubin 12` 消除前腹凹凸大坑，导出 `7.91 MB` 清洁 GLB，前景 PSNR `32.439 dB`）；已同步裁剪对齐 V9 真人头部供 A 拼接 `person-001_v2`（真人头 + 固定下装鞋履 + 3 件独立上衣 `fixture-face-04`），详见[11/26 晚合龙分工](docs/first-week.md)。

### 2026-11-25 开发进度

- **纯本地开源 AI 辅助头部重建 V9 跑通并通用化**：在隔离工作区完成量化定位与 V9 消融——采用 `SegFormer` + `SuperPoint+LightGlue` 纯前景 SfM（`85/85` 注册、`1.4267 px`）+ `Meta Sapiens2-Normal-0.4B` 法线先验（面部余弦 `0.8697`）+ 头部解耦 6-DoF 可微位姿对齐，将正脸双瞳重投影漂移从 `12–18 px` 降至 **`2.62 px`**，前景 PSNR **`25.95 dB`**，`num_boundary_loops = 2`，消除歪脸/左眼窝畸变与后脑勺 `270°` 断崖死线。已将通用无硬编码管线封装入 [`reconstruction/reconstruct_head_v9.py`](reconstruction/reconstruct_head_v9.py)。
- **AI 采集引导话术与衣物 V9 管线迁移落地**：基于 V8/V9 实测同步升级服务端（`server/capture_guide.py`）与 Android 端（`DirectDeepSeekCaptureGuide.kt`、`CaptureGuideScreen.kt`）提示词，修复阶段 2 衣物模式误播报人脸提示问题；并将 V9 的 `SegFormer` 严格衣物掩码（兼容长款与闭合阴影兜孔）、两级 `SuperPoint+LightGlue` 前景 SfM 去畸变及 `facing^5` 逆光拉回烘焙/`export_glb_guard.py` 守护迁入 [`reconstruction/reconstruct_garment_v9.py`](reconstruction/reconstruct_garment_v9.py)，在实拍卫衣 76 清晰帧隔离冒烟中实现 `76/76` 注册（`1.3132 px`）与零背景/裤腿渗漏，详见[服装高斯转网格记录](docs/garment-gaussian-mesh.md)。

### 2026-11-23 冲刺任务卡（距离 12/7 功能冻结 14 天）

已同步发布 **11 月 23–30 日四人并行冲刺排期**：A 岗试用团队新跑通的「手机引导采集 → 质检 → 2DGS 转网格 → Blender 精修」流程制作 `top-003` 并沉淀耗时/精度对照；B 岗解决 `#44`、完成 Xiaomi 17 Pro 采集引导真机回归、APK 瘦身/性能采样与 R09 生命周期收口；C 岗搭建共享测试后端并完成 Q04-ai 30 条 + 采集接口 20 条量化评测；队长聚焦卫衣接缝/下摆、头部近景突破与重建质量消融研究。详见[当前任务卡](docs/first-week.md)与[A 岗扫描辅助建模实操指南](docs/a-scan-modeling-trial-guide.md)。

### 2026-11-22 开发进度

- **主线里程碑（`main`）**：已合入 PR #45（03b 四视角 B 侧预检证据 10 张截图与四判据），完成 `deepseek-flash` 真实 AI 推荐（Q04-ai）与新增后端采集质检接口 `POST /v1/capture/guide`；后端自动化共 **102 项**（101 通过、1 因 Windows 符号链接权限跳过）。
- **Android 端两段式实时采集引导（`feat/android-capture-guide`）**：完成「先远景 12 扇区定骨架 → 一镜慢推近补面部/领口特写」CameraX + ML Kit + 传感器流水线、3 步透明虚线框引导界面及「手机直连 DeepSeek」调试入口（密钥仅存本机 `SharedPreferences`，不入库）。已完成 Android SDK 37 环境配置与 `assembleDebug`（`82.06 MB`），66 项端侧单元测试全部在 JVM 通过，华为鸿蒙真机实装打开无闪退；真机带 Key 实拍直连 AI 与逐格补拍全流程验收仍待开展。

### 2026-11-21 交接进度

卫衣扫描推进到第 45 轮。袖口过渡带已重铺，帽片已接回衣身；帽缘更平顺，接缝仍有 92 条单侧边。移动端验收沿用 03b 的短袖和 POLO。[实验记录](docs/garment-gaussian-mesh.md)

B 已在 Xiaomi 上复测 Android PR #41 的最终提交，C 已在模拟器验证坏模型回退和离线恢复。11 月 22–23 日的重点是用同一安装包独立验收 03b 两衣、异常中断和尺寸口径。[当前任务卡](docs/first-week.md) · [验收记录](docs/acceptance-record.md)

### 2026-11-19 服装重建进度

单条环绕视频的 199 帧已在同一相机模型中对齐，离线流程已跑通 2DGS、三角网格提取与 GLB 回读。第 33 轮去除了衣摆下方的长条杂面，作为当前实验底版。第 36 轮恢复了一处袖口的外轮廓，并试做被手腕遮挡的内衬。接缝仍缺少共用边，斜侧视图有尖片，暂未通过外观验收。手机端实衣包的状态仍以 03b 联调记录为准。见[服装高斯转网格记录](docs/garment-gaussian-mesh.md)和[验收记录](docs/acceptance-record.md)。

03b 已登记两件实衣的领口静态预检和首件胸宽成对测量。导出后材质检查工具已入主分支。尺寸定版、合并版 APK 的两衣外观和独立真机验收待确认。

### 2026-11-18 状态校正

候选包 SHA 校验、Android 坏模型拦截及材质兼容修复已随 #37–#39 合入。基于 `main@80de331`，两衣兼容包 `fixture-face-03b` 已通过正式后端入口的隔离导入，三项资产的 SHA-256 一致，后端回归 81 项中 80 通过、1 跳过。合并版 APK 回归、两衣真机外观、独立验收和真实 AI 调用仍待实测。详见[验收记录](docs/acceptance-record.md)。

11/18–21 的安排为：A 与 C 对齐 03b 清单并回执、按 A04 口径配合四视角逐件核对，B 用合并版 APK 做切换与异常边界回归，C 走正式导入并独立验收，队长先按 A04 定尺寸口径、再做首页三步引导并定演示版本。以下旧表和排期为历史状态，冲突处以本段、当前任务卡和后续实际验收记录为准。

### 2026-11-13 历史进度

| 部分 | 当前结果 |
| --- | --- |
| 本人人物 | 照片重建已运行。B 版体型获得本人确认，作为衣物适配基准 |
| 面部外观 | 头部已做轮廓体积、PIXIE、UV、多视角拟合与 MICA 等对照。留出帧下巴偏差降到 4.3/4.4 px，耳位与颌线仍偏离本人，外观未通过；11/15 前不新增头部实验 |
| 电脑换衣 | 同一人物和两件合成测试短袖可旋转、切换，切换保持视角 |
| 后端 | 资产校验、导入、四接口及推荐适配器已实现。解压源码后复跑 73 项，72 项通过、1 项跳过，四接口冒烟通过。11/15 晚 C 补上 R06（推荐解析严格）、R10（超时与额度），新增 8 个测试和一套纯标准库的故障注入工具（`server/tools/`），待 C 的 Python 3.13 环境复跑 |
| Android | B03 与样式改进已由 PR #24/#25 合入。B 有真机目录、推荐、降级恢复和缓存命中记录，C 已复核；C 独立真机、最后远端包离线恢复及旧响应等异常仍待验 |
| 真实衣物 | top-001 v2 经 C 复核通过（仅首件），胸宽口径待最终定版；截至本轮核查未找到独立 top-002 交付，蓝色翻领 POLO 是当前优先任务 |
| AI 推荐 | C、B 均复现项目 FastAPI 的匿名 mock 服务，已有手机联调记录；真实模型调用与效果未验证，仍缺模型凭据 |

11 月 13–15 日按[冲刺任务卡](docs/first-week.md)执行：A 交第二件实衣，B 修换衣可靠性与离线恢复，C 开发后端并独立联调，队长用 1–2 小时完成首页使用引导。11/14 19:00 目标为两件实衣真机换装，11/15 19:00 复测可靠性与真实 AI，11/16 更新参赛快照。时间为内部目标，完成情况以实际交付和验收为准。

内部测试使用过 `fixture-face-01` 和 `fixture-face-02`，固定 `pose-001`；前者两件衣物是合成件，C 的后者记录中 top-002 仍为同哈希占位。两件独立真实衣物齐全后由 C 发布新候选目录，再由 B/C 真机复测。首件通过不代表整包通过。

[参赛材料](competition/)的开发、技术、测试和 AI 交互记录已补充 11 月 21 日进展。文件名暂保留“待填”，报名表的队名待确认。源码 ZIP 为此前草稿，冻结时按实际实现重新生成并复验。

</details>
</details>

## 队员从这里开始

- [docs/README.md](docs/README.md) 汇总仓库全部技术架构、验收记录与历史归档文档入口。
- [校赛阶段收尾任务书（12/09–12/15）](docs/closing-tasks-20261209.md)写明距离 `12/15` 竞赛提交的收尾排期、责任人、命令与终稿核对表。
- [Android](android/README.md)、[Web](web/README.md)、[后端](server/README.md)、[三维重建与预览](reconstruction/README.md)、[Git LFS 共享模型库](shared-models/README.md)分别提供各端运行与构建步骤。

个人影像位于 `local-data/`（已忽略），权重位于 `weights/` 或授权模型目录，资产与日志位于 `outputs/`（已忽略）。仓库公开保存源码与脱敏文档，严禁提交个人原始素材、密钥、`.env`、`.jks` 与第三方未授权权重。
