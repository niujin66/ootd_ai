# 人物工具与本地预览

本目录包含项目编写的模型调用、网格导出、外观投影及联调工具。运行模型需要本地已配置的 PIXIE 源码、权重和 SMPL-X 数据。Android 队员可直接使用队长交付的内部 GLB 包。

## 工具对应关系

| 文件 | 输入 | 产物 |
| --- | --- | --- |
| reconstruct_head_v9.py | 360° 人像视频或抽帧目录 | 零硬编码前景 SfM + 头部 6-DoF 2DGS + 2048 UV/法线贴图 GLB 与 8 视角预览 |
| reconstruct_garment_v9.py | 360° 衣物视频或抽帧目录 | SegFormer 严格衣物掩码 + 两级 SuperPoint/LightGlue SfM + 2DGS + 逆光拉回/2048 UV GLB（自动走 `export_glb_guard.py`）与 8 视角预览 |
| head_body_harmonization.py | 独立/融合头身资产与纹理 | 通用语义掩码、CIELAB 频分肤色对齐、局部接缝焊接与头发细节增强（`harmonization/`） |
| pack_v5_final.py | V5 协调定版人模 + 精选 6 衣 | 统一坐标系、SHA-256 与 `content_digest` 并导出 `shared-models/fullbody-2dgs-v5-final/` |
| garment_pipeline_core.py | 点云/程序化衣物与人体网格 | 共享 PLY EOF 校验、UV 拆点焊接、分槽位区域拟合、有符号 SDF 与最近同向射线贴合 |
| run_pixie_mesh.py | 单张全身照片 | 原姿势和 T 姿势 GLB/OBJ、运行记录 |
| tune_shape_pixie.py | 全身照片、身高、扫描参数 | 同尺度截面测量及体型候选 |
| export_person_asset.py | 人物 GLB、可选身高 | 脚底归零的 GLB 和变换记录 |
| project_face_color.py | 固定人物、正面近照 | 顶点着色 GLB、近景对照；顶点与三角面保持一致 |
| build_person_look.py | 已着色人物 GLB | 外观候选 GLB（身体改色 + 近似头发层）、参数与回读检查记录 |
| build_tryon_fixture.py | 固定 T 姿势人物 | 两件合成测试短袖及 manifest |
| preview_person_asset.py | 一或两件人物资产 | 同尺度正侧背面图片 |
| preview_tryon.py | 完整资产包 | 可旋转和换衣的 Tk 窗口，或三视图图片 |

## 已有模型环境

在仓库根目录打开 PowerShell，将下面两个路径替换为自己已有的模型环境与授权依赖目录。

```powershell
$modelPython = 'C:\your-model-env\Scripts\python.exe'
$env:OOTD_PIXIE_ROOT = 'C:\your-licensed-model-directory'
```

模型目录应含 `pixie-5c8879b/pixielib/`、`pixie_model.tar`、`SMPLX_NEUTRAL_2020.npz` 和 `utilities.zip`。队长当前源码基于 PIXIE `5c8879b`，另有本地依赖兼容修改。新机器需先核对官方许可及安装说明，完成模型环境验证后再执行推理。

已验证模型环境使用 Python 3.12、PyTorch 2.8.0+cu129、torchvision 0.23.0、NumPy 2.2.6、SciPy 1.15.3、trimesh 4.7.4、OpenCV headless 4.11.0.86、Pillow、kornia、yacs。Tk 窗口还需要本机 Tcl/Tk 运行库。模型环境与后端环境独立。

### 生成与校准

```powershell
& $modelPython .\reconstruction\run_pixie_mesh.py --image .\local-data\people\person-001\front.jpg --output .\outputs\person-trial
# 将 height-m 替换为本人提供的米制身高
& $modelPython .\reconstruction\export_person_asset.py --input .\outputs\person-trial\person-tpose.glb --output-dir .\outputs\person-aligned --height-m 1.70
```

有裁剪需求时，`--bbox L T R B` 使用 EXIF 转正后的照片坐标。记录实际输入、参数和结果，输出目录每次采用新名称。

