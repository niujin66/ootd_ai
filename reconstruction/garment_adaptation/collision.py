"""Unified signed-distance clipping detection and damped two-stage collision resolution.

Unified sign convention:
- ``d(v) > 0``: outside the reference body/inner surface (safe gap).
- ``d(v) < 0``: inside / penetrating the reference surface (clipping).

Honesty boundary:
This module computes a lightweight **nearest-vertex + normal-projection
approximation** (NOT an exact global SDF, screen-space visible clipping area,
or real-world physical try-on accuracy). Both ``all_vertex_penetration_rate``
and ``outer_surface_visible_clip_rate`` (approximate outward-facing vertex
penetration ratio) are always reported alongside gap & penetration quantiles.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

try:
    from scipy.spatial import cKDTree as _SciPyKDTree
except Exception:  # pragma: no cover - fallback when scipy is absent
    _SciPyKDTree = None


class _NearestNeighborIndex:
    """Uses SciPy cKDTree when available, with a pure-NumPy chunked fallback."""

    def __init__(self, ref_pts: np.ndarray):
        self._ref = np.asarray(ref_pts, dtype=np.float32)
        self._tree = _SciPyKDTree(self._ref) if _SciPyKDTree is not None else None
        if self._tree is None and len(self._ref) > 6000:
            step = max(1, len(self._ref) // 6000)
            self._ref = self._ref[::step]

    def query(self, pts: np.ndarray, k: int = 1) -> tuple[np.ndarray, np.ndarray]:
        if self._tree is not None:
            try:
                dists, idxs = self._tree.query(pts, k=k, workers=-1)
            except TypeError:
                dists, idxs = self._tree.query(pts, k=k)
            return dists, idxs
        q = np.asarray(pts, dtype=np.float32)
        n = len(q)
        best_idx = np.zeros(n, dtype=np.int64)
        best_d2 = np.empty(n, dtype=np.float32)
        ref_t = self._ref.T
        ref_norm2 = np.sum(self._ref * self._ref, axis=1)[None, :]
        chunk = 512
        for start in range(0, n, chunk):
            sub = q[start : start + chunk]
            sub_norm2 = np.sum(sub * sub, axis=1, keepdims=True)
            d2 = sub_norm2 + ref_norm2 - 2.0 * (sub @ ref_t)
            bi = np.argmin(d2, axis=1)
            best_idx[start : start + chunk] = bi
            best_d2[start : start + chunk] = np.maximum(d2[np.arange(len(sub)), bi], 0.0)
        return np.sqrt(best_d2), best_idx


@dataclass(frozen=True)
class CollisionMetrics:
    total_vertices: int
    outer_vertices: int
    all_vertex_penetration_rate: float
    outer_surface_visible_clip_rate: float
    min_signed_distance_m: float
    p05_signed_distance_m: float
    penetrating_count: int
    max_penetration_mm: float = 0.0
    p95_penetration_mm: float = 0.0
    mean_penetration_mm: float = 0.0
    median_gap_mm: float = 0.0
    p95_gap_mm: float = 0.0
    max_gap_mm: float = 0.0
    sign_convention: str = "positive_outside_negative_inside"
    measurement_method: str = "nearest_vertex_normal_projection_approx"


def _outer_surface_mask(vertices: np.ndarray, normals: np.ndarray, body_center_xz: np.ndarray) -> np.ndarray:
    if len(vertices) == 0:
        return np.zeros(0, dtype=bool)
    radial = np.zeros_like(vertices, dtype=np.float64)
    radial[:, 0] = vertices[:, 0] - body_center_xz[0]
    radial[:, 2] = vertices[:, 2] - body_center_xz[1]
    r_len = np.linalg.norm(radial, axis=1, keepdims=True)
    valid = r_len[:, 0] > 1e-4
    radial[valid] = radial[valid] / r_len[valid]
    dots = np.sum(normals * radial, axis=1)
    return (~valid) | (dots > -0.10) | (np.abs(normals[:, 1]) > 0.65)


def extract_exterior_surface(
    vertices: np.ndarray,
    normals: np.ndarray,
    body_center_xz: np.ndarray,
    *,
    min_keep_ratio: float = 0.20,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Filter double-sided thickness shells to outward-facing exterior vertices only.

    Prevents inward-facing inner-lining vertices from inverting signed-distance signs
    inside the inner-layer KD-tree. Falls back to all vertices if filtering keeps
    fewer than ``min_keep_ratio`` of the mesh.
    """
    pts = np.asarray(vertices, dtype=np.float64)
    nrm = np.asarray(normals, dtype=np.float64)
    if len(pts) == 0:
        return pts, nrm, np.zeros(0, dtype=bool)
    mask = _outer_surface_mask(pts, nrm, body_center_xz)
    if int(mask.sum()) < max(1, int(len(pts) * min_keep_ratio)):
        return pts, nrm, np.ones(len(pts), dtype=bool)
    return pts[mask], nrm[mask], mask


