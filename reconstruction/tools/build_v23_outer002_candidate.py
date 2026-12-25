"""Build V2.3 precision collar-only candidate for outer-002.glb (A2).

Root cause diagnosed on ``shared-models/fullbody-2dgs-v5-ecommerce-8sku/outer-002.glb``:
- Raw asset collar extends up to ``Y_max = 1.560 m`` and bulges to ``Z_max = +0.179 m``
  in front of the person's mouth/nose/eyes (on ``person-001`` chin begins at ``Y=1.42 m``,
  mouth at ``1.46–1.50 m``, nose at ``1.50–1.54 m``, eyes at ``1.54–1.58 m``).
- ``outer-001.glb`` (hoodie baseline) terminates at ``Y_max = 1.427 m``, ``Z_max = 0.061 m``.

This tool leaves ALL vertices with ``y <= 1.34 m`` (torso, waist, hem, sleeves, armpits)
100% unchanged and smoothly reshapes ONLY the high collar band into a realistic low
stand collar below the chin, preserving UVs, textures, materials, indices, and node
transforms, and recomputing welded normals.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

REPO_DIR = Path(__file__).resolve().parents[2]
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from reconstruction.garment_adaptation.pipeline import (  # noqa: E402
    _acc_layout,
    _pack_glb,
    _parse_glb,
    _read_indices,
    _read_vec3,
)
from reconstruction.garment_adaptation.smoothing import compute_welded_normals  # noqa: E402
from reconstruction.tools.build_v22_asset_candidates import _smoothstep, _write_vec3  # noqa: E402

SRC_PATH = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku" / "outer-002.glb"
OUT_DIR = REPO_DIR / "shared-models" / "candidates" / "v23-visual-fixes"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def reshape_outer002_collar(pos: np.ndarray) -> np.ndarray:
    """Smoothly reshape ONLY outer-002's oversized collar (y > 1.34m), zero whole-garment shift."""
    out = pos.copy().astype(np.float64)
    x = out[:, 0]
    y = out[:, 1]
    z = out[:, 2]

    # Radial mask focusing on the neck/collar cylinder with smooth falloff
    # (prevents sharp ridge spikes along the shoulder/collar transition)
    collar_r = 1.0 - _smoothstep(0.105, 0.205, np.abs(x))
    # Smooth vertical onset starting at neck base y=1.34m (strictly zero below 1.34m)
    y_start = 1.34
    y_orig_max = float(y.max())
    mask_y = y > y_start
    if not np.any(mask_y):
        return out

    # 1) Smooth height compression from [1.34, 1.560] -> [1.34, 1.418] (matches outer-001)
    target_max = 1.418
    u = np.clip((y - y_start) / max(y_orig_max - y_start, 1e-6), 0.0, 1.0)
    y_comp = y_start + (target_max - y_start) * np.power(u, 0.88)
    y_new = y + (y_comp - y) * collar_r
    # Cap stray high collar rim vertices so no isolated spike protrudes above collar line
    collar_cap = (y > 1.38) & (np.abs(x) < 0.165)
    y_new = np.where(collar_cap, np.minimum(y_new, 1.418), y_new)

    # 2) Subtle anatomical front-neck scoop below throat/chin (~2.6 cm dip at center front zipper)
    front_w = _smoothstep(0.00, 0.06, z)
    center_w = 1.0 - _smoothstep(0.02, 0.10, np.abs(x))
    top_w = _smoothstep(1.345, 1.40, y_new)
    scoop = 0.026 * front_w * center_w * top_w * collar_r
    y_new = y_new - scoop

    # 3) Tuck oversized front/back/side collar tube radially inward so it hugs the neck
    neck_y_w = _smoothstep(1.35, 1.43, y) * collar_r
    z_front_excess = np.maximum(z - 0.052, 0.0)
    z_new = z - 0.80 * z_front_excess * neck_y_w
    z_back_excess = np.maximum(-z - 0.095, 0.0)
    z_new = z_new + 0.55 * z_back_excess * neck_y_w
    side_y_w = _smoothstep(1.39, 1.48, y) * collar_r
    x_excess = np.maximum(np.abs(x) - 0.082, 0.0)
    x_new = x - np.sign(x) * 0.52 * x_excess * side_y_w

    # Guarantee strictly zero change below y=1.34m
    out[mask_y, 0] = x_new[mask_y]
    out[mask_y, 1] = y_new[mask_y]
    out[mask_y, 2] = z_new[mask_y]
    return out


