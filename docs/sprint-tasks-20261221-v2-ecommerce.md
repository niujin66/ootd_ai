# 衣序 2.0（OOTD Atelier）B2B2C 电商化 13 天冲刺任务分工书

> **冲刺周期**：`2026-12-21` 至 **`2027-01-03`（基本完成冻结）**  
> **当前基线**：`main`（含 `L-1` 加固合入与脱敏 + `L-2` 8 件示范商品与 S/M/L 尺寸冻结）  
> **团队四岗**：队长 `@niujin66` ｜ A 岗（3D 资产与多体型人台）`@VowVole` ｜ B 岗（Android / Web 双端）`@Journey668` ｜ C 岗（服务端、尺码 API 与 AI 导购）`@uniquebugle-stack`  
> **详细配套规格**：[底座体检核实报告](v2-ecommerce/01-wave0-1-audit.md) · [B2B2C 演进与分工方案](v2-ecommerce/02-b2b2c-roadmap.md) · [增量架构与数据协议](v2-ecommerce/03-b2b2c-architecture-protocol.md) · [8 件商品与 S/M/L 人台规格](v2-ecommerce/04-v2-catalog-and-body-spec.md) · [店主访谈包](v2-ecommerce/interviews/merchant-interview-kit.md) · [用户测评包](v2-ecommerce/user-study/crossover-study-protocol-and-survey.md)

---

## 零、 实时进度总览（更新至 `2026-12-23`）

| 岗位 | 负责人 | 最新分支 / PR / CI | 已完成 / 已交付 | 阻塞与下一步 |
| :---: | :---: | :--- | :--- | :--- |
| **队长** | `@niujin66` | `main`（合入 `528e1c3` + 脱敏 `4c38aeb` + `L-2` `8d71b7a`） | ✅ `L-1` 加固合并与凭据扫描 `0` 命中<br>✅ `L-2` 8 件商品与 S/M/L 规格 JSON 定稿<br>✅ `L-3`/`L-4` 访谈/测评模板与统计脚本就绪 | 待人工：轮换历史外部 Key/Token；实地开展 2–3 家店主访谈与 30–50 人测评；审合 A/B/C 的 PR |
| **A 岗** | `@VowVole` | **PR #72**（`feat/v2-a-assets @ 1a1f82d` → `main`），**CI Run #26 ✅** · **已审查合入 `main`（`b29f56e`）** | ✅ `A-1` 去死字节 `1.18 MiB` + `top-002` 补 `NORMAL`<br>✅ `A-2` 显存 `181.33 → 69.33 MiB`（`KTX2` 因禁用扩展未合入交付包）<br>🟡 `A-3` S/M/L 人台（`preset-standin`）完成；`outer-002` 独立拓扑仍为候选 | 需用 SDF 重建洁净 `outer-002`；按 `L-2` [`04-v2-catalog-and-body-spec.md`](v2-ecommerce/04-v2-catalog-and-body-spec.md) 推进 **`A-4`**（补衬衫 `top-003`、西裤 `bottom-003`、降下装穿模、统一 `preset-s/m/l` 小写命名） |
| **B 岗** | `@Journey668` | **PR #73**（`feat/v2-b1-refactor @ f23f11a`），**CI Run #30 ✅** · **已审查合入 `main`（`0a0824a`）** | ✅ `B-1` 拆分 `web/src/merchantApi.ts` / `merchantUpload.ts` 与 `TryOnViewModel.kt` / `FilamentTryOnStage.kt`（保留 Wave 0–1 XSS 与显存释放修复） | 原 PR #73 base 为 `feat/v2-wave0-1-hardening`，可在 GitHub 切换 base 至 `main` 或直接关闭；接着推进 `B-2` / `B-3` |
| **C 岗** | `@uniquebugle-stack` | `feat/v2-c1-db-migration @ 3d25a34`（**CI Run #28 ✅**）<br>`feat/v2-c2-c3-c4-backend @ c3eb1e2`（**CI Run #29 ✅**） | ✅ `C-1` 双目录 SQLite 迁移 + GLB 门禁 + 文档脱敏<br>✅ `C-2/C-3/C-4` 商城/商家 API、上下装尺码评估、AI 搭配师 2.0（天气 + 偏好 + 分享） | 尚未提 PR；请基于最新 `main` 对齐 `L-2` 的 `catalog-v2-8products.json` / `body-presets-v2.json`（注意小写 `preset-s/m/l`）后提 PR 合入 |

