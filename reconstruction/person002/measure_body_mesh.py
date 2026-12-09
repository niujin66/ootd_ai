# -*- coding: utf-8 -*-
"""Anatomical cross-section body mesh measurement and P0-1 acceptance evaluation."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import sys
from typing import Any

import numpy as np
import trimesh

THIS_DIR = Path(__file__).resolve().parent
RECON_DIR = THIS_DIR.parent
if str(RECON_DIR) not in sys.path:
    sys.path.insert(0, str(RECON_DIR))

from person002.adapters import (  # noqa: E402
    J_L_ELBOW,
    J_L_HIP,
    J_L_SHOULDER,
    J_L_WRIST,
    J_NECK,
    J_PELVIS,
    J_R_ELBOW,
    J_R_HIP,
    J_R_SHOULDER,
    J_R_WRIST,
    J_SPINE1,
    J_SPINE2,
    J_SPINE3,
)
from person002.capture_schema import load_measurements  # noqa: E402

WEIGHT_ESTIMATION_SCOPE: dict[str, Any] = {
    "method": "closed_mesh_volume_x_constant_density",
    "assumed_density_kg_m3": 1015.0,
    "valid_bmi_range": [16.0, 35.0],
    "valid_height_m_range": [1.40, 2.05],
    "systematic_error_margin_kg": 5.0,
    "disclaimer": (
        "基于闭合网格体积与均质人体经验密度 1015 kg/m³ 的体积代理估算，未区分体脂/肌肉/骨骼成分差异，"
        "仅在身高 1.40-2.05m、估算 BMI 16.0-35.0 且网格闭合有效时处于校准适用范围，不可替代真实体重称量。"
    ),
}


def resolve_anatomical_planes(
    y_min: float,
    height_m: float,
    joints: np.ndarray | None = None,
    plane_overrides: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Single source of truth for anatomical horizontal slice heights across fitting and reload checks."""
    ratio_planes = {
        "shoulder_y_m": float(y_min + 0.810 * height_m),
        "neck_y_m": float(y_min + 0.819 * height_m),
        "chest_y_m": float(y_min + 0.710 * height_m),
        "waist_y_m": float(y_min + 0.620 * height_m),
        "hip_y_m": float(y_min + 0.515 * height_m),
    }

    if plane_overrides is not None:
        return {
            "shoulder_y_m": float(plane_overrides.get("shoulder_y_m", ratio_planes["shoulder_y_m"])),
            "neck_y_m": float(plane_overrides.get("neck_y_m", ratio_planes["neck_y_m"])),
            "chest_y_m": float(plane_overrides.get("chest_y_m", ratio_planes["chest_y_m"])),
            "waist_y_m": float(plane_overrides.get("waist_y_m", ratio_planes["waist_y_m"])),
            "hip_y_m": float(plane_overrides.get("hip_y_m", ratio_planes["hip_y_m"])),
            "plane_source": "explicit_overrides",
            "ratio_fallback_planes": ratio_planes,
        }

    if joints is not None and len(joints) >= 22:
        shoulder_mid_y = 0.5 * float(joints[J_L_SHOULDER, 1] + joints[J_R_SHOULDER, 1])
        neck_y = float(joints[J_NECK, 1])
        return {
            "shoulder_y_m": 0.55 * neck_y + 0.45 * shoulder_mid_y,
            "neck_y_m": neck_y,
            "chest_y_m": float(0.55 * joints[J_SPINE3, 1] + 0.45 * joints[J_SPINE2, 1]),
            "waist_y_m": float(joints[J_SPINE1, 1] + 0.015),
            "hip_y_m": float(0.5 * (joints[J_PELVIS, 1] + joints[J_L_HIP, 1]) - 0.020),
            "plane_source": "joints",
            "ratio_fallback_planes": ratio_planes,
        }

    return {
        **ratio_planes,
        "plane_source": "height_ratios",
        "ratio_fallback_planes": ratio_planes,
    }


