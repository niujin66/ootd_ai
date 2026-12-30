# 衣序 OOTD AI V2.3.3 Android 真机验收清单

> 当前环境状态：**BLOCKED（未检测到连接真机：`adb devices -l` 输出为空）**
> 本文档仅记录本轮 `C:\ootd_v233_recovery` Debug 构建、JVM 单测结果与待真机人工执行的完整验收项，**绝不以 Debug 构建或 WebGL 截图冒充真机验收通过**。

## 一、本轮构建产物摘要（`integration/v2.3.3-main-recovery`）

| 产物 | 文件路径 | 文件大小 | SHA-256 |
|---|---|---|---|
| `app-arm64-v8a-debug.apk` | `C:\ootd_v233_recovery\android\app\build\outputs\apk\debug\app-arm64-v8a-debug.apk` | `41,266,475 B`（`39.35 MiB`） | `E12E6DB4BB81AC962A15C105B762A95AAE8A0157FE478A35DC0E4EB6386AAE6A` |
| `app-x86_64-debug.apk` | `C:\ootd_v233_recovery\android\app\build\outputs\apk\debug\app-x86_64-debug.apk` | `43,068,790 B`（`41.07 MiB`） | `1EA293EB3C96122314437D116CC130B2653E3503D35793827D5EA3B3D0FD0D00` |

- 构建命令：`.\gradlew.bat :app:assembleDebug :app:testDebugUnitTest --no-daemon` → `BUILD SUCCESSFUL in 1m 1s`（退出码 `0`）。
- **JVM 单元测试（JUnit XML 精确统计，共 27 个测试文件）**：
  - 总计：`141` 例
  - 通过：`131` 例
  - 失败：`0` 例
  - 错误：`0` 例
  - 跳过：**`10` 例**（均不计为通过：`GlbProbeTest` 5 例、`GlbSanitizerTest` 5 例，原因均为本地未生成故障样例包）

## 二、真机连接后必做验收项（重点覆盖小米 `25098PN5AC`）

### 2.1 PR #85 体型切换状态机
- [ ] 在试衣间连续快速切换 `偏瘦 S` → `标准 M` → `微胖 L` → `我的形象`，确认加载提示正常出现与消失，不卡在“切换中”。
- [ ] 清空搭配或无焦点槽位时切换体型，确认摘要提示不报错、不残留旧商品信息。
- [ ] 模拟断网或服务端返回 500 后切换体型，确认回滚至上一次有效造型与提示文案，不无限转圈。

### 2.2 V2.3.3 裤腿网格尖刺专项复测（原 `25098PN5AC` P0 缺陷）
- [ ] 连接 `25098PN5AC` 并连接含 `garment-adapt-v2.3.3` / `cache-v2.3.3` 的修复版后端（确认未命中旧 `v2.3.2` 缓存）。
- [ ] 选择 `preset-l` 体型搭配 `bottom-001`（米白直筒工装裤），逐一测试 **S / M / L / XL** 四个尺码。
- [ ] 360° 旋转检查大腿内侧、裆下、膝盖、小腿后侧与裤脚，确认无锯齿状三角尖刺或撕裂破面。
- [ ] 同步抽检 `preset-m + bottom-001 (M)`（关注 `clip 0.44%→1.60%` 是否有可见穿肉）、`preset-l + bottom-002 (L)`（`clip 0.64%→1.40%`）、`preset-l + bottom-003 (L)`（`clip 0.67%`）。
- [ ] 截图留档（含前/后/左腿近景/右腿近景），重点对比旧截图 `03_tryon_body_preset.png`。
- [ ] 记录残余已知瑕疵：裤腰顶部（`y≈0.85–0.88`）黑色人台短裤几何轻度穿腰、正面原始 UV 接缝细微折痕、`top-003 + bottom-003` 单穿腰带外露、`top-002` 白 T 腋下/下摆残余黑斑。

### 2.3 PR #86 三主题、无障碍与分享
- [ ] 切换柔光暖白 / 雾面冷灰 / 暗调画廊三主题，检查 Filament 3D 背景、灯光、圆台材质与 UI 文字对比度联动。
- [ ] 开启系统大字号（`1.3x` / `1.5x`）与 TalkBack 读屏，确认顶部栏、工具条与冲突提示条无截断溢出、焦点顺序合理。
- [ ] 打开公开分享 `/share/SHARE_01`、`SHARE_07`（应恢复 normal 无 warning 条）、冲突态 `SHARE_02`/`SHARE_08`、警告态 `SHARE_WARN`，核对 Android 端与 Web 端判定文案与渲染一致性。
- [ ] 持续运行 10 分钟切换衣物/旋转视角，记录 FPS、峰值内存（`dumpsys meminfo`）与 `logcat` 异常。

### 2.4 交付材料清单
- [ ] `adb devices -l` 与 `getprop` 设备信息（型号、Android 版本、GPU）
- [ ] 测试所连后端 commit SHA 与 `ADAPTATION_ALGO_VERSION`（应为 `garment-adapt-v2.3.3`）
- [ ] 真实截图、录屏与 `logcat` 脱敏日志
- [ ] 人工 360° 外观结论（Pass / 需返工 / 残余问题）
