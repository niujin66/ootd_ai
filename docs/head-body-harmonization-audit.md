# 头身协调与无缝融合技术审计报告（Phase 0 Baseline Audit）

> **编制日期**：2026-12-09  
> **审计对象**：`shared-models/fullbody-2dgs-v5-final/person-001.glb`（4K 头模定版）与 `shared-models/fullbody-2dgs-v4/person-001.glb`（2K 头模历史基准）  
> **核心目标**：在不破坏现有 V9 / 2DGS / SMPL-X 主干链路的前提下，抽离所有硬编码假设，设计可复用于任意人物、任意头身分辨率与 UV 布局的**通用头身协调与无缝融合子系统**。

---

## 一、 现有头身重建与端侧消费链路梳理

1. **头部重建**：[reconstruct_head_v9.py](../reconstruction/reconstruct_head_v9.py) 通过 `SegFormer` + `SuperPoint/LightGlue` 前景 SfM + `Sapiens` 法线先验 + 2DGS 训练与 `stage_bake` 烘焙出 `head-textured.glb`（4K/2K Albedo + 切线空间 Normal 贴图）。
2. **身体生成**：站姿身体基准来自 [build_fullbody_layered_avatar.py](../reconstruction/build_fullbody_layered_avatar.py) / SMPL-X 站姿人体生成（含固定/层状下装与可试穿躯干坐标系），或 [fit_body_person002.py](../reconstruction/person002/fit_body_person002.py) 拟合身体网格。
3. **头身对齐与颈部桥接**：
   - [graft_2dgs_upperbody_to_standing.py](../reconstruction/graft_2dgs_upperbody_to_standing.py) 与 [graft_v9_head_to_body.py](../reconstruction/graft_v9_head_to_body.py) 负责规范化坐标系、按扫描宽度廓线/ICP 对齐、裁剪头底与躯干顶、在 `body_mesh` 空闲 UV 槽绘制 `128×128` 渐变贴图并放样 `n_rings = 6` 颈部桥接网，最后在 `2.5 mm` 单环做简单顶点法线均值。
4. **打包、校验与双端消费**：
   - [pack_v5_final.py](../reconstruction/pack_v5_final.py) 与 `export_glb_guard.py` 剥离禁用 KHR 扩展并写入 `manifest.json`；
   - Web 端 [viewer.ts](../web/src/viewer.ts)（Three.js `GLTFLoader` + `ACESFilmicToneMapping` + `RoomEnvironment` PBR IBL）与 Android 端 SceneView/Filament 直接渲染双节点 GLB（`body_mesh` + `head_2dgs_mesh`）。

---

## 二、 基线资产实测数据与五维缺陷拆解

对当前两条真实基线 GLB 进行自动化静态拓扑、材质与 CIELAB 色差剖析，实测结果如下：

| 实测指标 | `fullbody-2dgs-v5-final/person-001.glb` | `fullbody-2dgs-v4/person-001.glb` |
| --- | --- | --- |
| **节点划分** | `body_mesh`（34,515 顶 / 44,814 面）<br>`head_2dgs_mesh`（43,239 顶 / 67,588 面） | `body_mesh`（34,275 顶 / 44,556 面）<br>`head_2dgs_mesh`（15,588 顶 / 25,635 面） |
| **接缝平面高度** | `y_seam = 1.4375 m`（`x/z` 分布随个体变化） | `y_seam = 1.4220 m` |
| **接缝顶点间距** | `< 15 mm` 环点 `2,609`，最小 `0.000 mm`，中位 `5.413 mm`，P95 `13.951 mm` | `< 15 mm` 环点 `1,031`，中位 `4.642 mm`，P95 `13.986 mm` |
| **跨缝法线夹角（`< 5 mm`）** | `n = 1,243`，中位 `1.19°`，**P95 `51.74°`，最大 `150.52°`** | `n = 534`，中位 `0.02°`，P95 `23.71°`，最大 `95.06°` |
| **`body` 材质与贴图** | `roughness = 0.84`；Albedo `2048² JPEG`；Normal `1024² PNG`（`lap_mean = 6.25`） | `roughness = 0.84`；Albedo `2048² JPEG`；Normal `1024² PNG`（`lap_mean = 6.25`） |
| **`head` 材质与贴图** | `roughness = 0.76`；Albedo `4096² JPEG`（`lap_mean = 8.65`）；Normal `2048² PNG`（**`lap_mean = 1.66`**，`mean_rgb = [126.7, 126.4, 253.8]`） | `roughness = 0.76`；Albedo `2048² JPEG`（`lap_mean = 7.47`）；Normal `2048² PNG`（**`lap_mean = 0.37`**） |
| **面部 vs 手臂肤色差** | 面 `[49.61, 10.29, 13.13]` vs 臂 `[63.84, 18.10, 17.77]` → **`ΔE76 = 16.88`** | 面 `[50.81, 12.76, 18.53]` vs 臂 `[60.42, 19.44, 17.88]` → **`ΔE76 = 11.72`** |
| **头底 vs 下颈 2cm 肤色差** | `head_rim` vs `body_neck_low` → **`ΔE76 = 7.47`** | `head_rim` vs `body_neck_low` → **`ΔE76 = 4.38`** |

按问题根源拆分为以下 5 类（明确区分结构问题、贴图问题、材质问题与源信息限制）：

