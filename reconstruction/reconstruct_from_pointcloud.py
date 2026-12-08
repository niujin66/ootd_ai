# -*- coding: utf-8 -*-
"""从 2DGS 点云重建衣物网格（真实点云重建来源，非程序化生成）。

P0-1 修复点：
  1. PLY 读取增加魔数、EOF 检测、头部大小限制、格式校验（binary_little_endian 1.0）、
     完整标量属性类型字节布局解析、点数与字节长度校验、必填属性及 NaN/Inf 校验；
  2. 导出后自动经 ``export_glb_guard`` 剥离 Filament 禁用扩展（KHR_materials_*）。

用法：
  python reconstruction/reconstruct_from_pointcloud.py <ply> <out.glb> [--depth 9] [--tris 40000] [--trim 0.05]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

import numpy as np
import open3d as o3d
from scipy.spatial import cKDTree
import trimesh

RECON_DIR = Path(__file__).resolve().parent
if str(RECON_DIR) not in sys.path:
    sys.path.insert(0, str(RECON_DIR))

from garment_pipeline_core import strip_glb_in_place  # noqa: E402

SH_C0 = 0.28209479177387814
_MAX_PLY_HEADER_BYTES = 1024 * 1024  # 1 MiB

_PLY_SCALAR_DTYPES: dict[str, str] = {
    "char": "i1",
    "int8": "i1",
    "uchar": "u1",
    "uint8": "u1",
    "short": "<i2",
    "int16": "<i2",
    "ushort": "<u2",
    "uint16": "<u2",
    "int": "<i4",
    "int32": "<i4",
    "uint": "<u4",
    "uint32": "<u4",
    "float": "<f4",
    "float32": "<f4",
    "double": "<f8",
    "float64": "<f8",
}


def read_ply(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
    """严格解析二进制 little-endian PLY 点云（含 EOF、格式、属性布局、字节截断与有限性校验）。"""
    ply_path = Path(path)
    if not ply_path.is_file():
        raise FileNotFoundError(f"PLY 文件不存在：{ply_path}")

    with open(ply_path, "rb") as f:
        header_lines: list[str] = []
        total_hdr_bytes = 0
        found_end = False
        while True:
            raw_line = f.readline()
            if raw_line == b"":
                raise ValueError(f"损坏的 PLY 文件（缺少 end_header 即到达 EOF）：{ply_path}")
            total_hdr_bytes += len(raw_line)
            if total_hdr_bytes > _MAX_PLY_HEADER_BYTES:
                raise ValueError(f"损坏的 PLY 文件（文件头超过 1 MiB）：{ply_path}")
            line_str = raw_line.decode("ascii", errors="strict").strip()
            header_lines.append(line_str)
            if line_str == "end_header":
                found_end = True
                break

        if not found_end or not header_lines or header_lines[0] != "ply":
            raise ValueError(f"无效 PLY 文件头（首行不是 ply）：{ply_path}")

        fmt_line = next((l for l in header_lines if l.startswith("format ")), None)
        if fmt_line is None or fmt_line != "format binary_little_endian 1.0":
            raise ValueError(f"不支持的 PLY 格式：{fmt_line!r}（仅支持 binary_little_endian 1.0）")

        current_element: str | None = None
        vertex_count: int | None = None
        vertex_fields: list[tuple[str, str]] = []

        for line in header_lines:
            if not line or line.startswith(("ply", "format ", "comment ", "obj_info ", "end_header")):
                continue
            parts = line.split()
            if parts[0] == "element":
                if len(parts) != 3:
                    raise ValueError(f"无效 element 行：{line!r}")
                current_element = parts[1]
                try:
                    cnt = int(parts[2])
                except ValueError as exc:
                    raise ValueError(f"无效 element 数量：{line!r}") from exc
                if current_element == "vertex":
                    vertex_count = cnt
            elif parts[0] == "property":
                if current_element != "vertex":
                    continue
                if len(parts) == 5 and parts[1] == "list":
                    raise ValueError(f"vertex 元素不支持 list 属性：{line!r}")
                if len(parts) != 3:
                    raise ValueError(f"无效 property 行：{line!r}")
                ptype, pname = parts[1], parts[2]
                if ptype not in _PLY_SCALAR_DTYPES:
                    raise ValueError(f"不支持的 PLY 属性类型：{ptype!r}（字段 {pname}）")
                vertex_fields.append((pname, _PLY_SCALAR_DTYPES[ptype]))

        if vertex_count is None or vertex_count <= 0:
            raise ValueError(f"PLY 文件缺少有效的 element vertex 数量：{vertex_count}")
        if not vertex_fields:
            raise ValueError("PLY 文件 vertex 元素没有任何有效属性")

        field_names = {name for name, _ in vertex_fields}
        for req in ("x", "y", "z"):
            if req not in field_names:
                raise ValueError(f"PLY 缺少必需坐标属性：{req}")

        dtype = np.dtype(vertex_fields)
        expected_bytes = vertex_count * dtype.itemsize
        payload = f.read(expected_bytes)
        if len(payload) < expected_bytes:
            raise ValueError(
                f"PLY 顶点数据截断：期望 {expected_bytes} 字节（{vertex_count} 点 × {dtype.itemsize}B），实际 {len(payload)} 字节"
            )
        arr = np.frombuffer(payload, dtype=dtype, count=vertex_count)

    xyz = np.column_stack([arr["x"], arr["y"], arr["z"]]).astype(np.float64)
    if not np.isfinite(xyz).all():
        raise ValueError("PLY 坐标包含 NaN 或 Inf")

    if {"f_dc_0", "f_dc_1", "f_dc_2"} <= field_names:
        sh = np.column_stack([arr["f_dc_0"], arr["f_dc_1"], arr["f_dc_2"]]).astype(np.float64)
        if not np.isfinite(sh).all():
            raise ValueError("PLY 球谐颜色包含 NaN 或 Inf")
        rgb = np.clip(0.5 + SH_C0 * sh, 0.0, 1.0)
    elif {"red", "green", "blue"} <= field_names:
        raw_c = np.column_stack([arr["red"], arr["green"], arr["blue"]]).astype(np.float64)
        scale = 255.0 if raw_c.max() > 1.0 else 1.0
        rgb = np.clip(raw_c / scale, 0.0, 1.0)
    else:
        raise ValueError("PLY 缺少颜色属性（需要 f_dc_0/1/2 或 red/green/blue）")

    has_n = {"nx", "ny", "nz"} <= field_names
    nrm = (
        np.column_stack([arr["nx"], arr["ny"], arr["nz"]]).astype(np.float64)
        if has_n
        else None
    )
    if nrm is not None and not np.isfinite(nrm).all():
        nrm = None
    return xyz, rgb, nrm


def reconstruct(
    ply: Path,
    depth: int = 9,
    target_tris: int = 40000,
    trim_q: float = 0.05,
    smooth_iters: int = 5,
) -> tuple[trimesh.Trimesh, dict[str, Any]]:
    xyz, rgb, nrm = read_ply(ply)
    print("   点云 %d 点，bbox %s" % (len(xyz), np.round(xyz.max(0) - xyz.min(0), 3)))

    pc = o3d.geometry.PointCloud()
    pc.points = o3d.utility.Vector3dVector(xyz)
    pc.colors = o3d.utility.Vector3dVector(rgb)
    if nrm is not None and np.linalg.norm(nrm, axis=1).mean() > 0.5:
        pc.normals = o3d.utility.Vector3dVector(nrm)
    else:
        pc.estimate_normals(o3d.geometry.KDTreeSearchParamKNN(knn=min(30, max(3, len(xyz) - 1))))
    pc.orient_normals_consistent_tangent_plane(min(30, max(3, len(xyz) - 1)))

    mesh, densities = o3d.geometry.TriangleMesh.create_from_point_cloud_poisson(
        pc, depth=int(depth), scale=1.1, linear_fit=False, n_threads=4
    )
    densities = np.asarray(densities)
    if trim_q > 0 and len(densities) > 0:
        thr = np.quantile(densities, trim_q)
        mesh.remove_vertices_by_mask(densities < thr)
    mesh.remove_degenerate_triangles()
    mesh.remove_duplicated_triangles()
    mesh.remove_duplicated_vertices()
    mesh.remove_unreferenced_vertices()

    if hasattr(mesh, "cluster_connected_triangles") and len(mesh.triangles) > 0:
        labels = np.asarray(mesh.cluster_connected_triangles()[0])
        if len(labels) and labels.max() > 0:
            keep_label = np.bincount(labels).argmax()
            mesh.remove_triangles_by_mask(labels != keep_label)
            mesh.remove_unreferenced_vertices()

    if len(mesh.triangles) == 0:
        raise RuntimeError("Poisson 重建未生成有效三角网格")

    mesh = mesh.filter_smooth_taubin(number_of_iterations=int(smooth_iters))
    mesh.compute_vertex_normals()

    tris = len(mesh.triangles)
    if tris > target_tris:
        mesh = mesh.simplify_quadric_decimation(int(target_tris))
        mesh.compute_vertex_normals()

    V = np.asarray(mesh.vertices, dtype=np.float64)
    F = np.asarray(mesh.triangles, dtype=np.int64)

    tree = cKDTree(xyz)
    _, nn = tree.query(V, k=1)
    C = rgb[nn]

    tm = trimesh.Trimesh(vertices=V, faces=F, vertex_colors=C, process=False)
    info = dict(
        points=int(len(xyz)),
        verts=int(len(V)),
        tris=int(len(F)),
        bbox_min=V.min(0).round(4).tolist(),
        bbox_max=V.max(0).round(4).tolist(),
        extent=(V.max(0) - V.min(0)).round(4).tolist(),
        color_mean=C.mean(0).round(4).tolist(),
    )
    return tm, info


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="从 2DGS 点云重建衣物网格（含 PLY 严格校验与 glTF 扩展清理）")
    ap.add_argument("ply", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--depth", type=int, default=9)
    ap.add_argument("--tris", type=int, default=40000)
    ap.add_argument("--trim", type=float, default=0.05)
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args(argv)

    tm, info = reconstruct(args.ply, args.depth, args.tris, args.trim)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    tm.export(str(args.out))
    strip_glb_in_place(args.out)

    info["file"] = str(args.out)
    info["size_bytes"] = args.out.stat().st_size
    print(json.dumps(info, ensure_ascii=False, indent=2))
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
