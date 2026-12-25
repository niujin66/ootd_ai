"""Automated face-occlusion detector and multi-view overlay generator (V2.3 A2).

Uses a pure-NumPy orthographic Z-buffer rasterizer comparing:
1. Reference render: body + inner top (NO outerwear) -> calibrates visible face pixels
   strictly within the anatomical mouth / nose / eye height bands (excluding hair and
   non-face back/side self-occluded views).
2. Test render: body + inner top + FINAL reparsed adapted outerwear GLB.

Measures per-region occlusion ratio (pixels where outerwear sits strictly in front of
calibrated body face pixels) across azimuths ``[0, 45, -45, 90, -90, 180]``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np

REPO_DIR = Path(__file__).resolve().parents[2]
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from reconstruction.garment_adaptation import adapt_garment_glb  # noqa: E402
from reconstruction.tools.diagnose_layered_occlusion import (  # noqa: E402
    DEFAULT_CATALOG_SPEC,
    DEFAULT_GARMENTS_DIR,
    DEFAULT_PRESETS_SPEC,
    _extract_mesh,
)
from reconstruction.tools.layered_raster_eval import (  # noqa: E402
    ID_BODY,
    ID_INNER,
    ID_OUTER,
    MeshData,
    write_png_rgb,
)

FACE_BANDS_REL_HEIGHT: dict[str, tuple[float, float]] = {
    # Derived from person-001 (H=1.683m): mouth 1.45-1.50, nose 1.50-1.545, eyes 1.545-1.59
    "mouth": (0.858, 0.892),
    "nose": (0.892, 0.919),
    "eyes": (0.919, 0.946),
}
AZIMUTHS_DEG = (0, 45, -45, 90, -90, 180)
OCCLUSION_FAIL_THRESHOLD = 0.05  # >5% of calibrated mouth/nose/eye pixels covered -> FAIL


def _rotate_y(pts: np.ndarray, yaw_deg: float) -> np.ndarray:
    a = math.radians(yaw_deg)
    c, s = math.cos(a), math.sin(a)
    r = np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]], dtype=np.float64)
    return pts @ r.T


def _rasterize_ortho(
    meshes: list[tuple[MeshData, int]],
    *,
    yaw_deg: float,
    x_min: float,
    x_max: float,
    y_min: float,
    y_max: float,
    width: int = 240,
    height: int = 280,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (obj_id[H,W], depth_z[H,W], world_y[H,W]) where larger z is closer to camera."""
    obj_id = np.zeros((height, width), dtype=np.int32)
    z_buf = np.full((height, width), -1e9, dtype=np.float64)
    y_buf = np.full((height, width), -1e9, dtype=np.float64)

    sx = (width - 1) / max(x_max - x_min, 1e-6)
    sy = (height - 1) / max(y_max - y_min, 1e-6)

    for mesh, mid in meshes:
        if len(mesh.faces) == 0 or len(mesh.positions) == 0:
            continue
        p = _rotate_y(mesh.positions.astype(np.float64), yaw_deg)
        wy = p[:, 1]
        px = (p[:, 0] - x_min) * sx
        py = (y_max - p[:, 1]) * sy
        pz = p[:, 2]

        f = mesh.faces.astype(np.int64)
        # Filter triangles completely outside crop window
        x0, x1, x2 = px[f[:, 0]], px[f[:, 1]], px[f[:, 2]]
        y0, y1, y2 = py[f[:, 0]], py[f[:, 1]], py[f[:, 2]]
        z0, z1, z2 = pz[f[:, 0]], pz[f[:, 1]], pz[f[:, 2]]
        w0, w1, w2 = wy[f[:, 0]], wy[f[:, 1]], wy[f[:, 2]]

        bx0 = np.clip(np.floor(np.minimum(np.minimum(x0, x1), x2)).astype(np.int32), 0, width - 1)
        bx1 = np.clip(np.ceil(np.maximum(np.maximum(x0, x1), x2)).astype(np.int32), 0, width - 1)
        by0 = np.clip(np.floor(np.minimum(np.minimum(y0, y1), y2)).astype(np.int32), 0, height - 1)
        by1 = np.clip(np.ceil(np.maximum(np.maximum(y0, y1), y2)).astype(np.int32), 0, height - 1)

        in_view = (
            (np.maximum(np.maximum(x0, x1), x2) >= 0)
            & (np.minimum(np.minimum(x0, x1), x2) < width)
            & (np.maximum(np.maximum(y0, y1), y2) >= 0)
            & (np.minimum(np.minimum(y0, y1), y2) < height)
        )
        idxs = np.nonzero(in_view)[0]
        for ti in idxs:
            xa, ya, za, wa = x0[ti], y0[ti], z0[ti], w0[ti]
            xb, yb, zb, wb = x1[ti], y1[ti], z1[ti], w1[ti]
            xc, yc, zc, wc = x2[ti], y2[ti], z2[ti], w2[ti]
            denom = (yb - yc) * (xa - xc) + (xc - xb) * (ya - yc)
            if abs(denom) < 1e-8:
                continue
            inv_d = 1.0 / denom
            xs = np.arange(bx0[ti], bx1[ti] + 1, dtype=np.float64)[None, :]
            ys = np.arange(by0[ti], by1[ti] + 1, dtype=np.float64)[:, None]
            l1 = ((yb - yc) * (xs - xc) + (xc - xb) * (ys - yc)) * inv_d
            l2 = ((yc - ya) * (xs - xc) + (xa - xc) * (ys - yc)) * inv_d
            l3 = 1.0 - l1 - l2
            inside = (l1 >= -1e-4) & (l2 >= -1e-4) & (l3 >= -1e-4)
            if not np.any(inside):
                continue
            zz = l1 * za + l2 * zb + l3 * zc
            sub_z = z_buf[by0[ti] : by1[ti] + 1, bx0[ti] : bx1[ti] + 1]
            closer = inside & (zz > sub_z)
            if np.any(closer):
                sub_z[closer] = zz[closer]
                sub_id = obj_id[by0[ti] : by1[ti] + 1, bx0[ti] : bx1[ti] + 1]
                sub_id[closer] = mid
                sub_y = y_buf[by0[ti] : by1[ti] + 1, bx0[ti] : bx1[ti] + 1]
                sub_y[closer] = (l1 * wa + l2 * wb + l3 * wc)[closer]
    return obj_id, z_buf, y_buf


