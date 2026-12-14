# -*- coding: utf-8 -*-
"""Full-body height/weight/3-circumference SMPL-X A-pose builder + 2-layer 3-slot garment generator.

Replaces the mismatched head-on-T-pose-mannequin pipeline with:
1) Whole-body SMPL-X A-pose customized to target height, weight, chest, waist, and hip.
2) Unified-layer 2048x2048 full-body PBR texture (head/neck/torso/limbs on one single layer,
   with optional --multiview-dir hook for real multi-view photo projection baking).
3) 6 layered garments across 2 layers & 3 slots (inner_top L1, bottom L1, outerwear L2)
   with quantitative inter-layer clearance guarantees (zero clipping) and 4-state preview render.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
import trimesh

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from graft_v9_head_to_body import graft_v9_head_onto_smplx_body  # noqa: E402
from multiview_texture_baker import (  # noqa: E402
    bake_flatlay_garment_texture,
    bake_multiview_onto_atlas,
    resolve_garment_photos,
)

REPO_ROOT = THIS_DIR.parent
SERVER_TOOLS_DIR = REPO_ROOT / "server" / "tools"
if str(SERVER_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_TOOLS_DIR))
from export_glb_guard import strip_file  # noqa: E402
DEFAULT_SMPLX_NPZ = Path(os.environ.get("OOTD_SMPLX_NPZ") or (REPO_ROOT / "weights" / "SMPLX_NEUTRAL_2020.npz"))
DEFAULT_OUT_DIR = REPO_ROOT / "outputs" / "fullbody-layered-v1"

# SMPL-X joint indices
J_PELVIS = 0
J_L_HIP, J_R_HIP = 1, 2
J_SPINE1, J_SPINE2, J_SPINE3 = 3, 6, 9
J_L_KNEE, J_R_KNEE = 4, 5
J_L_ANKLE, J_R_ANKLE = 7, 8
J_NECK, J_HEAD = 12, 15
J_L_COLLAR, J_R_COLLAR = 13, 14
J_L_SHOULDER, J_R_SHOULDER = 16, 17
J_L_ELBOW, J_R_ELBOW = 18, 19
J_L_WRIST, J_R_WRIST = 20, 21


def rodrigues(rotvec: np.ndarray) -> np.ndarray:
    """Convert 3D axis-angle vector into 3x3 rotation matrix."""
    theta = float(np.linalg.norm(rotvec))
    if theta < 1e-10:
        return np.eye(3, dtype=np.float64)
    k = rotvec / theta
    K = np.array([
        [0.0, -k[2], k[1]],
        [k[2], 0.0, -k[0]],
        [-k[1], k[0], 0.0],
    ], dtype=np.float64)
    return np.eye(3) + math.sin(theta) * K + (1.0 - math.cos(theta)) * (K @ K)


def build_apose_rotvecs() -> np.ndarray:
    """Natural relaxed standing A-pose (arms 30 deg down, slight elbow & stance)."""
    rv = np.zeros((55, 3), dtype=np.float64)
    rv[J_L_COLLAR] = [0.0, 0.0, -math.radians(4.0)]
    rv[J_R_COLLAR] = [0.0, 0.0, +math.radians(4.0)]
    rv[J_L_SHOULDER] = [0.0, 0.0, -math.radians(30.0)]
    rv[J_R_SHOULDER] = [0.0, 0.0, +math.radians(30.0)]
    rv[J_L_ELBOW] = [0.0, -math.radians(8.0), 0.0]
    rv[J_R_ELBOW] = [0.0, +math.radians(8.0), 0.0]
    rv[J_L_HIP] = [0.0, 0.0, +math.radians(2.2)]
    rv[J_R_HIP] = [0.0, 0.0, -math.radians(2.2)]
    rv[J_L_ANKLE] = [0.0, 0.0, -math.radians(2.2)]
    rv[J_R_ANKLE] = [0.0, 0.0, +math.radians(2.2)]
    return rv


def smplx_forward_lbs(
    smplx_data: dict,
    betas: np.ndarray,
    rotvecs: np.ndarray,
    xy_scale: tuple[float, float] = (1.0, 1.0),
    height_scale: float = 1.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Pure numpy SMPL-X LBS forward pass -> (vertices (10475,3), joints (55,3)), y_min=0."""
    v_shaped = smplx_data["v_template"] + smplx_data["shapedirs10"] @ betas
    J = smplx_data["J_regressor"] @ v_shaped

    R_local = np.stack([rodrigues(rv) for rv in rotvecs], axis=0)  # (55, 3, 3)
    pose_feat = (R_local[1:] - np.eye(3))[..., :].reshape(-1)  # 54 * 9 = 486
    v_posed = v_shaped + smplx_data["posedirs"] @ pose_feat

    parents = smplx_data["parents"]
    G = np.zeros((55, 4, 4), dtype=np.float64)
    G[0, :3, :3] = R_local[0]
    G[0, :3, 3] = J[0]
    G[0, 3, 3] = 1.0
    for i in range(1, 55):
        p = int(parents[i])
        T_rel = np.eye(4, dtype=np.float64)
        T_rel[:3, :3] = R_local[i]
        T_rel[:3, 3] = J[i] - J[p]
        G[i] = G[p] @ T_rel

    J_posed = G[:, :3, 3].copy()

    G_rel = G.copy()
    for i in range(55):
        G_rel[i, :3, 3] -= G[i, :3, :3] @ J[i]

    # Blend 4x4 matrices per vertex
    W = smplx_data["weights"]  # (10475, 55)
    T_v = np.einsum("vj,jkl->vkl", W, G_rel)  # (10475, 4, 4)
    v_homo = np.concatenate([v_posed, np.ones((len(v_posed), 1))], axis=1)
    v_out = np.einsum("vkl,vl->vk", T_v, v_homo)[:, :3]

    # Apply target height and subtle cross-section calibration
    v_out[:, 0] *= xy_scale[0]
    v_out[:, 2] *= xy_scale[1]
    v_out[:, 1] *= height_scale
    J_posed[:, 0] *= xy_scale[0]
    J_posed[:, 2] *= xy_scale[1]
    J_posed[:, 1] *= height_scale

    y_min = float(v_out[:, 1].min())
    v_out[:, 1] -= y_min
    J_posed[:, 1] -= y_min
    return v_out, J_posed


def closed_mesh_volume_m3(verts: np.ndarray, faces: np.ndarray) -> float:
    v0 = verts[faces[:, 0]]
    v1 = verts[faces[:, 1]]
    v2 = verts[faces[:, 2]]
    return abs(float(np.sum(np.einsum("ij,ij->i", v0, np.cross(v1, v2))) / 6.0))


def section_perimeter_cm(
    verts: np.ndarray,
    faces: np.ndarray,
    y_plane: float,
    torso_mask: np.ndarray,
) -> float:
    """Pure numpy horizontal cross-section perimeter (cm) restricted to torso vertices."""
    y = verts[:, 1]
    total_m = 0.0
    for a, b, c in faces:
        if not (torso_mask[a] and torso_mask[b] and torso_mask[c]):
            continue
        ya, yb, yc = y[a] - y_plane, y[b] - y_plane, y[c] - y_plane
        pts = []
        for i0, d0, i1, d1 in ((a, ya, b, yb), (b, yb, c, yc), (c, yc, a, ya)):
            if (d0 >= 0.0 and d1 < 0.0) or (d0 < 0.0 and d1 >= 0.0):
                t = d0 / (d0 - d1 + 1e-18)
                pts.append(verts[i0] + t * (verts[i1] - verts[i0]))
        if len(pts) == 2:
            total_m += float(np.linalg.norm(pts[1] - pts[0]))
    return total_m * 100.0


def measure_avatar(verts: np.ndarray, joints: np.ndarray, faces: np.ndarray, torso_mask: np.ndarray) -> dict[str, float]:
    height_cm = float((verts[:, 1].max() - verts[:, 1].min()) * 100.0)
    weight_kg = closed_mesh_volume_m3(verts, faces) * 1015.0
    chest_y = float(0.55 * joints[J_SPINE3, 1] + 0.45 * joints[J_SPINE2, 1])
    waist_y = float(joints[J_SPINE1, 1] + 0.015)
    hip_y = float(0.5 * (joints[J_PELVIS, 1] + joints[J_L_HIP, 1]) - 0.020)
    chest_cm = section_perimeter_cm(verts, faces, chest_y, torso_mask)
    waist_cm = section_perimeter_cm(verts, faces, waist_y, torso_mask)
    hip_cm = section_perimeter_cm(verts, faces, hip_y, torso_mask)
    return {
        "height_cm": height_cm,
        "weight_kg": weight_kg,
        "chest_cm": chest_cm,
        "waist_cm": waist_cm,
        "hip_cm": hip_cm,
        "chest_y": chest_y,
        "waist_y": waist_y,
        "hip_y": hip_y,
    }