def measure_layered_interference(
    outer_pts: np.ndarray,
    outer_normals: np.ndarray,
    inner_pts: np.ndarray,
    inner_normals: np.ndarray,
    *,
    body_center_xz: np.ndarray | None = None,
    inner_ext_pts: np.ndarray | None = None,
    inner_ext_nrm: np.ndarray | None = None,
    inner_tree: _NearestNeighborIndex | None = None,
    inner_ext_fraction: float | None = None,
) -> dict[str, float | int]:
    """Measure both legacy all-vertex and V2.2 exterior-filtered bidirectional layer metrics."""
    if len(outer_pts) == 0 or len(inner_pts) == 0:
        return {
            "legacy_outer_vs_inner_all_rate": 0.0,
            "ext_outer_vs_inner_clip_rate": 0.0,
            "ext_outer_vs_inner_min_sd_mm": 0.0,
            "ext_outer_vs_inner_pen_count": 0,
            "ext_inner_outside_outer_rate": 0.0,
            "ext_inner_outside_outer_count": 0,
            "ext_inner_max_protrude_mm": 0.0,
            "ext_inner_p95_protrude_mm": 0.0,
            "inner_ext_fraction": 0.0,
            "outer_ext_fraction": 0.0,
        }
    o_pts = np.asarray(outer_pts, dtype=np.float64)
    o_nrm = np.asarray(outer_normals, dtype=np.float64)
    i_pts = np.asarray(inner_pts, dtype=np.float64)
    i_nrm = np.asarray(inner_normals, dtype=np.float64)
    center_xz = (
        np.asarray(body_center_xz, dtype=np.float64)
        if body_center_xz is not None
        else np.array([float(i_pts[:, 0].mean()), float(i_pts[:, 2].mean())], dtype=np.float64)
    )
    legacy = measure_signed_distance_metrics(o_pts, o_nrm, i_pts, i_nrm, body_center_xz=center_xz)
    if inner_ext_pts is None or inner_ext_nrm is None:
        i_ext_pts, i_ext_nrm, i_ext_mask = extract_exterior_surface(i_pts, i_nrm, center_xz)
        i_ext_frac = round(float(i_ext_mask.mean()), 4)
    else:
        i_ext_pts, i_ext_nrm = inner_ext_pts, inner_ext_nrm
        i_ext_frac = (
            round(float(inner_ext_fraction), 4)
            if inner_ext_fraction is not None
            else round(float(len(i_ext_pts) / max(len(i_pts), 1)), 4)
        )
    o_ext_pts, o_ext_nrm, o_ext_mask = extract_exterior_surface(o_pts, o_nrm, center_xz)

    i_tree = inner_tree if inner_tree is not None else _NearestNeighborIndex(i_ext_pts)
    sd_oi, _ = _signed_distance_and_normals(o_ext_pts, i_tree, i_ext_pts, i_ext_nrm)
    oi_pen = sd_oi < 0.0

    # Reverse check restricted to inner exterior vertices vertically covered by outer
    oy_lo, oy_hi = float(o_ext_pts[:, 1].min()), float(o_ext_pts[:, 1].max())
    i_overlap = (i_ext_pts[:, 1] >= oy_lo + 0.015) & (i_ext_pts[:, 1] <= oy_hi - 0.025)
    i_chk = i_ext_pts[i_overlap]
    if len(i_chk) > 0:
        o_tree = _NearestNeighborIndex(o_ext_pts)
        sd_io, _ = _signed_distance_and_normals(i_chk, o_tree, o_ext_pts, o_ext_nrm)
        io_out = sd_io > 0.0
        io_rate = round(float(io_out.mean()), 4)
        io_cnt = int(io_out.sum())
        io_max_mm = round(float(sd_io[io_out].max() * 1000.0), 2) if np.any(io_out) else 0.0
        io_p95_mm = round(float(np.percentile(sd_io[io_out], 95) * 1000.0), 2) if np.any(io_out) else 0.0
    else:
        io_rate = 0.0
        io_cnt = 0
        io_max_mm = 0.0
        io_p95_mm = 0.0

    return {
        "legacy_outer_vs_inner_all_rate": float(legacy.outer_surface_visible_clip_rate),
        "ext_outer_vs_inner_clip_rate": round(float(oi_pen.mean()), 4),
        "ext_outer_vs_inner_min_sd_mm": round(float(sd_oi.min() * 1000.0), 2) if len(sd_oi) else 0.0,
        "ext_outer_vs_inner_pen_count": int(oi_pen.sum()),
        "ext_inner_outside_outer_rate": io_rate,
        "ext_inner_outside_outer_count": io_cnt,
        "ext_inner_max_protrude_mm": io_max_mm,
        "ext_inner_p95_protrude_mm": io_p95_mm,
        "inner_ext_fraction": i_ext_frac,
        "outer_ext_fraction": round(float(o_ext_mask.mean()), 4),
    }


