# -*- coding: utf-8 -*-
"""Parametric + constrained local-refinement body fitter for person-002."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
from typing import Any

import numpy as np
from PIL import Image, ImageDraw
from scipy.optimize import least_squares
import trimesh

THIS_DIR = Path(__file__).resolve().parent
RECON_DIR = THIS_DIR.parent
REPO_ROOT = RECON_DIR.parent
SERVER_TOOLS_DIR = REPO_ROOT / "server" / "tools"
for _p in (str(RECON_DIR), str(SERVER_TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from export_glb_guard import find_extensions, read_glb, strip_file  # noqa: E402
from person002.adapters import (  # noqa: E402
    BodyMeshResult,
    J_L_ELBOW,
    J_L_HIP,
    J_L_SHOULDER,
    J_L_WRIST,
    J_NECK,
    J_PELVIS,
    J_R_ELBOW,
    J_R_SHOULDER,
    J_R_WRIST,
    J_SPINE1,
    J_SPINE2,
    J_SPINE3,
    SmplxBodyAdapter,
)
from person002.analyze_person_capture import _estimate_foreground_bbox, _load_rgb_pil  # noqa: E402
from person002.capture_schema import (  # noqa: E402
    BodyMeasurements,
    check_coordinate_system,
    discover_capture_layout,
    load_measurements,
)
from person002.measure_body_mesh import (  # noqa: E402
    WEIGHT_ESTIMATION_SCOPE,
    _closed_mesh_volume_m3,
    _pick_central_torso_contour,
    compare_against_targets,
    measure_body_mesh,
    resolve_anatomical_planes,
    slice_horizontal_contours,
)

# Engineering verification preset ONLY — explicitly flagged non-real-person in every output report.
TECH_VERIFY_PRESET: dict[str, Any] = {
    "height_mm": 1750.0,
    "shoulder_width_mm": 435.0,
    "chest_circumference_mm": 940.0,
    "waist_circumference_mm": 780.0,
    "hip_circumference_mm": 950.0,
    "neck_circumference_mm": 370.0,
    "arm_length_mm": None,
    "inseam_mm": None,
    "thigh_circumference_mm": None,
    "weight_kg": 66.0,
    "measured_at": "tech-verify-preset",
    "measurement_error_mm": 0.0,
    "measurement_notes": "仅用于工程管线验证的合成目标尺寸，不代表真人采集数据。",
}


def _compute_smooth_normals(verts: np.ndarray, faces: np.ndarray) -> np.ndarray:
    p0, p1, p2 = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    fn = np.cross(p1 - p0, p2 - p0)
    vn = np.zeros_like(verts, dtype=np.float64)
    np.add.at(vn, faces[:, 0], fn)
    np.add.at(vn, faces[:, 1], fn)
    np.add.at(vn, faces[:, 2], fn)
    lens = np.linalg.norm(vn, axis=1, keepdims=True)
    return np.where(lens > 1e-12, vn / np.maximum(lens, 1e-12), np.array([0.0, 1.0, 0.0]))


def _extract_silhouette_aspect_priors(views_dir: Path | None) -> dict[str, float]:
    """Extract optional front/side foreground width-to-height aspect ratios as weak geometric hints."""
    if views_dir is None or not views_dir.is_dir():
        return {}
    discovered = discover_capture_layout(views_dir, layout="auto")
    priors: dict[str, float] = {}
    for view_key in ("front", "left", "right"):
        p = discovered["body_views"].get(view_key)
        if p is None:
            continue
        try:
            rgb = _load_rgb_pil(p)
            h, w = rgb.shape[:2]
            # Reuse foreground bbox via downscaled mask
            import cv2

            scale = min(1.0, 480.0 / float(max(h, w)))
            ws, hs = max(32, int(round(w * scale))), max(32, int(round(h * scale)))
            small = cv2.resize(rgb, (ws, hs), interpolation=cv2.INTER_AREA).astype(np.float32)
            bh, bw = max(3, int(hs * 0.04)), max(3, int(ws * 0.04))
            border = np.concatenate(
                [
                    small[:bh, :, :].reshape(-1, 3),
                    small[-bh:, :, :].reshape(-1, 3),
                    small[:, :bw, :].reshape(-1, 3),
                    small[:, -bw:, :].reshape(-1, 3),
                ],
                axis=0,
            )
            bg_med = np.median(border, axis=0)
            bg_mad = np.median(np.abs(border - bg_med[None, :]), axis=0)
            thr = max(float(np.linalg.norm(bg_mad) * 3.0), 22.0)
            fg = (np.linalg.norm(small - bg_med[None, None, :], axis=2) > thr).astype(np.uint8)
            num_cc, _, stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
            if num_cc > 1:
                lid = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
                cc_w = float(stats[lid, cv2.CC_STAT_WIDTH])
                cc_h = float(stats[lid, cv2.CC_STAT_HEIGHT])
                if cc_h > 0.30 * hs and cc_w > 0.05 * ws:
                    priors[f"{view_key}_wh_ratio"] = round(cc_w / cc_h, 4)
        except Exception:
            continue
    side_vals = [priors[k] for k in ("left_wh_ratio", "right_wh_ratio") if k in priors]
    if side_vals:
        priors["side_wh_ratio"] = round(sum(side_vals) / len(side_vals), 4)
    return priors


def _hinge_band_residual(val: float, lo: float, hi: float, scale: float) -> float:
    if val < lo:
        return (lo - val) / scale
    if val > hi:
        return (val - hi) / scale
    return 0.0


def _fast_parametric_metrics(
    mesh_res: BodyMeshResult,
    torso_face_mask: np.ndarray,
    no_distal_face_mask: np.ndarray,
    need_neck: bool = False,
    need_inseam_or_thigh: bool = False,
) -> dict[str, float]:
    """Fast anatomical measurement inside the least-squares optimization loop."""
    v = mesh_res.vertices
    f = mesh_res.faces
    j = mesh_res.joints

    y_min = float(v[:, 1].min())
    height_m = float(v[:, 1].max() - y_min)
    planes = resolve_anatomical_planes(y_min=y_min, height_m=height_m, joints=j)
    shoulder_y = float(planes["shoulder_y_m"])
    neck_y = float(planes["neck_y_m"])
    chest_y = float(planes["chest_y_m"])
    waist_center_y = float(planes["waist_y_m"])
    hip_center_y = float(planes["hip_y_m"])

    sh_loop = _pick_central_torso_contour(
        slice_horizontal_contours(v, f, shoulder_y, face_mask=no_distal_face_mask),
        max_center_x_m=0.10,
    )
    ch_loop = _pick_central_torso_contour(slice_horizontal_contours(v, f, chest_y, face_mask=torso_face_mask))

    waist_vals = []
    for dy in (-0.020, 0.0, 0.020):
        wc = _pick_central_torso_contour(slice_horizontal_contours(v, f, waist_center_y + dy, face_mask=torso_face_mask))
        if wc is not None and wc["closed"]:
            waist_vals.append(float(wc["perimeter_m"]))

    hip_vals = []
    for dy in (-0.025, 0.0, 0.025):
        hc = _pick_central_torso_contour(slice_horizontal_contours(v, f, hip_center_y + dy, face_mask=torso_face_mask))
        if hc is not None and hc["closed"]:
            hip_vals.append(float(hc["perimeter_m"]))

    neck_circ_m = 0.37
    if need_neck:
        neck_vals = []
        for dy in (0.025, 0.045, 0.065):
            nc = _pick_central_torso_contour(slice_horizontal_contours(v, f, neck_y + dy), max_center_x_m=0.05)
            if nc is not None and nc["closed"] and nc["perimeter_m"] < 0.55:
                neck_vals.append(float(nc["perimeter_m"]))
        if neck_vals:
            neck_circ_m = min(neck_vals)

    crotch_y = None
    thigh_circ_m = None
    if need_inseam_or_thigh:
        scan_hi = y_min + 0.52 * height_m
        scan_lo = y_min + 0.34 * height_m
        for y_s in np.arange(scan_hi, scan_lo, -0.008):
            loops = [
                c
                for c in slice_horizontal_contours(v, f, float(y_s), face_mask=torso_face_mask)
                if c["closed"] and c["perimeter_m"] >= 0.25 and abs(c["center_x_m"]) < 0.22
            ]
            left_leg = [c for c in loops if c["center_x_m"] > 0.02 and c["x_min_m"] > -0.02]
            right_leg = [c for c in loops if c["center_x_m"] < -0.02 and c["x_max_m"] < 0.02]
            if left_leg and right_leg:
                crotch_y = float(y_s)
                break
        if crotch_y is not None:
            th_loops = [
                c
                for c in slice_horizontal_contours(v, f, crotch_y - 0.050, face_mask=torso_face_mask)
                if c["closed"] and 0.22 <= c["perimeter_m"] <= 0.95 and abs(c["center_x_m"]) < 0.24
            ]
            l_legs = [c for c in th_loops if c["center_x_m"] > 0.02]
            r_legs = [c for c in th_loops if c["center_x_m"] < -0.02]
            if l_legs and r_legs:
                thigh_circ_m = 0.5 * (
                    max(l_legs, key=lambda c: c["perimeter_m"])["perimeter_m"]
                    + max(r_legs, key=lambda c: c["perimeter_m"])["perimeter_m"]
                )

    arm_len_m = 0.5 * (
        float(np.linalg.norm(j[J_L_ELBOW] - j[J_L_SHOULDER]) + np.linalg.norm(j[J_L_WRIST] - j[J_L_ELBOW]))
        + float(np.linalg.norm(j[J_R_ELBOW] - j[J_R_SHOULDER]) + np.linalg.norm(j[J_R_WRIST] - j[J_R_ELBOW]))
    )
    vol_kg = _closed_mesh_volume_m3(v, f) * float(WEIGHT_ESTIMATION_SCOPE["assumed_density_kg_m3"])
    x_span = float(v[:, 0].max() - v[:, 0].min())
    z_span = float(v[:, 2].max() - v[:, 2].min())

    out: dict[str, float] = {
        "height_mm": height_m * 1000.0,
        "shoulder_width_mm": float(sh_loop["x_span_m"] * 1000.0) if sh_loop is not None else 430.0,
        "chest_circumference_mm": float(ch_loop["perimeter_m"] * 1000.0) if ch_loop is not None else 940.0,
        "waist_circumference_mm": min(waist_vals) * 1000.0 if waist_vals else 800.0,
        "hip_circumference_mm": max(hip_vals) * 1000.0 if hip_vals else 950.0,
        "neck_circumference_mm": neck_circ_m * 1000.0,
        "arm_length_mm": arm_len_m * 1000.0,
        "weight_kg": vol_kg,
        "front_wh_ratio": x_span / max(height_m, 1e-6),
        "side_wh_ratio": z_span / max(height_m, 1e-6),
    }
    if crotch_y is not None:
        out["inseam_mm"] = (crotch_y - y_min) * 1000.0
    if thigh_circ_m is not None:
        out["thigh_circumference_mm"] = thigh_circ_m * 1000.0
    return out


def _apply_constrained_local_refinement(
    verts: np.ndarray,
    faces: np.ndarray,
    joints: np.ndarray,
    weights: np.ndarray,
    targets: BodyMeasurements,
    max_offset_m: float = 0.008,
) -> tuple[np.ndarray, dict[str, float]]:
    """Bounded smooth radial micro-refinement for residual torso/shoulder errors after beta fit."""
    v = verts.copy()
    applied_shifts: dict[str, float] = {}

    w = weights
    arm_all_w = w[:, [J_L_SHOULDER, J_R_SHOULDER, J_L_ELBOW, J_R_ELBOW, J_L_WRIST, J_R_WRIST]].sum(axis=1)
    if w.shape[1] > 25:
        arm_all_w = arm_all_w + w[:, 25:].sum(axis=1)
    torso_w = np.clip(1.0 - arm_all_w / 0.25, 0.0, 1.0)
    distal_w = w[:, [J_L_ELBOW, J_R_ELBOW, J_L_WRIST, J_R_WRIST]].sum(axis=1)
    if w.shape[1] > 25:
        distal_w = distal_w + w[:, 25:].sum(axis=1)
    upper_arm_w = np.clip(1.0 - distal_w / 0.08, 0.0, 1.0)

    # Run at most 3 gentle passes; keep vertex displacement strictly bounded
    total_disp = np.zeros_like(v)
    for _ in range(3):
        m = measure_body_mesh(v, faces)
        sec = m["section_heights_m"]
        step_disp = np.zeros_like(v)

        # Girth bands (chest, waist, hip): radial XZ scaling around torso center
        girth_specs = (
            ("chest_circumference_mm", targets.chest_circumference_mm, sec["chest_y_m"], 0.060),
            ("waist_circumference_mm", targets.waist_circumference_mm, sec["waist_y_m"], 0.055),
            ("hip_circumference_mm", targets.hip_circumference_mm, sec["hip_y_m"], 0.065),
        )
        for key, tgt_mm, y_band, sigma in girth_specs:
            cur_mm = m.get(key)
            if cur_mm is None or abs(cur_mm - tgt_mm) <= 4.0:
                continue
            # Approximate radial delta: dC ~= 2 * pi * dr
            dr_needed = ((tgt_mm - cur_mm) / 1000.0) / (2.0 * math.pi)
            dr_step = float(np.clip(dr_needed * 0.75, -0.004, 0.004))
            wy = np.exp(-0.5 * ((v[:, 1] - y_band) / sigma) ** 2) * torso_w
            rad = np.column_stack([v[:, 0], np.zeros(len(v)), v[:, 2]])
            r_norm = np.linalg.norm(rad, axis=1, keepdims=True)
            rad_dir = np.where(r_norm > 1e-5, rad / np.maximum(r_norm, 1e-5), 0.0)
            step_disp += rad_dir * (dr_step * wy)[:, None]
            applied_shifts[key] = round(applied_shifts.get(key, 0.0) + dr_step * 1000.0, 2)

        # Shoulder width band: smooth lateral X adjustment
        cur_sh = m.get("shoulder_width_mm")
        if cur_sh is not None and abs(cur_sh - targets.shoulder_width_mm) > 5.0:
            dx_needed = 0.5 * ((targets.shoulder_width_mm - cur_sh) / 1000.0)
            dx_step = float(np.clip(dx_needed * 0.75, -0.004, 0.004))
            y_sh = sec["shoulder_y_m"]
            wy = np.exp(-0.5 * ((v[:, 1] - y_sh) / 0.040) ** 2) * upper_arm_w
            x_lat = np.clip((np.abs(v[:, 0]) - 0.10) / 0.08, 0.0, 1.0) * np.sign(v[:, 0])
            step_disp[:, 0] += dx_step * wy * x_lat
            applied_shifts["shoulder_width_mm"] = round(applied_shifts.get("shoulder_width_mm", 0.0) + dx_step * 2000.0, 2)

        cand_total = total_disp + step_disp
        norms = np.linalg.norm(cand_total, axis=1, keepdims=True)
        clip_scale = np.where(norms > max_offset_m, max_offset_m / np.maximum(norms, 1e-12), 1.0)
        cand_total = cand_total * clip_scale
        v = verts + cand_total
        total_disp = cand_total
        if np.max(np.abs(step_disp)) < 1e-5:
            break

    return v, applied_shifts


def fit_body_to_measurements(
    adapter: SmplxBodyAdapter,
    targets: BodyMeasurements,
    silhouette_priors: dict[str, float] | None = None,
    num_opt_betas: int = 12,
    lambda_prior: float = 0.14,
    enable_local_refinement: bool = True,
) -> dict[str, Any]:
    """Two-stage body fitting: global scale + shape betas, followed by bounded local refinement."""
    rotvecs = adapter.default_apose_rotvecs()
    w = adapter.weights
    f = adapter.faces

    arm_all_w = w[:, [J_L_SHOULDER, J_R_SHOULDER, J_L_ELBOW, J_R_ELBOW, J_L_WRIST, J_R_WRIST]].sum(axis=1)
    if w.shape[1] > 25:
        arm_all_w = arm_all_w + w[:, 25:].sum(axis=1)
    torso_v = arm_all_w < 0.25
    torso_face_mask = torso_v[f[:, 0]] & torso_v[f[:, 1]] & torso_v[f[:, 2]]

    distal_w = w[:, [J_L_ELBOW, J_R_ELBOW, J_L_WRIST, J_R_WRIST]].sum(axis=1)
    if w.shape[1] > 25:
        distal_w = distal_w + w[:, 25:].sum(axis=1)
    no_distal_v = distal_w < 0.08
    no_distal_face_mask = no_distal_v[f[:, 0]] & no_distal_v[f[:, 1]] & no_distal_v[f[:, 2]]

    target_height_m = targets.height_mm / 1000.0
    n_b = min(int(num_opt_betas), adapter.num_betas)
    sil_priors = silhouette_priors or {}
    need_inseam_thigh = targets.inseam_mm is not None or targets.thigh_circumference_mm is not None

    lo_bmi, hi_bmi = WEIGHT_ESTIMATION_SCOPE["valid_bmi_range"]
    lo_h, hi_h = WEIGHT_ESTIMATION_SCOPE["valid_height_m_range"]
    weight_target_out_of_scope = False
    weight_res_w = 0.70
    if targets.weight_kg is not None:
        target_bmi = float(targets.weight_kg) / max(target_height_m * target_height_m, 1e-6)
        if not (lo_h <= target_height_m <= hi_h and lo_bmi <= target_bmi <= hi_bmi):
            weight_target_out_of_scope = True
            weight_res_w = 0.20

    def _run_scaled(betas_vec: np.ndarray) -> tuple[BodyMeshResult, float]:
        full_b = np.zeros(adapter.num_betas, dtype=np.float64)
        full_b[:n_b] = betas_vec
        raw = adapter.generate_mesh(full_b, rotvecs=rotvecs, global_scale=1.0, align_foot_origin=True)
        raw_h = float(raw.vertices[:, 1].max() - raw.vertices[:, 1].min())
        g_scale = target_height_m / max(raw_h, 1e-6)
        scaled = adapter.generate_mesh(full_b, rotvecs=rotvecs, global_scale=g_scale, align_foot_origin=True)
        return scaled, g_scale

    side_target_ratio = sil_priors.get("side_wh_ratio")
    if side_target_ratio is None:
        side_candidates = [sil_priors[k] for k in ("left_wh_ratio", "right_wh_ratio") if k in sil_priors]
        if side_candidates:
            side_target_ratio = sum(side_candidates) / len(side_candidates)

    def residuals(b_vec: np.ndarray) -> np.ndarray:
        mesh_res, _ = _run_scaled(b_vec)
        fm = _fast_parametric_metrics(
            mesh_res,
            torso_face_mask=torso_face_mask,
            no_distal_face_mask=no_distal_face_mask,
            need_neck=(targets.neck_circumference_mm is not None),
            need_inseam_or_thigh=need_inseam_thigh,
        )
        res_list = [
            (fm["shoulder_width_mm"] - targets.shoulder_width_mm) / 10.0,
            (fm["chest_circumference_mm"] - targets.chest_circumference_mm) / 14.0,
            (fm["waist_circumference_mm"] - targets.waist_circumference_mm) / 14.0,
            (fm["hip_circumference_mm"] - targets.hip_circumference_mm) / 14.0,
        ]
        if targets.neck_circumference_mm is not None:
            res_list.append(0.6 * (fm["neck_circumference_mm"] - targets.neck_circumference_mm) / 12.0)
        if targets.arm_length_mm is not None:
            res_list.append(0.65 * (fm["arm_length_mm"] - targets.arm_length_mm) / 14.0)
        if targets.inseam_mm is not None and "inseam_mm" in fm:
            res_list.append(0.65 * (fm["inseam_mm"] - targets.inseam_mm) / 14.0)
        if targets.thigh_circumference_mm is not None and "thigh_circumference_mm" in fm:
            res_list.append(0.65 * (fm["thigh_circumference_mm"] - targets.thigh_circumference_mm) / 14.0)
        if targets.weight_kg is not None:
            res_list.append(weight_res_w * (fm["weight_kg"] - targets.weight_kg) / 4.0)
        if "front_wh_ratio" in sil_priors:
            res_list.append(0.20 * (fm["front_wh_ratio"] - sil_priors["front_wh_ratio"]) / 0.10)
        if side_target_ratio is not None:
            res_list.append(0.20 * (fm["side_wh_ratio"] - side_target_ratio) / 0.08)

        # Soft anthropometric proportion guardrails (activate only outside physiological band)
        h_mm = max(fm["height_mm"], 1e-3)
        res_list.append(1.5 * _hinge_band_residual(fm["shoulder_width_mm"] / h_mm, 0.21, 0.30, 0.03))
        res_list.append(1.5 * _hinge_band_residual(fm["waist_circumference_mm"] / max(fm["hip_circumference_mm"], 1.0), 0.65, 1.05, 0.06))
        res_list.append(1.2 * _hinge_band_residual(fm["arm_length_mm"] / h_mm, 0.28, 0.38, 0.03))
        if "inseam_mm" in fm:
            res_list.append(1.2 * _hinge_band_residual(fm["inseam_mm"] / h_mm, 0.40, 0.52, 0.03))

        # Shape regularization prior (slightly stronger on higher-order shape modes b_vec[4:])
        prior_weights = np.full(n_b, lambda_prior, dtype=np.float64)
        if n_b > 4:
            prior_weights[4:] = lambda_prior * 1.35
        res_list.extend((prior_weights * b_vec).tolist())
        return np.array(res_list, dtype=np.float64)

    x0 = np.zeros(n_b, dtype=np.float64)
    opt = least_squares(
        residuals,
        x0,
        bounds=(-3.5, 3.5),
        method="trf",
        diff_step=0.05,
        max_nfev=35,
    )

    stage_a_res, g_scale = _run_scaled(opt.x)
    stage_a_meas = measure_body_mesh(stage_a_res.vertices, stage_a_res.faces, stage_a_res.joints, stage_a_res.weights)
    stage_a_cmp = compare_against_targets(stage_a_meas, targets.to_dict())

    verts_final = stage_a_res.vertices
    local_shifts: dict[str, float] = {}
    if enable_local_refinement:
        needs_refine = any(
            not item.get("passed", False)
            or float(item.get("abs_error_mm", 0.0)) > 0.75 * float(item.get("tolerance_mm", 1e9))
            for item in stage_a_cmp["checks"].values()
        )
        if needs_refine:
            verts_final, local_shifts = _apply_constrained_local_refinement(
                stage_a_res.vertices,
                stage_a_res.faces,
                stage_a_res.joints,
                stage_a_res.weights,
                targets,
                max_offset_m=0.008,
            )
            # Re-align foot floor & center exactly
            y_min = float(verts_final[:, 1].min())
            foot = verts_final[verts_final[:, 1] <= y_min + 0.03]
            cx = float(foot[:, 0].mean()) if len(foot) else 0.0
            cz = float(foot[:, 2].mean()) if len(foot) else 0.0
            verts_final = verts_final + np.array([-cx, -y_min, -cz], dtype=np.float64)[None, :]

    normals_final = _compute_smooth_normals(verts_final, stage_a_res.faces)
    final_y_min = float(verts_final[:, 1].min())
    final_height_m = float(verts_final[:, 1].max() - final_y_min)
    resolved_planes = resolve_anatomical_planes(
        y_min=final_y_min,
        height_m=final_height_m,
        joints=stage_a_res.joints,
    )
    plane_heights_m = {
        k: float(resolved_planes[k])
        for k in ("shoulder_y_m", "neck_y_m", "chest_y_m", "waist_y_m", "hip_y_m")
    }
    return {
        "vertices": verts_final,
        "faces": stage_a_res.faces,
        "normals": normals_final,
        "joints": stage_a_res.joints,
        "weights": stage_a_res.weights,
        "betas": stage_a_res.params["betas"],
        "global_scale": g_scale,
        "optimizer_nfev": int(opt.nfev),
        "optimizer_cost": round(float(opt.cost), 6),
        "plane_heights_m": plane_heights_m,
        "weight_target_out_of_scope": weight_target_out_of_scope,
        "stage_a_measurements": stage_a_meas,
        "stage_a_comparison": stage_a_cmp,
        "local_refinement_shifts_mm": local_shifts,
        "adapter_name": stage_a_res.adapter_name,
        "license_notice": stage_a_res.license_notice,
    }


def _render_4views_sheet(
    mesh: trimesh.Trimesh,
    output_png: Path,
    report_summary: dict[str, Any],
) -> None:
    """Render Front / Left / Back / Right orthographic preview sheet for visual inspection."""
    h_m = float(mesh.bounds[1, 1] - mesh.bounds[0, 1])
    y_mid = 0.5 * float(mesh.bounds[0, 1] + mesh.bounds[1, 1])
    target = np.array([0.0, y_mid, 0.0], dtype=np.float64)
    up = np.array([0.0, 1.0, 0.0], dtype=np.float64)
    half_ext = max(h_m * 0.56, 0.5)

    v = np.asarray(mesh.vertices, dtype=np.float64)
    f = np.asarray(mesh.faces, dtype=np.int64)
    vn = _compute_smooth_normals(v, f)

    pw, ph = 360, 560
    header_h = 56
    sheet = Image.new("RGB", (pw * 4, ph + header_h), (242, 246, 250))
    draw = ImageDraw.Draw(sheet)

    views = (
        ("Front (+Z)", np.array([0.0, y_mid, 3.0])),
        ("Left (+X)", np.array([3.0, y_mid, 0.0])),
        ("Back (-Z)", np.array([0.0, y_mid, -3.0])),
        ("Right (-X)", np.array([-3.0, y_mid, 0.0])),
    )
    base_col = np.array([196.0, 174.0, 158.0], dtype=np.float64)

    for idx, (label, cam_pos) in enumerate(views):
        fwd = target - cam_pos
        fwd /= np.linalg.norm(fwd)
        right = np.cross(fwd, up)
        right /= np.linalg.norm(right)
        true_up = np.cross(right, fwd)
        light_dir = -fwd * 0.72 + true_up * 0.52 + right * 0.45
        light_dir /= np.linalg.norm(light_dir)

        rel = v - target
        x_cam = rel @ right
        y_cam = rel @ true_up
        z_cam = (v - cam_pos) @ fwd
        scale = min(pw, ph) * 0.5 / half_ext
        px = x_cam * scale + (pw - 1) * 0.5
        py = -y_cam * scale + (ph - 1) * 0.5

        x0, x1, x2 = px[f[:, 0]], px[f[:, 1]], px[f[:, 2]]
        y0, y1, y2 = py[f[:, 0]], py[f[:, 1]], py[f[:, 2]]
        z0, z1, z2 = z_cam[f[:, 0]], z_cam[f[:, 1]], z_cam[f[:, 2]]
        n0, n1, n2 = vn[f[:, 0]], vn[f[:, 1]], vn[f[:, 2]]

        rx0 = np.floor(np.minimum(np.minimum(x0, x1), x2)).astype(int)
        rx1 = np.ceil(np.maximum(np.maximum(x0, x1), x2)).astype(int)
        ry0 = np.floor(np.minimum(np.minimum(y0, y1), y2)).astype(int)
        ry1 = np.ceil(np.maximum(np.maximum(y0, y1), y2)).astype(int)
        min_x, max_x = np.clip(rx0, 0, pw - 1), np.clip(rx1, 0, pw - 1)
        min_y, max_y = np.clip(ry0, 0, ph - 1), np.clip(ry1, 0, ph - 1)
        area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
        valid_tri = np.where(
            (rx1 >= 0) & (rx0 < pw) & (ry1 >= 0) & (ry0 < ph) & (z0 > 0.05) & (z1 > 0.05) & (z2 > 0.05) & (np.abs(area) > 1e-4)
        )[0]

        color_buf = np.full((ph, pw, 3), (242, 246, 250), dtype=np.float64)
        z_buf = np.full((ph, pw), np.inf, dtype=np.float64)

        for ti in valid_tri:
            ix0, ix1, iy0, iy1 = min_x[ti], max_x[ti], min_y[ti], max_y[ti]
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
            ys_i, xs_i = np.where(inside)
            py_s, px_s = iy0 + ys_i, ix0 + xs_i
            ww0, ww1, ww2 = w0[ys_i, xs_i], w1[ys_i, xs_i], w2[ys_i, xs_i]
            z_s = ww0 * z0[ti] + ww1 * z1[ti] + ww2 * z2[ti]
            closer = z_s < z_buf[py_s, px_s]
            if not np.any(closer):
                continue
            py_c, px_c = py_s[closer], px_s[closer]
            z_buf[py_c, px_c] = z_s[closer]
            npix = ww0[closer, None] * n0[ti] + ww1[closer, None] * n1[ti] + ww2[closer, None] * n2[ti]
            npix /= np.linalg.norm(npix, axis=1, keepdims=True) + 1e-12
            ndotl = np.clip(np.abs(npix @ light_dir), 0.22, 1.0)
            shade = (0.45 + 0.55 * ndotl)[:, None]
            color_buf[py_c, px_c] = np.clip(base_col[None, :] * shade, 0.0, 255.0)

        panel = Image.fromarray(color_buf.astype(np.uint8))
        sheet.paste(panel, (idx * pw, header_h))
        draw.rectangle([idx * pw + 8, header_h + 6, (idx + 1) * pw - 8, header_h + 30], fill=(24, 34, 48))
        draw.text((idx * pw + 16, header_h + 12), label, fill=(255, 255, 255))

    m = report_summary["measured"]
    tag = "TECH VERIFY ONLY" if report_summary["mode"] == "tech_verify_only" else "REAL PERSON"
    banner = (
        f"[{tag}] H={m['height_mm']}mm  Sh={m['shoulder_width_mm']}mm  "
        f"Chest={m['chest_circumference_mm']}mm  Waist={m['waist_circumference_mm']}mm  "
        f"Hip={m['hip_circumference_mm']}mm  P0-1={report_summary['p0_1_passed']}"
    )
    draw.rectangle([0, 0, pw * 4, header_h], fill=(15, 23, 42))
    draw.text((16, 18), banner, fill=(248, 250, 252))
    output_png.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output_png)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="拟合 person-002 参数化静态 A-pose 人体并执行 P0-1 测量验收")
    src_group = parser.add_mutually_exclusive_group(required=True)
    src_group.add_argument("--measurements", type=Path, help="真实人体尺寸 measurements.json")
    src_group.add_argument(
        "--tech-verify-preset",
        action="store_true",
        help="仅用于工程联调验证的合成预设尺寸（报告中强制标明非真人验收）",
    )
    parser.add_argument("--views-dir", type=Path, default=None, help="可选多视角采集目录（提取正面与侧面轮廓比例先验）")
    parser.add_argument("--smplx-npz", type=Path, default=None, help="SMPLX_NEUTRAL_2020.npz 路径（未传则读取 OOTD_SMPLX_NPZ）")
    parser.add_argument("--scanned-head-dir", type=Path, default=None, help="可选 V9 头部重建目录（用于串联头身融合并核验头颈法线与肤色）")
    parser.add_argument("--output-dir", required=True, type=Path, help="输出目录")
    parser.add_argument("--no-local-refine", action="store_true", help="关闭阶段 B 限幅局部微调")
    args = parser.parse_args(argv)

    if args.tech_verify_preset:
        targets = BodyMeasurements(
            height_mm=TECH_VERIFY_PRESET["height_mm"],
            shoulder_width_mm=TECH_VERIFY_PRESET["shoulder_width_mm"],
            chest_circumference_mm=TECH_VERIFY_PRESET["chest_circumference_mm"],
            waist_circumference_mm=TECH_VERIFY_PRESET["waist_circumference_mm"],
            hip_circumference_mm=TECH_VERIFY_PRESET["hip_circumference_mm"],
            neck_circumference_mm=TECH_VERIFY_PRESET["neck_circumference_mm"],
            weight_kg=TECH_VERIFY_PRESET["weight_kg"],
            measured_at=TECH_VERIFY_PRESET["measured_at"],
            measurement_error_mm=0.0,
            measurement_notes=TECH_VERIFY_PRESET["measurement_notes"],
        )
        mode = "tech_verify_only"
        input_sha256 = None
    else:
        targets, errs, _ = load_measurements(args.measurements)
        if targets is None:
            print(f"错误：人体尺寸文件校验未通过：{errs}", file=sys.stderr)
            return 2
        mode = "real_person_fit"
        input_sha256 = hashlib.sha256(args.measurements.read_bytes()).hexdigest()

    adapter = SmplxBodyAdapter(npz_path=args.smplx_npz)
    sil_priors = _extract_silhouette_aspect_priors(args.views_dir)

    fit_res = fit_body_to_measurements(
        adapter,
        targets,
        silhouette_priors=sil_priors,
        enable_local_refinement=not args.no_local_refine,
    )

    out_dir = args.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_glb = out_dir / "_raw_body-fit.glb"
    final_glb = out_dir / "body-fit.glb"

    mesh = trimesh.Trimesh(
        vertices=fit_res["vertices"],
        faces=fit_res["faces"],
        vertex_normals=fit_res["normals"],
        process=False,
    )
    mesh.visual.face_colors = [196, 174, 158, 255]
    mesh.export(str(raw_glb))
    strip_file(str(raw_glb), str(final_glb))
    raw_glb.unlink(missing_ok=True)

    # Independent reload from disk for zero-cheating coordinate & anatomical verification
    reloaded = trimesh.load_mesh(str(final_glb), process=False)
    if not isinstance(reloaded, trimesh.Trimesh):
        raise RuntimeError(f"导出 {final_glb} 不是有效单网格")
    if find_extensions(read_glb(str(final_glb))[2]):
        raise RuntimeError("导出 body-fit.glb 仍残留 Filament 禁用 KHR 扩展")

    coord_check = check_coordinate_system(reloaded)
    if not coord_check["ok"]:
        raise RuntimeError(f"坐标系校验未通过：{coord_check['errors']}")

    measured_final = measure_body_mesh(
        reloaded.vertices,
        reloaded.faces,
        plane_overrides=fit_res["plane_heights_m"],
    )
    measured_ratio_only = measure_body_mesh(reloaded.vertices, reloaded.faces)
    plane_delta_mm: dict[str, float | None] = {}
    for key in (
        "shoulder_width_mm",
        "chest_circumference_mm",
        "waist_circumference_mm",
        "hip_circumference_mm",
    ):
        v1 = measured_final.get(key)
        v2 = measured_ratio_only.get(key)
        plane_delta_mm[key] = round(abs(float(v1) - float(v2)), 2) if (v1 is not None and v2 is not None) else None
    cmp_final = compare_against_targets(measured_final, targets.to_dict())

    head_graft_report: dict[str, Any] | None = None
    if args.scanned_head_dir is not None:
        from build_fullbody_layered_avatar import build_front_back_uv_mesh  # noqa: E402
        from graft_v9_head_to_body import graft_v9_head_onto_smplx_body  # noqa: E402

        body_bridged_mesh, head_mesh, graft_meta = graft_v9_head_onto_smplx_body(
            scanned_head_dir=args.scanned_head_dir,
            body_verts=reloaded.vertices,
            body_faces=reloaded.faces,
            joints=fit_res["joints"],
            height_m=targets.height_mm / 1000.0,
            build_front_back_uv_mesh_fn=build_front_back_uv_mesh,
        )
        y_seam = float(graft_meta["y_head_bot_m"])
        bv = np.asarray(body_bridged_mesh.vertices, dtype=np.float64)
        bn = np.asarray(body_bridged_mesh.vertex_normals, dtype=np.float64)
        hv = np.asarray(head_mesh.vertices, dtype=np.float64)
        hn = np.asarray(head_mesh.vertex_normals, dtype=np.float64)
        b_ring = bv[np.abs(bv[:, 1] - y_seam) < 2e-3]
        bn_ring = bn[np.abs(bv[:, 1] - y_seam) < 2e-3]
        h_ring = hv[np.abs(hv[:, 1] - y_seam) < 2e-3]
        hn_ring = hn[np.abs(hv[:, 1] - y_seam) < 2e-3]
        seam_min_dot = None
        if len(b_ring) and len(h_ring):
            d2 = np.sum((h_ring[:, None, :] - b_ring[None, :, :]) ** 2, axis=2)
            nn_idx = np.argmin(d2, axis=1)
            dots = np.sum(hn_ring * bn_ring[nn_idx], axis=1)
            seam_min_dot = round(float(dots.min()), 4)

        raw_grafted = out_dir / "_raw_body-head-grafted.glb"
        final_grafted = out_dir / "body-head-grafted.glb"
        grafted_scene = trimesh.Scene([body_bridged_mesh, head_mesh])
        grafted_scene.export(str(raw_grafted))
        strip_file(str(raw_grafted), str(final_grafted))
        raw_grafted.unlink(missing_ok=True)
        graft_exts = find_extensions(read_glb(str(final_grafted))[2])
        if graft_exts:
            raise RuntimeError(f"导出 body-head-grafted.glb 仍残留 Filament 禁用 KHR 扩展：{graft_exts}")

        head_graft_report = {
            "scanned_head_dir": str(args.scanned_head_dir),
            "grafted_glb": str(final_grafted),
            "grafted_sha256": hashlib.sha256(final_grafted.read_bytes()).hexdigest(),
            "graft_meta": graft_meta,
            "neck_seam_normal_min_dot": seam_min_dot,
            "forbidden_extensions": graft_exts,
            "passed": bool(not graft_exts and (seam_min_dot is None or seam_min_dot >= 0.85)),
        }
        (out_dir / "head-graft-report.json").write_text(
            json.dumps(head_graft_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    meas_report = {
        "schema_version": 2,
        "mode": mode,
        "is_real_person_acceptance": mode == "real_person_fit",
        "real_person_modeling_complete": bool(
            mode == "real_person_fit" and head_graft_report is not None and head_graft_report.get("passed", False)
        ),
        "mesh_file": str(final_glb),
        "mesh_sha256": hashlib.sha256(final_glb.read_bytes()).hexdigest(),
        "coordinate_check": coord_check,
        "targets": targets.to_dict(),
        "measured": measured_final,
        "measured_ratio_only": measured_ratio_only,
        "plane_consistency_delta_mm": plane_delta_mm,
        "weight_target_out_of_scope": fit_res["weight_target_out_of_scope"],
        "head_graft_report": head_graft_report,
        "targets_comparison": cmp_final,
        "p0_1_passed": cmp_final["p0_1_passed"],
    }
    (out_dir / "body-measurement-report.json").write_text(
        json.dumps(meas_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    params_report = {
        "schema_version": 1,
        "mode": mode,
        "is_real_person_acceptance": mode == "real_person_fit",
        "adapter_name": fit_res["adapter_name"],
        "license_notice": fit_res["license_notice"],
        "measurements_input": str(args.measurements) if args.measurements else "TECH_VERIFY_PRESET",
        "measurements_sha256": input_sha256,
        "views_dir": str(args.views_dir) if args.views_dir else None,
        "silhouette_priors": sil_priors,
        "betas": fit_res["betas"],
        "global_scale": fit_res["global_scale"],
        "optimizer_nfev": fit_res["optimizer_nfev"],
        "optimizer_cost": fit_res["optimizer_cost"],
        "local_refinement_shifts_mm": fit_res["local_refinement_shifts_mm"],
    }
    (out_dir / "body-fit-params.json").write_text(
        json.dumps(params_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    _render_4views_sheet(reloaded, out_dir / "body-fit-4views.png", meas_report)
    print(
        f"[fit-body] mode={mode} P0-1={cmp_final['p0_1_passed']} "
        f"H={measured_final['height_mm']}mm Sh={measured_final['shoulder_width_mm']}mm "
        f"C={measured_final['chest_circumference_mm']}mm W={measured_final['waist_circumference_mm']}mm "
        f"Hip={measured_final['hip_circumference_mm']}mm -> {final_glb}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