def _shoelace_area_xz(pts: np.ndarray) -> float:
    x = pts[:, 0]
    z = pts[:, 2]
    return 0.5 * abs(float(np.dot(x, np.roll(z, -1)) - np.dot(z, np.roll(x, -1))))


def slice_horizontal_contours(
    verts: np.ndarray,
    faces: np.ndarray,
    y_plane: float,
    face_mask: np.ndarray | None = None,
    snap_decimals: int = 4,
) -> list[dict[str, Any]]:
    """Intersect mesh with horizontal plane Y=y_plane and trace ordered 2D contour loops."""
    f_cand = faces[face_mask] if face_mask is not None else faces
    if len(f_cand) == 0:
        return []

    y = verts[:, 1]
    yv = y[f_cand]
    # Perturb vertices that sit exactly on y_plane by a tiny epsilon to avoid degenerate zero-length edges.
    d = yv - float(y_plane)
    d = np.where(np.abs(d) < 1e-9, 1e-9, d)
    cross = (d.min(axis=1) < 0.0) & (d.max(axis=1) > 0.0)
    tris = f_cand[cross]
    dt = d[cross]
    if len(tris) == 0:
        return []

    segs: list[tuple[np.ndarray, np.ndarray]] = []
    for (ia, ib, ic), (da, db, dc) in zip(tris, dt):
        pts: list[np.ndarray] = []
        for i0, d0, i1, d1 in ((ia, da, ib, db), (ib, db, ic, dc), (ic, dc, ia, da)):
            if (d0 < 0.0 and d1 > 0.0) or (d0 > 0.0 and d1 < 0.0):
                t = d0 / (d0 - d1)
                p = verts[int(i0)] * (1.0 - t) + verts[int(i1)] * t
                p[1] = float(y_plane)
                pts.append(p)
        if len(pts) == 2:
            if float(np.linalg.norm(pts[1] - pts[0])) > 1e-8:
                segs.append((pts[0], pts[1]))

    if not segs:
        return []

    scale = 10 ** snap_decimals
    key_to_id: dict[tuple[int, int], int] = {}
    id_to_pts: list[list[np.ndarray]] = []
    adj: dict[int, list[int]] = defaultdict(list)

    def _node_id(p: np.ndarray) -> int:
        k = (int(round(float(p[0]) * scale)), int(round(float(p[2]) * scale)))
        nid = key_to_id.get(k)
        if nid is None:
            nid = len(id_to_pts)
            key_to_id[k] = nid
            id_to_pts.append([p])
        else:
            id_to_pts[nid].append(p)
        return nid

    edge_pairs: list[tuple[int, int]] = []
    for p0, p1 in segs:
        u = _node_id(p0)
        v = _node_id(p1)
        if u != v:
            adj[u].append(v)
            adj[v].append(u)
            edge_pairs.append((min(u, v), max(u, v)))

    if not edge_pairs:
        return []

    node_pos = np.array([np.mean(plist, axis=0) for plist in id_to_pts], dtype=np.float64)
    visited_edges: set[tuple[int, int]] = set()
    contours: list[dict[str, Any]] = []

    for start_u, start_v in edge_pairs:
        ek = (start_u, start_v)
        if ek in visited_edges:
            continue
        visited_edges.add(ek)
        chain = [start_u, start_v]
        cur = start_v
        while True:
            nxt = None
            for cand in adj[cur]:
                cek = (min(cur, cand), max(cur, cand))
                if cek not in visited_edges:
                    nxt = cand
                    visited_edges.add(cek)
                    break
            if nxt is None:
                break
            chain.append(nxt)
            cur = nxt
            if cur == start_u:
                break

        closed = len(chain) >= 4 and chain[-1] == chain[0]
        pts_arr = node_pos[chain[:-1] if closed else chain]
        if len(pts_arr) < 3:
            continue
        diffs = np.diff(np.vstack([pts_arr, pts_arr[0]]) if closed else pts_arr, axis=0)
        perim = float(np.linalg.norm(diffs, axis=1).sum())
        if perim < 0.02:
            continue
        x_min, z_min = float(pts_arr[:, 0].min()), float(pts_arr[:, 2].min())
        x_max, z_max = float(pts_arr[:, 0].max()), float(pts_arr[:, 2].max())
        contours.append(
            {
                "y_m": float(y_plane),
                "closed": bool(closed),
                "num_points": int(len(pts_arr)),
                "perimeter_m": perim,
                "area_m2": _shoelace_area_xz(pts_arr),
                "x_min_m": x_min,
                "x_max_m": x_max,
                "z_min_m": z_min,
                "z_max_m": z_max,
                "x_span_m": x_max - x_min,
                "z_span_m": z_max - z_min,
                "center_x_m": float(pts_arr[:, 0].mean()),
                "center_z_m": float(pts_arr[:, 2].mean()),
            }
        )

    contours.sort(key=lambda c: c["perimeter_m"], reverse=True)
    return contours


