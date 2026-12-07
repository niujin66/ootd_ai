# -*- coding: utf-8 -*-
"""把扫描重建的衣物网格自动定向、缩放到人体比例并贴合。

用法：
  blender -b -P fit_scanned_garment.py -- <衣物glb> <person.glb> <out.glb> <slot> <目标衣长cm> [新id]
"""
import bpy
import bmesh
import json
import math
import os
import struct
import sys

import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
GARMENT, PERSON, OUT, SLOT, TARGET_CM = argv[0], argv[1], argv[2], argv[3], float(argv[4])
NEWID = argv[5] if len(argv) > 5 else os.path.basename(OUT).replace(".glb", "")

CLEAR = {"inner_top": 0.005, "bottom": 0.006, "outerwear": 0.014}[SLOT]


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


def bbox(ob):
    v = np.array([x.co[:] for x in ob.data.vertices])
    return v.min(0), v.max(0)


def orient(ob):
    """按"高 > 宽 > 深、宽高比接近 0.7"选上轴，旋转到 Z 上。"""
    lo, hi = bbox(ob)
    ext = hi - lo
    best = None
    for up in range(3):
        others = [i for i in range(3) if i != up]
        for w_axis in others:
            d_axis = [i for i in others if i != w_axis][0]
            h, w, d = ext[up], ext[w_axis], ext[d_axis]
            score = abs(w / h - 0.70) + abs(d / h - 0.30)
            if best is None or score < best[0]:
                best = (score, up, w_axis, d_axis)
    _, up, w_axis, d_axis = best
    #  新坐标系：X <- 旧 w_axis，Y <- 旧 d_axis，Z <- 旧 up
    M = Matrix((
        [1.0 if w_axis == 0 else 0.0, 1.0 if w_axis == 1 else 0.0, 1.0 if w_axis == 2 else 0.0, 0.0],
        [1.0 if d_axis == 0 else 0.0, 1.0 if d_axis == 1 else 0.0, 1.0 if d_axis == 2 else 0.0, 0.0],
        [1.0 if up == 0 else 0.0, 1.0 if up == 1 else 0.0, 1.0 if up == 2 else 0.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ))
    if M.determinant() < 0:
        M[0] = -M[0]
    ob.matrix_world = M @ ob.matrix_world
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return dict(up_axis="xyz"[up], width_axis="xyz"[w_axis], depth_axis="xyz"[d_axis],
                score=round(float(best[0]), 3))


def scale_to_height(ob, target_m):
    lo, hi = bbox(ob)
    h = float(hi[2] - lo[2])
    k = target_m / max(h, 1e-6)
    for v in ob.data.vertices:
        v.co *= k
    ob.data.update()
    return k


def place_on_body(ob, body_lo, body_hi, slot):
    """x 居中、y 对齐躯干中心、z 顶对齐肩线下方一点。"""
    lo, hi = bbox(ob)
    cx = 0.0
    cy = float((body_lo[1] + body_hi[1]) / 2)
    top_z = float(body_hi[2] - 0.20)      # 肩线附近，避免顶到下巴
    for v in ob.data.vertices:
        v.co[0] += cx - (lo[0] + hi[0]) / 2
        v.co[1] += cy - (lo[1] + hi[1]) / 2
        v.co[2] += top_z - hi[2]
    ob.data.update()


def push_out(ob, bvh, min_clear, rounds=8, cap=0.03):
    me = ob.data
    for _ in range(rounds):
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.verts.ensure_lookup_table()
        moved = 0
        for v in bm.verts:
            loc, nor, idx, d = bvh.find_nearest(v.co)
            if loc is None or d >= min_clear:
                continue
            away = v.co - loc
            if away.length < 1e-7:
                away = v.normal.copy()
            away.normalize()
            v.co += away * min(min_clear - d + 0.0005, cap)
            moved += 1
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(me)
        bm.free()
        me.update()
        if not moved:
            break
    return moved


def pull_in(ob, bvh, max_gap, rounds=6, cap=0.02):
    """把离体超过 max_gap 的顶点拉回，形成"贴身但不穿"的带。"""
    me = ob.data
    for _ in range(rounds):
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.verts.ensure_lookup_table()
        moved = 0
        for v in bm.verts:
            loc, nor, idx, d = bvh.find_nearest(v.co)
            if loc is None or d <= max_gap:
                continue
            toward = loc - v.co
            if toward.length < 1e-9:
                continue
            toward.normalize()
            v.co += toward * min(d - max_gap, cap)
            moved += 1
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(me)
        bm.free()
        me.update()
        if not moved:
            break
    return moved


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    body = imp(PERSON)
    body_lo, body_hi = bbox(body)
    bvh = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
    print("   人体 bbox z %.3f..%.3f 胸宽 %.3f" % (
        body_lo[2], body_hi[2], body_hi[0] - body_lo[0]))

    g = imp(GARMENT)
    info_orient = orient(g)
    print("   定向：%s" % info_orient)
    k = scale_to_height(g, TARGET_CM / 100.0)
    print("   缩放 ×%.4f -> 衣长 %.1f cm" % (k, TARGET_CM))
    place_on_body(g, body_lo, body_hi, SLOT)
    max_gap = {"inner_top": 0.030, "bottom": 0.035, "outerwear": 0.060}[SLOT]
    pulled = pull_in(g, bvh, max_gap)
    moved = push_out(g, bvh, CLEAR)
    print("   收拢 %d 顶点（目标带 %.0f mm 内）" % (pulled, max_gap * 1000))
    for p in g.data.polygons:
        p.use_smooth = True

    #  顶点色材质（glTF 会导出 COLOR_0）
    if not g.data.color_attributes and len(g.data.vertices) > 0:
        print("   ! 无顶点色")
    m = bpy.data.materials.new(NEWID + "_mat")
    m.use_nodes = True
    nodes = m.node_tree
    bsdf = nodes.nodes.get("Principled BSDF")
    if g.data.color_attributes:
        attr = nodes.nodes.new("ShaderNodeVertexColor")
        attr.layer_name = g.data.color_attributes[0].name
        nodes.links.new(attr.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.85
    bsdf.inputs["Metallic"].default_value = 0.0
    g.data.materials.clear()
    g.data.materials.append(m)

    bpy.ops.object.select_all(action="DESELECT")
    g.select_set(True)
    bpy.context.view_layer.objects.active = g
    bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", export_yup=True,
                              use_selection=True, export_apply=True,
                              export_image_format="AUTO")
    v = np.array([x.co[:] for x in g.data.vertices])
    d = np.array([bvh.find_nearest(Vector(c))[3] for c in v])
    print("   推挤 %d 顶点 | 导出 %.2f MB | verts %d tris %d" % (
        moved, os.path.getsize(OUT) / 1048576, len(v), len(g.data.polygons)))
    print("   离体间隙 min %.1f 中位 %.1f mm | bbox cm x %.1f..%.1f z %.1f..%.1f" % (
        d.min() * 1000, np.median(d) * 1000,
        v[:, 0].min() * 100, v[:, 0].max() * 100, v[:, 2].min() * 100, v[:, 2].max() * 100))
    print("DONE")


main()