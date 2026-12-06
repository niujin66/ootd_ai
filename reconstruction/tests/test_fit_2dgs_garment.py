"""Unit tests for 2DGS garment canonicalization and collision-free avatar fitting."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

import cv2
import numpy as np
from PIL import Image
import trimesh
from trimesh.visual.material import PBRMaterial

RECON_DIR = Path(__file__).resolve().parents[1]
if str(RECON_DIR) not in sys.path:
    sys.path.insert(0, str(RECON_DIR))

from fit_2dgs_garment_to_avatar import (
    _enforce_surface_clearance,
    _taubin_smooth_vertices,
    canonicalize_garment_frame,
    extract_tshirt_from_upperbody_scan,
    project_real_hoodie_onto_outerwear,
)


class TestFit2dgsGarment(unittest.TestCase):
    def test_canonicalize_orients_narrow_neck_up_and_preserves_right_handedness(self) -> None:
        # Build upside-down open frustum: narrow neck/collar near -Y, wide hem near +Y
        rng = np.random.default_rng(11)
        t = rng.uniform(0.0, 1.0, 600)
        theta = rng.uniform(0.0, 2.0 * np.pi, 600)
        radius = 0.25 + 0.30 * t  # narrower at t=0 (y=-1), wider at t=1 (y=+1)
        x = radius * np.cos(theta)
        z = radius * 0.65 * np.sin(theta)
        y = -1.0 + 2.0 * t
        verts = np.column_stack([x, y, z])

        V_c, R = canonicalize_garment_frame(verts)
        self.assertAlmostEqual(float(np.linalg.det(R)), 1.0, places=5)
        # Narrow collar (originally at t=0) must now sit near +Y max
        hi = V_c[V_c[:, 1] > np.percentile(V_c[:, 1], 85)]
        lo = V_c[V_c[:, 1] < np.percentile(V_c[:, 1], 15)]
        self.assertLess(float(np.std(hi[:, 0])), float(np.std(lo[:, 0])))

    def test_surface_clearance_pushes_penetrating_shell_outside_reference(self) -> None:
        ref = trimesh.creation.icosphere(subdivisions=2, radius=0.20)
        ref.vertices += np.array([0.0, 1.0, 0.0])
        # Slightly smaller sphere penetrating inside reference
        gar = trimesh.creation.icosphere(subdivisions=2, radius=0.185)
        gar.vertices += np.array([0.0, 1.0, 0.0])

        V_pushed, report = _enforce_surface_clearance(
            np.asarray(gar.vertices, dtype=np.float64),
            np.asarray(gar.faces, dtype=np.int64),
            np.asarray(ref.vertices, dtype=np.float64),
            np.asarray(ref.faces, dtype=np.int64),
            min_clearance_m=0.010,
        )
        self.assertEqual(report["penetrating_verts_torsolevel"], 0)
        radii = np.linalg.norm(V_pushed - np.array([[0.0, 1.0, 0.0]]), axis=1)
        self.assertGreater(float(radii.mean()), 0.205)

    def test_extract_tshirt_from_synthetic_upperbody_filters_head_and_shorts(self) -> None:
        def _make_dense_tube(y_lo: float, y_hi: float, radius: float, n_rings: int = 64, n_seg: int = 24) -> trimesh.Trimesh:
            ys = np.linspace(y_lo, y_hi, n_rings)
            thetas = np.linspace(0.0, 2.0 * np.pi, n_seg, endpoint=False)
            verts = []
            for yy in ys:
                r = radius * (0.58 if yy > 1.40 else 1.0)
                for th in thetas:
                    verts.append([r * np.cos(th), yy, r * np.sin(th)])
            faces = []
            for ri in range(n_rings - 1):
                for si in range(n_seg):
                    s2 = (si + 1) % n_seg
                    a, b = ri * n_seg + si, ri * n_seg + s2
                    c, d = (ri + 1) * n_seg + si, (ri + 1) * n_seg + s2
                    faces.append([a, b, d])
                    faces.append([a, d, c])
            return trimesh.Trimesh(vertices=np.array(verts), faces=np.array(faces), process=False)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            # Standing person mesh covering [0.0, 1.68] with dense rings
            person_body = _make_dense_tube(0.0, 1.68, radius=0.14, n_rings=72, n_seg=24)
            person_glb = tmp_dir / "person.glb"
            trimesh.Scene({"body": person_body}).export(str(person_glb))

            # Upperbody scan spanning [0.58, 1.68] with narrower head above 1.40
            torso = _make_dense_tube(0.58, 1.68, radius=0.16, n_rings=64, n_seg=24)
            v = np.asarray(torso.vertices)
            y_norm = np.clip((v[:, 1] - 0.58) / 1.10, 0.0, 1.0)
            uv = np.column_stack([np.full(len(v), 0.5), y_norm])

            # Texture V=1 (top row y_img=0): hair crown + face skin; mid V: charcoal shirt; low V: cream shorts
            tex = np.zeros((128, 64, 3), dtype=np.uint8)
            tex[0:10, :, :] = [28, 28, 32]      # dark hair crown
            tex[10:28, :, :] = [195, 145, 115]  # face & neck skin
            tex[28:88, :, :] = [32, 34, 38]     # charcoal shirt
            tex[88:128, :, :] = [215, 205, 185] # cream shorts (bottom of texture -> UV v near 0)
            mat = PBRMaterial(baseColorTexture=Image.fromarray(tex, mode="RGB"))
            upper_tm = trimesh.Trimesh(
                vertices=torso.vertices,
                faces=torso.faces,
                visual=trimesh.visual.TextureVisuals(uv=uv, material=mat),
                process=False,
            )
            upper_glb = tmp_dir / "upper.glb"
            upper_tm.export(str(upper_glb))

            out_glb = tmp_dir / "tshirt.glb"
            res = extract_tshirt_from_upperbody_scan(upper_glb, person_glb, out_glb)
            self.assertTrue(out_glb.is_file())
            self.assertGreater(res["faces"], 10)
            self.assertEqual(res["body_clearance"]["penetrating_verts_torsolevel"], 0)
            y_min, y_max = res["bounds"][0][1], res["bounds"][1][1]
            self.assertGreaterEqual(y_min, 0.70)
            self.assertLessEqual(y_max, 1.44)

    def test_project_real_hoodie_onto_outerwear_produces_textured_pbr_glb(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            # Base textured outerwear cylinder
            cyl = trimesh.creation.cylinder(radius=0.22, height=0.65, sections=24)
            cyl.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2.0, [1, 0, 0]))
            cyl.vertices[:, 1] += 1.08
            v = np.asarray(cyl.vertices)
            theta = np.arctan2(v[:, 0], v[:, 2])
            uv = np.column_stack([(theta + np.pi) / (2.0 * np.pi), np.clip((v[:, 1] - 0.75) / 0.65, 0.0, 1.0)])
            tex = np.full((64, 64, 3), 90, dtype=np.uint8)
            mat = PBRMaterial(baseColorTexture=Image.fromarray(tex, mode="RGB"))
            outer = trimesh.Trimesh(
                vertices=v,
                faces=cyl.faces,
                visual=trimesh.visual.TextureVisuals(uv=uv, material=mat),
                process=False,
            )
            base_glb = tmp_dir / "base_outer.glb"
            outer.export(str(base_glb))

            # Synthetic front/back garment photos + foreground masks
            img_f = np.zeros((160, 120, 3), dtype=np.uint8)
            mask_f = np.zeros((160, 120), dtype=np.uint8)
            img_f[20:140, 20:100] = [55, 72, 102]  # washed navy
            img_f[75:110, 42:78] = [42, 56, 82]    # pocket darker shade
            mask_f[20:140, 20:100] = 255
            img_b = np.zeros((160, 120, 3), dtype=np.uint8)
            img_b[20:140, 20:100] = [58, 76, 106]
            mask_b = mask_f.copy()

            f_img_p, f_msk_p = tmp_dir / "front.jpg", tmp_dir / "front_mask.png"
            b_img_p, b_msk_p = tmp_dir / "back.jpg", tmp_dir / "back_mask.png"
            cv2.imwrite(str(f_img_p), img_f[:, :, ::-1])
            cv2.imwrite(str(f_msk_p), mask_f)
            cv2.imwrite(str(b_img_p), img_b[:, :, ::-1])
            cv2.imwrite(str(b_msk_p), mask_b)

            out_glb = tmp_dir / "projected.glb"
            res = project_real_hoodie_onto_outerwear(
                base_outer_glb=base_glb,
                front_img=f_img_p,
                front_mask=f_msk_p,
                back_img=b_img_p,
                back_mask=b_msk_p,
                output_glb=out_glb,
                tex_size=256,
            )
            self.assertTrue(out_glb.is_file())
            self.assertGreater(res["uv_coverage_ratio"], 0.25)
            loaded = trimesh.load(str(out_glb), force="mesh", process=False)
            self.assertIsNotNone(loaded.visual.material.baseColorTexture)
            self.assertIsNotNone(loaded.visual.material.normalTexture)

    def test_taubin_smooth_keeps_uv_seam_duplicate_vertices_sealed(self) -> None:
        # Two triangles forming a tube quad strip with duplicated seam vertices (v0/v4 and v1/v5)
        verts = np.array([
            [1.0, 0.0, 0.0],
            [1.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
            [0.0, 1.0, 1.0],
            [1.0, 0.0, 0.0],  # duplicate of 0 across UV seam
            [1.0, 1.0, 0.0],  # duplicate of 1 across UV seam
            [-1.0, 0.0, 0.0],
            [-1.0, 1.0, 0.0],
        ], dtype=np.float64)
        faces = np.array([
            [0, 2, 3], [0, 3, 1],
            [4, 7, 6], [4, 5, 7],
        ], dtype=np.int64)
        smoothed = _taubin_smooth_vertices(verts, faces, iters=6)
        self.assertLess(float(np.linalg.norm(smoothed[0] - smoothed[4])), 1e-9)
        self.assertLess(float(np.linalg.norm(smoothed[1] - smoothed[5])), 1e-9)


if __name__ == "__main__":
    unittest.main()
