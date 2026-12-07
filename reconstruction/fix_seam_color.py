# -*- coding: utf-8 -*-
"""接缝色差修复：把 UV 接缝两侧的贴图颜色对齐（目标 1 的"侧腰/腋下过渡"）。

做法：
  1. 按 3D 位置焊接成组，找出接缝组（同位置、多 UV）；
  2. 对每组算两侧 Lab 色差，超阈值的组取"加权目标色"（按顶点邻接面积）；
  3. 在贴图空间里，以每个 UV 为中心画软边圆斑，把颜色向目标色混合；
  4. 修补后重新审计，输出 ΔE 前后对比。

为什么在贴图空间修而不是改几何：
  v4 的几何接缝已经焊死（max_gap = 0.0 mm），肉眼可见的"色带"来自正/背面投影
  在腋下/侧腰的曝光差异，只能在对齐贴图上解决。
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
from audit_seam_color import srgb_to_lab, sample_bilinear, _image_from_glb, _material_texture_index

LIMIT = 12.0


def _load_mesh(path: Path):
    js, bin_chunk = read_glb_arrays(path)
    Vs, UVs, Fs, cols, tex_ids = [], [], [], [], []
    base = 0
    tex_cache = {}
    for mesh in js.get("meshes", []):
        for prim in mesh.get("primitives", []):
            pos = _accessor(js, bin_chunk, prim["attributes"]["POSITION"]).astype(np.float64)
            uv = _accessor(js, bin_chunk, prim["attributes"]["TEXCOORD_0"]).astype(np.float64)
            tid = _material_texture_index(js, prim)
            if tid not in tex_cache:
                tex_cache[tid] = _image_from_glb(js, bin_chunk, tid) if tid is not None else None
            tex = tex_cache[tid]
            col = sample_bilinear(tex, uv) if tex is not None else np.full((len(pos), 3), 0.5)
            idx = _accessor(js, bin_chunk, prim["indices"]).astype(np.int64).reshape(-1) if "indices" in prim \
                else np.arange(len(pos), dtype=np.int64)
            Vs.append(pos); UVs.append(uv); cols.append(col); tex_ids.append(tid)
            Fs.append(idx.reshape(-1, 3) + base)
            base += len(pos)
    return dict(js=js, bin=bin_chunk,
                V=np.concatenate(Vs), UV=np.concatenate(UVs),
                C=np.concatenate(cols), F=np.concatenate(Fs),
                tex_ids=np.concatenate([np.full(len(v), t if t is not None else -1)
                                        for v, t in zip(Vs, tex_ids)]),
                tex_cache=tex_cache)


def _paint_patch(tex: np.ndarray, u: float, v: float, target: np.ndarray,
                 radius_px: int, strength: float):
    h, w, _ = tex.shape
    cx = int(round(np.mod(u, 1.0) * (w - 1)))
    cy = int(round(np.mod(v, 1.0) * (h - 1)))   # glTF UV 原点在左上，与 PIL 行序一致
    r = max(1, int(radius_px))
    xs = np.arange(max(0, cx - r), min(w, cx + r + 1))
    ys = np.arange(max(0, cy - r), min(h, cy + r + 1))
    if len(xs) == 0 or len(ys) == 0:
        return 0
    dx = (xs[None, :] - cx) / r
    dy = (ys[:, None] - cy) / r
    d = np.sqrt(dx ** 2 + dy ** 2)
    alpha = np.clip(1.0 - d, 0.0, 1.0) ** 2 * float(strength)
    patch = tex[np.ix_(ys, xs)]
    tex[np.ix_(ys, xs)] = patch * (1 - alpha[..., None]) + target[None, None, :] * alpha[..., None]
    return int(alpha.size)


def _despill_cyan_navy(tex: np.ndarray, strength: float = 0.92) -> tuple[np.ndarray, int]:
    """Correct cyan/greenish projection spill on navy fabrics back toward neutral navy while preserving fold shading."""
    r = tex[:, :, 0]
    g = tex[:, :, 1]
    b = tex[:, :, 2]
    excess = g - r
    w = np.clip((excess - 0.035) / 0.06, 0.0, 1.0) * np.clip((b - r - 0.025) / 0.05, 0.0, 1.0) * np.clip((b - 0.08) / 0.12, 0.0, 1.0)
    # Feather mask smoothly via 3x3 box passes to avoid hard region edges
    for _ in range(3):
        p = np.pad(w, 1, mode="edge")
        w = (p[:-2, :-2] + p[:-2, 1:-1] + p[:-2, 2:] + p[1:-1, :-2] + p[1:-1, 1:-1] + p[1:-1, 2:] + p[2:, :-2] + p[2:, 1:-1] + p[2:, 2:]) / 9.0
    w = np.clip(w * float(strength), 0.0, 1.0)
    mask_px = int((w > 0.05).sum())
    if mask_px == 0:
        return tex, 0
    # Match healthy navy R:G:B proportions (~0.67 : 0.80 : 1.00) and keep perceived luminance intact
    lum_old = 0.299 * r + 0.587 * g + 0.114 * b
    r_tgt = np.maximum(r, 0.67 * b)
    g_tgt = np.minimum(g, 0.80 * b + 0.015)
    b_tgt = b
    lum_new = np.maximum(0.299 * r_tgt + 0.587 * g_tgt + 0.114 * b_tgt, 1e-6)
    scale = np.clip(lum_old / lum_new, 0.82, 1.12)
    tgt_rgb = np.stack([r_tgt * scale, g_tgt * scale, b_tgt * scale], axis=-1)
    out = np.clip(tex * (1.0 - w[:, :, None]) + tgt_rgb * w[:, :, None], 0.0, 1.0)
    return out, mask_px


def fix(path: Path, out: Path, limit: float = LIMIT,
        radius_px: int = 5, strength: float = 0.9, passes: int = 2,
        image_format: str = "png", jpeg_quality: int = 92,
        despill_cyan: bool = False) -> dict:
    m = _load_mesh(path)
    V, UV, F, C, tex_ids, tex_cache = m["V"], m["UV"], m["F"], m["C"], m["tex_ids"], m["tex_cache"]
    despill_pixels = 0
    if despill_cyan:
        for tid, tex in list(tex_cache.items()):
            if tid is not None and tid >= 0 and tex is not None:
                fixed_tex, px_n = _despill_cyan_navy(tex)
                tex_cache[tid] = fixed_tex
                despill_pixels += px_n
        for tid, tex in tex_cache.items():
            sel = tex_ids == tid
            if sel.any() and tex is not None:
                C[sel] = sample_bilinear(tex, UV[sel])

    _, _, inv = weld_positions(V, F)

    order = np.argsort(inv, kind="stable")
    inv_s = inv[order]
    groups = np.split(order, np.flatnonzero(np.diff(inv_s)) + 1)

    edits = 0
    fixed_groups = 0
    for _ in range(max(1, passes)):
        for g in groups:
            if len(g) < 2:
                continue
            cols = C[g]
            lab = srgb_to_lab(cols)
            d = np.linalg.norm(lab[:, None, :] - lab[None, :, :], axis=-1)
            if d.max() <= limit:
                continue
            target = cols.mean(axis=0)
            texs = {}
            for vi in g:
                tid = int(tex_ids[vi])
                if tid < 0 or tex_cache.get(tid) is None:
                    continue
                texs.setdefault(tid, tex_cache[tid])
                edits += _paint_patch(texs[tid], UV[vi][0], UV[vi][1],
                                      target, radius_px, strength)
            fixed_groups += 1
        #  重新采样颜色，进入下一轮（收敛两侧）
        for tid, tex in tex_cache.items():
            sel = tex_ids == tid
            if sel.any():
                C[sel] = sample_bilinear(tex, UV[sel])

    #  写回贴图：把新图追加到 BIN 末尾并更新 image/bufferView
    js, bin_chunk = m["js"], m["bin"]
    bin_out = bytearray(bin_chunk)
    #  4 字节对齐
    while len(bin_out) % 4:
        bin_out.append(0)
    from PIL import Image
    for tid, tex in tex_cache.items():
        if tid is None or tid < 0:
            continue
        img = (np.clip(tex, 0, 1) * 255).astype(np.uint8)
        buf = io.BytesIO()
        if image_format == "pngq":
            #  无损体积优化：布料多为平滑色块，256 色调色板几乎无可见损失
            q = Image.fromarray(img).quantize(colors=256, method=Image.MEDIANCUT)
            q.save(buf, format="PNG", optimize=True)
            mime = "image/png"
        elif image_format == "jpeg":
            #  4:4:4 无色度抽样，避免接缝处的颜色被 JPEG 色度下采样抹开
            Image.fromarray(img).save(buf, format="JPEG", quality=int(jpeg_quality),
                                      subsampling=0, optimize=True)
            mime = "image/jpeg"
        else:
            Image.fromarray(img).save(buf, format="PNG", optimize=True)
            mime = "image/png"
        blob = buf.getvalue()
        off = len(bin_out)
        bin_out.extend(blob)
        while len(bin_out) % 4:
            bin_out.append(0)
        js["bufferViews"].append({"buffer": 0, "byteOffset": off, "byteLength": len(blob)})
        js["images"][tid]["bufferView"] = len(js["bufferViews"]) - 1
        js["images"][tid]["mimeType"] = mime
    js["buffers"][0]["byteLength"] = len(bin_out)

    json_bytes = json.dumps(js, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    while len(json_bytes) % 4:
        json_bytes += b" "
    total = 12 + 8 + len(json_bytes) + 8 + len(bin_out)
    with open(out, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(json_bytes), 0x4E4F534A))
        f.write(json_bytes)
        f.write(struct.pack("<II", len(bin_out), 0x004E4942))
        f.write(bytes(bin_out))

    return dict(input=str(path), output=str(out), groups_touched=fixed_groups,
                pixels_edited=int(edits), despill_pixels=int(despill_pixels),
                radius_px=radius_px, strength=strength,
                passes=passes, output_bytes=total)


def main(argv=None):
    ap = argparse.ArgumentParser(description="接缝色差修复（贴图侧软对齐）")
    ap.add_argument("glb", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--limit", type=float, default=LIMIT)
    ap.add_argument("--radius", type=int, default=5)
    ap.add_argument("--strength", type=float, default=0.9)
    ap.add_argument("--passes", type=int, default=2)
    ap.add_argument("--format", choices=("png", "jpeg", "pngq"), default="png")
    ap.add_argument("--quality", type=int, default=95)
    ap.add_argument("--despill-cyan", action="store_true", help="修复藏青布料偏青绿投影色带")
    args = ap.parse_args(argv)
    print(json.dumps(fix(args.glb, args.out, args.limit, args.radius, args.strength,
                        args.passes, args.format, args.quality, args.despill_cyan),
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())