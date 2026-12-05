# 仓库资产清理方案（对应新验收门槛第 3 条）

> 门槛原文：「`git status` 严禁跟踪任何 `.glb`、`outputs/`、`local-data/`、`assets/local-demo/` 或个人影像文件。」
> 现状：**这条门槛在 `main` 上不成立**——`local-data/` 里有 42 个文件被跟踪，其中 3 个 zip、9 个 glb/blend、49 张图。本文件给出实测清单与三条路线，请队长拍板。

## 1｜实测现状（`main@6090470`）

| 指标 | 数值 |
|---|---|
| 被跟踪文件 | 215 个 |
| 被跟踪总大小 | **81.6 MB** |
| 其中 `local-data/` | **74.7 MB（91.5%）** |
| zip | 3 个 / **47.7 MB** |
| 图片（png/jpg/webp） | 49 个 / 25.8 MB |
| `.glb` / `.blend` | 9 个 / 6.5 MB |

### 最大的 6 个文件

| 大小 | 路径 |
|---|---|
| 28.98 MB | `local-data/handoff/T02-top001-v2-20261112.zip` |
| 14.94 MB | `local-data/handoff/T02-candidate-20261117.zip` |
| 3.82 MB | `local-data/handoff/T02-candidate-20261113.zip` |
| 3.28 MB | `local-data/handoff/T02-top001-v2-20261112/textures/top-001_back.png` |
| 3.06 MB | `local-data/handoff/T02-top001-v2-20261112/textures/top-001_front.png` |
| 1.42 MB | `local-data/handoff/T02-top001-v2-20261112/renders/top-001_back.png` |

### 为什么会这样

`.gitignore` 里**早就有** `/local-data/`，但这些文件是历史上 `git add -f` 强行加进来的（为了让 C 能下载候选包）。`gitignore` 只拦新文件，**已跟踪的文件不会被自动移除**，所以状态一直没收敛。

> 本次事故：11/29 我按"把穿着人台版传到仓库"的要求开了 PR #52，同样是 `git add -f`。**该 PR 已关闭、分支已删**，没有进入 `main`。这次清理就是为了不再重复这类操作。

## 2｜三条路线

### 路线 A：只加规则，不动历史（最保守）

- 做什么：什么都不删，只在新提交里继续遵守 `.gitignore`（已是现状）。
- 结果：门槛第 3 条**继续不成立**；`git status` 仍显示跟踪着一堆 `.glb`。
- 代价：0；风险：0；缺点：12/07 验收对不上口径。

### 路线 B：从 HEAD 移除，保留工作区文件（推荐）

```bash
# 1) 二进制资产全部从索引移除（本地文件保留）
git rm -r --cached local-data/handoff/T02-candidate-20261113 \
                   local-data/handoff/T02-candidate-20261117 \
                   local-data/handoff/T02-top001-v2-20261112
git rm --cached local-data/handoff/T02-candidate-20261113.zip \
                local-data/handoff/T02-candidate-20261117.zip \
                local-data/handoff/T02-top001-v2-20261112.zip

# 2) 提交
git commit -m "chore(repo): 停止跟踪 local-data 下的二进制资产（按 12/07 验收门槛）"
```

- 结果：`HEAD` 干净，`git status` 不再有 `.glb`/zip/png，**满足门槛第 3 条的字面要求**。
- 代价：**`.git` 体积不降**（历史里仍有 74.7 MB 老对象），新克隆依旧 100 MB+。
- 风险：C 若还依赖仓库 URL 直接下候选包，会 404 —— 但 `fixture-face-04` 已走内部渠道，且新协议是 6 件分层包，本来就不该再从仓库拉。
- 注意：`local-data/` 下还有 `.md`/`.json`/`.py`（交接单、量法脚本等 15 个、0.05 MB）。这批是**文本资产**，删了会丢复现线索；建议一起迁到 `docs/t02-handoff/` 与 `reconstruction/tools/`，再整体移除 `local-data/` 的跟踪。若不想动，就只删二进制，文本留着（此时门槛表述上仍不完美，但实质风险为零）。

### 路线 C：重写历史（体积真降，破坏性最大）

```bash
git filter-repo --path local-data --invert-paths
git push --force
```

- 结果：`.git` 从 ~100 MB 降到 ~25 MB，历史里也没有资产了。
- 代价：**所有老 SHA 全变**（`#13` 评论里引用的 `a57598e`、`0fa25e7`、`6090470` 等链接全部失效），**每个人必须重新 clone**，任何本地未推送的分支都会对不上。
- 建议：**12/07 前不要做**。冻结交件后再评估；如果做，提前一天通知全队。

## 3｜建议

| 时间 | 动作 |
|---|---|
| 立即（今天） | 路线 B 第一步：只删三个 zip + 三个目录里的二进制，文本留给下一步 |
| 12/01 前 | 把 `local-data/` 里的 `.md/.json/.py` 迁到 `docs/` 与 `reconstruction/tools/`，然后 `git rm -r --cached local-data` |
| 12/07 冻结后 | 再讨论路线 C；如果磁盘/克隆速度不痛，就别做 |

## 4｜需要队长决策的三件事

1. **路线选 A / B / C？** 我建议 B。
2. **`local-data/` 里的文本（交接单、量法脚本）要不要迁出？** 迁出后门槛可 100% 满足；不迁则只能"实质满足"。
3. **历史里的资产要不要重写？** 涉及全员重克隆，建议赛后再议。

## 5｜顺带提醒（与清理同源的风险）

- 新分支的 `reconstruction/build_fullbody_layered_avatar.py` 生成物默认写到 `outputs/`，已在 `.gitignore`；请确认不会被 `-f` 加进来。
- 6 件分层资产包（`fixture-layered-01`）**同样不入库**：走内部渠道，仓库只放 manifest 模板与哈希（见 [`layered-6-manifest-template.md`](layered-6-manifest-template.md)）。
- 个人影像（环拍视频、头部近景）按门槛属于"严禁跟踪"，且涉及肖像，建议连 Issue 附件都不要放。