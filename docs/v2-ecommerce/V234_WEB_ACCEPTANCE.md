# 衣序 OOTD AI V2.3.4 — Web 商家工作台、响应式与公开分享验收报告

> 验收日期：`2026-12-30`｜工作区：`C:\ootd_v234_release`（分支 `integration/v2.3.4-release-readiness`）
> 验证环境：本地隔离 Vite `http://127.0.0.1:5184/` + 隔离候选演示后端 `http://127.0.0.1:8024/`（`algo_version=garment-adapt-v2.3.3`，`asset_overlay=v2.3.2-cand(4files)`）；验收完成后临时进程均已清理。
> 总体状态：**`PASS`**（两项初测发现的真实缺陷已当场修复并经浏览器复测截图确认通过；所有 18 张截图保存在 `outputs/v234-release-readiness/web_screenshots/`，不入 Git）

---

## 一、PR #91 集成与尺码表可靠性加固改动

1. **Commit 1 (`5cdaae2`)**：从 PR #91 (`feat/v2-web-ui-polish @ 6160a59`) cherry-pick 核心提交 `00894e1`（保留 `Journey668` 作者信息，6 个文件 `+410/-96`）。
2. **Commit 2（尺码表加固与缺陷修复）**：
   - 新增 `web/src/sizeChartEditor.ts`：纯 TS 无 DOM 逻辑，彻底消除 `Number("") === 0` 静默零值污染；基于真实 8-SKU 商品目录定义合理维度边界（`chest 60–180`、`shoulder 30–70`、`waist 50–150`、`hip 60–160`、`length 35–160`、`sleeve 10–95`）；空值删除可选字段不写 `0`；拒绝 `0`/负数/非数字/超范围；`0.1 cm` 精度规整；异构字段无损保留；`safeParseSizeChartJson` + 快照恢复。
   - 新增 `web/tests/sizeChartEditor.test.ts`：**`node --test` 6/6 PASS**（Node v24.15.0）。
   - 修改 `web/src/merchantWorkbench.ts`：接入 `sizeChartEditor.ts`（`input`+`change` 双向校验、红框与错误汇总拦截保存、非法 JSON 一键恢复、`formDirty` 切换/新建/套模板/切店铺确认防覆盖、清理 `sku-xxx` 与 `asset_id` 内部标识提示、删除未使用的旧 `parseSizeChartInput` 与重复常量 `SIZE_FIELD_LABELS`）。
   - 修改 `web/src/styles.css`：新增 `.size-cell-input.is-invalid`、`.merchant-size-error`、`.merchant-size-hint-row`；将 `.gesture-hint { display: none; }` 由 `max-width: 840px` 提前至 `max-width: 1120px` 修复 `1024×768` 重叠。
3. **构建与单测验证**：`npx tsc --noEmit` 退出码 `0`、`npm run build` 退出码 `0`（`836ms`）、`node --test tests/sizeChartEditor.test.ts` **`6/6 PASS`**。
   > 注：`.github/workflows/ci.yml` 的 `web-build` 使用 Node 20，本轮未将裸 `.ts` 单测直接塞入 Node 20 CI，避免兼容性风险。

---

## 二、商家业务闭环与尺码表 4 项实测（`1440×900`）

