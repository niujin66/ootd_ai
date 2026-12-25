"""Build withdrawable V2.2 candidate garment assets without modifying originals (T13/T14).

Reads strictly read-only from ``shared-models/fullbody-2dgs-v5-ecommerce-8sku/``
and writes edited candidates + ``manifest.json`` into
``shared-models/candidates/v22-asset-fixes/``.

Preserves glTF JSON structure, materials, textures, UVs, indices, and vertex counts.
Updates POSITION min/max bounds and recomputes welded vertex normals cleanly.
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
    _parse_glb,
    _pack_glb,
    _read_indices,
    _read_vec3,
)
from reconstruction.garment_adaptation.smoothing import compute_welded_normals  # noqa: E402

SRC_DIR = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"
OUT_DIR = REPO_DIR / "shared-models" / "candidates" / "v22-asset-fixes"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_vec3(bin_buf: bytearray, offset: int, stride: int, arr: np.ndarray) -> None:
    f32 = np.asarray(arr, dtype="<f4")
    if stride == 12:
        raw = f32.tobytes()
        bin_buf[offset : offset + len(raw)] = raw
    else:
        for i in range(len(f32)):
            struct.pack_into("<3f", bin_buf, offset + i * stride, float(f32[i, 0]), float(f32[i, 1]), float(f32[i, 2]))


def _smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / max(edge1 - edge0, 1e-8), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _edit_glb_positions(
    src_bytes: bytes,
    transform_fn,
) -> tuple[bytes, dict[str, Any]]:
    gltf, bin_buf = _parse_glb(src_bytes)
    all_before: list[np.ndarray] = []
    all_after: list[np.ndarray] = []
    all_faces: list[np.ndarray] = []
    prim_refs: list[tuple[dict[str, Any], int, int, int, int, int]] = []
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
            prim_refs.append((prim, p_idx, n_idx, v_off, v_off + len(pos), po))
            v_off += len(pos)

    if not all_before:
        raise ValueError("GLB 不包含任何 POSITION 顶点")

    pos_before = np.vstack(all_before)
    pos_after = transform_fn(pos_before.copy())
    faces_all = np.vstack(all_faces) if all_faces else np.zeros((0, 3), dtype=np.int64)
    normals_after = compute_welded_normals(pos_after, faces_all).astype(np.float64) if len(faces_all) > 0 else None

    for prim, p_idx, n_idx, s_i, e_i, _ in prim_refs:
        po, ps, pc, _ = _acc_layout(gltf, p_idx)
        sub_p = pos_after[s_i:e_i]
        _write_vec3(bin_buf, po, ps, sub_p)
        p_acc = gltf["accessors"][p_idx]
        p_acc["min"] = [round(float(v), 6) for v in sub_p.min(axis=0)]
        p_acc["max"] = [round(float(v), 6) for v in sub_p.max(axis=0)]
        if n_idx >= 0 and normals_after is not None:
            no, ns, nc, _ = _acc_layout(gltf, n_idx)
            if nc == (e_i - s_i):
                _write_vec3(bin_buf, no, ns, normals_after[s_i:e_i])
        all_after.append(sub_p)

    out_bytes = _pack_glb(gltf, bin_buf)
    disp_mm = np.linalg.norm(pos_after - pos_before, axis=1) * 1000.0
    stats = {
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
        "mean_disp_mm": round(float(disp_mm.mean()), 3),
        "p95_disp_mm": round(float(np.percentile(disp_mm, 95)), 3),
        "max_disp_mm": round(float(disp_mm.max()), 3),
    }
    return out_bytes, stats


def _transform_top003(pos: np.ndarray) -> np.ndarray:
    """Lower top-003 high collar (1.519m -> ~1.425m) and gently tuck inner-elbow/hem margins."""
    y = pos[:, 1].copy()
    x = pos[:, 0].copy()
    z = pos[:, 2].copy()

    # 1) Smooth collar compression above y=1.35m so max Y moves from ~1.519m to ~1.425m
    collar_start = 1.35
    collar_orig_max = float(y.max())
    collar_target_max = 1.425
    if collar_orig_max > collar_target_max:
        mask_hi = y > collar_start
        u = (y[mask_hi] - collar_start) / max(collar_orig_max - collar_start, 1e-6)
        new_span = collar_target_max - collar_start
        # Monotonic smooth compression keeping shoulder base continuous
        pos[mask_hi, 1] = collar_start + new_span * np.power(np.clip(u, 0.0, 1.0), 0.90)

    # 2) Subtle inner-sleeve/elbow radial tuck (only on arm zone |x| in [0.16, 0.30], y in [0.95, 1.24])
    arm_w = _smoothstep(0.15, 0.21, np.abs(x)) * (1.0 - _smoothstep(0.28, 0.33, np.abs(x)))
    arm_y_w = _smoothstep(0.92, 1.02, y) * (1.0 - _smoothstep(1.18, 1.28, y))
    sleeve_w = arm_w * arm_y_w
    # Tuck slightly toward torso midline in X and soften Z bulge (~8mm max)
    pos[:, 0] = x - np.sign(x) * 0.008 * sleeve_w
    pos[:, 2] = z * (1.0 - 0.05 * sleeve_w)

    # 3) Gentle hem tuck (bottom 6 cm of shirt above y_min) so inner hem doesn't poke under outer-001
    y_min = float(y.min())
    hem_w = 1.0 - _smoothstep(y_min + 0.005, y_min + 0.075, y)
    pos[:, 0] = pos[:, 0] * (1.0 - 0.035 * hem_w)
    pos[:, 2] = pos[:, 2] * (1.0 - 0.045 * hem_w)
    # Lift hem slightly (+1.2 cm max) from 0.740m -> ~0.752m closer to top-002 (0.760m)
    pos[:, 1] = pos[:, 1] + 0.012 * hem_w
    return pos


def _transform_outer002(pos: np.ndarray) -> np.ndarray:
    """Lower outer-002 towering stand collar (1.560m -> ~1.470m) preserving shoulders & zipper."""
    y = pos[:, 1].copy()
    collar_start = 1.40
    collar_orig_max = float(y.max())
    collar_target_max = 1.470
    if collar_orig_max > collar_target_max:
        mask_hi = y > collar_start
        u = (y[mask_hi] - collar_start) / max(collar_orig_max - collar_start, 1e-6)
        new_span = collar_target_max - collar_start
        pos[mask_hi, 1] = collar_start + new_span * np.power(np.clip(u, 0.0, 1.0), 0.92)
    return pos


def _inspect_bounds(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    gltf, bin_buf = _parse_glb(raw)
    pts = []
    for mesh in gltf.get("meshes") or []:
        for prim in mesh.get("primitives") or []:
            attrs = prim.get("attributes") or {}
            if "POSITION" not in attrs:
                continue
            po, ps, pc, _ = _acc_layout(gltf, int(attrs["POSITION"]))
            pts.append(_read_vec3(bin_buf, po, ps, pc).astype(np.float64))
    arr = np.vstack(pts)
    return {
        "sha256": _sha256(raw),
        "size_bytes": len(raw),
        "bbox_min": [round(float(v), 4) for v in arr.min(axis=0)],
        "bbox_max": [round(float(v), 4) for v in arr.max(axis=0)],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build withdrawable V2.2 candidate garment assets (T14)")
    parser.add_argument("--src-dir", default=str(SRC_DIR))
    parser.add_argument("--out-dir", default=str(OUT_DIR))
    args = parser.parse_args()

    src_dir = Path(args.src_dir).resolve()
    out_dir = Path(args.out_dir).resolve()
    if src_dir == out_dir:
        raise ValueError("严禁覆盖原始资产目录！--out-dir 必须独立于 --src-dir")
    out_dir.mkdir(parents=True, exist_ok=True)

    edits = [
        (
            "top-003.glb",
            _transform_top003,
            "压低高领顶缘至 ~1.425m（消除遮嘴），温和收拢内袖弯（≤8mm）与下摆（上提 1.2cm + 径向微收 3.5–4.5%），保留 UV/贴图/材质/拓扑",
        ),
        (
            "outer-002.glb",
            _transform_outer002,
            "平滑压低立领顶缘至 ~1.470m（缓解与下巴/高领视觉挤压），保留肩宽/拉链/UV/贴图/材质/拓扑",
        ),
    ]

    entries: list[dict[str, Any]] = []
    for fname, fn, note in edits:
        src_path = src_dir / fname
        src_bytes = src_path.read_bytes()
        cand_bytes, stats = _edit_glb_positions(src_bytes, fn)
        dst_path = out_dir / fname
        dst_path.write_bytes(cand_bytes)
        entries.append(
            {
                "file": fname,
                "src_sha256": _sha256(src_bytes),
                "src_size_bytes": len(src_bytes),
                "candidate_sha256": _sha256(cand_bytes),
                "candidate_size_bytes": len(cand_bytes),
                "change_note": note,
                "geometry_stats": stats,
            }
        )
        print(
            f"[CANDIDATE] {fname}: Y_max {stats['bbox_before']['max'][1]:.3f} -> {stats['bbox_after']['max'][1]:.3f} "
            f"mean_disp={stats['mean_disp_mm']:.2f}mm max_disp={stats['max_disp_mm']:.2f}mm"
        )

    person_info = _inspect_bounds(src_dir / "person-001.glb")
    b1 = _inspect_bounds(src_dir / "bottom-001.glb")
    b2 = _inspect_bounds(src_dir / "bottom-002.glb")
    b3 = _inspect_bounds(src_dir / "bottom-003.glb")

    manifest = {
        "schema_version": 1,
        "candidate_id": "v22-asset-fixes",
        "source_dir": "shared-models/fullbody-2dgs-v5-ecommerce-8sku",
        "originals_modified": False,
        "rollback_instructions": "删除 shared-models/candidates/v22-asset-fixes/ 即可完整撤回；默认服务与前端仍指向原资产目录，需显式通过 --garments-dir 启用候选版评估。",
        "edited_assets": entries,
        "design_confirmation_items": [
            {
                "file": "bottom-001.glb",
                "hem_y_m": b1["bbox_min"][1],
                "person_floor_y_m": person_info["bbox_min"][1],
                "gap_above_floor_cm": round((b1["bbox_min"][1] - person_info["bbox_min"][1]) * 100, 2),
                "note": "距地面约 6.8 cm，与九分/露踝工装裤版型一致，暂不盲目拉长，待 A 岗与产品确认是否为设计选择。",
            },
            {
                "file": "bottom-002.glb",
                "hem_y_m": b2["bbox_min"][1],
                "person_floor_y_m": person_info["bbox_min"][1],
                "gap_above_floor_cm": round((b2["bbox_min"][1] - person_info["bbox_min"][1]) * 100, 2),
                "note": "距地面约 7.1 cm，与九分/露踝牛仔裤版型一致，暂不盲目拉长，待 A 岗与产品确认是否为设计选择。",
            },
            {
                "file": "bottom-003.glb",
                "hem_y_m": b3["bbox_min"][1],
                "person_floor_y_m": person_info["bbox_min"][1],
                "gap_above_floor_cm": round((b3["bbox_min"][1] - person_info["bbox_min"][1]) * 100, 2),
                "note": "对照：全长西裤裤脚接近地面（-0.7 cm），非露踝版型。",
            },
        ],
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[DONE] manifest written to {out_dir / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
