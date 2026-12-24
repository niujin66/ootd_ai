# 衣序 2.1 端到端验收记录

> **验收日期**：`2026-12-24`  
> **开发分支**：`feat/v2.1-real-adaptive-tryon`（基于 `feat/v2-integration-and-optimization @ 4e5e7ec`）  
> **测试环境**：隔离临时 SQLite DB + 真实 `shared-models/fullbody-2dgs-v5-ecommerce-8sku` + 真实 `shared-models/body-presets`

## 一、自动化测试汇总

| 测试项 | 工作目录 / 工具 | 结果 | 备注 |
|---|---|---|---|
| 后端全量单测 + V2.1 端到端集成 | `server\.venv` / `unittest discover -s server/tests -v` | **191 通过 / 0 失败 / 1 跳过** | 含 `test_v21_end_to_end_tryon.py` 4/4（24步全链路/15项缓存/多层/分享/静态令牌RBAC）；1 跳过为 Windows 无权限建 symlink |
| 服装适配单元测试 | `server\.venv` / `test_garment_adaptation.py` | **5 通过 / 0 失败** | 含最终 GLB 重解析误差一致、接缝 `0` 撕裂、负松量保护、`A..E` 消融 |
| 网格焊接与接缝测试 | `server\.venv` / `test_mesh_weld.py` | **10 通过 / 0 失败** | 含真实 `shared-models` CLI 检查 |
| 分层数学测试 | `test_layered_outfit_math.py` | **BLOCKED（环境依赖分裂）** | `server\.venv` 缺 `PIL`、`dl_env` 缺 `trimesh`；CI Ubuntu Runner 已覆盖 |
| Web 类型检查与生产构建 | `web/` / `npx tsc --noEmit; npm run build` | **通过（865ms）** | `dist/assets/index-BShH3vev.js` 0 错 |
| Android Debug APK + JVM 单测 | 纯 ASCII 镜像目录 / `gradlew.bat :app:assembleDebug :app:testDebugUnitTest` | **通过（16s）** | 含新增 `V21AdaptiveTryOnTest` 5/5；`GRADLE_EXIT=0` |
| 预计算 CLI 干跑 | `server/tools/precompute_garment_adaptations.py --dry-run` | **通过（exit 0）** | 正确规划 96 项标准人台单件任务 |
| Android 真机实测 | `adb devices` | **BLOCKED** | 当前无连接物理真机 |

## 二、真实 FastAPI + Vite + WebGL 端到端渲染验收（Level 5）

- 服务端：`127.0.0.1:8788`（隔离临时 DB + `fullbody-2dgs-v5-ecommerce-8sku` + `body-presets`）；前端：`127.0.0.1:5188`。
- 全流程 **0 条 Console 错误、0 条 HTTP ≥ 400 错误**。

| 验收场景 | 实测结果 | 视觉证据要点 |
|---|---|---|
| `preset-m` 默认三层（上衣 M） | `当前 M 码（缓存 4fd7add8）｜松量：胸围 +6cm · 肩宽 +0.5cm｜外表面近似穿模 3.52%` | 牛仔裤与卫衣表面连续完整，对比 v1.0 截图白色裂纹撕裂大幅消失 |
| `preset-m` 上衣 M vs XL 同机位对比 | `上衣 BBox 差值：宽 5.74cm · 高 5.76cm · 深 2.05cm（顶点已真实变化：1143f9→8f1ec2）` | 真实几何尺寸变化明显；M 码外套内硬穿 XL 内搭出现真实穿透（提示下轮可加尺码冲突提醒） |
| `preset-l` 微胖 L + 外套 L | `当前 L 码（缓存 a30a8cc6）｜松量：胸围 +18cm · 肩宽 +5cm｜外表面近似穿模 6.36%` | 牛仔裤表面连续干净；卫衣领肩处仍残留深色穿模斑块（诚实保留在局限项） |
| `preset-s` 偏瘦 S + 外套 L | `当前 L 码（缓存 a886b2e2）｜松量：胸围 +36cm · 肩宽 +11cm｜外表面近似穿模 0.00%（计算质量：高）` | 表面平滑完整，仅下摆底缘极轻微露边 |
| 自定义五围人台（`175/70/96/80/95`） | 生成 `custom-body-134198 (parametric-deform)` 并自动入场；`外表面近似穿模 1.29%（高）` | 专属人台自动载入并重适配 3 件衣物 |
| 公开只读 3D 分享（`?share=3129f5fb4723`） | 横幅显示「只读公开分享…已隐藏私人人台与身体测量数据」 | 成功加载 `public_body` 与 3 件成衣还原 3D 场景 |

> **证据边界声明**：WebGL 渲染成功不能替代 Android Filament 真机验收；内置 WebView 浏览器不支持直接读取 `window.__ootdStageDiagnostics`，故顶点摘要与 BBox 差值通过 UI 实测 `#v2CompareDelta` 读取证实。
