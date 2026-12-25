# 衣序 2.1（OOTD AI V2.1）端到端调用断点审计与旧版几何基线

> **审计日期**：`2026-12-24`  
> **起始分支/提交**：`feat/v2-integration-and-optimization @ 4e5e7ec`（`main` 基线 `dff5795`）  
> **工作分支**：`feat/v2.1-real-adaptive-tryon`  
> **复现命令**：`server/.venv/Scripts/python.exe reconstruction/tools/benchmark_garment_adaptation.py --mode all --reparse-glb --tag v10-baseline --output-dir outputs/v21-baseline`

## 一、10 处真实功能断点清单（修改前源码核实）

| # | 断点模块 | 源码位置 | 修改前真实行为 | 修复方向 |
|---|---|---|---|---|
| 1 | Android 尺码/体型切换 | `android/.../TryOnScreen.kt` `onSelectSize` / `onSelectPreset` | 仅改状态文字，未调 `/v1/garments/adapt` 或 `/v1/presets/bodies/{id}/asset`，未替换 GLB | 接入不可变快照、适配 API、本地原子缓存与 Filament 单层无闪烁替换 |
| 2 | Android 尺码作用域 | `android/.../TryOnViewModel.kt` `selectedSize` | 全局单值字符串，上衣/下装/外套无法独立选码 | 升级为 `selectedSizeBySlot: Map<String, String>` |
| 3 | Android 商城试穿身份与埋点 | `android/.../MainActivity.kt` `onTryOnProduct` | 仅传 `assetId` 丢失商品来源/商家/尺码表；点击瞬间直接 `recordProductTryOn()` | 传递完整 `StoreGarmentRef`；试穿事件延后至渲染确认后以稳定 `event_id` 幂等上报 |
| 4 | Android 自定义人体载入 | `android/.../TryOnScreen.kt` `onGenerateCustomBody` + `FilamentTryOnStage.kt` | 仅改 `selectedPresetId` 未下载 `gen.assetUrl`；`SceneView` 外层 `key(assets, sceneRetry)` 导致切层重建 | 下载校验人台 GLB 并注入 `personPathOverride`；解耦 `key(sceneRetry)` 做到单层无闪烁替换 |
| 5 | Web 适配接口调用 | `web/src/merchantApi.ts` `adaptGarmentForBody()` & `web/src/v2ConsumerBar.ts` | 函数定义但全仓 0 调用；切换预设仅重新拉 `evaluateProductFit` 未换 3D 人台 | 全量接入 `adaptGarmentForBody()`、独立 `sizeBySlot`、`personUrl` 真实切换与同机位 A/B 对比 |
| 6 | Web 分享路由 | `web/src/main.ts` `bootstrap()` & `v2ConsumerBar.ts` | 远端成功提前 `return` 跳过 `inspectShareFromUrl()`；且仅显示标题/件数未还原 3D 场景 | 初始化优先检测 `?share=` / `/share/`；匿名请求公开人台与成衣还原只读 3D 展示台 |
| 7 | 最终 GLB 质量报告失真 | `reconstruction/garment_adaptation/pipeline.py` | 在平滑前记录 `col_after` 并直接写入报告，未对最终导出 GLB 重测（实测最大差异达 `4.66%`） | 变形 → 一阶段碰撞 → 约束平滑 → 二阶段轻复查 → 接缝同步 → 导出 GLB → **最终输出重新解析测量** |
| 8 | L 体型穿模与接缝撕裂 | `regions.py` / `deformation.py` / `smoothing.py` | 固定绝对值区分袖子/躯干；胸腹与前凸 Z 向区分不足；普通 Laplacian 收缩回穿且未同步 UV 接缝（96 组超 `0.5mm` 接缝达 `432,724` 处） | 局部人体截面驱动 `C(y), sx(y), sz(y)` + Taubin/切向约束平滑 + UV 接缝等价组位置连续保护 |
| 9 | 多层外套引用未适配内搭 | `server/app.py` `/v1/garments/adapt` | `inner_asset_id` 仅读取原始未适配内衣，未引用当前已适配内层缓存 | 新增 `inner_adaptation_key`，严格校验存在性、权限归属、人体摘要与槽位兼容性 |
| 10 | 缓存键与并发写盘 | `server/garment_fit_service.py` | 缺少 `size_chart / body_measurements / slot / reference_size / adaptation_config / metric_version`；直接 `write_bytes` 无锁非原子 | 规范化 40 位 SHA-256 缓存键 + 每键 `threading.Lock` + 临时文件校验后 `os.replace` + 损坏自愈 |

## 二、旧版 `garment-adapt-v1.0` 真实基线（最终导出 GLB 重新解析）

环境：`server/.venv`（`Python 3.12`、`scipy 1.18.1`、`numpy 2.5.4`、`trimesh 5.2.0`），Commit `4e5e7ec`。

| 指标 | MATRIX-96（v1.0 基线） | RECOMMENDED-24（v1.0 基线） |
|---|---:|---:|
| 外向表面穿模均值 | `3.96%` | `3.77%` |
| 外向表面穿模中位数 | `2.31%` | `2.83%` |
| 外向表面穿模 P95 | `13.65%` | `10.00%` |
| 外向表面穿模最大值 | `23.15%` | `11.34%` |
| 全顶点穿模均值 | `6.02%` | `6.36%` |
| `> 10%` 组合数 | `11` | `2` |
| `> 5%` 组合数 | `24` | `7` |
| 中位间隙均值 | `20.14 mm` | `17.17 mm` |
| P95 间隙均值 | `40.33 mm` | `36.70 mm` |
| 最大 P95 边长拉伸 | `1.5461x` | `1.3414x` |
| 最大顶点位移 | `90.24 mm` | `68.94 mm` |
| 非有限顶点总数 | `0` | `0` |
| 退化三角形总数 | `221` | `56` |
| 接缝误差 `>0.5mm` 组数 | `432,724` | `108,004` |
| **报告 vs 重解析最大差异** | **`4.66%`** | **`4.66%`** |
| 单次耗时 P50 / P95 / Max | `203.5 / 452.4 / 542.2 ms` | `190.3 / 415.6 / 427.7 ms` |
| 可信度分布 (H/M/L) | `33 / 42 / 21` | `9 / 15 / 0` |

**RECOMMENDED-24 最差 5 组（基线）**：
1. `sku-top-002 + preset-l + L`：`11.34%`（报告值 `9.80%`）
2. `sku-outer-001 + preset-l + L`：`10.19%`（报告值 `9.62%`）
3. `sku-top-003 + preset-l + L`：`8.90%`（报告值 `7.81%`）
4. `sku-top-001 + preset-l + L`：`8.58%`（报告值 `7.84%`）
5. `sku-top-002 + preset-m + M`：`8.46%`（报告值 `6.45%`）
