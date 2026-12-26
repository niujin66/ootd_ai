"""Build V2.3.1 precision collar-only candidate for top-003.glb (Task 3).

Root cause diagnosed on ``shared-models/fullbody-2dgs-v5-ecommerce-8sku/top-003.glb``:
- Raw asset collar extends up to ``Y_max = 1.519 m`` and ``Z_max = +0.138 m``, wrapping
  up over the person's mouth and lower nose (visible as a hazy-blue "mask" in Case 11/12).
- Baseline ``top-002.glb`` terminates at ``Y_max = 1.403 m``.

This tool leaves ALL vertices with ``y <= 1.32 m`` (chest, sleeves, hem, armpits, seams)
100% untouched (``max_disp == 0.0000 mm``) and smoothly reshapes ONLY the high collar tube
into a realistic low shirt collar sitting cleanly beneath the chin, recomputing welded
normals while preserving UVs, textures, materials, indices, and node transforms.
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

SRC_PATH = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku" / "top-003.glb"
OUT_DIR = REPO_DIR / "shared-models" / "candidates" / "v23-visual-fixes"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def reshape_top003_collar(pos: np.ndarray) -> np.ndarray:
    """Smoothly reshape ONLY top-003's oversized collar (y > 1.32m), preserving body/sleeves/hem."""
    out = pos.copy().astype(np.float64)
    x = out[:, 0]
    y = out[:, 1]
    z = out[:, 2]

    y_start = 1.32
    y_orig_max = float(y.max())
    mask_y = y > y_start
    if not np.any(mask_y):
        return out

    # Smooth horizontal mask targeting only the central neck collar (keeps shoulders intact)
    collar_r = 1.0 - _smoothstep(0.095, 0.175, np.abs(x))

    # 1) Compress collar height from [1.32, 1.519] -> [1.32, 1.398] (below top-002's 1.403m)
    target_max = 1.398
    u = np.clip((y - y_start) / max(y_orig_max - y_start, 1e-6), 0.0, 1.0)
    y_comp = y_start + (target_max - y_start) * np.power(u, 0.86)
    y_new = y + (y_comp - y) * collar_r
    collar_cap = (y > 1.36) & (np.abs(x) < 0.145)
    y_new = np.where(collar_cap, np.minimum(y_new, 1.398), y_new)

    # 2) Natural open-shirt front dip (~3.0 cm at center front throat below chin)
    front_w = _smoothstep(-0.01, 0.055, z)
    center_w = 1.0 - _smoothstep(0.02, 0.09, np.abs(x))
    top_w = _smoothstep(1.335, 1.39, y_new)
    scoop = 0.030 * front_w * center_w * top_w * collar_r
    y_new = y_new - scoop

    # 3) Tuck oversized front/back/side collar rim inward so it sits neatly around the neck base
    neck_y_w = _smoothstep(1.33, 1.41, y) * collar_r
    z_front_excess = np.maximum(z - 0.048, 0.0)
    z_new = z - 0.78 * z_front_excess * neck_y_w
    z_back_excess = np.maximum(-z - 0.088, 0.0)
    z_new = z_new + 0.55 * z_back_excess * neck_y_w
    side_y_w = _smoothstep(1.36, 1.45, y) * collar_r
    x_excess = np.maximum(np.abs(x) - 0.072, 0.0)
    x_new = x - np.sign(x) * 0.48 * x_excess * side_y_w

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
    pos_after = reshape_top003_collar(pos_before)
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

    cand_bytes = _pack_glb(gltf, bin_buf)
    dst_path = out_dir / "top-003.glb"
    dst_path.write_bytes(cand_bytes)

    disp_mm = np.linalg.norm(pos_after - pos_before, axis=1) * 1000.0
    below_132 = pos_before[:, 1] <= 1.32
    max_below_disp = float(disp_mm[below_132].max()) if np.any(below_132) else 0.0
    collar_hi = pos_after[pos_after[:, 1] > 1.34]

    entry = {
        "file": "top-003.glb",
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
        "collar_zone_z_max_after": round(float(collar_hi[:, 2].max()), 4) if len(collar_hi) else 0.0,
        "max_disp_below_132m_mm": round(max_below_disp, 4),
        "mean_disp_mm": round(float(disp_mm.mean()), 3),
        "max_disp_mm": round(float(disp_mm.max()), 3),
        "params": {
            "y_start_m": 1.32,
            "target_max_m": 1.398,
            "front_scoop_m": 0.030,
            "z_front_ref_m": 0.048,
            "z_front_tuck_ratio": 0.78,
        },
    }

    mf = out_dir / "manifest.json"
    if mf.is_file():
        manifest = json.loads(mf.read_text(encoding="utf-8"))
        manifest["candidate_id"] = "v23-visual-fixes"
        manifest["scope_note"] = "V2.3.1 独立视觉候选目录：含 outer-002.glb 与 top-003.glb 领口精准重塑，未修改任何原始 8-SKU 文件。"
        assets = [a for a in (manifest.get("edited_assets") or []) if a.get("file") != "top-003.glb"]
        assets.append(entry)
        manifest["edited_assets"] = assets
    else:
        manifest = {
            "schema_version": 1,
            "candidate_id": "v23-visual-fixes",
            "originals_modified": False,
            "rollback_instructions": "删除 shared-models/candidates/v23-visual-fixes/ 或启动服务时不传 --candidate-overlay-dir 即可回退。",
            "edited_assets": [entry],
        }
    mf.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return entry


def main() -> int:
    parser = argparse.ArgumentParser(description="Build V2.3.1 collar-only candidate for top-003.glb")
    parser.add_argument("--src", default=str(SRC_PATH))
    parser.add_argument("--out-dir", default=str(OUT_DIR))
    args = parser.parse_args()
    entry = build_candidate(Path(args.src), Path(args.out_dir))
    print(json.dumps(entry, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
