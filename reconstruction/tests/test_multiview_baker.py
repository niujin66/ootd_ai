# -*- coding: utf-8 -*-
"""Unit tests for pure-numpy multi-view fullbody + head texture baker."""

from __future__ import annotations

import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

RECON_DIR = Path(__file__).resolve().parents[1]
if str(RECON_DIR) not in sys.path:
    sys.path.insert(0, str(RECON_DIR))

import build_fullbody_layered_avatar as gen  # noqa: E402
import multiview_texture_baker as baker  # noqa: E402


def _render_simple_front_or_back(
    verts: np.ndarray,
    faces: np.ndarray,
    uv_coords: np.ndarray,
    uv_faces: np.ndarray,
    uv_verts: np.ndarray,
    tex_rgb: np.ndarray,
    cam_pos: np.ndarray,
    target: np.ndarray,
    fov_deg: float,
    img_w: int,
    img_h: int,
    exposure: float = 1.0,
) -> Image.Image:
    fwd, right, true_up = baker._compute_camera_basis(cam_pos, target)
    fy = (img_h * 0.5) / math.tan(math.radians(fov_deg * 0.5))
    cx, cy = (img_w - 1) * 0.5, (img_h - 1) * 0.5
    rel = uv_verts - cam_pos[None, :]
    zc = rel @ fwd
    px = fy * (rel @ right) / np.maximum(zc, 0.08) + cx
    py = cy - fy * (rel @ true_up) / np.maximum(zc, 0.08)

    out = np.full((img_h, img_w, 3), (242, 244, 246), dtype=np.float64)
    zbuf = np.full((img_h, img_w), np.inf, dtype=np.float64)
    th, tw = tex_rgb.shape[:2]

    x0, x1, x2 = px[uv_faces[:, 0]], px[uv_faces[:, 1]], px[uv_faces[:, 2]]
    y0, y1, y2 = py[uv_faces[:, 0]], py[uv_faces[:, 1]], py[uv_faces[:, 2]]
    z0, z1, z2 = zc[uv_faces[:, 0]], zc[uv_faces[:, 1]], zc[uv_faces[:, 2]]
    area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
    min_x = np.clip(np.floor(np.minimum(np.minimum(x0, x1), x2)).astype(int), 0, img_w - 1)
    max_x = np.clip(np.ceil(np.maximum(np.maximum(x0, x1), x2)).astype(int), 0, img_w - 1)
    min_y = np.clip(np.floor(np.minimum(np.minimum(y0, y1), y2)).astype(int), 0, img_h - 1)
    max_y = np.clip(np.ceil(np.maximum(np.maximum(y0, y1), y2)).astype(int), 0, img_h - 1)

    for ti in np.where((z0 > 0.08) & (z1 > 0.08) & (z2 > 0.08) & (np.abs(area) > 1e-4))[0]:
        ix0, ix1, iy0, iy1 = min_x[ti], max_x[ti], min_y[ti], max_y[ti]
        if ix1 < ix0 or iy1 < iy0:
            continue
        gx, gy = np.meshgrid(np.arange(ix0, ix1 + 1) + 0.5, np.arange(iy0, iy1 + 1) + 0.5)
        inv_a = 1.0 / area[ti]
        w0 = ((x1[ti] - gx) * (y2[ti] - gy) - (y1[ti] - gy) * (x2[ti] - gx)) * inv_a
        w1 = ((x2[ti] - gx) * (y0[ti] - gy) - (y2[ti] - gy) * (x0[ti] - gx)) * inv_a
        w2 = 1.0 - w0 - w1
        inside = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
        if not np.any(inside):
            continue
        ys_i, xs_i = np.where(inside)
        py_s, px_s = iy0 + ys_i, ix0 + xs_i
        ww0, ww1, ww2 = w0[ys_i, xs_i], w1[ys_i, xs_i], w2[ys_i, xs_i]
        zs = ww0 * z0[ti] + ww1 * z1[ti] + ww2 * z2[ti]
        closer = zs < zbuf[py_s, px_s]
        if not np.any(closer):
            continue
        pyc, pxc = py_s[closer], px_s[closer]
        zbuf[pyc, pxc] = zs[closer]
        uvp = ww0[closer, None] * uv_coords[uv_faces[ti, 0]] + ww1[closer, None] * uv_coords[uv_faces[ti, 1]] + ww2[closer, None] * uv_coords[uv_faces[ti, 2]]
        tx = np.clip((uvp[:, 0] * (tw - 1)).astype(int), 0, tw - 1)
        ty = np.clip(((1.0 - uvp[:, 1]) * (th - 1)).astype(int), 0, th - 1)
        out[pyc, pxc] = np.clip(tex_rgb[ty, tx] * exposure, 0, 255)
    return Image.fromarray(out.astype(np.uint8))


