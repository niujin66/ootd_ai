# 衣序 OOTD AI V2.3.2 团队集成与合并前审查报告

> 唯一主仓库：`D:\软创文件\ootd_ai`（保留停留在 `feat/v2.3-visual-quality @ 933a3f0`）
> 独立集成验证 Worktree：`C:\ootd_v232_integration`｜分支：`integration/v2.3.2-team-review`（**仅本地，尚未推送**）
> 审查日期：2026-12-26｜算法 / 缓存版本：`garment-adapt-v2.3.2` / `cache-v2.3.2`
> 原始 8-SKU 资产目录：`shared-models/fullbody-2dgs-v5-ecommerce-8sku/`（相对 `origin/main` **零修改**）
> 候选资产目录：`shared-models/candidates/v23-visual-fixes/`（相对 `933a3f0` **零修改**）
> 授权边界：本轮未推送任何新增提交、未创建/合并/关闭任何 GitHub PR、未修改 `main` 与队友远端分支。

---

## 1. 分支关系图

```mermaid
gitGraph
    commit id: "dff5795"
    branch "PR#80 (uniquebugle-stack)"
    commit id: "5dfad0e (PR#80)"
    checkout main
    commit id: "856ac12 (PR#81 V2.2)"
    branch "PR#82 (Journey668)"
    commit id: "2295977 (PR#82)"
    checkout main
    branch "feat/v2.3-visual-quality"
    commit id: "eae31e9..933a3f0 (17 commits, CI#63 5/5)"
    branch "integration/v2.3.2-team-review"
    commit id: "72278c8 (cherry-pick PR#80)"
    commit id: "db2b4f2 (manual merge PR#82)"
    commit id: "d0d8c84 (demo safety hardening)"
    commit id: "df5b60b (share/shop UI polish)"
```

## 2. 关键分支完整 SHA 与提交差异

