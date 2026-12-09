# -*- coding: utf-8 -*-
"""Asset inspection & generalized automatic semantic region detection (Feature A)."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from scipy.ndimage import binary_dilation
import trimesh

from harmonization._mesh_utils import (
    compute_welded_smooth_normals,
    extract_boundary_loops_and_edges,
    rasterize_soft_vertex_mask,
    sample_uv_colors,
    texture_laplacian_energy,
)
from harmonization.color_science import srgb_to_lab
from harmonization.config import (
    AvatarSubmesh,
    HarmonizationConfig,
    HeadBodyAssets,
    RegionMask,
    SemanticRegions,
)


def _decode_submesh(name: str, tm: trimesh.Trimesh, max_normal_size: int = 2048) -> AvatarSubmesh:
    verts = np.asarray(tm.vertices, dtype=np.float64)
    faces = np.asarray(tm.faces, dtype=np.int64)
    raw_vn = getattr(tm, "vertex_normals", None)
    if raw_vn is not None and len(raw_vn) == len(verts):
        normals = np.asarray(raw_vn, dtype=np.float64).copy()
        n_len = np.linalg.norm(normals, axis=1, keepdims=True)
        bad_n = (~np.isfinite(n_len[:, 0])) | (n_len[:, 0] < 1e-6)
        if np.any(bad_n):
            normals = compute_welded_smooth_normals(verts, faces)
        else:
            normals /= np.maximum(n_len, 1e-12)
    else:
        normals = compute_welded_smooth_normals(verts, faces)
    uv = getattr(tm.visual, "uv", None)
    if uv is None or len(uv) != len(verts):
        uv_arr = np.zeros((len(verts), 2), dtype=np.float64)
    else:
        uv_arr = np.asarray(uv, dtype=np.float64).copy()

    mat = getattr(tm.visual, "material", None)
    albedo_img = getattr(mat, "baseColorTexture", None) if mat is not None else None
    if albedo_img is None and mat is not None:
        albedo_img = getattr(mat, "image", None)
    if albedo_img is None:
        factor = getattr(mat, "baseColorFactor", None) if mat is not None else None
        if factor is not None and len(factor) >= 3:
            rgb = tuple(int(np.clip(c, 0.0, 1.0) * 255) if max(factor[:3]) <= 1.0 else int(c) for c in factor[:3])
        else:
            rgb = (180, 180, 180)
        albedo_img = Image.new("RGB", (256, 256), rgb)
    albedo_rgb = np.asarray(albedo_img.convert("RGB"), dtype=np.float64)

    norm_img = getattr(mat, "normalTexture", None) if mat is not None else None
    normal_rgb: np.ndarray | None = None
    if norm_img is not None:
        n_rgb_img = norm_img.convert("RGB")
        if max_normal_size > 0 and max(n_rgb_img.size) > max_normal_size:
            n_rgb_img = n_rgb_img.resize((max_normal_size, max_normal_size), Image.Resampling.LANCZOS)
        normal_rgb = np.asarray(n_rgb_img, dtype=np.float64)

    roughness = getattr(mat, "roughnessFactor", None)
    metallic = getattr(mat, "metallicFactor", None)
    base_factor = getattr(mat, "baseColorFactor", None)
    mat_params = {
        "name": str(getattr(mat, "name", name) or name),
        "roughnessFactor": float(roughness) if roughness is not None else 0.80,
        "metallicFactor": float(metallic) if metallic is not None else 0.0,
        "baseColorFactor": [float(x) for x in base_factor] if base_factor is not None else [1.0, 1.0, 1.0, 1.0],
        "doubleSided": bool(getattr(mat, "doubleSided", True)),
        "has_normal_texture": normal_rgb is not None,
    }

    return AvatarSubmesh(
        name=name,
        role="extra",
        vertices=verts,
        faces=faces,
        vertex_normals=normals,
        uv=uv_arr,
        albedo_rgb=albedo_rgb,
        normal_rgb=normal_rgb,
        material_params=mat_params,
        source_mesh=tm,
    )


def _split_unified_mesh_by_neck_waist(unified: AvatarSubmesh) -> tuple[AvatarSubmesh, AvatarSubmesh]:
    """Fallback when input GLB contains a single merged mesh: locate neck waist top-down & split cleanly."""
    v, f, uv = unified.vertices, unified.faces, unified.uv
    y_min, y_max = float(v[:, 1].min()), float(v[:, 1].max())
    span = max(y_max - y_min, 1e-4)
    # Locate neck waist in top 8%..28% of standing avatar height
    best_y = y_max - 0.16 * span
    best_w = 1e9
    step = span / 120.0
    head_max_w = 0.0
    past_crown = False
    for k in range(5, 40):
        yy = y_max - k * step
        m = (v[:, 1] >= yy - step * 0.7) & (v[:, 1] <= yy + step * 0.7)
        if int(m.sum()) < 20:
            continue
        w = float(v[m, 0].max() - v[m, 0].min())
        if not past_crown and w > head_max_w:
            head_max_w = w
        if head_max_w > 1e-4 and w < 0.85 * head_max_w:
            past_crown = True
        if past_crown and w < best_w:
            best_w = w
            best_y = yy

    tri_y = v[f, 1].mean(axis=1)
    head_f_idx = np.where(tri_y >= best_y)[0]
    body_f_idx = np.where(tri_y < best_y)[0]

    def _subset(sub_faces: np.ndarray, role: str, name: str) -> AvatarSubmesh:
        used, inv = np.unique(sub_faces.ravel(), return_inverse=True)
        sv = v[used].copy()
        sf = inv.reshape(-1, 3).astype(np.int64)
        suv = uv[used].copy()
        sn = compute_welded_smooth_normals(sv, sf)
        return AvatarSubmesh(
            name=name,
            role=role,
            vertices=sv,
            faces=sf,
            vertex_normals=sn,
            uv=suv,
            albedo_rgb=unified.albedo_rgb.copy(),
            normal_rgb=unified.normal_rgb.copy() if unified.normal_rgb is not None else None,
            material_params=dict(unified.material_params),
            source_mesh=unified.source_mesh,
        )

    return _subset(f[head_f_idx], "head", f"{unified.name}_head"), _subset(f[body_f_idx], "body", f"{unified.name}_body")


def analyze_head_body_assets(
    head_or_avatar_glb: Path | str,
    body_glb: Path | str | None = None,
    config: HarmonizationConfig | None = None,
) -> HeadBodyAssets:
    """Load and audit single multi-part avatar GLB or separate head + body GLBs without hardcoded names."""
    cfg = config or HarmonizationConfig()
    primary_path = Path(head_or_avatar_glb)

    if body_glb is not None:
        head_sc = trimesh.load(str(primary_path), force="scene")
        body_sc = trimesh.load(str(body_glb), force="scene")
        head_subs = [_decode_submesh(k, g, cfg.max_normal_size) for k, g in head_sc.geometry.items() if len(g.faces) > 0]
        body_subs = [_decode_submesh(k, g, cfg.max_normal_size) for k, g in body_sc.geometry.items() if len(g.faces) > 0]
        if not head_subs or not body_subs:
            raise ValueError("输入的 head 或 body GLB 不包含有效网格")
        head_sub = max(head_subs, key=lambda s: float(s.vertices[:, 1].max()) if len(s.vertices) else -1e9)
        body_sub = max(body_subs, key=lambda s: len(s.faces))
        head_sub.role = "head"
        body_sub.role = "body"
        extras = [s for s in head_subs + body_subs if s is not head_sub and s is not body_sub]
        layout = "dual_glb"
    else:
        sc = trimesh.load(str(primary_path), force="scene")
        subs = [_decode_submesh(k, g, cfg.max_normal_size) for k, g in sc.geometry.items() if len(g.faces) > 0]
        if not subs:
            raise ValueError(f"输入 GLB 不包含有效网格：{primary_path}")
        if len(subs) == 1:
            head_sub, body_sub = _split_unified_mesh_by_neck_waist(subs[0])
            extras = []
            layout = "single_mesh_split"
        else:
            # Identify head and body dynamically via geometry span & vertical position (never hardcoded node names)
            subs_sorted = sorted(
                subs,
                key=lambda s: (float(s.vertices[:, 1].max()), -float(s.vertices[:, 1].min())),
                reverse=True,
            )
            head_sub = subs_sorted[0]
            body_sub = max(
                [s for s in subs if s is not head_sub],
                key=lambda s: (float(s.vertices[:, 1].max() - s.vertices[:, 1].min()), len(s.faces)),
            )
            head_sub.role = "head"
            body_sub.role = "body"
            extras = [s for s in subs if s is not head_sub and s is not body_sub]
            layout = "single_glb_split"

    def _submesh_audit(sub: AvatarSubmesh) -> dict[str, Any]:
        topo = extract_boundary_loops_and_edges(sub.vertices, sub.faces, cfg.seam_weld_precision_m)
        albedo_e = texture_laplacian_energy(sub.albedo_rgb)
        norm_e = texture_laplacian_energy(sub.normal_rgb) if sub.normal_rgb is not None else {"lap_mean": 0.0, "lap_p95": 0.0}
        return {
            "name": sub.name,
            "role": sub.role,
            "vertices": int(len(sub.vertices)),
            "faces": int(len(sub.faces)),
            "y_bounds": [round(float(sub.vertices[:, 1].min()), 4), round(float(sub.vertices[:, 1].max()), 4)],
            "albedo_shape": [int(sub.albedo_rgb.shape[1]), int(sub.albedo_rgb.shape[0])],
            "albedo_lap": albedo_e,
            "normal_shape": [int(sub.normal_rgb.shape[1]), int(sub.normal_rgb.shape[0])] if sub.normal_rgb is not None else None,
            "normal_lap": norm_e,
            "material": sub.material_params,
            "topology": {k: v for k, v in topo.items() if k != "boundary_vertex_indices"},
        }

    report = {
        "input_layout": layout,
        "head": _submesh_audit(head_sub),
        "body": _submesh_audit(body_sub),
        "extra_count": len(extras),
    }
    return HeadBodyAssets(
        head=head_sub,
        body=body_sub,
        extra_submeshes=extras,
        input_layout=layout,
        analysis_report=report,
    )


def _skin_likelihood_lab(lab: np.ndarray) -> np.ndarray:
    """Continuous skin probability [0,1] in CIELAB across diverse light-to-deep skin tones without RGB hardcoding."""
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    # Human skin occupies positive a* (redness) & positive b* (yellowness), moderate luminance
    w_L = np.clip((L - 22.0) / 14.0, 0.0, 1.0) * np.clip((90.0 - L) / 12.0, 0.0, 1.0)
    w_a = np.clip((a - 2.5) / 5.5, 0.0, 1.0) * np.clip((34.0 - a) / 8.0, 0.0, 1.0)
    w_b = np.clip((b - 2.0) / 6.0, 0.0, 1.0) * np.clip((40.0 - b) / 10.0, 0.0, 1.0)
    # Exclude vivid crimson lips (high a* relative to b*) and grey/blue denim cloth (low a* & b*<=3)
    w_ratio = np.clip(1.0 - np.maximum(a - b - 9.0, 0.0) / 8.0, 0.0, 1.0)
    return w_L * w_a * w_b * w_ratio


def _connected_mask_smooth(vertex_mask: np.ndarray, faces: np.ndarray, min_component_verts: int = 12) -> np.ndarray:
    """Remove tiny noisy specks in a boolean vertex mask using face adjacency."""
    n = len(vertex_mask)
    if int(vertex_mask.sum()) <= min_component_verts:
        return vertex_mask.copy()
    adj: list[list[int]] = [[] for _ in range(n)]
    active_f = faces[np.all(vertex_mask[faces], axis=1)]
    for a, b, c in active_f:
        ia, ib, ic = int(a), int(b), int(c)
        adj[ia].extend((ib, ic))
        adj[ib].extend((ia, ic))
        adj[ic].extend((ia, ib))
    visited = np.zeros(n, dtype=bool)
    out = np.zeros(n, dtype=bool)
    for idx in np.where(vertex_mask)[0]:
        if visited[idx]:
            continue
        comp: list[int] = []
        stack = [int(idx)]
        visited[idx] = True
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for nxt in adj[cur]:
                if not visited[nxt]:
                    visited[nxt] = True
                    stack.append(nxt)
        if len(comp) >= min_component_verts:
            out[comp] = True
    return out


def _erode_vertex_mask(mask: np.ndarray, faces: np.ndarray, iters: int = 1) -> np.ndarray:
    cur = mask.copy()
    for _ in range(max(0, iters)):
        touching_false = faces[np.any(~cur[faces], axis=1)]
        if len(touching_false):
            cur[touching_false.ravel()] = False
    return cur


def _dilate_vertex_mask(mask: np.ndarray, faces: np.ndarray, iters: int = 1) -> np.ndarray:
    cur = mask.copy()
    for _ in range(max(0, iters)):
        touching_true = faces[np.any(cur[faces], axis=1)]
        if len(touching_true):
            cur[touching_true.ravel()] = True
    return cur


def detect_semantic_regions(
    assets: HeadBodyAssets,
    config: HarmonizationConfig | None = None,
) -> SemanticRegions:
    """Detect head, face, hair, ears, neck, seam band, body skin, and clothing using relative geometry + LAB."""
    cfg = config or HarmonizationConfig()
    head, body = assets.head, assets.body
    Vh, Fh, nh, uvh = head.vertices, head.faces, head.vertex_normals, head.uv
    Vb, Fb, _nb, uvb = body.vertices, body.faces, body.vertex_normals, body.uv

    hh_tex, hw_tex = head.albedo_rgb.shape[:2]
    bh_tex, bw_tex = body.albedo_rgb.shape[:2]

    h_cols = sample_uv_colors(uvh, head.albedo_rgb)
    b_cols = sample_uv_colors(uvb, body.albedo_rgb)
    h_lab = srgb_to_lab(h_cols)
    b_lab = srgb_to_lab(b_cols)
    h_skin_prob = _skin_likelihood_lab(h_lab)
    b_skin_prob = _skin_likelihood_lab(b_lab)

    # 1. Scale-invariant anatomical landmarks from relative proportions & horizontal width profile
    y_crown = float(Vh[:, 1].max())
    y_head_bot = float(Vh[:, 1].min())
    y_body_min = float(Vb[:, 1].min())
    y_body_top = float(Vb[:, 1].max())
    total_height = max(y_crown - y_body_min, 1e-3)
    head_height = max(y_crown - y_head_bot, 0.12 * total_height)

    # Scan head height profile to find cranium widest y and neck waist y dynamically
    n_bins = 28
    ys = np.linspace(y_head_bot, y_crown, n_bins + 1)
    head_widest_y = y_head_bot + 0.55 * head_height
    head_max_w = 0.0
    neck_waist_y = y_head_bot + 0.08 * head_height
    neck_min_w = 1e9
    for k in range(n_bins):
        m = (Vh[:, 1] >= ys[k]) & (Vh[:, 1] <= ys[k + 1])
        if int(m.sum()) < 15:
            continue
        xw = float(Vh[m, 0].max() - Vh[m, 0].min())
        ymid = 0.5 * (ys[k] + ys[k + 1])
        if ymid > y_head_bot + 0.35 * head_height and xw > head_max_w:
            head_max_w = xw
            head_widest_y = ymid
        if ymid < y_head_bot + 0.40 * head_height and xw < neck_min_w:
            neck_min_w = xw
            neck_waist_y = ymid

    head_cx = float(np.median(Vh[:, 0]))
    head_cz = float(np.median(Vh[:, 2]))
    head_half_w = max(0.5 * head_max_w, 0.065)
    head_depth = max(float(Vh[:, 2].max() - Vh[:, 2].min()), 0.14)

    # Seam plane estimate (from overlap/proximity between head bottom & body top)
    y_seam_est = 0.5 * (max(y_head_bot, min(y_body_top, y_head_bot)) + y_head_bot)
    if abs(y_body_top - y_head_bot) < 0.06 * total_height:
        y_seam_est = 0.5 * (y_head_bot + y_body_top)

    # Estimate neck center & radius dynamically from pure-skin neck vertices (never skewed by nape hair)
    neck_band_skin = Vh[(Vh[:, 1] <= y_head_bot + 0.16 * head_height) & (h_skin_prob > 0.25)]
    neck_band_h = neck_band_skin if len(neck_band_skin) >= 20 else Vh[Vh[:, 1] <= y_head_bot + 0.16 * head_height]
    neck_cx = float(np.median(neck_band_h[:, 0])) if len(neck_band_h) else head_cx
    neck_cz = float(np.median(neck_band_h[:, 2])) if len(neck_band_h) else head_cz
    neck_rad = (
        float(np.percentile(np.hypot(neck_band_h[:, 0] - neck_cx, neck_band_h[:, 2] - neck_cz), 85))
        if len(neck_band_h) > 10
        else max(0.45 * head_half_w, 0.045)
    )

    # Estimate chin and shoulder landmarks
    front_face_pts = Vh[(Vh[:, 2] > head_cz + 0.18 * head_depth) & (h_skin_prob > 0.35)]
    y_chin_est = float(np.percentile(front_face_pts[:, 1], 8)) if len(front_face_pts) > 20 else y_head_bot + 0.24 * head_height
    y_shoulder_est = y_seam_est - 0.30 * head_height

    landmarks = {
        "y_crown": round(y_crown, 4),
        "y_head_widest": round(head_widest_y, 4),
        "y_chin_est": round(y_chin_est, 4),
        "y_neck_waist": round(neck_waist_y, 4),
        "y_seam_est": round(y_seam_est, 4),
        "y_shoulder_est": round(y_shoulder_est, 4),
        "head_height_m": round(head_height, 4),
        "total_height_m": round(total_height, 4),
        "head_half_width_m": round(head_half_w, 4),
        "neck_radius_m": round(neck_rad, 4),
        "neck_center_xz": [round(neck_cx, 4), round(neck_cz, 4)],
    }

    # 2. head_mask
    head_w = np.ones(len(Vh), dtype=np.float64)
    head_uv = rasterize_soft_vertex_mask(uvh, Fh, head_w, hh_tex, hw_tex, dilate_px=2, blur_sigma_px=1.0)
    head_mask = RegionMask(
        name="head_mask",
        texture_owner="head",
        vertex_mask=np.ones(len(Vh), dtype=bool),
        vertex_weights=head_w,
        uv_mask=head_uv,
        confidence=0.95 if assets.input_layout != "single_mesh_split" else 0.85,
        sample_count=int(len(Vh)),
        coverage_ratio=1.0,
        fallback_used=False,
        notes="Head submesh identified by vertical span & height profile",
    )

    # 3. ear_mask (lateral mid-head protrusions with warm skin tone)
    lat_dist = np.abs(Vh[:, 0] - head_cx)
    ear_raw = (
        (lat_dist > 0.68 * head_half_w)
        & (Vh[:, 1] >= y_chin_est - 0.04 * head_height)
        & (Vh[:, 1] <= head_widest_y + 0.14 * head_height)
        & (Vh[:, 2] >= head_cz - 0.35 * head_depth)
        & (Vh[:, 2] <= head_cz + 0.25 * head_depth)
        & (h_skin_prob > 0.28)
    )
    ear_v = _connected_mask_smooth(ear_raw, Fh, min_component_verts=6)
    ear_w = ear_v.astype(np.float64) * h_skin_prob
    ear_uv = rasterize_soft_vertex_mask(uvh, Fh, ear_w, hh_tex, hw_tex, dilate_px=2, blur_sigma_px=3.0)
    ear_mask = RegionMask(
        name="ear_mask",
        texture_owner="head",
        vertex_mask=ear_v,
        vertex_weights=ear_w,
        uv_mask=ear_uv,
        confidence=0.80 if int(ear_v.sum()) >= 25 else 0.45,
        sample_count=int(ear_v.sum()),
        coverage_ratio=float(ear_v.mean()),
        fallback_used=int(ear_v.sum()) < 25,
        notes="Lateral mid-head skin protrusions",
    )

    # 4. face_mask (front-facing skin below crown hair, excluding eyes/eyebrows/lips/hair)
    # Eyes & eyebrows sit in upper face (~0.48..0.68 of head_height from y_head_bot) with low L*
    rel_h_y = (Vh[:, 1] - y_head_bot) / head_height
    eye_band = (rel_h_y >= 0.44) & (rel_h_y <= 0.66) & (lat_dist < 0.55 * head_half_w) & (h_lab[:, 0] < 38.0)
    lip_band = (rel_h_y >= 0.24) & (rel_h_y <= 0.40) & (lat_dist < 0.26 * head_half_w) & (h_lab[:, 1] > h_lab[:, 2] + 6.0)
    front_facing = (nh[:, 2] > -0.10) & (Vh[:, 2] >= head_cz - 0.08 * head_depth)
    face_raw = (
        front_facing
        & (rel_h_y >= 0.18)
        & (rel_h_y <= 0.86)
        & (lat_dist <= 0.78 * head_half_w)
        & (h_skin_prob >= 0.30)
        & (~eye_band)
        & (~lip_band)
    )
    face_v = _connected_mask_smooth(face_raw, Fh, min_component_verts=15)
    if int(face_v.sum()) < 40:
        # Controlled fallback: broader frontal skin window
        face_v = front_facing & (rel_h_y >= 0.15) & (rel_h_y <= 0.85) & (h_lab[:, 0] > 32.0) & (h_lab[:, 1] > 2.5)
        face_fb = True
    else:
        face_fb = False
    face_w = face_v.astype(np.float64) * np.clip(h_skin_prob, 0.25, 1.0)
    face_uv = rasterize_soft_vertex_mask(uvh, Fh, face_w, hh_tex, hw_tex, dilate_px=3, blur_sigma_px=5.0)
    face_mask = RegionMask(
        name="face_mask",
        texture_owner="head",
        vertex_mask=face_v,
        vertex_weights=face_w,
        uv_mask=face_uv,
        confidence=0.88 if not face_fb and int(face_v.sum()) >= 120 else 0.55,
        sample_count=int(face_v.sum()),
        coverage_ratio=float(face_v.mean()),
        fallback_used=face_fb,
        notes="Frontal facial skin excluding eyes, brows, lips, and hairline",
    )

    # 5. hair_mask (strictly isolated from face, ears, and anterior neck so forehead never leaks)
    chroma_h = np.hypot(h_lab[:, 1], h_lab[:, 2])
    is_hair_col = (h_lab[:, 0] < 48.0) & (chroma_h < 18.0) & (h_skin_prob < 0.32)
    # Include specular top-crown hair highlights (neutral grey/white glare right on top crown, low chroma)
    is_crown_glare = (rel_h_y > 0.76) & (chroma_h < 12.0) & (h_lab[:, 0] < 80.0) & (h_skin_prob < 0.22)
    hair_zone = (
        (rel_h_y > 0.62)
        | (Vh[:, 2] < head_cz - 0.12 * head_depth)
        | ((lat_dist > 0.58 * head_half_w) & (rel_h_y > 0.38))
    )
    hair_cand = (is_hair_col | is_crown_glare) & hair_zone & (rel_h_y > 0.10)
    # Strict safety exclusion against dilated facial skin / eyes / ears / front neck
    protect_face = _dilate_vertex_mask(face_v | ear_v | eye_band | lip_band, Fh, iters=2)
    hair_v = _connected_mask_smooth(hair_cand & (~protect_face), Fh, min_component_verts=20)
    hair_v = _erode_vertex_mask(hair_v, Fh, iters=1)
    hair_w = hair_v.astype(np.float64)

    # Also build UV-space exclusion mask so zero pixels on face/forehead/ears can ever be touched
    hair_uv_raw = rasterize_soft_vertex_mask(uvh, Fh, hair_w, hh_tex, hw_tex, dilate_px=1, blur_sigma_px=2.5)
    protect_uv_v = (face_v | ear_v | eye_band | lip_band).astype(np.float64)
    protect_uv = rasterize_soft_vertex_mask(
        uvh, Fh, protect_uv_v, hh_tex, hw_tex, dilate_px=cfg.hair_face_exclusion_px, blur_sigma_px=3.0
    )
    hair_uv = np.clip(hair_uv_raw * (1.0 - np.clip(protect_uv * 1.4, 0.0, 1.0)), 0.0, 1.0)
    hair_mask = RegionMask(
        name="hair_mask",
        texture_owner="head",
        vertex_mask=hair_v,
        vertex_weights=hair_w,
        uv_mask=hair_uv,
        confidence=0.86 if int(hair_v.sum()) >= 80 else 0.40,
        sample_count=int(hair_v.sum()),
        coverage_ratio=float(hair_v.mean()),
        fallback_used=int(hair_v.sum()) < 80,
        notes="Crown/occiput/side hair isolated from dilated face, eye, and ear masks",
    )

    # 6. neck_mask (spans head lower neck + body upper neck skin)
    neck_band_m = cfg.seam_band_height_ratio * head_height * 1.6
    r_h_neck = np.hypot(Vh[:, 0] - neck_cx, Vh[:, 2] - neck_cz)
    r_b_neck = np.hypot(Vb[:, 0] - neck_cx, Vb[:, 2] - neck_cz)
    neck_h_v = (Vh[:, 1] <= y_seam_est + neck_band_m) & (r_h_neck <= 1.35 * neck_rad) & (~hair_v) & (h_skin_prob > 0.22)
    neck_b_v = (
        (Vb[:, 1] >= y_seam_est - neck_band_m)
        & (r_b_neck <= 1.38 * neck_rad)
        & ((b_skin_prob > 0.22) | (Vb[:, 1] >= y_seam_est - 0.025))
    )
    neck_all_v = np.concatenate([neck_h_v, neck_b_v])
    neck_all_w = np.concatenate([neck_h_v.astype(np.float64), neck_b_v.astype(np.float64)])
    neck_uv_h = rasterize_soft_vertex_mask(uvh, Fh, neck_h_v.astype(np.float64), hh_tex, hw_tex, dilate_px=3, blur_sigma_px=4.0)
    neck_uv_b = rasterize_soft_vertex_mask(uvb, Fb, neck_b_v.astype(np.float64), bh_tex, bw_tex, dilate_px=3, blur_sigma_px=4.0)
    neck_mask = RegionMask(
        name="neck_mask",
        texture_owner="both",
        vertex_mask=neck_all_v,
        vertex_weights=neck_all_w,
        uv_mask=neck_uv_h,
        uv_mask_body=neck_uv_b,
        confidence=0.90 if int(neck_h_v.sum()) >= 30 and int(neck_b_v.sum()) >= 20 else 0.55,
        sample_count=int(neck_all_v.sum()),
        coverage_ratio=float(neck_all_v.mean()),
        fallback_used=int(neck_b_v.sum()) < 20,
        notes="Anatomical neck zone across head bottom and body upper neck",
    )

    # 7. seam_band_mask (adaptive transition band centered at y_seam_est)
    band_m = max(cfg.seam_band_height_ratio * head_height, 0.018)
    dist_h_seam = np.abs(Vh[:, 1] - y_seam_est)
    dist_b_seam = np.abs(Vb[:, 1] - y_seam_est)
    seam_h_w = np.where((dist_h_seam <= band_m) & (r_h_neck <= 1.45 * neck_rad), np.cos(0.5 * math.pi * dist_h_seam / band_m) ** 2, 0.0)
    seam_b_w = np.where((dist_b_seam <= band_m) & (r_b_neck <= 1.45 * neck_rad), np.cos(0.5 * math.pi * dist_b_seam / band_m) ** 2, 0.0)
    seam_all_v = np.concatenate([seam_h_w > 0.05, seam_b_w > 0.05])
    seam_all_w = np.concatenate([seam_h_w, seam_b_w])
    seam_uv_h = rasterize_soft_vertex_mask(uvh, Fh, seam_h_w, hh_tex, hw_tex, dilate_px=3, blur_sigma_px=4.0)
    seam_uv_b = rasterize_soft_vertex_mask(uvb, Fb, seam_b_w, bh_tex, bw_tex, dilate_px=3, blur_sigma_px=4.0)
    seam_band_mask = RegionMask(
        name="seam_band_mask",
        texture_owner="both",
        vertex_mask=seam_all_v,
        vertex_weights=seam_all_w,
        uv_mask=seam_uv_h,
        uv_mask_body=seam_uv_b,
        confidence=0.92,
        sample_count=int(seam_all_v.sum()),
        coverage_ratio=float(seam_all_v.mean()),
        fallback_used=False,
        notes=f"Adaptive transition band +/-{band_m*1000:.1f} mm around y_seam={y_seam_est:.4f}",
    )

    # 8. body_skin_reference_mask (exposed skin on body mesh: lower neck rim + arms/hands; NEVER hardcoded x/y)
    # Exclude lower shoes/socks zone (bottom 15% of body height) and detect pure skin LAB probability
    rel_b_y = (Vb[:, 1] - y_body_min) / max(y_body_top - y_body_min, 1e-4)
    exposed_zone = (rel_b_y >= 0.38) & (~((Vb[:, 1] >= y_seam_est - 0.03) & (r_b_neck < 1.3 * neck_rad)))
    arms_or_skin_raw = exposed_zone & (b_skin_prob >= 0.45) & (b_lab[:, 0] >= 32.0) & (b_lab[:, 0] <= 84.0)
    # Keep reliable connected patches of exposed skin + upper neck skin rim
    arms_clean = _connected_mask_smooth(arms_or_skin_raw, Fb, min_component_verts=15)
    body_skin_v = arms_clean | (neck_b_v & (b_skin_prob >= 0.35))
    body_skin_w = body_skin_v.astype(np.float64) * np.clip(b_skin_prob, 0.20, 1.0)
    n_arm_skin = int(arms_clean.sum())
    n_tot_skin = int(body_skin_v.sum())
    body_skin_conf = min(1.0, n_tot_skin / max(float(cfg.min_body_skin_samples * 3), 1.0)) * (
        0.92 if n_arm_skin >= cfg.min_body_skin_samples else 0.42
    )
    body_skin_fb = n_tot_skin < cfg.min_body_skin_samples or body_skin_conf < cfg.skin_mask_confidence_threshold
    tex_scale = max(0.25, float(min(bh_tex, bw_tex)) / 2048.0)
    body_skin_uv = rasterize_soft_vertex_mask(
        uvb, Fb, body_skin_w, bh_tex, bw_tex, dilate_px=max(1, int(round(4 * tex_scale))), blur_sigma_px=max(1.0, 6.0 * tex_scale)
    )
    # Gate UV mask with texture-level skin likelihood so clothing borders never get tinted
    b_tex_skin = _skin_likelihood_lab(srgb_to_lab(body.albedo_rgb))
    body_skin_uv = body_skin_uv * np.clip((b_tex_skin - 0.10) / 0.30, 0.0, 1.0)

    body_skin_reference_mask = RegionMask(
        name="body_skin_reference_mask",
        texture_owner="body",
        vertex_mask=body_skin_v,
        vertex_weights=body_skin_w,
        uv_mask=body_skin_uv,
        confidence=body_skin_conf,
        sample_count=n_tot_skin,
        coverage_ratio=float(body_skin_v.mean()),
        fallback_used=body_skin_fb,
        notes=(
            "Exposed limb & lower-neck skin detected"
            if not body_skin_fb
            else f"Insufficient reliable exposed body skin ({n_tot_skin} verts < {cfg.min_body_skin_samples}); fallback armed"
        ),
    )

    # 9. clothing_mask (non-skin torso/legs on body mesh, excluding shoes & exposed skin)
    cloth_v = (~body_skin_v) & (~neck_b_v) & (rel_b_y >= 0.06)
    cloth_w = cloth_v.astype(np.float64)
    cloth_uv = rasterize_soft_vertex_mask(
        uvb, Fb, cloth_w, bh_tex, bw_tex, dilate_px=max(1, int(round(2 * tex_scale))), blur_sigma_px=max(1.0, 3.0 * tex_scale)
    )
    clothing_mask = RegionMask(
        name="clothing_mask",
        texture_owner="body",
        vertex_mask=cloth_v,
        vertex_weights=cloth_w,
        uv_mask=cloth_uv,
        confidence=0.90 if int(cloth_v.sum()) >= 50 else 0.50,
        sample_count=int(cloth_v.sum()),
        coverage_ratio=float(cloth_v.mean()),
        fallback_used=False,
        notes="Body garments / shoes excluded from skin color transfer",
    )

    return SemanticRegions(
        head_mask=head_mask,
        face_mask=face_mask,
        hair_mask=hair_mask,
        ear_mask=ear_mask,
        neck_mask=neck_mask,
        seam_band_mask=seam_band_mask,
        body_skin_reference_mask=body_skin_reference_mask,
        clothing_mask=clothing_mask,
        landmarks=landmarks,
    )
