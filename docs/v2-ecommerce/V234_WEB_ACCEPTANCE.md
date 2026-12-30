# 衣序 OOTD AI V2.3.4 — Web 商家工作台、响应式与公开分享验收报告

> 验收日期：`2026-12-30`｜工作区：`C:\ootd_v234_release`（分支 `integration/v2.3.4-release-readiness`）
> 验证环境：本地隔离 Vite `http://127.0.0.1:5184/` + 隔离候选演示后端 `http://127.0.0.1:8024/`（`algo_version=garment-adapt-v2.3.3`，`asset_overlay=v2.3.2-cand(4files)`）；验收完成后临时进程均已清理。
> 总体状态：**`PASS`**（两项初测发现的真实缺陷已当场修复并经浏览器复测截图确认通过；所有 18 张截图保存在 `outputs/v234-release-readiness/web_screenshots/`，不入 Git）

---

## 一、PR #91 集成、尺码表可靠性加固与 Node 20 CI 接线

1. **Commit 1 (`5cdaae2`)**：从 PR #91 (`feat/v2-web-ui-polish @ 6160a59`) cherry-pick 核心提交 `00894e1`（保留 `Journey668` 作者，Web 文件内容与 PR #91 完全一致，无需重复合并）。
2. **Commit 2 (`047a83c`)**：新增 `sizeChartEditor.ts` + 初版单测，加固 `merchantWorkbench.ts` 与 `styles.css`（消除 `Number("")===0`、修复清空高级 JSON 后恢复为空 `{}`、修复 `1024×768` 右下角提示胶囊重叠）。
3. **Commit A (`8d436dc`，响应 Codex 独立复核)**：
   - `web/src/sizeChartEditor.ts`：改为严格类型白名单（`number` / `string` / `null` / `undefined`）+ 严格十进制正则 `/^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$/`，**明确拒绝 `[108]` 数组、嵌套对象、布尔值、symbol、科学计数法、十六进制、带单位字符串与非有限值**，绝不依赖 JS 隐式 `String()` 转换；
   - `web/src/merchantWorkbench.ts`：统一 `input.step = "0.1"` 与 `0.1 cm` 精度；补齐原生 `number input` 的 `validity.badInput` 保护（绝不当成空值删字段）；`assetSelect` 切换保护（同品类保留手动尺码 / 跨品类弹窗取消还原原模型与尺码 / 存在错误弹窗确认）；`onAssetPublished` 未保存表单保护；重复点击编辑当前商品防丢失；
   - `web/tests/sizeChartEditor.test.ts`：扩充至 **7 项用例**（含 `[108]` 数组、嵌套对象、布尔、科学计数法、带单位、空值 vs 非法、动态表头增删列、0.1 cm 精度与 diff）；
   - 新增 `web/scripts/run-unit-tests.mjs`（基于既有 `esbuild`，零新增依赖，目标 `node20`），`web/package.json` 新增 `test:unit`，并接入 **`.github/workflows/ci.yml` 的 `web-build` job**（Node 20 CI 真实执行）。
4. **构建与单测验证**：`npm run test:unit` **`7/7 PASS`**、`npx tsc --noEmit` 退出码 `0`、`npm run build` 退出码 `0`（`832ms`）。

## 一之二、Codex 复核专项浏览器回归结果（`1440×900`，`PASS`）

| 专项验证项 | 结果 | 实测现象与证据 |
| --- | :---: | --- |
| `step="0.1"` 与 `109.4` 精度保留 | `PASS` | `input.step === "0.1"`，输入 `109.4` 失焦后无报错保留 |
| 跨品类切换 `assetSelect` 点取消 | `PASS` | 触发确认框后取消，模型恢复 `outer-001`，`S` 胸围仍为 `109.4`（`r1_cross_slot_cancel.png`） |
| 同品类切换 `assetSelect` 保留手动尺码 | `PASS` | `outer-001 → outer-002` 无 confirm，`S` 胸围保留 `109.4` 并弹保留 Toast |
| `{"M":{"chest_cm":[108]}}` 拦截与恢复 | `PASS` | 红字明确拒绝数组并阻断保存（`r2_array_json_rejected.png`）；点击恢复后表格还原含 `S: 109.4` 的 4 行数据 |
| 动态表头列（`sleeve_cm` 增删） | `PASS` | JSON 增 `sleeve_cm: 61.5` 后出现「袖长」列，JSON 删除后列消失（微瑕：单元格清空失焦时 JSON 已删字段，表头待下次重绘消失） |
| 重复点击编辑当前商品点取消 + `reload()` 持久化 | `PASS` | 改价 `388` 后重复点编辑并取消，售价保持 `388`；`reload()` 后草稿 `¥299` 与 `S: 109.4` 仍完整保留 |
| Console JS Error / 4xx-5xx | `PASS` | `0` JS Error、`0` 4xx/5xx（50 条网络请求全部 `<400`） |

> 截图诚实说明：专项回归新增 4 张 PNG（归档 `outputs/v234-release-readiness/web_screenshots/`，总计 22 张）；其中 `r1_cross_slot_cancel.png` 与 `r2_array_json_rejected.png` 肉眼确认完全对应，`r3_recovered_109_4.png` 与 `r4_repeat_edit_kept.png` 因捕获时机略早停留在上一状态，未夸大截图内容。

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
