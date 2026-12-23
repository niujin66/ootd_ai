# -*- coding: utf-8 -*-
"""生成 S / M / L 三档标准身材人台（v2 A-3）。

说明：本机没有 SMPL-X 权重（受许可约束），这里按目标身高与三围做**分段比例变形**，
产出可直接加载切换的 3 档人台；口径标注为 `preset-standin`，待 SMPL-X 可用后替换。

用法：blender -b -P build_body_presets.py -- <person.glb> <out_dir>
"""
import bpy
import json
import os
import sys
import struct

import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SRC, OUT = argv[0], argv[1]
os.makedirs(OUT, exist_ok=True)

#  person-001 基准：168 cm / 88-74-90
BASE = dict(h=168.0, chest=88.0, waist=74.0, hip=90.0)
PRESETS = [
    dict(id="preset-S", label="偏瘦 S", h=165.0, chest=84.0, waist=68.0, hip=86.0),
    dict(id="preset-M", label="标准 M", h=175.0, chest=92.0, waist=76.0, hip=92.0),
    dict(id="preset-L", label="微胖 L", h=182.0, chest=102.0, waist=90.0, hip=100.0),
]


def smoothstep(a, b, x):
    t = np.clip((x - a) / max(b - a, 1e-9), 0.0, 1.0)
    return t * t * (3 - 2 * t)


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


def deform(ob, p):
    hr = p["h"] / BASE["h"]
    cr = (p["chest"] / BASE["chest"]) ** 0.5
    wr = (p["waist"] / BASE["waist"]) ** 0.5
    hipr = (p["hip"] / BASE["hip"]) ** 0.5

    def lat(z):
        if z >= 1.46:
            return 1.0
        if z >= 1.34:
            t = smoothstep(1.46, 1.34, z)
            return 1.0 * (1 - t) + cr * t
        if z >= 1.16:
            return cr
        if z >= 1.02:
            t = smoothstep(1.16, 1.02, z)
            return cr * (1 - t) + wr * t
        if z >= 0.94:
            t = smoothstep(1.02, 0.94, z)
            return wr * (1 - t) + hipr * t
        if z >= 0.82:
            return hipr
        if z >= 0.70:
            t = smoothstep(0.82, 0.70, z)
            return hipr * (1 - t) + (1 + 0.35 * (hipr - 1)) * t
        return 1 + 0.35 * (hipr - 1)

    for v in ob.data.vertices:
        z = v.co.z
        k = lat(float(z))
        v.co.x *= k
        v.co.y *= k
        v.co.z = z * hr
    ob.data.update()


bpy.ops.wm.read_factory_settings(use_empty=True)
results = []
for p in PRESETS:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ob = imp(SRC)
    deform(ob, p)
    for poly in ob.data.polygons:
        poly.use_smooth = True
    path = os.path.join(OUT, p["id"] + ".glb")
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_yup=True,
                              use_selection=True, export_apply=True, export_image_format="AUTO")
    v = np.array([x.co[:] for x in ob.data.vertices])
    height = float((v[:, 2].max() - v[:, 2].min()) * 100)
    results.append(dict(id=p["id"], label=p["label"], height_cm=round(height, 1),
                        target_cm=p["h"], size_bytes=os.path.getsize(path),
                        verts=int(len(v)), tris=int(len(ob.data.polygons))))
    print("   %-9s %-6s 身高 %.1f cm（目标 %.0f） | %.2f MB | %dv/%dt" % (
        p["id"], p["label"], height, p["h"], os.path.getsize(path) / 1048576,
        len(v), len(ob.data.polygons)))

open(os.path.join(OUT, "presets.json"), "w", encoding="utf-8", newline="\n").write(
    json.dumps(dict(source=os.path.basename(SRC), note="preset-standin（比例变形，非 SMPL-X 实测）",
                    presets=results), ensure_ascii=False, indent=2) + "\n")
print("DONE")