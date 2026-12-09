# -*- coding: utf-8 -*-
"""Adaptive skin color harmonization (Feature B), hair refinement (Feature D), and material unification (Feature E)."""
from __future__ import annotations

from typing import Any

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, sobel

from harmonization._mesh_utils import sample_uv_colors, texture_laplacian_energy
from harmonization.color_science import (
    ciede2000,
    decompose_color_discrepancy,
    frequency_separated_lab_transfer,
    lab_to_srgb,
    robust_lab_statistics,
    srgb_to_lab,
)
from harmonization.config import AvatarSubmesh, HarmonizationConfig, HeadBodyAssets, SemanticRegions


def _extract_masked_tex_lab(tex_rgb: np.ndarray, mask_2d: np.ndarray, threshold: float = 0.35, max_samples: int = 8000) -> np.ndarray:
    m = np.asarray(mask_2d, dtype=np.float64) >= threshold
    ys, xs = np.where(m)
    if len(ys) == 0:
        return np.empty((0, 3), dtype=np.float64)
    if len(ys) > max_samples:
        step = np.linspace(0, len(ys) - 1, max_samples, dtype=int)
        ys, xs = ys[step], xs[step]
    return srgb_to_lab(tex_rgb[ys, xs])


def estimate_skin_color_difference(
    head_albedo: np.ndarray,
    body_albedo: np.ndarray,
    head_skin_mask: np.ndarray,
    body_skin_mask: np.ndarray,
) -> dict[str, Any]:
    """Estimate perceptual CIEDE2000 and LAB channel-wise skin discrepancies between head and body."""
    h_lab = _extract_masked_tex_lab(head_albedo, head_skin_mask)
    b_lab = _extract_masked_tex_lab(body_albedo, body_skin_mask)
    if len(h_lab) == 0 or len(b_lab) == 0:
        return {
            "head_samples": int(len(h_lab)),
            "body_samples": int(len(b_lab)),
            "median_de2000": 0.0,
            "mean_de2000": 0.0,
            "p95_de2000": 0.0,
            "delta_L": 0.0,
            "delta_a": 0.0,
            "delta_b": 0.0,
            "delta_chroma": 0.0,
            "delta_hue_deg": 0.0,
            "reliable": False,
        }
    decomp = decompose_color_discrepancy(h_lab, b_lab)
    return {
        "head_samples": int(len(h_lab)),
        "body_samples": int(len(b_lab)),
        "reliable": len(h_lab) >= 40 and len(b_lab) >= 40,
        **decomp,
    }


