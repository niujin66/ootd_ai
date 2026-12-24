# -*- coding: utf-8 -*-
"""GLB 瘦身与属性补全（v2 A-1）。

两个能力：
  1. `strip-unused`：删掉没有被任何 accessor / image / skin / animation 引用的 bufferView，
     并重排 bufferView 与 byteOffset（4 字节对齐），重算 buffer.byteLength；
  2. `add-normals`：为缺少 NORMAL 的 primitive 计算平滑顶点法线（面积加权），
     写入新的 accessor/bufferView 并挂到 primitive.attributes.NORMAL。

用法：
  python reconstruction/glb_optimize.py check        <glb 或目录>
  python reconstruction/glb_optimize.py strip-unused <输入> <输出>
  python reconstruction/glb_optimize.py add-normals  <输入> <输出>
  python reconstruction/glb_optimize.py optimize     <输入> <输出>   # 两个都做

输出 JSON：{file, bytes_before, bytes_after, removed_kb, unused_bv_after, normals_added}
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

import numpy as np

GLB_MAGIC = 0x46546C67
JSON_CHUNK = 0x4E4F534A
BIN_CHUNK = 0x004E4942

COMP = {5120: np.int8, 5121: np.uint8, 5122: np.int16,
        5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4,
         "MAT2": 4, "MAT3": 9, "MAT4": 16}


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


def accessor_bytes(js, binc, idx) -> bytes:
    acc = js["accessors"][idx]
    bv = js["bufferViews"][acc["bufferView"]]
    start = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    n = NCOMP[acc["type"]] * np.dtype(COMP[acc["componentType"]]).itemsize * acc["count"]
    return binc[start:start + n]


def decode_accessor(js, binc, idx) -> np.ndarray:
    acc = js["accessors"][idx]
    raw = accessor_bytes(js, binc, idx)
    arr = np.frombuffer(raw, dtype=np.dtype(COMP[acc["componentType"]]))
    arr = arr.reshape((acc["count"], NCOMP[acc["type"]]))
    return arr


def referenced_bufferviews(js) -> set[int]:
    used: set[int] = set()

    def from_accessor(i):
        if i is None:
            return
        bv = js["accessors"][i].get("bufferView")
        if bv is not None:
            used.add(int(bv))

    for mesh in js.get("meshes", []):
        for prim in mesh.get("primitives", []):
            for v in prim.get("attributes", {}).values():
                from_accessor(v)
            for k in ("indices", "targets"):
                v = prim.get(k)
                if isinstance(v, int):
                    from_accessor(v)
                elif isinstance(v, list):
                    for x in v:
                        from_accessor(x)
    for img in js.get("images", []):
        if "bufferView" in img:
            used.add(int(img["bufferView"]))
    for skin in js.get("skins", []):
        from_accessor(skin.get("inverseBindMatrices"))
    for anim in js.get("animations", []):
        for s in anim.get("samplers", []):
            from_accessor(s.get("input"))
            from_accessor(s.get("output"))
    return used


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


def strip_unused(js: dict, binc: bytes):
    used = referenced_bufferviews(js)
    old_bvs = js.get("bufferViews", [])
    new_bvs, mapping = [], {}
    out = bytearray()
    for i, bv in enumerate(old_bvs):
        if i not in used:
            continue
        start = bv.get("byteOffset", 0)
        length = bv["byteLength"]
        while len(out) % 4:
            out.append(0)
        mapping[i] = len(new_bvs)
        new_bvs.append({"buffer": 0, "byteOffset": len(out), "byteLength": length,
                        **({"byteStride": bv["byteStride"]} if "byteStride" in bv else {}),
                        **({"target": bv["target"]} if "target" in bv else {})})
        out.extend(binc[start:start + length])
    #  重映射 accessor / image 的 bufferView 索引
    for acc in js.get("accessors", []):
        if "bufferView" in acc:
            acc["bufferView"] = mapping[acc["bufferView"]]
    for img in js.get("images", []):
        if "bufferView" in img:
            img["bufferView"] = mapping[img["bufferView"]]
    js["bufferViews"] = new_bvs
    js.setdefault("buffers", [{}])[0]["byteLength"] = len(out)
    return js, bytes(out)


def _vertex_normals(pos: np.ndarray, idx: np.ndarray) -> np.ndarray:
    """面积加权的平滑顶点法线。"""
    tris = pos[idx.reshape(-1, 3)]
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])   # 已含面积因子
    vn = np.zeros_like(pos)
    for k in range(3):
        np.add.at(vn, idx.reshape(-1, 3)[:, k], n)
    ln = np.linalg.norm(vn, axis=1, keepdims=True)
    return vn / np.where(ln < 1e-12, 1.0, ln)


def _vertex_normals_welded(pos: np.ndarray, idx: np.ndarray, quant: float = 1e5) -> np.ndarray:
    """先按位置焊接分组，再在组内累加面法线，最后回填到每个原始顶点。

    这样 UV 接缝处被拆开的顶点会得到相同的法线，避免硬边。
    """
    tris = pos[idx.reshape(-1, 3)]
    fn = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])   # 面积加权
    q = np.rint(pos * quant).astype(np.int64)
    _, group = np.unique(q, axis=0, return_inverse=True)
    acc = np.zeros((group.max() + 1, 3))
    for k in range(3):
        np.add.at(acc, group[idx.reshape(-1, 3)[:, k]], fn)
    ln = np.linalg.norm(acc, axis=1, keepdims=True)
    acc = acc / np.where(ln < 1e-12, 1.0, ln)
    vn = acc[group]
    #  自动定向
    ctr = pos.mean(axis=0)
    radial = pos - ctr
    radial[:, 1] = 0.0
    rl = np.linalg.norm(radial, axis=1, keepdims=True)
    radial = np.divide(radial, rl, out=np.zeros_like(radial), where=rl > 1e-9)
    if float((vn * radial).sum(axis=1).mean()) < 0:
        vn = -vn
    return vn


def add_normals(js: dict, binc: bytes):
    added = 0
    for mesh in js.get("meshes", []):
        for prim in mesh.get("primitives", []):
            attrs = prim.setdefault("attributes", {})
            if "NORMAL" in attrs or "POSITION" not in attrs:
                continue
            pos = decode_accessor(js, binc, attrs["POSITION"]).astype(np.float64)
            if "indices" in prim:
                idx = decode_accessor(js, binc, prim["indices"]).astype(np.int64).reshape(-1)
            else:
                idx = np.arange(len(pos), dtype=np.int64)
            #  按位置分组累加，保证 UV 接缝两侧法线一致（否则会出现硬边）
            nrm = _vertex_normals_welded(pos, idx).astype(np.float32)
            #  追加到 BIN
            while len(binc) % 4:
                binc += b"\x00"
            off = len(binc)
            raw = nrm.tobytes(order="C")
            binc += raw
            js.setdefault("bufferViews", []).append(
                {"buffer": 0, "byteOffset": off, "byteLength": len(raw), "target": 34962})
            bv_index = len(js["bufferViews"]) - 1
            acc = {"bufferView": bv_index, "componentType": 5126, "count": len(pos),
                   "type": "VEC3",
                   "min": nrm.min(axis=0).round(6).tolist(),
                   "max": nrm.max(axis=0).round(6).tolist()}
            js.setdefault("accessors", []).append(acc)
            attrs["NORMAL"] = len(js["accessors"]) - 1
            added += 1
    js.setdefault("buffers", [{}])[0]["byteLength"] = len(binc)
    return js, binc, added


def check_one(path: Path) -> dict:
    js, binc = read_glb(path)
    used = referenced_bufferviews(js)
    unused = sum(bv.get("byteLength", 0) for i, bv in enumerate(js.get("bufferViews", []))
                 if i not in used)
    attrs = set()
    for mesh in js.get("meshes", []):
        for prim in mesh.get("primitives", []):
            attrs |= set(prim.get("attributes", {}).keys())
    return dict(file=path.name, bytes=path.stat().st_size, unused_bv_kb=round(unused / 1024, 2),
                attrs=sorted(attrs),
                has_all_required=all(a in attrs for a in ("POSITION", "TEXCOORD_0", "NORMAL")))


def _targets(src: Path, dst: Path | None):
    if src.is_dir():
        files = sorted(src.glob("*.glb"))
    else:
        files = [src]
    for f in files:
        out = (dst / f.name) if (dst and dst.is_dir()) else (dst if dst else f)
        yield f, out


def main(argv=None):
    ap = argparse.ArgumentParser(description="GLB 瘦身（去未引用字节）与法线补全")
    ap.add_argument("action", choices=("check", "strip-unused", "add-normals", "optimize"))
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path, nargs="?", default=None)
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args(argv)

    if args.action == "check":
        rows = [check_one(p) for p in sorted(args.src.glob("*.glb"))] if args.src.is_dir() else [check_one(args.src)]
        for r in rows:
            print("%-16s %9d B  unused=%7.2f KiB  attrs=%s" % (
                r["file"], r["bytes"], r["unused_bv_kb"], ",".join(r["attrs"])))
        if args.json:
            args.json.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        return 0

    results = []
    if args.dst and args.dst.is_dir():
        args.dst.mkdir(parents=True, exist_ok=True)
    for src, dst in _targets(args.src, args.dst):
        js, binc = read_glb(src)
        before = src.stat().st_size
        normals_added = 0
        if args.action in ("strip-unused", "optimize"):
            js, binc = strip_unused(js, binc)
        if args.action in ("add-normals", "optimize"):
            js, binc, normals_added = add_normals(js, binc)
        dst.parent.mkdir(parents=True, exist_ok=True)
        write_glb(dst, js, binc)
        after = dst.stat().st_size
        rep = check_one(dst)
        results.append(dict(file=dst.name, bytes_before=before, bytes_after=after,
                            removed_kb=round((before - after) / 1024, 2),
                            unused_bv_after=rep["unused_bv_kb"],
                            normals_added=normals_added, attrs=rep["attrs"]))
        print("%-16s %9d -> %9d B  -%7.2f KiB  unused=%5.2f KiB  normals+=%d  %s" % (
            dst.name, before, after, (before - after) / 1024,
            rep["unused_bv_kb"], normals_added, ",".join(rep["attrs"])))
    if args.json:
        args.json.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())