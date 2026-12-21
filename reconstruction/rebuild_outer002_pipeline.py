# -*- coding: utf-8 -*-
"""用「加固版衣物管线」重建 outer-002（v2 A-3 修订）。

不用手写"裁剪 + 沿法线外推 + Solidify"，改为：
  1. 从人体裁出外套区域（保留开口）；
  2. garment_pipeline_core.solidify_mesh（先焊接再 Solidify，避免 UV 撕裂）；
  3. garment_pipeline_core.conform_garment_to_body（按解剖分区做有界间隙贴合，代替逐点外推）；
  4. 导出 GLB，顶点用程序化灰斜纹色（无 UV 依赖）。

用法：
  python reconstruction/rebuild_outer002_pipeline.py <person.glb> <out.glb>
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parent))
from garment_pipeline_core import (  # noqa: E402
    conform_garment_to_body,
    load_single_mesh_yup,
    solidify_mesh,
)

Z_LO, Z_HI = 0.72, 1.52


def crop(body: trimesh.Trimesh) -> tuple[np.ndarray, np.ndarray]:
    """Y-up 下保留 [Z_LO, Z_HI] 区间的面，并去掉手部区域。"""
    v = np.asarray(body.vertices, dtype=np.float64)
    f = np.asarray(body.faces, dtype=np.int64)
    cent = v[f].mean(axis=1)
    keep = (cent[:, 1] >= Z_LO) & (cent[:, 1] <= Z_HI)
    keep &= ~((cent[:, 1] < 0.95) & (np.abs(cent[:, 0]) > 0.22))
    f = f[keep]
    used = np.unique(f)
    remap = -np.ones(len(v), dtype=np.int64)
    remap[used] = np.arange(len(used))
    return v[used], remap[f]


def main(src: str, out: str):
    body = load_single_mesh_yup(Path(src))
    body = trimesh.Trimesh(vertices=body.vertices, faces=body.faces, process=True)
    v, f = crop(body)
    print("   裁剪后 %d 顶点 / %d 面" % (len(v), len(f)))

    v2, f2, _uv = solidify_mesh(v, f, thickness=0.006)
    print("   加厚后 %d 顶点 / %d 面" % (len(v2), len(f2)))

    v3, stats = conform_garment_to_body(v2, f2, body, "outerwear")
    print("   贴合：%s" % {k: (round(x, 4) if isinstance(x, float) else x) for k, x in stats.items() if k in
                        ("min_gap", "max_gap", "moved", "max_push", "slot")})

    mesh = trimesh.Trimesh(vertices=v3, faces=f2, process=True)
    #  统一的哑灰斜纹色（无贴图，避免再引入 UV/贴图问题）
    mesh.visual.vertex_colors = np.tile([120, 122, 128, 255], (len(v3), 1)).astype(np.uint8)
    mesh.remove_unreferenced_vertices()
    mesh.export(out)

    #  非流形边统计
    e = mesh.edges_sorted
    uniq, counts = np.unique(e, axis=0, return_counts=True)
    print("   非流形边 %d｜顶点 %d 面 %d｜%.2f MB" % (
        int((counts > 2).sum()), len(mesh.vertices), len(mesh.faces),
        Path(out).stat().st_size / 1048576))
    print("DONE")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])