def fit_smplx_to_measurements(
    smplx_data: dict,
    rotvecs: np.ndarray,
    target_height_cm: float,
    target_weight_kg: float,
    target_chest_cm: float,
    target_waist_cm: float,
    target_hip_cm: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict]:
    """Optimize betas[:8] + global scale so height, weight, chest, waist, hip match targets."""
    faces = smplx_data["faces"]
    W = smplx_data["weights"]
    arm_w = W[:, [J_L_SHOULDER, J_R_SHOULDER, J_L_ELBOW, J_R_ELBOW, J_L_WRIST, J_R_WRIST]].sum(axis=1)
    torso_mask = arm_w < 0.25

    betas = np.zeros(10, dtype=np.float64)
    # Initialize height scale from rest height
    v0, j0 = smplx_forward_lbs(smplx_data, betas, rotvecs)
    h_scale = (target_height_cm / 100.0) / float(v0[:, 1].max() - v0[:, 1].min())

    def eval_loss(b: np.ndarray, hs: float, xy_s: tuple[float, float] = (1.0, 1.0)):
        v, j = smplx_forward_lbs(smplx_data, b, rotvecs, xy_scale=xy_s, height_scale=hs)
        m = measure_avatar(v, j, faces, torso_mask)
        err = np.array([
            (m["chest_cm"] - target_chest_cm),
            (m["waist_cm"] - target_waist_cm),
            (m["hip_cm"] - target_hip_cm),
            1.4 * (m["weight_kg"] - target_weight_kg),
        ])
        return float(np.sum(err * err)), err, m, v, j

    # Damped finite-difference Gauss-Newton on betas[:8]
    for _ in range(10):
        # Update height scale first so height stays exact
        v_cur, _ = smplx_forward_lbs(smplx_data, betas, rotvecs)
        h_scale = (target_height_cm / 100.0) / float(v_cur[:, 1].max() - v_cur[:, 1].min())
        loss0, err0, m0, _, _ = eval_loss(betas, h_scale)
        J_jac = np.zeros((4, 8), dtype=np.float64)
        eps = 0.08
        for k in range(8):
            bk = betas.copy()
            bk[k] += eps
            _, errk, _, _, _ = eval_loss(bk, h_scale)
            J_jac[:, k] = (errk - err0) / eps
        # Solve (J^T J + lam I) db = -J^T err0
        A = J_jac.T @ J_jac + 1.5 * np.eye(8)
        g = J_jac.T @ err0
        db = -np.linalg.solve(A, g)
        # Line search with clamping [-3.0, 3.0]
        for step in (1.0, 0.5, 0.25):
            cand = betas.copy()
            cand[:8] = np.clip(betas[:8] + step * db, -3.0, 3.0)
            l_cand, _, _, _, _ = eval_loss(cand, h_scale)
            if l_cand < loss0:
                betas = cand
                break

    # Final exact height & subtle overall girth fine-tune (within +-4%)
    v_cur, _ = smplx_forward_lbs(smplx_data, betas, rotvecs)
    h_scale = (target_height_cm / 100.0) / float(v_cur[:, 1].max() - v_cur[:, 1].min())
    _, _, m_pre, _, _ = eval_loss(betas, h_scale)
    mean_circ_ratio = np.mean([
        target_chest_cm / max(m_pre["chest_cm"], 1e-4),
        target_waist_cm / max(m_pre["waist_cm"], 1e-4),
        target_hip_cm / max(m_pre["hip_cm"], 1e-4),
    ])
    girth_s = float(np.clip(mean_circ_ratio, 0.94, 1.06))
    xy_scale = (girth_s, girth_s)

    v_final, j_final = smplx_forward_lbs(smplx_data, betas, rotvecs, xy_scale=xy_scale, height_scale=h_scale)
    m_final = measure_avatar(v_final, j_final, faces, torso_mask)
    return v_final, j_final, betas, m_final


# ---------------------------------------------------------------------------
# Mesh Slicing, Smoothing, Rim Thickening, and Unified-Layer UV / Textures
# ---------------------------------------------------------------------------
def compute_smooth_vertex_normals(verts: np.ndarray, faces: np.ndarray) -> np.ndarray:
    p0 = verts[faces[:, 0]]
    p1 = verts[faces[:, 1]]
    p2 = verts[faces[:, 2]]
    fn = np.cross(p1 - p0, p2 - p0)
    vn = np.zeros_like(verts, dtype=np.float64)
    np.add.at(vn, faces[:, 0], fn)
    np.add.at(vn, faces[:, 1], fn)
    np.add.at(vn, faces[:, 2], fn)
    lens = np.linalg.norm(vn, axis=1, keepdims=True)
    return np.where(lens > 1e-12, vn / np.maximum(lens, 1e-12), np.array([0.0, 1.0, 0.0]))


def compute_smooth_normals_welded(verts: np.ndarray, faces: np.ndarray) -> np.ndarray:
    keys = np.round(verts, 6)
    kmap: dict[tuple, int] = {}
    v2w = np.empty(len(verts), dtype=np.int64)
    for i, k in enumerate(map(tuple, keys)):
        if k not in kmap:
            kmap[k] = len(kmap)
        v2w[i] = kmap[k]
    p0, p1, p2 = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    fn = np.cross(p1 - p0, p2 - p0)
    wn = np.zeros((len(kmap), 3), dtype=np.float64)
    wf = v2w[faces]
    np.add.at(wn, wf[:, 0], fn)
    np.add.at(wn, wf[:, 1], fn)
    np.add.at(wn, wf[:, 2], fn)
    lens = np.linalg.norm(wn, axis=1, keepdims=True)
    wn = np.where(lens > 1e-12, wn / np.maximum(lens, 1e-12), np.array([0.0, 1.0, 0.0]))
    return wn[v2w]


