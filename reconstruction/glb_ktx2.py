# -*- coding: utf-8 -*-
"""GLB 贴图转 KTX2 / BasisU（v2 A-2）。

流程：解析 GLB -> 提取每张 image -> 调 toktx 编码
      基础色用 ETC1S（体积小、移动端通用），法线用 UASTC（保精度）
      -> 回填 image（mimeType=image/ktx2）-> 给 texture 挂 KHR_texture_basisu
      -> 重算显存估算（BC1 0.5 B/px；法线 BC5 1 B/px）。

用法：
  python reconstruction/glb_ktx2.py <输入glb或目录> <输出目录> --toktx <toktx.exe> [--qlevel 128]

注意：KTX2 依赖 KHR_texture_basisu 扩展，Filament / Three.js 均支持，
      但端上是否启用需 B 岗真机验证；本工具同时保留 -2k 的 PNG/JPEG 版本作为回退。
"""
from __future__ import annotations

import argparse
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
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


def image_usage(js: dict) -> dict[int, str]:
    """image 索引 -> 'normal' | 'basecolor' | 'other'。"""
    usage: dict[int, str] = {}
    for mat in js.get("materials", []):
        pbr = mat.get("pbrMetallicRoughness", {})
        for key, tag in (("baseColorTexture", "basecolor"),
                         ("metallicRoughnessTexture", "other"),
                         ("emissiveTexture", "other")):
            t = pbr.get(key) or mat.get(key)
            if isinstance(t, dict) and "index" in t:
                tex = js["textures"][t["index"]]
                if "source" in tex:
                    usage[tex["source"]] = tag
        nt = mat.get("normalTexture")
        if isinstance(nt, dict) and "index" in nt:
            tex = js["textures"][nt["index"]]
            if "source" in tex:
                usage[tex["source"]] = "normal"
    return usage


def encode(toktx: str, blob: bytes, kind: str, out: Path, qlevel: int) -> bytes:
    tmp_root = os.environ.get("KTX_TMP", str(Path(__file__).resolve().parent.parent / "_work" / "ktx-tmp"))
    os.makedirs(tmp_root, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=tmp_root) as td:
        src = Path(td) / "in.png"
        Image.open(io.BytesIO(blob)).save(src, format="PNG")
        ktx2 = Path(td) / "out.ktx2"
        if kind == "normal":
            cmd = [toktx, "--t2", "--encode", "uastc", "--uastc_quality", "2",
                   "--zcmp", "18", "--genmipmap", str(ktx2), str(src)]
        else:
            cmd = [toktx, "--t2", "--encode", "etc1s", "--clevel", "5",
                   "--qlevel", str(qlevel), "--genmipmap", str(ktx2), str(src)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0 or not ktx2.exists():
            raise RuntimeError("toktx failed: %s\n%s" % (r.stdout[-500:], r.stderr[-500:]))
        return ktx2.read_bytes()


def process(src: Path, dst: Path, toktx: str, qlevel: int) -> dict:
    js, binc = read_glb(src)
    binc = bytearray(binc)
    usage = image_usage(js)
    vram_before = vram_after = 0
    rows = []
    for idx, img in enumerate(js.get("images", [])):
        bv = js["bufferViews"][img["bufferView"]]
        start = bv.get("byteOffset", 0)
        blob = bytes(binc[start:start + bv["byteLength"]])
        im = Image.open(io.BytesIO(blob))
        w, h = im.size
        kind = usage.get(idx, "other")
        vram_before += w * h * 4
        ktx = encode(toktx, blob, kind, dst, qlevel)
        while len(binc) % 4:
            binc.append(0)
        off = len(binc)
        binc.extend(ktx)
        js["bufferViews"].append({"buffer": 0, "byteOffset": off, "byteLength": len(ktx)})
        img["bufferView"] = len(js["bufferViews"]) - 1
        img["mimeType"] = "image/ktx2"
        #  显存估算：基础色 ETC1S -> BC1 0.5 B/px；法线 UASTC -> BC5 1 B/px
        bpp = 1.0 if kind == "normal" else 0.5
        vram_after += int(w * h * bpp)
        rows.append(dict(index=idx, kind=kind, size="%dx%d" % (w, h),
                         bytes_before=len(blob), bytes_after=len(ktx)))
    #  给 texture 挂 KHR_texture_basisu
    for tex in js.get("textures", []):
        if "source" not in tex:
            continue
        src_idx = tex.pop("source")
        tex.setdefault("extensions", {})["KHR_texture_basisu"] = {"source": src_idx}
    used = js.setdefault("extensionsUsed", [])
    if "KHR_texture_basisu" not in used:
        used.append("KHR_texture_basisu")
    js.setdefault("buffers", [{}])[0]["byteLength"] = len(binc)
    dst.parent.mkdir(parents=True, exist_ok=True)
    write_glb(dst, js, bytes(binc))
    return dict(file=dst.name, bytes_before=src.stat().st_size, bytes_after=dst.stat().st_size,
                vram_before_mib=round(vram_before / 1048576, 2),
                vram_after_mib=round(vram_after / 1048576, 2), images=rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description="GLB 贴图转 KTX2（KHR_texture_basisu）")
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--toktx", required=True)
    ap.add_argument("--qlevel", type=int, default=128)
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args(argv)

    args.dst.mkdir(parents=True, exist_ok=True)
    files = sorted(args.src.glob("*.glb")) if args.src.is_dir() else [args.src]
    rows, tb, ta = [], 0.0, 0.0
    for f in files:
        r = process(f, args.dst / f.name, args.toktx, args.qlevel)
        rows.append(r)
        tb += r["vram_before_mib"]
        ta += r["vram_after_mib"]
        detail = "; ".join("%s %s %d->%d B" % (x["kind"], x["size"], x["bytes_before"], x["bytes_after"])
                           for x in r["images"])
        print("%-16s %.2f -> %.2f MiB | %.2f -> %.2f MB | %s" % (
            r["file"], r["vram_before_mib"], r["vram_after_mib"],
            r["bytes_before"] / 1048576, r["bytes_after"] / 1048576, detail))
    print("\n显存估算合计：%.2f -> %.2f MiB（含 mipmap ×4/3：%.2f -> %.2f MiB）" % (
        tb, ta, tb * 4 / 3, ta * 4 / 3))
    if args.json:
        args.json.write_text(json.dumps(dict(assets=rows, vram_before=tb, vram_after=ta),
                                        ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())