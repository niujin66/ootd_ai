"""Smooth anatomical region weight assignment & body cross-section profiling."""

from __future__ import annotations

from dataclasses import dataclass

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


@dataclass(frozen=True)
class BodyCrossSections:
    """Robust per-height torso/body centerline C(y)=(cx,cz) and half-widths (rx,rz)."""

    y_levels: np.ndarray  # [S]
    cx: np.ndarray  # [S]
    cz: np.ndarray  # [S]
    rx: np.ndarray  # [S]
    rz: np.ndarray  # [S]
    body_min_y: float
    body_height: float

    def eval_at(self, y: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Linearly interpolate (cx, cz, rx, rz) at arbitrary Y coordinates."""
        yq = np.asarray(y, dtype=np.float64)
        return (
            np.interp(yq, self.y_levels, self.cx),
            np.interp(yq, self.y_levels, self.cz),
            np.interp(yq, self.y_levels, self.rx),
            np.interp(yq, self.y_levels, self.rz),
        )


def _gauss(x: np.ndarray, center: float, sigma: float) -> np.ndarray:
    z = (x - center) / max(sigma, 1e-6)
    return np.exp(-0.5 * z * z)


def _smoothstep(a: float, b: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - a) / max(b - a, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def extract_body_cross_sections(
    body_pts: np.ndarray,
    body_bounds_yup: tuple[np.ndarray, np.ndarray],
    *,
    num_slices: int = 28,
) -> BodyCrossSections:
    """Estimate smooth centerline C(y)=(cx(y), cz(y)) and torso half-extents rx(y), rz(y).

    Uses a central-band filter in the upper-torso zone so outstretched arms do
    not skew torso center or half-width estimates across different body sizes.
    """
    pts = np.asarray(body_pts, dtype=np.float64)
    b_min = np.asarray(body_bounds_yup[0], dtype=np.float64)
    b_max = np.asarray(body_bounds_yup[1], dtype=np.float64)
    body_h = max(float(b_max[1] - b_min[1]), 1e-4)
    global_cx = 0.5 * float(b_min[0] + b_max[0])
    global_cz = 0.5 * float(b_min[2] + b_max[2])

    y_levels = np.linspace(float(b_min[1]), float(b_max[1]), max(8, num_slices))
    cx = np.full(len(y_levels), global_cx, dtype=np.float64)
    cz = np.full(len(y_levels), global_cz, dtype=np.float64)
    rx = np.full(len(y_levels), 0.145, dtype=np.float64)
    rz = np.full(len(y_levels), 0.105, dtype=np.float64)
    half_band = body_h / max(num_slices - 1, 1) * 0.75

    if len(pts) > 0:
        for i, yl in enumerate(y_levels):
            u = (yl - b_min[1]) / body_h
            sel = np.abs(pts[:, 1] - yl) <= half_band
            if not np.any(sel):
                continue
            sub = pts[sel]
            # Filter out arm points in torso region (0.45 <= u <= 0.80) using robust core X band
            if 0.44 <= u <= 0.80 and len(sub) > 12:
                core = sub[np.abs(sub[:, 0] - global_cx) <= 0.215 * (body_h / 1.72)]
                if len(core) >= 8:
                    sub = core
            if len(sub) >= 6:
                x_lo, x_hi = np.percentile(sub[:, 0], [4, 96])
                z_lo, z_hi = np.percentile(sub[:, 2], [4, 96])
                cx[i] = 0.5 * (x_lo + x_hi)
                cz[i] = 0.5 * (z_lo + z_hi)
                rx[i] = max(0.06, 0.5 * (x_hi - x_lo))
                rz[i] = max(0.05, 0.5 * (z_hi - z_lo))

    # Light 3-tap smoothing so consecutive height bands transition smoothly
    kernel = np.array([0.25, 0.5, 0.25], dtype=np.float64)
    for arr in (cx, cz, rx, rz):
        padded = np.pad(arr, (1, 1), mode="edge")
        arr[:] = np.convolve(padded, kernel, mode="valid")

    return BodyCrossSections(
        y_levels=y_levels,
        cx=cx,
        cz=cz,
        rx=rx,
        rz=rz,
        body_min_y=float(b_min[1]),
        body_height=body_h,
    )


def compute_region_weights(
    vertices_yup: np.ndarray,
    body_bounds_yup: tuple[np.ndarray, np.ndarray],
    slot: str,
    *,
    cross_sections: BodyCrossSections | None = None,
) -> tuple[tuple[str, ...], np.ndarray]:
    """Return ``(region_names, weights[N, R])`` with rows summing exactly to 1.0.

    When ``cross_sections`` is supplied, sleeve/armpit boundaries adapt to the
    target body's actual torso half-width ``rx(y)`` rather than a fixed offset,
    preventing armpit discontinuities on larger bodies (e.g., preset-l).
    """
    pts = np.asarray(vertices_yup, dtype=np.float64)
    n = len(pts)
    b_min, b_max = np.asarray(body_bounds_yup[0], dtype=np.float64), np.asarray(body_bounds_yup[1], dtype=np.float64)
    body_h = max(float(b_max[1] - b_min[1]), 1e-4)
    body_cx = 0.5 * float(b_min[0] + b_max[0])
    u = np.clip((pts[:, 1] - b_min[1]) / body_h, 0.0, 1.2)

    if cross_sections is not None and n > 0:
        local_cx, _, local_rx, _ = cross_sections.eval_at(pts[:, 1])
        dx = pts[:, 0] - local_cx
        abs_dx = np.abs(dx)
        norm_dx = abs_dx / np.maximum(local_rx, 0.08)
    else:
        dx = pts[:, 0] - body_cx
        abs_dx = np.abs(dx)
        norm_dx = abs_dx / 0.145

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

        # Adaptive sleeve boundary relative to torso half-width rx(y)
        sleeve_mask = _smoothstep(1.02, 1.48, norm_dx) * _smoothstep(0.24, 0.52, t)
        torso_mask = 1.0 - 0.85 * sleeve_mask

        w_collar = _gauss(t, 0.96, 0.08) * (1.0 - sleeve_mask)
        w_shoulder = _gauss(t, 0.84, 0.10) * (0.55 + 0.45 * _smoothstep(0.55, 1.25, norm_dx))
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
