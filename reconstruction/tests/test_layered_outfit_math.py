# -*- coding: utf-8 -*-
"""Unit tests for measurement-driven SMPL-X fitting and layered garment clearance invariants."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

RECON_DIR = Path(__file__).resolve().parents[1]
if str(RECON_DIR) not in sys.path:
    sys.path.insert(0, str(RECON_DIR))

import build_fullbody_layered_avatar as gen  # noqa: E402


def _make_sphere_patch(radius: float, lat_n: int = 20, lon_n: int = 28) -> tuple[np.ndarray, np.ndarray]:
    """Build deterministic convex sphere vertices and unit outward normals."""
    phis = np.linspace(0.25, np.pi - 0.25, lat_n)
    thetas = np.linspace(0.0, 2.0 * np.pi, lon_n, endpoint=False)
    pts = []
    for phi in phis:
        for theta in thetas:
            pts.append([
                radius * np.sin(phi) * np.cos(theta),
                radius * np.cos(phi),
                radius * np.sin(phi) * np.sin(theta),
            ])
    verts = np.array(pts, dtype=np.float64)
    normals = verts / np.linalg.norm(verts, axis=1, keepdims=True)
    return verts, normals


class LayeredOutfitMathTests(unittest.TestCase):
    def test_enforce_and_verify_clearance_hierarchy(self) -> None:
        """Synthetic Body -> L1 -> L2 patches must satisfy strict positive layered separation."""
        body_v, body_n = _make_sphere_patch(0.20)
        # L1 starts slightly indented (-2mm on half the verts), enforce must lift it >= 5.5mm
        l1_raw = body_v + body_n * np.where(body_v[:, 1] > 0.0, -0.002, 0.008)[:, None]
        l1_v = gen.enforce_min_clearance(l1_raw, body_n, body_v, body_n, min_clearance_m=0.0055)
        l1_min_mm = gen.verify_layer_clearance(body_v, l1_v, body_n, body_n, "test-L1-vs-Body")
        self.assertGreaterEqual(l1_min_mm, 5.4)

        # L2 outerwear must clear both Body (>=15mm) and L1 (>=6.5mm)
        l2_raw = l1_v + body_n * 0.003  # initially only +3mm over L1
        l2_v = gen.enforce_min_clearance(l2_raw, body_n, body_v, body_n, min_clearance_m=0.015)
        l2_v = gen.enforce_min_clearance(l2_v, body_n, l1_v, body_n, min_clearance_m=0.0065)
        l2_vs_l1_mm = gen.verify_layer_clearance(l1_v, l2_v, body_n, body_n, "test-L2-vs-L1")
        l2_vs_body_mm = gen.verify_layer_clearance(body_v, l2_v, body_n, body_n, "test-L2-vs-Body")
        self.assertGreaterEqual(l2_vs_l1_mm, 6.4)
        self.assertGreaterEqual(l2_vs_body_mm, 14.9)

    def test_nearest_same_facing_ignores_opposite_crease_wall(self) -> None:
        """Opposite-facing wall within 1 cm (e.g. armpit fold) must not trigger false clipping."""
        # Wall A at x=0 facing +X; Wall B (crease opposite) at x=0.006 facing -X
        y, z = np.meshgrid(np.linspace(-0.05, 0.05, 7), np.linspace(-0.05, 0.05, 7))
        wall_a = np.column_stack([np.zeros(y.size), y.ravel(), z.ravel()])
        norm_a = np.tile([1.0, 0.0, 0.0], (y.size, 1))

        wall_b = np.column_stack([np.full(y.size, 0.006), y.ravel(), z.ravel()])
        norm_b = np.tile([-1.0, 0.0, 0.0], (y.size, 1))

        inner_v = np.vstack([wall_a, wall_b])
        inner_n = np.vstack([norm_a, norm_b])

        # Garment over Wall A at x = +0.008 facing +X (8mm outside Wall A, 2mm from Wall B's back)
        garment_v = wall_a + np.array([0.008, 0.0, 0.0])
        garment_n = norm_a.copy()

        min_mm = gen.verify_layer_clearance(inner_v, garment_v, inner_n, garment_n, "crease-filter")
        self.assertAlmostEqual(min_mm, 8.0, places=2)

    @unittest.skipUnless(gen.DEFAULT_SMPLX_NPZ.exists(), "SMPLX_NEUTRAL_2020.npz not available on machine")
    def test_smplx_measurement_fitting_convergence(self) -> None:
        """Height/weight/chest/waist/hip optimizer hits clinical tolerances."""
        npz = np.load(str(gen.DEFAULT_SMPLX_NPZ), allow_pickle=True)
        smplx_data = {
            "v_template": npz["v_template"].astype(np.float64),
            "faces": npz["f"].astype(np.int64),
            "shapedirs10": npz["shapedirs"][:, :, :10].astype(np.float64),
            "posedirs": npz["posedirs"].astype(np.float64),
            "J_regressor": npz["J_regressor"].astype(np.float64),
            "parents": npz["kintree_table"][0].astype(np.int64),
            "weights": npz["weights"].astype(np.float64),
        }
        rotvecs = gen.build_apose_rotvecs()
        _, _, _, meas = gen.fit_smplx_to_measurements(
            smplx_data, rotvecs,
            target_height_cm=175.0,
            target_weight_kg=65.0,
            target_chest_cm=94.0,
            target_waist_cm=78.0,
            target_hip_cm=94.0,
        )
        self.assertLess(abs(meas["height_cm"] - 175.0), 1.0)
        self.assertLess(abs(meas["weight_kg"] - 65.0), 1.5)
        self.assertLess(abs(meas["chest_cm"] - 94.0), 2.0)
        self.assertLess(abs(meas["waist_cm"] - 78.0), 2.0)
        self.assertLess(abs(meas["hip_cm"] - 94.0), 2.0)


if __name__ == "__main__":
    unittest.main()
