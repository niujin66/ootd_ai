"""Unit tests for V2.3 face-occlusion detector and outer-002 collar-only reshape."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

REPO_DIR = Path(__file__).resolve().parents[2]
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from reconstruction.tools.build_v23_outer002_candidate import reshape_outer002_collar  # noqa: E402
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
    def test_synthetic_face_clear_vs_occluded(self) -> None:
        # Synthetic body spanning y=[0.0, 1.70] with face strip at z=0.0
        body = _make_quad(-0.18, 0.18, 0.0, 1.70, 0.0, ID_BODY)
        inner = _make_quad(-0.16, 0.16, 0.70, 1.38, 0.01, ID_INNER)

        # Low collar (stops below mouth band 0.858*1.70 = 1.459) -> PASS
        outer_low = _make_quad(-0.18, 0.18, 0.70, 1.40, 0.05, ID_OUTER)
        r_pass = evaluate_face_occlusion(body, inner, outer_low, azimuths=(0,), width=120, height=160)
        self.assertEqual(r_pass["overall_status"], "PASS")
        self.assertEqual(r_pass["max_frontal_region_occlusion"], 0.0)

        # High collar (rises to 1.56, covering mouth & nose) -> FAIL
        outer_high = _make_quad(-0.18, 0.18, 0.70, 1.56, 0.05, ID_OUTER)
        r_fail = evaluate_face_occlusion(body, inner, outer_high, azimuths=(0,), width=120, height=160)
        self.assertEqual(r_fail["overall_status"], "FAIL")
        self.assertGreater(r_fail["max_frontal_region_occlusion"], 0.8)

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
        self.assertLess(out[3, 1], 1.41)  # dropped well below chin
        self.assertLess(out[3, 2], 0.10)  # tucked inward toward neck


if __name__ == "__main__":
    unittest.main()
