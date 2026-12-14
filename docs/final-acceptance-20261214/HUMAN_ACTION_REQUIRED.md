# 必须由队长 / 真人 / 外部资源完成的事项清单（`HUMAN_ACTION_REQUIRED.md`）

> 以下事项因缺乏物理连接真机、真实在线大模型凭据、宿主环境写权限或本人视觉裁决，**绝不伪造结果**，必须由队长或协同 C 岗 / A 岗逐一执行后补充证据。

---

## 1. [最高优先 · 影响初审] 补齐报名表 `.xlsx` 个人信息
- **现状核查**：当前 `ootd队.xlsx` 仅填写了队伍名称（`A3 = ootd队`）及第 6 行 `队员1` 栏，**指导老师 1、指导老师 2、队长、队员 2、队员 3 的姓名、学号、专业班级、院系、QQ、联系电话、邮箱仍为空**。
- **需要做什么**：打开报名表 Excel 补齐全部实际参赛师生信息，确认无误；如报名系统使用的队名有变更，请同步修改 `A3` 单元格并重命名全部 8 个文件前缀。

## 2. [强烈建议] 确认采用 `V2一致性修正版` 替代原初审文件夹
- 原始初审文件夹完整保留未做任何覆盖。
- 上传前优先使用本地 V2 一致性修正版里的 8 份文件（已修正图 3 对 V4 `outer-001` 误述、项目计划书规范命名、V9.1 说明、0.72 修复口径、`309` 文件脱敏源码 ZIP 及路径笔误）。

## 3. [P0-1] 连接 Xiaomi 真机补测 `12/14` 修复版 APK 与缺失遥测日志
- **已有进展与剩余缺口**：已收到并核实 B 岗 `12/13` 真机录屏（`147.22 s`）和 6 张 `1220×2656` 截图（覆盖三屏、V5 6 衣、圆台转盘、柔光/暗调切换）；但尚缺 **`12/14` 新增 `0.72` Smoothstep 修复版 APK**（`SHA-256 = ea005449...`）的复测、10 分钟峰值内存/`adb logcat` 日志与断网冷启动实测。
- **连接真机后执行步骤（开启 USB 调试与 USB 安装）**：
  ```powershell
  $adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
  & $adb devices -l
  & $adb install -r "<local_delivery_dir>\ootd-atelier-arm64-v8a-release-candidate-20261214.apk"
  & $adb logcat -c
  # 按清单测试：冷启动、6件衣物切换20次、360°与四视角检查(裤装/腰胯/腋下/领口/外摆)、
  # 展示台旋转/缩放/回正、展开/收起面板观察0.72附近过渡、断网冷启动恢复、持续运行10分钟
  & $adb shell dumpsys meminfo com.ootd.ai | Select-String "TOTAL"
  & $adb logcat -d -s AndroidRuntime:E Filament:E SceneView:E > <evidence_dir>\device_logcat.txt
  ```

## 4. [P0-2] 在真实在线模型环境中运行 V5 正式目录 54+20 评测
- **当前阻塞**：本地验证环境无有效 `OOTD_AI_API_KEY` 与线上后端地址。
- **可执行命令（提供有效 Key 与服务端地址后在仓库根目录运行，严禁写入 Git）**：
  ```powershell
  $env:OOTD_AI_MODE = 'ai'
  # 按服务商配置：OOTD_AI_BASE_URL / OOTD_AI_API_KEY / OOTD_AI_MODEL
  .\server\.venv\Scripts\python.exe server\tools\eval_ai_benchmark.py `
    --server-url "http://<shared-or-local-host>:8000" `
    --token "<your-team-token>" `
    --person-id person-001 `
    --catalog-version fullbody-2dgs-v5-final `
    --json-out "docs/ai-eval-v5-final-live.json" `
    --md-out "docs/ai-eval-v5-final-live.md"
  ```

## 5. [P0-3 & P0-4] 远端 GPU 完整出模闭环（权限环境）与人工视觉终签
1. **GPU 全流程出模补测**：本地已验证 `RTX 5070` 探测、`17.5 MB` 视频上传、运行中取消与异常失败回滚；但当前 `gs` 子进程在 Windows 创建工作目录遇 `[WinError 5] 拒绝访问`。请在无权限受限目录的共享 GPU 后端或授权终端上跑通完整「上传 → GPU 训练发布 → 手机下载试穿 → 发布期取消返回 409」闭环。
2. **人工外观与热点终签（T4）**：结合 `local-data/v5-final-acceptance/` 的 28 张四视角渲染图与真机 360° 旋转，对照本轮检出的三个接缝热点（`top-001` 左袖口/腋下 `ΔE 15.16`、`bottom-001` 左裤脚/腰胯 `ΔE 25.93` 及 `11.7%` 壳内采样、`outer-001` 左袖口 `ΔE 12.12`），逐行签填 [`docs/acceptance-record.md`](../acceptance-record.md) §4，并确认 `person-001` 与本人相似度。
3. **完成上述核对后，上传定稿 8 份初审材料至比赛系统**。
