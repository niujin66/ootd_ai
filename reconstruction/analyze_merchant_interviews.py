# -*- coding: utf-8 -*-
"""小店主访谈纪要自动汇总（A-5 / 原 L-3）。

读取 docs/v2-ecommerce/interviews/records/*.json，产出：
  - interview-summary.md   聚合结论（可直接进测试文档/答辩材料）
  - interview-summary.json 原始聚合数据

用法：
  python reconstruction/analyze_merchant_interviews.py docs/v2-ecommerce/interviews/records
  python reconstruction/analyze_merchant_interviews.py --demo      # 用样例数据跑通流程
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

DEFAULT_DIR = Path("docs/v2-ecommerce/interviews/records")
OUT_MD = Path("docs/v2-ecommerce/interviews/interview-summary.md")
OUT_JSON = Path("docs/v2-ecommerce/interviews/interview-summary.json")

SAMPLE = [
    dict(shop_code="店 #S1", date="2026-12-29", channel="校内文创（线下）",
         consent="allow_anonymous_quote", category="校园文创 T 恤/帆布袋",
         avg_price_cny=89, monthly_new_skus=6,
         new_sku_cost=dict(hours=2.5, cny=180, note="含拍摄+修图+详情页"),
         return_rate_pct=12, return_reasons=["尺码不合身", "色差", "版型与预期不符"],
         demo_feedback=dict(praise="能换身材看效果", blocker="袖口穿模明显"),
         pricing_tier="B", pricing_note="单件 5 元内可接受", metrics_interest=["浏览量", "试穿转化率"],
         willing_to_pilot=True, verbatim="省掉请模特，一个月能多上两款。"),
    dict(shop_code="店 #S2", date="2026-12-29", channel="淘宝小店",
         consent="allow_anonymous_quote", category="女装基础款",
         avg_price_cny=129, monthly_new_skus=12,
         new_sku_cost=dict(hours=4.0, cny=320, note="模特+场地摊销"),
         return_rate_pct=25, return_reasons=["尺码不合身", "买家秀与实物不符", "面料手感"],
         demo_feedback=dict(praise="尺码提示有用", blocker="外套偏蓬、不像实物"),
         pricing_tier="C", pricing_note="按上新量打包更合适", metrics_interest=["退货率", "转化率"],
         willing_to_pilot=True, verbatim="退货一半是尺码，你们这个能省客服。"),
    dict(shop_code="店 #S3", date="2026-12-30", channel="线下独立店",
         consent="text_only", category="工装/通勤",
         avg_price_cny=259, monthly_new_skus=4,
         new_sku_cost=dict(hours=6.0, cny=600, note="外景拍摄"),
         return_rate_pct=8, return_reasons=["尺码不合身", "色差"],
         demo_feedback=dict(praise="能直接看搭配", blocker="深色衣服细节糊"),
         pricing_tier="B", pricing_note="单件 5-10 元可谈", metrics_interest=["浏览量"],
         willing_to_pilot=False, verbatim="先看别人用得怎么样。"),
]


def load_records(d: Path) -> list[dict]:
    rows = []
    for f in sorted(d.glob("*.json")):
        try:
            #  Windows 记事本/PowerShell 存盘常带 BOM，用 utf-8-sig 兼容
            data = json.loads(f.read_text(encoding="utf-8-sig"))
        except Exception as e:
            print("跳过 %s：%s" % (f.name, e), file=sys.stderr)
            continue
        if not data.get("date"):
            print("跳过未填写记录：%s" % f.name, file=sys.stderr)
            continue
        rows.append(data)
    return rows


def summarize(rows: list[dict]) -> dict:
    hours = [r["new_sku_cost"]["hours"] for r in rows if r.get("new_sku_cost", {}).get("hours")]
    cost = [r["new_sku_cost"]["cny"] for r in rows if r.get("new_sku_cost", {}).get("cny")]
    rates = [r["return_rate_pct"] for r in rows if r.get("return_rate_pct") is not None]
    reasons = Counter()
    for r in rows:
        for x in r.get("return_reasons", [])[:3]:
            reasons[x] += 1
    tiers = Counter(r["pricing_tier"] for r in rows if r.get("pricing_tier"))
    blockers = [r["demo_feedback"]["blocker"] for r in rows if r.get("demo_feedback", {}).get("blocker")]
    praise = [r["demo_feedback"]["praise"] for r in rows if r.get("demo_feedback", {}).get("praise")]
    pilot = [r for r in rows if r.get("willing_to_pilot") is not None]
    return dict(
        shops=len(rows),
        new_sku_hours=dict(median=statistics.median(hours) if hours else None,
                           min=min(hours) if hours else None, max=max(hours) if hours else None),
        new_sku_cost_cny=dict(median=statistics.median(cost) if cost else None,
                              min=min(cost) if cost else None, max=max(cost) if cost else None),
        return_rate_pct=dict(median=statistics.median(rates) if rates else None,
                             min=min(rates) if rates else None, max=max(rates) if rates else None),
        return_reasons_top=reasons.most_common(5),
        pricing_tiers=dict(tiers),
        blockers=blockers,
        praise=praise,
        pilot_yes=sum(1 for r in pilot if r["willing_to_pilot"]),
        pilot_total=len(pilot),
    )


def render_md(s: dict, rows: list[dict], demo: bool, label: str = "") -> str:
    L = []
    simulated = bool(demo or label or any(r.get("simulated") for r in rows))
    if simulated:
        tag = label or "SAMPLE"
        L.append("> **%s（模拟/样例数据，非真实访谈）**：仅用于流程验证与情景假设，"
                 "**不可**作为访谈证据引用，也不得写入验收材料的「已完成访谈」口径。\n" % tag)
    L.append("# 小店主访谈汇总\n")
    L.append("访谈样本：**%d 家**（%s）\n" % (
        s["shops"], "、".join(r["shop_code"] for r in rows)))
    L.append("## 一、上新成本\n")
    h, c = s["new_sku_hours"], s["new_sku_cost_cny"]
    if h["median"] is not None:
        L.append("- 单件上新耗时：中位 **%.1f h**（区间 %.1f–%.1f h）" % (h["median"], h["min"], h["max"]))
    if c["median"] is not None:
        L.append("- 单件上新成本：中位 **¥%.0f**（区间 ¥%.0f–¥%.0f）" % (c["median"], c["min"], c["max"]))
    L.append("")
    L.append("## 二、退货\n")
    rr = s["return_rate_pct"]
    if rr["median"] is not None:
        L.append("- 退货率：中位 **%.0f%%**（区间 %.0f%%–%.0f%%）" % (rr["median"], rr["min"], rr["max"]))
    if s["return_reasons_top"]:
        L.append("- 退货原因提及次数：" + "，".join("%s %d 次" % (k, v) for k, v in s["return_reasons_top"]))
    L.append("")
    L.append("## 三、定价接受度\n")
    if s["pricing_tiers"]:
        names = {"A": "≥10 元/件", "B": "5–10 元/件", "C": "2–5 元/件", "D": "<2 元/件或拒绝"}
        L.append("| 档位 | 含义 | 家数 |")
        L.append("|---|---|---|")
        for k in "ABCD":
            if k in s["pricing_tiers"]:
                L.append("| %s | %s | %d |" % (k, names[k], s["pricing_tiers"][k]))
    L.append("")
    L.append("## 四、3D 模型观感\n")
    for p in s["praise"]:
        L.append("- 认可：%s" % p)
    for b in s["blockers"]:
        L.append("- **最不能接受**：%s" % b)
    L.append("")
    L.append("## 五、试点意愿\n")
    if s["pilot_total"]:
        L.append("- 愿意免费试点 1–2 件：**%d / %d 家**" % (s["pilot_yes"], s["pilot_total"]))
    L.append("")
    L.append("## 六、逐店摘要\n")
    for r in rows:
        L.append("- **%s**（%s，客单 ¥%s，月上新 %s）：%s" % (
            r["shop_code"], r.get("channel") or "—", r.get("avg_price_cny") or "—",
            r.get("monthly_new_skus") or "—", r.get("verbatim") or "（无原话）"))
    L.append("")
    L.append("> 口径：以上为访谈对象的主观表述与现场演示反馈，样本量小，不做统计推断；"
             "对外引用需遵守归档规范（不出现店铺名与联系方式）。")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("records", nargs="?", type=Path, default=DEFAULT_DIR)
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--out-md", type=Path, default=OUT_MD)
    ap.add_argument("--out-json", type=Path, default=OUT_JSON)
    ap.add_argument("--label", default="", help="强制页眉标签，如 SIMULATED")
    args = ap.parse_args()

    demo = args.demo
    rows = SAMPLE if demo else load_records(args.records)
    if not rows:
        print("没有可用记录（%s）。填完 records/*.json 后再跑，或用 --demo 验证流程。" % args.records,
              file=sys.stderr)
        return 1
    s = summarize(rows)
    s["demo"] = demo
    s["label"] = args.label
    md = render_md(s, rows, demo, args.label)
    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.write_text(md, encoding="utf-8")
    args.out_json.write_text(json.dumps(dict(summary=s, records=rows), ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
    print(md)
    print("已写入 %s / %s" % (args.out_md, args.out_json))
    return 0


if __name__ == "__main__":
    sys.exit(main())