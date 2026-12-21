# 衣序 2.0 · Wave 0–1 全仓代码安全与底座体检核实报告

> **核查基线**：`D:\软创文件\ootd_ai` · 分支 `main` · Commit `2ab0c7e`（只读核查，未修改主仓代码）  
> **核查目的**：对照队友 21 页《全栈项目深度透视与树状架构优化方案》中列出的关键隐患，逐条在源码与 GLB 二进制资产中核实真伪、精确到文件与行号，并给出最小修复方案与回归验收命令。

---

## 一、核查结果总览

| 编号 | 所属波次 | 隐患项 | 核查结论 | 严重度 |
|---:|---|---|---|---|
| 1 | Wave 0 | 明文 API Key / Token 与本地脚本凭据 | **需补充说明**（仓库已跟踪脚本未扫出 `sk-` 明文，但 Release `BuildConfig` 与明文 `SharedPreferences` 存在真实泄露面） | **P0** |
| 2 | Wave 0 | Android `allowBackup="true"` 备份泄露风险 | **已确认属实** | **P0** |
| 3 | Wave 0 | Web 端 `innerHTML` 字符串拼接 XSS 风险 | **已确认属实**（`web/src/main.ts` 共 10 处带插值，含 `${file.name}` 直接拼接） | **P0** |
| 4 | Wave 1 | Android `TryOnScreen` 模型实例显存泄漏 | **已确认属实**（缺 `DisposableEffect` 销毁，且单文件 2,341 行） | **P0** |
| 5 | Wave 1 | Android 陀螺仪 50Hz 主线程采集 | **已确认属实**（`SENSOR_DELAY_GAME` 无后台 `HandlerThread`） | **P1** |
| 6 | Wave 1 | 服务端大视频整包读入内存（OOM 风险） | **已确认属实**（`_read_bounded_body` 用 `bytearray()` 全量缓冲） | **P0** |
| 7 | Wave 1 | SQLite 未启用 WAL 模式与忙等待超时 | **已确认属实** | **P1** |
| 8 | Wave 1 | Web 端 Three.js 静止状态 GPU 空转 | **已确认属实**（`requestAnimationFrame` 无条件 `render`） | **P1** |
| 9 | Wave 2 | AI 推荐“理由写牛仔裤、画面穿工装裤”图文矛盾 | **已确认属实**（已精确锁定根因在 `server/recommender.py:473`） | **P0** |
| 10 | Wave 3 | V5 正式 GLB 含 `1.18 MiB` 死字节 | **已确认属实**（实测未引用 `bufferView` 精确合计 `1.18 MiB`） | **P1** |
| 11 | Wave 3 | `outer-001` 与 `outer-002` 同模改贴图 | **已确认属实**（顶点/面片哈希 100% 一致：`9,907` 顶点 / `16,204` 面） | **P1** |
| 12 | Wave 3 | V5 未压缩贴图理论显存偏高 & `top-002` 缺法线 | **已确认属实**（RGBA8 `136.0 MiB` / 含 Mipmap `181.3 MiB`；`top-002` 缺 `NORMAL`） | **P0** |

---

## 二、Wave 0 安全止血逐项核实与修复方案

### 1. API Key / Token 与 Release 注入（需补充说明 · P0）

