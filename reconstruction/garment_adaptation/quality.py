"""Geometry quality verification and confidence grading for adapted garments."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .collision import CollisionMetrics


@dataclass(frozen=True)
class QualityMetrics:
    vertex_count_preserved: bool
    all_finite: bool
    degenerate_triangles: int
    flipped_triangles: int
    max_displacement_mm: float
    p95_edge_stretch_ratio: float
    confidence_level: str  # high | medium | low
    issues: list[str]


def _tri_normals(pts: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    v0, v1, v2 = pts[faces[:, 0]], pts[faces[:, 1]], pts[faces[:, 2]]
    cross = np.cross(v1 - v0, v2 - v0)
    area2 = np.linalg.norm(cross, axis=1)
    return cross, area2


def _edge_lengths(pts: np.ndarray, faces: np.ndarray) -> np.ndarray:
    e0 = np.linalg.norm(pts[faces[:, 1]] - pts[faces[:, 0]], axis=1)
    e1 = np.linalg.norm(pts[faces[:, 2]] - pts[faces[:, 1]], axis=1)
    e2 = np.linalg.norm(pts[faces[:, 0]] - pts[faces[:, 2]], axis=1)
    return np.concatenate([e0, e1, e2])


def assess_geometry_quality(
    orig_pts: np.ndarray,
    new_pts: np.ndarray,
    faces: np.ndarray,
    *,
    collision_after: CollisionMetrics,
    fit_warnings: list[str],
    clamped_regions: list[str],
) -> QualityMetrics:
    preserved = len(orig_pts) == len(new_pts)
    finite = bool(np.all(np.isfinite(new_pts)))
    issues: list[str] = []

    if not preserved:
        issues.append("顶点数发生变化")
    if not finite:
        issues.append("存在非有限顶点坐标 (NaN/Inf)")

    max_disp_mm = 0.0
    if preserved and finite and len(orig_pts) > 0:
        max_disp_mm = round(float(np.linalg.norm(new_pts - orig_pts, axis=1).max() * 1000.0), 2)

    degen = 0
    flipped = 0
    p95_stretch = 1.0
    if preserved and finite and len(faces) > 0:
        n_orig, a_orig = _tri_normals(orig_pts, faces)
        n_new, a_new = _tri_normals(new_pts, faces)
        degen = int(np.sum(a_new < 1e-9))
        valid = (a_orig >= 1e-8) & (a_new >= 1e-8)
        if np.any(valid):
            dots = np.sum(n_orig[valid] * n_new[valid], axis=1)
            flipped = int(np.sum(dots < 0.0))
        el_o = _edge_lengths(orig_pts, faces)
        el_n = _edge_lengths(new_pts, faces)
        ev = el_o > 1e-6
        if np.any(ev):
            ratios = el_n[ev] / el_o[ev]
            p95_stretch = round(float(np.percentile(ratios, 95)), 3)

    if degen > max(5, int(len(faces) * 0.01)):
        issues.append(f"退化三角形偏多（{degen}）")
    if flipped > max(5, int(len(faces) * 0.01)):
        issues.append(f"翻转三角形偏多（{flipped}）")
    if p95_stretch > 1.45:
        issues.append(f"局部拉伸较大（p95={p95_stretch}x）")
    if collision_after.outer_surface_visible_clip_rate > 0.08:
        issues.append(f"可见外表面穿模率仍偏高（{collision_after.outer_surface_visible_clip_rate:.1%}）")

    # Honest confidence grading
    if not preserved or not finite or fit_warnings or len(issues) >= 2:
        confidence = "low"
    elif clamped_regions or issues or collision_after.outer_surface_visible_clip_rate > 0.03:
        confidence = "medium"
    else:
        confidence = "high"

    return QualityMetrics(
        vertex_count_preserved=preserved,
        all_finite=finite,
        degenerate_triangles=degen,
        flipped_triangles=flipped,
        max_displacement_mm=max_disp_mm,
        p95_edge_stretch_ratio=p95_stretch,
        confidence_level=confidence,
        issues=issues,
    )
