# -*- coding: utf-8 -*-
"""Perceptual color science utilities (sRGB <-> CIELAB, CIEDE2000, frequency-separated LAB transfer)."""
from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy.ndimage import gaussian_filter

_D65_WHITE = np.array([0.95047, 1.00000, 1.08883], dtype=np.float64)
_SRGB_TO_XYZ = np.array(
    [
        [0.4124564, 0.3575761, 0.1804375],
        [0.2126729, 0.7151522, 0.0721750],
        [0.0193339, 0.1191920, 0.9503041],
    ],
    dtype=np.float64,
)
_XYZ_TO_SRGB = np.array(
    [
        [3.2404542, -1.5371385, -0.4985314],
        [-0.9692660, 1.8760108, 0.0415560],
        [0.0556434, -0.2040259, 1.0572252],
    ],
    dtype=np.float64,
)


def srgb_to_lab(rgb_255: np.ndarray) -> np.ndarray:
    """Convert sRGB values in [0, 255] to CIE L*a*b* (D65/2 deg)."""
    c = np.clip(np.asarray(rgb_255, dtype=np.float64) / 255.0, 0.0, 1.0)
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    xyz = (lin @ _SRGB_TO_XYZ.T) / _D65_WHITE
    eps = 216.0 / 24389.0
    kappa = 24389.0 / 27.0
    f = np.where(xyz > eps, np.cbrt(xyz), (kappa * xyz + 16.0) / 116.0)
    L = 116.0 * f[..., 1] - 16.0
    a = 500.0 * (f[..., 0] - f[..., 1])
    b = 200.0 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], axis=-1)


def lab_to_srgb(lab: np.ndarray) -> np.ndarray:
    """Convert CIE L*a*b* (D65/2 deg) back to sRGB in [0, 255]."""
    arr = np.asarray(lab, dtype=np.float64)
    L, a, b = arr[..., 0], arr[..., 1], arr[..., 2]
    fy = (L + 16.0) / 116.0
    fx = fy + a / 500.0
    fz = fy - b / 200.0

    eps = 216.0 / 24389.0
    kappa = 24389.0 / 27.0
    xr = np.where(fx ** 3 > eps, fx ** 3, (116.0 * fx - 16.0) / kappa)
    yr = np.where(L > kappa * eps, ((L + 16.0) / 116.0) ** 3, L / kappa)
    zr = np.where(fz ** 3 > eps, fz ** 3, (116.0 * fz - 16.0) / kappa)
    xyz = np.stack([xr, yr, zr], axis=-1) * _D65_WHITE
    lin = np.clip(xyz @ _XYZ_TO_SRGB.T, 0.0, 1.0)
    srgb = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(np.maximum(lin, 1e-12), 1.0 / 2.4) - 0.055)
    return np.clip(srgb * 255.0, 0.0, 255.0)


def ciede2000(lab1: np.ndarray, lab2: np.ndarray, kL: float = 1.0, kC: float = 1.0, kH: float = 1.0) -> np.ndarray:
    """Vectorized CIEDE2000 perceptual color difference (Sharma et al., 2005)."""
    p1 = np.asarray(lab1, dtype=np.float64)
    p2 = np.asarray(lab2, dtype=np.float64)
    L1, a1, b1 = p1[..., 0], p1[..., 1], p1[..., 2]
    L2, a2, b2 = p2[..., 0], p2[..., 1], p2[..., 2]

    C1 = np.hypot(a1, b1)
    C2 = np.hypot(a2, b2)
    C_bar = 0.5 * (C1 + C2)
    C_bar7 = C_bar ** 7
    pow25_7 = 25.0 ** 7
    G = 0.5 * (1.0 - np.sqrt(C_bar7 / (C_bar7 + pow25_7)))

    a1_p = (1.0 + G) * a1
    a2_p = (1.0 + G) * a2
    C1_p = np.hypot(a1_p, b1)
    C2_p = np.hypot(a2_p, b2)

    h1_p = np.degrees(np.arctan2(b1, a1_p)) % 360.0
    h2_p = np.degrees(np.arctan2(b2, a2_p)) % 360.0
    h1_p = np.where(C1_p < 1e-12, 0.0, h1_p)
    h2_p = np.where(C2_p < 1e-12, 0.0, h2_p)

    dL_p = L2 - L1
    dC_p = C2_p - C1_p

    dh_raw = h2_p - h1_p
    prod_zero = (C1_p * C2_p) < 1e-12
    dh_p = np.where(
        prod_zero,
        0.0,
        np.where(np.abs(dh_raw) <= 180.0, dh_raw, np.where(dh_raw > 180.0, dh_raw - 360.0, dh_raw + 360.0)),
    )
    dH_p = 2.0 * np.sqrt(np.maximum(C1_p * C2_p, 0.0)) * np.sin(np.radians(0.5 * dh_p))

    L_bar_p = 0.5 * (L1 + L2)
    C_bar_p = 0.5 * (C1_p + C2_p)
    h_sum = h1_p + h2_p
    h_bar_p = np.where(
        prod_zero,
        h_sum,
        np.where(
            np.abs(h1_p - h2_p) <= 180.0,
            0.5 * h_sum,
            np.where(h_sum < 360.0, 0.5 * (h_sum + 360.0), 0.5 * (h_sum - 360.0)),
        ),
    )

    T = (
        1.0
        - 0.17 * np.cos(np.radians(h_bar_p - 30.0))
        + 0.24 * np.cos(np.radians(2.0 * h_bar_p))
        + 0.32 * np.cos(np.radians(3.0 * h_bar_p + 6.0))
        - 0.20 * np.cos(np.radians(4.0 * h_bar_p - 63.0))
    )
    d_theta = 30.0 * np.exp(-(((h_bar_p - 275.0) / 25.0) ** 2))
    C_bar_p7 = C_bar_p ** 7
    R_C = 2.0 * np.sqrt(C_bar_p7 / (C_bar_p7 + pow25_7))
    L_off2 = (L_bar_p - 50.0) ** 2
    S_L = 1.0 + (0.015 * L_off2) / np.sqrt(20.0 + L_off2)
    S_C = 1.0 + 0.045 * C_bar_p
    S_H = 1.0 + 0.015 * C_bar_p * T
    R_T = -np.sin(np.radians(2.0 * d_theta)) * R_C

    tL = dL_p / (kL * S_L)
    tC = dC_p / (kC * S_C)
    tH = dH_p / (kH * S_H)
    return np.sqrt(np.maximum(tL * tL + tC * tC + tH * tH + R_T * tC * tH, 0.0))


