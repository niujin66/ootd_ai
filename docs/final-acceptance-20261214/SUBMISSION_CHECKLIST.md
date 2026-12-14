# 初审材料与提交打包核对表（`SUBMISSION_CHECKLIST.md`）

> **规范建议**：上传比赛系统前，强烈建议以本地 **V2 一致性修正版** 的 8 份文件作为提交母本（前提：**先人工填齐报名表 `.xlsx`**，并确认最终队名）。原始初审文件夹完整保留作历史留底。

---

## 一、 初审 8 份材料最终交付对照表（`V2 一致性修正版`）

| 序号 | 提交分类 | 规范文件名 | 大小 (Bytes) | SHA-256 | 一致性与完整性核对 |
| :---: | :--- | :--- |---:|---|---|
| 1 | **必须① 报名表** | `ootd队.xlsx` | `10,911` | `3078a65023db7e5a8b784c54f7c025955ce293d5cca3416263ec73e15aa55104` | ⚠️ **待人工补齐**（目前仅填 `A3` 队名与 `队员1` 行；指导老师 1/2、队长、队员 2/3 待补） |
| 2 | **必须② 计划书** | `ootd队-项目计划书.docx` | `729,037` | `0c84971faedb743115c2ec7c14f184454a9fb6d33b948ae6965f1ccfb2bb3253` | ✅ 已去掉 `-V1.1` 工作稿后缀、区分 `top-003` V9 vs V9.1 并同步 12/14 `0.72` 修复说明；`testzip` 通过 |
| 3 | **可以① 创新报告** | `ootd队-作品创新性分析报告.docx` | `2,239,383` | `427705a1a5939708ef2ddff2e9bb252fb9a775e133dd40d5fed8113065f46e21` | ✅ 已修正 2.4 节正文及图 3 题注中关于 V4 `outer-001` 与开襟图来源的表述；`testzip` 通过 |
| 4 | **可以② 技术研究** | `ootd队-技术研究报告.docx` | `1,543,808` | `9b6d4f4f6b14f9b20290cb09e994d17c8683fa71cfce30ecc6fc41ec5a80b270` | ✅ 已补充 `top-003` V9.1 说明及第 5.6 节 `0.72` Smoothstep 修复同步；`testzip` 通过 |
| 5 | **可以③ 开发文档** | `ootd队-项目开发文档.docx` | `1,596,730` | `90ed0daca24676dea855a0ecd1da56249f14af216f85d7ac4ae979e29072524b` | ✅ SQLite 表字段、接口与源码目录核对一致，无需修改；`testzip` 通过 |
| 6 | **可以④ 测试文档** | `ootd队-项目测试文档.docx` | `1,714,794` | `78dbaf09494d30b18a2e18534738c7e4b734a0e2d748346aec50e3a522abb56e` | ✅ 已明确 2.4 节开襟外套为单测构造样例并附 12/14 `116` 单测/`309` 文件/mock `4.75 ms` 增补注记；`testzip` 通过 |
| 7 | **可以⑤ 源代码** | `ootd队-作品应用程序源代码.zip` | `8,706,253` | `bd714bf025afd1a56fe2ad8c684d03faa303cb9543f7c58fb710d32baaace302` | ✅ **`309` 个文件**（已剔除个人路径与 dev 口令示例），独立空目录四端复验全过 |
| 8 | **可以⑥ AI 记录** | `ootd队-AI辅助编程交互记录文档.docx` | `530,734` | `565eb3b7e3836d062d22749be2d4388b10b35c76545400016a803afc70c86f26` | ✅ 已修正笔误与 `0.72` 状态；`testzip` 通过 |

**附加本地候选项与真机证据（不列入公开仓库，用于真机验证与评审演示）**：
- `2026-12-14` 候选签名 Release APK（含 `0.72` Smoothstep 修复）：`ootd-atelier-arm64-v8a-release-candidate-20261214.apk`（`54,679,200 B`，`SHA-256 = ea0054492af1288d2059de03e2c48a590f90e4c71e624b026245cf8698164eb1`）
- B 岗 `2026-12-13` 真机录屏 MP4（`1080×2400`，`147.22 s`，`SHA-256 = a22acbd1...`）与 6 张 `1220×2656` 真机截图（对应 `12/13` APK `fc594e87...`）

