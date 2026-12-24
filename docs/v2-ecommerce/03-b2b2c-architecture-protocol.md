# 衣序 2.0 · B2B2C 电商化架构与数据协议设计

> **设计原则**：在现有 `server/db.py`、`server/app.py`、`server/recommender.py`、`web/src/` 与 `android/` 基础上做**最小增量向后兼容改造**。现有 V5 个人资产包与四维版本绑定（`person_id + pose_id + catalog_version + asset_id`）全部保留可用。

---

## 一、双目录架构与 SQLite 增量表设计

### 1. 核心数据模型扩展（`server/db.py`）

保留现有 `catalog_versions`、`assets` 与 `recommender_usage` 表不变，增量新增 4 张表与 1 个索引，启动时自动迁移：

```sql
-- 1. 启用并发安全与外键约束
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA busy_timeout = 5000;
PRAGMA foreign_keys = ON;

-- 2. 商家店铺表（B 端主体）
CREATE TABLE IF NOT EXISTS merchants (
    merchant_id   TEXT PRIMARY KEY,
    shop_name     TEXT NOT NULL,
    contact_hint  TEXT NOT NULL DEFAULT '',
    status        TEXT NOT NULL DEFAULT 'active',  -- active | suspended
    created_at    TEXT NOT NULL
);

-- 3. 商家商品扩展元数据表（与 assets 主表按 1:1 关联）
CREATE TABLE IF NOT EXISTS merchant_products (
    product_id       TEXT PRIMARY KEY,             -- 对应商城商品编号，如 sku-hoodie-001
    merchant_id      TEXT NOT NULL,
    person_id        TEXT NOT NULL,                -- 绑定基准人台，如 preset-m / person-001
    catalog_version  TEXT NOT NULL,
    asset_id         TEXT NOT NULL,                -- 对应 assets.asset_id
    brand            TEXT NOT NULL DEFAULT '',
    price_cents      INTEGER NOT NULL DEFAULT 0,   -- 分，避免浮点精度问题
    currency         TEXT NOT NULL DEFAULT 'CNY',
    fabric           TEXT NOT NULL DEFAULT '',     -- 面料成分，如 "100% 纯棉 380g"
    care_tip         TEXT NOT NULL DEFAULT '',     -- 轻量文本护洗建议（替代 #6 拍照检测）
    style_tip        TEXT NOT NULL DEFAULT '',     -- 轻量文本配饰/发型建议（替代 #2 3D 首饰）
    size_chart_json  TEXT NOT NULL DEFAULT '{}',   -- S/M/L/XL 平铺尺寸 JSON
    listing_status   TEXT NOT NULL DEFAULT 'draft',-- draft | published | offline
    tryon_count      INTEGER NOT NULL DEFAULT 0,   -- 演示用试穿埋点计数
    updated_at       TEXT NOT NULL,
    FOREIGN KEY (merchant_id) REFERENCES merchants(merchant_id),
    FOREIGN KEY (person_id, catalog_version, asset_id)
        REFERENCES assets(person_id, catalog_version, asset_id) ON DELETE CASCADE
);

-- 4. 多体型标准人台预设表（解决“跨体型试穿”）
CREATE TABLE IF NOT EXISTS body_presets (
    preset_id         TEXT PRIMARY KEY,            -- preset-s | preset-m | preset-l | person-001
    preset_kind       TEXT NOT NULL,               -- standard | personal
    display_name      TEXT NOT NULL,               -- 偏瘦 S / 标准 M / 微胖 L / 我的形象
    height_cm         REAL NOT NULL,
    weight_kg         REAL NOT NULL,
    chest_cm          REAL NOT NULL,
    waist_cm          REAL NOT NULL,
    hip_cm            REAL NOT NULL,
    shoulder_cm       REAL NOT NULL DEFAULT 44.0,
    body_person_id    TEXT NOT NULL                -- 对应可加载的 3D 人体资产 person_id
);

-- 5. 用户偏好与历史反馈表（AI 搭配师 2.0 轻记忆）
CREATE TABLE IF NOT EXISTS user_preferences (
    user_key          TEXT PRIMARY KEY,            -- 设备匿名 ID 或演示账号
    preferred_colors  TEXT NOT NULL DEFAULT '[]',
    avoid_colors      TEXT NOT NULL DEFAULT '[]',
    preferred_styles  TEXT NOT NULL DEFAULT '[]',
    warm_sensitivity  TEXT NOT NULL DEFAULT 'normal', -- cold | normal | hot
    liked_outfits     TEXT NOT NULL DEFAULT '[]',
    updated_at        TEXT NOT NULL
);

-- 6. assets 表增量字段（向后兼容默认值）
-- ALTER TABLE assets ADD COLUMN catalog_source TEXT NOT NULL DEFAULT 'personal';
-- 取值：'personal'（个人已有旧衣） | 'merchant'（商城新款商品）
```

