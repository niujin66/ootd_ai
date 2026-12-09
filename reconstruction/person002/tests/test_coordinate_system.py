# -*- coding: utf-8 -*-
"""Unit tests for canonical coordinate conventions and clean GLB export."""

from __future__ import annotations

from pathlib import Path
import json
import sys
import tempfile
import unittest

import numpy as np
import trimesh

RECON_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = RECON_DIR.parent
SERVER_TOOLS_DIR = REPO_ROOT / "server" / "tools"
for _p in (str(RECON_DIR), str(SERVER_TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, str(RECON_DIR))
        sys.path.insert(0, str(SERVER_TOOLS_DIR))

from export_glb_guard import find_extensions, read_glb  # noqa: E402
from person002.adapters import has_smplx_weights  # noqa: E402
from person002.capture_schema import BodyMeasurements, check_coordinate_system  # noqa: E402
from person002.fit_body_person002 import main as fit_main  # noqa: E402


class CoordinateSystemTests(unittest.TestCase):
    def test_check_coordinate_system_accepts_canonical_and_rejects_bad(self) -> None:
        # Build a canonical human-proportioned box: X in [-0.25, 0.25], Y in [0, 1.70], Z in [-0.12, 0.12]
        box = trimesh.creation.box(extents=[0.50, 1.70, 0.24])
        box.vertices[:, 1] -= float(box.vertices[:, 1].min())
        ok_res = check_coordinate_system(box)
        self.assertTrue(ok_res["ok"], ok_res["errors"])

        # Shift Y floor away from 0
        bad_y = box.copy()
        bad_y.vertices[:, 1] += 0.05
        self.assertFalse(check_coordinate_system(bad_y)["ok"])

        # Shift foot center off origin
        bad_xz = box.copy()
        bad_xz.vertices[:, 0] += 0.04
        self.assertFalse(check_coordinate_system(bad_xz)["ok"])

        # Inject NaN
        bad_nan = box.copy()
        bad_nan.vertices[0, 0] = np.nan
        self.assertFalse(check_coordinate_system(bad_nan)["ok"])

    @unittest.skipUnless(has_smplx_weights(), "SMPLX_NEUTRAL_2020.npz not available")
    def test_cli_fit_outputs_clean_canonical_glb(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "body_out"
            rc = fit_main(["--tech-verify-preset", "--output-dir", str(out_dir)])
            self.assertEqual(rc, 0)
            glb = out_dir / "body-fit.glb"
            self.assertTrue(glb.is_file())
            report_path = out_dir / "body-measurement-report.json"
            self.assertTrue(report_path.is_file())
            self.assertTrue((out_dir / "body-fit-params.json").is_file())
            self.assertTrue((out_dir / "body-fit-4views.png").is_file())

            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["schema_version"], 2)
            self.assertFalse(report["is_real_person_acceptance"])
            self.assertFalse(report["real_person_modeling_complete"])
            self.assertIn("plane_consistency_delta_mm", report)

            # Zero blocked Filament KHR extensions
            _, _, js, _ = read_glb(str(glb))
            self.assertEqual(find_extensions(js), [])

            reloaded = trimesh.load_mesh(str(glb), process=False)
            self.assertTrue(check_coordinate_system(reloaded)["ok"])

    @unittest.skipUnless(has_smplx_weights(), "SMPLX_NEUTRAL_2020.npz not available")
    def test_scanned_head_dir_missing_files_fails_explicitly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            empty_head = Path(tmp) / "missing_head"
            empty_head.mkdir()
            out_dir = Path(tmp) / "body_out"
            with self.assertRaises(FileNotFoundError):
                fit_main(
                    [
                        "--tech-verify-preset",
                        "--scanned-head-dir",
                        str(empty_head),
                        "--output-dir",
                        str(out_dir),
                    ]
                )


if __name__ == "__main__":
    unittest.main()
