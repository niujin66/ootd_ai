# 衣序 2.1 已知局限与外部阻塞项

> **更新日期**：`2026-12-24`

## 一、客观外部阻塞（不可由本地代码替代）

1. **Android 真机验收（Level 6）— `BLOCKED`**
   - 本机 `adb devices` 无在线物理设备；已完成 Debug APK 编译与全量 JVM 自动化测试（`V21AdaptiveTryOnTest` 覆盖请求序列化、独立尺码、跨店混搭、异步取消、失败保留旧模型、渲染确认后稳定 `event_id`、缓存校验），但**真机屏幕实显、30 FPS 帧率与 10 分钟稳定性压测仍待接入物理真机完成**。
   - **WebGL 渲染成功不能代替 Android Filament 真机验收**。
2. **SMPL-X 真实权重（`SMPLX_NEUTRAL_2020.npz`）— `BLOCKED`**
   - 受许可协议约束不入公开仓库，`preset-s / preset-m / preset-l` 仍诚实标注为 `preset-standin`（比例变形基准人台），在线生成默认采用 `parametric-deform` 双轨快速路径。
3. **真实在线大模型 AI 推荐评测 — `BLOCKED`**
   - 本地缺少 `OOTD_AI_API_KEY`，当前仍仅验证 mock 规则与确定性护栏。
4. **真人用户与真实商家访谈 — `BLOCKED`（已移交 A/C 岗）**
   - 空白访谈模板与统计脚本就绪，仍需 2–3 家商家访谈与 30–50 人网购对照实验验证真实商业假设。

## 二、技术与算法已知边界

1. **穿模检测口径边界**：
   - `outer_surface_visible_clip_rate` 为基于 `cKDTree` 最近顶点法线投影的**轻量近似穿透比例**，不等同于严格全局 SDF、屏幕空间可见穿模面积或真实布料物理试穿准确率。
2. **双面网格与极端负松量限制**：
   - 对于明确物理不兼容的负松量组合（如 `preset-l` 强穿 `sku-top-002` S/M 码），算法刻意保留放缩上限与真实告警（不盲目将小码撑大成大码），因此 `MATRIX-96` 仍有 5 组 `> 10%` 均属物理不兼容小码，均被如实标记为 `confidence: low`。
   - 个别极端小码拉伸峰值 `p95_edge_stretch` 可达 `1.86x`（推荐尺码最大为 `sku-top-002 + preset-s + S` 的 `1.52x`，源于原资产本身在 `preset-s` 下局部初始紧贴与双面结构）。
3. **鉴权体系定位**：
   - 本轮 P1-02 实现的 `PrincipalContext` 采用服务端可信**静态令牌映射**（`OOTD_PRINCIPAL_TOKENS_JSON`），绝不等同于 OAuth2 / JWT 非对称数字签名验签体系；生产多租户正式上线前仍需接入完整账号注册、密码/会话管理、密钥轮转与审计日志。
4. **渲染成功确认边界**：
   - Web 端通过 `awaitRenderedFrame()` 两帧 `rAF` + `getStageDiagnostics()` 校验挂载节点可见性、非零缩放与有效材质；Android 端通过 `withFrameNanos` 确认节点就绪与帧推进；二者均为引擎级渲染确认，不等同于肉眼视觉美感验收。
5. **非物理布料仿真**：
   - 服装适配基于截面驱动分区域非均匀参数变形、防收缩 Taubin 切向平滑与两阶段轻量碰撞复查，不含动态布料悬垂、重力褶皱或弹性物理仿真。
6. **远端 `reconstruction/tests/test_layered_outfit_math.py` 环境分裂**：
   - `server/.venv` 缺 `PIL`，`dl_env` 缺 `trimesh`，本机均未安装 `open3d`（CI Ubuntu Runner 中已安装完整依赖并通过）。
