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

    def query(self, pts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        if self._tree is not None:
            dists, idxs = self._tree.query(pts, k=1)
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
) -> CollisionMetrics:
    if len(garment_pts) == 0 or len(ref_pts) == 0:
        return CollisionMetrics(0, 0, 0.0, 0.0, 0.0, 0.0, 0)

    center_xz = (
        np.asarray(body_center_xz, dtype=np.float64)
        if body_center_xz is not None
        else np.array([float(ref_pts[:, 0].mean()), float(ref_pts[:, 2].mean())], dtype=np.float64)
    )
    tree = _NearestNeighborIndex(ref_pts)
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
) -> tuple[np.ndarray, CollisionMetrics, CollisionMetrics, int]:
    """Iteratively push penetrating garment vertices outside body (+ optional inner layer)."""
    pts = np.asarray(garment_pts, dtype=np.float64).copy()
    g_nrm = np.asarray(garment_normals, dtype=np.float64)
    if len(pts) == 0 or len(body_pts) == 0:
        empty = CollisionMetrics(len(pts), len(pts), 0.0, 0.0, 0.0, 0.0, 0)
        return pts, empty, empty, 0

    center_xz = np.array([float(body_pts[:, 0].mean()), float(body_pts[:, 2].mean())], dtype=np.float64)
    before = measure_signed_distance_metrics(pts, g_nrm, body_pts, body_normals, body_center_xz=center_xz)

    outer_mask = _outer_surface_mask(pts, g_nrm, center_xz) if only_outer_surface else np.ones(len(pts), dtype=bool)
    body_tree = _NearestNeighborIndex(body_pts)
    inner_tree = (
        _NearestNeighborIndex(inner_garment_pts)
        if inner_garment_pts is not None and inner_garment_normals is not None and len(inner_garment_pts) > 0
        else None
    )

    orig = pts.copy()
    iters_run = 0
    for _ in range(max(1, max_iters)):
        moved_any = False
        sd, nn_nrm = _signed_distance_and_normals(pts, body_tree, body_pts, body_normals)
        hit = outer_mask & (sd < clearance_m) & (sd > -0.06)
        if np.any(hit):
            push = np.clip(damping * (clearance_m - sd[hit]), 0.0, max_step_m)[:, None]
            pts[hit] += push * nn_nrm[hit]
            moved_any = True

        if inner_tree is not None and inner_garment_pts is not None and inner_garment_normals is not None:
            isd, inrm = _signed_distance_and_normals(pts, inner_tree, inner_garment_pts, inner_garment_normals)
            ihit = outer_mask & (isd < inner_clearance_m) & (isd > -0.05)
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

    after = measure_signed_distance_metrics(pts, g_nrm, body_pts, body_normals, body_center_xz=center_xz)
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
) -> np.ndarray:
    """Gentle stage-2 collision polish after smoothing to eliminate pullback clips."""
    pts = np.asarray(garment_pts, dtype=np.float64).copy()
    g_nrm = np.asarray(garment_normals, dtype=np.float64)
    if len(pts) == 0 or len(body_pts) == 0:
        return pts
    center_xz = np.array([float(body_pts[:, 0].mean()), float(body_pts[:, 2].mean())], dtype=np.float64)
    outer_mask = _outer_surface_mask(pts, g_nrm, center_xz)
    body_tree = _NearestNeighborIndex(body_pts)
    inner_tree = (
        _NearestNeighborIndex(inner_garment_pts)
        if inner_garment_pts is not None and inner_garment_normals is not None and len(inner_garment_pts) > 0
        else None
    )
    orig = pts.copy()
    for _ in range(max_iters):
        moved = False
        sd, nn_nrm = _signed_distance_and_normals(pts, body_tree, body_pts, body_normals)
        hit = outer_mask & (sd < clearance_m) & (sd > -0.05)
        if np.any(hit):
            push = np.clip(0.58 * (clearance_m - sd[hit]), 0.0, max_step_m)[:, None]
            pts[hit] += push * nn_nrm[hit]
            moved = True
        if inner_tree is not None and inner_garment_pts is not None and inner_garment_normals is not None:
            isd, inrm = _signed_distance_and_normals(pts, inner_tree, inner_garment_pts, inner_garment_normals)
            ihit = outer_mask & (isd < 0.002) & (isd > -0.04)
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
