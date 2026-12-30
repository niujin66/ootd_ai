# 衣序 OOTD AI V2.3.4 — Android 真机验收与发布配置审计报告

> 验收日期：`2026-12-30`｜基线分支：`integration/v2.3.4-release-readiness`（基于 `origin/main @ 21a17b8` + PR #91 集成）
> 总体状态：构建与 JVM 单测 **`PASS`** ｜ 真机端到端验收 **`BLOCKED`** ｜ Release 签名发布包 **`BLOCKED`**

---

## 一、环境与真机检测结果

- 执行命令：`adb devices -l`
- 检测结果：**空列表（零台在线 Android 设备）**
- 目标真机（历史记录）：小米 `25098PN5AC`
- 结论：真机安装、冷启动、Filament 实显渲染、S/M/L 切换、`preset-l + bottom-001` 裤腿尖刺复验、帧率/内存遥测及断网冷启动均诚实标记为 **`BLOCKED`**。**严禁以 JVM 单元测试或 WebGL 截图替代 Android Filament 真机实测。**

---

## 二、已完成的自动化构建与 JVM 单测（`PASS`）

- 构建命令：Gradle `assembleDebug` + `testDebugUnitTest`（日志归档：`outputs/v234-release-readiness/android_build.log`）
- 构建结果：**`BUILD SUCCESSFUL in 1m 4s`**（`ANDROID_EXIT=0`）
- APK 产物明细：
  | ABI | 文件路径 | 大小 (Bytes / MiB) | SHA-256 |
  | --- | --- | ---: | --- |
  | `arm64-v8a` | `android/app/build/outputs/apk/debug/app-arm64-v8a-debug.apk` | `41,266,475` (`39.35 MiB`) | `E12E6DB4BB81AC962A15C105B762A95AAE8A0157FE478A35DC0E4EB6386AAE6A` |
  | `x86_64` | `android/app/build/outputs/apk/debug/app-x86_64-debug.apk` | `43,068,790` (`41.07 MiB`) | `1EA293EB3C96122314437D116CC130B2653E3503D35793827D5EA3B3D0FD0D00` |
- JUnit XML 汇总（27 个测试文件）：**`141` 例 — `131 PASS` / `0 FAIL` / `0 ERROR` / `10 SKIP`**（`SKIP` 项保持原状，未删除或降低阈值）。

---

## 三、发布配置安全与就绪度审计（`PARTIAL`）

审阅文件：`android/app/build.gradle.kts`、`android/app/src/main/AndroidManifest.xml`。

| 审计维度 | 当前实况 | 状态 | 风险与建议 |
| --- | --- | :---: | --- |
| `applicationId` / SDK | `com.ootd.ai`，`minSdk=24`，`targetSdk=37` | `PASS` | 覆盖主流 Android 设备 |
| ABI 分包 | `arm64-v8a` / `x86_64` | `PASS` | 减小单包体积 |
| `android:allowBackup` | `false` | `PASS` | 避免敏感应用数据进入系统云备份 |
| Release `OOTD_API_TOKEN` | `""`（空串，未内置凭据） | `PASS` | 安全规范，无硬编码私钥/Token |
| `versionCode` / `versionName` | `1` / `"1.0"` | `PARTIAL` | 尚未按 V2.3.4 封板升级（建议正式发布前提升至如 `234` / `"2.3.4"`） |
| Release `OOTD_API_BASE_URL` 缺省值 | `"http://127.0.0.1:8000"` | `PARTIAL` | 正式分发必须通过构建参数或用户设置注入 HTTPS 服务端域名 |
| `signingConfig`（正式签名） | **未配置** | `BLOCKED` | 未持有团队正式 `.jks` 签名凭据；**严禁创建假 keystore 冒充正式包** |
| ProGuard / R8 规则文件 | 无独立 `proguard-rules.pro`（仅 `optimization { enable = true; packageScope = ... }`） | `PARTIAL` | 建议发布前补齐 Retrofit/Gson/Filament 混淆验证并实跑 Release 包真机回归 |

---

## 四、真机到达后一键验收脚本

已生成并准备可复现采样脚本：`outputs/v234-release-readiness/run_android_device_acceptance.ps1`。连接已授权 USB 真机后执行即可自动采集：
1. 设备型号、Android 版本、`arm64-v8a` 覆盖安装检查（保留既有数据）；
2. 冷启动耗时、`dumpsys meminfo` 内存快照、`gfxinfo` 帧率摘要；
3. logcat 异常过滤与截图回传；
4. 需人工目视确认：`preset-l + bottom-001` 裤腿网格无尖刺、360° 旋转、四视角与多层叠穿提示一致、断网冷启动降级。

---

## 五、能力边界声明

- 本报告证明 Android 工程可正常编译打包且 131 例 JVM 单测通过；
- 未连接真机期间，**不宣称**真机 Filament 实显、帧率/显存预算、正式签名 Release APK 分发已验收通过。
