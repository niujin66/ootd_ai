# -*- coding: utf-8 -*-
"""Unit tests for anatomical cross-section body measurements and P0-1 body fitting."""

from __future__ import annotations

import math
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np
import trimesh

RECON_DIR = Path(__file__).resolve().parents[2]
if str(RECON_DIR) not in sys.path:
    sys.path.insert(0, str(RECON_DIR))

from person002.adapters import (  # noqa: E402
    SmplxBodyAdapter,
    has_smplx_weights,
    verify_kintree_table,
)
from person002.capture_schema import BodyMeasurements  # noqa: E402
from person002.fit_body_person002 import fit_body_to_measurements  # noqa: E402
from person002.measure_body_mesh import (  # noqa: E402
    compare_against_targets,
    measure_body_mesh,
    resolve_anatomical_planes,
    slice_horizontal_contours,
)


def _make_cylinder(radius: float = 0.15, height: float = 1.0, segs: int = 128) -> trimesh.Trimesh:
    thetas = np.linspace(0.0, 2.0 * np.pi, segs, endpoint=False)
    xs = radius * np.cos(thetas)
    zs = radius * np.sin(thetas)
    v_bot = np.column_stack([xs, np.zeros(segs), zs])
    v_top = np.column_stack([xs, np.full(segs, height), zs])
    verts = np.vstack([v_bot, v_top])
    faces = []
    for i in range(segs):
        j = (i + 1) % segs
        faces.append([i, j, segs + j])
        faces.append([i, segs + j, segs + i])
    return trimesh.Trimesh(vertices=verts, faces=np.array(faces, dtype=np.int64), process=False)


