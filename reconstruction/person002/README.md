# person-002 模块化研发流水线

本目录承载 `person-002` 个性化写实数字人独立流水线代码，与 `person-001` 资产及脚本完全隔离。

## 目录结构（阶段一/二已实现）

- `capture_schema.py`：`measurements.json` 规范校验、多视角采集目录发现与统一坐标系校验（米制、Y-up、+Z 朝前、脚底原点）。
- `analyze_person_capture.py`：照片清晰度/曝光/人体完整度/人脸检测与视频模糊帧率分析，生成 `capture-report.json`。
- `adapters.py`：`BodyModelAdapter`、`FaceModelAdapter` 抽象基类及 `SmplxBodyAdapter` 纯 NumPy 前向 LBS 实现（便于未来替换非商业许可模型）。
- `measure_body_mesh.py`：基于真实水平解剖截面的网格尺寸自动测量（身高、肩宽、胸/腰/臀/颈/大腿围、臂长、内侧腿长）与 P0-1 容差验收。
- `fit_body_person002.py`：两阶段身体拟合（先全局尺度 + `betas` 优化，再限幅平滑局部解剖微调），导出经 `export_glb_guard.py` 净化与磁盘回读核验的 `body-fit.glb`、`body-measurement-report.json`、`body-fit-params.json` 与 `body-fit-4views.png`。
- `tests/`：单元测试（`test_capture_schema.py`、`test_body_measurements.py`、`test_coordinate_system.py`）。

## 运行环境（Windows PowerShell 5.1）

```powershell
$env:PYTHONPATH = "D:\软创文件\ootd_ai\reconstruction;D:\gsscan\envs\gs\Lib\site-packages;D:\gsscan\vendor\2d-gaussian-splatting;D:\gsscan\vendor\2d-gaussian-splatting\submodules\diff-surfel-rasterization;D:\gsscan\vendor\2d-gaussian-splatting\submodules\simple-knn;D:\gsscan\src\eval"
$py = "C:\Users\73246\anaconda3\envs\dl_env\python.exe"
```

## 常用命令

1. 采集质量检查：
```powershell
& $py .\reconstruction\person002\analyze_person_capture.py `
  --capture-dir .\local-data\people\person-002 `
  --output .\outputs\person-002\run-001\capture-report.json
```

2. 真实体测身体拟合（需先填写 `measurements.json`）：
```powershell
& $py .\reconstruction\person002\fit_body_person002.py `
  --measurements .\local-data\people\person-002\body\measurements.json `
  --views-dir .\local-data\people\person-002 `
  --output-dir .\outputs\person-002\run-001\body
```

3. 独立网格截面测量：
```powershell
& $py .\reconstruction\person002\measure_body_mesh.py `
  --mesh .\outputs\person-002\run-001\body\body-fit.glb `
  --measurements .\local-data\people\person-002\body\measurements.json `
  --output .\outputs\person-002\run-001\body\body-measurement-report.json
```

4. 运行单元测试：
```powershell
& $py -m unittest discover -s reconstruction\person002\tests -v
```

## 模型许可说明

- 当前 `SmplxBodyAdapter` 使用本地 `SMPLX_NEUTRAL_2020.npz`（受 Max Planck Institute 非商业科研许可约束），仅用于科研与非商业演示原型；商业产品部署前请通过 `BodyModelAdapter` 替换为商业授权或开源合规人体基模。
