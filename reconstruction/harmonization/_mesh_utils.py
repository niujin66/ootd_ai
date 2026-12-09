# -*- coding: utf-8 -*-
"""Shared geometry, welded normal, UV rasterization, and topology utilities."""
from __future__ import annotations

from collections import Counter
from typing import Any

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_dilation, gaussian_filter


def sample_uv_colors(uv: np.ndarray, tex_rgb: np.ndarray) -> np.ndarray:
    """Sample RGB values in [0, 255] at per-vertex UV coordinates (supports wrapped tiled UVs)."""
    arr = np.asarray(tex_rgb, dtype=np.float64)
    th, tw = arr.shape[:2]
    uv_arr = np.asarray(uv, dtype=np.float64)
    u = np.where((uv_arr[:, 0] < 0.0) | (uv_arr[:, 0] > 1.0), np.mod(uv_arr[:, 0], 1.0), uv_arr[:, 0])
    v = np.where((uv_arr[:, 1] < 0.0) | (uv_arr[:, 1] > 1.0), np.mod(uv_arr[:, 1], 1.0), uv_arr[:, 1])
    tx = np.clip(np.rint(u * (tw - 1)).astype(int), 0, tw - 1)
    ty = np.clip(np.rint((1.0 - v) * (th - 1)).astype(int), 0, th - 1)
    return arr[ty, tx]


def compute_welded_smooth_normals(
    verts: np.ndarray,
    faces: np.ndarray,
    weld_precision_m: float = 1e-5,
) -> np.ndarray:
    """Compute area-weighted smooth vertex normals welded across coincident UV-split vertices."""
    v = np.asarray(verts, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64)
    if len(v) == 0 or len(f) == 0:
        return np.zeros_like(v, dtype=np.float64)
    p0, p1, p2 = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    fn = np.cross(p1 - p0, p2 - p0)
    quant = np.rint(v / max(weld_precision_m, 1e-7)).astype(np.int64)
    _, inv = np.unique(quant, axis=0, return_inverse=True)
    n_g = int(inv.max()) + 1
    acc = np.zeros((n_g, 3), dtype=np.float64)
    for c in range(3):
        np.add.at(acc, inv[f[:, c]], fn)
    norms = np.linalg.norm(acc, axis=1, keepdims=True)
    acc = np.where(norms > 1e-12, acc / np.maximum(norms, 1e-12), np.array([0.0, 1.0, 0.0]))
    return acc[inv]


def rasterize_soft_vertex_mask(
    uv: np.ndarray,
    faces: np.ndarray,
    vertex_weights: np.ndarray,
    th: int,
    tw: int,
    *,
    dilate_px: int = 3,
    blur_sigma_px: float = 4.0,
    max_work_dim: int = 2048,
) -> np.ndarray:
    """Rasterize per-vertex scalar weights [0,1] into a smooth (H, W) UV mask."""
    w = np.clip(np.asarray(vertex_weights, dtype=np.float64), 0.0, 1.0)
    if len(faces) == 0 or float(np.max(w)) <= 1e-4:
        return np.zeros((th, tw), dtype=np.float64)

    scale = min(1.0, float(max_work_dim) / float(max(th, tw, 1)))
    wh = max(64, int(round(th * scale)))
    ww = max(64, int(round(tw * scale)))

    tri_w = w[faces].mean(axis=1)
    active = np.where(tri_w > 0.02)[0]
    canvas = Image.new("L", (ww, wh), 0)
    if len(active) > 0:
        draw = ImageDraw.Draw(canvas)
        uv_arr = np.asarray(uv, dtype=np.float64)
        u = np.where((uv_arr[:, 0] < 0.0) | (uv_arr[:, 0] > 1.0), np.mod(uv_arr[:, 0], 1.0), uv_arr[:, 0])
        v = np.where((uv_arr[:, 1] < 0.0) | (uv_arr[:, 1] > 1.0), np.mod(uv_arr[:, 1], 1.0), uv_arr[:, 1])
        px = u * (ww - 1)
        py = (1.0 - v) * (wh - 1)
        # Quantize fill values so seams stay anti-banded and fast
        fills = np.clip(np.rint(tri_w[active] * 255.0), 1, 255).astype(int)
        for ti, val in zip(active, fills):
            i0, i1, i2 = int(faces[ti, 0]), int(faces[ti, 1]), int(faces[ti, 2])
            draw.polygon(
                [(float(px[i0]), float(py[i0])), (float(px[i1]), float(py[i1])), (float(px[i2]), float(py[i2]))],
                fill=int(val),
            )

    mask = np.asarray(canvas, dtype=np.float64) / 255.0
    eff_dil = max(0, int(round(dilate_px * scale)))
    if eff_dil > 0 and np.any(mask > 0.05):
        # Preserve magnitude while slightly dilating UV seam bleed gutter
        bin_d = binary_dilation(mask > 0.15, iterations=eff_dil)
        gutter = gaussian_filter(mask, sigma=max(1.5, eff_dil * 0.8), mode="nearest")
        mask = np.maximum(mask, np.where(bin_d, gutter, 0.0))

    eff_sig = float(blur_sigma_px) * scale
    if eff_sig > 0.35:
        mask = gaussian_filter(mask, sigma=eff_sig, mode="nearest")

    mask = np.clip(mask, 0.0, 1.0)
    if (wh, ww) != (th, tw):
        up_img = Image.fromarray(np.rint(mask * 255.0).astype(np.uint8), mode="L").resize(
            (tw, th), Image.Resampling.BILINEAR
        )
        mask = np.asarray(up_img, dtype=np.float64) / 255.0
    return np.clip(mask, 0.0, 1.0)


