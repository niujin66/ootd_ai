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


def _build_leg_aware_centers(
    vertices: np.ndarray,
    body_pts: np.ndarray | None,
    body_center_xz: np.ndarray,
    *,
    slice_height_m: float = 0.050,
    min_leg_sep_m: float = 0.070,
    return_leg_ids: bool = False,
) -> np.ndarray | tuple[np.ndarray, np.ndarray] | None:
    """Return smooth, height-interpolated per-vertex XZ leg-axis centers.

    Uses robust bounding-box midpoints (p02/p98) smoothed along Y rather than
    raw point medians, eliminating 4-5 cm slice-to-slice jumps caused by uneven
    body triangle density. Also uses the lower-body symmetry midline instead of
    hardcoding ``x = 0``.
    """
    if body_pts is None or len(body_pts) == 0 or len(vertices) == 0:
        return None
    pts = np.asarray(vertices, dtype=np.float64)
    bp = np.asarray(body_pts, dtype=np.float64)
    y_min = float(pts[:, 1].min())
    y_max = float(pts[:, 1].max())
    leg_b = bp[(bp[:, 1] >= y_min - 0.06) & (bp[:, 1] <= y_max + 0.06) & (np.abs(bp[:, 0]) < 0.28)]
    if len(leg_b) < 20:
        return None

    # Robust lower-body midline (handles slight X offsets in fitted body presets)
    mid_band = leg_b[(leg_b[:, 1] >= y_min + 0.05) & (leg_b[:, 1] <= min(y_max, y_min + 0.60))]
    if len(mid_band) >= 20:
        mid_x = 0.5 * (float(np.percentile(mid_band[:, 0], 5)) + float(np.percentile(mid_band[:, 0], 95)))
    else:
        mid_x = float(body_center_xz[0])

    # Collect per-slice robust bounding-box centers for left/right legs
    ys: list[float] = []
    lcs: list[np.ndarray] = []
    rcs: list[np.ndarray] = []
    n_slices = max(1, int(np.ceil((y_max - y_min + 0.06) / max(slice_height_m, 0.025))))
    for si in range(n_slices):
        ylo = y_min - 0.02 + si * slice_height_m
        yhi = ylo + slice_height_m
        b_sl = leg_b[(leg_b[:, 1] >= ylo - 0.015) & (leg_b[:, 1] < yhi + 0.015)]
        if len(b_sl) < 16:
            continue
        left_b = b_sl[b_sl[:, 0] < mid_x]
        right_b = b_sl[b_sl[:, 0] >= mid_x]
        if len(left_b) < 8 or len(right_b) < 8:
            continue
        lc = np.array([
            0.5 * (float(np.percentile(left_b[:, 0], 2)) + float(np.percentile(left_b[:, 0], 98))),
            0.5 * (float(np.percentile(left_b[:, 2], 2)) + float(np.percentile(left_b[:, 2], 98))),
        ], dtype=np.float64)
        rc = np.array([
            0.5 * (float(np.percentile(right_b[:, 0], 2)) + float(np.percentile(right_b[:, 0], 98))),
            0.5 * (float(np.percentile(right_b[:, 2], 2)) + float(np.percentile(right_b[:, 2], 98))),
        ], dtype=np.float64)
        if float(np.linalg.norm(rc - lc)) < min_leg_sep_m:
            continue
        ys.append(0.5 * (ylo + yhi))
        lcs.append(lc)
        rcs.append(rc)

    if not ys:
        return None

    y_arr = np.asarray(ys, dtype=np.float64)
    lc_arr = np.vstack(lcs)
    rc_arr = np.vstack(rcs)
    # Smooth centerline curves along Y so radial directions never jump across slice borders
    if len(y_arr) >= 3:
        for _ in range(2):
            lc_s = lc_arr.copy()
            rc_s = rc_arr.copy()
            lc_s[1:-1] = 0.25 * lc_arr[:-2] + 0.5 * lc_arr[1:-1] + 0.25 * lc_arr[2:]
            rc_s[1:-1] = 0.25 * rc_arr[:-2] + 0.5 * rc_arr[1:-1] + 0.25 * rc_arr[2:]
            lc_arr, rc_arr = lc_s, rc_s

    vy = pts[:, 1]
    l_interp = np.stack([
        np.interp(vy, y_arr, lc_arr[:, 0]),
        np.interp(vy, y_arr, lc_arr[:, 1]),
    ], axis=1)
    r_interp = np.stack([
        np.interp(vy, y_arr, rc_arr[:, 0]),
        np.interp(vy, y_arr, rc_arr[:, 1]),
    ], axis=1)
    vp_xz = pts[:, [0, 2]]
    dl = np.sum((vp_xz - l_interp) ** 2, axis=1)
    dr = np.sum((vp_xz - r_interp) ** 2, axis=1)
    is_left = dl <= dr
    centers = np.where(is_left[:, None], l_interp, r_interp)
    if return_leg_ids:
        return centers, np.where(is_left, 0, 1).astype(np.int64)
    return centers


