# -*- coding: utf-8 -*-
"""UV 接缝闭合门禁（fullbody-2dgs-v5 目标1）正反样例测试。

覆盖：
- 闭合几何（盒体）不应误报；
- 两块边界完全重合的网格（正常 UV 拆点）应通过；
- 两块本应缝合却被拉开的网格（未焊接接缝）必须被判失败；
- 孤立漂浮面、退化面必须被标记。
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import trimesh

_SERVER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SERVER_DIR not in sys.path:
    sys.path.insert(0, _SERVER_DIR)

from asset_validation import _check_uv_seams, validate_package  # noqa: E402


def _grid(offset_x=0.0, n=6, size=1.0, z=0.0):
    """生成一张平面网格补丁，x∈[offset_x, offset_x+size]，y∈[0,size]。"""
    xs = np.linspace(0.0, size, n + 1)
    ys = np.linspace(0.0, size, n + 1)
    verts = [[offset_x + x, y, z] for y in ys for x in xs]
    verts = np.array(verts, dtype=float)

    def vid(i, j):  # i 沿 x，j 沿 y
        return j * (n + 1) + i

    faces = []
    for j in range(n):
        for i in range(n):
            a, b, c, d = vid(i, j), vid(i + 1, j), vid(i + 1, j + 1), vid(i, j + 1)
            faces.append([a, b, c])
            faces.append([a, c, d])
    return trimesh.Trimesh(vertices=verts, faces=np.array(faces), process=False)


class GarmentClearanceMetricUnit(unittest.TestCase):
    def _wall_body(self, with_back=False):
        front = _grid(offset_x=0.0, n=6, size=1.0, z=0.0)
        if not with_back:
            return front
        back = _grid(offset_x=0.0, n=6, size=1.0, z=-0.20)
        back.faces = back.faces[:, [0, 2, 1]]
        return trimesh.util.concatenate([front, back])

    def _inward(self, offset_x=0.0, n=6, size=1.0, z=0.0):
        patch = _grid(offset_x=offset_x, n=n, size=size, z=z)
        patch.faces = patch.faces[:, [0, 2, 1]]
        return patch

    def test_signed_distance_uses_nearest_triangle_not_vertex_projection(self):
        from asset_validation import _closest_body_surface_distance

        body = _grid(offset_x=0.0, n=4, size=1.0, z=0.0)
        points = np.array([[0.5, 0.5, 0.004], [0.5, 0.5, -0.004]], dtype=float)
        signed, closest, outward = _closest_body_surface_distance(
            points, np.asarray(body.vertices), np.asarray(body.faces)
        )
        self.assertAlmostEqual(float(signed[0]), 0.004, places=6)
        self.assertAlmostEqual(float(signed[1]), -0.004, places=6)
        np.testing.assert_allclose(closest, [[0.5, 0.5, 0.0], [0.5, 0.5, 0.0]], atol=1e-9)
        np.testing.assert_allclose(outward, [[0.0, 0.0, 1.0], [0.0, 0.0, 1.0]], atol=1e-9)

    def test_closed_inverted_body_is_reoriented_before_signing(self):
        from asset_validation import _closest_body_surface_distance

        body = trimesh.creation.icosphere(subdivisions=2, radius=0.5)
        inverted = np.asarray(body.faces)[:, [0, 2, 1]]
        points = np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 0.55]], dtype=float)
        signed, _, _ = _closest_body_surface_distance(
            points, np.asarray(body.vertices), inverted
        )
        self.assertLess(float(signed[0]), 0.0)
        self.assertGreater(float(signed[1]), 0.0)

    def test_inner_lining_is_not_counted_when_outer_surface_is_clear(self):
        from asset_validation import _check_garment_body_clearance

        body = self._wall_body(with_back=True)
        outer = _grid(offset_x=0.0, n=6, size=1.0, z=0.004)  # outward, +4 mm
        inner = self._inward(offset_x=0.0, n=6, size=1.0, z=-0.003)  # lining, -3 mm
        garment = trimesh.util.concatenate([outer, inner])
        result = _check_garment_body_clearance(body, garment)
        self.assertTrue(result["available"])
        self.assertTrue(result["outward_filter_applied"])
        self.assertEqual(result["evaluated_vertices"], 49)
        self.assertEqual(result["outward_excluded_vertices"], 49)
        self.assertEqual(result["clipping_ratio"], 0.0)
        self.assertEqual(result["raw_clipping_ratio"], 0.5)
        self.assertGreaterEqual(result["min_signed_clearance_mm"], 3.9)

    def test_true_outer_penetration_is_still_blocked(self):
        from asset_validation import _check_garment_body_clearance

        body = self._wall_body(with_back=True)
        outer = _grid(offset_x=0.0, n=6, size=1.0, z=-0.004)  # outward-facing, 4 mm inside
        inner = self._inward(offset_x=0.0, n=6, size=1.0, z=-0.006)
        garment = trimesh.util.concatenate([outer, inner])
        result = _check_garment_body_clearance(body, garment)
        self.assertTrue(result["outward_filter_applied"])
        self.assertEqual(result["clipping_ratio"], 1.0)
        self.assertLessEqual(result["min_signed_clearance_mm"], -3.9)

    def test_flipped_garment_falls_back_to_unfiltered_check(self):
        from asset_validation import _check_garment_body_clearance

        body = self._wall_body()
        flipped = self._inward(offset_x=0.0, n=4, size=1.0, z=-0.004)
        result = _check_garment_body_clearance(body, flipped)
        self.assertFalse(result["outward_filter_applied"])
        self.assertEqual(result["evaluated_vertices"], result["sampled_vertices"])
        self.assertEqual(result["clipping_ratio"], 1.0)

    def test_under_half_outward_samples_disables_filter(self):
        from asset_validation import _check_garment_body_clearance

        body = self._wall_body()
        clear_part = _grid(offset_x=0.0, n=2, size=1.0, z=0.004)  # 9 outward vertices
        deep_part = self._inward(offset_x=0.0, n=6, size=1.0, z=-0.004)  # 49 inward vertices
        garment = trimesh.util.concatenate([clear_part, deep_part])
        result = _check_garment_body_clearance(body, garment)
        self.assertFalse(result["outward_filter_applied"])
        self.assertEqual(result["evaluated_vertices"], 58)
        self.assertGreater(result["clipping_ratio"], 0.8)
        self.assertEqual(result["clipping_ratio"], result["raw_clipping_ratio"])

    def test_measurement_failure_is_reported_and_blocks_package(self):
        from unittest.mock import patch

        import asset_validation
        from asset_validation import _check_garment_body_clearance

        body = self._wall_body()
        garment = _grid(offset_x=0.0, n=4, size=1.0, z=0.004)
        with patch.object(
            asset_validation,
            "_closest_body_surface_distance",
            side_effect=ValueError("simulated failure"),
        ):
            direct = _check_garment_body_clearance(body, garment)
        self.assertFalse(direct["available"])
        self.assertIn("simulated failure", direct["distance_error"])

        person = trimesh.creation.icosphere(subdivisions=2, radius=0.50)
        outer = trimesh.creation.icosphere(subdivisions=2, radius=0.55)
        with tempfile.TemporaryDirectory() as td:
            _write_package(Path(td), outer, person)
            with patch.object(
                asset_validation,
                "_closest_body_surface_distance",
                side_effect=ValueError("simulated failure"),
            ):
                report = validate_package(td, expected_garments=1, seam_strict=True)
        self.assertFalse(report.ok)
        self.assertTrue(any("穿模测量失败" in error for error in report.errors), msg=str(report.errors))


class UvSeamGateUnit(unittest.TestCase):
    def test_closed_box_has_no_open_seam(self):
        box = trimesh.creation.box(extents=(1, 1, 1))
        rec, errs = _check_uv_seams(box)
        self.assertEqual(rec["open_seam_pairs"], 0)
        self.assertEqual(rec["seam_max_gap_mm"], 0.0)
        self.assertEqual(errs, [])

    def test_welded_two_patches_pass(self):
        a = _grid(offset_x=0.0)
        b = _grid(offset_x=1.0)  # 与 a 在 x=1 处边对边重合，缝隙 0
        merged = trimesh.util.concatenate([a, b])
        rec, errs = _check_uv_seams(merged)
        self.assertEqual(rec["open_seam_pairs"], 0, msg=str(rec))
        self.assertEqual(errs, [])

    def test_torn_two_patches_fail(self):
        a = _grid(offset_x=0.0)
        b = _grid(offset_x=1.0 + 1.0e-3)  # 本应缝合却被拉开 1.0 mm
        merged = trimesh.util.concatenate([a, b])
        rec, errs = _check_uv_seams(merged)
        self.assertGreater(rec["open_seam_pairs"], 0, msg=str(rec))
        self.assertGreater(rec["seam_max_gap_mm"], 0.5, msg=str(rec))
        self.assertTrue(errs)

    def test_orphan_face_flagged(self):
        lone = trimesh.Trimesh(
            vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0]], faces=[[0, 1, 2]], process=False
        )
        rec, errs = _check_uv_seams(lone)
        self.assertEqual(rec["orphan_faces"], 1)
        self.assertTrue(errs)

    def test_degenerate_face_flagged(self):
        deg = trimesh.Trimesh(
            vertices=[[0, 0, 0], [1, 0, 0], [2, 0, 0]], faces=[[0, 1, 2]], process=False
        )
        rec, errs = _check_uv_seams(deg)
        self.assertGreaterEqual(rec["degenerate_faces"], 1)
        self.assertTrue(errs)


def _write_package(root: Path, garment_mesh, person_mesh):
    root.mkdir(parents=True, exist_ok=True)
    person_mesh.export(str(root / "person-001.glb"))
    garment_mesh.export(str(root / "top-001.glb"))
    manifest = {
        "schema_version": 1,
        "person_id": "person-001",
        "catalog_version": "uv-seam-test",
        "pose_id": "standing-001",
        "assets": [
            {
                "asset_type": "person",
                "asset_id": "person-001",
                "relative_file": "person-001.glb",
                "source": "test",
                "slot": "body",
                "layer": 0,
                "covers_slots": [],
            },
            {
                "asset_type": "garment",
                "asset_id": "top-001",
                "relative_file": "top-001.glb",
                "source": "test",
                "display_name": "测试上衣",
                "available": True,
                "tags": ["white"],
                "slot": "inner_top",
                "layer": 1,
                "covers_slots": [],
            },
        ],
    }
    (root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")


class UvSeamGateIntegration(unittest.TestCase):
    def test_welded_package_valid(self):
        garment = trimesh.util.concatenate([_grid(offset_x=0.0), _grid(offset_x=1.0)])
        person = trimesh.creation.box(extents=(1, 1, 1))
        with tempfile.TemporaryDirectory() as td:
            _write_package(Path(td), garment, person)
            report = validate_package(td, expected_garments=1)
        self.assertTrue(report.ok, msg=str(report.errors))

    def test_torn_package_rejected(self):
        garment = trimesh.util.concatenate([_grid(offset_x=0.0), _grid(offset_x=1.0 + 1.0e-3)])
        person = trimesh.creation.box(extents=(1, 1, 1))
        with tempfile.TemporaryDirectory() as td:
            _write_package(Path(td), garment, person)
            report = validate_package(td, expected_garments=1, seam_strict=True)
        self.assertFalse(report.ok)
        self.assertTrue(any("接缝" in e for e in report.errors), msg=str(report.errors))

    def test_nonmanifold_uv_clearance_and_head_fused_gates(self):
        from asset_validation import (
            _check_garment_body_clearance,
            _check_geometry,
            inspect_head_and_fused_pair,
        )

        # 3 triangles sharing one edge -> nonmanifold_edges == 1
        nm = trimesh.Trimesh(
            vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1], [0, -1, 0]],
            faces=[[0, 1, 2], [0, 1, 3], [0, 1, 4]],
            process=False,
        )
        geom_nm, errs_nm, _ = _check_geometry(nm, seam_strict=True)
        self.assertEqual(geom_nm["nonmanifold_edges"], 1)
        self.assertFalse(geom_nm["is_watertight"])
        self.assertTrue(any("非流形" in e for e in errs_nm))

        # Invalid NaN UV flagged
        box = trimesh.creation.box(extents=(1, 1, 1))
        uv = np.zeros((len(box.vertices), 2), dtype=float)
        uv[0, 0] = np.nan
        box.visual = trimesh.visual.TextureVisuals(uv=uv)
        geom_uv, errs_uv, _ = _check_geometry(box, seam_strict=True)
        self.assertEqual(geom_uv["uv_invalid_count"], 1)
        self.assertTrue(any("异常 UV" in e for e in errs_uv))

        # Signed clearance: outer sphere (r=0.55) vs body sphere (r=0.50) -> 0% clip; inner (r=0.45) -> 100% clip
        body = trimesh.creation.icosphere(subdivisions=2, radius=0.50)
        outer = trimesh.creation.icosphere(subdivisions=2, radius=0.55)
        inner = trimesh.creation.icosphere(subdivisions=2, radius=0.45)
        c_out = _check_garment_body_clearance(body, outer)
        c_in = _check_garment_body_clearance(body, inner)
        self.assertEqual(c_out["clipping_ratio"], 0.0)
        self.assertGreater(c_in["clipping_ratio"], 0.8)

        # Same-facing & double-walled Solidify anti-false-clipping tests:
        # 1) Opposite crease wall 3mm away must remain >= 0 clearance (0% false clipping)
        patch_front = _grid(offset_x=0.0, n=6, size=1.0, z=0.0)        # normal +Z
        patch_opp = _grid(offset_x=0.0, n=6, size=1.0, z=0.009)        # inverted face normal -Z at +9mm
        patch_opp.faces = patch_opp.faces[:, [0, 2, 1]]
        two_wall_body = trimesh.util.concatenate([patch_front, patch_opp])
        garment_out = _grid(offset_x=0.0, n=6, size=1.0, z=0.006)      # 6mm outside front, 3mm outside opp wall
        c_wall = _check_garment_body_clearance(two_wall_body, garment_out)
        self.assertEqual(c_wall["clipping_ratio"], 0.0)
        self.assertGreaterEqual(c_wall["median_signed_clearance_mm"], 2.9)

        # 2) Double-walled Solidify garment above a torso wall must not match opposite torso side
        torso_front = _grid(offset_x=0.0, n=6, size=1.0, z=0.0)        # normal +Z
        torso_back = _grid(offset_x=0.0, n=6, size=1.0, z=-0.20)        # normal -Z (20cm away)
        torso_back.faces = torso_back.faces[:, [0, 2, 1]]
        torso = trimesh.util.concatenate([torso_front, torso_back])
        solidify_outer = _grid(offset_x=0.0, n=6, size=1.0, z=0.006)   # normal +Z
        solidify_inner = _grid(offset_x=0.0, n=6, size=1.0, z=0.003)   # normal -Z (inner lining)
        solidify_inner.faces = solidify_inner.faces[:, [0, 2, 1]]
        solidify_shell = trimesh.util.concatenate([solidify_outer, solidify_inner])
        c_sol = _check_garment_body_clearance(torso, solidify_shell)
        self.assertEqual(c_sol["clipping_ratio"], 0.0)
        self.assertGreaterEqual(c_sol["min_signed_clearance_mm"], 2.9)

        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            head_p = p / "head_scan.glb"
            fused_p = p / "fused.glb"
            trimesh.creation.box(extents=(0.2, 0.2, 0.2)).export(str(head_p))
            body.export(str(fused_p))
            pair = inspect_head_and_fused_pair(head_p, fused_p)
            self.assertTrue(pair["head_scan"]["is_watertight"])
            self.assertTrue(pair["fused_person"]["is_watertight"])
            self.assertTrue(pair["manual_visual_acceptance_required"])

            # Strict package validation blocks heavy clipping + reports automated_gate_passed
            _write_package(p / "pkg", inner, body)
            rep = validate_package(p / "pkg", expected_garments=1, seam_strict=True)
            rep_dict = rep.as_dict()
            self.assertFalse(rep_dict["automated_gate_passed"])
            self.assertTrue(rep_dict["manual_visual_acceptance_required"])
            self.assertTrue(any("穿模" in e for e in rep.errors))


if __name__ == "__main__":
    unittest.main()
