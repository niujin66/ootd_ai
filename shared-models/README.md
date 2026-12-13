# OOTD AI 共享 2DGS 模型、扫描源件与训练权重仓库（Git LFS）

本目录通过 **Git LFS** 向团队全员共享 **`fullbody-2dgs-v5-final` 终版资产包**（保留 `fullbody-2dgs-v4` 历史回退包不覆盖）、真实 2DGS 头部/上半身扫描源模型、以及连帽卫衣 2DGS 训练权重（点云高斯权重 `.ply` 与精调相机位姿 `refined_poses.json`），供 **A / B / C 岗与队长**协同维护与跨端同步。

---

## 一、目录结构与清单（保留 v4 回退包并新增 v5-final 定稿包）

| 子目录 | 内容与用途 |
| :--- | :--- |
| `fullbody-2dgs-v5-final/` | **当前主推 v5 定稿资产包（7 件 GLB + `manifest.json`）**：以 4K 近景环绕水密人头嫁接版 `person-001.glb` 为唯一参考人体，统一坐标/姿态/尺寸基准并精选 6 件视觉验收通过的衣物 |
| `fullbody-2dgs-v4/` | 保留的历史回退包（7 件标准 GLB + `manifest.json`，完整保留不覆盖） |
| `2dgs-scans/capture-me-upperbody-v9/` | 上半身 14 万面 2DGS 重建源模型（`upperbody-textured.glb`、`albedo_2048.png`、`normal_2048.png` 及 SfM/训练统计），供头像高精重制与 2DGS 短袖对齐优化 |
| `2dgs-scans/capture-me-v9-head/` | 独立头部 2DGS 扫描源模型（`head-textured.glb`、`albedo_2048.png`、`normal_2048.png` 等），供局部高清重烘、发际线与耳廓优化参考 |
| `2dgs-checkpoints/garment-hoodie-v2/` | 穿着态连帽卫衣 2DGS 10,000 步训练权重（`point_cloud_iter10000.ply`、`refined_poses.json`、`train_stats.json`、`mesh_stats.json`、`sfm_report.json`） |
| `2dgs-checkpoints/garment-hanger-v1/` | 静态衣架连帽卫衣 2DGS 10,000 步训练权重（`point_cloud_iter10000.ply`、`refined_poses.json`、`train_stats.json`、`mesh_stats.json`、`sfm_report.json`） |
| `SHA256SUMS.txt` | 全量资产与权重文件的 SHA-256 完整性校验清单（含 `v4` 30 项与 `v5-final` 8 项） |

---

## 二、队友拉取与一键启用步骤

### 1. 拉取 Git LFS 真实模型与权重

```bash
git pull origin main
git lfs install
git lfs pull
```

> 校验完整性（PowerShell）：
> ```powershell
> Set-Location 'shared-models'
> Get-Content SHA256SUMS.txt | ForEach-Object {
>     $expected, $rel = $_ -split '\s{2}', 2
>     $actual = (Get-FileHash $rel -Algorithm SHA256).Hash.ToLowerInvariant()
>     if ($actual -ne $expected) { throw "SHA256 mismatch: $rel" }
> }
> Write-Host 'ALL 38 FILES SHA256 OK'
> ```

### 2. 同步到服务端发布目录与 Android 本地演示资产

```powershell
# 1) 同步为本地 outputs/fullbody-2dgs-v5-final 并导入后端 SQLite + server-assets
New-Item -ItemType Directory -Force -Path 'outputs\fullbody-2dgs-v5-final' | Out-Null
Copy-Item 'shared-models\fullbody-2dgs-v5-final\*' 'outputs\fullbody-2dgs-v5-final\' -Force

Set-Location 'server'
.\.venv\Scripts\python.exe -u validate_asset_package.py '..\outputs\fullbody-2dgs-v5-final' --expected-garments 6
.\.venv\Scripts\python.exe -u import_package.py '..\outputs\fullbody-2dgs-v5-final' --expected-garments 6

# 2) 同步到 Android 本地离线演示目录（已 gitignore）
Set-Location '..'
New-Item -ItemType Directory -Force -Path 'android\app\src\main\assets\local-demo' | Out-Null
Copy-Item 'shared-models\fullbody-2dgs-v5-final\*' 'android\app\src\main\assets\local-demo\' -Force
```

```bash
# macOS / Linux 等效命令（默认同步当前主推 v5-final，不覆盖 v4 回退包）
mkdir -p outputs/fullbody-2dgs-v5-final android/app/src/main/assets/local-demo
cp shared-models/fullbody-2dgs-v5-final/* outputs/fullbody-2dgs-v5-final/
cp shared-models/fullbody-2dgs-v5-final/* android/app/src/main/assets/local-demo/
(cd server && python -u import_package.py ../outputs/fullbody-2dgs-v5-final --expected-garments 6)
```

---

## 三、第三方大模型开源预训练权重

SegFormer、Depth-Anything-V2、SuperPoint/LightGlue 与 PIXIE/SMPL-X 等第三方开源权重总体积超过 `3.2 GB`，未直接放入 Git 仓库；请运行配套脚本自检本地缓存或一键拉取：

```powershell
python -u reconstruction/download_pretrained_weights.py --dry-run
python -u reconstruction/download_pretrained_weights.py
```