| 分支 / 引用 | 完整 SHA | 说明 |
| --- | --- | --- |
| `origin/main` | `856ac12d733b358c29b95196a76be0d3504a81a6` | GitHub 共享主线（已合入 V2.2 PR #81），本轮未变动 |
| `feat/v2.3-visual-quality`（本地 & `origin`） | `933a3f0daf81671405e6fe349d40eaf82692233c` | 领先 `main` 17 个提交，7 个 LFS 对象已同步，[CI Run #63](https://github.com/niujin66/ootd_ai/actions/runs/51890003665) **5/5 通过** |
| `origin/feat/v2-c-clearance-metric`（PR #80） | `5dfad0e8bb7cfa983f8e0a5c1ba2ba13f4e0392f` | 相对 `main` 领先 1 / 落后 28；相对 V2.3.2 领先 1 / 落后 45 |
| `origin/fix/v2-b-web-shop-switcher-and-share-banner`（PR #82） | `2295977c11c45e089e48d8c44c5f9f7f0178b7c3` | 相对 `main` 领先 1 / 落后 0；相对 V2.3.2 领先 1 / 落后 17 |
| `integration/v2.3.2-team-review`（仅本地） | `df5b60b`（及本报告提交） | 基于 `933a3f0` 试集成 PR #80、人工融合 PR #82、加固演示启动入口并完成 UI 微调 |

> 仓库局部 `.git/config`（非 `--global`）已补齐 `feat/v2.3-visual-quality`、`feat/v2-c-clearance-metric`、`fix/v2-b-web-shop-switcher-and-share-banner` 三条 `remote.origin.fetch` 映射，常规 `git fetch origin` 与 `git branch -vv` 现已正常跟踪。

---

## 3. PR #80（静态资产入库穿模检测口径）逐项审查结果

- **PR 链接**：https://github.com/niujin66/ootd_ai/pull/80｜提交：`5dfad0e` → 本地 `cherry-pick`：`72278c8ed788e849a27c84e3c9852c57acd9bf0c`（保留原作者 `uniquebugle-stack`）。
- **变更文件（零冲突）**：`docs/v2-ecommerce/a4-8sku-delivery-report.md`、`server/asset_validation.py`、`server/tests/test_uv_seam_gate.py`。

### 3.1 九项代码与算法审查

| # | 审查维度 | 结论 |
| :---: | --- | --- |
| 1 | 最近人体三角面距离计算 | **PASS**：基于精确 AABB 下界筛选 + `trimesh.triangles.closest_point`，绝不丢弃真正最近三角面，消除对人体顶点采样密度的依赖。 |
| 2 | 衣物外表面与内衬区分 | **PASS**：使用有向法向点积 `gn · bn >= 0.20` 仅统计朝外表面，避免双面壳内衬（`bottom-001/002`）被误判为穿模；同时保留 `raw_clipping_ratio` 供透明对照。 |
| 3 | 朝外样本不足 50% 回退逻辑 | **PASS**：`SURFACE_FILTER_MIN_RATIO = 0.50`，`top-002`（48.27% < 50%）与翻转网格测试均正确回退至全样本统计，杜绝绕序异常令门禁失效。 |
| 4 | 非水密人体网格处理 | **PASS**：`_ensure_outward_body_faces` 仅在所有边均为 2-邻接的闭合网格上按有向体积翻转；非水密实拍人体（`person-001`）保留原始导出绕序，不做强行闭合。 |
| 5 | 法线反转与退化三角形 | **PASS**：过滤 `area2 <= 1e-14` 退化面；顶点法线退化时回退至面法线。 |
| 6 | 异常输入与测量失败 | **PASS**：空网格、非有限坐标（NaN/Inf）、全退化人体均返回 `available=False` + `distance_error` 并在 `validate_package` 中直接 `report.fail(...)` 阻断，不再静默通过。 |
| 7 | 与 V2.3.2 动态适配/碰撞关系 | **PASS**：零改动 `reconstruction/garment_adaptation/`，不改变任何动态适配 GLB 输出、缓存键或层间冲突分级。 |
| 8 | 运行时间与内存开销 | **可接受**：原版 8-SKU `validate_package` 耗时 `8.00s → 21.10s`（+13.1s）；4 件候选覆盖包 `8.07s → 15.79s`（+7.7s）。算法按单点迭代 + `np.argpartition`，无 N×M 全量距离矩阵分配。 |
| 9 | 工具间统计口径一致性 | **已明确分层**：本 PR 仅修正**静态入库校验**指标，并在 `a4-8sku-delivery-report.md` 更正了旧注释中误写为 `trimesh.proximity.signed_distance` 的说明。 |

### 3.2 合并前后静态入库穿模指标对照表（`person-001` vs 未适配原始/候选单件，3000 均匀样本，阈值 `-2 mm`）

| 资产 | 原版 8-SKU 旧法 (`933a3f0`) | 原版 8-SKU PR #80 (`72278c8`) | 原版 `raw` / `outward_ratio` / `filter` | 候选覆盖 旧法 | 候选覆盖 PR #80 | 候选 `raw` / `outward_ratio` / `filter` |
| --- | ---: | ---: | --- | ---: | ---: | --- |
| `top-001` | 3.73% | **0.16%** | 2.17% / 84.13% / `True` | 3.73% | **0.16%** | 2.17% / 84.13% / `True` |
| `top-002` | 6.23% | **0.43%** | 0.43% / 48.27% / `False`(回退) | 6.53% | **0.47%** | 0.47% / 48.83% / `False`(回退) |
| `top-003` | 1.33% | **0.08%** | 0.10% / 84.00% / `True` | 6.93% | **4.46%** | 4.57% / 82.93% / `True` |
| `outer-001` | 1.60% | **0.00%** | 0.10% / 92.57% / `True` | 1.60% | **0.00%** | 0.10% / 92.57% / `True` |
| `outer-002` | 0.73% | **0.13%** | 0.27% / 78.53% / `True` | 3.33% | **0.48%** | 0.53% / 76.30% / `True` |
| `bottom-001` | 10.40% | **0.36%** | 1.03% / 83.43% / `True` | 10.40% | **0.36%** | 1.03% / 83.43% / `True` |
| `bottom-002` | 10.50% | **0.24%** | 0.67% / 82.40% / `True` | 10.50% | **0.24%** | 0.67% / 82.40% / `True` |
| `bottom-003` | 1.87% | **0.04%** | 0.33% / 87.40% / `True` | 1.83% | **0.00%** | 0.17% / 89.67% / `True` |

> **关键发现（非 PR #80 引入）**：运行 `validate_package(..., integrity_strict=True)` 时，原版 8-SKU 通过（`0 errors`）；而 4 件候选覆盖包检出 `bottom-003.glb` 存在 **4 个未引用 `bufferView`（死字节 `1382.04 KiB / 1415208 B`）**（非严格模式 `OK=True`，`20 warnings`）。本轮未擅自重导出候选 GLB 以保持 `933a3f0` 全部 SHA-256 基线有效，已列为第 11 节风险项。

---

## 4. PR #82（多店快捷切换与分享横幅）逐文件差异分析

- **PR 链接**：https://github.com/niujin66/ootd_ai/pull/82｜提交：`2295977` → 人工融合：`db2b4f24fdf53cdff5375d06f90b0ea4891c7b7e`（`Co-authored-by: Journey668`），后续 UI 微调：`df5b60b`。
- **冲突文件**：`web/index.html`、`web/src/merchantWorkbench.ts`、`web/src/styles.css`（全部人工逐块融合，严禁 `ours`/`theirs` 整文件覆盖）。

| 功能名称 | PR #82 实现方案 | V2.3.2 (`933a3f0`) 实现方案 | 双方差异 | 重复 / 退化风险 | 建议保留方案 | 实际处理结果 | 对应测试证据 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1. 商家多店快捷切换 | `elements.shopSelect` + `listen` | 模块顶部 `getElementById("merchantShopSelect")` 裸绑 | V2.3.2 散落绑定；PR #82 走统一 `elements` + `cleanupFns` | 重复绑定易致双请求 | 统一走 `elements.shopSelect` | 仅保留 1 个 `<select>` 与 1 个 `listen` | 静态 grep `1/1` + 浏览器单次切店 `overview=1, products=1` |
| 2. 授权店铺列表 | 混用 `knownShops` 与 `PRESET_SHOPS` | 严格只用 `/v1/merchants` | PR #82 远端模式有泄露本地预设风险 | **高退化风险** | 远端严格仅展示授权店 | `useRemoteApi` 时禁止混入 `PRESET_SHOPS` | 浏览器 B.2 仅显示 2 家授权店 |
| 3. `/v1/merchants` 接口 | 不存在（基于 `856ac12`） | 已对接 `fetchMerchants` | V2.3.2 独有 | 覆写会丢失 RBAC | 保留 V2.3.2 | 已保留 | 浏览器 B.2 `GET /v1/merchants 200` |
| 4. 商家/消费者权限隔离 | 未处理 401/403 隐藏下拉 | 有 401/403/5xx 保护 | V2.3.2 更完整 | 401 时泄露店铺风险 | 强化 V2.3.2 保护 | 401/403 清空 `authorizedMerchants` 并隐藏下拉 | 浏览器 B.1 错误 Token 返回 401 不泄露预设 |
| 5. 切店后商品列表刷新 | 按 `merchant_id` 过滤本地 + 调远端 | 调远端 | PR #82 补齐本地多店隔离 | 低 | 合并双方 | 远端调 API，本地用 `allLocalProducts` 过滤 | 浏览器 A（3 件 vs 3 件）+ B.2（4 件 vs 4 件） |
| 6. 切店后 KPI 刷新 | 本地按店重算，远端读 overview | 远端读 overview | 本地原为全店混算 | 低 | 合并双方 | 本地按店重算，远端读 overview | 浏览器 A（256 vs 214）+ B.2（0 vs 1） |
| 7. 两家演示店独立数据 | 预置 2 店 6 条 SKU（匹配 L-2） | 仅 1 家示范店 3 条 SKU | PR #82 完整对齐 L-2 | 无 | 吸收 PR #82 | 吸收 `PRESET_SHOPS` 与 6 条种子 | `step_62` / `step_64` 截图 |
| 8. 自定义店铺 ID 保存恢复 | `mergeShopsList` + `shops` 持久化 | 仅存单个 `shop` | PR #82 可保留历史自定义店 | 无 | 吸收 PR #82 | 已吸收 | 代码审查 + 构建通过 |
| 9. 本地演示 vs 真实服务端 | 未区分失败回退时清空授权列表 | 区分 404/401/403/5xx | V2.3.2 更严谨 | 中 | 合并双方 | 5xx 不覆盖本地，404 平滑降级 | 浏览器 B.1/B.2 |
| 10. 公开分享顶部横幅布局 | 仅移入 `#shareReadonlyBanner` | 绝对定位 `top: 14px/56px` 双横幅 | 缺 `#shareDecisionBanner` 会丢冲突条 | **高退化风险** | 纵向 flex 放入双横幅 | `#shareReadonlyBanner` + `#shareDecisionBanner` 居中纵向排布；`#wornSummaryBadge` 移到底部 `72px`（`df5b60b`） | `step_93_shot_1` / `step_93_shot_2` 零重叠 |
| 11. 暗色主题兼容 | 仅适配 `.share-readonly-banner` | 未适配暗色分享条 | 暗调画廊对比度低 | 中 | 扩展至全部决策条 | 已适配只读条 + 红/琥珀/灰决策条 | `step_80_shot_2` / `step_93_shot_2` |
| 12. 窄屏与窗口尺寸变化 | flex 纵向排布 | 固定 `top: 56px` | 折行时相互覆盖 | 中 | 用 flex + 紧凑间距 | `961×917` 与 `1440×900` 均 0 重叠、头顶留白充足 | `step_93_shot_1` / `step_93_shot_2` |
| 13. 分享决策提示条 | 无（`856ac12` 旧基线） | 有 `is-incompatible/warning/unverified` | V2.3.2 独有 | 若丢则破核心修复 | 100% 保留并加固 | 完整保留 | `SHARE_02`/`SHARE_08`/`SHARE_WARN` 实显通过 |
| 14. 网络失败与空数据态 | 基础 toast | 细粒度 HTTP 错误处理 | V2.3.2 更完备 | 无 | 保留 V2.3.2 | 失败时回滚下拉选中项 `prevShop` | `merchantWorkbench.ts:1069` |
| 15. 旧版 localStorage 兼容 | 直接切键至 `v2`（丢弃 `v1`） | 仅 `v1` | PR #82 直接换键会丢旧数据 | 中 | 补写 `v1 → v2` 自动迁移 | 首次无 `v2` 时自动合入 `v1` 店铺与商品 | 代码审查 + 构建通过（浏览器沙箱禁注入，见第 11 节） |

---

## 5. 功能保留与取舍说明

- **完整保留**：V2.3.2 的 RBAC 店铺鉴权、分享冲突 409 拦截与只读决策条、公共标准人台独立适配、`garment-adapt-v2.3.2`/`cache-v2.3.2` 版本管理、自适应相机取景、4 件候选模型及原始 8-SKU 零改动。
- **吸收队友成果**：PR #80 的精确三角面距离与外法向筛选门禁、PR #82 的按店隔离演示种子、单一 `shopSelect` 规范绑定、暗调画廊配色与 flex 纵向分享横幅布局。
- **主动修复**：补写 `v1 → v2` 缓存平滑迁移；加固 `server/scripts/start_v232_candidate_demo.py`（专属 `.ootd_v232_demo_workspace.json` 归属标记、白名单清理、禁止仓库根/受保护目录、符号链接与 Windows Junction 检测、日志不打印明文 token）；精简下拉框文本避免折行、为分享横幅紧凑排布并将 `#wornSummaryBadge` 移至底部控制栏上方避免轻压发梢。

## 6. 本地集成提交清单（相对 `933a3f0`）

1. `72278c8ed788e849a27c84e3c9852c57acd9bf0c` — `fix(server): use exact triangle surface distance and outward-surface filter for garment clipping gate`（cherry-pick PR #80，Author: `uniquebugle-stack`）
2. `db2b4f24fdf53cdff5375d06f90b0ea4891c7b7e` — `feat(web): integrate PR #82 multi-shop demo isolation, dark-theme banners, and v1 cache migration`（`Co-authored-by: Journey668`）
3. `d0d8c8412770c19856f1b46208e31177f3eb219c` — `fix(demo): enforce workspace ownership marker, protected paths, and symlink guards in candidate demo launcher`
4. `df5b60b` — `fix(web): tighten share banner spacing, place look caption above controls, and keep shop select single-line`
5. 本次提交 — `docs(v2.3.2): add team integration review and PR draft`

## 7. 队友贡献保留说明

- **`uniquebugle-stack`**（PR #80，`5dfad0e`）：保留原始 Git Author 与提交信息，完整集成至 `72278c8`。
- **`Journey668`**（PR #82，`2295977`）：因 3 文件与 V2.3.2 冲突且部分实现需适配新 RBAC/分享架构，采取人工逐块融合并在提交 `db2b4f2` 中显式标注 `Co-authored-by: Journey668 <3603783229sjy@gmail.com>`。

## 8. 自动化测试与构建结果（严格区分本轮实测 / 沿用基线 / 未执行）

| 模块 / 命令 | 状态 | 实测计数 / 耗时 | 归属 |
| --- | :---: | --- | --- |
| Server 全量 `unittest discover -s server/tests` | **PASS** | **227 tests**：226 passed, 1 skipped (`test_symlink_escape_rejected`, Windows symlink 权限), 0 failed（424.1s） | 本轮实测 |
| 其中 PR #80 `test_uv_seam_gate.py` | **PASS** | **15/15 OK**（0.185s，含 7 项新增） | 本轮实测 |
| 其中演示入口安全 `test_v232_candidate_demo_safety.py` | **PASS** | **5/5 OK**（33.8s，含 Junction 与非白名单拒删） | 本轮实测 |
| 资产入库 `validate_asset_package.py`（原版 `--integrity-gate`） | **PASS** | exit 0, 0 errors, 18 warnings（21.1s） | 本轮实测 |
| 隔离库 `seed_v2_catalog.py`（原版 & 4 候选） | **PASS** | 均 exit 0，`presets=4, merchants=2, products=8, pending=[]` | 本轮实测 |
| 09 号严格 HTTP 12 组双跑（原版 + 4 候选） | **PASS** | 原版 **12/12 MATCH**，候选 **12/12 MATCH**（均 exit 0） | 本轮实测 |
| Reconstruction CPU 单测（5 模块） | **PASS** | **29 tests**：28 passed, 1 skipped（缺历史 `v22-288cases/results.jsonl`）, 0 failed（12.55s） | 本轮实测 |
| Git LFS 预检 `check_glb_lfs_assets.py` | **PASS** | `checked=19 errors=0` | 本轮实测 |
| Web `tsc --noEmit && vite build` | **PASS** | 0 errors（780ms） | 本轮实测 |
| Android `assembleDebug testDebugUnitTest` | **PASS** | `BUILD SUCCESSFUL`（49s）；JUnit XML **26 files / 135 tests**：125 passed, 10 skipped, 0 failed, 0 errors | 本轮实测 |
| Android Debug APK（`arm64-v8a` / `x86_64`） | **产物已生成** | `app-arm64-v8a-debug.apk`（41,266,475 B, SHA-256 `4cb69a362c6eb3a5e3804de91fca4e1e7198d97d5da99b7e39ba2cce0c2d186c`）；`app-x86_64-debug.apk`（43,068,790 B, SHA-256 `9d98d07ff162352833b1435cd93f86b7b82bec7236bcbfe2396609a1174a45f4`） | 本轮实测 |
| 96/24/288 几何矩阵 & 18 组 144 视角光栅复核 | **沿用基线** | 本轮 `git diff 933a3f0..HEAD -- reconstruction/` 为空，未改变网格与候选 GLB | 沿用 `933a3f0`（含 Codex `review.md`） |
| 工程质量 `git diff --check` / 单一选择器 / 无 `console.log` | **PASS** | exit 0，`#merchantShopSelect=1`, listener=1, `console.log=0` | 本轮实测 |
| Android 真机验证 | **未执行** | `adb devices -l` 为空，未连接真机（严禁将 Debug 构建视作真机验收） | 外部阻塞 |
| 浏览器内 `v1 → v2` `localStorage` 注入实测 | **未执行** | 浏览器沙箱禁止 `evaluate`/直写 `localStorage` | 工具限制 |

## 9. 前端真实截图证据（均等待 `#stageLoader` 隐藏且 3D 渲染完成）

- 本地双店隔离切换：`step_88_shot_1_polish_local_shop.png`（单行 `轻工装通勤严选店 ▼`、`连接服务 →` 单行、KPI `2/1/214/0`）
- 云端授权店铺切换：`step_14.png`（`云端商家库`、仅 2 家授权店、KPI `4/0/1/0`、单次切店 `overview=1, products=1`）
- 试衣间 Case 11 与外套 S 码拦截：`step_20_shot_1.png`、`step_22_shot_1.png`（红色拦截条与 3 操作按钮、保留 L 码）
- 公开分享 `SHARE_01` / `SHARE_07`（柔光暖白 / 雾面冷灰）：`step_74_shot_1_share_01_1440_gallery.png`、`step_74_shot_2_share_07_1440_mist.png`
- 公开分享 `SHARE_02`（`961×917` 柔光暖白，微调后 0 重叠、头顶留白充足）：`step_93_shot_1_polish_share_02_961.png`
- 公开分享 `SHARE_02`（`1440×900` 暗调画廊，微调后高对比、0 重叠）：`step_93_shot_2_polish_share_02_1440_dark.png`
- 公开分享 `SHARE_WARN`（`1440×900` 暗调画廊，琥珀提醒高对比）：`step_80_shot_2_share_warn_1440_dark.png`

## 10. 三维几何五类统计口径严格区分

1. **静态资产入库检测（PR #80，`server/asset_validation.py`）**：未适配单件对 `person-001` 的精确点到三角面距离 + 外法向筛选（分母：3000 均匀采样顶点，阈值 `-2 mm`）。原版 8 件为 `0.00%–0.43%`。
2. **人体与服装动态适配检测（`reconstruction/garment_adaptation/`）**：单件经体型+尺码变形后的网格对目标体型预设（`preset-s/m/l`）的贴合与穿模率（沿用 `933a3f0`：96 组均值原版 `0.89%` / 候选 `0.86%`）。
3. **叠穿层间穿透检测**：内搭+外套双层交互外表面穿透率（`ext_io`/`ext_oi`/`obody`；沿用 `933a3f0`：288 组原版 `105/97/86`、候选 `110/89/89`）。
4. **最终 GLB 重新解析检测**：导出二进制重解析后的魔数、法线、死字节、`export_glb_guard` 与 SHA-256 校验（原版 `--integrity-gate` 0 errors；候选 `bottom-003.glb` 存在 4 个未引用 `bufferView` 死字节 warning）。
5. **多视角屏幕异常露出检测**：深度/对象 ID 光栅像素占比（沿用 Codex `outputs/v232-acceptance/codex-933a3f0/review.md`：18 组新增 `none` 共 144 视角，内搭异常露出均值 ≤0.02%）。

> 上述五类分母、方向与场景完全不同，严禁混用或相互替代。

## 11. 剩余风险及阻塞事项

1. **`bottom-003.glb` 候选资产 4 个未引用 `bufferView`**：死字节 `1382.04 KiB`，严格 `--integrity-gate` 报错（非严格入库与运行时正常）。建议下次重打包候选资产时回收死字节。
2. **`web/vite.config.ts` 回退路径（已修复）**：此前新克隆工作区无 `outputs/fullbody-2dgs-v5-final/` 时，本地 `npx vite` 默认 `/demo-assets/manifest.json` 会 404。现已补齐回退至 `shared-models/fullbody-2dgs-v5-final/` 并经无 `outputs/fullbody-2dgs-v5-final/` 目录实测返回 HTTP 200（`BYTES: 3489, PERSON: person-001, ASSETS: 7`）。
3. **已知视觉局限**：`top-002` XL 下摆与腋下仍存在因 `preset-M.glb` 烘焙深色底衣导致的小块黑边；`outer-002` 夹克表面低频起伏与袖口偏蓬松；`top-003` 单穿配 `bottom-003` 时腹部露灰高腰带。
4. **未执行的外部验收**：Android 真机实测与性能遥测、正式签名 Release APK、线上真实大模型评测、真人上身对照实验、`localStorage` `v1 → v2` 浏览器实测。
5. **静态校验耗时**：PR #80 使单次 8-SKU 校验从 `8s` 升至 `16–21s`（仅影响离线入库，不影响试穿运行时）。

## 12. 回退操作方案

- **回退整个集成分支**：保留未改动的 `feat/v2.3-visual-quality @ 933a3f0`（CI Run #63 全绿 5/5），随时可切回主仓库演示或基于它重开 PR。
- **单项回退**：
  - 回退 PR #80：`git revert 72278c8`；
  - 回退 PR #82 融合与微调：`git revert df5b60b db2b4f2`；
  - 回退演示入口安全加固：`git revert d0d8c84`；
  - 资产一键回退原版 8-SKU：启动演示后端时显式传 `--candidate-overlay-dir ""`。

## 13. 最终建议的 GitHub 合并顺序

1. **推送 `integration/v2.3.2-team-review`（待负责人批准）**，触发 GitHub Actions 5/5 CI 验真（含远端 Linux `open3d` + `test_symlink_escape_rejected` 实跑）。
2. 为统一集成分支创建 **唯一指向 `main` 的正式集成 PR**（使用 `docs/v2-ecommerce/V232_PULL_REQUEST_DRAFT.md` 正文），在 PR 中关联并致谢 PR #80（`uniquebugle-stack`）与 PR #82（`Journey668`）。
3. 合并前完成负责人审查与团队确认后，合入 `main`；随后礼貌关闭已通过等价内容合入的 PR #80 与 PR #82（注明已合入的具体 SHA，**切勿在未合入主线前提前关闭**）。

## 14. 是否达到团队统一开发基线的要求

**结论：是（具备推送统一集成分支并进入 GitHub 合并审查的全部技术条件；正式合并 `main` 前仍需完成本次新增 4 个提交的远端 CI 验证及负责人最终签核）。**