def _pick_central_torso_contour(contours: list[dict[str, Any]], max_center_x_m: float = 0.08) -> dict[str, Any] | None:
    """Pick the primary torso/pelvis/neck loop straddling X=0 (naturally excludes separated arms)."""
    if not contours:
        return None
    central = [
        c
        for c in contours
        if c["x_min_m"] < 0.02 and c["x_max_m"] > -0.02 and abs(c["center_x_m"]) <= max_center_x_m
    ]
    if central:
        return max(central, key=lambda c: c["perimeter_m"])
    return contours[0]


def _closed_mesh_volume_m3(verts: np.ndarray, faces: np.ndarray) -> float:
    v0 = verts[faces[:, 0]]
    v1 = verts[faces[:, 1]]
    v2 = verts[faces[:, 2]]
    return abs(float(np.sum(np.einsum("ij,ij->i", v0, np.cross(v1, v2))) / 6.0))


def measure_body_mesh(
    verts: np.ndarray,
    faces: np.ndarray,
    joints: np.ndarray | None = None,
    weights: np.ndarray | None = None,
    plane_overrides: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Measure height, shoulder width, chest/waist/hip/neck/thigh circumferences, arm length, and inseam (mm)."""
    v = np.asarray(verts, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64)
    if len(v) == 0 or len(f) == 0 or not np.isfinite(v).all():
        raise ValueError("输入网格为空或包含非有限坐标")

    y_min = float(v[:, 1].min())
    y_max = float(v[:, 1].max())
    height_m = y_max - y_min
    if height_m <= 0.1:
        raise ValueError(f"网格高度异常：{height_m:.4f} m")

    torso_face_mask: np.ndarray | None = None
    upper_arm_excluded_mask: np.ndarray | None = None
    if weights is not None and len(weights) == len(v) and weights.shape[1] >= 22:
        w = np.asarray(weights, dtype=np.float64)
        arm_all_w = w[:, [J_L_SHOULDER, J_R_SHOULDER, J_L_ELBOW, J_R_ELBOW, J_L_WRIST, J_R_WRIST]].sum(axis=1)
        if w.shape[1] > 25:
            arm_all_w = arm_all_w + w[:, 25:].sum(axis=1)
        torso_v = arm_all_w < 0.25
        torso_face_mask = torso_v[f[:, 0]] & torso_v[f[:, 1]] & torso_v[f[:, 2]]

        distal_arm_w = w[:, [J_L_ELBOW, J_R_ELBOW, J_L_WRIST, J_R_WRIST]].sum(axis=1)
        if w.shape[1] > 25:
            distal_arm_w = distal_arm_w + w[:, 25:].sum(axis=1)
        no_distal_v = distal_arm_w < 0.08
        upper_arm_excluded_mask = no_distal_v[f[:, 0]] & no_distal_v[f[:, 1]] & no_distal_v[f[:, 2]]

    # 1. Anatomical reference planes (unified via resolve_anatomical_planes)
    planes = resolve_anatomical_planes(
        y_min=y_min,
        height_m=height_m,
        joints=joints,
        plane_overrides=plane_overrides,
    )
    shoulder_y = float(planes["shoulder_y_m"])
    neck_y = float(planes["neck_y_m"])
    chest_y = float(planes["chest_y_m"])
    waist_center_y = float(planes["waist_y_m"])
    hip_center_y = float(planes["hip_y_m"])
    if joints is not None and len(joints) >= 22:
        arm_len_m = 0.5 * (
            float(np.linalg.norm(joints[J_L_ELBOW] - joints[J_L_SHOULDER]) + np.linalg.norm(joints[J_L_WRIST] - joints[J_L_ELBOW]))
            + float(np.linalg.norm(joints[J_R_ELBOW] - joints[J_R_SHOULDER]) + np.linalg.norm(joints[J_R_WRIST] - joints[J_R_ELBOW]))
        )
    else:
        arm_len_m = None

    # 2. Shoulder width (biacromial / upper-deltoid cross-section just above shoulder joint)
    shoulder_spans: list[float] = []
    for dy in (-0.004, 0.0, 0.004):
        sh_contours = slice_horizontal_contours(v, f, shoulder_y + dy, face_mask=upper_arm_excluded_mask)
        sh_loop = _pick_central_torso_contour(sh_contours, max_center_x_m=0.10)
        if sh_loop is not None:
            shoulder_spans.append(float(sh_loop["x_span_m"]))
    shoulder_width_m = float(np.median(shoulder_spans)) if shoulder_spans else float("nan")

    # 3. Chest circumference
    chest_contours = slice_horizontal_contours(v, f, chest_y, face_mask=torso_face_mask)
    chest_loop = _pick_central_torso_contour(chest_contours)
    chest_circ_m = float(chest_loop["perimeter_m"]) if chest_loop is not None else float("nan")

    # 4. Waist circumference (minimum torso perimeter across waist band)
    waist_candidates: list[tuple[float, float]] = []
    for y_w in np.linspace(waist_center_y - 0.032, waist_center_y + 0.032, 9):
        wc = _pick_central_torso_contour(slice_horizontal_contours(v, f, float(y_w), face_mask=torso_face_mask))
        if wc is not None and wc["closed"]:
            waist_candidates.append((float(wc["perimeter_m"]), float(y_w)))
    if waist_candidates:
        waist_circ_m, waist_y_best = min(waist_candidates, key=lambda x: x[0])
    else:
        waist_circ_m, waist_y_best = float("nan"), waist_center_y

    # 5. Inseam / crotch bifurcation scan (first plane moving downward where pelvis splits into 2 leg loops)
    crotch_y = None
    scan_hi = y_min + 0.52 * height_m
    scan_lo = y_min + 0.34 * height_m
    for y_s in np.arange(scan_hi, scan_lo, -0.004):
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

    # 6. Hip circumference (maximum single pelvic contour strictly above crotch bifurcation)
    hip_lo = max(hip_center_y - 0.045, (crotch_y + 0.015) if crotch_y is not None else (y_min + 0.45 * height_m))
    hip_hi = max(hip_lo + 0.02, hip_center_y + 0.045)
    hip_candidates: list[tuple[float, float]] = []
    for y_h in np.linspace(hip_lo, hip_hi, 9):
        hc = _pick_central_torso_contour(slice_horizontal_contours(v, f, float(y_h), face_mask=torso_face_mask))
        if hc is not None and hc["closed"]:
            hip_candidates.append((float(hc["perimeter_m"]), float(y_h)))
    if hip_candidates:
        hip_circ_m, hip_y_best = max(hip_candidates, key=lambda x: x[0])
    else:
        hip_circ_m, hip_y_best = float("nan"), hip_center_y

    # 7. Neck circumference (minimum neck loop above J_NECK)
    neck_candidates: list[tuple[float, float]] = []
    for y_n in np.linspace(neck_y + 0.020, neck_y + 0.070, 7):
        nc = _pick_central_torso_contour(slice_horizontal_contours(v, f, float(y_n)), max_center_x_m=0.05)
        if nc is not None and nc["closed"] and nc["perimeter_m"] < 0.55:
            neck_candidates.append((float(nc["perimeter_m"]), float(y_n)))
    neck_circ_m = min(neck_candidates, key=lambda x: x[0])[0] if neck_candidates else None

    # 8. Thigh circumference (5 cm below crotch bifurcation, average of left & right legs)
    thigh_circ_m = None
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

    vol_m3 = _closed_mesh_volume_m3(v, f)
    weight_est_kg = vol_m3 * float(WEIGHT_ESTIMATION_SCOPE["assumed_density_kg_m3"])
    bmi_est = weight_est_kg / max(height_m * height_m, 1e-6)
    lo_bmi, hi_bmi = WEIGHT_ESTIMATION_SCOPE["valid_bmi_range"]
    lo_h, hi_h = WEIGHT_ESTIMATION_SCOPE["valid_height_m_range"]
    weight_in_scope = bool(
        vol_m3 > 0.015
        and lo_h <= height_m <= hi_h
        and lo_bmi <= bmi_est <= hi_bmi
    )

    inseam_mm = round((crotch_y - y_min) * 1000.0, 2) if crotch_y is not None else None
    thigh_mm = round(thigh_circ_m * 1000.0, 2) if thigh_circ_m is not None else None
    arm_mm = round(arm_len_m * 1000.0, 2) if arm_len_m is not None else None
    shoulder_mm = round(shoulder_width_m * 1000.0, 2) if math.isfinite(shoulder_width_m) else None
    chest_mm = round(chest_circ_m * 1000.0, 2) if math.isfinite(chest_circ_m) else None
    waist_mm = round(waist_circ_m * 1000.0, 2) if math.isfinite(waist_circ_m) else None
    hip_mm = round(hip_circ_m * 1000.0, 2) if math.isfinite(hip_circ_m) else None
    height_mm = round(height_m * 1000.0, 2)

    proportions = {
        "shoulder_to_height_ratio": round(shoulder_mm / height_mm, 4) if shoulder_mm is not None else None,
        "waist_to_hip_ratio": round(waist_mm / hip_mm, 4) if (waist_mm is not None and hip_mm) else None,
        "inseam_to_height_ratio": round(inseam_mm / height_mm, 4) if inseam_mm is not None else None,
        "thigh_to_hip_ratio": round(thigh_mm / hip_mm, 4) if (thigh_mm is not None and hip_mm) else None,
        "arm_to_height_ratio": round(arm_mm / height_mm, 4) if arm_mm is not None else None,
    }

    return {
        "height_mm": height_mm,
        "shoulder_width_mm": shoulder_mm,
        "chest_circumference_mm": chest_mm,
        "waist_circumference_mm": waist_mm,
        "hip_circumference_mm": hip_mm,
        "neck_circumference_mm": round(neck_circ_m * 1000.0, 2) if neck_circ_m is not None else None,
        "arm_length_mm": arm_mm,
        "inseam_mm": inseam_mm,
        "thigh_circumference_mm": thigh_mm,
        "estimated_volume_l": round(vol_m3 * 1000.0, 2),
        "estimated_weight_kg": round(weight_est_kg, 2),
        "plane_source": planes["plane_source"],
        "weight_estimation": {
            **WEIGHT_ESTIMATION_SCOPE,
            "estimated_weight_kg": round(weight_est_kg, 2),
            "bmi_estimate": round(bmi_est, 2),
            "mesh_volume_positive": bool(vol_m3 > 0.015),
            "in_calibration_scope": weight_in_scope,
        },
        "body_proportions": proportions,
        "section_heights_m": {
            "shoulder_y_m": round(shoulder_y, 4),
            "neck_y_m": round(neck_y, 4),
            "chest_y_m": round(chest_y, 4),
            "waist_y_m": round(waist_y_best, 4),
            "hip_y_m": round(hip_y_best, 4),
            "crotch_y_m": round(crotch_y, 4) if crotch_y is not None else None,
            "thigh_y_m": round(crotch_y - 0.050, 4) if crotch_y is not None else None,
        },
    }


def compare_against_targets(measured: dict[str, Any], targets: dict[str, Any]) -> dict[str, Any]:
    """Compare measured mesh metrics against P0-1 acceptance thresholds."""
    specs = (
        ("height_mm", "fixed", 10.0),
        ("shoulder_width_mm", "fixed", 15.0),
        ("chest_circumference_mm", "circ", 20.0),
        ("waist_circumference_mm", "circ", 20.0),
        ("hip_circumference_mm", "circ", 20.0),
    )

    items: dict[str, Any] = {}
    all_passed = True
    for key, mode, base_tol in specs:
        target_val = targets.get(key)
        meas_val = measured.get(key)
        if target_val is None or meas_val is None:
            items[key] = {
                "target_mm": target_val,
                "measured_mm": meas_val,
                "passed": False,
                "reason": "缺少目标值或网格测量失败",
            }
            all_passed = False
            continue
        t_f = float(target_val)
        m_f = float(meas_val)
        tol = base_tol if mode == "fixed" else max(base_tol, 0.03 * t_f)
        err = m_f - t_f
        abs_err = abs(err)
        pct = (abs_err / t_f) * 100.0 if t_f > 0 else 0.0
        passed = abs_err <= tol
        if not passed:
            all_passed = False
        items[key] = {
            "target_mm": round(t_f, 2),
            "measured_mm": round(m_f, 2),
            "error_mm": round(err, 2),
            "abs_error_mm": round(abs_err, 2),
            "error_pct": round(pct, 2),
            "tolerance_mm": round(tol, 2),
            "passed": bool(passed),
        }

    return {"p0_1_passed": bool(all_passed), "checks": items}


def _load_single_mesh_for_measure(mesh_path: Path) -> trimesh.Trimesh:
    loaded = trimesh.load(str(mesh_path), process=False)
    if isinstance(loaded, trimesh.Scene):
        geoms = [g for g in loaded.geometry.values() if isinstance(g, trimesh.Trimesh)]
        if not geoms:
            raise ValueError(f"{mesh_path} 中无有效三角网格")
        loaded = geoms[0] if len(geoms) == 1 else trimesh.util.concatenate(geoms)
    if not isinstance(loaded, trimesh.Trimesh):
        raise ValueError(f"{mesh_path} 不是有效网格")
    return loaded


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="从三维人体网格自动测量解剖尺寸并输出 P0-1 报告")
    parser.add_argument("--mesh", required=True, type=Path, help="输入人体 GLB/OBJ/PLY 网格")
    parser.add_argument("--measurements", type=Path, default=None, help="可选真实体测 measurements.json")
    parser.add_argument("--output", required=True, type=Path, help="输出 body-measurement-report.json 路径")
    args = parser.parse_args(argv)

    if not args.mesh.is_file():
        print(f"错误：网格文件不存在：{args.mesh}", file=sys.stderr)
        return 2

    mesh = _load_single_mesh_for_measure(args.mesh)
    measured = measure_body_mesh(mesh.vertices, mesh.faces)

    comparison = None
    meas_errors: list[str] = []
    if args.measurements is not None:
        m_obj, meas_errors, _ = load_measurements(args.measurements)
        if m_obj is not None:
            comparison = compare_against_targets(measured, m_obj.to_dict())

    report = {
        "schema_version": 1,
        "mesh_path": str(args.mesh),
        "measurement_mode": "mesh_only_anatomical_sections",
        "measured": measured,
        "targets_comparison": comparison,
        "measurements_errors": meas_errors,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"[measure-body] H={measured['height_mm']}mm shoulder={measured['shoulder_width_mm']}mm "
        f"chest={measured['chest_circumference_mm']}mm waist={measured['waist_circumference_mm']}mm "
        f"hip={measured['hip_circumference_mm']}mm -> {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
