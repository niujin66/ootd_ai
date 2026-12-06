# -*- coding: utf-8 -*-
"""Capture quality analyzer for person-002 (body + face photos/videos + measurements)."""

from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageOps

THIS_DIR = Path(__file__).resolve().parent
RECON_DIR = THIS_DIR.parent
REPO_ROOT = RECON_DIR.parent
if str(RECON_DIR) not in sys.path:
    sys.path.insert(0, str(RECON_DIR))

from person002.capture_schema import (  # noqa: E402
    BODY_REQUIRED_VIEWS,
    FACE_REQUIRED_VIEWS,
    discover_capture_layout,
    load_measurements,
)

# Minimum recommended quality thresholds
MIN_BODY_LONG_SIDE_PX = 1080
MIN_FACE_LONG_SIDE_PX = 1024
MIN_LAPLACIAN_SHARPNESS = 35.0
MIN_FRAME_MARGIN_RATIO = 0.015


def _load_rgb_pil(path: Path) -> np.ndarray:
    """Read image with EXIF orientation applied; safe on Unicode/CJK Windows paths."""
    with Image.open(path) as raw:
        oriented = ImageOps.exif_transpose(raw).convert("RGB")
        return np.asarray(oriented, dtype=np.uint8)


def _find_haar_xml(filename: str) -> Path | None:
    candidates: list[Path] = []
    if hasattr(cv2, "data") and getattr(cv2.data, "haarcascades", None):
        candidates.append(Path(cv2.data.haarcascades) / filename)
    candidates.extend(
        [
            Path(cv2.__file__).resolve().parent / "data" / filename,
            REPO_ROOT.parent / "3d模型测试" / ".venv" / "Lib" / "site-packages" / "cv2" / "data" / filename,
            Path(sys.prefix) / "Lib" / "site-packages" / "cv2" / "data" / filename,
        ]
    )
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def _load_haar_classifier(filename: str) -> cv2.CascadeClassifier | None:
    if not hasattr(cv2, "CascadeClassifier"):
        return None
    xml_path = _find_haar_xml(filename)
    if xml_path is None:
        return None
    xml_text = xml_path.read_text(encoding="utf-8")
    fs = cv2.FileStorage(xml_text, cv2.FILE_STORAGE_READ | cv2.FILE_STORAGE_MEMORY)
    clf = cv2.CascadeClassifier()
    if not clf.read(fs.getFirstTopLevelNode()):
        return None
    return clf


def _normalized_sharpness(gray: np.ndarray, target_long_side: int = 1024) -> float:
    h, w = gray.shape[:2]
    long_side = max(h, w)
    if long_side > target_long_side:
        scale = target_long_side / float(long_side)
        resized = cv2.resize(
            gray,
            (max(32, int(round(w * scale))), max(32, int(round(h * scale)))),
            interpolation=cv2.INTER_AREA,
        )
    else:
        resized = gray
    return float(cv2.Laplacian(resized, cv2.CV_32F).var())


def _evaluate_exposure(gray: np.ndarray) -> dict[str, Any]:
    mean_luma = float(gray.mean())
    std_luma = float(gray.std())
    dark_ratio = float((gray < 15).mean())
    bright_ratio = float((gray > 245).mean())

    # Check center vs border contrast for strong backlight detection
    h, w = gray.shape
    center = gray[int(h * 0.20) : int(h * 0.80), int(w * 0.25) : int(w * 0.75)]
    border = np.concatenate(
        [
            gray[: max(4, int(h * 0.08)), :].ravel(),
            gray[-max(4, int(h * 0.08)) :, :].ravel(),
            gray[:, : max(4, int(w * 0.08))].ravel(),
            gray[:, -max(4, int(w * 0.08)) :].ravel(),
        ]
    )
    center_mean = float(center.mean()) if center.size else mean_luma
    border_mean = float(border.mean()) if border.size else mean_luma

    status = "ok"
    if mean_luma < 58.0 or dark_ratio > 0.35:
        status = "underexposed"
    elif mean_luma > 215.0 or bright_ratio > 0.30:
        status = "overexposed"
    elif (border_mean - center_mean > 68.0 and center_mean < 95.0) or (bright_ratio > 0.14 and dark_ratio > 0.14):
        status = "high_contrast_backlight"

    return {
        "mean_luma": round(mean_luma, 2),
        "std_luma": round(std_luma, 2),
        "dark_clip_ratio": round(dark_ratio, 4),
        "bright_clip_ratio": round(bright_ratio, 4),
        "border_center_luma_gap": round(border_mean - center_mean, 2),
        "exposure_status": status,
    }