### 1. 几何与法线缺陷
- `graft_2dgs_upperbody_to_standing.py` 仅在 `abs(y - y_head_bot) < 2.5 mm` 极窄单环做跨网格法线均值，稍离缝 `3–5 mm` 即出现法线断崖（实测 P95 `51.74°`、Max `150.52°`），导致颈部两侧在斜光/侧光下出现暗线环。
- 两网格虽在 `y_seam` 接触，但未形成平滑几何/法线过渡带，存在局部错位与高曲率折角。

### 2. 贴图与肤色割裂缺陷
- **头身整体肤色割裂**：4K 扫描人脸偏暗偏冷（`L* ≈ 49.6`），而站姿身体手臂肤色明显更亮更红润（`L* ≈ 63.8, a* ≈ 18.1`），跨部位 **`ΔE76 = 16.88`**。现有 `_harmonize_body_skin_tone` 硬编码了 `y >= 0.70` 与 `|x| > 0.19` 世界坐标框，且仅用全局 RGB 比例乘子，无法泛化到不同身高或肤色的人体。
- **颈部双边界圈**：当前仅在 `body_mesh` 的 `128×128` 合成矩形贴图槽做线性渐变，而 `head_2dgs_mesh` 底部自身贴图未参与双向协调，导致 `head_rim` 向上 `2 cm` 与 `body_neck_low` 向下 `2 cm` 同时存在约 `ΔE76 = 7.47` 的色带条纹（已在多视角近景图 `v5_final_00_person_base_6views.png` 清晰观测）。

### 3. 材质与法线贴图失配缺陷
- `body_mesh` 使用 `roughnessFactor = 0.84` 配合高精度 `1024²` 法线贴图（`lap_mean = 6.25`），而 `head_2dgs_mesh` 使用 `roughnessFactor = 0.76` 配合近乎全平的 `2048²` 法线贴图（`lap_mean = 1.66`、`v4` 更是 `0.37`）。在 Web Three.js `ACESFilmic` + `RoomEnvironment` IBL 与 Android Filament 下，头部呈现高反光低微凹凸的“光滑塑料/蜡像”感，与身体肤质在领口处明显脱节。

### 4. 着色与渲染视角缺陷
- 头发高光压制仅覆盖简单 `crown_band`，头顶略带发白反光；同时 `head_2dgs_mesh` 平坦法线贴图无法在旋转过程中提供发丝微浮雕的各向明暗变化。

### 5. 源数据缺失边界（诚实声明）
- 2DGS 头部重建为**单一封闭三角壳**，原重建输入并未保留脱离头壳的独立离散发片（hair cards）或逐根发丝透明贴图。因此任何后处理都无法“无中生有”捏造真实物理发束，只能在**源 4K Albedo 已有明暗发丝纹理（`lap_mean = 8.65`）的真实信息支撑范围内**做带通细节恢复与亮度梯度微法线增强，并在 QA 报告中显式区分「源信息恢复」与「源模型局限」。

---

## 三、 最小可行通用化架构设计

新增独立可扩展包 `reconstruction/harmonization/` 与统一门面 `reconstruction/head_body_harmonization.py`（完全配置驱动，严禁任何 `person-001`、固定 `y = 1.4375`、固定顶点索引或固定文件名假设）：

```text
Input Avatar (单 GLB 多子网格 或 独立 Head GLB + Body GLB)
                       |
                       v
        analyze_head_body_assets()          [分辨率/材质/拓扑/边界自动剖析]
                       |
                       v
        detect_semantic_regions()           [比例+剖面+法线+CIELAB 自动8类掩码与置信度]
                       |
      +----------------+----------------+
      |                |                |
      v                v                v
  Skin Color        Neck Seam       Hair Region
Harmonization        Repair         Refinement
(高低频分离LAB     (局部几何焊接+   (仅限hair_mask
 仿射+CIEDE2000    跨环法线融合+    带通细节+源纹理
 +样本不足回退)    极角高度双向贴图)  推导微法线贴图)
      |                |                |
      +----------------+----------------+
                       |
                       v
        harmonize_material_properties()     [统一皮肤 Roughness/Metallic/法线兼容]
                       |
                       v
        Automated Quantitative QA           [CIEDE2000 / 接缝可见度评分 / 头发不泄漏 / 拓扑]
                       |
                       v
        export_harmonized_avatar()          [export_glb_guard 剥离 + 7视角前后对比图]
```

### 通用化保障机制
1. **尺度无关解剖比例定位**：所有颈部/面部/发际高度窗口均基于网格自身 `y_min`/`y_max`、`head_height` 及水平宽度廓线极值（头宽峰 → 颈最窄腰线 → 肩外扩拐点）自动计算。
2. **结构无关子网格识别**：按各子网格顶部高度 `y_max`、纵跨比例与局部皮肤色块自动识别 `head` 与 `body`，同时兼容「双节点场景」与「独立双 GLB 文件」。
3. **跨 UV 布局纹理融合**：通过 3D 空间极角与归一化高度 `(θ, s)` 建立头/身双向桥梁，各自采样并在己方 UV 纹理坐标空间回写低频渐变，绝不假设头和身体共享同一套 UV。
4. **不确定性与样本不足显式回退**：所有掩码输出均带 `confidence`（`0..1`）与样本统计；当人体缺少足够裸肤（例如穿长袖+手套）时，`harmonize_skin_color()` 显式置 `fallback_used = True` 并降级为仅接缝安全带保守平衡，不强制污染面部。
