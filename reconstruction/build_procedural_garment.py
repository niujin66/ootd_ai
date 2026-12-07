# -*- coding: utf-8 -*-
"""程序化生成 4 件新衣物（无实拍素材时的兜底，来源标注 procedural-template-v5）。

做法：以 person-001 v4 为底，按高度区间取人体面片 → 连续外扩 → 可选开襟/立领
      → Solidify 加布料厚度 → 平滑 → Smart UV → 布料贴图（斜纹/针织 + 法线）。

用法：
  blender -b -P build_procedural_garment.py -- <body.glb> <out_dir>
"""
import bpy
import bmesh
import json
import os
import sys

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
BODY = argv[0]
OUT = argv[1]
TEX = r"D:\Desktop\软创\_work\textures"
os.makedirs(OUT, exist_ok=True)

#  id, slot, z_lo, z_hi, offset_mm, hem_flare_mm, solidify_mm, tex, open_front, collar, exclude_hands
CFG = [
    dict(id="top-004", slot="inner_top", z=(0.80, 1.50), off=0.010, flare=0.010,
         solid=0.004, tex="white_cotton", open_front=False, collar=True, no_hands=True),
    dict(id="outer-004", slot="outerwear", z=(0.76, 1.52), off=0.042, flare=0.020,
         solid=0.006, tex="grey_knit", open_front=True, collar=True, no_hands=True),
    dict(id="bottom-003", slot="bottom", z=(0.055, 0.98), off=0.026, flare=0.014,
         solid=0.005, tex="khaki_canvas", open_front=False, collar=False, no_hands=False),
    dict(id="bottom-004", slot="bottom", z=(0.055, 0.98), off=0.036, flare=0.026,
         solid=0.005, tex="charcoal_twill", open_front=False, collar=False, no_hands=False),
]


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


def crop(shell, cfg):
    z_lo, z_hi = cfg["z"]
    bm = bmesh.new()
    bm.from_mesh(shell.data)
    bm.faces.ensure_lookup_table()
    drop = []
    for f in bm.faces:
        c = f.calc_center_median()
        if not (z_lo <= c.z <= z_hi):
            drop.append(f)
            continue
        if cfg["no_hands"] and c.z < 0.95 and abs(c.x) > 0.22:
            drop.append(f)
    bmesh.ops.delete(bm, geom=drop, context="FACES")
    lone = [v for v in bm.verts if not v.link_faces]
    if lone:
        bmesh.ops.delete(bm, geom=lone, context="VERTS")
    bm.to_mesh(shell.data)
    bm.free()
    shell.data.update()
    return len(shell.data.polygons)


def offset_shell(shell, cfg):
    z_lo, z_hi = cfg["z"]
    bm = bmesh.new()
    bm.from_mesh(shell.data)
    bm.verts.ensure_lookup_table()
    for v in bm.verts:
        z = v.co.z
        a = smoothstep(0.115, 0.205, abs(v.co.x))       # 手臂区过渡
        off = cfg["off"] * (1 - 0.35 * a)
        if z < z_lo + 0.08:                              # 下摆外扩
            t = 1.0 - (z - z_lo) / 0.08
            off += cfg["flare"] * max(0.0, min(1.0, t))
            radial = Vector((v.co.x, v.co.y, 0))
            if radial.length > 1e-6:
                v.co += radial.normalized() * cfg["flare"] * max(0.0, min(1.0, t))
        v.co += v.normal * off
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(shell.data)
    bm.free()
    shell.data.update()


def boundary_loops(bm):
    bnd = [e for e in bm.edges if len(e.link_faces) == 1]
    adj = {}
    for e in bnd:
        for v in e.verts:
            adj.setdefault(v.index, []).append(e)
    seen, loops = set(), []
    for v0 in list(adj):
        if v0 in seen:
            continue
        stack, comp = [v0], []
        seen.add(v0)
        while stack:
            c = stack.pop()
            for e in adj[c]:
                if e not in comp:
                    comp.append(e)
                for v in e.verts:
                    if v.index not in seen:
                        seen.add(v.index)
                        stack.append(v.index)
        loops.append(comp)
    loops.sort(key=len, reverse=True)
    return loops