---

## 一、 核心目标与范围红线（13 天内死守）

校赛评委认可技术深度与全栈工程能力，但明确指出**“痛点与目的不成立、没人愿意逐件拍自家衣柜，建议转向电商试衣”**。本次冲刺必须交付可现场演示的 **B2B2C 电商三维试衣主闭环**：

> **商家 1 分钟手机视频 3D 上新（Web 工作台） → 消费者选 S/M/L 标准身材或个人形象免费逛店（Android 商城） → 新旧衣同屏 360° 混搭 + 尺码松紧余量参考 + AI 导购 2.0（天气 + 偏好 + 图文 100% 一致）**

### 明确冻结 / 1.3 前不做（防范围蔓延）

- ❌ **不将 `#5 盲人/视障语音穿搭模式` 与电商试衣并列双王牌**（仅保基础 WCAG 2.1 AA 对比度与大字号适配，避免再次被批定位割裂）。
- ❌ **不做 3D 首饰/发型建模（`#2`）与拍照查污渍/起球（`#6`）**（降级为商品详情里的轻量文本建议）。
- ❌ **不做复杂情感标签与重型社交系统（`#7`）**（H5 3D 只读分享页仅作余力加分项）。
- ❌ **严禁再交“同模改贴图”的假新款衣物**（已实测 `outer-001` 与 `outer-002` 拓扑 100% 相同）。

---

## 二、 三大里程碑节点（倒排至 2027-01-03）

| 里程碑 | 截止日期 | 核心放行标志 |
| :---: | :---: | :--- |
| **M1 · 底座封口与契约冻结** | **`2026-12-24`** | `feat/v2-wave0-1-hardening` 合入 `main`；历史联调凭据完成轮换；双目录 SQLite 表与 `POST /v1/fit/evaluate` 接口联调可通；8 件示范商品清单锁定 |
| **M2 · 电商双端与 3D 提质合龙** | **`2026-12-30`** | A 岗交付去死字节 + KTX2 压缩 + 真独立外套 + S/M/L 标准人台 + 8 件示范商品；B/C 岗跑通“商家上新上架 → 商城试穿 → 新旧混搭 → 尺码建议 → AI 搭配师 2.0”全流程 |
| **M3 · 实证收口与基本完成冻结** | **`2027-01-03`** | 完成 2–3 家小店主访谈纪要 + 30–50 人网购试衣对照测评初稿；打签名 Release APK 并录制一镜到底演示视频；三端 CI 全绿 |

---

## 三、 四岗精确任务分工与硬性验收标准

### 队长 `@niujin66`（统筹、合并、真实电商验证与封板）