class MultiviewBakerTests(unittest.TestCase):
    def test_discover_multiview_images_supports_frames_and_flat_layouts(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root_frames = Path(td) / "a_frames"
            (root_frames / "fullbody" / "frames").mkdir(parents=True)
            (root_frames / "head" / "frames").mkdir(parents=True)
            for name in ("front", "left", "back", "right"):
                Image.new("RGB", (8, 8), (100, 100, 100)).save(root_frames / "fullbody" / "frames" / f"{name}.png")
            for name in ("front", "left45", "right45", "crown"):
                Image.new("RGB", (8, 8), (100, 100, 100)).save(root_frames / "head" / "frames" / f"{name}.png")
            found = baker.discover_multiview_images(root_frames)
            self.assertEqual(len(found), 8)
            self.assertIn("fb_front", found)
            self.assertIn("hd_crown", found)

            root_flat = Path(td) / "b_flat"
            (root_flat / "fullbody").mkdir(parents=True)
            (root_flat / "head").mkdir(parents=True)
            for name in ("front", "back"):
                Image.new("RGB", (8, 8), (100, 100, 100)).save(root_flat / "fullbody" / f"{name}.jpg")
            Image.new("RGB", (8, 8), (100, 100, 100)).save(root_flat / "head" / "front.png")
            found2 = baker.discover_multiview_images(root_flat)
            self.assertEqual(set(found2.keys()), {"fb_front", "fb_back", "hd_front"})

    def test_extract_foreground_matte_separates_white_wall_without_leakage(self) -> None:
        img = Image.new("RGB", (120, 160), (242, 244, 247))
        d = ImageDraw.Draw(img)
        d.rectangle([40, 20, 80, 140], fill=(196, 152, 128))
        _, color_matte, exact_mask = baker._extract_foreground_and_bbox_mask(img)
        self.assertEqual(float(color_matte[5, 5]), 0.0)
        self.assertGreater(float(color_matte[80, 60]), 0.98)
        y0, y1, x0, x1 = baker._largest_fg_bbox(exact_mask)
        self.assertLessEqual(abs(y0 - 20), 1)
        self.assertLessEqual(abs(x1 - x0 - 40), 2)

    def test_extract_head_roi_excludes_shoulders_and_detects_neck(self) -> None:
        matte = np.zeros((240, 200), dtype=np.float64)
        # Head ellipse width=80 (x in [60..140], y in [20..125]), neck width=44 (y in [125..155]), shoulders width=180 (y in [155..239])
        yy, xx = np.ogrid[:240, :200]
        head_ell = (((xx - 100.0) / 40.0) ** 2 + ((yy - 72.0) / 52.0) ** 2) <= 1.0
        matte[head_ell] = 1.0
        matte[110:158, 78:122] = 1.0
        matte[158:235, 10:190] = 1.0
        y_top, y_neck, head_w, head_cx = baker._extract_head_roi_from_matte(matte, is_crown=False)
        self.assertEqual(y_top, 20)
        self.assertLess(abs(head_w - 80.0), 3.0)
        self.assertLess(abs(head_cx - 100.0), 2.0)
        self.assertGreaterEqual(y_neck, 110)
        self.assertLessEqual(y_neck, 160)

    @unittest.skipUnless(gen.DEFAULT_SMPLX_NPZ.exists(), "SMPLX_NEUTRAL_2020.npz not available on machine")
    def test_bake_multiview_end_to_end_exposure_and_symmetry(self) -> None:
        npz = np.load(str(gen.DEFAULT_SMPLX_NPZ), allow_pickle=True)
        sd = {
            "v_template": npz["v_template"].astype(np.float64),
            "faces": npz["f"].astype(np.int64),
            "shapedirs10": npz["shapedirs"][:, :, :10].astype(np.float64),
            "posedirs": npz["posedirs"].astype(np.float64),
            "J_regressor": npz["J_regressor"].astype(np.float64),
            "parents": npz["kintree_table"][0].astype(np.int64),
            "weights": npz["weights"].astype(np.float64),
        }
        rv = gen.build_apose_rotvecs()
        bv, joints, _, meas = gen.fit_smplx_to_measurements(sd, rv, 175.0, 65.0, 94.0, 78.0, 94.0)
        h_m = meas["height_cm"] / 100.0
        ov, ouv, of, vn = gen.compute_front_back_uv_topology(bv, sd["faces"], x_half=0.65, y_max=h_m)

        # Build synthetic asymmetric GT texture at 512x512 (blue patch on subject left chest +X, green on back)
        gt = np.full((512, 512, 3), (210.0, 166.0, 140.0), dtype=np.float64)
        gt[125:155, int(0.275 * 512):int(0.305 * 512)] = np.array([30.0, 100.0, 220.0])  # Left chest (+X)
        gt[125:155, int(0.735 * 512):int(0.765 * 512)] = np.array([40.0, 170.0, 85.0])   # Back spine

        with tempfile.TemporaryDirectory() as td:
            cap = Path(td)
            (cap / "fullbody" / "frames").mkdir(parents=True)
            (cap / "head" / "frames").mkdir(parents=True)
            fb_tgt = np.array([0.0, h_m * 0.50, 0.0])
            _render_simple_front_or_back(bv, sd["faces"], ouv, of, ov, gt, np.array([0.0, h_m * 0.50, 2.2]), fb_tgt, 48.0, 320, 480, exposure=1.0).save(cap / "fullbody" / "frames" / "front.png")
            # Back image intentionally over-exposed 1.18x to verify exposure harmonization
            _render_simple_front_or_back(bv, sd["faces"], ouv, of, ov, gt, np.array([0.0, h_m * 0.50, -2.2]), fb_tgt, 48.0, 320, 480, exposure=1.18).save(cap / "fullbody" / "frames" / "back.png")

            base = np.full((512, 512, 3), (185.0, 145.0, 125.0), dtype=np.float64)
            baked, views = baker.bake_multiview_onto_atlas(
                base, ov, ouv, of, vn, bv, sd["faces"], joints, sd["weights"], h_m, cap
            )
            self.assertEqual(set(views), {"fb_front", "fb_back"})
            # Left chest (+X -> u ~ 0.29) must remain Blue (B > R + 60), NOT mirrored to right chest (u ~ 0.21)
            left_patch = baked[135:145, int(0.285 * 512):int(0.295 * 512)].mean(axis=(0, 1))
            right_patch = baked[135:145, int(0.205 * 512):int(0.215 * 512)].mean(axis=(0, 1))
            self.assertGreater(left_patch[2] - left_patch[0], 60.0)
            self.assertGreater(right_patch[0] - right_patch[2], 25.0)
            # Back green stripe intact
            back_patch = baked[135:145, int(0.745 * 512):int(0.755 * 512)].mean(axis=(0, 1))
            self.assertGreater(back_patch[1] - back_patch[0], 50.0)

    def test_resolve_and_bake_flatlay_garment_texture(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            gdir = Path(td)
            # Build front & back flat-lay photos on white studio background
            f_img = Image.new("RGB", (200, 240), (242, 244, 246))
            df = ImageDraw.Draw(f_img)
            df.rectangle([30, 20, 170, 220], fill=(195, 65, 55))   # Reddish terracotta fabric
            df.rectangle([75, 70, 125, 110], fill=(32, 95, 190))   # Blue chest print
            f_path = gdir / "top-001_front.png"
            f_img.save(f_path)

            b_img = Image.new("RGB", (200, 240), (242, 244, 246))
            db = ImageDraw.Draw(b_img)
            db.rectangle([30, 20, 170, 220], fill=(195, 65, 55))
            db.rectangle([80, 60, 120, 100], fill=(45, 160, 90))   # Green back logo
            b_path = gdir / "top-001_back.jpg"
            b_img.save(b_path)

            # outer-001 prefers _front_open over _front
            (gdir / "outer-001_front.png").write_bytes(f_path.read_bytes())
            open_path = gdir / "outer-001_front_open.png"
            open_path.write_bytes(f_path.read_bytes())
            resolved_outer = baker.resolve_garment_photos(gdir, "outer-001")
            self.assertEqual(resolved_outer[0], open_path)

            rf, rb = baker.resolve_garment_photos(gdir, "top-001")
            self.assertEqual((rf, rb), (f_path, b_path))

            # Construct minimal Front [0.10..0.40, 0.45..0.85] and Back [0.60..0.90, 0.45..0.85] UV faces
            uv_coords = np.array([
                [0.10, 0.45], [0.40, 0.45], [0.40, 0.85], [0.10, 0.85],
                [0.60, 0.45], [0.90, 0.45], [0.90, 0.85], [0.60, 0.85],
            ], dtype=np.float64)
            uv_faces = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]], dtype=np.int64)
            base_tex = Image.new("RGB", (256, 256), (235, 235, 235))
            out_tex = baker.bake_flatlay_garment_texture(base_tex, uv_coords, uv_faces, rf, rb)
            arr = np.array(out_tex, dtype=np.float64)

            # Front chest print near u=0.25 (px~64), v~0.70 (py~76) must be blue
            f_logo = arr[76, 64]
            self.assertGreater(f_logo[2] - f_logo[0], 70.0)
            # Seam area outside garment UV must adopt calibrated terracotta color, NOT remain pale white
            seam_col = arr[10, 10]
            self.assertGreater(seam_col[0] - seam_col[2], 60.0)
            # Back green logo near u=0.75 (px~192), v~0.73 (py~68)
            b_logo = arr[68, 192]
            self.assertGreater(b_logo[1] - b_logo[0], 50.0)


if __name__ == "__main__":
    unittest.main()
