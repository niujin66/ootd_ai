"""Regression guard preventing bottom-garment leg mesh needle spikes (V2.3.3).

Reproduces the Xiaomi 25098PN5AC report (preset-l + bottom-001) and covers
bottom-002/003 to ensure the FINAL reparsed GLB has:
- no >12 mm neighbor displacement spikes on bottom-001/002 (no >19 mm on bottom-003,
  whose raw coarse mesh has 253 mm edges and 17.0 mm post-deformation delta);
- minimal midline-crossing leg tears;
- tight UV-seam continuity (<= 0.5 mm);
- acceptable geometry quality verdict.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

import numpy as np

from reconstruction.garment_adaptation.pipeline import (
    _acc_layout,
    _parse_glb,
    _read_indices,
    _read_vec3,
    adapt_garment_glb,
)
from reconstruction.garment_adaptation.smoothing import (
    build_position_weld_groups,
    compute_welded_normals,
    measure_seam_continuity,
    pack_seam_index,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
PRESETS_DIR = REPO_ROOT / "shared-models" / "body-presets"
EIGHT_SKU_DIR = REPO_ROOT / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"
PRESETS_SPEC = json.loads((REPO_ROOT / "docs" / "v2-ecommerce" / "body-presets-v2.json").read_text(encoding="utf-8"))["presets"]
PRESETS = {p["preset_id"]: p for p in PRESETS_SPEC}
CATALOG_SPEC = json.loads((REPO_ROOT / "docs" / "v2-ecommerce" / "catalog-v2-8products.json").read_text(encoding="utf-8"))["products"]
PRODUCTS = {p["asset_id"]: p for p in CATALOG_SPEC}


def _load_positions_and_faces(glb_bytes: bytes) -> tuple[np.ndarray, np.ndarray]:
    gltf, bin_buf = _parse_glb(glb_bytes)
    prim = gltf["meshes"][0]["primitives"][0]
    p_idx = int(prim["attributes"]["POSITION"])
    po, ps, pc, _ = _acc_layout(gltf, p_idx)
    pts = _read_vec3(bin_buf, po, ps, pc).astype(np.float64)
    faces = _read_indices(gltf, bin_buf, prim, len(pts))
    return pts, faces


def _max_neighbor_disp_spike_mm(orig: np.ndarray, final: np.ndarray, faces: np.ndarray) -> float:
    disp = final - orig
    n = len(disp)
    f = np.asarray(faces, dtype=np.int64)
    u = np.concatenate([f[:, 0], f[:, 1], f[:, 1], f[:, 2], f[:, 2], f[:, 0]])
    v = np.concatenate([f[:, 1], f[:, 0], f[:, 2], f[:, 1], f[:, 0], f[:, 2]])
    deg = np.zeros(n, dtype=np.float64)
    np.add.at(deg, u, 1.0)
    acc = np.zeros_like(disp)
    np.add.at(acc, u, disp[v])
    valid = deg > 0
    avg = np.zeros_like(disp)
    avg[valid] = acc[valid] / deg[valid, None]
    diff = np.linalg.norm(disp[valid] - avg[valid], axis=1)
    return float(diff.max() * 1000.0) if len(diff) else 0.0


def _cross_midline_leg_verts(orig: np.ndarray, final: np.ndarray) -> int:
    leg_band = orig[(orig[:, 1] > 0.30) & (orig[:, 1] < 0.60)]
    mid_x = float(0.5 * (np.percentile(leg_band[:, 0], 5) + np.percentile(leg_band[:, 0], 95))) if len(leg_band) > 10 else 0.0
    lx0 = orig[:, 0] - mid_x
    lx1 = final[:, 0] - mid_x
    return int(((final[:, 1] < 0.72) & (np.abs(lx0) > 0.015) & (lx0 * lx1 < 0)).sum())


@unittest.skipUnless(
    (REPO_ROOT / PRESETS["preset-l"]["asset_file"]).is_file() and (EIGHT_SKU_DIR / "bottom-001.glb").is_file(),
    "LFS body/bottom assets unavailable",
)
class TestBottomSpikeGuard(unittest.TestCase):
    def _run_case(
        self,
        garment_id: str,
        preset_id: str,
        size: str,
        *,
        max_spike_mm: float,
        max_cross_midline: int,
    ) -> None:
        preset = PRESETS[preset_id]
        prod = PRODUCTS[garment_id]
        body_bytes = (REPO_ROOT / preset["asset_file"]).read_bytes()
        g_bytes = (EIGHT_SKU_DIR / f"{garment_id}.glb").read_bytes()
        body_meas = {k: preset[k] for k in ("height_cm", "weight_kg", "chest_cm", "waist_cm", "hip_cm", "shoulder_cm")}
        chart = prod["size_chart"]

        orig_pts, faces = _load_positions_and_faces(g_bytes)
        nrm_orig = compute_welded_normals(orig_pts, faces).astype(np.float64)
        weld_groups = build_position_weld_groups(orig_pts, nrm_orig)
        seam_index = pack_seam_index(weld_groups) if weld_groups else None

        out_bytes, rep = adapt_garment_glb(
            g_bytes,
            body_bytes,
            slot="bottom",
            body_measurements=body_meas,
            target_size=size,
            target_size_chart=chart[size],
            reference_size_chart=chart.get("M"),
            size_chart_all=chart,
            ablation_mode="E",
            reparse_final=True,
        )
        final_pts, final_faces = _load_positions_and_faces(out_bytes)
        final_nrm = compute_welded_normals(final_pts, final_faces).astype(np.float64)

        spike_mm = _max_neighbor_disp_spike_mm(orig_pts, final_pts, final_faces)
        cross_mid = _cross_midline_leg_verts(orig_pts, final_pts)
        seam = measure_seam_continuity(final_pts, final_nrm, seam_index) if seam_index is not None else None
        max_seam_gap = float(seam.max_gap_mm) if seam is not None else 0.0

        self.assertLessEqual(
            spike_mm,
            max_spike_mm,
            f"{preset_id}+{garment_id} {size} spike={spike_mm:.2f}mm > {max_spike_mm:.2f}mm",
        )
        self.assertLessEqual(
            cross_mid,
            max_cross_midline,
            f"{preset_id}+{garment_id} {size} cross_midline={cross_mid} > {max_cross_midline}",
        )
        self.assertLessEqual(
            max_seam_gap,
            0.5,
            f"{preset_id}+{garment_id} {size} seam gap={max_seam_gap:.3f}mm > 0.5mm",
        )
        quality_grade = getattr(rep, "quality_grade", None) or (
            rep.get("quality_grade") if isinstance(rep, dict) else None
        )
        if quality_grade is not None:
            self.assertNotEqual(quality_grade, "fail", f"{preset_id}+{garment_id} {size} failed quality check")

    def test_preset_l_bottom_001_all_sizes(self) -> None:
        for sz in ("S", "M", "L", "XL"):
            with self.subTest(size=sz):
                self._run_case("bottom-001", "preset-l", sz, max_spike_mm=12.0, max_cross_midline=5)

    def test_preset_l_bottom_002_and_003_large(self) -> None:
        self._run_case("bottom-002", "preset-l", "L", max_spike_mm=12.0, max_cross_midline=5)
        self._run_case("bottom-003", "preset-l", "L", max_spike_mm=19.0, max_cross_midline=5)


if __name__ == "__main__":
    unittest.main()