### 2. 统一资产协议（兼容旧版 + 支持新旧混搭）

`GET /v1/catalog?person_id=person-001&source=all` 返回示例：

```json
{
  "person_id": "person-001",
  "catalog_version": "fullbody-2dgs-v5-final",
  "pose_id": "standing-001",
  "assets": [
    {
      "asset_id": "outer-001",
      "catalog_source": "merchant",
      "slot": "outerwear",
      "layer": 2,
      "covers_slots": ["inner_top"],
      "display_name": "重磅纯棉藏青连帽卫衣",
      "price_cents": 19900,
      "fabric": "100% 棉 · 380g 毛圈布",
      "care_tip": "冷水反面轻柔机洗，避免暴晒",
      "size_chart": {
        "M": {"chest_cm": 112, "shoulder_cm": 50, "length_cm": 68},
        "L": {"chest_cm": 116, "shoulder_cm": 52, "length_cm": 70},
        "XL": {"chest_cm": 120, "shoulder_cm": 54, "length_cm": 72}
      },
      "relative_file": "outer-001.glb",
      "sha256": "..."
    },
    {
      "asset_id": "bottom-001",
      "catalog_source": "personal",
      "slot": "bottom",
      "layer": 1,
      "covers_slots": [],
      "display_name": "我的米白直筒工装裤（已购）",
      "relative_file": "bottom-001.glb",
      "sha256": "..."
    }
  ]
}
```

- **混搭规则**：保持现有 `slot` 互斥与 `layer` 排序逻辑不变；仅在 UI 层区分角标（`商城新款` / `我的旧衣`），允许消费者将 `catalog_source="merchant"` 的外套直接叠穿在 `catalog_source="personal"` 的内搭与裤装之上。

---

## 二、多体型尺码适配接口（`POST /v1/fit/evaluate`）

直接解决电商场景评委必问的“不同胖瘦的人怎么穿同一件衣服、选哪个码”：

- **请求体**：
  ```json
  {
    "product_id": "sku-hoodie-001",
    "body_measurements": {
      "height_cm": 172,
      "weight_kg": 74,
      "chest_cm": 98,
      "waist_cm": 86,
      "hip_cm": 99,
      "shoulder_cm": 46
    }
  }
  ```
- **计算口径（确定性几何余量规则，诚实标注为参考而非量体承诺）**：
  - 按商品品类设定理想放松量区间（例如：修身 T 恤胸围余量 `+4~8 cm`、宽松卫衣/外套胸围余量 `+14~22 cm`）；
  - 遍历 `size_chart_json` 各尺码，计算各部位余量（`garment_cm - body_cm`）；
  - 返回最接近目标松弛度的推荐尺码及各部位松紧状态：
  ```json
  {
    "recommended_size": "L",
    "fit_summary": "整体宽松舒适，肩部略落肩",
    "details": {
      "chest": {"ease_cm": 18.0, "label": "适中宽松"},
      "shoulder": {"ease_cm": 6.0, "label": "微落肩"},
      "length": {"label": "盖过腰线约 6 cm"}
    },
    "disclaimer": "基于标准平铺尺码表与人体围度参考估算，最终请结合个人穿搭偏好选择。"
  }
  ```

---

## 三、REST API 增量清单（挂载至现有 FastAPI）

