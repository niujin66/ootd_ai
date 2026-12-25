# -*- coding: utf-8 -*-
"""生成人台的可用性验证（A 岗视角）：能不能穿现有 8 件商品。

不看接口通不通，只看三件事：
  1. 身高误差（生成器自报 vs 实测）；
  2. 体型比例（肩宽/腰宽/髋宽 ÷ 身高），判断变形是否失真；
  3. 8 件商品套在生成人台上的穿模率（有符号距离法，非 C 侧近似口径）。

用法：
  python reconstruction/verify_body_generator.py --json out.json
"""
from __future__ import annotations

import argparse
import io
import json
import struct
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
    ("168-标准", dict(height_cm=168, weight_kg=60, chest_cm=88, waist_cm=74, hip_cm=90)),
    ("175-标准", dict(height_cm=175, weight_kg=70, chest_cm=96, waist_cm=80, hip_cm=96)),
    ("182-微胖", dict(height_cm=182, weight_kg=88, chest_cm=106, waist_cm=92, hip_cm=102)),
    ("190-壮", dict(height_cm=190, weight_kg=95, chest_cm=112, waist_cm=94, hip_cm=106)),
]
GARMENTS = ["top-001", "top-002", "top-003", "outer-001", "outer-002",
            "bottom-001", "bottom-002", "bottom-003"]


def load_glb_bytes(data: bytes) -> trimesh.Trimesh:
    m = trimesh.load(io.BytesIO(data), file_type="glb", process=False)
    if isinstance(m, trimesh.Scene):
        m = trimesh.util.concatenate(tuple(m.geometry.values()))
    return trimesh.Trimesh(vertices=np.asarray(m.vertices, float),
                           faces=np.asarray(m.faces), process=False)


def attrs(data: bytes) -> dict:
    off, js = 12, None
    while off < len(data):
        clen, ctype = struct.unpack("<II", data[off:off + 8])
        off += 8
        if ctype == 0x4E4F534A:
            js = json.loads(data[off:off + clen].decode("utf-8"))
        off += clen
    a = set()
    for m in js.get("meshes", []):
        for pr in m.get("primitives", []):
            a |= set(pr.get("attributes", {}).keys())
    return sorted(a), js.get("extensionsUsed") or []


def frame(mesh: trimesh.Trimesh, H: float) -> dict:
    v = np.asarray(mesh.vertices)
    def band(lo, hi):
        sel = v[(v[:, 1] >= H * lo) & (v[:, 1] <= H * hi)]
        return sel
    sh = band(0.80, 0.86)      #  肩
    wa = band(0.58, 0.64)      #  腰
    hi_ = band(0.48, 0.54)     #  髋
    def w(sel):
        return float(sel[:, 0].max() - sel[:, 0].min()) * 100 if len(sel) else float("nan")
    def d(sel):
        return float(sel[:, 2].max() - sel[:, 2].min()) * 100 if len(sel) else float("nan")
    return dict(shoulder_w_cm=round(w(sh), 1), waist_w_cm=round(w(wa), 1),
                hip_w_cm=round(w(hi_), 1), chest_d_cm=round(d(sh), 1),
                shoulder_ratio=round(w(sh) / (H * 100), 3),
                waist_ratio=round(w(wa) / (H * 100), 3))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args()

    from body_generator import BodySpec, deform_body_glb, resolve_base_body_glb

    base_path = resolve_base_body_glb(REPO)
    base_bytes = base_path.read_bytes()
    base = load_glb_bytes(base_bytes)
    baseH = float(base.vertices[:, 1].max() - base.vertices[:, 1].min())
    base_frame = frame(base, baseH)
    print("基准：%s 身高 %.1f cm | 肩宽 %.1f 腰宽 %.1f 髋宽 %.1f" % (
        base_path.name, baseH * 100, base_frame["shoulder_w_cm"],
        base_frame["waist_w_cm"], base_frame["hip_w_cm"]))

    pkg = REPO / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"
    garments = {}
    for g in GARMENTS:
        m = trimesh.load(str(pkg / (g + ".glb")), process=False)
        if isinstance(m, trimesh.Scene):
            m = trimesh.util.concatenate(tuple(m.geometry.values()))
        garments[g] = np.asarray(m.vertices, float)

    rows = []
    for label, kw in CASES:
        data, meta = deform_body_glb(base_bytes, BodySpec(**kw))
        body = load_glb_bytes(data)
        H = float(body.vertices[:, 1].max() - body.vertices[:, 1].min())
        f = frame(body, H)
        a, ext = attrs(data)
        fits = {}
        for g, gv in garments.items():
            d, _, _ = compute_signed_body_distance(gv, body)
            fits[g] = round(float((d < 0).mean() * 100), 1)
        row = dict(case=label, target=kw, height_cm=round(H * 100, 1),
                   height_err=round(H * 100 - kw["height_cm"], 1),
                   metrics=f, attributes=a, extensions=ext,
                   size_bytes=len(data), inside_pct=fits)
        rows.append(row)
        worst = sorted(fits.items(), key=lambda kv: -kv[1])[:3]
        print("%-8s 身高 %.1f（%+.1f）| 肩宽 %.1f 腰宽 %.1f 髋宽 %.1f | 穿模最高 %s" % (
            label, row["height_cm"], row["height_err"], f["shoulder_w_cm"],
            f["waist_w_cm"], f["hip_w_cm"],
            ", ".join("%s %.1f%%" % (k, v) for k, v in worst)))

    out = dict(base=base_path.name, base_frame=base_frame, cases=rows)
    if args.json:
        args.json.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())