# -*- coding: utf-8 -*-
"""Level 1-2 unit & integration tests for the generalized head-body harmonization subsystem."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image
import trimesh
from trimesh.visual.material import PBRMaterial

RECON_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = RECON_DIR.parent
for _p in (str(RECON_DIR), str(REPO_ROOT / "server" / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from export_glb_guard import find_extensions, read_glb  # noqa: E402
from harmonization import (  # noqa: E402
    HarmonizationConfig,
    analyze_head_body_assets,
    ciede2000,
    detect_semantic_regions,
    harmonize_material_properties,
    harmonize_skin_color,
    refine_hair_region,
    repair_head_body_seam,
)
from head_body_harmonization import run_harmonization_pipeline  # noqa: E402


def _make_cylinder_grid(
    y0: float,
    y1: float,
    r0: float,
    r1: float,
    n_rings: int = 10,
    n_seg: int = 24,
    z_squash: float = 0.85,
    normal_tilt_y: float = 0.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Build an open cylindrical UV-mapped triangle strip mesh without pole seams."""
    ys = np.linspace(y0, y1, n_rings)
    thetas = np.linspace(-np.pi, np.pi, n_seg + 1)
    verts = []
    uvs = []
    normals = []
    for ri, yy in enumerate(ys):
        t = ri / max(n_rings - 1, 1)
        rr = (1.0 - t) * r0 + t * r1
        for si, th in enumerate(thetas):
            x = rr * np.cos(th)
            z = rr * z_squash * np.sin(th)
            verts.append([x, yy, z])
            uvs.append([si / float(n_seg), t])
            nvec = np.array([np.cos(th), normal_tilt_y, np.sin(th) / max(z_squash, 0.2)], dtype=np.float64)
            nvec /= np.linalg.norm(nvec)
            normals.append(nvec)
    faces = []
    stride = n_seg + 1
    for ri in range(n_rings - 1):
        for si in range(n_seg):
            a = ri * stride + si
            b = a + 1
            c = a + stride
            d = c + 1
            faces.append([a, b, c])
            faces.append([b, d, c])
    return (
        np.array(verts, dtype=np.float64),
        np.array(faces, dtype=np.int64),
        np.array(uvs, dtype=np.float64),
        np.array(normals, dtype=np.float64),
    )


