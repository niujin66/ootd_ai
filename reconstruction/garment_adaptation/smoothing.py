"""Seam-continuous, shrinkage-resistant constrained smoothing & welded normals."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class SeamMetrics:
    seam_group_count: int
    max_gap_mm: float
    mean_gap_mm: float
    max_normal_angle_deg: float
    exceed_05mm_count: int


def _vertex_adjacency(num_verts: int, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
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


def build_position_weld_groups(
    vertices: np.ndarray,
    normals: np.ndarray | None = None,
    *,
    weld_decimals: int = 5,
    normal_cos_threshold: float = 0.5,
) -> list[np.ndarray]:
    """Identify split UV/material seam vertices sharing identical 3D positions.

    When ``normals`` are provided, vertices facing opposite directions (e.g.,
    double-sided garment lining vs outer shell) are kept separate so inner
    shells are never erroneously welded to outer shells.
    """
    pts = np.asarray(vertices, dtype=np.float64)
    if len(pts) == 0:
        return []
    rounded = np.round(pts, decimals=weld_decimals)
    _, inv, counts = np.unique(rounded, axis=0, return_inverse=True, return_counts=True)
    dup_ids = np.where(counts > 1)[0]
    if len(dup_ids) == 0:
        return []

    order = np.argsort(inv)
    sorted_inv = inv[order]
    splits = np.searchsorted(sorted_inv, dup_ids)
    ends = np.searchsorted(sorted_inv, dup_ids, side="right")

    nrm = np.asarray(normals, dtype=np.float64) if normals is not None and len(normals) == len(pts) else None
    groups: list[np.ndarray] = []
    for s, e in zip(splits, ends):
        idxs = order[s:e]
        if len(idxs) < 2 or len(idxs) > 12:
            continue
        if nrm is None:
            groups.append(idxs.astype(np.int64))
            continue
        # Partition coincident vertices into normal-compatible clusters (< 60 deg)
        used = np.zeros(len(idxs), dtype=bool)
        for a in range(len(idxs)):
            if used[a]:
                continue
            na = nrm[idxs[a]]
            la = np.linalg.norm(na)
            if la < 1e-8:
                continue
            na = na / la
            cluster = [idxs[a]]
            used[a] = True
            for b in range(a + 1, len(idxs)):
                if used[b]:
                    continue
                nb = nrm[idxs[b]]
                lb = np.linalg.norm(nb)
                if lb > 1e-8 and float(np.dot(na, nb / lb)) >= normal_cos_threshold:
                    cluster.append(idxs[b])
                    used[b] = True
            if len(cluster) >= 2:
                groups.append(np.asarray(cluster, dtype=np.int64))
    return groups


def enforce_seam_continuity(
    vertices: np.ndarray,
    weld_groups: list[np.ndarray] | tuple[np.ndarray, np.ndarray, np.ndarray],
) -> np.ndarray:
    """Vectorized UV-seam vertex synchronization (zero tearing, ~10x faster than Python loop)."""
    if not weld_groups or len(vertices) == 0:
        return vertices
    out = vertices.copy()
    if isinstance(weld_groups, tuple):
        flat_idx, group_id, counts = weld_groups
    else:
        flat_idx, group_id, counts = pack_seam_index(weld_groups)
    if len(flat_idx) == 0:
        return out
    sums = np.zeros((len(counts), 3), dtype=np.float64)
    np.add.at(sums, group_id, out[flat_idx])
    means = sums / counts[:, None]
    out[flat_idx] = means[group_id]
    return out


def pack_seam_index(weld_groups: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Pack list of vertex-index arrays into vectorized (flat_idx, group_id, counts)."""
    if not weld_groups:
        return np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.float64)
    counts = np.fromiter((len(g) for g in weld_groups), dtype=np.int64, count=len(weld_groups))
    flat_idx = np.concatenate(weld_groups).astype(np.int64, copy=False)
    group_id = np.repeat(np.arange(len(weld_groups), dtype=np.int64), counts)
    return flat_idx, group_id, counts.astype(np.float64)


