# -*- coding: utf-8 -*-
"""PR #66 衣物重建、程序化构建与人体贴合核心算法库（P0-1 修复版）。

统一约定：
  - 所有几何运算均在规范 glTF/Trimesh **Y-up (+Z 前, +X 侧)** 度量坐标系下进行；
  - Blender Z-up 环境可通过 ``zup_to_yup`` / ``yup_to_zup`` 转换后复用本模块；
  - 完全无个人本机绝对路径依赖，全部通过参数/环境变量/自动生成贴图运行；
  - 同时支持纯 Python/Trimesh 环境（CI 与无 Blender 机器）与 Blender Headless 集成。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Any

import numpy as np
from PIL import Image
import trimesh

RECON_DIR = Path(__file__).resolve().parent
REPO_ROOT = RECON_DIR.parent
SERVER_TOOLS_DIR = REPO_ROOT / "server" / "tools"
for _p in (str(RECON_DIR), str(SERVER_TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mesh_weld import weld_positions  # noqa: E402

try:
    from export_glb_guard import find_extensions, read_glb, strip_file  # noqa: E402
except ImportError:  # pragma: no cover
    strip_file = None  # type: ignore[assignment]
    read_glb = None  # type: ignore[assignment]
    find_extensions = None  # type: ignore[assignment]


SLOT_GAP_BANDS: dict[str, tuple[float, float]] = {
    "inner_top": (0.008, 0.022),
    "bottom": (0.010, 0.028),
    "outerwear": (0.022, 0.055),
}

SLOT_MIN_CLEAR: dict[str, float] = {
    "inner_top": 0.006,
    "bottom": 0.007,
    "outerwear": 0.014,
}


def zup_to_yup(verts: np.ndarray) -> np.ndarray:
    """Blender Z-up -> glTF Y-up: (x, y, z) -> (x, z, -y)."""
    v = np.asarray(verts, dtype=np.float64)
    return np.column_stack([v[:, 0], v[:, 2], -v[:, 1]])


def yup_to_zup(verts: np.ndarray) -> np.ndarray:
    """glTF Y-up -> Blender Z-up: (x, y, z) -> (x, -z, y)."""
    v = np.asarray(verts, dtype=np.float64)
    return np.column_stack([v[:, 0], -v[:, 2], v[:, 1]])


def strip_glb_in_place(glb_path: Path) -> None:
    """用 export_glb_guard 原地剥离 Filament 禁用扩展（KHR_materials_specular/sheen）。"""
    if strip_file is None:
        return
    tmp_clean = glb_path.with_suffix(".clean.tmp.glb")
    strip_file(str(glb_path), str(tmp_clean))
    tmp_clean.replace(glb_path)


def compute_vertex_normals(verts: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """计算面积加权平滑顶点法向。"""
    v = np.asarray(verts, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64)
    p0, p1, p2 = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    fn = np.cross(p1 - p0, p2 - p0)
    vn = np.zeros_like(v, dtype=np.float64)
    np.add.at(vn, f[:, 0], fn)
    np.add.at(vn, f[:, 1], fn)
    np.add.at(vn, f[:, 2], fn)
    lens = np.linalg.norm(vn, axis=1, keepdims=True)
    return np.where(lens > 1e-12, vn / np.maximum(lens, 1e-12), np.array([0.0, 0.0, 1.0]))


def ensure_outward_mesh(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """确保人体参考网格的三角面法向整体朝向体外（避免法向反转误判内外）。"""
    v = np.asarray(mesh.vertices, dtype=np.float64)
    f = np.asarray(mesh.faces, dtype=np.int64)
    if len(v) == 0 or len(f) == 0:
        return mesh
    tri_centers = v[f].mean(axis=1)
    fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    center = np.array([0.0, float(0.5 * (v[:, 1].min() + v[:, 1].max())), float(v[:, 2].mean())])
    radial = tri_centers - center[None, :]
    radial[:, 1] *= 0.25
    score = float(np.sum(np.einsum("ij,ij->i", radial, fn)))
    if score < 0.0:
        fixed = mesh.copy()
        fixed.faces = f[:, [0, 2, 1]]
        fixed.fix_normals()
        return fixed
    return mesh


def load_single_mesh_yup(path: Path) -> trimesh.Trimesh:
    """加载 GLB/OBJ/PLY 并合并为单个 Y-up Trimesh，保留视觉属性。"""
    loaded = trimesh.load(str(path), process=False)
    if isinstance(loaded, trimesh.Scene):
        geoms = []
        for g in loaded.geometry.values():
            if isinstance(g, trimesh.Trimesh) and len(g.faces) > 0:
                geoms.append(g)
        if not geoms:
            raise ValueError(f"{path} 中不包含有效三角网格")
        mesh = geoms[0] if len(geoms) == 1 else trimesh.util.concatenate(geoms)
    elif isinstance(loaded, trimesh.Trimesh):
        mesh = loaded
    else:
        raise ValueError(f"{path} 不是有效三维网格")
    return mesh


def solidify_mesh(
    verts: np.ndarray,
    faces: np.ndarray,
    thickness: float,
    uv: np.ndarray | None = None,
    weld_quant: float = 1e5,
    offset_ratio: float = 0.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
    """在 Solidify 前先焊接 UV 拆分顶点并保持 UV/材质连续性。

    算法：
      1. 按 3D 位置量化焊接 ``(V, F)`` 为唯一几何拓扑 ``(V_w, F_w, inv)``；
      2. 在焊接拓扑上计算一致平滑外法向，避免 UV 拆缝两侧法向劈叉导致撕裂；
      3. 在焊接拓扑上找出真实外边界边（仅被 1 个面引用；UV 内部拆缝共享 2 个面，不会被封成内壁）；
      4. 生成外表面（法向朝外）与内表面（沿 ``-normal * thickness``，面绕序反转）以及外边界封口壁；
      5. 若传入 ``uv``，按原顶点索引继承内外表面及封口面 UV 坐标，零破坏 UV 与接缝。
    """
    v = np.asarray(verts, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64)
    if thickness <= 0.0:
        return v.copy(), f.copy(), (uv.copy() if uv is not None else None)

    v_w, f_w, inv = weld_positions(v, f, quant=weld_quant)
    n_w = compute_vertex_normals(v_w, f_w)
    v_nrm = n_w[inv]

    outer_off = float(offset_ratio) * float(thickness)
    inner_off = outer_off - float(thickness)
    v_outer = v + v_nrm * outer_off
    v_inner = v + v_nrm * inner_off

    n_verts = len(v)
    verts_out = np.vstack([v_outer, v_inner])
    uv_out = np.vstack([uv, uv]) if uv is not None else None

    f_outer = f.copy()
    f_inner = f[:, [0, 2, 1]] + n_verts

    # 在焊接拓扑上定位真实外边界有向边，但用原始索引建立封口三角面以保留 UV 对应关系
    edge_records: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for tri_orig, tri_w in zip(f, f_w):
        for (oa, ob), (wa, wb) in (
            ((int(tri_orig[0]), int(tri_orig[1])), (int(tri_w[0]), int(tri_w[1]))),
            ((int(tri_orig[1]), int(tri_orig[2])), (int(tri_w[1]), int(tri_w[2]))),
            ((int(tri_orig[2]), int(tri_orig[0])), (int(tri_w[2]), int(tri_w[0]))),
        ):
            if wa == wb:
                continue
            key = (wa, wb) if wa < wb else (wb, wa)
            edge_records.setdefault(key, []).append((oa, ob))

    rim_faces: list[list[int]] = []
    for directed_list in edge_records.values():
        if len(directed_list) != 1:
            continue  # 内部共享边（含 UV 接缝两侧）跳过，杜绝内部壁
        oa, ob = directed_list[0]
        ia, ib = oa + n_verts, ob + n_verts
        rim_faces.append([oa, ib, ob])
        rim_faces.append([oa, ia, ib])

    if rim_faces:
        faces_out = np.vstack([f_outer, f_inner, np.asarray(rim_faces, dtype=np.int64)])
    else:
        faces_out = np.vstack([f_outer, f_inner])

    return verts_out, faces_out, uv_out


def compute_signed_body_distance(
    points: np.ndarray,
    body_mesh: trimesh.Trimesh,
    prox: trimesh.proximity.ProximityQuery | None = None,
    chunk_size: int = 2048,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """计算点集到人体表面的有符号距离（体内为负、体外为正）与体表外法向。"""
    pts = np.asarray(points, dtype=np.float64)
    n = len(pts)
    if n == 0:
        return np.zeros(0), np.zeros((0, 3)), np.zeros((0, 3))

    ref = ensure_outward_mesh(body_mesh)
    if prox is None:
        prox = trimesh.proximity.ProximityQuery(ref)

    v_ref = np.asarray(ref.vertices, dtype=np.float64)
    f_ref = np.asarray(ref.faces, dtype=np.int64)
    v_nrms = compute_vertex_normals(v_ref, f_ref)
    f_nrms = np.asarray(ref.face_normals, dtype=np.float64)

    closest = np.zeros((n, 3), dtype=np.float64)
    unsigned_d = np.zeros(n, dtype=np.float64)
    tri_ids = np.zeros(n, dtype=np.int64)

    for start in range(0, n, chunk_size):
        end = min(n, start + chunk_size)
        c, d, tid = prox.on_surface(pts[start:end])
        closest[start:end] = c
        unsigned_d[start:end] = d
        tri_ids[start:end] = tid

    # 使用最近三角面的平滑顶点外法向（对凹槽/锐边更稳健）
    tri_verts = f_ref[tri_ids]
    outward_nrm = v_nrms[tri_verts].mean(axis=1)
    norm_len = np.linalg.norm(outward_nrm, axis=1, keepdims=True)
    fallback_fn = f_nrms[tri_ids]
    outward_nrm = np.where(norm_len > 1e-8, outward_nrm / np.maximum(norm_len, 1e-8), fallback_fn)
    outward_nrm /= np.maximum(np.linalg.norm(outward_nrm, axis=1, keepdims=True), 1e-8)

    delta = pts - closest
    dot_out = np.einsum("ij,ij->i", delta, outward_nrm)
    signed_dist = np.where(dot_out < 0.0, -unsigned_d, unsigned_d)
    return signed_dist, closest, outward_nrm


def push_out_signed(
    verts: np.ndarray,
    body_mesh: trimesh.Trimesh,
    min_clear: float,
    rounds: int = 8,
    cap: float = 0.025,
) -> tuple[np.ndarray, dict[str, Any]]:
    """使用有符号体表距离与外法向执行离体推挤（彻底修复深穿模反而向内推的缺陷）。"""
    v = np.asarray(verts, dtype=np.float64).copy()
    ref = ensure_outward_mesh(body_mesh)
    prox = trimesh.proximity.ProximityQuery(ref)

    total_moved_verts = 0
    for _ in range(max(1, rounds)):
        sdist, closest, outward_nrm = compute_signed_body_distance(v, ref, prox=prox)
        need = sdist < float(min_clear)
        cnt = int(need.sum())
        if cnt == 0:
            break
        total_moved_verts += cnt

        delta = v[need] - closest[need]
        delta_len = np.linalg.norm(delta, axis=1, keepdims=True)
        delta_unit = np.where(delta_len > 1e-7, delta / np.maximum(delta_len, 1e-7), outward_nrm[need])

        # 核心修复：体内点（signed_dist <= 0）或几何反方向点，必须严格沿体表外法向往外推
        align = np.einsum("ij,ij->i", delta_unit, outward_nrm[need])
        use_nrm = (sdist[need] <= 0.0) | (align < 0.25)
        push_dir = np.where(use_nrm[:, None], outward_nrm[need], delta_unit)
        push_dir /= np.maximum(np.linalg.norm(push_dir, axis=1, keepdims=True), 1e-8)

        step = np.minimum(float(min_clear) - sdist[need] + 0.0005, float(cap))
        v[need] += push_dir * step[:, None]

    final_sdist, _, _ = compute_signed_body_distance(v, ref, prox=prox)
    clipping_rate = float((final_sdist < 0.0).mean() * 100.0) if len(final_sdist) else 0.0
    stats = {
        "pushed_steps_verts": total_moved_verts,
        "clipping_rate_pct": round(clipping_rate, 3),
        "min_signed_mm": round(float(final_sdist.min() * 1000.0), 2) if len(final_sdist) else 0.0,
        "median_signed_mm": round(float(np.median(final_sdist) * 1000.0), 2) if len(final_sdist) else 0.0,
    }
    return v, stats


@dataclass
class BodyAnatomicalFrame:
    """自适应人体解剖区域与多分支中心轴表（规范 Y-up）。"""

    y_min: float
    y_max: float
    height: float
    cx: float
    cz: float
    y_crotch: float
    y_armpit: float
    y_shoulder: float
    y_waist: float
    y_hip: float
    torso_half_width: float
    leg_left_x: float
    leg_right_x: float
    # 分层轨迹 (y_grid, x_vals, z_vals)
    torso_track: tuple[np.ndarray, np.ndarray, np.ndarray]
    leg_left_track: tuple[np.ndarray, np.ndarray, np.ndarray]
    leg_right_track: tuple[np.ndarray, np.ndarray, np.ndarray]
    arm_left_track: tuple[np.ndarray, np.ndarray, np.ndarray]
    arm_right_track: tuple[np.ndarray, np.ndarray, np.ndarray]

    def eval_track(self, track: tuple[np.ndarray, np.ndarray, np.ndarray], y: float) -> np.ndarray:
        yg, xg, zg = track
        return np.array(
            [float(np.interp(y, yg, xg)), float(y), float(np.interp(y, yg, zg))],
            dtype=np.float64,
        )


def _split_x_clusters(xs: np.ndarray, gap_thr: float = 0.018) -> list[np.ndarray]:
    if len(xs) == 0:
        return []
    order = np.argsort(xs)
    s = xs[order]
    splits = np.where(np.diff(s) > gap_thr)[0] + 1
    return [c for c in np.split(order, splits) if len(c) >= 4]


def analyze_body_anatomy(body_mesh: trimesh.Trimesh) -> BodyAnatomicalFrame:
    """从任意身高/体型 Y-up 人体网格自动提取分叉高度（裆部/腋下）与肢体中心线。"""
    v = np.asarray(body_mesh.vertices, dtype=np.float64)
    y_min, y_max = float(v[:, 1].min()), float(v[:, 1].max())
    h = max(y_max - y_min, 0.2)
    cz = float(0.5 * (v[:, 2].min() + v[:, 2].max()))
    mid_band = v[(v[:, 1] >= y_min + 0.55 * h) & (v[:, 1] <= y_min + 0.72 * h)]
    cx = float(np.median(mid_band[:, 0])) if len(mid_band) else float(0.5 * (v[:, 0].min() + v[:, 0].max()))

    # 1) 扫描裆部分叉高度（0.52*H -> 0.34*H）
    y_crotch = y_min + 0.45 * h
    for frac in np.linspace(0.52, 0.34, 37):
        yy = y_min + frac * h
        slab = v[np.abs(v[:, 1] - yy) < 0.012 * h]
        if len(slab) < 16:
            continue
        clusters = _split_x_clusters(slab[:, 0] - cx, gap_thr=0.015)
        l_pts = [c for c in clusters if np.mean(slab[c, 0] - cx) > 0.025]
        r_pts = [c for c in clusters if np.mean(slab[c, 0] - cx) < -0.025]
        if l_pts and r_pts:
            y_crotch = float(yy)
            break

    # 2) 扫描腋下分叉高度（0.82*H -> 0.62*H，从肩下往下找手臂与躯干分裂为 >=3 簇）
    y_armpit = y_min + 0.74 * h
    torso_hw_samples: list[float] = []
    for frac in np.linspace(0.80, 0.62, 37):
        yy = y_min + frac * h
        slab = v[np.abs(v[:, 1] - yy) < 0.012 * h]
        if len(slab) < 20:
            continue
        clusters = _split_x_clusters(slab[:, 0] - cx, gap_thr=0.018)
        central = [c for c in clusters if abs(float(np.mean(slab[c, 0] - cx))) < 0.08]
        if len(clusters) >= 3 and central:
            c_idx = central[0]
            torso_hw_samples.append(0.5 * float(slab[c_idx, 0].max() - slab[c_idx, 0].min()))
            y_armpit = float(yy)
            break

    torso_hw = torso_hw_samples[0] if torso_hw_samples else 0.145 * (h / 1.68)

    # 3) 按高度建立各肢体中心轨迹
    leg_ys = np.linspace(y_min + 0.02 * h, y_crotch, 16)
    leg_l_x, leg_l_z, leg_r_x, leg_r_z = [], [], [], []
    last_lx, last_lz = cx + 0.085, cz
    last_rx, last_rz = cx - 0.085, cz
    for yy in leg_ys:
        slab = v[np.abs(v[:, 1] - yy) < 0.015 * h]
        lp = slab[(slab[:, 0] - cx) > 0.01]
        rp = slab[(slab[:, 0] - cx) < -0.01]
        if len(lp) >= 4:
            last_lx, last_lz = float(np.median(lp[:, 0])), float(np.median(lp[:, 2]))
        if len(rp) >= 4:
            last_rx, last_rz = float(np.median(rp[:, 0])), float(np.median(rp[:, 2]))
        leg_l_x.append(last_lx)
        leg_l_z.append(last_lz)
        leg_r_x.append(last_rx)
        leg_r_z.append(last_rz)

    upper_ys = np.linspace(y_crotch, y_min + 0.88 * h, 20)
    tor_x, tor_z = [], []
    arm_l_x, arm_l_z, arm_r_x, arm_r_z = [], [], [], []
    last_tx, last_tz = cx, cz
    last_alx, last_alz = cx + torso_hw + 0.08, cz
    last_arx, last_arz = cx - torso_hw - 0.08, cz
    for yy in upper_ys:
        slab = v[np.abs(v[:, 1] - yy) < 0.015 * h]
        if len(slab) >= 8:
            # 躯干核心点（靠近中线）
            core = slab[np.abs(slab[:, 0] - cx) <= max(torso_hw * 1.15, 0.16)]
            if len(core) >= 4:
                last_tx, last_tz = float(np.median(core[:, 0])), float(np.median(core[:, 2]))
            # 左右手臂点（高于腕部且显著外展于躯干半宽）
            arm_thr = torso_hw + 0.025
            la = slab[(slab[:, 0] - cx) > arm_thr]
            ra = slab[(slab[:, 0] - cx) < -arm_thr]
            if len(la) >= 4:
                last_alx, last_alz = float(np.median(la[:, 0])), float(np.median(la[:, 2]))
            if len(ra) >= 4:
                last_arx, last_arz = float(np.median(ra[:, 0])), float(np.median(ra[:, 2]))
        tor_x.append(last_tx)
        tor_z.append(last_tz)
        arm_l_x.append(last_alx)
        arm_l_z.append(last_alz)
        arm_r_x.append(last_arx)
        arm_r_z.append(last_arz)

    return BodyAnatomicalFrame(
        y_min=y_min,
        y_max=y_max,
        height=h,
        cx=cx,
        cz=cz,
        y_crotch=y_crotch,
        y_armpit=y_armpit,
        y_shoulder=y_min + 0.84 * h,
        y_waist=y_min + 0.61 * h,
        y_hip=y_min + 0.515 * h,
        torso_half_width=torso_hw,
        leg_left_x=float(np.mean(leg_l_x)),
        leg_right_x=float(np.mean(leg_r_x)),
        torso_track=(upper_ys, np.array(tor_x), np.array(tor_z)),
        leg_left_track=(leg_ys, np.array(leg_l_x), np.array(leg_l_z)),
        leg_right_track=(leg_ys, np.array(leg_r_x), np.array(leg_r_z)),
        arm_left_track=(upper_ys, np.array(arm_l_x), np.array(arm_l_z)),
        arm_right_track=(upper_ys, np.array(arm_r_x), np.array(arm_r_z)),
    )


def place_garment_on_body(
    verts: np.ndarray,
    anatomy: BodyAnatomicalFrame,
    slot: str,
) -> np.ndarray:
    """按衣物槽位（inner_top / outerwear / bottom）精准定位到人体目标区域（规范 Y-up）。"""
    if slot not in SLOT_GAP_BANDS:
        raise ValueError(f"不支持的服装槽位：{slot}")
    v = np.asarray(verts, dtype=np.float64).copy()
    lo, hi = v.min(axis=0), v.max(axis=0)
    gx_mid = 0.5 * (lo[0] + hi[0])
    gz_mid = 0.5 * (lo[2] + hi[2])

    if slot == "bottom":
        # 裤装顶边对齐腰线（~0.61*H），禁止错放到肩部
        target_top_y = anatomy.y_waist + 0.02 * anatomy.height
        dy = target_top_y - hi[1]
        # 确保裤脚不低于脚底下方过多
        min_bottom_y = anatomy.y_min + 0.025 * anatomy.height
        if lo[1] + dy < min_bottom_y - 0.04:
            dy = min_bottom_y - lo[1]
    elif slot == "outerwear":
        target_top_y = anatomy.y_shoulder + 0.015 * anatomy.height
        dy = target_top_y - hi[1]
    else:  # inner_top
        target_top_y = anatomy.y_shoulder + 0.005 * anatomy.height
        dy = target_top_y - hi[1]

    v[:, 0] += anatomy.cx - gx_mid
    v[:, 1] += dy
    v[:, 2] += anatomy.cz - gz_mid
    return v


def _first_outward_hit_distance(
    ray_intersector: Any,
    face_normals: np.ndarray,
    axis_pt: np.ndarray,
    direction: np.ndarray,
    max_branch_radius: float,
) -> float | None:
    """沿着从所属肢体轴心向外发出的射线，找**近侧有效穿出面**（过滤远侧手臂/对侧腿命中）。"""
    locations, _, tri_ids = ray_intersector.intersects_location(
        ray_origins=axis_pt[None, :],
        ray_directions=direction[None, :],
    )
    if len(locations) == 0:
        return None
    dists = np.linalg.norm(locations - axis_pt[None, :], axis=1)
    dots = np.einsum("ij,j->i", face_normals[tri_ids], direction)

    # 有效近侧体表出口：法向与射线同向（穿出体外）、距离 > 1cm、且不超过该局部肢体的合理外缘半径
    valid = (dists > 0.01) & (dists <= max_branch_radius) & (dots > 0.05)
    if np.any(valid):
        # 关键修复：取最近的穿出面，而非 max(best)，防止穿过空隙命中对侧手臂/对侧腿
        return float(np.min(dists[valid]))

    # 次级兜底：若网格法向轻微切向，仍取距离合理的最近命中
    near = (dists > 0.01) & (dists <= max_branch_radius)
    if np.any(near):
        return float(np.min(dists[near]))
    return None


def conform_garment_to_body(
    verts: np.ndarray,
    faces: np.ndarray,
    body_mesh: trimesh.Trimesh,
    slot: str,
    min_gap: float | None = None,
    max_gap: float | None = None,
) -> tuple[np.ndarray, dict[str, Any]]:
    """按解剖分区（躯干/左右臂/左右腿/腋下/裆部/肩部）执行有界间隙贴合。

    修复内容：
      1. 彻底修复 ``target = min(max(best + MIN_GAP, MIN_GAP), best + MAX_GAP)`` 恒等失效 Bug；
         落在 ``[r_body + min_gap, r_body + max_gap]`` 区间内的顶点保持原位不被压扁；
      2. 区分近侧命中与远侧命中（取该肢体轴心射线最近有效穿出面），避免把顶点瞬移到对侧；
      3. 左右腿（``y < y_crotch``）和左右袖（``y < y_armpit`` 外展区）使用各自独立中心轴；
         腋下、裆部、肩顶过渡带使用有符号体表距离约束，消除非单一横截面拉扯。
    """
    if slot not in SLOT_GAP_BANDS:
        raise ValueError(f"不支持的服装槽位：{slot}")
    band_min, band_max = SLOT_GAP_BANDS[slot]
    eff_min = float(band_min if min_gap is None else min_gap)
    eff_max = float(band_max if max_gap is None else max_gap)
    if eff_max < eff_min:
        eff_max = eff_min + 0.005

    ref = ensure_outward_mesh(body_mesh)
    anatomy = analyze_body_anatomy(ref)
    ray = trimesh.ray.ray_triangle.RayMeshIntersector(ref)
    face_normals = np.asarray(ref.face_normals, dtype=np.float64)
    prox = trimesh.proximity.ProximityQuery(ref)

    v_in = np.asarray(verts, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64)
    _, _, inv = weld_positions(v_in, f)
    v = v_in.copy()

    # 为避免 UV 接缝处被撕裂，按焊接后的代表点计算目标位，再同步回所有 UV 拆分顶点
    unique_count = int(inv.max()) + 1 if len(inv) else 0
    rep_indices = np.zeros(unique_count, dtype=np.int64)
    rep_indices[inv] = np.arange(len(v), dtype=np.int64)

    moved_out = 0
    moved_in = 0
    kept_in_band = 0
    skipped = 0
    sdf_zone_indices: list[int] = []

    y_crotch = anatomy.y_crotch
    y_armpit = anatomy.y_armpit
    y_sh_band = anatomy.y_shoulder - 0.03 * anatomy.height

    for uid in range(unique_count):
        vi = int(rep_indices[uid])
        p = v[vi]
        yy = float(p[1])

        # 判断是否处于非单一连续横截面的过渡区域（裆部、腋下过渡带、肩顶斜坡）
        in_crotch_band = (slot == "bottom") and (y_crotch - 0.025 <= yy <= y_crotch + 0.030)
        in_armpit_band = (slot in ("inner_top", "outerwear")) and (y_armpit - 0.025 <= yy <= y_armpit + 0.025)
        in_shoulder_cap = (slot in ("inner_top", "outerwear")) and (yy >= y_sh_band)

        if in_crotch_band or in_armpit_band or in_shoulder_cap:
            sdf_zone_indices.append(uid)
            continue

        if slot == "bottom" and yy < y_crotch:
            # 双腿分叉后：按就近腿轴选择左腿或右腿中心线，并限制最大搜索半径防止穿透到另一条腿
            axis_l = anatomy.eval_track(anatomy.leg_left_track, yy)
            axis_r = anatomy.eval_track(anatomy.leg_right_track, yy)
            dist_l = np.hypot(p[0] - axis_l[0], p[2] - axis_l[2])
            dist_r = np.hypot(p[0] - axis_r[0], p[2] - axis_r[2])
            axis_pt = axis_l if dist_l <= dist_r else axis_r
            half_leg_sep = max(abs(axis_l[0] - axis_r[0]) * 0.55, 0.09)
            max_r = min(0.16 * (anatomy.height / 1.68), half_leg_sep + 0.04)
        elif slot in ("inner_top", "outerwear") and yy < y_armpit:
            # 腋下下方：区分躯干与左/右袖管
            tor_ax = anatomy.eval_track(anatomy.torso_track, yy)
            arm_l_ax = anatomy.eval_track(anatomy.arm_left_track, yy)
            arm_r_ax = anatomy.eval_track(anatomy.arm_right_track, yy)
            d_tor = max(0.0, np.hypot(p[0] - tor_ax[0], p[2] - tor_ax[2]) - anatomy.torso_half_width)
            d_al = np.hypot(p[0] - arm_l_ax[0], p[2] - arm_l_ax[2])
            d_ar = np.hypot(p[0] - arm_r_ax[0], p[2] - arm_r_ax[2])
            if d_al < d_tor and (p[0] - tor_ax[0]) > anatomy.torso_half_width * 0.85:
                axis_pt = arm_l_ax
                max_r = 0.13 * (anatomy.height / 1.68)
            elif d_ar < d_tor and (p[0] - tor_ax[0]) < -anatomy.torso_half_width * 0.85:
                axis_pt = arm_r_ax
                max_r = 0.13 * (anatomy.height / 1.68)
            else:
                axis_pt = tor_ax
                max_r = anatomy.torso_half_width + 0.11 * (anatomy.height / 1.68)
        elif slot == "bottom":
            axis_pt = np.array([anatomy.cx, yy, anatomy.cz], dtype=np.float64)
            max_r = 0.28 * (anatomy.height / 1.68)
        else:
            axis_pt = anatomy.eval_track(anatomy.torso_track, np.clip(yy, anatomy.y_crotch, anatomy.y_max))
            max_r = anatomy.torso_half_width + 0.12 * (anatomy.height / 1.68)

        radial_vec = np.array([p[0] - axis_pt[0], 0.0, p[2] - axis_pt[2]], dtype=np.float64)
        r_cur = float(np.linalg.norm(radial_vec))
        if r_cur < 1e-4:
            skipped += 1
            continue
        direction = radial_vec / r_cur

        r_body = _first_outward_hit_distance(ray, face_normals, axis_pt, direction, max_branch_radius=max_r)
        if r_body is None:
            sdf_zone_indices.append(uid)
            continue

        r_lo = r_body + eff_min
        r_hi = r_body + eff_max
        if r_cur < r_lo:
            target_r = r_lo
            moved_out += 1
        elif r_cur > r_hi:
            target_r = r_hi
            moved_in += 1
        else:
            target_r = r_cur
            kept_in_band += 1

        if abs(target_r - r_cur) > 1e-6:
            new_pos = axis_pt + direction * target_r
            v[inv == uid] = new_pos

    # 过渡带与未命中点统一采用有符号表面场约束到 [eff_min, eff_max]
    if sdf_zone_indices:
        rep_pts = np.array([v[int(rep_indices[uid])] for uid in sdf_zone_indices], dtype=np.float64)
        sdist, closest, outward_nrm = compute_signed_body_distance(rep_pts, ref, prox=prox)
        for idx_in_list, uid in enumerate(sdf_zone_indices):
            sd = float(sdist[idx_in_list])
            if sd < eff_min:
                target_pt = closest[idx_in_list] + outward_nrm[idx_in_list] * eff_min
                v[inv == uid] = target_pt
                moved_out += 1
            elif sd > eff_max:
                target_pt = closest[idx_in_list] + outward_nrm[idx_in_list] * eff_max
                v[inv == uid] = target_pt
                moved_in += 1
            else:
                kept_in_band += 1

    # 最后一次全量有符号清障兜底（防止肢体斜交角落残留穿模）
    v, push_stats = push_out_signed(v, ref, min_clear=eff_min * 0.9, rounds=6, cap=0.025)
    # 再次按焊接索引同步，确保 UV 接缝 0 偏移
    v_rep = np.zeros((unique_count, 3), dtype=np.float64)
    v_rep[inv] = v
    v_final = v_rep[inv]

    final_sdist, _, _ = compute_signed_body_distance(v_final, ref, prox=prox)
    stats = {
        "slot": slot,
        "min_gap_mm": round(eff_min * 1000.0, 2),
        "max_gap_mm": round(eff_max * 1000.0, 2),
        "moved_out": int(moved_out),
        "moved_in": int(moved_in),
        "kept_in_band": int(kept_in_band),
        "skipped": int(skipped),
        "verts": int(len(v_final)),
        "tris": int(len(f)),
        "clipping_rate_pct": round(float((final_sdist < 0.0).mean() * 100.0), 3) if len(final_sdist) else 0.0,
        "min_signed_mm": round(float(final_sdist.min() * 1000.0), 2) if len(final_sdist) else 0.0,
        "median_signed_mm": round(float(np.median(final_sdist) * 1000.0), 2) if len(final_sdist) else 0.0,
        "max_signed_mm": round(float(final_sdist.max() * 1000.0), 2) if len(final_sdist) else 0.0,
        "push_fallback_steps": push_stats["pushed_steps_verts"],
    }
    return v_final, stats


def generate_procedural_fabric_textures(tex_dir: Path, style: str) -> tuple[Path, Path]:
    """当未提供外部贴图或缺失时，生成可复现斜纹/针织/帆布 albedo 与 normal PNG。"""
    tex_dir.mkdir(parents=True, exist_ok=True)
    base_path = tex_dir / f"{style}_base.png"
    nrm_path = tex_dir / f"{style}_normal.png"
    if base_path.is_file() and nrm_path.is_file():
        return base_path, nrm_path

    palettes: dict[str, tuple[int, int, int]] = {
        "white_cotton": (228, 226, 222),
        "grey_knit": (108, 114, 122),
        "khaki_canvas": (186, 166, 134),
        "charcoal_twill": (56, 60, 68),
    }
    rgb0 = np.array(palettes.get(style, (140, 144, 152)), dtype=np.float32)

    size = 256
    yy, xx = np.mgrid[0:size, 0:size]
    if "knit" in style:
        pattern = 0.5 * np.sin(xx * 0.45) + 0.5 * np.cos(yy * 0.65)
    elif "canvas" in style:
        pattern = 0.5 * np.sin(xx * 0.55) * np.sin(yy * 0.55)
    else:
        pattern = np.sin((xx + yy) * 0.50)

    shade = (1.0 + 0.04 * pattern)[:, :, None]
    albedo = np.clip(rgb0[None, None, :] * shade, 0, 255).astype(np.uint8)
    Image.fromarray(albedo, mode="RGB").save(base_path)

    gx = np.gradient(pattern.astype(np.float32), axis=1) * 0.25
    gy = np.gradient(pattern.astype(np.float32), axis=0) * 0.25
    gz = np.ones_like(gx)
    nvec = np.stack([-gx, -gy, gz], axis=2)
    nvec /= np.maximum(np.linalg.norm(nvec, axis=2, keepdims=True), 1e-6)
    nrm_img = np.clip((nvec * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    Image.fromarray(nrm_img, mode="RGB").save(nrm_path)
    return base_path, nrm_path
