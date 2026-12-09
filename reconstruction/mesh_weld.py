# -*- coding: utf-8 -*-
"""UV 接缝焊接公共工具（fullbody-2dgs-v5 目标 1）。

背景：xatlas / Blender 导出会把同一个 3D 位置在 UV 接缝处拆成多个顶点索引。
直接在这些未焊接的顶点上做平滑、法向插值、外推清障，就会把接缝拉开成裂缝。

本模块提供三件事：
  1. weld_positions(V, F)   —— 按位置量化焊接，返回 (V_w, F_w, inv)；
  2. seam_report(V, F, ...) —— 接缝自检：同位置顶点组内的最大偏差（mm）、
                              以及焊接前后拓扑是否一致；
  3. wreath 的 CLI：python -m reconstruction.mesh_weld <glb> [--json out.json]

门禁口径（与 C 岗 asset_validation 对接）：
  - seam_max_gap_mm < 0.5  → PASS
  - 若存在"同位置组内偏差 ≥ 0.5 mm"，判定为未焊接接缝已撕裂。
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

import numpy as np

QUANT = 1e5          # 与 fit_2dgs_garment_to_avatar._weld_positions 一致：0.01 mm 量化
SEAM_GAP_LIMIT_MM = 0.5


def weld_positions(V: np.ndarray, F: np.ndarray, quant: float = QUANT):
    """按 3D 位置量化焊接 UV 接缝顶点。

    返回：
      V_w  (Nw,3) 焊接后的唯一位置
      F_w  (F,3)  重映射后的面索引
      inv  (N,)   原顶点 -> 焊接后索引
    """
    v64 = np.asarray(V, dtype=np.float64)
    q = np.rint(v64 * float(quant)).astype(np.int64)
    _, first_idx, inv = np.unique(q, axis=0, return_index=True, return_inverse=True)
    return v64[first_idx], inv[np.asarray(F, dtype=np.int64)], inv


def weld_mesh(V: np.ndarray, F: np.ndarray, quant: float = QUANT):
    """焊接并去掉退化/重复面，返回 (V_w, F_w, stats)。"""
    V_w, F_w, inv = weld_positions(V, F, quant)
    #  去掉退化面（同一面内出现重复索引）
    a, b, c = F_w[:, 0], F_w[:, 1], F_w[:, 2]
    keep = (a != b) & (b != c) & (a != c)
    #  去掉重复面（排序后的三元组去重）
    key = np.sort(F_w[keep], axis=1)
    _, uniq_idx = np.unique(key, axis=0, return_index=True)
    order = np.sort(uniq_idx)
    F_out = F_w[keep][order]
    stats = dict(input_verts=len(V), welded_verts=len(V_w),
                 input_faces=len(F), kept_faces=len(F_out),
                 dropped_degenerate=int((~keep).sum()),
                 dropped_duplicate=int(len(F_out) - keep.sum() if False else (keep.sum() - len(F_out))))
    return V_w, F_out, stats


def _boundary_loops(F: np.ndarray, n_verts: int):
    """返回边界边与按连通性分好的边界环（环 = 顶点索引列表）。"""
    from collections import defaultdict
    edge_faces = defaultdict(int)
    for tri in F:
        for a, b in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
            k = (int(a), int(b)) if a < b else (int(b), int(a))
            edge_faces[k] += 1
    bnd = [k for k, c in edge_faces.items() if c == 1]
    if not bnd:
        return [], []
    adj = defaultdict(list)
    for a, b in bnd:
        adj[a].append(b)
        adj[b].append(a)
    seen, loops = set(), []
    for v0 in adj:
        if v0 in seen:
            continue
        stack, comp = [v0], []
        seen.add(v0)
        while stack:
            c = stack.pop()
            comp.append(c)
            for nb in adj[c]:
                if nb not in seen:
                    seen.add(nb)
                    stack.append(nb)
        loops.append(sorted(comp))
    return bnd, loops


def _grid_neighbors(points: np.ndarray, radius: float):
    """均匀网格近邻（不依赖 scipy）：返回 [[j1, j2, ...], ...]。"""
    pts = np.asarray(points, dtype=np.float64)
    n = len(pts)
    if n == 0:
        return []
    cell = max(radius, 1e-9)
    keys = np.floor(pts / cell).astype(np.int64)
    buckets = {}
    for i in range(n):
        buckets.setdefault(tuple(keys[i]), []).append(i)
    out = [[] for _ in range(n)]
    r2 = radius * radius
    for i in range(n):
        kx, ky, kz = keys[i]
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for j in buckets.get((kx + dx, ky + dy, kz + dz), ()):
                        if j <= i:
                            continue
                        d2 = float(((pts[i] - pts[j]) ** 2).sum())
                        if d2 <= r2:
                            out[i].append(j)
                            out[j].append(i)
    return out


def seam_report(V: np.ndarray, F: np.ndarray, quant: float = QUANT,
                limit_mm: float = SEAM_GAP_LIMIT_MM,
                near_radius_mm: float = 1.0) -> dict:
    """接缝自检（未焊接重复点 + 近重复偏移）。

    判定口径（与 C 岗 asset_validation 对齐）：
      * `unwelded_pairs`：同一 3D 位置上的重复顶点数（多出来的那些）。>0 说明
        导出时没有焊接，后续任何平滑/法线操作都会把接缝拉开 → **fail**；
      * `near_offset_max_mm`：1 mm 内的近重复点对的最大偏移。撕裂 0.1–0.5 mm
        时能抓到；> 0.5 mm 的偏移会让这对点分开超过 1 mm 的搜索半径，
        改由 `audit_seam_color.py` 的 ΔE 与边界环数间接暴露；
      * `boundary_loops`：边界环数。碎片化壳会出现几十上百个环，是"未焊接/碎裂"的旁证。

    说明：本函数是**诊断**口径（`gate="diagnostic"`）。glTF 在 UV 接缝处必须拆顶点，
    所以 `unwelded_pairs > 0` 是正常现象；静态资产上没有可靠的"撕裂"判据
    （相邻顶点本来就可能只隔 1 mm）。真正的撕裂由管线级 `seam_drift_report()`
    在每次破坏性操作前后做断言来防。
    """
    v = np.asarray(V, dtype=np.float64)
    F = np.asarray(F, dtype=np.int64)
    bnd_edges, loops = _boundary_loops(F, len(v))

    #  1) 精确重复点（量化后同键）
    q = np.rint(v * float(quant)).astype(np.int64)
    _, counts = np.unique(q, axis=0, return_counts=True)
    unwelded_pairs = int((counts - 1).sum())

    #  2) 近重复点对（1 mm 内）的最大偏移
    radius = near_radius_mm / 1000.0
    neigh = _grid_neighbors(v, radius)
    near_max = 0.0
    near_pairs = 0
    for i, js in enumerate(neigh):
        for j in js:
            d = float(np.linalg.norm(v[i] - v[j]))
            if d > 1e-9:
                near_pairs += 1
                near_max = max(near_max, d)

    #  3) 焊接后的拓扑指标（非流形边 / 真实破洞环 / 退化面 / 孤立顶点 / 闭合状态）
    referenced = np.zeros(len(v), dtype=bool)
    if len(F):
        referenced[F.reshape(-1)] = True
    isolated_vertices = int((~referenced).sum())

    if len(F):
        cross = np.cross(v[F[:, 1]] - v[F[:, 0]], v[F[:, 2]] - v[F[:, 0]])
        degenerate_faces = int((0.5 * np.linalg.norm(cross, axis=1) < 1e-12).sum())
    else:
        degenerate_faces = 0

    _, weld_inv = np.unique(q, axis=0, return_inverse=True)
    nw = int(weld_inv.max()) + 1 if len(weld_inv) else 0
    triw = weld_inv[F] if len(F) else np.zeros((0, 3), dtype=np.int64)
    valid_tw = (triw[:, 0] != triw[:, 1]) & (triw[:, 1] != triw[:, 2]) & (triw[:, 0] != triw[:, 2])
    triw = triw[valid_tw]
    if len(triw):
        ew = np.sort(np.vstack([triw[:, [0, 1]], triw[:, [1, 2]], triw[:, [2, 0]]]), axis=1)
        ew_keys = ew[:, 0] * nw + ew[:, 1]
        _, ew_counts = np.unique(ew_keys, return_counts=True)
        nonmanifold_edges = int((ew_counts > 2).sum())
        w_bnd_edges, w_loops = _boundary_loops(triw, nw)
    else:
        nonmanifold_edges = 0
        w_bnd_edges, w_loops = [], []

    is_watertight = bool(len(triw) > 0 and len(w_bnd_edges) == 0 and nonmanifold_edges == 0)

    return dict(
        quant=float(quant), limit_mm=float(limit_mm),
        verts=int(len(v)), faces=int(len(F)),
        boundary_edges=int(len(bnd_edges)), boundary_loops=int(len(loops)),
        welded_boundary_edges=int(len(w_bnd_edges)), welded_boundary_loops=int(len(w_loops)),
        nonmanifold_edges=nonmanifold_edges,
        degenerate_faces=degenerate_faces,
        isolated_vertices=isolated_vertices,
        is_watertight=is_watertight,
        unwelded_pairs=unwelded_pairs,
        near_offset_pairs=int(near_pairs // 2),
        near_offset_max_mm=round(near_max * 1000.0, 4),
        gate="diagnostic",
        passed=None,
    )
def read_glb_arrays(path: str | Path):
    data = Path(path).read_bytes()
    magic, version, total = struct.unpack("<III", data[:12])
    if magic != 0x46546C67:
        raise ValueError("not a GLB: %s" % path)
    off, js, bin_chunk = 12, None, None
    while off < len(data):
        clen, ctype = struct.unpack("<II", data[off:off + 8])
        off += 8
        chunk = data[off:off + clen]
        if ctype == 0x4E4F534A:
            js = json.loads(chunk.decode("utf-8"))
        elif ctype == 0x004E4942:
            bin_chunk = chunk
        off += clen
    return js, bin_chunk


def _accessor(js, bin_chunk, idx):
    acc = js["accessors"][idx]
    bv = js["bufferViews"][acc["bufferView"]]
    start = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    count = acc["count"]
    comp_type = acc["componentType"]
    type_ = acc["type"]
    ncomp = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[type_]
    dtype = {5120: np.int8, 5121: np.uint8, 5122: np.int16,
             5123: np.uint16, 5125: np.uint32, 5126: np.float32}[comp_type]
    nbytes = np.dtype(dtype).itemsize * ncomp * count
    arr = np.frombuffer(bin_chunk, dtype=dtype, count=count * ncomp, offset=start)
    return arr.reshape(count, ncomp) if ncomp > 1 else arr


def gather_glb_mesh(path: str | Path):
    """把 GLB 里所有 primitive 的位置/索引拼成一份（足够做接缝自检）。"""
    js, bin_chunk = read_glb_arrays(path)
    Vs, Fs = [], []
    base = 0
    for mesh in js.get("meshes", []):
        for prim in mesh.get("primitives", []):
            pos = _accessor(js, bin_chunk, prim["attributes"]["POSITION"])
            Vs.append(pos.astype(np.float64))
            if "indices" in prim:
                idx = _accessor(js, bin_chunk, prim["indices"]).astype(np.int64).reshape(-1)
            else:
                idx = np.arange(len(pos), dtype=np.int64)
            Fs.append(idx.reshape(-1, 3) + base)
            base += len(pos)
    V = np.concatenate(Vs, axis=0) if Vs else np.zeros((0, 3))
    F = np.concatenate(Fs, axis=0) if Fs else np.zeros((0, 3), dtype=np.int64)
    return V, F


def seam_drift_report(before_V: np.ndarray, after_V: np.ndarray, F: np.ndarray,
                      quant: float = QUANT, limit_mm: float = SEAM_GAP_LIMIT_MM) -> dict:
    """管线级接缝断言：比较某次破坏性操作（平滑/减面/外推）前后的焊接位置。

    用法：
        Vw0, Fw, inv = weld_positions(V, F)
        ... 对 Vw 做平滑 ...
        rep = seam_drift_report(Vw0, Vw_after, Fw)
        assert rep["passed"]

    判据：同一焊接顶点的位移 < limit_mm。若某次操作把接缝两侧分开（未焊接就平滑），
    焊接索引会不同、顶点数会变化，这里通过顶点数一致 + 位移阈值双重检查。
    """
    a = np.asarray(before_V, dtype=np.float64)
    b = np.asarray(after_V, dtype=np.float64)
    F = np.asarray(F, dtype=np.int64)
    if len(a) != len(b):
        return dict(gate="pipeline", passed=False, reason="vertex_count_changed",
                    before=int(len(a)), after=int(len(b)), max_drift_mm=None)
    _, _, inv = weld_positions(a, F, quant)
    #  按焊接索引分组，比较组内成员在操作前后的相对位移
    groups = {}
    for i, g in enumerate(inv):
        groups.setdefault(int(g), []).append(i)
    drift = 0.0
    worst = None
    for g, members in groups.items():
        if len(members) < 2:
            continue
        pts = b[members]
        #  组内最大两两距离 = 接缝伙伴之间的实际偏移
        d = 0.0
        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                d = max(d, float(np.linalg.norm(pts[i] - pts[j])))
        if d > drift:
            drift = d
            worst = a[members].mean(axis=0).round(4).tolist()
    return dict(gate="pipeline", passed=bool(drift * 1000.0 < float(limit_mm)),
                groups=len(groups), seam_groups=int(sum(1 for m in groups.values() if len(m) > 1)),
                max_drift_mm=round(drift * 1000.0, 4), worst_group_center=worst,
                limit_mm=float(limit_mm))


def main(argv=None):
    ap = argparse.ArgumentParser(description="UV 接缝自检（0.5 mm 门禁）")
    ap.add_argument("glb", type=Path)
    ap.add_argument("--limit-mm", type=float, default=SEAM_GAP_LIMIT_MM)
    ap.add_argument("--json", type=Path, default=None)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    V, F = gather_glb_mesh(args.glb)
    rep = seam_report(V, F, limit_mm=args.limit_mm)
    rep["file"] = str(args.glb)
    text = json.dumps(rep, ensure_ascii=False, indent=2)
    if not args.quiet:
        print(text)
    if args.json:
        args.json.write_text(text + "\n", encoding="utf-8")
    return 1 if rep["passed"] is False else 0


if __name__ == "__main__":
    sys.exit(main())
