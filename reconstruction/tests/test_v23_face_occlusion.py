"""Unit tests for V2.3.1 body-only face-occlusion detector and collar-only reshapes."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

REPO_DIR = Path(__file__).resolve().parents[2]
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from reconstruction.garment_adaptation import adapt_garment_glb  # noqa: E402
from reconstruction.tools.build_v23_outer002_candidate import reshape_outer002_collar  # noqa: E402
from reconstruction.tools.build_v231_top003_candidate import reshape_top003_collar  # noqa: E402
from reconstruction.tools.diagnose_layered_occlusion import (  # noqa: E402
    DEFAULT_CATALOG_SPEC,
    DEFAULT_GARMENTS_DIR,
    DEFAULT_PRESETS_SPEC,
    _extract_mesh,
)
from reconstruction.tools.face_occlusion_eval import evaluate_face_occlusion  # noqa: E402
from reconstruction.tools.layered_raster_eval import ID_BODY, ID_INNER, ID_OUTER, MeshData  # noqa: E402


def _make_quad(x0: float, x1: float, y0: float, y1: float, z: float, mid: int) -> MeshData:
    pos = np.array(
        [[x0, y0, z], [x1, y0, z], [x1, y1, z], [x0, y1, z]],
        dtype=np.float32,
    )
    nrm = np.tile(np.array([[0.0, 0.0, 1.0]], dtype=np.float32), (4, 1))
    faces = np.array([[0, 1, 2], [0, 2, 3]], dtype=np.int32)
    return MeshData(object_id=mid, positions=pos, normals=nrm, faces=faces)


class TestV23FaceOcclusion(unittest.TestCase):
    def test_synthetic_inner_outer_combined_union_and_missing_ref(self) -> None:
        # Synthetic body spanning y=[0.0, 1.70] with face strip at z=0.0
        body = _make_quad(-0.18, 0.18, 0.0, 1.70, 0.0, ID_BODY)
        inner_low = _make_quad(-0.16, 0.16, 0.70, 1.38, 0.01, ID_INNER)
        outer_low = _make_quad(-0.18, 0.18, 0.70, 1.40, 0.05, ID_OUTER)

        r_pass = evaluate_face_occlusion(body, inner_low, outer_low, azimuths=(0,), width=120, height=160)
        self.assertEqual(r_pass["overall_status"], "PASS")
        self.assertEqual(r_pass["max_inner_occlusion"], 0.0)
        self.assertEqual(r_pass["max_outer_occlusion"], 0.0)
        self.assertEqual(r_pass["max_combined_occlusion"], 0.0)

        # Inner-only high collar covering mouth/nose -> MUST be caught (V2.3.1 fix)
        inner_high = _make_quad(-0.16, 0.16, 0.70, 1.54, 0.02, ID_INNER)
        r_in_fail = evaluate_face_occlusion(body, inner_high, outer_low, azimuths=(0,), width=120, height=160)
        self.assertEqual(r_in_fail["overall_status"], "FAIL")
        self.assertGreater(r_in_fail["max_inner_occlusion"], 0.8)
        self.assertEqual(r_in_fail["max_outer_occlusion"], 0.0)
        self.assertAlmostEqual(r_in_fail["max_combined_occlusion"], r_in_fail["max_inner_occlusion"], places=4)

        # Outer-only high collar -> caught independently even if inner is also high
        outer_high = _make_quad(-0.18, 0.18, 0.70, 1.56, 0.05, ID_OUTER)
        r_both = evaluate_face_occlusion(body, inner_high, outer_high, azimuths=(0,), width=120, height=160)
        self.assertEqual(r_both["overall_status"], "FAIL")
        self.assertGreater(r_both["max_inner_occlusion"], 0.8)
        self.assertGreater(r_both["max_outer_occlusion"], 0.8)
        # Union MUST NOT exceed 1.0 (no double-counting!)
        self.assertLessEqual(r_both["max_combined_occlusion"], 1.0)
        self.assertAlmostEqual(r_both["max_combined_occlusion"], r_both["max_outer_occlusion"], places=4)

        # Missing body reference -> needs_human_review
        empty_body = MeshData(
            object_id=ID_BODY,
            positions=np.zeros((0, 3), dtype=np.float32),
            normals=np.zeros((0, 3), dtype=np.float32),
            faces=np.zeros((0, 3), dtype=np.int32),
        )
        r_missing = evaluate_face_occlusion(empty_body, inner_low, outer_low, azimuths=(0,), width=120, height=160)
        self.assertEqual(r_missing["overall_status"], "needs_human_review")

    def test_reshape_outer002_collar_preserves_below_134m(self) -> None:
        pts = np.array(
            [
                [-0.20, 0.80, 0.05],   # waist/torso -> untouched
                [0.25, 1.25, -0.05],   # sleeve -> untouched
                [0.22, 1.45, 0.02],    # shoulder rim (|x|>0.185) -> untouched
                [0.00, 1.56, 0.18],    # front high collar -> lowered & tucked
            ],
            dtype=np.float64,
        )
        out = reshape_outer002_collar(pts)
        np.testing.assert_allclose(out[:3], pts[:3], atol=1e-9)
        self.assertLess(out[3, 1], 1.41)
        self.assertLess(out[3, 2], 0.10)

    def test_reshape_top003_collar_preserves_below_132m(self) -> None:
        pts = np.array(
            [
                [-0.22, 0.78, 0.04],   # hem/waist -> untouched
                [0.26, 1.20, -0.04],   # sleeve -> untouched
                [0.21, 1.38, 0.02],    # shoulder (|x|>0.175) -> untouched
                [0.00, 1.519, 0.138],  # front high collar -> lowered & tucked
            ],
            dtype=np.float64,
        )
        out = reshape_top003_collar(pts)
        np.testing.assert_allclose(out[:3], pts[:3], atol=1e-9)
        self.assertLess(out[3, 1], 1.39)
        self.assertLess(out[3, 2], 0.09)

    def test_real_case_11_original_inner_occlusion_detected(self) -> None:
        import json

        top3_path = DEFAULT_GARMENTS_DIR / "top-003.glb"
        if not top3_path.is_file() or top3_path.read_bytes()[:4] != b"glTF":
            self.skipTest("GLB assets not materialized")
        presets = {
            p["preset_id"]: p
            for p in json.loads(DEFAULT_PRESETS_SPEC.read_text(encoding="utf-8"))["presets"]
        }
        products = {
            p["asset_id"]: p
            for p in json.loads(DEFAULT_CATALOG_SPEC.read_text(encoding="utf-8"))["products"]
        }
        body_raw = (REPO_DIR / presets["preset-l"]["asset_file"]).read_bytes()
        in_raw = top3_path.read_bytes()
        out_raw = (DEFAULT_GARMENTS_DIR / "outer-002.glb").read_bytes()
        in_b, _ = adapt_garment_glb(
            in_raw, body_raw, slot="inner_top",
            body_measurements=presets["preset-l"], target_size="L",
            target_size_chart=products["top-003"]["size_chart"]["L"],
            reference_size_chart=products["top-003"]["size_chart"]["M"],
            size_chart_all=products["top-003"]["size_chart"],
            reparse_final=True,
        )
        out_b, _ = adapt_garment_glb(
            out_raw, body_raw, slot="outerwear",
            body_measurements=presets["preset-l"], target_size="L",
            target_size_chart=products["outer-002"]["size_chart"]["L"],
            reference_size_chart=products["outer-002"]["size_chart"]["M"],
            size_chart_all=products["outer-002"]["size_chart"],
            inner_garment_glb_bytes=in_b,
            inner_size_chart=products["top-003"]["size_chart"]["L"],
            reparse_final=True,
        )
        res = evaluate_face_occlusion(
            _extract_mesh(body_raw, ID_BODY),
            _extract_mesh(in_b, ID_INNER),
            _extract_mesh(out_b, ID_OUTER),
            azimuths=(0,),
            width=120,
            height=150,
        )
        self.assertEqual(res["overall_status"], "FAIL")
        self.assertGreater(res["max_inner_occlusion"], 0.4, f"Expected raw top-003 inner occlusion >40%, got {res}")


if __name__ == "__main__":
    unittest.main()