def robust_lab_statistics(
    lab: np.ndarray,
    weights: np.ndarray | None = None,
    l_min: float = 26.0,
    l_max: float = 88.0,
    mad_k: float = 2.6,
) -> dict[str, Any]:
    """Compute outlier-trimmed CIELAB summary rejecting extreme shadows, speculars, and off-skin pixels."""
    arr = np.asarray(lab, dtype=np.float64)
    if arr.ndim == 1:
        arr = arr[None, :]
    if len(arr) == 0:
        return {
            "count": 0,
            "trimmed_count": 0,
            "median": np.array([50.0, 10.0, 14.0], dtype=np.float64),
            "mean": np.array([50.0, 10.0, 14.0], dtype=np.float64),
            "std": np.array([4.0, 2.0, 2.0], dtype=np.float64),
            "p25": np.array([47.0, 8.5, 12.5], dtype=np.float64),
            "p75": np.array([53.0, 11.5, 15.5], dtype=np.float64),
        }

    valid = (arr[:, 0] >= l_min) & (arr[:, 0] <= l_max) & np.all(np.isfinite(arr), axis=1)
    if weights is not None:
        w = np.asarray(weights, dtype=np.float64)
        valid &= w > 0.1
    else:
        w = np.ones(len(arr), dtype=np.float64)

    pts = arr[valid]
    if len(pts) < 8:
        pts = arr[np.all(np.isfinite(arr), axis=1)]
    if len(pts) == 0:
        return robust_lab_statistics(np.empty((0, 3)))

    med = np.median(pts, axis=0)
    mad = np.median(np.abs(pts - med), axis=0)
    scale = np.maximum(1.4826 * mad, np.array([3.0, 2.0, 2.0], dtype=np.float64))
    z = np.max(np.abs(pts - med) / scale, axis=1)
    inliers = pts[z <= mad_k]
    if len(inliers) < max(6, len(pts) // 4):
        inliers = pts

    return {
        "count": int(len(arr)),
        "trimmed_count": int(len(inliers)),
        "median": np.median(inliers, axis=0),
        "mean": np.mean(inliers, axis=0),
        "std": np.std(inliers, axis=0),
        "p25": np.percentile(inliers, 25, axis=0),
        "p75": np.percentile(inliers, 75, axis=0),
    }


def decompose_color_discrepancy(src_lab: np.ndarray, ref_lab: np.ndarray) -> dict[str, Any]:
    """Quantify CIEDE2000 & perceptual components (brightness, white balance/hue, saturation)."""
    s_stat = robust_lab_statistics(src_lab)
    r_stat = robust_lab_statistics(ref_lab)
    if s_stat["trimmed_count"] == 0 or r_stat["trimmed_count"] == 0:
        return {
            "median_de2000": 0.0,
            "mean_de2000": 0.0,
            "p95_de2000": 0.0,
            "delta_L": 0.0,
            "delta_a": 0.0,
            "delta_b": 0.0,
            "delta_chroma": 0.0,
            "delta_hue_deg": 0.0,
        }

    s_med = s_stat["median"]
    r_med = r_stat["median"]

    # Compare sampled pixels of src against ref median for distribution-level DE2000 percentiles
    n_sub = min(len(src_lab), 2500)
    if len(src_lab) > n_sub:
        idx = np.linspace(0, len(src_lab) - 1, n_sub, dtype=int)
        src_sub = src_lab[idx]
    else:
        src_sub = src_lab
    de_dist = ciede2000(src_sub, np.broadcast_to(r_med, src_sub.shape))
    de_med = float(ciede2000(s_med[None, :], r_med[None, :])[0])

    c_src = float(math.hypot(s_med[1], s_med[2]))
    c_ref = float(math.hypot(r_med[1], r_med[2]))
    h_src = math.degrees(math.atan2(s_med[2], s_med[1])) % 360.0
    h_ref = math.degrees(math.atan2(r_med[2], r_med[1])) % 360.0
    dh = ((h_ref - h_src + 180.0) % 360.0) - 180.0

    return {
        "median_de2000": round(de_med, 3),
        "mean_de2000": round(float(np.mean(de_dist)), 3),
        "p95_de2000": round(float(np.percentile(de_dist, 95)), 3),
        "delta_L": round(float(r_med[0] - s_med[0]), 3),
        "delta_a": round(float(r_med[1] - s_med[1]), 3),
        "delta_b": round(float(r_med[2] - s_med[2]), 3),
        "delta_chroma": round(c_ref - c_src, 3),
        "delta_hue_deg": round(dh, 3),
        "src_median_lab": [round(float(x), 2) for x in s_med],
        "ref_median_lab": [round(float(x), 2) for x in r_med],
    }


def frequency_separated_lab_transfer(
    rgb_tex: np.ndarray,
    mask_2d: np.ndarray,
    src_stats: dict[str, Any],
    tgt_stats: dict[str, Any],
    strength: float,
    max_dl: float,
    max_dab: float,
    sigma_px: float,
    min_std_scale: float = 0.80,
    max_std_scale: float = 1.22,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Shift low-frequency LAB skin tone while preserving high-frequency pores, creases, and shading."""
    strength = float(np.clip(strength, 0.0, 1.0))
    if strength <= 1e-6 or mask_2d is None or float(np.max(mask_2d)) <= 1e-4:
        return rgb_tex.copy(), {"applied": False, "shift_lab": [0.0, 0.0, 0.0], "std_scale": [1.0, 1.0, 1.0]}

    lab = srgb_to_lab(rgb_tex)
    sig = max(float(sigma_px), 3.0)
    low_lab = gaussian_filter(lab, sigma=(sig, sig, 0.0), mode="nearest")
    high_lab = lab - low_lab

    src_med = np.asarray(src_stats["median"], dtype=np.float64)
    tgt_med = np.asarray(tgt_stats["median"], dtype=np.float64)
    src_std = np.asarray(src_stats["std"], dtype=np.float64)
    tgt_std = np.asarray(tgt_stats["std"], dtype=np.float64)

    raw_shift = (tgt_med - src_med) * strength
    clamped_shift = np.array(
        [
            np.clip(raw_shift[0], -max_dl, max_dl),
            np.clip(raw_shift[1], -max_dab, max_dab),
            np.clip(raw_shift[2], -max_dab, max_dab),
        ],
        dtype=np.float64,
    )

    raw_scale = np.clip(tgt_std / np.maximum(src_std, 2.0), min_std_scale, max_std_scale)
    std_scale = 1.0 + (raw_scale - 1.0) * (strength * 0.40)

    low_shifted = src_med[None, None, :] + (low_lab - src_med[None, None, :]) * std_scale[None, None, :] + clamped_shift[None, None, :]
    corr_lab = low_shifted + high_lab
    # Clamp LAB into physically plausible range before converting back
    corr_lab[..., 0] = np.clip(corr_lab[..., 0], 0.0, 100.0)
    corr_lab[..., 1] = np.clip(corr_lab[..., 1], -90.0, 90.0)
    corr_lab[..., 2] = np.clip(corr_lab[..., 2], -90.0, 90.0)

    w = np.clip(np.asarray(mask_2d, dtype=np.float64), 0.0, 1.0)[..., None]
    out_lab = lab * (1.0 - w) + corr_lab * w
    out_rgb = np.where(w > 1e-4, lab_to_srgb(out_lab), rgb_tex)
    return out_rgb, {
        "applied": True,
        "shift_lab": [round(float(x), 3) for x in clamped_shift],
        "std_scale": [round(float(x), 3) for x in std_scale],
        "sigma_px": round(sig, 2),
        "mask_mean_weight": round(float(np.mean(mask_2d[mask_2d > 0.01])) if np.any(mask_2d > 0.01) else 0.0, 4),
    }
