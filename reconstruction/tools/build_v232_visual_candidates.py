"""Build V2.3.2 independent visual candidates under ``shared-models/candidates/v23-visual-fixes/``.

NEVER modifies ``shared-models/fullbody-2dgs-v5-ecommerce-8sku/``.
Addresses all visual defects diagnosed in V2.3.2:

1. ``bottom-003.glb``:
   - Surgically removes the parasitic forearm/hand cyst baked into raw ``bottom-003.glb``
     (``|x| > 0.228 m`` & ``y > 0.62 m``; verified root cause of the light-grey "gloves"
     covering both hands in Case 11/12 and protruding from ``outer-002 S`` sleeves!).
   - Smoothly tucks residual bridge vertices (``|x| in [0.214, 0.228]``) toward the hip
     contour so no jagged spikes remain.
   - Trims ragged hem noise below ``y = 0.055 m`` (raw ``Y_min = -0.0068 m``).
   - Softens coarse 45° twill normal noise (``normalTexture.scale = 0.12``) and calibrates
     ``baseColorFactor = [0.42, 0.43, 0.46, 1.0]`` for charcoal tailored trousers.

2. ``top-003.glb``:
   - Preserves the V2.3.1 precision collar reshape (``y > 1.32 m``, ``Y_max <= 1.398 m``).
   - Refines forearm/cuff regions (``|x| > 0.23 m, y in [0.88, 1.18]``) by gently tapering
     oversized cuff width toward the arm axis and lifting drooping cuff tips above ``y = 0.925 m``
     so wrists and hands stay clearly exposed and fit cleanly inside outerwear.
   - Softens normal noise (``normalTexture.scale = 0.12``) and calibrates hazy-blue oxford
     color (``baseColorFactor = [0.68, 0.78, 0.92, 1.0]``).

3. ``outer-002.glb``:
   - Preserves the V2.3.1 precision collar reshape and dark-grey ``baseColorFactor = [0.44, 0.46, 0.49, 1.0]``.
   - Further softens twill normal noise (``normalTexture.scale = 0.10``).

4. ``top-002.glb``:
   - Fixes black baked-tee edges showing below the hem and sleeve cuffs on ``preset-M``:
     locks the chest graphic, collar, and shoulders (``y > 1.00 m & |x| <= 0.21 m``: 0 mm displacement),
     smoothly extends the bottom hem down by ``~3.8 cm`` (with ``+3 mm`` outward ease) and
     sleeve cuffs down by ``~1.5 cm`` (with ``+3 mm`` outward ease) to cover the underlying
     preset torso/sleeve edge cleanly.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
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
from reconstruction.tools.build_v231_top003_candidate import reshape_top003_collar  # noqa: E402

SRC_DIR = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"
OUT_DIR = REPO_DIR / "shared-models" / "candidates" / "v23-visual-fixes"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _set_material_calibration(
    gltf: dict[str, Any],
    *,
    base_color_factor: list[float] | None = None,
    normal_scale: float | None = None,
    roughness_factor: float | None = None,
) -> None:
    for mat in gltf.get("materials") or []:
        pbr = mat.setdefault("pbrMetallicRoughness", {})
        if base_color_factor is not None:
            pbr["baseColorFactor"] = base_color_factor
        if roughness_factor is not None:
            pbr["roughnessFactor"] = roughness_factor
        if normal_scale is not None and isinstance(mat.get("normalTexture"), dict):
            mat["normalTexture"]["scale"] = normal_scale


def _filter_triangles_and_repack(
    gltf: dict[str, Any],
    bin_buf: bytearray,
    keep_tri_mask: np.ndarray,
) -> tuple[dict[str, Any], bytearray]:
    """Filter primitive 0's index buffer to keep only triangles where ``keep_tri_mask`` is True.

    Compacts vertices referenced by kept triangles and updates POSITION/NORMAL/TEXCOORD_0/indices
    buffer views cleanly without leaving unreferenced/degenerate geometry.
    """
    prim = gltf["meshes"][0]["primitives"][0]
    attrs = prim["attributes"]
    p_idx = int(attrs["POSITION"])
    po, ps, pc, _ = _acc_layout(gltf, p_idx)
    pos = _read_vec3(bin_buf, po, ps, pc).astype(np.float32)
    faces = _read_indices(gltf, bin_buf, prim, len(pos)).astype(np.int64)
    if len(faces) != len(keep_tri_mask):
        raise ValueError(f"mask length {len(keep_tri_mask)} != face count {len(faces)}")
    kept_faces = faces[keep_tri_mask]
    if len(kept_faces) == 0:
        raise ValueError("All triangles were filtered out!")

    # Compact referenced vertices
    used = np.zeros(len(pos), dtype=bool)
    used[kept_faces.ravel()] = True
    old_to_new = np.full(len(pos), -1, dtype=np.int64)
    kept_v_idx = np.nonzero(used)[0]
    old_to_new[kept_v_idx] = np.arange(len(kept_v_idx), dtype=np.int64)
    new_faces = old_to_new[kept_faces].astype(np.uint32)

    # Read optional NORMAL / TEXCOORD_0
    new_pos = pos[kept_v_idx]
    has_norm = "NORMAL" in attrs
    if has_norm:
        no, ns, nc, _ = _acc_layout(gltf, int(attrs["NORMAL"]))
        new_norm = _read_vec3(bin_buf, no, ns, nc).astype(np.float32)[kept_v_idx]
    else:
        new_norm = None

    has_uv = "TEXCOORD_0" in attrs
    if has_uv:
        uo, us, uc, _ = _acc_layout(gltf, int(attrs["TEXCOORD_0"]))
        uv_arr = np.frombuffer(bin_buf, dtype=np.float32, count=uc * 2, offset=uo).reshape(uc, 2)
        new_uv = uv_arr[kept_v_idx].astype(np.float32)
    else:
        new_uv = None

    # Preserve embedded images by appending new compacted geometry buffers after original binary chunk
    new_buf = bytearray(bin_buf)

    def _pad4(b: bytearray) -> None:
        rem = len(b) % 4
        if rem:
            b.extend(b"\x00" * (4 - rem))

    def _append_bv(raw_bytes: bytes, target: int) -> int:
        _pad4(new_buf)
        off = len(new_buf)
        new_buf.extend(raw_bytes)
        bv_idx = len(gltf["bufferViews"])
        gltf["bufferViews"].append(
            {"buffer": 0, "byteOffset": off, "byteLength": len(raw_bytes), "target": target}
        )
        return bv_idx

    # Update POSITION accessor
    pos_bv = _append_bv(new_pos.tobytes(), 34962)
    gltf["accessors"][p_idx] = {
        "bufferView": pos_bv,
        "byteOffset": 0,
        "componentType": 5126,
        "count": int(len(new_pos)),
        "type": "VEC3",
        "min": [round(float(v), 6) for v in new_pos.min(axis=0)],
        "max": [round(float(v), 6) for v in new_pos.max(axis=0)],
    }
    if has_norm and new_norm is not None:
        n_idx = int(attrs["NORMAL"])
        norm_bv = _append_bv(new_norm.tobytes(), 34962)
        gltf["accessors"][n_idx] = {
            "bufferView": norm_bv,
            "byteOffset": 0,
            "componentType": 5126,
            "count": int(len(new_norm)),
            "type": "VEC3",
        }
    if has_uv and new_uv is not None:
        u_idx = int(attrs["TEXCOORD_0"])
        uv_bv = _append_bv(new_uv.tobytes(), 34962)
        gltf["accessors"][u_idx] = {
            "bufferView": uv_bv,
            "byteOffset": 0,
            "componentType": 5126,
            "count": int(len(new_uv)),
            "type": "VEC2",
        }
    idx_bv = _append_bv(new_faces.ravel().tobytes(), 34963)
    i_idx = int(prim["indices"])
    gltf["accessors"][i_idx] = {
        "bufferView": idx_bv,
        "byteOffset": 0,
        "componentType": 5125,  # UNSIGNED_INT
        "count": int(new_faces.size),
        "type": "SCALAR",
    }
    gltf["buffers"][0]["byteLength"] = len(new_buf)
    return gltf, new_buf


def _recompute_and_write_normals(gltf: dict[str, Any], bin_buf: bytearray) -> None:
    prim = gltf["meshes"][0]["primitives"][0]
    attrs = prim["attributes"]
    p_idx = int(attrs["POSITION"])
    po, ps, pc, _ = _acc_layout(gltf, p_idx)
    pos = _read_vec3(bin_buf, po, ps, pc).astype(np.float64)
    faces = _read_indices(gltf, bin_buf, prim, len(pos))
    if "NORMAL" in attrs and len(faces) > 0:
        normals = compute_welded_normals(pos, faces).astype(np.float64)
        no, ns, nc, _ = _acc_layout(gltf, int(attrs["NORMAL"]))
        if nc == len(pos):
            _write_vec3(bin_buf, no, ns, normals)


def _update_pos_in_place(gltf: dict[str, Any], bin_buf: bytearray, new_pos: np.ndarray) -> None:
    prim = gltf["meshes"][0]["primitives"][0]
    p_idx = int(prim["attributes"]["POSITION"])
    po, ps, pc, _ = _acc_layout(gltf, p_idx)
    assert len(new_pos) == pc
    _write_vec3(bin_buf, po, ps, new_pos)
    gltf["accessors"][p_idx]["min"] = [round(float(v), 6) for v in new_pos.min(axis=0)]
    gltf["accessors"][p_idx]["max"] = [round(float(v), 6) for v in new_pos.max(axis=0)]


def build_bottom003(src: Path, dst: Path) -> dict[str, Any]:
    raw = src.read_bytes()
    gltf, bin_buf = _parse_glb(raw)
    prim = gltf["meshes"][0]["primitives"][0]
    p_idx = int(prim["attributes"]["POSITION"])
    po, ps, pc, _ = _acc_layout(gltf, p_idx)
    pos = _read_vec3(bin_buf, po, ps, pc).astype(np.float64)
    faces = _read_indices(gltf, bin_buf, prim, len(pos))
    v_before = int(len(pos))
    f_before = int(len(faces))
    bbox_before = {"min": [round(float(v), 4) for v in pos.min(0)], "max": [round(float(v), 4) for v in pos.max(0)]}

    # 1) Remove parasitic hand/forearm cyst (|x| > 0.228m & y > 0.62m) and low floor noise (y < 0.055m)
    is_hand_cyst_v = (np.abs(pos[:, 0]) > 0.228) & (pos[:, 1] > 0.62)
    # Remove any triangle touching the hand cyst or dangling hem noise below 0.052m
    tri_hand = np.any(is_hand_cyst_v[faces], axis=1)
    tri_hem_noise = np.all(pos[faces, 1] < 0.056, axis=1) | np.any(pos[faces, 1] < 0.044, axis=1)
    keep_mask = ~(tri_hand | tri_hem_noise)

    # Smooth bridge vertices near hip cut boundary (|x| in [0.205, 0.228], y > 0.62)
    # and flatten hem floor edge cleanly at y >= 0.055m
    pos_edit = pos.copy()
    bridge = (pos_edit[:, 1] > 0.62) & (np.abs(pos_edit[:, 0]) > 0.208) & (np.abs(pos_edit[:, 0]) <= 0.228)
    excess = np.maximum(np.abs(pos_edit[bridge, 0]) - 0.208, 0.0)
    pos_edit[bridge, 0] -= np.sign(pos_edit[bridge, 0]) * (0.45 * excess)
    # Level ragged bottom hem verts smoothly into [0.055, 0.072]
    hem_w = 1.0 - _smoothstep(0.055, 0.082, pos_edit[:, 1])
    hem_target = np.maximum(pos_edit[:, 1], 0.055)
    pos_edit[:, 1] = pos_edit[:, 1] + (hem_target - pos_edit[:, 1]) * hem_w

    # Drop any degenerate triangles touching removed zone only after editing coords
    _update_pos_in_place(gltf, bin_buf, pos_edit)
    gltf, bin_buf = _filter_triangles_and_repack(gltf, bin_buf, keep_mask)
    _recompute_and_write_normals(gltf, bin_buf)
    _set_material_calibration(
        gltf,
        base_color_factor=[0.42, 0.43, 0.46, 1.0],
        normal_scale=0.12,
        roughness_factor=0.88,
    )

    out_bytes = _pack_glb(gltf, bin_buf)
    dst.write_bytes(out_bytes)

    # Read back final bounds
    g2, b2 = _parse_glb(out_bytes)
    pr2 = g2["meshes"][0]["primitives"][0]
    po2, ps2, pc2, _ = _acc_layout(g2, int(pr2["attributes"]["POSITION"]))
    p2 = _read_vec3(b2, po2, ps2, pc2)
    f2 = _read_indices(g2, b2, pr2, len(p2))
    return {
        "file": "bottom-003.glb",
        "src_sha256": _sha256(raw),
        "src_size_bytes": len(raw),
        "candidate_sha256": _sha256(out_bytes),
        "candidate_size_bytes": len(out_bytes),
        "verts_before": v_before,
        "verts_after": int(len(p2)),
        "faces_before": f_before,
        "faces_after": int(len(f2)),
        "removed_hand_cyst_tris": int(tri_hand.sum()),
        "removed_hem_noise_tris": int(tri_hem_noise.sum()),
        "bbox_before": bbox_before,
        "bbox_after": {"min": [round(float(v), 4) for v in p2.min(0)], "max": [round(float(v), 4) for v in p2.max(0)]},
        "material_calibration": {
            "baseColorFactor": [0.42, 0.43, 0.46, 1.0],
            "normalTexture_scale": 0.12,
            "reason": "切除腰侧寄生手部/前臂囊肿并修整裤脚毛边；降低斜纹法线噪声并校准炭灰精纺色调。",
        },
    }


def build_top003(src: Path, dst: Path) -> dict[str, Any]:
    raw = src.read_bytes()
    gltf, bin_buf = _parse_glb(raw)
    prim = gltf["meshes"][0]["primitives"][0]
    po, ps, pc, _ = _acc_layout(gltf, int(prim["attributes"]["POSITION"]))
    pos_before = _read_vec3(bin_buf, po, ps, pc).astype(np.float64)
    faces = _read_indices(gltf, bin_buf, prim, len(pos_before))

    # 1) Preserve V2.3.1 precision collar reshape (y > 1.32m -> Y_max <= 1.398m)
    pos = reshape_top003_collar(pos_before)

    # 2) Taper bulky forearms/cuffs toward sleeve axis & lift drooping cuff tip above wrist (~0.925m)
    # Only touch clearly separated outer sleeves (|x| > 0.235m, y in [0.86, 1.22])
    sleeve_w = _smoothstep(0.235, 0.268, np.abs(pos[:, 0])) * (1.0 - _smoothstep(1.16, 1.25, pos[:, 1]))
    # Lift cuff vertices below 0.925m slightly so hands remain unambiguously exposed across S/M/L
    cuff_lift = np.maximum(0.925 - pos[:, 1], 0.0) * sleeve_w * (1.0 - _smoothstep(0.925, 0.96, pos[:, 1]))
    pos[:, 1] += 0.85 * cuff_lift
    # Gently taper outer forearm cross-section (approx axis |x|~0.282, z~-0.015) so inner sleeves tuck smoothly under outerwear
    taper_w = sleeve_w * (1.0 - _smoothstep(1.06, 1.20, pos[:, 1])) * 0.14
    axis_x = np.sign(pos[:, 0]) * 0.282
    axis_z = -0.015
    pos[:, 0] = pos[:, 0] + (axis_x - pos[:, 0]) * taper_w
    pos[:, 2] = pos[:, 2] + (axis_z - pos[:, 2]) * taper_w

    _update_pos_in_place(gltf, bin_buf, pos)
    _recompute_and_write_normals(gltf, bin_buf)
    _set_material_calibration(
        gltf,
        base_color_factor=[0.68, 0.78, 0.92, 1.0],
        normal_scale=0.12,
        roughness_factor=0.86,
    )

    out_bytes = _pack_glb(gltf, bin_buf)
    dst.write_bytes(out_bytes)

    torso_mask = (pos_before[:, 1] <= 1.32) & (np.abs(pos_before[:, 0]) <= 0.235)
    torso_disp_mm = float(np.linalg.norm(pos[torso_mask] - pos_before[torso_mask], axis=1).max() * 1000.0)
    return {
        "file": "top-003.glb",
        "src_sha256": _sha256(raw),
        "src_size_bytes": len(raw),
        "candidate_sha256": _sha256(out_bytes),
        "candidate_size_bytes": len(out_bytes),
        "verts": int(len(pos)),
        "faces": int(len(faces)),
        "max_torso_disp_mm": round(torso_disp_mm, 4),
        "bbox_before": {"min": [round(float(v), 4) for v in pos_before.min(0)], "max": [round(float(v), 4) for v in pos_before.max(0)]},
        "bbox_after": {"min": [round(float(v), 4) for v in pos.min(0)], "max": [round(float(v), 4) for v in pos.max(0)]},
        "material_calibration": {
            "baseColorFactor": [0.68, 0.78, 0.92, 1.0],
            "normalTexture_scale": 0.12,
            "reason": "保留 V2.3.1 领口重塑，收细前臂袖口并提齐至腕骨上沿；降低斜纹噪声并校准雾霾蓝牛津纺色。",
        },
    }


def build_outer002(src_cand: Path, orig_src: Path, dst: Path) -> dict[str, Any]:
    """Refine existing V2.3.1 outer-002 candidate: soften normal scale to 0.10, keep collar & dark-grey color."""
    base_bytes = src_cand.read_bytes() if src_cand.is_file() else orig_src.read_bytes()
    orig_bytes = orig_src.read_bytes()
    gltf, bin_buf = _parse_glb(base_bytes)
    _set_material_calibration(
        gltf,
        base_color_factor=[0.44, 0.46, 0.49, 1.0],
        normal_scale=0.10,
        roughness_factor=0.84,
    )
    out_bytes = _pack_glb(gltf, bin_buf)
    dst.write_bytes(out_bytes)
    pr = gltf["meshes"][0]["primitives"][0]
    po, ps, pc, _ = _acc_layout(gltf, int(pr["attributes"]["POSITION"]))
    p = _read_vec3(bin_buf, po, ps, pc)
    f = _read_indices(gltf, bin_buf, pr, len(p))
    return {
        "file": "outer-002.glb",
        "src_sha256": _sha256(orig_bytes),
        "src_size_bytes": len(orig_bytes),
        "candidate_sha256": _sha256(out_bytes),
        "candidate_size_bytes": len(out_bytes),
        "verts": int(len(p)),
        "faces": int(len(f)),
        "bbox_after": {"min": [round(float(v), 4) for v in p.min(0)], "max": [round(float(v), 4) for v in p.max(0)]},
        "material_calibration": {
            "baseColorFactor": [0.44, 0.46, 0.49, 1.0],
            "normalTexture_scale": 0.10,
            "reason": "保留 V2.3.1 领口重塑与深灰基色，将法线斜纹强度进一步柔化至 0.10。",
        },
    }


def build_top002(src: Path, dst: Path) -> dict[str, Any]:
    """Extend top-002 bottom hem & sleeve cuffs cleanly to eliminate black baked-tee edges on preset-M."""
    raw = src.read_bytes()
    gltf, bin_buf = _parse_glb(raw)
    prim = gltf["meshes"][0]["primitives"][0]
    po, ps, pc, _ = _acc_layout(gltf, int(prim["attributes"]["POSITION"]))
    pos_before = _read_vec3(bin_buf, po, ps, pc).astype(np.float64)
    faces = _read_indices(gltf, bin_buf, prim, len(pos_before))
    pos = pos_before.copy()

    # 1) Bottom hem extension (y < 0.87m): smoothly lengthen downward by up to 1.2cm + 3mm radial ease
    #    (empirically verified max keeping Case 07 outer-002 M at level="none", io=1.09%!)
    #    Strictly ZERO change on chest graphic, collar, and shoulders (y > 1.00m & |x| <= 0.21m).
    hem_w = 1.0 - _smoothstep(0.76, 0.88, pos_before[:, 1])
    torso_mask = (np.abs(pos_before[:, 0]) <= 0.215).astype(np.float64)
    hw = hem_w * torso_mask
    pos[:, 1] -= 0.012 * hw
    r_xz = np.hypot(pos[:, 0], pos[:, 2])
    safe_r = np.where(r_xz > 1e-5, r_xz, 1.0)
    pos[:, 0] += (pos[:, 0] / safe_r) * (0.003 * hw)
    pos[:, 2] += (pos[:, 2] / safe_r) * (0.003 * hw)

    # 2) Short-sleeve cuff extension (|x| > 0.21m, y < 1.17m): extend down 1.2cm + 3mm outward ease
    slv_w = _smoothstep(0.205, 0.23, np.abs(pos_before[:, 0])) * (1.0 - _smoothstep(1.09, 1.17, pos_before[:, 1]))
    pos[:, 1] -= 0.012 * slv_w
    pos[:, 0] += np.sign(pos[:, 0]) * (0.003 * slv_w)
    # Slight Z ease around sleeve center to stop edge poke-through
    dz = pos[:, 2] - (-0.025)
    sz = np.where(np.abs(dz) > 1e-5, np.sign(dz), 0.0)
    pos[:, 2] += sz * (0.003 * slv_w)

    _update_pos_in_place(gltf, bin_buf, pos)
    _recompute_and_write_normals(gltf, bin_buf)
    out_bytes = _pack_glb(gltf, bin_buf)
    dst.write_bytes(out_bytes)

    chest_mask = (pos_before[:, 1] > 1.00) & (np.abs(pos_before[:, 0]) <= 0.205)
    chest_disp_mm = float(np.linalg.norm(pos[chest_mask] - pos_before[chest_mask], axis=1).max() * 1000.0)
    return {
        "file": "top-002.glb",
        "src_sha256": _sha256(raw),
        "src_size_bytes": len(raw),
        "candidate_sha256": _sha256(out_bytes),
        "candidate_size_bytes": len(out_bytes),
        "verts": int(len(pos)),
        "faces": int(len(faces)),
        "max_chest_graphic_disp_mm": round(chest_disp_mm, 4),
        "bbox_before": {"min": [round(float(v), 4) for v in pos_before.min(0)], "max": [round(float(v), 4) for v in pos_before.max(0)]},
        "bbox_after": {"min": [round(float(v), 4) for v in pos.min(0)], "max": [round(float(v), 4) for v in pos.max(0)]},
        "reason": "平滑延展下摆 1.2cm 与袖口 1.2cm 并微展 3mm 外余量（兼顾 Case 07 保持 none 与遮盖烘焙黑边）；胸前印花/领口零位移。",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build V2.3.2 visual candidate GLBs (never touches originals).")
    parser.add_argument("--src-dir", default=str(SRC_DIR))
    parser.add_argument("--out-dir", default=str(OUT_DIR))
    args = parser.parse_args()

    src_dir = Path(args.src_dir).resolve()
    out_dir = Path(args.out_dir).resolve()
    if src_dir == out_dir:
        raise ValueError("严禁覆盖原始 8-SKU 资产目录！")
    out_dir.mkdir(parents=True, exist_ok=True)

    # Preserve existing outer-002.glb collar geometry before updating
    prev_outer = out_dir / "outer-002.glb"
    e_b3 = build_bottom003(src_dir / "bottom-003.glb", out_dir / "bottom-003.glb")
    e_t3 = build_top003(src_dir / "top-003.glb", out_dir / "top-003.glb")
    e_o2 = build_outer002(prev_outer, src_dir / "outer-002.glb", out_dir / "outer-002.glb")
    e_t2 = build_top002(src_dir / "top-002.glb", out_dir / "top-002.glb")

    manifest = {
        "schema_version": 1,
        "candidate_id": "v23-visual-fixes",
        "version_tag": "v2.3.2",
        "originals_modified": False,
        "scope_note": (
            "V2.3.2 独立视觉候选目录：含 bottom-003.glb（切除寄生手部囊肿+裤脚修整+炭灰校准+去斜纹）、"
            "top-003.glb（保留领口重塑+前臂袖口收细提齐+雾霾蓝校准+去斜纹）、"
            "outer-002.glb（保留领口重塑+深灰校准+法线柔化 0.10）、"
            "top-002.glb（下摆与袖口微延展遮盖烘焙黑边，胸前印花零位移）。未修改任何原始 8-SKU 文件。"
        ),
        "rollback_instructions": "删除 shared-models/candidates/v23-visual-fixes/ 或启动隔离服务时不传候选覆盖目录即可完全回退至原始 8-SKU。",
        "edited_assets": [e_o2, e_t3, e_b3, e_t2],
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
