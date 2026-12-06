"""Unit tests for canonicalizing and grafting 2DGS upperbody scans onto standing avatars."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import unittest

import numpy as np

RECON_DIR = Path(__file__).resolve().parents[1]
if str(RECON_DIR) not in sys.path:
    sys.path.insert(0, str(RECON_DIR))

from graft_2dgs_upperbody_to_standing import canonicalize_upperbody_scan, _subtle_dehaze_head_albedo


class TestGraft2dgsStanding(unittest.TestCase):
    def test_canonicalize_flips_y_down_and_orients_face_to_plus_z(self) -> None:
        # Build synthetic inverted upperbody: Y-down (head near Y=-1.0, shorts near Y=+2.5),
        # face warm skin toward -Z, hair toward +Z.
        rng = np.random.default_rng(7)
        n_hair = 400
        hair_pts = np.column_stack([
            rng.uniform(-0.35, 0.35, n_hair),
            rng.uniform(-1.05, -0.55, n_hair),
            rng.uniform(0.05, 0.32, n_hair),
        ])
        n_face = 400
        face_pts = np.column_stack([
            rng.uniform(-0.30, 0.30, n_face),
            rng.uniform(-0.85, -0.35, n_face),
            rng.uniform(-0.32, -0.05, n_face),
        ])
        n_torso = 600
        torso_pts = np.column_stack([
            rng.uniform(-0.80, 0.80, n_torso),
            rng.uniform(0.20, 2.40, n_torso),
            rng.uniform(-0.35, 0.35, n_torso),
        ])
        verts = np.vstack([hair_pts, face_pts, torso_pts])

        tex = np.zeros((32, 32, 3), dtype=np.uint8)
        tex[:, :10] = [50, 50, 55]       # hair dark grey
        tex[:, 10:20] = [190, 150, 125]  # warm skin
        tex[:, 20:] = [180, 175, 165]    # light torso shorts
        uv = np.zeros((len(verts), 2), dtype=np.float64)
        uv[:n_hair, 0] = 0.15
        uv[n_hair:n_hair + n_face, 0] = 0.45
        uv[n_hair + n_face:, 0] = 0.80
        uv[:, 1] = 0.5

        v_canon, R = canonicalize_upperbody_scan(verts, uv, tex.astype(np.float64))
        # Right-handed rotation matrix check
        self.assertAlmostEqual(float(np.linalg.det(R)), 1.0, places=5)
        # Crown (hair) must be ABOVE torso
        hair_y = float(v_canon[:n_hair, 1].mean())
        torso_y = float(v_canon[n_hair + n_face:, 1].mean())
        self.assertGreater(hair_y, torso_y)
        # Face skin must sit in front (+Z) of back hair
        face_z = float(v_canon[n_hair:n_hair + n_face, 2].mean())
        hair_z = float(v_canon[:n_hair, 2].mean())
        self.assertGreater(face_z, hair_z)

    def test_subtle_dehaze_clamps_range_and_lifts_black_floor(self) -> None:
        raw = np.array([[[14, 14, 14], [120, 100, 90], [250, 245, 240]]], dtype=np.float64)
        out = _subtle_dehaze_head_albedo(raw)
        self.assertEqual(out.shape, raw.shape)
        self.assertLessEqual(float(out[0, 0].mean()), 2.0)
        self.assertGreaterEqual(float(out.min()), 0.0)
        self.assertLessEqual(float(out.max()), 255.0)


if __name__ == "__main__":
    unittest.main()