def _sync_seam_disp(
    disp: np.ndarray,
    seam_index: tuple[np.ndarray, np.ndarray, np.ndarray] | None,
) -> np.ndarray:
    if seam_index is None or len(disp) == 0:
        return disp
    flat_idx, group_id, counts = seam_index
    if len(flat_idx) == 0:
        return disp
    sums = np.zeros((len(counts), 3), dtype=np.float64)
    np.add.at(sums, group_id, disp[flat_idx])
    means = sums / counts[:, None]
    out = disp.copy()
    out[flat_idx] = means[group_id]
    return out


def _smooth_displacement_field(
    disp: np.ndarray,
    faces: np.ndarray | None,
    *,
    iterations: int = 2,
    alpha: float = 0.55,
    max_outlier_diff_m: float | None = None,
    seam_index: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None,
) -> np.ndarray:
    """Vectorized 1-ring + UV-seam-synchronized displacement smoothing."""
    if len(disp) == 0:
        return disp
    d = _sync_seam_disp(np.asarray(disp, dtype=np.float64).copy(), seam_index)
    if faces is None or len(faces) == 0:
        return d
    n = len(d)
    f = np.asarray(faces, dtype=np.int64)
    u = np.concatenate([f[:, 0], f[:, 1], f[:, 1], f[:, 2], f[:, 2], f[:, 0]])
    v = np.concatenate([f[:, 1], f[:, 0], f[:, 2], f[:, 1], f[:, 0], f[:, 2]])
    deg = np.zeros(n, dtype=np.float64)
    np.add.at(deg, u, 1.0)
    safe_deg = np.maximum(deg, 1.0)

    for _ in range(max(0, iterations)):
        acc = np.zeros_like(d)
        np.add.at(acc, u, d[v])
        avg = acc / safe_deg[:, None]
        has_nbr = deg > 0
        if max_outlier_diff_m is not None:
            diff = d - avg
            diff_len = np.linalg.norm(diff, axis=1, keepdims=True)
            over = has_nbr & (diff_len[:, 0] > max_outlier_diff_m)
            if np.any(over):
                d[over] = avg[over] + diff[over] * (max_outlier_diff_m / diff_len[over])
        if alpha > 0.0:
            d[has_nbr] = d[has_nbr] * (1.0 - alpha) + avg[has_nbr] * alpha
        d = _sync_seam_disp(d, seam_index)
    return d


