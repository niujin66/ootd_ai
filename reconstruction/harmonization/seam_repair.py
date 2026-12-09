# -*- coding: utf-8 -*-
"""Generalized neck seam detection, local geometry repair, normal continuity, and dual-UV texture blending (Feature C)."""
from __future__ import annotations

import math
from typing import Any

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree

from harmonization._mesh_utils import (
    compute_welded_smooth_normals,
    extract_boundary_loops_and_edges,
    sample_uv_colors,
)
from harmonization.color_science import ciede2000, lab_to_srgb, srgb_to_lab
from harmonization.config import (
    AvatarSubmesh,
    HarmonizationConfig,
    HeadBodyAssets,
    InterfaceInfo,
    SemanticRegions,
)


def _periodic_gaussian_smooth(arr: np.ndarray, sigma: float = 2.0) -> np.ndarray:
    n = len(arr)
    if n < 3 or sigma <= 0.0:
        return arr.copy()
    half = max(1, int(math.ceil(sigma * 3.0)))
    xs = np.arange(-half, half + 1, dtype=np.float64)
    k = np.exp(-0.5 * (xs / sigma) ** 2)
    k /= k.sum()
    padded = np.concatenate([arr[-half:], arr, arr[:half]], axis=0)
    out = np.empty_like(arr, dtype=np.float64)
    for c in range(arr.shape[1]):
        out[:, c] = np.convolve(padded[:, c], k, mode="valid")
    return out


def detect_head_body_interface(
    assets: HeadBodyAssets,
    regions: SemanticRegions,
    config: HarmonizationConfig | None = None,
    seam_metadata: dict[str, Any] | None = None,
) -> InterfaceInfo:
    """Automatically detect head-body interface plane, topology type, and resolution-scaled transition widths."""
    cfg = config or HarmonizationConfig()
    head, body = assets.head, assets.body
    Vh, Fh = head.vertices, head.faces
    Vb, Fb = body.vertices, body.faces

    h_topo = extract_boundary_loops_and_edges(Vh, Fh, cfg.seam_weld_precision_m)
    b_topo = extract_boundary_loops_and_edges(Vb, Fb, cfg.seam_weld_precision_m)
    med_edge = max(float(h_topo["median_edge_m"]), float(b_topo["median_edge_m"]), 0.003)

    head_height = float(regions.landmarks.get("head_height_m", max(float(Vh[:, 1].max() - Vh[:, 1].min()), 0.20)))
    tol = max(0.015, 3.5 * med_edge, 0.06 * head_height)

    tree_b = cKDTree(Vb)
    d_hb, idx_hb = tree_b.query(Vh)
    near_h = d_hb <= tol

    h_bot = float(Vh[:, 1].min())
    b_top = float(Vb[:, 1].max())
    if seam_metadata and "y_seam" in seam_metadata:
        y_seam = float(seam_metadata["y_seam"])
    elif abs(b_top - h_bot) <= max(0.018, 0.08 * head_height) and b_top <= h_bot + 0.006:
        # Clean abutting or small-gap pair: exact interface sits midway between body top & head bottom
        y_seam = 0.5 * (b_top + h_bot)
    elif int(near_h.sum()) >= 12:
        # Overlapping scan meshes: closest cross-mesh interface ring gives the exact physical seam plane
        tight = d_hb <= max(float(np.percentile(d_hb[near_h], 35)), 2.0 * med_edge)
        pts_iface = 0.5 * (Vh[tight] + Vb[idx_hb[tight]])
        y_seam = float(np.median(pts_iface[:, 1]))
    else:
        y_seam = float(regions.landmarks.get("y_seam_est", h_bot))

    # Classify topology type objectively
    seam_h_mask = np.abs(Vh[:, 1] - y_seam) <= max(0.008, 2.0 * med_edge)
    seam_b_mask = np.abs(Vb[:, 1] - y_seam) <= max(0.008, 2.0 * med_edge)
    if int(seam_h_mask.sum()) >= 8:
        dists_ring = d_hb[seam_h_mask]
        gap_med_mm = float(np.median(dists_ring) * 1000.0)
        gap_p95_mm = float(np.percentile(dists_ring, 95) * 1000.0)
    else:
        gap_med_mm = float(d_hb.min() * 1000.0)
        gap_p95_mm = float(np.percentile(d_hb, 5) * 1000.0)

    if assets.input_layout == "single_mesh_split" or gap_med_mm < 0.25:
        topo_type = "connected_unwelded"
    elif float(Vb[:, 1].max()) > float(Vh[:, 1].min()) + 0.004:
        topo_type = "separate_overlapping"
    elif gap_med_mm > 6.0:
        topo_type = "mismatched_gap"
    else:
        topo_type = "connected_unwelded"

    band_pts = Vh[np.abs(Vh[:, 1] - y_seam) <= max(0.015, 0.08 * head_height)]
    if len(band_pts) < 10:
        band_pts = Vh[Vh[:, 1] <= float(Vh[:, 1].min()) + 0.15 * head_height]
    cx = float(np.median(band_pts[:, 0]))
    cz = float(np.median(band_pts[:, 2]))
    rad = float(np.median(np.hypot(band_pts[:, 0] - cx, band_pts[:, 2] - cz))) if len(band_pts) else 0.055

    transition_band = max(cfg.seam_band_height_ratio * head_height, 4.0 * med_edge, 0.022)
    normal_band = max(cfg.seam_normal_blend_ratio * head_height, 5.0 * med_edge, 0.028)
    texture_band = max(cfg.seam_texture_blend_ratio * head_height, 0.022)

    return InterfaceInfo(
        y_seam=y_seam,
        center_xz=(cx, cz),
        radius_m=rad,
        median_edge_m=med_edge,
        transition_band_m=transition_band,
        normal_band_m=normal_band,
        texture_band_m=texture_band,
        topology_type=topo_type,
        head_seam_mask=seam_h_mask,
        body_seam_mask=seam_b_mask,
        seam_gap_mm_median=round(gap_med_mm, 3),
        seam_gap_mm_p95=round(gap_p95_mm, 3),
        interface_vertex_count=int(seam_h_mask.sum() + seam_b_mask.sum()),
        meta={
            "head_boundary_loops": h_topo["boundary_loops"],
            "body_boundary_loops": b_topo["boundary_loops"],
            "head_nonmanifold": h_topo["nonmanifold_edges"],
            "body_nonmanifold": b_topo["nonmanifold_edges"],
        },
    )


