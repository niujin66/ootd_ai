# person-002 现有项目资产、环境与代码审查报告

**审查日期：** 2026-12-04  
**研发分支：** `feat/person-002-avatar`（基于 `feat/fullbody-layered-tryon@8654152` 建立）  
**对照基线：** `main@49abd63` / `feat/fullbody-layered-tryon@8654152`  
**审查范围：** 仓库代码、本地模型权重、Python/CUDA 运行环境、本地采集素材、`fullbody-real-03-fixed` 六件衣物基准、服务端校验与 Android 分层集成现状。

> **口径声明**：本报告严格区分**已有代码**、**已有本地模型**、**已验证可运行能力**、**仅有设计但未实现能力**以及**需要重新开发能力**。所有结论均来自本机实测输出或逐行源码读取，不因文件存在而假设功能完整，不触碰、不覆盖 `person-001` 与 `fullbody-real-03-fixed`。

---

## 1. 仓库 Git 状态与研发分支隔离

| 检查项 | 实测状态 | 说明 |
|---|---|---|
| 远程仓库 | `https://github.com/niujin66/ootd_ai.git` | `origin` 配置正常 |
| `main` 分支 | `49abd63` | 含 `docs/project-status-20261204.md`、PR #57（C 侧 30+20 评测文档） |
| `feat/fullbody-layered-tryon` 分支 | `8654152` | 与 `main` 差异 `8 behind / 6 ahead`，含全身 7 件分层重建与端/云适配核心代码 |
| **`feat/person-002-avatar` 分支** | **当前活跃分支（基于 `8654152`）** | 本阶段新建的独立研发分支，隔离 `main` 与比赛版本 |
| `feat/b-fullbody-polish` | 本地未检出 | 据 `main:docs/project-status-20261204.md` 记载存在于 B 侧本地，尚未合入主干或本分支 |
| `.gitignore` 隐私保护 | 已配置生效 | 已忽略 `/local-data/`、`/weights/`、`/outputs/`、`/android/app/src/main/assets/local-demo/`、`.env`、`*.jks` |

---

## 2. 本机硬件、运行环境、本地模型与采集数据盘点

### 2.1 硬件与外部工具链

- **GPU**：NVIDIA GeForce RTX 5070 Laptop GPU（`8151 MiB` 显存，Driver `576.65`，CUDA `12.9`）。
- **Blender**：**已于 2026-12-04 安装并验证 Blender 4.2.9 LTS**（安装路径 `C:\Users\73246\AppData\Local\Programs\Blender4.2\Blender Foundation\Blender 4.2\blender.exe`，无头 `bpy 4.2.9 LTS` 可用，已实测 `0.02s` 导入 `body-fit.glb`：`10,475` 顶点、`20,908` 面，Z-up 世界包围盒高度 `0.0..1.75 m`）。当前自动化流水线以纯 Python 处理为主，同时已具备 Blender 批处理与人工精修环境。
- **COLMAP**：系统 `PATH` 无独立 `colmap.exe`，但 Python 环境中 `pycolmap 4.2.1` 已安装并可运行。

### 2.2 Python 虚拟环境实测状态

| 环境路径 | 关键依赖与版本（实测可导入） | 实测用途与限制 |
|---|---|---|
| `D:\软创文件\3d模型测试\.venv\Scripts\python.exe` | Python `3.12.13`、`torch 2.8.0+cu129`（CUDA=`True`）、`trimesh 4.7.4`、`numpy`、`scipy`、`cv2`、`PIL`、`kornia`、`yacs` | **PIXIE / SMPL-X 推理与全身分层基础单测可用**；缺 `open3d`、`xatlas`、`pycolmap` |
| `C:\Users\73246\anaconda3\envs\dl_env\python.exe` + `PYTHONPATH` 注入 `D:\gsscan\envs\gs\Lib\site-packages` 与 2DGS 子模块 | Python `3.12.13`、`torch 2.8.0+cu129`（CUDA=`True`）、`open3d 0.20.0`、`pycolmap 4.2.1`、`xatlas 0.0.11`、`transformers 5.23.0`、`trimesh`、`cv2`、`diff_surfel_rasterization`、`simple_knn` | **V9 / 2DGS / Open3D / xatlas 完整重建与全量 `reconstruction/tests`（11 项）实测通过** |
| `D:\软创文件\ootd_ai\server\.venv\Scripts\python.exe` | Python `3.12.13`、`fastapi`、`trimesh 5.2.0`、`numpy` | **后端 `server/tests`（109 项，1 skipped）实测通过**；不含 `PIL`、`pytest` |