def _outer_surface_mask(
    vertices: np.ndarray,
    normals: np.ndarray,
    body_center_xz: np.ndarray,
    *,
    vertex_centers_xz: np.ndarray | None = None,
) -> np.ndarray:
    if len(vertices) == 0:
        return np.zeros(0, dtype=bool)
    radial = np.zeros_like(vertices, dtype=np.float64)
    if vertex_centers_xz is not None and len(vertex_centers_xz) == len(vertices):
        radial[:, 0] = vertices[:, 0] - vertex_centers_xz[:, 0]
        radial[:, 2] = vertices[:, 2] - vertex_centers_xz[:, 1]
    else:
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
    vertex_centers_xz: np.ndarray | None = None,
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
    mask = _outer_surface_mask(pts, nrm, body_center_xz, vertex_centers_xz=vertex_centers_xz)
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
    faces: np.ndarray | None = None,
    use_leg_axes: bool = False,
    seam_index: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None,
) -> tuple[np.ndarray, CollisionMetrics, CollisionMetrics, int]:
    """Iteratively push penetrating garment vertices outside body (+ optional inner layer)."""
    pts = np.asarray(garment_pts, dtype=np.float64).copy()
    g_nrm = np.asarray(garment_normals, dtype=np.float64)
    if len(pts) == 0 or len(body_pts) == 0:
        empty = CollisionMetrics(len(pts), len(pts), 0.0, 0.0, 0.0, 0.0, 0)
        return pts, empty, empty, 0

    center_xz = np.array([float(body_pts[:, 0].mean()), float(body_pts[:, 2].mean())], dtype=np.float64)
    leg_centers = _build_leg_aware_centers(pts, body_pts, center_xz) if use_leg_axes else None
    b_tree = body_tree if body_tree is not None else _NearestNeighborIndex(body_pts)
    before = measure_signed_distance_metrics(pts, g_nrm, body_pts, body_normals, body_center_xz=center_xz, ref_tree=b_tree)

    outer_mask = (
        _outer_surface_mask(pts, g_nrm, center_xz, vertex_centers_xz=leg_centers)
        if only_outer_surface
        else np.ones(len(pts), dtype=bool)
    )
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
        if use_leg_axes:
            step_disp = np.zeros_like(pts)
            sd, nn_nrm = _signed_distance_and_normals(pts, b_tree, body_pts, body_normals)
            hit = outer_mask & (sd < clearance_m) & (sd > -0.08)
            if np.any(hit):
                push = np.clip(damping * (clearance_m - sd[hit]), 0.0, max_step_m)[:, None]
                step_disp[hit] += push * nn_nrm[hit]
                moved_any = True

            if i_tree is not None and i_ext_pts is not None and i_ext_nrm is not None:
                isd, inrm = _signed_distance_and_normals(pts, i_tree, i_ext_pts, i_ext_nrm)
                ihit = outer_mask & (isd < inner_clearance_m) & (isd > -0.06)
                if np.any(ihit):
                    ipush = np.clip(damping * (inner_clearance_m - isd[ihit]), 0.0, max_step_m)[:, None]
                    step_disp[ihit] += ipush * inrm[ihit]
                    moved_any = True

            if moved_any:
                if faces is not None or seam_index is not None:
                    step_disp = _smooth_displacement_field(
                        step_disp, faces, iterations=3, alpha=0.60,
                        max_outlier_diff_m=0.0025, seam_index=seam_index,
                    )
                pts += step_disp
        else:
            # Strictly preserve V2.3.2 sequential (Gauss-Seidel) update for upper-body / outerwear
            # so bottom-slot spike fixes have ZERO indirect effect on top/outer layering.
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

    if use_leg_axes and (faces is not None or seam_index is not None) and iters_run > 0:
        total_disp = _smooth_displacement_field(
            pts - orig, faces, iterations=3, alpha=0.50,
            max_outlier_diff_m=0.0045, seam_index=seam_index,
        )
        pts = orig + total_disp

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
    faces: np.ndarray | None = None,
    use_leg_axes: bool = False,
    seam_index: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None,
) -> np.ndarray:
    """Gentle stage-2 collision polish after smoothing to eliminate pullback clips."""
    pts = np.asarray(garment_pts, dtype=np.float64).copy()
    g_nrm = np.asarray(garment_normals, dtype=np.float64)
    if len(pts) == 0 or len(body_pts) == 0:
        return pts
    center_xz = np.array([float(body_pts[:, 0].mean()), float(body_pts[:, 2].mean())], dtype=np.float64)
    leg_centers = _build_leg_aware_centers(pts, body_pts, center_xz) if use_leg_axes else None
    outer_mask = _outer_surface_mask(pts, g_nrm, center_xz, vertex_centers_xz=leg_centers)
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
        if use_leg_axes:
            step_disp = np.zeros_like(pts)
            sd, nn_nrm = _signed_distance_and_normals(pts, b_tree, body_pts, body_normals)
            hit = outer_mask & (sd < clearance_m) & (sd > -0.06)
            if np.any(hit):
                push = np.clip(0.58 * (clearance_m - sd[hit]), 0.0, max_step_m)[:, None]
                step_disp[hit] += push * nn_nrm[hit]
                moved = True
            if i_tree is not None and i_ext_pts is not None and i_ext_nrm is not None:
                isd, inrm = _signed_distance_and_normals(pts, i_tree, i_ext_pts, i_ext_nrm)
                ihit = outer_mask & (isd < 0.002) & (isd > -0.05)
                if np.any(ihit):
                    ipush = np.clip(0.55 * (0.002 - isd[ihit]), 0.0, max_step_m)[:, None]
                    step_disp[ihit] += ipush * inrm[ihit]
                    moved = True
            if moved:
                if faces is not None or seam_index is not None:
                    step_disp = _smooth_displacement_field(
                        step_disp, faces, iterations=2, alpha=0.60,
                        max_outlier_diff_m=0.002, seam_index=seam_index,
                    )
                pts += step_disp
        else:
            # Strictly preserve V2.3.2 sequential (Gauss-Seidel) update for upper-body / outerwear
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
    clearance_m: float = 0.006,
    min_protrude_m: float = 0.0018,
    influence_radius_m: float = 0.065,
    max_total_disp_m: float = 0.028,
    k_neighbors: int = 16,
    max_iters: int = 4,
    ankle_preserve_margin_m: float = 0.030,
    slice_height_m: float = 0.050,
    faces: np.ndarray | None = None,
    seam_index: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None,
) -> tuple[np.ndarray, int]:
    """Push pants shell outward smoothly wherever baked body legs poke outside.

    V2.3.3 root-cause fixes for bottom-001/002/003 leg spikes:
    1) Filter double-sided pants shell to its TRUE leg-exterior vertices (using
       smooth, height-interpolated per-leg centerlines) BEFORE querying
       body->garment signed distance.
    2) Cross-check leg identity AND radial direction (cos > 0.35) so inner-thigh
       or opposite-leg vertices never cause cross-midline false-positive pushes.
    3) Smooth the displacement field jointly over triangle edges AND UV-seam
       weld groups after each step (crucial for multi-island meshes like
       bottom-001), clamping local neighbor outliers to prevent needle spikes.
    4) Use a smooth ankle ramp above ``ankle_preserve_margin_m`` instead of a
       hard cutoff that creases the ankle hem.
    """
    pts = np.asarray(garment_pts, dtype=np.float64).copy()
    g_nrm = np.asarray(garment_normals, dtype=np.float64)
    if len(pts) == 0 or len(body_pts) == 0:
        return pts, 0

    g_y_min_raw = float(pts[:, 1].min())
    g_ymin = g_y_min_raw + ankle_preserve_margin_m
    g_ymax = float(pts[:, 1].max()) - 0.025
    if g_ymax <= g_ymin:
        return pts, 0

    # Smooth ankle fade ramp (0 below ankle_preserve_margin_m, 1 after +5 cm)
    ramp_t = np.clip((pts[:, 1] - g_ymin) / 0.050, 0.0, 1.0)
    ankle_ramp = ramp_t * ramp_t * (3.0 - 2.0 * ramp_t)

    body_center_xz = np.array([float(body_pts[:, 0].mean()), float(body_pts[:, 2].mean())], dtype=np.float64)
    leg_res = _build_leg_aware_centers(
        pts, body_pts, body_center_xz, slice_height_m=slice_height_m, return_leg_ids=True
    )
    if leg_res is None:
        return pts, 0
    leg_centers_all, g_leg_ids = leg_res

    leg_mask = (body_pts[:, 1] >= g_ymin) & (body_pts[:, 1] <= g_ymax) & (np.abs(body_pts[:, 0]) < 0.25)
    sub_b = body_pts[leg_mask]
    if len(sub_b) == 0:
        return pts, 0

    b_res = _build_leg_aware_centers(
        sub_b, body_pts, body_center_xz, slice_height_m=slice_height_m, return_leg_ids=True
    )
    if b_res is None:
        return pts, 0
    body_centers_sub, b_leg_ids = b_res
    b_dx = sub_b[:, 0] - body_centers_sub[:, 0]
    b_dz = sub_b[:, 2] - body_centers_sub[:, 1]
    b_rad = np.hypot(b_dx, b_dz)
    b_r_safe = np.maximum(b_rad, 1e-6)
    b_dir_x = b_dx / b_r_safe
    b_dir_z = b_dz / b_r_safe

    # Exterior-only pants vertices using smooth per-leg axes (excludes inner lining)
    g_ext_pts_init, g_ext_nrm_init, g_ext_mask = extract_exterior_surface(
        pts, g_nrm, body_center_xz, vertex_centers_xz=leg_centers_all
    )
    if len(g_ext_pts_init) == 0:
        return pts, 0

    # Smooth outward unit direction per garment vertex from its interpolated leg centerline
    out_dir_all = np.zeros_like(pts)
    dx_all = pts[:, 0] - leg_centers_all[:, 0]
    dz_all = pts[:, 2] - leg_centers_all[:, 1]
    r_all = np.maximum(np.hypot(dx_all, dz_all), 1e-6)
    out_dir_all[:, 0] = dx_all / r_all
    out_dir_all[:, 2] = dz_all / r_all

    g_ext_leg_ids = g_leg_ids[g_ext_mask]
    g_ext_centers = leg_centers_all[g_ext_mask]

    orig = pts.copy()
    sigma2 = (influence_radius_m * 0.60) ** 2
    total_pushed_verts = 0

    for _ in range(max_iters):
        g_ext_pts = pts[g_ext_mask]
        g_ext_nrm = g_nrm[g_ext_mask]
        g_ext_tree = _NearestNeighborIndex(g_ext_pts)
        sd, _ = _signed_distance_and_normals(sub_b, g_ext_tree, g_ext_pts, g_ext_nrm)

        # Cross-check leg identity AND radial direction to reject cross-leg/fold false positives
        _, g_nn_idx = g_ext_tree.query(sub_b)
        nn_g = g_ext_pts[g_nn_idx]
        nn_c = g_ext_centers[g_nn_idx]
        same_leg = b_leg_ids == g_ext_leg_ids[g_nn_idx]
        g_dx = nn_g[:, 0] - nn_c[:, 0]
        g_dz = nn_g[:, 2] - nn_c[:, 1]
        g_rad = np.hypot(g_dx, g_dz)
        g_r_safe = np.maximum(g_rad, 1e-6)
        rad_cos = b_dir_x * (g_dx / g_r_safe) + b_dir_z * (g_dz / g_r_safe)
        radial_poke = b_rad - g_rad

        prot_mask = (
            same_leg
            & (rad_cos > 0.35)
            & (sd > min_protrude_m)
            & (sd < 0.040)
            & (radial_poke > min_protrude_m * 0.6)
        )
        prot_pts = sub_b[prot_mask]
        prot_amt = np.minimum(sd[prot_mask], np.maximum(radial_poke[prot_mask], 0.0))
        if len(prot_pts) == 0:
            break

        full_tree = _NearestNeighborIndex(pts)
        if full_tree._tree is not None:
            k_use = min(k_neighbors, len(pts))
            try:
                dists, idxs = full_tree._tree.query(prot_pts, k=k_use, workers=-1)
            except TypeError:
                dists, idxs = full_tree._tree.query(prot_pts, k=k_use)
            if dists.ndim == 1:
                dists = dists[:, None]
                idxs = idxs[:, None]
        else:
            dists, idxs = full_tree.query(prot_pts)
            dists = dists[:, None]
            idxs = idxs[:, None]

        # Only push vertices belonging to the same leg as the protruding body point
        prot_leg_ids = b_leg_ids[prot_mask]
        same_leg_nb = g_leg_ids[idxs] == prot_leg_ids[:, None]

        req = np.clip(prot_amt + clearance_m, 0.0, 0.010)[:, None]
        w = np.exp(-(dists * dists) / max(2.0 * sigma2, 1e-8)) * (dists < influence_radius_m) * same_leg_nb
        contrib = req * w

        push_amt = np.zeros(len(pts), dtype=np.float64)
        np.maximum.at(push_amt, idxs.ravel(), contrib.ravel())
        push_amt *= ankle_ramp

        if not np.any(push_amt > 1e-5):
            break

        step_disp = push_amt[:, None] * out_dir_all
        step_disp = _smooth_displacement_field(
            step_disp, faces, iterations=4, alpha=0.65,
            max_outlier_diff_m=0.0022, seam_index=seam_index,
        )
        step_disp *= ankle_ramp[:, None]
        pts += step_disp

        disp = pts - orig
        dl = np.linalg.norm(disp, axis=1, keepdims=True)
        over = dl[:, 0] > max_total_disp_m
        if np.any(over):
            pts[over] = orig[over] + disp[over] * (max_total_disp_m / dl[over])
        total_pushed_verts = int(np.sum(np.linalg.norm(pts - orig, axis=1) > 1e-4))

    if total_pushed_verts > 0:
        final_disp = _smooth_displacement_field(
            pts - orig, faces, iterations=4, alpha=0.55,
            max_outlier_diff_m=0.0035, seam_index=seam_index,
        )
        final_disp *= ankle_ramp[:, None]
        pts = orig + final_disp
        total_pushed_verts = int(np.sum(np.linalg.norm(pts - orig, axis=1) > 1e-4))

    return pts, total_pushed_verts