def _estimate_foreground_bbox(rgb: np.ndarray) -> dict[str, Any]:
    """Estimate foreground subject completeness by border-background distance on downscaled image."""
    h, w = rgb.shape[:2]
    scale = min(1.0, 480.0 / float(max(h, w)))
    ws = max(32, int(round(w * scale)))
    hs = max(32, int(round(h * scale)))
    small = cv2.resize(rgb, (ws, hs), interpolation=cv2.INTER_AREA).astype(np.float32)

    bh = max(3, int(hs * 0.04))
    bw = max(3, int(ws * 0.04))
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
    diff = np.linalg.norm(small - bg_med[None, None, :], axis=2)
    fg = (diff > thr).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, kernel)

    num_cc, labels, stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    if num_cc <= 1:
        return {
            "fg_detected": False,
            "body_complete_in_frame": False,
            "top_margin_ratio": 0.0,
            "bottom_margin_ratio": 0.0,
            "fg_height_ratio": 0.0,
        }

    areas = stats[1:, cv2.CC_STAT_AREA]
    largest_id = 1 + int(np.argmax(areas))
    max_area = int(areas[largest_id - 1])
    if max_area < 0.015 * hs * ws:
        return {
            "fg_detected": False,
            "body_complete_in_frame": False,
            "top_margin_ratio": 0.0,
            "bottom_margin_ratio": 0.0,
            "fg_height_ratio": 0.0,
        }

    x0 = int(stats[largest_id, cv2.CC_STAT_LEFT])
    y0 = int(stats[largest_id, cv2.CC_STAT_TOP])
    bw_cc = int(stats[largest_id, cv2.CC_STAT_WIDTH])
    bh_cc = int(stats[largest_id, cv2.CC_STAT_HEIGHT])
    y1 = y0 + bh_cc - 1
    x1 = x0 + bw_cc - 1

    top_margin = y0 / float(hs)
    bottom_margin = (hs - 1 - y1) / float(hs)
    left_margin = x0 / float(ws)
    right_margin = (ws - 1 - x1) / float(ws)
    fg_h_ratio = bh_cc / float(hs)
    complete = (
        top_margin >= MIN_FRAME_MARGIN_RATIO
        and bottom_margin >= MIN_FRAME_MARGIN_RATIO
        and left_margin >= 0.01
        and right_margin >= 0.01
        and fg_h_ratio >= 0.35
    )

    return {
        "fg_detected": True,
        "body_complete_in_frame": bool(complete),
        "top_margin_ratio": round(top_margin, 4),
        "bottom_margin_ratio": round(bottom_margin, 4),
        "fg_height_ratio": round(fg_h_ratio, 4),
    }