def measure_seam_continuity(
    vertices: np.ndarray,
    normals: np.ndarray,
    weld_groups: list[np.ndarray] | tuple[np.ndarray, np.ndarray, np.ndarray],
) -> SeamMetrics:
    if not weld_groups or len(vertices) == 0:
        return SeamMetrics(0, 0.0, 0.0, 0.0, 0)
    if isinstance(weld_groups, tuple):
        flat_idx, group_id, counts = weld_groups
    else:
        flat_idx, group_id, counts = pack_seam_index(weld_groups)
    n_groups = len(counts)
    if n_groups == 0 or len(flat_idx) == 0:
        return SeamMetrics(0, 0.0, 0.0, 0.0, 0)

    pts = np.asarray(vertices, dtype=np.float64)[flat_idx]
    gmin = np.full((n_groups, 3), np.inf, dtype=np.float64)
    gmax = np.full((n_groups, 3), -np.inf, dtype=np.float64)
    np.minimum.at(gmin, group_id, pts)
    np.maximum.at(gmax, group_id, pts)
    gaps_mm = np.linalg.norm(gmax - gmin, axis=1) * 1000.0
    max_gap = float(gaps_mm.max())
    total_gap = float(gaps_mm.sum())
    exceed = int(np.sum(gaps_mm > 0.5))

    max_ang = 0.0
    if normals is not None and len(normals) == len(vertices):
        ns = np.asarray(normals, dtype=np.float64)[flat_idx]
        ls = np.linalg.norm(ns, axis=1)
        valid = ls > 1e-8
        if np.any(valid):
            v_pos = np.nonzero(valid)[0]
            v_gid = group_id[valid]
            valid_cnt = np.bincount(v_gid, minlength=n_groups)
            keep = valid_cnt[v_gid] >= 2
            if np.any(keep):
                first_pos = np.full(n_groups, len(flat_idx), dtype=np.int64)
                np.minimum.at(first_pos, v_gid, v_pos)
                kv_pos = v_pos[keep]
                kv_gid = v_gid[keep]
                nu = ns[kv_pos] / ls[kv_pos, None]
                fp = first_pos[kv_gid]
                n0 = ns[fp] / ls[fp, None]
                dots = np.clip(np.sum(nu * n0, axis=1), -1.0, 1.0)
                max_ang = float(np.degrees(np.arccos(dots)).max())

    return SeamMetrics(
        seam_group_count=n_groups,
        max_gap_mm=round(max_gap, 4),
        mean_gap_mm=round(total_gap / n_groups, 4),
        max_normal_angle_deg=round(max_ang, 2),
        exceed_05mm_count=exceed,
    )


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


def constrained_taubin_tangential_smooth(
    vertices: np.ndarray,
    faces: np.ndarray,
    normals: np.ndarray,
    *,
    iterations: int = 2,
    lam: float = 0.30,
    mu: float = -0.31,
    tangent_weight: float = 0.72,
    anchor_mask: np.ndarray | None = None,
    weld_groups: list[np.ndarray] | None = None,
) -> np.ndarray:
    """Shrinkage-resistant Taubin + tangential smoothing with seam protection.

    Alternates positive ``lam`` and slightly larger negative ``mu`` passes while
    projecting most motion onto the local tangent plane so silhouettes do not
    shrink back into the body or shorten cuffs/hems/collars.
    """
    pts = np.asarray(vertices, dtype=np.float64).copy()
    if len(pts) == 0 or len(faces) == 0 or iterations <= 0:
        return pts

    u, v, deg = _vertex_adjacency(len(pts), faces)
    nz = deg > 0
    movable = nz.copy()
    if anchor_mask is not None:
        movable &= ~np.asarray(anchor_mask, dtype=bool)
    if not np.any(movable):
        return pts

    nrm = np.asarray(normals, dtype=np.float64)
    n_len = np.linalg.norm(nrm, axis=1, keepdims=True)
    n_unit = np.zeros_like(nrm)
    nv = n_len[:, 0] > 1e-8
    n_unit[nv] = nrm[nv] / n_len[nv]

    def _step(factor: float) -> None:
        acc = np.zeros_like(pts)
        np.add.at(acc, u, pts[v])
        avg = np.zeros_like(pts)
        avg[nz] = acc[nz] / deg[nz, None]
        delta = avg[movable] - pts[movable]
        # Suppress inward normal component so smoothing preserves garment volume
        if tangent_weight > 0.0:
            nd = np.sum(delta * n_unit[movable], axis=1, keepdims=True)
            tangent_delta = delta - nd * n_unit[movable]
            delta = tangent_weight * tangent_delta + (1.0 - tangent_weight) * delta
        pts[movable] = pts[movable] + factor * delta

    seam_index = (
        weld_groups
        if isinstance(weld_groups, tuple)
        else (pack_seam_index(weld_groups) if weld_groups else None)
    )
    for _ in range(iterations):
        _step(lam)
        _step(mu)
        if seam_index is not None:
            pts = enforce_seam_continuity(pts, seam_index)
    return pts


def compute_welded_normals(
    vertices: np.ndarray,
    faces: np.ndarray,
    *,
    weld_decimals: int = 5,
) -> np.ndarray:
    """Compute area-weighted vertex normals welded by 3D position across UV seams."""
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
