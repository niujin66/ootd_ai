"""Size-chart-driven cross-section-aware regional deformation with physical sanity clamps."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .regions import BodyCrossSections

MIN_REGION_SCALE = 0.78
MAX_REGION_SCALE = 1.32
BASE_BODY_HEIGHT_M = 1.6834  # Exact reference height of base garment author body (person-001)
MIN_VERTICAL_SHIFT_M = -0.10
MAX_VERTICAL_SHIFT_M = 0.16


def compute_vertical_anchor_shift(
    y_anchor_orig: float,
    body_bounds_yup: tuple[np.ndarray, np.ndarray],
    *,
    base_body_height_m: float = BASE_BODY_HEIGHT_M,
) -> float:
    """Compute bounded anatomical vertical shift so garments follow target body height.

    Maps the garment's authored top anchor proportionally from ``base_body_height_m``
    into the target body's ``[body_min_y, body_max_y]`` range (zero SKU hardcoding).
    """
    b_min = np.asarray(body_bounds_yup[0], dtype=np.float64)
    b_max = np.asarray(body_bounds_yup[1], dtype=np.float64)
    body_min_y = float(b_min[1])
    body_h = max(float(b_max[1] - body_min_y), 0.5)
    base_h = max(float(base_body_height_m), 0.5)
    y_anchor_target = body_min_y + (float(y_anchor_orig) / base_h) * body_h
    shift = y_anchor_target - float(y_anchor_orig)
    return float(np.clip(shift, MIN_VERTICAL_SHIFT_M, MAX_VERTICAL_SHIFT_M))

_BASE_BODY = {
    "height_cm": 168.0,
    "chest_cm": 88.0,
    "waist_cm": 74.0,
    "hip_cm": 90.0,
    "shoulder_cm": 43.0,
}


@dataclass
class DeformationPlan:
    slot: str
    target_size: str
    region_scales_xyz: dict[str, tuple[float, float, float]]
    ease_cm: dict[str, float]
    fit_warnings: list[str] = field(default_factory=list)
    recommended_alternative: str | None = None
    estimated_mode: bool = False
    clamped_regions: list[str] = field(default_factory=list)
    fit_category: str = "comfortable"  # comfortable | snug_warning | incompatible


def _clamp_scale(val: float, region: str, clamped: list[str]) -> float:
    if val < MIN_REGION_SCALE:
        clamped.append(f"{region}:min({val:.2f}->{MIN_REGION_SCALE})")
        return MIN_REGION_SCALE
    if val > MAX_REGION_SCALE:
        clamped.append(f"{region}:max({val:.2f}->{MAX_REGION_SCALE})")
        return MAX_REGION_SCALE
    return float(val)


def _f(d: dict[str, Any] | None, key: str) -> float | None:
    if not isinstance(d, dict):
        return None
    v = d.get(key)
    try:
        num = float(v)
        return num if num > 0 else None
    except (TypeError, ValueError):
        return None


def build_deformation_plan(
    *,
    slot: str,
    body_measurements: dict[str, Any],
    target_size: str,
    target_dims: dict[str, Any],
    reference_dims: dict[str, Any] | None = None,
    size_chart_all: dict[str, dict[str, float]] | None = None,
) -> DeformationPlan:
    """Compute bounded per-region (sx, sy, sz) transforms and honest fit warnings.

    Strictly preserves negative-ease warnings when a size cannot physically fit
    the target body rather than inflating the mesh blindly to look fitted.
    """
    norm_slot = (slot or "inner_top").strip().lower()
    clamped: list[str] = []
    warnings: list[str] = []
    ease_cm: dict[str, float] = {}
    estimated = reference_dims is None or not isinstance(reference_dims, dict)
    fit_category = "comfortable"

    b_h = _f(body_measurements, "height_cm") or _BASE_BODY["height_cm"]
    b_chest = _f(body_measurements, "chest_cm") or _BASE_BODY["chest_cm"]
    b_waist = _f(body_measurements, "waist_cm") or _BASE_BODY["waist_cm"]
    b_hip = _f(body_measurements, "hip_cm") or _BASE_BODY["hip_cm"]
    b_sh = _f(body_measurements, "shoulder_cm") or _BASE_BODY["shoulder_cm"]
    height_ratio = b_h / _BASE_BODY["height_cm"]

    if norm_slot == "bottom":
        g_waist = _f(target_dims, "waist_cm") or (b_waist + 4.0)
        g_hip = _f(target_dims, "hip_cm") or (b_hip + 10.0)
        g_len = _f(target_dims, "length_cm") or _f(target_dims, "outseam_cm")
        r_waist = _f(reference_dims, "waist_cm") or 80.0
        r_hip = _f(reference_dims, "hip_cm") or 102.0
        r_len = _f(reference_dims, "length_cm") or _f(reference_dims, "outseam_cm") or 100.0

        e_waist = round(g_waist - b_waist, 1)
        e_hip = round(g_hip - b_hip, 1)
        ease_cm["waist_cm"] = e_waist
        ease_cm["hip_cm"] = e_hip
        if e_waist < 0:
            fit_category = "incompatible"
            warnings.append(f"腰围余量为负（{e_waist} cm），{target_size} 码无法舒适系扣，建议升码")
        elif e_waist < 1.5:
            fit_category = "snug_warning"
            warnings.append(f"腰围余量偏紧（{e_waist} cm），坐姿可能勒腰")
        if e_hip < 2.0:
            if fit_category != "incompatible":
                fit_category = "snug_warning"
            warnings.append(f"臀围余量偏紧（{e_hip} cm），跨步活动受限")

        s_waist = _clamp_scale(g_waist / r_waist, "waistband", clamped)
        s_hip = _clamp_scale(g_hip / r_hip, "hip", clamped)
        s_len = _clamp_scale((g_len / r_len) if g_len else height_ratio, "length", clamped)
        s_thigh = _clamp_scale(0.6 * s_hip + 0.4 * 1.0, "thigh", clamped)
        s_knee = _clamp_scale(0.35 * s_hip + 0.65 * 1.0, "knee", clamped)
        s_hem = _clamp_scale(0.25 * s_hip + 0.75 * 1.0, "calf_hem", clamped)

        scales = {
            "waistband": (s_waist, s_len, math.sqrt(s_waist)),
            "hip": (s_hip, s_len, 0.55 * s_hip + 0.45 * math.sqrt(s_hip)),
            "crotch": (s_hip, s_len, 0.5 * s_hip + 0.5 * math.sqrt(s_hip)),
            "thigh": (s_thigh, s_len, s_thigh),
            "knee": (s_knee, s_len, s_knee),
            "calf_hem": (s_hem, s_len, s_hem),
        }
    else:
        g_chest = _f(target_dims, "chest_cm") or (b_chest + (18.0 if norm_slot == "outerwear" else 8.0))
        g_sh = _f(target_dims, "shoulder_cm") or (b_sh + (4.0 if norm_slot == "outerwear" else 2.0))
        g_len = _f(target_dims, "length_cm")
        r_chest = _f(reference_dims, "chest_cm") or (110.0 if norm_slot == "outerwear" else 99.0)
        r_sh = _f(reference_dims, "shoulder_cm") or (49.5 if norm_slot == "outerwear" else 45.5)
        r_len = _f(reference_dims, "length_cm") or 69.0

        e_chest = round(g_chest - b_chest, 1)
        e_sh = round(g_sh - b_sh, 1)
        ease_cm["chest_cm"] = e_chest
        ease_cm["shoulder_cm"] = e_sh
        if e_chest < 0:
            fit_category = "incompatible"
            warnings.append(f"胸围余量为负（{e_chest} cm），{target_size} 码明显偏紧，建议升码")
        elif e_chest < (8.0 if norm_slot == "outerwear" else 2.5):
            fit_category = "snug_warning"
            warnings.append(f"胸围余量偏紧（{e_chest} cm），活动空间有限")
        if e_sh < -1.0:
            if fit_category != "incompatible":
                fit_category = "snug_warning"
            warnings.append(f"肩宽不足（{e_sh} cm），肩线可能偏窄")

        s_chest = _clamp_scale(g_chest / r_chest, "chest", clamped)
        s_sh = _clamp_scale(g_sh / r_sh, "shoulder", clamped)
        s_len = _clamp_scale((g_len / r_len) if g_len else height_ratio, "length", clamped)
        # Differentiate chest vs waist/abdomen expansion using target body waist ratio
        waist_body_ratio = b_waist / _BASE_BODY["waist_cm"]
        s_waist_raw = 0.55 * s_chest + 0.45 * waist_body_ratio
        # Do NOT secretly expand incompatible/negative-ease sizes to hide clipping
        if fit_category == "incompatible":
            s_waist_raw = min(s_waist_raw, max(s_chest, 1.0))
        s_waist = _clamp_scale(s_waist_raw, "waist", clamped)
        s_collar = _clamp_scale(1.0 + 0.35 * (s_sh - 1.0), "collar", clamped)
        s_sleeve = _clamp_scale(0.55 * s_chest + 0.45 * height_ratio, "sleeve", clamped)
        # Z depth follows body fullness smoothly (avoiding boxy uniform XYZ scaling)
        sz_chest = 0.55 * s_chest + 0.45 * math.sqrt(s_chest)
        sz_waist = 0.50 * s_waist + 0.50 * math.sqrt(s_waist)
        if fit_category == "incompatible":
            sz_chest = min(sz_chest, math.sqrt(max(s_chest, 0.78)))
            sz_waist = min(sz_waist, math.sqrt(max(s_waist, 0.78)))

        scales = {
            "collar": (s_collar, s_len, s_collar),
            "shoulder": (s_sh, s_len, 0.5 * s_sh + 0.5 * sz_chest),
            "chest": (s_chest, s_len, sz_chest),
            "waist": (s_waist, s_len, sz_waist),
            "hem": (0.82 * s_waist + 0.18 * s_chest, s_len, 0.82 * sz_waist + 0.18 * sz_chest),
            "sleeve_left": (s_sleeve, s_len, 0.5 * s_sleeve + 0.5 * sz_chest),
            "sleeve_right": (s_sleeve, s_len, 0.5 * s_sleeve + 0.5 * sz_chest),
        }

    alt_size: str | None = None
    if warnings and size_chart_all:
        ordered = list(size_chart_all.keys())
        if target_size in ordered:
            idx = ordered.index(target_size)
            if idx + 1 < len(ordered):
                alt_size = ordered[idx + 1]

    return DeformationPlan(
        slot=norm_slot,
        target_size=target_size,
        region_scales_xyz=scales,
        ease_cm=ease_cm,
        fit_warnings=warnings,
        recommended_alternative=alt_size,
        estimated_mode=estimated,
        clamped_regions=clamped,
        fit_category=fit_category,
    )


def apply_regional_deformation(
    vertices_yup: np.ndarray,
    region_names: tuple[str, ...],
    region_weights: np.ndarray,
    plan: DeformationPlan,
    body_bounds_yup: tuple[np.ndarray, np.ndarray],
    *,
    cross_sections: BodyCrossSections | None = None,
    align_vertical_anchor: bool = False,
) -> np.ndarray:
    """Apply smooth Linear Blend regional transforms in local torso coordinates C(y)."""
    pts = np.asarray(vertices_yup, dtype=np.float64)
    if len(pts) == 0:
        return pts.copy()

    b_min = np.asarray(body_bounds_yup[0], dtype=np.float64)
    b_max = np.asarray(body_bounds_yup[1], dtype=np.float64)
    global_cx = 0.5 * float(b_min[0] + b_max[0])
    global_cz = 0.5 * float(b_min[2] + b_max[2])
    y_anchor_orig = float(pts[:, 1].max())
    y_shift = compute_vertical_anchor_shift(y_anchor_orig, body_bounds_yup) if align_vertical_anchor else 0.0
    y_anchor = y_anchor_orig + y_shift
    y_sample = pts[:, 1] + y_shift

    if cross_sections is not None:
        local_cx, local_cz, _, _ = cross_sections.eval_at(y_sample)
        # Blend gently with global axis so sleeves & collar don't shear vertically
        cx = 0.65 * local_cx + 0.35 * global_cx
        cz = 0.65 * local_cz + 0.35 * global_cz
    else:
        cx = np.full(len(pts), global_cx, dtype=np.float64)
        cz = np.full(len(pts), global_cz, dtype=np.float64)

    scale_matrix = np.ones((len(region_names), 3), dtype=np.float64)
    for ri, rname in enumerate(region_names):
        sx, sy, sz = plan.region_scales_xyz.get(rname, (1.0, 1.0, 1.0))
        scale_matrix[ri, 0] = sx
        scale_matrix[ri, 1] = sy
        scale_matrix[ri, 2] = sz

    per_vertex_scale = region_weights @ scale_matrix  # [N, 3]
    out = np.empty_like(pts)
    out[:, 0] = cx + (pts[:, 0] - cx) * per_vertex_scale[:, 0]
    out[:, 1] = y_anchor + (pts[:, 1] - y_anchor_orig) * per_vertex_scale[:, 1]
    out[:, 2] = cz + (pts[:, 2] - cz) * per_vertex_scale[:, 2]
    return out
