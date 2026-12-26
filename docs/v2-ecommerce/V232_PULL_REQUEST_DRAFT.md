# PR 标题

```text
feat(v2.3.2): 视觉质量修复、公开分享一致性、团队 PR #80/#82 统一集成与演示入口安全加固
```

---

# PR 正文草稿（可直接复制到 GitHub）

## 一、背景与目标

本 PR 基于 `main`（`856ac12`）汇总 V2.3 / V2.3.1 / V2.3.2 视觉质量修复与分享一致性改造（已通过 [GitHub Actions Run #63](https://github.com/niujin66/ootd_ai/actions/runs/51890003665) 5/5 CI），并完成与团队两条在途 PR（[#80](https://github.com/niujin66/ootd_ai/pull/80)、[#82](https://github.com/niujin66/ootd_ai/pull/82)）的统一集成与演示启动入口安全加固，形成单一可验证、可回退的团队开发基线。

> 本 PR **未修改**原始 8-SKU 资产目录 `shared-models/fullbody-2dgs-v5-ecommerce-8sku/`，4 件视觉候选独立存放于 `shared-models/candidates/v23-visual-fixes/`。

## 二、主要改动

### 1. V2.3 → V2.3.2 核心成果（基线 `933a3f0`，17 commits）
- **CI 与 LFS**：启用测试 Job 的 Git LFS 与 `check_glb_lfs_assets.py` 预检，修复 `OOTD_AUTH_TOKEN`/`OOTD_AI_MODE` 环境变量。
- **候选视觉修复**：`bottom-003.glb` 切除手部/前臂寄生囊肿与裤脚毛边；`top-003.glb` / `outer-002.glb` 领口重塑消除面部遮挡并校准色温/法线柔化；`top-002.glb` 下摆与袖口微延展（印花零位移）；`web/src/catalog.ts` 对齐 `top-003` / `bottom-003` 真实款式名称。
- **算法与缓存**：升级 `garment-adapt-v2.3.2` / `cache-v2.3.2`，新增小码外套负余量拦截与旧版本内搭引用拒绝逻辑，避免缓存串版。
- **公开分享一致性**：共用 `evaluate_layered_decision` / `resolveLayeredDecision`，公开分享 `02`/`08` 冲突外套严格拦截（`409`）并展示只读决策条；显式缺失尺码拒绝静默回退 `M`；单件按需解析。
- **Web 体验与性能**：视口自适应取景（保留用户角度）、Toast 避让安全区、跳过未变槽位适配（冷/热 21 次换码 P50 `902 ms / 496.5 ms`）。

### 2. 集成 PR #80（作者：@uniquebugle-stack，提交 `72278c8`）
- `server/asset_validation.py` 静态入库穿模检测改为**最近人体三角面精确欧氏距离 + 有向法向同向筛选**（`outward_surface_ratio < 50%` 自动回退全样本，测量失败直接阻断校验）。
- 原始 8-SKU 入库误报显著消除：`bottom-001` `10.40% → 0.36%`、`bottom-002` `10.50% → 0.24%`、`top-001` `3.73% → 0.16%`、`top-002` `6.23% → 0.43%`、`outer-001` `1.60% → 0.00%`。
- 更新 `docs/v2-ecommerce/a4-8sku-delivery-report.md` 纠正旧口径注释，新增 7 项单元测试。

### 3. 人工融合 PR #82（作者：@Journey668，提交 `db2b4f2` + `df5b60b`）
- 严禁整文件覆盖，逐模块人工融合 4 个前端文件（`web/index.html`、`web/src/main.ts`、`web/src/merchantWorkbench.ts`、`web/src/styles.css`）：
  - **保留** V2.3.2 远端 RBAC `/v1/merchants` 授权店铺过滤、401/403/5xx 错误保护与分享决策条；
  - **吸收** PR #82 的两家示范店 6 条按店隔离本地种子、单一 `#merchantShopSelect` 与统一事件绑定、暗调画廊横幅主题与纵向 flex 排布；
  - **补强** `ootd_v2_merchant_demo_v1 → v2` 自动平滑迁移、单行下拉/按钮防折行，并将只读分享 `#wornSummaryBadge` 移至底部控制栏上方避免轻压人台头顶发梢。

### 4. 演示启动入口安全加固（提交 `d0d8c84`）
- `server/scripts/start_v232_candidate_demo.py` 增加 `.ootd_v232_demo_workspace.json` 专属目录标识、白名单条目校验、仓库根与受保护目录黑名单、符号链接与 Windows 目录联接拦截，拒绝清理不明归属目录，日志零明文 token。
- 新增 `server/tests/test_v232_candidate_demo_safety.py`（5/5 通过）。

## 三、测试与验证证据

- **Server 全量单测**：`227 tests` — **226 passed, 1 skipped**（Windows symlink 权限）, **0 failed**
- **PR #80 `test_uv_seam_gate.py`**：**15/15 OK**
- **演示安全 `test_v232_candidate_demo_safety.py`**：**5/5 OK**
- **资产入库校验**：原版 8-SKU `--integrity-gate` **exit 0 / 0 errors**；隔离库 `seed_v2_catalog.py` 原版与候选均 **exit 0（8 products, pending=[]）**
- **09 号严格 HTTP 12 组双跑**：原版 **12/12 MATCH**，候选 **12/12 MATCH**（均 exit 0）
- **Reconstruction CPU 单测**：**29 tests** — 28 passed, 1 skipped（缺历史 `v22-288cases/results.jsonl`）, 0 failed
- **Git LFS 预检**：`check_glb_lfs_assets.py` → `checked=19 errors=0`
- **Web 构建**：`tsc --noEmit && vite build` → 0 errors
- **Web 真实浏览器 WebGL**：覆盖本地双店隔离切换、云端授权切店（单次 `overview=1, products=1`）、错误 Token 401 保护、Case 11 露手与外套 S 码冲突拦截、`SHARE_01`/`SHARE_07`/`SHARE_02`/`SHARE_08`/`SHARE_WARN` 在 `961×917` 与 `1440×900` 及三主题下 0 重叠
- **Android Debug 构建与单测**：`assembleDebug testDebugUnitTest` `BUILD SUCCESSFUL`（135 tests: 125 passed, 10 skipped, 0 failed）；`app-arm64-v8a-debug.apk` SHA-256 `4cb69a362c6eb3a5e3804de91fca4e1e7198d97d5da99b7e39ba2cce0c2d186c`
- **沿用基线（`reconstruction/` 与候选 GLB 零改动）**：96/24/288 几何回归及 Codex 补跑的 18 组 144 视角光栅复核（详见 `outputs/v232-acceptance/codex-933a3f0/review.md`）

## 四、已知局限与未执行项

- **候选资产死字节**：`shared-models/candidates/v23-visual-fixes/bottom-003.glb` 在 `--integrity-gate` 下检出 4 个未引用 `bufferView`（死字节 `1382.04 KiB`），非严格入库与运行时正常，待后续重打包回收。
- **`vite.config.ts` 回退路径（已修复）**：已补齐回退至 `shared-models/fullbody-2dgs-v5-final/`，新克隆环境缺失 `outputs/fullbody-2dgs-v5-final/` 时本地 `npx vite` 可直接提供 `/demo-assets/manifest.json`（HTTP 200）。
- **视觉局限**：`top-002` XL 下摆/腋下因 `preset-M.glb` 烘焙深色底衣存在残余黑边；`outer-002` 低频褶皱起伏感与袖口偏蓬松；`top-003` 单穿配 `bottom-003` 腹部露灰高腰带。
- **未执行项**：Android 真机验收（未连接真机）、正式签名 Release APK、线上真实大模型评测、真人实穿对照实验。

## 五、队友协作与 PR 处置建议

- 合入本 PR 后，等价内容已包含 **PR #80**（保留原作者 `uniquebugle-stack` 提交）与 **PR #82**（`Co-authored-by: Journey668`），请负责人合入 `main` 后再礼貌关闭 PR #80/#82 并附本 PR 链接。

## 六、回退方案

- 资产一键回退原版 8-SKU：启动演示后端传 `--candidate-overlay-dir ""`。
- 单独回退 PR #80：`git revert 72278c8`；回退 PR #82 融合与微调：`git revert df5b60b db2b4f2`；回退演示入口加固：`git revert d0d8c84`。
- 完整基线回退：可随时切回已通过 CI Run #63 的 `feat/v2.3-visual-quality @ 933a3f0`。

## 七、合并前验收清单

- [ ] 新推送 `integration/v2.3.2-team-review` 的 GitHub Actions 5/5 全绿（含 Linux `open3d` 与 symlink 测试）
- [ ] 负责人审阅 `docs/v2-ecommerce/V232_TEAM_INTEGRATION_REVIEW.md` 并确认 `bottom-003.glb` 死字节后续跟进
- [ ] 与 @uniquebugle-stack、@Journey668 确认等价合入及原 PR 关闭顺序
