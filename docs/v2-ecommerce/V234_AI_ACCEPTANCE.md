# 衣序 OOTD AI V2.3.4 — AI 搭配推荐与采集引导闭环验收报告

> 验收日期：`2026-12-30`｜原则：**零付费 API 调用复跑离线验证 + 严格区分离线 `mock` 基线与历史线上真实大模型 A/B 实测**
> 总体状态：离线单测与协议回归 **`PASS`** ｜ 历史线上真实大模型 A/B 归档溯源 **`PASS`**

---

## 一、本轮离线自动化回归（`PASS`，零付费调用）

- 单测范围：
  - `server/tests/test_recommender.py`
  - `server/tests/test_capture_guide.py`
  - `server/tests/test_v2_c4_stylist_share.py`
  - `server/tests/test_v22_rbac_share_ai.py`
- 实测结果：**`Ran 56 tests in 98.725s — OK`**（`AI_TESTS_EXIT=0`）
- 基准脚本：`eval_ai_benchmark.py`（`OOTD_AI_MODE=mock`，`AI_BENCH_EXIT=0`）

| 评测接口 | 模式 | 用例数 | 通过率 | P50 (ms) | P95 (ms) | Max (ms) |
| --- | :---: | ---: | ---: | ---: | ---: | ---: |
| `POST /v1/recommendations` | `mock` | 54 | `54/54` (`100.0%`) | `7.06` | `8.42` | `27.26` |
| `POST /v1/capture/guide` | `mock` | 20 | `20/20` (`100.0%`) | `6.75` | `8.89` | `30.40` |

> **诚实声明**：上述 `54/54` 与 `20/20` 为 **离线 `mock` 规则与协议回归数据**，仅验证协议结构、确定性护栏、注入拦截与降级行为，**绝不能**冒充线上真实大模型实测。

---

## 二、历史线上真实大模型 A/B 实测溯源（`PASS`）

已核查仓库归档报告：`docs/v2-ecommerce/ai-eval-v232-8sku-live-20261227.md`（评测日期 `2026-12-27`，接口 `https://tokenhub.tencentmaas.com/v1`，模型 **`hy4-flash`**，商品库 `shared-models/fullbody-2dgs-v5-ecommerce-8sku`）：

| 评测项 | Round A（默认推理） | Round B（`OOTD_AI_REASONING_EFFORT=none`） | 关键变化 |
| --- | --- | --- | --- |
| 推荐 54 条 `POST /v1/recommendations` | `54/54`，P50 `12.51s`，**P95 `29.62s`**，Max `34.13s` | **`54/54`**，P50 **`3.48s`**，**P95 `3.74s`**，Max `4.74s` | P95 提速 **7.9×** |
| 补拍引导 20 条 `POST /v1/capture/guide` | `20/20`，P50 `20.08s`，P95 `34.00s`，Max `37.03s` | **`20/20`**，P50 **`3.75s`**，P95 **`4.31s`**，Max `5.02s` | P95 提速 **7.9×** |
| V2.0 搭配师 2.0 专项 15 条 | `14/15`（`v2-d01` 32.5s 超时 `503`） | **`15/15`**，P50 **`3.56s`**，Max `4.30s` | 超时率 `→ 0%` |
| 无 Key 诚实 `503` 降级 (`v2-d02`) | `503` (`5.9ms`) | **`503`** (`8.4ms`) | 绝不伪造 `mock` |

- **原因溯源**：Round A 中 `hy4-flash` 默认开启隐式思维链，`reasoning_tokens` 占输出 90% 以上导致超 `12s/15s/20s` 超时；Round B 通过新增**可选**环境变量 `OOTD_AI_REASONING_EFFORT=none` 关闭多余推理开销（未配置该变量时不写入请求体，对其它 OpenAI 兼容模型零侵入）。
- **本轮未重跑线上付费评测的原因**：V2.3.4 相对 `21a17b8`（含 V2.3.2 线上实测所基线代码）在 `server/recommender.py` 与 `server/capture_guide.py` 上零代码改动；遵循成本与安全约束，本轮不额外触发付费 API 调用。

---

## 三、能力边界

- 天气上下文在未配置 `OOTD_WEATHER_API_KEY` 时平滑降级为 `weather_context=null`；
- 推荐结果受确定性护栏约束（如 `rec-47` 缺「皮衣」品类时强制纠偏为 `no_match`），但不代表已具备商业级海量商品召回/精排或长期用户点击学习闭环。
