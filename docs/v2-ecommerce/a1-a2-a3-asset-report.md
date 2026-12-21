# A 岗 v2 资产交付报告（A-1 / A-2 / A-3 首轮）

> 对应 [`sprint-tasks-20261221-v2-ecommerce.md`](../sprint-tasks-20261221-v2-ecommerce.md) A 岗任务。
> 基线：`main @ c240c17`（v2 冲刺任务书发布提交）。
> 交付包：`shared-models/fullbody-2dgs-v5-final-v2a`（**17.07 MiB**，`content_digest = 50aa05beb095…b132`）+ `shared-models/body-presets`（S/M/L 三档人台）。

## 一、A-1：去死字节 + 补 NORMAL（完成）

| 项 | 数值 |
|---|---|
| 未引用 `bufferView` 死字节 | **1,204.06 KiB（≈1.18 MiB）**，与任务书一致 |
| 清理后 | 7 个 GLB 全部 `unusedBV = 0.00 KiB` |
| `top-002` 补 NORMAL | 新增 1 个 `VEC3` accessor（面积加权平滑法线），面片/顶点数不变 |
| 属性齐全性 | 7/7 均含 `POSITION / TEXCOORD_0 / NORMAL` |
| 几何一致性 | 逐件对比清理前后：顶点/三角面数完全一致（见下表） |

| 资产 | 清理前 | 清理后 | 减少 |
|---|---|---|---|
| `bottom-001` | 2,314,504 B | 2,006,516 B | −300.77 KiB |
| `bottom-002` | 1,934,920 B | 1,870,184 B | −63.22 KiB |
| `outer-001` | 3,032,980 B | 2,846,984 B | −181.64 KiB |
| `outer-002` | 3,283,100 B | 3,119,760 B | −159.51 KiB |
| `top-001` | 3,965,336 B | 3,597,516 B | −359.20 KiB |
| `top-002` | 1,783,428 B | 1,858,364 B | −140.00 KiB（去死字节）＋213 KiB（补法线） |
| `person-001` | 12,947,640 B | 不变 | 0（本就无死字节） |

工具：`reconstruction/glb_optimize.py`（`check` / `strip-unused` / `add-normals` / `optimize`）。

## 二、A-2：4K→2K 与显存预算（完成，KTX2 路线被门禁否决）

### 2.1 做了什么

1. `person-001` 的 `4096²` 贴图降到 `2048²`（`reconstruction/texture_downscale.py`）；
2. 在"零 glTF 扩展"前提下按角色重排尺寸（`reconstruction/budget_textures.py`）：
   - person 身体：base 1024、normal 512；头部：base 2048、normal 1024；
   - 衣物：base 1024（`bottom-002` 512）、normal 512。
3. 替换贴图后**旧 bufferView 会重新变成死字节**，两个脚本都已接上 `strip_unused` 自动清理。

### 2.2 显存结果

| 版本 | RGBA | 含 mipmap ×4/3 | 磁盘合计 |
|---|---|---|---|
| 基线（v5-final） | 136.00 MiB | **181.33 MiB** | 27.91 MiB |
| 仅 4K→2K | 88.00 MiB | 117.33 MiB | 27.6 MiB |
| **交付版（预算）** | **52.00 MiB** | **69.33 MiB ✓ ≤75** | **17.07 MiB** |

### 2.3 KTX2 / BasisU：能压到 20.51 MiB，但**被项目门禁否决**

- 实测：`toktx v4.4.2`（ETC1S 基础色 + UASTC 法线），显存 `88 → 15.38 MiB`（含 mipmap `20.51 MiB`），结构自检全过；
- 但 `validate_asset_package.py` 明确报错：**`KHR_texture_basisu` 属于"移动端/Filament 禁用 glTF 扩展"**；
- 结论：**不交付 KTX2 版本**。若后续 B 岗真机确认 Filament 可加载 KTX2，再把该扩展从禁用清单移除并切换即可，工具已就绪（`reconstruction/glb_ktx2.py`）。

## 三、A-3：独立拓扑外套 + S/M/L 人台（首轮完成）

### 3.1 `outer-002` 已重建为独立拓扑

