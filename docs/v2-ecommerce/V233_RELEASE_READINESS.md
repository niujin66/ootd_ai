# 衣序 OOTD AI V2.3.3 发布就绪评估与生产部署指南

> 评估基线：`C:\ootd_v233_recovery`（分支 `integration/v2.3.3-main-recovery`，基于 `origin/main @ bbf76b2`）
> 当前状态：**本地主线回归修复与主要验收已完成，待 Codex 审查；未推送远端、未创建/合并/关闭任何 GitHub PR、未部署生产**

## 一、发布就绪门禁汇总

| 检查项 | 状态 | 关键证据 |
|---|---|---|
| 原始 8-SKU 资产零改动 | **PASS** | `ORIG_8SKU_UNCHANGED=True`，`validate_asset_package.py --integrity-gate` 0 errors |
| Git LFS 资产预检 | **PASS** | `check_glb_lfs_assets.py` → `[GLB-PREFLIGHT-OK] checked=19 errors=0` |
| 候选资产精确回退 + 死字节保留 | **PASS** | `outer-002.glb` (`392d2e63...`)、`top-003.glb` (`5127a007...`)；`bottom-003.glb` (`979d3e53...`, `unused_bv=0`)；`export_glb_guard` 4/4 clean；纯标准库门禁 `STDLIB_ASSET_GATE_OK 4` |
| 裤腿尖刺修复 + 上装严格隔离 | **PASS（待真机复核）** | 四象限复现 Case 07 `1.88% (none)` / 8mm 外扩 `3.15% (warning)`；`preset-l + bottom-001` 尖刺 `7.58–9.03 mm`、翻转面 `185–533`、接缝 `0.000 mm` |
| Server 全量单元测试 | **PASS（附 1 跳过）** | `233` 例：`232` PASS / `0` FAIL / `1` skipped（`test_symlink_escape_rejected`） |
| AI Mock 冒烟测试 | **PASS** | `recommendations` `54/54`（P50 `5.86 ms`），`capture/guide` `20/20`（P50 `5.81 ms`）；未调付费 API |
| 12 组严格 HTTP 双跑 | **PASS** | 原版 `12/12 MATCH`、候选包 `12/12 MATCH`（`401/401/200`, `0` 差异） |
| 96/24 几何矩阵与 Case 11/12 面部遮挡 | **PASS** | 候选 96 均值 `1.07%`、24 推荐均值 `0.63%`（`0 low`）；Case 11/12 面部遮挡均 `0.0% PASS` |
| 288 叠穿与 8 视角离线光栅 | **PASS** | Geom-Only 288/288 完成（原版 `105/97/86`，候选 `110/89/89`，Case 07 `none 1.88%`）；`19` 组（18 组 `warning→none` + Case 07）`152` 视角光栅 `max_worst_inner_saer = 0.0002`（`0.02%`），`PAIR_288_EXIT=0` |
| Web `tsc` + `vite build` + WebGL 验收 | **PASS** | `WEB_TSC=0`, `WEB_BUILD=0` (`893 ms`)；18 张稳定截图复核通过，控制台零 JS Error |
| Android Debug 构建与 JVM 单测 | **PASS（附 10 跳过）** | `BUILD SUCCESSFUL in 1m 1s`；`141` 例：`131` PASS / `0` FAIL / `10` SKIP |
| Android 真机验收（含 `25098PN5AC`） | **BLOCKED** | `adb devices -l` 为空，详见 [`V233_ANDROID_DEVICE_CHECKLIST.md`](V233_ANDROID_DEVICE_CHECKLIST.md) |
| Reconstruction CPU 单测（全 14 模块） | **部分执行** | `server\.venv` 可运行 6 模块 `32` 例（`31` PASS / `0` FAIL / `1` skipped）；另 8 模块缺 `PIL` **未执行** |
| `.github/workflows/ci.yml` YAML 语法校验 | **未执行** | 本地 `server\.venv` 与 `dl_env` 均未安装 `pyyaml`，已做结构核查与 Python 片段实跑 |
| `feat/v2-auth-privacy-system` | **未合入** | 只读审查发现安全阻塞项，需修后拆 PR |

