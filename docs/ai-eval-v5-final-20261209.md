# OOTD AI 接口批量评测汇总（OOTD_AI_MODE=mock）

- 运行目标：`in-process-package:fullbody-2dgs-v5-final`

| 评测集 | 用例数 | HTTP 200 & 协议有效率 | 条件符合率 | 条件违反率 | P50 (ms) | P95 (ms) | Max (ms) | 观测模式 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `POST /v1/recommendations` | 54 | 54/54 (100.0%) | 54/54 (100.0%) | 0.0% (0 条) | 3.9 | 4.76 | 69.45 | mock |
| `POST /v1/capture/guide` | 20 | 20/20 (100.0%) | 20/20 (100.0%) | 0.0% (0 条) | 3.36 | 4.45 | 7.17 | mock |
