"""Anchor-protected Laplacian smoothing and position-welded smooth normal recomputation."""

from __future__ import annotations

import numpy as np


def _vertex_adjacency(num_verts: int, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return undirected edge pairs (u, v) and vertex degrees."""
    if len(faces) == 0 or num_verts == 0:
        return np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64), np.zeros(num_verts, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64)
    e0 = np.stack([f[:, 0], f[:, 1]], axis=1)
    e1 = np.stack([f[:, 1], f[:, 2]], axis=1)
    e2 = np.stack([f[:, 2], f[:, 0]], axis=1)
    edges = np.vstack([e0, e1, e2, e0[:, ::-1], e1[:, ::-1], e2[:, ::-1]])
    u = edges[:, 0]
    v = edges[:, 1]
    deg = np.bincount(u, minlength=num_verts).astype(np.float64)
    return u, v, deg


def laplacian_smooth_with_anchors(
    vertices: np.ndarray,
    faces: np.ndarray,
    *,
    iterations: int = 2,
    strength: float = 0.25,
    anchor_mask: np.ndarray | None = None,
) -> np.ndarray:
    """Lightweight vectorized Laplacian smoothing preserving border/hem/collar anchors."""
    pts = np.asarray(vertices, dtype=np.float64).copy()
    if len(pts) == 0 or len(faces) == 0 or iterations <= 0 or strength <= 0:
        return pts

    u, v, deg = _vertex_adjacency(len(pts), faces)
    movable = deg > 0
    if anchor_mask is not None:
        movable &= ~np.asarray(anchor_mask, dtype=bool)
    if not np.any(movable):
        return pts

    for _ in range(iterations):
        acc = np.zeros_like(pts)
        np.add.at(acc, u, pts[v])
        avg = np.zeros_like(pts)
        nz = deg > 0
        avg[nz] = acc[nz] / deg[nz, None]
        pts[movable] = pts[movable] + strength * (avg[movable] - pts[movable])
    return pts


def compute_welded_normals(
    vertices: np.ndarray,
    faces: np.ndarray,
    *,
    weld_decimals: int = 5,
) -> np.ndarray:
    """Compute area-weighted vertex normals welded by 3D position across UV seams.

    Guarantees identical shading normals on split UV-seam vertices sharing the
    same 3D coordinate.
    """
    pts = np.asarray(vertices, dtype=np.float64)
    n = len(pts)
    if n == 0:
        return np.zeros((0, 3), dtype=np.float32)
    if len(faces) == 0:
        out = np.zeros((n, 3), dtype=np.float32)
        out[:, 1] = 1.0
        return out

    f = np.asarray(faces, dtype=np.int64)
    v0 = pts[f[:, 0]]
    v1 = pts[f[:, 1]]
    v2 = pts[f[:, 2]]
    fn = np.cross(v1 - v0, v2 - v0)

    raw_nrm = np.zeros((n, 3), dtype=np.float64)
    np.add.at(raw_nrm, f[:, 0], fn)
    np.add.at(raw_nrm, f[:, 1], fn)
    np.add.at(raw_nrm, f[:, 2], fn)

    # Weld normals across duplicate 3D positions (UV seams)
    rounded = np.round(pts, decimals=weld_decimals)
    _, inverse = np.unique(rounded, axis=0, return_inverse=True)
    num_groups = int(inverse.max()) + 1 if len(inverse) > 0 else 0
    welded = np.zeros((num_groups, 3), dtype=np.float64)
    np.add.at(welded, inverse, raw_nrm)

    lengths = np.linalg.norm(welded, axis=1, keepdims=True)
    valid = lengths[:, 0] > 1e-10
    welded[valid] /= lengths[valid]
    welded[~valid] = np.array([0.0, 1.0, 0.0])

    return welded[inverse].astype(np.float32)
