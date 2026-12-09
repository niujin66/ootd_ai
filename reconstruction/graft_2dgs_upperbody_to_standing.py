# -*- coding: utf-8 -*-
"""Graft the real 2DGS upper-body scan head onto the standing person-001 baseline.

Replaces the synthetic AI head of `person-001.glb` (preserving the exact standing
body geometry, hands, legs, shoes, and 6-garment alignment frame) with the real
2DGS textured head+neck from `upperbody-textured.glb` (140k-face scan with full
hair crown, ears, 2048 albedo & tangent-space normal map).
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys

import numpy as np
import open3d as o3d
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree
import trimesh
from trimesh.visual.material import PBRMaterial

REPO_ROOT = Path(__file__).resolve().parent.parent
RECON_DIR = REPO_ROOT / "reconstruction"
SERVER_TOOLS_DIR = REPO_ROOT / "server" / "tools"
for _p in (str(RECON_DIR), str(SERVER_TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from export_glb_guard import find_extensions, read_glb, strip_file  # noqa: E402
from graft_v9_head_to_body import (  # noqa: E402
    _blur_2d,
    _clip_mesh_y_plane,
    _compute_smooth_normals,
    _dilate_mask,
    _extract_polar_ring_pts,
    _find_empty_uv_patch,
    _keep_largest_component,
    _rasterize_tri_mask,
    _resample_ring_by_angle,
    _stitch_polar_rings_same_center,
)
from import_fullbody_glb import recompress_glb_albedo_to_jpeg  # noqa: E402


def _sample_uv_colors(uv: np.ndarray, tex_rgb: np.ndarray) -> np.ndarray:
    """Sample float64 RGB values [0..255] at mesh UV coordinates."""
    th, tw = tex_rgb.shape[:2]
    tx = np.clip(np.rint(uv[:, 0] * (tw - 1)).astype(int), 0, tw - 1)
    ty = np.clip(np.rint((1.0 - uv[:, 1]) * (th - 1)).astype(int), 0, th - 1)
    return tex_rgb[ty, tx].astype(np.float64)


def _subtle_dehaze_head_albedo(albedo: np.ndarray) -> np.ndarray:
    """Gentle haze floor lift that keeps natural skin warmth and hair depth without highlights glare."""
    out = albedo.astype(np.float64, copy=True)
    # Remove subtle corridor fog floor (~14) with stronger roll-off on hair speculars
    out = np.maximum(out - 14.0, 0.0) * 1.15
    out = np.where(out > 205.0, 205.0 + (out - 205.0) * 0.45, out)
    lum = out.mean(axis=2, keepdims=True)
    out = lum + 1.10 * (out - lum)
    out *= np.array([1.02, 0.99, 0.985], dtype=np.float64)[None, None, :]
    return np.clip(out, 0.0, 255.0)


def _natural_tone_balance_head_albedo(
    albedo: np.ndarray,
    V_head: np.ndarray,
    uv_head: np.ndarray,
    y_head_bot: float,
) -> np.ndarray:
    """Gently lift dim indoor facial shadows toward natural standing daylight without washing out dark hair."""
    out = np.clip(albedo, 0.0, 255.0).astype(np.float64, copy=True)
    head_cols = _sample_uv_colors(uv_head, out)
    z_thresh = float(np.percentile(V_head[:, 2], 62))
    face_m = (
        (V_head[:, 1] >= y_head_bot + 0.035)
        & (V_head[:, 1] <= float(V_head[:, 1].max()) - 0.08)
        & (np.abs(V_head[:, 0]) < 0.065)
        & (V_head[:, 2] >= z_thresh)
        & (head_cols[:, 0] > head_cols[:, 2] + 8.0)
        & (head_cols.mean(axis=1) > 75.0)
        & (head_cols.mean(axis=1) < 225.0)
    )
    if int(face_m.sum()) < 20:
        return out
    med_lum = float(np.median(head_cols[face_m].mean(axis=1)))
    if med_lum >= 158.0:
        return out

    # Compute smooth midtone gamma with extra warmth boost on skin pixels while leaving dark hair rich black
    target_lum = 178.0
    gamma = float(np.clip(math.log(target_lum / 255.0) / math.log(max(med_lum, 30.0) / 255.0), 0.68, 0.95))
    norm = out / 255.0
    lifted = np.power(np.clip(norm, 1e-6, 1.0), gamma) * 255.0
    pix_lum = out.mean(axis=2, keepdims=True)
    # Apply stronger lift on warm skin hues (including under-chin shadow) and gently preserve pure black hair
    warm_chroma = np.clip(((out[:, :, 0] - out[:, :, 2]) - 4.0) / 14.0, 0.0, 1.0)[:, :, None]
    w_lum = np.clip((pix_lum - 36.0) / 38.0, 0.0, 1.0)
    w_mid = np.clip(w_lum * (0.10 + 0.90 * warm_chroma), 0.0, 1.0)
    balanced = out * (1.0 - w_mid) + lifted * w_mid
    # Soft highlight roll-off above 218 and subtle warm healthy skin balance on skin pixels
    balanced = np.where(balanced > 218.0, 218.0 + (balanced - 218.0) * 0.48, balanced)
    tint = np.array([1.032, 0.992, 0.972], dtype=np.float64)[None, None, :]
    balanced = balanced * (1.0 - warm_chroma * 0.7) + (balanced * tint) * (warm_chroma * 0.7)
    return np.clip(balanced, 0.0, 255.0)


def canonicalize_upperbody_scan(
    verts: np.ndarray,
    uv: np.ndarray,
    tex_rgb: np.ndarray,
    refined_poses_path: Path | None = None,
    anchors_json_path: Path | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Orient an arbitrary-frame 2DGS upperbody/head mesh to +Y up, +Z face-front, +X anat-left.

    When ``refined_poses_path`` (and optionally ``anchors_json_path`` with ``ref_stem``) is
    provided, uses true SfM/2DGS camera orientations instead of PCA so close-up head scans whose
    shoulder width exceeds height are never tilted sideways.
    Returns (V_canon, R_canon_3x3) where V_canon = verts @ R_canon_3x3.T.
    """
    v64 = np.asarray(verts, dtype=np.float64)

    if refined_poses_path is not None and refined_poses_path.is_file():
        refined = json.loads(refined_poses_path.read_text(encoding="utf-8"))
        ups = [-np.array(v["R_refined"], dtype=np.float64).T @ np.array([0.0, 1.0, 0.0]) for v in refined.values()]
        up_axis = np.mean(ups, axis=0)
        up_axis /= max(float(np.linalg.norm(up_axis)), 1e-12)

        ref_stem = None
        if anchors_json_path is not None and anchors_json_path.is_file():
            ref_stem = json.loads(anchors_json_path.read_text(encoding="utf-8")).get("ref_stem")
        if ref_stem and ref_stem in refined:
            R_ref = np.array(refined[ref_stem]["R_refined"], dtype=np.float64)
            t_ref = np.array(refined[ref_stem]["t_refined"], dtype=np.float64)
            cam_ref = -R_ref.T @ t_ref
            fwd_raw = cam_ref - v64.mean(axis=0)
        else:
            first_pose = next(iter(refined.values()))
            cam0 = -np.array(first_pose["R_refined"], dtype=np.float64).T @ np.array(first_pose["t_refined"], dtype=np.float64)
            fwd_raw = cam0 - v64.mean(axis=0)

        fwd_axis = fwd_raw - np.dot(fwd_raw, up_axis) * up_axis
        fwd_axis /= max(float(np.linalg.norm(fwd_axis)), 1e-12)
        lat_axis = np.cross(up_axis, fwd_axis)
        lat_axis /= max(float(np.linalg.norm(lat_axis)), 1e-12)
        if float(np.dot(np.cross(lat_axis, up_axis), fwd_axis)) < 0.0:
            lat_axis = -lat_axis
        R_canon = np.stack([lat_axis, up_axis, fwd_axis], axis=0)
        return v64 @ R_canon.T, R_canon

    vcol = _sample_uv_colors(uv, tex_rgb)

    centered = v64 - v64.mean(axis=0)
    _, eigvecs = np.linalg.eigh(np.cov(centered.T))
    # Largest eigenvector is trunk/head vertical axis; second is shoulder-to-shoulder lateral axis
    up_axis = eigvecs[:, 2].copy()
    up_axis /= np.linalg.norm(up_axis)

    # Determine which end of up_axis is the HEAD (+up) vs SHORTS/HEM (-up):
    # Hair+head end has smaller lateral spread than shoulders/shorts AND dark hair + facial skin.
    proj_u = v64 @ up_axis
    u_min, u_max = float(proj_u.min()), float(proj_u.max())
    u_span = max(u_max - u_min, 1e-6)
    hi_band = proj_u >= (u_max - 0.18 * u_span)
    lo_band = proj_u <= (u_min + 0.18 * u_span)

    def _band_spread(m: np.ndarray) -> float:
        pts = v64[m]
        if len(pts) < 10:
            return 1e9
        perp = pts - (pts @ up_axis)[:, None] * up_axis[None, :]
        return float(np.linalg.norm(perp - perp.mean(axis=0), axis=1).mean())

    def _band_hair_ratio(m: np.ndarray) -> float:
        if int(m.sum()) < 10:
            return 0.0
        cols = vcol[m]
        dark = (cols.mean(axis=1) < 115.0) & (np.ptp(cols, axis=1) < 28.0)
        return float(dark.mean())

    score_hi = _band_hair_ratio(hi_band) - 0.4 * _band_spread(hi_band)
    score_lo = _band_hair_ratio(lo_band) - 0.4 * _band_spread(lo_band)
    if score_lo > score_hi:
        up_axis = -up_axis

    lat_axis = eigvecs[:, 1].copy()
    lat_axis -= np.dot(lat_axis, up_axis) * up_axis
    lat_axis /= max(float(np.linalg.norm(lat_axis)), 1e-12)
    fwd_axis = np.cross(lat_axis, up_axis)
    fwd_axis /= max(float(np.linalg.norm(fwd_axis)), 1e-12)

    # Ensure +Z points toward the FACE (warm skin sits in front of hair/occiput)
    proj_y = v64 @ up_axis
    y_max = float(proj_y.max())
    y_min = float(proj_y.min())
    head_band = proj_y >= (y_max - 0.55 * (y_max - y_min))
    skin_mask = head_band & (vcol[:, 0] > vcol[:, 2] + 10.0) & (vcol[:, 0] > 90.0)
    hair_mask = head_band & (vcol.mean(axis=1) < 95.0)
    if int(skin_mask.sum()) > 20 and int(hair_mask.sum()) > 20:
        skin_fwd = float(np.median(v64[skin_mask] @ fwd_axis))
        hair_fwd = float(np.median(v64[hair_mask] @ fwd_axis))
        if skin_fwd < hair_fwd:
            fwd_axis = -fwd_axis
            lat_axis = np.cross(up_axis, fwd_axis)
            lat_axis /= max(float(np.linalg.norm(lat_axis)), 1e-12)

    # Guarantee right-handed frame (+X x +Y = +Z)
    if float(np.dot(np.cross(lat_axis, up_axis), fwd_axis)) < 0.0:
        lat_axis = -lat_axis

    R_canon = np.stack([lat_axis, up_axis, fwd_axis], axis=0)
    V_c = v64 @ R_canon.T
    return V_c, R_canon