def _local_welded_taubin_fairing(
    verts: np.ndarray,
    faces: np.ndarray,
    weights: np.ndarray,
    iters: int,
    weld_precision_m: float,
) -> np.ndarray:
    """Position-welded Taubin (lambda/mu) smoothing confined strictly to weighted region; preserves UV seams."""
    out = verts.copy()
    if iters <= 0 or float(np.max(weights)) <= 1e-4 or len(faces) == 0:
        return out

    quant = np.rint(out / max(weld_precision_m, 1e-7)).astype(np.int64)
    _, inv = np.unique(quant, axis=0, return_inverse=True)
    n_g = int(inv.max()) + 1
    pos_g = np.zeros((n_g, 3), dtype=np.float64)
    cnt_g = np.zeros(n_g, dtype=np.float64)
    w_g = np.zeros(n_g, dtype=np.float64)
    np.add.at(pos_g, inv, out)
    np.add.at(cnt_g, inv, 1.0)
    np.add.at(w_g, inv, weights)
    pos_g /= np.maximum(cnt_g[:, None], 1.0)
    w_g = np.clip(w_g / np.maximum(cnt_g, 1.0), 0.0, 1.0)[:, None]

    fw = inv[faces]
    raw_e = np.vstack([fw[:, [0, 1]], fw[:, [1, 2]], fw[:, [2, 0]], fw[:, [1, 0]], fw[:, [2, 1]], fw[:, [0, 2]]])
    edges = np.unique(raw_e[raw_e[:, 0] != raw_e[:, 1]], axis=0)
    if len(edges) == 0:
        return out

    adj_sum = np.zeros_like(pos_g)
    adj_cnt = np.zeros(n_g, dtype=np.float64)
    for _ in range(iters):
        for factor in (0.45, -0.47):  # Taubin zero-shrinkage pair
            adj_sum.fill(0.0)
            adj_cnt.fill(0.0)
            np.add.at(adj_sum, edges[:, 0], pos_g[edges[:, 1]])
            np.add.at(adj_cnt, edges[:, 0], 1.0)
            avg = adj_sum / np.maximum(adj_cnt[:, None], 1.0)
            valid = adj_cnt[:, None] > 0
            delta = np.where(valid, avg - pos_g, 0.0)
            pos_g = pos_g + factor * w_g * delta
    return pos_g[inv]


