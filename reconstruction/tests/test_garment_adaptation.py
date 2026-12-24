"""Unit tests for lightweight regional garment adaptation and unified clipping metrics."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

REPO_DIR = Path(__file__).resolve().parents[2]
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from reconstruction.garment_adaptation import (
    adapt_garment_glb,
    apply_regional_deformation,
    build_deformation_plan,
    compute_region_weights,
    compute_welded_normals,
    detect_and_resolve_collisions,
)
from reconstruction.garment_adaptation.pipeline import _pack_glb


def _make_cylinder_glb(y0: float, y1: float, r: float, segs: int = 16, rings: int = 10) -> bytes:
    verts, norms, idx = [], [], []
    for ri in range(rings + 1):
        y = y0 + (y1 - y0) * (ri / rings)
        for si in range(segs):
            a = 2.0 * np.pi * si / segs
            cx, cz = np.cos(a), np.sin(a)
            verts.append([r * cx, y, r * cz])
            norms.append([cx, 0.0, cz])
    for ri in range(rings):
        for si in range(segs):
            sn = (si + 1) % segs
            p0, p1 = ri * segs + si, ri * segs + sn
            p2, p3 = (ri + 1) * segs + si, (ri + 1) * segs + sn
            idx.extend([p0, p2, p1, p1, p2, p3])
    pos = np.asarray(verts, dtype=np.float32)
    nrm = np.asarray(norms, dtype=np.float32)
    faces = np.asarray(idx, dtype=np.uint32)
    buf = bytearray()
    bvs, accs = [], []

    def push(arr, target, ctype, atype):
        while len(buf) % 4:
            buf.append(0)
        off = len(buf)
        raw = arr.tobytes()
        buf.extend(raw)
        bvs.append({"buffer": 0, "byteOffset": off, "byteLength": len(raw), "target": target})
        acc = {"bufferView": len(bvs) - 1, "componentType": ctype, "count": int(arr.shape[0]), "type": atype}
        if atype == "VEC3":
            acc["min"] = [float(x) for x in arr.min(axis=0)]
            acc["max"] = [float(x) for x in arr.max(axis=0)]
        accs.append(acc)
        return len(accs) - 1

    pi = push(pos, 34962, 5126, "VEC3")
    ni = push(nrm, 34962, 5126, "VEC3")
    ii = push(faces, 34963, 5125, "SCALAR")
    gltf = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": "mesh", "mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": pi, "NORMAL": ni}, "indices": ii}]}],
        "buffers": [{"byteLength": len(buf)}],
        "bufferViews": bvs,
        "accessors": accs,
    }
    return _pack_glb(gltf, buf)


class TestGarmentAdaptation(unittest.TestCase):
    def test_region_weights_sum_to_one(self):
        rng = np.random.default_rng(7)
        pts = rng.uniform([-0.3, 0.2, -0.15], [0.3, 1.5, 0.15], size=(200, 3))
        bounds = (np.array([-0.25, 0.0, -0.15]), np.array([0.25, 1.72, 0.15]))
        for slot in ("inner_top", "outerwear", "bottom"):
            names, weights = compute_region_weights(pts, bounds, slot)
            self.assertEqual(weights.shape, (200, len(names)))
            self.assertTrue(np.allclose(weights.sum(axis=1), 1.0, atol=1e-6))
            self.assertTrue(np.all(weights >= 0.0))

    def test_size_difference_and_tight_warning(self):
        body_glb = _make_cylinder_glb(0.0, 1.72, 0.14)
        garment_glb = _make_cylinder_glb(0.85, 1.48, 0.148)
        body_meas = {"height_cm": 175.0, "chest_cm": 100.0, "waist_cm": 84.0, "hip_cm": 98.0, "shoulder_cm": 46.0}
        chart = {
            "S": {"chest_cm": 90.0, "shoulder_cm": 42.0, "length_cm": 64.0},
            "M": {"chest_cm": 100.0, "shoulder_cm": 45.0, "length_cm": 68.0},
            "XL": {"chest_cm": 116.0, "shoulder_cm": 50.0, "length_cm": 74.0},
        }
        _, rep_s = adapt_garment_glb(
            garment_glb, body_glb, slot="inner_top", body_measurements=body_meas,
            target_size="S", target_size_chart=chart["S"], reference_size_chart=chart["M"], size_chart_all=chart,
        )
        _, rep_xl = adapt_garment_glb(
            garment_glb, body_glb, slot="inner_top", body_measurements=body_meas,
            target_size="XL", target_size_chart=chart["XL"], reference_size_chart=chart["M"], size_chart_all=chart,
        )
        self.assertTrue(rep_s.fit_warnings)
        self.assertEqual(rep_s.confidence_level, "low")
        self.assertEqual(rep_s.recommended_alternative, "M")
        self.assertEqual(rep_xl.fit_warnings, [])
        self.assertTrue(rep_xl.quality["all_finite"])
        self.assertTrue(rep_xl.quality["vertex_count_preserved"])

    def test_collision_resolution_reduces_penetration(self):
        # Slightly smaller cylinder garment penetrating body cylinder
        ang = np.linspace(0, 2 * np.pi, 32, endpoint=False)
        b_pts = np.stack([0.15 * np.cos(ang), np.full_like(ang, 1.0), 0.15 * np.sin(ang)], axis=1)
        b_nrm = np.stack([np.cos(ang), np.zeros_like(ang), np.sin(ang)], axis=1)
        g_pts = np.stack([0.145 * np.cos(ang), np.full_like(ang, 1.0), 0.145 * np.sin(ang)], axis=1)
        g_nrm = b_nrm.copy()

        resolved, before, after, iters = detect_and_resolve_collisions(g_pts, g_nrm, b_pts, b_nrm, clearance_m=0.004)
        self.assertGreater(iters, 0)
        self.assertGreater(before.outer_surface_visible_clip_rate, 0.9)
        self.assertLess(after.outer_surface_visible_clip_rate, before.outer_surface_visible_clip_rate)
        self.assertGreater(np.mean(np.linalg.norm(resolved[:, [0, 2]], axis=1)), 0.148)

    def test_welded_normals_match_across_uv_seam(self):
        # Two triangles sharing edge (0,1,0)-(0,0,0) with split UV seam vertices
        verts = np.array([
            [0.0, 0.0, 0.0],
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 0.0],  # duplicate of vertex 0
            [0.0, 1.0, 0.0],  # duplicate of vertex 2
            [-1.0, 0.0, 0.5],
        ], dtype=np.float64)
        faces = np.array([[0, 1, 2], [3, 4, 5]], dtype=np.int64)
        nrm = compute_welded_normals(verts, faces)
        self.assertTrue(np.allclose(nrm[0], nrm[3], atol=1e-6))
        self.assertTrue(np.allclose(nrm[2], nrm[4], atol=1e-6))

    def test_v21_final_glb_remeasure_matches_report_and_ablation(self):
        from reconstruction.garment_adaptation.pipeline import _extract_reference_surface
        from reconstruction.garment_adaptation.collision import measure_signed_distance_metrics

        body_glb = _make_cylinder_glb(0.0, 1.72, 0.145)
        garment_glb = _make_cylinder_glb(0.85, 1.48, 0.150)
        body_meas = {"height_cm": 175.0, "chest_cm": 96.0, "waist_cm": 80.0, "hip_cm": 95.0, "shoulder_cm": 45.0}
        chart = {
            "S": {"chest_cm": 88.0, "shoulder_cm": 42.0, "length_cm": 64.0},
            "M": {"chest_cm": 98.0, "shoulder_cm": 45.0, "length_cm": 68.0},
            "L": {"chest_cm": 108.0, "shoulder_cm": 48.0, "length_cm": 72.0},
        }
        bpts, bnrm, _ = _extract_reference_surface(body_glb)
        out_e, rep_e = adapt_garment_glb(
            garment_glb, body_glb, slot="inner_top", body_measurements=body_meas,
            target_size="L", target_size_chart=chart["L"], reference_size_chart=chart["M"],
            size_chart_all=chart, ablation_mode="E", reparse_final=True,
        )
        gpts, gnrm, _ = _extract_reference_surface(out_e)
        reparsed = measure_signed_distance_metrics(gpts, gnrm, bpts, bnrm)
        self.assertAlmostEqual(
            rep_e.collision_final["outer_surface_visible_clip_rate"],
            reparsed.outer_surface_visible_clip_rate,
            places=4,
        )
        self.assertEqual(rep_e.collision_after, rep_e.collision_final)
        self.assertEqual(rep_e.quality["seam_exceed_05mm_count"], 0)
        self.assertTrue(len(rep_e.geometry_digest) == 24)

        # Ensure incompatible negative-ease size preserves warning and category
        _, rep_s = adapt_garment_glb(
            garment_glb, body_glb, slot="inner_top", body_measurements=body_meas,
            target_size="S", target_size_chart=chart["S"], reference_size_chart=chart["M"],
            size_chart_all=chart, ablation_mode="E",
        )
        self.assertEqual(rep_s.fit_category, "incompatible")
        self.assertTrue(len(rep_s.fit_warnings) > 0)

        # Ablation modes A..E all produce valid outputs deterministically
        for m in ("A", "B", "C", "D", "E"):
            ob, rm = adapt_garment_glb(
                garment_glb, body_glb, slot="inner_top", body_measurements=body_meas,
                target_size="L", target_size_chart=chart["L"], reference_size_chart=chart["M"],
                size_chart_all=chart, ablation_mode=m,
            )
            self.assertEqual(ob[:4], b"glTF")
            self.assertTrue(rm.quality["all_finite"])


if __name__ == "__main__":
    unittest.main()
