# -*- coding: utf-8 -*-
"""把衣物顶点按"人体径向剖面"重定位到目标间隙带内（同时解决穿模与浮空）。

做法：对每个衣物顶点 v，取同一高度的体轴点 a=(0, cy, v.z)，沿 dir=(v-a) 方向
      对体表做射线，取**最外层交点**距离 r_body；把顶点放到 a + dir*(r_body + clearance)。
      若 r_body 超出 [min_gap, max_gap] 带，则夹到带内（避免过度贴合或浮空）。

比"最近距离推挤"可靠：最近距离对体内顶点仍为正，推挤修不了深穿模。

用法：
  blender -b -P conform_to_body.py -- <garment.glb> <person.glb> <out.glb> <slot>
"""
import bpy
import json
import os
import sys

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
G, P, OUT, SLOT = argv[0], argv[1], argv[2], argv[3]
CFG = {"inner_top": (0.008, 0.020), "bottom": (0.010, 0.028), "outerwear": (0.024, 0.055)}[SLOT]
MIN_GAP, MAX_GAP = CFG


def imp(path):
    before = set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.context.scene.objects if o not in before and o.type == "MESH"]
    for o in bpy.context.scene.objects:
        o.select_set(False)
    for o in new:
        o.select_set(True)
    bpy.context.view_layer.objects.active = new[0]
    if len(new) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return ob


bpy.ops.wm.read_factory_settings(use_empty=True)
person = imp(P)
bvh = BVHTree.FromObject(person, bpy.context.evaluated_depsgraph_get())
pv = np.array([v.co[:] for v in person.data.vertices])
cy = float((pv[:, 1].min() + pv[:, 1].max()) / 2)

g = imp(G)
eps = 1e-5
moved = 0
skipped = 0
for v in g.data.vertices:
    a = Vector((0.0, cy, v.co.z))
    d = v.co - a
    r = d.length
    if r < 1e-4:
        skipped += 1
        continue
    d.normalize()
    #  取最外层交点
    best = 0.0
    origin = a + d * eps
    for _ in range(48):
        loc, nor, idx, dist = bvh.ray_cast(origin, d, 3.0)
        if loc is None:
            break
        best = max(best, (loc - a).length)
        origin = loc + d * eps
    if best <= 0:
        skipped += 1
        continue
    target = min(max(best + MIN_GAP, MIN_GAP), best + MAX_GAP)
    if abs(target - r) > 1e-5:
        v.co = a + d * target
        moved += 1
g.data.update()
for p in g.data.polygons:
    p.use_smooth = True

bpy.ops.object.select_all(action="DESELECT")
g.select_set(True)
bpy.context.view_layer.objects.active = g
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", export_yup=True,
                          use_selection=True, export_apply=True, export_image_format="AUTO")
print(json.dumps(dict(garment=os.path.basename(G), slot=SLOT, moved=moved, skipped=skipped,
                      verts=len(g.data.vertices), size_bytes=os.path.getsize(OUT)),
                 ensure_ascii=False))
print("DONE")