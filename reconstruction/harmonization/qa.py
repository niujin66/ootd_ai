# -*- coding: utf-8 -*-
"""Automated quantitative QA metrics & deterministic 7-view visual regression renderer (Feature F)."""
from __future__ import annotations

import math
from pathlib import Path
import sys
from types import SimpleNamespace
from typing import Any

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import sobel
from scipy.spatial import cKDTree
import trimesh

RECON_DIR = Path(__file__).resolve().parents[1]
SERVER_DIR = RECON_DIR.parent / "server"
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from asset_validation import _check_geometry, _inspect_glb_container, _load_glb  # noqa: E402

from harmonization._mesh_utils import (
    extract_boundary_loops_and_edges,
    sample_uv_colors,
    texture_laplacian_energy,
)
from harmonization.color_science import ciede2000, srgb_to_lab
from harmonization.config import AvatarSubmesh, HeadBodyAssets, InterfaceInfo, SemanticRegions
from harmonization.seam_repair import _measure_seam_normal_angles, _sample_angular_lab_ring
from harmonization.skin_hair_material import build_head_skin_uv_mask, estimate_skin_color_difference


def evaluate_skin_consistency(
    before_assets: HeadBodyAssets,
    after_assets: HeadBodyAssets,
    regions: SemanticRegions,
) -> dict[str, Any]:
    """Compare head-body perceptual skin color consistency before and after harmonization."""
    h_mask_pre = build_head_skin_uv_mask(before_assets, regions)
    h_mask_post = build_head_skin_uv_mask(after_assets, regions)
    b_mask = (
        regions.body_skin_reference_mask.uv_mask
        if regions.body_skin_reference_mask.uv_mask is not None
        else np.zeros(before_assets.body.albedo_rgb.shape[:2], dtype=np.float64)
    )
    pre = estimate_skin_color_difference(before_assets.head.albedo_rgb, before_assets.body.albedo_rgb, h_mask_pre, b_mask)
    post = estimate_skin_color_difference(after_assets.head.albedo_rgb, after_assets.body.albedo_rgb, h_mask_post, b_mask)
    return {
        "before": pre,
        "after": post,
        "median_de2000_reduction": round(float(pre["median_de2000"] - post["median_de2000"]), 3),
        "p95_de2000_reduction": round(float(pre["p95_de2000"] - post["p95_de2000"]), 3),
        "head_skin_coverage": round(float(regions.face_mask.coverage_ratio), 4),
        "head_skin_confidence": round(float(regions.face_mask.confidence), 4),
        "body_skin_coverage": round(float(regions.body_skin_reference_mask.coverage_ratio), 4),
        "body_skin_confidence": round(float(regions.body_skin_reference_mask.confidence), 4),
    }


