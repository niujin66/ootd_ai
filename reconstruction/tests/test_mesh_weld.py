# -*- coding: utf-8 -*-
"""mesh_weld / seam 门禁的单元测试。

覆盖：
  1. 未焊接的 UV 接缝顶点，焊接后应合并为同一位置，且面索引正确重映射；
  2. 被"拉开"的接缝（同组顶点位移 > 0.5 mm）必须被判失败；
  3. 正常（未撕裂）网格应通过；
  4. 退化面/重复面在 weld_mesh 中被清理。
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

RECON = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RECON))

from mesh_weld import (  # noqa: E402
    SEAM_GAP_LIMIT_MM,
    gather_glb_mesh,
    seam_drift_report,
    seam_report,
    weld_mesh,
    weld_positions,
)


def _quad_split_seam(tear: float = 0.0):
    """两个三角形共享一条边，但接缝处顶点重复（UV 拆分），可选地拉开 tear。"""
    V = np.array([
        [0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0],      # 面 A
        [0.0, 0.0, 0.0 + tear], [1.0, 0.0, 0.0 + tear], [0.0, 1.0, 0.0],  # 面 B（重复顶点）
    ], dtype=np.float64)
    F = np.array([[0, 1, 2], [3, 4, 5]], dtype=np.int64)
    return V, F


class TestWeldPositions(unittest.TestCase):
    def test_merges_duplicate_seam_vertices(self):
        V, F = _quad_split_seam()
        Vw, Fw, inv = weld_positions(V, F)
        self.assertEqual(len(Vw), 3)                      # 6 -> 3（三对重合点合并）
        self.assertTrue(all(0 <= i < 3 for i in Fw.ravel()))
        #  同一位置的两个原始顶点映射到同一索引
        self.assertEqual(inv[0], inv[3])
        self.assertEqual(inv[1], inv[4])
        self.assertEqual(inv[2], inv[5])

    def test_weld_mesh_drops_degenerate_and_duplicate_faces(self):
        V = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float64)
        F = np.array([[0, 1, 2], [1, 2, 0], [0, 0, 1]], dtype=np.int64)   # 重复面 + 退化面
        Vw, Fw, stats = weld_mesh(V, F)
        self.assertEqual(len(Fw), 1)
        self.assertEqual(stats["dropped_degenerate"], 1)
        self.assertEqual(stats["dropped_duplicate"], 1)


class TestSeamReport(unittest.TestCase):
    def test_clean_mesh_reports_zero_offset(self):
        V, F = _quad_split_seam(tear=0.0)
        rep = seam_report(V, F)
        self.assertEqual(rep["near_offset_max_mm"], 0.0)
        self.assertIsNone(rep["passed"])                 # 诊断口径不设 pass/fail
        self.assertEqual(rep["gate"], "diagnostic")

    def test_split_seam_counts_duplicates(self):
        V, F = _quad_split_seam(tear=0.0)
        rep = seam_report(V, F)
        self.assertGreaterEqual(rep["unwelded_pairs"], 2)   # glTF 拆顶点属正常
        self.assertEqual(rep["boundary_loops"], 2)

    def test_near_offset_measured(self):
        V, F = _quad_split_seam(tear=0.0004)    # 0.4 mm
        rep = seam_report(V, F)
        self.assertAlmostEqual(rep["near_offset_max_mm"], 0.4, places=2)


class TestSeamDrift(unittest.TestCase):
    def test_no_drift_passes(self):
        V, F = _quad_split_seam(tear=0.0)
        rep = seam_drift_report(V, V.copy(), F)      # 传未焊接数组，函数内部自行焊接分组
        self.assertTrue(rep["passed"])
        self.assertLess(rep["max_drift_mm"], SEAM_GAP_LIMIT_MM)
        self.assertGreaterEqual(rep["seam_groups"], 2)

    def test_tearing_operation_fails(self):
        """模拟"未焊接就平滑"：只把接缝一侧的顶点拉走 → 应判失败。"""
        V, F = _quad_split_seam(tear=0.0)
        moved = V.copy()
        moved[0] += np.array([0.002, 0.0, 0.0])          # 2 mm
        rep = seam_drift_report(V, moved, F)
        self.assertFalse(rep["passed"])
        self.assertGreaterEqual(rep["max_drift_mm"], 2.0)

    def test_vertex_count_change_fails(self):
        V, F = _quad_split_seam(tear=0.0)
        rep = seam_drift_report(V, V[:-1], F)
        self.assertFalse(rep["passed"])
        self.assertEqual(rep["reason"], "vertex_count_changed")


class TestGlbCli(unittest.TestCase):
    def test_seam_report_topology_fields_and_diagnostic_cli_exit_zero(self):
        import tempfile
        import trimesh
        from mesh_weld import main as weld_main

        # Closed box -> watertight=True, welded_boundary_loops=0, nonmanifold_edges=0
        box = trimesh.creation.box(extents=(0.5, 0.5, 0.5))
        rep_box = seam_report(box.vertices, box.faces)
        self.assertTrue(rep_box["is_watertight"])
        self.assertEqual(rep_box["welded_boundary_loops"], 0)
        self.assertEqual(rep_box["nonmanifold_edges"], 0)

        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "box.glb"
            box.export(str(p))
            rc = weld_main([str(p), "--quiet"])
            self.assertEqual(rc, 0)

    def test_cli_on_shared_model_if_present(self):
        glb = RECON.parent / "shared-models" / "fullbody-2dgs-v4" / "outer-001.glb"
        if not glb.is_file() or glb.stat().st_size < 1024 or glb.read_bytes()[:4] != b"glTF":
            self.skipTest("shared-models 未拉取（git lfs pull）")
        V, F = gather_glb_mesh(glb)
        self.assertGreater(len(V), 1000)
        rep = seam_report(V, F)
        self.assertGreaterEqual(rep["boundary_loops"], 0)
        self.assertGreaterEqual(rep["unwelded_pairs"], 0)
        self.assertIn("nonmanifold_edges", rep)
        self.assertIn("is_watertight", rep)


if __name__ == "__main__":
    unittest.main(verbosity=2)