def _create_synthetic_avatar_glb(
    out_path: Path,
    *,
    y_body_min: float = 0.0,
    y_seam: float = 1.54,
    y_crown: float = 1.82,
    gap_m: float = 0.0025,
    head_rgb: tuple[int, int, int] = (145, 112, 94),
    body_skin_rgb: tuple[int, int, int] = (212, 166, 142),
    clothed_no_arms: bool = False,
) -> Path:
    """Create a synthetic multi-part avatar GLB with arbitrary height (1.82m), skin mismatch, hair & seam defect."""
    # Head cylinder+crown mesh (UV v: [0..0.35]=neck/chin skin, [0.35..0.68]=face, [0.68..1.0]=crown hair)
    vh, fh, uvh, nh = _make_cylinder_grid(
        y_seam + gap_m, y_crown, 0.062, 0.088, n_rings=14, n_seg=28, normal_tilt_y=-0.35
    )
    h_tex = np.zeros((256, 256, 3), dtype=np.float64)
    # Paint face & neck skin with natural high-freq pore micro-texture
    rng = np.random.default_rng(7)
    pores = rng.normal(0.0, 5.0, size=(256, 256, 1))
    h_tex[:] = np.array(head_rgb, dtype=np.float64)[None, None, :] + pores
    # Top hair region (v > 0.68 -> row < int(0.32 * 256)) with directional hair strand streaks
    hair_rows = int(0.32 * 256)
    strands = np.sin(np.linspace(0, 48 * np.pi, 256))[None, :, None] * 14.0
    h_tex[:hair_rows, :, :] = np.array([34.0, 32.0, 36.0])[None, None, :] + strands

    h_norm = np.full((256, 256, 3), [128, 128, 255], dtype=np.uint8)
    head_mat = PBRMaterial(
        name="synth_head_mat",
        baseColorTexture=Image.fromarray(np.clip(h_tex, 0, 255).astype(np.uint8), mode="RGB"),
        normalTexture=Image.fromarray(h_norm, mode="RGB"),
        metallicFactor=0.0,
        roughnessFactor=0.72,
        doubleSided=True,
    )
    head_tm = trimesh.Trimesh(
        vertices=vh.astype(np.float32),
        faces=fh.astype(np.int32),
        vertex_normals=nh.astype(np.float32),
        visual=trimesh.visual.TextureVisuals(uv=uvh.astype(np.float32), material=head_mat),
        process=False,
    )

    # Body mesh: neck bridge + torso shirt + optional exposed arms (shifted laterally to x=+-0.24)
    vb_main, fb_main, uvb_main, nb_main = _make_cylinder_grid(
        y_body_min, y_seam, 0.14, 0.062, n_rings=16, n_seg=28, normal_tilt_y=0.35
    )
    if not clothed_no_arms:
        va_l, fa_l, uva_l, na_l = _make_cylinder_grid(
            y_body_min + 0.55 * (y_seam - y_body_min), y_seam - 0.12, 0.042, 0.042, n_rings=8, n_seg=14
        )
        va_l[:, 0] -= 0.24
        # Map arm UVs strictly to [0..0.48] horizontal half (exposed skin zone in body texture)
        uva_l[:, 0] *= 0.45
        va_r, fa_r, uva_r, na_r = _make_cylinder_grid(
            y_body_min + 0.55 * (y_seam - y_body_min), y_seam - 0.12, 0.042, 0.042, n_rings=8, n_seg=14
        )
        va_r[:, 0] += 0.24
        uva_r[:, 0] *= 0.45
        # Map torso/neck UVs to right half [0.52..1.0]
        uvb_main[:, 0] = 0.52 + uvb_main[:, 0] * 0.48
        off1 = len(vb_main)
        off2 = off1 + len(va_l)
        vb = np.vstack([vb_main, va_l, va_r])
        fb = np.vstack([fb_main, fa_l + off1, fa_r + off2])
        uvb = np.vstack([uvb_main, uva_l, uva_r])
        nb = np.vstack([nb_main, na_l, na_r])
    else:
        uvb_main[:, 0] = 0.52 + uvb_main[:, 0] * 0.48
        vb, fb, uvb, nb = vb_main, fb_main, uvb_main, nb_main

    b_tex = np.zeros((256, 256, 3), dtype=np.float64)
    # Left half: exposed arm skin; Right half top (v > 0.90 -> row < 26): neck skin; Rest right half: navy shirt
    b_tex[:, :128, :] = np.array(body_skin_rgb, dtype=np.float64)[None, None, :] + pores[:, :128, :]
    b_tex[:26, 128:, :] = np.array(body_skin_rgb, dtype=np.float64)[None, None, :] + pores[:26, 128:, :]
    b_tex[26:, 128:, :] = np.array([28.0, 38.0, 68.0], dtype=np.float64)[None, None, :]

    b_norm = np.full((256, 256, 3), [128, 128, 255], dtype=np.uint8)
    body_mat = PBRMaterial(
        name="synth_body_mat",
        baseColorTexture=Image.fromarray(np.clip(b_tex, 0, 255).astype(np.uint8), mode="RGB"),
        normalTexture=Image.fromarray(b_norm, mode="RGB"),
        metallicFactor=0.0,
        roughnessFactor=0.88,
        doubleSided=True,
    )
    body_tm = trimesh.Trimesh(
        vertices=vb.astype(np.float32),
        faces=fb.astype(np.int32),
        vertex_normals=nb.astype(np.float32),
        visual=trimesh.visual.TextureVisuals(uv=uvb.astype(np.float32), material=body_mat),
        process=False,
    )

    sc = trimesh.Scene()
    # Deliberately non-standard node names to verify zero filename/node-name hardcoding
    sc.add_geometry(body_tm, node_name="custom_standing_torso", geom_name="custom_standing_torso")
    sc.add_geometry(head_tm, node_name="custom_upper_cranium", geom_name="custom_upper_cranium")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sc.export(str(out_path))
    return out_path