def _signed_distance_and_normals(
    garment_pts: np.ndarray,
    ref_tree: _NearestNeighborIndex,
    ref_pts: np.ndarray,
    ref_normals: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    _, nn_idx = ref_tree.query(garment_pts)
    src_pts = ref_tree._ref if ref_tree._tree is None else ref_pts
    if ref_tree._tree is None and len(ref_pts) > len(src_pts):
        step = max(1, len(ref_pts) // 6000)
        src_nrm = ref_normals[::step]
    else:
        src_nrm = ref_normals
    nearest = src_pts[nn_idx]
    nn_nrm = src_nrm[nn_idx]
    vec = garment_pts - nearest
    signed_dist = np.sum(vec * nn_nrm, axis=1)
    return signed_dist, nn_nrm


def measure_signed_distance_metrics(
    garment_pts: np.ndarray,
    garment_normals: np.ndarray,
    ref_pts: np.ndarray,
    ref_normals: np.ndarray,
    *,
    body_center_xz: np.ndarray | None = None,
    ref_tree: _NearestNeighborIndex | None = None,
) -> CollisionMetrics:
    if len(garment_pts) == 0 or len(ref_pts) == 0:
        return CollisionMetrics(0, 0, 0.0, 0.0, 0.0, 0.0, 0)

    center_xz = (
        np.asarray(body_center_xz, dtype=np.float64)
        if body_center_xz is not None
        else np.array([float(ref_pts[:, 0].mean()), float(ref_pts[:, 2].mean())], dtype=np.float64)
    )
    tree = ref_tree if ref_tree is not None else _NearestNeighborIndex(ref_pts)
    sd, _ = _signed_distance_and_normals(garment_pts, tree, ref_pts, ref_normals)
    outer_mask = _outer_surface_mask(garment_pts, garment_normals, center_xz)
    outer_count = int(outer_mask.sum())

    all_pen = sd < 0.0
    outer_sd = sd[outer_mask]
    outer_pen = outer_sd < 0.0
    pen_mm = -outer_sd[outer_pen] * 1000.0
    gap_mm = outer_sd[~outer_pen] * 1000.0
    return CollisionMetrics(
        total_vertices=int(len(garment_pts)),
        outer_vertices=outer_count,
        all_vertex_penetration_rate=round(float(all_pen.mean()), 4),
        outer_surface_visible_clip_rate=round(float(outer_pen.sum() / max(outer_count, 1)), 4),
        min_signed_distance_m=round(float(sd.min()), 5),
        p05_signed_distance_m=round(float(np.percentile(sd, 5)), 5),
        penetrating_count=int(all_pen.sum()),
        max_penetration_mm=round(float(pen_mm.max()), 2) if len(pen_mm) else 0.0,
        p95_penetration_mm=round(float(np.percentile(pen_mm, 95)), 2) if len(pen_mm) else 0.0,
        mean_penetration_mm=round(float(pen_mm.mean()), 2) if len(pen_mm) else 0.0,
        median_gap_mm=round(float(np.median(gap_mm)), 2) if len(gap_mm) else 0.0,
        p95_gap_mm=round(float(np.percentile(gap_mm, 95)), 2) if len(gap_mm) else 0.0,
        max_gap_mm=round(float(gap_mm.max()), 2) if len(gap_mm) else 0.0,
    )


def detect_and_resolve_collisions(
    garment_pts: np.ndarray,
    garment_normals: np.ndarray,
    body_pts: np.ndarray,
    body_normals: np.ndarray,
    *,
    inner_garment_pts: np.ndarray | None = None,
    inner_garment_normals: np.ndarray | None = None,
    clearance_m: float = 0.0045,
    inner_clearance_m: float = 0.0035,
    damping: float = 0.65,
    max_iters: int = 8,
    max_step_m: float = 0.0045,
    max_total_disp_m: float = 0.022,
    only_outer_surface: bool = True,
    body_tree: _NearestNeighborIndex | None = None,
    inner_ext_pts: np.ndarray | None = None,
    inner_ext_nrm: np.ndarray | None = None,
    inner_tree: _NearestNeighborIndex | None = None,
) -> tuple[np.ndarray, CollisionMetrics, CollisionMetrics, int]:
    """Iteratively push penetrating garment vertices outside body (+ optional inner layer)."""
    pts = np.asarray(garment_pts, dtype=np.float64).copy()
    g_nrm = np.asarray(garment_normals, dtype=np.float64)
    if len(pts) == 0 or len(body_pts) == 0:
        empty = CollisionMetrics(len(pts), len(pts), 0.0, 0.0, 0.0, 0.0, 0)
        return pts, empty, empty, 0

    center_xz = np.array([float(body_pts[:, 0].mean()), float(body_pts[:, 2].mean())], dtype=np.float64)
    b_tree = body_tree if body_tree is not None else _NearestNeighborIndex(body_pts)
    before = measure_signed_distance_metrics(pts, g_nrm, body_pts, body_normals, body_center_xz=center_xz, ref_tree=b_tree)

    outer_mask = _outer_surface_mask(pts, g_nrm, center_xz) if only_outer_surface else np.ones(len(pts), dtype=bool)
    i_ext_pts = inner_ext_pts
    i_ext_nrm = inner_ext_nrm
    i_tree = inner_tree
    if i_tree is None and inner_garment_pts is not None and inner_garment_normals is not None and len(inner_garment_pts) > 0:
        # Filter double-sided inner-layer lining vertices before building inner KD-tree
        i_ext_pts, i_ext_nrm, _ = extract_exterior_surface(
            inner_garment_pts, inner_garment_normals, center_xz
        )
        i_tree = _NearestNeighborIndex(i_ext_pts)

    orig = pts.copy()
    iters_run = 0
    for _ in range(max(1, max_iters)):
        moved_any = False
        sd, nn_nrm = _signed_distance_and_normals(pts, b_tree, body_pts, body_normals)
        hit = outer_mask & (sd < clearance_m) & (sd > -0.08)
        if np.any(hit):
            push = np.clip(damping * (clearance_m - sd[hit]), 0.0, max_step_m)[:, None]
            pts[hit] += push * nn_nrm[hit]
            moved_any = True

        if i_tree is not None and i_ext_pts is not None and i_ext_nrm is not None:
            isd, inrm = _signed_distance_and_normals(pts, i_tree, i_ext_pts, i_ext_nrm)
            ihit = outer_mask & (isd < inner_clearance_m) & (isd > -0.06)
            if np.any(ihit):
                ipush = np.clip(damping * (inner_clearance_m - isd[ihit]), 0.0, max_step_m)[:, None]
                pts[ihit] += ipush * inrm[ihit]
                moved_any = True

        disp = pts - orig
        disp_len = np.linalg.norm(disp, axis=1, keepdims=True)
        too_far = disp_len[:, 0] > max_total_disp_m
        if np.any(too_far):
            pts[too_far] = orig[too_far] + disp[too_far] * (max_total_disp_m / disp_len[too_far])

        iters_run += 1
        if not moved_any:
            break

    after = measure_signed_distance_metrics(pts, g_nrm, body_pts, body_normals, body_center_xz=center_xz, ref_tree=b_tree)
    return pts, before, after, iters_run


def resolve_residual_collisions(
    garment_pts: np.ndarray,
    garment_normals: np.ndarray,
    body_pts: np.ndarray,
    body_normals: np.ndarray,
    *,
    inner_garment_pts: np.ndarray | None = None,
    inner_garment_normals: np.ndarray | None = None,
    clearance_m: float = 0.0025,
    max_iters: int = 3,
    max_step_m: float = 0.003,
    max_total_disp_m: float = 0.010,
    body_tree: _NearestNeighborIndex | None = None,
    inner_ext_pts: np.ndarray | None = None,
    inner_ext_nrm: np.ndarray | None = None,
    inner_tree: _NearestNeighborIndex | None = None,
) -> np.ndarray:
    """Gentle stage-2 collision polish after smoothing to eliminate pullback clips."""
    pts = np.asarray(garment_pts, dtype=np.float64).copy()
    g_nrm = np.asarray(garment_normals, dtype=np.float64)
    if len(pts) == 0 or len(body_pts) == 0:
        return pts
    center_xz = np.array([float(body_pts[:, 0].mean()), float(body_pts[:, 2].mean())], dtype=np.float64)
    outer_mask = _outer_surface_mask(pts, g_nrm, center_xz)
    b_tree = body_tree if body_tree is not None else _NearestNeighborIndex(body_pts)
    i_ext_pts = inner_ext_pts
    i_ext_nrm = inner_ext_nrm
    i_tree = inner_tree
    if i_tree is None and inner_garment_pts is not None and inner_garment_normals is not None and len(inner_garment_pts) > 0:
        i_ext_pts, i_ext_nrm, _ = extract_exterior_surface(
            inner_garment_pts, inner_garment_normals, center_xz
        )
        i_tree = _NearestNeighborIndex(i_ext_pts)
    orig = pts.copy()
    for _ in range(max_iters):
        moved = False
        sd, nn_nrm = _signed_distance_and_normals(pts, b_tree, body_pts, body_normals)
        hit = outer_mask & (sd < clearance_m) & (sd > -0.06)
        if np.any(hit):
            push = np.clip(0.58 * (clearance_m - sd[hit]), 0.0, max_step_m)[:, None]
            pts[hit] += push * nn_nrm[hit]
            moved = True
        if i_tree is not None and i_ext_pts is not None and i_ext_nrm is not None:
            isd, inrm = _signed_distance_and_normals(pts, i_tree, i_ext_pts, i_ext_nrm)
            ihit = outer_mask & (isd < 0.002) & (isd > -0.05)
            if np.any(ihit):
                ipush = np.clip(0.55 * (0.002 - isd[ihit]), 0.0, max_step_m)[:, None]
                pts[ihit] += ipush * inrm[ihit]
                moved = True
        disp = pts - orig
        dl = np.linalg.norm(disp, axis=1, keepdims=True)
        over = dl[:, 0] > max_total_disp_m
        if np.any(over):
            pts[over] = orig[over] + disp[over] * (max_total_disp_m / dl[over])
        if not moved:
            break
    return pts


def resolve_bottom_body_protrusion(
    garment_pts: np.ndarray,
    garment_normals: np.ndarray,
    body_pts: np.ndarray,
    *,
    clearance_m: float = 0.008,
    min_protrude_m: float = 0.0015,
    influence_radius_m: float = 0.038,
    max_total_disp_m: float = 0.042,
    k_neighbors: int = 8,
    max_iters: int = 4,
    ankle_preserve_margin_m: float = 0.030,
    slice_height_m: float = 0.060,
) -> tuple[np.ndarray, int]:
    """Push pants shell outward smoothly wherever baked body legs poke outside.

    V2.3.1 upgrades:
    - Uses per-height-slice (0.06 m) left/right leg midlines ``(cx(y), cz(y))``
      to accurately track calf curvature instead of one straight leg axis.
    - Explicitly preserves the designed ankle opening (bottom ``ankle_preserve_margin_m``)
      from being artificially stretched downward/outward to cover ankles.
    """
    pts = np.asarray(garment_pts, dtype=np.float64).copy()
    g_nrm = np.asarray(garment_normals, dtype=np.float64)
    if len(pts) == 0 or len(body_pts) == 0:
        return pts, 0

    g_ymin = float(pts[:, 1].min()) + ankle_preserve_margin_m
    g_ymax = float(pts[:, 1].max()) - 0.025
    if g_ymax <= g_ymin:
        return pts, 0

    leg_mask = (body_pts[:, 1] >= g_ymin) & (body_pts[:, 1] <= g_ymax) & (np.abs(body_pts[:, 0]) < 0.25)
    sub_b = body_pts[leg_mask]
    if len(sub_b) == 0:
        return pts, 0

    # Precompute per-side, per-height-slice leg centerlines in XZ
    n_slices = max(1, int(np.ceil((g_ymax - g_ymin) / max(slice_height_m, 0.02))))
    slice_centers: dict[tuple[int, int], tuple[float, float]] = {}
    side_fallback: dict[int, tuple[float, float]] = {}
    for side_idx in (0, 1):
        b_side = sub_b[(sub_b[:, 0] < 0.0) if side_idx == 0 else (sub_b[:, 0] >= 0.0)]
        if len(b_side) >= 6:
            side_fallback[side_idx] = (float(np.median(b_side[:, 0])), float(np.median(b_side[:, 2])))
        for si in range(n_slices):
            ylo = g_ymin + si * slice_height_m
            yhi = ylo + slice_height_m
            b_sl = b_side[(b_side[:, 1] >= ylo) & (b_side[:, 1] < yhi)]
            if len(b_sl) >= 6:
                slice_centers[(side_idx, si)] = (float(np.median(b_sl[:, 0])), float(np.median(b_sl[:, 2])))

    orig = pts.copy()
    sigma2 = (influence_radius_m * 0.55) ** 2
    total_pushed_verts = 0

    for _ in range(max_iters):
        g_tree = _NearestNeighborIndex(pts)
        sd, _ = _signed_distance_and_normals(sub_b, g_tree, pts, g_nrm)
        prot_mask = (sd > min_protrude_m) & (sd < 0.060)
        prot_pts = sub_b[prot_mask]
        prot_sd = sd[prot_mask]
        if len(prot_pts) == 0:
            break

        if g_tree._tree is not None:
            try:
                dists, idxs = g_tree._tree.query(prot_pts, k=min(k_neighbors, len(pts)), workers=-1)
            except TypeError:
                dists, idxs = g_tree._tree.query(prot_pts, k=min(k_neighbors, len(pts)))
            if dists.ndim == 1:
                dists = dists[:, None]
                idxs = idxs[:, None]
        else:
            dists, idxs = g_tree.query(prot_pts)
            dists = dists[:, None]
            idxs = idxs[:, None]

        req = np.clip(prot_sd + clearance_m, 0.0, 0.016)[:, None]
        w = np.exp(-(dists * dists) / max(2.0 * sigma2, 1e-8)) * (dists < influence_radius_m)
        contrib = req * w

        push_amt = np.zeros(len(pts), dtype=np.float64)
        np.maximum.at(push_amt, idxs.ravel(), contrib.ravel())

        # Preserve designed ankle opening margin (never stretch bottom hem rim)
        push_amt[pts[:, 1] < g_ymin] = 0.0

        active = push_amt > 1e-5
        if not np.any(active):
            break
        active_idx = np.nonzero(active)[0]
        ap = pts[active_idx]
        side_ids = (ap[:, 0] >= 0.0).astype(np.int64)
        slice_ids = np.clip(((ap[:, 1] - g_ymin) / max(slice_height_m, 0.02)).astype(np.int64), 0, n_slices - 1)
        out_dir = np.zeros_like(ap)
        for k_i in range(len(ap)):
            s_i = int(side_ids[k_i])
            sl_i = int(slice_ids[k_i])
            cx_cz = slice_centers.get((s_i, sl_i)) or side_fallback.get(s_i) or (float(ap[k_i, 0]), float(ap[k_i, 2]))
            dx = ap[k_i, 0] - cx_cz[0]
            dz = ap[k_i, 2] - cx_cz[1]
            r = max(float(np.hypot(dx, dz)), 1e-6)
            out_dir[k_i, 0] = dx / r
            out_dir[k_i, 2] = dz / r
        pts[active_idx] += push_amt[active_idx, None] * out_dir

        disp = pts - orig
        dl = np.linalg.norm(disp, axis=1, keepdims=True)
        over = dl[:, 0] > max_total_disp_m
        if np.any(over):
            pts[over] = orig[over] + disp[over] * (max_total_disp_m / dl[over])
        total_pushed_verts = int(np.sum(np.linalg.norm(pts - orig, axis=1) > 1e-4))

    return pts, total_pushed_verts

