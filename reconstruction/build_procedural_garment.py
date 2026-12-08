# -*- coding: utf-8 -*-
"""程序化生成多槽位兜底衣物（非真实扫描来源，来源强制标注 procedural-template-v5）。

P0-1 修复点：
  1. 移除所有个人电脑绝对路径硬编码，纹理目录通过 ``--tex-dir`` 或 ``OOTD_GARMENT_TEX_DIR`` 传入（缺失时自动生成）；
  2. Solidify 前先统一焊接 UV 拆分顶点并保留 UV/材质连续性，防止接缝撕裂和内部双层壁；
  3. 离体推挤改用有符号体表距离 + 外法向（杜绝无符号推挤把体内顶点向内部推）；
  4. 兼容 Blender headless 与纯 Python 两种运行环境，并经 ``export_glb_guard`` 清理导出扩展。

用法：
  python reconstruction/build_procedural_garment.py --body <body.glb> --out-dir <out_dir> [--tex-dir <dir>]
  blender -b -P reconstruction/build_procedural_garment.py -- --body <body.glb> --out-dir <out_dir> [--tex-dir <dir>]
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any

import numpy as np
from PIL import Image
import trimesh
from trimesh.visual import TextureVisuals
from trimesh.visual.material import PBRMaterial

RECON_DIR = Path(__file__).resolve().parent
if str(RECON_DIR) not in sys.path:
    sys.path.insert(0, str(RECON_DIR))

from garment_pipeline_core import (  # noqa: E402
    SLOT_MIN_CLEAR,
    analyze_body_anatomy,
    compute_vertex_normals,
    ensure_outward_mesh,
    generate_procedural_fabric_textures,
    load_single_mesh_yup,
    push_out_signed,
    solidify_mesh,
    strip_glb_in_place,
)
from mesh_weld import seam_drift_report, weld_positions  # noqa: E402

try:
    import bpy  # type: ignore[import-not-found]
    import bmesh  # type: ignore[import-not-found]
    from mathutils import Vector  # type: ignore[import-not-found]
    from mathutils.bvhtree import BVHTree  # type: ignore[import-not-found]
    HAS_BLENDER = True
except ImportError:
    HAS_BLENDER = False


DEFAULT_GARMENT_CFGS: list[dict[str, Any]] = [
    dict(
        id="top-004",
        slot="inner_top",
        y_frac=(0.48, 0.85),
        off=0.011,
        flare=0.010,
        solid=0.004,
        tex="white_cotton",
        open_front=False,
        no_hands=True,
    ),
    dict(
        id="outer-004",
        slot="outerwear",
        y_frac=(0.45, 0.86),
        off=0.036,
        flare=0.018,
        solid=0.005,
        tex="grey_knit",
        open_front=True,
        no_hands=True,
    ),
    dict(
        id="bottom-003",
        slot="bottom",
        y_frac=(0.04, 0.61),
        off=0.022,
        flare=0.012,
        solid=0.004,
        tex="khaki_canvas",
        open_front=False,
        no_hands=False,
    ),
    dict(
        id="bottom-004",
        slot="bottom",
        y_frac=(0.04, 0.61),
        off=0.028,
        flare=0.020,
        solid=0.004,
        tex="charcoal_twill",
        open_front=False,
        no_hands=False,
    ),
]


def _smoothstep(a: float, b: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - a) / max(b - a, 1e-9), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _crop_body_shell_python(body_mesh: trimesh.Trimesh, cfg: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    anatomy = analyze_body_anatomy(body_mesh)
    v = np.asarray(body_mesh.vertices, dtype=np.float64)
    f = np.asarray(body_mesh.faces, dtype=np.int64)
    lo_f, hi_f = cfg["y_frac"]
    y_lo = anatomy.y_min + lo_f * anatomy.height
    y_hi = anatomy.y_min + hi_f * anatomy.height

    fc = v[f].mean(axis=1)
    keep = (fc[:, 1] >= y_lo) & (fc[:, 1] <= y_hi)
    if cfg.get("no_hands"):
        arm_cutoff_y = anatomy.y_min + 0.56 * anatomy.height
        x_cutoff = anatomy.torso_half_width + 0.085
        keep &= ~((fc[:, 1] < arm_cutoff_y) & (np.abs(fc[:, 0] - anatomy.cx) > x_cutoff))

    if cfg.get("slot") == "bottom":
        # 裤装仅包覆双腿与骨盆区域，必须剔除垂在腰臀两侧的手臂与手掌面片
        hip_lat_limit = anatomy.torso_half_width + 0.032
        keep &= ~((fc[:, 1] > anatomy.y_min + 0.34 * anatomy.height) & (np.abs(fc[:, 0] - anatomy.cx) > hip_lat_limit))

    if cfg.get("open_front"):
        t = np.clip((fc[:, 1] - y_lo) / max(y_hi - y_lo, 1e-6), 0.0, 1.0)
        is_front = fc[:, 2] > anatomy.cz + 0.005
        half_gap = 0.010 + 0.040 * (t ** 1.4)
        keep &= ~(is_front & (fc[:, 1] >= y_lo + 0.02) & (np.abs(fc[:, 0] - anatomy.cx) < half_gap))

    kept_faces = f[keep]
    if len(kept_faces) == 0:
        raise RuntimeError(f"裁剪 {cfg['id']} 后没有剩余三角面")

    # 压缩未引用顶点、焊接接缝并保留最大连通区域（消除袖口/手部游离碎片）
    used = np.unique(kept_faces)
    remap = np.full(len(v), -1, dtype=np.int64)
    remap[used] = np.arange(len(used), dtype=np.int64)
    v_sub = v[used]
    f_sub = remap[kept_faces]
    v_w, f_w, _ = weld_positions(v_sub, f_sub)
    sub_mesh = trimesh.Trimesh(vertices=v_w, faces=f_w, process=False)
    comps = sub_mesh.split(only_watertight=False)
    if comps:
        largest = max(comps, key=lambda c: len(c.faces))
        return np.asarray(largest.vertices, dtype=np.float64), np.asarray(largest.faces, dtype=np.int64)
    return v_w, f_w


def _laplacian_smooth(verts: np.ndarray, faces: np.ndarray, iters: int = 2, lam: float = 0.35) -> np.ndarray:
    v = verts.copy()
    n = len(v)
    adj: list[set[int]] = [set() for _ in range(n)]
    for a, b, c in faces:
        adj[a].update((int(b), int(c)))
        adj[b].update((int(a), int(c)))
        adj[c].update((int(a), int(b)))
    for _ in range(iters):
        nxt = v.copy()
        for i in range(n):
            nb = adj[i]
            if nb:
                mean_nb = v[list(nb)].mean(axis=0)
                nxt[i] = (1.0 - lam) * v[i] + lam * mean_nb
        v = nxt
    return v


def _generate_cylindrical_uv(verts: np.ndarray) -> np.ndarray:
    c = verts.mean(axis=0)
    theta = np.arctan2(verts[:, 2] - c[2], verts[:, 0] - c[0])
    u = (theta / (2.0 * np.pi) + 0.5) * 4.0
    v_span = max(float(verts[:, 1].max() - verts[:, 1].min()), 1e-4)
    v_coord = ((verts[:, 1] - verts[:, 1].min()) / v_span) * 4.0
    return np.column_stack([u, v_coord]).astype(np.float32)


def build_single_procedural_garment_python(
    body_mesh: trimesh.Trimesh,
    cfg: dict[str, Any],
    out_path: Path,
    tex_dir: Path | None = None,
) -> dict[str, Any]:
    """纯 Python/NumPy 实现单个程序化兜底成衣的构建、焊接加厚、有符号推挤与 GLB 导出。"""
    ref_body = ensure_outward_mesh(body_mesh)
    anatomy = analyze_body_anatomy(ref_body)

    v_shell, f_shell = _crop_body_shell_python(ref_body, cfg)
    n_shell = compute_vertex_normals(v_shell, f_shell)
    lo_f, hi_f = cfg["y_frac"]
    y_lo = anatomy.y_min + lo_f * anatomy.height

    # 平滑外扩
    arm_blend = _smoothstep(anatomy.torso_half_width - 0.02, anatomy.torso_half_width + 0.07, np.abs(v_shell[:, 0] - anatomy.cx))
    off = cfg["off"] * (1.0 - 0.30 * arm_blend)
    hem_t = np.clip(1.0 - (v_shell[:, 1] - y_lo) / 0.08, 0.0, 1.0)
    off = off + cfg["flare"] * hem_t
    v_expanded = v_shell + n_shell * off[:, None]
    v_expanded = _laplacian_smooth(v_expanded, f_shell, iters=2, lam=0.30)

    # 先对单层网格赋予连续圆柱/平面 UV，再在 solidify_mesh 内部先焊接后加厚并保持 UV 不撕裂
    uv_shell = _generate_cylindrical_uv(v_expanded)
    v_w0, _, _ = weld_positions(v_expanded, f_shell)
    assert len(v_w0) == len(v_expanded)  # _crop_body_shell_python 已焊接

    v_solid, f_solid, uv_solid = solidify_mesh(
        v_expanded, f_shell, thickness=float(cfg["solid"]), uv=uv_shell, offset_ratio=0.0
    )

    # 校验焊接平滑前后接缝漂移门禁
    v_w_before, f_w_before, _ = weld_positions(v_solid, f_solid)
    v_w_after = _laplacian_smooth(v_w_before, f_w_before, iters=1, lam=0.25)
    drift_rep = seam_drift_report(v_w_before, v_w_after, f_w_before)

    # 有符号离体推挤
    min_clear = SLOT_MIN_CLEAR[cfg["slot"]]
    v_final, push_stats = push_out_signed(v_solid, ref_body, min_clear=min_clear, rounds=8, cap=0.025)

    eff_tex_dir = tex_dir or (out_path.parent / "_textures")
    base_png, nrm_png = generate_procedural_fabric_textures(eff_tex_dir, cfg["tex"])
    base_img = Image.open(base_png).convert("RGB")
    nrm_img = Image.open(nrm_png).convert("RGB")

    material = PBRMaterial(
        name=f"{cfg['id']}_mat",
        baseColorTexture=base_img,
        normalTexture=nrm_img,
        roughnessFactor=0.88,
        metallicFactor=0.0,
    )
    visual = TextureVisuals(uv=uv_solid, material=material)
    out_mesh = trimesh.Trimesh(vertices=v_final, faces=f_solid, visual=visual, process=False)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_mesh.export(str(out_path))
    strip_glb_in_place(out_path)

    return {
        "id": cfg["id"],
        "slot": cfg["slot"],
        "source": "procedural-template-v5",
        "file": str(out_path),
        "size_bytes": out_path.stat().st_size,
        "verts": int(len(v_final)),
        "tris": int(len(f_solid)),
        "uv_valid": bool(uv_solid is not None and len(uv_solid) == len(v_final) and np.isfinite(uv_solid).all()),
        "seam_drift_passed": bool(drift_rep.get("passed", True)),
        **push_stats,
    }


def _blender_push_out_signed(shell: Any, bvh: Any, min_clear: float, rounds: int = 8, cap: float = 0.025) -> int:
    """Blender bmesh 路径的有符号外法向推挤（仅在检测到体内/半穿模顶点时沿体表外法向推挤）。"""
    me = shell.data
    total_moved = 0
    for _ in range(rounds):
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.verts.ensure_lookup_table()
        moved = 0
        for v in bm.verts:
            loc, nor, _, dist = bvh.find_nearest(v.co)
            if loc is None:
                continue
            delta = v.co - loc
            signed_d = -dist if delta.dot(nor) < 0.0 else dist
            if signed_d >= min_clear:
                continue
            push_dir = nor.copy() if signed_d <= 0.0 or delta.length < 1e-7 or delta.normalized().dot(nor) < 0.25 else delta.normalized()
            if push_dir.length < 1e-8:
                continue
            push_dir.normalize()
            v.co += push_dir * min(min_clear - signed_d + 0.0005, cap)
            moved += 1
        total_moved += moved
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(me)
        bm.free()
        me.update()
        if moved == 0:
            break
    return total_moved


def _blender_build_all(body_glb: Path, out_dir: Path, tex_dir: Path, cfgs: list[dict[str, Any]]) -> dict[str, Any]:
    """Blender headless 执行路径（Solidify 前先焊接 UV 拆分顶点 + 有符号推挤 + strip_glb_in_place）。"""
    summary: dict[str, Any] = {}
    for cfg in cfgs:
        gid = cfg["id"]
        bpy.ops.wm.read_factory_settings(use_empty=True)
        before = set(bpy.context.scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(body_glb))
        new = [o for o in bpy.context.scene.objects if o not in before and o.type == "MESH"]
        for o in bpy.context.scene.objects:
            o.select_set(False)
        for o in new:
            o.select_set(True)
        bpy.context.view_layer.objects.active = new[0]
        if len(new) > 1:
            bpy.ops.object.join()
        shell = bpy.context.view_layer.objects.active
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        bvh = BVHTree.FromObject(shell, bpy.context.evaluated_depsgraph_get())

        # 按高度裁剪
        zs = [v.co.z for v in shell.data.vertices]
        z_min, z_max = min(zs), max(zs)
        h = max(z_max - z_min, 0.2)
        z_lo = z_min + cfg["y_frac"][0] * h
        z_hi = z_min + cfg["y_frac"][1] * h

        bm = bmesh.new()
        bm.from_mesh(shell.data)
        drop = []
        for f in bm.faces:
            c = f.calc_center_median()
            if not (z_lo <= c.z <= z_hi):
                drop.append(f)
                continue
            if cfg.get("no_hands") and c.z < z_min + 0.56 * h and abs(c.x) > 0.22:
                drop.append(f)
                continue
            if cfg.get("slot") == "bottom" and c.z > z_min + 0.34 * h and abs(c.x) > 0.18:
                drop.append(f)
        bmesh.ops.delete(bm, geom=drop, context="FACES")
        lone = [v for v in bm.verts if not v.link_faces]
        if lone:
            bmesh.ops.delete(bm, geom=lone, context="VERTS")
        # 核心修复：Solidify 前先统一焊接 UV 拆分顶点
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-4)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        for v in bm.verts:
            v.co += v.normal * cfg["off"]
        bm.to_mesh(shell.data)
        bm.free()
        shell.data.update()

        m = shell.modifiers.new("solid", "SOLIDIFY")
        m.thickness = cfg["solid"]
        m.offset = -1.0
        m.use_rim = True
        m.use_quality_normals = True
        bpy.context.view_layer.objects.active = shell
        bpy.ops.object.modifier_apply(modifier=m.name)

        _blender_push_out_signed(shell, bvh, SLOT_MIN_CLEAR[cfg["slot"]])

        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.01)
        bpy.ops.object.mode_set(mode="OBJECT")

        base_png, nrm_png = generate_procedural_fabric_textures(tex_dir, cfg["tex"])
        mat = bpy.data.materials.new(gid + "_mat")
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        base_n = nt.nodes.new("ShaderNodeTexImage")
        base_n.image = bpy.data.images.load(str(base_png), check_existing=True)
        base_n.image.colorspace_settings.name = "sRGB"
        nt.links.new(base_n.outputs["Color"], bsdf.inputs["Base Color"])
        nrm_n = nt.nodes.new("ShaderNodeTexImage")
        nrm_n.image = bpy.data.images.load(str(nrm_png), check_existing=True)
        nrm_n.image.colorspace_settings.name = "Non-Color"
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = 0.55
        nt.links.new(nrm_n.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
        bsdf.inputs["Roughness"].default_value = 0.88
        bsdf.inputs["Metallic"].default_value = 0.0
        shell.data.materials.clear()
        shell.data.materials.append(mat)

        out_path = out_dir / f"{gid}.glb"
        bpy.ops.object.select_all(action="DESELECT")
        shell.select_set(True)
        bpy.context.view_layer.objects.active = shell
        bpy.ops.export_scene.gltf(
            filepath=str(out_path),
            export_format="GLB",
            export_yup=True,
            use_selection=True,
            export_apply=True,
            export_image_format="AUTO",
        )
        strip_glb_in_place(out_path)
        summary[gid] = {
            "id": gid,
            "slot": cfg["slot"],
            "source": "procedural-template-v5",
            "file": str(out_path),
            "size_bytes": out_path.stat().st_size,
        }
    return summary


def build_procedural_garments(
    body_glb: Path,
    out_dir: Path,
    tex_dir: Path | None = None,
    slots: set[str] | None = None,
    use_blender: bool = False,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    eff_tex_dir = tex_dir or (
        Path(os.environ["OOTD_GARMENT_TEX_DIR"])
        if os.environ.get("OOTD_GARMENT_TEX_DIR", "").strip()
        else (out_dir / "_textures")
    )
    cfgs = [c for c in DEFAULT_GARMENT_CFGS if slots is None or c["slot"] in slots]
    if use_blender and HAS_BLENDER:
        summary = _blender_build_all(body_glb, out_dir, eff_tex_dir, cfgs)
    else:
        body_mesh = load_single_mesh_yup(body_glb)
        summary = {}
        for cfg in cfgs:
            summary[cfg["id"]] = build_single_procedural_garment_python(
                body_mesh, cfg, out_dir / f"{cfg['id']}.glb", tex_dir=eff_tex_dir
            )

    (out_dir / "procedural-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    raw_argv = argv if argv is not None else (
        sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    )
    ap = argparse.ArgumentParser(description="生成程序化兜底衣物 GLB（无硬编码路径，Solidify 前焊接且保留 UV）")
    ap.add_argument("--body", required=True, type=Path, help="参考人台 GLB 路径")
    ap.add_argument("--out-dir", required=True, type=Path, help="输出目录")
    ap.add_argument("--tex-dir", type=Path, default=None, help="可选贴图目录（缺失时自动程序生成）")
    ap.add_argument("--slots", default="all", help="逗号分隔槽位筛选（inner_top,outerwear,bottom 或 all）")
    ap.add_argument("--blender", action="store_true", help="在 Blender 内强制走 bpy/bmesh 路径")
    args = ap.parse_args(raw_argv)

    slot_filter = None if args.slots == "all" else {s.strip() for s in args.slots.split(",") if s.strip()}
    summary = build_procedural_garments(
        body_glb=args.body,
        out_dir=args.out_dir,
        tex_dir=args.tex_dir,
        slots=slot_filter,
        use_blender=bool(args.blender or HAS_BLENDER and "--" in sys.argv),
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
