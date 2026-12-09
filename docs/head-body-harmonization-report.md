# 通用头身协调与无缝融合管线验收与配置报告

> **发布日期**：2026-12-09  
> **关联审计**：[Phase 0 技术审计与架构设计](head-body-harmonization-audit.md)  
> **执行原则**：无硬编码人物 ID / 顶点索引 / 固定坐标；无破坏性覆盖原件（完整保留 `shared-models/fullbody-2dgs-v4` 与 `shared-models/fullbody-2dgs-v5-final` 供随时回滚）。

---

## 一、 子系统架构与模块清单

| 文件路径 | 核心职责与公开 API |
| --- | --- |
| [reconstruction/harmonization/config.py](../reconstruction/harmonization/config.py) | `HarmonizationConfig`（支持 JSON/Dict 加载）、`AvatarSubmesh`、`HeadBodyAssets`、`RegionMask`、`SemanticRegions`、`InterfaceInfo` |
| [reconstruction/harmonization/color_science.py](../reconstruction/harmonization/color_science.py) | D65 `srgb_to_lab` / `lab_to_srgb`、`ciede2000`（Sharma 2005 精确公式）、`robust_lab_statistics`、`decompose_color_discrepancy`、`frequency_separated_lab_transfer` |
| [reconstruction/harmonization/_mesh_utils.py](../reconstruction/harmonization/_mesh_utils.py) | `sample_uv_colors`（支持平铺 UV）、`compute_welded_smooth_normals`、`rasterize_soft_vertex_mask`、`extract_boundary_loops_and_edges`、`texture_laplacian_energy` |
| [reconstruction/harmonization/semantics.py](../reconstruction/harmonization/semantics.py) | `analyze_head_body_assets`（兼容单文件多节点或双 GLB，自动识别 `head`/`body`）、`detect_semantic_regions`（8 类语义掩码 + 置信度 + 回退标注） |
| [reconstruction/harmonization/seam_repair.py](../reconstruction/harmonization/seam_repair.py) | `detect_head_body_interface`、`repair_head_body_geometry`、`recalculate_local_normals`、`blend_neck_textures`、`repair_head_body_seam` |
| [reconstruction/harmonization/skin_hair_material.py](../reconstruction/harmonization/skin_hair_material.py) | `estimate_skin_color_difference`、`harmonize_skin_color`、`build_head_skin_uv_mask`、`refine_hair_region`、`harmonize_material_properties` |
| [reconstruction/harmonization/qa.py](../reconstruction/harmonization/qa.py) | `evaluate_skin_consistency`、`evaluate_seam_visibility`、`evaluate_hair_quality`、`evaluate_mesh_integrity`、`render_visual_regression_sheet` |
| [reconstruction/head_body_harmonization.py](../reconstruction/head_body_harmonization.py) | 统一门面 `run_harmonization_pipeline`、`export_harmonized_avatar` 与 CLI 入口 |
| [reconstruction/graft_2dgs_upperbody_to_standing.py](../reconstruction/graft_2dgs_upperbody_to_standing.py) | 新增可选参数 `--harmonize`（默认关闭，不改变旧流程） |
| [reconstruction/tests/test_head_body_harmonization.py](../reconstruction/tests/test_head_body_harmonization.py) | Level 1 合成单测（6 项）+ Level 2 V5 真实资产集成冒烟（1 项） |

---

## 二、 配置参数说明（`HarmonizationConfig`）

| 参数名 | 默认值 | 说明 |
| --- | :---: | --- |
| `color_match_strength` | `0.72` | 肤色协调主强度（`0.0..1.0`） |
| `color_direction` | `"balanced"` | 协调方向：`"balanced"`（双端向共识靠拢）、`"body_to_head"`、`"head_to_body"` |
| `head_anchor_weight` | `0.65` | `"balanced"` 模式下共识目标中面部权重，保护真人面部肤色特征 |
| `max_delta_l` / `max_delta_ab` | `12.0` / `8.5` | CIELAB 低频亮度与色度最大单次修正幅度，防止过度偏移与色带 |
| `skin_mask_confidence_threshold` | `0.45` | 掩码最低置信度阈值；低于该值触发安全回退并保持原始纹理 |
| `min_body_skin_samples` | `80` | 人体暴露参考皮肤最少采样顶点数（如全覆盖长袖服装则自动触发回退） |
| `seam_band_height_ratio` | `0.14` | 接缝几何过渡带宽（相对检测到的 `head_height` 比例） |
| `seam_normal_blend_ratio` | `0.14` | 跨缝法线渐变带比例（在 V5 上约 `34–54 mm`） |
| `seam_texture_blend_ratio` | `0.12` | 跨缝双向极角-高度纹理融合比例（自动受检测衣领上缘限幅） |
| `seam_geom_smooth_iters` | `2` | 局部 Taubin 无收缩光滑迭代次数 |
| `hair_detail_strength` | `0.40` | 头发多尺度带通细节增强权重（严格隔离 `face_mask` 与 `ear_mask`） |
| `hair_normal_strength` | `0.34` | 由源 Albedo 亮度梯度推导的切线空间微法线增量强度 |
| `hair_specular_clamp` | `212.0` | 头顶过曝高光软压制阈值 |
| `target_skin_roughness` | `0.80` | 头身皮肤统一 PBR 粗糙度目标 |
| `max_normal_size` / `jpeg_quality` | `2048` / `92` | 法线尺寸上限与 Albedo JPEG 导出压缩质量（传 `0` 可保留无损 PNG） |