def detect_collar_and_fit_to_person(
    V_scan: np.ndarray,
    uv_scan: np.ndarray,
    tex_scan: np.ndarray,
    V_person: np.ndarray,
    y_neck_cut_person: float = 1.415,
    y_head_bot_target: float = 1.428,
) -> tuple[np.ndarray, float, dict]:
    """Scale, rigidly align (via ICP + neck-ring match), and locate clean bare-neck cut on 2DGS scan."""
    vcol = _sample_uv_colors(uv_scan, tex_scan)
    y_crown_raw = float(V_scan[:, 1].max())
    # Estimate neck-to-crown height in raw scan units by scanning top-down until dark tee collar
    # In canonical orientation, head/neck is top ~25..30% of upperbody scan.
    span_raw = float(y_crown_raw - V_scan[:, 1].min())

    # Locate head-max -> narrow bare-neck waist -> shoulder/collar expansion top-down
    slice_step = span_raw / 90.0
    collar_y_raw = None
    best_neck_y = y_crown_raw - 0.35 * span_raw
    best_neck_w = 1e9
    head_max_w = 0.0
    in_neck_waist = False
    for k in range(6, 84):
        yy = y_crown_raw - k * slice_step
        m = (V_scan[:, 1] >= yy - slice_step * 0.65) & (V_scan[:, 1] <= yy + slice_step * 0.65)
        if int(m.sum()) < 30:
            continue
        pts = V_scan[m]
        cols = vcol[m]
        skin_f = float(((cols[:, 0] > cols[:, 2] + 9.0) & (cols[:, 0] > 88.0)).mean())
        dark_tee_f = float(((cols.mean(axis=1) < 62.0) & (cols[:, 2] >= cols[:, 0] - 2.0)).mean())
        neutral_light_f = float(
            ((cols.mean(axis=1) > 142.0) & (np.abs(cols[:, 0] - cols[:, 2]) < 20.0) & (cols[:, 0] <= cols[:, 2] + 9.0)).mean()
        )
        cloth_f = max(dark_tee_f, neutral_light_f)
        x_w = float(pts[:, 0].max() - pts[:, 0].min())

        # Track widest cranium/ear/hair band before narrowing into neck
        if not in_neck_waist and x_w > head_max_w:
            head_max_w = x_w
        if head_max_w > 1e-4 and x_w < 0.85 * head_max_w:
            in_neck_waist = True

        if in_neck_waist:
            if x_w < best_neck_w:
                best_neck_w = x_w
                best_neck_y = yy
            # Shoulder flare or solid cloth band below bare-neck waist marks the collar
            if x_w > 1.24 * best_neck_w or (cloth_f > 0.50 and skin_f < 0.25 and x_w > 1.08 * best_neck_w):
                collar_y_raw = yy
                break

    if collar_y_raw is None:
        collar_y_raw = best_neck_y - 0.015 * span_raw

    # Cut strictly above collar so zero sweater/shirt pixels leak onto the neck
    y_cut_raw = max(collar_y_raw + 0.014 * span_raw, best_neck_y - 0.008 * span_raw)
    head_height_raw = max(y_crown_raw - y_cut_raw, 1e-4)

    # Target head height on person-001 from y_head_bot_target (1.428) to crown (~1.685)
    person_crown_y = float(V_person[:, 1].max())
    person_head_span = (person_crown_y + 0.006) - y_head_bot_target
    scale = person_head_span / head_height_raw

    # Initial alignment: align neck ring center & crown height to person-001 head
    V_scaled = V_scan * scale
    y_cut_scaled = y_cut_raw * scale
    raw_head_pts = V_scaled[V_scaled[:, 1] >= y_cut_scaled]
    neck_band_s = V_scaled[(V_scaled[:, 1] >= y_cut_scaled) & (V_scaled[:, 1] <= y_cut_scaled + 0.03)]
    neck_cx_s = float(np.median(neck_band_s[:, 0])) if len(neck_band_s) else float(np.median(raw_head_pts[:, 0]))
    neck_cz_s = float(np.median(neck_band_s[:, 2])) if len(neck_band_s) else float(np.median(raw_head_pts[:, 2]))

    p_neck_band = V_person[(V_person[:, 1] >= y_neck_cut_person) & (V_person[:, 1] <= y_neck_cut_person + 0.03)]
    p_neck_cx = float(np.median(p_neck_band[:, 0]))
    p_neck_cz = float(np.median(p_neck_band[:, 2]))

    init_shift = np.array([
        p_neck_cx - neck_cx_s,
        y_head_bot_target - y_cut_scaled,
        p_neck_cz - neck_cz_s,
    ], dtype=np.float64)
    V_init = V_scaled + init_shift[None, :]

    # Refine head alignment (yaw/pitch/roll + translation) via Open3D ICP on head points
    src_mask = V_init[:, 1] >= y_head_bot_target
    tgt_mask = V_person[:, 1] >= (y_neck_cut_person + 0.015)
    pcd_src = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(V_init[src_mask]))
    pcd_tgt = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(V_person[tgt_mask]))
    pcd_tgt.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=0.03, max_nn=30))

    icp_res = o3d.pipelines.registration.registration_icp(
        pcd_src,
        pcd_tgt,
        max_correspondence_distance=0.045,
        init=np.eye(4),
        estimation_method=o3d.pipelines.registration.TransformationEstimationPointToPlane(),
        criteria=o3d.pipelines.registration.ICPConvergenceCriteria(max_iteration=45),
    )
    T = np.asarray(icp_res.transformation, dtype=np.float64)
    # Guard against wild rotation (> 18 deg) from partial mismatch
    R_icp = T[:3, :3]
    trace_cos = max(-1.0, min(1.0, (np.trace(R_icp) - 1.0) * 0.5))
    rot_deg = math.degrees(math.acos(trace_cos))
    if rot_deg <= 18.0 and icp_res.fitness >= 0.45:
        V_aligned = (V_init @ R_icp.T) + T[:3, 3][None, :]
    else:
        V_aligned = V_init
        rot_deg = 0.0

    # Lock final X/Y bottom seam accurately above front collar cut (ignore back-of-neck hair tips)
    collar_col_m = (
        ((vcol.mean(axis=1) < 62.0) & (vcol[:, 2] >= vcol[:, 0] - 2.0))
        | ((vcol.mean(axis=1) > 142.0) & (np.abs(vcol[:, 0] - vcol[:, 2]) < 20.0) & (vcol[:, 0] <= vcol[:, 2] + 9.0))
    )
    near_cut_collar = (
        (V_aligned[:, 1] < y_head_bot_target + 0.03)
        & (V_aligned[:, 1] > y_head_bot_target - 0.08)
        & (V_aligned[:, 2] >= -0.01)
        & collar_col_m
    )
    y_bot_aligned = float(
        max(
            y_head_bot_target + 0.0095,
            np.percentile(V_aligned[near_cut_collar, 1], 90) + 0.008 if np.any(near_cut_collar) else (y_head_bot_target + 0.0095),
        )
    )
    y_bot_aligned = float(np.clip(y_bot_aligned, y_neck_cut_person + 0.021, y_neck_cut_person + 0.026))

    meta = {
        "scale": round(scale, 5),
        "icp_fitness": round(float(icp_res.fitness), 4),
        "icp_rmse_m": round(float(icp_res.inlier_rmse), 5),
        "icp_rot_deg": round(float(rot_deg), 2),
        "y_head_bot_m": round(y_bot_aligned, 4),
    }
    return V_aligned, y_bot_aligned, meta