### 体型与外观试验

```powershell
& $modelPython .\reconstruction\tune_shape_pixie.py --pixie-dir $env:OOTD_PIXIE_ROOT --image .\local-data\people\person-001\front.jpg --height-m 1.70 --output-dir .\outputs\shape-trial
& $modelPython .\reconstruction\project_face_color.py --pixie-dir $env:OOTD_PIXIE_ROOT --person .\outputs\person-aligned\person-001.glb --image .\local-data\people\person-001\face.jpg --output-dir .\outputs\face-trial
```

体型脚本默认以基线腰部截面缩窄 8% 作为试验目标，使用同一身高比较候选。该数值用于试验筛选，本人确认后才作为衣物适配基准。面部脚本将近照颜色投影到网格，侧后部使用近似肤色，头发几何需继续制作。

外观候选脚本 `build_person_look.py` 在已确认体型上只改颜色并追加一层独立头发网格：头部顶点色保持原样，颈部以下改为由面部前方顶点推导的肤色，大腿段用颜色近似固定下装（不新增几何）；头发是冠顶与后脑外推的人工近似外壳，没有照片参照。脚本导出后重新读入 GLB，逐项核对身体几何未变、头部顶点色未变、头发前缘与下缘不越界，任一项不符即报错。本机 2026-11-10 生成过一版候选：身体改色 5,114 顶点、短裤段 565 顶点、头部 4,796 顶点未变，头发 2,531 顶点 / 4,625 三角面。该版头发观感未达写实要求，只作对照，不作为交付外观。

```powershell
& $modelPython .\reconstruction\build_person_look.py --person .\outputs\person-aligned\person-001.glb --output-dir .\outputs\person-look-02 --pixie-dir $env:OOTD_PIXIE_ROOT
```

`--output-dir` 必须是不存在的新目录，脚本不会覆盖已有实验结果。

### V9 本地 AI 辅助头部与衣物重建

本机安装 PyTorch CUDA、`transformers`、`pycolmap`、`open3d`、`xatlas`、`trimesh` 与 `2D Gaussian Splatting` 后，可使用零硬编码通用脚本一键运行头部或衣物三维重建（产出默认写入隔离输出目录，避免个人数据入库）：

```powershell
# 头部 V9 全流程（视频或抽帧目录）
python .\reconstruction\reconstruct_head_v9.py --video .\local-data\head\orbit.mp4 --output-dir .\outputs\head-v9

# 衣物 V9 全流程（可选 --garment-part upper|dress|lower|all；默认 --no-da2 与关闭刚体位姿微调）
python .\reconstruction\reconstruct_garment_v9.py --images-dir .\local-data\garment\orbit-images --output-dir .\outputs\garment-v9 --garment-part upper
```

### 包和预览

取得内部包后可直接预览。使用 Tk 正常的本机 Python，并安装 numpy、trimesh、Pillow、opencv-python-headless；无需加载模型权重。

```powershell
$package = '.\outputs\handoff\person-001\fixture-face-01'
& $modelPython .\reconstruction\preview_tryon.py $package
& $modelPython .\reconstruction\preview_tryon.py $package --output .\outputs\tryon-preview.png
```

如需从已对齐人物生成合成测试衣物：

```powershell
& $modelPython .\reconstruction\build_tryon_fixture.py --person .\outputs\person-aligned\person-001.glb --output-dir .\outputs\test-package --catalog-version fixture-new
```

当前包的三件资产共同采用米制、Y 向上、正面 +Z、脚底中心原点和固定 T 姿势。人物体型或衣物改变后生成新的目录版本。测试短袖由人体外扩裁切得到，真实衣物需另按照片和尺寸制作。

## 记录与来源

源码可公开，个人照片、模型结果、测量参数与调试叠图存于已忽略的目录。第三方依赖由使用者按官方条件获取。