| 编号 | 截止日 | 任务内容 | 验收标准 |
| :---: | :---: | :--- | :--- |
| **L-1** | `12/22` | 审查并合并 `feat/v2-wave0-1-hardening` PR；组织全员排查本地未跟踪脚本/历史 APK，**统一轮换**旧 API Key 与 Token | `main` 含 3 个加固 commit（`6c41c40`/`c799ec6`/`fea19d0`）；敏感扫描 0 命中 |
| **L-2** | `12/23` | 拍板首批 **8 件跨品类示范商品清单**（建议：2 T 恤 + 1 衬衫 + 2 真独立外套 + 3 裤装）与 S/M/L 人台标准尺寸 | 清单与尺码表 JSON 固化入库，供 A/C 岗并行推进 |
| **L-3** | `12/31` | ~~完成 2–3 家校内文创/本地独立服装店或淘宝小店访谈~~ → **已移交 A 岗 `@VowVole` 主责（见 `A-5`）、C 岗 `@uniquebugle-stack` 协助 1 家** | 提交访谈纪要与经授权记录归档至 `docs/v2-ecommerce/interviews/` |
| **L-4** | `01/02` | 组织 **30–50 人网购试衣交叉对照测评**（图文详情页 vs 衣序 2.0 多体型 3D 试穿 + 新旧混搭），回收选码耗时、把握度、轮廓准确率与使用意愿 | 产出可核验统计摘要与原始问卷汇总 |
| **L-5** | `01/03` | 协同 B 岗验收签名 APK，录制 **2 分 30 秒一镜到底电商演示录屏**，冻结 `v2.0-rc1` 基线 | 录屏涵盖商家上传上架、体型切换、新旧混搭、尺码提示、AI 推荐 5 段镜头 |

---

### A 岗 `@VowVole`（3D 资产提质、多体型人台与示范商品库）

| 编号 | 截止日 | 任务内容 | 验收标准 |
| :---: | :---: | :--- | :--- |
| **A-1** | `12/24` | 清理 V5 六件衣物 GLB 中精确 **`1.18 MiB` 未引用死字节**；为 `top-002.glb` 补算平滑 `NORMAL` 顶点属性 | `unusedBV = 0.0 KB`；全部 7 个 GLB 均含 `POSITION / TEXCOORD_0 / NORMAL` |
| **A-2** | `12/26` | 将 `person-001.glb` 的 `4096²` 贴图降至 `2048²`，全套资产启用 **KTX2 / BasisU** 纹理压缩 | 整套运行显存从 `181.3 MiB` 压至 **≤ 75 MiB**，肉眼无明显色带与接缝撕裂 |
| **A-3** | `12/28` | **重建独立拓扑的真外套**（彻底消除 `outer-001` 与 `outer-002` `vHash=5c3fcd1d5a` 同模改贴图问题）；导出 SMPL-X **3 档标准身材人台（偏瘦 S / 标准 M / 微胖 L）** | `outer-001` 与 `outer-002` 顶点数/面片哈希不同；S/M/L 人台可独立加载切换 |
| **A-4** | `12/29` | 精做并质检交付 **8 件跨品类示范商品 GLB**（附对应平铺尺码表 JSON），配合 B/C 岗上架商城 | `export_glb_guard` 全过；局部穿模率明显降低，严禁同模换皮 |
| **A-5** | `12/31` | **承接原 `L-3`**：主责完成 **2–3 家校内文创/本地独立服装店或淘宝小店访谈**（15 分钟/家；A 岗主责 1–2 家，协同 C 岗 `@uniquebugle-stack` 协助 1 家） | 按 [店主访谈执行包](v2-ecommerce/interviews/merchant-interview-kit.md) 归档经授权文字纪要至 `docs/v2-ecommerce/interviews/`，严禁虚构访谈内容 |

---

### B 岗 `@Journey668`（Web 商家工作台 + Android 商城与混搭端）

