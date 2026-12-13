# 衣序 Web 工作台（`ootd-atelier-web`）

基于 **TypeScript + Vite + Three.js** 构建的 OOTD AI「衣序」Web 端三维试衣、多模特切换与 2DGS 云端重建工作台，面向 360° 视觉巡检、AI 穿搭推荐联调与端到端浏览器 E2E 验收。

## 目录结构

```text
web/
├── index.html                  工作台主界面结构（3D 舞台、人物切换条、衣橱/推荐/重建面板）
├── package.json                脚本与依赖（three ^0.174.0, typescript ^5.7.3, vite ^6.2.0）
├── tsconfig.json               TypeScript 编译配置
├── vite.config.ts              /demo-assets/ 本地模型自动挂载与 /api 后端代理
├── src/
│   ├── main.ts                 主控逻辑、状态流转、AI 推荐、异步重建轮询与取消
│   ├── viewer.ts               OotdStageViewer（Three.js 影棚渲染、PMREM、16 模型 LRU 显存回收）
│   ├── catalog.ts              远端人物/目录加载、推荐请求、流式视频上传与任务取消 API
│   ├── customStore.ts          IndexedDB（ootd_atelier_custom_v1）本地自定义人物/成衣缓存
│   ├── garmentMaker.ts         平铺衣服照片纹理提取与自定义成衣 GLB 构造
│   ├── poster.ts               多主题穿搭海报渲染导出
│   └── styles.css              工作台响应式样式与影棚主题
└── README.md
```

## 核心特性

1. **高写实影棚 Three.js 渲染与显存管理（[`viewer.ts`](src/viewer.ts)）**
   - 内置 `RoomEnvironment` PMREM 环境光与三种影棚背景配置（`gallery` / `mist` / `obsidian`）及四视角快捷镜头（`full` / `upper` / `side` / `back`）；
   - `tuneLoadedMaterial` 统一下限粗糙度（`>= 0.68`）与金属度（`<= 0.08`），抑制皮肤与棉质织物在影棚光下的塑料反光；
   - `OotdStageViewer` 内置 **`MAX_CACHED_MODELS = 16` 的 LRU 模型缓存**与 `evictUnusedModels(keepUrls)` + `disposeObject3D(root)` 显式 GPU 几何/纹理释放，支持连续切换 12 件以上成衣与双人物不发生 WebGL 显存泄漏。
2. **真多模特动态切换与体测透传（[`catalog.ts`](src/catalog.ts)）**
   - 对接 `GET /v1/persons` 与 `GET /v1/catalog`，动态读取服务端下发的 `body_measurements`、`display_name`、`person_source` 与逐资产 `slot` / `layer` / `covers_slots`，切换模特时自动重置不兼容的旧衣物选中状态。
3. **2DGS 异步重建任务闭环与安全护栏（`main.ts` + `catalog.ts`）**
   - 提交视频前在浏览器端预先校对体积上限（`MAX_VIDEO_UPLOAD_BYTES`）与槽位限制（`garment` 任务暂拦截 `bottom`，避免与服务端 `422` 逻辑冲突）；
   - 统一识别 `queued` / `running` / `publishing` / `succeeded` / `failed` / `cancelled` 状态机，支持取消重建并自动停止轮询、恢复界面按钮。
4. **本地自定义试衣与海报导出（`customStore.ts`、`garmentMaker.ts`、`poster.ts`）**
   - 支持本地导入平铺衣物照烘焙纹理并构建自定义成衣 GLB，存入浏览器 IndexedDB（`ootd_atelier_custom_v1`），与远端目录明确隔离标记。

## 本地演示资产自动挂载与代理配置（[`vite.config.ts`](vite.config.ts)）

- **本地静态演示资产 `/demo-assets/`**：启动开发服务器或预览服务器时，`vite.config.ts` 按以下优先级自动查找本地 `manifest.json` 并只读挂载：
  1. `outputs/fullbody-2dgs-v5-final`
  2. `outputs/fullbody-2dgs-v5-head4k`
  3. `outputs/fullbody-2dgs-v4`
  4. `outputs/fullbody-real-03-fixed`
- **后端反向代理 `/api`**：默认监听 `http://127.0.0.1:5173`，将 `/api/*` 请求反向代理至 `http://127.0.0.1:8000/*`（自动剥离 `/api` 前缀）。

## 环境与常用命令

- **Node.js 要求**：Node `20+`（与 GitHub Actions `web-build` Job 一致）

```powershell
Set-Location 'd:\软创文件\ootd_ai\web'

# 1) 首次安装锁定依赖
npm ci

# 2) 启动本地开发服务器（http://127.0.0.1:5173）
npm run dev

# 3) TypeScript 类型检查 + 生产构建
npx tsc --noEmit
npm run build
```

- **2026-12-13 主干最新实测**：在合并后 `main` 执行 `npx tsc --noEmit && npm run build` 退出码 `0`（`16 modules transformed`，生产包耗时 `1.04s`）；GitHub Actions `Web TypeScript Check & Vite Build` Job（Run #18）绿色通过。