def repair_head_body_geometry(
    assets: HeadBodyAssets,
    interface: InterfaceInfo,
    regions: SemanticRegions,
    config: HarmonizationConfig | None = None,
) -> dict[str, Any]:
    """Repair mismatched rim positions and apply local zero-shrinkage Taubin fairing inside seam band only."""
    cfg = config or HarmonizationConfig()
    head, body = assets.head, assets.body
    Vh_orig = head.vertices.copy()
    Vb_orig = body.vertices.copy()
    y_seam = interface.y_seam
    cx, cz = interface.center_xz
    rad_limit = max(interface.radius_m * 1.45, 0.075)

    # 1. Gentle boundary-rim alignment ONLY on actual boundary loop vertices (never pulls hair or face)
    h_topo = extract_boundary_loops_and_edges(head.vertices, head.faces, cfg.seam_weld_precision_m)
    b_topo = extract_boundary_loops_and_edges(body.vertices, body.faces, cfg.seam_weld_precision_m)
    rim_tol = max(2.2 * interface.median_edge_m, 0.008)
    h_b_mask = np.zeros(len(head.vertices), dtype=bool)
    if len(h_topo["boundary_vertex_indices"]) > 0:
        h_b_mask[h_topo["boundary_vertex_indices"]] = True
    b_b_mask = np.zeros(len(body.vertices), dtype=bool)
    if len(b_topo["boundary_vertex_indices"]) > 0:
        b_b_mask[b_topo["boundary_vertex_indices"]] = True

    h_rim_m = h_b_mask & (np.abs(head.vertices[:, 1] - y_seam) <= rim_tol) & (
        np.hypot(head.vertices[:, 0] - cx, head.vertices[:, 2] - cz) <= rad_limit
    ) & (~regions.hair_mask.vertex_mask)
    b_rim_m = b_b_mask & (np.abs(body.vertices[:, 1] - y_seam) <= rim_tol) & (
        np.hypot(body.vertices[:, 0] - cx, body.vertices[:, 2] - cz) <= rad_limit
    ) & (~regions.clothing_mask.vertex_mask)

    if np.any(h_rim_m) and np.any(b_rim_m):
        tree_b = cKDTree(body.vertices[b_rim_m])
        d_h, nn_h = tree_b.query(head.vertices[h_rim_m])
        tree_h = cKDTree(head.vertices[h_rim_m])
        d_b, nn_b = tree_h.query(body.vertices[b_rim_m])

        b_rim_pts = body.vertices[b_rim_m]
        h_rim_pts = head.vertices[h_rim_m]

        # Only pull boundary loop pairs that actually have a non-trivial gap (> 2 mm) and clamp shift <= 0.35 * edge
        # so high-resolution edge triangles never fold over themselves
        max_safe_shift = min(cfg.seam_max_geom_shift_m, 0.35 * interface.median_edge_m)
        min_gap_trigger = max(0.002, 0.8 * interface.median_edge_m)
        h_pull_mask = (d_h > min_gap_trigger) & (d_h < max(0.015, 3.5 * interface.median_edge_m))
        if np.any(h_pull_mask):
            w_h = np.clip(1.0 - np.abs(h_rim_pts[:, 1] - y_seam) / rim_tol, 0.0, 1.0)[:, None]
            delta_h = 0.45 * w_h * (b_rim_pts[nn_h] - h_rim_pts)
            norm_dh = np.linalg.norm(delta_h, axis=1, keepdims=True)
            cap = np.minimum(norm_dh, max_safe_shift) / np.maximum(norm_dh, 1e-12)
            delta_h = np.where(h_pull_mask[:, None], delta_h * cap, 0.0)
            head.vertices[np.where(h_rim_m)[0]] += delta_h

        b_pull_mask = (d_b > min_gap_trigger) & (d_b < max(0.015, 3.5 * interface.median_edge_m))
        if np.any(b_pull_mask):
            w_b = np.clip(1.0 - np.abs(b_rim_pts[:, 1] - y_seam) / rim_tol, 0.0, 1.0)[:, None]
            delta_b = 0.45 * w_b * (h_rim_pts[nn_b] - b_rim_pts)
            norm_db = np.linalg.norm(delta_b, axis=1, keepdims=True)
            cap = np.minimum(norm_db, max_safe_shift) / np.maximum(norm_db, 1e-12)
            delta_b = np.where(b_pull_mask[:, None], delta_b * cap, 0.0)
            body.vertices[np.where(b_rim_m)[0]] += delta_b

    # 2. Local welded Taubin smoothing restricted to transition_band_m (never touches jawline/hair/cloth)
    band = interface.transition_band_m
    dy_h = np.abs(head.vertices[:, 1] - y_seam)
    w_h_smooth = np.where(
        (dy_h <= band)
        & (np.hypot(head.vertices[:, 0] - cx, head.vertices[:, 2] - cz) <= rad_limit)
        & (~regions.hair_mask.vertex_mask),
        (np.cos(0.5 * math.pi * dy_h / band) ** 2) * cfg.seam_geom_blend_weight,
        0.0,
    )
    y_chin = float(regions.landmarks.get("y_chin_est", y_seam + 0.06))
    jaw_guard = np.clip((y_chin - head.vertices[:, 1]) / max(y_chin - y_seam, 0.015), 0.0, 1.0)
    w_h_smooth *= jaw_guard

    dy_b = np.abs(body.vertices[:, 1] - y_seam)
    cloth_b = regions.clothing_mask.vertex_mask
    w_b_smooth = np.where(
        (dy_b <= band)
        & (np.hypot(body.vertices[:, 0] - cx, body.vertices[:, 2] - cz) <= rad_limit)
        & (~cloth_b),
        (np.cos(0.5 * math.pi * dy_b / band) ** 2) * cfg.seam_geom_blend_weight,
        0.0,
    )

    head.vertices = _local_welded_taubin_fairing(
        head.vertices, head.faces, w_h_smooth, cfg.seam_geom_smooth_iters, cfg.seam_weld_precision_m
    )
    body.vertices = _local_welded_taubin_fairing(
        body.vertices, body.faces, w_b_smooth, cfg.seam_geom_smooth_iters, cfg.seam_weld_precision_m
    )

    disp_h = np.linalg.norm(head.vertices - Vh_orig, axis=1) * 1000.0
    disp_b = np.linalg.norm(body.vertices - Vb_orig, axis=1) * 1000.0
    h_topo_after = extract_boundary_loops_and_edges(head.vertices, head.faces, cfg.seam_weld_precision_m)
    b_topo_after = extract_boundary_loops_and_edges(body.vertices, body.faces, cfg.seam_weld_precision_m)
    return {
        "topology_type": interface.topology_type,
        "transition_band_mm": round(band * 1000.0, 2),
        "head_max_disp_mm": round(float(disp_h.max()) if len(disp_h) else 0.0, 3),
        "body_max_disp_mm": round(float(disp_b.max()) if len(disp_b) else 0.0, 3),
        "head_nonmanifold_after": h_topo_after["nonmanifold_edges"],
        "body_nonmanifold_after": b_topo_after["nonmanifold_edges"],
    }


