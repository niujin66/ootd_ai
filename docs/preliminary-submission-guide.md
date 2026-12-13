# 校赛初审材料整理与纯净源码复验指南

> **沉淀日期**：2026-12-13  
> **适用阶段**：校赛初审打包（已于独立目录完成预演校验）及 `12/14` 终版代码冻结正式打包（`T6`）。

---

## 一、 初审 8 份交付清单与规范命名（以 `ootd队` 为例）

提交目录置于公开仓库外独立文件夹（例如 `d:\软创文件\初审提交材料-ootd队\`），严格对应竞赛官方初审要求，**严禁使用 `待填-` 前缀提交**：

| 序号 | 竞赛分类 | 规范文件名 | 来源与处理方式 |
| :---: | :--- | :--- | :--- |
| 1 | 必须① 报名表 | `ootd队.xlsx` | 基于官方 Excel 模板（`附件1`）生成，填写 `A3` 队伍名称，并**人工补齐指导老师 1/2、队长与队员 1–3 的姓名/学号/班级/院系/QQ/手机/邮箱** |
| 2 | 必须② 计划书 | `ootd队-项目计划书.docx` | 由 `competition/待填-项目计划书.docx` 核对无遗留后重命名 |
| 3 | 可以① 创新报告 | `ootd队-作品创新性分析报告.docx` | 经 `competition/scripts/embed_figures_and_sync_docs.py` 同步终版实测数据并保留全套配图 |
| 4 | 可以② 技术研究 | `ootd队-技术研究报告.docx` | 经 `embed_figures_and_sync_docs.py` 同步终版口径与附录 |
| 5 | 可以③ 开发文档 | `ootd队-项目开发文档.docx` | 经 `embed_figures_and_sync_docs.py` 同步端云闭环与全端实现记录 |
| 6 | 可以④ 测试文档 | `ootd队-项目测试文档.docx` | 经 `embed_figures_and_sync_docs.py` 同步全端单元测试、门禁与 `mock` 评测表（回填线上 `T2` 与真机 `T3-2` 后于终版再同步一次） |
| 7 | 可以⑤ 源代码 | `ootd队-作品应用程序源代码.zip` | **洁净可运行源码压缩包**（见下节排除规则与复验命令） |
| 8 | 可以⑥ AI 记录 | `ootd队-AI辅助编程交互记录文档.docx` | 同步最新交互口径并保留对原始会话截图缺失的如实说明（如后续补图可人工追加） |

---

## 二、 洁净源代码 ZIP 打包边界（红线清单）

为保证压缩包精简合规（`2026-12-13` 预演包共 **304** 个文件、`8.28 MB`），打包必须排除以下目录与文件：

- 版本控制与本地缓存：`.git/`、`node_modules/`、`web/dist/`、`.venv/`、`__pycache__/`、`android/.gradle/`、`android/build/`、`android/app/build/`、`android/.kotlin/`
- 大型模型权重与私有资产：`shared-models/2dgs-checkpoints/`、`shared-models/2dgs-scans/`、`android/app/src/main/assets/local-demo/`、`outputs/`、`local-data/`、全仓 `*.glb`（注：如需 Android 运行时内嵌 84 KB 的 `assets/studio/turntable_{base,rotor}.glb` 等轻量化开源展台资产可在终版视评审机器是否需纯编译决定是否随代码保留或通过发布说明提供）、`*.ply`、`*.npz`、`*.mp4`
- 密钥与签名凭据：`.env`、`.env.*`、`android/local.properties`、`*.jks`、`*.keystore`、`*.apk`
- 竞赛非代码文档：`competition/`（单独随提交件交付，不重复套娃进源码包）

---

## 三、 空白纯 ASCII 目录四端复验标准流程

源码 ZIP 打完后，**严禁仅在原工作区验证**，必须解压至全新空白纯 ASCII 临时目录执行以下完整验证：

### 1. 压缩包结构与禁用文件检查
```python
import zipfile
with zipfile.ZipFile("ootd队-作品应用程序源代码.zip") as z:
    bad = z.testzip()
    assert bad is None, bad
print("ZIP integrity OK, entries:", len(z.namelist()))
```

### 2. Python 编译、服务端与 AI 冒烟
```powershell
python -m compileall -q server reconstruction
python -m unittest discover -s server/tests -p "test_*.py" -v
```
- **2026-12-13 预演实测**：`compileall` 退出码 `0`；`server/tests` **`Ran 144 tests in 13.014s — OK (skipped=2)`**（跳过 1 条 Windows symlink 权限用例 + 1 条依赖 LFS GLB 用例）。

### 3. 重建 CPU 与第二人物模块
```powershell
$env:OOTD_SMPLX_NPZ = ""
python -m unittest discover -s reconstruction/person002/tests -v
python -m unittest `
  reconstruction/tests/test_mesh_weld.py `
  reconstruction/tests/test_pr66_garment_pipeline.py `
  reconstruction/tests/test_head_body_harmonization.py `
  reconstruction/tests/test_layered_outfit_math.py -v
```
- **2026-12-13 预演实测**：`person002/tests` **`12 tests — OK (skipped=4)`**（无 `SMPLX_NEUTRAL_2020.npz`）；4 个重建 CPU 模块 **`31 tests — OK (skipped=3)`**（跳过 2 条 LFS GLB + 1 条 Blender headless 用例）。

### 4. Web 前端检查与生产构建
```powershell
Set-Location web
npm ci
npx tsc --noEmit
npm run build
```
- **2026-12-13 预演实测**：`tsc` 0 错、`vite build` 16 模块 941ms 完成。

### 5. Android 构建与全部 JVM 单测
（若解压包未含 `local.properties`，需确保环境存在 Android SDK 且可用 `-Dorg.gradle.java.home` 指定 JBR）：
```powershell
Set-Location android
.\gradlew.bat :app:assembleDebug :app:testDebugUnitTest --no-daemon "-Dorg.gradle.java.home=C:\Program Files\Android\Android Studio\jbr"
```
- **2026-12-13 预演实测**：`BUILD SUCCESSFUL in 53s`，**`115` 项单测 `0` 失败、`0` 错误**（`skipped=10` 为 `GlbProbeTest` 5 + `GlbSanitizerTest` 5 因源码包未含二进制模型跳过）。
