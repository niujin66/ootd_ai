# -*- coding: utf-8 -*-
"""把扫描重建的衣物网格按槽位精准定向、缩放并有界贴合到目标人体。

P0-1 修复点：
  1. 彻底修复 ``place_on_body`` 忽略 ``slot`` 的缺陷，``inner_top`` / ``outerwear`` / ``bottom``
     分别精准定位到对应身体解剖区域（下装对齐腰-踝，上衣对齐肩-躯干）；
  2. 离体推挤改用有符号表面距离 + 外法向（杜绝深穿模向体内推挤）；
  3. 联动修复后的多轴分区 ``conform_garment_to_body``，区分近侧/远侧射线命中并保留合理间隙带；
  4. 支持纯 Python/Trimesh 与 Blender headless 两种模式，导出后自动剥离禁用 glTF 扩展。

用法：
  python reconstruction/fit_scanned_garment.py <garment.glb> <person.glb> <out.glb> <slot> <target_cm> [new_id]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

import numpy as np
import trimesh

RECON_DIR = Path(__file__).resolve().parent
if str(RECON_DIR) not in sys.path:
    sys.path.insert(0, str(RECON_DIR))

from garment_pipeline_core import (  # noqa: E402
    SLOT_GAP_BANDS,
    SLOT_MIN_CLEAR,
    analyze_body_anatomy,
    conform_garment_to_body,
    ensure_outward_mesh,
    load_single_mesh_yup,
    place_garment_on_body,
    push_out_signed,
    strip_glb_in_place,
)


def orient_garment_yup(verts: np.ndarray, slot: str = "inner_top") -> tuple[np.ndarray, dict[str, Any]]:
    """通过 PCA 主轴与宽高比启发将任意朝向的 2DGS 扫描衣物网格定向为 +Y 上, +X 宽, +Z 深。"""
    v = np.asarray(verts, dtype=np.float64)
    centered = v - v.mean(axis=0)
    _, eigvecs = np.linalg.eigh(np.cov(centered.T))
    # eigvecs 列按特征值从小到大排列：0=最扁(前后深度)，1=次大，2=最大
    v_pca = centered @ eigvecs

    lo, hi = v_pca.min(axis=0), v_pca.max(axis=0)
    ext = np.maximum(hi - lo, 1e-6)

    tgt_wh = 0.48 if slot == "bottom" else 0.72
    tgt_dh = 0.28 if slot == "bottom" else 0.30

    best = None
    for up in range(3):
        others = [i for i in range(3) if i != up]
        for w_axis in others:
            d_axis = [i for i in others if i != w_axis][0]
            h, w, d = float(ext[up]), float(ext[w_axis]), float(ext[d_axis])
            if h < max(w, d) * 0.65:
                continue
            score = abs(w / h - tgt_wh) + abs(d / h - tgt_dh)
            if best is None or score < best[0]:
                best = (score, up, w_axis, d_axis)
    if best is None:
        up = int(np.argmax(ext))
        others = sorted([i for i in range(3) if i != up], key=lambda i: ext[i], reverse=True)
        best = (9.9, up, others[0], others[1])

    score, up, w_axis, d_axis = best
    v_out = np.column_stack([v_pca[:, w_axis], v_pca[:, up], v_pca[:, d_axis]])

    # 确定上下极性：衣物领口/肩部/腰头通常比下摆/胸肩外扩端略窄，且上端面集中度更高
    y_vals = v_out[:, 1]
    y_lo, y_hi = float(y_vals.min()), float(y_vals.max())
    span = max(y_hi - y_lo, 1e-6)
    hi_band = v_out[y_vals >= y_hi - 0.14 * span]
    lo_band = v_out[y_vals <= y_lo + 0.14 * span]
    if len(hi_band) > 5 and len(lo_band) > 5:
        spread_hi = float(np.std(hi_band[:, 0]))
        spread_lo = float(np.std(lo_band[:, 0]))
        if spread_lo < spread_hi * 0.85 and slot != "bottom":
            v_out[:, 1] = -v_out[:, 1]
            v_out[:, 2] = -v_out[:, 2]

    # 保持右手系
    axes_mat = np.column_stack([eigvecs[:, w_axis], eigvecs[:, up], eigvecs[:, d_axis]])
    if np.linalg.det(axes_mat) < 0:
        v_out[:, 0] = -v_out[:, 0]

    return v_out, {
        "method": "pca-canonical",
        "up_pca_idx": int(up),
        "width_pca_idx": int(w_axis),
        "depth_pca_idx": int(d_axis),
        "score": round(float(score), 3),
    }


def scale_to_height_yup(verts: np.ndarray, target_m: float) -> tuple[np.ndarray, float]:
    v = np.asarray(verts, dtype=np.float64)
    h = float(v[:, 1].max() - v[:, 1].min())
    k = float(target_m) / max(h, 1e-6)
    return v * k, k


def fit_scanned_garment(
    garment_path: Path,
    person_path: Path,
    out_path: Path,
    slot: str,
    target_cm: float,
    min_gap: float | None = None,
    max_gap: float | None = None,
) -> dict[str, Any]:
    """将扫描重建衣物定向、缩放、按槽位定位、有界贴合与有符号清障后导出 GLB。"""
    if slot not in SLOT_GAP_BANDS:
        raise ValueError(f"不支持的服装槽位：{slot}")

    body_mesh = ensure_outward_mesh(load_single_mesh_yup(person_path))
    anatomy = analyze_body_anatomy(body_mesh)

    garment_mesh = load_single_mesh_yup(garment_path)
    v = np.asarray(garment_mesh.vertices, dtype=np.float64)
    f = np.asarray(garment_mesh.faces, dtype=np.int64)

    v_oriented, orient_info = orient_garment_yup(v, slot=slot)
    v_scaled, scale_k = scale_to_height_yup(v_oriented, float(target_cm) / 100.0)
    v_placed = place_garment_on_body(v_scaled, anatomy, slot=slot)

    # 先粗略用有符号距离推出严重体内点，再多轴分区精确 conform
    v_pre, _ = push_out_signed(v_placed, body_mesh, min_clear=SLOT_MIN_CLEAR[slot], rounds=4, cap=0.03)
    v_conformed, conform_stats = conform_garment_to_body(
        v_pre,
        f,
        body_mesh,
        slot=slot,
        min_gap=min_gap,
        max_gap=max_gap,
    )

    out_mesh = garment_mesh.copy()
    out_mesh.vertices = v_conformed
    out_mesh.faces = f
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_mesh.export(str(out_path))
    strip_glb_in_place(out_path)

    report = {
        "garment": str(garment_path),
        "person": str(person_path),
        "out": str(out_path),
        "slot": slot,
        "target_cm": float(target_cm),
        "scale_factor": round(float(scale_k), 4),
        "orient": orient_info,
        "size_bytes": out_path.stat().st_size,
        **conform_stats,
    }
    return report


def main(argv: list[str] | None = None) -> int:
    raw_argv = argv if argv is not None else (
        sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    )
    ap = argparse.ArgumentParser(description="将扫描衣物自动定向、按槽位定位并无穿模贴合至人体")
    ap.add_argument("garment", type=Path)
    ap.add_argument("person", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("slot", choices=("inner_top", "outerwear", "bottom"))
    ap.add_argument("target_cm", type=float)
    ap.add_argument("new_id", nargs="?", default=None)
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args(raw_argv)

    rep = fit_scanned_garment(
        garment_path=args.garment,
        person_path=args.person,
        out_path=args.out,
        slot=args.slot,
        target_cm=args.target_cm,
    )
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
