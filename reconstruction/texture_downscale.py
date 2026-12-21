# -*- coding: utf-8 -*-
"""GLB 贴图降采样与显存核算（v2 A-2）。

能力：
  * 把超过 --max-size 的贴图按 LANCZOS 降到目标边长，重编码（JPEG 保 JPEG、PNG 保 PNG）；
  * 输出每件资产的 RGBA 显存估算（含 mipmap 的 ×4/3 系数）。

用法：
  python reconstruction/texture_downscale.py <输入> <输出> [--max-size 2048] [--mipmap]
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


def process(src: Path, dst: Path, max_size: int) -> dict:
    js, binc = read_glb(src)
    binc = bytearray(binc)
    vram_before = vram_after = 0
    changed = []
    for img in js.get("images", []):
        bv = js["bufferViews"][img["bufferView"]]
        start = bv.get("byteOffset", 0)
        blob = bytes(binc[start:start + bv["byteLength"]])
        im = Image.open(io.BytesIO(blob))
        w, h = im.size
        vram_before += w * h * 4
        vram_after += w * h * 4 if max(w, h) <= max_size else (max_size * max_size * 4)
        if max(w, h) <= max_size:
            continue
        scale = max_size / float(max(w, h))
        nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
        resized = im.resize((nw, nh), Image.LANCZOS)
        buf = io.BytesIO()
        mime = img.get("mimeType", "image/png")
        if mime == "image/jpeg":
            resized.convert("RGB").save(buf, format="JPEG", quality=95, subsampling=0, optimize=True)
        else:
            resized.save(buf, format="PNG", optimize=True)
        new_blob = buf.getvalue()
        while len(binc) % 4:
            binc.append(0)
        off = len(binc)
        binc.extend(new_blob)
        js["bufferViews"].append({"buffer": 0, "byteOffset": off, "byteLength": len(new_blob)})
        img["bufferView"] = len(js["bufferViews"]) - 1
        changed.append(dict(name=img.get("name", ""), before="%dx%d" % (w, h),
                            after="%dx%d" % (nw, nh), mime=mime,
                            bytes_before=len(blob), bytes_after=len(new_blob)))
    #  替换贴图后旧 bufferView 会变成死字节，这里复用 glb_optimize 的剥离逻辑
    from glb_optimize import strip_unused
    js.setdefault("buffers", [{}])[0]["byteLength"] = len(binc)
    js, binc = strip_unused(js, bytes(binc))
    dst.parent.mkdir(parents=True, exist_ok=True)
    write_glb(dst, js, binc)
    return dict(file=dst.name, size_before=src.stat().st_size, size_after=dst.stat().st_size,
                vram_mib_before=round(vram_before / 1048576, 2),
                vram_mib_after=round(vram_after / 1048576, 2),
                images=changed)


def main(argv=None):
    ap = argparse.ArgumentParser(description="GLB 贴图降采样 + 显存核算")
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--max-size", type=int, default=2048)
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args(argv)

    args.dst.mkdir(parents=True, exist_ok=True)
    rows = []
    tb = ta = 0
    for f in sorted(args.src.glob("*.glb")):
        r = process(f, args.dst / f.name, args.max_size)
        rows.append(r)
        tb += r["vram_mib_before"]
        ta += r["vram_mib_after"]
        note = "; ".join("%s %s->%s" % (c["name"] or c["mime"], c["before"], c["after"])
                         for c in r["images"]) or "无需降采样"
        print("%-16s %8.2f -> %8.2f MiB  %6.2f MB -> %6.2f MB  %s" % (
            r["file"], r["vram_mib_before"], r["vram_mib_after"],
            r["size_before"] / 1048576, r["size_after"] / 1048576, note))
    print("\nRGBA 合计：%.2f -> %.2f MiB（含 mipmap ×4/3：%.2f -> %.2f MiB）" % (
        tb, ta, tb * 4 / 3, ta * 4 / 3))
    if args.json:
        args.json.write_text(json.dumps(dict(assets=rows, vram_before=tb, vram_after=ta,
                                             max_size=args.max_size),
                                        ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())