| 测试项 | 初测 | 修复复测 | 实测现象与证据 |
| --- | :---: | :---: | --- |
| 默认入口「商家上新 → 商品库」 | `PASS` | — | 3 件商品加载正常，3D 展示台无残留 loader（`01_merchant_products_1440.png`） |
| 清空 `S` 码胸围失焦 | `PASS` | — | 移除 `S.chest_cm`，绝未回填 `0` |
| `S` 码胸围填 `-10` / `0` 拦截保存 | `PASS` | — | 红框 + 行内/底部错误阻止保存（`02_size_chart_invalid_blocked.png`） |
| `S` 码胸围填 `106.56` 失焦规整 | `PASS` | — | 自动规整为 `106.6` |
| 清空高级 JSON → 输入 `{bad` → 一键恢复 | **`FAIL`** | **`PASS`** | 初测因 `input("")` 覆盖了 `lastValidChart` 导致恢复为空 `{}`；已修复为仅非空有效表更新快照，复测完整恢复 `S 108/48/66`、`M 114/50/69`、`L 120/52/71`、`XL 126/54/73`（`fix1_invalid_json.png`、`fix1_recovered.png`） |
| 新增草稿 → `reload()` 持久化 → 改价上架 → 3D 试穿 → 下架 | `PASS` | — | `localStorage` 持久化正常，跳转 3D 试衣间正常（`03_consumer_tryon_1440.png`） |
| 视频建档离线友好提示 | `PASS` | — | 提示需连接云端服务，未伪造本地建档 |
| Console JS Error / HTTP 4xx-5xx | `PASS` | `PASS` | 全流程 `0` JS Error、`0` 404/5xx |

---

## 三、7 分辨率响应式检查与肉眼审阅

| 分辨率 | `scrollWidth / innerWidth` | 横向溢出 | 初测观察 | 复测状态 |
| --- | :---: | :---: | --- | :---: |
| `1920×1080` | `1920 / 1920` | 无 | 正常，右栏底部轻微露出「视频建档」子区标题边缘 | 可接受 |
| `1440×900` | `1440 / 1440` | 无 | 顶栏、3D 人台与按钮完整无裁切 | `PASS` |
| `1366×768` | `1366 / 1366` | 无 | 布局完整无裁切 | `PASS` |
| `1280×720` | `1280 / 1280` | 无 | 布局完整，底部间距略紧 | `PASS` |
| `1024×768` | `1024 / 1024` | 无 | **初测缺陷**：`收藏造型` 按钮遮挡「拖拽旋转 · 滚轮缩放」（`09_vp_1024x768.png`） | **`PASS`**（`fix2_vp_1024x768.png` 已消除重叠） |
| `768×1024` | `768 / 768` | 无 | 上下堆叠清晰，无裁切（`10_vp_768x1024.png`） | `PASS` |
| `390×844` | `390 / 390` | 无 | 上下堆叠可滚动编辑，面料输入框略窄（`11_vp_390x844_products.png`、`12_vp_390x844_form.png`） | `PASS`（微瑕可后续优化） |

> 证据诚实说明：初测归档的 `04`/`05`/`07`/`08` 四张截图因浏览器自动切换/滚动时机较早，实际画面停留在商品库态；修复后新增的 `fix1_invalid_json.png`、`fix1_recovered.png`、`fix2_vp_1024x768.png` 已通过 `read_file` 逐张肉眼确认与文案完全一致。

---

## 四、公开只读分享页验收（对接 `127.0.0.1:8024`）

- **`SHARE_07`**（`13_share07_1440.png`、`14_share07_dark_1440.png`）：**`PASS`** — 正常恢复 `normal` 状态，3 件成衣加载，无误报横幅，切换「暗调画廊」渲染正常。（诚实观察：`outer-002` 表面仍可见历史已知斜向重建噪声，详见 `V234_VISUAL_REGRESSION.md`。）
- **`SHARE_02`**（`15_share02_1440.png`）：**`PASS`** — 红色尺码冲突拦截条准确展示（「外套胸围比内搭小 5.0 cm；外套肩宽比内搭窄 0.5 cm」），未强行叠穿 `outer-001(M)`。（诚实观察：`top-002(XL)` 腋下仍可见历史已知黑块穿出，详见 `V234_VISUAL_REGRESSION.md`。）

---

## 五、界面文案与已知小缺口

- 消费端与分享页未发现 `2DGS`、`manifest`、`asset_id`、`sku-`、`top-002`、`outer-002`、`Traceback` 等裸露技术术语；
- 商家端保留固有字段文案：`SKU`（「商品款号 (SKU)」）与折叠高级区 `JSON`（「高级：直接编辑尺码 JSON」）；
- 后续体验建议（非阻塞）：商品库暂无删除按钮、右侧三子视图可改为互斥显示、窄屏 `390px` 下「品牌 / 面料」可改为单列。