| 方法 | 路径 | 角色 | 说明 |
|---|---|---|---|
| `GET` | `/v1/presets/bodies` | C 端 | 获取 S/M/L 标准身材人台及已录入个人人台 |
| `POST` | `/v1/persons/generate-body` | C 端 | 按身高/体重/胸腰臀（可选肩宽）在线生成专属全身人台并入库，双轨支持 `smplx-fitted`（需本地授权权重）与 `parametric-deform`（零依赖默认轨），生成后可直接衔接 `mode=head` 头部嫁接与试穿 |
| `GET` | `/v1/store/products` | C 端 | 浏览商城已上架商品（支持按槽位/风格/价格/关键词筛选） |
| `POST` | `/v1/merchant/products` | B 端 | 关联已完成 2DGS 建档的 `asset_id`，录入价格、面料、尺码表并创建草稿 |
| `PATCH` | `/v1/merchant/products/{product_id}` | B 端 | 上架/下架、修改售价/尺码/面料标签 |
| `GET` | `/v1/merchant/overview` | B 端 | 商品数、各品类试穿次数、待质检任务数（轻看板） |
| `POST` | `/v1/fit/evaluate` | C 端 | 多体型尺码推荐与部位松紧余量评估 |
| `POST` | `/v1/recommendations`（扩展） | C 端 | 可选传入 `weather`（气温/降雨/温差）与 `user_key`（偏好记忆），**强制纠偏理由一致性** |
| `POST` | `/v1/share/outfits` & `GET /v1/share/{share_id}` | C 端 | 生成免登录 H5 3D 搭配只读分享短链 |

---

## 四、双端最小文件级改造清单

### 1. Web 端（`web/src/` — 升级为「商家 3D 上新工作台」+ 分享只读页）

- **模块拆分（解决 `main.ts` 1,707 行臃肿）**：
  - `src/dom.ts`（新建）：安全 DOM 构建与 HTML 转义工具，替换 `main.ts` 全部 10 处插值 `innerHTML`；
  - `src/merchantApi.ts`（新建）：封装 `/v1/merchant/*` 与 `/v1/store/products`；
  - `src/merchantUpload.ts`（新建）：1 分钟环拍视频上传、异步建档任务轮询、SKU/尺码表/面料/价格录入与发布上架表单；
  - `src/shareView.ts`（新建）：轻量 `/share/:id` 只读 3D 展示页；
  - `src/viewer.ts`（修改）：补充 `needsRender` 脏标记按需渲染 + **补齐 0.96m 圆形展示台**，与 Android 端观感一致。

### 2. Android 端（`android/app/src/main/java/com/ootd/ai/` — 升级为「逛新款 + 新旧混搭」）

- **架构拆分（解决 `TryOnScreen.kt` 2,341 行臃肿与泄漏）**：
  - `ui/TryOnViewModel.kt`（新建）：承载已选 `merchant` / `personal` 单品槽位、当前 `bodyPreset`、尺码评估结果与 AI 推荐状态（旋转屏幕不丢状态）；
  - `ui/components/FilamentTryOnStage.kt`（抽离）：封装 Filament 场景、`rememberModelLoadState` + **`DisposableEffect` 显存释放**、3D 灯光与柔光/暗调背景联动；
  - `ui/StoreScreen.kt`（新建）：底部导航新增/升级「商城逛款」频道，展示商品价格、面料、3D 角标、一键“穿到我身上”与尺码筛选；
  - `ui/TryOnScreen.kt`（瘦身）：保留底部「商城新款 / 我的旧衣」来源筛选标签、顶部「体型切换（S/M/L/我）」胶囊与尺码松紧提示条。

---

## 五、AI 搭配师 2.0 纠偏闭环设计（彻底根治图文矛盾）

修改 [recommender.py](../../server/recommender.py#L422-L474)：

1. 对比大模型原始输出 `orig_ids = set(result.get("outfit_garment_ids") or [])` 与确定性约束修复后的 `final_ids = {c["asset_id"] for c in final_rows}`；
2. 若 `orig_ids != final_ids`（说明发生过颜色/槽位纠偏替换），**严禁透传旧 `result["reason"]`**，自动按最终 `final_rows` 重写确定性理由：
   - 模板示例：`f"已为你搭配「{' + '.join(names)}」：{weather_note}{fit_note}，配色与{scene}需求一致。"`
3. 响应新增字段 `reason_adjusted: bool` 与 `weather_context: dict | null`，便于前端透明提示与评测脚本自动化核查（目标：图文一致率 **100%**）。
4. 天气接入采用可降级适配器：若配置 `OOTD_WEATHER_API_KEY` 则实时拉取城市气温、降雨概率与昼夜温差；无网络或未配置时静默降级为场景默认推荐，**绝不阻塞核心试衣流程**。