---

## 二、 洁净源码 ZIP 与完整演示环境的资源差异及恢复配置说明

### 1. 差异明细表

| 资源类别 | 洁净源码 ZIP (`309` 文件) | 完整运行 / 演示环境所需 | 差异原因 |
|---|---|---|---|
| **人物与 6 件衣物 GLB** | 仅含 `shared-models/fullbody-2dgs-v5-final/manifest.json`、`v4/manifest.json` 与 `SHA256SUMS.txt` | `person-001.glb` + 6 件衣物共 7 个 GLB（`27.91 MiB`，`v5-final`） | 赛包禁用百兆级二进制模型随源码交付 |
| **3D 旋转展示台 GLB** | 已从 ZIP 排除所有 `*.glb` | `android/app/src/main/assets/studio/turntable_base.glb`（`35.7 KB`）与 `turntable_rotor.glb`（`48.1 KB`） | 同后缀 `*.glb` 清理规则一并排除；缺少时 Android 自动降级无台渲染 |
| **2DGS 扫描与权重** | 不含（`2dgs-scans/`、`2dgs-checkpoints/`、`.mp4` 均排除） | Git LFS 扫描资产与个人授权 `SMPLX_NEUTRAL_2020.npz` / PIXIE / SegFormer / CUDA `2d-gaussian-splatting` | 受文件体积与第三方商业/学术许可限制 |
| **本地签名与服务端配置** | 不含 `local.properties`、`.env`、`*.jks` | 本地 Android SDK 路径配置、后端 `OOTD_AUTH_TOKEN` 与线上模型凭据 | 安全红线严禁提交密钥与个人环境路径 |

### 2. 评委/成员按源码复现的清晰配置步骤
1. **纯代码与自动化回归复验（无需额外大文件）**：
   - 服务端：`python -m venv .venv && .\.venv\Scripts\python.exe -m pip install -r server/requirements.txt && .\.venv\Scripts\python.exe -m unittest discover -s server/tests -v`
   - Web 端：`cd web && npm ci && npx tsc --noEmit && npm run build`
   - Android（需本机 Android SDK + JDK 21，在纯 ASCII 目录解压）：在 `android/local.properties` 写入 `sdk.dir=<你的Android SDK路径>` 后运行 `.\gradlew.bat :app:assembleDebug :app:testDebugUnitTest --no-daemon`（无 GLB 时 `GlbProbeTest`/`GlbSanitizerTest` 共 `10` 条依规跳过，其余 **`106`** 项全通过）。
2. **恢复完整 3D 试穿与旋转展示台舞台**：
   - 从仓库 `main` 拉取 Git LFS 后：`git lfs pull`；
   - 复制 `shared-models/fullbody-2dgs-v5-final/*` 至 `android/app/src/main/assets/local-demo/`（以及 `outputs/fullbody-2dgs-v5-final/` 供 `import_package.py` 导入后端）；
   - 将仓库主分支的 [`android/app/src/main/assets/studio/turntable_base.glb`](../../android/app/src/main/assets/studio/turntable_base.glb) 与 [`turntable_rotor.glb`](../../android/app/src/main/assets/studio/turntable_rotor.glb) 放回解压目录同位置后再执行 `:app:assembleRelease`。
3. **启用云端 GPU 重建与线上大模型推荐（可选）**：
   - 服务端环境变量设置 `OOTD_RECON_PYTHON`、`OOTD_2DGS_ROOT`、`OOTD_RECON_ASCII_ROOT`（纯 ASCII 且具写权限）、`OOTD_AI_MODE=ai`、`OOTD_AI_BASE_URL`、`OOTD_AI_API_KEY`、`OOTD_AI_MODEL`。
