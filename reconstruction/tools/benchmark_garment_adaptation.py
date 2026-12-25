"""Reproducible garment adaptation benchmark (96-matrix, 24-recommended, multilayer, ablation).

Always reparses the FINAL exported GLB when ``--reparse-glb`` is set so quality
claims strictly reflect delivered geometry rather than pre-smoothing snapshots.
Supports both v1.0 legacy metrics (nearest-vertex + normal dot) and v2.1
extended metrics (gap quantiles, penetration quantiles, seam continuity,
triangle-area reference checks) for apples-to-apples 2x2 comparisons.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import inspect
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

REPO_DIR = Path(__file__).resolve().parents[2]
SERVER_DIR = REPO_DIR / "server"
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from fit_evaluator import evaluate_fit  # noqa: E402
from reconstruction.garment_adaptation import adapt_garment_glb  # noqa: E402
from reconstruction.garment_adaptation.collision import (  # noqa: E402
    _NearestNeighborIndex,
    _outer_surface_mask,
    _signed_distance_and_normals,
    measure_signed_distance_metrics,
)
from reconstruction.garment_adaptation.pipeline import (  # noqa: E402
    ADAPTATION_ALGO_VERSION,
    _extract_reference_surface,
    _parse_glb,
    _read_indices,
    _read_vec3,
    _acc_layout,
)
from reconstruction.garment_adaptation.smoothing import compute_welded_normals  # noqa: E402

DEFAULT_GARMENTS_DIR = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"
DEFAULT_PRESETS_SPEC = REPO_DIR / "docs" / "v2-ecommerce" / "body-presets-v2.json"
DEFAULT_CATALOG_SPEC = REPO_DIR / "docs" / "v2-ecommerce" / "catalog-v2-8products.json"
DEFAULT_SIZES = ("S", "M", "L", "XL")
STANDARD_PRESETS = ("preset-s", "preset-m", "preset-l")

MULTILAYER_COMBOS = [
    ("sku-top-001", "sku-outer-001", None, "短袖+卫衣"),
    ("sku-top-001", "sku-outer-002", None, "短袖+夹克"),
    ("sku-top-003", "sku-outer-002", None, "衬衫+夹克"),
    ("sku-top-001", None, "sku-bottom-001", "短袖+工装裤"),
    ("sku-top-001", "sku-outer-001", "sku-bottom-001", "短袖+卫衣+工装裤"),
    ("sku-top-003", "sku-outer-002", "sku-bottom-003", "衬衫+夹克+西裤"),
]


def _git_commit() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(REPO_DIR),
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
    except Exception:
        return "unknown"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _extract_glb_full(glb_bytes: bytes) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Reparse final GLB into (positions[N,3], normals[N,3], faces[M,3])."""
    gltf, bin_buf = _parse_glb(glb_bytes)
    pos_all: list[np.ndarray] = []
    nrm_all: list[np.ndarray] = []
    face_all: list[np.ndarray] = []
    v_off = 0
    for mesh in gltf.get("meshes") or []:
        for prim in mesh.get("primitives") or []:
            attrs = prim.get("attributes") or {}
            if "POSITION" not in attrs:
                continue
            po, ps, pc, _ = _acc_layout(gltf, int(attrs["POSITION"]))
            pos = _read_vec3(bin_buf, po, ps, pc).astype(np.float64)
            faces = _read_indices(gltf, bin_buf, prim, len(pos))
            if "NORMAL" in attrs:
                no, ns, nc, _ = _acc_layout(gltf, int(attrs["NORMAL"]))
                nrm = (
                    _read_vec3(bin_buf, no, ns, nc).astype(np.float64)
                    if nc == len(pos)
                    else compute_welded_normals(pos, faces).astype(np.float64)
                )
            else:
                nrm = compute_welded_normals(pos, faces).astype(np.float64)
            pos_all.append(pos)
            nrm_all.append(nrm)
            if len(faces) > 0:
                face_all.append(faces + v_off)
            v_off += len(pos)
    pts = np.vstack(pos_all) if pos_all else np.zeros((0, 3), dtype=np.float64)
    nrms = np.vstack(nrm_all) if nrm_all else np.zeros((0, 3), dtype=np.float64)
    tris = np.vstack(face_all) if face_all else np.zeros((0, 3), dtype=np.int64)
    return pts, nrms, tris