def harmonize_skin_color(
    head_albedo: np.ndarray,
    body_albedo: np.ndarray,
    head_skin_mask: np.ndarray,
    body_skin_reference_mask: np.ndarray,
    *,
    head_confidence: float = 1.0,
    body_confidence: float = 1.0,
    config: HarmonizationConfig | None = None,
) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    """Adaptively harmonize head & body skin tones via frequency-separated CIELAB transfer."""
    cfg = config or HarmonizationConfig()
    h_tex = np.asarray(head_albedo, dtype=np.float64).copy()
    b_tex = np.asarray(body_albedo, dtype=np.float64).copy()
    h_mask = np.clip(np.asarray(head_skin_mask, dtype=np.float64), 0.0, 1.0)
    b_mask = np.clip(np.asarray(body_skin_reference_mask, dtype=np.float64), 0.0, 1.0)

    before_diff = estimate_skin_color_difference(h_tex, b_tex, h_mask, b_mask)
    h_lab = _extract_masked_tex_lab(h_tex, h_mask)
    b_lab = _extract_masked_tex_lab(b_tex, b_mask)

    # Check mask reliability before modifying any skin texture
    if (
        len(h_lab) < 40
        or len(b_lab) < cfg.min_body_skin_samples
        or head_confidence < cfg.skin_mask_confidence_threshold
        or body_confidence < cfg.skin_mask_confidence_threshold
    ):
        return h_tex, b_tex, {
            "applied": False,
            "fallback_used": True,
            "reason": (
                f"低置信度或暴露皮肤样本不足（head={len(h_lab)}, body={len(b_lab)} < {cfg.min_body_skin_samples}, "
                f"conf=({head_confidence:.2f}, {body_confidence:.2f})），保持原始纹理以免误改"
            ),
            "before": before_diff,
            "after": before_diff,
        }

    h_stat = robust_lab_statistics(h_lab)
    b_stat = robust_lab_statistics(b_lab)

    # Determine target consensus color statistics
    direction = cfg.color_direction
    if direction == "head_to_body":
        w_h_anchor = 0.0
        h_strength = cfg.color_match_strength
        b_strength = 0.0
    elif direction == "body_to_head":
        w_h_anchor = 1.0
        h_strength = 0.0
        b_strength = cfg.color_match_strength
    else:
        w_h_anchor = float(np.clip(cfg.head_anchor_weight, 0.25, 0.85))
        # Balanced: move body strongly toward consensus while lifting/matching head gently to preserve facial identity
        h_strength = cfg.color_match_strength * 0.55
        b_strength = min(1.0, cfg.color_match_strength * 1.15)

    tgt_stat = {
        "median": w_h_anchor * h_stat["median"] + (1.0 - w_h_anchor) * b_stat["median"],
        "mean": w_h_anchor * h_stat["mean"] + (1.0 - w_h_anchor) * b_stat["mean"],
        "std": w_h_anchor * h_stat["std"] + (1.0 - w_h_anchor) * b_stat["std"],
    }

    h_sigma = max(10.0, cfg.skin_lowfreq_sigma_ratio * float(min(h_tex.shape[:2])))
    b_sigma = max(8.0, cfg.skin_lowfreq_sigma_ratio * float(min(b_tex.shape[:2])))

    h_out, h_tf = frequency_separated_lab_transfer(
        h_tex,
        h_mask,
        h_stat,
        tgt_stat,
        strength=h_strength,
        max_dl=cfg.max_delta_l * 0.65,
        max_dab=cfg.max_delta_ab * 0.65,
        sigma_px=h_sigma,
        min_std_scale=cfg.min_chroma_scale,
        max_std_scale=cfg.max_chroma_scale,
    )
    b_out, b_tf = frequency_separated_lab_transfer(
        b_tex,
        b_mask,
        b_stat,
        tgt_stat,
        strength=b_strength,
        max_dl=cfg.max_delta_l,
        max_dab=cfg.max_delta_ab,
        sigma_px=b_sigma,
        min_std_scale=cfg.min_chroma_scale,
        max_std_scale=cfg.max_chroma_scale,
    )

    after_diff = estimate_skin_color_difference(h_out, b_out, h_mask, b_mask)
    return h_out, b_out, {
        "applied": True,
        "fallback_used": False,
        "color_direction": direction,
        "head_anchor_weight": w_h_anchor,
        "target_consensus_lab": [round(float(x), 2) for x in tgt_stat["median"]],
        "head_transform": h_tf,
        "body_transform": b_tf,
        "before": before_diff,
        "after": after_diff,
    }


def build_head_skin_uv_mask(assets: HeadBodyAssets, regions: SemanticRegions) -> np.ndarray:
    """Combine face, ear, and neck UV skin masks on head while strictly excluding hair, eyes, brows, and lips."""
    tex = assets.head.albedo_rgb
    th, tw = tex.shape[:2]
    face_uv = regions.face_mask.uv_mask if regions.face_mask.uv_mask is not None else np.zeros((th, tw))
    ear_uv = regions.ear_mask.uv_mask if regions.ear_mask.uv_mask is not None else np.zeros((th, tw))
    neck_uv = regions.neck_mask.uv_mask if regions.neck_mask.uv_mask is not None else np.zeros((th, tw))
    hair_uv = regions.hair_mask.uv_mask if regions.hair_mask.uv_mask is not None else np.zeros((th, tw))

    combined = np.clip(np.maximum.reduce([face_uv, ear_uv, neck_uv]), 0.0, 1.0)
    # Exclude dark eye/eyebrow pixels and hair pixels directly in texture LAB space
    tex_lab = srgb_to_lab(tex)
    skin_gate = (
        np.clip((tex_lab[..., 0] - 24.0) / 14.0, 0.0, 1.0)
        * np.clip((tex_lab[..., 1] - 2.0) / 5.0, 0.0, 1.0)
        * np.clip((tex_lab[..., 2] - 1.5) / 5.0, 0.0, 1.0)
        * np.clip(1.0 - np.maximum(tex_lab[..., 1] - tex_lab[..., 2] - 9.0, 0.0) / 7.0, 0.0, 1.0)
    )
    return np.clip(combined * skin_gate * (1.0 - np.clip(hair_uv * 1.5, 0.0, 1.0)), 0.0, 1.0)