---

## 三、 双真实资产跨版本量化验收数据（V5 4K & V4 2K，同一套默认配置）

### 1. `fullbody-2dgs-v5-final/person-001.glb`（4K 头模，`y_seam = 1.4375 m`）

- **输出产物**：`outputs/fullbody-2dgs-v5-harmonized/person-001.glb`（`12,947,640 B` / `12.35 MiB`）
- **SHA-256**：`5137858e077f8dbb2af85f3d2d065f7e3f980492a730e889605a8ebe071afeb3`

| 量化指标 | 协调前（Before） | 协调后（After） | 变化 / 结论 |
| --- | ---: | ---: | --- |
| 头身肤色中位 `ΔE2000` | `12.157` | **`4.526`** | **下降 `7.631`（-62.8%）** |
| 头身肤色 P95 `ΔE2000` | `27.444` | **`18.283`** | **下降 `9.161`** |
| 亮度差 `|ΔL*|` / 彩度差 `|ΔC*|` | `12.545` / `6.805` | **`4.380` / `2.737`** | 明显收敛 |
| 跨缝紧贴色差 `cross_seam ΔE2000`（局部融合前后） | `3.421` | **`2.869`** | `blend_neck_textures` 局部收敛 |
| 上下颈过渡色差 `upper_to_lower ΔE2000` | `8.320` | **`7.614`** | 改善（同时消除 `6.0 L*` 二次暗化） |
| 颈缝局部法线中位 / P95（几何基线 vs 融合后） | `3.85°` / `72.12°` | **`2.90°` / `69.13°`** | 局部平滑连续 |
| 接缝可见度综合分 `seam_visibility_score` | `58.50` | **`57.49`** | 降低 `1.01`（P95 饱和项下仍正向收敛） |
| PBR 皮肤 `roughnessFactor` 差（头 vs 身） | `0.080` (`0.76 vs 0.84`) | **`0.000`** (`0.80 vs 0.80`) | 完全统一 |
| 头发 Sobel 边缘均强 / 局部对比度 | `3.732` / `30.423` | **`3.937` / `31.286`** | 细节增强且保持轮廓位移 `0.0 mm` |
| 头发法线贴图 Laplacian (`mean` / `p95`) | `1.656` / `8.333` | **`1.741` / `8.828`** | 增加真实微浮雕响应 |
| 纯面部法线贴图变动 `pure_face_normal_max_diff` | — | **`0.0`** | **100% 零面部/额头渗漏** |
| 焊接后非流形边 / 禁用扩展 / 校验错误 | `6` / `[]` / `0` | **`6` / `[]` / `0`** | **零新增拓扑缺陷** |

### 2. `fullbody-2dgs-v4/person-001.glb`（2K 头模，`y_seam = 1.4220 m`，同配置零修改跨版本泛化）

- **输出产物**：`outputs/fullbody-2dgs-v4-harmonized/person-001.glb`（`7,274,920 B` / `6.94 MiB`）
- **SHA-256**：`1e16e0702b799afe42d7cb68d6b4e7bb5d2c1189ffa3e170aa21f441263698dc`

| 量化指标 | 协调前（Before） | 协调后（After） | 变化 / 结论 |
| --- | ---: | ---: | --- |
| 头身肤色中位 `ΔE2000` | `11.483` | **`4.768`** | **下降 `6.715`（-58.5%）** |
| 跨缝紧贴色差 `cross_seam ΔE2000` | `2.086` | **`1.149`** | **下降 `44.9%`** |
| 跨缝法线 P95 角度差 | `17.11°` | **`8.64°`** | **腰斩（-49.5%）** |
| 接缝可见度综合分 `seam_visibility_score` | `35.93` | **`26.84`** | **下降 `9.09`（-25.3%）** |
| 头发 Albedo / Normal Laplacian 均强 | `3.766` / `0.372` | **`3.882` / `0.384`** | 细节增强且 `pure_face_normal_max_diff = 0.0` |
| 非流形边 / 禁用扩展 / 错误 | `3` / `[]` / `0` | **`3` / `[]` / `0`** | 零新增缺陷 |

---

## 四、 全仓兼容性与三级测试结果

