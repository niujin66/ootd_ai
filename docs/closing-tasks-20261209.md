# OOTD AI 校赛阶段收尾任务书（2026-12-09 至 2026-12-15）

> **更新日期**：2026-12-14（初审提交前终验收尾阶段；最新验收全套报告见 **[`docs/final-acceptance-20261214/`](final-acceptance-20261214/FINAL_ACCEPTANCE_REPORT.md)**）  
> **当前代码基线**：`main`（已完整合入 `v5-final` V5 协调版人模、通用头身协调管线、**PR #67 / #68 / #69 / #71**、`feat/ci-open3d-runtime` 5/5 全绿 CI 修复、`feat/android-atelier-redesign-turntable` 三屏改版+展示台，以及 **`2026-12-14` `0.72` 镜距平滑修复、TTL 对齐与脱敏提交 `a189187`**；旧 PR #66 已关闭，**PR #70** 答辩 PPT 待最终口径确认）  
> **团队四岗**：队长 `@niujin66` ｜ A 岗（3D 重建与资产）`@VowVole` ｜ B 岗（Android / Web 客户端）`@Journey668` ｜ C 岗（服务端、校验门禁与集成测试）`@uniquebugle-stack`  
> **执行铁律**：已封口的工程链路严禁大规模推翻重做；严禁将 `Stand-in` / `tech_verify_only` 写成真人 `person-002`、严禁将 `mock` 评测写成线上大模型实测、严禁提交个人原始照片/视频/API Key/`.env`/`*.jks` 或第三方未授权权重（如 `SMPLX_NEUTRAL_2020.npz`）。

---

## 一、 已封口完成的工程基线（不再重复返工）

以下内容已在 `feat/v5-engineering-hardening` 分支完成开发并通过本机验证，校赛阶段原则上保持冻结，仅按真机/线上实测修必要 Bug：