def _compute_seam_metrics(assets: HeadBodyAssets, iface: InterfaceInfo, regions: SemanticRegions) -> dict[str, Any]:
    head, body = assets.head, assets.body
    y_seam = iface.y_seam
    cx, cz = iface.center_xz
    rad_limit = max(iface.radius_m * 1.45, 0.075)
    band = iface.texture_band_m

    # Cross-seam color delta right across y_seam
    h_ring = _sample_angular_lab_ring(
        head.vertices, head.uv, head.albedo_rgb, y_seam, y_seam + 0.012, cx, cz, rad_limit, regions.hair_mask.vertex_mask
    )
    b_ring = _sample_angular_lab_ring(
        body.vertices, body.uv, body.albedo_rgb, y_seam - 0.012, y_seam, cx, cz, rad_limit, regions.clothing_mask.vertex_mask
    )
    cross_de = float(np.median(ciede2000(h_ring, b_ring)))
    cross_de_p95 = float(np.percentile(ciede2000(h_ring, b_ring), 95))

    # Upper-neck vs lower-neck transition delta (catches double-band bridge seams)
    h_up = _sample_angular_lab_ring(
        head.vertices, head.uv, head.albedo_rgb, y_seam + 0.012, y_seam + band, cx, cz, rad_limit, regions.hair_mask.vertex_mask
    )
    b_lo = _sample_angular_lab_ring(
        body.vertices, body.uv, body.albedo_rgb, y_seam - band, y_seam - 0.012, cx, cz, rad_limit, regions.clothing_mask.vertex_mask
    )
    span_de = float(np.median(ciede2000(h_up, b_lo)))

    n_metrics = _measure_seam_normal_angles(
        head.vertices, head.vertex_normals, body.vertices, body.vertex_normals, y_seam=y_seam
    )

    tb = cKDTree(body.vertices)
    d_hb, _ = tb.query(head.vertices)
    ring_m = iface.head_seam_mask
    gap_med_mm = float(np.median(d_hb[ring_m]) * 1000.0) if np.any(ring_m) else iface.seam_gap_mm_median

    # Transparent weighted seam visibility score in [0, 100] (lower is smoother/more invisible)
    score = (
        min(40.0, cross_de * 3.0)
        + min(25.0, span_de * 2.2)
        + min(25.0, float(n_metrics["p95_deg"]) * 0.45)
        + min(10.0, gap_med_mm * 1.5)
    )
    return {
        "cross_seam_de2000_median": round(cross_de, 3),
        "cross_seam_de2000_p95": round(cross_de_p95, 3),
        "upper_to_lower_neck_de2000": round(span_de, 3),
        "normal_angle_median_deg": n_metrics["median_deg"],
        "normal_angle_p95_deg": n_metrics["p95_deg"],
        "normal_angle_max_deg": n_metrics["max_deg"],
        "seam_gap_mm_median": round(gap_med_mm, 3),
        "seam_visibility_score": round(float(score), 2),
    }


def evaluate_seam_visibility(
    before_assets: HeadBodyAssets,
    after_assets: HeadBodyAssets,
    interface: InterfaceInfo,
    regions: SemanticRegions,
) -> dict[str, Any]:
    """Compute cross-seam color, normal, geometric gap, and composite seam visibility score."""
    pre = _compute_seam_metrics(before_assets, interface, regions)
    post = _compute_seam_metrics(after_assets, interface, regions)
    return {
        "formula": "min(40, 3*cross_dE) + min(25, 2.2*span_dE) + min(25, 0.45*normal_p95_deg) + min(10, 1.5*gap_mm)",
        "before": pre,
        "after": post,
        "score_reduction": round(float(pre["seam_visibility_score"] - post["seam_visibility_score"]), 2),
        "roughness_gap_before": round(
            abs(
                float(before_assets.head.material_params.get("roughnessFactor", 0.76))
                - float(before_assets.body.material_params.get("roughnessFactor", 0.84))
            ),
            3,
        ),
        "roughness_gap_after": round(
            abs(
                float(after_assets.head.material_params.get("roughnessFactor", 0.80))
                - float(after_assets.body.material_params.get("roughnessFactor", 0.80))
            ),
            3,
        ),
    }


