# -*- coding: utf-8 -*-
"""Unit tests for capture_schema and analyze_person_capture."""

from __future__ import annotations

import json
import math
from pathlib import Path
import sys
import tempfile
import unittest

import cv2
import numpy as np
from PIL import Image

RECON_DIR = Path(__file__).resolve().parents[2]
if str(RECON_DIR) not in sys.path:
    sys.path.insert(0, str(RECON_DIR))

from person002.analyze_person_capture import analyze_capture  # noqa: E402
from person002.capture_schema import (  # noqa: E402
    BODY_REQUIRED_VIEWS,
    FACE_REQUIRED_VIEWS,
    load_measurements,
)


def _write_synthetic_body_photo(path: Path, size: tuple[int, int] = (720, 1280), dark: bool = False, blur: bool = False) -> None:
    w, h = size
    bg = (15, 15, 15) if dark else (225, 228, 232)
    arr = np.full((h, w, 3), bg, dtype=np.uint8)
    # Draw high-contrast person silhouette inside frame with safe top/bottom margins
    fg_col = (28, 28, 28) if dark else (45, 72, 118)
    cv2.rectangle(arr, (int(w * 0.36), int(h * 0.10)), (int(w * 0.64), int(h * 0.88)), fg_col, thickness=-1)
    cv2.circle(arr, (w // 2, int(h * 0.16)), int(w * 0.08), (190, 155, 132), thickness=-1)
    # Add texture pattern so Laplacian variance is crisp unless blur=True
    for y in range(int(h * 0.12), int(h * 0.86), 16):
        cv2.line(arr, (int(w * 0.38), y), (int(w * 0.62), y), (240, 240, 240), thickness=2)
    if blur:
        arr = cv2.GaussianBlur(arr, (41, 41), 15.0)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr).save(path, quality=95)


def _write_synthetic_face_photo(path: Path, size: tuple[int, int] = (1080, 1080)) -> None:
    w, h = size
    arr = np.full((h, w, 3), (220, 224, 228), dtype=np.uint8)
    # Draw clear stylized face features (note: Haar cascade may still miss stylized faces, which is fine for schema testing)
    cv2.ellipse(arr, (w // 2, h // 2), (210, 270), 0, 0, 360, (200, 165, 140), -1)
    cv2.circle(arr, (w // 2 - 75, h // 2 - 40), 22, (35, 30, 28), -1)
    cv2.circle(arr, (w // 2 + 75, h // 2 - 40), 22, (35, 30, 28), -1)
    cv2.line(arr, (w // 2 - 60, h // 2 + 95), (w // 2 + 60, h // 2 + 95), (150, 75, 70), 8)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr).save(path, quality=95)


class CaptureSchemaTests(unittest.TestCase):
    def test_empty_template_measurements_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "measurements.json"
            p.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "person_id": "person-002",
                        "unit": "mm",
                        "height_mm": None,
                        "shoulder_width_mm": None,
                        "chest_circumference_mm": None,
                        "waist_circumference_mm": None,
                        "hip_circumference_mm": None,
                    }
                ),
                encoding="utf-8",
            )
            meas, errors, _ = load_measurements(p)
            self.assertIsNone(meas)
            self.assertGreaterEqual(len(errors), 5)

    def test_valid_measurements_accepted_and_bad_units_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            valid_p = Path(tmp) / "valid.json"
            valid_p.write_text(
                json.dumps(
                    {
                        "unit": "mm",
                        "height_mm": 1750,
                        "shoulder_width_mm": 435,
                        "chest_circumference_mm": 940,
                        "waist_circumference_mm": 780,
                        "hip_circumference_mm": 950,
                        "weight_kg": 66.5,
                        "measured_at": "2026-12-04",
                        "repeat_measurements": {"chest_circumference_mm": [939, 941]},
                    }
                ),
                encoding="utf-8",
            )
            meas, errors, warnings = load_measurements(valid_p)
            self.assertIsNotNone(meas)
            self.assertEqual(errors, [])
            self.assertAlmostEqual(meas.height_mm, 1750.0)
            self.assertGreaterEqual(len(warnings), 1)

            bad_p = Path(tmp) / "bad_cm.json"
            bad_p.write_text(
                json.dumps(
                    {
                        "unit": "mm",
                        "height_mm": 175,  # cm entered as mm
                        "shoulder_width_mm": -43,
                        "chest_circumference_mm": 940,
                        "waist_circumference_mm": 780,
                        "hip_circumference_mm": 950,
                    }
                ),
                encoding="utf-8",
            )
            bad_meas, bad_errors, _ = load_measurements(bad_p)
            self.assertIsNone(bad_meas)
            self.assertGreaterEqual(len(bad_errors), 2)

    def test_capture_analyzer_detects_missing_views_blur_and_underexposure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Only create 2 body views (one blurry & dark), omit rest
            _write_synthetic_body_photo(root / "body" / "front.jpg")
            _write_synthetic_body_photo(root / "body" / "back.jpg", dark=True, blur=True)
            _write_synthetic_face_photo(root / "face" / "front.jpg")

            report = analyze_capture(root, layout="standard")
            self.assertFalse(report["ready_for_reconstruction"])
            self.assertAlmostEqual(report["body_coverage_ratio"], 2.0 / len(BODY_REQUIRED_VIEWS), places=3)
            self.assertAlmostEqual(report["face_coverage_ratio"], 1.0 / len(FACE_REQUIRED_VIEWS), places=3)
            self.assertIn("left_45", report["missing_body_views"])
            self.assertIn("left_profile", report["missing_face_views"])
            self.assertFalse(report["body_views"]["back"]["ok"])
            self.assertTrue(report["body_views"]["front"]["body_complete_in_frame"])
            self.assertGreaterEqual(len(report["reshoot_recommendations"]), 3)


if __name__ == "__main__":
    unittest.main()