def refine_hair_region(
    head_mesh: AvatarSubmesh | Any,
    hair_texture: np.ndarray,
    hair_mask: np.ndarray,
    head_normal_tex: np.ndarray | None = None,
    source_views: list[Any] | None = None,
    config: HarmonizationConfig | None = None,
) -> tuple[np.ndarray, np.ndarray | None, dict[str, Any]]:
    """Refine hair micro-contrast & tangent-space normal relief strictly inside hair_mask."""
    cfg = config or HarmonizationConfig()
    tex = np.asarray(hair_texture, dtype=np.float64).copy()
    th, tw = tex.shape[:2]
    mask = np.clip(np.asarray(hair_mask, dtype=np.float64), 0.0, 1.0)
    # Hard floor suppress tiny bleed below 0.08 so facial/forehead skin stays 100% invariant
    strict_mask = np.where(mask >= 0.08, np.clip((mask - 0.08) / 0.92, 0.0, 1.0), 0.0)

    n_hair_px = int(np.sum(strict_mask > 0.25))
    pre_albedo_lap = texture_laplacian_energy(tex)
    pre_norm_lap = (
        texture_laplacian_energy(head_normal_tex) if head_normal_tex is not None else {"lap_mean": 0.0, "lap_p95": 0.0}
    )

    # Diagnose source detail coverage before applying any enhancement
    limitations: list[str] = [
        "输入头部为封闭单层三角壳体（无离散发片 hair cards），仅能在源纹理既有发丝灰度梯度范围内恢复细节，无法凭空生成物理外悬发丝。"
    ]
    if source_views is None:
        limitations.append("未传入原始多视角图像 source_views，本次仅执行源纹理频带恢复与梯度推导微法线，未做多视图重烘焙。")

    if n_hair_px < 32 or (cfg.hair_detail_strength <= 1e-4 and cfg.hair_normal_strength <= 1e-4):
        return tex, head_normal_tex.copy() if head_normal_tex is not None else None, {
            "applied": False,
            "hair_pixels": n_hair_px,
            "source_diagnosis": {
                "albedo_lap_before": pre_albedo_lap,
                "normal_lap_before": pre_norm_lap,
                "has_source_views": source_views is not None,
            },
            "limitations": limitations,
        }

    # 1. Albedo: gentle glare suppression + multi-scale DoG band-pass detail strictly inside strict_mask
    lab = srgb_to_lab(tex)
    L = lab[..., 0]
    hair_L_vals = L[strict_mask > 0.5]
    med_hair_L = float(np.median(hair_L_vals)) if len(hair_L_vals) else 28.0

    # Suppress specular white glare above hair_specular_clamp without dulling midtones
    clamp_L = float(srgb_to_lab(np.full((1, 1, 3), cfg.hair_specular_clamp))[0, 0, 0])
    glare_excess = np.maximum(L - max(clamp_L, med_hair_L + 22.0), 0.0)
    L_deglared = L - glare_excess * 0.45

    res_scale = max(float(min(th, tw)) / 2048.0, 0.5)
    L_fine = gaussian_filter(L_deglared, sigma=1.1 * res_scale, mode="nearest")
    L_mid = gaussian_filter(L_deglared, sigma=2.8 * res_scale, mode="nearest")
    L_coarse = gaussian_filter(L_deglared, sigma=6.5 * res_scale, mode="nearest")

    band_hi = np.clip(L_fine - L_mid, -9.0, 9.0)
    band_lo = np.clip(L_mid - L_coarse, -11.0, 11.0)
    # Only boost mid-tone hair contrast where source already exhibits strand gradient energy
    L_enhanced = np.clip(
        L_deglared + cfg.hair_detail_strength * (0.65 * band_hi + 0.45 * band_lo),
        0.0,
        100.0,
    )
    lab_out = lab.copy()
    lab_out[..., 0] = L * (1.0 - strict_mask) + L_enhanced * strict_mask
    tex_out = lab_to_srgb(lab_out)
    # Guarantee zero modification outside strict_mask > 0
    tex_out = np.where(strict_mask[..., None] > 0.0, tex_out, tex)

    # 2. Micro-normal refinement: derive subtle tangent-space hair relief from 4K/2K luminance gradients
    norm_out: np.ndarray | None = None
    if cfg.hair_normal_strength > 1e-4:
        if head_normal_tex is not None:
            base_n = np.asarray(head_normal_tex, dtype=np.float64).copy()
        else:
            base_n = np.full((th, tw, 3), [128.0, 128.0, 255.0], dtype=np.float64)
        nh, nw = base_n.shape[:2]

        # Compute luminance gradient at normal map resolution
        if (nh, nw) != (th, tw):
            L_img = Image.fromarray(np.rint(np.clip(L_enhanced * 2.55, 0.0, 255.0)).astype(np.uint8), mode="L").resize(
                (nw, nh), Image.Resampling.BILINEAR
            )
            L_norm_grid = np.asarray(L_img, dtype=np.float64) / 2.55
            m_img = Image.fromarray(np.rint(strict_mask * 255.0).astype(np.uint8), mode="L").resize(
                (nw, nh), Image.Resampling.BILINEAR
            )
            n_mask = np.asarray(m_img, dtype=np.float64) / 255.0
            n_mask = np.where(n_mask >= 0.08, n_mask, 0.0)
        else:
            L_norm_grid = L_enhanced
            n_mask = strict_mask

        L_smooth = gaussian_filter(L_norm_grid, sigma=1.1, mode="nearest")
        gx = sobel(L_smooth, axis=1, mode="nearest") / 8.0
        gy = sobel(L_smooth, axis=0, mode="nearest") / 8.0

        # Scale gradient conservatively so hair highlights shimmer gently without noisy speckles
        gain = cfg.hair_normal_strength * 0.095
        dx_t = np.clip(-gx * gain, -0.38, 0.38)
        dy_t = np.clip(gy * gain, -0.38, 0.38)

        nx_cur = (base_n[..., 0] - 128.0) / 127.0
        ny_cur = (base_n[..., 1] - 128.0) / 127.0
        nz_cur = np.maximum((base_n[..., 2] - 128.0) / 127.0, 0.15)

        nx_new = nx_cur + dx_t * n_mask
        ny_new = ny_cur + dy_t * n_mask
        nz_new = nz_cur
        vec = np.stack([nx_new, ny_new, nz_new], axis=-1)
        vec /= np.maximum(np.linalg.norm(vec, axis=-1, keepdims=True), 1e-8)

        n_cand = np.clip(vec * 127.0 + 128.0, 0.0, 255.0)
        norm_out = np.where(n_mask[..., None] > 0.0, n_cand, base_n)

    post_albedo_lap = texture_laplacian_energy(tex_out[strict_mask > 0.25] if False else tex_out)
    post_norm_lap = texture_laplacian_energy(norm_out) if norm_out is not None else pre_norm_lap

    # Hair-only local high-freq metric
    hair_only = strict_mask > 0.25
    g_before = tex.mean(axis=2)
    g_after = tex_out.mean(axis=2)
    lap_b = np.abs(4.0 * g_before[1:-1, 1:-1] - g_before[:-2, 1:-1] - g_before[2:, 1:-1] - g_before[1:-1, :-2] - g_before[1:-1, 2:])
    lap_a = np.abs(4.0 * g_after[1:-1, 1:-1] - g_after[:-2, 1:-1] - g_after[2:, 1:-1] - g_after[1:-1, :-2] - g_after[1:-1, 2:])
    hm_inner = hair_only[1:-1, 1:-1]

    return tex_out, norm_out, {
        "applied": True,
        "hair_pixels": n_hair_px,
        "hair_vertices": int(len(getattr(head_mesh, "vertices", []))) if hasattr(head_mesh, "vertices") else 0,
        "hair_albedo_lap_before": round(float(np.mean(lap_b[hm_inner])) if np.any(hm_inner) else 0.0, 3),
        "hair_albedo_lap_after": round(float(np.mean(lap_a[hm_inner])) if np.any(hm_inner) else 0.0, 3),
        "global_albedo_lap": {"before": pre_albedo_lap, "after": post_albedo_lap},
        "normal_lap": {"before": pre_norm_lap, "after": post_norm_lap},
        "source_recovered": ["4K/2K Albedo 既有发丝带通恢复", "头皮发色梯度推导切线空间微法线增强"],
        "limitations": limitations,
    }


