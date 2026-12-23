# A-4 交付报告：ecommerce-v2-8sku（8 件示范商品）

> 对应 [`sprint-tasks-20261221-v2-ecommerce.md`](../sprint-tasks-20261221-v2-ecommerce.md) **A-4**（截止 12/29）。
> 商品清单与尺码表来源：[`catalog-v2-8products.json`](catalog-v2-8products.json)（L-2 冻结，`catalog_target_version = ecommerce-v2-8sku`）。
> 交付包：`shared-models/fullbody-2dgs-v5-ecommerce-8sku`（**15.78 MiB**，`content_digest = 585b0fcee97ed84d…`）。

## 一、8 件商品与实现方式

| SKU | 商品 | 来源 | 顶点/面 | 体积 | 与清单要求 |
|---|---|---|---|---|---|
| `sku-top-001` | 炭黑重磅短袖 | v5-final-v2a（去死字节 + NORMAL） | 9,106 / 12,852 | 1.81 MB | ✅ 基线款 |
| `sku-top-002` | 浅灰白印花短袖 | 同上 | 18,172 / 27,430 | 1.77 MB | ✅ 已补 NORMAL |
| `sku-top-003` | 雾霾蓝牛津纺长袖衬衫 | **参数化放样（新）** | 5,464 / 10,912 | **0.52 MB** | ✅ 独立拓扑 |
| `sku-outer-001` | 藏青连帽卫衣 | v5-final-v2a（2DGS 实拍重建） | 9,907 / 16,204 | 1.29 MB | ✅ 对照基准 |
| `sku-outer-002` | 深灰立领拉链夹克 | **参数化放样（新）** | 4,676 / 9,336 | **0.43 MB** | ✅ 独立拓扑 |
| `sku-bottom-001` | 米白直筒工装长裤 | v2a + 离体推挤 | 17,917 / 22,519 | 1.74 MB | ⚠️ 见 §3 |
| `sku-bottom-002` | 深靛蓝直筒牛仔裤 | v2a + 离体推挤 | 23,481 / 22,524 | 1.65 MB | ⚠️ 见 §3 |
| `sku-bottom-003` | 炭灰九分微阔西裤 | **参数化放样（新）** | 3,558 / 7,104 | **0.40 MB** | ✅ 独立拓扑 |

包内另有 `person-001.glb`（6.18 MB）、`size-charts.json`（8 件 × S/M/L/XL 平铺尺码）、`manifest.json`、`validation-report.json`。

## 二、3 件新品的做法：参数化放样，而不是"人体取样 + 加厚"

A-3 的教训是"裁剪人体壳 + 沿法线外推 + Solidify"会稳定产出非流形边（最低只压到 2 条，且伴随破洞）。这次换成**放样（loft）**：

1. 从人体按高度取椭圆截面（宽/深取 97 分位），按槽位间隙外扩；
2. 躯干用 14 个截面环 × 96 环向分段放样；袖子/裤腿用沿轴锥形管；领子/袖口/腰头用"内外双层 + 上下封口"的环形带；
3. 每个部件本身闭合流形，多个部件拼接不共享边 → `nonman = 0` 天然成立；
4. 用 `garment_pipeline_core.push_out_signed()` 做离体推挤（有符号距离 + 外法向），把穿模压到无符号表面的体外。

实测：

| 新品 | nonman | clip%（加固管线口径） | NORMAL | unusedBV | 体积 |
|---|---|---|---|---|---|
| `top-003` | **0** | 1.0% | ✅ | 0 | 0.52 MB |
| `outer-002` | **0** | 0.9% | ✅ | 0 | 0.43 MB |
| `bottom-003` | **0** | 1.4% | ✅ | 0 | 0.40 MB |

对照：A-3 的手写壳体路线是 nonman 137–1,759、体积 2.3–5.4 MB。

## 三、两条裤子的"穿模 10.4%/10.5%"：是口径差异，不是没修

- 用 `garment_pipeline_core.compute_signed_body_distance()`（法线法，对非水密人体稳健）实测：
  - `bottom-001`：体内顶点 **1.2% → 0.3%**（推挤 10 轮，最大位移 39.5 mm）；
  - `bottom-002`：体内顶点 **0.8% → 0.4%**。
- 而 `check_package_seams.py` 仍报 **10.4% / 10.5%**。原因：它用的是 `trimesh.proximity.signed_distance`，对**非水密**人体网格（`person-001` 有 3,304 条边界边）会大量误判为"体内"；且双面壳的内层表面本就贴在体表 1–2 mm 处，会被整层计入。
- **建议 C 岗**：把 `asset_validation` 的 clip 指标换成 `garment_pipeline_core` 的法线法（或先把人体 weld 成水密再算），否则同一件衣服在两套口径下能差 10 倍。

## 四、门禁

```
export_glb_guard check shared-models/fullbody-2dgs-v5-ecommerce-8sku      → 9/9 clean, 0 blocked
validate_asset_package.py ... --expected-garments 8                      → pass（exit 0）
```

8 件商品 `extensionsUsed` 全为空；3 件新品 `unusedBV = 0`。

## 五、如实说明（不要写进宣传材料的部分）

1. **3 件新品是参数化放样**，形态是"衬衫/夹克/西裤"的简化廓形：有翻领/立领、门襟/拉链条、袖口与腰头，但**没有真实口袋、扣子、缝线**等细部；`manifest.source` 已标 `parametric-*`。
2. **新品只有 baseColor 贴图**（牛津纺 / 灰斜纹 / 炭灰），没有法线贴图；基础 6 件仍有法线。
3. **S/M/L 目前是尺码表数据**（`size-charts.json`），几何只做了 person-001 的 M 码实例；按体型缩放由端上/服务端按尺码表执行，不是 3 套网格。若要求"每个尺码一套独立网格"，需要在 A-4 后追加排产。
4. `bottom-001/002` 的"10.4%"未按 C 的门禁口径降到 3% 以内，原因见 §3；如需强行过 C 的口径，只能删掉双面壳内层（会改变外观，需美术确认）。

## 六、复现

```bash
python reconstruction/parametric_garments.py <person.glb> <out_dir>     # 3 件新品
python reconstruction/pack_ecommerce_8sku.py <base_pkg> <new_dir> <out>  # 组 8 件包
python server/tools/export_glb_guard.py check <out>
python server/validate_asset_package.py <out> --expected-garments 8
```