| 对应任务书编号 | 落地内容与代表文件 | 当前已验证结果 |
| :--- | :--- | :--- |
| **P0-1 PR #66 衣物管线加固** | 新增 [garment_pipeline_core.py](../reconstruction/garment_pipeline_core.py)，修复 PLY EOF 读取、UV 焊接、有符号 SDF、同向射线拟合与腋下/裆部/双腿分叉贴合 | `reconstruction/tests` **50 tests OK (skipped=1 [Blender])**（含协调测试） |
| **P0-2 异步重建链路加固** | [reconstruct_jobs.py](../server/reconstruct_jobs.py)、[app.py](../server/app.py)、[main.ts](../web/src/main.ts)：`bottom` 明确拒绝返回 `422`、禁止跨人物回退、`publishing` 原子锁 `409`、进程树强杀、流式 `413` 限流、环境变量化、Web 取消态与轮询停止 | `server/tests` **144 tests OK (skipped=1 [symlink])** |
| **P0-3 `v5-final` 终版包统一** | 新增 [pack_v5_final.py](../reconstruction/pack_v5_final.py) 与 [shared-models/fullbody-2dgs-v5-final](../shared-models/fullbody-2dgs-v5-final)（V5 协调版 4K `person-001.glb` + 去青 `outer-001` + `v5-g12` 5 件接缝修色衣，全包 `27.91 MiB`，`content_digest = 681623f0fc56...`），淘汰 6 件破损新衣并保留 `v4` 回退包 | `export_glb_guard` **7/7 clean**；`validate_asset_package.py` 通过；`check_package_seams.py` 实测穿模率 `1.6%–11.7%` |
| **通用头身协调与无缝融合** | 新增 [head_body_harmonization.py](../reconstruction/head_body_harmonization.py) 与 `reconstruction/harmonization/` 子系统，实现语义掩码、CIELAB 频分肤色对齐、局部接缝焊接/法线过渡与头发细节增强（见 [验收报告](head-body-harmonization-report.md)） | V5 头身中位 `ΔE2000: 12.16 → 4.53`（-62.8%）、接缝分 `58.50 → 57.49`、`reconstruction/tests` **50 tests OK (skipped=1 [Blender])** |
| **P1-1 全端多模特动态切换 & T3-1 端上重建闭环** | 融合 **PR #67** 与 **PR #69**（`T3-1`）：打通 `/v1/persons` 动态切换、`ReconstructUploadCard` 流式直传 `/v1/reconstruct/jobs`、轮询取消与自动同步跳试穿，以及 **PR #71** 衣序兔兔新图标 | Web `tsc + build` 0 错 / E2E `0 console errors`；Android `JUnitCore` **21 类 109 tests OK**（含 `MultiPersonAndV5CatalogTest` 5 项 + `ReconstructJobApiTest` 4 项） |
| **P1-2 `person-002` SMPL-X 闭环** | [adapters.py](../reconstruction/person002/adapters.py)、[measure_body_mesh.py](../reconstruction/person002/measure_body_mesh.py)、[fit_body_person002.py](../reconstruction/person002/fit_body_person002.py)：`kintree_table` 规范化、正侧面联合拟合与统一解剖平面 | 挂载本地真实 `SMPLX_NEUTRAL_2020.npz` **12/12 OK (0 skipped)**；无权重 CI 模式 `8 passed, 4 skipped` |
| **P1-3 AI 推荐规则与评测集** | [recommender.py](../server/recommender.py) 5 条 Prompt 规则 + 确定性护栏；[eval_ai_benchmark.py](../server/tools/eval_ai_benchmark.py) 扩充为 **54 条推荐 + 20 条引导**（[评测报告](ai-eval-v5-final-20261209.md)） | `v5-final` `mock` 模式 **54/54 (100%) + 20/20 (100%)**；离线模拟 LLM 异常纠偏回归全过 |
| **P1-4 & P1-6 门禁与 CI** | [asset_validation.py](../server/asset_validation.py)、[mesh_weld.py](../reconstruction/mesh_weld.py)、[check_package_seams.py](../reconstruction/check_package_seams.py) 新增非流形边、焊接边界环、GLB 禁用扩展与切平面穿模检测；[ci.yml](../.github/workflows/ci.yml)（5 个 Job）+ `fd1bc61` 修复无 LFS 拉取环境跳检与 `rtree`/`networkx` 依赖 | 本地 `server/tests` **144 OK**、`eval_ai_benchmark` **54/54+20/20**、`reconstruction/tests` **50 OK**、`web build` 0 报错 |
| **P1-5 构建与 Web E2E** | 已合并 **PR #69**（T3-1 闭环）与 **PR #71**（新图标）并内置 V5 协调版 `v5-final`，打出已签名 `arm64-v8a` Release APK（`51.56 MiB` / `54,068,627 B`，`SHA-256 = 1056d5d2d3bf...`，v2+v3 校验通过） | Web 360° 6 衣试穿 + 切换 E2E `0 error / 200 OK`；Android **21 类 109 tests OK** |
| **P1-7 文档与源码包初同步** | 全仓 README/技术文档同步；[OOTD-AI-答辩PPT-20261209.pptx](../competition/OOTD-AI-答辩PPT-20261209.pptx)（12 页）与 `competition/` 5 份技术 Word 同步；重建干净源码 ZIP（`276` 文件，`7.28 MB`） | 源码 ZIP 通过 `zipfile.testzip()` 与 `compileall` 复验 |

---

## 二、 校赛前必做 6 项收尾任务（T1–T6，按日倒排）

### 总览排期表