def _measure_metrics_v1(
    g_pts: np.ndarray,
    g_nrm: np.ndarray,
    ref_pts: np.ndarray,
    ref_nrm: np.ndarray,
) -> dict[str, Any]:
    """Legacy v1.0 metric口径: cKDTree nearest-vertex signed-distance projection."""
    m = measure_signed_distance_metrics(g_pts, g_nrm, ref_pts, ref_nrm)
    return {
        "v1_all_pen_rate": float(m.all_vertex_penetration_rate),
        "v1_outer_clip_rate": float(m.outer_surface_visible_clip_rate),
        "v1_min_sd_mm": round(float(m.min_signed_distance_m) * 1000.0, 2),
        "v1_p05_sd_mm": round(float(m.p05_signed_distance_m) * 1000.0, 2),
        "v1_penetrating_count": int(m.penetrating_count),
    }


def _measure_metrics_extended(
    orig_pts: np.ndarray,
    g_pts: np.ndarray,
    g_nrm: np.ndarray,
    faces: np.ndarray,
    ref_pts: np.ndarray,
    ref_nrm: np.ndarray,
    *,
    seam_groups: list[np.ndarray] | None = None,
) -> dict[str, Any]:
    """Extended metric-v2.1: penetration + gap + stretch + displacement + seam + degen."""
    if len(g_pts) == 0 or len(ref_pts) == 0:
        return {}
    center_xz = np.array([float(ref_pts[:, 0].mean()), float(ref_pts[:, 2].mean())], dtype=np.float64)
    tree = _NearestNeighborIndex(ref_pts)
    sd, _ = _signed_distance_and_normals(g_pts, tree, ref_pts, ref_nrm)
    outer_mask = _outer_surface_mask(g_pts, g_nrm, center_xz)
    outer_sd = sd[outer_mask]
    pen_mask = outer_sd < 0.0
    pen_depths_mm = -outer_sd[pen_mask] * 1000.0
    pos_gaps_mm = outer_sd[~pen_mask] * 1000.0

    # Displacement & edge stretch
    max_disp_mm = 0.0
    if len(orig_pts) == len(g_pts):
        max_disp_mm = round(float(np.linalg.norm(g_pts - orig_pts, axis=1).max() * 1000.0), 2)

    degen = 0
    p95_stretch = 1.0
    if len(faces) > 0 and len(orig_pts) == len(g_pts):
        v0, v1, v2 = g_pts[faces[:, 0]], g_pts[faces[:, 1]], g_pts[faces[:, 2]]
        area2 = np.linalg.norm(np.cross(v1 - v0, v2 - v0), axis=1)
        degen = int(np.sum(area2 < 1e-9))
        e_o = np.concatenate([
            np.linalg.norm(orig_pts[faces[:, 1]] - orig_pts[faces[:, 0]], axis=1),
            np.linalg.norm(orig_pts[faces[:, 2]] - orig_pts[faces[:, 1]], axis=1),
            np.linalg.norm(orig_pts[faces[:, 0]] - orig_pts[faces[:, 2]], axis=1),
        ])
        e_n = np.concatenate([
            np.linalg.norm(g_pts[faces[:, 1]] - g_pts[faces[:, 0]], axis=1),
            np.linalg.norm(g_pts[faces[:, 2]] - g_pts[faces[:, 1]], axis=1),
            np.linalg.norm(g_pts[faces[:, 0]] - g_pts[faces[:, 2]], axis=1),
        ])
        ev = e_o > 1e-6
        if np.any(ev):
            p95_stretch = round(float(np.percentile(e_n[ev] / e_o[ev], 95)), 4)

    # Position-coincident seam gap (detects UV seam tearing)
    seam_max_gap_mm = 0.0
    seam_mean_gap_mm = 0.0
    seam_exceed = 0
    if seam_groups:
        gaps = []
        for grp in seam_groups:
            coords = g_pts[grp]
            spread = float(np.linalg.norm(coords.max(axis=0) - coords.min(axis=0)) * 1000.0)
            gaps.append(spread)
            if spread > 0.5:
                seam_exceed += 1
        if gaps:
            seam_max_gap_mm = round(max(gaps), 4)
            seam_mean_gap_mm = round(float(sum(gaps) / len(gaps)), 4)

    # Dimension summary (for size-trend monotonicity sanity check)
    bbox_min = g_pts.min(axis=0)
    bbox_max = g_pts.max(axis=0)
    dims = bbox_max - bbox_min
    y_span = max(float(dims[1]), 1e-4)
    # Torso chest slice (upper 60%-74% of garment height)
    chest_slice = g_pts[(g_pts[:, 1] >= bbox_min[1] + 0.58 * y_span) & (g_pts[:, 1] <= bbox_min[1] + 0.74 * y_span)]
    waist_slice = g_pts[(g_pts[:, 1] >= bbox_min[1] + 0.25 * y_span) & (g_pts[:, 1] <= bbox_min[1] + 0.42 * y_span)]

    def _slice_w_d(arr: np.ndarray) -> tuple[float, float]:
        if len(arr) < 8:
            return 0.0, 0.0
        wx = float(np.percentile(arr[:, 0], 98) - np.percentile(arr[:, 0], 2)) * 100.0
        dz = float(np.percentile(arr[:, 2], 98) - np.percentile(arr[:, 2], 2)) * 100.0
        return round(wx, 2), round(dz, 2)

    chest_w_cm, chest_d_cm = _slice_w_d(chest_slice)
    waist_w_cm, waist_d_cm = _slice_w_d(waist_slice)

    return {
        "final_outer_clip_rate": round(float(pen_mask.mean()), 4),
        "final_all_pen_rate": round(float((sd < 0.0).mean()), 4),
        "outer_vertices": int(len(outer_sd)),
        "total_vertices": int(len(g_pts)),
        "max_pen_mm": round(float(pen_depths_mm.max()), 2) if len(pen_depths_mm) else 0.0,
        "p95_pen_mm": round(float(np.percentile(pen_depths_mm, 95)), 2) if len(pen_depths_mm) else 0.0,
        "mean_pen_mm": round(float(pen_depths_mm.mean()), 2) if len(pen_depths_mm) else 0.0,
        "median_gap_mm": round(float(np.median(pos_gaps_mm)), 2) if len(pos_gaps_mm) else 0.0,
        "p95_gap_mm": round(float(np.percentile(pos_gaps_mm, 95)), 2) if len(pos_gaps_mm) else 0.0,
        "max_gap_mm": round(float(pos_gaps_mm.max()), 2) if len(pos_gaps_mm) else 0.0,
        "max_disp_mm": max_disp_mm,
        "p95_edge_stretch": p95_stretch,
        "degenerate_tris": degen,
        "non_finite_verts": int(np.sum(~np.all(np.isfinite(g_pts), axis=1))),
        "seam_max_gap_mm": seam_max_gap_mm,
        "seam_mean_gap_mm": seam_mean_gap_mm,
        "seam_exceed_05mm": seam_exceed,
        "garment_height_cm": round(float(dims[1]) * 100.0, 2),
        "garment_width_cm": round(float(dims[0]) * 100.0, 2),
        "garment_depth_cm": round(float(dims[2]) * 100.0, 2),
        "chest_slice_w_cm": chest_w_cm,
        "chest_slice_d_cm": chest_d_cm,
        "waist_slice_w_cm": waist_w_cm,
        "waist_slice_d_cm": waist_d_cm,
    }