- **实测证据**：
  1. 已对仓库内非忽略脚本（`.ps1/.bat/.sh/.cmd/.properties`）进行正则扫描，**未在 git 跟踪脚本中发现硬编码 `sk-` 或 `Bearer` 明文密钥**；`.gitignore` 已正确忽略 `.env`、`local.properties`、`*.jks`、`*.keystore`（L8–L13）。
  2. **真实风险点 A**：[build.gradle.kts](../../android/app/build.gradle.kts#L32-L33) 在 `defaultConfig` 中直接将 `OOTD_API_BASE_URL` 和 `OOTD_API_TOKEN` 注入 `BuildConfig`，**打包 Release APK 时若本地 `local.properties` 填有联调 Token，会被明文打入 DEX，反编译即可读取**。
  3. **真实风险点 B**：[CaptureDebugPrefs.kt](../../android/app/src/main/java/com/ootd/ai/capture/CaptureDebugPrefs.kt#L10-L13) 与 [CaptureGuideScreen.kt](../../android/app/src/main/java/com/ootd/ai/ui/CaptureGuideScreen.kt#L350-L352) 在主源集 `src/main` 中保留了直连 DeepSeek 的 `direct_deepseek_api_key` 明文 `SharedPreferences` 调试入口。
- **最小修复方案**：
  - 将 `OOTD_API_TOKEN` 改为仅在 `debug` buildType 注入，`release` 中默认为空字符串或仅允许用户运行时通过登录态获取短期令牌；
  - 将 `DirectDeepSeekCaptureGuide` 与调试开关移入 `src/debug` 或在 `Release` 包中强制隐藏/禁用（`if (BuildConfig.DEBUG)`），若需保留本地凭据须使用 `EncryptedSharedPreferences`；
  - 人工核查团队成员本地未跟踪 `.ps1` 脚本、旧聊天记录及已外发的 `1213` Release APK（`strings` 检查无残留 Token），并对历史联调过的服务端 Token 与大模型 API Key **统一轮换**。

### 2. Android `allowBackup="true"`（已确认属实 · P0）

- **实测证据**：[AndroidManifest.xml](../../android/app/src/main/AndroidManifest.xml#L10) 为 `android:allowBackup="true"`，允许通过 ADB 备份导出应用沙盒中的 `SharedPreferences`、缓存模型与用户偏好。
- **最小修复方案**：改为 `android:allowBackup="false"`（同时配置 `android:fullBackupContent="false"` / `android:dataExtractionRules` 排除敏感配置与个人三维资产）。

### 3. Web 端 `innerHTML` 字符串拼接 XSS（已确认属实 · P0）

- **实测证据**：[main.ts](../../web/src/main.ts)（全文件 **1,707 行**）中共有 **17 处 `innerHTML` 赋值**，其中 **10 处含模板插值**（并非仅 7 处）：
  - `L415`、`L507`、`L536`、`L601`、`L626`、`L748`、`L812`、`L941`、`L1214`、`L1349`；
  - 特别是 `L1214` 与 `L1349` 直接拼接 `${file.name}`，在即将升级为「商家 3D 上新后台」后，恶意文件名可触发存储/反射 XSS。
- **最小修复方案**：新增轻量 DOM 构造工具（`el(tag, className, text)` 或统一 `escapeHtml()`），将上述 10 处全部改为 `textContent` 与 `createElement`；仅保留 `container.replaceChildren()` 清空节点。

---

## 三、Wave 1 性能、显存与稳定性逐项核实与修复方案

### 4. Android `TryOnScreen` 模型显存泄漏（已确认属实 · P0）

- **实测证据**：[TryOnScreen.kt](../../android/app/src/main/java/com/ootd/ai/ui/TryOnScreen.kt#L161)（全文件 **2,341 行**）调用 `modelLoader.createModelInstance(java.io.File(path))` 加载 GLB，全文搜索 **`destroyAsset` / `destroyModelInstance` / `destroyResources` 均为 0 命中**，仅在第 559 行有一个生命周期 `DisposableEffect` 用于暂停转台自转。在商城高频切换十几件 3D 商品后，极易触发 OOM 崩溃。
- **最小修复方案**：在 `rememberModelLoadState` 内补充 `DisposableEffect(state)`，并在 `onDispose` 中安全调用 `modelLoader.destroyModelInstance(instance)`（注意确保先从 Scene Node 摘除再销毁）；同时在 Wave 2 将 `TryOnScreen.kt` 拆分为 `TryOnViewModel` + `FilamentStage` + `OutfitSheet`。

### 5. Android 陀螺仪 50Hz 主线程采集（已确认属实 · P1）

- **实测证据**：[RotationSensorBridge.kt](../../android/app/src/main/java/com/ootd/ai/capture/RotationSensorBridge.kt#L34) 使用 `manager.registerListener(this, sensor, SensorManager.SENSOR_DELAY_GAME)`，未指定后台 `Handler`，回调运行在主线程 UI Looper 上，采集引导期间易抢占 CameraX 与 Compose 帧预算。
- **最小修复方案**：改用 `SENSOR_DELAY_UI`（约 16Hz）或传入独立 `HandlerThread` 的 `Handler`，仅在状态跨阈值时向主线程发快照。

### 6. 服务端大视频整包读入内存（已确认属实 · P0）

- **实测证据**：[app.py](../../server/app.py#L110-L130) 中 `_read_bounded_body` 使用 `buf = bytearray()` 将整个视频读入内存后再返回 `bytes(buf)`；`L601` 接收环拍视频时，若多个商家同时上传数百 MiB 高清视频，单进程内存瞬间飙升至 1 GB+。
- **最小修复方案**：新增 `_stream_bounded_to_tempfile(request, max_bytes, suffix)`，以 `1 MiB` 分块边读边写磁盘临时文件（`NamedTemporaryFile(delete=False)`），校验 `Content-Length` 与累计字节数，超限立即删除临时文件并返回 `413`；仅对小体积 JSON/元数据保留内存读取。

### 7. SQLite 未启用 WAL 与忙等待超时（已确认属实 · P1）

- **实测证据**：[db.py](../../server/db.py#L64-L70) 中 `sqlite3.connect(str(path), isolation_level=None)` 未执行 `PRAGMA journal_mode=WAL;` 与 `PRAGMA busy_timeout=5000;` 也未显式 `PRAGMA foreign_keys=ON;`。B 端商家上传发布与 C 端商城并发读取时易报 `database is locked`。
- **最小修复方案**：在 `connect()` 内初始化：
  ```python
  conn.execute("PRAGMA journal_mode=WAL;")
  conn.execute("PRAGMA synchronous=NORMAL;")
  conn.execute("PRAGMA busy_timeout=5000;")
  conn.execute("PRAGMA foreign_keys=ON;")
  ```

### 8. Web 端 Three.js 静止状态 GPU 空转（已确认属实 · P1）

- **实测证据**：[viewer.ts](../../web/src/viewer.ts#L725-L746) 中 `animate` 每帧无条件调用 `requestAnimationFrame(this.animate)` 和 `this.renderer.render(this.scene, this.camera)`，页面静止无操作时仍持续占满 GPU 渲染循环。
- **最小修复方案**：增加 `needsRender = true` 脏标记，在 `OrbitControls` `change`、模型加载完成、`resize`、光照/背景切换与 `autoRotate == true` 时置位；仅当 `needsRender || autoRotate` 为真时调用 `renderer.render(...)` 并清零脏标记。

---

## 四、Wave 2–3 AI 逻辑矛盾与 3D 资产二进制实测真相

### 9. AI 推荐图文矛盾根因（已确认属实 · P0）

- **实测证据**：[recommender.py](../../server/recommender.py#L422-L474) 中，`enforce_deterministic_constraints` 在 `L422–L468` 对不满足颜色/槽位约束的候选单品进行了确定性替换（`repaired_rows`、`primary_id` 修正），但 **`L473` 仍原封不动返回大模型生成的旧 `result["reason"]`**！
- **结果**：当大模型返回“推荐深蓝牛仔裤”但被程序规则替换成米白工装裤时，手机端就会出现“推荐理由写牛仔裤、3D 画面穿工装裤”的明显矛盾。
- **最小修复方案**：记录 `replaced: bool` 标记；只要 `outfit_garment_ids` 与大模型原始集合不一致，就基于最终 `final_rows` 重新生成确定性中文理由（或将约束修复结果标记 `reason_adjusted=True` 并同步展示真实单品名称、面料与配色），从根源上保证**图文 100% 一致**。

### 10–12. V5 正式 GLB 二进制实测报告（全部精确核实）

对 `D:\软创文件\ootd_ai\shared-models\fullbody-2dgs-v5-final\*.glb` 的实测统计如下：

| 文件名 | 磁盘大小 | 未引用死字节 (`unusedBV`) | 顶点数 | 三角面数 | 拓扑哈希 (`vHash` / `fHash`) | 顶点属性 | 内嵌贴图与模式 |
|---|---:|---:|---:|---:|---|---|---|
| `person-001.glb` | 12.35 MB | 0.0 KB | 77,754 | 112,402 | `c0f8386956` / `0dfa05bfba` | POS, UV, NORM | `2048² JPEG`, `1024² PNG`, **`4096² JPEG`**, `2048² PNG` |
| `top-001.glb` | 3.78 MB | **359.1 KB** | 9,106 | 12,852 | `742dd714b8` / `9ab23ed010` | POS, UV, NORM | `1024² PNG/P`, `1024² PNG/RGB` |
| `top-002.glb` | 1.70 MB | **140.0 KB** | 18,172 | 27,430 | `3ec0e3fee9` / `16d682af49` | **缺 `NORMAL`** | `1024² PNG/P`, `512² PNG/RGB` |
| `bottom-001.glb` | 2.21 MB | **300.7 KB** | 17,917 | 22,519 | `723d7b7bc2` / `e40f9ec7d7` | POS, UV, NORM | `1024² PNG/P`, `512² PNG/RGB` |
| `bottom-002.glb` | 1.85 MB | **63.2 KB** | 23,481 | 22,524 | `539a1b7e11` / `cc471f3baa` | POS, UV, NORM | `512² PNG/RGB`, `512² PNG/P` |
| `outer-001.glb` | 2.89 MB | **181.6 KB** | **9,907** | **16,204** | **`5c3fcd1d5a` / `10975886c2`** | POS, UV, NORM | `1024² JPEG`, `1024² PNG/RGB` |
| `outer-002.glb` | 3.13 MB | **159.5 KB** | **9,907** | **16,204** | **`5c3fcd1d5a` / `10975886c2`** | POS, UV, NORM | `1024² PNG/P`, `1024² PNG/RGB` |

- **汇总发现**：
  1. **未引用死字节合计精确为 `1.18 MiB`**（`1,204.1 KB`），位于 6 件衣物 GLB 的 `BIN` chunk 中，来源于导出/修整阶段未清理的孤立 `bufferView`。
  2. **`outer-001.glb`（连帽卫衣）与 `outer-002.glb`（立领夹克）几何拓扑 100% 完全相同**——这正是之前 `outer-002` 外观发肿、像换皮卫衣的根本原因。二期必须独立重建真夹克/西装/衬衫轮廓，避免同模改贴图。
  3. **`top-002.glb` 缺失 `NORMAL` 顶点属性**，在 Filament/Three.js PBR 光照下会产生异常高光与平面感，需重算平滑法线并重新打包。
  4. **未压缩 RGBA8 理论显存为 `136.0 MiB`（含 Mipmap 约 `181.3 MiB`）**，其中 `person-001.glb` 单张 `4096×4096` 贴图即占 **`64 MiB`（含 Mipmap `85.3 MiB`）**。将其降采样至 `2048×2048` 并全量启用 KTX2/BasisU（ETC1S/UASTC）压缩后，全套模型运行显存可压降至 **55–75 MiB**。

---

## 五、Wave 0–1 修复回归验收命令清单

```powershell
# 1. 服务端单元测试（验证流式上传、WAL 并发、AI 纠偏理由一致）
cd D:\软创文件\ootd_ai\server
.\.venv\Scripts\python.exe -m pytest -q

# 2. Web 类型检查、XSS 静态检查与构建
cd D:\软创文件\ootd_ai\web
npx tsc --noEmit
npm run build
Select-String -Path "src\*.ts" -Pattern "\.innerHTML\s*="

# 3. Android 单元测试与 Release 构建检查
cd D:\软创文件\ootd_ai\android
.\gradlew.bat testDebugUnitTest

# 4. GLB 死字节与法线门禁（修复后 deadBytes 应为 0.0 KB，NORMAL 全覆盖）
python D:\软创文件\ootd_ai\server\validate_asset_package.py D:\软创文件\ootd_ai\shared-models\fullbody-2dgs-v5-final
```