| 编号 | 时间窗口 | 主责 / 协同 | 当前状态与核心交付 | 硬性验收标准 |
| :---: | :--- | :--- | :--- | :--- |
| **T1** | **12/09 – 12/14** | 队长主责 / 全员复核 | ✅ **代码与脱敏已完结（待最后 PPT 拍板）** | PR #66 已关闭；PR #67/#68/#69/#71、`feat/ci-open3d-runtime`（Run #19 **5/5 全绿**）、Android 前端改版+展示台及 `12/14` `0.72` 平滑修复/脱敏提交 `a189187` 均已合入 `main`；PR #70 暂不直接合并，待 T5 融合定稿 |
| **T2** | **12/11 – 12/14** | **C 岗**主责 / 队长协同 | 🟡 **待执行（外部服务器，BLOCKED）** | 共享测试后端导入 `v5-final`（保留 `v4`）并以 `OOTD_AI_MODE=ai` 跑通线上 `54+20`（符合率 ≥ 95%、引导 20/20、0 冲突）写入 `docs/ai-eval-v5-final-live.md`（本机已完成 `mock` `54/54` P50 `4.75 ms` 对照） |
| **T3** | **12/10 – 12/14** | **B 岗**主责 / **C 岗**联调 / 队长录屏 | 🟡 **`12/13` 实机已演 / `12/14` 修复版+GPU闭环待补（PARTIAL）** | B 岗 `12/13` APK（`fc594e87...`）真机 `147.22 s` 录屏与 6 截图已核验（三屏+V5六衣+圆台）；`12/14` 已修复 `0.72` 突变并出包 `ea005449...`（116 单测过），尚待 `12/14` APK 真机复测+`logcat`/10 分钟 PSS/GPU 端完整出模试穿闭环（Windows `gs` 遇 `[WinError 5]`） |
| **T4** | **12/11 – 12/14** | 队长 + **A 岗** | 🟡 **热点量化完成，待人工终签** | `export_glb_guard` `9/9 clean` 且已量化 `top-001/bottom-001/outer-001` 色差热点；待在 [acceptance-record.md](acceptance-record.md) 填写正/侧/背/斜侧外观与本人相似度人工终签表；锁定 `person-002` 为 `Stand-in + tech_verify_only` |
| **T5** | **12/13 – 12/14** | 全员互审 / 队长统筹 | 🟡 **V2 一致性版已出，待填报名表** | P1 跨文档不一致已生成本地 `V2 一致性修正版`；**高危缺口：`ootd队.xlsx` 仅填队名与队员 1，指导老师 1/2、队长、队员 2/3 仍空，必须本人补齐**，后续按需回填 T2–T4 实测并融合终版 PPT |
| **T6** | **12/13 预演 → 12/14 复验** | 队长 + **C 岗**复验 | ✅ **新版洁净 ZIP 复验通过（待最终封包上传）** | 新版 **`309` 文件**洁净源码 ZIP（`bd714bf0...`）已敏感扫描 `0` 命中，并在独立纯 ASCII 目录四端复验全过；最终确认报名表无误后上传比赛系统 |

---

### 逐项执行清单与命令口径

#### T1（12/09–12/11，队长主责 + 全员复核）：PR 合并收口、远端 CI 核验与 PPT 归并
1. **已合并项与 Git LFS 核对**：PR #66 已关闭；**PR #67、PR #68（T4 签字表）、PR #69（T3-1 闭环）、PR #71（新图标）** 均已合并推送至 `origin/main`；全员拉取 `main` 后执行 `git lfs pull` 并核对 `SHA256SUMS.txt` 全通过。
2. **核验远端 CI**：本次已随 `fd1bc61` 修复 Ubuntu CI 缺失 LFS GLB 与 `rtree`/`networkx` 依赖问题，确认推送 `main` 后 [ci.yml](../.github/workflows/ci.yml) 的 5 个 Job 远端全绿。
3. **待决策整理项**：
   - 拍板 **PR #70**（12 页/83 素材美化版 PPT，但当前口径仍停在 `v4` 与旧 134 项单测）与 [OOTD-AI-答辩PPT-20261209.pptx](../competition/OOTD-AI-答辩PPT-20261209.pptx) 的整合定稿，并清理移除历史草稿 `competition/OOTD-AI-答辩PPT初稿-20261129.pptx`，避免终审打包误选。

#### T2（12/10，C 岗主责）：共享测试后端发布 `v5-final` 与线上大模型复测
1. **拉取最新主干与 LFS 资产**：
   ```bash
   git pull origin main
   git lfs pull
   ```
2. **隔离校验并导入 `v5-final`（严禁覆盖 `v4`）**：
   ```powershell
   python server/validate_asset_package.py shared-models/fullbody-2dgs-v5-final --expected-garments 6
   python server/import_package.py shared-models/fullbody-2dgs-v5-final --expected-garments 6
   ```
   确认 `GET /v1/persons` 与 `GET /v1/catalog` 正常返回 `person-001`（`fullbody-2dgs-v5-final`）及 6 件衣物与最新 SHA-256，且 `v4` 仍保留用于异常回滚。
