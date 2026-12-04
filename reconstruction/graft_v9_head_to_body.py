# -*- coding: utf-8 -*-
"""Graft a V9 2DGS-scanned real 3D head onto a customized SMPL-X A-pose body (Route 2).

Key improvements:
1. Full-map dehazing & black-level restoration on V9 albedo_2048 (eliminates gray corridor veil).
2. Homologous curly-hair dome closure using dehazed boundary hair (no mismatched crown patch).
3. Exact bilateral X=0 alignment (eye midline directly above sternum/spine) + backward upright pitch.
4. Continuous 3D topological neck bridge lofted between clipped SMPL-X collarbone & clipped V9 neck
   with shared cross-seam smooth vertex normals and color harmonization (zero offset step/shelf).
"""

from __future__ import annotations

from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image
import trimesh


def _blur_2d(arr: np.ndarray, iters: int = 3) -> np.ndarray:
    """Fast 3x3 box blur in pure numpy (supports 2D or HxWxC)."""
    out = arr.astype(np.float64, copy=True)
    for _ in range(iters):
        pad = np.pad(out, ((1, 1), (1, 1)) + (() if out.ndim == 2 else ((0, 0),)), mode="edge")
        out = (
            pad[:-2, :-2] + pad[:-2, 1:-1] + pad[:-2, 2:]
            + pad[1:-1, :-2] + pad[1:-1, 1:-1] + pad[1:-1, 2:]
            + pad[2:, :-2] + pad[2:, 1:-1] + pad[2:, 2:]
        ) / 9.0
    return out


def _dilate_mask(mask: np.ndarray, iters: int = 3) -> np.ndarray:
    out = mask.copy()
    for _ in range(iters):
        p = np.pad(out, 1, mode="constant", constant_values=False)
        out = (
            p[:-2, :-2] | p[:-2, 1:-1] | p[:-2, 2:]
            | p[1:-1, :-2] | p[1:-1, 1:-1] | p[1:-1, 2:]
            | p[2:, :-2] | p[2:, 1:-1] | p[2:, 2:]
        )
    return out


def _rasterize_tri_mask(uv: np.ndarray, faces: np.ndarray, tri_sel: np.ndarray, tex_h: int, tex_w: int) -> np.ndarray:
    """Rasterize selected triangles into a boolean UV mask of shape (tex_h, tex_w)."""
    mask = np.zeros((tex_h, tex_w), dtype=bool)
    px = uv[:, 0] * (tex_w - 1)
    py = (1.0 - uv[:, 1]) * (tex_h - 1)
    for ti in np.nonzero(tri_sel)[0]:
        i0, i1, i2 = int(faces[ti, 0]), int(faces[ti, 1]), int(faces[ti, 2])
        x0, y0 = float(px[i0]), float(py[i0])
        x1, y1 = float(px[i1]), float(py[i1])
        x2, y2 = float(px[i2]), float(py[i2])
        ix0 = max(0, int(math.floor(min(x0, x1, x2))))
        ix1 = min(tex_w - 1, int(math.ceil(max(x0, x1, x2))))
        iy0 = max(0, int(math.floor(min(y0, y1, y2))))
        iy1 = min(tex_h - 1, int(math.ceil(max(y0, y1, y2))))
        area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
        if ix1 < ix0 or iy1 < iy0 or abs(area) < 1e-4:
            continue
        gx, gy = np.meshgrid(np.arange(ix0, ix1 + 1) + 0.5, np.arange(iy0, iy1 + 1) + 0.5)
        inv_a = 1.0 / area
        w0 = ((x1 - gx) * (y2 - gy) - (y1 - gy) * (x2 - gx)) * inv_a
        w1 = ((x2 - gx) * (y0 - gy) - (y2 - gy) * (x0 - gx)) * inv_a
        w2 = 1.0 - w0 - w1
        ins = (w0 >= -0.02) & (w1 >= -0.02) & (w2 >= -0.02)
        if np.any(ins):
            mask[iy0:iy1 + 1, ix0:ix1 + 1] |= ins
    return mask


def _dehaze_and_restore_albedo(albedo_arr: np.ndarray) -> np.ndarray:
    """Remove corridor backlight gray veil across entire UV map (restores deep hair blacks & clear skin)."""
    out = albedo_arr.astype(np.float64, copy=True)
    # Remove lifted haze floor (~26) and expand dynamic range proportionally
    out = np.maximum(out - 26.0, 0.0) * 1.48
    # Soft highlight roll-off above 215 to avoid blown forehead speculars
    out = np.where(out > 215.0, 215.0 + (out - 215.0) * 0.45, out)
    # Restore subtle natural warmth & remove cool/green corridor cast
    lum = out.mean(axis=2, keepdims=True)
    out = lum + 1.16 * (out - lum)
    out *= np.array([1.025, 0.985, 0.990], dtype=np.float64)[None, None, :]
    return np.clip(out, 0.0, 255.0)


def _map_ai_vertex_semantics(scanned_head_dir: Path, V_raw: np.ndarray) -> np.ndarray | None:
    """Map SegFormer AI vertex labels (0=clothes, 1=face/neck, 2=hair) from head-clean.ply onto V_raw."""
    ply_path = scanned_head_dir / "mesh" / "head-clean.ply"
    sem_path = scanned_head_dir / "mesh" / "vertex_sem.npy"
    if not (ply_path.is_file() and sem_path.is_file()):
        return None
    ply = trimesh.load(str(ply_path), process=False)
    v_ply = np.asarray(ply.vertices, dtype=np.float64)
    sem_ply = np.load(sem_path).astype(np.uint8)
    if len(v_ply) != len(sem_ply):
        return None

    q_ply = np.rint(v_ply * 1e4).astype(np.int64)
    lut: dict[tuple[int, int, int], int] = {}
    for i in range(len(q_ply)):
        lut[(int(q_ply[i, 0]), int(q_ply[i, 1]), int(q_ply[i, 2]))] = int(sem_ply[i])

    q_raw = np.rint(V_raw * 1e4).astype(np.int64)
    out = np.zeros(len(V_raw), dtype=np.uint8)
    hits = 0
    for i in range(len(q_raw)):
        val = lut.get((int(q_raw[i, 0]), int(q_raw[i, 1]), int(q_raw[i, 2])))
        if val is not None:
            out[i] = val
            hits += 1
    return out if hits >= len(V_raw) * 0.5 else None