- [PIXIE 源码与许可](https://github.com/yfeng95/PIXIE)
- [SMPL-X 官方获取入口](https://smpl-x.is.tue.mpg.de/)
- [后端资产校验及导入](../server/README.md)

## 2026-12-09 工程重构与质量门禁更新

1. **终版合包脚本（[`pack_v5_final.py`](pack_v5_final.py)）**：
   - 统一参考 `person-001` 4K 水密人物，将精选 6 件衣物及完整来源标签、SHA-256、`content_digest` 打包导出至 [`shared-models/fullbody-2dgs-v5-final`](../shared-models/fullbody-2dgs-v5-final)（不覆盖 `fullbody-2dgs-v4`）。
2. **衣物点云与程序化管线加固（PR #66 修复）**：
   - 提取共享几何核 [`garment_pipeline_core.py`](garment_pipeline_core.py)，修复 [`reconstruct_from_pointcloud.py`](reconstruct_from_pointcloud.py)、[`build_procedural_garment.py`](build_procedural_garment.py)、[`fit_scanned_garment.py`](fit_scanned_garment.py)、[`conform_to_body.py`](conform_to_body.py) 中的 PLY EOF 拦截、个人路径移除、UV 拆点焊接、分槽位区域拟合、有符号法线外推与最近同向射线限制；明确区分 2DGS 点云重建衣物与程序化模板兜底衣物。
   - `reconstruction/tests`：**Ran 43 tests — OK (skipped=1 [Blender headless not installed on host])**。
3. **拓扑与头扫/融合对比门禁（[`mesh_weld.py`](mesh_weld.py)、[`check_package_seams.py`](check_package_seams.py)）**：
   - `seam_report` 补充 `nonmanifold_edges`、`welded_boundary_loops`、`degenerate_faces`、`isolated_vertices`、`is_watertight`，修复无阈值诊断模式的 CLI 退出码；
   - `check_package_seams.py` 集成有符号穿模检测与 `--head-scan <glb>` 参数并排对比原始头扫与融合模型。
4. **`person-002` 模块更新（[`person002/`](person002/README.md)）**：
   - 移除个人路径硬编码，强制从 `OOTD_SMPLX_NPZ` / `--smplx-npz` 读取；
   - 新增 `verify_kintree_table`（将真实 `SMPLX_NEUTRAL_2020.npz` 的无符号根哨兵 `uint32(4294967295)` 规范化为 `-1` 并校验父子拓扑序）、`resolve_anatomical_planes`（统一拟合与回读平面）、正面+侧面 `side_wh_ratio` 联合优化、身体比例软约束、`WEIGHT_ESTIMATION_SCOPE` 及 `--scanned-head-dir` 头身嫁接串联；
   - 携带真实 `SMPLX_NEUTRAL_2020.npz` 运行 `person002/tests` **12/12 通过（0 skipped）**；未配置权重时纯单测 **8 passed, 4 skipped**；当前仅完成 `tech_verify_only` 工程闭环，因缺真人采集与体测尚未交付真实第二模特（详见 [`docs/person-002-audit.md`](../docs/person-002-audit.md)）。

## 2026-12-13 Ubuntu CI 全绿与环境口径说明

- **GitHub Actions `Reconstruction CPU Unit & Geometry Tests` 已修复全绿**：随 `feat/ci-open3d-runtime`（`f371ca2`、`afe574a`）合并入 `main`，在 Ubuntu Runner 补充安装系统运行库 `libegl1 libgl1` 与 Python 依赖 `xatlas`，彻底解决 `ImportError: libEGL.so.1` 与缺失 UV 重展开库问题，GitHub Actions Run #18（`48809092175`）达成 **5/5 Job 全部 `success`**。
- **跨环境运行口径**：Ubuntu CI Runner 与纯 ASCII 临时目录复验（`person002/tests` 在无权重模式下 `8 passed, 4 skipped`，`reconstruction/tests` 4 个 CPU 模块 31 项除缺 Blender 跳过 1 项外其余全部通过）均无错误；Windows 下部分第三方 venv 若 `TEMP` 目录权限受限导致 `tempfile` 异常，应切换至纯 ASCII 权限正常环境或以 GitHub Actions Linux CI 结果为准。
