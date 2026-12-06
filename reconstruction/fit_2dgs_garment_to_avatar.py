# -*- coding: utf-8 -*-
"""Fit reconstructed 2DGS garments onto the standing avatar without clipping.

Supports:
1. Canonicalizing arbitrary 2DGS garment meshes (+Y up, +Z chest front, +X anat-left),
   using `2dgs_out/refined_poses.json` when available or pure geometry heuristics.
2. Height-slice anatomical alignment + smooth cKDTree outward normal clearance push-out
   against `person-001.glb` (and inner layer `top-001.glb` for outerwear) while keeping
   original surface cloth wrinkles and 2048 PBR albedo/normal textures intact.
3. Enhancing fallback shell outerwear (`outer-002.glb`) with Taubin smoothing and
   realistic woven fabric micro-normal relief + tonal grain.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys

import cv2
import numpy as np
from PIL import Image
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
from graft_2dgs_upperbody_to_standing import (  # noqa: E402
    _sample_uv_colors,
    _subtle_dehaze_head_albedo,
    canonicalize_upperbody_scan,
    detect_collar_and_fit_to_person,
)
from graft_v9_head_to_body import _compute_smooth_normals, _keep_largest_component  # noqa: E402
from import_fullbody_glb import recompress_glb_albedo_to_jpeg  # noqa: E402


def canonicalize_garment_frame(
    verts: np.ndarray,
    refined_poses_path: Path | None = None,
    front_yaw_deg: float | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Orient a 2DGS garment mesh to +Y up, +Z front, +X anatomical left."""
    v64 = np.asarray(verts, dtype=np.float64)
    centered = v64 - v64.mean(axis=0)
    _, eigvecs = np.linalg.eigh(np.cov(centered.T))

    if refined_poses_path is not None and refined_poses_path.is_file():
        refined = json.loads(refined_poses_path.read_text(encoding="utf-8"))
        ups = [-np.array(v["R_refined"], dtype=np.float64).T @ np.array([0.0, 1.0, 0.0]) for v in refined.values()]
        up_axis = np.mean(ups, axis=0)
        up_axis /= max(float(np.linalg.norm(up_axis)), 1e-12)
        cams = [-np.array(v["R_refined"], dtype=np.float64).T @ np.array(v["t_refined"], dtype=np.float64) for v in refined.values()]
        c0 = cams[0] - v64.mean(axis=0)
        fwd_approx = c0 - np.dot(c0, up_axis) * up_axis
    else:
        up_axis = eigvecs[:, 2].copy()
        up_axis /= max(float(np.linalg.norm(up_axis)), 1e-12)
        # Upper garment collar/hood end is narrower laterally than waist/hem/chest
        proj = v64 @ up_axis
        p_min, p_max = float(proj.min()), float(proj.max())
        span = max(p_max - p_min, 1e-6)
        hi = v64[proj >= p_max - 0.14 * span]
        lo = v64[proj <= p_min + 0.14 * span]
        spread_hi = float(np.std(hi - (hi @ up_axis)[:, None] * up_axis[None, :])) if len(hi) > 5 else 1e9
        spread_lo = float(np.std(lo - (lo @ up_axis)[:, None] * up_axis[None, :])) if len(lo) > 5 else 1e9
        if spread_lo < spread_hi:
            up_axis = -up_axis
        fwd_approx = eigvecs[:, 0].copy()

    fwd_axis = fwd_approx - np.dot(fwd_approx, up_axis) * up_axis
    if float(np.linalg.norm(fwd_axis)) < 1e-6:
        fwd_axis = eigvecs[:, 0] - np.dot(eigvecs[:, 0], up_axis) * up_axis
    fwd_axis /= max(float(np.linalg.norm(fwd_axis)), 1e-12)

    lat_axis = np.cross(up_axis, fwd_axis)
    lat_axis /= max(float(np.linalg.norm(lat_axis)), 1e-12)

    # Fine-align lateral axis to PCA widest horizontal shoulder axis so sleeves sit along +/-X
    horiz = centered - (centered @ up_axis)[:, None] * up_axis[None, :]
    _, h_vecs = np.linalg.eigh(np.cov(horiz.T))
    # Largest horizontal eigenvector = shoulder-to-shoulder axis
    sh_axis = h_vecs[:, 2] - np.dot(h_vecs[:, 2], up_axis) * up_axis
    if float(np.linalg.norm(sh_axis)) > 1e-4:
        sh_axis /= np.linalg.norm(sh_axis)
        if float(np.dot(sh_axis, lat_axis)) < 0.0:
            sh_axis = -sh_axis
        lat_axis = sh_axis
        fwd_axis = np.cross(lat_axis, up_axis)
        fwd_axis /= max(float(np.linalg.norm(fwd_axis)), 1e-12)
        if float(np.dot(fwd_axis, fwd_approx)) < 0.0 and front_yaw_deg is None:
            fwd_axis = -fwd_axis
            lat_axis = np.cross(up_axis, fwd_axis)
            lat_axis /= max(float(np.linalg.norm(lat_axis)), 1e-12)

    if front_yaw_deg is not None and abs(front_yaw_deg) > 1e-4:
        rad = math.radians(front_yaw_deg)
        c_y, s_y = math.cos(rad), math.sin(rad)
        Ry = np.array([[c_y, 0.0, s_y], [0.0, 1.0, 0.0], [-s_y, 0.0, c_y]], dtype=np.float64)
        R_base = Ry @ np.stack([lat_axis, up_axis, fwd_axis], axis=0)
    else:
        R_base = np.stack([lat_axis, up_axis, fwd_axis], axis=0)

    return v64 @ R_base.T, R_base