| 指标 | `outer-001` | `outer-002`（旧） | `outer-002`（新） |
|---|---|---|---|
| 顶点 | 9,907 | 9,907（同模） | **43,831** |
| 三角面 | 16,204 | 16,204（同模） | **25,696** |
| 顶点哈希 | `688082f6af` | 与 outer-001 相同 | **`c1d7cf5a4c`** |
| 结构差异 | — | 仅换贴图 | 衣长 0.72–1.52（原 0.78–1.50）、三段立领、前中拉链门襟凸起 6 mm、侧缝收腰 6 mm、外扩 38 mm |
| 穿模（射线奇偶） | 1.6% | — | **0.0%**（8,767 采样中 2 个） |

> 说明：新 `outer-002` 是**参数化重建**（并非实拍扫描），`manifest.source` 已标 `procedural-jacket-rebuild-v2a`。A-4 的 8 件示范商品若要求"真独立拓扑 + 实拍"，仍需队长 L-2 的商品清单与人台视频。

### 3.2 S / M / L 三档人台

`shared-models/body-presets/`：`preset-S.glb`、`preset-M.glb`、`preset-L.glb` + `presets.json`

| id | 目标身高 | 实测身高 | 目标三围（胸/腰/臀） | 体积 |
|---|---|---|---|---|
| `preset-S`（偏瘦） | 165 cm | **165.3 cm** | 84 / 68 / 86 | 5.55 MB |
| `preset-M`（标准） | 175 cm | **175.4 cm** | 92 / 76 / 92 | 5.55 MB |
| `preset-L`（微胖） | 182 cm | **182.4 cm** | 102 / 90 / 100 | 5.55 MB |

**口径**：本机无 `SMPLX_NEUTRAL_2020.npz`（许可约束），三档是**按目标身高/三围的分段比例变形**（`preset-standin`），不是 SMPL-X 实测拟合；`presets.json` 的 `note` 已标明。SMPL-X 权重可用后，用 `reconstruction/person002/fit_body_person002.py` 逐档重跑替换即可，`/v1/presets/bodies` 的接口契约不变。

## 四、交付包与门禁

| 包 | 内容 | 体积 | 门禁 |
|---|---|---|---|
| `fullbody-2dgs-v5-final-v2a` | 1 人 + 6 衣，`catalog_version=fullbody-2dgs-v5-final-v2a` | **17.07 MiB**（digest `50aa05be…`） | `export_glb_guard` **7/7 clean**、`validate --expected-garments 6` **pass**、零扩展 |
| `body-presets` | S/M/L 三档人台 + `presets.json` | 16.6 MiB | `export_glb_guard` **3/3 clean** |

## 五、复现

```bash
# A-1
python reconstruction/glb_optimize.py check    shared-models/fullbody-2dgs-v5-final
python reconstruction/glb_optimize.py optimize shared-models/fullbody-2dgs-v5-final <out>
# A-2
python reconstruction/texture_downscale.py <in> <out> --max-size 2048
python reconstruction/budget_textures.py   <in> <out> --budget-mib 75
# A-2（可选，被门禁否决）
python reconstruction/glb_ktx2.py <in> <out> --toktx <toktx.exe>
# A-3
blender -b -P reconstruction/rebuild_outer002.py -- <person.glb> <out.glb>     # 本机脚本在 _work/
blender -b -P reconstruction/build_body_presets.py -- <person.glb> <out_dir>
```

> 注：`rebuild_outer002.py` 与 `build_body_presets.py` 目前是本机工作脚本，随 PR 一并收入 `reconstruction/`。

## 六、遗留与下一步

1. **A-4（12/29）**：8 件跨品类示范商品需队长 L-2（12/23）的清单；当前 6 件基础 + 1 件重建外套可先用，缺 2 T 恤/衬衫/裤装的独立拓扑款。
2. **`bottom-001/002` 穿模**：v5-final 记录为 10.9%–11.7%（双面壳内层导致），A-4 前建议用 `conform_to_body.py` 统一过一遍。
3. **KTX2**：等 B 岗真机验证 Filament 后，再决定是否从禁用清单移除 `KHR_texture_basisu`。
4. **人台**：S/M/L 目前是比例 stand-in，SMPL-X 权重到位后重跑替换。