def harmonize_material_properties(
    head_mat: dict[str, Any],
    body_mat: dict[str, Any],
    regions: SemanticRegions | None = None,
    config: HarmonizationConfig | None = None,
    *,
    head_normal: np.ndarray | None = None,
    body_normal: np.ndarray | None = None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Align PBR skin shading parameters & normal/color-space compatibility without baking fake light into albedo."""
    cfg = config or HarmonizationConfig()
    h_out = dict(head_mat)
    b_out = dict(body_mat)

    before_rough = (h_out.get("roughnessFactor", 0.80), b_out.get("roughnessFactor", 0.80))
    before_metal = (h_out.get("metallicFactor", 0.0), b_out.get("metallicFactor", 0.0))

    target_r = float(np.clip(cfg.target_skin_roughness, 0.35, 0.98))
    target_m = float(np.clip(cfg.target_metallic, 0.0, 0.25))

    for d in (h_out, b_out):
        d["roughnessFactor"] = target_r
        d["metallicFactor"] = target_m
        d["baseColorFactor"] = [1.0, 1.0, 1.0, 1.0]
        d["doubleSided"] = True

    _ = regions  # reserved for future per-material clothing roughness split
    return h_out, b_out, {
        "roughness_before": [round(float(before_rough[0]), 3), round(float(before_rough[1]), 3)],
        "roughness_after": [round(target_r, 3), round(target_r, 3)],
        "metallic_before": [round(float(before_metal[0]), 3), round(float(before_metal[1]), 3)],
        "metallic_after": [round(target_m, 3), round(target_m, 3)],
        "head_has_normal_map": head_normal is not None,
        "body_has_normal_map": body_normal is not None,
        "color_management": {
            "baseColorTexture": "sRGB",
            "normalTexture": "linear_tangent_space",
            "roughness_metallic": "uniform_scalar_factors",
        },
    }
