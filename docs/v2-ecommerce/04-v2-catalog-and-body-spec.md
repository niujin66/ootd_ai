# 衣序 2.0 · 首批 8 件示范商品与多体型人台规格书（L-2 定稿）

> **更新日期**：`2026-12-23` ｜ **责任人**：队长 `@niujin66`  
> **单一事实源（JSON）**：[`catalog-v2-8products.json`](catalog-v2-8products.json) · [`body-presets-v2.json`](body-presets-v2.json)  
> **对齐范围**：A 岗 `A-4` 排产（`@VowVole`）、B 岗商城与体型切换 UI（`@Journey668`）、C 岗 `C-1/C-2/C-3` 种子数据与尺码评估（`@uniquebugle-stack`）。

---

## 一、四档试穿人台标准尺寸（对应 `body_presets` 表）

| `preset_id` | 类型 | 显示名 | 目标 / 实测身高 (cm) | 体重 (kg) | 胸 / 腰 / 臀 (cm) | 肩宽 (cm) | 资产文件与状态口径 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `preset-s` | `standard` | 偏瘦 S | `165.0 / 165.3` | `54.0` | `84 / 68 / 86` | `41.5` | `shared-models/body-presets/preset-S.glb`（`preset-standin`） |
| `preset-m` | `standard` | 标准 M | `175.0 / 175.4` | `66.0` | `92 / 76 / 92` | `44.5` | `shared-models/body-presets/preset-M.glb`（`preset-standin`） |
| `preset-l` | `standard` | 微胖 L | `182.0 / 182.4` | `82.0` | `102 / 90 / 100` | `47.5` | `shared-models/body-presets/preset-L.glb`（`preset-standin`） |
| `person-001` | `personal` | 我的形象 | `168.0 / 167.98` | `60.0` | `88 / 74 / 90` | `43.0` | `shared-models/fullbody-2dgs-v5-final-v2a/person-001.glb`（V5 真实 4K 融合） |

### 关键对齐约定
1. **ID 统一小写**：后端 `server/db.py` 与协议文档统一使用 `preset-s` / `preset-m` / `preset-l` / `person-001`。A 岗 PR #72 现存 `.glb` 文件名为 `preset-S.glb` / `preset-M.glb` / `preset-L.glb`，导入脚本需按 `body-presets-v2.json` 中的 `asset_file` 显式映射，并在 `A-4` 时顺带统一命名或保留别名。
2. **诚实口径**：`preset-s/m/l` 当前为无受限 SMPL-X 权重条件下的比例变形 `preset-standin`，文档与答辩中严禁表述为“SMPL-X 实测人群扫描”。

---

## 二、示范店铺与新旧混搭样本

| `merchant_id` | 店铺名 | 定位 |
| :--- | :--- | :--- |
| `merchant-csu-atelier` | 麓南原创服饰工作室 | 校园休闲与日常基础款（`top-001/002`, `outer-001`, `bottom-001`） |
| `merchant-urban-craft` | 轻工装通勤严选店 | 通勤外套、衬衫与裤装（`top-003`, `outer-002`, `bottom-002/003`） |

- **默认「我的旧衣」混搭演示标记**：`top-001`（炭黑短袖）与 `bottom-001`（米白工装裤）在演示跨来源混搭时可同步作为消费者已购旧衣样本，方便直观演示「商城新款外套/衬衫 × 我的旧衣」360° 同屏叠穿。

---

## 三、首批 8 件跨品类示范商品清单与 A-4 排产要求

> 品类结构：**2 件 T 恤 + 1 件长袖衬衫 + 2 件真独立外套 + 3 条裤装 = 8 件**，覆盖日常休闲、校园通勤与半正式面试场景。**严禁任何同模改贴图凑数。**