| 编号 | 截止日 | 任务内容 | 验收标准 |
| :---: | :---: | :--- | :--- |
| **B-1** | `12/25` | 按协议拆分 `web/src/main.ts`（`merchantApi.ts` / `merchantUpload.ts`）与 `TryOnScreen.kt`（`TryOnViewModel.kt` / `FilamentTryOnStage.kt`） | 屏幕旋转不丢失已选单品/人台状态；Web `tsc --noEmit && vite build` 0 错 |
| **B-2** | `12/28` | **Web 端改版为「商家 3D 上新工作台」**：1 分钟环拍视频上传、任务进度/取消、SKU/价格/面料/尺码表录入、上下架与轻看板；**补齐 0.96m 圆形展示台** | 与 Android 端视觉一致，完成商品上传 → 录入 → 上架全操作 |
| **B-3** | `12/30` | **Android 端上线「逛新款商城 + 新旧衣混搭试衣间」**：商品列表（价格/面料/3D 角标/一键试穿）、顶部 **S/M/L/个人体型切换胶囊**、底部 **`商城新款 / 我的旧衣` 筛选与尺码松紧提示条** | 连续切换 20 件商品不崩溃、无明显显存递增，新旧叠穿逻辑正常 |
| **B-4** | `01/01` | 统一 **暖白 + 雾蓝/中蓝** 品牌 UI 与 3D 柔光/暗调灯光联动；补齐基础 **WCAG 2.1 AA** 对比度与大字号适配；余力实现 H5 3D 只读分享页（`/share/:id`） | 真机截屏对比无视觉分裂；分享页若完成须免登录可 360° 观看 |
| **B-5** | `01/02` | 输出签名版 `arm64-v8a` Release APK（确认 **`OOTD_API_TOKEN` 置空**、**`allowBackup=false`**、**禁用直连 Debug Key**） | `apksigner` 校验通过，`testDebugUnitTest` 全绿，交付真机实测包 |

---

### C 岗 `@uniquebugle-stack`（服务端双目录、尺码接口、AI 搭配师 2.0 与联调部署）

| 编号 | 截止日 | 任务内容 | 验收标准 |
| :---: | :---: | :--- | :--- |
| **C-1** | `12/24` | 落地 [增量架构与数据协议](v2-ecommerce/03-b2b2c-architecture-protocol.md) SQLite 迁移（`merchants`、`merchant_products`、`body_presets`、`user_preferences`、`assets.catalog_source`） | 兼容现有 V5 个人目录，单测覆盖旧库自动升级与跨目录隔离 |
| **C-2** | `12/26` | 实现 `GET /v1/presets/bodies`、`GET /v1/store/products`、`POST/PATCH /v1/merchant/products`、`GET /v1/merchant/overview` | 鉴权与输入校验齐全，支持按槽位/风格/价格/关键词筛选 |
| **C-3** | `12/27` | 实现 **`POST /v1/fit/evaluate`** 多体型尺码余量评估接口（结合 `size_chart_json` 与目标人体围度返回推荐尺码及胸/肩/衣长松紧标签） | 覆盖 S/M/L 偏瘦/标准/微胖单测，输出明确参考免责声明 |
| **C-4** | `12/30` | 升级 **AI 搭配师 2.0**：扩展 `/v1/recommendations` 接入可降级天气适配器（`OOTD_WEATHER_API_KEY`）与 `user_preferences` 偏好记忆；确保 `reason_adjusted` **图文 100% 一致**；余力补 `/v1/share/outfits` | 无天气 Key/断网可优雅降级；规则替换后理由绝不出现错名 |
| **C-5** | `01/02` | 共享测试服务器部署最新 `main` 与 8 件示范商品，以 `OOTD_AI_MODE=ai` 跑通线上真实大模型评测并写入 `docs/ai-eval-v2-live.md`；**协同 `A-5`（原 `L-3`）协助完成 1 家小店主访谈（15 分钟）** | 协议有效率 100%，图文一致率 100%，推荐条件符合率 ≥ 95%；访谈纪要归档至 `docs/v2-ecommerce/interviews/` |

---

## 四、 每日同步与质量门禁

- **每日 22:00 群内 3 行同步**：① 今日完成 PR / 资产；② 明日唯一目标；③ 当前阻塞（超过 4 小时立即 @队长）。
- **合并前必跑门禁**：
  ```powershell
  # 服务端
  cd server; .\.venv\Scripts\python.exe -m unittest discover -s tests -q
  # Web
  cd web; npx tsc --noEmit; npm run build
  # Android（Windows 需在纯 ASCII 目录或 Ubuntu CI 执行单测）
  cd android; .\gradlew.bat testDebugUnitTest
  ```
- **分支规范**：禁止直推业务代码到 `main`，统一开 `feat/v2-*` 短分支提 PR，验收通过后合入。
