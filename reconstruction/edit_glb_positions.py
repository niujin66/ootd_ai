# -*- coding: utf-8 -*-
"""对 GLB 做"只改顶点位置"的二进制级编辑（v2.3.2 A 岗）。

为什么不用 trimesh/open3d 重导出：它们会重编码贴图、重排 bufferView，
哪怕几何只动 1 mm，也会让贴图字节与 SHA 全变、体积漂移。
本工具只改 POSITION 的浮点值（并同步 accessor.min/max），其余字节原样保留。

用法：
  python reconstruction/edit_glb_positions.py <in.glb> <out.glb> --op waist-expand \
      --waist-y 1.00 --fade-y 1.18 --delta-mm 14 [--cx auto]

可用 op：
  waist-expand   腰段径向外扩（用于上衣盖住裤腰）
  radial-scale   全身径向缩放（比例 scale）
"""
from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np

GLB_MAGIC = 0x46546C67
JSON_CHUNK = 0x4E4F534A
BIN_CHUNK = 0x004E4942
COMP = {5126: np.float32, 5123: np.uint16, 5125: np.uint32}
NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def read_glb(path: Path):
    data = path.read_bytes()
    magic, ver, total = struct.unpack("<III", data[:12])
    if magic != GLB_MAGIC:
        raise ValueError("not a GLB")
    off, js, binc = 12, None, b""
    while off < len(data):
        clen, ctype = struct.unpack("<II", data[off:off + 8])
        off += 8
        chunk = data[off:off + clen]
        if ctype == JSON_CHUNK:
            js = json.loads(chunk.decode("utf-8"))
        elif ctype == BIN_CHUNK:
            binc = chunk
        off += clen
    return js, bytearray(binc)


def write_glb(path: Path, js: dict, binc: bytearray):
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
        f.write(bytes(binc))


def positions(js, binc, acc_idx):
    """读取 POSITION；返回 (arr, start, stride, acc)。stride>12 时说明顶点交错布局。"""
    acc = js["accessors"][acc_idx]
    bv = js["bufferViews"][acc["bufferView"]]
    start = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = int(bv.get("byteStride", 12))
    count = acc["count"]
    if stride == 12:
        arr = np.frombuffer(bytes(binc[start:start + count * 12]), dtype=np.float32).reshape(count, 3)
    else:
        #  交错布局：逐顶点取前 12 字节
        raw = bytes(binc[start:start + (count - 1) * stride + 12])
        arr = np.stack([np.frombuffer(raw[i * stride:i * stride + 12], dtype=np.float32)
                        for i in range(count)])
    return np.array(arr, dtype=np.float32), start, stride, acc


def smoothstep(a, b, x):
    """a、b 允许反序（b<a 表示随 x 减小而增大）；分母为零时退化为阶跃。"""
    den = float(b) - float(a)
    if abs(den) < 1e-12:
        t = (x >= a).astype(np.float64)
    else:
        t = np.clip((x - a) / den, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--op", choices=("waist-expand", "radial-scale"), required=True)
    ap.add_argument("--waist-y", type=float, default=1.00)
    ap.add_argument("--fade-y", type=float, default=1.18)
    ap.add_argument("--delta-mm", type=float, default=14.0)
    ap.add_argument("--scale", type=float, default=1.0)
    args = ap.parse_args()

    js, binc = read_glb(args.src)
    touched = 0
    moved_max = 0.0
    for mesh in js.get("meshes", []):
        for prim in mesh.get("primitives", []):
            idx = prim.get("attributes", {}).get("POSITION")
            if idx is None:
                continue
            pos, start, stride, acc = positions(js, binc, idx)
            p = pos.astype(np.float64).copy()
            cx, cz = float(p[:, 0].mean()), float(p[:, 2].mean())
            if args.op == "waist-expand":
                t = smoothstep(args.fade_y, args.waist_y, p[:, 1])
                delta = (args.delta_mm / 1000.0) * t
                radial = np.stack([p[:, 0] - cx, np.zeros(len(p)), p[:, 2] - cz], axis=1)
                ln = np.linalg.norm(radial, axis=1, keepdims=True)
                radial = np.divide(radial, ln, out=np.zeros_like(radial), where=ln > 1e-9)
                q = p + radial * delta[:, None]
            else:
                q = p.copy()
                q[:, 0] = cx + (p[:, 0] - cx) * args.scale
                q[:, 2] = cz + (p[:, 2] - cz) * args.scale
            moved_max = max(moved_max, float(np.abs(q - p).max()))
            touched += len(p)
            qf = q.astype(np.float32)
            if stride == 12:
                binc[start:start + len(pos) * 12] = qf.tobytes()
            else:
                for i in range(len(qf)):
                    off = start + i * stride
                    binc[off:off + 12] = qf[i].tobytes()
            acc["min"] = [round(float(v), 6) for v in q.min(axis=0)]
            acc["max"] = [round(float(v), 6) for v in q.max(axis=0)]
    write_glb(args.dst, js, binc)
    print(json.dumps(dict(op=args.op, primitives_verts=touched,
                          max_displacement_mm=round(moved_max * 1000, 2),
                          size_before=args.src.stat().st_size,
                          size_after=args.dst.stat().st_size), ensure_ascii=False))


if __name__ == "__main__":
    main()