def _measure_seam_normal_angles(
    Vh: np.ndarray,
    nh: np.ndarray,
    Vb: np.ndarray,
    nb: np.ndarray,
    max_dist_m: float = 0.005,
    y_seam: float | None = None,
) -> dict[str, float]:
    if len(Vh) == 0 or len(Vb) == 0:
        return {"count": 0, "median_deg": 0.0, "p95_deg": 0.0, "max_deg": 0.0}
    tb = cKDTree(Vb)
    d, idx = tb.query(Vh)
    near = d <= max_dist_m
    if y_seam is not None:
        # Exclude steep downward chin undersides (ny < -0.55) so measurement reflects cylindrical neck wall
        near &= (np.abs(Vh[:, 1] - y_seam) <= max(max_dist_m * 1.5, 0.008)) & (nh[:, 1] > -0.55)
    if not np.any(near):
        k = max(4, min(64, len(Vh) // 20))
        order = np.argsort(d)[:k]
        near = np.zeros(len(Vh), dtype=bool)
        near[order] = True
    dots = np.clip(np.sum(nh[near] * nb[idx[near]], axis=1), -1.0, 1.0)
    angs = np.degrees(np.arccos(dots))
    return {
        "count": int(near.sum()),
        "median_deg": round(float(np.median(angs)), 2),
        "p95_deg": round(float(np.percentile(angs, 95)), 2),
        "max_deg": round(float(np.max(angs)), 2),
    }


def recalculate_local_normals(
    assets: HeadBodyAssets,
    interface: InterfaceInfo,
    config: HarmonizationConfig | None = None,
) -> dict[str, Any]:
    """Compute welded smooth vertex normals away from open caps and enforce cross-seam hemisphere continuity."""
    cfg = config or HarmonizationConfig()
    head, body = assets.head, assets.body

    before = _measure_seam_normal_angles(
        head.vertices, head.vertex_normals, body.vertices, body.vertex_normals, y_seam=interface.y_seam
    )

    # Compute welded geometric normals, but preserve input normals right on open cap boundary rims
    # (an open rim without its mate tilts face normals artificially into the hole).
    n_head_geom = compute_welded_smooth_normals(head.vertices, head.faces, cfg.seam_weld_precision_m)
    n_body_geom = compute_welded_smooth_normals(body.vertices, body.faces, cfg.seam_weld_precision_m)

    y_seam = interface.y_seam
    cx, cz = interface.center_xz
    rad_limit = max(interface.radius_m * 1.45, 0.075)
    band = interface.normal_band_m

    rim_guard = max(0.008, 2.0 * interface.median_edge_m)
    h_w_in = np.clip((np.abs(head.vertices[:, 1] - y_seam) / rim_guard), 0.0, 1.0)[:, None]
    b_w_in = np.clip((np.abs(body.vertices[:, 1] - y_seam) / rim_guard), 0.0, 1.0)[:, None]
    n_head = head.vertex_normals * (1.0 - h_w_in) + n_head_geom * h_w_in
    n_head /= np.maximum(np.linalg.norm(n_head, axis=1, keepdims=True), 1e-12)
    n_body = body.vertex_normals * (1.0 - b_w_in) + n_body_geom * b_w_in
    n_body /= np.maximum(np.linalg.norm(n_body, axis=1, keepdims=True), 1e-12)

    rad_h = np.column_stack([head.vertices[:, 0] - cx, np.zeros(len(head.vertices)), head.vertices[:, 2] - cz])
    rad_h /= np.maximum(np.linalg.norm(rad_h, axis=1, keepdims=True), 1e-8)
    rad_b = np.column_stack([body.vertices[:, 0] - cx, np.zeros(len(body.vertices)), body.vertices[:, 2] - cz])
    rad_b /= np.maximum(np.linalg.norm(rad_b, axis=1, keepdims=True), 1e-8)

    h_rim_m = (
        (np.abs(head.vertices[:, 1] - y_seam) <= max(0.005, 1.8 * interface.median_edge_m))
        & (np.hypot(head.vertices[:, 0] - cx, head.vertices[:, 2] - cz) <= rad_limit)
        & (np.sum(n_head * rad_h, axis=1) > 0.15)
        & (n_head[:, 1] > -0.55)
    )
    b_rim_m = (
        (np.abs(body.vertices[:, 1] - y_seam) <= max(0.005, 1.8 * interface.median_edge_m))
        & (np.hypot(body.vertices[:, 0] - cx, body.vertices[:, 2] - cz) <= rad_limit)
        & (np.sum(n_body * rad_b, axis=1) > 0.15)
        & (n_body[:, 1] > -0.55)
    )

    if np.any(h_rim_m) and np.any(b_rim_m):
        pts_h_rim, nrm_h_rim = head.vertices[h_rim_m], n_head[h_rim_m]
        pts_b_rim, nrm_b_rim = body.vertices[b_rim_m], n_body[b_rim_m]
        tree_h_rim = cKDTree(pts_h_rim)
        tree_b_rim = cKDTree(pts_b_rim)

        # Hemisphere-guarded mutual rim consensus so opposing normals never cancel out or flip
        _, idx_hb = tree_b_rim.query(pts_h_rim)
        same_h = np.sum(nrm_h_rim * nrm_b_rim[idx_hb], axis=1) > 0.0
        cons_h = np.where(same_h[:, None], nrm_h_rim + nrm_b_rim[idx_hb], nrm_h_rim)
        cons_h /= np.maximum(np.linalg.norm(cons_h, axis=1, keepdims=True), 1e-12)

        _, idx_bh = tree_h_rim.query(pts_b_rim)
        same_b = np.sum(nrm_b_rim * nrm_h_rim[idx_bh], axis=1) > 0.0
        cons_b = np.where(same_b[:, None], nrm_b_rim + nrm_h_rim[idx_bh], nrm_b_rim)
        cons_b /= np.maximum(np.linalg.norm(cons_b, axis=1, keepdims=True), 1e-12)

        def _blend_toward_rim(
            verts: np.ndarray, normals: np.ndarray, rim_pts: np.ndarray, rim_cons: np.ndarray, rad_dirs: np.ndarray
        ) -> np.ndarray:
            dy = np.abs(verts[:, 1] - y_seam)
            in_band = (
                (dy <= band)
                & (np.hypot(verts[:, 0] - cx, verts[:, 2] - cz) <= rad_limit)
                & (np.sum(normals * rad_dirs, axis=1) > 0.05)
                & (normals[:, 1] > -0.55)
            )
            if not np.any(in_band):
                return normals
            tree_r = cKDTree(rim_pts)
            _, nn_r = tree_r.query(verts[in_band])
            target_n = rim_cons[nn_r]

            # Keep blend strictly same-hemisphere
            same_hemi = np.sum(normals[in_band] * target_n, axis=1) > 0.0
            t = np.clip(dy[in_band] / max(band, 1e-6), 0.0, 1.0)
            alpha = np.where(same_hemi, 1.0 - (3.0 * t * t - 2.0 * t * t * t), 0.0)[:, None]
            blended = normals[in_band] * (1.0 - alpha) + target_n * alpha
            blended /= np.maximum(np.linalg.norm(blended, axis=1, keepdims=True), 1e-12)
            out_n = normals.copy()
            out_n[in_band] = blended
            return out_n

        n_head = _blend_toward_rim(head.vertices, n_head, pts_h_rim, cons_h, rad_h)
        n_body = _blend_toward_rim(body.vertices, n_body, pts_b_rim, cons_b, rad_b)

    head.vertex_normals = n_head
    body.vertex_normals = n_body
    after = _measure_seam_normal_angles(
        head.vertices, n_head, body.vertices, n_body, y_seam=y_seam
    )
    return {"before": before, "after": after, "normal_band_mm": round(band * 1000.0, 2)}


def _rasterize_cylindrical_delta_blend(
    submesh: AvatarSubmesh,
    tex_rgb: np.ndarray,
    ring_seam_delta_lab: np.ndarray,
    y_bot: float,
    y_top: float,
    y_seam: float,
    cx: float,
    cz: float,
    protect_uv_mask: np.ndarray | None,
    is_head: bool,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Apply smooth low-frequency LAB offset peaking at y_seam and vanishing at band outer boundary."""
    th, tw = tex_rgb.shape[:2]
    work_dim = min(max(th, tw), 2048)
    scale = float(work_dim) / float(max(th, tw))
    wh = max(64, int(round(th * scale)))
    ww = max(64, int(round(tw * scale)))

    v = submesh.vertices
    f = submesh.faces
    uv = submesh.uv
    u_arr = np.where((uv[:, 0] < 0.0) | (uv[:, 0] > 1.0), np.mod(uv[:, 0], 1.0), uv[:, 0])
    v_arr = np.where((uv[:, 1] < 0.0) | (uv[:, 1] > 1.0), np.mod(uv[:, 1], 1.0), uv[:, 1])

    y_lo_band = y_seam - 0.004 if is_head else y_bot
    y_hi_band = y_top if is_head else y_seam + 0.004
    tri_y = v[f, 1]
    tri_r = np.hypot(v[f, 0] - cx, v[f, 2] - cz).mean(axis=1)
    near_tris = np.abs(tri_y.mean(axis=1) - y_seam) < 0.02
    rad_est = float(np.median(tri_r[near_tris])) if np.any(near_tris) else 0.06
    cand_tris = np.where(
        (tri_y.max(axis=1) >= y_lo_band)
        & (tri_y.min(axis=1) <= y_hi_band)
        & (tri_r <= max(rad_est * 1.45, 0.085))
    )[0]

    if len(cand_tris) == 0:
        return tex_rgb.copy(), {"painted_texels": 0}

    px = u_arr * (ww - 1)
    py = (1.0 - v_arr) * (wh - 1)

    delta_lab_buf = np.zeros((wh, ww, 3), dtype=np.float64)
    weight_buf = np.zeros((wh, ww), dtype=np.float64)
    n_ang = len(ring_seam_delta_lab)

    for ti in cand_tris:
        i0, i1, i2 = int(f[ti, 0]), int(f[ti, 1]), int(f[ti, 2])
        x0, y0 = px[i0], py[i0]
        x1, y1 = px[i1], py[i1]
        x2, y2 = px[i2], py[i2]
        area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
        if abs(area) < 1e-4:
            continue
        ix0 = max(0, int(math.floor(min(x0, x1, x2))) - 1)
        ix1 = min(ww - 1, int(math.ceil(max(x0, x1, x2))) + 1)
        iy0 = max(0, int(math.floor(min(y0, y1, y2))) - 1)
        iy1 = min(wh - 1, int(math.ceil(max(y0, y1, y2))) + 1)
        if ix1 < ix0 or iy1 < iy0:
            continue
        gx, gy = np.meshgrid(np.arange(ix0, ix1 + 1), np.arange(iy0, iy1 + 1))
        gxf, gyf = gx.astype(np.float64) + 0.5, gy.astype(np.float64) + 0.5
        inv_a = 1.0 / area
        w0 = ((x1 - gxf) * (y2 - gyf) - (y1 - gyf) * (x2 - gxf)) * inv_a
        w1 = ((x2 - gxf) * (y0 - gyf) - (y2 - gyf) * (x0 - gxf)) * inv_a
        w2 = 1.0 - w0 - w1
        inside = (w0 >= -0.05) & (w1 >= -0.05) & (w2 >= -0.05)
        if not np.any(inside):
            continue
        yi_s, xi_s = np.where(inside)
        ww0, ww1, ww2 = w0[yi_s, xi_s], w1[yi_s, xi_s], w2[yi_s, xi_s]
        pos_s = ww0[:, None] * v[i0] + ww1[:, None] * v[i1] + ww2[:, None] * v[i2]

        theta_s = np.arctan2(pos_s[:, 2] - cz, pos_s[:, 0] - cx)
        ang_f = ((theta_s + math.pi) / (2.0 * math.pi)) * float(n_ang)
        idx0 = np.floor(ang_f).astype(int) % n_ang
        idx1 = (idx0 + 1) % n_ang
        frac = (ang_f - np.floor(ang_f))[:, None]
        d_col = (1.0 - frac) * ring_seam_delta_lab[idx0] + frac * ring_seam_delta_lab[idx1]

        if is_head:
            rel_d = np.clip((pos_s[:, 1] - y_seam) / max(y_top - y_seam, 1e-4), 0.0, 1.0)
        else:
            rel_d = np.clip((y_seam - pos_s[:, 1]) / max(y_seam - y_bot, 1e-4), 0.0, 1.0)
        w_seam = 1.0 - (3.0 * rel_d * rel_d - 2.0 * rel_d * rel_d * rel_d)

        py_s = iy0 + yi_s
        px_s = ix0 + xi_s
        cur_w = weight_buf[py_s, px_s]
        upd = w_seam >= cur_w
        if np.any(upd):
            weight_buf[py_s[upd], px_s[upd]] = w_seam[upd]
            delta_lab_buf[py_s[upd], px_s[upd]] = d_col[upd]

    weight_buf = gaussian_filter(weight_buf, sigma=1.6, mode="nearest")
    if (wh, ww) != (th, tw):
        w_img = Image.fromarray(np.rint(np.clip(weight_buf, 0.0, 1.0) * 255.0).astype(np.uint8), mode="L").resize(
            (tw, th), Image.Resampling.BILINEAR
        )
        weight_full = np.asarray(w_img, dtype=np.float64) / 255.0
        d_full = np.empty((th, tw, 3), dtype=np.float64)
        for ch in range(3):
            lo, hi = (-25.0, 25.0)
            norm_ch = np.clip((delta_lab_buf[:, :, ch] - lo) / (hi - lo), 0.0, 1.0)
            im_ch = Image.fromarray(np.rint(norm_ch * 255.0).astype(np.uint8), mode="L").resize(
                (tw, th), Image.Resampling.BILINEAR
            )
            d_full[:, :, ch] = (np.asarray(im_ch, dtype=np.float64) / 255.0) * (hi - lo) + lo
    else:
        weight_full = weight_buf
        d_full = delta_lab_buf

    orig_lab = srgb_to_lab(tex_rgb)
    # Gate strictly to skin-like texels so clothing collars or dark hair never get tinted
    skin_tex_gate = (
        np.clip((orig_lab[..., 0] - 28.0) / 14.0, 0.0, 1.0)
        * np.clip((orig_lab[..., 1] - 2.0) / 5.0, 0.0, 1.0)
        * np.clip((orig_lab[..., 2] - 1.5) / 5.0, 0.0, 1.0)
    )
    weight_full = weight_full * skin_tex_gate
    if protect_uv_mask is not None:
        weight_full = weight_full * (1.0 - np.clip(protect_uv_mask, 0.0, 1.0))

    # Apply weighted offset smoothly in CIELAB, keeping local high-frequency texture intact
    out_lab = orig_lab + d_full * weight_full[:, :, None]
    out_lab[..., 0] = np.clip(out_lab[..., 0], 0.0, 100.0)
    out_lab[..., 1] = np.clip(out_lab[..., 1], -90.0, 90.0)
    out_lab[..., 2] = np.clip(out_lab[..., 2], -90.0, 90.0)
    return lab_to_srgb(out_lab), {"painted_texels": int(np.sum(weight_full > 0.05))}


def _sample_angular_lab_ring(
    verts: np.ndarray,
    uv: np.ndarray,
    tex_rgb: np.ndarray,
    y_lo: float,
    y_hi: float,
    cx: float,
    cz: float,
    rad_limit: float,
    exclude_mask: np.ndarray | None = None,
    n_ang: int = 96,
) -> np.ndarray:
    """Sample periodic CIELAB color ring along [y_lo, y_hi], excluding dark shadow/hair/collar outliers."""
    cols = sample_uv_colors(uv, tex_rgb)
    lab = srgb_to_lab(cols)
    r = np.hypot(verts[:, 0] - cx, verts[:, 2] - cz)
    band = (verts[:, 1] >= y_lo) & (verts[:, 1] <= y_hi) & (r <= rad_limit)
    if exclude_mask is not None:
        band &= ~exclude_mask
    # Require true lit neck skin (excludes dark under-chin shadows L<36 and cool dark collar pixels)
    skin_lit = band & (lab[:, 0] >= 38.0) & (lab[:, 0] <= 84.0) & (lab[:, 1] > 3.5) & (lab[:, 2] > 3.0)
    skin_any = band & (lab[:, 0] >= 28.0) & (lab[:, 1] > 2.5) & (lab[:, 2] > 2.0)
    use = skin_lit if int(skin_lit.sum()) >= 16 else (skin_any if int(skin_any.sum()) >= 12 else band)
    if int(use.sum()) < 4:
        return np.tile(np.array([54.0, 11.0, 14.0], dtype=np.float64), (n_ang, 1))

    pts = verts[use]
    labs = lab[use]
    med_all = np.median(labs, axis=0)
    theta = np.arctan2(pts[:, 2] - cz, pts[:, 0] - cx)
    bins = np.floor(((theta + math.pi) / (2.0 * math.pi)) * n_ang).astype(int) % n_ang

    ring = np.empty((n_ang, 3), dtype=np.float64)
    has_val = np.zeros(n_ang, dtype=bool)
    for b in range(n_ang):
        m = bins == b
        if np.any(m):
            ring[b] = np.median(labs[m], axis=0)
            has_val[b] = True

    if not np.all(has_val):
        valid_idx = np.where(has_val)[0]
        if len(valid_idx) == 0:
            ring[:] = med_all
        else:
            ext_x = np.concatenate([valid_idx - n_ang, valid_idx, valid_idx + n_ang])
            ext_y = np.concatenate([ring[valid_idx], ring[valid_idx], ring[valid_idx]], axis=0)
            all_x = np.arange(n_ang)
            for c in range(3):
                ring[:, c] = np.interp(all_x, ext_x, ext_y[:, c])
    return _periodic_gaussian_smooth(ring, sigma=3.2)


def blend_neck_textures(
    assets: HeadBodyAssets,
    interface: InterfaceInfo,
    regions: SemanticRegions,
    config: HarmonizationConfig | None = None,
) -> dict[str, Any]:
    """Perform bidirectional 3D polar-angle x height LAB seam delta blending across independent UV maps."""
    _ = config or HarmonizationConfig()
    head, body = assets.head, assets.body
    y_seam = interface.y_seam
    cx, cz = interface.center_xz
    rad_limit = max(interface.radius_m * 1.45, 0.075)

    # Auto-bound lower and upper neck blending span from detected clothing collar & chin height
    cloth_b = body.vertices[
        regions.clothing_mask.vertex_mask
        & (body.vertices[:, 1] < y_seam)
        & (np.hypot(body.vertices[:, 0] - cx, body.vertices[:, 2] - cz) <= rad_limit * 1.35)
    ]
    y_collar_top = float(np.percentile(cloth_b[:, 1], 96)) if len(cloth_b) >= 12 else (y_seam - interface.texture_band_m)
    avail_down = max(y_seam - y_collar_top - 0.002, 0.012)
    band_down = min(interface.texture_band_m, avail_down)

    y_chin = float(regions.landmarks.get("y_chin_est", y_seam + 0.025))
    avail_up = max(y_chin - y_seam + 0.008, 0.014)
    band_up = min(interface.texture_band_m, avail_up)

    y_bot = y_seam - band_down
    y_top = y_seam + band_up

    # Measure immediate tight cross-seam rings before blending (adapted to mesh edge resolution)
    strip_h = max(0.006, 0.75 * interface.median_edge_m)
    h_seam_pre = _sample_angular_lab_ring(
        head.vertices, head.uv, head.albedo_rgb, y_seam, y_seam + strip_h, cx, cz, rad_limit, regions.hair_mask.vertex_mask
    )
    b_seam_pre = _sample_angular_lab_ring(
        body.vertices, body.uv, body.albedo_rgb, y_seam - strip_h, y_seam, cx, cz, rad_limit, regions.clothing_mask.vertex_mask
    )
    pre_de = float(np.median(ciede2000(h_seam_pre, b_seam_pre)))

    # Smooth consensus target along the seam ring & compute bidirectional zero-boundary offsets
    # Use clean midtone skin balance across both sides so seam step approaches 0
    mid_seam_lab = 0.5 * h_seam_pre + 0.5 * b_seam_pre
    mid_seam_lab = _periodic_gaussian_smooth(mid_seam_lab, sigma=3.5)
    delta_head_lab = np.clip(mid_seam_lab - h_seam_pre, [-10.0, -6.0, -6.0], [10.0, 6.0, 6.0])
    delta_body_lab = np.clip(mid_seam_lab - b_seam_pre, [-10.0, -6.0, -6.0], [10.0, 6.0, 6.0])

    head.albedo_rgb, h_stats = _rasterize_cylindrical_delta_blend(
        head,
        head.albedo_rgb,
        delta_head_lab,
        y_bot,
        y_top,
        y_seam,
        cx,
        cz,
        regions.hair_mask.uv_mask,
        is_head=True,
    )
    body.albedo_rgb, b_stats = _rasterize_cylindrical_delta_blend(
        body,
        body.albedo_rgb,
        delta_body_lab,
        y_bot,
        y_top,
        y_seam,
        cx,
        cz,
        regions.clothing_mask.uv_mask,
        is_head=False,
    )

    h_seam_post = _sample_angular_lab_ring(
        head.vertices, head.uv, head.albedo_rgb, y_seam, y_seam + strip_h, cx, cz, rad_limit, regions.hair_mask.vertex_mask
    )
    b_seam_post = _sample_angular_lab_ring(
        body.vertices, body.uv, body.albedo_rgb, y_seam - strip_h, y_seam, cx, cz, rad_limit, regions.clothing_mask.vertex_mask
    )
    post_de = float(np.median(ciede2000(h_seam_post, b_seam_post)))

    h_up_post = _sample_angular_lab_ring(
        head.vertices, head.uv, head.albedo_rgb, y_seam + 0.010, y_top, cx, cz, rad_limit, regions.hair_mask.vertex_mask
    )
    b_lo_post = _sample_angular_lab_ring(
        body.vertices, body.uv, body.albedo_rgb, y_bot, y_seam - 0.010, cx, cz, rad_limit, regions.clothing_mask.vertex_mask
    )
    span_de = float(np.median(ciede2000(h_up_post, b_lo_post)))

    return {
        "band_up_mm": round(band_up * 1000.0, 2),
        "band_down_mm": round(band_down * 1000.0, 2),
        "cross_seam_de2000_before": round(pre_de, 3),
        "cross_seam_de2000_after": round(post_de, 3),
        "upper_to_lower_neck_de2000": round(span_de, 3),
        "head_painted_texels": h_stats["painted_texels"],
        "body_painted_texels": b_stats["painted_texels"],
    }


def repair_head_body_seam(
    head_mesh: AvatarSubmesh | HeadBodyAssets,
    body_mesh: AvatarSubmesh | None = None,
    seam_metadata: dict[str, Any] | None = None,
    config: HarmonizationConfig | None = None,
    regions: SemanticRegions | None = None,
) -> dict[str, Any]:
    """Unified neck seam repair entry point combining interface detection, geometry, normals, and textures."""
    cfg = config or HarmonizationConfig()
    if isinstance(head_mesh, HeadBodyAssets):
        assets = head_mesh
    else:
        if body_mesh is None:
            raise ValueError("传入单子网格时必须同时传入 body_mesh")
        assets = HeadBodyAssets(head=head_mesh, body=body_mesh)

    if regions is None:
        from harmonization.semantics import detect_semantic_regions

        regions = detect_semantic_regions(assets, cfg)

    iface = detect_head_body_interface(assets, regions, cfg, seam_metadata=seam_metadata)
    geom_rep = repair_head_body_geometry(assets, iface, regions, cfg)
    norm_rep = recalculate_local_normals(assets, iface, cfg)
    tex_rep = blend_neck_textures(assets, iface, regions, cfg)
    return {
        "interface": {
            "y_seam": round(iface.y_seam, 4),
            "topology_type": iface.topology_type,
            "seam_gap_mm_median": iface.seam_gap_mm_median,
            "seam_gap_mm_p95": iface.seam_gap_mm_p95,
            "interface_vertices": iface.interface_vertex_count,
        },
        "geometry": geom_rep,
        "normals": norm_rep,
        "texture_blending": tex_rep,
    }