def extract_boundary_loops_and_edges(
    verts: np.ndarray,
    faces: np.ndarray,
    weld_precision_m: float = 1e-5,
) -> dict[str, Any]:
    """Compute welded boundary edges, boundary loops, nonmanifold edges, and isolated faces."""
    v = np.asarray(verts, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64)
    if len(v) == 0 or len(f) == 0:
        return {
            "welded_vertices": 0,
            "degenerate_faces": 0,
            "nonmanifold_edges": 0,
            "boundary_edges": 0,
            "boundary_loops": 0,
            "boundary_vertex_indices": np.empty(0, dtype=np.int64),
            "median_edge_m": 0.005,
        }

    p0, p1, p2 = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    areas = 0.5 * np.linalg.norm(np.cross(p1 - p0, p2 - p0), axis=1)
    degenerate = int(np.sum(areas <= 1e-12))
    edge_lens = np.concatenate([
        np.linalg.norm(p1 - p0, axis=1),
        np.linalg.norm(p2 - p1, axis=1),
        np.linalg.norm(p0 - p2, axis=1),
    ])
    med_edge = float(np.median(edge_lens)) if len(edge_lens) else 0.005

    quant = np.rint(v / max(weld_precision_m, 1e-7)).astype(np.int64)
    _, inv = np.unique(quant, axis=0, return_inverse=True)
    fw = inv[f]
    edge_counts: Counter[tuple[int, int]] = Counter()
    for a, b, c in fw:
        for u, w in ((int(a), int(b)), (int(b), int(c)), (int(c), int(a))):
            if u == w:
                continue
            key = (u, w) if u < w else (w, u)
            edge_counts[key] += 1

    nonmanifold = sum(1 for cnt in edge_counts.values() if cnt > 2)
    boundary_edges = [e for e, cnt in edge_counts.items() if cnt == 1]

    adj: dict[int, list[int]] = {}
    for u, w in boundary_edges:
        adj.setdefault(u, []).append(w)
        adj.setdefault(w, []).append(u)
    visited: set[int] = set()
    loops = 0
    for start in adj:
        if start in visited:
            continue
        loops += 1
        stack = [start]
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            stack.extend(nxt for nxt in adj.get(cur, ()) if nxt not in visited)

    b_group_set = set(adj.keys())
    b_vert_mask = np.isin(inv, list(b_group_set)) if b_group_set else np.zeros(len(v), dtype=bool)
    return {
        "welded_vertices": int(inv.max()) + 1,
        "degenerate_faces": degenerate,
        "nonmanifold_edges": int(nonmanifold),
        "boundary_edges": int(len(boundary_edges)),
        "boundary_loops": int(loops),
        "boundary_vertex_indices": np.where(b_vert_mask)[0],
        "median_edge_m": round(med_edge, 6),
    }


def texture_laplacian_energy(tex_rgb: np.ndarray) -> dict[str, float]:
    """Measure mean and P95 spatial Laplacian magnitude on an RGB texture."""
    arr = np.asarray(tex_rgb, dtype=np.float64)
    if arr.shape[0] < 4 or arr.shape[1] < 4:
        return {"lap_mean": 0.0, "lap_p95": 0.0}
    gray = arr.mean(axis=2)
    lap = np.abs(
        4.0 * gray[1:-1, 1:-1] - gray[:-2, 1:-1] - gray[2:, 1:-1] - gray[1:-1, :-2] - gray[1:-1, 2:]
    )
    return {
        "lap_mean": round(float(np.mean(lap)), 3),
        "lap_p95": round(float(np.percentile(lap, 95)), 3),
    }