> **已知环境坑点（实测发现）**：
> 1. 直接执行 `D:\gsscan\envs\gs\Scripts\python.exe` 会报 `ImportError: DLL load failed while importing _ctypes`；须按既定脚本做法以 `dl_env\python.exe` 搭配 `D:\gsscan\envs\gs\Lib\site-packages` 及 `D:\gsscan\vendor\2d-gaussian-splatting\submodules\{diff-surfel-rasterization,simple-knn}`、`D:\gsscan\src\eval` 的 `PYTHONPATH` 运行。
> 2. Windows 下 `cv2.imread()` 无法读取含中文目录路径（如 `D:\软创文件\...`，实测返回 `None`）；`person-002` 新脚本读写图片必须统一使用 `PIL.Image.open` 或 `cv2.imdecode(np.fromfile(...))`。

### 2.3 本地模型与权重资产清单

| 模型 / 资产 | 本地路径 | 大小 / 关键内容 | 实测可用性 |
|---|---|---|---|
| PIXIE 源码与配置 | `D:\软创文件\3d模型测试\pixie-5c8879b\` | `pixielib/`、`data/smplx_extra_joints.yaml`、`SMPLX_to_J14.pkl`、`LICENSE` | 可导入 |
| PIXIE 预训练权重 | `D:\软创文件\3d模型测试\pixie_model.tar` | `774 MB` 级权重包 | 已就位，历史样例已跑通 |
| SMPL-X 中性模型 | `D:\软创文件\3d模型测试\SMPLX_NEUTRAL_2020.npz` | `167 MB`；`v_template (10475,3)`、`f (20908,3)`、`shapedirs (10475,3,400)`、`posedirs (10475,3,486)`、`J_regressor (55,10475)`、`weights (10475,55)` | 已就位，LBS 与 PIXIE 均实测可用；**缺少男女分性别版本** |
| SMPL-X/FLAME 工具包 | `D:\软创文件\3d模型测试\utilities.zip` | `SMPL-X__FLAME_vertex_ids.npy`、`SMPL_X_template_FLAME_uv.obj`、`smplx_tex.obj`、`smplx_tex.png`、`flame2smplx_tex_1024.npy`、`uv_face_mask.png`、`uv_face_eye_mask.png`、`MANO_SMPLX_vertex_ids.pkl`、`SMPLX_to_J14.pkl` | 完整在位 |
| MICA 权重 | `D:\软创文件\3d模型测试\mica-lab\mica.tar` | `502,647,880 B`，内含 `ArcFace` 映射器及 FLAME buffers | 文件在位，但**无独立 FLAME 2023 Open 模型目录** |
| HuggingFace 本地模型缓存 | `D:\gsscan\.hf-cache\hub\` | `mattmdjaga/segformer_b2_clothes`、`depth-anything/Depth-Anything-V2-Base-hf`、`ETH-CVG/lightglue_superpoint`、`magic-leap-community/superpoint`、`facebook/sapiens2-normal-0.4b` | 本地已缓存 |
| 2DGS + CUDA 光栅器 | `D:\gsscan\vendor\2d-gaussian-splatting\` | 已编译 `diff_surfel_rasterization`、`simple_knn` 与 `D:\gsscan\src\eval\fusion_core.py` 等 | 实测导入通过 |

### 2.4 本地采集素材盘点（与 `person-002` 目标对比）

| 本地目录 | 现有文件（实测核查） | 与实施方案第 3 节要求的差距 |
|---|---|---|
| `local-data/people/person-002/` | 2026-11-12 拍摄的 `IMG_20261112_211234..211316.jpg`（6 张 `3072×3072`）与 `VID_20261112_211211.mp4`（`2384×1080`, `30.01 fps`, `1097` 帧） | 据 `D:\gsscan\configs\person-002-head-local-fix2.json` 记载为早期**头肩环拍**素材；**缺少** `body/measurements.json`、全身 6 视角照片、全身 `orbit.mp4`、标准面部 5 视角清晰近照及独立面部 `orbit.mp4` |
| `local-data/capture-me/` 与 `local-data/capure-me/` | `fullbody/frames/{front,back,left,right}.jpg`、`head/frames/{front,left45,right45,crown}.jpg`（`3072×3072`）、`landmarks.json`、`VID_20261202_113025.mp4` | 已有对应的 V9 头部重建结果 `D:\软创文件\ootd_gsscan\outputs\capture-me-v9\`，但**缺少真实体测 `measurements.json`、`left_45`/`right_45` 全身视角、`left_profile`/`right_profile` 面部正侧面及被采集者归属确认** |

---

## 3. 第 1.1 节十项核心审查问题逐项回答

### 问题 1：当前 PIXIE 环境是否能够正常生成全身人体？
- **结论：是（已验证可运行）。**
- **依据**：
  - `reconstruction/run_pixie_mesh.py` 与 `D:\软创文件\3d模型测试\.venv` 实测成功导入 `pixielib.pixie.PIXIE` 与 CUDA（`torch 2.8.0+cu129`、`cuda=True`）。
  - 仓库 `outputs/release-check/pixie-sample/run.json` 留存实测记录：输出 `person-posed.glb` 与 `person-tpose.glb`（各 `10,475` 顶点、`20,908` 三角面），耗时 `2.59 s`、CUDA 峰值显存 `879 MiB`（`3d模型测试/任务0-现状记录.md` 另有一次官方样例实测 `3.4 s / 879 MiB`）。
- **局限**：仅支持单图预测、`config.model.use_tex = False`（输出纯蓝灰面色 `[155, 181, 208]`）、输出为 **T-pose** 而非项目分层所需的 **A-pose**，且原始输出脚底中心不在 `(0, 0)`，须经 `export_person_asset.py` 对齐。

### 问题 2：当前 SMPL-X 权重、模型文件和依赖是否完整？
- **结论：中性模型（`SMPLX_NEUTRAL_2020.npz`）与映射工具包完整可用；但缺乏分性别权重、独立 FLAME 2023 Open 包以及商用授权。**
- **依据**：
  - `SMPLX_NEUTRAL_2020.npz`（`167 MB`）经脚本解包核验包含完整的 `v_template (10475,3)`、`f (20908,3)`、`shapedirs (10475,3,400)`、`posedirs (10475,3,486)`、`J_regressor (55,10475)`、`weights (10475,55)`、`kintree_table (2,55)`、手部 PCA 与面部动态标点索引；`utilities.zip` 包含 `SMPL-X__FLAME_vertex_ids.npy`、`SMPL_X_template_FLAME_uv.obj`、`smplx_tex.obj`、`smplx_tex.png` 等。
  - `build_fullbody_layered_avatar.py` 不依赖 `smplx` pip 包，直接以纯 NumPy 实现 SMPL-X LBS 前向推理（`smplx_forward_lbs`）。
- **缺失项**：无 `SMPLX_MALE` / `SMPLX_FEMALE` 模型；无独立官方 `FLAME 2023 Open` 权重文件（仅有 `mica.tar` 内嵌权重）。

### 问题 3：是否已经存在能够修改人体 shape 参数的工具？
- **结论：已有两套初步工具，但仅支持单图 1D 试探或 5 项粗粒度标量拟合，远未满足 `person-002` 多视角全维度拟合要求。**
- **依据**：
  1. `reconstruction/tune_shape_pixie.py`：基于单张照片推断的 `shape` 向量，仅在 `axis 0 / axis 1` 上做固定离散步长（`--deltas`）的水平截面宽度扫描，用于挑选接近目标腰宽的单个 β 偏移候选。
  2. `reconstruction/build_fullbody_layered_avatar.py`（`fit_smplx_to_measurements`）：采用纯 NumPy 阻尼 Gauss-Newton 优化 `betas[:8]` + 全局 `height_scale` + 整体 `xy_scale`（限制在 `[0.94, 1.06]`），拟合 `height_cm`、`weight_kg`、`chest_cm`、`waist_cm`、`hip_cm` 共 5 个目标值，已通过 `test_smplx_measurement_fitting_convergence` 单测。
- **缺口**：尚无**多视角 2D 关键点（landmark）+ 前景轮廓（silhouette）+ 全 9 项人体尺寸（含肩宽、臂长、内侧腿长、大腿围、颈围）+ 稀疏/稠密扫描点云**联合优化器，也缺少独立的解剖截面测量验证脚本（`measure_body_mesh.py`）。

### 问题 4：当前 V9 头部重建能否输出可独立使用的头部网格？
- **结论：能生成带 2048 UV/法线贴图与 Filament 清洁门禁的高质量 GLB，但默认输出连带上半身衣物且头顶开放，需经裁切与封顶后才可作为独立头部网格。**
- **实测依据**：
  - 核查已有产物 `D:\软创文件\ootd_gsscan\outputs\capture-me-v9\final\head-textured.glb`：`6.46 MB`，`57,082` 顶点（焊接后 `50,054` 顶点）、`100,000` 三角面，`uv=True`，`sfm_report.json` 记录 `90/90` 帧注册、平均重投影误差 `1.5 px`，`train_stats.json` 记录 `15,000` 步前景色 PSNR `33.233 dB`。
  - 实测拓扑：`watertight=False`、`bnd_edges=120`、`nonman_edges=0`（无非流形边）。
  - 目视核查 `D:\软创文件\ootd_gsscan\outputs\capture-me-v9\visuals\head_turntable.png`：该输出底部包含黑色短袖肩领，顶部呈水平截断开放帽缘。当前须经 `graft_v9_head_to_body.py` 沿颈部与头顶平面裁切并调用 `_close_crown_open_hole_homologous` 封口后才能独立嫁接。

### 问题 5：头部网格是否包含完整耳朵、下颌、后脑和颈部？
- **结论：V9 2DGS 管线输出包含完整双耳、下颌线、后脑与颈部（唯头顶缺俯视闭环）；旧版参数化头部拟合均未通过外观验收。**
- **依据**：
  - `head_turntable.png` 8 视角（`0°`–`315°`）显示 V9 头部在正脸、左右 45°、正侧（`90°/270°`）及背面（`135°/180°/225°`）均包含结构完整的耳廓、下颌缘、后脑发流及颈柱，唯一未闭合区域为顶部发旋处（需采集俯视角或靠同源封顶修补）。
  - 反之，历史参数化/单图试验（`pixie-face-fit-01`、`anatomy-refit-01`、`mica-face-01`）在 `docs/technical-notes.md` 中明确记载耳位误差 `13.78–14.21 px`、侧颌与模板偏差大，结论为「**外观未通过**」。

### 问题 6：当前人物网格是否具有稳定 UV？
- **结论：未统一，且现有方案均不直接满足 `person-002`「头身分离材质 + 头发独立材质 + 跨视角高精度烘焙」的要求。**
- **现状对照**：
  1. 现役 `outputs/fullbody-real-03-fixed/person-001.glb`：具有 UV（`42,382` 顶点、`52,945` 面，2048² JPEG Albedo + PNG 法线），但属于混元底模专属 UV，无法迁移至 SMPL-X 或新人物。
  2. `run_pixie_mesh.py` / `project_face_color.py` / `build_person_look.py`：**无 UV**，仅使用顶点色/面色；`utilities.zip` 虽自带 SMPL-X 标准 UV 模板 `smplx_tex.obj`，但尚未在工程中启用。
  3. `build_fullbody_layered_avatar.py`（`compute_front_back_uv_topology`）：仅按正背平面投影切分为左右两半 UV，侧面、腋下与大腿内侧存在明显平面投影拉伸。
  4. `reconstruct_head_v9.py`：使用 `xatlas 0.0.11` 自动参数化，每次网格重建拓扑不同则 UV 随之重新生成，属于「单次运行稳定、无跨人语义一致 UV」。

### 问题 7：现有头部和身体能否在 Blender 中统一坐标？
- **结论：坐标约定完全可统一；本机已于 2026-12-04 安装并验证 Blender 4.2.9 LTS，同时仓库已通过纯 Python 实现坐标统一与颈部桥接（但包含单人启发式常数）。**
- **依据**：
  - 项目全局坐标系：`米制`、`Y-up`、右手系、正面 `+Z`、脚底中心 `(0, 0, 0)`、`Y_min = 0`（`export_person_asset.py`、`docs/architecture.md §4`）。
  - `reconstruct_head_v9.py` 输出在任意 SfM 尺度与旋转下（实测 `capture-me-v9` 包围盒 `[-0.6189, -1.1402, -0.2729]` 至 `[1.0525, 2.0201, 0.7683]`），不可直接对齐。
  - `reconstruction/graft_v9_head_to_body.py` 通过相机平均 up 向量 + 双瞳反投影构建规范右手法线基 `R_canon`，按 `ipd_smplx / ipd_scan` 缩放到米制，并做颈部 6 环水密放样桥接（`_build_seamless_neck_bridge`）与跨缝法线平均。但代码中存在单人假设/常数（如 `scale_to_m = min(..., 0.268)`、`tilt_back_deg = 10.5`、`y_head_bot = smplx_neck_y + 0.074`），用于 `person-002` 通用生产线时必须重构为基于颈部重叠区 ICP/刚性-非刚性配准。
  - Blender 4.2.9 LTS 已就绪（`C:\Users\73246\AppData\Local\Programs\Blender4.2\Blender Foundation\Blender 4.2\blender.exe`），已实测无头导入 `body-fit.glb` 自动完成 glTF Y-up→Z-up 转换并保持 `10,475` 顶点、`20,908` 面与 `0..1.75 m` 精确身高；后续头身融汇精修与衣物调整均可接入 Blender。

### 问题 8：六件衣物是否使用同一人体基准？
- **结论：是——`fullbody-real-03-fixed` 的六件衣物全部基于 `person-001`（混元 `standing-001` 底模），而不是 SMPL-X A-pose 基准。**
- **实测证据（`outputs/fullbody-real-03-fixed/` 逐件读入核验）**：
  - `person-001.glb`：`standing-001` 姿势，bounds `[-0.325, 0.0001, -0.1418]` 至 `[0.3249, 1.6799, 0.1418]`（双臂自然贴身下垂，高 `167.98 cm`）。
  - `top-001.glb` / `top-002.glb`：`Y ∈ [0.76, 1.40]`，`X ∈ [-0.275, 0.292]`（L1 `inner_top`）。
  - `bottom-001.glb` / `bottom-002.glb`：`Y ∈ [0.088, 0.805]`，`X ∈ [-0.222, 0.210]`（L1 `bottom`）。
  - `outer-001.glb` / `outer-002.glb`：`Y ∈ [0.762, 1.428]`，`X ∈ [-0.320, 0.321]`（L2 `outerwear`）。
  - 需特别注意：`build_fullbody_layered_avatar.py` 另有一套由 SMPL-X **A-pose**（双臂外展 `30°`）表面切片生成的合成模板 6 件衣，与定稿包 `fullbody-real-03-fixed` 的真衣几何基准、姿势及拓扑**完全不同**。

### 问题 9：是否存在人体与衣物之间的顶点对应关系或变形映射？
- **结论：定稿包 `fullbody-real-03-fixed` 中完全不存在顶点对应关系、骨骼蒙皮或变形映射。**
- **实测依据**：
  - 检查 `fullbody-real-03-fixed/*.glb` 全部 7 件文件的 glTF JSON 结构：`skins = 0`（无骨骼与蒙皮权重 `JOINTS_0`/`WEIGHTS_0`），顶点属性仅为 `POSITION`/`TEXCOORD_0`（其中 `top-001.glb` 与 `top-002.glb` 甚至不含显式 `NORMAL` 属性）。
  - `person-001.glb` 为 `42,382` 顶点、`52,945` 面的混元底模网格，而 `outer-001/002` 经过了体素 SDF + Marching Cubes 重建（`11,248` / `9,907` 顶点），`top-001` 经过了腋下扇形补缝，均已无拓扑同构性。
  - **对 `person-002` 的工程影响**：不可直接复用顶点索引或做整体等比缩放，必须建立源人体（拟合到 `person-001` 的参数化模型）到目标人体（`person-002`）的连续三维空间变形场（如笼式变形 Cage / MLS / TPS 或骨骼蒙皮驱动 + 表面偏移与 SDF 防穿模约束），再将六件真实衣物变形迁移并保持 `standing` / `apose` 一致性。

### 问题 10：当前模型的授权是否允许用于预期的比赛展示和未来产品？
- **结论：当前全部核心三维人体/面部/重建模型均为「非商业科研/教育用途」授权，可用于符合条件的学术与非商业比赛展示，但**严禁直接用于商业产品或分发模型权重**。**
- **逐项核查结果**：

| 组件 / 权重 | 本地依据 | 授权性质与关键限制 | 对比赛与产品化的影响 |
|---|---|---|---|
| **PIXIE** | `D:\软创文件\3d模型测试\pixie-5c8879b\LICENSE` | Max-Planck 非商业科研 / 非商业教育 / 非商业艺术许可；禁止商业用途与向第三方分发 | 仅限本地科研/非商业比赛原型推理；不得随客户端或商业服务分发 |
| **SMPL-X**（`SMPLX_NEUTRAL_2020.npz`） | `docs/technical-notes.md` + 官方条款 | Max-Planck 非商业科研许可；CC BY 子集不含完整形状 BlendShapes 与建模工具 | 商业产品需单独向 Meshcapade/MPG 购买商业许可或替换为可商用基模 |
| **MICA / 内含 FLAME** | `D:\软创文件\3d模型测试\mica-lab\mica.tar` | 非商业研究许可；与 `FLAME 2023 Open` 许可不同 | 商用或需区分 FLAME 2023 Open 条款或自建合规面部参数模型 |
| **2DGS** | `D:\gsscan\vendor\2d-gaussian-splatting\LICENSE.md` | Inria & MPII 研究评估许可，明确限定 `"non-commercially", i.e., for research and/or evaluation purposes only` | 商用须替换为 Apache-2.0 / MIT 协议的高斯光栅实现（如 `gsplat`） |
| **视觉先验模型**（SegFormer / DA2 / SuperPoint / LightGlue / Sapiens2） | HF 仓库缓存 | 混合许可（如 Depth-Anything-V2 Base 为 Apache-2.0；SuperPoint 含 Magic Leap 非商业学术条款；Sapiens2 为 Meta 许可） | 商用前必须剔除/替换非商用权重（例如用可商用特征点替代 SuperPoint）并建立 `weights/LICENSES.md` |
| **几何基础库**（Open3D / trimesh / xatlas / pycolmap） | Python 环境 | MIT / BSD-3-Clause | 可安全用于商业化后端与离线管线 |

---

## 4. 五类能力边界总表

| 类别 | 具体模块 / 资产 / 能力 | 当前状态与实测验证依据 |
|---|---|---|
| **1. 已有代码** | 重建：`run_pixie_mesh.py`、`tune_shape_pixie.py`、`export_person_asset.py`、`project_face_color.py`、`build_person_look.py`、`build_fullbody_layered_avatar.py`、`graft_v9_head_to_body.py`、`multiview_texture_baker.py`、`reconstruct_head_v9.py`、`reconstruct_garment_v9.py`、`transfer_scan_texture.py`、`refine_texture_with_reshoot.py`、`fix_v3_outerwear_and_pack.py`、`import_fullbody_glb.py`<br>服务端：`app.py`、`db.py`、`importer.py`、`recommender.py`、`asset_validation.py`、`validate_asset_package.py`、`server/tools/export_glb_guard.py`<br>Android：`CatalogModels.kt`、`RemotePackageRepository.kt`、`PersistentCatalogStore.kt`、`TryOnScreen.kt`、`LayeredOutfitState.kt` 等 | 已在 `feat/person-002-avatar` 分支（继承自 `8654152`）就位 |
| **2. 已有本地模型** | `pixie_model.tar`、`SMPLX_NEUTRAL_2020.npz`、`utilities.zip`、`mica.tar`、HF 本地缓存 5 模型（SegFormer/DA2/SuperPoint/LightGlue/Sapiens2）、2DGS 编译扩展 | 全部位于 Git 忽略的外部目录，路径已核实 |
| **3. 已验证可运行的能力** | 1) PIXIE 单图推理（CUDA）<br>2) 纯 NumPy SMPL-X A-pose 5 维尺寸拟合（单测通过）<br>3) V9 头部重建（`capture-me-v9` 输出 `100k` 面 2048 贴图 GLB）<br>4) 多视角纹理烘焙/迁移/增量补拍（`reconstruction/tests` **11/11 通过**）<br>5) 服务端 API/导入/校验（`server/tests` **109 项通过，1 skipped**）<br>6) `fullbody-real-03-fixed`（7 件）通过 `export_glb_guard` 与 `validate_asset_package --expected-garments 6` | 均在本机实测或查验了可复现日志与测试通过输出 |
| **4. 仅有设计但未实现的能力** | 1) 标准化 `person-002` 数据采集目录、`measurements.json` 规范与自动质检报告 `capture-report.json`<br>2) 多视角融合（关键点 + 轮廓 + 9 项解剖尺寸 + 点云 + 先验）人体拟合<br>3) 独立解剖截面体测报告 `body-measurement-report.json`<br>4) 多视角参数化面部身份拟合、留出帧重投影误差量化及盲测报告 `face-identity-report.json`<br>5) 无硬编码的头身配准融合与头发独立材质分离<br>6) 六件真实衣物（`fullbody-real-03-fixed` 级别）向新体型的跨姿态/跨拓扑变形适配与 8 组合验收<br>7) 基于 BVH/SDF 的三角面级穿模/自相交检测与 24 视角自动化环绕渲染检验<br>8) Android 端多人物切换与本分支 `PersistentCatalogStore` 分层字段持久化补齐 | 目前仅存在于方案设计或早期局部试验记录中 |
| **5. 需要重新开发的能力** | 1) `reconstruction/person002/` 模块化流水线（12 个脚本与 6 个单元/几何测试套件）<br>2) 模块化可替换接口（`BodyModelAdapter`、`FaceModelAdapter`、`TextureBakerAdapter`）以解耦非商业研究权重与商用替代模型<br>3) 面向 `person-002` 独立版本的 `TryOnScreen` 人物选择与后端隔离校验 | 需在 `feat/person-002-avatar` 上按阶段从零构建或重构 |

---

## 5. 服务端与 Android 端集成兼容性审查

1. **服务端（`server/`）**：
   - `asset_validation.py`、`db.py`、`app.py` 均使用参数化 `person_id`（`[A-Za-z0-9][A-Za-z0-9_-]{0,63}`），天然支持 `person-002` 与 `slot`/`layer`/`covers_slots` 字段，7 件包使用 `--expected-garments 6` 即可通过结构校验。
   - **缺口**：`asset_validation.py` 当前只做基础静态校验，未检查节点世界矩阵变换、未检查 Filament 禁用扩展（需调用 `export_glb_guard.py`）、未做人体与衣物间穿模检查。
2. **Android 端（`android/`，基于当前 `feat/person-002-avatar` 分支代码）**：
   - `CatalogModels.kt` 已完整支持 `slot`、`layer`、`coversSlots` 与 `outfitGarmentIds`。
   - `RemotePackageRepository.kt` 支持按 `personId` 隔离存储（`filesDir/ootd-packages/<personId>/<catalogVersion>/`）、SHA-256 校验、`GlbSanitizer` 净化与 `GlbProbe` 解码门禁、`publishActive` 原子提交。
   - **两处集成前阻塞点**：
     1. `TryOnScreen.kt:216` 硬编码 `overrideRepo.sync(personId = "person-001")`，后续需支持按配置/人物列表切换 `person-002`，同时确保默认不破坏 `person-001`。
     2. 当前分支 `PersistentCatalogStore.kt:94-147` 落盘与回读 `manifest.json` 时尚未保存/恢复 `slot`、`layer`、`covers_slots`（`docs/project-status-20261204.md` 记载 B 侧已在本地 `feat/b-fullbody-polish` 修复，待主干合拢或同步）。

---

## 6. 本轮自动化测试基线实测记录

1. **重建模块测试**：
   ```powershell
   $env:PYTHONPATH = "D:\gsscan\envs\gs\Lib\site-packages;D:\gsscan\vendor\2d-gaussian-splatting;D:\gsscan\vendor\2d-gaussian-splatting\submodules\diff-surfel-rasterization;D:\gsscan\vendor\2d-gaussian-splatting\submodules\simple-knn;D:\gsscan\src\eval"
   & "C:\Users\73246\anaconda3\envs\dl_env\python.exe" -m unittest discover -s reconstruction/tests -v
   ```
   结果：**Ran 11 tests in 31.211s — OK**（`test_layered_outfit_math` 3 项、`test_multiview_baker` 5 项、`test_refine_texture_with_reshoot` 1 项、`test_transfer_scan_texture` 2 项全部通过）。

2. **服务端测试**：
   ```powershell
   & "D:\软创文件\ootd_ai\server\.venv\Scripts\python.exe" -m unittest discover -s server/tests -v
   ```
   结果：**Ran 109 tests in 7.634s — OK (skipped=1)**。

---

## 7. 下一阶段启动条件与待补充资源清单

根据研发规则第 13 节「缺少真人采集数据、模型权重或授权时不得自行伪造数据继续宣称成功」的要求，第一阶段审查已满足条件，**进入 P1–P3 真实重建前需确认或补充以下事项**：

1. **真人采集数据缺失（P1 阻塞项）**：
   - 请补充 `local-data/people/person-002/body/measurements.json`（全毫米真实体测值与两次复测记录）、`body/{front,left_45,left,back,right,right_45}.jpg` + `orbit.mp4`，以及 `face/{front,left_45,right_45,left_profile,right_profile}.jpg` + `orbit.mp4`。
   - 或请明确指示：在正式采集到位前，是否先用 `local-data/capture-me/` 作为**纯工程验证输入**跑通脚本原型（产物严格标记为技术验证，不替代 `person-002` 真实数据验收）。
2. **模型授权策略确认（P0-授权决策）**：
   - 确认第一阶段单人科研/比赛原型是否继续使用本地 `SMPLX_NEUTRAL_2020.npz` + `PIXIE` + `V9 2DGS`（同时设计可替换的 `BodyModelAdapter` / `FaceModelAdapter` 抽象层），后续产品化再替换/购买商用授权。
3. **几何修整工具链状态（Blender 4.2.9 LTS + 纯 Python）**：
   - 本机已安装 **Blender 4.2.9 LTS** 并验证无头 GLB 导入通过，可与纯 Python（`Open3D` + `trimesh` + `xatlas` + `scipy`）流水线协同工作。
4. **当前即可立项推进的工程前置任务（无需真人照片）**：
   - 可在 `feat/person-002-avatar` 分支先构建 `reconstruction/person002/` 骨架及核心工具链（`capture_schema.py`、`analyze_person_capture.py`、`measure_body_mesh.py`、`validate_person002.py` 及对应 `tests/` 合成几何单测），待真人数据就位即可直接质检并启动拟合。

---

## 8. 2026-12-09 P1-2 工程完善与 SMPL-X 实权重集成复核

针对 P1-2 审查指出的缺陷，本轮在 `reconstruction/person002/` 完成了工程加固、真实 SMPL-X 权重集成测试与诚实口径约束：

### 8.1 代码与算法修复清单

1. **去除个人路径硬编码与强化权重许可隔离（`adapters.py`）**：
   - 移除 `adapters.py` 中对本机绝对路径的默认硬编码，统一改由环境变量 `OOTD_SMPLX_NPZ` 或 `--smplx-npz` 显式传入；未配置权重时明确抛出 `FileNotFoundError`，不将受 Max-Planck 非商业科研许可约束的 `SMPLX_NEUTRAL_2020.npz` 提交至仓库。
   - 新增 `has_smplx_weights()` 与 `verify_kintree_table()`：实测解包本地 `SMPLX_NEUTRAL_2020.npz` 发现 `kintree_table[0][0]` 存储为无符号 32 位哨兵值 `4294967295`（`0xFFFFFFFF`），直接 `astype(np.int64)` 会保留正大数而非 `-1`。现已在加载时规范化为 `-1` 并强制校验 55 关节父子拓扑序（`0 <= parent < j`）及 SMPL-X 核心躯干/颈头/肩部父节点映射。
2. **统一测量平面、体重适用边界与全身比例字段（`measure_body_mesh.py`）**：
   - 抽取统一函数 `resolve_anatomical_planes()`，支持 `joints`、`explicit_overrides` 与 `height_ratios` 三种平面来源；`fit_body_person002.py` 将拟合阶段的参照截面高度直接透传给导出后磁盘回读验证，彻底消除两套截面高度不一致问题（实测在 `tech-verify` 目标下，固定平面肩/胸/腰/臀实测误差分别为 `+0.25 mm` / `-0.59 mm` / `+0.69 mm` / `+6.77 mm`，而若改回纯身高比例平面则胸围会出现 `17.63 mm` 漂移）。
   - 新增 `WEIGHT_ESTIMATION_SCOPE` 与 `weight_estimation` 结构化字段（假设均质密度 `1015.0 kg/m³`，仅在身高 `1.40–2.05 m`、估算 BMI `16.0–35.0` 且闭合正体积下处于校准适用范围，附带显式免责说明）及 `body_proportions`（肩高比、腰臀比、腿高比、大腿臀围比）。
3. **正面 + 侧面轮廓联合优化、局部比例约束与 V9 头部串联（`fit_body_person002.py`）**：
   - `_extract_silhouette_aspect_priors()` 新增 `side_wh_ratio` 联合计算；`_fast_parametric_metrics()` 复用了 `resolve_anatomical_planes()` 并按需计算 `inseam_mm` 与 `thigh_circumference_mm`；`least_squares` 残差同时接入正面 `front_wh_ratio`、侧面 `side_wh_ratio`、`inseam_mm` / `thigh_circumference_mm` 与肩高比/腰臀比/臂长比/腿高比生理软约束。
   - CLI 新增 `--scanned-head-dir` 接口直接对接 `graft_v9_head_onto_smplx_body`，输出经 `export_glb_guard.py` 扩展剥离后的 `body-head-grafted.glb` 及 `head-graft-report.json`（含头颈接缝法线点积下界 `neck_seam_normal_min_dot`）。报告新增 `real_person_modeling_complete` 布尔字段：仅当真实体测拟合且头身融合通过时为 `true`，`tech_verify_only` 强制为 `false`。

### 8.2 本轮实测结果

1. **带真实 `SMPLX_NEUTRAL_2020.npz` 全量集成测试（0 skipped）**：
   ```powershell
   $env:PYTHONPATH = "D:\gsscan\envs\gs\Lib\site-packages"
   $env:OOTD_SMPLX_NPZ = "D:\软创文件\3d模型测试\SMPLX_NEUTRAL_2020.npz"
   C:\Users\73246\anaconda3\envs\dl_env\python.exe -m unittest discover -s reconstruction\person002\tests -v
   ```
   结果：**Ran 12 tests in 42.232s — OK（0 failed, 0 skipped）**，覆盖 P0-1 磁盘回读复验、正侧面联合轮廓与长腿/大腿/臂长比例约束、`verify_kintree_table`、`resolve_anatomical_planes`、`body-fit.glb` 零禁用 KHR 扩展及 `--scanned-head-dir` 缺件显式报错。
2. **无权重 CI/隔离环境测试（验证无硬编码回退）**：
   ```powershell
   $env:OOTD_SMPLX_NPZ = ""
   C:\Users\73246\anaconda3\envs\dl_env\python.exe -m unittest discover -s reconstruction\person002\tests -v
   ```
   结果：**Ran 12 tests in 0.131s — OK (skipped=4)**，8 项纯单测（含未配置权重显式报错、kintree 非法拓扑拒绝、统一截面与体重适用域判定）全过，4 项依赖 `.npz` 的用例在缺少配置时干净跳过。
3. **`--tech-verify-preset` 实跑度量（`outputs\person002-verify\body-measurement-report.json`）**：
   - `mode = "tech_verify_only"`，`is_real_person_acceptance = false`，`real_person_modeling_complete = false`，`p0_1_passed = true`；
   - 磁盘回读测量（`plane_source = "explicit_overrides"`）：身高 `1750.0 mm`（目标 `1750.0`）、肩宽 `435.25 mm`（目标 `435.0`）、胸围 `939.41 mm`（目标 `940.0`）、腰围 `780.69 mm`（目标 `780.0`）、臀围 `956.77 mm`（目标 `950.0`）、颈围 `361.13 mm`（目标 `370.0`）、内侧腿长 `830.0 mm`、大腿围 `512.08 mm`、估算体重 `64.73 kg`（估算 BMI `21.13`，`in_calibration_scope = true`）。

### 8.3 诚实边界与未完成声明

> **明确结论**：**`person-002` 真人模特建模尚未完成，当前仅完成工程流水线加固与真实 SMPL-X 权重的 `tech_verify_only` 闭环验证。**
> - 仓库中及本地外部测试目录均**缺少 `person-002` 真人实测 `body/measurements.json`、全身 6 视角清晰采集与 V9 真人头部视频重建目录**；
> - 缺失真人采集与真实体测前，**严禁将 `tech-verify` 输出、`stand-in` 测试资产或单元测试全过包装为“第二真实模特已建模完成”**，亦未在真实 `person-002` 体型上完成 6 件衣物的真人体形重拟合与真机外观验收。