class BodyMeasurementTests(unittest.TestCase):
    def test_cylinder_circumference_precision(self) -> None:
        r = 0.15
        cyl = _make_cylinder(radius=r, height=1.0, segs=180)
        contours = slice_horizontal_contours(cyl.vertices, cyl.faces, y_plane=0.50)
        self.assertEqual(len(contours), 1)
        expected_mm = 2.0 * math.pi * r * 1000.0
        measured_mm = contours[0]["perimeter_m"] * 1000.0
        self.assertLess(abs(measured_mm - expected_mm), 1.0)
        self.assertTrue(contours[0]["closed"])

    def test_kintree_verification_normalizes_uint32_and_rejects_corrupt_trees(self) -> None:
        valid = np.zeros((2, 55), dtype=np.uint32)
        valid[0, :] = np.arange(55, dtype=np.uint32) - 1  # placeholder parent j-1
        valid[0, 0] = np.uint32(4294967295)  # uint32(-1) as in SMPLX_NEUTRAL_2020.npz
        valid[0, 1:4] = 0
        valid[0, 12] = 9
        valid[0, 15] = 12
        valid[0, 18] = 16
        valid[0, 19] = 17
        parents = verify_kintree_table(valid, expected_joints=55)
        self.assertEqual(int(parents[0]), -1)
        self.assertEqual(int(parents[15]), 12)

        bad_root = valid.astype(np.int64)
        bad_root[0, 0] = 5
        with self.assertRaises(ValueError):
            verify_kintree_table(bad_root, expected_joints=55)

        bad_topo = valid.astype(np.int64)
        bad_topo[0, 5] = 8
        with self.assertRaises(ValueError):
            verify_kintree_table(bad_topo, expected_joints=55)

        bad_core = valid.astype(np.int64)
        bad_core[0, 15] = 1  # HEAD parent wrongly set to L_HIP
        with self.assertRaises(ValueError):
            verify_kintree_table(bad_core, expected_joints=55)

    def test_missing_smplx_weights_raises_explicit_error(self) -> None:
        with mock.patch.dict(os.environ, {"OOTD_SMPLX_NPZ": ""}, clear=False):
            self.assertFalse(has_smplx_weights())
            with self.assertRaises(FileNotFoundError):
                SmplxBodyAdapter()

    def test_unified_measurement_planes_and_weight_scope(self) -> None:
        # Normal human capsule ~ 1.75m x 0.36m x 0.24m
        box = trimesh.creation.box(extents=[0.36, 1.75, 0.24])
        box.vertices[:, 1] -= float(box.vertices[:, 1].min())
        planes = resolve_anatomical_planes(y_min=0.0, height_m=1.75, joints=None)
        self.assertEqual(planes["plane_source"], "height_ratios")
        m_ratio = measure_body_mesh(box.vertices, box.faces)
        m_over = measure_body_mesh(
            box.vertices,
            box.faces,
            plane_overrides={"chest_y_m": planes["chest_y_m"], "waist_y_m": planes["waist_y_m"]},
        )
        self.assertEqual(m_over["plane_source"], "explicit_overrides")
        self.assertAlmostEqual(m_ratio["chest_circumference_mm"], m_over["chest_circumference_mm"], places=2)
        self.assertIn("bmi_estimate", m_ratio["weight_estimation"])
        self.assertIn("in_calibration_scope", m_ratio["weight_estimation"])
        # Box occupies ~151L -> ~153kg -> BMI ~50 -> outside valid [16, 35] calibration scope
        self.assertFalse(m_ratio["weight_estimation"]["in_calibration_scope"])
        self.assertIn("disclaimer", m_ratio["weight_estimation"])

    @unittest.skipUnless(has_smplx_weights(), "SMPLX_NEUTRAL_2020.npz not available")
    def test_fit_body_meets_p0_1_tolerances_after_reload(self) -> None:
        adapter = SmplxBodyAdapter()
        self.assertTrue(adapter.kintree_verified)
        self.assertEqual(int(adapter.parents[0]), -1)
        targets = BodyMeasurements(
            height_mm=1740.0,
            shoulder_width_mm=430.0,
            chest_circumference_mm=930.0,
            waist_circumference_mm=775.0,
            hip_circumference_mm=945.0,
            neck_circumference_mm=368.0,
            weight_kg=65.0,
        )
        fit_res = fit_body_to_measurements(adapter, targets)

        with tempfile.TemporaryDirectory() as tmp:
            glb_path = Path(tmp) / "body-fit.glb"
            mesh = trimesh.Trimesh(
                vertices=fit_res["vertices"],
                faces=fit_res["faces"],
                vertex_normals=fit_res["normals"],
                process=False,
            )
            mesh.export(str(glb_path))
            reloaded = trimesh.load_mesh(str(glb_path), process=False)

        measured = measure_body_mesh(
            reloaded.vertices,
            reloaded.faces,
            plane_overrides=fit_res["plane_heights_m"],
        )
        self.assertEqual(measured["plane_source"], "explicit_overrides")
        self.assertTrue(measured["weight_estimation"]["in_calibration_scope"])
        self.assertIsNotNone(measured["body_proportions"]["shoulder_to_height_ratio"])
        self.assertIsNotNone(measured["body_proportions"]["waist_to_hip_ratio"])
        for key in (
            "height_mm",
            "shoulder_width_mm",
            "chest_circumference_mm",
            "waist_circumference_mm",
            "hip_circumference_mm",
            "neck_circumference_mm",
            "inseam_mm",
            "thigh_circumference_mm",
        ):
            self.assertIsNotNone(measured[key], f"Missing {key}")

        cmp_res = compare_against_targets(measured, targets.to_dict())
        self.assertTrue(cmp_res["p0_1_passed"], f"P0-1 failed: {cmp_res}")

    @unittest.skipUnless(has_smplx_weights(), "SMPLX_NEUTRAL_2020.npz not available")
    def test_fit_body_with_front_and_side_silhouette_and_proportions(self) -> None:
        adapter = SmplxBodyAdapter()
        targets = BodyMeasurements(
            height_mm=1760.0,
            shoulder_width_mm=438.0,
            chest_circumference_mm=950.0,
            waist_circumference_mm=790.0,
            hip_circumference_mm=965.0,
            neck_circumference_mm=374.0,
            arm_length_mm=585.0,
            inseam_mm=795.0,
            thigh_circumference_mm=545.0,
            weight_kg=68.0,
        )
        sil = {
            "front_wh_ratio": 0.42,
            "left_wh_ratio": 0.16,
            "right_wh_ratio": 0.16,
            "side_wh_ratio": 0.16,
        }
        fit_res = fit_body_to_measurements(adapter, targets, silhouette_priors=sil)
        measured = measure_body_mesh(
            fit_res["vertices"],
            fit_res["faces"],
            plane_overrides=fit_res["plane_heights_m"],
        )
        cmp_res = compare_against_targets(measured, targets.to_dict())
        self.assertTrue(cmp_res["p0_1_passed"], f"Front+side P0-1 failed: {cmp_res}")
        sh_ratio = measured["body_proportions"]["shoulder_to_height_ratio"]
        self.assertIsNotNone(sh_ratio)
        self.assertGreaterEqual(sh_ratio, 0.21)
        self.assertLessEqual(sh_ratio, 0.30)


if __name__ == "__main__":
    unittest.main()
