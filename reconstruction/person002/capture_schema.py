# -*- coding: utf-8 -*-
"""Capture directory schema, body measurement validation, and coordinate checks for person-002."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import trimesh

BODY_REQUIRED_VIEWS: tuple[str, ...] = (
    "front",
    "left_45",
    "left",
    "back",
    "right",
    "right_45",
)
FACE_REQUIRED_VIEWS: tuple[str, ...] = (
    "front",
    "left_45",
    "right_45",
    "left_profile",
    "right_profile",
)
BODY_VIDEO_NAME = "orbit.mp4"
FACE_VIDEO_NAME = "orbit.mp4"

PRIMARY_MEASUREMENT_KEYS: tuple[str, ...] = (
    "height_mm",
    "shoulder_width_mm",
    "chest_circumference_mm",
    "waist_circumference_mm",
    "hip_circumference_mm",
)
OPTIONAL_MEASUREMENT_KEYS: tuple[str, ...] = (
    "neck_circumference_mm",
    "arm_length_mm",
    "inseam_mm",
    "thigh_circumference_mm",
    "weight_kg",
)

# Conservative physiological bounds used only to reject unit mistakes (e.g., cm entered as mm) or negative values.
MEASUREMENT_BOUNDS: dict[str, tuple[float, float]] = {
    "height_mm": (1200.0, 2300.0),
    "shoulder_width_mm": (250.0, 650.0),
    "chest_circumference_mm": (450.0, 1600.0),
    "waist_circumference_mm": (400.0, 1600.0),
    "hip_circumference_mm": (500.0, 1700.0),
    "neck_circumference_mm": (220.0, 600.0),
    "arm_length_mm": (350.0, 950.0),
    "inseam_mm": (450.0, 1150.0),
    "thigh_circumference_mm": (280.0, 950.0),
    "weight_kg": (30.0, 180.0),
}

IMAGE_EXTS: tuple[str, ...] = (".jpg", ".jpeg", ".png", ".webp")


@dataclass
class BodyMeasurements:
    """Standardized body measurements in millimeters (and weight in kg)."""

    height_mm: float
    shoulder_width_mm: float
    chest_circumference_mm: float
    waist_circumference_mm: float
    hip_circumference_mm: float
    neck_circumference_mm: float | None = None
    arm_length_mm: float | None = None
    inseam_mm: float | None = None
    thigh_circumference_mm: float | None = None
    weight_kg: float | None = None
    measured_at: str = ""
    measurement_error_mm: float | None = None
    measurement_notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _check_positive_finite(key: str, raw_val: Any) -> tuple[float | None, str | None]:
    if raw_val is None:
        return None, None
    if isinstance(raw_val, bool) or not isinstance(raw_val, (int, float)):
        return None, f"{key} 必须为数字，实际类型 {type(raw_val).__name__}"
    val = float(raw_val)
    if not math.isfinite(val) or val <= 0.0:
        return None, f"{key} 必须为正有限数，实际 {raw_val!r}"
    lo, hi = MEASUREMENT_BOUNDS[key]
    if not (lo <= val <= hi):
        return None, f"{key}={val} 超出合理生理/毫米单位范围 [{lo}, {hi}]（请确认是否误填为厘米）"
    return val, None


def load_measurements(path: Path) -> tuple[BodyMeasurements | None, list[str], list[str]]:
    """Load and validate measurements.json -> (BodyMeasurements|None, errors, warnings)."""
    errors: list[str] = []
    warnings: list[str] = []

    if not path.is_file():
        return None, [f"缺少人体尺寸文件：{path}"], warnings

    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, [f"人体尺寸 JSON 解析失败：{exc}"], warnings

    if not isinstance(payload, dict):
        return None, ["measurements.json 顶层必须是 JSON 对象"], warnings

    unit = payload.get("unit", "mm")
    if unit != "mm":
        errors.append(f"unit 必须为 'mm'，实际 {unit!r}")

    parsed: dict[str, float | None] = {}
    for key in PRIMARY_MEASUREMENT_KEYS:
        raw = payload.get(key)
        if raw is None:
            errors.append(f"缺少或未填写必需测量项 {key}（为 null）")
            parsed[key] = None
            continue
        val, err = _check_positive_finite(key, raw)
        if err:
            errors.append(err)
        parsed[key] = val

    for key in OPTIONAL_MEASUREMENT_KEYS:
        raw = payload.get(key)
        if raw is None:
            parsed[key] = None
            warnings.append(f"可选测量项 {key} 未填写（建议补充以提高拟合约束）")
            continue
        val, err = _check_positive_finite(key, raw)
        if err:
            errors.append(err)
        parsed[key] = val

    # Cross-field anatomical sanity checks
    chest = parsed.get("chest_circumference_mm")
    waist = parsed.get("waist_circumference_mm")
    hip = parsed.get("hip_circumference_mm")
    height = parsed.get("height_mm")
    inseam = parsed.get("inseam_mm")
    if height is not None and inseam is not None and inseam >= height * 0.65:
        errors.append(f"inseam_mm ({inseam}) 相对 height_mm ({height}) 过大")
    if chest is not None and waist is not None and waist > chest * 1.45:
        warnings.append(f"waist_circumference_mm ({waist}) 显著大于 chest_circumference_mm ({chest})，请复核")
    if hip is not None and waist is not None and waist > hip * 1.35:
        warnings.append(f"waist_circumference_mm ({waist}) 显著大于 hip_circumference_mm ({hip})，请复核")

    measured_at = str(payload.get("measured_at") or "").strip()
    if not measured_at:
        warnings.append("未记录测量时间 measured_at")
    repeat_meas = payload.get("repeat_measurements")
    if not isinstance(repeat_meas, dict) or not repeat_meas:
        warnings.append("未记录关键围度的重复测量数据 repeat_measurements")

    meas_err = payload.get("measurement_error_mm")
    meas_err_f: float | None = None
    if meas_err is not None:
        if isinstance(meas_err, bool) or not isinstance(meas_err, (int, float)) or not math.isfinite(float(meas_err)) or float(meas_err) < 0:
            errors.append(f"measurement_error_mm 必须为非负数字，实际 {meas_err!r}")
        else:
            meas_err_f = float(meas_err)

    if errors:
        return None, errors, warnings

    return (
        BodyMeasurements(
            height_mm=float(parsed["height_mm"]),  # type: ignore[arg-type]
            shoulder_width_mm=float(parsed["shoulder_width_mm"]),  # type: ignore[arg-type]
            chest_circumference_mm=float(parsed["chest_circumference_mm"]),  # type: ignore[arg-type]
            waist_circumference_mm=float(parsed["waist_circumference_mm"]),  # type: ignore[arg-type]
            hip_circumference_mm=float(parsed["hip_circumference_mm"]),  # type: ignore[arg-type]
            neck_circumference_mm=parsed["neck_circumference_mm"],
            arm_length_mm=parsed["arm_length_mm"],
            inseam_mm=parsed["inseam_mm"],
            thigh_circumference_mm=parsed["thigh_circumference_mm"],
            weight_kg=parsed["weight_kg"],
            measured_at=measured_at,
            measurement_error_mm=meas_err_f,
            measurement_notes=str(payload.get("measurement_notes") or ""),
        ),
        errors,
        warnings,
    )


def _find_image_with_stem(directory: Path, stem: str) -> Path | None:
    if not directory.is_dir():
        return None
    for ext in IMAGE_EXTS:
        cand = directory / f"{stem}{ext}"
        if cand.is_file():
            return cand
    return None


def discover_capture_layout(capture_dir: Path, layout: str = "auto") -> dict[str, Any]:
    """Discover capture images, videos, and measurements under standard or capture-me layout."""
    if layout not in ("auto", "standard", "capture-me"):
        raise ValueError(f"Unsupported layout: {layout!r}")

    has_standard = (capture_dir / "body").is_dir() or (capture_dir / "face").is_dir()
    has_capture_me = (capture_dir / "fullbody").is_dir() or (capture_dir / "head").is_dir()

    if layout == "auto":
        if has_standard:
            resolved_layout = "standard"
        elif has_capture_me:
            resolved_layout = "capture-me"
        else:
            resolved_layout = "standard"
    else:
        resolved_layout = layout

    body_views: dict[str, Path] = {}
    face_views: dict[str, Path] = {}
    extra_views: dict[str, Path] = {}
    videos: dict[str, Path] = {}

    if resolved_layout == "standard":
        body_dir = capture_dir / "body"
        face_dir = capture_dir / "face"
        for view in BODY_REQUIRED_VIEWS:
            found = _find_image_with_stem(body_dir, view)
            if found is not None:
                body_views[view] = found
        for view in FACE_REQUIRED_VIEWS:
            found = _find_image_with_stem(face_dir, view)
            if found is not None:
                face_views[view] = found
        if (body_dir / BODY_VIDEO_NAME).is_file():
            videos["body_orbit"] = body_dir / BODY_VIDEO_NAME
        if (face_dir / FACE_VIDEO_NAME).is_file():
            videos["face_orbit"] = face_dir / FACE_VIDEO_NAME
        measurements_path = body_dir / "measurements.json"
    else:
        fb_dir = capture_dir / "fullbody" / "frames"
        if not fb_dir.is_dir():
            fb_dir = capture_dir / "fullbody"
        hd_dir = capture_dir / "head" / "frames"
        if not hd_dir.is_dir():
            hd_dir = capture_dir / "head"

        for view in BODY_REQUIRED_VIEWS:
            found = _find_image_with_stem(fb_dir, view)
            if found is not None:
                body_views[view] = found

        # capture-me uses left45/right45/crown naming
        cm_face_map = {
            "front": ("front", "frontf"),
            "left_45": ("left_45", "left45"),
            "right_45": ("right_45", "right45"),
            "left_profile": ("left_profile",),
            "right_profile": ("right_profile",),
        }
        for canonical, aliases in cm_face_map.items():
            for alias in aliases:
                found = _find_image_with_stem(hd_dir, alias)
                if found is not None:
                    face_views[canonical] = found
                    break
        crown = _find_image_with_stem(hd_dir, "crown")
        if crown is not None:
            extra_views["face_crown"] = crown
        for mp4 in sorted(capture_dir.glob("*.mp4")):
            videos[mp4.stem] = mp4
        measurements_path = capture_dir / "measurements.json"

    missing_body = [v for v in BODY_REQUIRED_VIEWS if v not in body_views]
    missing_face = [v for v in FACE_REQUIRED_VIEWS if v not in face_views]

    return {
        "layout": resolved_layout,
        "measurements_path": measurements_path,
        "body_views": body_views,
        "face_views": face_views,
        "extra_views": extra_views,
        "videos": videos,
        "missing_body_views": missing_body,
        "missing_face_views": missing_face,
    }


def check_coordinate_system(
    mesh: trimesh.Trimesh,
    max_origin_err_m: float = 0.005,
    min_height_m: float = 0.5,
    max_height_m: float = 2.5,
) -> dict[str, Any]:
    """Validate project coordinate conventions (metric, Y-up, foot-center at (0, 0), Y_min == 0)."""
    errors: list[str] = []
    verts = np.asarray(mesh.vertices, dtype=np.float64)
    faces = np.asarray(mesh.faces, dtype=np.int64)

    if len(verts) == 0:
        return {"ok": False, "errors": ["网格无顶点"], "metrics": {}}
    if len(faces) == 0:
        return {"ok": False, "errors": ["网格无三角面"], "metrics": {}}
    if not np.isfinite(verts).all():
        return {"ok": False, "errors": ["网格顶点包含 NaN 或 Inf"], "metrics": {}}

    vmin = verts.min(axis=0)
    vmax = verts.max(axis=0)
    height_m = float(vmax[1] - vmin[1])
    y_min = float(vmin[1])

    if not (min_height_m <= height_m <= max_height_m):
        errors.append(f"人物高度 {height_m:.4f} m 超出合理米制范围 [{min_height_m}, {max_height_m}]")
    if abs(y_min) > max_origin_err_m:
        errors.append(f"脚底 Y 最小值 {y_min:.5f} m 未归零（容差 {max_origin_err_m} m）")

    foot_band = verts[verts[:, 1] <= y_min + 0.03]
    if len(foot_band) == 0:
        foot_cx, foot_cz = float(verts[:, 0].mean()), float(verts[:, 2].mean())
    else:
        foot_cx = float(foot_band[:, 0].mean())
        foot_cz = float(foot_band[:, 2].mean())

    if abs(foot_cx) > max_origin_err_m or abs(foot_cz) > max_origin_err_m:
        errors.append(
            f"脚底中心 XZ=({foot_cx:.5f}, {foot_cz:.5f}) m 未对齐原点 (0, 0)（容差 {max_origin_err_m} m）"
        )

    # Sanity check front +Z vs width X orientation: standing human X span > Z torso depth
    x_span = float(vmax[0] - vmin[0])
    z_span = float(vmax[2] - vmin[2])
    if z_span > x_span * 1.35:
        errors.append(f"Z 跨度 ({z_span:.3f} m) 显著大于 X 跨度 ({x_span:.3f} m)，疑似未正面朝向 +Z")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "metrics": {
            "vertices": int(len(verts)),
            "triangles": int(len(faces)),
            "height_m": round(height_m, 6),
            "y_min_m": round(y_min, 6),
            "foot_center_xz_m": [round(foot_cx, 6), round(foot_cz, 6)],
            "x_span_m": round(x_span, 6),
            "z_span_m": round(z_span, 6),
        },
    }
