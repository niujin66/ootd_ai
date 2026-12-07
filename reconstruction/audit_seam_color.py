# -*- coding: utf-8 -*-
"""接缝色差审计：同一 3D 位置在 UV 接缝两侧的贴图颜色差（ΔE 近似）。

用途：
  1. 定位 fullbody-2dgs-v4 里 outer-001 右腋下的贴图色差（目标 1 的剩余问题）；
  2. 给 C 岗的资产门禁提供可量化指标：seam_color_delta_max / 超阈值像素数。

输出 JSON：
  verts / seam_groups / delta_mean / delta_p95 / delta_max
  hotspots: 颜色差最大的若干接缝位置（世界坐标 + 两侧 RGB + ΔE76）
"""
from __future__ import annotations

import argparse
import io
import json
import struct
import sys
from pathlib import Path

import numpy as np

from mesh_weld import read_glb_arrays, _accessor, weld_positions

DELTA_LIMIT = 12.0     # ΔE76 近似阈值：超过视为肉眼可见色差


def srgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """rgb in [0,1] -> CIE Lab (D65)."""
    c = np.asarray(rgb, dtype=np.float64)
    mask = c > 0.04045
    lin = np.where(mask, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    M = np.array([[0.4124, 0.3576, 0.1805],
                  [0.2126, 0.7152, 0.0722],
                  [0.0193, 0.1192, 0.9505]])
    xyz = lin @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), (903.3 * xyz + 16) / 116)
    L = 116 * f[..., 1] - 16
    a = 500 * (f[..., 0] - f[..., 1])
    b = 200 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], axis=-1)


def _image_from_glb(js, bin_chunk, idx):
    img = js["images"][idx]
    if "bufferView" in img:
        bv = js["bufferViews"][img["bufferView"]]
        start = bv.get("byteOffset", 0)
        blob = bin_chunk[start:start + bv["byteLength"]]
    else:
        raise ValueError("only embedded images supported")
    from PIL import Image
    im = Image.open(io.BytesIO(blob)).convert("RGB")
    return np.asarray(im, dtype=np.float32) / 255.0


def _material_texture_index(js, prim):
    mi = prim.get("material")
    if mi is None:
        return None
    mat = js["materials"][mi]
    pbr = mat.get("pbrMetallicRoughness", {})
    bct = pbr.get("baseColorTexture")
    if not bct:
        return None
    tex = js["textures"][bct["index"]]
    return tex.get("source")


def sample_bilinear(tex: np.ndarray, uv: np.ndarray) -> np.ndarray:
    h, w, _ = tex.shape
    u = np.mod(uv[:, 0], 1.0) * (w - 1)
    v = np.mod(uv[:, 1], 1.0) * (h - 1)
    x0 = np.floor(u).astype(np.int64)
    y0 = np.floor(v).astype(np.int64)
    x1 = np.clip(x0 + 1, 0, w - 1)
    y1 = np.clip(y0 + 1, 0, h - 1)
    fx = (u - x0)[:, None]
    fy = (v - y0)[:, None]
    c00 = tex[y0, x0]
    c10 = tex[y0, x1]
    c01 = tex[y1, x0]
    c11 = tex[y1, x1]
    return (c00 * (1 - fx) * (1 - fy) + c10 * fx * (1 - fy)
            + c01 * (1 - fx) * fy + c11 * fx * fy)


def audit(path: Path, limit: float = DELTA_LIMIT, top: int = 12) -> dict:
    js, bin_chunk = read_glb_arrays(path)
    Vs, UVs, Fs, colors = [], [], [], []
    base = 0
    for mesh in js.get("meshes", []):
        for prim in mesh.get("primitives", []):
            pos = _accessor(js, bin_chunk, prim["attributes"]["POSITION"]).astype(np.float64)
            uv = _accessor(js, bin_chunk, prim["attributes"]["TEXCOORD_0"]).astype(np.float64)
            tex_idx = _material_texture_index(js, prim)
            tex = _image_from_glb(js, bin_chunk, tex_idx) if tex_idx is not None else None
            col = sample_bilinear(tex, uv) if tex is not None else np.full((len(pos), 3), 0.5)
            idx = _accessor(js, bin_chunk, prim["indices"]).astype(np.int64).reshape(-1) if "indices" in prim \
                else np.arange(len(pos), dtype=np.int64)
            Vs.append(pos); UVs.append(uv); colors.append(col)
            Fs.append(idx.reshape(-1, 3) + base)
            base += len(pos)
    V = np.concatenate(Vs); UV = np.concatenate(UVs); C = np.concatenate(colors)
    F = np.concatenate(Fs)

    _, _, inv = weld_positions(V, F)
    #  按焊接索引分组，统计组内颜色差
    order = np.argsort(inv, kind="stable")
    inv_s = inv[order]
    boundaries = np.flatnonzero(np.diff(inv_s)) + 1
    groups = np.split(order, boundaries)

    deltas, hotspots = [], []
    for g in groups:
        if len(g) < 2:
            continue
        cols = C[g]
        lab = srgb_to_lab(cols)
        d = np.linalg.norm(lab[:, None, :] - lab[None, :, :], axis=-1)
        dmax = float(d.max())
        deltas.append(dmax)
        if dmax > limit:
            i, j = np.unravel_index(np.argmax(d), d.shape)
            hotspots.append(dict(
                pos=V[g[0]].round(4).tolist(),
                delta_e=round(dmax, 2),
                rgb_a=[round(float(x), 3) for x in cols[i]],
                rgb_b=[round(float(x), 3) for x in cols[j]],
            ))
    deltas = np.asarray(deltas) if deltas else np.zeros(1)
    hotspots.sort(key=lambda h: -h["delta_e"])
    return dict(
        file=str(path),
        verts=int(len(V)), seam_groups=int(len(deltas)),
        delta_mean=round(float(deltas.mean()), 3),
        delta_p95=round(float(np.percentile(deltas, 95)), 3),
        delta_max=round(float(deltas.max()), 3),
        limit=float(limit),
        offenders=int((deltas > limit).sum()),
        passed=bool(deltas.max() <= limit),
        hotspots=hotspots[:top],
    )


def main(argv=None):
    ap = argparse.ArgumentParser(description="接缝色差审计（ΔE76）")
    ap.add_argument("glb", type=Path)
    ap.add_argument("--limit", type=float, default=DELTA_LIMIT)
    ap.add_argument("--json", type=Path, default=None)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)
    rep = audit(args.glb, args.limit)
    text = json.dumps(rep, ensure_ascii=False, indent=2)
    if not args.quiet:
        print(text)
    if args.json:
        args.json.write_text(text + "\n", encoding="utf-8")
    return 0 if rep["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())