def evaluate_hair_quality(
    before_assets: HeadBodyAssets,
    after_assets: HeadBodyAssets,
    regions: SemanticRegions,
) -> dict[str, Any]:
    """Quantify hair high-frequency detail, Sobel edge energy, normal relief, and facial zero-bleed isolation."""
    pre_tex = before_assets.head.albedo_rgb
    post_tex = after_assets.head.albedo_rgb
    hm = regions.hair_mask.uv_mask
    fm = regions.face_mask.uv_mask
    if hm is None or not np.any(hm > 0.25):
        return {"evaluated": False, "reason": "hair_mask 为空"}

    def _hair_tex_stats(tex_rgb: np.ndarray, mask_uv: np.ndarray) -> dict[str, float]:
        gray = tex_rgb.mean(axis=2)
        lap = np.abs(4.0 * gray[1:-1, 1:-1] - gray[:-2, 1:-1] - gray[2:, 1:-1] - gray[1:-1, :-2] - gray[1:-1, 2:])
        gx = sobel(gray, axis=1, mode="nearest") / 8.0
        gy = sobel(gray, axis=0, mode="nearest") / 8.0
        grad = np.hypot(gx, gy)
        sel = mask_uv > 0.25
        sel_in = sel[1:-1, 1:-1]
        vals = gray[sel]
        return {
            "lap_mean": round(float(np.mean(lap[sel_in])) if np.any(sel_in) else 0.0, 3),
            "sobel_edge_mean": round(float(np.mean(grad[sel])) if np.any(sel) else 0.0, 3),
            "local_contrast_std": round(float(np.std(vals)) if len(vals) else 0.0, 3),
        }

    pre_stats = _hair_tex_stats(pre_tex, hm)
    post_stats = _hair_tex_stats(post_tex, hm)
    pre_norm = (
        texture_laplacian_energy(before_assets.head.normal_rgb)
        if before_assets.head.normal_rgb is not None
        else {"lap_mean": 0.0, "lap_p95": 0.0}
    )
    post_norm = (
        texture_laplacian_energy(after_assets.head.normal_rgb)
        if after_assets.head.normal_rgb is not None
        else {"lap_mean": 0.0, "lap_p95": 0.0}
    )

    # Check silhouette displacement specifically on hair vertices
    hair_v = regions.hair_mask.vertex_mask
    hair_disp_mm = (
        float(np.max(np.linalg.norm(after_assets.head.vertices[hair_v] - before_assets.head.vertices[hair_v], axis=1)) * 1000.0)
        if np.any(hair_v)
        else 0.0
    )

    # Verify facial mask vertices are NOT touched by hair processing (hair_mask & face_mask overlap)
    if fm is not None and np.any((fm > 0.5) & (hm <= 0.01)):
        pure_face = (fm > 0.5) & (hm <= 0.01)
        if before_assets.head.normal_rgb is not None and after_assets.head.normal_rgb is not None:
            nh, nw = after_assets.head.normal_rgb.shape[:2]
            if pure_face.shape[:2] != (nh, nw):
                pf_img = Image.fromarray((pure_face.astype(np.uint8) * 255), mode="L").resize(
                    (nw, nh), Image.Resampling.NEAREST
                )
                pure_face_n = np.asarray(pf_img) > 127
            else:
                pure_face_n = pure_face
            if np.any(pure_face_n):
                face_norm_diff = float(
                    np.max(
                        np.abs(after_assets.head.normal_rgb[pure_face_n] - before_assets.head.normal_rgb[pure_face_n])
                    )
                )
            else:
                face_norm_diff = 0.0
        else:
            face_norm_diff = 0.0
    else:
        face_norm_diff = 0.0

    return {
        "evaluated": True,
        "before_albedo": pre_stats,
        "after_albedo": post_stats,
        "before_normal": pre_norm,
        "after_normal": post_norm,
        "hair_silhouette_max_disp_mm": round(hair_disp_mm, 3),
        "pure_face_normal_max_diff": round(face_norm_diff, 4),
    }


def evaluate_mesh_integrity(glb_path: Path, weld_precision_m: float = 1e-5) -> dict[str, Any]:
    """Validate final GLB integrity using repository asset_validation + topology checks."""
    loaded_mesh, load_err = _load_glb(glb_path)
    if loaded_mesh is None:
        return {"file": str(glb_path.name), "errors": [load_err or "GLB 加载失败"]}
    geom_rep, geom_errs, _ = _check_geometry(loaded_mesh, seam_strict=False)
    ctr_rep, ctr_errs, _ = _inspect_glb_container(glb_path)
    mesh_rep = {**(geom_rep or {}), **ctr_rep}
    all_errs = list(geom_errs) + list(ctr_errs)
    sc = trimesh.load(str(glb_path), force="scene")
    invalid_normals = 0
    sub_topo = {}
    for k, g in sc.geometry.items():
        v = np.asarray(g.vertices, dtype=np.float64)
        f = np.asarray(g.faces, dtype=np.int64)
        vn = np.asarray(getattr(g, "vertex_normals", []), dtype=np.float64)
        if len(vn) == len(v):
            norms = np.linalg.norm(vn, axis=1)
            invalid_normals += int(np.sum((~np.isfinite(norms)) | (norms < 0.90) | (norms > 1.10)))
        topo = extract_boundary_loops_and_edges(v, f, weld_precision_m)
        sub_topo[k] = {kk: vv for kk, vv in topo.items() if kk != "boundary_vertex_indices"}

    return {
        "file": str(glb_path.name),
        "size_bytes": int(glb_path.stat().st_size),
        "vertices": mesh_rep.get("vertices"),
        "triangles": mesh_rep.get("triangles"),
        "has_uv": mesh_rep.get("has_uv"),
        "uv_invalid_count": mesh_rep.get("uv_invalid_count"),
        "degenerate_faces": mesh_rep.get("degenerate_faces"),
        "nonmanifold_edges": mesh_rep.get("nonmanifold_edges"),
        "isolated_vertices": mesh_rep.get("isolated_vertices"),
        "welded_boundary_loops": mesh_rep.get("welded_boundary_loops"),
        "invalid_vertex_normals": invalid_normals,
        "forbidden_extensions": mesh_rep.get("forbidden_extensions", []),
        "materials_count": mesh_rep.get("materials_count"),
        "textures_count": mesh_rep.get("textures_count"),
        "errors": all_errs,
        "submeshes": sub_topo,
    }