def add_collar(shell, cfg):
    z_lo, z_hi = cfg["z"]
    bm = bmesh.new()
    bm.from_mesh(shell.data)
    loops = boundary_loops(bm)
    neck = None
    for comp in loops:
        vs = {v for e in comp for v in e.verts}
        zc = np.mean([v.co.z for v in vs])
        per = sum(e.calc_length() for e in comp)
        if per > 0.25 and zc > z_hi - 0.10:
            neck = comp
            break
    if neck is None:
        bm.free()
        return 0
    center = Vector((0.0, float(np.mean([v.co.y for e in neck for v in e.verts])),
                     float(np.mean([v.co.z for e in neck for v in e.verts]))))
    r = bmesh.ops.extrude_edge_only(bm, edges=neck)
    nv = [g for g in r["geom"] if isinstance(g, bmesh.types.BMVert)]
    for v in nv:
        v.co += Vector((0, 0, 0.022))
    edges = [g for g in r["geom"] if isinstance(g, bmesh.types.BMEdge) and len(g.link_faces) == 1]
    r2 = bmesh.ops.extrude_edge_only(bm, edges=edges)
    for g in r2["geom"]:
        if isinstance(g, bmesh.types.BMVert):
            radial = g.co - center
            radial.z = 0
            if radial.length > 1e-6:
                radial.normalize()
            g.co += Vector((0, 0, 0.012)) + radial * 0.010
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(shell.data)
    bm.free()
    shell.data.update()
    return len(nv)


