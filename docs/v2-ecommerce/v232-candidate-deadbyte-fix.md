# v2.3.2 候选资产死字节修复（A 岗，2026-12-26）

> 对应 [`V232_TEAM_INTEGRATION_REVIEW.md`](V232_TEAM_INTEGRATION_REVIEW.md) 第 3 节与第 11 节风险项：
> 候选 `bottom-003.glb` 含 **4 个未引用 `bufferView`、1,382.04 KiB 死字节**，因"不擅自重导出候选、保持 `933a3f0` SHA 基线"而挂起。
> 本次只做"删死字节"这一件事，**不动任何几何、属性、材质**。

## 修复内容

| 项 | 修复前 | 修复后 |
|---|---|---|
| 文件大小 | 3,676,452 B（3.51 MiB） | **2,260,968 B（2.16 MiB）** |
| 未引用 `bufferView` | 4 个 / **1,382.04 KiB** | **0 个 / 0.00 KiB** |
| 顶点 / 三角面 | 27,128 / 39,799 | **27,128 / 39,799（完全一致）** |
| 属性 | `POSITION / TEXCOORD_0 / NORMAL` | 同左 |
| 禁用扩展 | 无 | 无 |
| `SHA-256` | `b42f2f02…db5c75` | `979d3e53…ffa11`（已在 candidate manifest 记录前后值） |

做法：`python reconstruction/glb_optimize.py strip-unused`（按 accessor / image / skin / animation 引用标记，只保留被引用的 bufferView 并重排 byteOffset，4 字节对齐）。

## 其余 3 件候选

| 资产 | 未引用死字节 | 属性 | 结论 |
|---|---|---|---|
| `top-002.glb` | 0.00 KiB | POSITION / TEXCOORD_0 / NORMAL | 无需处理 |
| `top-003.glb` | 0.00 KiB | 同上 | 无需处理 |
| `outer-002.glb` | 0.00 KiB | 同上 | 无需处理 |

## 验证

- `export_glb_guard check` 候选目录 **4/4 clean，0 blocked**；
- 4 件候选 `unusedBV` 全部 **0.00 KiB**；
- 修复仅删除 BIN 中未被引用的字节，**顶点数、面数、属性、包围盒均未变化**——因此评审报告里的静态穿模指标（`bottom-003 0.00%`）与动态适配指标不受影响。

## 基线说明

评审报告为避免破坏 `933a3f0` 的 SHA 基线而保留了死字节；本次修复会改变候选文件的 SHA，已在 `shared-models/candidates/v23-visual-fixes/manifest.json` 中同时记录：

- `candidate_sha256_before_deadbyte_strip` / `candidate_size_bytes_before_deadbyte_strip`
- `candidate_sha256` / `candidate_size_bytes`（新）
- `dead_bytes_stripped` / `dead_bytes_note`

若需要严格复现旧的 SHA 基线，回退方式：`git checkout 933a3f0 -- shared-models/candidates/v23-visual-fixes/`。