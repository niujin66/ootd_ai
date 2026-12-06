# -*- coding: utf-8 -*-
"""Unit tests for anatomical cross-section body measurements and P0-1 body fitting."""

from __future__ import annotations

import math
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
import trimesh

RECON_DIR = Path(__file__).resolve().parents[2]
if str(RECON_DIR) not in sys.path:
    sys.path.insert(0, str(RECON_DIR))

from person002.adapters import DEFAULT_SMPLX_NPZ, SmplxBodyAdapter  # noqa: E402
from person002.capture_schema import BodyMeasurements  # noqa: E402
from person002.fit_body_person002 import fit_body_to_measurements  # noqa: E402
from person002.measure_body_mesh import (  # noqa: E402
    compare_against_targets,
    measure_body_mesh,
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

    @unittest.skipUnless(DEFAULT_SMPLX_NPZ.is_file(), "SMPLX_NEUTRAL_2020.npz not available")
    def test_fit_body_meets_p0_1_tolerances_after_reload(self) -> None:
        adapter = SmplxBodyAdapter()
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

        measured = measure_body_mesh(reloaded.vertices, reloaded.faces)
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


if __name__ == "__main__":
    unittest.main()
