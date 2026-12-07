"""Unit tests for canonicalizing and grafting 2DGS upperbody scans onto standing avatars."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

RECON_DIR = Path(__file__).resolve().parents[1]
if str(RECON_DIR) not in sys.path:
    sys.path.insert(0, str(RECON_DIR))

from graft_2dgs_upperbody_to_standing import (
    _build_uv_textured_neck_bridge,
    _smooth_crown_spikes,
    _subtle_dehaze_head_albedo,
    canonicalize_upperbody_scan,
    detect_collar_and_fit_to_person,
)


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

    def test_detect_collar_handles_light_knit_sweater_in_head_scan(self) -> None:
        # Synthetic close-up head + bare neck + light cream knit sweater at lower ~35%
        def _make_rings(y_lo: float, y_hi: float, n_rings: int = 64, n_seg: int = 24) -> np.ndarray:
            pts = []
            for yy in np.linspace(y_lo, y_hi, n_rings):
                # Narrow neck at [1.30, 1.42], wider shoulder/sweater below 1.30, head above 1.42
                if yy < 1.30:
                    r = 0.22
                elif yy < 1.42:
                    r = 0.075
                else:
                    r = 0.105
                for th in np.linspace(0.0, 2.0 * np.pi, n_seg, endpoint=False):
                    pts.append([r * np.cos(th), yy, r * np.sin(th)])
            return np.array(pts, dtype=np.float64)

        V_scan = _make_rings(1.10, 1.68)
        V_person = _make_rings(0.0, 1.68, n_rings=96)
        tex = np.zeros((100, 32, 3), dtype=np.float64)
        tex[:70, :, :] = [188, 148, 122]  # warm facial/neck skin (UV v > 0.30)
        tex[70:, :, :] = [212, 204, 192]  # cream sweater collar (UV v <= 0.30)
        uv = np.column_stack([
            np.full(len(V_scan), 0.5),
            np.clip((V_scan[:, 1] - 1.10) / 0.58, 0.0, 1.0),
        ])

        V_aligned, y_bot, _ = detect_collar_and_fit_to_person(V_scan, uv, tex, V_person)
        # Bare neck cut must sit safely above the cream knit collar and fit standing neck bounds
        self.assertGreaterEqual(y_bot, 1.42)
        self.assertLessEqual(y_bot, 1.445)
        self.assertGreater(float(V_aligned[:, 1].max()), 1.65)

    def test_canonicalize_uses_camera_poses_and_anchors_when_provided(self) -> None:
        # Wide close-up head+shoulders where shoulder width (+Z raw, 0.80 span) exceeds head height (+X raw, 0.30 span)
        rng = np.random.default_rng(19)
        pts = np.column_stack([
            rng.uniform(-0.15, 0.15, 120),  # actual UP is +X in raw world frame!
            rng.uniform(-0.20, 0.20, 120),  # actual FRONT is +Y in raw world frame!
            rng.uniform(-0.40, 0.40, 120),  # actual LATERAL is Z in raw world frame!
        ])
        uv = np.full((len(pts), 2), 0.5)
        tex = np.full((16, 16, 3), 150.0)

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            # In OpenCV world-to-camera, R_ref maps raw world -> cam (cam +X right=-Z_raw, cam +Y down=-X_raw, cam +Z fwd=-Y_raw)
            R_ref = np.array([
                [0.0, 0.0, -1.0],
                [-1.0, 0.0, 0.0],
                [0.0, -1.0, 0.0],
            ])
            # cam center C = -R^T @ t = [0, +2.0, 0] (in front along +Y_raw) -> t = -R @ C = [0, 0, +2.0]
            t_ref = np.array([0.0, 0.0, 2.0])
            poses_p = td / "refined_poses.json"
            anc_p = td / "auto_anchors.json"
            poses_p.write_text(json.dumps({"frame-00000": {"R_refined": R_ref.tolist(), "t_refined": t_ref.tolist()}}), encoding="utf-8")
            anc_p.write_text(json.dumps({"ref_stem": "frame-00000"}), encoding="utf-8")

            v_c, R_c = canonicalize_upperbody_scan(pts, uv, tex, refined_poses_path=poses_p, anchors_json_path=anc_p)
            self.assertAlmostEqual(float(np.linalg.det(R_c)), 1.0, places=5)
            # Short raw X axis must map to Y (up), Y axis to Z (front), wide Z axis to X (lateral)
            ext = v_c.max(axis=0) - v_c.min(axis=0)
            self.assertGreater(float(ext[0]), 0.65)
            self.assertLess(float(ext[1]), 0.35)

    def test_uv_textured_neck_bridge_2d_gradient_and_no_wrap_stretching(self) -> None:
        def _open_cyl(y0: float, y1: float, n_seg: int = 24) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
            thetas = np.linspace(0.0, 2.0 * np.pi, n_seg, endpoint=False)
            r = 0.058
            v_lo = np.column_stack([r * np.cos(thetas), np.full(n_seg, y0), r * np.sin(thetas)])
            v_hi = np.column_stack([r * np.cos(thetas), np.full(n_seg, y1), r * np.sin(thetas)])
            verts = np.vstack([v_lo, v_hi])
            faces = []
            for i in range(n_seg):
                j = (i + 1) % n_seg
                faces.append([i, j, n_seg + j])
                faces.append([i, n_seg + j, n_seg + i])
            uv = np.column_stack([
                np.concatenate([np.full(n_seg, 0.12), np.full(n_seg, 0.14)]),
                np.concatenate([np.full(n_seg, 0.12), np.full(n_seg, 0.14)]),
            ])
            return verts, np.array(faces, dtype=np.int64), uv

        V_b, F_b, uv_b = _open_cyl(1.38, 1.415)
        V_h, F_h, uv_h = _open_cyl(1.428, 1.47)
        body_tex = np.full((256, 256, 3), 140.0, dtype=np.float64)
        body_tex[:, :, 0] = 155.0
        body_tex[:, :, 1] = 115.0
        body_tex[:, :, 2] = 92.0
        head_tex = np.full((128, 128, 3), 205.0, dtype=np.float64)
        head_tex[:, :, 0] = 212.0
        head_tex[:, :, 1] = 172.0
        head_tex[:, :, 2] = 148.0

        V_m, F_m, uv_m, tex_m = _build_uv_textured_neck_bridge(
            V_b,
            F_b,
            uv_b,
            body_tex,
            V_h,
            F_h,
            skin_rgb=np.array([185.0, 145.0, 120.0]),
            y_body_top=1.415,
            y_head_bot=1.428,
            uv_head=uv_h,
            head_tex_rgb=head_tex,
        )
        uv_bridge = uv_m[len(V_b):]
        self.assertGreater(float(np.ptp(uv_bridge[:, 0])), 0.10)
        self.assertGreater(float(np.ptp(uv_bridge[:, 1])), 0.10)

        f_bridge = F_m[len(F_b):]
        u_spans = np.ptp(uv_m[f_bridge, 0], axis=1)
        self.assertLess(float(u_spans.max()), 0.25)

        th, tw = tex_m.shape[:2]
        top_uv = uv_bridge[V_m[len(V_b):, 1] > 1.426]
        bot_uv = uv_bridge[V_m[len(V_b):, 1] < 1.417]
        tx_t = np.clip(np.rint(top_uv[:, 0] * (tw - 1)).astype(int), 0, tw - 1)
        ty_t = np.clip(np.rint((1.0 - top_uv[:, 1]) * (th - 1)).astype(int), 0, th - 1)
        tx_b = np.clip(np.rint(bot_uv[:, 0] * (tw - 1)).astype(int), 0, tw - 1)
        ty_b = np.clip(np.rint((1.0 - bot_uv[:, 1]) * (th - 1)).astype(int), 0, th - 1)
        self.assertGreater(float(tex_m[ty_t, tx_t, 0].mean()), float(tex_m[ty_b, tx_b, 0].mean()) + 20.0)

        # Verify anatomical neck bridge mid-waist tapering & anterior throat hollowing (not a rigid cylinder)
        v_bridge = V_m[len(V_b):]
        mid_m = (v_bridge[:, 1] > 1.419) & (v_bridge[:, 1] < 1.424)
        mid_rad = np.hypot(v_bridge[mid_m, 0], v_bridge[mid_m, 2])
        self.assertLess(float(np.median(mid_rad)), 0.057)
        throat_m = mid_m & (v_bridge[:, 2] > 0.03)
        self.assertLess(float(np.median(np.hypot(v_bridge[throat_m, 0], v_bridge[throat_m, 2]))), 0.0555)

    def test_smooth_crown_spikes_preserves_uv_seam_welding(self) -> None:
        # Left & right patches sharing a UV seam along x=0 with duplicate vertex indices
        V = np.array([
            [-0.03, 1.66, 0.00],  # 0 left
            [0.00, 1.685, 0.00],  # 1 seam spike A
            [0.00, 1.66, 0.03],   # 2 seam front A
            [0.03, 1.66, 0.00],   # 3 right
            [0.00, 1.685, 0.00],  # 4 seam spike B (coincident with 1)
            [0.00, 1.66, 0.03],   # 5 seam front B (coincident with 2)
        ], dtype=np.float64)
        F = np.array([[0, 2, 1], [4, 5, 3]], dtype=np.int64)
        V_out = _smooth_crown_spikes(V, F, crown_band_m=0.03, iters=3)
        # Coincident seam pairs must remain welded (0.0 gap) and spike height must smooth downward
        self.assertLess(float(np.linalg.norm(V_out[1] - V_out[4])), 1e-12)
        self.assertLess(float(np.linalg.norm(V_out[2] - V_out[5])), 1e-12)
        self.assertLess(float(V_out[1, 1]), 1.685)


if __name__ == "__main__":
    unittest.main()
