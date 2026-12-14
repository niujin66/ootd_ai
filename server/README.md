# 后端运行与联调

在仓库根目录打开 PowerShell。后端提供目录、GLB 下载、整包导入和推荐接口。代码默认使用模拟推荐。

## 建环境与测试

已有 `server/.venv` 时直接使用；首次在已安装的 Python 3.12 下执行：

```powershell
python -m venv server/.venv
& .\server\.venv\Scripts\python.exe -m pip install -r server/requirements.txt
& .\server\.venv\Scripts\python.exe -m unittest discover -s server/tests -p 'test_*.py'
```

2026-11-09 队长本机执行 73 项，72 项通过、1 项因符号链接权限跳过。测试生成合成几何输入，C 记录自己机器的实际结果。本机依赖记录为 FastAPI 0.162.2、Uvicorn 0.54.0、httpx 0.28.1、trimesh 5.2.0、NumPy 2.5.4；其他版本组合需复测。

## 校验和导入内部包

先取得队长通过内部流程交接的完整包，按以下路径放置。当前演示人物版本为 `fixture-face-01`。

```powershell
$package = '.\outputs\handoff\person-001\fixture-face-01'
$python = '.\server\.venv\Scripts\python.exe'
& $python .\server\validate_asset_package.py $package --report .\outputs\asset-report.json
& $python .\server\import_package.py $package
```

命令退出码 0 表示成功，1 表示校验或版本冲突，2 表示用法错误。清单必填字段、ID 唯一、GLB 可读性、路径边界、大小及 SHA-256 会被检查。报告另列本人相似度和衣物贴合等人工检查。

整包导入先复制资产再在 SQLite 发布。相同版本和相同内容可以重复导入；相同版本不同内容需更换版本号。默认数据库为 `outputs/ootd.db`，存储为 `outputs/server-assets/`，可用 `OOTD_DB_PATH`、`OOTD_ASSETS_ROOT` 指定其他本地目录。

发布前校验副本 SHA-256，并通过写事务串行处理同版本导入。复制失败时只清理本次临时目录，已有未登记目录会报告冲突。人物、姿势、版本和资产 ID 使用 1–64 位字母、数字、短横线或下划线，并以字母或数字开头。

## 启动与请求

局域网使用前在本机设置访问令牌。下面的示例值需由团队在本地替换。

```powershell
$env:OOTD_AUTH_TOKEN = 'replace-with-your-team-token'
$env:OOTD_AI_MODE = 'mock'
& .\server\.venv\Scripts\python.exe -m uvicorn app:app --app-dir server --host 0.0.0.0 --port 8000
```

在另一个终端执行以下请求。手机与电脑连接同一局域网，手机配置的地址使用电脑局域网 IP，令牌与服务端一致。

```powershell
$base = 'http://127.0.0.1:8000'
$headers = @{Authorization = 'Bearer replace-with-your-team-token'}
Invoke-RestMethod "$base/v1/health"
$catalog = Invoke-RestMethod "$base/v1/catalog?person_id=person-001" -Headers $headers
$catalog
$body = @{
    request_id = 'request-001'
    person_id = 'person-001'
    catalog_version = $catalog.catalog_version
    scene = '下午上课'
    preference = '优先浅色'
} | ConvertTo-Json
Invoke-RestMethod "$base/v1/recommendations" -Method Post -Headers $headers -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))
```

`GET /v1/health` 是公开健康检查。设置令牌后，目录、文件和推荐接口需要 Bearer 令牌。未设置令牌时服务以本地开发模式运行。

## Android 要用的字段

| 接口 | 返回或用途 |
| --- | --- |
| GET /v1/catalog?person_id=... | person_id、catalog_version、pose_id、assets |
| GET /v1/assets/{person_id}/{catalog_version}/{asset_id} | 已发布 GLB 文件 |
| POST /v1/recommendations | 回显 request_id/person_id/catalog_version，返回 status/garment_id/reason/mode |
| POST /v1/capture/guide | 输入采集质检指标，返回确定性缺口诊断（`diagnosis`）与按优先级排序的补拍步骤（`guide`）及 `mode` |

每项目录资产有 `asset_id`、`asset_type`、`display_name`、`tags`、`available`、`asset_url`、`size_bytes`、`sha256`。`asset_url` 是相对于服务地址的路径。人物条目也需要下载；available 用来筛选可推荐衣物。

mock 选择按偏好中的浅/白/亮、深/黑/暗、红/粉匹配已有标签。无指定偏好选第一件可用衣物，指定颜色没有候选时返回 `status=no_match`、`garment_id=null`。手机显示模拟模式，并使用返回 ID 调用同一个换衣入口。

常见状态码包括 401 未授权、404 人物/版本/资产不存在、409 已发布旧版本的推荐请求过期、422 字段错误、502 模型输出不合格、503 模型未配置/超时/限流。错误体为 `{"error":{"code":"...","message":"...","request_id":"..."}}`。

## 真实 AI 接入状态

适配器支持兼容 `/chat/completions` 的服务，推荐接口只传衣物 ID、标签、场合和偏好；补拍指导接口只传确定性程序算出的客观质检 JSON，不上传个人照片。结构、未知 ID、禁用衣物及 `invalid_retake` 不可复用约束均由服务端独立校验。2026-11-22 已在本机完成 `deepseek-flash` 的服务端推荐（`Q04-ai`）与采集补拍指导（`POST /v1/capture/guide`）实测，详见 `docs/acceptance-record.md`。

实际接入时由队长核实服务商文档并在本机配置：

