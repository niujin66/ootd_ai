"""Geometry quality verification, seam continuity audit, and honest confidence grading."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

import numpy as np

from .collision import CollisionMetrics
from .smoothing import SeamMetrics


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
    geometry_digest: str = ""
    seam_max_gap_mm: float = 0.0
    seam_mean_gap_mm: float = 0.0
    seam_max_normal_angle_deg: float = 0.0
    seam_exceed_05mm_count: int = 0
    validation_warnings: list[str] = field(default_factory=list)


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


def compute_geometry_digest(pts: np.ndarray, faces: np.ndarray) -> str:
    h = hashlib.sha256()
    if len(pts) > 0:
        h.update(np.asarray(pts, dtype=np.float32).tobytes())
    if len(faces) > 0:
        h.update(np.asarray(faces, dtype=np.int32).tobytes())
    return h.hexdigest()[:24]


def assess_geometry_quality(
    orig_pts: np.ndarray,
    new_pts: np.ndarray,
    faces: np.ndarray,
    *,
    collision_after: CollisionMetrics,
    fit_warnings: list[str],
    clamped_regions: list[str],
    seam_metrics: SeamMetrics | None = None,
) -> QualityMetrics:
    preserved = len(orig_pts) == len(new_pts)
    finite = bool(np.all(np.isfinite(new_pts)))
    issues: list[str] = []
    val_warnings: list[str] = []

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
        issues.append(f"外向表面近似穿透比例仍偏高（{collision_after.outer_surface_visible_clip_rate:.1%}）")
    if seam_metrics and seam_metrics.exceed_05mm_count > 0:
        val_warnings.append(f"存在 {seam_metrics.exceed_05mm_count} 组接缝位置差 > 0.5mm")
    if collision_after.p95_gap_mm > 65.0:
        val_warnings.append(f"P95 间隙偏大（{collision_after.p95_gap_mm} mm），需核查异常膨胀")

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
        geometry_digest=compute_geometry_digest(new_pts, faces) if finite else "",
        seam_max_gap_mm=seam_metrics.max_gap_mm if seam_metrics else 0.0,
        seam_mean_gap_mm=seam_metrics.mean_gap_mm if seam_metrics else 0.0,
        seam_max_normal_angle_deg=seam_metrics.max_normal_angle_deg if seam_metrics else 0.0,
        seam_exceed_05mm_count=seam_metrics.exceed_05mm_count if seam_metrics else 0,
        validation_warnings=val_warnings,
    )
