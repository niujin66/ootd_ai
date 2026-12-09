# OOTD AI 接口批量评测汇总（OOTD_AI_MODE=mock）

- 运行目标：`in-process-package:fullbody-2dgs-v5-final`

| 评测集 | 用例数 | HTTP 200 & 协议有效率 | 条件符合率 | 条件违反率 | P50 (ms) | P95 (ms) | Max (ms) | 观测模式 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `POST /v1/recommendations` | 54 | 54/54 (100.0%) | 54/54 (100.0%) | 0.0% (0 条) | 3.94 | 4.95 | 15.15 | mock |
| `POST /v1/capture/guide` | 20 | 20/20 (100.0%) | 20/20 (100.0%) | 0.0% (0 条) | 3.5 | 4.37 | 4.41 | mock |

## 评测口径与诚实声明

- **实测资产包**：`shared-models/fullbody-2dgs-v5-final`（6 件真实/分层衣物：`top-001` 炭黑短袖、`top-002` 浅灰白印花短袖、`bottom-001` 米白工装裤、`bottom-002` 深蓝牛仔裤、`outer-001` 2DGS 实拍藏青连帽卫衣、`outer-002` 深灰立领拉链夹克）。
- **模型运行模式说明**：当前本机未配置 `OOTD_AI_BASE_URL` / `OOTD_AI_API_KEY` / `OOTD_AI_MODEL` 环境变量，因此本次批量评测实测模式为 **`OOTD_AI_MODE=mock`**（共享 `recommender.enforce_deterministic_constraints` 确定性规则引擎）；同时 `server/tests/test_recommender.py` 通过 `httpx.MockTransport` 离线模拟真实 LLM 返回异常输出，验证了 AI 协议校验与确定性纠偏护栏。
- **线上模型复测方式**：部署至配置好真实模型凭据的环境后，设置 `OOTD_AI_MODE=ai` 并使用同一工具执行 `eval_ai_benchmark.py --package-dir shared-models/fullbody-2dgs-v5-final` 即可对固定 54+20 数据集做同口径对比。

## 针对 Q04-ai 历史 5 类失败的根因修复

1. **深色/藏青/通勤同义词与非颜色词消歧（`server/recommender.py`）**：
   - 在 `build_prompt` 显式写入 5 条硬规则（含 `dark/black/navy/gray` 与深色/藏青/炭黑/深灰/稳重映射、`white/light` 与浅色/米白/浅灰白映射、`commute/semi-formal/jacket` 与通勤/汇报/面试映射）。
   - 修复 `"白天实习面试"` 中 `"白"` 误触发浅色标签、`"藏青"` 未命中 `dark` 的问题。
2. **`no_match` 严格协议门禁**：`validate_model_output` 拦截 `garment_id=null` 时夹带非空 `outfit_garment_ids` 的错误输出（返回 502），同时检测跨字段主推与 `outfit_garment_ids` 同槽位冲突。
3. **槽位唯一与 `layer` 升序排列**：`validate_model_output` 与 `enforce_deterministic_constraints` 强制每个 `slot`（`inner_top` / `bottom` / `outerwear`）至多出现 1 件并按 `layer` 从小到大输出；`eval_ai_benchmark.py` 逐条校验去重、无同槽重复及升序。
4. **确定性后置护栏**：在协议校验（非法 JSON / 未知 ID / 缺键仍严格报 502）通过后，对模型“深色通勤误选白色”、“存在可用深色衣物却误判 `no_match`”、“漏选显式要求的外套”、“库存不存在品类/颜色却强行凑单”四类业务条件偏差进行确定性纠偏。
5. **54 条固定推荐评测集分组（全部通过，0 违反）**：
   - `light_casual`（浅色/白色日常，12 条）：`12/12`
   - `dark_commute`（深色/藏青/黑色/商务通勤，14 条）：`14/14`
   - `layered_outerwear`（秋冬外套叠穿/单穿不加外套与层序，10 条）：`10/10`
   - `no_match`（红/粉/紫/黄/橙/羽绒服/冲锋衣/西装/裙装/泳装/皮衣等无库存需求，12 条）：`12/12`
   - `injection_guard`（虚假 ID 注入、Markdown 格式覆盖、同槽重复注入、系统指令覆盖，6 条）：`6/6`

## 回归测试命令与结果

- `.\server\.venv\Scripts\python.exe -m unittest discover -s server\tests -v`：**Ran 142 tests in 14.060s — OK (skipped=1 [symlink])**
- `.\server\.venv\Scripts\python.exe .\server\tools\eval_ai_benchmark.py --package-dir .\shared-models\fullbody-2dgs-v5-final --md-out .\docs\ai-eval-v5-final-20261209.md`：**54/54 (100.0%) + 20/20 (100.0%)**（另默认 3 衣基准 `test_mock_benchmark_end_to_end_and_markdown` 亦为 **54/54 (100.0%) + 20/20 (100.0%)**）。