def evaluate_face_occlusion(
    body_mesh: MeshData,
    inner_mesh: MeshData,
    outer_mesh: MeshData,
    *,
    azimuths: tuple[int, ...] = AZIMUTHS_DEG,
    width: int = 200,
    height: int = 240,
    overlay_path: Path | None = None,
) -> dict[str, Any]:
    bpts = body_mesh.positions.astype(np.float64)
    b_min_y = float(bpts[:, 1].min())
    b_max_y = float(bpts[:, 1].max())
    body_h = max(b_max_y - b_min_y, 0.5)

    # Crop tightly around upper chest / neck / head for high face-pixel resolution
    crop_y_min = b_min_y + body_h * 0.68
    crop_y_max = b_max_y + body_h * 0.03
    crop_x_half = body_h * 0.20

    # Horizontal half-width of anterior face strip (avoids outer ears/hair)
    face_half_w = body_h * 0.048
    view_reports: list[dict[str, Any]] = []
    panels: list[np.ndarray] = []

    for yaw in azimuths:
        ref_id, ref_z, ref_y = _rasterize_ortho(
            [(body_mesh, ID_BODY), (inner_mesh, ID_INNER)],
            yaw_deg=yaw, x_min=-crop_x_half, x_max=crop_x_half,
            y_min=crop_y_min, y_max=crop_y_max, width=width, height=height,
        )
        tst_id, tst_z, _ = _rasterize_ortho(
            [(body_mesh, ID_BODY), (inner_mesh, ID_INNER), (outer_mesh, ID_OUTER)],
            yaw_deg=yaw, x_min=-crop_x_half, x_max=crop_x_half,
            y_min=crop_y_min, y_max=crop_y_max, width=width, height=height,
        )

        xs_world = np.linspace(-crop_x_half, crop_x_half, width)[None, :]
        # For side/back views, face is naturally self-occluded or invalid for frontal face check
        is_frontal_valid = abs(yaw) <= 50
        front_band_x = np.abs(xs_world) <= (face_half_w if abs(yaw) < 20 else face_half_w * 1.15)
        rel_y = (ref_y - b_min_y) / body_h

        region_metrics: dict[str, dict[str, Any]] = {}
        occluded_mask_any = np.zeros((height, width), dtype=bool)
        for rname, (rlo, rhi) in FACE_BANDS_REL_HEIGHT.items():
            if not is_frontal_valid:
                region_metrics[rname] = {"valid": False, "ref_px": 0, "occluded_px": 0, "rate": None}
                continue
            ref_mask = (ref_id == ID_BODY) & (rel_y >= rlo) & (rel_y < rhi) & front_band_x
            ref_px = int(ref_mask.sum())
            if ref_px < 10:
                region_metrics[rname] = {"valid": False, "ref_px": ref_px, "occluded_px": 0, "rate": None}
                continue
            occ_mask = ref_mask & (tst_id == ID_OUTER) & (tst_z > ref_z + 0.001)
            occ_px = int(occ_mask.sum())
            occluded_mask_any |= occ_mask
            region_metrics[rname] = {
                "valid": True,
                "ref_px": ref_px,
                "occluded_px": occ_px,
                "rate": round(occ_px / ref_px, 4),
            }

        valid_rates = [m["rate"] for m in region_metrics.values() if m["valid"] and m["rate"] is not None]
        view_max = max(valid_rates) if valid_rates else None
        view_reports.append(
            {
                "yaw_deg": yaw,
                "frontal_valid": is_frontal_valid,
                "regions": region_metrics,
                "max_region_occlusion": view_max,
                "status": (
                    "INVALID_NON_FRONTAL"
                    if not is_frontal_valid
                    else ("NEEDS_HUMAN_REVIEW" if view_max is None else ("FAIL" if view_max > OCCLUSION_FAIL_THRESHOLD else "PASS"))
                ),
            }
        )

        # Render annotated panel (gray bg, skin/body beige, inner blue, outer slate, occluded face RED)
        rgb = np.full((height, width, 3), (242, 240, 236), dtype=np.uint8)
        rgb[tst_id == ID_BODY] = (212, 179, 152)
        rgb[tst_id == ID_INNER] = (72, 92, 128)
        rgb[tst_id == ID_OUTER] = (96, 102, 110)
        # Draw subtle guide lines for mouth/nose/eye bands on frontal views
        if is_frontal_valid:
            for rlo, rhi in FACE_BANDS_REL_HEIGHT.values():
                for ry in (rlo, rhi):
                    wy = b_min_y + body_h * ry
                    py_i = int(round((crop_y_max - wy) / max(crop_y_max - crop_y_min, 1e-6) * (height - 1)))
                    if 0 <= py_i < height:
                        rgb[py_i, :] = (rgb[py_i, :].astype(np.int32) * 3 + np.array([60, 140, 200])) // 4
        rgb[occluded_mask_any] = (230, 42, 42)
        # Draw status bar strip at top (red bar if FAIL, green bar if PASS, gray if non-frontal)
        if not is_frontal_valid:
            rgb[:5, :] = (140, 148, 160)
        elif view_max is None:
            rgb[:5, :] = (230, 180, 40)
        elif view_max > OCCLUSION_FAIL_THRESHOLD:
            rgb[:5, :] = (220, 40, 40)
        else:
            rgb[:5, :] = (36, 160, 88)
        panels.append(rgb)

    if overlay_path is not None and panels:
        overlay_path.parent.mkdir(parents=True, exist_ok=True)
        sheet = np.concatenate(panels, axis=1)
        write_png_rgb(overlay_path, sheet)

    frontal_maxes = [v["max_region_occlusion"] for v in view_reports if v["frontal_valid"] and v["max_region_occlusion"] is not None]
    if not frontal_maxes:
        overall = "needs_human_review"
        max_occ = None
    else:
        max_occ = round(max(frontal_maxes), 4)
        overall = "FAIL" if max_occ > OCCLUSION_FAIL_THRESHOLD else "PASS"

    return {
        "overall_status": overall,
        "threshold": OCCLUSION_FAIL_THRESHOLD,
        "max_frontal_region_occlusion": max_occ,
        "views": view_reports,
        "overlay_png": str(overlay_path) if overlay_path else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate face (eyes/nose/mouth) occlusion by outerwear GLB (V2.3 A2)")
    parser.add_argument("--outer-dir", default=str(DEFAULT_GARMENTS_DIR))
    parser.add_argument("--outer-id", default="outer-002")
    parser.add_argument("--inner-id", default="top-002")
    parser.add_argument("--inner-size", default="M")
    parser.add_argument("--outer-size", default="M")
    parser.add_argument("--presets", default="preset-s,preset-m,preset-l")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--tag", default="eval")
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    presets_raw = json.loads(DEFAULT_PRESETS_SPEC.read_text(encoding="utf-8"))["presets"]
    presets = {p["preset_id"]: p for p in presets_raw}
    catalog_raw = json.loads(DEFAULT_CATALOG_SPEC.read_text(encoding="utf-8"))["products"]
    products = {p["asset_id"]: p for p in catalog_raw}

    outer_path = Path(args.outer_dir) / f"{args.outer_id}.glb"
    inner_path = DEFAULT_GARMENTS_DIR / f"{args.inner_id}.glb"
    outer_raw = outer_path.read_bytes()
    inner_raw = inner_path.read_bytes()

    results = []
    for pid in [x.strip() for x in args.presets.split(",") if x.strip()]:
        body_raw = (REPO_DIR / presets[pid]["asset_file"]).read_bytes()
        in_all = products[args.inner_id]["size_chart"]
        out_all = products[args.outer_id]["size_chart"]
        in_b, _ = adapt_garment_glb(
            inner_raw, body_raw, slot="inner_top",
            body_measurements=presets[pid], target_size=args.inner_size,
            target_size_chart=in_all[args.inner_size], reference_size_chart=in_all["M"],
            size_chart_all=in_all, reparse_final=True,
        )
        out_b, orep = adapt_garment_glb(
            outer_raw, body_raw, slot="outerwear",
            body_measurements=presets[pid], target_size=args.outer_size,
            target_size_chart=out_all[args.outer_size], reference_size_chart=out_all["M"],
            size_chart_all=out_all, inner_garment_glb_bytes=in_b,
            inner_size_chart=in_all[args.inner_size], reparse_final=True,
        )
        bm = _extract_mesh(body_raw, ID_BODY)
        im = _extract_mesh(in_b, ID_INNER)
        om = _extract_mesh(out_b, ID_OUTER)
        ov_png = out_dir / f"{args.tag}_{pid}_{args.outer_id}_{args.outer_size}.png"
        ev = evaluate_face_occlusion(bm, im, om, overlay_path=ov_png)
        ev["preset_id"] = pid
        ev["outer_raw_sha256"] = hashlib.sha256(outer_raw).hexdigest()[:16]
        ev["outer_adapted_sha256"] = hashlib.sha256(out_b).hexdigest()[:16]
        ev["layer_conflict_level"] = orep.layer_conflict_level
        ev["vertical_anchor_shift_mm"] = round(orep.vertical_anchor_shift_mm, 2)
        results.append(ev)
        print(
            f"[{args.tag}] {pid} {args.inner_id}({args.inner_size})+{args.outer_id}({args.outer_size}) -> "
            f"face_status={ev['overall_status']} max_frontal_occ={(ev['max_frontal_region_occlusion'] or 0)*100:.1f}% "
            f"layer={orep.layer_conflict_level} png={ov_png.name}"
        )

    out_json = out_dir / f"{args.tag}_face_occlusion.json"
    out_json.write_text(json.dumps({"tag": args.tag, "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
