"""Smooth anatomical region weight assignment for upper/outerwear and bottom garments."""

from __future__ import annotations

import numpy as np

UPPER_REGIONS = (
    "collar",
    "shoulder",
    "chest",
    "waist",
    "hem",
    "sleeve_left",
    "sleeve_right",
)

BOTTOM_REGIONS = (
    "waistband",
    "hip",
    "crotch",
    "thigh",
    "knee",
    "calf_hem",
)


def _gauss(x: np.ndarray, center: float, sigma: float) -> np.ndarray:
    z = (x - center) / max(sigma, 1e-6)
    return np.exp(-0.5 * z * z)


def _smoothstep(a: float, b: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - a) / max(b - a, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def compute_region_weights(
    vertices_yup: np.ndarray,
    body_bounds_yup: tuple[np.ndarray, np.ndarray],
    slot: str,
) -> tuple[tuple[str, ...], np.ndarray]:
    """Return ``(region_names, weights[N, R])`` with rows summing exactly to 1.0.

    Coordinates are glTF Y-up meters. Uses body-relative normalized height and
    lateral offset so sleeves/crotch/hem are separated smoothly rather than by
    a single hard Y threshold.
    """
    pts = np.asarray(vertices_yup, dtype=np.float64)
    n = len(pts)
    b_min, b_max = np.asarray(body_bounds_yup[0], dtype=np.float64), np.asarray(body_bounds_yup[1], dtype=np.float64)
    body_h = max(float(b_max[1] - b_min[1]), 1e-4)
    body_cx = 0.5 * float(b_min[0] + b_max[0])
    u = np.clip((pts[:, 1] - b_min[1]) / body_h, 0.0, 1.2)
    dx = pts[:, 0] - body_cx
    abs_dx = np.abs(dx)

    norm_slot = (slot or "inner_top").strip().lower()
    if norm_slot == "bottom":
        names = BOTTOM_REGIONS
        if n == 0:
            return names, np.zeros((0, len(names)), dtype=np.float64)
        g_min = float(u.min())
        g_max = float(u.max())
        g_span = max(g_max - g_min, 0.15)
        t = np.clip((u - g_min) / g_span, 0.0, 1.0)  # 0=ankle hem, 1=waistband

        w_wb = _gauss(t, 0.96, 0.10)
        w_hip = _gauss(t, 0.78, 0.13)
        crotch_center = _gauss(abs_dx, 0.0, 0.055)
        w_crotch = _gauss(t, 0.62, 0.09) * (0.25 + 0.75 * crotch_center)
        w_thigh = _gauss(t, 0.52, 0.14)
        w_knee = _gauss(t, 0.30, 0.12)
        w_hem = _gauss(t, 0.06, 0.11)
        raw = np.stack([w_wb, w_hip, w_crotch, w_thigh, w_knee, w_hem], axis=1)
    else:
        names = UPPER_REGIONS
        if n == 0:
            return names, np.zeros((0, len(names)), dtype=np.float64)
        g_min = float(u.min())
        g_max = float(u.max())
        g_span = max(g_max - g_min, 0.15)
        t = np.clip((u - g_min) / g_span, 0.0, 1.0)  # 0=hem, 1=collar/top

        sleeve_mask = _smoothstep(0.145, 0.215, abs_dx) * _smoothstep(0.25, 0.55, t)
        torso_mask = 1.0 - 0.85 * sleeve_mask

        w_collar = _gauss(t, 0.96, 0.08) * (1.0 - sleeve_mask)
        w_shoulder = _gauss(t, 0.84, 0.10) * (0.55 + 0.45 * _smoothstep(0.08, 0.18, abs_dx))
        w_chest = _gauss(t, 0.64, 0.16) * torso_mask
        w_waist = _gauss(t, 0.34, 0.16) * torso_mask
        w_hem = _gauss(t, 0.06, 0.11) * torso_mask
        w_sl = sleeve_mask * (dx < 0).astype(np.float64)
        w_sr = sleeve_mask * (dx >= 0).astype(np.float64)
        raw = np.stack([w_collar, w_shoulder, w_chest, w_waist, w_hem, w_sl, w_sr], axis=1)

    raw = np.maximum(raw, 1e-8)
    row_sums = raw.sum(axis=1, keepdims=True)
    weights = raw / row_sums
    return names, weights