| 环境变量 | 用途 |
| --- | --- |
| OOTD_AI_MODE | ai 启用模型，mock 用于联调 |
| OOTD_AI_BASE_URL | 服务商基础地址 |
| OOTD_AI_API_KEY | 服务端凭据 |
| OOTD_AI_MODEL | 服务商支持的模型名 |
| OOTD_AI_TIMEOUT_SECONDS | 推荐调用超时（默认 12 秒） |
| OOTD_CAPTURE_GUIDE_TIMEOUT_SECONDS | 补拍指导调用超时（默认 25 秒） |
| OOTD_AI_MAX_CALLS_PER_DAY | 每日调用次数上限 |
| OOTD_AI_MAX_CALLS_PER_MINUTE | 分钟级次数上限 |
| OOTD_CALL_LOG | 本地调用记录路径 |

成功调用且结果通过校验才返回 `mode=ai`。费用、供应商用量、响应耗时和推荐效果在真实验证时记录。

### 采集质检与补拍指导演示脚本

```powershell
# 1) 使用预置样例直接演示 /v1/capture/guide（默认 mock，设环境变量可切 ai）
& .\server\.venv\Scripts\python.exe server/tools/demo_capture_guide.py

# 2) 从真实帧目录/视频或 COLMAP sparse/0 自动提取指标并调用补拍指导
& .\server\.venv\Scripts\python.exe server/tools/analyze_capture.py `
    --input <frames_dir_or_video> --target-type garment --call-guide
```

## 2026-12-09 工程加固更新

1. **多模特目录与元数据接口增强（`GET /v1/persons`、`GET /v1/catalog`）**：
   - 响应中补充人物 `display_name`、`body_measurements`（透传 `manifest.json` 身高/体重/三围，消除前端硬编码）及 `person_source` / 逐资产 `source` 溯源字段。
2. **异步重建任务链路加固（`server/reconstruct_jobs.py`）**：
   - `bottom` 槽位明确拒绝返回 HTTP `422`，防止将下装错误拟合为上衣；
   - `head` 嫁接严格校验目标 `person_id` 已发布身体资产，禁止回退 `person-001`；
   - 新增状态 `queued` / `running` / `succeeded` / `failed` / `cancelled` 与 `publishing` 原子互斥锁（发布期取消返回 `409 Conflict`）；
   - 取消时通过 Windows JobObject + `taskkill /T /F`（或 POSIX 进程组）终止完整子进程树，任务终态清理工作目录并对原始上传视频强制过期清理（默认 TTL `3600 s`，可通过 `OOTD_RAW_VIDEO_TTL_SECONDS` 配置）；
   - 流式读取上传体限制大小（超限返回 `413`），所有 Python/2DGS/缓存路径均由 `OOTD_*` 环境变量配置，缺失 GPU 环境提前报 `503`。
3. **AI 推荐护栏与 54+20 批量评测（`recommender.py`、`tools/eval_ai_benchmark.py`）**：
   - 优化 `build_prompt` 5 条硬规则与 `enforce_deterministic_constraints` 确定性护栏（拦截 `no_match` 非空套装、同槽重复与层序倒置，纠偏深色/藏青同义词误判）。
   - 支持 `--package-dir` 直接在真实资产包上执行 54 条推荐 + 20 条采集引导评测：
     ```powershell
     & .\server\.venv\Scripts\python.exe .\server\tools\eval_ai_benchmark.py --package-dir .\shared-models\fullbody-2dgs-v5-final
     ```
4. **增强资产质量门禁（`asset_validation.py`）**：
   - 新增焊后 `nonmanifold_edges`、`welded_boundary_loops`、`is_watertight`、UV 有效性、GLB 禁用扩展与材质检查、共线法线体表有符号穿模率（`fit_clearance`）及 `inspect_head_and_fused_pair`；输出明确区分 `automated_gate_passed` 与 `manual_visual_acceptance_required`。
5. **最新测试基线**：`.\server\.venv\Scripts\python.exe -m unittest discover -s server/tests -v` -> **Ran 144 tests — OK (skipped=1 [Windows symlink])**。

## 2026-12-13 主干合并后回归与 CI 更新

- **主干实测复跑**：合入 Android 前端改版与 CI Open3D 修复后，在 `main` 上执行：
  - `.\server\.venv\Scripts\python.exe -m compileall -q server reconstruction` -> 退出码 `0`；
  - `.\server\.venv\Scripts\python.exe -m unittest discover -s server/tests -p "test_*.py"` -> **`Ran 144 tests in 21.429s — OK (skipped=1)`**（Windows 符号链接权限跳过 1 项）；
  - `.\server\.venv\Scripts\python.exe server/tools/eval_ai_benchmark.py --package-dir shared-models/fullbody-2dgs-v5-final`（`OOTD_AI_MODE=mock`）-> 推荐 **`54/54 (100.0%)`**（P50 `5.24 ms` / P95 `6.61 ms` / Max `18.66 ms`）、采集引导 **`20/20 (100.0%)`**（P50 `4.48 ms` / P95 `6.03 ms` / Max `6.26 ms`），条件违反率 `0.0%`。
- **GitHub Actions CI 状态**：`Server Unit Tests & AI Eval Smoke` 持续绿色通过；完整 5/5 Job 已随 `feat/ci-open3d-runtime` 合并实现全绿（Run #18 `48809092175`）。
- **线上真实模型评测入口**：待共享测试后端启用真实模型凭据与 `OOTD_AI_MODE=ai` 后，按上述命令传入 `--server-url` 与 `--token` 输出 `docs/ai-eval-v5-final-live.md` 即可，严禁将 `mock` 冒烟结果写成线上实测。
