# 分层 7 件资产（1 人体 + 6 服装）manifest 规范与校验清单

> 适用分支：`feat/fullbody-layered-tryon`。字段语义取自该分支的 `server/asset_validation.py`、`server/importer.py` 与 `android/.../data/AssetManifest.kt`。
> 结论先行：**旧的 3 衣 `fixture-face-04` 在新校验下不再具代表性**（`--expected-garments` 默认仍是 2，但新门槛要求 6）；分层包的 manifest 必须补 `slot` / `layer` / `covers_slots`。

## 1｜字段语义（新分支）

| 字段 | 位置 | 取值 | 缺省 |
|---|---|---|---|
| `body_measurements` | manifest 顶层 | 对象，登记身高/体重/三围 | 可缺省（未知字段会告警，这个不会） |
| `slot` | 每个 garment | `inner_top` / `outerwear` / `bottom` | `inner_top` |
| `layer` | 每个 garment | 整数 **1–3**（越界或布尔值直接 fail） | `outerwear` → 2，其余 → 1 |
| `covers_slots` | 每个 garment | 字符串数组，如 `["inner_top"]` | `outerwear` → `["inner_top"]`，其余 → `[]` |
| `asset_type` | 每条资产 | `person` / `garment` | — |
| `tags` | 每个 garment | 字符串数组（推荐功能依赖） | 缺省会告警 |

- `person` 资产在导入时**强制** `slot=body`、`layer=0`、`covers_slots=[]`，manifest 里不用写。
- `slot` 不在三个枚举内、`layer` 非 1–3 整数、`covers_slots` 元素不是合法槽位 —— 三者都是 **fail**（不是告警）。

## 2｜manifest 模板（7 件，复制后改 `relative_file` 与哈希）

```json
{
  "schema_version": 1,
  "person_id": "person-001",
  "catalog_version": "fixture-layered-01",
  "pose_id": "pose-apose-001",
  "body_measurements": {
    "height_cm": 172.0,
    "weight_kg": 63.0,
    "chest_cm": 92.0,
    "waist_cm": 76.0,
    "hip_cm": 95.0,
    "measured_at": "2026-11-30T20:00:00+08:00",
    "method": "软尺三测取中位数（见 a-1130-fullbody-capture-spec.md §3）"
  },
  "assets": [
    {
      "asset_type": "person",
      "asset_id": "person-001",
      "relative_file": "person-001.glb",
      "source": "smplx-measurement-fit-apose",
      "display_name": "人物 person-001（A-pose 定制）",
      "available": true
    },
    {
      "asset_type": "garment",
      "asset_id": "top-001",
      "relative_file": "top-001.glb",
      "source": "real-garment-reconstruction",
      "display_name": "白色印花短袖",
      "available": true,
      "slot": "inner_top",
      "layer": 1,
      "tags": ["white", "print", "short_sleeve", "casual"]
    },
    {
      "asset_type": "garment",
      "asset_id": "top-002",
      "relative_file": "top-002.glb",
      "source": "real-garment-reconstruction",
      "display_name": "炭黑打底长袖",
      "available": true,
      "slot": "inner_top",
      "layer": 1,
      "tags": ["black", "long_sleeve", "basic"]
    },
    {
      "asset_type": "garment",
      "asset_id": "bottom-001",
      "relative_file": "bottom-001.glb",
      "source": "real-garment-reconstruction",
      "display_name": "深蓝修身牛仔裤",
      "available": true,
      "slot": "bottom",
      "layer": 1,
      "tags": ["navy", "denim", "slim"]
    },
    {
      "asset_type": "garment",
      "asset_id": "bottom-002",
      "relative_file": "bottom-002.glb",
      "source": "real-garment-reconstruction",
      "display_name": "卡其休闲长裤",
      "available": true,
      "slot": "bottom",
      "layer": 1,
      "tags": ["khaki", "casual", "relaxed"]
    },
    {
      "asset_type": "garment",
      "asset_id": "outer-001",
      "relative_file": "outer-001.glb",
      "source": "real-garment-reconstruction",
      "display_name": "藏青开衫夹克",
      "available": true,
      "slot": "outerwear",
      "layer": 2,
      "covers_slots": ["inner_top"],
      "tags": ["navy", "cardigan", "outerwear"]
    },
    {
      "asset_type": "garment",
      "asset_id": "outer-002",
      "relative_file": "outer-002.glb",
      "source": "real-garment-reconstruction",
      "display_name": "浅灰套头卫衣",
      "available": true,
      "slot": "outerwear",
      "layer": 2,
      "covers_slots": ["inner_top"],
      "tags": ["grey", "hoodie", "outerwear"]
    }
  ]
}
```

## 3｜校验命令（两条都必须过）

```bash
# 1) 几何门禁：7 件全部 clean
python server/tools/export_glb_guard.py check <包目录>        # 期望：7/7 clean; 0 blocked，exit 0

# 2) 包结构：6 件服装（不是默认的 2，也不是上一版的 3）
python server/validate_asset_package.py <包目录> --expected-garments 6   # 期望：ok=true，exit 0

# 3) 正式导入（C 侧）
python server/import_package.py <包目录> --expected-garments 6
```

- 本机环境提示：`validate_asset_package.py` 依赖 `numpy` / `trimesh`；Windows 上 `py` 与 bundled python 可能都没有 `trimesh`，跑之前先 `python -c "import trimesh"` 确认。
- `--expected-garments` 是**硬数量**校验：多一件少一件都失败，别用默认值。

## 4｜常见失败对照

| 报错 | 原因 | 处置 |
|---|---|---|
| `衣物资产 X slot 无效` | slot 拼错或用了旧字段 | 只允许 `inner_top` / `outerwear` / `bottom` |
| `layer 必须为 1–3 的整数` | 写成 `"2"` 字符串或 `true` | 用数字 `2` |
| `covers_slots` 报错 | 元素不是合法槽位 | 外套写 `["inner_top"]`，其它可省略 |
| 数量不符 | 只给了 3 或 5 件 | 补齐 6 件服装 + 1 人体 |
| `manifest 未知字段（忽略）` | 自造字段 | 只会告警，但建议删掉 |

## 5｜与旧包的关系（别混）

| 包 | 件数 | 状态 |
|---|---|---|
| `fixture-face-03b` / `fixture-face-04` | 2 衣 / 3 衣 | **旧口径**，`pending` 的 C 侧导入已不具代表性；作为 12/07 前的回退演示保留 |
| `fixture-layered-01`（本规范） | 1 人体 + 6 服装 | **新口径**，12/03 中期验收与 12/07 冻结以它为准 |

`fixture-face-04` 的 `content_digest`（`2c204228…`）与新包的 digest **不可比**：字段集合、槽位、资产数都变了。