# -*- coding: utf-8 -*-
"""从 2DGS 点云重建衣物网格（真实扫描来源，非程序生成）。

流程：PLY -> 点云(含 SH 颜色/法线) -> Poisson 重建 -> 按密度裁剪 -> 最大连通块
      -> 平滑 -> 降面 -> 最近邻回传顶点色 -> 输出 GLB/OBJ。

用法：
  python reconstruct_from_cloud.py <ply> <out.glb> [--depth 9] [--tris 40000] [--trim 0.05]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import open3d as o3d
import trimesh

SH_C0 = 0.28209479177387814


def read_ply(path: Path):
    with open(path, "rb") as f:
        header = b""
        while b"end_header" not in header:
            header += f.readline()
        txt = header.decode("ascii")
        lines = [l for l in txt.splitlines() if l.strip()]
        n = int([l for l in lines if l.startswith("element vertex")][0].split()[-1])
        props = [l.split()[-1] for l in lines if l.startswith("property float")]
        arr = np.frombuffer(f.read(), dtype=np.float32, count=n * len(props)).reshape(n, len(props))
    idx = {k: i for i, k in enumerate(props)}
    xyz = arr[:, [idx["x"], idx["y"], idx["z"]]].astype(np.float64)
    rgb = np.clip(0.5 + SH_C0 * arr[:, [idx["f_dc_0"], idx["f_dc_1"], idx["f_dc_2"]]], 0, 1)
    has_n = all(k in idx for k in ("nx", "ny", "nz"))
    nrm = arr[:, [idx["nx"], idx["ny"], idx["nz"]]].astype(np.float64) if has_n else None
    return xyz, rgb, nrm


def reconstruct(ply: Path, depth=9, target_tris=40000, trim_q=0.05, smooth_iters=5):
    xyz, rgb, nrm = read_ply(ply)
    print("   点云 %d 点，bbox %s" % (len(xyz), np.round(xyz.max(0) - xyz.min(0), 3)))

    pc = o3d.geometry.PointCloud()
    pc.points = o3d.utility.Vector3dVector(xyz)
    pc.colors = o3d.utility.Vector3dVector(rgb)
    if nrm is not None and np.linalg.norm(nrm, axis=1).mean() > 0.5:
        pc.normals = o3d.utility.Vector3dVector(nrm)
    else:
        pc.estimate_normals(o3d.geometry.KDTreeSearchParamKNN(knn=30))
    pc.orient_normals_consistent_tangent_plane(30)

    mesh, densities = o3d.geometry.TriangleMesh.create_from_point_cloud_poisson(
        pc, depth=int(depth), scale=1.1, linear_fit=False, n_threads=4)
    densities = np.asarray(densities)
    if trim_q > 0:
        thr = np.quantile(densities, trim_q)
        mesh.remove_vertices_by_mask(densities < thr)
    mesh.remove_degenerate_triangles()
    mesh.remove_duplicated_triangles()
    mesh.remove_duplicated_vertices()
    mesh.remove_unreferenced_vertices()

    #  最大连通块
    tri = mesh.triangles
    labels = mesh.cluster_connected_triangles()[0] if hasattr(mesh, "cluster_connected_triangles") else None
    if labels is not None:
        labels = np.asarray(labels)
        if len(labels) and labels.max() > 0:
            keep_label = np.bincount(labels).argmax()
            mesh.remove_triangles_by_mask(labels != keep_label)
            mesh.remove_unreferenced_vertices()

    mesh = mesh.filter_smooth_taubin(number_of_iterations=int(smooth_iters))
    mesh.compute_vertex_normals()

    #  降面
    tris = len(mesh.triangles)
    if tris > target_tris:
        mesh = mesh.simplify_quadric_decimation(int(target_tris))
        mesh.compute_vertex_normals()

    V = np.asarray(mesh.vertices)
    F = np.asarray(mesh.triangles)

    #  最近邻回传颜色
    from scipy.spatial import cKDTree
    tree = cKDTree(xyz)
    _, nn = tree.query(V, k=1)
    C = rgb[nn]

    tm = trimesh.Trimesh(vertices=V, faces=F, vertex_colors=C, process=False)
    info = dict(points=int(len(xyz)), verts=int(len(V)), tris=int(len(F)),
                bbox_min=V.min(0).round(4).tolist(), bbox_max=V.max(0).round(4).tolist(),
                extent=(V.max(0) - V.min(0)).round(4).tolist(),
                color_mean=C.mean(0).round(4).tolist())
    return tm, info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ply", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--depth", type=int, default=9)
    ap.add_argument("--tris", type=int, default=40000)
    ap.add_argument("--trim", type=float, default=0.05)
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args()
    tm, info = reconstruct(args.ply, args.depth, args.tris, args.trim)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    tm.export(args.out)
    info["file"] = str(args.out)
    info["size_bytes"] = args.out.stat().st_size
    print(json.dumps(info, ensure_ascii=False, indent=2))
    if args.json:
        args.json.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()