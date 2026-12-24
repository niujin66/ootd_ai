# -*- coding: utf-8 -*-
"""参数化服装生成（v2 A-4）：流形天生的"放样"做法。

为什么不用"人体取样 + Solidify"：那条路会生出非流形边与破洞（A-3 实测 137–1,759）。
放样（loft）构造的每个部件都是闭合流形，拼在一起天然 nonman=0。

产出 3 件独立拓扑新品：
  top-003    雾霾蓝牛津纺长袖衬衫（翻领 + 门襟 + 袖口）
  outer-002  深灰立领拉链夹克（立领 + 拉链门襟）
  bottom-003 炭灰九分微阔西裤（平直腰头 + 两条锥形裤腿）

用法：
  python reconstruction/parametric_garments.py <person.glb> <out_dir> [--gap-scale 1.0]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image

TEX = Path(r"D:\Desktop\软创\_work\textures")
SEG = 96          #  环向分段


#  ---------- 基础几何 ----------
def ring_points(c, rx, rz, seg=SEG, phase=0.0):
    t = np.linspace(0, 2 * math.pi, seg, endpoint=False) + phase
    pts = np.stack([c[0] + rx * np.cos(t), np.full(seg, c[1]), c[2] + rz * np.sin(t)], axis=1)
    return pts


def loft(rings, seg=SEG, cap_top=True, cap_bottom=True):
    """rings: [(center, rx, rz)] 由下到上；返回 (verts, faces)。"""
    verts = []
    for c, rx, rz in rings:
        verts.append(ring_points(c, rx, rz, seg))
    V = np.concatenate(verts, axis=0)
    faces = []
    for i in range(len(rings) - 1):
        a = i * seg
        b = (i + 1) * seg
        for k in range(seg):
            k2 = (k + 1) % seg
            faces.append([a + k, a + k2, b + k2])
            faces.append([a + k, b + k2, b + k])
    #  封口（扇形）
    if cap_bottom:
        c0 = len(V)
        V = np.vstack([V, np.mean(verts[0], axis=0)])
        for k in range(seg):
            faces.append([c0, (k + 1) % seg, k])
    if cap_top:
        c1 = len(V)
        V = np.vstack([V, np.mean(verts[-1], axis=0)])
        base = (len(rings) - 1) * seg
        for k in range(seg):
            faces.append([c1, base + k, base + (k + 1) % seg])
    return V, np.asarray(faces, dtype=np.int64)


def tube_along(p0, p1, r0, r1, seg=SEG, steps=10, up_hint=(0, 1, 0)):
    """沿 p0->p1 的锥形圆管（闭合两端），用于袖子/裤腿。"""
    p0 = np.asarray(p0, dtype=float)
    p1 = np.asarray(p1, dtype=float)
    d = p1 - p0
    L = float(np.linalg.norm(d))
    d = d / max(L, 1e-9)
    up = np.asarray(up_hint, dtype=float)
    side = np.cross(d, up)
    if np.linalg.norm(side) < 1e-6:
        side = np.cross(d, np.array([1.0, 0, 0]))
    side /= np.linalg.norm(side)
    up2 = np.cross(side, d)
    verts, faces = [], []
    for i in range(steps + 1):
        t = i / steps
        c = p0 + d * (L * t)
        r = r0 * (1 - t) + r1 * t
        ang = np.linspace(0, 2 * math.pi, seg, endpoint=False)
        pts = c[None, :] + side[None, :] * (r * np.cos(ang))[:, None] + up2[None, :] * (r * np.sin(ang))[:, None]
        verts.append(pts)
    V = np.concatenate(verts, axis=0)
    for i in range(steps):
        a, b = i * seg, (i + 1) * seg
        for k in range(seg):
            k2 = (k + 1) % seg
            faces.append([a + k, a + k2, b + k2])
            faces.append([a + k, b + k2, b + k])
    #  两端封口
    c0 = len(V); V = np.vstack([V, p0])
    for k in range(seg):
        faces.append([c0, (k + 1) % seg, k])
    c1 = len(V); V = np.vstack([V, p1])
    base = steps * seg
    for k in range(seg):
        faces.append([c1, base + k, base + (k + 1) % seg])
    return V, np.asarray(faces, dtype=np.int64)


def band(c, rx_in, rz_in, rx_out, rz_out, y0, y1, seg=SEG):
    """环形带（领子/袖口/腰头），内外两层 + 上下封口，流形闭合。"""
    rings = [
        (np.array([c[0], y0, c[2]]), rx_out, rz_out),
        (np.array([c[0], y1, c[2]]), rx_out, rz_out),
    ]
    Vo, Fo = loft(rings, seg=seg, cap_top=False, cap_bottom=False)
    rings_in = [
        (np.array([c[0], y0, c[2]]), rx_in, rz_in),
        (np.array([c[0], y1, c[2]]), rx_in, rz_in),
    ]
    Vi, Fi = loft(rings_in, seg=seg, cap_top=False, cap_bottom=False)
    off = len(Vo)
    V = np.vstack([Vo, Vi])
    F = [Fo]
    F.append(Fi[:, ::-1] + off)
    #  上下环封口
    n = len(Vo)
    seg2 = seg
    top_o = n - seg2
    top_i = n + off - seg2 if False else n + n - seg2
    for k in range(seg2):
        k2 = (k + 1) % seg2
        #  下环：外环第 0 圈 与 内环第 0 圈
        F.append(np.array([[k, k2, off + k2], [k, off + k2, off + k]]))
        #  上环
        F.append(np.array([[top_o + k, off + top_o + k, off + top_o + k2],
                           [top_o + k, off + top_o + k2, top_o + k2]]))
    return V, np.concatenate([np.asarray(f, dtype=np.int64) for f in F], axis=0)


def body_section(body, y, half=0.015):
    vy = body.vertices
    sel = vy[np.abs(vy[:, 1] - y) < half]
    if len(sel) < 8:
        sel = vy[np.argsort(np.abs(vy[:, 1] - y))[:200]]
    rx = float(np.percentile(np.abs(sel[:, 0]), 97))
    rz = float(np.percentile(np.abs(sel[:, 2]), 97))
    cz = float(np.median(sel[:, 2]))
    return rx, rz, cz


def push_out(parts, body, min_clear):
    """用加固管线的有符号距离推挤，消除放样件与身体的穿插。"""
    from garment_pipeline_core import push_out_signed
    out = []
    for V, F in parts:
        V2, _stats = push_out_signed(V, body, min_clear, rounds=6, cap=0.04)
        out.append((V2, F))
    return out


def build_mesh(parts, uv_scale=4.0):
    """合并多部件；每部件独立 UV（u=环向, v=高度），按部件索引取纹理区域。"""
    Vs, Fs, UVs = [], [], []
    off = 0
    for V, F in parts:
        Vs.append(V)
        Fs.append(F + off)
        #  逐顶点 UV：以 XZ 平面极角为 u、Y 为 v
        cx = V[:, 0].mean()
        cz = V[:, 2].mean()
        ang = (np.arctan2(V[:, 2] - cz, V[:, 0] - cx) / (2 * math.pi)) % 1.0
        ymin, ymax = V[:, 1].min(), V[:, 1].max()
        vv = (V[:, 1] - ymin) / max(ymax - ymin, 1e-6)
        UVs.append(np.stack([ang, vv], axis=1))
        off += len(V)
    V = np.vstack(Vs)
    F = np.vstack(Fs)
    UV = np.vstack(UVs) * uv_scale
    return V, F, UV


def save_glb(path, V, F, UV, tex_path, rough=0.85):
    mesh = trimesh.Trimesh(vertices=V, faces=F, process=False)
    mesh.vertex_normals  #  触发计算
    img = Image.open(tex_path).convert("RGB")
    mat = trimesh.visual.material.PBRMaterial(
        name="mat", baseColorTexture=img, metallicFactor=0.0, roughnessFactor=rough)
    mesh.visual = trimesh.visual.TextureVisuals(uv=UV, material=mat)
    mesh.export(path)
    return path


#  ---------- 三件单品 ----------
def build_shirt(body, gap=0.010):
    H = float(body.vertices[:, 1].max())
    hem, chest, sh = 0.50 * H, 0.745 * H, 0.855 * H
    rxc, rzc, cz = body_section(body, chest)
    rxh, rzh, _ = body_section(body, hem)
    rings = []
    for i in range(14):
        t = i / 13
        y = hem + (sh - hem) * t
        rx = (1 - t) * (rxh + gap + 0.012) + t * (rxc + gap)
        rz = (1 - t) * (rzh + gap + 0.010) + t * (rzc + gap)
        rings.append((np.array([0.0, y, cz]), rx, rz))
    torso = loft(rings)
    #  袖子：肩点 -> 腕
    sx = rxc * 0.92
    sh_y = sh - 0.02
    parts = [torso]
    for s in (-1, 1):
        p0 = np.array([s * sx, sh_y, cz])
        p1 = np.array([s * (sx + 0.10), 0.30 * H, cz])
        parts.append(tube_along(p0, p1, 0.062 + gap, 0.040 + gap, steps=14))
        #  袖口
        parts.append(band((p1[0], 0, p1[2]), 0.038, 0.038, 0.046, 0.046,
                          p1[1] - 0.015, p1[1] + 0.030))
    #  领子（立领 + 外翻近似）
    neck_y = 0.885 * H
    parts.append(band((0.0, 0, cz), 0.062, 0.058, 0.082, 0.078, neck_y, neck_y + 0.045))
    #  门襟（窄条）
    pv, pf = tube_along(np.array([0.0, hem + 0.02, cz + rzc * 0.98]),
                        np.array([0.0, sh - 0.02, cz + rzc * 0.98]),
                        0.012, 0.012, seg=16, steps=4)
    parts.append((pv, pf))
    return parts


def build_jacket(body, gap=0.028):
    H = float(body.vertices[:, 1].max())
    hem, chest, sh = 0.455 * H, 0.745 * H, 0.860 * H
    rxc, rzc, cz = body_section(body, chest)
    rxh, rzh, _ = body_section(body, hem)
    rings = []
    for i in range(14):
        t = i / 13
        y = hem + (sh - hem) * t
        rx = (1 - t) * (rxh + gap + 0.020) + t * (rxc + gap)
        rz = (1 - t) * (rzh + gap + 0.018) + t * (rzc + gap)
        rings.append((np.array([0.0, y, cz]), rx, rz))
    torso = loft(rings)
    parts = [torso]
    sx = rxc * 0.95
    for s in (-1, 1):
        p0 = np.array([s * sx, sh - 0.03, cz])
        p1 = np.array([s * (sx + 0.11), 0.29 * H, cz])
        parts.append(tube_along(p0, p1, 0.075 + gap, 0.048 + gap, steps=14))
    #  立领
    neck_y = 0.885 * H
    parts.append(band((0.0, 0, cz), 0.066, 0.062, 0.092, 0.088, neck_y, neck_y + 0.055))
    #  拉链门襟
    zv, zf = tube_along(np.array([0.0, hem + 0.02, cz + rzc * 0.99]),
                        np.array([0.0, sh - 0.03, cz + rzc * 0.99]),
                        0.010, 0.010, seg=12, steps=4)
    parts.append((zv, zf))
    return parts


def build_trousers(body, gap=0.012):
    H = float(body.vertices[:, 1].max())
    waist, hip, crotch, ankle = 0.575 * H, 0.50 * H, 0.42 * H, 0.055 * H
    rxw, rzw, cz = body_section(body, waist)
    rxh, rzh, _ = body_section(body, hip)
    #  腰头 + 臀部一体化
    rings = [
        (np.array([0.0, waist, cz]), rxw + gap, rzw + gap),
        (np.array([0.0, hip, cz]), rxh + gap + 0.004, rzh + gap + 0.004),
        (np.array([0.0, crotch, cz]), rxh + gap + 0.002, rzh + gap + 0.002),
    ]
    parts = [loft(rings)]
    #  腰头环带
    parts.append(band((0.0, 0, cz), rxw + gap - 0.002, rzw + gap - 0.002,
                      rxw + gap + 0.010, rzw + gap + 0.010, waist - 0.035, waist))
    #  两条腿
    for s in (-1, 1):
        p0 = np.array([s * rxw * 0.52, crotch, cz])
        p1 = np.array([s * rxw * 0.62, ankle, cz * 0.5])
        parts.append(tube_along(p0, p1, 0.098 + gap, 0.070 + gap, steps=14))
    return parts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("person", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    body = trimesh.load(str(args.person), process=False)
    if isinstance(body, trimesh.Scene):
        body = trimesh.util.concatenate([g for g in body.geometry.values()])
    print("人体 %d 顶点，身高 %.3f m" % (len(body.vertices), body.vertices[:, 1].max()))

    specs = [
        ("top-003", build_shirt, "oxford_blue_base.png", 0.86),
        ("outer-002", build_jacket, "grey_twill_base.png", 0.82),
        ("bottom-003", build_trousers, "trouser_charcoal_base.png", 0.88),
    ]
    report = []
    for gid, fn, tex, rough in specs:
        parts = fn(body)
        clear = {"top-003": 0.008, "outer-002": 0.020, "bottom-003": 0.010}[gid]
        parts = push_out(parts, body, clear)
        V, F, UV = build_mesh(parts)
        path = args.out / (gid + ".glb")
        save_glb(path, V, F, UV, TEX / tex, rough)
        e = np.sort(trimesh.Trimesh(vertices=V, faces=F, process=False).edges_sorted, axis=1)
        u, c = np.unique(e, axis=0, return_counts=True)
        nn = trimesh.Trimesh(vertices=V, faces=F, process=False).vertex_normals
        info = dict(asset_id=gid, verts=int(len(V)), tris=int(len(F)),
                    nonman=int((c > 2).sum()), size_bytes=path.stat().st_size,
                    has_normals=bool(nn is not None and len(nn) == len(V)))
        report.append(info)
        print("   %-11s %6dv/%6dt  nonman=%d  %.2f MB  normals=%s" % (
            gid, info["verts"], info["tris"], info["nonman"],
            info["size_bytes"] / 1048576, info["has_normals"]))
    (args.out / "build-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("DONE")


if __name__ == "__main__":
    main()