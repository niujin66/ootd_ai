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


if __name__ == "__main__":
    unittest.main()