3. **运行线上真实大模型 `54+20` 批量评测**（配置本地 `OOTD_AI_MODE=ai` 与有效 API Key，严禁将密钥提交 Git）：
   ```powershell
   python server/tools/eval_ai_benchmark.py `
     --server-url http://<shared-host>:8000 `
     --token <your-token> `
     --catalog-version fullbody-2dgs-v5-final `
     --md-out docs/ai-eval-v5-final-live.md
   ```
4. **验收指标**：推荐有效返回 100%、条件符合率 **≥ 95%**（≥ 52/54）、零无效 `garment_id`、零同槽冲突、零 `no_match` 矛盾、采集引导 **20/20**。

#### T3（12/10–12/11，B 岗 `@Journey668` 主责 + C 岗 `@uniquebugle-stack` 联调 + 队长真机录屏）：端上重建闭环补齐、Release 签名与 Xiaomi 真机验收

##### T3-1（已完成代码与本地真机闭环合入 · PR #69）
- 已合并 **PR #69** 至 `main`：完成 `CatalogApi.submitReconstructJob`（`64 KiB` 流式分块上传、禁 `readBytes()` OOM、客户端拦截 `bottom` 与 `> 512 MiB`）、`ReconstructUploadCard.kt`、`CaptureGuideScreen` 与 `WardrobeScreen` 相册选视频重建入口，以及 `MainActivity.handleReconstructSucceeded` 自动同步跳转试穿。
- 已跑通 `ReconstructJobApiTest` 4 项及全端 **21 类 109 项单元测试**（`0 failures`）；B 岗已在 Xiaomi `25098PN5AC` 连接本地契约桩跑通上传/进度/取消/成功自动回显及 20 次换装（`AndroidRuntime:E` / `Filament:E` 均 0 错）。
- **剩余联调**：待 C 岗部署完成 `v5-final`（T2）后，对接共享 GPU 测试后端完成一次真实远程重建回归。

##### T3-2（最新签名 Release APK 联调与终版 Demo 录屏）
1. **最新签名 Release APK（严禁把 `.jks` 或签名密码入库）**：
   - 当前 `main` 整合 **PR #69 + PR #71 + V5 协调版 `v5-final`** 生成的调试签名包为 `android/app/build/outputs/apk/release/app-arm64-v8a-release-signed.apk`（`51.56 MiB` / `54,068,627 B`，`SHA-256 = 1056d5d2d3bf4276ecbf6847bb9e039c40c954cb8ef39c94ff3771c85395ac7d`，v2+v3 校验通过）。
2. **Xiaomi 真机全链路验收**：
   - 连接共享测试后端下载并加载 `fullbody-2dgs-v5-final`（重点验证 V5 协调版 4K 头部与贴图在真机端解码显存与流畅度，解压 RGBA 约 `136.0 MB` / 含 Mipmap 约 `181.3 MB`）；
   - 验证：冷启动 5 次中位耗时、6 件衣物连续换衣 20 次（含峰值 PSS / 显存与帧率观察，无 OOM/闪烁）、360° 旋转、`/v1/persons` 远端人物切换（切换后清空旧衣物选中态）、拍视频直传重建闭环（T3-1）、断网离线恢复及错误资产回滚（`v4`）。
3. **录制 Demo 视频与高清真机截图**：
   - 按 [demo-and-defense-kit.md](demo-and-defense-kit.md) 录制 1 条 **2 分 30 秒 1080p MP4**（含真机试穿、AI 推荐、360° 采集引导与端上触发重建/多模特切换镜头），并截取 4–6 张真机高清截图回填 PPT 第 10 页及 Word 验收附图。

#### T4（12/11，队长 + A 岗）：360° 真人外观人工终签与 `person-002` 口径冻结
1. **360° 人工外观验收**：在 Web 与真机同时核验 `fullbody-2dgs-v5-final` 下 `person-001` 与 6 件衣物的正/侧/背/斜侧外观与本人相似度，将**人工视觉结论**与**自动化门禁结论**分别写入 [acceptance-record.md](acceptance-record.md)（如实注明 `bottom-001/002` 约 `10.9%–11.7%` 局部贴体间隙及历史网格非流形边指标）。
2. **冻结 `person-002` 校赛口径**：距 12/15 仅剩数日，为确保交付稳定性与诚实边界，校赛明确冻结为「真实 SMPL-X 权重工程闭环（`tech_verify_only` 12/12）+ 全栈多模特 `Stand-in` 动态切换验收」，不临时抢拍未充分校验的真人 `person-002`。

#### T5（12/12–12/13，全员互审，队长统筹）：竞赛文档人工项补齐、实测回填、去 `待填-` 与答辩彩排
1. **手工补填管理类文档**：
   - 团队共同核对并补齐 [待填报名表.docx](../competition/待填报名表.docx) 与 [待填-项目计划书.docx](../competition/待填-项目计划书.docx) 中的参赛队伍信息、成员分工、指导教师、学院与申报栏等人工项。
2. **回填真实数据并刷新 Word / PPT**：
   - 将 **T2**（线上 `54+20` 实测表）、**T3**（Xiaomi 真机性能/内存实测与真机截图）及 **T4**（360° 人工签字结论）更新至 [acceptance-record.md](acceptance-record.md)；
   - 重新运行 `competition/scripts/embed_figures_and_sync_docs.py` 与 `competition/scripts/build_defense_pptx.py`，刷新 5 份技术 Word 与 [OOTD-AI-答辩PPT-20261209.pptx](../competition/OOTD-AI-答辩PPT-20261209.pptx)（把 P10 真机预留位替换为真实录屏截图/视频链接）。
3. **统一去掉 `待填-` 前缀并互审红线**：检查所有 Word/PPT 不存在过时数字、`待填` 残留或跨界夸大表述，去掉终稿文件名前的 `待填-`。
4. **答辩演练**：按 5 分钟限时完整通讲一遍 PPT，重点准备评委高频问题（2DGS 头部水密与颈部融合原理、AI 推荐幻觉拦截机制、移动端 4K 显存控制、`person-002` 技术边界与下一步计划）。

#### T6（12/14 冻结复验 → 12/15 正式提交，队长 + C 岗复验）：终版冻结、源码包复验与提交清单
1. **12/14 代码冻结与源码 ZIP 重打**：基于最终 `main` 重新生成纯净源码压缩包（严格排除 `.glb`/`.ply`/LFS 权重/个人照片视频/`.env`/`*.jks`/`outputs/`），在空白临时目录解压执行：
   - `zipfile.testzip()` 无损坏；
   - `python -m compileall server reconstruction` 通过；
   - `python -m unittest discover -s server/tests -p "test_*.py"` 全通过。
2. **12/15 最终提交件核对表**：
   - [ ] 报名表（已盖章/签字电子版）
   - [ ] 项目计划书（已补全团队与计划口径）
   - [ ] 项目开发文档（已去 `待填-` 前缀）
   - [ ] 技术研究报告（已去 `待填-` 前缀）
   - [ ] 项目测试文档（含线上 `54+20` 与 Xiaomi 真机实测，已去 `待填-` 前缀）
   - [ ] 作品创新性分析报告（已去 `待填-` 前缀）
   - [ ] AI 辅助编程交互记录文档（已去 `待填-` 前缀）
   - [ ] 终版答辩 PPT（含真机截图与最终指标）
   - [ ] 1080p 演示视频 Demo MP4（建议控制在 2 分 30 秒左右）
   - [ ] 纯净作品应用程序源代码 ZIP（经异目录解压复验）
   - [ ] 签名版 `arm64-v8a` Release APK（备用现场安装验收）

---

## 三、 明确延后至 P2（校赛后）的事项（避免范围蔓延）

以下高风险或周期较长的研发项明确不纳入 `12/15` 校赛前计划，留待校赛结束后（省赛/二期迭代）推进：

1. **第二模特 `person-002` 真人化**：补拍第二位真人 360° 全身/头部视频、完成 4K V9 头部嫁接与 SMPL-X 真人测量拟合及全套衣物重拟合。
2. **真实衣物大批量扩充**：基于立体人台补拍并重建更多真实单品（如重构版 `top-003`、`outer-003`、`bottom-003/004`），并清理历史网格残留非流形边与裤装局部间隙。
3. **骨骼驱动与物理仿真**：SMPL-X 骨骼蒙皮绑定、多姿态展示与布料穿脱/动态形变仿真。
4. **渲染与烘焙性能代际升级**：将 `stage_bake` 迁移至 CUDA / `nvdiffrast`（目标 `< 30 s`），并为移动端 4K 贴图引入 KTX2 / ETC2-ASTC GPU 压缩纹理降低显存占用。
5. **生产级运维治理**：服务端持久化任务队列（替代进程重启即失的内存表）、用户账号权限配额与合规删除流水线。
