# -*- coding: utf-8 -*-
"""重建 outer-002 为独立拓扑外套（v2 A-3）。

现状问题：outer-001 与 outer-002 顶点/面片完全一致（9907v/16204t，vHash 相同），
属于"同模改贴图"。本脚本从人体重新取样生成一件**结构不同**的夹克：
  - 衣长更长（下摆到 0.72 m）、外扩更大；
  - 三段立领 + 前中拉链门襟（沿前中线挤出一条凸起）；
  - 侧缝收腰（腰部径向收缩 6 mm）；
  - 降面到 ~2.2 万面，拓扑与 outer-001 必然不同。

用法：blender -b -P rebuild_outer002.py -- <person.glb> <out.glb>
"""
import bpy
import bmesh
import json
import os
import struct
import sys

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
PERSON, OUT = argv[0], argv[1]
TEX = r"D:\Desktop\软创\_work\textures"

Z_LO, Z_HI = 0.72, 1.52          # 比 outer-001（0.78–1.50）更长
OFF, FLARE, SOLID = 0.038, 0.022, 0.006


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


def smoothstep(a, b, x):
    t = np.clip((x - a) / max(b - a, 1e-9), 0.0, 1.0)
    return t * t * (3 - 2 * t)


bpy.ops.wm.read_factory_settings(use_empty=True)
body = imp(PERSON)
bvh = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())

bm = bmesh.new()
bm.from_mesh(body.data)
bm.faces.ensure_lookup_table()
drop = []
for f in bm.faces:
    c = f.calc_center_median()
    if not (Z_LO <= c.z <= Z_HI):
        drop.append(f)
    elif c.z < 0.95 and abs(c.x) > 0.22:      # 去掉手部
        drop.append(f)
bmesh.ops.delete(bm, geom=drop, context="FACES")
lone = [v for v in bm.verts if not v.link_faces]
if lone:
    bmesh.ops.delete(bm, geom=lone, context="VERTS")

#  外扩 + 收腰 + 下摆外扩
for v in bm.verts:
    z = v.co.z
    a = smoothstep(0.115, 0.205, abs(v.co.x))
    off = OFF * (1 - 0.30 * a)
    waist = 1.0 - 0.20 * smoothstep(0.98, 1.10, z) * (1 - smoothstep(1.10, 1.24, z))
    off *= waist
    if z < Z_LO + 0.10:
        t = 1.0 - (z - Z_LO) / 0.10
        radial = Vector((v.co.x, v.co.y, 0))
        if radial.length > 1e-6:
            v.co += radial.normalized() * FLARE * max(0.0, min(1.0, t))
    v.co += v.normal * off
bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
bm.to_mesh(body.data)
bm.free()
body.data.update()

#  前中拉链门襟：沿 y 最小处的中线挤出一条窄脊
mesh_obj = body
bm = bmesh.new()
bm.from_mesh(mesh_obj.data)
bm.verts.ensure_lookup_table()
#  找前中线附近的边，向内偏移 2mm 形成门襟缝
front_edges = []
for e in bm.edges:
    v1, v2 = e.verts
    if abs(v1.co.x) < 0.012 and abs(v2.co.x) < 0.012 and v1.co.y < 0 and v2.co.y < 0 \
            and Z_LO + 0.05 < v1.co.z < Z_HI - 0.04:
        front_edges.append(e)
if front_edges:
    r = bmesh.ops.extrude_edge_only(bm, edges=front_edges)
    for g in r["geom"]:
        if isinstance(g, bmesh.types.BMVert):
            g.co.y += 0.006        # 门襟凸起 6 mm
bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
bm.to_mesh(mesh_obj.data)
bm.free()
mesh_obj.data.update()

#  三段立领
bm = bmesh.new()
bm.from_mesh(mesh_obj.data)
bnd = [e for e in bm.edges if len(e.link_faces) == 1]
adj = {}
for e in bnd:
    for v in e.verts:
        adj.setdefault(v.index, []).append(e)
loops = []
if adj:
    seen = set()
    for v0 in list(adj):
        if v0 in seen:
            continue
        stack, comp = [v0], set()
        seen.add(v0)
        while stack:
            c = stack.pop()
            for e in adj[c]:
                comp.add(e)
                for v in e.verts:
                    if v.index not in seen:
                        seen.add(v.index)
                        stack.append(v.index)
        comp = list(comp)
        zc = np.mean([v.co.z for e in comp for v in e.verts])
        per = sum(e.calc_length() for e in comp)
        loops.append((per, zc, comp))