def open_front(shell, cfg):
    z_lo, z_hi = cfg["z"]
    bm = bmesh.new()
    bm.from_mesh(shell.data)
    bm.faces.ensure_lookup_table()
    drop = []
    for f in bm.faces:
        c = f.calc_center_median()
        if c.y > -0.005 or not (z_lo + 0.02 <= c.z <= z_hi):
            continue
        t = (c.z - z_lo) / max(z_hi - z_lo, 1e-6)
        if abs(c.x) < 0.010 + 0.045 * (t ** 1.4):
            drop.append(f)
    bmesh.ops.delete(bm, geom=drop, context="FACES")
    lone = [v for v in bm.verts if not v.link_faces]
    if lone:
        bmesh.ops.delete(bm, geom=lone, context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(shell.data)
    bm.free()
    shell.data.update()
    return len(drop)


def solidify(shell, thick):
    m = shell.modifiers.new("t", "SOLIDIFY")
    m.thickness = thick
    m.offset = -1.0
    m.use_rim = True
    m.use_even_offset = False
    m.use_quality_normals = True
    m.thickness_clamp = 2.0
    bpy.context.view_layer.objects.active = shell
    bpy.ops.object.modifier_apply(modifier=m.name)


def smooth(shell, iters=2, factor=0.35):
    bm = bmesh.new()
    bm.from_mesh(shell.data)
    for _ in range(iters):
        bmesh.ops.smooth_vert(bm, verts=list(bm.verts), factor=factor,
                              use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.to_mesh(shell.data)
    bm.free()
    shell.data.update()


def push_out(shell, bvh, min_clear, rounds=8, cap=0.02):
    me = shell.data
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
            v.co += away * min(min_clear - d + 0.0004, cap)
            moved += 1
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(me)
        bm.free()
        me.update()
        if not moved:
            break
    return moved


def decimate_to(shell, target_tris):
    cur = len(shell.data.polygons)
    if cur <= target_tris:
        return cur
    m = shell.modifiers.new("dec", "DECIMATE")
    m.decimate_type = "COLLAPSE"
    m.ratio = max(0.05, target_tris / float(cur))
    bpy.context.view_layer.objects.active = shell
    bpy.ops.object.modifier_apply(modifier=m.name)
    return len(shell.data.polygons)


def unwrap(shell, tile=5.0):
    bpy.context.view_layer.objects.active = shell
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.01)
    bpy.ops.object.mode_set(mode="OBJECT")
    for d in shell.data.uv_layers.active.data:
        d.uv = (d.uv[0] * tile, d.uv[1] * tile)


def material(shell, gid, tex):
    m = bpy.data.materials.new(gid + "_mat")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    base = nt.nodes.new("ShaderNodeTexImage")
    base.image = bpy.data.images.load(os.path.join(TEX, tex + "_base.png"), check_existing=True)
    base.image.colorspace_settings.name = "sRGB"
    nt.links.new(base.outputs["Color"], b.inputs["Base Color"])
    nrm = nt.nodes.new("ShaderNodeTexImage")
    nrm.image = bpy.data.images.load(os.path.join(TEX, tex + "_normal.png"), check_existing=True)
    nrm.image.colorspace_settings.name = "Non-Color"
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = 0.55
    nt.links.new(nrm.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = 0.88
    b.inputs["Metallic"].default_value = 0.0
    shell.data.materials.clear()
    shell.data.materials.append(m)


def glb_info(path):
    b = open(path, "rb").read()
    off, js = 12, None
    while off < len(b):
        clen, ctype = struct.unpack("<II", b[off:off + 8])
        off += 8
        if ctype == 0x4E4F534A:
            js = json.loads(b[off:off + clen].decode("utf-8"))
        off += clen
    tris = sum(js["accessors"][pr["indices"]]["count"] // 3
               for m in js["meshes"] for pr in m["primitives"] if "indices" in pr)
    verts = sum(js["accessors"][pr["attributes"]["POSITION"]]["count"]
                for m in js["meshes"] for pr in m["primitives"])
    return dict(size=os.path.getsize(path), verts=verts, tris=tris,
                ext=js.get("extensionsUsed") or [], images=len(js.get("images", [])))


import struct

summary = {}
bpy.ops.wm.read_factory_settings(use_empty=True)
for cfg in CFG:
    gid = cfg["id"]
    print("\n== %s ==" % gid)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    body = imp(BODY)
    bvh = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
    shell = body  #  直接复用人体对象，裁掉不需要的面
    kept = crop(shell, cfg)
    print("   取样面 %d" % kept)
    offset_shell(shell, cfg)
    if cfg["collar"]:
        n = add_collar(shell, cfg)
        print("   领子顶点 %d" % n)
    if cfg["open_front"]:
        n = open_front(shell, cfg)
        print("   开襟切面 %d" % n)
    solidify(shell, cfg["solid"])
    smooth(shell)
    mc = {"inner_top": 0.005, "bottom": 0.006, "outerwear": 0.014}[cfg["slot"]]
    moved = push_out(shell, bvh, mc)
    print("   离体推挤 %d 顶点（目标 %.0f mm）" % (moved, mc * 1000))
    kept_tris = decimate_to(shell, 26000)
    print("   降面后三角面 %d" % kept_tris)
    unwrap(shell)
    material(shell, gid, cfg["tex"])
    for p in shell.data.polygons:
        p.use_smooth = True
    path = os.path.join(OUT, gid + ".glb")
    bpy.ops.object.select_all(action="DESELECT")
    shell.select_set(True)
    bpy.context.view_layer.objects.active = shell
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_yup=True,
                              use_selection=True, export_apply=True, export_image_format="AUTO")
    info = glb_info(path)
    print("   导出 %.2f MB verts %d tris %d ext=%s 贴图 %d" % (
        info["size"] / 1048576, info["verts"], info["tris"], info["ext"], info["images"]))
    summary[gid] = info

open(os.path.join(OUT, "procedural-summary.json"), "w", encoding="utf-8").write(
    json.dumps(summary, ensure_ascii=False, indent=2))
print("\nDONE")