"""Unit tests for V2.2 layered occlusion fixes, exterior filtering, vertical anchor alignment, and conflict grading."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

REPO_DIR = Path(__file__).resolve().parents[2]
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from reconstruction.garment_adaptation import adapt_garment_glb  # noqa: E402
from reconstruction.garment_adaptation.collision import (  # noqa: E402
    detect_and_resolve_collisions,
    extract_exterior_surface,
    measure_layered_interference,
)
from reconstruction.garment_adaptation.deformation import (  # noqa: E402
    BASE_BODY_HEIGHT_M,
    compute_vertical_anchor_shift,
)
from reconstruction.garment_adaptation.pipeline import (  # noqa: E402
    ADAPTATION_ALGO_VERSION,
    _evaluate_layer_compatibility,
    _pack_glb,
)


def _make_double_sided_cylinder_glb(y0: float, y1: float, r_out: float, thickness: float = 0.008, segs: int = 24, rings: int = 8) -> bytes:
    """Create a double-sided shell (outward outer wall + inward inner lining) mimicking top-002.glb."""
    verts, norms, idx = [], [], []
    for side, r, sgn in (("out", r_out, 1.0), ("in", r_out - thickness, -1.0)):
        base = len(verts)
        for ri in range(rings + 1):
            y = y0 + (y1 - y0) * (ri / rings)
            for si in range(segs):
                a = 2.0 * np.pi * si / segs
                cx, cz = np.cos(a), np.sin(a)
                verts.append([r * cx, y, r * cz])
                norms.append([sgn * cx, 0.0, sgn * cz])
        for ri in range(rings):
            for si in range(segs):
                sn = (si + 1) % segs
                p0, p1 = base + ri * segs + si, base + ri * segs + sn
                p2, p3 = base + (ri + 1) * segs + si, base + (ri + 1) * segs + sn
                if sgn > 0:
                    idx.extend([p0, p2, p1, p1, p2, p3])
                else:
                    idx.extend([p0, p1, p2, p1, p3, p2])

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
        "nodes": [{"name": "shell", "mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": pi, "NORMAL": ni}, "indices": ii}]}],
        "buffers": [{"byteLength": len(buf)}],
        "bufferViews": bvs,
        "accessors": accs,
    }
    return _pack_glb(gltf, buf)


def _make_single_cylinder_glb(y0: float, y1: float, r: float, segs: int = 24, rings: int = 10) -> bytes:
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
        "nodes": [{"name": "cyl", "mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": pi, "NORMAL": ni}, "indices": ii}]}],
        "buffers": [{"byteLength": len(buf)}],
        "bufferViews": bvs,
        "accessors": accs,
    }
    return _pack_glb(gltf, buf)


class TestV22LayeredOcclusion(unittest.TestCase):
    def test_extract_exterior_surface_drops_inner_lining(self):
        ang = np.linspace(0, 2 * np.pi, 32, endpoint=False)
        out_p = np.stack([0.16 * np.cos(ang), np.full_like(ang, 1.0), 0.16 * np.sin(ang)], axis=1)
        out_n = np.stack([np.cos(ang), np.zeros_like(ang), np.sin(ang)], axis=1)
        in_p = np.stack([0.15 * np.cos(ang), np.full_like(ang, 1.0), 0.15 * np.sin(ang)], axis=1)
        in_n = -out_n
        pts = np.vstack([out_p, in_p])
        nrm = np.vstack([out_n, in_n])
        ext_p, ext_n, mask = extract_exterior_surface(pts, nrm, np.array([0.0, 0.0]))
        self.assertEqual(len(ext_p), 32)
        self.assertEqual(int(mask.sum()), 32)
        self.assertTrue(np.allclose(np.linalg.norm(ext_p[:, [0, 2]], axis=1), 0.16, atol=1e-6))
        self.assertTrue(np.all(np.sum(ext_n * ext_p[:, [0, 1, 2]] * np.array([1.0, 0.0, 1.0]), axis=1) > 0))

    def test_collision_uses_exterior_surface_of_double_sided_inner(self):
        ang = np.linspace(0, 2 * np.pi, 32, endpoint=False)
        ys = np.linspace(0.90, 1.30, 9)
        grid_a, grid_y = np.meshgrid(ang, ys)
        ga, gy = grid_a.ravel(), grid_y.ravel()
        body_p = np.stack([0.14 * np.cos(ga), gy, 0.14 * np.sin(ga)], axis=1)
        body_n = np.stack([np.cos(ga), np.zeros_like(ga), np.sin(ga)], axis=1)
        # Double-sided inner shell (outer wall r=0.170, inner lining r=0.155)
        in_out_p = np.stack([0.170 * np.cos(ga), gy, 0.170 * np.sin(ga)], axis=1)
        in_in_p = np.stack([0.155 * np.cos(ga), gy, 0.155 * np.sin(ga)], axis=1)
        inner_p = np.vstack([in_out_p, in_in_p])
        inner_n = np.vstack([body_n, -body_n])
        # Outerwear sits inside the double-sided wall (r=0.158 < 0.170, closer to inward lining!)
        outer_p = np.stack([0.158 * np.cos(ga), gy, 0.158 * np.sin(ga)], axis=1)
        outer_n = body_n.copy()

        # Confirm bidirectional metric detects severe interference
        m = measure_layered_interference(outer_p, outer_n, inner_p, inner_n, body_center_xz=np.array([0.0, 0.0]))
        self.assertGreater(m["ext_outer_vs_inner_clip_rate"], 0.9)
        self.assertGreater(m["ext_inner_outside_outer_rate"], 0.9)

        # Confirm collision solver pushes outerwear outward beyond 0.170m instead of stalling!
        resolved, _, _, iters = detect_and_resolve_collisions(
            outer_p, outer_n, body_p, body_n,
            inner_garment_pts=inner_p, inner_garment_normals=inner_n,
            clearance_m=0.004, inner_clearance_m=0.003,
        )
        self.assertGreater(iters, 0)
        self.assertGreater(float(np.mean(np.linalg.norm(resolved[:, [0, 2]], axis=1))), 0.171)

    def test_vertical_anchor_shift_scales_with_body_height(self):
        base_bounds = (np.array([-0.2, 0.0, -0.15]), np.array([0.2, BASE_BODY_HEIGHT_M, 0.15]))
        self.assertAlmostEqual(compute_vertical_anchor_shift(1.427, base_bounds), 0.0, places=4)

        tall_bounds = (np.array([-0.2, 0.0, -0.15]), np.array([0.2, 1.8237, 0.15]))
        shift_l = compute_vertical_anchor_shift(1.427, tall_bounds)
        self.assertGreater(shift_l, 0.10)
        self.assertLessEqual(shift_l, 0.16)

        short_bounds = (np.array([-0.2, 0.0, -0.15]), np.array([0.2, 1.6533, 0.15]))
        shift_s = compute_vertical_anchor_shift(1.427, short_bounds)
        self.assertLess(shift_s, 0.0)
        self.assertGreaterEqual(shift_s, -0.10)

    def test_conflict_grading_uses_physical_cm_not_letters(self):
        # Even if caller labels outer "S" and inner "XL", if outer is physically larger -> compatible!
        lvl, reasons, action = _evaluate_layer_compatibility(
            outer_dims={"chest_cm": 118.0, "shoulder_cm": 50.0, "length_cm": 72.0},
            inner_dims={"chest_cm": 102.0, "shoulder_cm": 45.0, "length_cm": 68.0},
            layer_metrics={"ext_inner_outside_outer_rate": 0.005, "ext_outer_vs_inner_clip_rate": 0.005, "ext_inner_max_protrude_mm": 2.0},
        )
        self.assertEqual(lvl, "none")
        self.assertEqual(action, "render")
        self.assertEqual(reasons, [])

        # Physically smaller outer -> incompatible + keep_previous_and_prompt
        lvl2, reasons2, action2 = _evaluate_layer_compatibility(
            outer_dims={"chest_cm": 110.0, "shoulder_cm": 49.5, "length_cm": 69.0},
            inner_dims={"chest_cm": 115.0, "shoulder_cm": 50.0, "length_cm": 74.5},
            layer_metrics={"ext_inner_outside_outer_rate": 0.20, "ext_outer_vs_inner_clip_rate": 0.20, "ext_inner_max_protrude_mm": 22.0},
        )
        self.assertEqual(lvl2, "incompatible")
        self.assertEqual(action2, "keep_previous_and_prompt")
        self.assertGreaterEqual(len(reasons2), 2)

    def test_pipeline_reports_v22_fields_and_blocks_wild_inflation(self):
        body_glb = _make_single_cylinder_glb(0.0, 1.8237, 0.145)
        inner_glb = _make_double_sided_cylinder_glb(0.82, 1.48, 0.175, thickness=0.010)
        outer_glb = _make_single_cylinder_glb(0.82, 1.427, 0.160)
        body_meas = {"height_cm": 182.0, "chest_cm": 102.0, "waist_cm": 90.0, "hip_cm": 100.0, "shoulder_cm": 47.5}
        _, rep = adapt_garment_glb(
            outer_glb, body_glb,
            slot="outerwear",
            body_measurements=body_meas,
            target_size="M",
            target_size_chart={"chest_cm": 110.0, "shoulder_cm": 49.5, "length_cm": 69.0},
            reference_size_chart={"chest_cm": 110.0, "shoulder_cm": 49.5, "length_cm": 69.0},
            inner_garment_glb_bytes=inner_glb,
            inner_size_chart={"chest_cm": 115.0, "shoulder_cm": 50.0, "length_cm": 74.5},
        )
        self.assertEqual(rep.algo_version, ADAPTATION_ALGO_VERSION)
        self.assertEqual(rep.layer_conflict_level, "incompatible")
        self.assertEqual(rep.recommended_client_action, "keep_previous_and_prompt")
        self.assertEqual(rep.confidence_level, "low")
        self.assertGreater(rep.vertical_anchor_shift_mm, 100.0)
        self.assertIn("ext_outer_vs_inner_clip_rate", rep.layer_metrics)


if __name__ == "__main__":
    unittest.main()