def _clip_mesh_y_plane(
    verts: np.ndarray,
    faces: np.ndarray,
    uv: np.ndarray,
    y_plane: float,
    keep_above: bool = True,
    sem: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray | None]:
    """Slice a triangle mesh cleanly along horizontal plane Y=y_plane with zero stair-step edges."""
    if len(faces) == 0:
        return verts, faces, uv, sem

    y = verts[:, 1]
    keep = (y >= y_plane) if keep_above else (y <= y_plane)

    new_verts_count = len(verts)
    edge_cache: dict[tuple[int, int], int] = {}
    extra_v: list[np.ndarray] = []
    extra_uv: list[np.ndarray] = []
    extra_sem: list[int] = []
    out_faces: list[list[int]] = []

    def _interp(i_keep: int, i_drop: int) -> int:
        ek = (min(i_keep, i_drop), max(i_keep, i_drop))
        cached = edge_cache.get(ek)
        if cached is not None:
            return cached
        y0, y1 = float(y[i_keep]), float(y[i_drop])
        denom = y1 - y0
        t = 0.5 if abs(denom) < 1e-12 else float(np.clip((y_plane - y0) / denom, 0.0, 1.0))
        p_new = (1.0 - t) * verts[i_keep] + t * verts[i_drop]
        p_new[1] = y_plane
        uv_new = (1.0 - t) * uv[i_keep] + t * uv[i_drop]
        idx_new = new_verts_count + len(extra_v)
        extra_v.append(p_new)
        extra_uv.append(uv_new)
        if sem is not None:
            extra_sem.append(int(sem[i_keep]))
        edge_cache[ek] = idx_new
        return idx_new

    f_int = faces.astype(int).tolist()
    k0 = keep[faces[:, 0]]
    k1 = keep[faces[:, 1]]
    k2 = keep[faces[:, 2]]
    cnt = k0.astype(int) + k1.astype(int) + k2.astype(int)

    for ti, c in enumerate(cnt.tolist()):
        a, b, d = f_int[ti]
        if c == 3:
            out_faces.append([a, b, d])
        elif c == 0:
            continue
        elif c == 1:
            if k0[ti]:
                i0, i1, i2 = a, b, d
            elif k1[ti]:
                i0, i1, i2 = b, d, a
            else:
                i0, i1, i2 = d, a, b
            out_faces.append([i0, _interp(i0, i1), _interp(i0, i2)])
        else:
            if not k0[ti]:
                idrop, ik1, ik2 = a, b, d
            elif not k1[ti]:
                idrop, ik1, ik2 = b, d, a
            else:
                idrop, ik1, ik2 = d, a, b
            m1 = _interp(ik1, idrop)
            m2 = _interp(ik2, idrop)
            out_faces.append([ik1, ik2, m2])
            out_faces.append([ik1, m2, m1])

    if extra_v:
        V_all = np.vstack([verts, np.array(extra_v, dtype=np.float64)])
        uv_all = np.vstack([uv, np.array(extra_uv, dtype=np.float64)])
        sem_all = np.concatenate([sem, np.array(extra_sem, dtype=np.uint8)]) if sem is not None else None
    else:
        V_all, uv_all, sem_all = verts, uv, sem

    if not out_faces:
        return V_all[:0], np.zeros((0, 3), dtype=np.int64), uv_all[:0], (sem_all[:0] if sem_all is not None else None)

    F_arr = np.array(out_faces, dtype=np.int64)
    uniq_v, inv = np.unique(F_arr.ravel(), return_inverse=True)
    return (
        V_all[uniq_v].copy(),
        inv.reshape(-1, 3).astype(np.int64),
        uv_all[uniq_v].copy(),
        (sem_all[uniq_v].copy() if sem_all is not None else None),
    )


def _keep_largest_component(
    verts: np.ndarray,
    faces: np.ndarray,
    uv: np.ndarray,
    sem: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray | None]:
    """Keep largest spatially connected face component (respecting UV-seam splits) and compact indices."""
    if len(faces) == 0:
        return verts, faces, uv, sem
    quant = np.rint(verts * 1e5).astype(np.int64)
    pos_to_gid: dict[tuple[int, int, int], int] = {}
    v_to_gid = np.empty(len(verts), dtype=np.int64)
    used_verts = np.unique(faces.ravel())
    next_gid = 0
    for vi in used_verts.tolist():
        key = (int(quant[vi, 0]), int(quant[vi, 1]), int(quant[vi, 2]))
        gid = pos_to_gid.get(key)
        if gid is None:
            gid = next_gid
            pos_to_gid[key] = gid
            next_gid += 1
        v_to_gid[vi] = gid

    parent = list(range(next_gid))
    size = [1] * next_gid

    def _find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def _union(a: int, b: int) -> None:
        ra, rb = _find(a), _find(b)
        if ra == rb:
            return
        if size[ra] < size[rb]:
            ra, rb = rb, ra
        parent[rb] = ra
        size[ra] += size[rb]

    fg0 = v_to_gid[faces[:, 0]].tolist()
    fg1 = v_to_gid[faces[:, 1]].tolist()
    fg2 = v_to_gid[faces[:, 2]].tolist()
    for a, b, c in zip(fg0, fg1, fg2):
        _union(a, b)
        _union(b, c)

    face_roots = [_find(a) for a in fg0]
    counts: dict[int, int] = {}
    for r in face_roots:
        counts[r] = counts.get(r, 0) + 1
    best_root = max(counts, key=counts.get)
    keep_mask = np.array([r == best_root for r in face_roots], dtype=bool)
    f_kept = faces[keep_mask]
    uniq_v, inv = np.unique(f_kept.ravel(), return_inverse=True)
    return (
        verts[uniq_v].copy(),
        inv.reshape(-1, 3).astype(np.int64),
        uv[uniq_v].copy(),
        (sem[uniq_v].copy() if sem is not None else None),
    )


