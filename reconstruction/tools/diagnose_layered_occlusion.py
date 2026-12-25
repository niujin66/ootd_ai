"""Reproducible multi-layer occlusion diagnosis runner for V2.2 (3 / 12 / 288 cases).

Always adapts inner top first, then passes the **actual adapted inner GLB bytes**
into outerwear adaptation (strictly matching production layering). Records input/output
SHA-256 digests, algorithm versions, runtimes, legacy v2.1 outer_vs_inner metric,
exterior-filtered bidirectional metrics, and 8-azimuth offline Z-buffer/ID SAER.

Supports ``--resume``, ``--cases``, ``--save-glb``, ``--save-png``, ``--zone-annotations``,
and ``--include-bottom-on-03`` while keeping all derived artifacts under ``outputs/``.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import inspect
import json
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

REPO_DIR = Path(__file__).resolve().parents[2]
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from reconstruction.garment_adaptation import adapt_garment_glb  # noqa: E402
from reconstruction.garment_adaptation.collision import (  # noqa: E402
    _outer_surface_mask,
    _signed_distance_and_normals,
    _NearestNeighborIndex,
    measure_signed_distance_metrics,
)
from reconstruction.garment_adaptation.pipeline import (  # noqa: E402
    ADAPTATION_ALGO_VERSION,
    _acc_layout,
    _parse_glb,
    _read_indices,
    _read_vec3,
)
from reconstruction.garment_adaptation.smoothing import compute_welded_normals  # noqa: E402
from reconstruction.tools.layered_raster_eval import (  # noqa: E402
    ID_BODY,
    ID_BOTTOM,
    ID_INNER,
    ID_OUTER,
    MeshData,
    build_a_zone_annotation_template,
    build_default_camera,
    evaluate_layered_8view,
)

DEFAULT_GARMENTS_DIR = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"
DEFAULT_PRESETS_SPEC = REPO_DIR / "docs" / "v2-ecommerce" / "body-presets-v2.json"
DEFAULT_CATALOG_SPEC = REPO_DIR / "docs" / "v2-ecommerce" / "catalog-v2-8products.json"

# Canonical 12-case matrix from 04_衣序V2.2_四人冲刺任务书_1225至0103.md
CASES_12: list[dict[str, str]] = [
    {"id": "01", "preset": "preset-m", "inner": "top-002", "inner_size": "M", "outer": "outer-001", "outer_size": "M"},
    {"id": "02", "preset": "preset-m", "inner": "top-002", "inner_size": "XL", "outer": "outer-001", "outer_size": "M"},
    {"id": "03", "preset": "preset-l", "inner": "top-002", "inner_size": "L", "outer": "outer-001", "outer_size": "L"},
    {"id": "04", "preset": "preset-l", "inner": "top-002", "inner_size": "XL", "outer": "outer-001", "outer_size": "L"},
    {"id": "05", "preset": "preset-l", "inner": "top-001", "inner_size": "L", "outer": "outer-001", "outer_size": "L"},
    {"id": "06", "preset": "preset-l", "inner": "top-001", "inner_size": "XL", "outer": "outer-001", "outer_size": "L"},
    {"id": "07", "preset": "preset-m", "inner": "top-002", "inner_size": "M", "outer": "outer-002", "outer_size": "M"},
    {"id": "08", "preset": "preset-m", "inner": "top-002", "inner_size": "XL", "outer": "outer-002", "outer_size": "M"},
    {"id": "09", "preset": "preset-s", "inner": "top-002", "inner_size": "S", "outer": "outer-001", "outer_size": "L"},
    {"id": "10", "preset": "preset-s", "inner": "top-002", "inner_size": "M", "outer": "outer-001", "outer_size": "L"},
    {"id": "11", "preset": "preset-l", "inner": "top-003", "inner_size": "L", "outer": "outer-002", "outer_size": "L"},
    {"id": "12", "preset": "preset-l", "inner": "top-003", "inner_size": "XL", "outer": "outer-002", "outer_size": "L"},
]

CASES_3 = CASES_12[:3]


def build_288_cases() -> list[dict[str, str]]:
    """3 inners x 2 outers x 3 presets x 4 inner sizes x 4 outer sizes = 288."""
    inners = ("top-001", "top-002", "top-003")
    outers = ("outer-001", "outer-002")
    presets = ("preset-s", "preset-m", "preset-l")
    sizes = ("S", "M", "L", "XL")
    out: list[dict[str, str]] = []
    idx = 1
    for p in presets:
        for inn in inners:
            for outg in outers:
                for isz in sizes:
                    for osz in sizes:
                        out.append({
                            "id": f"M{idx:03d}",
                            "preset": p,
                            "inner": inn,
                            "inner_size": isz,
                            "outer": outg,
                            "outer_size": osz,
                        })
                        idx += 1
    return out


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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


def _extract_mesh(glb_bytes: bytes, object_id: int) -> MeshData:
    gltf, bin_buf = _parse_glb(glb_bytes)
    pos_all, nrm_all, face_all = [], [], []
    v_off = 0
    for mesh in gltf.get("meshes") or []:
        for prim in mesh.get("primitives") or []:
            attrs = prim.get("attributes") or {}
            if "POSITION" not in attrs:
                continue
            po, ps, pc, _ = _acc_layout(gltf, int(attrs["POSITION"]))
            pos = _read_vec3(bin_buf, po, ps, pc)
            faces = _read_indices(gltf, bin_buf, prim, len(pos)).astype(np.int32)
            if "NORMAL" in attrs:
                no, ns, nc, _ = _acc_layout(gltf, int(attrs["NORMAL"]))
                nrm = _read_vec3(bin_buf, no, ns, nc) if nc == len(pos) else compute_welded_normals(pos, faces)
            else:
                nrm = compute_welded_normals(pos, faces)
            pos_all.append(pos)
            nrm_all.append(nrm)
            if len(faces) > 0:
                face_all.append(faces + v_off)
            v_off += len(pos)
    return MeshData(
        object_id=object_id,
        positions=np.vstack(pos_all).astype(np.float32),
        normals=np.vstack(nrm_all).astype(np.float32),
        faces=np.vstack(face_all).astype(np.int32),
    )


def _compute_exterior_bidirectional_metrics(
    inner_mesh: MeshData,
    outer_mesh: MeshData,
    body_mesh: MeshData,
) -> dict[str, Any]:
    """Compare legacy outer_vs_inner_all against exterior-only bidirectional metrics."""
    b_pts = body_mesh.positions.astype(np.float64)
    b_nrm = body_mesh.normals.astype(np.float64)
    i_pts = inner_mesh.positions.astype(np.float64)
    i_nrm = inner_mesh.normals.astype(np.float64)
    o_pts = outer_mesh.positions.astype(np.float64)
    o_nrm = outer_mesh.normals.astype(np.float64)
    center_xz = np.array([float(b_pts[:, 0].mean()), float(b_pts[:, 2].mean())], dtype=np.float64)

    # Legacy v2.1 metric (all inner vertices including inner lining)
    legacy_oi = measure_signed_distance_metrics(o_pts, o_nrm, i_pts, i_nrm, body_center_xz=center_xz)
    outer_vs_body = measure_signed_distance_metrics(o_pts, o_nrm, b_pts, b_nrm, body_center_xz=center_xz)
    inner_vs_body = measure_signed_distance_metrics(i_pts, i_nrm, b_pts, b_nrm, body_center_xz=center_xz)

    # Exterior-surface filtered bidirectional metrics
    i_ext_mask = _outer_surface_mask(i_pts, i_nrm, center_xz)
    o_ext_mask = _outer_surface_mask(o_pts, o_nrm, center_xz)
    i_ext_pts, i_ext_nrm = i_pts[i_ext_mask], i_nrm[i_ext_mask]
    o_ext_pts, o_ext_nrm = o_pts[o_ext_mask], o_nrm[o_ext_mask]

    i_tree = _NearestNeighborIndex(i_ext_pts)
    sd_oi, _ = _signed_distance_and_normals(o_ext_pts, i_tree, i_ext_pts, i_ext_nrm)
    oi_pen = sd_oi < 0.0

    # Restrict reverse inner-outside-outer check to the overlapping vertical zone of outer
    oy_lo, oy_hi = float(o_ext_pts[:, 1].min()), float(o_ext_pts[:, 1].max())
    i_overlap = (i_ext_pts[:, 1] >= oy_lo + 0.015) & (i_ext_pts[:, 1] <= oy_hi - 0.025)
    i_chk_pts = i_ext_pts[i_overlap]
    if len(i_chk_pts) > 0:
        o_tree = _NearestNeighborIndex(o_ext_pts)
        sd_io, _ = _signed_distance_and_normals(i_chk_pts, o_tree, o_ext_pts, o_ext_nrm)
        io_out = sd_io > 0.0
        io_rate = round(float(io_out.mean()), 4)
        io_max_mm = round(float(sd_io[io_out].max() * 1000.0), 2) if np.any(io_out) else 0.0
        io_p95_mm = round(float(np.percentile(sd_io[io_out], 95) * 1000.0), 2) if np.any(io_out) else 0.0
        io_cnt = int(io_out.sum())
    else:
        io_rate = 0.0
        io_max_mm = 0.0
        io_p95_mm = 0.0
        io_cnt = 0

    return {
        "legacy_outer_vs_inner_all_rate": float(legacy_oi.outer_surface_visible_clip_rate),
        "legacy_outer_vs_inner_min_sd_mm": round(float(legacy_oi.min_signed_distance_m) * 1000.0, 2),
        "ext_outer_vs_inner_clip_rate": round(float(oi_pen.mean()), 4),
        "ext_outer_vs_inner_min_sd_mm": round(float(sd_oi.min() * 1000.0), 2) if len(sd_oi) else 0.0,
        "ext_outer_vs_inner_pen_count": int(oi_pen.sum()),
        "ext_inner_outside_outer_rate": io_rate,
        "ext_inner_outside_outer_count": io_cnt,
        "ext_inner_max_protrude_mm": io_max_mm,
        "ext_inner_p95_protrude_mm": io_p95_mm,
        "inner_ext_fraction": round(float(i_ext_mask.mean()), 4),
        "outer_ext_fraction": round(float(o_ext_mask.mean()), 4),
        "outer_vs_body_clip_rate": float(outer_vs_body.outer_surface_visible_clip_rate),
        "outer_vs_body_min_sd_mm": round(float(outer_vs_body.min_signed_distance_m) * 1000.0, 2),
        "inner_vs_body_clip_rate": float(inner_vs_body.outer_surface_visible_clip_rate),
        "inner_vs_body_min_sd_mm": round(float(inner_vs_body.min_signed_distance_m) * 1000.0, 2),
    }


def _call_adapt_compat(
    garment_bytes: bytes,
    body_bytes: bytes,
    *,
    slot: str,
    body_meas: dict[str, Any],
    target_size: str,
    target_chart: dict[str, Any],
    ref_chart: dict[str, Any],
    chart_all: dict[str, dict[str, float]],
    inner_bytes: bytes | None = None,
    inner_size_chart: dict[str, Any] | None = None,
) -> tuple[bytes, Any]:
    """Call adapt_garment_glb cleanly across both V2.1 baseline and V2.2 signatures."""
    sig = inspect.signature(adapt_garment_glb)
    kwargs: dict[str, Any] = {
        "slot": slot,
        "body_measurements": body_meas,
        "target_size": target_size,
        "target_size_chart": target_chart,
        "reference_size_chart": ref_chart,
        "size_chart_all": chart_all,
        "inner_garment_glb_bytes": inner_bytes,
        "reparse_final": True,
    }
    if "inner_size_chart" in sig.parameters:
        kwargs["inner_size_chart"] = inner_size_chart
    return adapt_garment_glb(garment_bytes, body_bytes, **kwargs)


def _select_cases(spec: str) -> list[dict[str, str]]:
    s = spec.strip().lower()
    if s == "3cases":
        return list(CASES_3)
    if s == "12cases":
        return list(CASES_12)
    if s == "288cases":
        return build_288_cases()
    wanted = {x.strip() for x in spec.split(",") if x.strip()}
    chosen = [c for c in CASES_12 if c["id"] in wanted]
    seen = {c["id"] for c in chosen}
    for c in build_288_cases():
        if c["id"] in wanted and c["id"] not in seen:
            chosen.append(c)
            seen.add(c["id"])
    if not chosen:
        raise ValueError(f"无法解析 --cases={spec}")
    return chosen


def main() -> int:
    parser = argparse.ArgumentParser(description="V2.2 叠穿遮挡离线诊断与回归基准工具")
    parser.add_argument("--cases", default="3cases", help="3cases | 12cases | 288cases | 01,02,03")
    parser.add_argument("--output-dir", required=True, help="派生输出目录（请放 outputs/ 下）")
    parser.add_argument("--tag", default="v22", help="运行标签（如 v21-baseline / v22-after）")
    parser.add_argument("--resume", action="store_true", help="跳过已完成写入 results.jsonl 的 case")
    parser.add_argument("--save-glb", action="store_true", help="保存适配后的独立 GLB 供 B 岗 WebGL 渲染")
    parser.add_argument("--save-png", action="store_true", help="保存每组拼接标注对比图与 8 视角热力图")
    parser.add_argument("--save-png-threshold", type=float, default=-1.0, help="仅当 worst_view_saer >= 阈值时保存 PNG（默认 -1 全部保存）")
    parser.add_argument("--include-bottom-on-03", action="store_true", help="为 03 组额外加载 bottom-002 核查膝盖与下装")
    parser.add_argument("--zone-annotations", default="", help="A 岗提供的覆盖区与合法露边 JSON 路径")
    parser.add_argument("--width", type=int, default=240, help="离线光栅渲染宽度")
    parser.add_argument("--height", type=int, default=320, help="离线光栅渲染高度")
    parser.add_argument("--depth-tol-mm", type=float, default=1.5, help="深度领先容差（mm）")
    parser.add_argument("--geom-only", action="store_true", help="跳过全量 8 方位软光栅，仅跑真实链式 GLB 适配与双向几何+物理冲突检测")
    parser.add_argument("--raster-suspicious-max", type=int, default=0, help="在 --geom-only 后对非 incompatible 最差 Top-K 疑似漏检样本补跑 8 方位光栅与 PNG")
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = out_dir / "results.jsonl"
    cases = _select_cases(args.cases)

    presets_raw = json.loads(DEFAULT_PRESETS_SPEC.read_text(encoding="utf-8"))["presets"]
    presets = {p["preset_id"]: p for p in presets_raw}
    catalog_raw = json.loads(DEFAULT_CATALOG_SPEC.read_text(encoding="utf-8"))["products"]
    products = {p["asset_id"]: p for p in catalog_raw}

    zone_map: dict[str, Any] = {}
    if args.zone_annotations:
        zp = Path(args.zone_annotations)
        if zp.exists():
            zone_map = json.loads(zp.read_text(encoding="utf-8")).get("garments", {})

    # Cache raw assets in memory
    body_cache: dict[str, bytes] = {}
    garment_cache: dict[str, bytes] = {}
    body_mesh_cache: dict[str, MeshData] = {}
    for pid, pinfo in presets.items():
        if pid in ("preset-s", "preset-m", "preset-l"):
            raw = (REPO_DIR / pinfo["asset_file"]).read_bytes()
            body_cache[pid] = raw
            body_mesh_cache[pid] = _extract_mesh(raw, ID_BODY)
    for aid in ("top-001", "top-002", "top-003", "outer-001", "outer-002", "bottom-002"):
        p = DEFAULT_GARMENTS_DIR / f"{aid}.glb"
        if p.exists():
            garment_cache[aid] = p.read_bytes()

    done_ids: set[str] = set()
    existing_records: list[dict[str, Any]] = []
    if args.resume and jsonl_path.exists():
        for line in jsonl_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            done_ids.add(rec["case_id"])
            existing_records.append(rec)

    a_tpl_path = out_dir / "a_zone_annotation_template.json"
    if not a_tpl_path.exists():
        build_a_zone_annotation_template(a_tpl_path)

    git_rev = _git_commit()
    depth_tol_m = float(args.depth_tol_mm) / 1000.0
    b_manifest_cases: list[dict[str, Any]] = []
    records = list(existing_records)
    failures: list[dict[str, str]] = []
    t_start_all = time.perf_counter()

    # Reuse adapted inner top bytes across identical (preset, inner, inner_size) inside a batch run (deterministic!)
    inner_memo: dict[tuple[str, str, str], tuple[bytes, Any, float]] = {}

    with jsonl_path.open("a", encoding="utf-8") as jf:
        for idx, case in enumerate(cases, start=1):
            cid = case["id"]
            if cid in done_ids:
                continue
            try:
                preset_id = case["preset"]
                inner_id = case["inner"]
                inner_sz = case["inner_size"]
                outer_id = case["outer"]
                outer_sz = case["outer_size"]

                body_bytes = body_cache[preset_id]
                body_meas = presets[preset_id]
                body_mesh = body_mesh_cache[preset_id]

                in_chart_all = products[inner_id]["size_chart"]
                out_chart_all = products[outer_id]["size_chart"]

                # Step 1: Adapt inner top (or reuse exact deterministic bytes)
                ikey = (preset_id, inner_id, inner_sz)
                if ikey in inner_memo:
                    adapted_inner_bytes, inner_rep, inner_ms = inner_memo[ikey]
                else:
                    t0 = time.perf_counter()
                    adapted_inner_bytes, inner_rep = _call_adapt_compat(
                        garment_cache[inner_id],
                        body_bytes,
                        slot="inner_top",
                        body_meas=body_meas,
                        target_size=inner_sz,
                        target_chart=in_chart_all[inner_sz],
                        ref_chart=in_chart_all["M"],
                        chart_all=in_chart_all,
                    )
                    inner_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                    inner_memo[ikey] = (adapted_inner_bytes, inner_rep, inner_ms)

                # Step 2: Adapt outerwear referencing THIS exact adapted inner GLB bytes
                t1 = time.perf_counter()
                adapted_outer_bytes, outer_rep = _call_adapt_compat(
                    garment_cache[outer_id],
                    body_bytes,
                    slot="outerwear",
                    body_meas=body_meas,
                    target_size=outer_sz,
                    target_chart=out_chart_all[outer_sz],
                    ref_chart=out_chart_all["M"],
                    chart_all=out_chart_all,
                    inner_bytes=adapted_inner_bytes,
                    inner_size_chart=in_chart_all[inner_sz],
                )
                outer_ms = round((time.perf_counter() - t1) * 1000.0, 1)

                # Optional bottom on Case 03 to verify knee & leg fit
                adapted_bottom_bytes: bytes | None = None
                bottom_mesh: MeshData | None = None
                bottom_info: dict[str, Any] | None = None
                if args.include_bottom_on_03 and cid == "03" and "bottom-002" in garment_cache:
                    b_chart = products["bottom-002"]["size_chart"]
                    adapted_bottom_bytes, brep = _call_adapt_compat(
                        garment_cache["bottom-002"],
                        body_bytes,
                        slot="bottom",
                        body_meas=body_meas,
                        target_size="L",
                        target_chart=b_chart["L"],
                        ref_chart=b_chart["M"],
                        chart_all=b_chart,
                    )
                    bottom_mesh = _extract_mesh(adapted_bottom_bytes, ID_BOTTOM)
                    b_pts = bottom_mesh.positions.astype(np.float64)
                    b_nrm = bottom_mesh.normals.astype(np.float64)
                    b_body = measure_signed_distance_metrics(
                        b_pts, b_nrm, body_mesh.positions.astype(np.float64), body_mesh.normals.astype(np.float64)
                    )
                    bottom_info = {
                        "asset_id": "bottom-002",
                        "size": "L",
                        "body_clip_rate": float(b_body.outer_surface_visible_clip_rate),
                        "min_sd_mm": round(float(b_body.min_signed_distance_m) * 1000.0, 2),
                        "sha256": _sha256(adapted_bottom_bytes)[:16],
                        "fit_category": brep.fit_category,
                    }

                # Reparse final GLBs for both geometric audit & 8-view rasterizer
                inner_mesh = _extract_mesh(adapted_inner_bytes, ID_INNER)
                outer_mesh = _extract_mesh(adapted_outer_bytes, ID_OUTER)
                geom_metrics = _compute_exterior_bidirectional_metrics(inner_mesh, outer_mesh, body_mesh)

                b_min = body_mesh.positions.min(axis=0).astype(np.float64)
                b_max = body_mesh.positions.max(axis=0).astype(np.float64)
                cam = build_default_camera(
                    (b_min, b_max),
                    include_bottom=(bottom_mesh is not None),
                    width=args.width,
                    height=args.height,
                )

                mv = None
                saer_dict: dict[str, Any]
                views_list: list[dict[str, Any]]
                if not args.geom_only:
                    png_prefix: Path | None = None
                    if args.save_png and args.save_png_threshold < 0:
                        png_prefix = out_dir / "png" / f"case_{cid}_{preset_id}_{inner_id}_{inner_sz}_{outer_id}_{outer_sz}"

                    mv = evaluate_layered_8view(
                        body_mesh=body_mesh,
                        inner_mesh=inner_mesh,
                        outer_mesh=outer_mesh,
                        bottom_mesh=bottom_mesh,
                        camera=cam,
                        depth_tolerance_m=depth_tol_m,
                        zone_annotation=zone_map.get(outer_id),
                        save_png_prefix=png_prefix,
                        title_label=f"{args.tag.upper()} CASE {cid}: {preset_id} {inner_id}({inner_sz})+{outer_id}({outer_sz})",
                    )

                    # Conditional PNG save for large batches (e.g., 288 cases)
                    if args.save_png and args.save_png_threshold >= 0 and mv.worst_view_saer >= args.save_png_threshold:
                        mv = evaluate_layered_8view(
                            body_mesh=body_mesh,
                            inner_mesh=inner_mesh,
                            outer_mesh=outer_mesh,
                            bottom_mesh=bottom_mesh,
                            camera=cam,
                            depth_tolerance_m=depth_tol_m,
                            zone_annotation=zone_map.get(outer_id),
                            save_png_prefix=out_dir / "png" / f"case_{cid}_{preset_id}_{inner_id}_{inner_sz}_{outer_id}_{outer_sz}",
                            title_label=f"{args.tag.upper()} CASE {cid}: {preset_id} {inner_id}({inner_sz})+{outer_id}({outer_sz})",
                        )
                    saer_dict = {
                        "mean_8view_saer": mv.mean_8view_saer,
                        "worst_view_saer": mv.worst_view_saer,
                        "worst_azimuth_deg": mv.worst_azimuth_deg,
                        "worst_inner_saer": mv.worst_inner_saer,
                        "worst_body_saer": mv.worst_body_saer,
                        "max_connected_patch_px": mv.max_connected_patch_px,
                        "mean_backface_hole_rate": mv.mean_backface_hole_rate,
                        "zone_source": mv.zone_source,
                        "depth_tolerance_mm": args.depth_tol_mm,
                    }
                    views_list = [asdict(v) for v in mv.views]
                else:
                    saer_dict = {
                        "mean_8view_saer": None,
                        "worst_view_saer": None,
                        "worst_azimuth_deg": None,
                        "worst_inner_saer": None,
                        "worst_body_saer": None,
                        "max_connected_patch_px": None,
                        "mean_backface_hole_rate": None,
                        "zone_source": "geom_only_skipped",
                        "depth_tolerance_mm": args.depth_tol_mm,
                    }
                    views_list = []

                glb_paths: dict[str, str] = {}
                if args.save_glb:
                    gdir = out_dir / "glb" / f"case_{cid}"
                    gdir.mkdir(parents=True, exist_ok=True)
                    bp = gdir / f"{preset_id}.glb"
                    ip = gdir / f"{inner_id}_{inner_sz}.glb"
                    op = gdir / f"{outer_id}_{outer_sz}.glb"
                    if not bp.exists():
                        bp.write_bytes(body_bytes)
                    ip.write_bytes(adapted_inner_bytes)
                    op.write_bytes(adapted_outer_bytes)
                    glb_paths = {"body": str(bp), "inner": str(ip), "outer": str(op)}
                    if adapted_bottom_bytes is not None:
                        btp = gdir / "bottom-002_L.glb"
                        btp.write_bytes(adapted_bottom_bytes)
                        glb_paths["bottom"] = str(btp)

                    b_manifest_cases.append({
                        "case_id": cid,
                        "preset": preset_id,
                        "inner": f"{inner_id}:{inner_sz}",
                        "outer": f"{outer_id}:{outer_sz}",
                        "bottom": "bottom-002:L" if adapted_bottom_bytes else None,
                        "camera": mv.camera if mv is not None else cam.to_dict(),
                        "azimuths_deg": [0, 45, 90, 135, 180, 225, 270, 315],
                        "glb_files": glb_paths,
                        "sha256": {
                            "body": _sha256(body_bytes),
                            "inner": _sha256(adapted_inner_bytes),
                            "outer": _sha256(adapted_outer_bytes),
                        },
                        "offline_worst_saer": mv.worst_view_saer if mv is not None else None,
                        "offline_worst_azimuth_deg": mv.worst_azimuth_deg if mv is not None else None,
                        "note": "请 B 岗在真实 WebGL PBR 场景按以上 camera 与 azimuths 截屏核验，以区分材质/光影与几何问题。",
                    })

                outer_rep_dict = outer_rep.to_dict() if hasattr(outer_rep, "to_dict") else asdict(outer_rep)
                rec: dict[str, Any] = {
                    "case_id": cid,
                    "tag": args.tag,
                    "git_commit": git_rev,
                    "algo_version": outer_rep_dict.get("algo_version", ADAPTATION_ALGO_VERSION),
                    "metric_version": outer_rep_dict.get("metric_version", "metric-v2.1"),
                    "preset": preset_id,
                    "inner": inner_id,
                    "inner_size": inner_sz,
                    "outer": outer_id,
                    "outer_size": outer_sz,
                    "input_sha256": {
                        "body": _sha256(body_bytes)[:16],
                        "inner_raw": _sha256(garment_cache[inner_id])[:16],
                        "outer_raw": _sha256(garment_cache[outer_id])[:16],
                    },
                    "output_sha256": {
                        "inner_adapted": _sha256(adapted_inner_bytes)[:16],
                        "outer_adapted": _sha256(adapted_outer_bytes)[:16],
                    },
                    "runtime_ms": {
                        "inner_adapt_ms": inner_ms,
                        "outer_adapt_ms": outer_ms,
                    },
                    "confidence_level": outer_rep_dict.get("confidence_level"),
                    "fit_category": outer_rep_dict.get("fit_category"),
                    "layer_conflict_level": outer_rep_dict.get("layer_conflict_level", "not_evaluated_v21"),
                    "layer_conflict_reasons": outer_rep_dict.get("layer_conflict_reasons", []),
                    "recommended_client_action": outer_rep_dict.get("recommended_client_action", "not_evaluated_v21"),
                    "seam_exceed_05mm_count": outer_rep_dict.get("quality", {}).get("seam_exceed_05mm_count", 0),
                    "p95_edge_stretch_ratio": outer_rep_dict.get("quality", {}).get("p95_edge_stretch_ratio", 1.0),
                    "outer_p95_gap_mm": outer_rep_dict.get("collision_final", {}).get("p95_gap_mm", 0.0),
                    "outer_median_gap_mm": outer_rep_dict.get("collision_final", {}).get("median_gap_mm", 0.0),
                    "geom": geom_metrics,
                    "saer": saer_dict,
                    "views": views_list,
                    "summary_png": mv.summary_image_path if mv is not None else None,
                    "strip_png": mv.strip_image_path if mv is not None else None,
                    "bottom_check": bottom_info,
                }
                jf.write(json.dumps(rec, ensure_ascii=False) + "\n")
                jf.flush()
                records.append(rec)

                if len(cases) <= 24 or idx % 24 == 0 or idx == len(cases):
                    saer_msg = (
                        f"SAER mean={mv.mean_8view_saer*100:.2f}% worst={mv.worst_view_saer*100:.2f}%@{mv.worst_azimuth_deg}deg patch={mv.max_connected_patch_px}px"
                        if mv is not None
                        else f"GEOM_ONLY conflict={rec['layer_conflict_level']} conf={rec['confidence_level']}"
                    )
                    print(
                        f"[{idx:3d}/{len(cases)}] {cid} {preset_id} {inner_id}({inner_sz})+{outer_id}({outer_sz}) | "
                        f"legacy={geom_metrics['legacy_outer_vs_inner_all_rate']*100:.2f}% "
                        f"extOI={geom_metrics['ext_outer_vs_inner_clip_rate']*100:.2f}% "
                        f"extIO={geom_metrics['ext_inner_outside_outer_rate']*100:.2f}% "
                        f"OBody={geom_metrics['outer_vs_body_clip_rate']*100:.2f}% | "
                        f"{saer_msg} | {outer_ms:.0f}ms",
                        flush=True,
                    )
            except Exception as exc:
                failures.append({"case_id": cid, "error": f"{type(exc).__name__}: {exc}"})
                print(f"[FAIL] {cid}: {exc}", flush=True)

    # Save CSV summary & aggregate JSON
    csv_path = out_dir / "summary.csv"
    fieldnames = [
        "case_id", "preset", "inner", "inner_size", "outer", "outer_size",
        "algo_version", "confidence_level", "layer_conflict_level", "recommended_client_action",
        "legacy_outer_vs_inner_all_rate", "ext_outer_vs_inner_clip_rate",
        "ext_inner_outside_outer_rate", "ext_inner_max_protrude_mm",
        "outer_vs_body_clip_rate", "outer_vs_body_min_sd_mm",
        "mean_8view_saer", "worst_view_saer", "worst_azimuth_deg",
        "worst_inner_saer", "worst_body_saer", "max_connected_patch_px",
        "mean_backface_hole_rate", "outer_p95_gap_mm", "p95_edge_stretch_ratio",
        "seam_exceed_05mm_count", "outer_adapt_ms",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as cf:
        writer = csv.DictWriter(cf, fieldnames=fieldnames)
        writer.writeheader()
        for r in records:
            writer.writerow({
                "case_id": r["case_id"],
                "preset": r["preset"],
                "inner": r["inner"],
                "inner_size": r["inner_size"],
                "outer": r["outer"],
                "outer_size": r["outer_size"],
                "algo_version": r["algo_version"],
                "confidence_level": r["confidence_level"],
                "layer_conflict_level": r["layer_conflict_level"],
                "recommended_client_action": r["recommended_client_action"],
                "legacy_outer_vs_inner_all_rate": r["geom"]["legacy_outer_vs_inner_all_rate"],
                "ext_outer_vs_inner_clip_rate": r["geom"]["ext_outer_vs_inner_clip_rate"],
                "ext_inner_outside_outer_rate": r["geom"]["ext_inner_outside_outer_rate"],
                "ext_inner_max_protrude_mm": r["geom"]["ext_inner_max_protrude_mm"],
                "outer_vs_body_clip_rate": r["geom"]["outer_vs_body_clip_rate"],
                "outer_vs_body_min_sd_mm": r["geom"]["outer_vs_body_min_sd_mm"],
                "mean_8view_saer": r["saer"]["mean_8view_saer"],
                "worst_view_saer": r["saer"]["worst_view_saer"],
                "worst_azimuth_deg": r["saer"]["worst_azimuth_deg"],
                "worst_inner_saer": r["saer"]["worst_inner_saer"],
                "worst_body_saer": r["saer"]["worst_body_saer"],
                "max_connected_patch_px": r["saer"]["max_connected_patch_px"],
                "mean_backface_hole_rate": r["saer"]["mean_backface_hole_rate"],
                "outer_p95_gap_mm": r["outer_p95_gap_mm"],
                "p95_edge_stretch_ratio": r["p95_edge_stretch_ratio"],
                "seam_exceed_05mm_count": r["seam_exceed_05mm_count"],
                "outer_adapt_ms": r["runtime_ms"]["outer_adapt_ms"],
            })

    if b_manifest_cases:
        (out_dir / "b_handoff_manifest.json").write_text(
            json.dumps(
                {
                    "tag": args.tag,
                    "git_commit": git_rev,
                    "total_cases": len(b_manifest_cases),
                    "honesty_note": "供 B 岗使用真实 WebGL PBR 场景以相同相机参数复核截屏；离线光栅图不可冒充 PBR 截图。",
                    "cases": b_manifest_cases,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    # Optional post-pass: 8-view rasterize Top-K worst non-incompatible suspicious combos
    suspicious_results: list[dict[str, Any]] = []
    if args.geom_only and args.raster_suspicious_max > 0 and records:
        candidates = [r for r in records if r.get("layer_conflict_level") != "incompatible"]
        candidates.sort(
            key=lambda r: max(
                float(r["geom"]["ext_inner_outside_outer_rate"]),
                float(r["geom"]["ext_outer_vs_inner_clip_rate"]),
                float(r["geom"]["outer_vs_body_clip_rate"]),
            ),
            reverse=True,
        )
        top_k = candidates[: args.raster_suspicious_max]
        print(f"Running 8-view suspicious raster check on Top-{len(top_k)} non-incompatible cases...", flush=True)
        for s_idx, rec in enumerate(top_k, start=1):
            pid = rec["preset"]
            iid, isz = rec["inner"], rec["inner_size"]
            oid, osz = rec["outer"], rec["outer_size"]
            cid = rec["case_id"]
            b_bytes = body_cache[pid]
            b_meas = presets[pid]
            b_mesh = body_mesh_cache[pid]
            in_all = products[iid]["size_chart"]
            out_all = products[oid]["size_chart"]
            ikey = (pid, iid, isz)
            if ikey in inner_memo:
                ad_in, _, _ = inner_memo[ikey]
            else:
                ad_in, _ = _call_adapt_compat(
                    garment_cache[iid], b_bytes, slot="inner_top",
                    body_meas=b_meas, target_size=isz, target_chart=in_all[isz],
                    ref_chart=in_all["M"], chart_all=in_all,
                )
                inner_memo[ikey] = (ad_in, None, 0.0)
            ad_out, _ = _call_adapt_compat(
                garment_cache[oid], b_bytes, slot="outerwear",
                body_meas=b_meas, target_size=osz, target_chart=out_all[osz],
                ref_chart=out_all["M"], chart_all=out_all,
                inner_bytes=ad_in, inner_size_chart=in_all[isz],
            )
            im = _extract_mesh(ad_in, ID_INNER)
            om = _extract_mesh(ad_out, ID_OUTER)
            b_min = b_mesh.positions.min(axis=0).astype(np.float64)
            b_max = b_mesh.positions.max(axis=0).astype(np.float64)
            cam_s = build_default_camera((b_min, b_max), include_bottom=False, width=args.width, height=args.height)
            prefix_s = out_dir / "png_suspicious" / f"susp_{s_idx}_{cid}_{pid}_{iid}_{isz}_{oid}_{osz}"
            mv_s = evaluate_layered_8view(
                body_mesh=b_mesh, inner_mesh=im, outer_mesh=om, camera=cam_s,
                depth_tolerance_m=depth_tol_m, zone_annotation=zone_map.get(oid),
                save_png_prefix=prefix_s,
                title_label=f"SUSP-{s_idx} {cid}: {pid} {iid}({isz})+{oid}({osz})",
            )
            s_entry = {
                "rank": s_idx,
                "case_id": cid,
                "combo": f"{pid} {iid}({isz})+{oid}({osz})",
                "layer_conflict_level": rec["layer_conflict_level"],
                "confidence_level": rec["confidence_level"],
                "geom": rec["geom"],
                "saer": {
                    "mean_8view_saer": mv_s.mean_8view_saer,
                    "worst_view_saer": mv_s.worst_view_saer,
                    "worst_azimuth_deg": mv_s.worst_azimuth_deg,
                    "worst_inner_saer": mv_s.worst_inner_saer,
                    "worst_body_saer": mv_s.worst_body_saer,
                    "max_connected_patch_px": mv_s.max_connected_patch_px,
                    "mean_backface_hole_rate": mv_s.mean_backface_hole_rate,
                },
                "summary_png": mv_s.summary_image_path,
                "strip_png": mv_s.strip_image_path,
            }
            suspicious_results.append(s_entry)
            print(
                f"  [SUSP {s_idx}/{len(top_k)}] {cid} {s_entry['combo']} | conflict={rec['layer_conflict_level']} | "
                f"SAER mean={mv_s.mean_8view_saer*100:.2f}% worst={mv_s.worst_view_saer*100:.2f}%@{mv_s.worst_azimuth_deg}deg "
                f"(in={mv_s.worst_inner_saer*100:.2f}% bd={mv_s.worst_body_saer*100:.2f}%) patch={mv_s.max_connected_patch_px}px",
                flush=True,
            )
        (out_dir / "suspicious_raster.json").write_text(
            json.dumps({"tag": args.tag, "git_commit": git_rev, "top_k": suspicious_results}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    elapsed_s = round(time.perf_counter() - t_start_all, 2)
    conflict_counts: dict[str, int] = {}
    for r in records:
        lv = str(r.get("layer_conflict_level", "unknown"))
        conflict_counts[lv] = conflict_counts.get(lv, 0) + 1
    raster_records = [r for r in records if r["saer"]["worst_view_saer"] is not None]
    if raster_records:
        worst_sorted = sorted(raster_records, key=lambda r: r["saer"]["worst_view_saer"], reverse=True)
        agg = {
            "tag": args.tag,
            "git_commit": git_rev,
            "mode": "full_8view_raster",
            "requested_cases": len(cases),
            "completed_cases": len(records),
            "failed_cases": failures,
            "conflict_counts": conflict_counts,
            "elapsed_s": elapsed_s,
            "mean_8view_saer_avg": round(float(np.mean([r["saer"]["mean_8view_saer"] for r in raster_records])), 4),
            "worst_view_saer_max": worst_sorted[0]["saer"]["worst_view_saer"],
            "worst_case_id": worst_sorted[0]["case_id"],
            "top5_worst": [
                {
                    "case_id": r["case_id"],
                    "combo": f"{r['preset']} {r['inner']}({r['inner_size']})+{r['outer']}({r['outer_size']})",
                    "worst_view_saer": r["saer"]["worst_view_saer"],
                    "worst_azimuth_deg": r["saer"]["worst_azimuth_deg"],
                    "mean_8view_saer": r["saer"]["mean_8view_saer"],
                    "ext_inner_outside_outer_rate": r["geom"]["ext_inner_outside_outer_rate"],
                    "outer_vs_body_clip_rate": r["geom"]["outer_vs_body_clip_rate"],
                }
                for r in worst_sorted[:5]
            ],
        }
    else:
        geom_sorted = sorted(
            records,
            key=lambda r: max(
                float(r["geom"]["ext_inner_outside_outer_rate"]),
                float(r["geom"]["ext_outer_vs_inner_clip_rate"]),
                float(r["geom"]["outer_vs_body_clip_rate"]),
            ),
            reverse=True,
        )
        non_incomp = [r for r in geom_sorted if r.get("layer_conflict_level") != "incompatible"]
        agg = {
            "tag": args.tag,
            "git_commit": git_rev,
            "mode": "geom_only_plus_suspicious_raster",
            "requested_cases": len(cases),
            "completed_cases": len(records),
            "failed_cases": failures,
            "conflict_counts": conflict_counts,
            "elapsed_s": elapsed_s,
            "suspicious_raster_count": len(suspicious_results),
            "mean_ext_oi_pct": round(float(np.mean([r["geom"]["ext_outer_vs_inner_clip_rate"] for r in records])) * 100, 2) if records else 0.0,
            "mean_ext_io_pct": round(float(np.mean([r["geom"]["ext_inner_outside_outer_rate"] for r in records])) * 100, 2) if records else 0.0,
            "mean_obody_pct": round(float(np.mean([r["geom"]["outer_vs_body_clip_rate"] for r in records])) * 100, 2) if records else 0.0,
            "seam_exceed_total": sum(int(r.get("seam_exceed_05mm_count", 0)) for r in records),
            "top5_worst_all": [
                {
                    "case_id": r["case_id"],
                    "combo": f"{r['preset']} {r['inner']}({r['inner_size']})+{r['outer']}({r['outer_size']})",
                    "conflict": r["layer_conflict_level"],
                    "ext_oi": r["geom"]["ext_outer_vs_inner_clip_rate"],
                    "ext_io": r["geom"]["ext_inner_outside_outer_rate"],
                    "obody": r["geom"]["outer_vs_body_clip_rate"],
                }
                for r in geom_sorted[:5]
            ],
            "top5_worst_non_incompatible": [
                {
                    "case_id": r["case_id"],
                    "combo": f"{r['preset']} {r['inner']}({r['inner_size']})+{r['outer']}({r['outer_size']})",
                    "conflict": r["layer_conflict_level"],
                    "ext_oi": r["geom"]["ext_outer_vs_inner_clip_rate"],
                    "ext_io": r["geom"]["ext_inner_outside_outer_rate"],
                    "obody": r["geom"]["outer_vs_body_clip_rate"],
                }
                for r in non_incomp[:5]
            ],
        }
    (out_dir / "aggregate.json").write_text(json.dumps(agg, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"DONE tag={args.tag} completed={len(records)}/{len(cases)} failed={len(failures)} elapsed={elapsed_s}s out={out_dir}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
