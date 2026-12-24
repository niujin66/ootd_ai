# -*- coding: utf-8 -*-
"""SDF 重建衣物（v2 A-4 修订版）：人体壳体 + Poisson/SDF 重建，保证水密流形。

为什么换回这条路线：
  放样法（parametric_garments）虽然 nonman=0，但形状是"桶 + 锥形管 + 漂浮环"，
  肉眼不像衣服。真实廓形必须来自人体壳体（肩线、袖窿、下摆、裤腿都由人体决定）。

流程：
  1. 按区域裁人体面片（上衣含手臂、裤子含双腿，去掉手）；
  2. 沿顶点法线外扩 gap，下摆/裤脚按径向加 flare；
  3. 采样点云 -> Poisson 重建（水密、流形）-> 密度裁剪 -> 最大连通块；
  4. Taubin 平滑 + 二次误差降面；
  5. 导出 GLB（材质/UV 由 Blender 后处理）。

用法：
  python reconstruction/sdf_garment.py <person.glb> <out.glb> <slot> [--flip]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import open3d as o3d
import trimesh

SLOT = {
    "inner_top": dict(z=(0.80, 1.50), gap=0.009, flare=0.012, hands=True, thick=0.006),
    "outerwear": dict(z=(0.74, 1.53), gap=0.030, flare=0.024, hands=True, thick=0.008),
    "bottom":    dict(z=(0.055, 0.98), gap=0.014, flare=0.016, hands=False, thick=0.006),
}


def load_body(path: Path) -> trimesh.Trimesh:
    m = trimesh.load(str(path), process=False)
    if isinstance(m, trimesh.Scene):
        m = trimesh.util.concatenate(tuple(m.geometry.values()))
    return trimesh.Trimesh(vertices=np.asarray(m.vertices, float), faces=np.asarray(m.faces), process=False)


def crop(body: trimesh.Trimesh, z_lo, z_hi, hands: bool):
    v = np.asarray(body.vertices, float)
    f = np.asarray(body.faces, int)
    cent = v[f].mean(axis=1)
    keep = (cent[:, 1] >= z_lo) & (cent[:, 1] <= z_hi)
    if hands:
        keep &= ~((cent[:, 1] < 0.95) & (np.abs(cent[:, 0]) > 0.215))
    f = f[keep]
    used = np.unique(f)
    remap = -np.ones(len(v), dtype=np.int64)
    remap[used] = np.arange(len(used))
    return trimesh.Trimesh(vertices=v[used], faces=remap[f], process=False)


def offset_shell(shell: trimesh.Trimesh, gap: float, flare: float, z_lo: float, z_hi: float):
    v = np.asarray(shell.vertices, float).copy()
    n = np.asarray(shell.vertex_normals, float)
    #  平滑法线，避免逐点噪声把壳推歪
    f = np.asarray(shell.faces, int)
    for _ in range(3):
        acc = np.zeros_like(v)
        cnt = np.zeros(len(v))
        for k in range(3):
            np.add.at(acc, f[:, k], n[f[:, (k + 1) % 3]] + n[f[:, (k + 2) % 3]])
            np.add.at(cnt, f[:, k], 2.0)
        n = acc / np.maximum(cnt, 1e-9)[:, None]
        ln = np.linalg.norm(n, axis=1, keepdims=True)
        n = n / np.where(ln < 1e-9, 1.0, ln)
    #  肩部收一点（避免肩宽爆炸），下摆外扩
    for i in range(len(v)):
        y = v[i, 1]
        g = gap
        if y < z_lo + 0.09:
            t = 1.0 - (y - z_lo) / 0.09
            radial = np.array([v[i, 0], 0.0, v[i, 2]])
            ln = np.linalg.norm(radial)
            if ln > 1e-6:
                v[i] += radial / ln * flare * max(0.0, min(1.0, t))
            g += 0.4 * flare * max(0.0, min(1.0, t))
        v[i] += n[i] * g
    return trimesh.Trimesh(vertices=v, faces=f, process=False)


def sdf_rebuild(shell: trimesh.Trimesh, step: float = 0.006, smooth_iters: int = 6, thick_vox: int = 2):
    """体素化 -> 填洞成实体 -> 有符号距离 -> Marching Cubes（天然水密、流形）。

    与 Poisson 的区别：这条路不依赖点云法线方向，也不会在薄壁处破洞；
    代价是分辨率受 step 限制（默认 6 mm）。
    """
    from scipy.ndimage import binary_dilation, binary_fill_holes, distance_transform_edt
    from skimage.measure import marching_cubes

    v = np.asarray(shell.vertices, float)
    lo = v.min(axis=0) - 7 * step
    hi = v.max(axis=0) + 7 * step
    dims = np.maximum(np.ceil((hi - lo) / step).astype(int) + 1, 4)

    pts, _ = trimesh.sample.sample_surface(shell, 260000)
    idx = np.clip(np.rint((pts - lo) / step).astype(int), 0, dims - 1)
    occ = np.zeros(tuple(dims), dtype=bool)
    occ[idx[:, 0], idx[:, 1], idx[:, 2]] = True
    #  实心填充保证水密（薄壳在体素尺度会被掐断出破洞），
    #  代价是腋下/裆部会把人体也包进实体，导出前用 push_out_signed 顶出去。
    occ = binary_dilation(occ, iterations=1)
    solid = np.zeros_like(occ)
    for j in range(dims[1]):
        solid[:, j, :] = binary_fill_holes(occ[:, j, :])
    solid |= occ

    din = distance_transform_edt(solid, sampling=step)          #  到外部的距离（体内 >0）
    dout = distance_transform_edt(~solid, sampling=step)        #  到实体的距离（体外 >0）
    sdf = dout - din                                            #  体内为负、体外为正

    verts, faces, _normals, _ = marching_cubes(sdf, level=0.0, spacing=(step, step, step))
    verts = verts + lo

    m = trimesh.Trimesh(vertices=verts, faces=faces, process=False)
    m.merge_vertices()
    m.update_faces(m.unique_faces())
    m.update_faces(m.nondegenerate_faces())
    m.remove_unreferenced_vertices()
    if smooth_iters:
        #  Taubin 平滑（λ/μ 交替，避免体积收缩）
        #  用 open3d 更稳：trimesh 的 smooth 在新版本里已移除
        om = o3d.geometry.TriangleMesh()
        om.vertices = o3d.utility.Vector3dVector(np.asarray(m.vertices, float))
        om.triangles = o3d.utility.Vector3iVector(np.asarray(m.faces, np.int32))
        om = om.filter_smooth_taubin(number_of_iterations=int(smooth_iters))
        om.compute_vertex_normals()
        m = trimesh.Trimesh(vertices=np.asarray(om.vertices),
                            faces=np.asarray(om.triangles), process=False)
    m.fix_normals()
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("person", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("slot", choices=tuple(SLOT))
    ap.add_argument("--step", type=float, default=0.008)
    ap.add_argument("--smooth", type=int, default=6)
    ap.add_argument("--thick-vox", type=int, default=2)
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args()
    cfg = SLOT[args.slot]

    body = load_body(args.person)
    shell = crop(body, cfg["z"][0], cfg["z"][1], cfg["hands"])
    shell = offset_shell(shell, cfg["gap"], cfg["flare"], cfg["z"][0], cfg["z"][1])
    print("   壳体 %d 顶点 / %d 面" % (len(shell.vertices), len(shell.faces)))
    m = sdf_rebuild(shell, args.step, args.smooth, args.thick_vox)
    print("   SDF 重建 %d 顶点 / %d 面" % (len(m.vertices), len(m.faces)))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    if not m.is_watertight:
        m.fill_holes()
        m.remove_unreferenced_vertices()
    #  把贴体/腋下/裆部顶出人体，消除"实心包住身体"带来的穿模
    from garment_pipeline_core import push_out_signed
    body_ref = load_body(args.person)
    clear = {"inner_top": 0.008, "outerwear": 0.022, "bottom": 0.010}[args.slot]
    v0 = np.asarray(m.vertices, float)
    v1, _st = push_out_signed(v0, body_ref, clear, rounds=8, cap=0.05)
    m = trimesh.Trimesh(vertices=v1, faces=np.asarray(m.faces), process=False)
    m.export(args.out)

    e = np.sort(m.edges_sorted, axis=1)
    u, c = np.unique(e, axis=0, return_counts=True)
    info = dict(slot=args.slot, verts=int(len(m.vertices)), tris=int(len(m.faces)),
                nonman=int((c > 2).sum()), boundary=int((c == 1).sum()),
                watertight=bool(m.is_watertight), size_bytes=args.out.stat().st_size)
    print("   nonman=%d boundary=%d watertight=%s %.2f MB" % (
        info["nonman"], info["boundary"], info["watertight"], info["size_bytes"] / 1048576))
    if args.json:
        args.json.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print("DONE")


if __name__ == "__main__":
    main()