neck = None
for per, zc, comp in sorted(loops, key=lambda t: -t[0]):
    if per > 0.25 and zc > Z_HI - 0.12:
        neck = comp
        break
if neck:
    r = bmesh.ops.extrude_edge_only(bm, edges=neck)
    for g in r["geom"]:
        if isinstance(g, bmesh.types.BMVert):
            g.co.z += 0.026
    edges2 = [g for g in r["geom"] if isinstance(g, bmesh.types.BMEdge) and len(g.link_faces) == 1]
    r2 = bmesh.ops.extrude_edge_only(bm, edges=edges2)
    for g in r2["geom"]:
        if isinstance(g, bmesh.types.BMVert):
            radial = Vector((g.co.x, g.co.y, 0))
            if radial.length > 1e-6:
                radial.normalize()
            g.co.z += 0.014
            g.co += radial * 0.012
bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
bm.to_mesh(mesh_obj.data)
bm.free()
mesh_obj.data.update()

#  厚度 + 平滑 + 降面
m = mesh_obj.modifiers.new("t", "SOLIDIFY")
m.thickness = SOLID
m.offset = -1.0
m.use_rim = True
m.use_even_offset = False
m.thickness_clamp = 2.0
bpy.context.view_layer.objects.active = mesh_obj
bpy.ops.object.modifier_apply(modifier=m.name)

bm = bmesh.new()
bm.from_mesh(mesh_obj.data)
for _ in range(2):
    bmesh.ops.smooth_vert(bm, verts=list(bm.verts), factor=0.3,
                          use_axis_x=True, use_axis_y=True, use_axis_z=True)
bm.to_mesh(mesh_obj.data)
bm.free()
mesh_obj.data.update()

tris = len(mesh_obj.data.polygons)
if tris > 22000:
    d = mesh_obj.modifiers.new("d", "DECIMATE")
    d.decimate_type = "COLLAPSE"
    d.ratio = 22000 / float(tris)
    bpy.ops.object.modifier_apply(modifier=d.name)

#  UV + 材质
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.01)
bpy.ops.object.mode_set(mode="OBJECT")
for d0 in mesh_obj.data.uv_layers.active.data:
    d0.uv = (d0.uv[0] * 6.0, d0.uv[1] * 6.0)

mat = bpy.data.materials.new("outer-002-v2")
mat.use_nodes = True
nt = mat.node_tree
b = nt.nodes.get("Principled BSDF")
img = nt.nodes.new("ShaderNodeTexImage")
img.image = bpy.data.images.load(os.path.join(TEX, "grey_twill_base.png"), check_existing=True)
img.image.colorspace_settings.name = "sRGB"
nt.links.new(img.outputs["Color"], b.inputs["Base Color"])
nrm = nt.nodes.new("ShaderNodeTexImage")
nrm.image = bpy.data.images.load(os.path.join(TEX, "grey_twill_normal.png"), check_existing=True)
nrm.image.colorspace_settings.name = "Non-Color"
nm = nt.nodes.new("ShaderNodeNormalMap")
nm.inputs["Strength"].default_value = 0.55
nt.links.new(nrm.outputs["Color"], nm.inputs["Color"])
nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
b.inputs["Roughness"].default_value = 0.82
mesh_obj.data.materials.clear()
mesh_obj.data.materials.append(mat)
for p in mesh_obj.data.polygons:
    p.use_smooth = True

bpy.ops.object.select_all(action="DESELECT")
mesh_obj.select_set(True)
bpy.context.view_layer.objects.active = mesh_obj
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", export_yup=True,
                          use_selection=True, export_apply=True, export_image_format="AUTO")

v = np.array([x.co[:] for x in mesh_obj.data.vertices])
d = np.array([bvh.find_nearest(Vector(c))[3] for c in v])
print("   导出 %.2f MB | verts %d tris %d | 间隙 min %.1f 中位 %.1f mm | bbox z %.2f..%.2f" % (
    os.path.getsize(OUT) / 1048576, len(v), len(mesh_obj.data.polygons),
    d.min() * 1000, np.median(d) * 1000, v[:, 2].min(), v[:, 2].max()))
print("DONE")