# -*- coding: utf-8 -*-
"""按显存预算重排贴图尺寸（纯 PNG/JPEG，不引入任何 glTF 扩展）。

背景：KTX2/BasisU 能把显存压到 20 MiB，但 `validate_asset_package.py` 把
`KHR_texture_basisu` 列为移动端/Filament 禁用扩展，因此不能用于交付包。
本脚本在"零扩展"前提下，按每件资产的贴图角色（baseColor / normal）指定目标边长，
把整套显存压到预算内。

预算（image 索引按 manifest 顺序）：
  person-001: [base 1024, normal 512, head-base 2048, head-normal 1024]
  其余 6 件:  base 1024 (bottom-002 512), normal 512

用法：
  python reconstruction/budget_textures.py <输入> <输出> [--budget-mib 75]
"""
from __future__ import annotations

import argparse
import io
import json
import struct
import sys
from pathlib import Path

from PIL import Image

GLB_MAGIC = 0x46546C67
JSON_CHUNK = 0x4E4F534A
BIN_CHUNK = 0x004E4942

#  image 索引 -> 目标边长；未列出的保持原尺寸
BUDGET = {
    "person-001.glb": {0: 1024, 1: 512, 2: 2048, 3: 1024},
    "top-001.glb": {0: 1024, 1: 512},
    "top-002.glb": {0: 1024, 1: 512},
    "bottom-001.glb": {0: 1024, 1: 512},
    "bottom-002.glb": {0: 512, 1: 512},
    "outer-001.glb": {0: 1024, 1: 512},
    "outer-002.glb": {0: 1024, 1: 512},
}


def read_glb(path: Path):
    data = path.read_bytes()
    magic, ver, total = struct.unpack("<III", data[:12])
    if magic != GLB_MAGIC:
        raise ValueError("not a GLB: %s" % path)
    off, js, bin_chunk = 12, None, b""
    while off < len(data):
        clen, ctype = struct.unpack("<II", data[off:off + 8])
        off += 8
        chunk = data[off:off + clen]
        if ctype == JSON_CHUNK:
            js = json.loads(chunk.decode("utf-8"))
        elif ctype == BIN_CHUNK:
            bin_chunk = chunk
        off += clen
    return js, bin_chunk


def write_glb(path: Path, js: dict, binc: bytes):
    js_bytes = json.dumps(js, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    while len(js_bytes) % 4:
        js_bytes += b" "
    pad = (4 - len(binc) % 4) % 4
    binc = binc + b"\x00" * pad
    total = 12 + 8 + len(js_bytes) + 8 + len(binc)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", GLB_MAGIC, 2, total))
        f.write(struct.pack("<II", len(js_bytes), JSON_CHUNK))
        f.write(js_bytes)
        f.write(struct.pack("<II", len(binc), BIN_CHUNK))
        f.write(binc)


def process(src: Path, dst: Path, sizes: dict) -> dict:
    js, binc = read_glb(src)
    binc = bytearray(binc)
    vb = va = 0
    rows = []
    for idx, img in enumerate(js.get("images", [])):
        bv = js["bufferViews"][img["bufferView"]]
        blob = bytes(binc[bv.get("byteOffset", 0):bv.get("byteOffset", 0) + bv["byteLength"]])
        im = Image.open(io.BytesIO(blob))
        w, h = im.size
        vb += w * h * 4
        target = sizes.get(idx)
        if target and max(w, h) > target:
            scale = target / float(max(w, h))
            nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
            im2 = im.resize((nw, nh), Image.LANCZOS)
            buf = io.BytesIO()
            mime = img.get("mimeType", "image/png")
            if mime == "image/jpeg":
                im2.convert("RGB").save(buf, format="JPEG", quality=88, subsampling=0, optimize=True)
            else:
                im2.save(buf, format="PNG", optimize=True)
            new_blob = buf.getvalue()
            while len(binc) % 4:
                binc.append(0)
            off = len(binc)
            binc.extend(new_blob)
            js["bufferViews"].append({"buffer": 0, "byteOffset": off, "byteLength": len(new_blob)})
            img["bufferView"] = len(js["bufferViews"]) - 1
            va += nw * nh * 4
            rows.append(dict(index=idx, before="%dx%d" % (w, h), after="%dx%d" % (nw, nh),
                             bytes_before=len(blob), bytes_after=len(new_blob)))
        else:
            va += w * h * 4
            rows.append(dict(index=idx, before="%dx%d" % (w, h), after="%dx%d" % (w, h),
                             bytes_before=len(blob), bytes_after=len(blob)))
    #  替换贴图后旧 bufferView 会变成死字节，这里复用 glb_optimize 的剥离逻辑
    from glb_optimize import strip_unused
    js.setdefault("buffers", [{}])[0]["byteLength"] = len(binc)
    js, binc = strip_unused(js, bytes(binc))
    dst.parent.mkdir(parents=True, exist_ok=True)
    write_glb(dst, js, binc)
    return dict(file=dst.name, bytes_before=src.stat().st_size, bytes_after=dst.stat().st_size,
                vram_before=vb / 1048576, vram_after=va / 1048576, images=rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description="按显存预算重排贴图（零扩展）")
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--budget-mib", type=float, default=75.0)
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args(argv)

    args.dst.mkdir(parents=True, exist_ok=True)
    rows, tb, ta = [], 0.0, 0.0
    for f in sorted(args.src.glob("*.glb")):
        r = process(f, args.dst / f.name, BUDGET.get(f.name, {}))
        rows.append(r)
        tb += r["vram_before"]
        ta += r["vram_after"]
        print("%-16s %6.2f -> %6.2f MiB | %.2f -> %.2f MB | %s" % (
            r["file"], r["vram_before"], r["vram_after"],
            r["bytes_before"] / 1048576, r["bytes_after"] / 1048576,
            ", ".join("%s->%s" % (x["before"], x["after"]) for x in r["images"])))
    mips = ta * 4 / 3
    print("\nRGBA 合计 %.2f MiB｜含 mipmap %.2f MiB（预算 %.0f MiB）%s" % (
        ta, mips, args.budget_mib, "✓ 达标" if mips <= args.budget_mib else "✗ 超标"))
    if args.json:
        args.json.write_text(json.dumps(dict(assets=rows, vram_before=tb, vram_after=ta,
                                             vram_with_mipmap=mips,
                                             budget_mib=args.budget_mib,
                                             passed=bool(mips <= args.budget_mib)),
                                        ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())