def _periodic_gaussian_smooth_rgb(seq: np.ndarray, sigma: float = 1.6) -> np.ndarray:
    """Apply periodic Gaussian smoothing along a closed angular ring of RGB samples."""
    n = len(seq)
    if n < 3 or sigma <= 0.0:
        return seq.copy()
    half = max(1, int(math.ceil(sigma * 3.0)))
    xs = np.arange(-half, half + 1, dtype=np.float64)
    k = np.exp(-0.5 * (xs / sigma) ** 2)
    k /= k.sum()
    padded = np.concatenate([seq[-half:], seq, seq[:half]], axis=0)
    out = np.empty_like(seq, dtype=np.float64)
    for c in range(seq.shape[1]):
        out[:, c] = np.convolve(padded[:, c], k, mode="valid")
    return out


def _sample_ring_tex_colors(
    ring_pts: np.ndarray,
    surf_pts: np.ndarray,
    surf_cols: np.ndarray,
    fallback_rgb: np.ndarray,
    k_nn: int = 10,
) -> np.ndarray:
    """Sample median RGB colors on a mesh rim near each polar ring point."""
    if len(surf_pts) == 0:
        return np.tile(fallback_rgb[None, :], (len(ring_pts), 1))
    k_use = min(k_nn, len(surf_pts))
    tree = cKDTree(surf_pts)
    _, idx = tree.query(ring_pts, k=k_use)
    if k_use == 1:
        return surf_cols[idx].copy()
    return np.median(surf_cols[idx], axis=1)