def slice_mesh_with_weights(
    verts: np.ndarray,
    faces: np.ndarray,
    weights: np.ndarray,
    scalar_fn,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Slice mesh keeping scalar_fn(verts, weights) >= 0; linearly interpolates verts and weights."""
    vals = scalar_fn(verts, weights)
    new_v = verts.tolist()
    new_w = weights.tolist()
    cache: dict[tuple[int, int], int] = {}

    def interp(i0: int, i1: int) -> int:
        key = (min(i0, i1), max(i0, i1))
        if key in cache:
            return cache[key]
        v0, v1 = vals[i0], vals[i1]
        t = float(np.clip(-v0 / (v1 - v0 + 1e-14), 0.0, 1.0))
        new_v.append((verts[i0] * (1.0 - t) + verts[i1] * t).tolist())
        new_w.append((weights[i0] * (1.0 - t) + weights[i1] * t).tolist())
        idx = len(new_v) - 1
        cache[key] = idx
        return idx

    kept = []
    for f in faces:
        a, b, c = int(f[0]), int(f[1]), int(f[2])
        ia, ib, ic = vals[a] >= -1e-7, vals[b] >= -1e-7, vals[c] >= -1e-7
        cnt = int(ia) + int(ib) + int(ic)
        if cnt == 3:
            kept.append([a, b, c])
        elif cnt == 0:
            continue
        elif cnt == 1:
            if ia:
                i0, o1, o2 = a, b, c
            elif ib:
                i0, o1, o2 = b, c, a
            else:
                i0, o1, o2 = c, a, b
            kept.append([i0, interp(i0, o1), interp(i0, o2)])
        else:
            if not ia:
                o0, i1, i2 = a, b, c
            elif not ib:
                o0, i1, i2 = b, c, a
            else:
                o0, i1, i2 = c, a, b
            p1, p2 = interp(i1, o0), interp(i2, o0)
            kept.append([i1, i2, p2])
            kept.append([i1, p2, p1])

    out_v = np.array(new_v, dtype=np.float64)
    out_w = np.array(new_w, dtype=np.float64)
    out_f = np.array(kept, dtype=np.int64)
    used = np.unique(out_f)
    remap = np.full(len(out_v), -1, dtype=np.int64)
    remap[used] = np.arange(len(used))
    return out_v[used], remap[out_f], out_w[used]


def laplacian_smooth_cloth(verts: np.ndarray, faces: np.ndarray, iters: int = 8, alpha: float = 0.40) -> np.ndarray:
    """Boundary-pinned Taubin-like cloth drape smoothing (prevents cuff/collar/hem shrinkage)."""
    edges = np.sort(np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    ec = Counter(map(tuple, edges))
    bnd_verts = {u for (a, b), c in ec.items() if c == 1 for u in (int(a), int(b))}
    adj: dict[int, set[int]] = defaultdict(set)
    for a, b, c in faces:
        adj[int(a)].update([int(b), int(c)])
        adj[int(b)].update([int(a), int(c)])
        adj[int(c)].update([int(a), int(b)])
    v = verts.copy()
    for _ in range(iters):
        for step_a in (alpha, -alpha * 0.85):
            nxt = v.copy()
            for i in range(len(v)):
                if i in bnd_verts:
                    continue
                nbrs = list(adj[i])
                if nbrs:
                    nxt[i] = v[i] + step_a * (v[nbrs].mean(axis=0) - v[i])
            v = nxt
    return v


def _nearest_same_facing_indices(
    verts: np.ndarray,
    normals: np.ndarray,
    ref_verts: np.ndarray,
    ref_normals: np.ndarray,
    min_dot: float = 0.65,
    max_dist: float = 0.035,
    chunk_size: int = 512,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Find nearest local reference vertex preferring same-facing normals (chunked to bound memory)."""
    n_verts = len(verts)
    nn_idx = np.empty(n_verts, dtype=np.int64)
    nn_dist = np.empty(n_verts, dtype=np.float64)
    nn_dot = np.empty(n_verts, dtype=np.float64)
    for start in range(0, n_verts, chunk_size):
        end = min(start + chunk_size, n_verts)
        diff = verts[start:end, None, :] - ref_verts[None, :, :]
        dists = np.linalg.norm(diff, axis=2)
        dots = normals[start:end] @ ref_normals.T
        score = np.where((dots > min_dot) & (dists < max_dist), dists, dists + 1.0)
        local_nn = np.argmin(score, axis=1)
        row_ar = np.arange(end - start)
        nn_idx[start:end] = local_nn
        nn_dist[start:end] = dists[row_ar, local_nn]
        nn_dot[start:end] = dots[row_ar, local_nn]
    return nn_idx, nn_dist, nn_dot


def enforce_min_clearance(
    verts: np.ndarray,
    normals: np.ndarray,
    ref_verts: np.ndarray,
    ref_normals: np.ndarray,
    min_clearance_m: float,
    min_dot: float = 0.65,
    max_dist: float = 0.035,
    faces: np.ndarray | None = None,
) -> np.ndarray:
    """Project any vertex whose signed distance to nearby same-facing ref_verts is < min_clearance_m."""
    out = verts.copy()
    for _ in range(5):
        cur_normals = compute_smooth_normals_welded(out, faces) if faces is not None else normals
        nn_idx, nn_dist, nn_dot = _nearest_same_facing_indices(
            out, cur_normals, ref_verts, ref_normals, min_dot=min_dot, max_dist=max_dist
        )
        rn = ref_normals[nn_idx]
        signed = np.einsum("ij,ij->i", out - ref_verts[nn_idx], rn)
        bad = (nn_dist < max_dist) & (nn_dot > min_dot) & (signed < min_clearance_m)
        if np.any(bad):
            out[bad] += rn[bad] * (min_clearance_m - signed[bad])[:, None]
        else:
            break
    return out


def compute_front_back_uv_topology(
    verts: np.ndarray,
    faces: np.ndarray,
    x_half: float = 0.65,
    y_max: float = 1.75,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Split triangles into Front vs Back UV halves (duplicating seam verts) -> (ov, ouv, of, vn)."""
    p0, p1, p2 = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    fn = np.cross(p1 - p0, p2 - p0)
    tri_z = (p0[:, 2] + p1[:, 2] + p2[:, 2]) / 3.0
    is_front = (fn[:, 2] >= -1e-7) | (tri_z > 0.015)

    out_v = []
    out_uv = []
    out_f = []
    cache: dict[tuple[int, bool], int] = {}

    def get_v(vi: int, front_side: bool) -> int:
        key = (vi, front_side)
        if key in cache:
            return cache[key]
        p = verts[vi]
        if front_side:
            u = 0.25 + (p[0] / (2.0 * x_half)) * 0.46
        else:
            u = 0.75 + (-p[0] / (2.0 * x_half)) * 0.46
        v = 0.02 + (p[1] / max(y_max, 1e-4)) * 0.96
        idx = len(out_v)
        out_v.append(p.tolist())
        out_uv.append([float(np.clip(u, 0.005, 0.995)), float(np.clip(v, 0.005, 0.995))])
        cache[key] = idx
        return idx

    for fi, (a, b, c) in enumerate(faces):
        fs = bool(is_front[fi])
        out_f.append([get_v(int(a), fs), get_v(int(b), fs), get_v(int(c), fs)])

    ov = np.array(out_v, dtype=np.float64)
    ouv = np.array(out_uv, dtype=np.float64)
    of = np.array(out_f, dtype=np.int64)
    vn = compute_smooth_normals_welded(ov, of)
    return ov, ouv, of, vn


def build_front_back_uv_mesh(
    verts: np.ndarray,
    faces: np.ndarray,
    material: trimesh.visual.material.PBRMaterial,
    x_half: float = 0.65,
    y_max: float = 1.75,
) -> trimesh.Trimesh:
    """Split triangles cleanly into Front vs Back halves, yielding crisp Front [0.02..0.48] & Back [0.52..0.98] UV."""
    ov, ouv, of, vn = compute_front_back_uv_topology(verts, faces, x_half=x_half, y_max=y_max)
    mesh = trimesh.Trimesh(vertices=ov, faces=of, process=False)
    mesh.visual = trimesh.visual.TextureVisuals(uv=ouv, material=material)
    mesh._cache["vertex_normals"] = vn
    return mesh


def apply_hair_crown_volume(
    verts: np.ndarray,
    faces: np.ndarray,
    joints: np.ndarray,
    weights: np.ndarray,
) -> np.ndarray:
    """Add subtle natural hair volume (+0..9 mm) on scalp/nape/temples while keeping face/eyes/neck untouched."""
    out = verts.copy()
    vn = compute_smooth_vertex_normals(verts, faces)
    neck_y = float(joints[J_NECK, 1])
    eye_y = float(0.5 * (joints[23, 1] + joints[24, 1]))
    w_head = weights[:, 15] if weights.shape[1] > 15 else np.zeros(len(verts))

    # Top crown + forehead bangs (above eyebrow line, smoothly ramping up)
    top_ramp = np.clip((verts[:, 1] - (eye_y + 0.020)) / 0.045, 0.0, 1.0)
    # Back hair & mullet nape (strictly behind z <= 0.005 and above neck + 4 cm)
    back_ramp = np.clip((0.005 - verts[:, 2]) / 0.035, 0.0, 1.0) * np.clip((verts[:, 1] - (neck_y + 0.040)) / 0.040, 0.0, 1.0)
    # Avoid ears around |x| > 0.072 & y in [eye_y - 0.035, eye_y + 0.015]
    near_ear = np.exp(-(((np.abs(verts[:, 0]) - 0.082) / 0.022) ** 2 + ((verts[:, 1] - (eye_y - 0.010)) / 0.028) ** 2))
    hair_w = np.clip(np.maximum(top_ramp, back_ramp * 0.85) * (1.0 - 0.85 * near_ear), 0.0, 1.0)
    hair_w *= np.clip((w_head - 0.55) / 0.35, 0.0, 1.0)

    out += vn * (hair_w * 0.009)[:, None]
    y_min = float(out[:, 1].min())
    out[:, 1] -= y_min
    return out


def generate_unified_body_texture(
    verts: np.ndarray,
    faces: np.ndarray,
    joints: np.ndarray,
    weights: np.ndarray,
    height_m: float,
    tex_size: int = 2048,
    multiview_dir: Path | None = None,
    baked_views_out: list[str] | None = None,
    body_bake_mode: str = "full",
) -> Image.Image:
    """Paint a unified, cohesive 2048x2048 full-body PBR texture (head/neck/torso/limbs/briefs/shoes)
    directly in the exact Front+Back UV atlas space so head & body share 100% one visual layer."""
    W = H = tex_size
    x_half = 0.65
    y_max = height_m

    # Base warm neutral studio skin tone
    img = np.zeros((H, W, 3), dtype=np.float64)
    # Build coordinate grids for Front (left half u in [0.02..0.48]) and Back (right half u in [0.52..0.98])
    px = np.arange(W, dtype=np.float64) + 0.5
    py = np.arange(H, dtype=np.float64) + 0.5
    u_grid, py_grid = np.meshgrid(px / W, py / H)
    v_grid = 1.0 - py_grid

    y_world = ((v_grid - 0.02) / 0.96) * y_max
    is_front_half = u_grid < 0.50
    x_world = np.where(
        is_front_half,
        ((u_grid - 0.25) / 0.46) * (2.0 * x_half),
        -((u_grid - 0.75) / 0.46) * (2.0 * x_half),
    )

    # Subtle realistic skin shading + vertical ambient gradient + micro-grain
    rng = np.random.default_rng(42)
    grain = rng.normal(0.0, 1.8, size=(H, W, 1))
    skin_base = np.array([218.0, 173.0, 148.0])
    # Subtle warm shadow near collarbone/neck & lower legs
    neck_y = float(joints[J_NECK, 1])
    head_y = float(joints[J_HEAD, 1])
    pelvis_y = float(joints[J_PELVIS, 1])
    lhip_y = float(joints[J_L_HIP, 1])

    img[:, :, :] = skin_base + grain
    # Slight collarbone/neck shading
    neck_band = np.exp(-((y_world - (neck_y + 0.015)) / 0.032) ** 2) * (np.abs(x_world) < 0.11)
    img -= neck_band[:, :, None] * np.array([14.0, 13.0, 12.0])

    # Fitted dark-charcoal athletic briefs on pelvis (underneath pants)
    brief_top = pelvis_y + 0.035
    brief_bot = lhip_y - 0.095
    in_brief = (y_world <= brief_top) & (y_world >= brief_bot) & (np.abs(x_world) < 0.23)
    img[in_brief] = np.array([38.0, 44.0, 56.0]) + grain[in_brief] * 0.6

    # Clean athletic sneakers on feet (y <= 0.088 m)
    shoe_top = 0.088
    in_shoe = (y_world <= shoe_top) & (np.abs(x_world) < 0.28)
    img[in_shoe] = np.array([32.0, 36.0, 46.0]) + grain[in_shoe] * 0.5
    in_sole = (y_world <= 0.022) & (np.abs(x_world) < 0.28)
    img[in_sole] = np.array([225.0, 228.0, 232.0])

    # Hair & cohesive facial features on the exact SMPL-X head landmarks (same skin layer!)
    l_eye = joints[J_L_SHOULDER + 7]  # 23 L_Eye
    r_eye = joints[J_L_SHOULDER + 8]  # 24 R_Eye
    eye_y = float(0.5 * (l_eye[1] + r_eye[1]))
    eye_dx = float(abs(l_eye[0] - r_eye[0]) * 0.5)
    head_top = float(y_max)

    # Back half head: full dark hair down to nape (neck_y + 0.04)
    back_hair = (~is_front_half) & (y_world >= neck_y + 0.045) & (np.abs(x_world) < 0.12)
    img[back_hair] = np.array([34.0, 30.0, 29.0]) + grain[back_hair] * 1.1

    # Front half head: natural short textured bangs/crown above forehead + sideburns
    forehead_y = eye_y + 0.028
    crown_curve = forehead_y + 0.015 * np.cos(np.clip(x_world / 0.075, -1.0, 1.0) * math.pi * 0.5)
    # Side hair temples
    front_top_hair = is_front_half & (y_world >= crown_curve) & (np.abs(x_world) < 0.12)
    front_side_hair = is_front_half & (y_world >= eye_y - 0.015) & (y_world < crown_curve) & (np.abs(x_world) > 0.068) & (np.abs(x_world) < 0.11)
    front_hair = front_top_hair | front_side_hair
    img[front_hair] = np.array([34.0, 30.0, 29.0]) + grain[front_hair] * 1.1
    # Subtle hair strand streaks
    strand = np.sin(x_world * 380.0 + y_world * 90.0) * 4.5
    hair_all = back_hair | front_hair
    img[hair_all] += strand[hair_all, None]

    # Facial details in Front half (soft eyebrows, eyes, nose bridge shade, lips)
    # Eyebrows
    for sx in (-1.0, 1.0):
        ex = sx * eye_dx
        ey_brow = eye_y + 0.017
        brow_m = is_front_half & (np.abs(x_world - ex) < 0.017) & (np.abs(y_world - ey_brow) < 0.0038)
        img[brow_m] = np.array([56.0, 44.0, 39.0])
        # Eye whites & iris
        sclera_m = is_front_half & (((x_world - ex) / 0.011) ** 2 + ((y_world - eye_y) / 0.0055) ** 2 <= 1.0)
        img[sclera_m] = np.array([232.0, 228.0, 224.0])
        iris_m = is_front_half & (((x_world - ex) / 0.0058) ** 2 + ((y_world - eye_y) / 0.0052) ** 2 <= 1.0)
        img[iris_m] = np.array([42.0, 32.0, 26.0])

    # Subtle nose bridge & nostrils shadow
    nose_y = eye_y - 0.032
    nose_shad = np.where(
        is_front_half,
        np.exp(-((x_world / 0.012) ** 2 + ((y_world - nose_y) / 0.018) ** 2)),
        0.0,
    )
    img -= nose_shad[:, :, None] * np.array([16.0, 14.0, 12.0])

    # Natural lips
    mouth_y = eye_y - 0.064
    lip_m = is_front_half & (((x_world / 0.021) ** 2 + ((y_world - mouth_y) / 0.0055) ** 2) <= 1.0)
    img[lip_m] = np.array([172.0, 110.0, 102.0])
    lip_line = is_front_half & (np.abs(x_world) < 0.019) & (np.abs(y_world - mouth_y) < 0.0014)
    img[lip_line] = np.array([118.0, 68.0, 64.0])

    if multiview_dir is not None and multiview_dir.is_dir():
        ov, ouv, of, vn = compute_front_back_uv_topology(verts, faces, x_half=x_half, y_max=height_m)
        img, baked_views = bake_multiview_onto_atlas(
            base_atlas=img,
            uv_verts=ov,
            uv_coords=ouv,
            uv_faces=of,
            uv_normals=vn,
            raw_verts=verts,
            raw_faces=faces,
            joints=joints,
            weights=weights,
            height_m=height_m,
            multiview_dir=multiview_dir,
            body_bake_mode=body_bake_mode,
        )
        if baked_views_out is not None:
            baked_views_out.extend(baked_views)

    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))


def generate_garment_texture(kind: str, tex_size: int = 1024) -> Image.Image:
    """Create crisp 1024x1024 woven fabric texture with front/back details matching Front+Back UV."""
    W = H = tex_size
    rng = np.random.default_rng(hash(kind) & 0xFFFFFFFF)
    px = np.arange(W, dtype=np.float64) + 0.5
    py = np.arange(H, dtype=np.float64) + 0.5
    u_g, py_g = np.meshgrid(px / W, py / H)
    v_g = 1.0 - py_g
    is_front = u_g < 0.50

    # Fine textile weave pattern
    weave = (np.sin(px[None, :] * 1.1) * np.sin(py[:, None] * 1.1)) * 4.5 + rng.normal(0, 2.0, (H, W))

    if kind == "tee_white":
        base = np.array([238.0, 240.0, 243.0])
        img = base[None, None, :] + weave[:, :, None] * 0.65
        # Subtle minimalist monochrome geometric chest print on front
        bar1 = is_front & (np.abs(u_g - 0.25) < 0.022) & (v_g > 0.722) & (v_g < 0.730)
        bar2 = is_front & (np.abs(u_g - 0.25) < 0.015) & (v_g > 0.708) & (v_g < 0.715)
        img[bar1] = np.array([36.0, 56.0, 96.0])
        img[bar2] = np.array([62.0, 84.0, 122.0])
    elif kind == "longsleeve_charcoal":
        base = np.array([44.0, 48.0, 56.0])
        img = base[None, None, :] + weave[:, :, None]
    elif kind == "jeans_navy":
        base = np.array([38.0, 58.0, 94.0])
        twill = (np.sin((px[None, :] + py[:, None]) * 0.9)) * 5.0 + rng.normal(0, 2.5, (H, W))
        img = base[None, None, :] + twill[:, :, None]
        # Subtle denim stitching near waistband
        stitch = (v_g > 0.55) & (v_g < 0.575)
        img[stitch] *= 0.92
    elif kind == "chino_khaki":
        base = np.array([186.0, 162.0, 126.0])
        img = base[None, None, :] + weave[:, :, None] * 0.9
    elif kind == "jacket_navy":
        base = np.array([28.0, 42.0, 72.0])
        img = base[None, None, :] + weave[:, :, None] * 1.1
    elif kind == "pullover_gray":
        base = np.array([182.0, 188.0, 196.0])
        img = base[None, None, :] + weave[:, :, None] * 1.1
        # Subtle ribbed hem near bottom edge
        rib = (v_g < 0.505) & (v_g > 0.475)
        img[rib] *= 0.93
    else:
        img = np.full((H, W, 3), 200.0)

    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))


def build_garment_from_body(
    body_verts: np.ndarray,
    body_normals: np.ndarray,
    body_faces: np.ndarray,
    weights: np.ndarray,
    scalar_fn,
    offset_fn,
    tex_kind: str,
    mat_name: str,
    smooth_iters: int = 8,
    min_body_clearance_m: float = 0.0050,
    layer1_refs: list[tuple[np.ndarray, np.ndarray]] | None = None,
    min_l1_clearance_m: float = 0.0050,
    x_half: float = 0.65,
    y_max: float = 1.75,
    garment_photos: tuple[Path | None, Path | None] = (None, None),
    baked_flag_out: list[bool] | None = None,
) -> trimesh.Trimesh:
    """Slice customized A-pose SMPL-X body with scalar_fn, drape-smooth with boundary pinning,
    offset outward by offset_fn, enforce hard inter-layer clearance, and wrap with UV+NORMAL."""
    gv, gf, gw = slice_mesh_with_weights(body_verts, body_faces, weights, scalar_fn)
    gv_smooth = laplacian_smooth_cloth(gv, gf, iters=smooth_iters, alpha=0.40)
    gv_blend = 0.72 * gv_smooth + 0.28 * gv
    gnorm = compute_smooth_normals_welded(gv_blend, gf)
    offsets = offset_fn(gv_blend, gw)
    gv_out = gv_blend + gnorm * offsets[:, None]

    # Direct origin clearance along unsmoothed body normal before surface-to-surface projection
    orig_norm = compute_smooth_normals_welded(gv, gf)
    d_orig = np.einsum("ij,ij->i", gv_out - gv, orig_norm)
    orig_bad = d_orig < min_body_clearance_m
    if np.any(orig_bad):
        gv_out[orig_bad] += orig_norm[orig_bad] * (min_body_clearance_m - d_orig[orig_bad])[:, None]

    gv_out = enforce_min_clearance(gv_out, gnorm, body_verts, body_normals, min_body_clearance_m, faces=gf)
    if layer1_refs:
        for ref_v, ref_n in layer1_refs:
            gv_out = enforce_min_clearance(gv_out, gnorm, ref_v, ref_n, min_l1_clearance_m, faces=gf)

    ov, ouv, of, vn = compute_front_back_uv_topology(gv_out, gf, x_half=x_half, y_max=y_max)
    tex_img = generate_garment_texture(tex_kind, tex_size=1024)
    front_photo, back_photo = garment_photos
    used_flatlay = (front_photo is not None) or (back_photo is not None)
    if used_flatlay:
        tex_img = bake_flatlay_garment_texture(tex_img, ouv, of, front_photo, back_photo)
    if baked_flag_out is not None:
        baked_flag_out.append(used_flatlay)

    mat = trimesh.visual.material.PBRMaterial(
        name=mat_name,
        baseColorTexture=tex_img,
        baseColorFactor=[1.0, 1.0, 1.0, 1.0],
        roughnessFactor=0.86,
        metallicFactor=0.0,
        doubleSided=True,
    )
    mesh = trimesh.Trimesh(vertices=ov, faces=of, process=False)
    mesh.visual = trimesh.visual.TextureVisuals(uv=ouv, material=mat)
    mesh._cache["vertex_normals"] = vn
    return mesh


def verify_layer_clearance(
    inner_verts: np.ndarray,
    outer_verts: np.ndarray,
    inner_normals: np.ndarray,
    outer_normals: np.ndarray,
    label: str,
    min_dot: float = 0.65,
    max_dist: float = 0.035,
) -> float:
    """Compute signed clearance (mm) along nearby same-facing inner surface normal."""
    nn_idx, nn_dist, nn_dot = _nearest_same_facing_indices(
        outer_verts, outer_normals, inner_verts, inner_normals, min_dot=min_dot, max_dist=max_dist
    )
    nearest_vecs = outer_verts - inner_verts[nn_idx]
    signed_mm = np.einsum("ij,ij->i", nearest_vecs, inner_normals[nn_idx]) * 1000.0
    valid = (nn_dist < max_dist) & (nn_dot > min_dot)
    vals = signed_mm[valid] if np.any(valid) else signed_mm
    min_mm = float(vals.min())
    p05_mm = float(np.percentile(vals, 5))
    med_mm = float(np.median(vals))
    print(f"   Clearance [{label}]: signed_min={min_mm:.2f} mm, p05={p05_mm:.2f} mm, median={med_mm:.2f} mm (checked {int(valid.sum())}/{len(outer_verts)} overlapping verts)")
    return min_mm


# ---------------------------------------------------------------------------
# Smooth Phong Software Renderer for 4-State Layered Preview
# ---------------------------------------------------------------------------
def render_ortho_smooth(
    meshes: list[trimesh.Trimesh],
    cam_pos: np.ndarray,
    target: np.ndarray,
    up_vec: np.ndarray,
    half_extent: float,
    img_w: int = 440,
    img_h: int = 620,
    bg_rgb: tuple[int, int, int] = (241, 245, 249),
) -> Image.Image:
    fwd = target - cam_pos
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, up_vec)
    right /= np.linalg.norm(right)
    true_up = np.cross(right, fwd)

    color_buf = np.full((img_h, img_w, 3), bg_rgb, dtype=np.float64)
    z_buf = np.full((img_h, img_w), np.inf, dtype=np.float64)
    light_dir = (-fwd * 0.72 + true_up * 0.52 + right * 0.45)
    light_dir /= np.linalg.norm(light_dir)

    for mesh in meshes:
        v = mesh.vertices.astype(np.float64)
        f = mesh.faces.astype(np.int64)
        vn = np.asarray(
            mesh._cache["vertex_normals"] if "vertex_normals" in mesh._cache else compute_smooth_vertex_normals(v, f),
            dtype=np.float64,
        )
        tex = np.array(mesh.visual.material.baseColorTexture.convert("RGB"), dtype=np.float64)
        th, tw = tex.shape[:2]
        uv = mesh.visual.uv.astype(np.float64)

        rel = v - target
        x_cam = rel @ right
        y_cam = rel @ true_up
        z_cam = (v - cam_pos) @ fwd
        scale = min(img_w, img_h) * 0.5 / half_extent
        px = x_cam * scale + (img_w - 1) * 0.5
        py = -y_cam * scale + (img_h - 1) * 0.5

        x0, x1, x2 = px[f[:, 0]], px[f[:, 1]], px[f[:, 2]]
        y0, y1, y2 = py[f[:, 0]], py[f[:, 1]], py[f[:, 2]]
        z0, z1, z2 = z_cam[f[:, 0]], z_cam[f[:, 1]], z_cam[f[:, 2]]
        n0, n1, n2 = vn[f[:, 0]], vn[f[:, 1]], vn[f[:, 2]]

        rx0 = np.floor(np.minimum(np.minimum(x0, x1), x2)).astype(int)
        rx1 = np.ceil(np.maximum(np.maximum(x0, x1), x2)).astype(int)
        ry0 = np.floor(np.minimum(np.minimum(y0, y1), y2)).astype(int)
        ry1 = np.ceil(np.maximum(np.maximum(y0, y1), y2)).astype(int)

        min_x = np.clip(rx0, 0, img_w - 1)
        max_x = np.clip(rx1, 0, img_w - 1)
        min_y = np.clip(ry0, 0, img_h - 1)
        max_y = np.clip(ry1, 0, img_h - 1)

        area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
        on_screen = (rx1 >= 0) & (rx0 < img_w) & (ry1 >= 0) & (ry0 < img_h) & (z0 > 0.05) & (z1 > 0.05) & (z2 > 0.05)
        valid_tri = np.where(on_screen & (np.abs(area) > 1e-4))[0]

        for ti in valid_tri:
            ix0, ix1 = min_x[ti], max_x[ti]
            iy0, iy1 = min_y[ti], max_y[ti]
            if ix1 < ix0 or iy1 < iy0:
                continue
            gx, gy = np.meshgrid(np.arange(ix0, ix1 + 1), np.arange(iy0, iy1 + 1))
            gx_f = gx.astype(np.float64) + 0.5
            gy_f = gy.astype(np.float64) + 0.5
            inv_a = 1.0 / area[ti]
            w0 = ((x1[ti] - gx_f) * (y2[ti] - gy_f) - (y1[ti] - gy_f) * (x2[ti] - gx_f)) * inv_a
            w1 = ((x2[ti] - gx_f) * (y0[ti] - gy_f) - (y2[ti] - gy_f) * (x0[ti] - gx_f)) * inv_a
            w2 = 1.0 - w0 - w1
            inside = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
            if not np.any(inside):
                continue
            ys_idx, xs_idx = np.where(inside)
            py_s = iy0 + ys_idx
            px_s = ix0 + xs_idx
            ww0 = w0[ys_idx, xs_idx]
            ww1 = w1[ys_idx, xs_idx]
            ww2 = w2[ys_idx, xs_idx]
            z_s = ww0 * z0[ti] + ww1 * z1[ti] + ww2 * z2[ti]
            closer = z_s < z_buf[py_s, px_s]
            if not np.any(closer):
                continue
            py_c = py_s[closer]
            px_c = px_s[closer]
            z_buf[py_c, px_c] = z_s[closer]

            cw0 = ww0[closer, None]
            cw1 = ww1[closer, None]
            cw2 = ww2[closer, None]
            npix = cw0 * n0[ti] + cw1 * n1[ti] + cw2 * n2[ti]
            npix /= np.linalg.norm(npix, axis=1, keepdims=True) + 1e-12
            ndotl = np.clip(np.abs(npix @ light_dir), 0.22, 1.0)
            shade = (0.48 + 0.52 * ndotl)[:, None]

            u0, u1, u2 = uv[f[ti, 0]], uv[f[ti, 1]], uv[f[ti, 2]]
            upix = cw0 * u0 + cw1 * u1 + cw2 * u2
            tx = np.clip(upix[:, 0] * (tw - 1), 0, tw - 1.001)
            ty = np.clip((1.0 - upix[:, 1]) * (th - 1), 0, th - 1.001)
            x_i = tx.astype(int)
            y_i = ty.astype(int)
            fx = (tx - x_i)[:, None]
            fy = (ty - y_i)[:, None]
            col_s = (
                (1 - fx) * (1 - fy) * tex[y_i, x_i]
                + fx * (1 - fy) * tex[y_i, x_i + 1]
                + (1 - fx) * fy * tex[y_i + 1, x_i]
                + fx * fy * tex[y_i + 1, x_i + 1]
            )
            color_buf[py_c, px_c] = np.clip(col_s * shade, 0, 255)

    return Image.fromarray(color_buf.astype(np.uint8))


def main() -> None:
    ap = argparse.ArgumentParser(description="Build measurement-driven SMPL-X A-pose body + 2-layer garments.")
    ap.add_argument("--smplx-npz", type=Path, default=DEFAULT_SMPLX_NPZ)
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--height-cm", type=float, default=175.0)
    ap.add_argument("--weight-kg", type=float, default=65.0)
    ap.add_argument("--chest-cm", type=float, default=94.0)
    ap.add_argument("--waist-cm", type=float, default=78.0)
    ap.add_argument("--hip-cm", type=float, default=94.0)
    ap.add_argument("--multiview-dir", type=Path, default=None)
    ap.add_argument("--scanned-head-dir", type=Path, default=None)
    ap.add_argument("--garments-dir", type=Path, default=None)
    ap.add_argument("--body-bake-mode", choices=["full", "head_skin"], default="full")
    args = ap.parse_args()

    out_dir = args.out_dir
    render_dir = out_dir / "renders"
    out_dir.mkdir(parents=True, exist_ok=True)
    render_dir.mkdir(parents=True, exist_ok=True)

    print("1) Loading SMPL-X model...")
    npz = np.load(str(args.smplx_npz), allow_pickle=True)
    smplx_data = {
        "v_template": npz["v_template"].astype(np.float64),
        "faces": npz["f"].astype(np.int64),
        "shapedirs10": npz["shapedirs"][:, :, :10].astype(np.float64),
        "posedirs": npz["posedirs"].astype(np.float64),
        "J_regressor": npz["J_regressor"].astype(np.float64),
        "parents": npz["kintree_table"][0].astype(np.int64),
        "weights": npz["weights"].astype(np.float64),
    }

    rotvecs = build_apose_rotvecs()
    print(
        f"2) Fitting body to targets: height={args.height_cm}cm, weight={args.weight_kg}kg, "
        f"chest={args.chest_cm}cm, waist={args.waist_cm}cm, hip={args.hip_cm}cm"
    )
    body_verts, joints, betas, meas = fit_smplx_to_measurements(
        smplx_data,
        rotvecs,
        args.height_cm,
        args.weight_kg,
        args.chest_cm,
        args.waist_cm,
        args.hip_cm,
    )
    print(
        f"   Measured fit: height={meas['height_cm']:.2f}cm, weight={meas['weight_kg']:.2f}kg, "
        f"chest={meas['chest_cm']:.2f}cm, waist={meas['waist_cm']:.2f}cm, hip={meas['hip_cm']:.2f}cm"
    )

    body_faces = smplx_data["faces"]
    weights = smplx_data["weights"]
    if args.scanned_head_dir is None and args.multiview_dir is not None and args.multiview_dir.is_dir() and args.body_bake_mode == "head_skin":
        body_verts = apply_hair_crown_volume(body_verts, body_faces, joints, weights)
    height_m = float(body_verts[:, 1].max() - body_verts[:, 1].min())

    baked_views: list[str] = []
    person_glb = out_dir / "person-001.glb"
    if args.scanned_head_dir is not None:
        print(f"3) Grafting V9 2DGS scanned head ({args.scanned_head_dir}) onto 4K 168cm-spec body & exporting person-001.glb...")
        default_crown = REPO_ROOT / "local-data" / "capture-me" / "head" / "frames" / "crown.jpg"
        body_trimmed_mesh, head_v9_mesh, graft_meta = graft_v9_head_onto_smplx_body(
            args.scanned_head_dir,
            body_verts,
            body_faces,
            joints,
            height_m,
            build_front_back_uv_mesh_fn=build_front_back_uv_mesh,
            body_tex_size=4096,
            crown_photo_path=default_crown if default_crown.is_file() else None,
        )
        raw_person_glb = out_dir / "_raw_person-001.glb"
        raw_person_glb.write_bytes(trimesh.Scene([body_trimmed_mesh, head_v9_mesh]).export(file_type="glb"))
        strip_file(str(raw_person_glb), str(person_glb))
        raw_person_glb.unlink(missing_ok=True)
        person_render_meshes = [body_trimmed_mesh, head_v9_mesh]
        baked_views = ["v9_2dgs_head"]
        person_source = "smplx-measurements+v9-2dgs-head"
        print(f"   Grafted V9 head ({graft_meta['head_faces']} faces) onto 4K body -> {person_glb.name} ({person_glb.stat().st_size / 1e6:.2f} MB)")
    else:
        print("3) Generating unified 2048x2048 full-body PBR texture & exporting person-001.glb...")
        body_tex = generate_unified_body_texture(
            body_verts, body_faces, joints, weights, height_m, tex_size=2048,
            multiview_dir=args.multiview_dir, baked_views_out=baked_views,
            body_bake_mode=args.body_bake_mode,
        )
        if baked_views:
            print(f"   Baked multi-view photos ({len(baked_views)} views): {', '.join(baked_views)}")
        elif args.multiview_dir is not None:
            print(f"   Warning: no valid views found under {args.multiview_dir}; kept unified baseline texture.")
        body_mat = trimesh.visual.material.PBRMaterial(
            name="person_unified_mat",
            baseColorTexture=body_tex,
            baseColorFactor=[1.0, 1.0, 1.0, 1.0],
            roughnessFactor=0.82,
            metallicFactor=0.0,
            doubleSided=True,
        )
        body_mesh = build_front_back_uv_mesh(body_verts, body_faces, body_mat, x_half=0.65, y_max=height_m)
        person_glb.write_bytes(trimesh.Scene([body_mesh]).export(file_type="glb"))
        person_render_meshes = [body_mesh]
        person_source = "smplx-measurements+multiview-bake" if baked_views else "smplx-measurements"

    # Anatomical boundaries anchored on fitted SMPL-X joints
    waist_y = float(joints[J_SPINE1, 1] + 0.015)
    hip_hem_y = float(joints[J_PELVIS, 1] - 0.100)
    ankle_y = float(joints[J_L_ANKLE, 1] + 0.015)
    neck_y = float(joints[J_NECK, 1])
    collar_y = float(0.5 * (joints[J_NECK, 1] + joints[J_SPINE3, 1]) + 0.012)

    # Joint weight helper columns
    W_ELBOW = weights[:, [J_L_ELBOW, J_R_ELBOW]].sum(axis=1)
    W_WRIST = weights[:, [J_L_WRIST, J_R_WRIST]].sum(axis=1)
    W_HANDS = weights[:, 25:55].sum(axis=1) if weights.shape[1] > 25 else np.zeros(len(weights))
    W_ARM_DISTAL = W_ELBOW + W_WRIST + W_HANDS
    W_ARM_ALL = weights[:, [J_L_SHOULDER, J_R_SHOULDER]].sum(axis=1) + W_ARM_DISTAL
    W_UPPER_BODY = weights[:, [J_SPINE1, J_SPINE2, J_SPINE3, J_L_COLLAR, J_R_COLLAR, J_L_SHOULDER, J_R_SHOULDER, J_L_ELBOW, J_R_ELBOW, J_L_WRIST, J_R_WRIST]].sum(axis=1)
    W_LOWER_BODY = weights[:, [J_PELVIS, J_L_HIP, J_R_HIP, J_L_KNEE, J_R_KNEE, J_L_ANKLE, J_R_ANKLE]].sum(axis=1)

    def upper_garment_fn(long_sleeve: bool = False, wide_collar: float = 0.0, open_front: bool = False):
        def fn(v: np.ndarray, w: np.ndarray) -> np.ndarray:
            w_elb = w[:, [J_L_ELBOW, J_R_ELBOW]].sum(axis=1)
            w_wri = w[:, [J_L_WRIST, J_R_WRIST]].sum(axis=1)
            w_hnd = w[:, 25:55].sum(axis=1) if w.shape[1] > 25 else np.zeros(len(w))
            w_arm_dist = w_elb + w_wri + w_hnd
            w_neck_head = w[:, [J_NECK, J_HEAD]].sum(axis=1)

            # Bottom hem neatly covering hip/waistband (~5 cm above crotch fold)
            s_bot = v[:, 1] - (hip_hem_y - 0.010)
            # Full-shoulder crew-neck / collar cut: scoop only around neck center, keep full shoulder cap covered
            collar_center_y = neck_y - 0.012
            front_w = np.clip((v[:, 2] + 0.010) / 0.060, 0.0, 1.0)
            x_ratio = np.clip(np.abs(v[:, 0]) / (0.082 + wide_collar), 0.0, 1.0)
            scoop = (1.0 - x_ratio ** 2) * (0.044 + wide_collar * 0.8) * front_w
            shoulder_lift = 0.080 * np.clip((np.abs(v[:, 0]) - 0.068) / 0.042, 0.0, 1.0)
            s_top = (collar_center_y + shoulder_lift - scoop) - v[:, 1]
            # Exclude neck/head skin dominance
            s_neck = 0.32 - w_neck_head
            if long_sleeve:
                s_sleeve = 0.25 - (w_wri * 0.65 + w_hnd)
            else:
                # Cut mid-upper-arm cleanly above elbow
                s_sleeve = 0.22 - w_arm_dist

            res = np.minimum(np.minimum(s_bot, s_top), np.minimum(s_neck, s_sleeve))
            if open_front:
                # Open front placket revealing Layer 1 tee on front chest (z > 0.005)
                open_half_w = 0.042 + 0.026 * np.clip((v[:, 1] - hip_hem_y) / (neck_y - hip_hem_y + 1e-4), 0.0, 1.0)
                front_mask = np.clip((v[:, 2] - 0.005) / 0.025, 0.0, 1.0)
                s_placket = np.abs(v[:, 0]) - open_half_w * front_mask
                # Only apply placket cut on front half (z > 0.005)
                s_placket = np.where(v[:, 2] > 0.005, s_placket, 1.0)
                res = np.minimum(res, s_placket)
            return res
        return fn

    def pants_fn(v: np.ndarray, w: np.ndarray) -> np.ndarray:
        w_hnd = w[:, 25:55].sum(axis=1) if w.shape[1] > 25 else np.zeros(len(w))
        w_arm = w[:, [J_L_COLLAR, J_R_COLLAR, J_L_SHOULDER, J_R_SHOULDER, J_L_ELBOW, J_R_ELBOW, J_L_WRIST, J_R_WRIST]].sum(axis=1) + w_hnd
        w_lower = w[:, [J_PELVIS, J_L_HIP, J_R_HIP, J_L_KNEE, J_R_KNEE, J_L_ANKLE, J_R_ANKLE, J_SPINE1]].sum(axis=1)
        s_top = (waist_y + 0.015) - v[:, 1]
        s_bot = v[:, 1] - ankle_y
        s_no_arm = 0.05 - w_arm
        s_lower = w_lower - 0.50
        return np.minimum(np.minimum(s_top, s_bot), np.minimum(s_no_arm, s_lower))

    def offset_layer1_top(v: np.ndarray, w: np.ndarray) -> np.ndarray:
        # Base 7.0 mm, gentle ease up to 10.0 mm at waist/hem so it drapes cleanly over pants waistband
        hem_ease = 0.0030 * np.clip(1.0 - (v[:, 1] - hip_hem_y) / 0.18, 0.0, 1.0)
        return np.full(len(v), 0.0070) + hem_ease

    def offset_layer1_pants(v: np.ndarray, w: np.ndarray) -> np.ndarray:
        # 9.0 mm on legs, tapering smoothly across hip-hem/waist zone to 4.5 mm so top hem drapes outside
        waist_tuck = 0.0045 * np.clip((v[:, 1] - (hip_hem_y - 0.04)) / max(waist_y - (hip_hem_y - 0.04), 0.05), 0.0, 1.0)
        return np.full(len(v), 0.0090) - waist_tuck

    def offset_layer2_outer(base_mm: float = 0.0145):
        def fn(v: np.ndarray, w: np.ndarray) -> np.ndarray:
            hem_ease = 0.0025 * np.clip(1.0 - (v[:, 1] - hip_hem_y) / 0.22, 0.0, 1.0)
            return np.full(len(v), base_mm) + hem_ease
        return fn

    specs = [
        dict(
            asset_id="top-001", file="top-001.glb", display_name="白色印花短袖",
            slot="inner_top", layer=1, covers_slots=[], tags=["white", "casual", "print"],
            fn=upper_garment_fn(long_sleeve=False, wide_collar=0.0, open_front=False),
            off=offset_layer1_top, tex="tee_white", smooth=8, min_body=0.0050,
        ),
        dict(
            asset_id="top-002", file="top-002.glb", display_name="炭黑打底长袖",
            slot="inner_top", layer=1, covers_slots=[], tags=["dark", "casual", "long_sleeve"],
            fn=upper_garment_fn(long_sleeve=True, wide_collar=0.0, open_front=False),
            off=offset_layer1_top, tex="longsleeve_charcoal", smooth=8, min_body=0.0050,
        ),
        dict(
            asset_id="bottom-001", file="bottom-001.glb", display_name="深蓝修身牛仔裤",
            slot="bottom", layer=1, covers_slots=[], tags=["dark", "blue", "jeans", "casual"],
            fn=pants_fn, off=offset_layer1_pants, tex="jeans_navy", smooth=8, min_body=0.0040,
        ),
        dict(
            asset_id="bottom-002", file="bottom-002.glb", display_name="卡其休闲长裤",
            slot="bottom", layer=1, covers_slots=[], tags=["khaki", "casual", "chino"],
            fn=pants_fn, off=offset_layer1_pants, tex="chino_khaki", smooth=8, min_body=0.0040,
        ),
        dict(
            asset_id="outer-001", file="outer-001.glb", display_name="藏青开衫夹克",
            slot="outerwear", layer=2, covers_slots=["inner_top"], tags=["dark", "blue", "jacket", "outerwear"],
            fn=upper_garment_fn(long_sleeve=True, wide_collar=0.010, open_front=True),
            off=offset_layer2_outer(0.0145), tex="jacket_navy", smooth=8, min_body=0.0125,
        ),
        dict(
            asset_id="outer-002", file="outer-002.glb", display_name="浅灰套头卫衣",
            slot="outerwear", layer=2, covers_slots=["inner_top"], tags=["white", "gray", "hoodie", "outerwear"],
            fn=upper_garment_fn(long_sleeve=True, wide_collar=0.014, open_front=False),
            off=offset_layer2_outer(0.0155), tex="pullover_gray", smooth=8, min_body=0.0125,
        ),
    ]

    print("4) Building 6 layered garments & verifying inter-layer clearances...")
    garments_dir = args.garments_dir
    if garments_dir is None and args.multiview_dir is not None:
        auto_gdir = args.multiview_dir / "garments"
        if auto_gdir.is_dir():
            garments_dir = auto_gdir
    baked_garments: list[str] = []
    body_normals = compute_smooth_vertex_normals(body_verts, body_faces)
    built_meshes: dict[str, list[trimesh.Trimesh]] = {"person-001": person_render_meshes}
    manifest_assets = [
        {
            "asset_type": "person",
            "asset_id": "person-001",
            "relative_file": "person-001.glb",
            "source": person_source,
            "slot": "body",
            "layer": 0,
            "covers_slots": [],
        }
    ]
    for sp in specs:
        l1_refs = None
        if sp["layer"] == 2:
            l1_refs = [
                (built_meshes["top-001"].vertices, np.asarray(built_meshes["top-001"]._cache["vertex_normals"], dtype=np.float64)),
                (built_meshes["top-002"].vertices, np.asarray(built_meshes["top-002"]._cache["vertex_normals"], dtype=np.float64)),
            ]
        g_photos = resolve_garment_photos(garments_dir, sp["asset_id"])
        g_baked_flags: list[bool] = []
        gmesh = build_garment_from_body(
            body_verts, body_normals, body_faces, weights,
            sp["fn"], sp["off"], sp["tex"], f"{sp['asset_id']}_mat",
            smooth_iters=sp["smooth"],
            min_body_clearance_m=sp["min_body"],
            layer1_refs=l1_refs,
            min_l1_clearance_m=0.0050,
            x_half=0.65, y_max=height_m,
            garment_photos=g_photos,
            baked_flag_out=g_baked_flags,
        )
        used_real_garment = bool(g_baked_flags and g_baked_flags[0])
        if used_real_garment:
            baked_garments.append(sp["asset_id"])
        gpath = out_dir / sp["file"]
        gpath.write_bytes(trimesh.Scene([gmesh]).export(file_type="glb"))
        built_meshes[sp["asset_id"]] = gmesh
        gnorm = np.asarray(gmesh._cache["vertex_normals"], dtype=np.float64)
        min_body_mm = verify_layer_clearance(body_verts, gmesh.vertices, body_normals, gnorm, f"{sp['asset_id']}(L{sp['layer']}) vs Body")
        if min_body_mm <= 0.0:
            raise RuntimeError(f"{sp['asset_id']} clipped body: min={min_body_mm:.2f} mm")
        if sp["layer"] == 2:
            t1n = np.asarray(built_meshes["top-001"]._cache["vertex_normals"], dtype=np.float64)
            t2n = np.asarray(built_meshes["top-002"]._cache["vertex_normals"], dtype=np.float64)
            c1 = verify_layer_clearance(built_meshes["top-001"].vertices, gmesh.vertices, t1n, gnorm, f"{sp['asset_id']}(L2) vs top-001(L1)")
            c2 = verify_layer_clearance(built_meshes["top-002"].vertices, gmesh.vertices, t2n, gnorm, f"{sp['asset_id']}(L2) vs top-002(L1)")
            if min(c1, c2) <= 0.5:
                raise RuntimeError(f"{sp['asset_id']} L2 clearance too small: {min(c1, c2):.2f} mm")

        manifest_assets.append({
            "asset_type": "garment",
            "asset_id": sp["asset_id"],
            "relative_file": sp["file"],
            "source": "real-garment-flatlay" if used_real_garment else "layered-smplx-template",
            "display_name": sp["display_name"],
            "tags": sp["tags"],
            "available": True,
            "slot": sp["slot"],
            "layer": sp["layer"],
            "covers_slots": sp["covers_slots"],
        })

    manifest = {
        "schema_version": 1,
        "person_id": "person-001",
        "catalog_version": "fullbody-layered-01",
        "pose_id": "apose-001",
        "body_measurements": {
            "target": {
                "height_cm": args.height_cm,
                "weight_kg": args.weight_kg,
                "chest_cm": args.chest_cm,
                "waist_cm": args.waist_cm,
                "hip_cm": args.hip_cm,
            },
            "measured": {k: round(v, 2) for k, v in meas.items() if k in ("height_cm", "weight_kg", "chest_cm", "waist_cm", "hip_cm")},
        },
        "assets": manifest_assets,
    }
    mpath = out_dir / "manifest.json"
    mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Write validation summary
    val_records = []
    d_hash = hashlib.sha256()
    d_hash.update(json.dumps(manifest, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    for a in sorted(manifest_assets, key=lambda x: x["relative_file"]):
        p = out_dir / a["relative_file"]
        raw = p.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        d_hash.update(a["relative_file"].encode("utf-8"))
        d_hash.update(sha.encode("ascii"))
        val_records.append({"asset_id": a["asset_id"], "relative_file": a["relative_file"], "size_bytes": len(raw), "sha256": sha})
    (out_dir / "validation-report.json").write_text(
        json.dumps(
            {
                "catalog_version": "fullbody-layered-01",
                "content_digest": d_hash.hexdigest(),
                "baked_views": baked_views,
                "baked_garments": baked_garments,
                "assets": val_records,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("5) Rendering 4-state layered demo preview...")
    states = [
        ("1. Customized A-Pose Body", ["person-001"]),
        ("2. Layer 1: Tee + Jeans", ["person-001", "bottom-001", "top-001"]),
        ("3. L2 Open Jacket over L1 Tee", ["person-001", "bottom-001", "top-001", "outer-001"]),
        ("4. L2 Pullover over L1 Long-Sleeve", ["person-001", "bottom-002", "top-002", "outer-002"]),
    ]
    pw, ph = 380, 560
    sheet = Image.new("RGB", (pw * 4, ph * 2), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    tgt = np.array([0.0, height_m * 0.50, 0.0])
    for ci, (title, keys) in enumerate(states):
        mlist: list[trimesh.Trimesh] = []
        for k in keys:
            item = built_meshes[k]
            if isinstance(item, list):
                mlist.extend(item)
            else:
                mlist.append(item)
        im_f = render_ortho_smooth(mlist, np.array([0.0, height_m * 0.50, 3.0]), tgt, np.array([0.0, 1.0, 0.0]), height_m * 0.56, pw, ph)
        im_34 = render_ortho_smooth(mlist, np.array([2.1, height_m * 0.54, 2.2]), tgt, np.array([0.0, 1.0, 0.0]), height_m * 0.56, pw, ph)
        sheet.paste(im_f, (ci * pw, 0))
        sheet.paste(im_34, (ci * pw, ph))
        draw.rectangle([ci * pw + 8, 8, (ci + 1) * pw - 8, 34], fill=(15, 23, 42))
        draw.text((ci * pw + 16, 14), title + " (Front)", fill=(255, 255, 255))
        draw.rectangle([ci * pw + 8, ph + 8, (ci + 1) * pw - 8, ph + 34], fill=(15, 23, 42))
        draw.text((ci * pw + 16, ph + 14), title + " (3/4 Side)", fill=(255, 255, 255))

    preview_path = render_dir / "layered_demo_4states.png"
    sheet.save(preview_path)
    print(f"   Saved {preview_path}")

    if baked_views:
        views_6 = [
            ("1. Baked Front", np.array([0.0, height_m * 0.50, 3.0]), np.array([0.0, height_m * 0.50, 0.0]), height_m * 0.56),
            ("2. Baked Back", np.array([0.0, height_m * 0.50, -3.0]), np.array([0.0, height_m * 0.50, 0.0]), height_m * 0.56),
            ("3. Baked Left (+X)", np.array([3.0, height_m * 0.50, 0.0]), np.array([0.0, height_m * 0.50, 0.0]), height_m * 0.56),
            ("4. Baked Right (-X)", np.array([-3.0, height_m * 0.50, 0.0]), np.array([0.0, height_m * 0.50, 0.0]), height_m * 0.56),
            ("5. Baked Face Closeup", np.array([0.0, height_m - 0.14, 1.4]), np.array([0.0, height_m - 0.14, 0.0]), 0.24),
            ("6. Baked Crown Top", np.array([0.0, height_m + 1.2, 0.35]), np.array([0.0, height_m - 0.06, 0.0]), 0.28),
        ]
        pw6, ph6 = 360, 520
        sheet6 = Image.new("RGB", (pw6 * 3, ph6 * 2), (255, 255, 255))
        draw6 = ImageDraw.Draw(sheet6)
        for idx, (label, cpos, ctgt, hext) in enumerate(views_6):
            im6 = render_ortho_smooth(person_render_meshes, cpos, ctgt, np.array([0.0, 1.0, 0.0]), hext, pw6, ph6)
            cx6, cy6 = (idx % 3) * pw6, (idx // 3) * ph6
            sheet6.paste(im6, (cx6, cy6))
            draw6.rectangle([cx6 + 8, cy6 + 8, cx6 + pw6 - 8, cy6 + 34], fill=(15, 23, 42))
            draw6.text((cx6 + 14, cy6 + 14), label, fill=(255, 255, 255))
        real6_path = render_dir / "real_person_6views.png"
        sheet6.save(real6_path)
        print(f"   Saved {real6_path}")

    print("DONE!")


if __name__ == "__main__":
    main()