## 二、生产环境 SPA `/share/:id` 路由回退配置（必配）

> PR #86 在 `web/vite.config.ts` 中的 `/share/:id` 重写规则**仅对 Vite 开发/预览服务器生效**；`server/app.py` **不托管前端静态文件**。生产部署必须由反向代理（Nginx / Caddy）配置 SPA 回退，并确保**绝不拦截 `/v1/*` API 路由**。

### 2.1 Nginx 参考配置
```nginx
server {
    listen 443 ssl http2;
    server_name ootd.example.com;

    root /var/www/ootd-web/dist;
    index index.html;

    location /v1/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        client_max_body_size 512m;
    }

    location /assets/ {
        try_files $uri =404;
        expires 30d;
        add_header Cache-Control "public, immutable";
    }

    location /share/ {
        try_files /index.html =404;
    }

    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

### 2.2 Caddy 参考配置
```caddyfile
ootd.example.com {
    root * /var/www/ootd-web/dist

    handle /v1/* {
        reverse_proxy 127.0.0.1:8000
    }

    handle {
        try_files {path} /index.html
        file_server
    }
}
```

## 三、缓存升级与回滚说明

- 算法与缓存版本已升级至 `ADAPTATION_ALGO_VERSION = "garment-adapt-v2.3.3"` 与 `CACHE_SCHEMA_VERSION = "cache-v2.3.3"`，上线后不会误命中旧版缓存。
- **紧急回滚候选包**：启动服务时不传入候选覆盖目录（或 `--candidate-overlay-dir ""`）即可回退至原始 8-SKU 资产包。
- **紧急回滚裤腿算法**：`git revert 7174357` 恢复 `garment-adapt-v2.3.2` / `cache-v2.3.2`。
- **回滚文档/CI 门禁**：分别可独立 `git revert` 对应提交，不影响 PR #85/#86/#87。

## 四、已知遗留问题与风险（诚实披露）

1. **`top-003 + bottom-003` 单穿腰带外露**：因回退 `top-003.glb` 永久腰段外扩，截图 `06_t3_b3.png` 中可见深灰腰带横贯浅蓝上衣下摆上方。建议后续仅在“无外套且选中 `bottom-003`”时在流水线中动态外扩躯干腰段（限定 `|x|` 排除袖口），或直接修复 `bottom-003` 腰部几何。
2. **`top-002` 白 T 残余黑斑**：截图 `15_share02_conflict_white_tee.png` 与 `16_share08_conflict.png` 中，白 T 下摆偏右存在黑色穿洞/黑斑、两侧腋下内侧存在残余黑边（既有原始/候选资产瑕疵）。
3. **`bottom-001` 裤腰轻度穿腰与 UV 接缝折皱**：黑色人台短裤几何在裤腰上沿轻度锯齿外露；正面原始 UV 接缝有扫描重拓扑褶皱。
4. **`outer-002` 表面凹凸噪声**：暗调画廊与柔光暖白下仍可见较蓬松起伏的法线/几何噪声（既有资产问题）。
5. **裤腿修复外表面穿模微升**：`preset-m + bottom-001 M`（`0.44%→1.60%`）、`preset-l + bottom-002 L`（`0.64%→1.40%`），正面肉眼均未见皮肤穿肉，但建议真机 360° 进一步核查。
6. **真机与生产环境未覆盖**：Android 真机（含 `25098PN5AC`）`BLOCKED`；未做真实付费大模型在线复测；本地无 `pyyaml` 与 `PIL` 完整 CI 环境。
7. **历史 worktree 状态**：`C:\ootd_v232_integration`（`7d14159`）已包含于 `origin/main` 具备清理条件；`C:\ootd_v233_integration`（`154c0ee`）作为对照基线保留未删。