def _find_seam_groups(pts: np.ndarray, nrm: np.ndarray, decimals: int = 5) -> list[np.ndarray]:
    if len(pts) == 0:
        return []
    rounded = np.round(pts, decimals=decimals)
    _, inv, counts = np.unique(rounded, axis=0, return_inverse=True, return_counts=True)
    dup_ids = np.where(counts > 1)[0]
    groups: list[np.ndarray] = []
    # Cap check to avoid huge overhead on pathological meshes
    order = np.argsort(inv)
    sorted_inv = inv[order]
    splits = np.searchsorted(sorted_inv, dup_ids)
    ends = np.searchsorted(sorted_inv, dup_ids, side="right")
    for s, e in zip(splits, ends):
        idxs = order[s:e]
        if len(idxs) < 2 or len(idxs) > 8:
            continue
        # Only group vertices with compatible normals (< 60 deg) so inner/outer lining stays separate
        ref_n = nrm[idxs[0]]
        rn = np.linalg.norm(ref_n)
        if rn < 1e-8:
            continue
        ref_n = ref_n / rn
        sub = []
        for idx in idxs:
            ln = np.linalg.norm(nrm[idx])
            if ln > 1e-8 and float(np.dot(ref_n, nrm[idx] / ln)) > 0.5:
                sub.append(idx)
        if len(sub) >= 2:
            groups.append(np.asarray(sub, dtype=np.int64))
    return groups