def _compute_canonical_basis_and_pupils(
    raw_verts: np.ndarray,
    refined: dict,
    cams_by_stem: dict,
    anchors: dict,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute canonical right-handed rotation (+X=anatomical L, +Y=up, +Z=front) and 3D pupils."""
    ref_stem = anchors["ref_stem"]
    R_ref = np.array(refined[ref_stem]["R_refined"], dtype=np.float64)
    t_ref = np.array(refined[ref_stem]["t_refined"], dtype=np.float64)
    C_ref = -R_ref.T @ t_ref

    ups = [-np.array(v["R_refined"], dtype=np.float64).T @ np.array([0.0, 1.0, 0.0]) for v in refined.values()]
    up_vec = np.mean(ups, axis=0)
    up_vec /= np.linalg.norm(up_vec)

    to_cam = C_ref - raw_verts.mean(axis=0)
    approx_fwd = to_cam - np.dot(to_cam, up_vec) * up_vec
    approx_fwd /= np.linalg.norm(approx_fwd)
    approx_right = np.cross(up_vec, approx_fwd)
    approx_right /= np.linalg.norm(approx_right)

    rc = cams_by_stem[ref_stem]
    fx, fy, W, H = float(rc["fx"]), float(rc["fy"]), float(rc["width"]), float(rc["height"])
    cx, cy = W * 0.5, H * 0.5
    Xc = raw_verts @ R_ref.T + t_ref
    z = Xc[:, 2]
    u = fx * Xc[:, 0] / np.maximum(z, 0.2) + cx
    v = fy * Xc[:, 1] / np.maximum(z, 0.2) + cy
    uR, vR = anchors["pupils"]["EyeR"]
    uL, vL = anchors["pupils"]["EyeL"]

    def _pick_pupil(upx: float, vpx: float) -> np.ndarray:
        for rad_px in (12.0, 22.0, 38.0):
            m = (z > 0.2) & (((u - upx) ** 2 + (v - vpx) ** 2) <= rad_px * rad_px)
            if np.any(m):
                pts = raw_verts[m]
                zs = z[m]
                return pts[int(np.argmin(zs))]
        raise RuntimeError(f"无法在扫描头模上反投影定位瞳孔 ({upx}, {vpx})")

    pR_raw = _pick_pupil(float(uR), float(vR))
    pL_raw = _pick_pupil(float(uL), float(vL))

    lr_raw = pL_raw - pR_raw
    right_vec = lr_raw - np.dot(lr_raw, up_vec) * up_vec
    if float(np.linalg.norm(right_vec)) < 1e-6:
        right_vec = approx_right
    else:
        right_vec /= np.linalg.norm(right_vec)
    fwd_vec = np.cross(right_vec, up_vec)
    fwd_vec /= np.linalg.norm(fwd_vec)
    if float(np.dot(fwd_vec, approx_fwd)) < 0.0:
        fwd_vec = -fwd_vec
        right_vec = -right_vec

    R_canon = np.stack([right_vec, up_vec, fwd_vec], axis=0)
    pR_c = R_canon @ pR_raw
    pL_c = R_canon @ pL_raw
    roll_rad = math.atan2(float(pL_c[1] - pR_c[1]), max(float(pL_c[0] - pR_c[0]), 1e-6))
    if abs(roll_rad) < math.radians(15.0):
        c_r, s_r = math.cos(-roll_rad), math.sin(-roll_rad)
        Rz = np.array([[c_r, -s_r, 0.0], [s_r, c_r, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)
        R_canon = Rz @ R_canon
        pR_c = R_canon @ pR_raw
        pL_c = R_canon @ pL_raw
    return R_canon, pR_c, pL_c


def _find_empty_uv_patch(
    uv: np.ndarray,
    faces: np.ndarray,
    tex_h: int,
    tex_w: int,
    patch_px: int = 96,
) -> tuple[int, int] | None:
    """Find an unused (y0, x0) square gutter in UV atlas via 2D integral image."""
    occ = _rasterize_tri_mask(uv, faces, np.ones(len(faces), dtype=bool), tex_h, tex_w)
    occ_pad = _dilate_mask(occ, iters=3).astype(np.int32)
    integ = np.pad(occ_pad, ((1, 0), (1, 0)), mode="constant", constant_values=0).cumsum(axis=0).cumsum(axis=1)
    step = 8
    for y0 in range(4, tex_h - patch_px - 4, step):
        y1 = y0 + patch_px
        xs = np.arange(4, tex_w - patch_px - 4, step)
        x1s = xs + patch_px
        sums = integ[y1, x1s] - integ[y0, x1s] - integ[y1, xs] + integ[y0, xs]
        hits = np.where(sums == 0)[0]
        if len(hits):
            return int(y0), int(xs[int(hits[0])])
    return None


def _close_crown_open_hole_homologous(
    V: np.ndarray,
    faces: np.ndarray,
    uv: np.ndarray,
    albedo_arr: np.ndarray,
    eye_y: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Seal open top crown loop cleanly using homologous dehazed hair sampled from the rim itself."""
    quant = np.rint(V * 1e5).astype(np.int64)
    pos2gid: dict[tuple[int, int, int], int] = {}
    gid2verts: dict[int, list[int]] = defaultdict(list)
    v2gid = np.empty(len(V), dtype=np.int64)
    for vi in range(len(V)):
        key = (int(quant[vi, 0]), int(quant[vi, 1]), int(quant[vi, 2]))
        gid = pos2gid.get(key)
        if gid is None:
            gid = len(pos2gid)
            pos2gid[key] = gid
        v2gid[vi] = gid
        gid2verts[gid].append(vi)

    edge_count: Counter[tuple[int, int]] = Counter()
    for a, b, c in faces:
        for u, v in ((int(a), int(b)), (int(b), int(c)), (int(c), int(a))):
            gu, gv = int(v2gid[u]), int(v2gid[v])
            if gu != gv:
                edge_count[(min(gu, gv), max(gu, gv))] += 1

    top_thresh = eye_y + 0.060
    adj: dict[int, list[int]] = defaultdict(list)
    for (ga, gb), cnt in edge_count.items():
        if cnt != 1:
            continue
        va, vb = gid2verts[ga][0], gid2verts[gb][0]
        if V[va, 1] > top_thresh and V[vb, 1] > top_thresh:
            adj[ga].append(gb)
            adj[gb].append(ga)

    if not adj:
        return V, faces, uv, albedo_arr

    visited_edges: set[tuple[int, int]] = set()
    loops: list[list[int]] = []
    for start in list(adj.keys()):
        for nxt in adj[start]:
            ek = (min(start, nxt), max(start, nxt))
            if ek in visited_edges:
                continue
            loop = [start]
            cur, prev = nxt, start
            visited_edges.add(ek)
            while True:
                loop.append(cur)
                cand = [nb for nb in adj[cur] if nb != prev and (min(cur, nb), max(cur, nb)) not in visited_edges]
                if not cand:
                    break
                step = cand[0]
                visited_edges.add((min(cur, step), max(cur, step)))
                prev, cur = cur, step
                if cur == start:
                    break
            if len(loop) >= 6:
                loops.append(loop)

    if not loops:
        return V, faces, uv, albedo_arr

    th, tw = albedo_arr.shape[:2]
    albedo_out = albedo_arr.copy()

    # Sample homologous dehazed hair right from the upper crown border loop (identical contrast/black level)
    all_loop_idx = [gid2verts[g][0] for loop in loops for g in loop]
    loop_uv = uv[all_loop_idx]
    tx_l = np.clip(np.rint(loop_uv[:, 0] * (tw - 1)).astype(int), 0, tw - 1)
    ty_l = np.clip(np.rint((1.0 - loop_uv[:, 1]) * (th - 1)).astype(int), 0, th - 1)
    loop_cols = albedo_out[ty_l, tx_l]
    loop_lum = loop_cols.mean(axis=1)
    loop_dark = loop_cols[(loop_lum > 8.0) & (loop_lum < 105.0)]
    ring_col_med = np.percentile(loop_dark, 58, axis=0) if len(loop_dark) > 10 else np.array([46.0, 46.0, 49.0])
    ring_col_std = np.clip(np.std(loop_dark, axis=0), 2.5, 8.5) if len(loop_dark) > 10 else np.array([4.5, 4.5, 4.5])

    patch_px = 96
    empty_loc = _find_empty_uv_patch(uv, faces, th, tw, patch_px=patch_px)
    if empty_loc is not None:
        py0, px0 = empty_loc
        yy, xx = np.mgrid[0:patch_px, 0:patch_px]
        cx_p, cy_p = patch_px * 0.5, patch_px * 0.5
        rad_n = np.clip(np.sqrt(((xx - cx_p) / (patch_px * 0.5)) ** 2 + ((yy - cy_p) / (patch_px * 0.5)) ** 2), 0.0, 1.0)
        rng = np.random.default_rng(17)
        # Subtle organic hair waves & soft crown swirl shading matching boundary rim tone 1:1
        strand = np.sin(xx * 0.35 + yy * 0.28) * 3.5 + np.cos(xx * 0.16 - yy * 0.42) * 2.5
        noise = rng.normal(0.0, 1.0, (patch_px, patch_px, 3)) * (ring_col_std[None, None, :] * 0.50)
        shade = 1.0 - 0.10 * (1.0 - rad_n[:, :, None] ** 2)
        tile = np.clip((ring_col_med[None, None, :] + strand[:, :, None] + noise) * shade, 0.0, 255.0)
        albedo_out[py0:py0 + patch_px, px0:px0 + patch_px] = tile
        hair_uv_center = np.array([(px0 + patch_px * 0.5) / tw, 1.0 - (py0 + patch_px * 0.5) / th], dtype=np.float64)
        hair_uv_rad = (patch_px * 0.42) / float(tw)
    else:
        hair_cand = (V[:, 1] >= eye_y + 0.035) & (V[:, 1] <= eye_y + 0.095)
        uv_pool = uv[hair_cand]
        hair_uv_center = np.median(uv_pool, axis=0) if len(uv_pool) else np.array([0.5, 0.5])
        hair_uv_rad = 0.010

    V_list = [V]
    uv_list = [uv]
    new_faces: list[list[int]] = []
    v_offset = len(V)

    for loop in loops:
        rep_pts = np.array([V[gid2verts[g][0]] for g in loop], dtype=np.float64)
        cx = float(rep_pts[:, 0].mean())
        cz = float(rep_pts[:, 2].mean())
        y_mean = float(rep_pts[:, 1].mean())
        apex = np.array([cx, y_mean + 0.022, cz], dtype=np.float64)

        ordered_pairs: list[tuple[int, int, bool]] = []
        for idx_l in range(len(loop)):
            g0 = loop[idx_l]
            g1 = loop[(idx_l + 1) % len(loop)]
            p0 = V[gid2verts[g0][0]]
            p1 = V[gid2verts[g1][0]]
            cr_y = (p1[2] - p0[2]) * (apex[0] - p0[0]) - (p1[0] - p0[0]) * (apex[2] - p0[2])
            ordered_pairs.append((g0, g1, cr_y >= 0.0))

        n_pts = len(loop)
        ring_fracs = (0.30, 0.62, 0.87)
        ring_starts: list[int] = []

        outer_uvs = np.empty((n_pts, 2), dtype=np.float64)
        for i in range(n_pts):
            ang = math.atan2(float(rep_pts[i, 2] - cz), float(rep_pts[i, 0] - cx))
            outer_uvs[i] = hair_uv_center + np.array([math.cos(ang), math.sin(ang)]) * hair_uv_rad
        ring_starts.append(v_offset)
        V_list.append(rep_pts.copy())
        uv_list.append(outer_uvs)
        v_offset += n_pts

        for rf in ring_fracs:
            pts_r = rep_pts * (1.0 - rf) + apex[None, :] * rf
            pts_r[:, 1] = rep_pts[:, 1] + (apex[1] - rep_pts[:, 1]) * math.sin(rf * math.pi * 0.5)
            uvs_r = np.empty((n_pts, 2), dtype=np.float64)
            for i in range(n_pts):
                ang = math.atan2(float(rep_pts[i, 2] - cz), float(rep_pts[i, 0] - cx))
                uvs_r[i] = hair_uv_center + np.array([math.cos(ang), math.sin(ang)]) * (hair_uv_rad * (1.0 - rf))
            ring_starts.append(v_offset)
            V_list.append(pts_r)
            uv_list.append(uvs_r)
            v_offset += n_pts

        apex_idx = v_offset
        V_list.append(apex[None, :])
        uv_list.append(hair_uv_center[None, :])
        v_offset += 1

        for i in range(n_pts):
            j = (i + 1) % n_pts
            flip_ccw = ordered_pairs[i][2]
            for r_k in range(len(ring_starts) - 1):
                a0, a1 = ring_starts[r_k] + i, ring_starts[r_k] + j
                b0, b1 = ring_starts[r_k + 1] + i, ring_starts[r_k + 1] + j
                if flip_ccw:
                    new_faces.append([a0, a1, b1])
                    new_faces.append([a0, b1, b0])
                else:
                    new_faces.append([a1, a0, b0])
                    new_faces.append([a1, b0, b1])
            t0, t1 = ring_starts[-1] + i, ring_starts[-1] + j
            if flip_ccw:
                new_faces.append([t0, t1, apex_idx])
            else:
                new_faces.append([t1, t0, apex_idx])

    V_out = np.concatenate(V_list, axis=0)
    uv_out = np.concatenate(uv_list, axis=0)
    F_out = np.concatenate([faces, np.array(new_faces, dtype=np.int64)], axis=0)
    return V_out, F_out, uv_out, albedo_out


def _extract_polar_ring_pts(verts: np.ndarray, faces: np.ndarray, y_target: float) -> tuple[np.ndarray, float, float]:
    """Extract unique 3D boundary ring points around y_target sorted monotonically around its own centroid."""
    quant = np.rint(verts * 1e5).astype(np.int64)
    pos2gid: dict[tuple[int, int, int], int] = {}
    gid2v: dict[int, int] = {}
    v2gid = np.empty(len(verts), dtype=np.int64)
    for vi in range(len(verts)):
        k = (int(quant[vi, 0]), int(quant[vi, 1]), int(quant[vi, 2]))
        gid = pos2gid.get(k)
        if gid is None:
            gid = len(pos2gid)
            pos2gid[k] = gid
            gid2v[gid] = vi
        v2gid[vi] = gid

    ec: Counter[tuple[int, int]] = Counter()
    for a, b, c in faces:
        for u, v in ((int(a), int(b)), (int(b), int(c)), (int(c), int(a))):
            gu, gv = int(v2gid[u]), int(v2gid[v])
            if gu != gv:
                ec[(min(gu, gv), max(gu, gv))] += 1

    ring_gids: set[int] = set()
    for (ga, gb), cnt in ec.items():
        if cnt != 1:
            continue
        va, vb = gid2v[ga], gid2v[gb]
        if abs(verts[va, 1] - y_target) < 3e-3 and abs(verts[vb, 1] - y_target) < 3e-3:
            ring_gids.add(ga)
            ring_gids.add(gb)

    pts = np.array([verts[gid2v[g]] for g in ring_gids], dtype=np.float64)
    if len(pts) < 6:
        raise RuntimeError(f"颈部剖切边环点数不足 ({len(pts)}) at y={y_target:.4f}")
    cx = float(pts[:, 0].mean())
    cz = float(pts[:, 2].mean())
    ang = np.arctan2(pts[:, 2] - cz, pts[:, 0] - cx)
    return pts[np.argsort(ang)], cx, cz


def _resample_ring_by_angle(pts: np.ndarray, cx: float, cz: float, n_out: int) -> np.ndarray:
    """Linearly resample closed polar-ordered ring onto n_out uniform angles in [-pi, pi)."""
    ang = np.arctan2(pts[:, 2] - cz, pts[:, 0] - cx)
    ang_ext = np.concatenate([ang - 2.0 * math.pi, ang, ang + 2.0 * math.pi])
    pts_ext = np.concatenate([pts, pts, pts], axis=0)
    theta_q = np.linspace(-math.pi, math.pi, n_out, endpoint=False)
    out = np.empty((n_out, 3), dtype=np.float64)
    for col in range(3):
        out[:, col] = np.interp(theta_q, ang_ext, pts_ext[:, col])
    return out


def _stitch_polar_rings_same_center(
    pts_lo: np.ndarray,
    idx_lo_base: int,
    pts_hi: np.ndarray,
    idx_hi_base: int,
    cx_lo: float,
    cz_lo: float,
    cx_hi: float,
    cz_hi: float,
) -> list[list[int]]:
    """Outward-oriented cyclical zipper triangulation between two polar-sorted rings using own centers."""
    na, nb = len(pts_lo), len(pts_hi)
    aa = np.arctan2(pts_lo[:, 2] - cz_lo, pts_lo[:, 0] - cx_lo)
    ab = np.arctan2(pts_hi[:, 2] - cz_hi, pts_hi[:, 0] - cx_hi)
    aa_u = np.concatenate([aa, [aa[0] + 2.0 * math.pi]])
    ab_u = np.concatenate([ab, [ab[0] + 2.0 * math.pi]])

    tris: list[list[int]] = []
    i = j = 0
    while i < na or j < nb:
        vi0 = idx_lo_base + (i % na)
        vj0 = idx_hi_base + (j % nb)
        if i == na:
            vj1 = idx_hi_base + ((j + 1) % nb)
            tris.append([vi0, vj0, vj1])
            j += 1
        elif j == nb:
            vi1 = idx_lo_base + ((i + 1) % na)
            tris.append([vi0, vj0, vi1])
            i += 1
        elif aa_u[i + 1] <= ab_u[j + 1]:
            vi1 = idx_lo_base + ((i + 1) % na)
            tris.append([vi0, vj0, vi1])
            i += 1
        else:
            vj1 = idx_hi_base + ((j + 1) % nb)
            tris.append([vi0, vj0, vj1])
            j += 1
    return tris


def _build_seamless_neck_bridge(
    V_body: np.ndarray,
    F_body: np.ndarray,
    V_head: np.ndarray,
    y_body_top: float,
    y_head_bot: float,
    F_head: np.ndarray,
    n_rings: int = 6,
    n_samples: int = 96,
) -> tuple[np.ndarray, np.ndarray]:
    """Loft a 360-deg watertight 3D neck cylinder with zero flat dy=0 shelves."""
    ring_b, cx_b, cz_b = _extract_polar_ring_pts(V_body, F_body, y_body_top)
    ring_h, cx_h, cz_h = _extract_polar_ring_pts(V_head, F_head, y_head_bot)

    b_res = _resample_ring_by_angle(ring_b, cx_b, cz_b, n_samples)
    h_res = _resample_ring_by_angle(ring_h, cx_h, cz_h, n_samples)

    verts_add: list[np.ndarray] = [ring_b]
    b_base = len(V_body)
    cursor = b_base + len(ring_b)

    bridge_faces: list[list[int]] = []
    # Intermediate rings ONLY for t in (0, 1) so every ring step has strictly positive dy (no dy=0 shelves!)
    inter_bases: list[tuple[np.ndarray, int, float, float]] = []
    for k in range(1, n_rings):
        t = k / float(n_rings)
        s = t * t * (3.0 - 2.0 * t)
        pts_k = (1.0 - s) * b_res + s * h_res
        pts_k[:, 1] = (1.0 - t) * y_body_top + t * y_head_bot
        cx_k = float(pts_k[:, 0].mean())
        cz_k = float(pts_k[:, 2].mean())
        verts_add.append(pts_k)
        inter_bases.append((pts_k, cursor, cx_k, cz_k))
        cursor += n_samples

    first_pts, first_base, first_cx, first_cz = inter_bases[0]
    bridge_faces.extend(_stitch_polar_rings_same_center(ring_b, b_base, first_pts, first_base, cx_b, cz_b, first_cx, first_cz))

    for k in range(len(inter_bases) - 1):
        _, a_base, _, _ = inter_bases[k]
        _, b_base_i, _, _ = inter_bases[k + 1]
        for m in range(n_samples):
            mn = (m + 1) % n_samples
            a0, a1 = a_base + m, a_base + mn
            b0, b1 = b_base_i + m, b_base_i + mn
            bridge_faces.append([a0, b0, a1])
            bridge_faces.append([a1, b0, b1])

    last_pts, last_base, last_cx, last_cz = inter_bases[-1]
    h_base = cursor
    verts_add.append(ring_h)
    bridge_faces.extend(_stitch_polar_rings_same_center(last_pts, last_base, ring_h, h_base, last_cx, last_cz, cx_h, cz_h))

    V_merged = np.vstack([V_body] + verts_add)
    F_bridge = np.array(bridge_faces, dtype=np.int64)
    # Guarantee every bridge triangle points outward radially from neck centerline
    c_mid = np.array([0.5 * (cx_b + cx_h), 0.5 * (y_body_top + y_head_bot), 0.5 * (cz_b + cz_h)])
    p0, p1, p2 = V_merged[F_bridge[:, 0]], V_merged[F_bridge[:, 1]], V_merged[F_bridge[:, 2]]
    fn_b = np.cross(p1 - p0, p2 - p0)
    rad_b = (p0 + p1 + p2) / 3.0 - c_mid[None, :]
    rad_b[:, 1] = 0.0
    inv_b = np.sum(fn_b * rad_b, axis=1) < 0.0
    if np.any(inv_b):
        F_bridge[inv_b] = F_bridge[inv_b][:, [0, 2, 1]]
    F_merged = np.vstack([F_body, F_bridge])
    return V_merged, F_merged


def generate_realistic_4k_body_texture(
    joints: np.ndarray,
    height_m: float,
    skin_rgb: np.ndarray,
    tex_size: int = 4096,
) -> Image.Image:
    """Paint a clean 4K PBR body skin + briefs + sneakers map matched identically to dehazed facial skin."""
    W = H = tex_size
    x_half = 0.65
    y_max = height_m

    px = np.arange(W, dtype=np.float64) + 0.5
    py = np.arange(H, dtype=np.float64) + 0.5
    u_grid, py_grid = np.meshgrid(px / W, py / H)
    v_grid = 1.0 - py_grid
    y_world = ((v_grid - 0.02) / 0.96) * y_max
    is_front_half = u_grid < 0.50
    x_world = np.where(
        is_front_half,
        ((u_grid - 0.25) / 0.46) * (2.0 * x_half),
        -((u_grid - 0.75) / 0.46) * (2.0 * x_half),
    )

    rng = np.random.default_rng(77)
    grain = rng.normal(0.0, 1.5, size=(H, W, 1))
    neck_y = float(joints[12, 1])
    pelvis_y = float(joints[0, 1])
    lhip_y = float(joints[1, 1])
    chest_y = neck_y - 0.145

    img = np.empty((H, W, 3), dtype=np.float64)
    img[:, :, :] = skin_rgb[None, None, :] + grain

    # Subtle clavicle, chest & dorsal anatomy shading matched cleanly across the neck bridge
    clav_band = np.exp(-((y_world - (neck_y - 0.015)) / 0.030) ** 2) * (np.abs(x_world) < 0.13)
    img -= is_front_half[:, :, None] * clav_band[:, :, None] * np.array([8.5, 8.0, 7.5])

    pect_curve = np.exp(-((y_world - (chest_y - 0.045)) / 0.022) ** 2) * np.clip(1.0 - (np.abs(x_world) / 0.14) ** 2, 0.0, 1.0)
    sternum_mid = np.exp(-(x_world / 0.020) ** 2) * np.exp(-((y_world - (chest_y - 0.015)) / 0.065) ** 2)
    img -= is_front_half[:, :, None] * (pect_curve * 6.0 + sternum_mid * 4.5)[:, :, None]

    spine_groove = np.exp(-(x_world / 0.022) ** 2) * np.exp(-((y_world - 0.5 * (neck_y + pelvis_y)) / 0.16) ** 2)
    img -= (~is_front_half)[:, :, None] * spine_groove[:, :, None] * 6.0

    side_ao = np.clip((np.abs(x_world) - 0.14) / 0.45, 0.0, 1.0) * 3.0
    img -= side_ao[:, :, None]

    brief_top = pelvis_y + 0.035
    brief_bot = lhip_y - 0.095
    in_brief = (y_world <= brief_top) & (y_world >= brief_bot) & (np.abs(x_world) < 0.23)
    img[in_brief] = np.array([34.0, 40.0, 52.0]) + grain[in_brief] * 0.55

    in_shoe = (y_world <= 0.088) & (np.abs(x_world) < 0.28)
    img[in_shoe] = np.array([220.0, 222.0, 226.0]) + grain[in_shoe] * 0.55
    in_sole = (y_world <= 0.022) & (np.abs(x_world) < 0.28)
    img[in_sole] = np.array([150.0, 128.0, 104.0])

    wb = (np.abs(y_world - brief_top) < 0.008) & (np.abs(x_world) < 0.21)
    img[wb] = np.array([48.0, 56.0, 72.0])
    return Image.fromarray(np.clip(img, 0.0, 255.0).astype(np.uint8), mode="RGB")


def _compute_smooth_normals(verts: np.ndarray, faces: np.ndarray) -> np.ndarray:
    vn = np.zeros_like(verts, dtype=np.float64)
    p0, p1, p2 = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    fn = np.cross(p1 - p0, p2 - p0)
    for k in range(3):
        np.add.at(vn, faces[:, k], fn)
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
    return vn


def graft_v9_head_onto_smplx_body(
    scanned_head_dir: Path,
    body_verts: np.ndarray,
    body_faces: np.ndarray,
    joints: np.ndarray,
    height_m: float,
    build_front_back_uv_mesh_fn: Callable[[np.ndarray, np.ndarray, trimesh.visual.material.PBRMaterial, float, float], trimesh.Trimesh],
    body_tex_size: int = 4096,
    crown_photo_path: Path | None = None,  # Kept in signature for compatibility; homologous crown texture preferred
) -> tuple[trimesh.Trimesh, trimesh.Trimesh, dict]:
    """Align, dehaze, AI-clip, crown-seal, and topologically bridge the V9 2DGS head onto SMPL-X A-pose body."""
    _ = crown_photo_path
    head_glb = scanned_head_dir / "final" / "head-textured.glb"
    poses_path = scanned_head_dir / "2dgs_out" / "refined_poses.json"
    cams_path = scanned_head_dir / "2dgs_out" / "cameras.json"
    anchors_path = scanned_head_dir / "priors" / "auto_anchors.json"
    for req in (head_glb, poses_path, cams_path, anchors_path):
        if not req.is_file():
            raise FileNotFoundError(f"缺少 V9 扫描头所需文件: {req}")

    tm_raw = trimesh.load(str(head_glb), force="mesh", process=False)
    V_raw = np.asarray(tm_raw.vertices, dtype=np.float64)
    F_raw = np.asarray(tm_raw.faces, dtype=np.int64)
    uv_raw = np.asarray(tm_raw.visual.uv, dtype=np.float64)
    mat_raw = tm_raw.visual.material
    albedo_raw = np.asarray(mat_raw.baseColorTexture.convert("RGB"), dtype=np.float64)
    albedo_arr = _dehaze_and_restore_albedo(albedo_raw)
    normal_arr = (
        np.asarray(mat_raw.normalTexture.convert("RGB"), dtype=np.float64)
        if getattr(mat_raw, "normalTexture", None) is not None
        else None
    )

    sem_raw = _map_ai_vertex_semantics(scanned_head_dir, V_raw)

    refined = json.loads(poses_path.read_text(encoding="utf-8"))
    cams_list = json.loads(cams_path.read_text(encoding="utf-8"))
    cams_by_stem = {c["img_name"].rsplit(".", 1)[0]: c for c in cams_list}
    anchors = json.loads(anchors_path.read_text(encoding="utf-8"))

    # 1) Canonicalize axes (+X=left, +Y=up, +Z=front), scale to 1:7.4 proportion, and upright-pitch back
    R_canon, pR_c, pL_c = _compute_canonical_basis_and_pupils(V_raw, refined, cams_by_stem, anchors)
    V_c = V_raw @ R_canon.T
    ipd_scan = max(float(np.linalg.norm(pL_c - pR_c)), 1e-6)
    eye_mid_smplx = 0.5 * (joints[23] + joints[24])
    ipd_smplx = float(np.linalg.norm(joints[23] - joints[24]))
    scale_to_m = min(ipd_smplx / ipd_scan, 0.268)

    eye_mid_c = 0.5 * (pR_c + pL_c)
    V_m = (V_c - eye_mid_c[None, :]) * scale_to_m

    skull_pre = np.median(V_m[(V_m[:, 1] > -0.02) & (V_m[:, 1] < 0.09)], axis=0)
    neck_pre = np.median(V_m[(V_m[:, 1] > -0.15) & (V_m[:, 1] < -0.11)], axis=0)
    tilt_before = math.degrees(math.atan2(float(skull_pre[2] - neck_pre[2]), max(float(skull_pre[1] - neck_pre[1]), 1e-6)))

    pivot = neck_pre.copy()
    tilt_back_deg = 10.5
    c_t = math.cos(math.radians(tilt_back_deg))
    s_t = math.sin(math.radians(tilt_back_deg))
    dy_p = V_m[:, 1] - pivot[1]
    dz_p = V_m[:, 2] - pivot[2]
    V_m[:, 1] = pivot[1] + dy_p * c_t + dz_p * s_t
    V_m[:, 2] = pivot[2] - dy_p * s_t + dz_p * c_t

    skull_post = np.median(V_m[(V_m[:, 1] > -0.02) & (V_m[:, 1] < 0.09)], axis=0)
    neck_post = np.median(V_m[(V_m[:, 1] > -0.15) & (V_m[:, 1] < -0.11)], axis=0)
    tilt_after = math.degrees(math.atan2(float(skull_post[2] - neck_post[2]), max(float(skull_post[1] - neck_post[1]), 1e-6)))
    if tilt_after > tilt_before - 5.0:
        raise RuntimeError(f"俯仰回正方向异常: tilt_before={tilt_before:.2f}, tilt_after={tilt_after:.2f}")

    # Center bare neck symmetrically on X=0 (eliminates lateral posture shift relative to collarbone center)
    smplx_neck_y = float(joints[12, 1])  # ~1.3806
    smplx_neck_band = body_verts[(body_verts[:, 1] >= smplx_neck_y + 0.03) & (body_verts[:, 1] <= smplx_neck_y + 0.06) & (np.abs(body_verts[:, 0]) < 0.085)]
    smplx_neck_cx = 0.0
    smplx_neck_cz = float(np.median(smplx_neck_band[:, 2])) if len(smplx_neck_band) else -0.020

    eye_y_target = float(eye_mid_smplx[1]) - 0.005
    neck_skin_x_mask = (V_m[:, 1] >= -0.145) & (V_m[:, 1] <= -0.105)
    if sem_raw is not None:
        m_ns = neck_skin_x_mask & (sem_raw == 1)
        if int(m_ns.sum()) > 20:
            neck_skin_x_mask = m_ns
    neck_skin_cx = float(0.5 * (V_m[neck_skin_x_mask, 0].min() + V_m[neck_skin_x_mask, 0].max())) if np.any(neck_skin_x_mask) else 0.0

    shift = np.array([
        -neck_skin_cx,
        eye_y_target,
        smplx_neck_cz - float(neck_post[2]),
    ], dtype=np.float64)
    V_smplx = V_m + shift[None, :]

    # 2) Clean mid-neck cut strictly above black T-shirt collar + homologous crown closure
    y_head_bot = float(smplx_neck_y + 0.074)  # ~1.455m clean bare neck cylinder
    if sem_raw is not None:
        clothes_below = V_smplx[(sem_raw == 0) & (V_smplx[:, 1] < eye_y_target - 0.10)]
        if len(clothes_below) > 30:
            ai_collar_y = float(np.percentile(clothes_below[:, 1], 93))
            y_head_bot = float(np.clip(max(y_head_bot, ai_collar_y + 0.008), smplx_neck_y + 0.068, smplx_neck_y + 0.082))

    V_clip, F_clip, uv_clip, sem_clip = _clip_mesh_y_plane(V_smplx, F_raw, uv_raw, y_head_bot, keep_above=True, sem=sem_raw)
    V_clip, F_clip, uv_clip, sem_clip = _keep_largest_component(V_clip, F_clip, uv_clip, sem_clip)

    y_top_clip = eye_y_target + 0.101
    V_comp, F_comp, uv_comp, sem_comp = _clip_mesh_y_plane(V_clip, F_clip, uv_clip, y_top_clip, keep_above=False, sem=sem_clip)
    V_comp, F_comp, uv_comp, sem_comp = _keep_largest_component(V_comp, F_comp, uv_comp, sem_comp)

    V_comp, F_comp, uv_comp, albedo_arr = _close_crown_open_hole_homologous(
        V_comp, F_comp, uv_comp, albedo_arr, eye_y=eye_y_target,
    )

    # 3) Sample clear dehazed lit facial cheek skin RGB (using AI sem==1 facial mask)
    th, tw = albedo_arr.shape[:2]
    z_face_thresh = float(np.percentile(V_comp[V_comp[:, 1] > y_head_bot + 0.04, 2], 70))
    skin_v_sel = (
        (V_comp[:, 1] >= eye_y_target - 0.105)
        & (V_comp[:, 1] <= eye_y_target - 0.015)
        & (np.abs(V_comp[:, 0]) < 0.055)
        & (V_comp[:, 2] >= z_face_thresh)
    )
    if sem_comp is not None and len(sem_comp) == len(V_comp):
        ai_skin_v = skin_v_sel & (sem_comp == 1)
        if int(ai_skin_v.sum()) > 30:
            skin_v_sel = ai_skin_v
    tx_s = np.clip(np.rint(uv_comp[skin_v_sel, 0] * (tw - 1)).astype(int), 0, tw - 1)
    ty_s = np.clip(np.rint((1.0 - uv_comp[skin_v_sel, 1]) * (th - 1)).astype(int), 0, th - 1)
    face_cols = albedo_arr[ty_s, tx_s]
    warm_skin = (face_cols[:, 0] > face_cols[:, 2] + 8.0) & (face_cols.mean(axis=1) > 105.0) & (face_cols.mean(axis=1) < 238.0)
    sampled_cols = face_cols[warm_skin] if int(warm_skin.sum()) > 20 else face_cols
    if len(sampled_cols) > 15:
        lum_s = sampled_cols.mean(axis=1)
        sel = (lum_s >= np.percentile(lum_s, 60)) & (lum_s <= np.percentile(lum_s, 88))
        sampled_skin_rgb = np.median(sampled_cols[sel if np.any(sel) else slice(None)], axis=0)
    else:
        sampled_skin_rgb = np.array([190.0, 154.0, 128.0], dtype=np.float64)

    # 4) Clip SMPL-X on clean neck base (y_body_top = neck_y + 0.046m) & loft 2.8cm smooth bridge up to y_head_bot
    y_body_top = float(smplx_neck_y + 0.046)
    if y_head_bot <= y_body_top + 0.012:
        y_head_bot = y_body_top + 0.015
    dummy_uv = np.zeros((len(body_verts), 2), dtype=np.float64)
    V_btrim, F_btrim, _, _ = _clip_mesh_y_plane(body_verts, body_faces, dummy_uv, y_body_top, keep_above=False)
    V_body_bridged, F_body_bridged = _build_seamless_neck_bridge(
        V_btrim, F_btrim, V_comp, y_body_top, y_head_bot, F_head=F_comp,
    )

    # Harmonize lowest 1.8 cm front/side neck rim on dehazed head albedo toward sampled_skin_rgb
    tri_rim = (V_comp[F_comp, 1].min(axis=1) < y_head_bot + 0.018) & (V_comp[F_comp, 2].mean(axis=1) > smplx_neck_cz - 0.035)
    if np.any(tri_rim):
        rim_mask = _rasterize_tri_mask(uv_comp, F_comp, tri_rim, th, tw)
        rim_a = np.clip(_blur_2d(_dilate_mask(rim_mask, 3).astype(np.float64), iters=3), 0.0, 1.0) * 0.85
        albedo_arr = np.clip(albedo_arr * (1.0 - rim_a[:, :, None]) + sampled_skin_rgb[None, None, :] * rim_a[:, :, None], 0.0, 255.0)

    # 5) Build 4K body+bridge mesh & V9 head mesh with unified cross-seam smooth vertex normals
    body_tex_4k = generate_realistic_4k_body_texture(joints, height_m, sampled_skin_rgb, tex_size=body_tex_size)
    body_mat = trimesh.visual.material.PBRMaterial(
        name="person_body_4k_mat",
        baseColorTexture=body_tex_4k,
        baseColorFactor=[1.0, 1.0, 1.0, 1.0],
        roughnessFactor=0.80,
        metallicFactor=0.0,
        doubleSided=True,
    )
    body_bridged_mesh = build_front_back_uv_mesh_fn(V_body_bridged, F_body_bridged, body_mat, 0.65, height_m)

    head_normals = _compute_smooth_normals(V_comp, F_comp)
    # Match shared y_head_bot seam ring normals between bridged body & V9 head for invisible shading join
    bv = body_bridged_mesh.vertices
    bvn = np.array(body_bridged_mesh._cache["vertex_normals"], dtype=np.float64, copy=True)
    b_seam_m = np.abs(bv[:, 1] - y_head_bot) < 2e-3
    h_seam_m = np.abs(V_comp[:, 1] - y_head_bot) < 2e-3
    if np.any(b_seam_m) and np.any(h_seam_m):
        b_pts_s = bv[b_seam_m]
        b_n_s = bvn[b_seam_m]
        h_idx_s = np.nonzero(h_seam_m)[0]
        h_pts_s = V_comp[h_idx_s]
        d2_s = np.sum((h_pts_s[:, None, :] - b_pts_s[None, :, :]) ** 2, axis=2)
        nn_b = np.argmin(d2_s, axis=1)
        avg_n = head_normals[h_idx_s] + b_n_s[nn_b]
        avg_n /= np.maximum(np.linalg.norm(avg_n, axis=1, keepdims=True), 1e-12)
        head_normals[h_idx_s] = avg_n
        d2_hb = np.sum((b_pts_s[:, None, :] - h_pts_s[None, :, :]) ** 2, axis=2)
        bvn[b_seam_m] = avg_n[np.argmin(d2_hb, axis=1)]
        body_bridged_mesh._cache["vertex_normals"] = bvn

    head_albedo_im = Image.fromarray(np.clip(albedo_arr, 0.0, 255.0).astype(np.uint8), mode="RGB")
    head_normal_im = Image.fromarray(np.clip(normal_arr, 0.0, 255.0).astype(np.uint8), mode="RGB") if normal_arr is not None else None
    head_mat = trimesh.visual.material.PBRMaterial(
        name="head_v9_scanned_mat",
        baseColorTexture=head_albedo_im,
        normalTexture=head_normal_im,
        baseColorFactor=[1.0, 1.0, 1.0, 1.0],
        roughnessFactor=0.72,
        metallicFactor=0.0,
        doubleSided=True,
    )
    head_mesh = trimesh.Trimesh(
        vertices=V_comp,
        faces=F_comp,
        vertex_normals=head_normals,
        visual=trimesh.visual.TextureVisuals(uv=uv_comp, material=head_mat),
        process=False,
    )
    head_mesh._cache["vertex_normals"] = head_normals

    meta = {
        "scale_to_m": round(scale_to_m, 6),
        "tilt_before_deg": round(tilt_before, 2),
        "tilt_after_deg": round(tilt_after, 2),
        "y_body_top_m": round(y_body_top, 4),
        "y_head_bot_m": round(y_head_bot, 4),
        "head_top_y_m": round(float(V_comp[:, 1].max()), 4),
        "sampled_skin_rgb": [round(float(x), 1) for x in sampled_skin_rgb],
        "head_vertices": int(len(V_comp)),
        "head_faces": int(len(F_comp)),
        "body_tex_size": int(body_tex_size),
    }
    print(
        f"   V9 graft pitch: {tilt_before:.1f}deg -> {tilt_after:.1f}deg, scale={scale_to_m:.4f}, "
        f"bridge=[{y_body_top:.3f}m..{y_head_bot:.3f}m], crown={V_comp[:,1].max():.3f}m, skin={meta['sampled_skin_rgb']}"
    )
    return body_bridged_mesh, head_mesh, meta