def _detect_faces(gray: np.ndarray, view_name: str) -> dict[str, Any]:
    """Detect frontal/profile faces using OpenCV Haar cascades."""
    h, w = gray.shape[:2]
    scale = min(1.0, 960.0 / float(max(h, w)))
    ws = max(64, int(round(w * scale)))
    hs = max(64, int(round(h * scale)))
    small = cv2.resize(gray, (ws, hs), interpolation=cv2.INTER_AREA)

    frontal = _load_haar_classifier("haarcascade_frontalface_alt2.xml")
    if frontal is None:
        return {
            "faces_detected": None,
            "detector": "unavailable",
            "largest_face_ratio": None,
            "face_sharpness": None,
        }
    boxes = frontal.detectMultiScale(small, 1.08, 4, minSize=(48, 48))

    detector_used = "frontal"
    if len(boxes) == 0 and ("profile" in view_name or "45" in view_name):
        profile = _load_haar_classifier("haarcascade_profileface.xml")
        if profile is not None:
            boxes = profile.detectMultiScale(small, 1.08, 4, minSize=(48, 48))
            detector_used = "profile"
            if len(boxes) == 0:
                flipped = cv2.flip(small, 1)
                boxes_flip = profile.detectMultiScale(flipped, 1.08, 4, minSize=(48, 48))
                if len(boxes_flip) > 0:
                    boxes = np.array([[ws - x - bw, y, bw, bh] for x, y, bw, bh in boxes_flip])
                    detector_used = "profile_flipped"

    if len(boxes) == 0:
        return {
            "faces_detected": 0,
            "detector": detector_used,
            "largest_face_ratio": 0.0,
            "face_sharpness": 0.0,
        }

    areas = [int(bw * bh) for _, _, bw, bh in boxes]
    best_idx = int(np.argmax(areas))
    x, y, bw, bh = [int(v) for v in boxes[best_idx]]
    roi = small[max(0, y) : min(hs, y + bh), max(0, x) : min(ws, x + bw)]
    face_sharp = float(cv2.Laplacian(roi, cv2.CV_32F).var()) if roi.size else 0.0
    return {
        "faces_detected": int(len(boxes)),
        "detector": detector_used,
        "largest_face_ratio": round(float(bw * bh) / float(ws * hs), 4),
        "face_sharpness": round(face_sharp, 2),
    }


def evaluate_image_quality(path: Path, role: str, view_name: str) -> dict[str, Any]:
    """Evaluate sharpness, exposure, completeness, and face visibility of one image."""
    rgb = _load_rgb_pil(path)
    h, w = rgb.shape[:2]
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)

    sharpness = _normalized_sharpness(gray)
    exposure = _evaluate_exposure(gray)
    min_req = MIN_BODY_LONG_SIDE_PX if role == "body" else MIN_FACE_LONG_SIDE_PX

    issues: list[str] = []
    if max(w, h) < min_req:
        issues.append(f"分辨率偏低（{w}x{h}，建议长边 >= {min_req} px）")
    if sharpness < MIN_LAPLACIAN_SHARPNESS:
        issues.append(f"画面偏模糊（Laplacian 方差 {sharpness:.1f} < {MIN_LAPLACIAN_SHARPNESS}）")
    if exposure["exposure_status"] != "ok":
        issues.append(f"曝光异常：{exposure['exposure_status']}")

    result: dict[str, Any] = {
        "path": str(path),
        "role": role,
        "view": view_name,
        "width": int(w),
        "height": int(h),
        "sharpness": round(sharpness, 2),
        **exposure,
    }

    if role == "body":
        fg_info = _estimate_foreground_bbox(rgb)
        result.update(fg_info)
        if not fg_info["fg_detected"]:
            issues.append("未检测到清晰前景人体轮廓")
        elif not fg_info["body_complete_in_frame"]:
            issues.append(
                f"疑似未完整入镜（上留白 {fg_info['top_margin_ratio']:.3f}, "
                f"下留白 {fg_info['bottom_margin_ratio']:.3f}, 身高占比 {fg_info['fg_height_ratio']:.3f}）"
            )
    else:
        face_info = _detect_faces(gray, view_name)
        result.update(face_info)
        if view_name not in ("crown", "face_crown") and face_info["faces_detected"] == 0:
            issues.append("未检测到人脸（可能遮挡、逆光或角度过大）")

    result["issues"] = issues
    result["ok"] = len(issues) == 0
    return result


