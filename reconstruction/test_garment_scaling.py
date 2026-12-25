# -*- coding: utf-8 -*-
"""验证"按人台比例缩放衣物"能否解决跨体型穿模（v2 A 岗）。

背景：8 件商品是单尺码（按 168 cm M 码拟合）。在线生成 175/182/190 cm 人台后，
衣物直接穿模 46%–66%。本脚本测试三种缩放策略：

  A. 不缩放（基线）
  B. 身高均匀缩放 k = H_body / H_base
  C. 高度缩放 + 横向按胸围比缩放（kz = H 比，kx = sqrt(chest 比)）

输出每种策略下 8 件衣物的体内顶点比例。

用法：
  python reconstruction/test_garment_scaling.py --json out.json
"""
from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

import numpy as np
import trimesh

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "server"))
sys.path.insert(0, str(REPO / "reconstruction"))
from garment_pipeline_core import compute_signed_body_distance  # noqa: E402

CASES = [
    ("160-偏瘦", dict(height_cm=160, weight_kg=48, chest_cm=80, waist_cm=62, hip_cm=84)),
    ("175-标准", dict(height_cm=175, weight_kg=70, chest_cm=96, waist_cm=80, hip_cm=96)),
    ("182-微胖", dict(height_cm=182, weight_kg=88, chest_cm=106, waist_cm=92, hip_cm=102)),
    ("190-壮", dict(height_cm=190, weight_kg=95, chest_cm=112, waist_cm=94, hip_cm=106)),
]
GARMENTS = ["top-001", "top-002", "top-003", "outer-001", "outer-002",
            "bottom-001", "bottom-002", "bottom-003"]
BASE_H = 1.683
BASE_CHEST = 88.0


def load_glb_bytes(data: bytes) -> trimesh.Trimesh:
    m = trimesh.load(io.BytesIO(data), file_type="glb", process=False)
    if isinstance(m, trimesh.Scene):
        m = trimesh.util.concatenate(tuple(m.geometry.values()))
    return trimesh.Trimesh(vertices=np.asarray(m.vertices, float),
                           faces=np.asarray(m.faces), process=False)


def scale_garment(v: np.ndarray, k: float, kx: float | None = None) -> np.ndarray:
    out = v.copy()
    if kx is None:
        out *= k
    else:
        out[:, 0] *= kx
        out[:, 2] *= kx
        out[:, 1] *= k
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args()

    from body_generator import BodySpec, deform_body_glb, resolve_base_body_glb

    base_bytes = resolve_base_body_glb(REPO).read_bytes()
    pkg = REPO / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"
    garments = {}
    for g in GARMENTS:
        m = trimesh.load(str(pkg / (g + ".glb")), process=False)
        if isinstance(m, trimesh.Scene):
            m = trimesh.util.concatenate(tuple(m.geometry.values()))
        garments[g] = np.asarray(m.vertices, float).copy()

    rows = []
    for label, kw in CASES:
        data, _ = deform_body_glb(base_bytes, BodySpec(**kw))
        body = load_glb_bytes(data)
        H = float(body.vertices[:, 1].max() - body.vertices[:, 1].min())
        k = H / BASE_H
        kx = float(np.sqrt(kw["chest_cm"] / BASE_CHEST))
        res = {"case": label, "height": round(H * 100, 1), "k": round(k, 3), "kx": round(kx, 3)}
        #  实测肩宽/胸厚比（用人体几何，而不是尺码表）
        bv = np.asarray(body.vertices)
        def band_w(lo, hi):
            sel = bv[(bv[:, 1] >= H * lo) & (bv[:, 1] <= H * hi)]
            return float(sel[:, 0].max() - sel[:, 0].min()), float(sel[:, 2].max() - sel[:, 2].min())
        bbase = load_glb_bytes(base_bytes)
        bH = float(bbase.vertices[:, 1].max() - bbase.vertices[:, 1].min())
        bw0, bd0 = band_w(0.80, 0.86)
        bw1, bd1 = band_w(0.58, 0.64)
        w_now, d_now = (bw1, bd1)
        bx = np.asarray(bbase.vertices)
        sel0 = bx[(bx[:, 1] >= bH * 0.58) & (bx[:, 1] <= bH * 0.64)]
        w0 = float(sel0[:, 0].max() - sel0[:, 0].min())
        kx2 = (bw1 / w0) if w0 > 1e-6 else kx
        kz2 = (bd1 / max(d_now, 1e-9)) if False else (bd1 / bd1 if bd1 > 1e-9 else 1.0)
        for name, fn in (("raw", None), ("uniform", lambda v: scale_garment(v, k)),
                         ("height+lateral", lambda v: scale_garment(v, k, kx)),
                         ("axis-measured", lambda v: scale_garment(v, k, kx2))):
            vals = {}
            for g, gv in garments.items():
                vv = gv if fn is None else fn(gv)
                d, _, _ = compute_signed_body_distance(vv, body)
                vals[g] = round(float((d < 0).mean() * 100), 1)
            res[name] = dict(mean=round(float(np.mean(list(vals.values()))), 1),
                             worst=round(float(np.max(list(vals.values()))), 1),
                             per_garment=vals)
        rows.append(res)
        print("%-8s k=%.3f kx=%.3f | 原始 均值 %.1f%%/最差 %.1f%% | 身高缩放 %.1f%%/%.1f%% | 身高+横向 %.1f%%/%.1f%%" % (
            label, res["k"], res["kx"], res["raw"]["mean"], res["raw"]["worst"],
            res["uniform"]["mean"], res["uniform"]["worst"],
            res["height+lateral"]["mean"], res["height+lateral"]["worst"]))

    if args.json:
        args.json.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())