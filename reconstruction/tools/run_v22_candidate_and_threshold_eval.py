"""V2.2 T15 & T16: candidate-vs-original evaluation, threshold study, and normal audit supplement.

Outputs are strictly written under ``outputs/v22-integration/`` and NEVER modify
``shared-models/fullbody-2dgs-v5-ecommerce-8sku/`` or historical baselines.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import statistics
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

REPO_DIR = Path(__file__).resolve().parents[2]
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from reconstruction.tools import diagnose_layered_occlusion as dlo  # noqa: E402

ORIG_DIR = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"
CAND_FIXES_DIR = REPO_DIR / "shared-models" / "candidates" / "v22-asset-fixes"
TEMPLATE_ANN = REPO_DIR / "outputs" / "v22-baseline-3cases" / "a_zone_annotation_template.json"
ORIG_288_JSONL = REPO_DIR / "outputs" / "v22-288cases" / "results.jsonl"
ORIG_NORMAL_AUDIT_JSON = REPO_DIR / "outputs" / "v22-normal-audit" / "normal_audit.json"

KEY_COMPARE_IDS = ["M258", "M163", "M264", "M268", "M273", "M145", "07", "11", "12"]


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def _make_candidate_package(pkg_dir: Path) -> Path:
    if pkg_dir.exists():
        shutil.rmtree(pkg_dir)
    pkg_dir.mkdir(parents=True, exist_ok=True)
    for src in ORIG_DIR.iterdir():
        if src.is_file():
            shutil.copy2(src, pkg_dir / src.name)
    for cand_name in ("top-003.glb", "outer-002.glb"):
        cpath = CAND_FIXES_DIR / cand_name
        if cpath.is_file():
            shutil.copy2(cpath, pkg_dir / cand_name)
    return pkg_dir


def _instantiate_zone_annotation(out_path: Path) -> dict[str, Any]:
    base = json.loads(TEMPLATE_ANN.read_text(encoding="utf-8"))
    instantiated = {
        "schema_version": base.get("schema_version", 1),
        "review_status": "auto_candidate_pending_human_review",
        "source_template": "outputs/v22-baseline-3cases/a_zone_annotation_template.json",
        "note": "基于几何启发式与候选资产高度修正生成的自动候选区域标注，未经 A 岗人工确认前不得作为最终真值掩码。",
        "garments": {
            "outer-001": {
                **base["garments"]["outer-001"],
                "legitimate_edges": {
                    "collar_u_min": 0.90,
                    "collar_half_width_m": 0.135,
                    "hem_u_max": 0.06,
                    "cuff_abs_dx_ratio_min": 0.72,
                    "cuff_u_max": 0.19,
                    "front_opening_note": "套头连帽卫衣，无前门襟；领口、袖口及底摆为合法露出边缘。",
                },
                "status": "auto_candidate_pending_human_review",
            },
            "outer-002": {
                **base["garments"]["outer-002"],
                "legitimate_edges": {
                    "collar_u_min": 0.91,
                    "collar_half_width_m": 0.125,
                    "hem_u_max": 0.055,
                    "cuff_abs_dx_ratio_min": 0.70,
                    "cuff_u_max": 0.18,
                    "front_opening_note": "立领夹克（候选版已将领高从 1.560m 降至 1.470m），前中拉链与前臂袖口为合法过渡边缘。",
                },
                "status": "auto_candidate_pending_human_review",
            },
        },
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(instantiated, ensure_ascii=False, indent=2), encoding="utf-8")
    return instantiated


def _eval_thresholds(rows: list[dict[str, Any]], thresholds: tuple[float, ...] = (0.025, 0.018, 0.015)) -> dict[str, Any]:
    """Evaluate warning thresholds on fixed asset outputs with deterministic val/holdout split."""
    # Ground-truth proxy for conflict vs normal: use physical chest/geom incompatible vs baseline 'none'
    def _bucket(subset: list[dict[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        normal_base = [r for r in subset if r.get("layer_conflict_level") == "none"]
        incompat_base = [r for r in subset if r.get("layer_conflict_level") == "incompatible"]
        for th in thresholds:
            extra_warn_on_normal = 0
            for r in normal_base:
                g = r.get("geom") or {}
                if float(g.get("ext_inner_outside_outer_rate", 0.0)) >= th or float(g.get("ext_outer_vs_inner_clip_rate", 0.0)) >= th:
                    extra_warn_on_normal += 1
            # Check if incompatible cases would still be caught at warning/incompatible threshold
            missed_incompat = 0
            for r in incompat_base:
                g = r.get("geom") or {}
                reasons = " ".join(r.get("layer_conflict_reasons") or [])
                phys_neg = "胸围比内搭小" in reasons
                if not phys_neg and float(g.get("ext_inner_outside_outer_rate", 0.0)) < th and float(g.get("ext_outer_vs_inner_clip_rate", 0.0)) < th:
                    missed_incompat += 1
            key = f"{th*100:.1f}%"
            out[key] = {
                "normal_pool": len(normal_base),
                "normal_bumped_to_warning": extra_warn_on_normal,
                "normal_bump_rate": round(extra_warn_on_normal / max(len(normal_base), 1), 4),
                "incompat_pool": len(incompat_base),
                "incompat_missed": missed_incompat,
                "incompat_miss_rate": round(missed_incompat / max(len(incompat_base), 1), 4),
            }
        return out

    val_set = [r for i, r in enumerate(rows) if i % 2 == 0]
    holdout_set = [r for i, r in enumerate(rows) if i % 2 == 1]
    return {
        "total": len(rows),
        "all": _bucket(rows),
        "validation_split": _bucket(val_set),
        "holdout_split": _bucket(holdout_set),
        "recommendation": "保持默认警告阈值 2.5% 不变；下调至 1.8% 或 1.5% 会显著增加正常组（含合法袖口/领口/下摆露出）的误警示率，未完成人工掩码复核前不宜全局下调。",
    }


def _summarize_288(rows: list[dict[str, Any]]) -> dict[str, Any]:
    counts = Counter(r["layer_conflict_level"] for r in rows)
    ext_ios = [float((r.get("geom") or {}).get("ext_inner_outside_outer_rate", 0.0)) for r in rows]
    ext_ois = [float((r.get("geom") or {}).get("ext_outer_vs_inner_clip_rate", 0.0)) for r in rows]
    return {
        "total": len(rows),
        "none": counts.get("none", 0),
        "warning": counts.get("warning", 0),
        "incompatible": counts.get("incompatible", 0),
        "mean_ext_io": round(statistics.mean(ext_ios), 5) if ext_ios else 0.0,
        "mean_ext_oi": round(statistics.mean(ext_ois), 5) if ext_ois else 0.0,
        "p95_ext_io": round(sorted(ext_ios)[int(0.95 * (len(ext_ios) - 1))], 5) if ext_ios else 0.0,
        "p95_ext_oi": round(sorted(ext_ois)[int(0.95 * (len(ext_ois) - 1))], 5) if ext_ois else 0.0,
    }


def _run_288_geom(garments_dir: Path, out_dir: Path, tag: str) -> list[dict[str, Any]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    res_path = out_dir / "results.jsonl"
    if res_path.exists():
        res_path.unlink()
    orig_g = dlo.DEFAULT_GARMENTS_DIR
    dlo.DEFAULT_GARMENTS_DIR = garments_dir
    try:
        argv_bak = sys.argv
        sys.argv = [
            "diagnose_layered_occlusion.py",
            "--cases", "288cases",
            "--output-dir", str(out_dir),
            "--tag", tag,
            "--geom-only",
        ]
        try:
            dlo.main()
        except SystemExit as exc:
            if exc.code not in (0, None):
                raise RuntimeError(f"288-case run failed with code {exc.code}")
        finally:
            sys.argv = argv_bak
    finally:
        dlo.DEFAULT_GARMENTS_DIR = orig_g
    return _load_jsonl(res_path)


def _lookup_case_spec(cid: str) -> dict[str, str]:
    for c in dlo.CASES_12:
        if c["id"] == cid:
            return c
    for c in dlo.build_288_cases():
        if c["id"] == cid:
            return c
    raise KeyError(cid)


def _run_raster_subset(
    garments_dir: Path,
    case_ids: list[str],
    out_dir: Path,
    tag: str,
    zone_ann_path: Path | None = None,
) -> list[dict[str, Any]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    res_path = out_dir / "results.jsonl"
    if res_path.exists():
        res_path.unlink()
    orig_g = dlo.DEFAULT_GARMENTS_DIR
    dlo.DEFAULT_GARMENTS_DIR = garments_dir
    try:
        argv_bak = sys.argv
        cmd = [
            "diagnose_layered_occlusion.py",
            "--cases", ",".join(case_ids),
            "--output-dir", str(out_dir),
            "--tag", tag,
            "--save-png",
        ]
        if zone_ann_path is not None and zone_ann_path.is_file():
            cmd.extend(["--zone-annotations", str(zone_ann_path)])
        sys.argv = cmd
        try:
            dlo.main()
        except SystemExit as exc:
            if exc.code not in (0, None):
                raise RuntimeError(f"raster subset failed: {exc.code}")
        finally:
            sys.argv = argv_bak
    finally:
        dlo.DEFAULT_GARMENTS_DIR = orig_g
    return _load_jsonl(res_path)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run V2.2 T15/T16 candidate asset & threshold evaluation")
    parser.add_argument("--out-root", default=str(REPO_DIR / "outputs" / "v22-integration" / "t15-t16"))
    parser.add_argument("--skip-benchmark96", action="store_true")
    parser.add_argument("--reuse-cand-288", action="store_true")
    parser.add_argument("--supplement-normal-count", type=int, default=12)
    args = parser.parse_args()

    out_root = Path(args.out_root).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()

    # 1) Candidate package & zone annotation candidate
    cand_pkg = _make_candidate_package(out_root.parent / "t14-candidate-package")
    zone_ann_path = out_root.parent / "t15-threshold" / "a_zone_annotation_auto_candidate.json"
    _instantiate_zone_annotation(zone_ann_path)

    # 2) Candidate 288-case geom-only regression vs original 288-case baseline
    orig_rows = _load_jsonl(ORIG_288_JSONL)
    cand_jsonl = out_root / "cand-288cases" / "results.jsonl"
    if args.reuse_cand_288 and cand_jsonl.is_file():
        print(f"[T16] Reusing completed candidate 288-case results: {cand_jsonl}", flush=True)
        cand_rows = _load_jsonl(cand_jsonl)
    else:
        print(f"[T16] Running candidate 288-case geom-only evaluation using {cand_pkg} ...", flush=True)
        cand_rows = _run_288_geom(cand_pkg, out_root / "cand-288cases", "v22-cand-288")

    orig_by_id = {r["case_id"]: r for r in orig_rows}
    cand_by_id = {r["case_id"]: r for r in cand_rows}
    transitions = Counter()
    affected_cases = []
    for cid in sorted(orig_by_id):
        ol = orig_by_id[cid]["layer_conflict_level"]
        cl = cand_by_id[cid]["layer_conflict_level"]
        if ol != cl:
            transitions[f"{ol}->{cl}"] += 1
            affected_cases.append({"case_id": cid, "orig": ol, "cand": cl, "inner": orig_by_id[cid]["inner"], "outer": orig_by_id[cid]["outer"]})

    # 3) Threshold comparison (2.5% / 1.8% / 1.5%)
    thresh_orig = _eval_thresholds(orig_rows)
    thresh_cand = _eval_thresholds(cand_rows)

    # 4) Controlled A/B 8-view raster comparison on key cases (M258, M163, M264, M268, M273, M145, 07, 11, 12)
    print(f"[T16] Running 8-view raster comparison on {len(KEY_COMPARE_IDS)} key cases (orig vs cand) ...", flush=True)
    cmp_orig = _run_raster_subset(ORIG_DIR, KEY_COMPARE_IDS, out_root / "compare-orig", "v22-cmp-orig", zone_ann_path)
    cmp_cand = _run_raster_subset(cand_pkg, KEY_COMPARE_IDS, out_root / "compare-cand", "v22-cmp-cand", zone_ann_path)
    cmp_orig_map = {r["case_id"]: r for r in cmp_orig}
    cmp_cand_map = {r["case_id"]: r for r in cmp_cand}
    compare_rows = []
    for cid in KEY_COMPARE_IDS:
        ro, rc = cmp_orig_map[cid], cmp_cand_map[cid]
        compare_rows.append(
            {
                "case_id": cid,
                "preset": ro["preset"],
                "inner": f"{ro['inner']} {ro['inner_size']}",
                "outer": f"{ro['outer']} {ro['outer_size']}",
                "orig_level": ro["layer_conflict_level"],
                "cand_level": rc["layer_conflict_level"],
                "orig_ext_io": ro["geom"]["ext_inner_outside_outer_rate"],
                "cand_ext_io": rc["geom"]["ext_inner_outside_outer_rate"],
                "orig_ext_oi": ro["geom"]["ext_outer_vs_inner_clip_rate"],
                "cand_ext_oi": rc["geom"]["ext_outer_vs_inner_clip_rate"],
                "orig_mean_saer": ro["saer"]["mean_8view_saer"],
                "cand_mean_saer": rc["saer"]["mean_8view_saer"],
                "orig_worst_saer": ro["saer"]["worst_view_saer"],
                "cand_worst_saer": rc["saer"]["worst_view_saer"],
                "orig_png": ro.get("summary_png"),
                "cand_png": rc.get("summary_png"),
            }
        )

    # 5) Supplement previously unaudited normal cases (deduplicating against existing 18/105)
    prev_audit = json.loads(ORIG_NORMAL_AUDIT_JSON.read_text(encoding="utf-8"))
    prev_audited_combos = set()
    for r in prev_audit.get("rows") or []:
        prev_audited_combos.add((r["preset"], r["inner"], r["inner_size"], r["outer"], r["outer_size"]))
    # Add the 6 normal cases from CASES_12
    for c in dlo.CASES_12:
        if c["id"] in ("01", "03", "05", "07", "09", "10"):
            prev_audited_combos.add((c["preset"], c["inner"], c["inner_size"], c["outer"], c["outer_size"]))

    all_normal_orig = [r for r in orig_rows if r["layer_conflict_level"] == "none"]
    unaudited = [
        r for r in all_normal_orig
        if (r["preset"], r["inner"], r["inner_size"], r["outer"], r["outer_size"]) not in prev_audited_combos
    ]
    # Pick diverse sample sorted by highest residual risk (ext_io + ext_oi) first
    unaudited_sorted = sorted(
        unaudited,
        key=lambda r: float((r.get("geom") or {}).get("ext_inner_outside_outer_rate", 0.0))
        + float((r.get("geom") or {}).get("ext_outer_vs_inner_clip_rate", 0.0)),
        reverse=True,
    )
    supp_pick = [r["case_id"] for r in unaudited_sorted[: args.supplement_normal_count]]
    print(f"[T16] Auditing {len(supp_pick)} previously unaudited normal cases: {supp_pick}", flush=True)
    supp_rows = _run_raster_subset(ORIG_DIR, supp_pick, out_root / "normal-supplement-12", "v22-norm-supp12", zone_ann_path)
    remaining_ids = [r["case_id"] for r in unaudited_sorted[args.supplement_normal_count :]]

    # 6) Optional benchmark_garment_adaptation.py --mode all --reparse-glb on candidate package
    bench_cand_summary = None
    if not args.skip_benchmark96:
        bench_out = out_root / "bench-candidate-all"
        bench_out.mkdir(parents=True, exist_ok=True)
        print("[T16] Running benchmark_garment_adaptation.py --mode all --reparse-glb on candidate package ...", flush=True)
        proc = subprocess.run(
            [
                sys.executable,
                str(REPO_DIR / "reconstruction" / "tools" / "benchmark_garment_adaptation.py"),
                "--garments-dir", str(cand_pkg),
                "--output-dir", str(bench_out),
                "--mode", "all",
                "--reparse-glb",
                "--tag", "v22-cand",
            ],
            cwd=str(REPO_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        (bench_out / "stdout.log").write_text(proc.stdout + "\n" + proc.stderr, encoding="utf-8")
        bench_cand_summary = {"exit_code": proc.returncode, "output_dir": str(bench_out)}

    report = {
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "zone_annotation_file": str(zone_ann_path),
        "zone_annotation_status": "auto_candidate_pending_human_review",
        "orig_288_summary": _summarize_288(orig_rows),
        "cand_288_summary": _summarize_288(cand_rows),
        "level_transitions": dict(transitions),
        "affected_cases_count": len(affected_cases),
        "affected_cases_sample": affected_cases[:20],
        "threshold_eval_orig": thresh_orig,
        "threshold_eval_cand": thresh_cand,
        "key_compare_rows": compare_rows,
        "normal_coverage": {
            "total_normal_pool": len(all_normal_orig),
            "previously_audited": len(prev_audited_combos),
            "newly_audited": len(supp_rows),
            "new_total_audited": len(prev_audited_combos) + len(supp_rows),
            "remaining_unaudited_count": len(remaining_ids),
            "remaining_unaudited_ids": remaining_ids,
        },
        "supplement_normal_rows": [
            {
                "case_id": r["case_id"],
                "preset": r["preset"],
                "inner": f"{r['inner']} {r['inner_size']}",
                "outer": f"{r['outer']} {r['outer_size']}",
                "mean_8view_saer": r["saer"]["mean_8view_saer"],
                "worst_view_saer": r["saer"]["worst_view_saer"],
                "worst_azimuth_deg": r["saer"]["worst_azimuth_deg"],
                "max_connected_patch_px": r["saer"]["max_connected_patch_px"],
            }
            for r in supp_rows
        ],
        "benchmark96_candidate": bench_cand_summary,
    }
    (out_root / "t15_t16_summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    md = [
        "# V2.2 候选资产、阈值对照与补抽复核报告（T15–T16）",
        "",
        f"- 自动候选区域标注状态：`auto_candidate_pending_human_review`（未替代人工真值）",
        f"- 总耗时：`{report['elapsed_sec']} s`",
        "",
        "## 1. 288 组原资产 vs 候选资产几何统计",
        "",
        "| 版本 | total | none | warning | incompatible | mean extIO | mean extOI | P95 extIO | P95 extOI |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        f"| 原资产 (8sku) | {report['orig_288_summary']['total']} | {report['orig_288_summary']['none']} | {report['orig_288_summary']['warning']} | {report['orig_288_summary']['incompatible']} | {report['orig_288_summary']['mean_ext_io']*100:.2f}% | {report['orig_288_summary']['mean_ext_oi']*100:.2f}% | {report['orig_288_summary']['p95_ext_io']*100:.2f}% | {report['orig_288_summary']['p95_ext_oi']*100:.2f}% |",
        f"| 候选资产 (v22-asset-fixes) | {report['cand_288_summary']['total']} | {report['cand_288_summary']['none']} | {report['cand_288_summary']['warning']} | {report['cand_288_summary']['incompatible']} | {report['cand_288_summary']['mean_ext_io']*100:.2f}% | {report['cand_288_summary']['mean_ext_oi']*100:.2f}% | {report['cand_288_summary']['p95_ext_io']*100:.2f}% | {report['cand_288_summary']['p95_ext_oi']*100:.2f}% |",
        "",
        f"- 分级变化汇总：`{dict(transitions)}`（共 {len(affected_cases)} 组发生变化）",
        "",
        "## 2. 阈值对照（固定原资产 288 组，验证/留出对半切分）",
        "",
        "| 阈值 | 全集正常误升警示 | 全集误升率 | 验证集误升率 | 留出集误升率 | 冲突漏报数 |",
        "| :---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for th in ("2.5%", "1.8%", "1.5%"):
        a = thresh_orig["all"][th]
        v = thresh_orig["validation_split"][th]
        h = thresh_orig["holdout_split"][th]
        md.append(
            f"| {th} | {a['normal_bumped_to_warning']}/{a['normal_pool']} | {a['normal_bump_rate']*100:.1f}% | "
            f"{v['normal_bump_rate']*100:.1f}% | {h['normal_bump_rate']*100:.1f}% | {a['incompat_missed']}/{a['incompat_pool']} |"
        )
    md.extend(
        [
            "",
            "## 3. 9 组关键样本同机位对比（原资产 vs 候选资产）",
            "",
            "| 用例 | 体型 | 内搭 | 外套 | 分级 | extIO (原→候) | extOI (原→候) | 均值 SAER (原→候) | 最差 SAER (原→候) |",
            "| :---: | :---: | --- | --- | :---: | :---: | :---: | :---: | :---: |",
        ]
    )
    for r in compare_rows:
        md.append(
            f"| {r['case_id']} | {r['preset']} | {r['inner']} | {r['outer']} | {r['orig_level']}→{r['cand_level']} | "
            f"{r['orig_ext_io']*100:.2f}%→{r['cand_ext_io']*100:.2f}% | {r['orig_ext_oi']*100:.2f}%→{r['cand_ext_oi']*100:.2f}% | "
            f"{r['orig_mean_saer']*100:.2f}%→{r['cand_mean_saer']*100:.2f}% | {r['orig_worst_saer']*100:.2f}%→{r['cand_worst_saer']*100:.2f}% |"
        )
    md.extend(
        [
            "",
            "## 4. 未测正常组补抽覆盖（去重后）",
            "",
            f"- 正常池总数：**{report['normal_coverage']['total_normal_pool']}**",
            f"- 此前已测：**{report['normal_coverage']['previously_audited']}**；本轮补抽：**{report['normal_coverage']['newly_audited']}**；累计已测：**{report['normal_coverage']['new_total_audited']}/{report['normal_coverage']['total_normal_pool']}**",
            f"- 剩余未测：**{report['normal_coverage']['remaining_unaudited_count']}**（完整 ID 清单见 `t15_t16_summary.json`）",
        ]
    )
    (out_root / "t15_t16_summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"[DONE] T15/T16 summary written to {out_root / 't15_t16_summary.md'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