| SKU (`product_id`) | `asset_id` | 槽位 / 层级 | 商品名 | 售价 | 面料 | A-4 资产排产策略 |
| :--- | :--- | :---: | :--- | :---: | :--- | :--- |
| `sku-top-001` | `top-001` | `inner_top` / L1 | 炭黑重磅高密短袖 T 恤 | ¥119 | 100% 精梳棉 260g | 复用 `v5-final-v2a`（`unusedBV=0`，含 `NORMAL`） |
| `sku-top-002` | `top-002` | `inner_top` / L1 | 浅灰白极简印花圆领短袖 | ¥109 | 100% 纯棉双纱 230g | 复用 `v5-final-v2a`（已补平滑 `NORMAL`） |
| `sku-top-003` | `top-003` | `inner_top` / L1 | **雾霾蓝牛津纺长袖休闲衬衫** | ¥189 | 长绒棉牛津纺 185g | **新增独立拓扑**（翻领/门襟/长袖，非 T 恤拉伸） |
| `sku-outer-001` | `outer-001` | `outerwear` / L2 | 藏青重磅连帽套头卫衣 | ¥219 | 纯棉大毛圈 380g | 复用 `v5-final-v2a`（2DGS 实拍重建件） |
| `sku-outer-002` | `outer-002` | `outerwear` / L2 | **深灰防风立领拉链工装夹克** | ¥299 | 65棉/35锦 280g | **SDF 重建独立拓扑**（须与 `outer-001` `vHash` 不同） |
| `sku-bottom-001` | `bottom-001` | `bottom` / L1 | 米白直筒多袋工装长裤 | ¥199 | 98棉/2氨纶 290g | 基于 `v2a` 跑 `conform_to_body.py` 降穿模至 `≤3%` |
| `sku-bottom-002` | `bottom-002` | `bottom` / L1 | 深靛蓝水洗直筒牛仔裤 | ¥229 | 12oz 丹宁棉布 | 基于 `v2a` 跑 `conform_to_body.py` 降穿模至 `≤3%` |
| `sku-bottom-003` | `bottom-003` | `bottom` / L1 | **炭灰垂感九分微阔休闲西裤** | ¥209 | TR 抗皱精纺混纺 | **新增独立拓扑**（九分锥形/裤中线，非换皮） |

### 统一质量门禁（A-4 交付前必过）
- `export_glb_guard` 全绿；零禁用 glTF 扩展（在 B 岗真机确认 Filament 前暂不启用 `KHR_texture_basisu`）；
- 所有 GLB 含 `POSITION / TEXCOORD_0 / NORMAL`，`unusedBV = 0.00 KiB`；
- 单件衣物建议 `≤ 4 MiB`，全套 1 人 + 8 衣在压缩贴图预算下保持流畅加载（目标运行显存尽可能控制在 `≤ 95 MiB`，基础 7 件 `≤ 75 MiB`）；
- `outer-001` 与 `outer-002`、`bottom-001/002/003`、`top-001/002/003` 均须通过顶点数与面片拓扑哈希唯一性检查。

---

## 四、尺码表与 `POST /v1/fit/evaluate` 契约

- 上装（`inner_top` / `outerwear`）每码统一包含：`chest_cm`、`shoulder_cm`、`length_cm`、`sleeve_cm`。
- 下装（`bottom`）每码统一包含：`waist_cm`、`hip_cm`、`length_cm`。
- 数值口径按 `server/fit_evaluator.py` 理想放松区间校验：
  - 内搭胸围余量 `+4 ~ +10 cm`（`top-001/002/003` 对 `preset-s/m/l` 分别自然落入 `S / M / L`）；
  - 外套胸围余量 `+14 ~ +22 cm`（`outer-001/002` 对 `preset-s/m/l` 分别自然落入 `S / M / L`）；
  - 下装腰围余量 `+2 ~ +6 cm`、臀围余量 `+6 ~ +14 cm`（`bottom-001/002/003` 对 `preset-s/m/l` 分别自然落入 `S / M / L`）。
- 完整四码数据见 [`catalog-v2-8products.json`](catalog-v2-8products.json)，所有尺码推荐结果须附带参考免责声明，不宣称动态布料弹力仿真。