def _build_uv_textured_neck_bridge(
    V_body: np.ndarray,
    F_body: np.ndarray,
    uv_body: np.ndarray,
    body_tex_rgb: np.ndarray,
    V_head: np.ndarray,
    F_head: np.ndarray,
    skin_rgb: np.ndarray,
    y_body_top: float,
    y_head_bot: float,
    uv_head: np.ndarray | None = None,
    head_tex_rgb: np.ndarray | None = None,
    n_rings: int = 6,
    n_samples: int = 96,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Loft watertight neck bridge with 2D angular-height gradient UV patch and seam-safe UV wrap."""
    ring_b, cx_b, cz_b = _extract_polar_ring_pts(V_body, F_body, y_body_top)
    ring_h, cx_h, cz_h = _extract_polar_ring_pts(V_head, F_head, y_head_bot)

    b_res = _resample_ring_by_angle(ring_b, cx_b, cz_b, n_samples)
    h_res = _resample_ring_by_angle(ring_h, cx_h, cz_h, n_samples)

    theta_q = np.linspace(-math.pi, math.pi, n_samples, endpoint=False)
    fwd_w = np.clip(np.sin(theta_q), 0.0, 1.0) ** 1.5

    verts_add: list[np.ndarray] = [ring_b]
    b_base = len(V_body)
    cursor = b_base + len(ring_b)

    bridge_faces: list[list[int]] = []
    inter_bases: list[tuple[np.ndarray, int, float, float]] = []
    for k in range(1, n_rings):
        t = k / float(n_rings)
        s = t * t * (3.0 - 2.0 * t)
        pts_k = (1.0 - s) * b_res + s * h_res
        pts_k[:, 1] = (1.0 - t) * y_body_top + t * y_head_bot
        cx_k = float(pts_k[:, 0].mean())
        cz_k = float(pts_k[:, 2].mean())
        # Anatomical neck waist tapering (-3.5%) & gentle anterior throat hollowing (-2.5 mm) to eliminate cylinder look
        dx_k = pts_k[:, 0] - cx_k
        dz_k = pts_k[:, 2] - cz_k
        rad_k = np.hypot(dx_k, dz_k)
        waist_scale = 1.0 - 0.035 * math.sin(math.pi * t)
        throat_hollow = 0.0025 * math.sin(math.pi * (t ** 0.7)) * fwd_w
        rad_new = np.maximum(rad_k * waist_scale - throat_hollow, 0.015)
        r_fac = rad_new / np.maximum(rad_k, 1e-8)
        pts_k[:, 0] = cx_k + dx_k * r_fac
        pts_k[:, 2] = cz_k + dz_k * r_fac
        cx_k = float(pts_k[:, 0].mean())
        cz_k = float(pts_k[:, 2].mean())
        verts_add.append(pts_k)
        inter_bases.append((pts_k, cursor, cx_k, cz_k))
        cursor += n_samples

    first_pts, first_base, first_cx, first_cz = inter_bases[0]
    bridge_faces.extend(
        _stitch_polar_rings_same_center(ring_b, b_base, first_pts, first_base, cx_b, cz_b, first_cx, first_cz)
    )
    for k in range(len(inter_bases) - 1):
        _, a_base, _, _ = inter_bases[k]
        _, b_base_i, _, _ = inter_bases[k + 1]
        for m in range(n_samples):
            mn = (m + 1) % n_samples
            a0, a1 = a_base + m, a_base + mn
            b0, b1 = b_base_i + m, b_base_i + mn
            bridge_faces.append([a0, b0, a1])
            bridge_faces.append([a1, b0, b1])

    last_pts, last_base, last_cx, last_cz = inter_bases[-1]
    h_base = cursor
    verts_add.append(ring_h)
    bridge_faces.extend(
        _stitch_polar_rings_same_center(last_pts, last_base, ring_h, h_base, last_cx, last_cz, cx_h, cz_h)
    )

    V_merged = np.vstack([V_body] + verts_add)
    F_bridge = np.array(bridge_faces, dtype=np.int64)
    c_mid = np.array([0.5 * (cx_b + cx_h), 0.5 * (y_body_top + y_head_bot), 0.5 * (cz_b + cz_h)])
    p0, p1, p2 = V_merged[F_bridge[:, 0]], V_merged[F_bridge[:, 1]], V_merged[F_bridge[:, 2]]
    fn_b = np.cross(p1 - p0, p2 - p0)
    rad_b = (p0 + p1 + p2) / 3.0 - c_mid[None, :]
    rad_b[:, 1] = 0.0
    inv_b = np.sum(fn_b * rad_b, axis=1) < 0.0
    if np.any(inv_b):
        F_bridge[inv_b] = F_bridge[inv_b][:, [0, 2, 1]]

    # Sample actual directional RGB rings along body bottom cut and head top cut
    body_cols = _sample_uv_colors(uv_body, body_tex_rgb)
    body_rim_m = V_body[:, 1] >= (y_body_top - 0.015)
    c_bot_raw = _sample_ring_tex_colors(b_res, V_body[body_rim_m], body_cols[body_rim_m], skin_rgb, k_nn=10)
    c_bot = _periodic_gaussian_smooth_rgb(c_bot_raw, sigma=1.8)

    if uv_head is not None and head_tex_rgb is not None:
        head_cols = _sample_uv_colors(uv_head, head_tex_rgb)
        head_rim_m = V_head[:, 1] <= (y_head_bot + 0.016)
        skin_rim_m = head_rim_m & (head_cols[:, 0] > head_cols[:, 2] + 6.0) & (head_cols.mean(axis=1) > 78.0)
        c_top_all = _sample_ring_tex_colors(h_res, V_head[head_rim_m], head_cols[head_rim_m], skin_rgb, k_nn=10)
        if int(skin_rim_m.sum()) >= 15:
            c_top_skin = _sample_ring_tex_colors(h_res, V_head[skin_rim_m], head_cols[skin_rim_m], skin_rgb, k_nn=10)
            front_side = h_res[:, 2] > -0.025
            c_top_raw = np.where(front_side[:, None], c_top_skin, c_top_all)
        else:
            c_top_raw = c_top_all
        # Smooth strongly across back hairline transition so dark nape hair blends cleanly without jagged edges
        c_top = _periodic_gaussian_smooth_rgb(c_top_raw, sigma=2.2)
    else:
        c_top = np.tile(skin_rgb[None, :], (n_samples, 1))

    # Paint a 2D (theta x height) smooth gradient patch in an unused UV gutter of body_tex_rgb
    th, tw = body_tex_rgb.shape[:2]
    tex_out = body_tex_rgb.copy()
    empty_loc = None
    patch_px = 64
    for cand_px in (128, 96, 64):
        loc = _find_empty_uv_patch(uv_body, F_body, th, tw, patch_px=cand_px)
        if loc is not None:
            empty_loc = loc
            patch_px = cand_px
            break

    n_added = len(V_merged) - len(V_body)
    if empty_loc is not None:
        py0, px0 = empty_loc
        pad_y = 4
        # Reserve wrap margin left & right so seam-crossing triangles extending slightly beyond u_norm=1 stay clean
        wrap_px = max(8, patch_px // 10)
        h_eff = patch_px - 2 * pad_y
        w_eff = patch_px - 2 * wrap_px
        u_cols = (np.arange(patch_px, dtype=np.float64) - wrap_px) / float(w_eff)  # wraps 0..1 across [wrap_px, patch_px-wrap_px]
        ang_grid = u_cols * float(n_samples)
        c_bot_grid = np.empty((patch_px, 3), dtype=np.float64)
        c_top_grid = np.empty((patch_px, 3), dtype=np.float64)
        idx_ext = np.concatenate([np.arange(n_samples) - n_samples, np.arange(n_samples), np.arange(n_samples) + n_samples])
        c_bot_ext = np.concatenate([c_bot, c_bot, c_bot], axis=0)
        c_top_ext = np.concatenate([c_top, c_top, c_top], axis=0)
        for ch in range(3):
            c_bot_grid[:, ch] = np.interp(ang_grid, idx_ext, c_bot_ext[:, ch])
            c_top_grid[:, ch] = np.interp(ang_grid, idx_ext, c_top_ext[:, ch])

        t_rows = np.clip(1.0 - (np.arange(patch_px, dtype=np.float64) - pad_y) / max(float(h_eff - 1), 1.0), 0.0, 1.0)
        s_rows = t_rows * t_rows * (3.0 - 2.0 * t_rows)
        tile = (1.0 - s_rows[:, None, None]) * c_bot_grid[None, :, :] + s_rows[:, None, None] * c_top_grid[None, :, :]
        rng = np.random.default_rng(42)
        tile = np.clip(tile + rng.normal(0.0, 1.2, size=(patch_px, patch_px, 3)), 0.0, 255.0)
        tex_out[py0:py0 + patch_px, px0:px0 + patch_px] = tile

        # Assign normalized angular coordinate u_norm in [0, 1) and height fraction t in [0, 1] per bridge vertex
        y_span = max(y_head_bot - y_body_top, 1e-6)
        v_bridge = V_merged[b_base:]
        t_v = np.clip((v_bridge[:, 1] - y_body_top) / y_span, 0.0, 1.0)
        cx_v = (1.0 - t_v) * cx_b + t_v * cx_h
        cz_v = (1.0 - t_v) * cz_b + t_v * cz_h
        theta_v = np.arctan2(v_bridge[:, 2] - cz_v, v_bridge[:, 0] - cx_v)
        u_norm = (theta_v + math.pi) / (2.0 * math.pi)

        # Split seam-crossing triangles at theta=+-pi so no triangle wraps backward across the UV chart
        extra_pts: list[np.ndarray] = []
        extra_u: list[float] = []
        extra_t: list[float] = []
        seam_cache: dict[int, int] = {}
        f_list = F_bridge.tolist()
        for fi, tri in enumerate(f_list):
            lu = [int(idx - b_base) for idx in tri]
            un = [float(u_norm[li]) for li in lu]
            if max(un) - min(un) > 0.5:
                for corner in range(3):
                    if un[corner] < 0.5:
                        orig_vi = int(tri[corner])
                        dup_vi = seam_cache.get(orig_vi)
                        if dup_vi is None:
                            dup_vi = len(V_merged) + len(extra_pts)
                            seam_cache[orig_vi] = dup_vi
                            extra_pts.append(V_merged[orig_vi].copy())
                            extra_u.append(float(u_norm[lu[corner]]) + 1.0)
                            extra_t.append(float(t_v[lu[corner]]))
                        f_list[fi][corner] = dup_vi
        F_bridge = np.array(f_list, dtype=np.int64)
        if extra_pts:
            V_merged = np.vstack([V_merged, np.array(extra_pts, dtype=np.float64)])
            u_norm = np.concatenate([u_norm, np.array(extra_u, dtype=np.float64)])
            t_v = np.concatenate([t_v, np.array(extra_t, dtype=np.float64)])

        uv_added = np.column_stack([
            (px0 + wrap_px + u_norm * w_eff) / float(tw),
            1.0 - (py0 + pad_y + (1.0 - t_v) * float(h_eff - 1)) / float(th),
        ])
    else:
        near_ring = V_body[:, 1] >= (y_body_top - 0.015)
        uv_center = np.median(uv_body[near_ring], axis=0) if np.any(near_ring) else np.array([0.5, 0.5])
        uv_added = np.tile(uv_center[None, :], (n_added, 1))

    F_merged = np.vstack([F_body, F_bridge])
    uv_merged = np.vstack([uv_body, uv_added])
    return V_merged, F_merged, uv_merged, tex_out


def _harmonize_body_skin_tone(
    V_body: np.ndarray,
    F_body: np.ndarray,
    uv_body: np.ndarray,
    body_tex: np.ndarray,
    target_skin_rgb: np.ndarray,
    y_body_top: float,
    neck_skin_rgb: np.ndarray | None = None,
) -> np.ndarray:
    """Nudge exposed skin (upper neck rim + forearms/hands) gently toward the 2DGS skin tone."""
    out = body_tex.copy()
    th, tw = out.shape[:2]
    tri_v = V_body[F_body]
    tri_y = tri_v[:, :, 1].mean(axis=1)
    tri_x = np.abs(tri_v[:, :, 0]).mean(axis=1)
    uv_pts = uv_body[F_body].mean(axis=1)
    tx = np.clip(np.rint(uv_pts[:, 0] * (tw - 1)).astype(int), 0, tw - 1)
    ty = np.clip(np.rint((1.0 - uv_pts[:, 1]) * (th - 1)).astype(int), 0, th - 1)
    tri_col = out[ty, tx]

    is_skin_col = (tri_col[:, 0] > tri_col[:, 2] + 10.0) & (tri_col.mean(axis=1) > 75.0)
    is_neck_rim = (tri_y >= y_body_top - 0.055) & (tri_x < 0.14) & is_skin_col
    is_arm = (tri_y >= 0.70) & (tri_y <= 1.22) & (tri_x > 0.19) & is_skin_col

    neck_target = neck_skin_rgb if neck_skin_rgb is not None else target_skin_rgb
    for mask_sel, strength, tgt, lo_r, hi_r in (
        (is_neck_rim, 0.96, neck_target, 0.68, 1.42),
        (is_arm, 0.55, target_skin_rgb, 0.84, 1.38),
    ):
        if not np.any(mask_sel):
            continue
        cur_med = np.median(tri_col[mask_sel], axis=0)
        ratio = np.clip(tgt / np.maximum(cur_med, 24.0), lo_r, hi_r)
        rm = _rasterize_tri_mask(uv_body, F_body, mask_sel, th, tw)
        alpha = np.clip(_blur_2d(_dilate_mask(rm, 4).astype(np.float64), iters=4), 0.0, 1.0) * strength
        shifted = np.clip(out * ratio[None, None, :], 0.0, 255.0)
        out = np.clip(out * (1.0 - alpha[:, :, None]) + shifted * alpha[:, :, None], 0.0, 255.0)
    return out


def _render_preview_views(
    meshes: list[trimesh.Trimesh],
    out_png: Path,
    title: str,
) -> None:
    """Render 6 clean inspection views (Front, 3/4, Side, Back, Face Closeup, Crown)."""
    from build_fullbody_layered_avatar import render_ortho_smooth  # local import

    up = np.array([0.0, 1.0, 0.0])
    body_tgt = np.array([0.0, 0.86, 0.0])
    face_tgt = np.array([0.0, 1.50, 0.0])
    views = [
        ("1. Front (+Z)", body_tgt + np.array([0.0, 0.04, 2.6]), body_tgt, 0.92),
        ("2. 3/4 Portrait", body_tgt + np.array([-1.35, 0.14, 2.2]), body_tgt, 0.92),
        ("3. Profile (+X)", body_tgt + np.array([2.6, 0.08, 0.0]), body_tgt, 0.92),
        ("4. Back (-Z)", body_tgt + np.array([0.0, 0.08, -2.6]), body_tgt, 0.92),
        ("5. Face + Neck Seam", face_tgt + np.array([0.0, 0.02, 1.6]), face_tgt, 0.25),
        ("6. Face 3/4 Closeup", face_tgt + np.array([0.75, 0.06, 1.4]), face_tgt, 0.25),
    ]
    cw, ch = 400, 560
    canvas = Image.new("RGB", (cw * 3, ch * 2 + 44), (242, 244, 248))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, cw * 3, 44], fill=(24, 29, 38))
    draw.text((16, 13), title, fill=(245, 248, 255))

    for idx, (label, cpos, tgt, half_ext) in enumerate(views):
        img = render_ortho_smooth(
            meshes,
            cpos,
            tgt,
            up,
            half_ext,
            cw,
            ch - 28,
            (242, 244, 248),
        )
        r, c = divmod(idx, 3)
        ox, oy = c * cw, 44 + r * ch
        draw.rectangle([ox, oy, ox + cw, oy + 28], fill=(32, 38, 50))
        draw.text((ox + 12, oy + 7), label, fill=(225, 234, 248))
        canvas.paste(img, (ox, oy + 28))

    out_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(str(out_png), quality=92)


def _compute_welded_smooth_normals(V: np.ndarray, F: np.ndarray) -> np.ndarray:
    """Compute smooth vertex normals aggregated by quantized 3D position so UV-split rings have zero shading creases."""
    if len(V) == 0 or len(F) == 0:
        return np.zeros_like(V, dtype=np.float64)
    p0 = V[F[:, 0]]
    p1 = V[F[:, 1]]
    p2 = V[F[:, 2]]
    fn = np.cross(p1 - p0, p2 - p0)
    quant = np.rint(V * 1e5).astype(np.int64)
    _, inv = np.unique(quant, axis=0, return_inverse=True)
    n_groups = int(inv.max()) + 1
    acc = np.zeros((n_groups, 3), dtype=np.float64)
    for c in range(3):
        np.add.at(acc, inv[F[:, c]], fn)
    acc /= np.maximum(np.linalg.norm(acc, axis=1, keepdims=True), 1e-12)
    return acc[inv]


def _smooth_crown_spikes(V: np.ndarray, F: np.ndarray, crown_band_m: float = 0.022, iters: int = 3) -> np.ndarray:
    """Gently smooth tiny spiky wisps within the top crown band on welded positions so UV seams never tear."""
    out = V.copy()
    y_top = float(out[:, 1].max())
    top_mask = out[:, 1] > (y_top - crown_band_m)
    if not np.any(top_mask):
        return out
    # Weld coincident UV-split vertices so smoothing moves seam pairs identically without tearing holes
    quant = np.rint(out * 1e5).astype(np.int64)
    _, inv = np.unique(quant, axis=0, return_inverse=True)
    n_g = int(inv.max()) + 1
    pos_g = np.zeros((n_g, 3), dtype=np.float64)
    cnt_g = np.zeros(n_g, dtype=np.float64)
    np.add.at(pos_g, inv, out)
    np.add.at(cnt_g, inv, 1.0)
    pos_g /= np.maximum(cnt_g[:, None], 1.0)

    F_w = inv[F]
    raw_edges = np.vstack([F_w[:, [0, 1]], F_w[:, [1, 2]], F_w[:, [2, 0]], F_w[:, [1, 0]], F_w[:, [2, 1]], F_w[:, [0, 2]]])
    edges = np.unique(raw_edges[raw_edges[:, 0] != raw_edges[:, 1]], axis=0)
    adj_sum = np.zeros_like(pos_g)
    adj_cnt = np.zeros(n_g, dtype=np.float64)
    for _ in range(iters):
        adj_sum.fill(0.0)
        adj_cnt.fill(0.0)
        np.add.at(adj_sum, edges[:, 0], pos_g[edges[:, 1]])
        np.add.at(adj_cnt, edges[:, 0], 1.0)
        avg = adj_sum / np.maximum(adj_cnt[:, None], 1.0)
        blend = np.clip((pos_g[:, 1] - (y_top - crown_band_m)) / max(crown_band_m, 1e-4), 0.0, 1.0)[:, None] * 0.55
        pos_g = pos_g * (1.0 - blend) + avg * blend
    return pos_g[inv]


def graft_upperbody_scan_to_standing(
    upperbody_glb: Path,
    standing_person_glb: Path,
    output_glb: Path,
    preview_png: Path | None = None,
    y_body_top: float = 1.415,
    y_head_bot_target: float = 1.428,
    apply_dehaze: bool = True,
    refined_poses_path: Path | None = None,
    anchors_json_path: Path | None = None,
    max_normal_size: int = 2048,
    harmonize: bool = False,
    harmonize_config: dict | None = None,
) -> dict:
    """Execute end-to-end 2DGS real head-to-body graft and export clean Filament-safe GLB."""
    scan_tm = trimesh.load(str(upperbody_glb), force="mesh", process=False)
    body_tm = trimesh.load(str(standing_person_glb), force="mesh", process=False)

    V_scan_raw = np.asarray(scan_tm.vertices, dtype=np.float64)
    F_scan_raw = np.asarray(scan_tm.faces, dtype=np.int64)
    uv_scan_raw = np.asarray(scan_tm.visual.uv, dtype=np.float64)
    mat_scan = scan_tm.visual.material
    tex_scan_raw = np.asarray(mat_scan.baseColorTexture.convert("RGB"), dtype=np.float64)
    norm_scan_img = mat_scan.normalTexture.convert("RGB") if getattr(mat_scan, "normalTexture", None) is not None else None
    if norm_scan_img is not None and max_normal_size > 0 and max(norm_scan_img.size) > max_normal_size:
        norm_scan_img = norm_scan_img.resize((max_normal_size, max_normal_size), Image.Resampling.LANCZOS)

    tex_scan_clean = _subtle_dehaze_head_albedo(tex_scan_raw) if apply_dehaze else np.clip(tex_scan_raw, 0.0, 255.0)

    V_person = np.asarray(body_tm.vertices, dtype=np.float64)
    F_person = np.asarray(body_tm.faces, dtype=np.int64)
    uv_person = np.asarray(body_tm.visual.uv, dtype=np.float64)
    mat_body = body_tm.visual.material
    tex_body_raw = np.asarray(mat_body.baseColorTexture.convert("RGB"), dtype=np.float64)
    norm_body_img = mat_body.normalTexture.convert("RGB") if getattr(mat_body, "normalTexture", None) is not None else None

    # 1) Canonicalize & ICP-align 2DGS scan head onto person-001 standing head
    V_scan_canon, _ = canonicalize_upperbody_scan(
        V_scan_raw,
        uv_scan_raw,
        tex_scan_clean,
        refined_poses_path=refined_poses_path,
        anchors_json_path=anchors_json_path,
    )
    V_scan_aligned, y_head_bot, align_meta = detect_collar_and_fit_to_person(
        V_scan_canon,
        uv_scan_raw,
        tex_scan_clean,
        V_person,
        y_neck_cut_person=y_body_top,
        y_head_bot_target=y_head_bot_target,
    )

    # 2) Clip head+bare-neck cleanly above collar, keep main head component, and smooth top hair wisps
    V_head, F_head, uv_head, _ = _clip_mesh_y_plane(
        V_scan_aligned, F_scan_raw, uv_scan_raw, y_head_bot, keep_above=True,
    )
    V_head, F_head, uv_head, _ = _keep_largest_component(V_head, F_head, uv_head)
    V_head = _smooth_crown_spikes(V_head, F_head, crown_band_m=0.022, iters=3)

    if not apply_dehaze:
        tex_scan_clean = _natural_tone_balance_head_albedo(tex_scan_clean, V_head, uv_head, y_head_bot)

    # Sample lit facial cheek skin from the cropped 2DGS head
    head_cols = _sample_uv_colors(uv_head, tex_scan_clean)
    z_thresh = float(np.percentile(V_head[:, 2], 65))
    cheek_m = (
        (V_head[:, 1] >= y_head_bot + 0.04)
        & (V_head[:, 1] <= float(V_head[:, 1].max()) - 0.08)
        & (np.abs(V_head[:, 0]) < 0.065)
        & (V_head[:, 2] >= z_thresh)
        & (head_cols[:, 0] > head_cols[:, 2] + 10.0)
        & (head_cols.mean(axis=1) > 105.0)
        & (head_cols.mean(axis=1) < 235.0)
    )
    if int(cheek_m.sum()) > 20:
        cols_c = head_cols[cheek_m]
        lum_c = cols_c.mean(axis=1)
        band_c = (lum_c >= np.percentile(lum_c, 45)) & (lum_c <= np.percentile(lum_c, 85))
        sampled_skin = np.median(cols_c[band_c if np.any(band_c) else slice(None)], axis=0)
    else:
        sampled_skin = np.array([186.0, 152.0, 130.0], dtype=np.float64)

    # Gently soften overhead ceiling specular glare on the top hair crown while preserving natural sheen
    head_crown_y = float(V_head[:, 1].max())
    hair_dark = head_cols[(V_head[:, 1] > head_crown_y - 0.09) & (head_cols.mean(axis=1) > 10.0) & (head_cols.mean(axis=1) < 82.0)]
    hair_tone = np.median(hair_dark, axis=0) if len(hair_dark) > 20 else np.array([38.0, 36.0, 40.0])
    glare_tris = (
        (V_head[F_head, 1].mean(axis=1) > head_crown_y - 0.055)
        & (head_cols[F_head].mean(axis=(1, 2)) > 96.0)
        & (np.ptp(head_cols[F_head].mean(axis=1), axis=1) < 28.0)
    )
    if np.any(glare_tris):
        gl_mask = _rasterize_tri_mask(uv_head, F_head, glare_tris, tex_scan_clean.shape[0], tex_scan_clean.shape[1])
        gl_a = np.clip(_blur_2d(_dilate_mask(gl_mask, 2).astype(np.float64), iters=2), 0.0, 1.0) * 0.42
        tex_scan_clean = np.clip(
            tex_scan_clean * (1.0 - gl_a[:, :, None]) + hair_tone[None, None, :] * gl_a[:, :, None],
            0.0,
            255.0,
        )

    # Preserve 4K head's genuine lower-neck skin shading and match standing body neck tone to it
    head_neck_front_m = (
        (V_head[:, 1] >= y_head_bot)
        & (V_head[:, 1] <= y_head_bot + 0.025)
        & (V_head[:, 2] > 0.0)
        & (np.abs(V_head[:, 0]) < 0.055)
        & (head_cols[:, 0] > head_cols[:, 2] + 8.0)
    )
    head_neck_front_skin = (
        np.median(head_cols[head_neck_front_m], axis=0)
        if int(head_neck_front_m.sum()) > 12
        else sampled_skin
    )
    body_neck_target = head_neck_front_skin * 0.55 + sampled_skin * 0.45

    # 3) Clip body below y_body_top, harmonize exposed skin, and build seamless 2D-gradient neck bridge
    V_body, F_body, uv_body, _ = _clip_mesh_y_plane(V_person, F_person, uv_person, y_body_top, keep_above=False)
    V_body, F_body, uv_body, _ = _keep_largest_component(V_body, F_body, uv_body)
    tex_body_harm = _harmonize_body_skin_tone(
        V_body,
        F_body,
        uv_body,
        tex_body_raw,
        sampled_skin,
        y_body_top,
        neck_skin_rgb=body_neck_target,
    )
    V_body_br, F_body_br, uv_body_br, tex_body_final = _build_uv_textured_neck_bridge(
        V_body,
        F_body,
        uv_body,
        tex_body_harm,
        V_head,
        F_head,
        skin_rgb=body_neck_target,
        y_body_top=y_body_top,
        y_head_bot=y_head_bot,
        uv_head=uv_head,
        head_tex_rgb=tex_scan_clean,
    )

    # 4) Compute welded smooth vertex normals and match cross-seam ring normals between body+bridge & head
    n_body = _compute_welded_smooth_normals(V_body_br, F_body_br)
    n_head = _compute_welded_smooth_normals(V_head, F_head)
    b_seam = np.abs(V_body_br[:, 1] - y_head_bot) < 2.5e-3
    h_seam = np.abs(V_head[:, 1] - y_head_bot) < 2.5e-3
    if np.any(b_seam) and np.any(h_seam):
        tree_b = cKDTree(V_body_br[b_seam])
        _, nn_b = tree_b.query(V_head[h_seam])
        avg_h = n_head[h_seam] + n_body[b_seam][nn_b]
        avg_h /= np.maximum(np.linalg.norm(avg_h, axis=1, keepdims=True), 1e-12)
        n_head[h_seam] = avg_h
        tree_h = cKDTree(V_head[h_seam])
        _, nn_h = tree_h.query(V_body_br[b_seam])
        n_body[b_seam] = avg_h[nn_h]

    body_mat_out = PBRMaterial(
        name="person_standing_body_mat",
        baseColorTexture=Image.fromarray(np.clip(tex_body_final, 0, 255).astype(np.uint8), mode="RGB"),
        normalTexture=norm_body_img,
        baseColorFactor=[1.0, 1.0, 1.0, 1.0],
        metallicFactor=0.0,
        roughnessFactor=0.84,
        doubleSided=True,
    )
    head_mat_out = PBRMaterial(
        name="person_2dgs_head_mat",
        baseColorTexture=Image.fromarray(np.clip(tex_scan_clean, 0, 255).astype(np.uint8), mode="RGB"),
        normalTexture=norm_scan_img,
        baseColorFactor=[1.0, 1.0, 1.0, 1.0],
        metallicFactor=0.0,
        roughnessFactor=0.76,
        doubleSided=True,
    )

    body_mesh_out = trimesh.Trimesh(
        vertices=V_body_br.astype(np.float32),
        faces=F_body_br.astype(np.int32),
        vertex_normals=n_body.astype(np.float32),
        visual=trimesh.visual.TextureVisuals(uv=uv_body_br.astype(np.float32), material=body_mat_out),
        process=False,
    )
    head_mesh_out = trimesh.Trimesh(
        vertices=V_head.astype(np.float32),
        faces=F_head.astype(np.int32),
        vertex_normals=n_head.astype(np.float32),
        visual=trimesh.visual.TextureVisuals(uv=uv_head.astype(np.float32), material=head_mat_out),
        process=False,
    )

    output_glb.parent.mkdir(parents=True, exist_ok=True)
    scene_out = trimesh.Scene()
    scene_out.add_geometry(body_mesh_out, node_name="body_mesh", geom_name="body_mesh")
    scene_out.add_geometry(head_mesh_out, node_name="head_2dgs_mesh", geom_name="head_2dgs_mesh")

    raw_path = output_glb.parent / f"_raw_{output_glb.name}"
    scene_out.export(str(raw_path))
    strip_file(str(raw_path), str(output_glb))
    raw_path.unlink(missing_ok=True)
    if find_extensions(read_glb(str(output_glb))[2]):
        raise RuntimeError(f"{output_glb.name} 仍含禁用 KHR 扩展")
    recompress_glb_albedo_to_jpeg(output_glb, quality=92)

    harmonize_summary = None
    if harmonize:
        from harmonization.config import HarmonizationConfig
        from head_body_harmonization import run_harmonization_pipeline

        h_cfg = HarmonizationConfig.from_dict(harmonize_config)
        h_rep = run_harmonization_pipeline(output_glb, output_glb, config=h_cfg)
        harmonize_summary = h_rep.get("qa")

    if preview_png is not None:
        _render_preview_views(
            [body_mesh_out, head_mesh_out],
            preview_png,
            f"2DGS Real Head Grafted Standing Avatar (head {len(F_head):,} tris + body {len(F_body_br):,} tris)",
        )

    return {
        **align_meta,
        "y_body_top_m": round(y_body_top, 4),
        "head_crown_y_m": round(float(V_head[:, 1].max()), 4),
        "head_vertices": int(len(V_head)),
        "head_faces": int(len(F_head)),
        "body_vertices": int(len(V_body_br)),
        "body_faces": int(len(F_body_br)),
        "sampled_skin_rgb": [round(float(x), 1) for x in sampled_skin],
        "glb_size_mb": round(output_glb.stat().st_size / (1024 * 1024), 3),
        "harmonization_qa": harmonize_summary,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Graft 2DGS upperbody head onto standing person-001.glb")
    parser.add_argument(
        "--upperbody-glb",
        type=Path,
        default=Path(r"D:\软创文件\ootd_gsscan\outputs\capture-me-upperbody-v9\final\upperbody-textured.glb"),
    )
    parser.add_argument(
        "--standing-glb",
        type=Path,
        default=REPO_ROOT / "outputs" / "fullbody-real-03-fixed" / "person-001.glb",
    )
    parser.add_argument(
        "--output-glb",
        type=Path,
        default=REPO_ROOT / "outputs" / "fullbody-2dgs-v4" / "person-001.glb",
    )
    parser.add_argument(
        "--preview-png",
        type=Path,
        default=REPO_ROOT / "outputs" / "fullbody-2dgs-v4" / "renders" / "person_2dgs_6views.png",
    )
    parser.add_argument(
        "--no-dehaze",
        action="store_true",
        help="Skip corridor haze floor subtraction when input 2DGS scan is already cleanly lit",
    )
    parser.add_argument(
        "--refined-poses",
        type=Path,
        default=None,
        help="Optional 2dgs_out/refined_poses.json for exact camera-up orientation",
    )
    parser.add_argument(
        "--anchors-json",
        type=Path,
        default=None,
        help="Optional priors/auto_anchors.json containing ref_stem for exact +Z frontal lock",
    )
    parser.add_argument(
        "--max-normal-size",
        type=int,
        default=2048,
        help="Downscale tangent normal map if larger (keeps 4096 albedo sharp while bounding GLB size)",
    )
    parser.add_argument(
        "--harmonize",
        action="store_true",
        help="Run generalized head-body harmonization & seamless fusion after grafting",
    )
    args = parser.parse_args()

    meta = graft_upperbody_scan_to_standing(
        upperbody_glb=args.upperbody_glb,
        standing_person_glb=args.standing_glb,
        output_glb=args.output_glb,
        preview_png=args.preview_png,
        apply_dehaze=not args.no_dehaze,
        refined_poses_path=args.refined_poses,
        anchors_json_path=args.anchors_json,
        max_normal_size=args.max_normal_size,
        harmonize=args.harmonize,
    )
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
