#!/usr/bin/env python3
"""Analyze OOTD 2.0 e-commerce crossover user-study responses (stdlib only).

Refuses to emit fabricated metrics when the input CSV has zero real rows.
"""

from __future__ import annotations

import argparse
import csv
import math
import statistics
import sys
from collections import Counter
from pathlib import Path

REQUIRED_COLUMNS = (
    "participant_id",
    "order_group",
    "body_preset_used",
    "age_group",
    "monthly_online_clothes_orders",
    "baseline_time_sec",
    "ootd_time_sec",
    "baseline_size_confidence_1_5",
    "ootd_size_confidence_1_5",
    "baseline_return_anxiety_1_5",
    "ootd_return_anxiety_1_5",
    "baseline_silhouette_correct_0_1",
    "ootd_silhouette_correct_0_1",
    "mixmatch_usefulness_1_5",
    "nps_0_10",
    "top_defect_note",
)


def _paired_t(diffs: list[float]) -> float | None:
    n = len(diffs)
    if n < 2:
        return None
    sd = statistics.stdev(diffs)
    if sd == 0:
        return None
    return statistics.mean(diffs) / (sd / math.sqrt(n))


def _load_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError("CSV 缺少表头行")
        missing = [c for c in REQUIRED_COLUMNS if c not in reader.fieldnames]
        if missing:
            raise ValueError(f"CSV 缺少必需列: {', '.join(missing)}")
        rows = [
            {k: (v or "").strip() for k, v in row.items()}
            for row in reader
            if any((v or "").strip() for v in row.values())
        ]
    return rows


def _fmt_num(val: float | None, digits: int = 2) -> str:
    return "N/A" if val is None else f"{val:.{digits}f}"


def _build_report(rows: list[dict[str, str]], source_name: str) -> str:
    n = len(rows)
    groups = Counter(r["order_group"].upper() for r in rows)
    presets = Counter(r["body_preset_used"] for r in rows)

    base_t = [float(r["baseline_time_sec"]) for r in rows]
    ootd_t = [float(r["ootd_time_sec"]) for r in rows]
    diff_t = [o - b for b, o in zip(base_t, ootd_t)]

    base_conf = [float(r["baseline_size_confidence_1_5"]) for r in rows]
    ootd_conf = [float(r["ootd_size_confidence_1_5"]) for r in rows]
    diff_conf = [o - b for b, o in zip(base_conf, ootd_conf)]

    base_anx = [float(r["baseline_return_anxiety_1_5"]) for r in rows]
    ootd_anx = [float(r["ootd_return_anxiety_1_5"]) for r in rows]
    diff_anx = [o - b for b, o in zip(base_anx, ootd_anx)]

    base_acc = [int(float(r["baseline_silhouette_correct_0_1"])) for r in rows]
    ootd_acc = [int(float(r["ootd_silhouette_correct_0_1"])) for r in rows]
    diff_acc = [float(o - b) for b, o in zip(base_acc, ootd_acc)]

    mix_use = [float(r["mixmatch_usefulness_1_5"]) for r in rows]
    nps_scores = [int(float(r["nps_0_10"])) for r in rows]

    promoters = sum(1 for s in nps_scores if s >= 9)
    passives = sum(1 for s in nps_scores if 7 <= s <= 8)
    detractors = sum(1 for s in nps_scores if s <= 6)
    nps_value = (promoters - detractors) / n * 100.0

    defects = [r["top_defect_note"] for r in rows if r["top_defect_note"]]

    lines = [
        "# 衣序 2.0 · 网购试衣交叉对照测评统计摘要",
        "",
        f"- **原始数据文件**：`{source_name}`",
        f"- **有效样本数**：`N = {n}`",
        f"- **分组均衡性**：`AB = {groups.get('AB', 0)}` / `BA = {groups.get('BA', 0)}`",
        "- **选用人台分布**：" + ", ".join(f"`{k}: {v}`" for k, v in presets.most_common()),
        "",
        "## 一、核心指标配对对比（实验组 衣序 2.0 − 对照组 图文页）",
        "",
        "| 指标 | 对照组均值 (中位) | 实验组均值 (中位) | 平均差值 (Δ) | 配对 t 统计量 |",
        "| :--- | :---: | :---: | :---: | :---: |",
        f"| 选款选码耗时 (秒) | {_fmt_num(statistics.mean(base_t))} ({_fmt_num(statistics.median(base_t))}) | {_fmt_num(statistics.mean(ootd_t))} ({_fmt_num(statistics.median(ootd_t))}) | {_fmt_num(statistics.mean(diff_t))} | {_fmt_num(_paired_t(diff_t))} |",
        f"| 选码把握度 (1–5 分) | {_fmt_num(statistics.mean(base_conf))} ({_fmt_num(statistics.median(base_conf))}) | {_fmt_num(statistics.mean(ootd_conf))} ({_fmt_num(statistics.median(ootd_conf))}) | {_fmt_num(statistics.mean(diff_conf))} | {_fmt_num(_paired_t(diff_conf))} |",
        f"| 退货/显臃肿焦虑 (1–5 分，越低越好) | {_fmt_num(statistics.mean(base_anx))} ({_fmt_num(statistics.median(base_anx))}) | {_fmt_num(statistics.mean(ootd_anx))} ({_fmt_num(statistics.median(ootd_anx))}) | {_fmt_num(statistics.mean(diff_anx))} | {_fmt_num(_paired_t(diff_anx))} |",
        f"| 轮廓判断准确率 (%) | {_fmt_num(sum(base_acc) / n * 100.0, 1)}% | {_fmt_num(sum(ootd_acc) / n * 100.0, 1)}% | {_fmt_num(statistics.mean(diff_acc) * 100.0, 1)} pp | {_fmt_num(_paired_t(diff_acc))} |",
        "",
        "## 二、新旧混搭实用度与 NPS 净推荐值",
        "",
        f"- **新旧衣混搭实用度（1–5 分）**：均值 `{_fmt_num(statistics.mean(mix_use))}`，中位数 `{_fmt_num(statistics.median(mix_use))}`",
        f"- **NPS 净推荐值**：`{_fmt_num(nps_value, 1)}`（推荐者 9–10 分：`{promoters}`，被动者 7–8 分：`{passives}`，贬损者 0–6 分：`{detractors}`）",
        "",
        "## 三、高频缺陷反馈（原始摘要）",
        "",
    ]
    if defects:
        for item, count in Counter(defects).most_common(10):
            lines.append(f"- {item}（`{count}` 人提及）")
    else:
        lines.append("- （无开放缺陷文本）")
    lines.append("")
    lines.append("> 注：配对 t 统计量供初步参考；正式竞赛报告应同步标注双尾显著性与实际样本量局限。")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="汇总衣序 2.0 网购试衣交叉对照测评 CSV 并输出 Markdown 统计摘要。"
    )
    parser.add_argument("--input", required=True, type=Path, help="真实作答 CSV 文件路径")
    parser.add_argument("--output", required=True, type=Path, help="输出的 Markdown 报告路径")
    args = parser.parse_args(argv)

    if not args.input.is_file():
        print(f"[错误] 找不到输入 CSV：{args.input}", file=sys.stderr)
        return 2

    try:
        rows = _load_rows(args.input)
    except ValueError as exc:
        print(f"[错误] {exc}", file=sys.stderr)
        return 2

    if not rows:
        print("尚未录入真实数据：输入 CSV 仅含表头（0 条有效样本），已中止生成统计报告。", file=sys.stderr)
        return 1

    report = _build_report(rows, args.input.name)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding="utf-8")
    print(f"已基于 {len(rows)} 条真实样本生成统计报告：{args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