def _to_render_submeshes(assets: HeadBodyAssets) -> list[trimesh.Trimesh]:
    out = []
    for sub in (assets.head, assets.body, *assets.extra_submeshes):
        m = trimesh.Trimesh(
            vertices=sub.vertices.astype(np.float64),
            faces=sub.faces.astype(np.int64),
            process=False,
        )
        m._cache["vertex_normals"] = sub.vertex_normals
        tex_img = Image.fromarray(np.clip(np.rint(sub.albedo_rgb), 0, 255).astype(np.uint8), mode="RGB")
        m.visual = SimpleNamespace(uv=sub.uv, material=SimpleNamespace(baseColorTexture=tex_img))
        out.append(m)
    return out


def _render_ortho(
    meshes: list[trimesh.Trimesh],
    cam_pos: np.ndarray,
    target: np.ndarray,
    up_vec: np.ndarray,
    half_extent: float,
    img_w: int,
    img_h: int,
    bg_rgb: tuple[int, int, int] = (242, 244, 248),
) -> Image.Image:
    fwd = target - cam_pos
    fwd /= max(float(np.linalg.norm(fwd)), 1e-12)
    right = np.cross(fwd, up_vec)
    right /= max(float(np.linalg.norm(right)), 1e-12)
    true_up = np.cross(right, fwd)

    color_buf = np.full((img_h, img_w, 3), bg_rgb, dtype=np.float64)
    z_buf = np.full((img_h, img_w), np.inf, dtype=np.float64)
    light_dir = -fwd * 0.72 + true_up * 0.52 + right * 0.45
    light_dir /= max(float(np.linalg.norm(light_dir)), 1e-12)

    for mesh in meshes:
        v = np.asarray(mesh.vertices, dtype=np.float64)
        f = np.asarray(mesh.faces, dtype=np.int64)
        vn = np.asarray(mesh._cache["vertex_normals"], dtype=np.float64)
        tex = np.asarray(mesh.visual.material.baseColorTexture.convert("RGB"), dtype=np.float64)
        th, tw = tex.shape[:2]
        uv = np.asarray(mesh.visual.uv, dtype=np.float64)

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
            gx_f, gy_f = gx.astype(np.float64) + 0.5, gy.astype(np.float64) + 0.5
            inv_a = 1.0 / area[ti]
            w0 = ((x1[ti] - gx_f) * (y2[ti] - gy_f) - (y1[ti] - gy_f) * (x2[ti] - gx_f)) * inv_a
            w1 = ((x2[ti] - gx_f) * (y0[ti] - gy_f) - (y2[ti] - gy_f) * (x0[ti] - gx_f)) * inv_a
            w2 = 1.0 - w0 - w1
            inside = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
            if not np.any(inside):
                continue
            ys_idx, xs_idx = np.where(inside)
            py_s, px_s = iy0 + ys_idx, ix0 + xs_idx
            ww0, ww1, ww2 = w0[ys_idx, xs_idx], w1[ys_idx, xs_idx], w2[ys_idx, xs_idx]
            z_s = ww0 * z0[ti] + ww1 * z1[ti] + ww2 * z2[ti]
            closer = z_s < z_buf[py_s, px_s]
            if not np.any(closer):
                continue
            py_c, px_c = py_s[closer], px_s[closer]
            z_buf[py_c, px_c] = z_s[closer]

            cw0, cw1, cw2 = ww0[closer, None], ww1[closer, None], ww2[closer, None]
            npix = cw0 * n0[ti] + cw1 * n1[ti] + cw2 * n2[ti]
            npix /= np.linalg.norm(npix, axis=1, keepdims=True) + 1e-12
            ndotl = np.clip(np.abs(npix @ light_dir), 0.22, 1.0)
            shade = (0.48 + 0.52 * ndotl)[:, None]

            u0, u1, u2 = uv[f[ti, 0]], uv[f[ti, 1]], uv[f[ti, 2]]
            upix = cw0 * u0 + cw1 * u1 + cw2 * u2
            upix_u = np.where((upix[:, 0] < 0.0) | (upix[:, 0] > 1.0), np.mod(upix[:, 0], 1.0), upix[:, 0])
            upix_v = np.where((upix[:, 1] < 0.0) | (upix[:, 1] > 1.0), np.mod(upix[:, 1], 1.0), upix[:, 1])
            tx = np.clip(upix_u * (tw - 1), 0, tw - 1.001)
            ty = np.clip((1.0 - upix_v) * (th - 1), 0, th - 1.001)
            x_i, y_i = tx.astype(int), ty.astype(int)
            fx, fy = (tx - x_i)[:, None], (ty - y_i)[:, None]
            col_s = (
                (1 - fx) * (1 - fy) * tex[y_i, x_i]
                + fx * (1 - fy) * tex[y_i, x_i + 1]
                + (1 - fx) * fy * tex[y_i + 1, x_i]
                + fx * fy * tex[y_i + 1, x_i + 1]
            )
            color_buf[py_c, px_c] = np.clip(col_s * shade, 0, 255)

    return Image.fromarray(color_buf.astype(np.uint8))


