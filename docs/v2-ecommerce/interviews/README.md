# 小店主访谈：归档规范、执行清单与自动汇总（A-5）

> 对应 `docs/sprint-tasks-20261221-v2-ecommerce.md` 的 **A-5**（承接原 `L-3`）：主责 1–2 家小店主访谈，C 岗协助 1 家，**12/31 前**归档。
> 访谈提纲与记录表见 [`merchant-interview-kit.md`](merchant-interview-kit.md)。本文件补的是**执行流程、归档规范与自动汇总**。

## 一、15 分钟现场流程（照着做即可）

| 分钟 | 动作 | 产出 |
|---|---|---|
| 0–1 | 说明用途，确认**授权范围**（仅文字纪要 / 允许匿名引用 / 允许拍照） | `consent` 字段 |
| 1–3 | 店主自述：主营品类、客单价、月上新量、单件上新拍摄耗时与成本 | 前 4 个字段 |
| 3–6 | 退货：大致退货率、主要退货原因（挑 3 个并排序） | `return_reasons` 列表 |
| 6–9 | **现场演示**：手机打开商城 → 切 S/M/L → 新旧混搭 → 尺码提示 → AI 推荐 | `demo_feedback` |
| 9–12 | 店主观感：最认可的一点、**最不能接受的一个缺陷** | `praise` / `blocker` |
| 12–14 | 定价接受度（A/B/C/D + 理由）、最关心的后台指标、是否愿意免费试点 1–2 件 | `pricing_tier` / `willing_to_pilot` |
| 14–15 | 复述关键结论请店主确认，约定后续联系方式 | `verbatim`（1–2 句原话） |

**演示前检查**（现场失败一次就够毁掉访谈）：

1. 手机装最新 Release APK，**提前离线跑一遍**（无网也能切人台、试穿）；
2. 准备 8 件商品全在本地目录，别依赖现场 WiFi；
3. 备一台笔记本跑 Web 商家工作台（可选，店主更关心 C 端效果就先只演手机）；
4. 演示前把手机调成**大字号 + 高对比**，顺便展示无障碍适配。

## 二、归档规范（合规红线）

- **个人影像、店主面容、店铺门头照不入库**；只归档**经授权的文字纪要**。拍照仅用于内部核对，存放在团队共享盘，不进 Git。
- 店铺名默认脱敏为 `店 #1 / 店 #2 / 店 #3`，真实名称与联系方式只写在内部台账（不入库）。
- 每条记录必须填写 `consent` 字段；未授权的记录不得引用原话。
- 结论对外只写聚合结果（如"3 家中 2 家认为单件上新成本超过 200 元"），不写可反推到具体店铺的信息。

## 三、记录格式：`records/merchant-XX.json`

访谈结束后按 [`records/merchant-01.json`](records/merchant-01.json) 的字段填写（三份模板已放好）。字段与执行包表格一一对应，便于机器汇总。

```json
{
  "shop_code": "店 #1",
  "date": "2026-12-29",
  "channel": "校内文创店（线下）",
  "consent": "allow_anonymous_quote",
  "category": "校园文创 T 恤 / 帆布袋",
  "avg_price_cny": 89,
  "monthly_new_skus": 6,
  "new_sku_cost": { "hours": 2.5, "cny": 180, "note": "含拍摄+修图+详情页" },
  "return_rate_pct": 12,
  "return_reasons": ["尺码不合身", "色差", "版型与预期不符"],
  "demo_feedback": { "praise": "手机上能换身材看效果", "blocker": "袖口穿模明显" },
  "pricing_tier": "B",
  "pricing_note": "单件 5 元以内可接受，按上新量打包更合适",
  "metrics_interest": ["浏览量", "试穿转化率"],
  "willing_to_pilot": true,
  "verbatim": "要是能省掉请模特这一步，我一个月能多上两款。"
}
```

`pricing_tier` 取值：`A`（≥10 元/件）、`B`（5–10 元/件）、`C`（2–5 元/件）、`D`（<2 元/件或拒绝）。

## 四、一键汇总

```bash
python reconstruction/analyze_merchant_interviews.py docs/v2-ecommerce/interviews/records
```

输出（同时写盘）：

- `docs/v2-ecommerce/interviews/interview-summary.md` —— 可直接进《项目测试文档》/答辩材料的聚合结论；
- `docs/v2-ecommerce/interviews/interview-summary.json` —— 原始聚合数据。

汇总内容：样本数、上新成本中位数与区间、退货原因 Top3 及提及次数、定价档位分布、缺陷归类、试点意愿比例。

> 脚本支持 `--demo`：用内置样例数据跑通流程（输出会标注 `SAMPLE`，**不可**当作真实访谈结果引用）。

## 五、当前状态

- 执行包、三份记录模板、汇总脚本已就绪；
- **尚未实地访谈**——这一步必须由人完成（A 岗本人 1–2 家，C 岗协助 1 家）；
- 访谈回来后：填 `records/*.json` → 跑一次汇总 → 把 `interview-summary.md` 发给队长归档。
