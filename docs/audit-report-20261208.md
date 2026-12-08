# OOTD AI 全仓工程审查报告与缺陷清单（2026-12-08）

**审查基线：** `main@bf28563`（包含 `08e513f` 4K 水密人头定版与 `bf28563` 现状评估文档）
**待审 PR：** [#66 (`feat/a-seam-garments-p2`)](https://github.com/niujin66/ootd_ai/pull/66)
**审查日期：** 2026-12-08
**执行原则：** 先全仓逐行审查与输出缺陷清单，再在独立功能分支按 `P0-1 -> P0-2 -> P0-3 -> P1` 严格顺序逐项修复、验证并提交独立 commit；绝不直接覆盖 `fullbody-2dgs-v4` 或混淆实验资产与真实资产。

---

## 一、仓库基线与运行环境核验（已验证事实）

| 核验项 | 实测状态 | 说明 |
| --- | --- | --- |
| Git 基线 | `main@bf28563` | 工作区干净，已切至 `feat/v5-engineering-hardening` 执行修复 |
| 重建 Python 环境 | `C:\Users\73246\anaconda3\envs\dl_env\python.exe` | 具备 `open3d` / `trimesh` / `scipy` / `PIL` / `numpy` |
| 服务端 Python 环境 | `server/.venv/Scripts/python.exe` | 具备 `fastapi` / `httpx` / `pytest` / `trimesh` |
| Blender 环境 | 本机未安装 `blender.exe` | PR #66 原脚本在队友 A 的 Blender 4.2.9 下编写；P0-1 需抽象纯 Python/NumPy 核心实现 + 保留 Blender Headless 兼容入口，使无 Blender 机器和 CI 均可完整单测，同时保留 Blender 集成测试 |
| `SMPLX_NEUTRAL_2020.npz` | 本地存在（非仓库文件） | 仅用于非商业科研授权本地测试，严禁上传仓库 |
| 本地 v5 / 2DGS 资产 | `outputs/fullbody-2dgs-v5-head4k`（`v5-head4k-r3`）、`shared-models/2dgs-checkpoints/{garment-hanger-v1,garment-hoodie-v2}` | `v5-g12` 与 `v5-p2` 当前未合入 `shared-models/`，仅存在 Git LFS 下的 `fullbody-2dgs-v4` 及两件扫描衣物点云权重 |
| `.github/workflows/` | **不存在** | 仓库当前没有任何自动化 CI 门禁 |
| Android 真机设备 | `adb devices` 当前无在线真机 | 可在本地完成 `arm64-v8a` Release APK 编译与 JUnit 单元测试；实机冷启动/内存/GPU 渲染采样需连接真机补充 |

---

## 二、P0 级阻断缺陷清单（必须优先修复）

### P0-1：PR #66 衣物生成与贴合管线缺陷（禁止直接合并）

审查对象为 PR #66 中的 4 个脚本：

1. **`reconstruction/reconstruct_from_pointcloud.py`**
   - **PLY 文件头 EOF 死循环（第 25–27 行）**：`while b"end_header" not in header: header += f.readline()` 未判断 `line == b""`，遇到空文件或缺少 `end_header` 的损坏 PLY 会无限死循环。
   - **缺失格式、属性与字节校验（第 28–38 行）**：未校验 `ply` 魔数与 `format binary_little_endian`；`props = [l.split()[-1] for l in lines if l.startswith("property float")]` 直接丢弃非 `float` 属性（如 `uchar`/`double`）且假设紧密 float32 布局，遇到混合属性 PLY 会发生严重字节偏移错位；未校验顶点数量 `> 0`、实际文件剩余字节是否足够，以及必需属性（`x/y/z` 与颜色 `f_dc_*` 或 `red/green/blue`）及坐标有限性（NaN/Inf）。
   - **未执行 glTF 扩展清理（第 112 行）**：直接 `tm.export(args.out)`，未经过 `export_glb_guard.strip_file` 检查/剥离 Filament 禁用扩展。
2. **`reconstruction/build_procedural_garment.py`**
   - **个人电脑绝对路径硬编码（第 23 行）**：`TEX = r"D:\Desktop\软创\_work\textures"`，在其他机器与 CI 上直接报 `FileNotFoundError`。
   - **Solidify 前未焊接 UV 拆分顶点（第 313–323 行）**：直接取人台网格切片并在未合并 UV 重合顶点的情况下执行 `SOLIDIFY`（第 193–202 行）和 `smooth`（第 205–213 行），会在 UV 接缝边界处生成内部双层壁并把接缝拉开撕裂。
   - **无符号最近距离推挤（第 216–239 行）**：`push_out` 仅使用无符号 `d = bvh.find_nearest(v.co)[3]` 且无内外侧判定：深穿模顶点只要到体表距离 `>= min_clear` 即被跳过不修，浅穿模顶点按 `v.co - loc` 计算反而进一步向人体内部推挤。
   - **不可导入测试（第 20–24 行 & 第 305–347 行）**：模块顶层直接解析 `sys.argv` 并执行生成逻辑，无法在单元测试中导入调用。
3. **`reconstruction/fit_scanned_garment.py`**
   - **无视 `slot` 定位逻辑错误（第 87–97 行）**：`place_on_body(ob, body_lo, body_hi, slot)` 虽然声明了 `slot` 参数，但函数体内未使用，一律按 `top_z = body_hi[2] - 0.20` 将衣物顶部对齐人体肩线——导致 `bottom`（裤装）也会被错误挂在肩膀位置。
   - **无符号 `push_out` 缺陷（第 100–123 行）**：同样使用无符号 `bvh.find_nearest`，无法识别并推挤人体内部的深穿模顶点。
   - **不可导入测试（第 19–23 行 & 第 206 行）**：顶层直接读写命令行参数并执行 `main()`。
4. **`reconstruction/conform_to_body.py`**
   - **`MAX_GAP` 恒等失效 Bug（第 74 行）**：`target = min(max(best + MIN_GAP, MIN_GAP), best + MAX_GAP)` 中，由于 `best > 0` 且 `MIN_GAP < MAX_GAP`，结果恒等于 `best + MIN_GAP`。不仅完全丢弃 `MAX_GAP` 与当前半径 `r`，还会把原本宽松合体的外套/褶皱强行压扁成紧身贴皮。
   - **单轴最近/最远交点跨侧跳变（第 55–70 行）**：对所有高度统一取单一中轴 `a = (0, cy, v.co.z)` 做射线并取最远交点 `best = max(best, ...)`，没有区分近侧命中与远侧命中——射线从躯干或裤腿内侧穿过空隙击中手臂或另一条腿外侧时，会把近侧衣物顶点直接拉到人体另一侧。
   - **无法处理非单一连续横截面区域**：对左右双腿、裆部分叉、腋下、肩部均采用单中心轴，缺少分支局部轴心或有符号表面场分解，导致裤装双腿内侧与腋下出现拉扯桥接与穿模。

---

### P0-2：异步重建任务链路安全性与正确性缺陷

审查对象：`server/reconstruct_jobs.py`、`server/app.py`、`web/src/catalog.ts`、`web/src/main.ts`、`web/index.html`。

1. **下装 (`bottom`) 错路由到上衣拟合器（`server/reconstruct_jobs.py:532-533` & `server/app.py:584`）**：
   - `app.py:584` 放行 `slot="bottom"` 入队，但 `reconstruct_jobs.py:532-533` 传入 `--slot ("outerwear" if job.slot == "outerwear" else "inner_top")`，把下装视频错误拟合到上身肩线。
2. **多模特头部嫁接隐式回退 `person-001`（`server/reconstruct_jobs.py:251, 488-492`）**：
   - `submit_job` 仅当 `mode == "garment"` 时检查目标人物是否存在；`mode == "head"` 时跳过检查，且 `_default_gpu_runner` 第 488–492 行在找不到 `job.person_id` 的身体资产时静默回退到 `outputs/fullbody-real-03-fixed/person-001.glb`，造成 `person-002` 等新人物错误嫁接到 `person-001` 身体上。
3. **取消与资产发布存在竞态条件（`server/reconstruct_jobs.py:373-401`）**：
   - `_run_job` 在第 373 行检查 `_is_cancelled` 后，未持有 `_lock` 即在第 380–390 行调用 `publish_uploaded_asset` 并写入 `status="succeeded"`（第 395 行）。此时若并发调用 `cancel_job`，会出现前端收到取消状态或正在取消，但服务端却把新版本资产发布进数据库的情况。
4. **子进程树未清理、临时目录与原始视频无回收（`server/reconstruct_jobs.py:328, 333-344, 464-466`）**：
   - 取消仅调用 `proc.terminate()`，Windows 下无法终止派生出的 2DGS/COLMAP/Blender 子进程树，也没有超时强杀升级；
   - `_cleanup_partial` 仅在 `except` 分支调用，任务成功或取消后 `work_dir` 与 `jobs_root/<job_id>/input.*` 原始采集视频会无限堆积，无保留期限（TTL）。
5. **前后端取消状态协议不对齐（`server/reconstruct_jobs.py:66`、`web/src/catalog.ts:697`、`web/src/main.ts:1326-1373`）**：
   - TS 接口 `ReconstructJobStatus.status` 缺少 `"cancelled"`；
   - Web 前端没有 `cancelReconstructJob()`、没有取消按钮，且轮询仅处理 `succeeded` / `failed`，遇到 `cancelled` 不会停止轮询也不会恢复按钮可点击状态。
6. **大文件先全量读入内存与个人本机路径硬编码（`server/app.py:337,589`、`web/src/catalog.ts:728`、`server/reconstruct_jobs.py:100,118,125-138`）**：
   - `/v1/assets/upload` 与 `/v1/reconstruct/jobs` 均先调用 `await request.body()` 把整个请求体载入内存再校验大小，缺少 `Content-Length` 预检和流式截断保护；Web 端 `submitReconstructJob` 同样未预检文件大小直接 `arrayBuffer()`；
   - `reconstruct_jobs.py` 硬编码了 `C:\Users\73246\anaconda3\envs\dl_env\python.exe` 与多处 `D:\gsscan\...` 路径，且提交真实 GPU 任务前无环境变量和 GPU/CUDA 可用性预检。

---

### P0-3：v5 资产统一与发布现状

- `fullbody-2dgs-v5-head4k-r3`、`fullbody-2dgs-v5-g12`、`fullbody-2dgs-v5-p2` 目前分别来自不同产出源，尚未统一在同一坐标、姿态、尺寸基准下，未生成唯一 `fullbody-2dgs-v5-final` 包与全量 SHA-256/`content_digest`，`shared-models/` 当前仅包含 `fullbody-2dgs-v4` 与扫描点云。

---

## 三、P1 级完整性与体验缺陷清单

| 编号 | 模块 | 已核验缺陷 |
| --- | --- | --- |
| **P1-1** | 多模特链路（Server / Web / Android） | `server/db.py:107-131` 与 `server/app.py:281-317` 的 `/v1/persons` 和 `/v1/catalog` 缺 `display_name`、`body_measurements`、资产 `source`；`web/src/catalog.ts:482-483` 对远端人物硬编码身高体重 `168/60`，无 `/v1/persons` 接口和人物切换组件；Android `CatalogApi.kt`、`CatalogModels.kt` 缺 `persons()` / `RemotePerson`，`TryOnScreen.kt:231` 固定拉取 `"person-001"` |
| **P1-2** | `person-002` 真人拟合 | `reconstruction/person002/adapters.py:16` 含个人路径默认回退；`fit_body_person002.py:332-333` 仅纳入正面 `front_wh_ratio`、未纳入侧面 `side_wh_ratio`；内部关节参考面与无关节 GLB 导出测量面存在微小不一致；`kintree_table` 父子索引缺集成核验；缺臂长/腿长/裆部局部比例与体重估算适用边界说明；尚未串联 V9 真实头部与重拟合全套衣物；实拍采集尚未补全前禁止宣称真人建模完成 |
| **P1-3** | AI 推荐可靠性 | `server/recommender.py` 缺深色/通勤同义词与主推槽位提示约束、缺 `outfit_garment_ids` 层级升序和槽位/标签确定性规则过滤、缺严格 `no_match` 规范；实测 Q04-ai（30 条）得分 `25/30`（5 条违规），评测集需扩展至 50+ 条固定样本 |
| **P1-4** | 资产质量门禁 | `server/asset_validation.py:534,541` 存在 `warnings` 重复追加 bug，且缺非流形边、边界环数、glTF 禁用扩展、UV 越界检查及独立头扫 vs 融合全身分项校验；`reconstruction/mesh_weld.py:285` 因 `passed=None` 导致 CLI 永远 exit 1；`check_package_seams.py` 未覆盖 SDF 间隙与穿模率联合审计 |
| **P1-5** | 端侧与 360° 验收 | `android/app/build.gradle.kts` 已支持 ABI 分包，但缺 `arm64-v8a` Release APK 体积/启动/加载/内存报告（真机指标需 `adb` 连机实测）；缺 Web 360° 全自动多模特 E2E 验收报告 |
| **P1-6** | CI 自动化 | 仓库完全缺失 `.github/workflows/`，未配置服务端、重建管线、Web、Android 与资产扩展门禁自动运行 |
| **P1-7** | 交付文档与打包 | `README.md` 与 `competition/` 下 Word/PPT/源码 ZIP 尚未基于最终代码与真实指标同步更新，源码包需用 `git archive` 生成并解压复验 |

---

## 四、后续实施路线图

1. **P0-1（Commit 2）**：修复 PR #66 四脚本并补全单元测试 + Blender 兼容集成测试 + 两件真实点云及程序化下装 4 视角实测验证。
2. **P0-2（Commit 3）**：修复异步重建任务（下装 422 拦截、头嫁接跨人物隔离、发布取消原子锁、进程树清理与视频 TTL、前后端取消状态对齐、流式上传限流与环境变量/GPU 预检）。
3. **P0-3（Commit 4）**：统一 `fullbody-2dgs-v5-final`，保留 `v4`，同步 `shared-models/`、独立测试库与 360° 视觉验收。
4. **P1-1 ~ P1-7（独立 Commit 逐项推进）**：多模特全栈联调、`person-002` SMPL-X 与测体深化、AI 推荐 50+ 用例 ≥95%、全量质量门禁、Release APK 与 CI、最终竞赛文档与源码 ZIP 打包复验。