def render_visual_regression_sheet(
    before_assets: HeadBodyAssets,
    after_assets: HeadBodyAssets,
    interface: InterfaceInfo,
    regions: SemanticRegions,
    out_dir: Path,
    tag: str = "avatar",
) -> dict[str, str]:
    """Render deterministic 7-view after sheet, 7-view before sheet, and Before/After closeup pairs."""
    out_dir.mkdir(parents=True, exist_ok=True)
    up = np.array([0.0, 1.0, 0.0])

    y_min = float(before_assets.body.vertices[:, 1].min())
    y_max = float(before_assets.head.vertices[:, 1].max())
    total_h = max(y_max - y_min, 1.0)
    head_h = float(regions.landmarks.get("head_height_m", 0.24))
    y_seam = interface.y_seam
    cx, cz = interface.center_xz

    body_tgt = np.array([cx, y_min + 0.50 * total_h, cz])
    face_tgt = np.array([cx, y_seam + 0.45 * head_h, cz])
    neck_tgt = np.array([cx, y_seam, cz])
    hair_tgt = np.array([cx, y_max - 0.36 * head_h, cz])

    body_half = 0.54 * total_h
    views_7 = [
        ("1. Front (+Z)", body_tgt + np.array([0.0, 0.04, 2.6]), body_tgt, body_half),
        ("2. 3/4 Portrait", body_tgt + np.array([-1.35, 0.14, 2.2]), body_tgt, body_half),
        ("3. Side (+X)", body_tgt + np.array([2.6, 0.08, 0.0]), body_tgt, body_half),
        ("4. Back (-Z)", body_tgt + np.array([0.0, 0.08, -2.6]), body_tgt, body_half),
        ("5. Face Close-up", face_tgt + np.array([0.0, 0.02, 1.5]), face_tgt, 0.72 * head_h),
        ("6. Neck Seam Close-up", neck_tgt + np.array([0.55, 0.03, 1.35]), neck_tgt, 0.65 * head_h),
        ("7. Hair Crown/Back Close-up", hair_tgt + np.array([-0.85, 0.28, -1.2]), hair_tgt, 0.78 * head_h),
    ]

    def _build_7view_sheet(sub_meshes: list[trimesh.Trimesh], sheet_title: str, out_png: Path) -> None:
        cw, ch = 360, 500
        cols = 4
        rows = 2
        canvas = Image.new("RGB", (cw * cols, ch * rows + 44), (242, 244, 248))
        draw = ImageDraw.Draw(canvas)
        draw.rectangle([0, 0, cw * cols, 44], fill=(24, 29, 38))
        draw.text((16, 14), sheet_title, fill=(245, 248, 255))
        for idx, (label, cpos, tgt, he) in enumerate(views_7):
            img = _render_ortho(sub_meshes, cpos, tgt, up, he, cw, ch - 28)
            r, c = divmod(idx, cols)
            ox, oy = c * cw, 44 + r * ch
            draw.rectangle([ox, oy, ox + cw, oy + 28], fill=(32, 38, 50))
            draw.text((ox + 10, oy + 8), label, fill=(225, 234, 248))
            canvas.paste(img, (ox, oy + 28))
        canvas.save(str(out_png), optimize=True)

    pre_meshes = _to_render_submeshes(before_assets)
    post_meshes = _to_render_submeshes(after_assets)

    p_before = out_dir / f"{tag}_before_7views.png"
    p_after = out_dir / f"{tag}_after_7views.png"
    _build_7view_sheet(pre_meshes, f"{tag} | BEFORE Harmonization (7 Views)", p_before)
    _build_7view_sheet(post_meshes, f"{tag} | AFTER Harmonization (7 Views)", p_after)

    # Side-by-side Before / After comparison strip on critical regions (Face, Neck Seam, Hair, 3/4 Full)
    pairs = [
        ("Full Front", body_tgt + np.array([0.0, 0.04, 2.6]), body_tgt, body_half),
        ("Face + Neck Front", face_tgt + np.array([0.0, 0.01, 1.5]), face_tgt, 0.78 * head_h),
        ("Neck Seam 3/4", neck_tgt + np.array([0.65, 0.03, 1.35]), neck_tgt, 0.65 * head_h),
        ("Hair Back/Side", hair_tgt + np.array([-0.85, 0.25, -1.2]), hair_tgt, 0.78 * head_h),
    ]
    cw, ch = 360, 480
    comp = Image.new("RGB", (cw * 4, ch * 2 + 44), (242, 244, 248))
    draw = ImageDraw.Draw(comp)
    draw.rectangle([0, 0, cw * 4, 44], fill=(24, 29, 38))
    draw.text((16, 14), f"{tag} | BEFORE (Top Row) vs AFTER (Bottom Row)", fill=(245, 248, 255))
    for idx, (label, cpos, tgt, he) in enumerate(pairs):
        im_b = _render_ortho(pre_meshes, cpos, tgt, up, he, cw, ch - 28)
        im_a = _render_ortho(post_meshes, cpos, tgt, up, he, cw, ch - 28)
        ox = idx * cw
        draw.rectangle([ox, 44, ox + cw, 72], fill=(68, 38, 42))
        draw.text((ox + 10, 52), f"BEFORE: {label}", fill=(255, 228, 228))
        comp.paste(im_b, (ox, 72))
        oy_a = 44 + ch
        draw.rectangle([ox, oy_a, ox + cw, oy_a + 28], fill=(22, 68, 52))
        draw.text((ox + 10, oy_a + 8), f"AFTER: {label}", fill=(225, 255, 238))
        comp.paste(im_a, (ox, oy_a + 28))

    p_comp = out_dir / f"{tag}_before_after_comparison.png"
    comp.save(str(p_comp), optimize=True)
    return {
        "before_7views": str(p_before),
        "after_7views": str(p_after),
        "before_after_comparison": str(p_comp),
    }
