"""Rebuild tear-free, welded, stand-collared v3 outerwear + polish collar/cuff of top-002 + slim package."""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import time
import zipfile
from argparse import ArgumentParser
from pathlib import Path

import cv2
import numpy as np
import open3d as o3d
import scipy.sparse as sp
import trimesh
import xatlas
from PIL import Image, ImageDraw
from scipy.ndimage import binary_dilation, binary_erosion, binary_fill_holes, distance_transform_edt, gaussian_filter
from scipy.spatial import cKDTree
from skimage.measure import marching_cubes

REPO_ROOT = Path(__file__).resolve().parent.parent
RECON_DIR = REPO_ROOT / "reconstruction"
SERVER_TOOLS_DIR = REPO_ROOT / "server" / "tools"
for _p in (str(RECON_DIR), str(SERVER_TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from build_fullbody_layered_avatar import render_ortho_smooth  # noqa: E402
from export_glb_guard import find_extensions, read_glb, strip_file  # noqa: E402
from import_fullbody_glb import (  # noqa: E402
    _clip_mesh_halfspace,
    _compute_tangent_frame,
    _dilate_uv_gutters,
    _export_clean_glb,
    _row_norm_lap,
    _signed_clearance_mm,
    recompress_glb_albedo_to_jpeg,
)


def _weld_trimesh(verts: np.ndarray, faces: np.ndarray, tol: float = 0.0005) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Weld duplicated UV-seam vertices strictly into a single manifold 3D mesh."""
    o3m = o3d.geometry.TriangleMesh(
        o3d.utility.Vector3dVector(np.asarray(verts, dtype=np.float64)),
        o3d.utility.Vector3iVector(np.asarray(faces, dtype=np.int32)),
    )
    o3m.merge_close_vertices(float(tol))
    o3m.remove_degenerate_triangles()
    o3m.remove_duplicated_triangles()
    o3m.remove_unreferenced_vertices()
    o3m.compute_vertex_normals()
    return (
        np.asarray(o3m.vertices, dtype=np.float64),
        np.asarray(o3m.triangles, dtype=np.int32),
        np.asarray(o3m.vertex_normals, dtype=np.float64),
    )


def _nudge_top002_collar_and_cuffs(src_glb: Path, dst_glb: Path) -> None:
    """Extend A's watertight top-002 collar crest (+Y) & sleeve cuffs (-Y / radial out) so dark base never peeks out."""
    sc = trimesh.load(str(src_glb))
    m = list(sc.geometry.values())[0] if isinstance(sc, trimesh.Scene) else sc
    V = np.asarray(m.vertices, dtype=np.float64).copy()
    F = np.asarray(m.faces, dtype=np.int32)

    y, x, z = V[:, 1], V[:, 0], V[:, 2]
    # Cover person-001 high dark-navy collar (y=1.401) & overhanging short-sleeve edges (y=1.085)
    w_collar = np.clip((y - 1.335) / 0.045, 0.0, 1.0) * np.clip((0.145 - np.abs(x)) / 0.035, 0.0, 1.0)
    torso_rad = np.column_stack([x, np.zeros_like(y), z - 0.01])
    torso_rad /= np.maximum(np.linalg.norm(torso_rad, axis=1, keepdims=True), 1e-8)

    w_cuff = np.where(np.abs(x) > 0.190, np.clip((1.190 - y) / 0.050, 0.0, 1.0), 0.0)
    arm_sign = np.where(x >= 0.0, 1.0, -1.0)
    arm_ctr_x = arm_sign * np.where(y > 1.17, 0.245, 0.255)
    arm_rad = np.column_stack([x - arm_ctr_x, np.zeros_like(y), z])
    arm_rad /= np.maximum(np.linalg.norm(arm_rad, axis=1, keepdims=True), 1e-8)

    V[:, 1] += 0.010 * w_collar - 0.014 * w_cuff
    V += (0.0035 * w_collar)[:, None] * torso_rad + (0.0045 * w_cuff)[:, None] * arm_rad

    m_out = trimesh.Trimesh(vertices=V.astype(np.float32), faces=F, visual=m.visual, process=False)
    m_out.fix_normals()
    raw = dst_glb.parent / f"_raw_{dst_glb.name}"
    m_out.export(str(raw))
    strip_file(str(raw), str(dst_glb))
    raw.unlink(missing_ok=True)
    if find_extensions(read_glb(str(dst_glb))[2]):
        raise RuntimeError(f"{dst_glb.name} contains blocked KHR extension")


def _find_ordered_boundary_loops(faces: np.ndarray) -> list[list[int]]:
    """Extract ordered directed boundary edge loops (a -> b along single-use half-edges)."""
    e0 = np.stack([faces[:, 0], faces[:, 1]], axis=1)
    e1 = np.stack([faces[:, 1], faces[:, 2]], axis=1)
    e2 = np.stack([faces[:, 2], faces[:, 0]], axis=1)
    half_edges = np.vstack([e0, e1, e2])
    undir = np.sort(half_edges, axis=1)
    _, inv, counts = np.unique(undir, axis=0, return_inverse=True, return_counts=True)
    is_bnd = np.isin(inv, np.nonzero(counts == 1)[0])
    bnd_edges = half_edges[is_bnd]

    next_map: dict[int, list[int]] = {}
    for a, b in bnd_edges.tolist():
        next_map.setdefault(int(a), []).append(int(b))

    visited: set[tuple[int, int]] = set()
    loops: list[list[int]] = []
    for a, b in bnd_edges.tolist():
        a, b = int(a), int(b)
        if (a, b) in visited:
            continue
        loop = [a]
        cur_a, cur_b = a, b
        visited.add((cur_a, cur_b))
        while True:
            loop.append(cur_b)
            cands = next_map.get(cur_b, [])
            nxt = None
            for cand in cands:
                if (cur_b, cand) not in visited:
                    nxt = cand
                    break
            if nxt is None or nxt == a:
                if nxt == a:
                    visited.add((cur_b, a))
                break
            visited.add((cur_b, nxt))
            cur_a, cur_b = cur_b, nxt
            if len(loop) > 20000:
                break
        if len(loop) >= 4:
            # Drop duplicated start vertex at end if closed
            if loop[-1] == loop[0]:
                loop.pop()
            loops.append(loop)
    return loops


def _extrude_loop_strip(
    verts: list[np.ndarray],
    faces: list[np.ndarray],
    loop_verts: list[int],
    new_positions: np.ndarray,
    closed: bool = True,
) -> tuple[list[int], np.ndarray]:
    """Extrude directed boundary loop (a -> b) into quads preserving outward winding."""
    base_idx = sum(len(x) for x in verts)
    verts.append(new_positions.astype(np.float64))
    new_ids = list(range(base_idx, base_idx + len(loop_verts)))
    n = len(loop_verts)
    limit = n if closed else n - 1
    tris = []
    for i in range(limit):
        j = (i + 1) % n
        a, b = loop_verts[i], loop_verts[j]
        an, bn = new_ids[i], new_ids[j]
        # Consistent winding opposite half-edge a -> b: (b, a, an) and (b, an, bn)
        tris.append([b, a, an])
        tris.append([b, an, bn])
    new_f = np.asarray(tris, dtype=np.int32)
    faces.append(new_f)
    return new_ids, new_f


def _fix_top001_armpit_seams(src_glb: Path, m_person: trimesh.Trimesh, dst_glb: Path) -> None:
    """Close interior armpit seam slits & enforce positive clearance vs person-001 on top-001 without altering chest print UVs."""
    sc = trimesh.load(str(src_glb))
    m = list(sc.geometry.values())[0] if isinstance(sc, trimesh.Scene) else sc
    V = np.asarray(m.vertices, dtype=np.float64).copy()
    F = np.asarray(m.faces, dtype=np.int32).copy()
    uv = (
        np.asarray(m.visual.uv, dtype=np.float32).copy()
        if hasattr(m.visual, "uv") and m.visual.uv is not None
        else np.zeros((len(V), 2), dtype=np.float32)
    )

    back_mask = (np.abs(V[:, 0]) < 0.05) & (V[:, 1] >= 1.00) & (V[:, 1] <= 1.10) & (V[:, 2] < -0.05)
    solid_uv = uv[int(np.nonzero(back_mask)[0][0])].copy() if back_mask.any() else np.array([0.5, 0.5], dtype=np.float32)

    q = np.rint(V * 2000.0).astype(np.int64)
    _, uniq_idx, inv_idx = np.unique(q, axis=0, return_index=True, return_inverse=True)
    Vw = V[uniq_idx]
    Fw = inv_idx[F]
    mw = trimesh.Trimesh(vertices=Vw, faces=Fw, process=False)
    Nw = np.asarray(mw.vertex_normals, dtype=np.float64)
    W = _row_norm_lap(len(Vw), Fw)
    for _ in range(4):
        Nw = W @ Nw
        Nw /= np.maximum(np.linalg.norm(Nw, axis=1, keepdims=True), 1e-8)

    V0 = np.asarray(m_person.vertices, dtype=np.float64)
    N0 = np.asarray(m_person.vertex_normals, dtype=np.float64)
    r_n_all = N0 / np.maximum(np.linalg.norm(N0, axis=1, keepdims=True), 1e-8)
    tree0 = cKDTree(V0)
    dists, nn = tree0.query(Vw, k=4)
    dots = np.sum(Nw[:, None, :] * r_n_all[nn], axis=2)
    md = np.where(dots > 0.20, dists, 1e6)
    slot = np.argmin(md, axis=1)
    best = nn[np.arange(len(Vw)), slot]
    valid = md[np.arange(len(Vw)), slot] < 1e5
    signed_mm = np.sum((Vw - V0[best]) * r_n_all[best], axis=1) * 1000.0

    is_armpit = (np.abs(Vw[:, 0]) >= 0.12) & (np.abs(Vw[:, 0]) <= 0.25) & (Vw[:, 1] >= 1.02) & (Vw[:, 1] <= 1.32)
    min_c = np.where(is_armpit, 5.5, 3.8)
    bad = valid & (signed_mm < min_c)
    Vw_out = Vw.copy()
    if bad.any():
        Vw_out[bad] += ((min_c[bad] - signed_mm[bad]) / 1000.0)[:, None] * r_n_all[best[bad]]
        push_zone = bad | ((W @ bad.astype(np.float64)) > 0.0)
        for _ in range(2):
            v_sm = W @ Vw_out
            Vw_out[push_zone] = 0.75 * Vw_out[push_zone] + 0.25 * v_sm[push_zone]
        signed_mm2 = np.sum((Vw_out - V0[best]) * r_n_all[best], axis=1) * 1000.0
        bad2 = valid & (signed_mm2 < min_c)
        if bad2.any():
            Vw_out[bad2] += ((min_c[bad2] - signed_mm2[bad2]) / 1000.0)[:, None] * r_n_all[best[bad2]]
    V_out = Vw_out[inv_idx]

    # Topologically weld at tol=1.2 mm solely to detect interior seam slits & append solid-UV fan caps
    q2 = np.rint(V_out / 0.0012).astype(np.int64)
    _, u2, inv2 = np.unique(q2, axis=0, return_index=True, return_inverse=True)
    F_w = inv2[F]
    F_w = F_w[(F_w[:, 0] != F_w[:, 1]) & (F_w[:, 1] != F_w[:, 2]) & (F_w[:, 2] != F_w[:, 0])]
    loops = _find_ordered_boundary_loops(F_w)

    cap_verts: list[np.ndarray] = []
    cap_faces: list[list[int]] = []
    cap_uvs: list[np.ndarray] = []
    next_idx = len(V_out)
    capped_cnt = 0
    for lp in loops:
        if len(lp) < 3:
            continue
        orig_ids = u2[lp]
        pts = V_out[orig_ids]
        cy = float(np.mean(pts[:, 1]))
        cx_abs = float(np.mean(np.abs(pts[:, 0])))
        is_hem = cy < 0.82
        is_neck = (cy > 1.31) and (cx_abs < 0.145)
        is_cuff = (cy < 1.19) and (cx_abs > 0.21)
        if is_hem or is_neck or is_cuff:
            continue
        c_pos = np.mean(pts, axis=0)
        _, j0 = tree0.query(c_pos, k=1)
        n_ref = r_n_all[int(j0)]
        s_mm = float(np.dot(c_pos - V0[int(j0)], n_ref) * 1000.0)
        if s_mm < 5.0:
            c_pos = c_pos + ((5.0 - s_mm) / 1000.0) * n_ref
        c_idx = next_idx
        next_idx += 1
        cap_verts.append(c_pos)
        cap_uvs.append(solid_uv)
        n_lp = len(orig_ids)
        for i in range(n_lp):
            a = int(orig_ids[i])
            b = int(orig_ids[(i + 1) % n_lp])
            cap_faces.append([b, a, c_idx])
        capped_cnt += 1

    if cap_faces:
        V_fin = np.vstack([V_out, np.asarray(cap_verts, dtype=np.float64)])
        F_fin = np.vstack([F, np.asarray(cap_faces, dtype=np.int32)])
        uv_fin = np.vstack([uv, np.asarray(cap_uvs, dtype=np.float32)])
    else:
        V_fin, F_fin, uv_fin = V_out, F, uv

    m_out = trimesh.Trimesh(vertices=V_fin.astype(np.float32), faces=F_fin, process=False)
    if isinstance(m.visual, trimesh.visual.TextureVisuals):
        m_out.visual = trimesh.visual.TextureVisuals(uv=uv_fin, material=m.visual.material)
    else:
        m_out.visual = m.visual
    m_out.fix_normals()
    raw = dst_glb.parent / f"_raw_{dst_glb.name}"
    m_out.export(str(raw))
    strip_file(str(raw), str(dst_glb))
    raw.unlink(missing_ok=True)
    if find_extensions(read_glb(str(dst_glb))[2]):
        raise RuntimeError(f"{dst_glb.name} contains blocked KHR extension")

    # Report post-fix armpit clearances
    d_chk, nn_chk = tree0.query(V_fin, k=1)
    s_chk = np.sum((V_fin - V0[nn_chk]) * r_n_all[nn_chk], axis=1) * 1000.0
    l_m = (V_fin[:, 0] < -0.12) & (V_fin[:, 1] >= 1.05) & (V_fin[:, 1] <= 1.32)
    r_m = (V_fin[:, 0] > 0.12) & (V_fin[:, 1] >= 1.05) & (V_fin[:, 1] <= 1.32)
    print(
        f"   top-001 armpits fixed (capped {capped_cnt} interior slits): "
        f"L min={s_chk[l_m].min():.2f}/p05={np.percentile(s_chk[l_m], 5):.2f}/med={np.median(s_chk[l_m]):.2f} mm | "
        f"R min={s_chk[r_m].min():.2f}/p05={np.percentile(s_chk[r_m], 5):.2f}/med={np.median(s_chk[r_m]):.2f} mm",
        flush=True,
    )


def _build_sdf_jacket_base(
    m_person: trimesh.Trimesh,
    m_top2: trimesh.Trimesh,
    m_top1: trimesh.Trimesh | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Build a watertight, step-free voxel SDF outerwear envelope via smooth monotone sleeve tubes + Marching Cubes."""
    vp = np.asarray(m_person.vertices, dtype=np.float64)
    fp = np.asarray(m_person.faces, dtype=np.int32)
    fc_y = vp[fp, 1].mean(axis=1)
    f_sub = fp[(fc_y >= 0.71) & (fc_y <= 1.46)]
    u_p, inv_p = np.unique(f_sub.ravel(), return_inverse=True)
    sub_p = trimesh.Trimesh(vertices=vp[u_p], faces=inv_p.reshape(-1, 3), process=False)

    np.random.seed(42)
    pts_list = [
        trimesh.sample.sample_surface(sub_p, 180000)[0],
        trimesh.sample.sample_surface(m_top2, 60000)[0],
    ]
    if m_top1 is not None:
        pts_list.append(trimesh.sample.sample_surface(m_top1, 40000)[0])
    pts = np.vstack(pts_list)

    step = 0.005
    x0, x1 = -0.36, 0.36
    y0, y1 = 0.72, 1.45
    z0, z1 = -0.18, 0.20
    xs = np.arange(x0, x1 + 0.5 * step, step)
    ys = np.arange(y0, y1 + 0.5 * step, step)
    zs = np.arange(z0, z1 + 0.5 * step, step)
    X, Y, Z = np.meshgrid(xs, ys, zs, indexing="ij")

    ix = np.clip(np.rint((pts[:, 0] - x0) / step).astype(int), 0, len(xs) - 1)
    iy = np.clip(np.rint((pts[:, 1] - y0) / step).astype(int), 0, len(ys) - 1)
    iz = np.clip(np.rint((pts[:, 2] - z0) / step).astype(int), 0, len(zs) - 1)
    occ_surf = np.zeros((len(xs), len(ys), len(zs)), dtype=bool)
    occ_surf[ix, iy, iz] = True
    occ_dil = binary_dilation(occ_surf)
    occ_fill = np.zeros_like(occ_dil)
    for j in range(len(ys)):
        occ_fill[:, j, :] = binary_fill_holes(occ_dil[:, j, :])
    occ_body = binary_erosion(occ_fill) | occ_surf

    # Merge monotone elliptical sleeve tubes across y=[0.825, 1.215] to erase the short-sleeve undercut shelf at y=1.11
    for sign in (-1.0, 1.0):
        yc_l, cx_l, cz_l, rx_l, rz_l = [], [], [], [], []
        for j, yv in enumerate(ys):
            if not (0.83 <= yv <= 1.24):
                continue
            sl = occ_body[:, j, :] & (sign * xs[:, None] > 0.195)
            if sl.sum() < 6:
                continue
            ii, kk = np.nonzero(sl)
            xvs, zvs = xs[ii], zs[kk]
            yc_l.append(float(yv))
            cx_l.append(float(0.5 * (xvs.min() + xvs.max())))
            cz_l.append(float(0.5 * (zvs.min() + zvs.max())))
            rx_l.append(float(0.5 * (xvs.max() - xvs.min()) + 0.5 * step))
            rz_l.append(float(0.5 * (zvs.max() - zvs.min()) + 0.5 * step))
        if len(yc_l) >= 10:
            yc_a = np.asarray(yc_l)
            rx_a, rz_a = np.asarray(rx_l), np.asarray(rz_l)
            cx_p = np.polyfit(yc_a, np.asarray(cx_l), 1)
            cz_p = np.polyfit(yc_a, np.asarray(cz_l), 1)
            rx_w = max(float(np.median(rx_a[yc_a <= 0.88])) if (yc_a <= 0.88).any() else 0.032, 0.032)
            rx_u = max(float(np.percentile(rx_a[(yc_a >= 1.12) & (yc_a <= 1.22)], 90)) if ((yc_a >= 1.12) & (yc_a <= 1.22)).any() else 0.048, 0.048)
            rz_w = max(float(np.median(rz_a[yc_a <= 0.88])) if (yc_a <= 0.88).any() else 0.032, 0.032)
            rz_u = max(float(np.percentile(rz_a[(yc_a >= 1.12) & (yc_a <= 1.22)], 90)) if ((yc_a >= 1.12) & (yc_a <= 1.22)).any() else 0.056, 0.056)
            t_env = np.clip((Y - 0.835) / (1.18 - 0.835), 0.0, 1.0)
            rx_env = rx_w + (rx_u - rx_w) * np.power(t_env, 0.85)
            rz_env = rz_w + (rz_u - rz_w) * np.power(t_env, 0.85)
            CX = cx_p[0] * Y + cx_p[1]
            CZ = cz_p[0] * Y + cz_p[1]
            env = (((X - CX) / rx_env) ** 2 + ((Z - CZ) / rz_env) ** 2 <= 1.0) & (Y >= 0.825) & (Y <= 1.215) & (sign * X > 0.185)
            occ_body |= env

    sdf_raw = distance_transform_edt(~occ_body) * step - distance_transform_edt(occ_body) * step
    off_grid = np.where((np.abs(X) > 0.195) & (Y < 1.18), 0.0110, 0.0125)
    sdf_smooth = gaussian_filter(sdf_raw - off_grid, sigma=1.6)
    sdf_final = np.minimum(sdf_smooth, sdf_raw - 0.0080)

    verts_mc, faces_mc, _, _ = marching_cubes(sdf_final, level=0.0, spacing=(step, step, step))
    verts_mc = verts_mc.astype(np.float64) + np.array([x0, y0, z0], dtype=np.float64)
    faces_mc = faces_mc.astype(np.int32)

    tm_mc = trimesh.Trimesh(vertices=verts_mc, faces=faces_mc, process=False)
    ctr_mc = np.mean(verts_mc, axis=0)
    vn_mc = np.asarray(tm_mc.vertex_normals, dtype=np.float64)
    if float(np.mean(np.sum((verts_mc - ctr_mc) * vn_mc, axis=1))) < 0.0:
        faces_mc = faces_mc[:, [0, 2, 1]]

    # Keep largest connected component, simplify & light Taubin smooth
    ep = np.vstack([faces_mc[:, [0, 1]], faces_mc[:, [1, 2]], faces_mc[:, [2, 0]]])
    adj = sp.csr_matrix(
        (np.ones(len(ep) * 2, dtype=np.float32), (np.concatenate([ep[:, 0], ep[:, 1]]), np.concatenate([ep[:, 1], ep[:, 0]]))),
        shape=(len(verts_mc), len(verts_mc)),
    )
    n_comp, labels = sp.csgraph.connected_components(adj, directed=False)
    if n_comp > 1:
        top_c = int(np.argmax(np.bincount(labels)))
        faces_mc = faces_mc[labels[faces_mc[:, 0]] == top_c]
        u2, inv2 = np.unique(faces_mc.ravel(), return_inverse=True)
        faces_mc = inv2.reshape(-1, 3)
        verts_mc = verts_mc[u2]

    o3 = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector(verts_mc), o3d.utility.Vector3iVector(faces_mc))
    o3 = o3.simplify_quadric_decimation(target_number_of_triangles=18000)
    o3.remove_duplicated_vertices()
    o3.remove_degenerate_triangles()
    o3.remove_duplicated_triangles()
    o3 = o3.filter_smooth_taubin(number_of_iterations=4, lambda_filter=0.45, mu=-0.42)
    v_out = np.asarray(o3.vertices, dtype=np.float64)
    f_out = np.asarray(o3.triangles, dtype=np.int32)
    return v_out, f_out


def _build_welded_jacket(
    v_out: np.ndarray,
    f_loc: np.ndarray,
    open_front: bool,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Clip SDF jacket base cleanly, extrude compact stand collar + thickened borders, and bake xatlas PBR textures."""
    # Ensure consistent outward normals before clipping
    tm_chk = trimesh.Trimesh(vertices=v_out, faces=f_loc, process=False)
    n_clip = np.asarray(tm_chk.vertex_normals, dtype=np.float64)
    if float(np.mean(np.sum((v_out - np.mean(v_out, axis=0)) * n_clip, axis=1))) < 0.0:
        f_loc = f_loc[:, [0, 2, 1]]
        n_clip = -n_clip
    n_clip = n_clip.astype(np.float32)

    uv_dummy = np.zeros((len(v_out), 2), dtype=np.float32)
    clip_y = np.where(np.abs(v_out[:, 0]) > 0.215, v_out[:, 1] - 0.836, v_out[:, 1] - 0.764)
    v_c, f_c, n_c, _ = _clip_mesh_halfspace(v_out.astype(np.float32), f_loc, n_clip, uv_dummy, clip_y)

    # Sloped neck-cylinder clip above shoulders so collar hugs neck cleanly without clipping shoulders
    r_neck = np.hypot(v_c[:, 0] - 0.005, v_c[:, 2] + 0.025)
    y_neck_cut = 1.402 - 0.16 * np.clip(v_c[:, 2] + 0.02, 0.0, 0.12) + 0.25 * np.maximum(r_neck - 0.088, 0.0)
    neck_score = y_neck_cut - v_c[:, 1]
    v_c, f_c, n_c, _ = _clip_mesh_halfspace(v_c, f_c, n_c, np.zeros((len(v_c), 2), np.float32), neck_score)
    if open_front:
        cut_w = 0.026 + np.clip((1.390 - v_c[:, 1]) / 0.080, 0.0, 1.0) * 0.030
        open_score = np.where((v_c[:, 2] > 0.008) & (v_c[:, 1] < 1.420), np.abs(v_c[:, 0]) - cut_w, 0.10)
        v_c, f_c, n_c, _ = _clip_mesh_halfspace(v_c, f_c, n_c, np.zeros((len(v_c), 2), np.float32), open_score)

    v_w, f_w, _ = _weld_trimesh(v_c, f_c, tol=1e-4)

    loops = _find_ordered_boundary_loops(f_w)
    for lp in loops:
        if len(lp) > 4:
            for _ in range(10):
                pts = v_w[lp].copy()
                v_w[lp] = 0.5 * pts + 0.25 * (np.roll(pts, 1, axis=0) + np.roll(pts, -1, axis=0))

    m_pre = trimesh.Trimesh(vertices=v_w, faces=f_w, process=False)
    n_pre = np.asarray(m_pre.vertex_normals, dtype=np.float64)

    verts_acc = [v_w]
    faces_acc = [f_w]

    for lp in loops:
        pts = v_w[lp]
        cy = float(np.mean(pts[:, 1]))
        cx_abs = float(np.mean(np.abs(pts[:, 0])))
        lp_arr = np.asarray(lp, dtype=np.int32)
        n_loop = n_pre[lp_arr].copy()
        if len(lp) > 4:
            for _ in range(6):
                n_loop = 0.5 * n_loop + 0.25 * (np.roll(n_loop, 1, axis=0) + np.roll(n_loop, -1, axis=0))
                n_loop /= np.maximum(np.linalg.norm(n_loop, axis=1, keepdims=True), 1e-8)

        if cy > 1.35 and cx_abs < 0.12 and not open_front and len(lp) >= 12:
            ctr = np.array([0.0, cy, float(np.mean(pts[:, 2]))], dtype=np.float64)
            rad_dir = pts - ctr[None, :]
            rad_dir[:, 1] = 0.0
            rad_dir /= np.maximum(np.linalg.norm(rad_dir, axis=1, keepdims=True), 1e-8)
            neck_in = np.clip((0.105 - np.abs(pts[:, 0])) / 0.030, 0.45, 1.0)
            ring1_pts = pts + (0.012 * neck_in)[:, None] * np.array([[0.0, 1.0, 0.0]])
            ring2_pts = ring1_pts + (0.010 * neck_in)[:, None] * np.array([[0.0, 1.0, 0.0]]) - (0.0015 * neck_in)[:, None] * rad_dir
            ring3_pts = ring2_pts - (0.004 * neck_in)[:, None] * np.array([[0.0, 1.0, 0.0]]) - 0.0040 * n_loop

            r1_ids, _ = _extrude_loop_strip(verts_acc, faces_acc, lp, ring1_pts, closed=True)
            r2_ids, _ = _extrude_loop_strip(verts_acc, faces_acc, r1_ids, ring2_pts, closed=True)
            _extrude_loop_strip(verts_acc, faces_acc, r2_ids, ring3_pts, closed=True)
        elif open_front and float(pts[:, 1].max()) > 1.365 and len(lp) >= 12:
            y_col = np.clip((pts[:, 1] - 1.360) / 0.028, 0.0, 1.0) * np.clip((0.105 - np.abs(pts[:, 0])) / 0.028, 0.0, 1.0)
            ctr = np.array([0.0, float(np.mean(pts[:, 1])), float(np.mean(pts[:, 2]))], dtype=np.float64)
            rad_dir = pts - ctr[None, :]
            rad_dir[:, 1] = 0.0
            rad_dir /= np.maximum(np.linalg.norm(rad_dir, axis=1, keepdims=True), 1e-8)
            ring_up = pts + (y_col * 0.022)[:, None] * np.array([[0.0, 1.0, 0.0]]) - (y_col * 0.0015)[:, None] * rad_dir
            r1_ids, _ = _extrude_loop_strip(verts_acc, faces_acc, lp, ring_up, closed=True)
            lip_pts = ring_up - 0.0042 * n_loop - np.where((pts[:, 1] < 1.375) & (pts[:, 2] > 0.01), 0.002, 0.0)[:, None] * np.array([[0.0, 0.0, 1.0]])
            _extrude_loop_strip(verts_acc, faces_acc, r1_ids, lip_pts, closed=True)
        elif len(lp) >= 12 and (cy < 0.87 or open_front):
            lip_pts = pts - 0.0045 * n_loop
            _extrude_loop_strip(verts_acc, faces_acc, lp, lip_pts, closed=True)

    V_fin = np.vstack(verts_acc)
    F_fin = np.vstack(faces_acc)
    m_fin = trimesh.Trimesh(vertices=V_fin, faces=F_fin, process=False)
    m_fin.fix_normals()
    N_fin = np.asarray(m_fin.vertex_normals, dtype=np.float32)

    # Fresh clean xatlas unwrap & crisp 1024x1024 procedural cotton-twill texture (NO diagonal washboard!)
    vmapping, indices, uvs = xatlas.parametrize(V_fin.astype(np.float32), F_fin.astype(np.uint32), N_fin)
    V_uv = V_fin[vmapping].astype(np.float32)
    N_uv = N_fin[vmapping].astype(np.float32)
    F_uv = indices.astype(np.int32)
    uvs = uvs.astype(np.float32)
    T_uv, B_uv = _compute_tangent_frame(V_uv, F_uv, N_uv, uvs)

    TEX = 1024
    pos_m = np.zeros((TEX, TEX, 3), dtype=np.float32)
    valid_m = np.zeros((TEX, TEX), dtype=bool)
    pxa = uvs[:, 0] * (TEX - 1)
    pya = (1.0 - uvs[:, 1]) * (TEX - 1)
    for tri in F_uv:
        i0, i1, i2 = int(tri[0]), int(tri[1]), int(tri[2])
        ax, ay, bx, by, cx_, cy_ = float(pxa[i0]), float(pya[i0]), float(pxa[i1]), float(pya[i1]), float(pxa[i2]), float(pya[i2])
        x0, x1 = max(0, int(np.floor(min(ax, bx, cx_)))), min(TEX - 1, int(np.ceil(max(ax, bx, cx_))))
        y0, y1 = max(0, int(np.floor(min(ay, by, cy_)))), min(TEX - 1, int(np.ceil(max(ay, by, cy_))))
        d = (by - cy_) * (ax - cx_) + (cx_ - bx) * (ay - cy_)
        if x1 < x0 or y1 < y0 or abs(d) < 1e-8:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1, dtype=np.float32), np.arange(y0, y1 + 1, dtype=np.float32))
        l1 = ((by - cy_) * (gx - cx_) + (cx_ - bx) * (gy - cy_)) / d
        l2 = ((cy_ - ay) * (gx - cx_) + (ax - cx_) * (gy - cy_)) / d
        l3 = 1.0 - l1 - l2
        ins = (l1 >= -1e-4) & (l2 >= -1e-4) & (l3 >= -1e-4)
        if not ins.any():
            continue
        b1, b2, b3 = l1[ins][:, None], l2[ins][:, None], l3[ins][:, None]
        yy_i, xx_i = np.nonzero(ins)
        ty, tx = y0 + yy_i, x0 + xx_i
        pos_m[ty, tx] = b1 * V_uv[i0] + b2 * V_uv[i1] + b3 * V_uv[i2]
        valid_m[ty, tx] = True

    yy, xx = np.mgrid[0:TEX, 0:TEX]
    fine_weave = 1.0 + 0.024 * np.sin(1.25 * xx + 0.85 * yy) + 0.015 * np.cos(1.10 * xx - 1.30 * yy)
    # Subtle micro-relief normal map (fine cloth grain, zero huge diagonal washboard!)
    grain_h = 0.5 + 0.06 * np.sin(1.25 * xx + 0.85 * yy) + 0.04 * np.cos(1.10 * xx - 1.30 * yy)
    gx_n = cv2.Sobel(grain_h.astype(np.float32), cv2.CV_32F, 1, 0, ksize=3) * 0.25
    gy_n = cv2.Sobel(grain_h.astype(np.float32), cv2.CV_32F, 0, 1, ksize=3) * 0.25
    ntex = np.stack([-gx_n, gy_n, np.ones_like(gx_n)], axis=-1)
    ntex /= np.maximum(np.linalg.norm(ntex, axis=-1, keepdims=True), 1e-8)
    n_u8 = (np.clip(ntex * 0.5 + 0.5, 0.0, 1.0) * 255.0).astype(np.uint8)
    normal_img = Image.fromarray(n_u8, mode="RGB").resize((512, 512), Image.Resampling.BILINEAR)

    px, py, pz = pos_m[:, :, 0], pos_m[:, :, 1], pos_m[:, :, 2]
    if open_front:
        base = np.array([30.0, 48.0, 84.0], dtype=np.float32)[None, None, :]
        rgb = base * fine_weave[:, :, None]
        # Subtle darker edge stitch along full-height open lapels & throat
        cut_x_tex = 0.026 + np.clip((1.390 - py) / 0.080, 0.0, 1.0) * 0.030
        lapel_trim = valid_m & (pz > 0.015) & (py < 1.420) & (np.abs(np.abs(px) - cut_x_tex) < 0.008)
        rgb[lapel_trim] *= 0.78
    else:
        base = np.array([54.0, 58.0, 66.0], dtype=np.float32)[None, None, :]
        rgb = base * fine_weave[:, :, None]
        # Crisp stitched placket welt + razor-straight metallic center zipper up into collar
        welt = valid_m & (pz > 0.025) & (np.abs(px) < 0.0095) & (py >= 0.766) & (py <= 1.425)
        zipper = valid_m & (pz > 0.025) & (np.abs(px) < 0.0025) & (py >= 0.766) & (py <= 1.428)
        collar_edge = valid_m & (py >= 1.402)
        rgb[welt] = [38.0, 42.0, 48.0]
        rgb[collar_edge] *= 0.88
        rgb[zipper] = [172.0, 178.0, 188.0]

    rgb_pad = np.clip(_dilate_uv_gutters(rgb.astype(np.float32) / 255.0, valid_m, iters=8), 0.0, 1.0)
    albedo_img = Image.fromarray((rgb_pad * 255.0).astype(np.uint8), mode="RGB")
    return V_uv, F_uv, N_uv, uvs, albedo_img, normal_img


def main() -> int:
    parser = ArgumentParser(description="Fix v3 outerwear seams/collars/sleeves + top-001/002 seams and build slim hybrid package.")
    parser.add_argument("--src-dir", default=str(REPO_ROOT / "outputs" / "fullbody-real-03-refined"))
    parser.add_argument("--out-dir", default=str(REPO_ROOT / "outputs" / "fullbody-real-03-fixed"))
    parser.add_argument("--zip-path", default=str(REPO_ROOT / "outputs" / "fullbody-real-03-fixed.zip"))
    args = parser.parse_args()

    t0 = time.time()
    src_dir = Path(args.src_dir)
    out_dir = Path(args.out_dir)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    renders_dir = out_dir / "renders"
    renders_dir.mkdir(parents=True, exist_ok=True)

    print("1) Copying verified person-001/bottom-001/bottom-002 & fixing top-001 armpits + top-002 collar/cuffs...", flush=True)
    for fname in ("person-001.glb", "bottom-001.glb", "bottom-002.glb"):
        shutil.copy2(src_dir / fname, out_dir / fname)
    m_person = trimesh.load(str(out_dir / "person-001.glb"), force="mesh", process=False)
    _fix_top001_armpit_seams(src_dir / "top-001.glb", m_person, out_dir / "top-001.glb")
    _nudge_top002_collar_and_cuffs(src_dir / "top-002.glb", out_dir / "top-002.glb")

    m_top1 = trimesh.load(str(out_dir / "top-001.glb"), force="mesh", process=False)
    m_top2 = trimesh.load(str(out_dir / "top-002.glb"), force="mesh", process=False)
    V_p, F_p = np.asarray(m_person.vertices, dtype=np.float64), np.asarray(m_person.faces, dtype=np.int32)
    N_p = np.asarray(m_person.vertex_normals, dtype=np.float64)
    V_t2, N_t2 = np.asarray(m_top2.vertices, dtype=np.float64), np.asarray(m_top2.vertex_normals, dtype=np.float64)

    print("2) Building watertight step-free voxel SDF outerwear base (Marching Cubes) & outer-001 / outer-002...", flush=True)
    v_mc_base, f_mc_base = _build_sdf_jacket_base(m_person, m_top2, m_top1=m_top1)
    print(f"   SDF outerwear base: {len(v_mc_base):,} verts, {len(f_mc_base):,} tris", flush=True)

    for gid, open_front, rough in (("outer-001", True, 0.85), ("outer-002", False, 0.84)):
        vo, fo, no, uvo, alb, nrm = _build_welded_jacket(v_mc_base.copy(), f_mc_base.copy(), open_front=open_front)
        out_glb = out_dir / f"{gid}.glb"
        _export_clean_glb(vo, fo, no, uvo, alb, nrm, out_glb, f"{gid}_fixed_mat", roughness=rough, jpeg_quality=88)
        c_b_min, c_b_p05, c_b_med = _signed_clearance_mm(vo, no, V_p, N_p)
        c_t_min, c_t_p05, c_t_med = _signed_clearance_mm(vo, no, V_t2, N_t2)
        print(
            f"   {gid}.glb: {len(vo):,} verts, {len(fo):,} tris | vs Body p05={c_b_p05:.1f} med={c_b_med:.1f} mm | vs top-002 p05={c_t_p05:.1f} med={c_t_med:.1f} mm",
            flush=True,
        )

    print("3) Compressing albedo textures in remaining GLBs (normals kept lossless PNG)...", flush=True)
    for gp in sorted(out_dir.glob("*.glb")):
        if gp.name.startswith("outer-"):
            continue
        q = 90 if gp.name == "person-001.glb" else 88
        b, a = recompress_glb_albedo_to_jpeg(gp, quality=q)
        print(f"   SLIM {gp.name:15s}: {b/1048576.0:5.2f} -> {a/1048576.0:5.2f} MiB", flush=True)

    manifest = json.loads((src_dir / "manifest.json").read_text(encoding="utf-8"))
    manifest["catalog_version"] = "fullbody-real-03-fixed"
    for item in manifest["assets"]:
        if item["asset_id"] in ("outer-001", "outer-002"):
            item["source"] = "welded-standing-outerwear-v3"
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print("4) Rendering v3_fixed_4states.png, v3_fixed_closeups.png & v3_fixed_top001_armpits.png...", flush=True)
    meshes = {gp.stem: trimesh.load(str(gp), force="mesh", process=False) for gp in sorted(out_dir.glob("*.glb"))}
    up = np.array([0.0, 1.0, 0.0])
    mid = np.array([0.0, 0.84, 0.0])
    cw, ch = 440, 620

    states = [
        ("1. Orig Look", [meshes["person-001"], meshes["top-001"], meshes["bottom-001"]]),
        ("2. A WhiteTee + Denim", [meshes["person-001"], meshes["top-002"], meshes["bottom-002"]]),
        ("3. Navy Jacket + WhiteTee + Cargo", [meshes["person-001"], meshes["bottom-001"], meshes["top-002"], meshes["outer-001"]]),
        ("4. Charcoal Zip Jacket + Denim", [meshes["person-001"], meshes["bottom-002"], meshes["top-001"], meshes["outer-002"]]),
    ]
    cams4 = [
        ("Front", mid + np.array([0.0, 0.0, 3.0])),
        ("3/4 Side", mid + np.array([1.7, 0.15, 2.5])),
        ("Back", mid + np.array([0.0, 0.0, -3.0])),
    ]
    canvas4 = Image.new("RGB", (cw * 4, (ch + 30) * 3), (241, 245, 249))
    dr4 = ImageDraw.Draw(canvas4)
    for row_i, (vname, cpos) in enumerate(cams4):
        for col_i, (sname, ms) in enumerate(states):
            x0, y0 = col_i * cw, row_i * (ch + 30)
            dr4.rectangle([x0, y0, x0 + cw - 1, y0 + 28], fill=(15, 23, 42))
            dr4.text((x0 + 10, y0 + 7), f"{sname} ({vname})", fill=(248, 250, 252))
            canvas4.paste(render_ortho_smooth(ms, cpos, mid, up, 0.92, cw, ch), (x0, y0 + 30))
    canvas4.save(renders_dir / "v3_fixed_4states.png")

    # 4 Close-ups: outer-001 collar/lapels, outer-001 side sleeve, outer-002 collar/zipper, top-002+bottom-002 collar/sleeve
    upper_tgt = np.array([0.0, 1.18, 0.0])
    arm_tgt = np.array([0.22, 1.08, 0.0])
    closes = [
        ("outer-001 Front Collar/Lapels", [meshes["person-001"], meshes["top-002"], meshes["outer-001"]], upper_tgt + np.array([0.35, 0.15, 2.0]), upper_tgt, 0.36),
        ("outer-001 Side Sleeve", [meshes["person-001"], meshes["bottom-001"], meshes["top-002"], meshes["outer-001"]], arm_tgt + np.array([2.0, 0.08, 0.4]), arm_tgt, 0.38),
        ("outer-002 Collar & Zip", [meshes["person-001"], meshes["bottom-002"], meshes["outer-002"]], upper_tgt + np.array([-0.35, 0.15, 2.0]), upper_tgt, 0.36),
        ("top-002 + bottom-002 Detail", [meshes["person-001"], meshes["top-002"], meshes["bottom-002"]], upper_tgt + np.array([0.4, 0.12, 2.0]), upper_tgt, 0.36),
    ]
    canvas_c = Image.new("RGB", (cw * 2, (ch + 30) * 2), (241, 245, 249))
    drc = ImageDraw.Draw(canvas_c)
    for idx, (lbl, ms, cpos, tgt, he) in enumerate(closes):
        r, c = divmod(idx, 2)
        x0, y0 = c * cw, r * (ch + 30)
        drc.rectangle([x0, y0, x0 + cw - 1, y0 + 28], fill=(15, 23, 42))
        drc.text((x0 + 10, y0 + 7), lbl, fill=(248, 250, 252))
        canvas_c.paste(render_ortho_smooth(ms, cpos, tgt, up, he, cw, ch), (x0, y0 + 30))
    canvas_c.save(renders_dir / "v3_fixed_closeups.png")

    # 4-panel armpit closeups for top-001 (Front-Left 3/4, Front-Right 3/4, Left Armpit Close-up, Right Armpit Close-up)
    top1_ms = [meshes["person-001"], meshes["top-001"], meshes["bottom-001"]]
    arm_l_tgt = np.array([-0.19, 1.19, -0.01])
    arm_r_tgt = np.array([0.19, 1.19, -0.01])
    armpit_views = [
        ("top-001 Front-Left 3/4", top1_ms, upper_tgt + np.array([-0.85, 0.08, 1.85]), upper_tgt, 0.34),
        ("top-001 Front-Right 3/4", top1_ms, upper_tgt + np.array([0.85, 0.08, 1.85]), upper_tgt, 0.34),
        ("top-001 Left Armpit Close-up", top1_ms, arm_l_tgt + np.array([-1.60, -0.08, 0.85]), arm_l_tgt, 0.22),
        ("top-001 Right Armpit Close-up", top1_ms, arm_r_tgt + np.array([1.60, -0.08, 0.85]), arm_r_tgt, 0.22),
    ]
    canvas_a = Image.new("RGB", (cw * 2, (ch + 30) * 2), (241, 245, 249))
    dra = ImageDraw.Draw(canvas_a)
    for idx, (lbl, ms, cpos, tgt, he) in enumerate(armpit_views):
        r, c = divmod(idx, 2)
        x0, y0 = c * cw, r * (ch + 30)
        dra.rectangle([x0, y0, x0 + cw - 1, y0 + 28], fill=(15, 23, 42))
        dra.text((x0 + 10, y0 + 7), lbl, fill=(248, 250, 252))
        canvas_a.paste(render_ortho_smooth(ms, cpos, tgt, up, he, cw, ch), (x0, y0 + 30))
    canvas_a.save(renders_dir / "v3_fixed_top001_armpits.png")

    zp = Path(args.zip_path)
    with zipfile.ZipFile(zp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.write(out_dir / "manifest.json", "manifest.json")
        for gp in sorted(out_dir.glob("*.glb")):
            z.write(gp, gp.name)
    zsha = hashlib.sha256(zp.read_bytes()).hexdigest()
    print(f"5) Zip ready: {zp} ({zp.stat().st_size/1048576.0:.2f} MiB, sha256={zsha})", flush=True)
    print(f"DONE in {time.time()-t0:.1f}s!", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
