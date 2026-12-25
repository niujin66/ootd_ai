"""V2.3 B1: Full orig vs V2.3-candidate (outer-002 only) 96/24/288 regression + 105/105 normal raster.

Outputs strictly under ``outputs/v23-acceptance/stage2-regression/`` and NEVER
modifies ``shared-models/fullbody-2dgs-v5-ecommerce-8sku/`` or historical reports.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import shutil
import statistics
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO_DIR = Path(__file__).resolve().parents[2]
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from reconstruction.garment_adaptation import adapt_garment_glb  # noqa: E402
from reconstruction.tools import diagnose_layered_occlusion as dlo  # noqa: E402
from reconstruction.tools.layered_raster_eval import (  # noqa: E402
    ID_BODY,
    ID_INNER,
    ID_OUTER,
    build_default_camera,
    evaluate_layered_8view,
)

ORIG_DIR = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"
V23_CAND_DIR = REPO_DIR / "shared-models" / "candidates" / "v23-visual-fixes"
PREV_NORMAL_AUDIT = REPO_DIR / "outputs" / "v22-normal-audit" / "normal_audit.json"
PREV_SUPP12 = REPO_DIR / "outputs" / "v22-integration" / "t15-t16" / "normal-supplement-12" / "results.jsonl"


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def _make_v23_pkg(pkg_dir: Path) -> Path:
    if pkg_dir.exists():
        shutil.rmtree(pkg_dir)
    pkg_dir.mkdir(parents=True, exist_ok=True)
    for src in ORIG_DIR.iterdir():
        if src.is_file():
            shutil.copy2(src, pkg_dir / src.name)
    cand_glbs = sorted(V23_CAND_DIR.glob("*.glb"))
    if not cand_glbs:
        raise FileNotFoundError(f"候选目录缺少 GLB 文件：{V23_CAND_DIR}")
    for cg in cand_glbs:
        shutil.copy2(cg, pkg_dir / cg.name)
    return pkg_dir


def _run_288(garments_dir: Path, out_dir: Path, tag: str) -> list[dict[str, Any]]:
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
                raise RuntimeError(f"288-case failed: {exc.code}")
        finally:
            sys.argv = argv_bak
    finally:
        dlo.DEFAULT_GARMENTS_DIR = orig_g
    return _load_jsonl(res_path)


def _raster_worker(task: dict[str, Any]) -> dict[str, Any]:
    garments_dir = Path(task["garments_dir"])
    presets_raw = json.loads(dlo.DEFAULT_PRESETS_SPEC.read_text(encoding="utf-8"))["presets"]
    presets = {p["preset_id"]: p for p in presets_raw}
    catalog_raw = json.loads(dlo.DEFAULT_CATALOG_SPEC.read_text(encoding="utf-8"))["products"]
    products = {p["asset_id"]: p for p in catalog_raw}

    pid = task["preset"]
    iid, isz = task["inner"], task["inner_size"]
    oid, osz = task["outer"], task["outer_size"]
    b_raw = (REPO_DIR / presets[pid]["asset_file"]).read_bytes()
    in_raw = (garments_dir / f"{iid}.glb").read_bytes()
    out_raw = (garments_dir / f"{oid}.glb").read_bytes()

    in_all = products[iid]["size_chart"]
    out_all = products[oid]["size_chart"]
    in_b, _ = adapt_garment_glb(
        in_raw, b_raw, slot="inner_top",
        body_measurements=presets[pid], target_size=isz,
        target_size_chart=in_all[isz], reference_size_chart=in_all["M"],
        size_chart_all=in_all, reparse_final=True,
    )
    out_b, orep = adapt_garment_glb(
        out_raw, b_raw, slot="outerwear",
        body_measurements=presets[pid], target_size=osz,
        target_size_chart=out_all[osz], reference_size_chart=out_all["M"],
        size_chart_all=out_all, inner_garment_glb_bytes=in_b,
        inner_size_chart=in_all[isz], reparse_final=True,
    )
    bm = dlo._extract_mesh(b_raw, ID_BODY)
    im = dlo._extract_mesh(in_b, ID_INNER)
    om = dlo._extract_mesh(out_b, ID_OUTER)
    cam = build_default_camera(
        (bm.positions.min(axis=0).astype("float64"), bm.positions.max(axis=0).astype("float64")),
        include_bottom=False, width=140, height=188,
    )
    mv = evaluate_layered_8view(
        body_mesh=bm,
        inner_mesh=im,
        outer_mesh=om,
        bottom_mesh=None,
        camera=cam,
        title_label=task["case_id"],
        save_png_prefix=None,
    )
    return {
        "case_id": task["case_id"],
        "preset": pid,
        "inner": iid,
        "inner_size": isz,
        "outer": oid,
        "outer_size": osz,
        "layer_conflict_level": orep.layer_conflict_level,
        "mean_8view_saer": mv.mean_8view_saer,
        "worst_view_saer": mv.worst_view_saer,
        "worst_azimuth_deg": mv.worst_azimuth_deg,
        "worst_inner_saer": mv.worst_inner_saer,
        "worst_body_saer": mv.worst_body_saer,
        "max_connected_patch_px": mv.max_connected_patch_px,
    }


def _summarize_288(rows: list[dict[str, Any]]) -> dict[str, Any]:
    counts = Counter(r["layer_conflict_level"] for r in rows)
    by_outer: dict[str, dict[str, Any]] = {}
    grp = defaultdict(list)
    for r in rows:
        grp[r["outer"]].append(r)
    for oid, sub in sorted(grp.items()):
        c = Counter(r["layer_conflict_level"] for r in sub)
        by_outer[oid] = {
            "total": len(sub),
            "none": c.get("none", 0),
            "warning": c.get("warning", 0),
            "incompatible": c.get("incompatible", 0),
            "mean_ext_io": round(statistics.mean(float(r["geom"]["ext_inner_outside_outer_rate"]) for r in sub), 5),
            "mean_ext_oi": round(statistics.mean(float(r["geom"]["ext_outer_vs_inner_clip_rate"]) for r in sub), 5),
            "mean_obody": round(statistics.mean(float(r["geom"]["outer_vs_body_clip_rate"]) for r in sub), 5),
        }
    return {
        "total": len(rows),
        "none": counts.get("none", 0),
        "warning": counts.get("warning", 0),
        "incompatible": counts.get("incompatible", 0),
        "mean_ext_io": round(statistics.mean(float(r["geom"]["ext_inner_outside_outer_rate"]) for r in rows), 5),
        "mean_ext_oi": round(statistics.mean(float(r["geom"]["ext_outer_vs_inner_clip_rate"]) for r in rows), 5),
        "mean_obody": round(statistics.mean(float(r["geom"]["outer_vs_body_clip_rate"]) for r in rows), 5),
        "by_outer": by_outer,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run V2.3 B1 full regression and 105/105 normal raster audit")
    parser.add_argument("--out-root", default=str(REPO_DIR / "outputs" / "v23-acceptance" / "stage2-regression"))
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--reuse-heavy", action="store_true", help="Reuse existing bench-*/orig-288/cand-288 outputs when present")
    args = parser.parse_args()

    out_root = Path(args.out_root).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()

    cand_pkg = out_root / "v23-cand-pkg"
    if args.reuse_heavy and (cand_pkg / "outer-002.glb").is_file():
        print(f"[B1] Reusing existing {cand_pkg}", flush=True)
    else:
        cand_pkg = _make_v23_pkg(cand_pkg)

    # 1) 96/24/multilayer/ablation benchmark on orig & V2.3 candidate
    bench_summaries = {}
    for label, gdir in (("orig", ORIG_DIR), ("v23_cand", cand_pkg)):
        bout = out_root / f"bench-{label}"
        bout.mkdir(parents=True, exist_ok=True)
        m96 = bout / "matrix-96.json"
        if args.reuse_heavy and m96.is_file():
            print(f"[B1] Reusing existing bench-{label} ({m96.name})", flush=True)
            log_text = (bout / "stdout.log").read_text(encoding="utf-8", errors="replace") if (bout / "stdout.log").is_file() else ""
            bench_summaries[label] = {"exit_code": 0, "reused": True, "stdout_lines": log_text.strip().splitlines()[:4]}
            continue
        print(f"[B1] Running benchmark_garment_adaptation ({label}) ...", flush=True)
        proc = subprocess.run(
            [
                sys.executable,
                str(REPO_DIR / "reconstruction" / "tools" / "benchmark_garment_adaptation.py"),
                "--garments-dir", str(gdir),
                "--output-dir", str(bout),
                "--mode", "all",
                "--reparse-glb",
                "--tag", f"v23-{label}",
            ],
            cwd=str(REPO_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        (bout / "stdout.log").write_text(proc.stdout + "\n" + proc.stderr, encoding="utf-8")
        bench_summaries[label] = {"exit_code": proc.returncode, "reused": False, "stdout_lines": proc.stdout.strip().splitlines()[:4]}
        print(f"[B1] bench-{label} exit={proc.returncode}", flush=True)

    # 2) 288-case geom-only on orig & V2.3 candidate
    orig_288_path = out_root / "orig-288" / "results.jsonl"
    if args.reuse_heavy and orig_288_path.is_file():
        print(f"[B1] Reusing existing orig-288 ({orig_288_path.name})", flush=True)
        orig_288 = _load_jsonl(orig_288_path)
    else:
        print("[B1] Running 288-case geom-only (orig) ...", flush=True)
        orig_288 = _run_288(ORIG_DIR, out_root / "orig-288", "v23-orig-288")

    cand_288_path = out_root / "cand-288" / "results.jsonl"
    if args.reuse_heavy and cand_288_path.is_file():
        print(f"[B1] Reusing existing cand-288 ({cand_288_path.name})", flush=True)
        cand_288 = _load_jsonl(cand_288_path)
    else:
        print("[B1] Running 288-case geom-only (v23_cand outer-002 only) ...", flush=True)
        cand_288 = _run_288(cand_pkg, out_root / "cand-288", "v23-cand-288")

    orig_map = {r["case_id"]: r for r in orig_288}
    cand_map = {r["case_id"]: r for r in cand_288}
    transitions = Counter()
    changed_rows = []
    for cid in sorted(orig_map):
        ol = orig_map[cid]["layer_conflict_level"]
        cl = cand_map[cid]["layer_conflict_level"]
        if ol != cl:
            transitions[f"{ol}->{cl}"] += 1
            changed_rows.append(
                {
                    "case_id": cid,
                    "preset": orig_map[cid]["preset"],
                    "inner": f"{orig_map[cid]['inner']}({orig_map[cid]['inner_size']})",
                    "outer": f"{orig_map[cid]['outer']}({orig_map[cid]['outer_size']})",
                    "orig_level": ol,
                    "cand_level": cl,
                }
            )

    # 3) Complete 105/105 normal-group 8-view offline raster coverage on original + any newly-normal candidate cases
    prev_combos = set()
    if PREV_NORMAL_AUDIT.is_file():
        pa = json.loads(PREV_NORMAL_AUDIT.read_text(encoding="utf-8"))
        for r in pa.get("rows") or []:
            prev_combos.add((r["preset"], r["inner"], r["inner_size"], r["outer"], r["outer_size"]))
    for c in dlo.CASES_12:
        if c["id"] in ("01", "03", "05", "07", "09", "10"):
            prev_combos.add((c["preset"], c["inner"], c["inner_size"], c["outer"], c["outer_size"]))
    if PREV_SUPP12.is_file():
        for r in _load_jsonl(PREV_SUPP12):
            prev_combos.add((r["preset"], r["inner"], r["inner_size"], r["outer"], r["outer_size"]))

    orig_normals = [r for r in orig_288 if r["layer_conflict_level"] == "none"]
    rem_tasks = [
        {
            "garments_dir": str(ORIG_DIR),
            "case_id": r["case_id"],
            "preset": r["preset"],
            "inner": r["inner"],
            "inner_size": r["inner_size"],
            "outer": r["outer"],
            "outer_size": r["outer_size"],
        }
        for r in orig_normals
        if (r["preset"], r["inner"], r["inner_size"], r["outer"], r["outer_size"]) not in prev_combos
    ]
    print(f"[B1] Completing remaining normal 8-view offline rasters: {len(rem_tasks)} (prev={len(prev_combos)}, total_pool={len(orig_normals)})", flush=True)
    new_normal_results = []
    if rem_tasks:
        with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as ex:
            for i, res in enumerate(ex.map(_raster_worker, rem_tasks), start=1):
                new_normal_results.append(res)
                if i % 15 == 0 or i == len(rem_tasks):
                    print(f"  [NORMAL-RASTER] {i}/{len(rem_tasks)}", flush=True)

    cand_new_normals = [
        {
            "garments_dir": str(cand_pkg),
            "case_id": r["case_id"],
            "preset": orig_map[r["case_id"]]["preset"],
            "inner": orig_map[r["case_id"]]["inner"],
            "inner_size": orig_map[r["case_id"]]["inner_size"],
            "outer": orig_map[r["case_id"]]["outer"],
            "outer_size": orig_map[r["case_id"]]["outer_size"],
        }
        for r in changed_rows
        if r["cand_level"] == "none"
    ]
    cand_new_normal_results = []
    if cand_new_normals:
        print(f"[B1] Auditing {len(cand_new_normals)} newly-normal candidate cases ...", flush=True)
        with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as ex:
            cand_new_normal_results = list(ex.map(_raster_worker, cand_new_normals))

    if new_normal_results:
        supp_path = out_root / "normal_105_supplement.jsonl"
        supp_path.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in new_normal_results) + "\n",
            encoding="utf-8",
        )
    if cand_new_normal_results:
        cn_path = out_root / "cand_new_normal.jsonl"
        cn_path.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in cand_new_normal_results) + "\n",
            encoding="utf-8",
        )

    summary = {
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "bench_summaries": bench_summaries,
        "orig_288_summary": _summarize_288(orig_288),
        "cand_288_summary": _summarize_288(cand_288),
        "level_transitions": dict(transitions),
        "changed_cases": changed_rows,
        "normal_105_coverage": {
            "total_orig_normal_pool": len(orig_normals),
            "previously_audited": len(prev_combos),
            "newly_audited_this_run": len(new_normal_results),
            "covered_total": min(len(orig_normals), len(prev_combos) + len(new_normal_results)),
            "max_worst_view_saer": round(max((r["worst_view_saer"] for r in new_normal_results), default=0.0), 4),
            "mean_8view_saer": round(statistics.mean(r["mean_8view_saer"] for r in new_normal_results), 4) if new_normal_results else 0.0,
        },
        "cand_new_normal_audit": {
            "count": len(cand_new_normal_results),
            "rows": cand_new_normal_results,
        },
    }
    (out_root / "b1_regression_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    md = [
        "# V2.3 B1 原版 vs V2.3 候选版（仅 outer-002）全量回归与 105/105 正常复核",
        "",
        f"- 总耗时：`{summary['elapsed_sec']} s`",
        "",
        "## 1. 288 组叠穿总体与按外套分列对比",
        "",
        "| 版本 / 外套 | 总数 | none | warning | incompatible | mean extIO | mean extOI | mean OBody |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        f"| 原版 (全部) | {summary['orig_288_summary']['total']} | {summary['orig_288_summary']['none']} | {summary['orig_288_summary']['warning']} | {summary['orig_288_summary']['incompatible']} | {summary['orig_288_summary']['mean_ext_io']*100:.2f}% | {summary['orig_288_summary']['mean_ext_oi']*100:.2f}% | {summary['orig_288_summary']['mean_obody']*100:.2f}% |",
        f"| V2.3 候选 (全部) | {summary['cand_288_summary']['total']} | {summary['cand_288_summary']['none']} | {summary['cand_288_summary']['warning']} | {summary['cand_288_summary']['incompatible']} | {summary['cand_288_summary']['mean_ext_io']*100:.2f}% | {summary['cand_288_summary']['mean_ext_oi']*100:.2f}% | {summary['cand_288_summary']['mean_obody']*100:.2f}% |",
    ]
    for oid in ("outer-001", "outer-002"):
        oo = summary["orig_288_summary"]["by_outer"][oid]
        cc = summary["cand_288_summary"]["by_outer"][oid]
        md.append(
            f"| 原版 `{oid}` | {oo['total']} | {oo['none']} | {oo['warning']} | {oo['incompatible']} | {oo['mean_ext_io']*100:.2f}% | {oo['mean_ext_oi']*100:.2f}% | {oo['mean_obody']*100:.2f}% |"
        )
        md.append(
            f"| V2.3 候选 `{oid}` | {cc['total']} | {cc['none']} | {cc['warning']} | {cc['incompatible']} | {cc['mean_ext_io']*100:.2f}% | {cc['mean_ext_oi']*100:.2f}% | {cc['mean_obody']*100:.2f}% |"
        )
    md.extend(
        [
            "",
            f"- 等级变化汇总：`{dict(transitions)}`（共 {len(changed_rows)} 组）",
            "",
            "## 2. 正常组 8 视角离线光栅覆盖",
            "",
            f"- 原版正常池：**{summary['normal_105_coverage']['total_orig_normal_pool']}**；累计已复核：**{summary['normal_105_coverage']['covered_total']}/{summary['normal_105_coverage']['total_orig_normal_pool']}**（本轮补齐 **{summary['normal_105_coverage']['newly_audited_this_run']}** 组）",
            f"- V2.3 候选新增正常组复核：**{len(cand_new_normal_results)}** 组",
        ]
    )
    (out_root / "b1_regression_summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"[DONE] B1 regression written to {out_root / 'b1_regression_summary.md'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