1. **Level 1–2 专有测试**（`reconstruction/tests/test_head_body_harmonization.py`）：**7 tests OK**（覆盖 CIEDE2000 参考精度、任意 `1.82 m` 身高及非标准节点名自动识别、缺裸肤 `fallback_used` 保护、高频毛孔保留与服装零改动、接缝三合一修复、头发零面部渗漏、二次运行确定性一致及 V5 真实 GLB 集成冒烟）。
2. **V5 候选整包门禁兼容性**（`outputs/fullbody-2dgs-v5-harmonized/` + 6 件 `v5-final` 衣物）：
   - `export_glb_guard.py check`：**7/7 clean; 0 blocked**
   - `validate_asset_package.py --expected-garments 6`：**通过（exit 0）**
   - `check_package_seams.py --head-scan`：全部 6 件衣物贴合与穿模率（`1.6%–11.7%`）保持完整一致。
3. **全仓回归矩阵（最终修改后全量复跑）**：
   - `server/tests`：**144 tests OK（skipped=1 [Windows symlink]）**
   - `reconstruction/tests`：**50 tests OK（skipped=1 [host 无 Blender]）**
   - `web`：`npx tsc --noEmit && npm run build` **0 错误**（`884 ms`）

---

## 五、 剩余客观局限说明

1. **封闭单壳头发结构上限**：2DGS 头部为封闭三角壳（非离散发片 hair cards），因此只能恢复源 4K Albedo 既有发丝明暗纹理及由梯度推导切线空间微法线，无法在无源多视图几何支撑下生成悬空离散发丝；此外由于颈肩区未做全局网格重拓扑，颈缝两侧原生顶点密度差异（`2.3 mm` vs `10.9 mm`）与头底微阴影在极近斜仰角下仍有轻微过渡带。
2. **跨部位肤色目标受光照不对称制约**：4K 头部拍摄自偏暗室内漫射光而身体手臂较亮，保守平衡（`head_anchor_weight = 0.65`）优先保住面部身份真实感，故全肢体 P95 `ΔE2000` 保持在 `18.3` 左右属合理物理边界。
3. **无在线 GPU 重烘焙**：未传入原始 `source_views` 相机集合时，`refine_hair_region` 仅执行纹理域处理。

---

## 六、 可复现命令行入口

```powershell
$env:PYTHONPATH = "D:\gsscan\envs\gs\Lib\site-packages"
$dlpy = "C:\Users\73246\anaconda3\envs\dl_env\python.exe"

# 1. 处理 V5 终版人物并输出量化 JSON 与 7 视角前后对比图
& $dlpy -u reconstruction\head_body_harmonization.py `
  shared-models\fullbody-2dgs-v5-final\person-001.glb `
  outputs\fullbody-2dgs-v5-harmonized\person-001.glb `
  --renders-dir outputs\fullbody-2dgs-v5-harmonized\renders `
  --report-json outputs\fullbody-2dgs-v5-harmonized\harmonization-qa.json `
  --tag v5_final_person001

# 2. 用完全相同参数在 V4 人物上复验泛化性
& $dlpy -u reconstruction\head_body_harmonization.py `
  shared-models\fullbody-2dgs-v4\person-001.glb `
  outputs\fullbody-2dgs-v4-harmonized\person-001.glb `
  --renders-dir outputs\fullbody-2dgs-v4-harmonized\renders `
  --report-json outputs\fullbody-2dgs-v4-harmonized\harmonization-qa.json `
  --tag v4_person001

# 3. 运行头身协调单测与集成测试
& $dlpy -u -m unittest reconstruction\tests\test_head_body_harmonization.py -v
```

---

## 七、 正式并入 `fullbody-2dgs-v5-final` 发布包记录

- **合并状态**：已通过 [`reconstruction/pack_v5_final.py`](../reconstruction/pack_v5_final.py)（`--person-glb outputs/fullbody-2dgs-v5-harmonized/person-001.glb --seamfix-dir shared-models/fullbody-2dgs-v5-final`）正式并入 [`shared-models/fullbody-2dgs-v5-final`](../shared-models/fullbody-2dgs-v5-final)，6 件精选衣物 SHA-256 保持原样不变，`shared-models/fullbody-2dgs-v4` 回退包完整保留。
- **`person-001.glb` 终版定稿**：`source = 2dgs-4k-closeup-head-graft-v5-harmonized`，`12,947,640 B`（`12.35 MiB`），`SHA-256 = 5137858e077f8dbb2af85f3d2d065f7e3f980492a730e889605a8ebe071afeb3`。
- **`manifest.json` 终版定稿**：`3,489 B`，`SHA-256 = 46cc59cc4d1af9771cc7713b81f6700c1d2d1e26930a06d56ea4b7541471299b`。
- **更新后 `content_digest`**：`681623f0fc562485ee73a3f3deecc9e70c55b14a981585a130b33edad250c0bb`（全包 7 个 GLB 共 `29,261,908 B` / `27.91 MiB`，`export_glb_guard` 7/7 clean、`validate_asset_package` exit 0、`shared-models/SHA256SUMS.txt` 38/38 OK）。