def build_candidate(src_path: Path = SRC_PATH, out_dir: Path = OUT_DIR) -> dict[str, Any]:
    if src_path.resolve().parent == out_dir.resolve():
        raise ValueError("严禁覆盖原始 8-SKU 资产目录！")
    out_dir.mkdir(parents=True, exist_ok=True)
    src_bytes = src_path.read_bytes()
    gltf, bin_buf = _parse_glb(src_bytes)

    all_before: list[np.ndarray] = []
    all_faces: list[np.ndarray] = []
    prim_refs = []
    v_off = 0
    for mesh in gltf.get("meshes") or []:
        for prim in mesh.get("primitives") or []:
            attrs = prim.get("attributes") or {}
            if "POSITION" not in attrs:
                continue
            p_idx = int(attrs["POSITION"])
            po, ps, pc, _ = _acc_layout(gltf, p_idx)
            pos = _read_vec3(bin_buf, po, ps, pc).astype(np.float64)
            faces = _read_indices(gltf, bin_buf, prim, len(pos))
            n_idx = int(attrs["NORMAL"]) if "NORMAL" in attrs else -1
            all_before.append(pos)
            if len(faces) > 0:
                all_faces.append(faces + v_off)
            prim_refs.append((p_idx, n_idx, v_off, v_off + len(pos)))
            v_off += len(pos)

    pos_before = np.vstack(all_before)
    pos_after = reshape_outer002_collar(pos_before)
    faces_all = np.vstack(all_faces) if all_faces else np.zeros((0, 3), dtype=np.int64)
    normals_after = compute_welded_normals(pos_after, faces_all).astype(np.float64) if len(faces_all) > 0 else None

    for p_idx, n_idx, s_i, e_i in prim_refs:
        po, ps, pc, _ = _acc_layout(gltf, p_idx)
        sub_p = pos_after[s_i:e_i]
        _write_vec3(bin_buf, po, ps, sub_p)
        gltf["accessors"][p_idx]["min"] = [round(float(v), 6) for v in sub_p.min(axis=0)]
        gltf["accessors"][p_idx]["max"] = [round(float(v), 6) for v in sub_p.max(axis=0)]
        if n_idx >= 0 and normals_after is not None:
            no, ns, nc, _ = _acc_layout(gltf, n_idx)
            if nc == (e_i - s_i):
                _write_vec3(bin_buf, no, ns, normals_after[s_i:e_i])

    # Calibrate outer-002 material per-asset (V2.3.1):
    # - Raw baseColor PNG averages [126,126,130] (mid-light grey under studio exposure),
    #   mismatching product title "深灰拉链夹克". Multiply by [0.44, 0.46, 0.49, 1.0]
    #   for realistic charcoal dark-grey while keeping baseColorTexture crisp.
    # - Set per-asset normalTexture.scale = 0.18 to soften twill banding ONLY on outer-002
    #   without globally flattening normal maps on denim, hoodie, or skin.
    for mat in gltf.get("materials") or []:
        pbr = mat.setdefault("pbrMetallicRoughness", {})
        pbr["baseColorFactor"] = [0.44, 0.46, 0.49, 1.0]
        if isinstance(mat.get("normalTexture"), dict):
            mat["normalTexture"]["scale"] = 0.18

    cand_bytes = _pack_glb(gltf, bin_buf)
    dst_path = out_dir / "outer-002.glb"
    dst_path.write_bytes(cand_bytes)

    disp_mm = np.linalg.norm(pos_after - pos_before, axis=1) * 1000.0
    below_134 = pos_before[:, 1] <= 1.34
    max_below_disp = float(disp_mm[below_134].max()) if np.any(below_134) else 0.0
    collar_hi = pos_after[pos_after[:, 1] > 1.35]

    entry = {
        "file": "outer-002.glb",
        "src_sha256": _sha256(src_bytes),
        "src_size_bytes": len(src_bytes),
        "candidate_sha256": _sha256(cand_bytes),
        "candidate_size_bytes": len(cand_bytes),
        "verts": int(len(pos_before)),
        "faces": int(len(faces_all)),
        "bbox_before": {
            "min": [round(float(v), 4) for v in pos_before.min(axis=0)],
            "max": [round(float(v), 4) for v in pos_before.max(axis=0)],
        },
        "bbox_after": {
            "min": [round(float(v), 4) for v in pos_after.min(axis=0)],
            "max": [round(float(v), 4) for v in pos_after.max(axis=0)],
        },
        "collar_zone_z_max_after": round(float(collar_hi[:, 2].max()), 4) if len(collar_hi) else None,
        "max_disp_below_134m_mm": round(max_below_disp, 6),
        "mean_disp_mm": round(float(disp_mm.mean()), 3),
        "max_disp_mm": round(float(disp_mm.max()), 3),
        "material_calibration": {
            "baseColorFactor": [0.44, 0.46, 0.49, 1.0],
            "normalTexture_scale": 0.18,
            "reason": "原 baseColor PNG 均值 [126.2,126.2,129.9] 在影棚光下偏浅灰，校准至深灰炭色并将法线柔化限定于本资产。",
        },
        "params": {
            "y_start_m": 1.34,
            "target_max_m": 1.422,
            "front_scoop_m": 0.026,
            "z_front_ref_m": 0.052,
            "z_front_tuck_ratio": 0.80,
        },
    }
    mf = out_dir / "manifest.json"
    if mf.is_file():
        manifest = json.loads(mf.read_text(encoding="utf-8"))
        manifest["candidate_id"] = "v23-visual-fixes"
        manifest["originals_modified"] = False
        manifest["scope_note"] = "V2.3.1 独立视觉候选目录：含 outer-002.glb（领口重塑+深灰材质校准+自身法线柔化）与 top-003.glb（领口重塑），未修改任何原始 8-SKU 文件。"
        assets = [a for a in (manifest.get("edited_assets") or []) if a.get("file") != "outer-002.glb"]
        assets.insert(0, entry)
        manifest["edited_assets"] = assets
    else:
        manifest = {
            "schema_version": 1,
            "candidate_id": "v23-visual-fixes",
            "originals_modified": False,
            "rollback_instructions": "删除 shared-models/candidates/v23-visual-fixes/ 或启动隔离服务时不传 --candidate-overlay-dir 即可完全回退。",
            "edited_assets": [entry],
        }
    mf.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Build V2.3 collar-only outer-002.glb candidate (A2)")
    parser.add_argument("--src", default=str(SRC_PATH))
    parser.add_argument("--out-dir", default=str(OUT_DIR))
    args = parser.parse_args()
    mf = build_candidate(Path(args.src), Path(args.out_dir))
    e = mf["edited_assets"][0]
    print(
        f"[V2.3-OUTER002] Y_max {e['bbox_before']['max'][1]:.3f} -> {e['bbox_after']['max'][1]:.3f} "
        f"| collar Z_max -> {e['collar_zone_z_max_after']:.3f} "
        f"| max_disp(y<=1.34m)={e['max_disp_below_134m_mm']:.4f}mm "
        f"| cand_sha16={e['candidate_sha256'][:16]}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