def _weld_positions(V: np.ndarray, F: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Weld coincident 3D vertices across UV seams so topological ops never tear shells open."""
    v64 = np.asarray(V, dtype=np.float64)
    q = np.rint(v64 * 1e5).astype(np.int64)
    _, first_idx, inv = np.unique(q, axis=0, return_index=True, return_inverse=True)
    return v64[first_idx], inv[np.asarray(F, dtype=np.int64)], inv


def _enforce_surface_clearance(
    V_garment: np.ndarray,
    F_garment: np.ndarray,
    V_ref: np.ndarray,
    F_ref: np.ndarray,
    min_clearance_m: float,
    protect_hood_above_y: float | None = None,
    smooth_iters: int = 3,
) -> tuple[np.ndarray, dict]:
    """Push garment vertices outward along closest surface normal if inside clearance."""
    ref_normals = _compute_smooth_normals(V_ref, F_ref)
    tree_ref = cKDTree(V_ref)
    V_w, F_w, inv = _weld_positions(V_garment, F_garment)
    V_out = V_w.copy()

    # Build lightweight adjacency on welded topology so UV seam partners always move identically
    n_v = len(V_out)
    nbrs: list[list[int]] = [[] for _ in range(n_v)]
    for a, b, c in F_w.tolist():
        nbrs[a].extend((b, c))
        nbrs[b].extend((a, c))
        nbrs[c].extend((a, b))

    for it in range(6):
        dists, nn = tree_ref.query(V_out)
        closest = V_ref[nn]
        cnorm = ref_normals[nn]
        signed = np.sum((V_out - closest) * cnorm, axis=1)

        # Restrict clearance check to overlapping vertical range with reference body/garment
        active = (V_out[:, 1] >= float(V_ref[:, 1].min()) - 0.005) & (V_out[:, 1] <= float(V_ref[:, 1].max()) + 0.005)
        if protect_hood_above_y is not None:
            # Keep hood collar clearance against neck/head without deforming back drape
            in_neck = V_out[:, 1] > protect_hood_above_y
            active = np.where(in_neck, dists < 0.09, active)

        viol = active & (dists < 0.085) & (signed < min_clearance_m)
        if not np.any(viol):
            break

        # Guard against armpit cross-talk where nearby torso normal opposes garment normal
        gar_norms = _compute_smooth_normals(V_out, F_w)
        same_side = np.sum(cnorm * gar_norms, axis=1) > 0.05
        viol = viol & same_side
        if not np.any(viol):
            break

        push_mag = np.where(viol, np.clip(min_clearance_m - signed, 0.0, 0.016), 0.0)
        delta = push_mag[:, None] * cnorm

        # Diffuse push delta softly to immediate ring neighbors so wrinkles stay smooth
        for _ in range(smooth_iters):
            d_smooth = delta.copy()
            for vi in np.nonzero(np.linalg.norm(delta, axis=1) > 1e-6)[0]:
                nb = nbrs[vi]
                if nb:
                    d_smooth[vi] = 0.55 * delta[vi] + 0.45 * delta[nb].mean(axis=0)
            delta = d_smooth

        V_out += delta

    V_final = V_out[inv]
    dists_final, nn_final = tree_ref.query(V_final)
    signed_final = np.sum((V_final - V_ref[nn_final]) * ref_normals[nn_final], axis=1)
    y_mask = (V_final[:, 1] >= float(V_ref[:, 1].min()) + 0.02) & (V_final[:, 1] <= 1.38) & (dists_final < 0.06)
    penetrating = int(np.sum(y_mask & (signed_final < 0.0)))
    min_signed_mm = float(np.min(signed_final[y_mask]) * 1000.0) if np.any(y_mask) else 0.0
    return V_final, {
        "penetrating_verts_torsolevel": penetrating,
        "min_signed_clearance_mm": round(min_signed_mm, 2),
    }


def fit_garment_to_avatar(
    garment_glb: Path,
    person_glb: Path,
    output_glb: Path,
    slot: str = "outerwear",
    inner_glb: Path | None = None,
    refined_poses_path: Path | None = None,
    front_yaw_deg: float | None = None,
    roughness: float = 0.86,
    enable_hood_allowance: bool = True,
) -> dict:
    """Fit a 2DGS reconstructed garment onto standing person-001.glb and export clean GLB."""
    g_tm = trimesh.load(str(garment_glb), force="mesh", process=False)
    p_sc = trimesh.load(str(person_glb), force="scene", process=False)
    p_geoms = list(p_sc.geometry.values())
    V_person = np.vstack([np.asarray(g.vertices, dtype=np.float64) for g in p_geoms])
    F_parts = []
    v_off = 0
    for g in p_geoms:
        F_parts.append(np.asarray(g.faces, dtype=np.int64) + v_off)
        v_off += len(g.vertices)
    F_person = np.vstack(F_parts)

    V_g = np.asarray(g_tm.vertices, dtype=np.float64)
    F_g = np.asarray(g_tm.faces, dtype=np.int64)
    uv_g = np.asarray(g_tm.visual.uv, dtype=np.float64)

    V_c, R_canon = canonicalize_garment_frame(
        V_g,
        refined_poses_path=refined_poses_path,
        front_yaw_deg=front_yaw_deg,
    )
    V_c, F_c, uv_c, _ = _keep_largest_component(V_c, F_g, uv_g)

    # Determine garment hem & shoulder top (ignoring tall hood hump behind neck if present)
    y_min = float(np.percentile(V_c[:, 1], 0.5))
    # Front half (+Z relative to median) top captures front collar/shoulder cleanly without hood peak
    z_med = float(np.median(V_c[:, 2]))
    front_pts = V_c[V_c[:, 2] >= z_med - 0.02 * (V_c[:, 2].max() - V_c[:, 2].min())]
    front_top_y = float(np.percentile(front_pts[:, 1], 99.0)) if len(front_pts) > 50 else float(np.percentile(V_c[:, 1], 99.0))
    total_top_y = float(np.percentile(V_c[:, 1], 99.5))
    has_hood = enable_hood_allowance and ((total_top_y - front_top_y) > 0.08 * (front_top_y - y_min))

    # Target dimensions on person-001 standing body:
    # Torso shoulder-top ~ 1.385m, waist/hem ~ 0.76m (outerwear ~0.75..1.41, inner_top ~0.76..1.385)
    target_hem_y = 0.748 if slot == "outerwear" else 0.762
    target_collar_y = 1.395 if slot == "outerwear" else 1.385
    g_torso_span = max(front_top_y - y_min, 1e-4)
    sy = (target_collar_y - target_hem_y) / g_torso_span

    # Estimate torso + sleeve X width and chest Z depth in mid-chest band
    y_mid_lo = y_min + 0.42 * g_torso_span
    y_mid_hi = y_min + 0.85 * g_torso_span
    chest_band = V_c[(V_c[:, 1] >= y_mid_lo) & (V_c[:, 1] <= y_mid_hi)]
    g_x_span = float(np.percentile(chest_band[:, 0], 99.0) - np.percentile(chest_band[:, 0], 1.0))
    g_z_span = float(np.percentile(chest_band[:, 2], 98.5) - np.percentile(chest_band[:, 2], 1.5))

    p_chest = V_person[(V_person[:, 1] >= 1.02) & (V_person[:, 1] <= 1.34)]
    p_x_span = float(np.percentile(p_chest[:, 0], 99.5) - np.percentile(p_chest[:, 0], 0.5))
    p_z_span = float(np.percentile(p_chest[:, 2], 99.0) - np.percentile(p_chest[:, 2], 1.0))
    # Outer garment ease: +5.5cm width (or +6cm depth); inner top ease: +2.5cm
    ease_x = 0.075 if slot == "outerwear" else 0.032
    ease_z = 0.048 if slot == "outerwear" else 0.022
    sx = (p_x_span + ease_x) / max(g_x_span, 1e-4)
    sz = (p_z_span + ease_z) / max(g_z_span, 1e-4)

    V_fit = V_c.copy()
    V_fit[:, 0] *= sx
    V_fit[:, 1] = target_hem_y + (V_c[:, 1] - y_min) * sy
    V_fit[:, 2] *= sz

    # Recenter X & Z smoothly per height slice toward standing person's torso centerline
    p_cx = float(np.median(p_chest[:, 0]))
    p_cz = float(np.median(p_chest[:, 2]))
    g_cx = float(np.median(V_fit[(V_fit[:, 1] >= 1.0) & (V_fit[:, 1] <= 1.35), 0]))
    g_cz = float(np.median(V_fit[(V_fit[:, 1] >= 1.0) & (V_fit[:, 1] <= 1.35), 2]))
    V_fit[:, 0] += (p_cx - g_cx)
    V_fit[:, 2] += (p_cz - g_cz)

    # Enforce outward clearance against standing person body
    body_clear = 0.011 if slot == "outerwear" else 0.005
    V_fit, body_report = _enforce_surface_clearance(
        V_fit,
        F_c,
        V_person,
        F_person,
        min_clearance_m=body_clear,
        protect_hood_above_y=1.39 if has_hood else None,
    )

    inner_report = {}
    if inner_glb is not None and inner_glb.is_file():
        in_tm = trimesh.load(str(inner_glb), force="mesh", process=False)
        V_fit, inner_report = _enforce_surface_clearance(
            V_fit,
            F_c,
            np.asarray(in_tm.vertices, dtype=np.float64),
            np.asarray(in_tm.faces, dtype=np.int64),
            min_clearance_m=0.006,
            protect_hood_above_y=1.39 if has_hood else None,
        )

    normals_out = _compute_smooth_normals(V_fit, F_c)
    mat_src = g_tm.visual.material
    albedo_img = mat_src.baseColorTexture.convert("RGB")
    normal_img = mat_src.normalTexture.convert("RGB") if getattr(mat_src, "normalTexture", None) is not None else None

    mat_out = PBRMaterial(
        name=f"garment_2dgs_{slot}_mat",
        baseColorTexture=albedo_img,
        normalTexture=normal_img,
        baseColorFactor=[1.0, 1.0, 1.0, 1.0],
        metallicFactor=0.0,
        roughnessFactor=float(roughness),
        doubleSided=True,
    )
    mesh_out = trimesh.Trimesh(
        vertices=V_fit.astype(np.float32),
        faces=F_c.astype(np.int32),
        vertex_normals=normals_out.astype(np.float32),
        visual=trimesh.visual.TextureVisuals(uv=uv_c.astype(np.float32), material=mat_out),
        process=False,
    )

    output_glb.parent.mkdir(parents=True, exist_ok=True)
    raw_glb = output_glb.parent / f"_raw_{output_glb.name}"
    mesh_out.export(str(raw_glb))
    strip_file(str(raw_glb), str(output_glb))
    raw_glb.unlink(missing_ok=True)
    if find_extensions(read_glb(str(output_glb))[2]):
        raise RuntimeError(f"{output_glb.name} 仍残留禁用 KHR 扩展")
    recompress_glb_albedo_to_jpeg(output_glb, quality=92)

    return {
        "has_hood": bool(has_hood),
        "scales_xyz": [round(sx, 4), round(sy, 4), round(sz, 4)],
        "vertices": int(len(V_fit)),
        "faces": int(len(F_c)),
        "bounds": [V_fit.min(axis=0).round(4).tolist(), V_fit.max(axis=0).round(4).tolist()],
        "body_clearance": body_report,
        "inner_clearance": inner_report,
        "glb_size_mb": round(output_glb.stat().st_size / (1024 * 1024), 3),
    }


def _smooth_macro_normals(V: np.ndarray, F: np.ndarray, smooth_iters: int = 8) -> np.ndarray:
    """Compute a heavily smoothed outward macro normal field on welded topology."""
    V_w, F_w, inv = _weld_positions(V, F)
    norms = _compute_smooth_normals(V_w, F_w)
    n_v = len(V_w)
    edges = np.vstack([F_w[:, [0, 1]], F_w[:, [1, 2]], F_w[:, [2, 0]], F_w[:, [1, 0]], F_w[:, [2, 1]], F_w[:, [0, 2]]])
    adj_sum = np.zeros_like(norms)
    adj_cnt = np.zeros(n_v, dtype=np.float64)
    for _ in range(smooth_iters):
        adj_sum.fill(0.0)
        adj_cnt.fill(0.0)
        np.add.at(adj_sum, edges[:, 0], norms[edges[:, 1]])
        np.add.at(adj_cnt, edges[:, 0], 1.0)
        avg = adj_sum / np.maximum(adj_cnt[:, None], 1.0)
        norms = 0.45 * norms + 0.55 * avg
        norms /= np.maximum(np.linalg.norm(norms, axis=1, keepdims=True), 1e-12)
    return norms[inv]


def upgrade_outerwear_fabric_detail(
    src_glb: Path,
    dst_glb: Path,
    person_glb: Path | None = None,
    inner_glb: Path | None = None,
) -> dict:
    """Polish garment mesh smoothness on welded seams, add subtle ease, and synthesize fine twill relief."""
    tm = trimesh.load(str(src_glb), force="mesh", process=False)
    F = np.asarray(tm.faces, dtype=np.int64)
    V = _taubin_smooth_vertices(np.asarray(tm.vertices, dtype=np.float64), F, iters=3)
    # Welded topology preserves original alignment; gentle 2mm uniform ease avoids clipping
    V = V + 0.002 * _smooth_macro_normals(V, F, smooth_iters=8)
    uv = np.asarray(tm.visual.uv, dtype=np.float64)
    mat_src = tm.visual.material
    albedo = np.asarray(mat_src.baseColorTexture.convert("RGB"), dtype=np.float64)
    th, tw = albedo.shape[:2]

    if person_glb is not None and person_glb.is_file():
        V_p, F_p = _load_person_vf(person_glb)
        V, _ = _enforce_surface_clearance(V, F, V_p, F_p, min_clearance_m=0.006, protect_hood_above_y=1.40)

    # Fine cotton-twill weave & soft seam shading on albedo and normal map
    yy, xx = np.mgrid[0:th, 0:tw].astype(np.float32)
    twill = np.sin((xx + yy * 0.65) * 0.95) * 0.55 + np.cos((xx - yy * 0.65) * 0.95) * 0.45
    rng = np.random.default_rng(19)
    slub = rng.normal(0.0, 2.2, size=(th, tw, 1))
    # Preserve bright zipper center highlights while adding realistic cloth texture to dark fabric
    is_fabric = albedo.mean(axis=2, keepdims=True) < 130.0
    albedo_out = np.where(is_fabric, np.clip(albedo + twill[:, :, None] * 2.6 + slub, 0.0, 255.0), albedo)

    # Combine existing normal map (if any) with high-frequency weave gradient
    if getattr(mat_src, "normalTexture", None) is not None:
        base_n = np.asarray(mat_src.normalTexture.convert("RGB"), dtype=np.float32) / 255.0 * 2.0 - 1.0
        if base_n.shape[:2] != (th, tw):
            base_n = cv2.resize(base_n, (tw, th), interpolation=cv2.INTER_LINEAR)
    else:
        base_n = np.zeros((th, tw, 3), dtype=np.float32)
        base_n[:, :, 2] = 1.0

    gx = cv2.Sobel(twill, cv2.CV_32F, 1, 0, ksize=3) * 0.14
    gy = cv2.Sobel(twill, cv2.CV_32F, 0, 1, ksize=3) * 0.14
    nx = base_n[:, :, 0] - gx
    ny = base_n[:, :, 1] + gy
    nz = np.maximum(base_n[:, :, 2], 0.55)
    n_len = np.sqrt(nx * nx + ny * ny + nz * nz)
    norm_u8 = np.clip((np.stack([nx / n_len, ny / n_len, nz / n_len], axis=-1) * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)

    V_w, F_w, inv_w = _weld_positions(V, F)
    normals_v = _compute_smooth_normals(V_w, F_w)[inv_w]
    mat_out = PBRMaterial(
        name="outerwear_twill_refined_mat",
        baseColorTexture=Image.fromarray(albedo_out.astype(np.uint8), mode="RGB"),
        normalTexture=Image.fromarray(norm_u8, mode="RGB"),
        baseColorFactor=[1.0, 1.0, 1.0, 1.0],
        metallicFactor=0.0,
        roughnessFactor=0.88,
        doubleSided=True,
    )
    m_out = trimesh.Trimesh(
        vertices=V.astype(np.float32),
        faces=F.astype(np.int32),
        vertex_normals=normals_v.astype(np.float32),
        visual=trimesh.visual.TextureVisuals(uv=uv.astype(np.float32), material=mat_out),
        process=False,
    )
    dst_glb.parent.mkdir(parents=True, exist_ok=True)
    raw = dst_glb.parent / f"_raw_{dst_glb.name}"
    m_out.export(str(raw))
    strip_file(str(raw), str(dst_glb))
    raw.unlink(missing_ok=True)
    if find_extensions(read_glb(str(dst_glb))[2]):
        raise RuntimeError(f"{dst_glb.name} 仍含禁用 KHR 扩展")
    recompress_glb_albedo_to_jpeg(dst_glb, quality=92)
    return {"vertices": int(len(V)), "faces": int(len(F)), "glb_size_mb": round(dst_glb.stat().st_size / (1024 * 1024), 3)}


def _load_person_vf(person_glb: Path) -> tuple[np.ndarray, np.ndarray]:
    p_sc = trimesh.load(str(person_glb), force="scene", process=False)
    p_geoms = list(p_sc.geometry.values())
    V_person = np.vstack([np.asarray(g.vertices, dtype=np.float64) for g in p_geoms])
    F_parts = []
    v_off = 0
    for g in p_geoms:
        F_parts.append(np.asarray(g.faces, dtype=np.int64) + v_off)
        v_off += len(g.vertices)
    return V_person, np.vstack(F_parts)


def extract_tshirt_from_upperbody_scan(
    upperbody_glb: Path,
    person_glb: Path,
    output_glb: Path,
    roughness: float = 0.86,
) -> dict:
    """Extract the real 2DGS black T-shirt from upperbody-textured.glb and fit onto standing avatar."""
    up_tm = trimesh.load(str(upperbody_glb), force="mesh", process=False)
    V_raw = np.asarray(up_tm.vertices, dtype=np.float64)
    F_raw = np.asarray(up_tm.faces, dtype=np.int64)
    uv_raw = np.asarray(up_tm.visual.uv, dtype=np.float64)
    mat_src = up_tm.visual.material
    albedo_img = mat_src.baseColorTexture.convert("RGB")
    normal_img = mat_src.normalTexture.convert("RGB") if getattr(mat_src, "normalTexture", None) is not None else None
    tex_clean = _subtle_dehaze_head_albedo(np.asarray(albedo_img, dtype=np.float64))

    V_person, F_person = _load_person_vf(person_glb)
    V_canon, _ = canonicalize_upperbody_scan(V_raw, uv_raw, tex_clean)
    V_aligned, _, align_meta = detect_collar_and_fit_to_person(V_canon, uv_raw, tex_clean, V_person)

    vcol = _sample_uv_colors(uv_raw, tex_clean)
    y = V_aligned[:, 1]
    x_abs = np.abs(V_aligned[:, 0])
    c_mean = vcol.mean(axis=1)
    warm_diff = vcol[:, 0] - vcol[:, 2]

    in_y_band = (y >= 0.72) & (y <= 1.425)
    # Core dark shirt fabric + subtle folds; exclude khaki shorts (bright) and warm bare arms/neck skin
    is_dark_fabric = in_y_band & (c_mean < 92.0) & (np.abs(warm_diff) < 18.0)
    is_shorts_or_bright_skin = (y < 0.90) & (c_mean > 96.0)
    is_warm_skin = (warm_diff > 11.5) & (vcol[:, 0] > 92.0) & (c_mean > 72.0)
    is_far_forearm = (x_abs > 0.27) & (y < 1.15) & (c_mean > 85.0)

    # Grow 3 mesh adjacency rings from core dark fabric so small chest logo & white sleeve trim stay intact
    n_v = len(V_aligned)
    nbrs: list[list[int]] = [[] for _ in range(n_v)]
    for a, b, c in F_raw.tolist():
        nbrs[a].extend((b, c))
        nbrs[b].extend((a, c))
        nbrs[c].extend((a, b))

    shirt_mask = is_dark_fabric.copy()
    for _ in range(3):
        next_mask = shirt_mask.copy()
        for vi in np.nonzero(shirt_mask)[0]:
            for nb in nbrs[vi]:
                if in_y_band[nb] and not is_shorts_or_bright_skin[nb] and not is_warm_skin[nb] and not is_far_forearm[nb]:
                    next_mask[nb] = True
        shirt_mask = next_mask

    keep_faces_mask = shirt_mask[F_raw[:, 0]] & shirt_mask[F_raw[:, 1]] & shirt_mask[F_raw[:, 2]]
    F_sel = F_raw[keep_faces_mask]
    if len(F_sel) < 100:
        raise RuntimeError(f"从 upperbody 提取短袖失败，剩余面数过少: {len(F_sel)}")

    uniq_v, inv = np.unique(F_sel.ravel(), return_inverse=True)
    V_t = V_aligned[uniq_v]
    uv_t = uv_raw[uniq_v]
    F_t = inv.reshape(-1, 3)
    V_t, F_t, uv_t, _ = _keep_largest_component(V_t, F_t, uv_t)

    # Align torso X/Z centerline to standing torso and smoothly extend hem to cover base shirt seam (0.765m)
    p_torso = V_person[(V_person[:, 1] >= 0.85) & (V_person[:, 1] <= 1.35)]
    t_torso = V_t[(V_t[:, 1] >= 0.85) & (V_t[:, 1] <= 1.35)]
    if len(t_torso) > 50 and len(p_torso) > 50:
        V_t[:, 0] += float(np.median(p_torso[:, 0]) - np.median(t_torso[:, 0]))
        V_t[:, 2] += float(np.median(p_torso[:, 2]) - np.median(t_torso[:, 2]))

    cur_y_min = float(np.percentile(V_t[:, 1], 1.0))
    if cur_y_min > 0.77 and cur_y_min < 0.90:
        t_hem = np.clip((0.98 - V_t[:, 1]) / max(0.98 - cur_y_min, 1e-4), 0.0, 1.0)
        V_t[:, 1] -= t_hem * (cur_y_min - 0.765)

    V_t = _taubin_smooth_vertices(V_t, F_t, iters=2)
    V_t, body_report = _enforce_surface_clearance(
        V_t,
        F_t,
        V_person,
        F_person,
        min_clearance_m=0.009,
        protect_hood_above_y=None,
    )
    normals_out = _compute_smooth_normals(V_t, F_t)

    mat_out = PBRMaterial(
        name="garment_2dgs_tshirt_mat",
        baseColorTexture=Image.fromarray(np.clip(tex_clean, 0.0, 255.0).astype(np.uint8), mode="RGB"),
        normalTexture=normal_img,
        baseColorFactor=[1.0, 1.0, 1.0, 1.0],
        metallicFactor=0.0,
        roughnessFactor=float(roughness),
        doubleSided=True,
    )
    mesh_out = trimesh.Trimesh(
        vertices=V_t.astype(np.float32),
        faces=F_t.astype(np.int32),
        vertex_normals=normals_out.astype(np.float32),
        visual=trimesh.visual.TextureVisuals(uv=uv_t.astype(np.float32), material=mat_out),
        process=False,
    )
    output_glb.parent.mkdir(parents=True, exist_ok=True)
    raw_glb = output_glb.parent / f"_raw_{output_glb.name}"
    mesh_out.export(str(raw_glb))
    strip_file(str(raw_glb), str(output_glb))
    raw_glb.unlink(missing_ok=True)
    if find_extensions(read_glb(str(output_glb))[2]):
        raise RuntimeError(f"{output_glb.name} 仍残留禁用 KHR 扩展")
    recompress_glb_albedo_to_jpeg(output_glb, quality=90)

    return {
        "mode": "extract-upperbody-tshirt",
        "align_meta": align_meta,
        "vertices": int(len(V_t)),
        "faces": int(len(F_t)),
        "bounds": [V_t.min(axis=0).round(4).tolist(), V_t.max(axis=0).round(4).tolist()],
        "body_clearance": body_report,
        "glb_size_mb": round(output_glb.stat().st_size / (1024 * 1024), 3),
    }


def _taubin_smooth_vertices(V: np.ndarray, F: np.ndarray, iters: int = 6) -> np.ndarray:
    """Apply Taubin smoothing (lambda=0.35, mu=-0.33) on welded positions to keep UV seams sealed."""
    out, F_w, inv = _weld_positions(V, F)
    n_v = len(out)
    adj_sum = np.zeros_like(out)
    adj_cnt = np.zeros(n_v, dtype=np.float64)
    edges = np.vstack([F_w[:, [0, 1]], F_w[:, [1, 2]], F_w[:, [2, 0]], F_w[:, [1, 0]], F_w[:, [2, 1]], F_w[:, [0, 2]]])
    for _ in range(iters):
        adj_sum.fill(0.0)
        adj_cnt.fill(0.0)
        np.add.at(adj_sum, edges[:, 0], out[edges[:, 1]])
        np.add.at(adj_cnt, edges[:, 0], 1.0)
        lap = adj_sum / np.maximum(adj_cnt[:, None], 1.0) - out
        out = out + 0.35 * lap
        adj_sum.fill(0.0)
        np.add.at(adj_sum, edges[:, 0], out[edges[:, 1]])
        lap2 = adj_sum / np.maximum(adj_cnt[:, None], 1.0) - out
        out = out - 0.33 * lap2
    return out[inv]


def _prepare_clean_hoodie_crop(
    img_path: Path,
    mask_path: Path,
    crop_pad: int = 2,
) -> tuple[np.ndarray, np.ndarray, float]:
    """Crop segmented garment photo, erode fringes & skin edges, and nearest-neighbor extrude."""
    bgr = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
    if bgr is None:
        raise FileNotFoundError(f"无法读取衣物图像: {img_path}")
    rgb = bgr[:, :, ::-1].copy()
    mask_u8 = cv2.imread(str(mask_path), cv2.IMREAD_GRAYSCALE)
    if mask_u8 is None:
        raise FileNotFoundError(f"无法读取衣物掩码: {mask_path}")
    if mask_u8.shape != rgb.shape[:2]:
        mask_u8 = cv2.resize(mask_u8, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_NEAREST)

    fg = mask_u8 > 127
    # Exclude black zero-pad regions, bright studio lamps, and warm wrist skin leaks
    mean_lum = rgb.astype(np.float32).mean(axis=2)
    warm_skin = (rgb[:, :, 0].astype(np.float32) - rgb[:, :, 2].astype(np.float32) > 12.0) & (rgb[:, :, 0] > 95)
    fg = fg & (mean_lum > 22.0) & (~warm_skin)

    # Erode 4px so SegFormer boundary halo / corridor edge pixels never leak in
    k_er = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    fg_clean = cv2.erode(fg.astype(np.uint8) * 255, k_er) > 127
    if int(fg_clean.sum()) < 200:
        fg_clean = fg

    ys, xs = np.nonzero(fg_clean)
    y0, y1 = max(0, int(ys.min()) - crop_pad), min(rgb.shape[0], int(ys.max()) + crop_pad + 1)
    x0, x1 = max(0, int(xs.min()) - crop_pad), min(rgb.shape[1], int(xs.max()) + crop_pad + 1)
    crop_rgb = rgb[y0:y1, x0:x1].copy()
    crop_fg = fg_clean[y0:y1, x0:x1]

    # Estimate torso horizontal center ratio within middle vertical band (0.35..0.75 height)
    ch, cw = crop_fg.shape
    mid_fg = crop_fg[int(0.35 * ch) : int(0.75 * ch), :]
    _, m_xs = np.nonzero(mid_fg)
    center_x_frac = float(np.median(m_xs) / max(cw - 1, 1)) if len(m_xs) > 20 else 0.5

    # Fill exterior via distance transform nearest valid foreground pixel (zero background bleed)
    inv_mask = (~crop_fg).astype(np.uint8)
    _, labels = cv2.distanceTransformWithLabels(inv_mask, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    fg_coords = np.argwhere(crop_fg)
    if len(fg_coords) > 0:
        # OpenCV labels are 1-indexed matching zero pixels in scanline order
        zero_pts = np.argwhere(inv_mask == 0)
        flat_y = zero_pts[:, 0]
        flat_x = zero_pts[:, 1]
        lut_idx = np.clip(labels - 1, 0, len(zero_pts) - 1)
        filled_rgb = crop_rgb[flat_y[lut_idx], flat_x[lut_idx]]
    else:
        filled_rgb = crop_rgb

    # Subtle color lift & dehaze matching outdoor neutral studio lighting
    med_col = np.median(crop_rgb[crop_fg], axis=0) if np.any(crop_fg) else np.array([62.0, 74.0, 92.0])
    return filled_rgb, med_col.astype(np.float32), center_x_frac


def _rasterize_uv_attributes(
    uv: np.ndarray,
    V: np.ndarray,
    N: np.ndarray,
    F: np.ndarray,
    tex_size: int = 1024,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Rasterize per-vertex 3D positions & normals onto a UV atlas via barycentric interpolation."""
    pos_map = np.zeros((tex_size, tex_size, 3), dtype=np.float32)
    norm_map = np.zeros((tex_size, tex_size, 3), dtype=np.float32)
    mask_map = np.zeros((tex_size, tex_size), dtype=bool)

    px = uv[:, 0] * (tex_size - 1)
    py = (1.0 - uv[:, 1]) * (tex_size - 1)

    for tri in F:
        i0, i1, i2 = int(tri[0]), int(tri[1]), int(tri[2])
        x0, y0 = float(px[i0]), float(py[i0])
        x1, y1 = float(px[i1]), float(py[i1])
        x2, y2 = float(px[i2]), float(py[i2])

        area = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(area) < 1e-6:
            continue

        u_min = max(0, int(math.floor(min(x0, x1, x2))))
        u_max = min(tex_size - 1, int(math.ceil(max(x0, x1, x2))))
        v_min = max(0, int(math.floor(min(y0, y1, y2))))
        v_max = min(tex_size - 1, int(math.ceil(max(y0, y1, y2))))
        if u_min > u_max or v_min > v_max:
            continue

        gx = np.arange(u_min, u_max + 1, dtype=np.float32)[None, :] + 0.5
        gy = np.arange(v_min, v_max + 1, dtype=np.float32)[:, None] + 0.5
        # Use pixel-center grid; slightly expand barycentric tolerance (-0.015) to avoid pinhole seams
        w0 = ((y1 - y2) * (gx - x2) + (x2 - x1) * (gy - y2)) / area
        w1 = ((y2 - y0) * (gx - x2) + (x0 - x2) * (gy - y2)) / area
        w2 = 1.0 - w0 - w1
        inside = (w0 >= -0.02) & (w1 >= -0.02) & (w2 >= -0.02)
        if not np.any(inside):
            continue

        sub_w0 = np.clip(w0[inside], 0.0, 1.0)
        sub_w1 = np.clip(w1[inside], 0.0, 1.0)
        sub_w2 = np.clip(w2[inside], 0.0, 1.0)
        w_sum = np.maximum(sub_w0 + sub_w1 + sub_w2, 1e-6)
        sub_w0 /= w_sum
        sub_w1 /= w_sum
        sub_w2 /= w_sum

        p_interp = (
            sub_w0[:, None] * V[i0][None, :]
            + sub_w1[:, None] * V[i1][None, :]
            + sub_w2[:, None] * V[i2][None, :]
        )
        n_interp = (
            sub_w0[:, None] * N[i0][None, :]
            + sub_w1[:, None] * N[i1][None, :]
            + sub_w2[:, None] * N[i2][None, :]
        )

        rr, cc = np.nonzero(inside)
        rr += v_min
        cc += u_min
        pos_map[rr, cc] = p_interp.astype(np.float32)
        norm_map[rr, cc] = n_interp.astype(np.float32)
        mask_map[rr, cc] = True

    return pos_map, norm_map, mask_map


def project_real_hoodie_onto_outerwear(
    base_outer_glb: Path,
    front_img: Path,
    front_mask: Path,
    back_img: Path,
    back_mask: Path,
    output_glb: Path,
    person_glb: Path | None = None,
    inner_glb: Path | None = None,
    tex_size: int = 1024,
    roughness: float = 0.88,
) -> dict:
    """Smooth closed outerwear shell and project real front/back hoodie captures into PBR albedo + normal."""
    tm = trimesh.load(str(base_outer_glb), force="mesh", process=False)
    F = np.asarray(tm.faces, dtype=np.int64)
    V = _taubin_smooth_vertices(np.asarray(tm.vertices, dtype=np.float64), F, iters=3)
    V = V + 0.002 * _smooth_macro_normals(V, F, smooth_iters=8)
    uv = np.asarray(tm.visual.uv, dtype=np.float64)

    body_report, inner_report = {}, {}
    if person_glb is not None and person_glb.is_file():
        V_p, F_p = _load_person_vf(person_glb)
        V, body_report = _enforce_surface_clearance(V, F, V_p, F_p, min_clearance_m=0.006, protect_hood_above_y=1.40)
    _ = inner_glb  # Outerwear covers inner_top slot via covers_slots=["inner_top"]

    N_v = _compute_smooth_normals(V, F)
    front_tex, front_med, f_cx_frac = _prepare_clean_hoodie_crop(front_img, front_mask)
    back_tex, back_med, b_cx_frac = _prepare_clean_hoodie_crop(back_img, back_mask)
    # Match back capture exposure/white-balance smoothly to front capture and soften shadow/highlight blotches
    wb_gain = np.clip(front_med / np.maximum(back_med, 14.0), 0.78, 1.85)
    back_tex_f = np.clip(back_tex.astype(np.float32) * wb_gain[None, None, :], 0.0, 255.0)
    b_lum = back_tex_f.mean(axis=2, keepdims=True)
    f_mean = float(front_med.mean())
    dark_speck = np.clip((0.72 * f_mean - b_lum) / 35.0, 0.0, 0.75)
    hi_glare = np.clip((b_lum - 1.32 * f_mean) / 45.0, 0.0, 0.70)
    speck_mix = np.maximum(dark_speck, hi_glare)
    back_tex = np.clip(back_tex_f * (1.0 - speck_mix) + front_med[None, None, :] * speck_mix, 0.0, 255.0).astype(np.uint8)
    back_tex = cv2.bilateralFilter(back_tex, 7, 18, 18)

    # Synthesize uniform washed-navy fleece base canvas (zero tiling stripes or seam bands)
    fh, fw = front_tex.shape[:2]
    rng = np.random.default_rng(23)
    fleece_noise = rng.normal(0.0, 2.8, size=(tex_size, tex_size, 3)).astype(np.float32)
    base_canvas = np.clip(front_med[None, None, :] + fleece_noise, 0.0, 255.0).astype(np.float32)

    pos_map, norm_map, valid_uv = _rasterize_uv_attributes(uv, V, N_v, F, tex_size=tex_size)

    # Normalize mesh coordinates via robust 0.5..99.5 percentile box around anatomical midline
    vx_min, vx_max = float(np.percentile(V[:, 0], 0.5)), float(np.percentile(V[:, 0], 99.5))
    vy_min, vy_max = float(np.percentile(V[:, 1], 0.5)), float(np.percentile(V[:, 1], 99.5))
    x_half = max(abs(vx_min), abs(vx_max), 1e-4)
    y_span = max(vy_max - vy_min, 1e-4)

    px_3d = pos_map[:, :, 0]
    py_3d = pos_map[:, :, 1]
    n_len = np.maximum(np.linalg.norm(norm_map, axis=2), 1e-6)
    nz = norm_map[:, :, 2] / n_len

    # Photo viewing directions (+Z front camera has +X on screen right; -Z back camera has -X on screen right)
    # Center the photo's anatomical torso midline fraction at x=0 for symmetrical drawstring & kangaroo pocket
    x_norm = np.clip(px_3d / (2.0 * x_half), -0.5, 0.5)
    u_front = np.clip((f_cx_frac + x_norm) * (fw - 1), 0.0, fw - 1.0).astype(np.float32)
    v_front = np.clip((1.0 - (py_3d - vy_min) / y_span) * (fh - 1), 0.0, fh - 1.0).astype(np.float32)
    sampled_front = cv2.remap(front_tex.astype(np.float32), u_front, v_front, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    bh, bw = back_tex.shape[:2]
    u_back = np.clip((b_cx_frac - x_norm) * (bw - 1), 0.0, bw - 1.0).astype(np.float32)
    v_back = np.clip((1.0 - (py_3d - vy_min) / y_span) * (bh - 1), 0.0, bh - 1.0).astype(np.float32)
    sampled_back = cv2.remap(back_tex.astype(np.float32), u_back, v_back, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    w_front = np.clip((nz + 0.04) / 0.36, 0.0, 1.0)[:, :, None]
    w_back = np.clip((-nz + 0.02) / 0.36, 0.0, 1.0)[:, :, None]
    w_sum = np.maximum(w_front + w_back, 1.0)
    w_front /= w_sum
    w_back /= w_sum
    w_base = np.clip(1.0 - (w_front + w_back), 0.0, 1.0)

    albedo_f = sampled_front * w_front + sampled_back * w_back + base_canvas * w_base
    # Blend only where UV mask is active, then dilate seams cleanly using valid_uv distance transform
    albedo_valid = np.where(valid_uv[:, :, None], albedo_f, base_canvas)
    if np.any(valid_uv):
        inv_uv = (~valid_uv).astype(np.uint8)
        _, uv_lbl = cv2.distanceTransformWithLabels(inv_uv, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
        zero_uv = np.argwhere(inv_uv == 0)
        idx_uv = np.clip(uv_lbl - 1, 0, len(zero_uv) - 1)
        albedo_dilated = albedo_valid[zero_uv[:, 0][idx_uv], zero_uv[:, 1][idx_uv]]
        # Keep dilated edges smooth within 8px of UV islands, fallback to cloth base outside
        dist_outside = cv2.distanceTransform(inv_uv, cv2.DIST_L2, 5)
        seam_mix = np.clip(1.0 - np.maximum(dist_outside - 5.0, 0.0) / 8.0, 0.0, 1.0)[:, :, None]
        albedo_f = albedo_dilated * seam_mix + base_canvas * (1.0 - seam_mix)

    albedo_u8 = np.clip(albedo_f, 0.0, 255.0).astype(np.uint8)

    # Synthesize real tangent-space normal map from captured fold gradients + cotton fleece micro-weave
    gray = cv2.cvtColor(albedo_u8, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    gray_smooth = cv2.GaussianBlur(gray, (5, 5), 1.0)
    gx_macro = cv2.Sobel(gray_smooth, cv2.CV_32F, 1, 0, ksize=3) * 0.42
    gy_macro = cv2.Sobel(gray_smooth, cv2.CV_32F, 0, 1, ksize=3) * 0.42

    yy, xx = np.mgrid[0:tex_size, 0:tex_size].astype(np.float32)
    weave = np.sin((xx + yy * 0.65) * 1.1) * 0.5 + np.cos((xx - yy * 0.65) * 1.1) * 0.5
    gx_micro = cv2.Sobel(weave, cv2.CV_32F, 1, 0, ksize=3) * 0.11
    gy_micro = cv2.Sobel(weave, cv2.CV_32F, 0, 1, ksize=3) * 0.11

    nx = -(gx_macro + gx_micro)
    ny = (gy_macro + gy_micro)
    nz_map = np.ones_like(nx) * 0.85
    n_norm = np.sqrt(nx * nx + ny * ny + nz_map * nz_map)
    norm_u8 = np.clip((np.stack([nx / n_norm, ny / n_norm, nz_map / n_norm], axis=-1) * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)

    V_w, F_w, inv_w = _weld_positions(V, F)
    normals_v = _compute_smooth_normals(V_w, F_w)[inv_w]
    mat_out = PBRMaterial(
        name="garment_2dgs_projected_hoodie_mat",
        baseColorTexture=Image.fromarray(albedo_u8, mode="RGB"),
        normalTexture=Image.fromarray(norm_u8, mode="RGB"),
        baseColorFactor=[1.0, 1.0, 1.0, 1.0],
        metallicFactor=0.0,
        roughnessFactor=float(roughness),
        doubleSided=True,
    )
    m_out = trimesh.Trimesh(
        vertices=V.astype(np.float32),
        faces=F.astype(np.int32),
        vertex_normals=normals_v.astype(np.float32),
        visual=trimesh.visual.TextureVisuals(uv=uv.astype(np.float32), material=mat_out),
        process=False,
    )
    output_glb.parent.mkdir(parents=True, exist_ok=True)
    raw = output_glb.parent / f"_raw_{output_glb.name}"
    m_out.export(str(raw))
    strip_file(str(raw), str(output_glb))
    raw.unlink(missing_ok=True)
    if find_extensions(read_glb(str(output_glb))[2]):
        raise RuntimeError(f"{output_glb.name} 仍含禁用 KHR 扩展")
    recompress_glb_albedo_to_jpeg(output_glb, quality=92)

    return {
        "mode": "project-real-hoodie",
        "vertices": int(len(V)),
        "faces": int(len(F)),
        "uv_coverage_ratio": round(float(valid_uv.mean()), 4),
        "body_clearance": body_report,
        "inner_clearance": inner_report,
        "glb_size_mb": round(output_glb.stat().st_size / (1024 * 1024), 3),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Fit or upgrade 2DGS garments onto standing avatar")
    parser.add_argument(
        "--mode",
        choices=("fit", "extract-upperbody-tshirt", "project-real-hoodie", "upgrade-fabric"),
        default="fit",
    )
    parser.add_argument("--garment-glb", type=Path, default=None)
    parser.add_argument("--upperbody-glb", type=Path, default=None)
    parser.add_argument("--person-glb", type=Path, default=None)
    parser.add_argument("--output-glb", type=Path, required=True)
    parser.add_argument("--slot", choices=("inner_top", "outerwear"), default="outerwear")
    parser.add_argument("--inner-glb", type=Path, default=None)
    parser.add_argument("--refined-poses", type=Path, default=None)
    parser.add_argument("--front-yaw-deg", type=float, default=None)
    parser.add_argument("--front-img", type=Path, default=None)
    parser.add_argument("--front-mask", type=Path, default=None)
    parser.add_argument("--back-img", type=Path, default=None)
    parser.add_argument("--back-mask", type=Path, default=None)
    args = parser.parse_args()

    if args.mode == "upgrade-fabric":
        if args.garment_glb is None:
            raise ValueError("--mode upgrade-fabric 需要提供 --garment-glb")
        meta = upgrade_outerwear_fabric_detail(
            args.garment_glb,
            args.output_glb,
            person_glb=args.person_glb,
            inner_glb=args.inner_glb,
        )
    elif args.mode == "extract-upperbody-tshirt":
        if args.upperbody_glb is None or args.person_glb is None:
            raise ValueError("--mode extract-upperbody-tshirt 需要提供 --upperbody-glb 与 --person-glb")
        meta = extract_tshirt_from_upperbody_scan(args.upperbody_glb, args.person_glb, args.output_glb)
    elif args.mode == "project-real-hoodie":
        if None in (args.garment_glb, args.front_img, args.front_mask, args.back_img, args.back_mask):
            raise ValueError("--mode project-real-hoodie 需要提供 --garment-glb / --front-img / --front-mask / --back-img / --back-mask")
        meta = project_real_hoodie_onto_outerwear(
            base_outer_glb=args.garment_glb,
            front_img=args.front_img,
            front_mask=args.front_mask,
            back_img=args.back_img,
            back_mask=args.back_mask,
            output_glb=args.output_glb,
            person_glb=args.person_glb,
            inner_glb=args.inner_glb,
        )
    else:
        if args.garment_glb is None or args.person_glb is None:
            raise ValueError("--mode fit 需要提供 --garment-glb 与 --person-glb")
        meta = fit_garment_to_avatar(
            garment_glb=args.garment_glb,
            person_glb=args.person_glb,
            output_glb=args.output_glb,
            slot=args.slot,
            inner_glb=args.inner_glb,
            refined_poses_path=args.refined_poses,
            front_yaw_deg=args.front_yaw_deg,
        )
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