def evaluate_video_quality(path: Path, sample_count: int = 36) -> dict[str, Any]:
    """Sample frames from orbit video and measure blur/exposure outlier ratio."""
    tmp_dir: Path | None = None
    open_path = path
    cap = cv2.VideoCapture(str(open_path))
    if not cap.isOpened():
        # OpenCV on Windows may fail on CJK paths; copy to a temp ASCII path as fallback.
        tmp_dir = Path(tempfile.mkdtemp(prefix="ootd_vid_"))
        ascii_copy = tmp_dir / f"video{path.suffix}"
        shutil.copy2(path, ascii_copy)
        cap = cv2.VideoCapture(str(ascii_copy))

    try:
        if not cap.isOpened():
            return {"path": str(path), "opened": False, "issues": ["无法打开视频文件"]}

        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        duration = round(total / fps, 2) if fps > 0 else 0.0

        if total <= 0:
            return {"path": str(path), "opened": False, "issues": ["视频帧数为 0"]}

        indices = np.unique(np.linspace(0, total - 1, num=min(sample_count, total), dtype=int))
        sharp_list: list[float] = []
        bad_exp = 0
        for idx in indices:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
            ok, bgr = cap.read()
            if not ok or bgr is None:
                continue
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            sharp_list.append(_normalized_sharpness(gray))
            if _evaluate_exposure(gray)["exposure_status"] != "ok":
                bad_exp += 1

        if not sharp_list:
            return {"path": str(path), "opened": False, "issues": ["视频未能解码有效帧"]}

        med_sharp = float(np.median(sharp_list))
        blur_thr = max(25.0, 0.35 * med_sharp)
        blurry_count = sum(1 for s in sharp_list if s < blur_thr)
        blurry_ratio = blurry_count / float(len(sharp_list))
        exp_bad_ratio = bad_exp / float(len(sharp_list))

        issues: list[str] = []
        if total < 45:
            issues.append(f"视频总帧数过少（{total} 帧，建议 >= 60 帧）")
        if blurry_ratio > 0.25:
            issues.append(f"模糊帧比例过高（{blurry_ratio:.1%} > 25%）")
        if exp_bad_ratio > 0.25:
            issues.append(f"曝光异常帧比例过高（{exp_bad_ratio:.1%} > 25%）")

        return {
            "path": str(path),
            "opened": True,
            "width": w,
            "height": h,
            "fps": round(fps, 2),
            "frame_count": total,
            "duration_sec": duration,
            "sampled_frames": len(sharp_list),
            "median_sharpness": round(med_sharp, 2),
            "blurry_frame_ratio": round(blurry_ratio, 4),
            "exposure_bad_ratio": round(exp_bad_ratio, 4),
            "issues": issues,
            "ok": len(issues) == 0,
        }
    finally:
        cap.release()
        if tmp_dir is not None:
            shutil.rmtree(tmp_dir, ignore_errors=True)