class TestHeadBodyHarmonization(unittest.TestCase):
    def test_ciede2000_reference_precision(self):
        # Reference test pair #1 from Sharma, Wu, Dalal (2005): exact value = 2.0425
        lab1 = np.array([[50.0, 2.6772, -79.7751], [50.0, 0.0, 0.0]])
        lab2 = np.array([[50.0, 0.0, -82.7485], [50.0, 0.0, 0.0]])
        de = ciede2000(lab1, lab2)
        self.assertAlmostEqual(float(de[0]), 2.0425, places=3)
        self.assertAlmostEqual(float(de[1]), 0.0, places=6)

    def test_semantic_detection_and_low_skin_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            glb = _create_synthetic_avatar_glb(Path(tmp) / "clothed.glb", clothed_no_arms=True)
            assets = analyze_head_body_assets(glb)
            self.assertEqual(assets.input_layout, "single_glb_split")
            self.assertEqual(assets.head.name, "custom_upper_cranium")
            self.assertEqual(assets.body.name, "custom_standing_torso")

            regions = detect_semantic_regions(assets, HarmonizationConfig(min_body_skin_samples=500))
            self.assertGreater(regions.face_mask.sample_count, 50)
            self.assertGreater(regions.hair_mask.sample_count, 50)
            self.assertTrue(regions.body_skin_reference_mask.fallback_used)

            # Verify harmonize_skin_color honors fallback and refuses arbitrary tinting
            h_uv = np.ones(assets.head.albedo_rgb.shape[:2], dtype=np.float64)
            b_uv = regions.body_skin_reference_mask.uv_mask
            h_out, _, rep = harmonize_skin_color(
                assets.head.albedo_rgb,
                assets.body.albedo_rgb,
                h_uv,
                b_uv,
                head_confidence=regions.face_mask.confidence,
                body_confidence=regions.body_skin_reference_mask.confidence,
                config=HarmonizationConfig(min_body_skin_samples=500),
            )
            self.assertFalse(rep["applied"])
            self.assertTrue(rep["fallback_used"])
            self.assertTrue(np.allclose(h_out, assets.head.albedo_rgb))

    def test_skin_harmonization_preserves_texture_and_reduces_delta_e(self):
        with tempfile.TemporaryDirectory() as tmp:
            glb = _create_synthetic_avatar_glb(
                Path(tmp) / "mismatch.glb",
                head_rgb=(135, 102, 86),
                body_skin_rgb=(215, 170, 145),
            )
            assets = analyze_head_body_assets(glb)
            regions = detect_semantic_regions(assets)
            self.assertFalse(regions.body_skin_reference_mask.fallback_used)

            h_face_uv = regions.face_mask.uv_mask
            b_skin_uv = regions.body_skin_reference_mask.uv_mask
            h_out, b_out, rep = harmonize_skin_color(
                assets.head.albedo_rgb,
                assets.body.albedo_rgb,
                h_face_uv,
                b_skin_uv,
                head_confidence=regions.face_mask.confidence,
                body_confidence=regions.body_skin_reference_mask.confidence,
            )
            self.assertTrue(rep["applied"])
            self.assertLess(rep["after"]["median_de2000"], rep["before"]["median_de2000"] * 0.65)

            # High-frequency pore variance inside face must remain preserved
            face_bin = h_face_uv > 0.6
            hi_before = float(np.std(assets.head.albedo_rgb[face_bin] - assets.head.albedo_rgb[face_bin].mean(axis=0)))
            hi_after = float(np.std(h_out[face_bin] - h_out[face_bin].mean(axis=0)))
            self.assertGreater(hi_after, hi_before * 0.80)

            # Clothing region (navy shirt pixels inside UV region) must stay untouched
            navy_diff = float(np.max(np.abs(b_out[32:, 132:, :] - assets.body.albedo_rgb[32:, 132:, :])))
            self.assertEqual(navy_diff, 0.0)

    def test_seam_repair_geometry_normals_and_textures(self):
        with tempfile.TemporaryDirectory() as tmp:
            glb = _create_synthetic_avatar_glb(
                Path(tmp) / "seam_bad.glb",
                gap_m=0.0035,
                head_rgb=(140, 108, 92),
                body_skin_rgb=(210, 165, 140),
            )
            assets = analyze_head_body_assets(glb)
            rep = repair_head_body_seam(assets.head, assets.body)
            self.assertLess(rep["normals"]["after"]["median_deg"], rep["normals"]["before"]["median_deg"])
            self.assertLess(rep["texture_blending"]["cross_seam_de2000_after"], rep["texture_blending"]["cross_seam_de2000_before"])
            self.assertEqual(rep["geometry"]["head_nonmanifold_after"], 0)
            self.assertEqual(rep["geometry"]["body_nonmanifold_after"], 0)

    def test_hair_refinement_strict_isolation_and_material_unification(self):
        with tempfile.TemporaryDirectory() as tmp:
            glb = _create_synthetic_avatar_glb(Path(tmp) / "hair.glb")
            assets = analyze_head_body_assets(glb)
            regions = detect_semantic_regions(assets)

            tex_out, norm_out, h_rep = refine_hair_region(
                assets.head,
                assets.head.albedo_rgb,
                regions.hair_mask.uv_mask,
                head_normal_tex=assets.head.normal_rgb,
            )
            self.assertTrue(h_rep["applied"])
            # Pure non-hair facial pixels must have zero change
            zero_zone = regions.hair_mask.uv_mask < 0.08
            self.assertEqual(float(np.max(np.abs(tex_out[zero_zone] - assets.head.albedo_rgb[zero_zone]))), 0.0)
            self.assertIsNotNone(norm_out)
            self.assertEqual(float(np.max(np.abs(norm_out[zero_zone] - assets.head.normal_rgb[zero_zone]))), 0.0)
            self.assertGreater(h_rep["normal_lap"]["after"]["lap_mean"], h_rep["normal_lap"]["before"]["lap_mean"])

            hm, bm, m_rep = harmonize_material_properties(
                assets.head.material_params, assets.body.material_params, regions
            )
            self.assertAlmostEqual(hm["roughnessFactor"], bm["roughnessFactor"], places=4)
            self.assertEqual(m_rep["roughness_after"], [0.8, 0.8])

    def test_full_pipeline_reproducibility_and_glb_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            glb = _create_synthetic_avatar_glb(tmp_p / "full.glb", y_seam=1.50, y_crown=1.78)
            out1 = tmp_p / "out1.glb"
            out2 = tmp_p / "out2.glb"
            r1 = run_harmonization_pipeline(glb, out1, config=HarmonizationConfig(jpeg_quality=0))
            r2 = run_harmonization_pipeline(glb, out2, config=HarmonizationConfig(jpeg_quality=0))
            self.assertEqual(r1["output_sha256"], r2["output_sha256"])
            self.assertEqual(r1["qa"]["mesh_integrity"]["errors"], [])
            self.assertEqual(find_extensions(read_glb(str(out1))[2]), [])

    def test_v5_real_asset_smoke_if_lfs_available(self):
        v5_glb = REPO_ROOT / "shared-models" / "fullbody-2dgs-v5-final" / "person-001.glb"
        if not v5_glb.is_file() or v5_glb.stat().st_size < 1_000_000:
            self.skipTest("v5-final LFS GLB unavailable in current checkout")
        with tempfile.TemporaryDirectory() as tmp:
            out_glb = Path(tmp) / "person-001-harmonized.glb"
            rep = run_harmonization_pipeline(v5_glb, out_glb)
            self.assertLess(
                rep["qa"]["skin_consistency"]["after"]["median_de2000"],
                rep["qa"]["skin_consistency"]["before"]["median_de2000"],
            )
            self.assertLessEqual(
                rep["qa"]["seam_visibility"]["after"]["seam_visibility_score"],
                rep["qa"]["seam_visibility"]["before"]["seam_visibility_score"],
            )
            self.assertEqual(rep["qa"]["hair_quality"]["pure_face_normal_max_diff"], 0.0)
            self.assertEqual(rep["qa"]["mesh_integrity"]["errors"], [])
            self.assertEqual(rep["qa"]["mesh_integrity"]["forbidden_extensions"], [])


if __name__ == "__main__":
    unittest.main()