def _call_adapt(
    garment_bytes: bytes,
    body_bytes: bytes,
    *,
    slot: str,
    body_meas: dict[str, Any],
    target_size: str,
    size_chart: dict[str, dict[str, float]],
    inner_bytes: bytes | None = None,
    ablation_mode: str | None = None,
) -> tuple[bytes, Any]:
    ref_dims = size_chart.get("M") or next(iter(size_chart.values()), None)
    kwargs: dict[str, Any] = {
        "slot": slot,
        "body_measurements": body_meas,
        "target_size": target_size,
        "target_size_chart": size_chart[target_size],
        "reference_size_chart": ref_dims,
        "size_chart_all": size_chart,
        "inner_garment_glb_bytes": inner_bytes,
    }
    sig = inspect.signature(adapt_garment_glb)
    if ablation_mode is not None and "ablation_mode" in sig.parameters:
        kwargs["ablation_mode"] = ablation_mode
    return adapt_garment_glb(garment_bytes, body_bytes, **kwargs)


def _summarize_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {}
    clip = [float(r["final_outer_clip_rate"]) for r in rows]
    all_pen = [float(r["final_all_pen_rate"]) for r in rows]
    med_gap = [float(r["median_gap_mm"]) for r in rows]
    p95_gap = [float(r["p95_gap_mm"]) for r in rows]
    p95_str = [float(r["p95_edge_stretch"]) for r in rows]
    max_disp = [float(r["max_disp_mm"]) for r in rows]
    elapsed = [float(r["elapsed_ms"]) for r in rows]
    rep_diff = [abs(float(r["report_outer_clip_rate"]) - float(r["final_outer_clip_rate"])) for r in rows]
    conf = {"high": 0, "medium": 0, "low": 0}
    for r in rows:
        conf[r.get("confidence_level", "low")] = conf.get(r.get("confidence_level", "low"), 0) + 1
    worst = sorted(rows, key=lambda x: float(x["final_outer_clip_rate"]), reverse=True)[:5]
    return {
        "count": len(rows),
        "mean_outer_clip_pct": round(statistics.mean(clip) * 100.0, 2),
        "median_outer_clip_pct": round(statistics.median(clip) * 100.0, 2),
        "p95_outer_clip_pct": round(float(np.percentile(clip, 95)) * 100.0, 2),
        "max_outer_clip_pct": round(max(clip) * 100.0, 2),
        "mean_all_pen_pct": round(statistics.mean(all_pen) * 100.0, 2),
        "over_10pct_count": sum(1 for v in clip if v > 0.10),
        "over_5pct_count": sum(1 for v in clip if v > 0.05),
        "mean_median_gap_mm": round(statistics.mean(med_gap), 2),
        "mean_p95_gap_mm": round(statistics.mean(p95_gap), 2),
        "max_p95_stretch": round(max(p95_str), 4),
        "max_disp_mm": round(max(max_disp), 2),
        "non_finite_total": sum(int(r["non_finite_verts"]) for r in rows),
        "degen_tris_total": sum(int(r["degenerate_tris"]) for r in rows),
        "seam_exceed_total": sum(int(r.get("seam_exceed_05mm", 0)) for r in rows),
        "max_report_vs_reparse_diff_pct": round(max(rep_diff) * 100.0, 3),
        "elapsed_p50_ms": round(float(np.percentile(elapsed, 50)), 1),
        "elapsed_p95_ms": round(float(np.percentile(elapsed, 95)), 1),
        "elapsed_max_ms": round(max(elapsed), 1),
        "confidence_counts": conf,
        "worst_5": [
            {
                "product_id": w["product_id"],
                "preset_id": w["preset_id"],
                "size": w["size"],
                "final_outer_clip_pct": round(float(w["final_outer_clip_rate"]) * 100.0, 2),
                "report_outer_clip_pct": round(float(w["report_outer_clip_rate"]) * 100.0, 2),
                "confidence": w.get("confidence_level"),
                "warnings": w.get("fit_warnings_count", 0),
            }
            for w in worst
        ],
    }


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    keys = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def _write_summary_md(path: Path, title: str, meta: dict[str, Any], summary: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    lines = [
        f"# {title}",
        "",
        f"- **Git Commit**：`{meta['git_commit']}`",
        f"- **算法版本**：`{meta['algo_version']}`",
        f"- **重解析最终 GLB**：`{meta['reparse_glb']}`",
        f"- **运行时间**：`{meta['timestamp']}`",
        f"- **样本数**：`{summary.get('count', 0)}`",
        "",
        "## 核心统计（基于最终导出 GLB 重新解析）",
        "",
        "| 指标 | 实测值 |",
        "|---|---|",
        f"| 外向表面穿模均值 | `{summary.get('mean_outer_clip_pct', 0)}%` |",
        f"| 外向表面穿模中位数 | `{summary.get('median_outer_clip_pct', 0)}%` |",
        f"| 外向表面穿模 P95 | `{summary.get('p95_outer_clip_pct', 0)}%` |",
        f"| 外向表面穿模最大值 | `{summary.get('max_outer_clip_pct', 0)}%` |",
        f"| 全顶点穿模均值 | `{summary.get('mean_all_pen_pct', 0)}%` |",
        f"| > 10% 组合数 | `{summary.get('over_10pct_count', 0)}` |",
        f"| > 5% 组合数 | `{summary.get('over_5pct_count', 0)}` |",
        f"| 中位间隙均值 | `{summary.get('mean_median_gap_mm', 0)} mm` |",
        f"| P95 间隙均值 | `{summary.get('mean_p95_gap_mm', 0)} mm` |",
        f"| 最大 P95 边长拉伸 | `{summary.get('max_p95_stretch', 0)}x` |",
        f"| 最大顶点位移 | `{summary.get('max_disp_mm', 0)} mm` |",
        f"| 非有限顶点总数 | `{summary.get('non_finite_total', 0)}` |",
        f"| 接缝误差 >0.5mm 组数 | `{summary.get('seam_exceed_total', 0)}` |",
        f"| 报告 vs 重解析最大差异 | `{summary.get('max_report_vs_reparse_diff_pct', 0)}%` |",
        f"| 单次耗时 P50 / P95 / Max | `{summary.get('elapsed_p50_ms', 0)} / {summary.get('elapsed_p95_ms', 0)} / {summary.get('elapsed_max_ms', 0)} ms` |",
        f"| 可信度分布 (H/M/L) | `{summary.get('confidence_counts', {})}` |",
        "",
        "## 最差 5 组样本",
        "",
        "| 商品 | 体型 | 尺码 | 最终重测穿模 | 报告穿模 | 可信度 | 告警数 |",
        "|---|---|---|---:|---:|---|---:|",
    ]
    for w in summary.get("worst_5") or []:
        lines.append(
            f"| `{w['product_id']}` | `{w['preset_id']}` | `{w['size']}` | "
            f"`{w['final_outer_clip_pct']}%` | `{w['report_outer_clip_pct']}%` | "
            f"`{w['confidence']}` | `{w['warnings']}` |"
        )
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="衣序 V2.1 可复现服装适配几何基准测试")
    parser.add_argument("--garments-dir", default=str(DEFAULT_GARMENTS_DIR))
    parser.add_argument("--presets-json", default=str(DEFAULT_PRESETS_SPEC))
    parser.add_argument("--products-json", default=str(DEFAULT_CATALOG_SPEC))
    parser.add_argument("--output-dir", default=str(REPO_DIR / "outputs" / "v21-benchmark"))
    parser.add_argument("--mode", choices=["all96", "recommended24", "multilayer", "ablation", "all"], default="all")
    parser.add_argument("--product", default=None, help="逗号分隔限定商品 ID")
    parser.add_argument("--preset", default=None, help="逗号分隔限定体型预设 ID")
    parser.add_argument("--size", default=None, help="逗号分隔限定尺码")
    parser.add_argument("--reparse-glb", action="store_true", default=True)
    parser.add_argument("--save-derived", action="store_true", default=False)
    parser.add_argument("--tag", default="run")
    args = parser.parse_args(argv)

    garments_dir = Path(args.garments_dir)
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    derived_dir = out_dir / "derived"
    if args.save_derived:
        derived_dir.mkdir(parents=True, exist_ok=True)

    presets_doc = json.loads(Path(args.presets_json).read_text(encoding="utf-8-sig"))
    catalog_doc = json.loads(Path(args.products_json).read_text(encoding="utf-8-sig"))

    presets_by_id = {str(p["preset_id"]).lower(): p for p in presets_doc["presets"]}
    products = catalog_doc["products"]
    if args.product:
        allow_p = {x.strip() for x in args.product.split(",") if x.strip()}
        products = [p for p in products if p["product_id"] in allow_p or p["asset_id"] in allow_p]
    preset_ids = [x.strip().lower() for x in args.preset.split(",")] if args.preset else list(STANDARD_PRESETS)
    sizes = [x.strip().upper() for x in args.size.split(",")] if args.size else list(DEFAULT_SIZES)

    # Preload GLBs & reference surfaces once
    body_cache: dict[str, tuple[bytes, np.ndarray, np.ndarray, dict[str, float]]] = {}
    for pid in preset_ids:
        pinfo = presets_by_id[pid]
        bpath = REPO_DIR / pinfo["asset_file"]
        bbytes = bpath.read_bytes()
        bpts, bnrm, _ = _extract_reference_surface(bbytes)
        bmeas = {
            "height_cm": float(pinfo["height_cm"]),
            "weight_kg": float(pinfo["weight_kg"]),
            "chest_cm": float(pinfo["chest_cm"]),
            "waist_cm": float(pinfo["waist_cm"]),
            "hip_cm": float(pinfo["hip_cm"]),
            "shoulder_cm": float(pinfo.get("shoulder_cm", 44.0)),
        }
        body_cache[pid] = (bbytes, bpts, bnrm, bmeas)

    garment_cache: dict[str, tuple[bytes, np.ndarray, np.ndarray, list[np.ndarray], str]] = {}
    for prod in products:
        aid = prod["asset_id"]
        gpath = garments_dir / f"{aid}.glb"
        gbytes = gpath.read_bytes()
        gpts, gnrm, _ = _extract_glb_full(gbytes)
        seam_groups = _find_seam_groups(gpts, gnrm)
        garment_cache[prod["product_id"]] = (gbytes, gpts, gnrm, seam_groups, _sha256_bytes(gbytes)[:12])

    meta = {
        "tag": args.tag,
        "git_commit": _git_commit(),
        "algo_version": ADAPTATION_ALGO_VERSION,
        "reparse_glb": bool(args.reparse_glb),
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "python": sys.executable,
    }

    def run_single(prod: dict[str, Any], pid: str, size: str, *, inner_bytes: bytes | None = None, ablation_mode: str | None = None) -> dict[str, Any]:
        gbytes, orig_pts, _, seam_groups, g_sha = garment_cache[prod["product_id"]]
        bbytes, bpts, bnrm, bmeas = body_cache[pid]
        t0 = time.perf_counter()
        out_bytes, report = _call_adapt(
            gbytes,
            bbytes,
            slot=prod["slot"],
            body_meas=bmeas,
            target_size=size,
            size_chart=prod["size_chart"],
            inner_bytes=inner_bytes,
            ablation_mode=ablation_mode,
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if args.reparse_glb:
            f_pts, f_nrm, f_tris = _extract_glb_full(out_bytes)
        else:
            f_pts, f_nrm, f_tris = _extract_glb_full(out_bytes)
        v1m = _measure_metrics_v1(f_pts, f_nrm, bpts, bnrm)
        ext = _measure_metrics_extended(orig_pts, f_pts, f_nrm, f_tris, bpts, bnrm, seam_groups=seam_groups)
        rep_dict = report.to_dict()
        col_after_rep = rep_dict.get("collision_after", {})
        if args.save_derived:
            fname = f"{args.tag}_{prod['asset_id']}_{pid}_{size}.glb"
            (derived_dir / fname).write_bytes(out_bytes)
        return {
            "product_id": prod["product_id"],
            "asset_id": prod["asset_id"],
            "slot": prod["slot"],
            "preset_id": pid,
            "size": size,
            "input_sha": g_sha,
            "output_sha": _sha256_bytes(out_bytes)[:12],
            "report_outer_clip_rate": float(col_after_rep.get("outer_surface_visible_clip_rate", 0.0)),
            "report_all_pen_rate": float(col_after_rep.get("all_vertex_penetration_rate", 0.0)),
            "confidence_level": rep_dict.get("confidence_level", "low"),
            "fit_warnings_count": len(rep_dict.get("fit_warnings") or []),
            "fit_warnings": " | ".join(rep_dict.get("fit_warnings") or []),
            "elapsed_ms": round(elapsed_ms, 1),
            **v1m,
            **ext,
        }

    modes = ["all96", "recommended24", "multilayer", "ablation"] if args.mode == "all" else [args.mode]

    if "all96" in modes:
        rows_96: list[dict[str, Any]] = []
        for prod in products:
            for pid in preset_ids:
                for sz in sizes:
                    if sz not in prod["size_chart"]:
                        continue
                    rows_96.append(run_single(prod, pid, sz))
        sum_96 = _summarize_rows(rows_96)
        _write_csv(out_dir / "matrix-96.csv", rows_96)
        (out_dir / "matrix-96.json").write_text(json.dumps({"meta": meta, "summary": sum_96, "rows": rows_96}, ensure_ascii=False, indent=2), encoding="utf-8")
        _write_summary_md(out_dir / "matrix-96-summary.md", f"96 组几何适配矩阵（{args.tag}）", meta, sum_96, rows_96)
        print("MATRIX-96:", json.dumps(sum_96, ensure_ascii=False))

    if "recommended24" in modes:
        rows_24: list[dict[str, Any]] = []
        for prod in products:
            for pid in preset_ids:
                bmeas = body_cache[pid][3]
                fit = evaluate_fit(
                    product_id=prod["product_id"],
                    slot=prod["slot"],
                    size_chart=prod["size_chart"],
                    body_measurements=bmeas,
                    tags=prod.get("tags") or [],
                    display_name=prod.get("display_name") or "",
                )
                rec_sz = str(fit["recommended_size"]).upper()
                row = run_single(prod, pid, rec_sz)
                row["recommended_size"] = rec_sz
                row["fit_summary"] = fit.get("fit_summary", "")
                rows_24.append(row)
        sum_24 = _summarize_rows(rows_24)
        _write_csv(out_dir / "recommended-24.csv", rows_24)
        (out_dir / "recommended-24.json").write_text(json.dumps({"meta": meta, "summary": sum_24, "rows": rows_24}, ensure_ascii=False, indent=2), encoding="utf-8")
        _write_summary_md(out_dir / "recommended-24-summary.md", f"24 组真实推荐尺码实验（{args.tag}）", meta, sum_24, rows_24)
        print("RECOMMENDED-24:", json.dumps(sum_24, ensure_ascii=False))

    if "multilayer" in modes:
        prod_map = {p["product_id"]: p for p in products}
        ml_rows: list[dict[str, Any]] = []
        for inner_pid, outer_pid, bot_pid, label in MULTILAYER_COMBOS:
            if inner_pid not in prod_map:
                continue
            if outer_pid and outer_pid not in prod_map:
                continue
            if bot_pid and bot_pid not in prod_map:
                continue
            for pid in preset_ids:
                bbytes, bpts, bnrm, bmeas = body_cache[pid]
                inner_prod = prod_map[inner_pid]
                inner_fit = evaluate_fit(product_id=inner_pid, slot="inner_top", size_chart=inner_prod["size_chart"], body_measurements=bmeas, tags=inner_prod.get("tags") or [])
                inner_sz = str(inner_fit["recommended_size"]).upper()
                inner_bytes_out, _ = _call_adapt(
                    garment_cache[inner_pid][0], bbytes, slot="inner_top", body_meas=bmeas,
                    target_size=inner_sz, size_chart=inner_prod["size_chart"],
                )
                i_pts, i_nrm, _ = _extract_glb_full(inner_bytes_out)
                i_m = measure_signed_distance_metrics(i_pts, i_nrm, bpts, bnrm)
                rec: dict[str, Any] = {
                    "combo": label,
                    "preset_id": pid,
                    "inner_id": f"{inner_pid}:{inner_sz}",
                    "inner_vs_body_clip_pct": round(float(i_m.outer_surface_visible_clip_rate) * 100.0, 2),
                }
                if bot_pid:
                    b_prod = prod_map[bot_pid]
                    b_fit = evaluate_fit(product_id=bot_pid, slot="bottom", size_chart=b_prod["size_chart"], body_measurements=bmeas, tags=b_prod.get("tags") or [])
                    b_sz = str(b_fit["recommended_size"]).upper()
                    b_out, _ = _call_adapt(
                        garment_cache[bot_pid][0], bbytes, slot="bottom", body_meas=bmeas,
                        target_size=b_sz, size_chart=b_prod["size_chart"],
                    )
                    bt_pts, bt_nrm, _ = _extract_glb_full(b_out)
                    bt_m = measure_signed_distance_metrics(bt_pts, bt_nrm, bpts, bnrm)
                    rec["bottom_id"] = f"{bot_pid}:{b_sz}"
                    rec["bottom_vs_body_clip_pct"] = round(float(bt_m.outer_surface_visible_clip_rate) * 100.0, 2)
                if outer_pid:
                    o_prod = prod_map[outer_pid]
                    o_fit = evaluate_fit(product_id=outer_pid, slot="outerwear", size_chart=o_prod["size_chart"], body_measurements=bmeas, tags=o_prod.get("tags") or [])
                    o_sz = str(o_fit["recommended_size"]).upper()
                    o_out, o_rep = _call_adapt(
                        garment_cache[outer_pid][0], bbytes, slot="outerwear", body_meas=bmeas,
                        target_size=o_sz, size_chart=o_prod["size_chart"], inner_bytes=inner_bytes_out,
                    )
                    o_pts, o_nrm, _ = _extract_glb_full(o_out)
                    o_body_m = measure_signed_distance_metrics(o_pts, o_nrm, bpts, bnrm)
                    o_inner_m = measure_signed_distance_metrics(o_pts, o_nrm, i_pts, i_nrm)
                    rec["outer_id"] = f"{outer_pid}:{o_sz}"
                    rec["outer_vs_body_clip_pct"] = round(float(o_body_m.outer_surface_visible_clip_rate) * 100.0, 2)
                    rec["outer_vs_inner_clip_pct"] = round(float(o_inner_m.outer_surface_visible_clip_rate) * 100.0, 2)
                    rec["outer_max_disp_mm"] = o_rep.to_dict()["quality"]["max_displacement_mm"]
                ml_rows.append(rec)
        (out_dir / "multilayer.json").write_text(json.dumps({"meta": meta, "rows": ml_rows}, ensure_ascii=False, indent=2), encoding="utf-8")
        print("MULTILAYER:", len(ml_rows), "combos")

    if "ablation" in modes:
        focus = [
            ("sku-top-002", "preset-l", "L"),
            ("sku-outer-001", "preset-l", "L"),
            ("sku-top-003", "preset-l", "L"),
            ("sku-top-001", "preset-l", "L"),
            ("sku-top-002", "preset-m", "M"),
        ]
        prod_map = {p["product_id"]: p for p in products}
        sig = inspect.signature(adapt_garment_glb)
        ab_modes = ["A", "B", "C", "D", "E"] if "ablation_mode" in sig.parameters else ["legacy"]
        ab_rows: list[dict[str, Any]] = []
        for prod_id, pid, sz in focus:
            if prod_id not in prod_map or pid not in body_cache:
                continue
            prod = prod_map[prod_id]
            for am in ab_modes:
                if am == "A":
                    gbytes, orig_pts, gnrm, seam_groups, _ = garment_cache[prod_id]
                    _, bpts, bnrm, _ = body_cache[pid]
                    f_pts, f_nrm, f_tris = _extract_glb_full(gbytes)
                    v1m = _measure_metrics_v1(f_pts, f_nrm, bpts, bnrm)
                    ext = _measure_metrics_extended(orig_pts, f_pts, f_nrm, f_tris, bpts, bnrm, seam_groups=seam_groups)
                    ab_rows.append({"ablation": "A_original", "product_id": prod_id, "preset_id": pid, "size": sz, "elapsed_ms": 0.0, **v1m, **ext})
                else:
                    row = run_single(prod, pid, sz, ablation_mode=(None if am == "legacy" else am))
                    row["ablation"] = am
                    ab_rows.append(row)
        (out_dir / "ablation.json").write_text(json.dumps({"meta": meta, "rows": ab_rows}, ensure_ascii=False, indent=2), encoding="utf-8")
        print("ABLATION:", len(ab_rows), "rows")

    return 0


if __name__ == "__main__":
    sys.exit(main())