def analyze_capture(capture_dir: Path, layout: str = "auto") -> dict[str, Any]:
    """Inspect a person capture directory and build capture-report.json payload."""
    discovered = discover_capture_layout(capture_dir, layout=layout)

    meas_path: Path = discovered["measurements_path"]
    meas, meas_errors, meas_warnings = load_measurements(meas_path)

    body_reports: dict[str, Any] = {}
    for view, img_path in discovered["body_views"].items():
        body_reports[view] = evaluate_image_quality(img_path, role="body", view_name=view)

    face_reports: dict[str, Any] = {}
    for view, img_path in discovered["face_views"].items():
        face_reports[view] = evaluate_image_quality(img_path, role="face", view_name=view)
    for view, img_path in discovered["extra_views"].items():
        face_reports[view] = evaluate_image_quality(img_path, role="face", view_name=view)

    video_reports: dict[str, Any] = {}
    for vname, vpath in discovered["videos"].items():
        video_reports[vname] = evaluate_video_quality(vpath)

    missing_body = discovered["missing_body_views"]
    missing_face = discovered["missing_face_views"]
    body_cov = len(discovered["body_views"]) / float(len(BODY_REQUIRED_VIEWS))
    face_cov = len(discovered["face_views"]) / float(len(FACE_REQUIRED_VIEWS))

    blurry_ratios = [v["blurry_frame_ratio"] for v in video_reports.values() if v.get("opened")]
    overall_blurry = float(np.mean(blurry_ratios)) if blurry_ratios else None

    blocking_issues: list[str] = []
    reshoot_recommendations: list[str] = []

    if meas is None:
        blocking_issues.append("人体真实尺寸 measurements.json 缺失或未填写完整")
        reshoot_recommendations.append(f"补齐真实人体尺寸测量值：{meas_path}")
    if missing_body:
        blocking_issues.append(f"缺少全身关键视角：{', '.join(missing_body)}")
        reshoot_recommendations.append(f"按自然站立 A-pose 补拍全身视角：{', '.join(missing_body)}")
    if missing_face:
        blocking_issues.append(f"缺少面部关键视角：{', '.join(missing_face)}")
        reshoot_recommendations.append(f"按中性表情近景补拍面部视角：{', '.join(missing_face)}")
    if not video_reports:
        reshoot_recommendations.append("建议补拍全身及面部环绕视频（orbit.mp4）以支撑 3D 多视角重建")

    for view, rep in body_reports.items():
        if not rep["ok"]:
            blocking_issues.append(f"全身视角 {view} 质量不达标：{'; '.join(rep['issues'])}")
            reshoot_recommendations.append(f"补拍全身 {view}：{'；'.join(rep['issues'])}")

    for view, rep in face_reports.items():
        if not rep["ok"]:
            blocking_issues.append(f"面部视角 {view} 质量不达标：{'; '.join(rep['issues'])}")
            reshoot_recommendations.append(f"补拍面部 {view}：{'；'.join(rep['issues'])}")

    for vname, vrep in video_reports.items():
        if not vrep.get("ok", False):
            blocking_issues.append(f"视频 {vname} 质量不达标：{'; '.join(vrep.get('issues', []))}")
            reshoot_recommendations.append(f"重拍视频 {vname}：{'；'.join(vrep.get('issues', []))}")

    return {
        "schema_version": 1,
        "capture_dir": str(capture_dir),
        "detected_layout": discovered["layout"],
        "measurements_status": {
            "path": str(meas_path),
            "valid": meas is not None,
            "errors": meas_errors,
            "warnings": meas_warnings,
            "values": meas.to_dict() if meas is not None else None,
        },
        "body_coverage_ratio": round(body_cov, 4),
        "face_coverage_ratio": round(face_cov, 4),
        "missing_body_views": missing_body,
        "missing_face_views": missing_face,
        "blurry_frame_ratio": round(overall_blurry, 4) if overall_blurry is not None else None,
        "body_views": body_reports,
        "face_views": face_reports,
        "videos": video_reports,
        "reshoot_recommendations": reshoot_recommendations,
        "blocking_issues": blocking_issues,
        "ready_for_reconstruction": len(blocking_issues) == 0,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="分析 person-002 采集数据质量并输出 capture-report.json")
    parser.add_argument("--capture-dir", required=True, type=Path, help="采集根目录（例如 local-data/people/person-002）")
    parser.add_argument("--output", required=True, type=Path, help="输出 capture-report.json 路径")
    parser.add_argument("--layout", choices=["auto", "standard", "capture-me"], default="auto")
    args = parser.parse_args(argv)

    if not args.capture_dir.is_dir():
        print(f"错误：采集目录不存在：{args.capture_dir}", file=sys.stderr)
        return 2

    report = analyze_capture(args.capture_dir, layout=args.layout)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"[capture-analyzer] layout={report['detected_layout']} "
        f"body_cov={report['body_coverage_ratio']:.0%} face_cov={report['face_coverage_ratio']:.0%} "
        f"ready={report['ready_for_reconstruction']} -> {args.output}"
    )
    if report["blocking_issues"]:
        for issue in report["blocking_issues"]:
            print(f"  BLOCKING: {issue}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
