"""Optimize a scanned/generated full-body GLB into mobile-ready person-001.glb + 6 pose-matched layered garments."""
from __future__ import annotations

import io
import json
import struct
import sys
import time
from argparse import ArgumentParser
from pathlib import Path

import cv2
import numpy as np
import open3d as o3d
import scipy.sparse as sp
import trimesh
import xatlas
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree
from trimesh.visual.material import PBRMaterial

REPO_ROOT = Path(__file__).resolve().parent.parent
SERVER_TOOLS_DIR = REPO_ROOT / "server" / "tools"
RECON_DIR = REPO_ROOT / "reconstruction"
for _p in (str(SERVER_TOOLS_DIR), str(RECON_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from build_fullbody_layered_avatar import render_ortho_smooth  # noqa: E402
from export_glb_guard import find_extensions, read_glb, strip_file  # noqa: E402


def _compute_tangent_frame(
    verts: np.ndarray, faces: np.ndarray, normals: np.ndarray, uvs: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Compute orthonormal tangent and bitangent vectors per UV vertex."""
    t_acc = np.zeros_like(verts, dtype=np.float64)
    b_acc = np.zeros_like(verts, dtype=np.float64)
    p0, p1, p2 = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    u0, u1, u2 = uvs[faces[:, 0]], uvs[faces[:, 1]], uvs[faces[:, 2]]
    du1, dv1 = u1[:, 0] - u0[:, 0], u1[:, 1] - u0[:, 1]
    du2, dv2 = u2[:, 0] - u0[:, 0], u2[:, 1] - u0[:, 1]
    det = du1 * dv2 - du2 * dv1
    inv_d = np.where(np.abs(det) > 1e-12, 1.0 / np.where(np.abs(det) > 1e-12, det, 1.0), 0.0)[:, None]
    t_tri = (dv2[:, None] * (p1 - p0) - dv1[:, None] * (p2 - p0)) * inv_d
    b_tri = (-du2[:, None] * (p1 - p0) + du1[:, None] * (p2 - p0)) * inv_d
    for j in range(3):
        np.add.at(t_acc, faces[:, j], t_tri)
        np.add.at(b_acc, faces[:, j], b_tri)
    n64 = normals.astype(np.float64)
    t_o = t_acc - np.sum(t_acc * n64, axis=1, keepdims=True) * n64
    t_norm = np.linalg.norm(t_o, axis=1, keepdims=True)
    # Fallback tangent when degenerate UV
    up_fb = np.where(np.abs(n64[:, 1:2]) < 0.9, np.array([[0.0, 1.0, 0.0]]), np.array([[1.0, 0.0, 0.0]]))
    t_fb = np.cross(up_fb, n64)
    t_o = np.where(t_norm > 1e-8, t_o / np.maximum(t_norm, 1e-8), t_fb / np.maximum(np.linalg.norm(t_fb, axis=1, keepdims=True), 1e-8))
    b_len = np.maximum(np.linalg.norm(b_acc, axis=1, keepdims=True), 1e-8)
    handed = np.where(np.sum(np.cross(n64, t_o) * (b_acc / b_len), axis=1) < 0.0, -1.0, 1.0)
    b_o = handed[:, None] * np.cross(n64, t_o)
    b_o /= np.maximum(np.linalg.norm(b_o, axis=1, keepdims=True), 1e-8)
    return t_o.astype(np.float32), b_o.astype(np.float32)


def _dilate_uv_gutters(tex: np.ndarray, valid_mask: np.ndarray, iters: int = 8) -> np.ndarray:
    """Fill UV gutter pixels iteratively to avoid mipmap dark seams."""
    out = tex.copy()
    fld = valid_mask.copy()
    h, w = fld.shape
    for _ in range(iters):
        if fld.all():
            break
        acc = np.zeros_like(out)
        cnt = np.zeros((h, w), dtype=np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy == 0 and dx == 0:
                    continue
                ys_s = slice(max(0, -dy), h - max(0, dy))
                xs_s = slice(max(0, -dx), w - max(0, dx))
                ys_d = slice(max(0, dy), h - max(0, -dy))
                xs_d = slice(max(0, dx), w - max(0, -dx))
                m = fld[ys_s, xs_s]
                acc[ys_d, xs_d][m] += out[ys_s, xs_s][m]
                cnt[ys_d, xs_d][m] += 1.0
        grow = (~fld) & (cnt > 0)
        if not grow.any():
            break
        out[grow] = acc[grow] / cnt[grow, None]
        fld |= grow
    return out


def recompress_glb_albedo_to_jpeg(glb_path: Path, quality: int = 90) -> tuple[int, int]:
    """Recompress embedded baseColor PNG images inside a GLB to glTF 2.0 JPEG (normals remain lossless PNG)."""
    before = glb_path.stat().st_size
    _, _, js, bin_chunk = read_glb(str(glb_path))
    if len(bin_chunk) < 8:
        return before, before
    bin_len, bin_type = struct.unpack_from("<II", bin_chunk, 0)
    if bin_type != 0x004E4942:
        raise ValueError(f"Expected BIN chunk in {glb_path}")
    bin_payload = bin_chunk[8 : 8 + bin_len]

    textures = js.get("textures") or []
    images = js.get("images") or []
    albedo_img_idxs: set[int] = set()
    for mat in js.get("materials") or []:
        pbr = mat.get("pbrMetallicRoughness") or {}
        bc = pbr.get("baseColorTexture")
        if bc is not None and "index" in bc:
            tex_idx = int(bc["index"])
            if 0 <= tex_idx < len(textures) and "source" in textures[tex_idx]:
                albedo_img_idxs.add(int(textures[tex_idx]["source"]))

    bv_to_img: dict[int, dict] = {}
    for img_idx in albedo_img_idxs:
        if 0 <= img_idx < len(images):
            img_obj = images[img_idx]
            if "bufferView" in img_obj:
                bv_to_img[int(img_obj["bufferView"])] = img_obj

    if not bv_to_img:
        return before, before

    new_bin = bytearray()
    for bv_idx, bv in enumerate(js.get("bufferViews") or []):
        old_off = int(bv.get("byteOffset", 0))
        old_len = int(bv["byteLength"])
        chunk_bytes = bin_payload[old_off : old_off + old_len]
        if bv_idx in bv_to_img:
            im = Image.open(io.BytesIO(chunk_bytes)).convert("RGB")
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=int(quality), optimize=True, subsampling=0)
            chunk_bytes = buf.getvalue()
            bv_to_img[bv_idx]["mimeType"] = "image/jpeg"

        pad = (-len(new_bin)) % 4
        if pad:
            new_bin.extend(b"\x00" * pad)
        bv["byteOffset"] = len(new_bin)
        bv["byteLength"] = len(chunk_bytes)
        new_bin.extend(chunk_bytes)

    tail_pad = (-len(new_bin)) % 4
    if tail_pad:
        new_bin.extend(b"\x00" * tail_pad)
    if js.get("buffers"):
        js["buffers"][0]["byteLength"] = len(new_bin)

    json_bytes = json.dumps(js, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    j_pad = (-len(json_bytes)) % 4
    if j_pad:
        json_bytes += b" " * j_pad

    total_len = 12 + 8 + len(json_bytes) + 8 + len(new_bin)
    raw_out = (
        struct.pack("<III", 0x46546C67, 2, total_len)
        + struct.pack("<II", len(json_bytes), 0x4E4F534A)
        + json_bytes
        + struct.pack("<II", len(new_bin), 0x004E4942)
        + bytes(new_bin)
    )
    tmp_path = glb_path.parent / f"_slim_{glb_path.name}"
    tmp_path.write_bytes(raw_out)
    strip_file(str(tmp_path), str(glb_path))
    tmp_path.unlink(missing_ok=True)
    if find_extensions(read_glb(str(glb_path))[2]):
        raise RuntimeError(f"{glb_path.name} 压缩后仍残留禁用 KHR 扩展")
    return before, glb_path.stat().st_size


def _export_clean_glb(
    verts: np.ndarray,
    faces: np.ndarray,
    normals: np.ndarray,
    uvs: np.ndarray,
    albedo_img: Image.Image,
    normal_img: Image.Image | None,
    out_glb: Path,
    mat_name: str,
    roughness: float = 0.82,
    jpeg_quality: int = 90,
) -> None:
    """Export mesh to a clean Filament-safe GLB (stripped of blocked KHR extensions)."""
    mat_kwargs = {
        "name": mat_name,
        "baseColorTexture": albedo_img,
        "baseColorFactor": [1.0, 1.0, 1.0, 1.0],
        "metallicFactor": 0.0,
        "roughnessFactor": float(roughness),
        "doubleSided": True,
    }
    if normal_img is not None:
        mat_kwargs["normalTexture"] = normal_img
    mat = PBRMaterial(**mat_kwargs)
    mesh = trimesh.Trimesh(
        vertices=np.asarray(verts, dtype=np.float32),
        faces=np.asarray(faces, dtype=np.int32),
        vertex_normals=np.asarray(normals, dtype=np.float32),
        visual=trimesh.visual.TextureVisuals(uv=np.asarray(uvs, dtype=np.float32), material=mat),
        process=False,
    )
    raw_path = out_glb.parent / f"_raw_{out_glb.name}"
    mesh.export(str(raw_path))
    strip_file(str(raw_path), str(out_glb))
    raw_path.unlink(missing_ok=True)
    if find_extensions(read_glb(str(out_glb))[2]):
        raise RuntimeError(f"{out_glb.name} 仍残留禁用 KHR 扩展")
    recompress_glb_albedo_to_jpeg(out_glb, quality=jpeg_quality)


def _row_norm_lap(n_verts: int, faces: np.ndarray) -> sp.csr_matrix:
    r = np.concatenate([faces[:, 0], faces[:, 1], faces[:, 1], faces[:, 2], faces[:, 2], faces[:, 0]])
    c = np.concatenate([faces[:, 1], faces[:, 0], faces[:, 2], faces[:, 1], faces[:, 0], faces[:, 2]])
    A = sp.csr_matrix((np.ones(len(r), dtype=np.float64), (r, c)), shape=(n_verts, n_verts))
    A.sum_duplicates()
    A.data[:] = 1.0
    deg = np.maximum(np.asarray(A.sum(axis=1)).ravel(), 1.0)
    return sp.diags(1.0 / deg) @ A


def _cull_internal_shell(verts: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Keep only exterior triangles hit by multi-angle surround rays (removes inner naked body shell)."""
    tm = o3d.t.geometry.TriangleMesh()
    tm.vertex.positions = o3d.core.Tensor(verts.astype(np.float32))
    tm.triangle.indices = o3d.core.Tensor(faces.astype(np.uint32))
    rs = o3d.t.geometry.RaycastingScene()
    rs.add_triangles(tm)

    rays_list = []
    W, H = 400, 620
    xs = np.linspace(-0.42, 0.42, W, dtype=np.float32)
    ys = np.linspace(-0.02, 1.72, H, dtype=np.float32)
    gx, gy = np.meshgrid(xs, ys)
    gx, gy = gx.ravel(), gy.ravel()
    center = np.array([0.0, 0.84, 0.0], dtype=np.float32)

    for deg in range(0, 360, 12):
        rad = np.deg2rad(deg)
        c, s = np.cos(rad), np.sin(rad)
        for pitch in (-0.38, -0.14, 0.0, 0.22, 0.65):
            dir_vec = np.array([-s * np.cos(pitch), -np.sin(pitch), -c * np.cos(pitch)], dtype=np.float32)
            right = np.array([c, 0.0, -s], dtype=np.float32)
            up = np.cross(right, dir_vec)
            up /= np.linalg.norm(up)
            origins = center[None, :] - 2.6 * dir_vec[None, :] + gx[:, None] * right[None, :] + (gy - 0.84)[:, None] * up[None, :]
            dirs = np.broadcast_to(dir_vec[None, :], origins.shape)
            rays_list.append(np.hstack([origins, dirs]))

    # Top-down crown sweep
    xs_t = np.linspace(-0.42, 0.42, 320, dtype=np.float32)
    zs_t = np.linspace(-0.35, 0.35, 320, dtype=np.float32)
    gxt, gzt = np.meshgrid(xs_t, zs_t)
    orig_t = np.column_stack([gxt.ravel(), np.full(gxt.size, 2.2, dtype=np.float32), gzt.ravel()])
    dir_t = np.broadcast_to(np.array([[0.0, -1.0, 0.0]], dtype=np.float32), orig_t.shape)
    rays_list.append(np.hstack([orig_t, dir_t]))

    rays = np.vstack(rays_list).astype(np.float32)
    ans = rs.cast_rays(o3d.core.Tensor(rays))
    tids = ans["primitive_ids"].numpy()
    vis_mask = np.zeros(len(faces), dtype=bool)
    valid_t = tids[tids != o3d.t.geometry.RaycastingScene.INVALID_ID]
    vis_mask[valid_t] = True

    f_vis = faces[vis_mask]
    used, inv = np.unique(f_vis.ravel(), return_inverse=True)
    f_loc = inv.reshape(-1, 3)
    v_loc = verts[used]
    # Keep largest exterior connected component
    ep = np.vstack([f_loc[:, [0, 1]], f_loc[:, [1, 2]], f_loc[:, [2, 0]]])
    adj = sp.csr_matrix(
        (np.ones(len(ep) * 2, dtype=np.float32), (np.concatenate([ep[:, 0], ep[:, 1]]), np.concatenate([ep[:, 1], ep[:, 0]]))),
        shape=(len(v_loc), len(v_loc)),
    )
    n_comp, labels = sp.csgraph.connected_components(adj, directed=False)
    if n_comp > 1:
        top_c = int(np.argmax(np.bincount(labels)))
        keep_f = labels[f_loc[:, 0]] == top_c
        f_loc = f_loc[keep_f]
        u2, inv2 = np.unique(f_loc.ravel(), return_inverse=True)
        f_loc = inv2.reshape(-1, 3)
        v_loc = v_loc[u2]
    return v_loc.astype(np.float32), f_loc.astype(np.uint32)


def _clip_mesh_halfspace(
    verts: np.ndarray,
    faces: np.ndarray,
    normals: np.ndarray,
    uvs: np.ndarray,
    keep_score: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Exact winding-preserving triangle mesh clip along keep_score == 0."""
    s = np.asarray(keep_score, dtype=np.float64)
    s0, s1, s2 = s[faces[:, 0]], s[faces[:, 1]], s[faces[:, 2]]
    k0, k1, k2 = s0 >= 0.0, s1 >= 0.0, s2 >= 0.0
    cnt = k0.astype(np.int32) + k1.astype(np.int32) + k2.astype(np.int32)

    all_in = faces[cnt == 3]
    out_faces = [all_in] if len(all_in) else []

    new_v = []
    new_n = []
    new_uv = []
    edge_cache: dict[tuple[int, int], int] = {}
    base_idx = len(verts)

    def _split_edge(ia: int, ib: int) -> int:
        key = (ia, ib) if ia < ib else (ib, ia)
        if key in edge_cache:
            return edge_cache[key]
        sa, sb = float(s[ia]), float(s[ib])
        denom = sa - sb
        t = 0.5 if abs(denom) < 1e-12 else float(np.clip(sa / denom, 0.0, 1.0))
        v_i = (1.0 - t) * verts[ia] + t * verts[ib]
        n_i = (1.0 - t) * normals[ia] + t * normals[ib]
        n_norm = float(np.linalg.norm(n_i))
        if n_norm > 1e-8:
            n_i = n_i / n_norm
        uv_i = (1.0 - t) * uvs[ia] + t * uvs[ib]
        idx_new = base_idx + len(new_v)
        new_v.append(v_i)
        new_n.append(n_i)
        new_uv.append(uv_i)
        edge_cache[key] = idx_new
        return idx_new

    straddle_1 = np.nonzero(cnt == 1)[0]
    if len(straddle_1):
        tris_1 = []
        for fi in straddle_1:
            a, b, c = int(faces[fi, 0]), int(faces[fi, 1]), int(faces[fi, 2])
            ka, kb, kc = bool(k0[fi]), bool(k1[fi]), bool(k2[fi])
            # Rotate vertices cyclically so 'a' is the single inside vertex (preserves winding)
            if kb:
                a, b, c = b, c, a
            elif kc:
                a, b, c = c, a, b
            ab = _split_edge(a, b)
            ac = _split_edge(a, c)
            tris_1.append([a, ab, ac])
        out_faces.append(np.asarray(tris_1, dtype=np.int32))

    straddle_2 = np.nonzero(cnt == 2)[0]
    if len(straddle_2):
        tris_2 = []
        for fi in straddle_2:
            a, b, c = int(faces[fi, 0]), int(faces[fi, 1]), int(faces[fi, 2])
            ka, kb, kc = bool(k0[fi]), bool(k1[fi]), bool(k2[fi])
            # Rotate cyclically so 'c' is the single outside vertex (preserves winding)
            if not ka:
                a, b, c = b, c, a
            elif not kb:
                a, b, c = c, a, b
            bc = _split_edge(b, c)
            ac = _split_edge(a, c)
            tris_2.append([a, b, bc])
            tris_2.append([a, bc, ac])
        out_faces.append(np.asarray(tris_2, dtype=np.int32))

    if new_v:
        v_all = np.vstack([verts, np.asarray(new_v, dtype=verts.dtype)])
        n_all = np.vstack([normals, np.asarray(new_n, dtype=normals.dtype)])
        uv_all = np.vstack([uvs, np.asarray(new_uv, dtype=uvs.dtype)])
    else:
        v_all, n_all, uv_all = verts, normals, uvs

    f_all = np.vstack(out_faces) if out_faces else np.zeros((0, 3), dtype=np.int32)
    if len(f_all) == 0:
        return v_all[:0], f_all, n_all[:0], uv_all[:0]
    used, inv = np.unique(f_all.ravel(), return_inverse=True)
    return (
        v_all[used].astype(np.float32),
        inv.reshape(-1, 3).astype(np.int32),
        n_all[used].astype(np.float32),
        uv_all[used].astype(np.float32),
    )


def _extract_submesh(
    verts: np.ndarray,
    faces: np.ndarray,
    normals: np.ndarray,
    uvs: np.ndarray,
    tri_mask: np.ndarray,
    vmapping: np.ndarray,
    offset_m: float,
    keep_top_k_components: int = 1,
    boundary_taper_m: float = 0.0,
    is_outerwear: bool = False,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Extract a clean connected garment shell using welded 3D topology so UV seams never crack."""
    f_sub = faces[tri_mask]
    if len(f_sub) == 0:
        raise RuntimeError("提取服装子网格失败：面片为空")

    used, inv = np.unique(f_sub.ravel(), return_inverse=True)
    f_local = inv.reshape(-1, 3)
    v_local = verts[used].copy()
    uv_local = uvs[used].copy()
    w_raw = vmapping[used]
    _, w_inv = np.unique(w_raw, return_inverse=True)

    # Remap triangles into welded 3D vertex space for connectivity & smooth continuous offset
    f_weld = w_inv[f_local]
    n_weld = int(w_inv.max()) + 1
    v_weld = np.zeros((n_weld, 3), dtype=np.float64)
    v_weld[w_inv] = v_local

    edge_pairs = np.vstack([f_weld[:, [0, 1]], f_weld[:, [1, 2]], f_weld[:, [2, 0]]])
    row = np.concatenate([edge_pairs[:, 0], edge_pairs[:, 1]])
    col = np.concatenate([edge_pairs[:, 1], edge_pairs[:, 0]])
    adj = sp.csr_matrix((np.ones(len(row), dtype=np.float32), (row, col)), shape=(n_weld, n_weld))
    n_comp, comp_labels = sp.csgraph.connected_components(adj, directed=False)
    if n_comp > keep_top_k_components:
        comp_sizes = np.bincount(comp_labels)
        top_comps = set(np.argsort(-comp_sizes)[:keep_top_k_components].tolist())
        keep_f = np.isin(comp_labels[f_weld[:, 0]], list(top_comps))
        f_local = f_local[keep_f]
        used2, inv2 = np.unique(f_local.ravel(), return_inverse=True)
        f_local = inv2.reshape(-1, 3)
        v_local = v_local[used2]
        uv_local = uv_local[used2]
        w_raw = w_raw[used2]
        _, w_inv = np.unique(w_raw, return_inverse=True)
        f_weld = w_inv[f_local]
        n_weld = int(w_inv.max()) + 1
        v_weld = np.zeros((n_weld, 3), dtype=np.float64)
        v_weld[w_inv] = v_local

    # Smooth normals strictly in welded 3D topology -> zero seam cracks or pinhole gaps
    m_weld = trimesh.Trimesh(vertices=v_weld, faces=f_weld, process=False)
    n_weld_smooth = np.asarray(m_weld.vertex_normals, dtype=np.float64).copy()
    W = _row_norm_lap(n_weld, f_weld)
    for _ in range(4):
        n_weld_smooth = W @ n_weld_smooth
        n_weld_smooth /= np.maximum(np.linalg.norm(n_weld_smooth, axis=1, keepdims=True), 1e-8)

    offsets = np.full(n_weld, float(offset_m), dtype=np.float64)
    if is_outerwear:
        # Gently loft forearm sleeves outward so L2 jacket glides cleanly past short sleeves & wrists
        extra_arm = np.where((v_weld[:, 1] < 1.15) & (np.abs(v_weld[:, 0]) > 0.185), 0.0045, 0.0)
        for _ in range(4):
            extra_arm = W @ extra_arm
        offsets = offsets + extra_arm
    if boundary_taper_m > 0.0:
        e_sorted = np.sort(np.vstack([f_weld[:, [0, 1]], f_weld[:, [1, 2]], f_weld[:, [2, 0]]]), axis=1)
        _, e_inv, e_counts = np.unique(e_sorted, axis=0, return_inverse=True, return_counts=True)
        bnd_edges = e_sorted[np.isin(e_inv, np.nonzero(e_counts == 1)[0])]
        bnd_verts = np.unique(bnd_edges.ravel())
        offsets[bnd_verts] = max(0.0012, float(offset_m) - float(boundary_taper_m))

    v_out_weld = v_weld + offsets[:, None] * n_weld_smooth
    smooth_steps = 4 if is_outerwear else 1
    for _ in range(smooth_steps):
        v_smooth_w = W @ v_out_weld
        v_out_weld = 0.80 * v_out_weld + 0.20 * v_smooth_w if is_outerwear else 0.88 * v_out_weld + 0.12 * v_smooth_w
    disp = np.sum((v_out_weld - v_weld) * n_weld_smooth, axis=1)
    min_req = np.maximum(0.0014, offsets - 0.0002)
    fix = disp < min_req
    if fix.any():
        v_out_weld[fix] += (min_req[fix] - disp[fix])[:, None] * n_weld_smooth[fix]

    m_out_weld = trimesh.Trimesh(vertices=v_out_weld, faces=f_weld, process=False)
    n_out_weld = np.asarray(m_out_weld.vertex_normals, dtype=np.float32)

    v_out_uv = v_out_weld[w_inv].astype(np.float32)
    n_out_uv = n_out_weld[w_inv].astype(np.float32)
    return v_out_uv, f_local.astype(np.int32), n_out_uv, uv_local.astype(np.float32)


def _signed_clearance_mm(garment_v: np.ndarray, garment_n: np.ndarray, ref_v: np.ndarray, ref_n: np.ndarray) -> tuple[float, float, float]:
    """Compute signed distance (mm) along same-facing reference surface normals."""
    tree = cKDTree(ref_v)
    dists, nn = tree.query(garment_v, k=6)
    g_n = garment_n / np.maximum(np.linalg.norm(garment_n, axis=1, keepdims=True), 1e-8)
    r_n = ref_n / np.maximum(np.linalg.norm(ref_n, axis=1, keepdims=True), 1e-8)
    dots = np.sum(g_n[:, None, :] * r_n[nn], axis=2)
    # Pick closest neighbor with same-facing normal; fall back to nearest
    masked_d = np.where(dots > 0.20, dists, 1e6)
    best_slot = np.argmin(masked_d, axis=1)
    best_idx = nn[np.arange(len(garment_v)), best_slot]
    valid_pair = masked_d[np.arange(len(garment_v)), best_slot] < 1e5
    if not valid_pair.any():
        best_idx = nn[:, 0]
    else:
        best_idx = best_idx[valid_pair]
        garment_v = garment_v[valid_pair]
    d = np.sum((garment_v - ref_v[best_idx]) * r_n[best_idx], axis=1) * 1000.0
    return float(np.min(d)), float(np.percentile(d, 5)), float(np.median(d))


def _recolor_garment_texture(
    src_albedo: np.ndarray,
    pos_map_1024: np.ndarray,
    valid_map_1024: np.ndarray,
    mode: str,
) -> Image.Image:
    """Create a realistic fabric texture mapped directly onto the garment's UV layout."""
    H, W = src_albedo.shape[:2]
    src_f = src_albedo.astype(np.float32) / 255.0
    lum = 0.299 * src_f[:, :, 0] + 0.587 * src_f[:, :, 1] + 0.114 * src_f[:, :, 2]

    if mode == "orig":
        return Image.fromarray(src_albedo, mode="RGB")

    if mode in ("white_tee", "navy_open", "charcoal_zip"):
        # Suppress bright chest logo pixels on dark original tee so re-colored shirts look clean & solid
        lum_clean = np.where(lum > 0.28, 0.105, lum)
        shade = np.clip(lum_clean / 0.105, 0.74, 1.26)
        shade = 0.80 + 0.20 * shade
    else:
        shade = np.clip(lum / 0.79, 0.58, 1.22)
        shade = 0.65 + 0.35 * shade

    yy, xx = np.mgrid[0:H, 0:W]
    weave = 1.0 + 0.016 * np.sin(0.55 * (xx + yy)) + 0.010 * np.cos(0.45 * (xx - yy))

    if mode == "white_tee":
        base = np.array([0.89, 0.90, 0.92], dtype=np.float32)[None, None, :]
        out = np.clip(base * shade[:, :, None] * weave[:, :, None], 0.0, 0.97)
    elif mode == "indigo_jeans":
        base = np.array([0.16, 0.24, 0.39], dtype=np.float32)[None, None, :]
        denim_twill = 1.0 + 0.042 * np.sin(0.85 * (xx + 1.5 * yy))
        out = np.clip(base * shade[:, :, None] * denim_twill[:, :, None], 0.0, 0.95)
    elif mode == "navy_open":
        base = np.array([0.12, 0.19, 0.34], dtype=np.float32)[None, None, :]
        out = np.clip(base * shade[:, :, None] * weave[:, :, None], 0.0, 0.95)
    elif mode == "charcoal_zip":
        base = np.array([0.24, 0.26, 0.30], dtype=np.float32)[None, None, :]
        out = np.clip(base * shade[:, :, None] * weave[:, :, None], 0.0, 0.95)
    else:
        out = src_f

    out_u8 = (np.clip(out, 0.0, 1.0) * 255.0).astype(np.uint8)

    # Pixel-accurate 3D coordinate patterns (no jagged triangle-level fillPoly blobs!)
    px = pos_map_1024[:, :, 0]
    py = pos_map_1024[:, :, 1]
    pz = pos_map_1024[:, :, 2]
    if mode == "white_tee":
        stripe = valid_map_1024 & (pz > 0.025) & (np.abs(px) < 0.088) & (
            ((py >= 1.212) & (py <= 1.224)) | ((py >= 1.192) & (py <= 1.201))
        )
        out_u8[stripe] = [34, 58, 104]
    elif mode == "charcoal_zip":
        zipper = valid_map_1024 & (pz > 0.025) & (np.abs(px) < 0.0045) & (py >= 0.765) & (py <= 1.375)
        collar_trim = valid_map_1024 & (py >= 1.368) & (py <= 1.386)
        out_u8[collar_trim] = [44, 48, 56]
        out_u8[zipper] = [175, 182, 192]

    return Image.fromarray(out_u8, mode="RGB")


def main() -> int:
    parser = ArgumentParser(description="Optimize downloaded full-body GLB into mobile-ready person + 6 standing garments.")
    parser.add_argument("--input-glb", default=None, help="Source full-body GLB path")
    parser.add_argument("--out-dir", default=None, help="Output package directory")
    parser.add_argument("--slim-existing-dir", default=None, help="Recompress baseColor PNG->JPEG in existing GLB folder")
    parser.add_argument("--height-cm", type=float, default=168.0)
    parser.add_argument("--weight-kg", type=float, default=60.0)
    parser.add_argument("--chest-cm", type=float, default=88.0)
    parser.add_argument("--waist-cm", type=float, default=74.0)
    parser.add_argument("--hip-cm", type=float, default=90.0)
    parser.add_argument("--target-tris", type=int, default=120000)
    parser.add_argument("--tex-size", type=int, default=2048)
    args = parser.parse_args()

    if args.slim_existing_dir:
        sdir = Path(args.slim_existing_dir)
        tot_b = tot_a = 0
        for gp in sorted(sdir.glob("*.glb")):
            q = 90 if gp.name.startswith("person-") else 88
            b, a = recompress_glb_albedo_to_jpeg(gp, quality=q)
            tot_b += b
            tot_a += a
            print(f"SLIM {gp.name:16s}: {b/1048576.0:5.2f} MiB -> {a/1048576.0:5.2f} MiB (saved {(b-a)/1048576.0:5.2f} MiB)", flush=True)
        print(f"TOTAL GLBs: {tot_b/1048576.0:.2f} MiB -> {tot_a/1048576.0:.2f} MiB (saved {(tot_b-tot_a)/1048576.0:.2f} MiB)", flush=True)
        return 0

    if not args.input_glb or not args.out_dir:
        raise SystemExit("Must pass --input-glb and --out-dir (or --slim-existing-dir)")

    t0 = time.time()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    renders_dir = out_dir / "renders"
    renders_dir.mkdir(parents=True, exist_ok=True)

    print(f"1) Loading source GLB: {args.input_glb}", flush=True)
    sc = trimesh.load(args.input_glb)
    if isinstance(sc, trimesh.Scene):
        geoms = [g for g in sc.geometry.values() if isinstance(g, trimesh.Trimesh)]
        m_hi = geoms[0] if len(geoms) == 1 else trimesh.util.concatenate(geoms)
    else:
        m_hi = sc

    V_hi = np.asarray(m_hi.vertices, dtype=np.float64).copy()
    F_hi = np.asarray(m_hi.faces, dtype=np.int32)
    UV_hi = np.asarray(m_hi.visual.uv, dtype=np.float32)
    tex_src = np.asarray(m_hi.visual.material.baseColorTexture.convert("RGB"), dtype=np.uint8)

    # Normalize to standing height centered around X=0, Z=0, Ymin=0
    V_hi[:, 0] -= 0.5 * (V_hi[:, 0].min() + V_hi[:, 0].max())
    V_hi[:, 2] -= 0.5 * (V_hi[:, 2].min() + V_hi[:, 2].max())
    V_hi[:, 1] -= V_hi[:, 1].min()
    target_h = float(args.height_cm) / 100.0
    scale = target_h / max(float(V_hi[:, 1].max()), 1e-6)
    V_hi *= scale
    print(f"   Normalized hi-res mesh: {len(V_hi):,} verts, {len(F_hi):,} tris, scale={scale:.4f} -> height={V_hi[:,1].max():.3f}m", flush=True)

    print(f"2) Simplifying manifold mesh -> {args.target_tris:,} tris & unwrapping clean UV via xatlas...", flush=True)
    o3m_hi = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector(V_hi), o3d.utility.Vector3iVector(F_hi))
    o3m_hi.compute_vertex_normals()
    N_hi = np.asarray(o3m_hi.vertex_normals, dtype=np.float32)

    o3m_clean = o3d.geometry.TriangleMesh(o3m_hi)
    o3m_clean.remove_duplicated_vertices()
    o3m_clean.remove_degenerate_triangles()
    o3m_clean.remove_duplicated_triangles()
    simp = o3m_clean.simplify_quadric_decimation(target_number_of_triangles=int(args.target_tris))
    V_lo_raw = np.asarray(simp.vertices, dtype=np.float32)
    F_lo_raw = np.asarray(simp.triangles, dtype=np.uint32)
    V_lo, F_lo = _cull_internal_shell(V_lo_raw, F_lo_raw)
    simp_ext = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector(V_lo.astype(np.float64)), o3d.utility.Vector3iVector(F_lo.astype(np.int32)))
    simp_ext.compute_vertex_normals()
    N_lo = np.asarray(simp_ext.vertex_normals, dtype=np.float32)
    print(f"   Exterior visible shell kept: {len(V_lo):,} verts, {len(F_lo):,} tris (culled {len(F_lo_raw)-len(F_lo):,} hidden interior tris)", flush=True)

    vmapping, indices, uvs = xatlas.parametrize(V_lo, F_lo, N_lo)
    V_uv = V_lo[vmapping].astype(np.float64)
    N_uv = N_lo[vmapping].astype(np.float32)
    F_uv = indices.astype(np.int32)
    uvs = uvs.astype(np.float32)
    T_uv, B_uv = _compute_tangent_frame(V_uv, F_uv, N_uv, uvs)
    print(f"   UV parametrized: {len(V_uv):,} verts, {len(F_uv):,} tris", flush=True)

    print(f"3) Re-baking {args.tex_size}x{args.tex_size} albedo & tangent-space normal map via Open3D raycasting...", flush=True)
    TEX = int(args.tex_size)
    pos_m = np.zeros((TEX, TEX, 3), dtype=np.float32)
    norm_m = np.zeros((TEX, TEX, 3), dtype=np.float32)
    tan_m = np.zeros((TEX, TEX, 3), dtype=np.float32)
    bitan_m = np.zeros((TEX, TEX, 3), dtype=np.float32)
    valid_m = np.zeros((TEX, TEX), dtype=bool)

    pxa = uvs[:, 0] * (TEX - 1)
    pya = (1.0 - uvs[:, 1]) * (TEX - 1)
    V_uv32 = V_uv.astype(np.float32)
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
        yy, xx = np.nonzero(ins)
        ty, tx = y0 + yy, x0 + xx
        pos_m[ty, tx] = b1 * V_uv32[i0] + b2 * V_uv32[i1] + b3 * V_uv32[i2]
        nn = b1 * N_uv[i0] + b2 * N_uv[i1] + b3 * N_uv[i2]
        nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-8)
        norm_m[ty, tx] = nn
        tt = b1 * T_uv[i0] + b2 * T_uv[i1] + b3 * T_uv[i2]
        tt -= np.sum(tt * nn, axis=1, keepdims=True) * nn
        tt /= np.maximum(np.linalg.norm(tt, axis=1, keepdims=True), 1e-8)
        tan_m[ty, tx] = tt
        bb = b1 * B_uv[i0] + b2 * B_uv[i1] + b3 * B_uv[i2]
        bb -= np.sum(bb * nn, axis=1, keepdims=True) * nn + np.sum(bb * tt, axis=1, keepdims=True) * tt
        bb /= np.maximum(np.linalg.norm(bb, axis=1, keepdims=True), 1e-8)
        bitan_m[ty, tx] = bb
        valid_m[ty, tx] = True

    vy, vx = np.nonzero(valid_m)
    t_mesh_hi = o3d.t.geometry.TriangleMesh()
    t_mesh_hi.vertex.positions = o3d.core.Tensor(V_hi.astype(np.float32))
    t_mesh_hi.triangle.indices = o3d.core.Tensor(F_hi.astype(np.uint32))
    rscene = o3d.t.geometry.RaycastingScene()
    rscene.add_triangles(t_mesh_hi)
    ans = rscene.compute_closest_points(o3d.core.Tensor(pos_m[vy, vx], dtype=o3d.core.Dtype.Float32))
    prim_ids = ans["primitive_ids"].numpy().astype(np.int64)
    prim_uvs = ans["primitive_uvs"].numpy().astype(np.float32)
    bu, bv = prim_uvs[:, 0:1], prim_uvs[:, 1:2]
    bw = 1.0 - bu - bv
    tri_hi = F_hi[prim_ids]

    uv_src = bw * UV_hi[tri_hi[:, 0]] + bu * UV_hi[tri_hi[:, 1]] + bv * UV_hi[tri_hi[:, 2]]
    th_s, tw_s = tex_src.shape[:2]
    uf = np.mod(uv_src[:, 0], 1.0) * (tw_s - 1)
    vf = np.mod(1.0 - np.mod(uv_src[:, 1], 1.0), 1.0) * (th_s - 1)
    x0s = np.clip(np.floor(uf).astype(np.int32), 0, tw_s - 1)
    y0s = np.clip(np.floor(vf).astype(np.int32), 0, th_s - 1)
    x1s = np.clip(x0s + 1, 0, tw_s - 1)
    y1s = np.clip(y0s + 1, 0, th_s - 1)
    wxs = (uf - x0s)[:, None].astype(np.float32)
    wys = (vf - y0s)[:, None].astype(np.float32)
    tex_f = tex_src.astype(np.float32)
    sampled_rgb = np.clip(
        (1.0 - wys) * ((1.0 - wxs) * tex_f[y0s, x0s] + wxs * tex_f[y0s, x1s])
        + wys * ((1.0 - wxs) * tex_f[y1s, x0s] + wxs * tex_f[y1s, x1s]),
        0.0,
        255.0,
    ).astype(np.uint8)

    n_hi_hit = bw * N_hi[tri_hi[:, 0]] + bu * N_hi[tri_hi[:, 1]] + bv * N_hi[tri_hi[:, 2]]
    n_hi_hit /= np.maximum(np.linalg.norm(n_hi_hit, axis=1, keepdims=True), 1e-8)

    albedo_raw = np.zeros((TEX, TEX, 3), dtype=np.float32)
    albedo_raw[vy, vx] = sampled_rgb.astype(np.float32) / 255.0
    albedo_pad = np.clip(_dilate_uv_gutters(albedo_raw, valid_m, iters=10), 0.0, 1.0)
    albedo_u8 = (albedo_pad * 255.0).astype(np.uint8)
    albedo_img = Image.fromarray(albedo_u8, mode="RGB")

    # Bake tangent-space normal map in a slightly lighter 1024x1024 size to keep APK nimble
    Nm_v, Tm_v, Bm_v = norm_m[vy, vx], tan_m[vy, vx], bitan_m[vy, vx]
    ntan = np.stack(
        [
            np.sum(n_hi_hit * Tm_v, axis=1),
            np.sum(n_hi_hit * Bm_v, axis=1),
            np.maximum(np.sum(n_hi_hit * Nm_v, axis=1), 0.25),
        ],
        axis=1,
    )
    ntan /= np.maximum(np.linalg.norm(ntan, axis=1, keepdims=True), 1e-8)
    n_uv_tex = np.zeros((TEX, TEX, 3), dtype=np.float32)
    n_uv_tex[:, :] = [0.5, 0.5, 1.0]
    n_uv_tex[vy, vx] = np.clip(ntan * 0.5 + 0.5, 0.0, 1.0)
    n_pad = np.clip(_dilate_uv_gutters(n_uv_tex, valid_m, iters=8), 0.0, 1.0)
    normal_img_1024 = Image.fromarray((n_pad * 255.0).astype(np.uint8), mode="RGB").resize((1024, 1024), Image.Resampling.BILINEAR)

    person_glb = out_dir / "person-001.glb"
    _export_clean_glb(V_uv, F_uv, N_uv, uvs, albedo_img, normal_img_1024, person_glb, "person_real_mat", roughness=0.84)
    print(f"   Exported {person_glb.name} ({person_glb.stat().st_size / 1e6:.2f} MB)", flush=True)

    print("4) Segmenting T-shirt / Pants / Outerwear & building 6 pose-matched layered garments...", flush=True)
    # Sample color per vertex on V_uv from albedo_u8
    vu = np.clip(np.rint(uvs[:, 0] * (TEX - 1)).astype(np.int32), 0, TEX - 1)
    vv = np.clip(np.rint((1.0 - uvs[:, 1]) * (TEX - 1)).astype(np.int32), 0, TEX - 1)
    vc = albedo_u8[vv, vu].astype(np.float32) / 255.0
    vlum = 0.299 * vc[:, 0] + 0.587 * vc[:, 1] + 0.114 * vc[:, 2]
    skin_like = ((vc[:, 0] - vc[:, 2]) > 0.075) & (vlum > 0.28)

    vx_p, vy_p, vz_p = V_uv[:, 0], V_uv[:, 1], V_uv[:, 2]
    # T-shirt mask: clean exterior torso (y in [0.768, 1.385]), capturing full dark hem down to 0.774
    v_shirt = (
        (vy_p >= 0.768)
        & (vy_p <= 1.385)
        & (np.abs(vx_p) < 0.285)
        & (~skin_like)
        & ((vlum < 0.34) | ((np.abs(vx_p) < 0.165) & (vy_p >= 0.785) & (vy_p <= 1.365)))
    )
    v_shirt &= ~((vy_p > 1.374) & (np.abs(vx_p) < 0.088) & skin_like)
    v_shirt &= ~((vy_p < 1.11) & (np.abs(vx_p) > 0.200))
    tri_shirt = v_shirt[F_uv].mean(axis=1) >= 0.5

    # Pants mask: y in [0.080, 0.820], cleanly clipped later at ankle y=0.088 & waist y=0.800 under tee
    v_pants = (vy_p >= 0.080) & (vy_p <= 0.820) & (~((vy_p > 0.64) & (np.abs(vx_p) > 0.200))) & (~skin_like)
    tri_pants = v_pants[F_uv].mean(axis=1) >= 0.5

    # Outerwear masks: torso (y in [0.758, 1.388]) + long sleeves down to wrists (y >= 0.822 on arms)
    v_arms_sleeve = (vy_p >= 0.822) & (vy_p <= 1.35) & (np.abs(vx_p) > 0.175)
    v_torso_outer = (vy_p >= 0.758) & (vy_p <= 1.388) & (np.abs(vx_p) <= 0.200) & (~((vy_p > 1.375) & (np.abs(vx_p) < 0.085)))
    v_outer_closed = v_shirt | v_torso_outer | v_arms_sleeve
    tri_outer_closed = v_outer_closed[F_uv].mean(axis=1) >= 0.5

    garment_tex_1024 = albedo_img.resize((1024, 1024), Image.Resampling.BILINEAR)
    garment_arr_1024 = np.asarray(garment_tex_1024, dtype=np.uint8)
    pos_map_1024 = cv2.resize(pos_m, (1024, 1024), interpolation=cv2.INTER_NEAREST)
    valid_map_1024 = cv2.resize(valid_m.astype(np.uint8), (1024, 1024), interpolation=cv2.INTER_NEAREST) > 0

    specs = [
        ("top-001", "top-001.glb", "原版炭黑短袖", "inner_top", 1, [], tri_shirt, 0.0028, 0.0004, "orig", 0.86, ["dark", "black", "tshirt", "casual"]),
        ("top-002", "top-002.glb", "浅灰白色印花短袖", "inner_top", 1, [], tri_shirt, 0.0038, 0.0004, "white_tee", 0.85, ["white", "light", "tshirt", "casual"]),
        ("bottom-001", "bottom-001.glb", "原版米白工装裤", "bottom", 1, [], tri_pants, 0.0018, 0.0003, "orig", 0.86, ["white", "khaki", "cargo", "casual"]),
        ("bottom-002", "bottom-002.glb", "深蓝直筒牛仔裤", "bottom", 1, [], tri_pants, 0.0024, 0.0003, "indigo_jeans", 0.88, ["dark", "blue", "jeans", "casual"]),
        ("outer-001", "outer-001.glb", "藏青开襟休闲外套", "outerwear", 2, ["inner_top"], tri_outer_closed, 0.0108, 0.0008, "navy_open", 0.85, ["dark", "blue", "jacket", "outerwear"]),
        ("outer-002", "outer-002.glb", "深灰拉链夹克", "outerwear", 2, ["inner_top"], tri_outer_closed, 0.0118, 0.0008, "charcoal_zip", 0.84, ["dark", "gray", "jacket", "outerwear"]),
    ]

    garment_meshes: dict[str, trimesh.Trimesh] = {}
    layer_records = []
    for gid, gfile, dname, slot, layer, covers, tmask, off_m, taper_m, tex_mode, rough, tags in specs:
        vg, fg, ng, uvg = _extract_submesh(
            V_uv, F_uv, N_uv, uvs, tmask, vmapping, off_m,
            keep_top_k_components=1, boundary_taper_m=taper_m, is_outerwear=(layer >= 2),
        )
        # Clean planar edge clipping so hems, ankle cuffs, wrists & open jacket lapels are razor-straight
        if gid.startswith("top-"):
            vg, fg, ng, uvg = _clip_mesh_halfspace(vg, fg, ng, uvg, vg[:, 1] - 0.774)
        elif gid.startswith("bottom-"):
            vg, fg, ng, uvg = _clip_mesh_halfspace(vg, fg, ng, uvg, vg[:, 1] - 0.088)
            vg, fg, ng, uvg = _clip_mesh_halfspace(vg, fg, ng, uvg, 0.805 - vg[:, 1])
        elif gid.startswith("outer-"):
            clip_y = np.where(np.abs(vg[:, 0]) > 0.195, vg[:, 1] - 0.832, vg[:, 1] - 0.766)
            vg, fg, ng, uvg = _clip_mesh_halfspace(vg, fg, ng, uvg, clip_y)
            if gid == "outer-001":
                cut_w = np.clip((1.375 - vg[:, 1]) / 0.045, 0.0, 1.0) * 0.058
                open_score = np.where((vg[:, 2] > 0.012) & (vg[:, 1] < 1.370), np.abs(vg[:, 0]) - cut_w, 0.10)
                vg, fg, ng, uvg = _clip_mesh_halfspace(vg, fg, ng, uvg, open_score)
        g_alb = _recolor_garment_texture(garment_arr_1024, pos_map_1024, valid_map_1024, tex_mode)
        g_norm = normal_img_1024.resize((512, 512), Image.Resampling.BILINEAR)
        g_path = out_dir / gfile
        _export_clean_glb(vg, fg, ng, uvg, g_alb, g_norm, g_path, f"{gid}_mat", roughness=rough)
        cmin, cp05, cmed = _signed_clearance_mm(vg, ng, V_uv, N_uv)
        print(f"   Clearance [{gid} L{layer} vs Body]: min={cmin:.2f} mm, p05={cp05:.2f} mm, med={cmed:.2f} mm | {g_path.stat().st_size/1e6:.2f} MB ({len(fg):,} tris)", flush=True)
        gm = trimesh.load(str(g_path), force="mesh", process=False)
        garment_meshes[gid] = gm
        layer_records.append((gid, vg, ng))

    # Also verify L2 vs L1 clearances
    for l2_id, vg2, ng2 in [r for r in layer_records if r[0].startswith("outer-")]:
        for l1_id, vg1, ng1 in [r for r in layer_records if r[0].startswith("top-")]:
            cmin, cp05, cmed = _signed_clearance_mm(vg2, ng2, vg1, ng1)
            print(f"   Clearance [{l2_id}(L2) vs {l1_id}(L1)]: min={cmin:.2f} mm, p05={cp05:.2f} mm, med={cmed:.2f} mm", flush=True)

    manifest = {
        "schema_version": 1,
        "person_id": "person-001",
        "catalog_version": "fullbody-real-02",
        "pose_id": "standing-001",
        "body_measurements": {
            "target": {
                "height_cm": float(args.height_cm),
                "weight_kg": float(args.weight_kg),
                "chest_cm": float(args.chest_cm),
                "waist_cm": float(args.waist_cm),
                "hip_cm": float(args.hip_cm),
            },
            "measured": {
                "height_cm": round(float(V_uv[:, 1].max() - V_uv[:, 1].min()) * 100.0, 2),
                "weight_kg": float(args.weight_kg),
                "chest_cm": float(args.chest_cm),
                "waist_cm": float(args.waist_cm),
                "hip_cm": float(args.hip_cm),
            },
        },
        "assets": [
            {
                "asset_type": "person",
                "asset_id": "person-001",
                "relative_file": "person-001.glb",
                "source": "real-fullbody-3d-scan-optimized",
                "slot": "body",
                "layer": 0,
                "covers_slots": [],
            }
        ],
    }
    for gid, gfile, dname, slot, layer, covers, *_rest, tags in specs:
        manifest["assets"].append(
            {
                "asset_type": "garment",
                "asset_id": gid,
                "relative_file": gfile,
                "source": "standing-body-layered-shell",
                "display_name": dname,
                "tags": tags,
                "available": True,
                "slot": slot,
                "layer": layer,
                "covers_slots": covers,
            }
        )
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print("5) Rendering visual inspection sheets (real_person_6views.png & layered_demo_4states.png)...", flush=True)
    person_mesh = trimesh.load(str(person_glb), force="mesh", process=False)
    up = np.array([0.0, 1.0, 0.0])
    mid = np.array([0.0, 0.84, 0.0])
    head = np.array([0.0, 1.50, 0.0])

    # 6-view person inspection sheet
    p_views = [
        ("1. Baked Front", mid + np.array([0.0, 0.0, 3.0]), mid, up, 0.92),
        ("2. Baked Back", mid + np.array([0.0, 0.0, -3.0]), mid, up, 0.92),
        ("3. Baked Left (+X)", mid + np.array([3.0, 0.0, 0.0]), mid, up, 0.92),
        ("4. Baked Right (-X)", mid + np.array([-3.0, 0.0, 0.0]), mid, up, 0.92),
        ("5. Baked Face Closeup", head + np.array([0.0, 0.0, 2.0]), head, up, 0.24),
        ("6. Baked Crown Top", head + np.array([0.0, 2.0, 0.15]), head, np.array([0.0, 0.0, -1.0]), 0.26),
    ]
    cw, ch = 440, 620
    canvas6 = Image.new("RGB", (cw * 3, (ch + 32) * 2), (241, 245, 249))
    dr6 = ImageDraw.Draw(canvas6)
    for idx, (label, cpos, tgt, upv, he) in enumerate(p_views):
        r, c = divmod(idx, 3)
        x0, y0 = c * cw, r * (ch + 32)
        dr6.rectangle([x0, y0, x0 + cw - 1, y0 + 30], fill=(15, 23, 42))
        dr6.text((x0 + 12, y0 + 8), label, fill=(248, 250, 252))
        tile = render_ortho_smooth([person_mesh], cpos, tgt, upv, he, cw, ch)
        canvas6.paste(tile, (x0, y0 + 32))
    out6 = renders_dir / "real_person_6views.png"
    canvas6.save(out6)

    # 4-state layered demo sheet (Front + 3/4 side)
    states = [
        ("1. Default Scan Look (Orig Tee + Cargo)", [person_mesh, garment_meshes["top-001"], garment_meshes["bottom-001"]]),
        ("2. White Print Tee + Indigo Jeans", [person_mesh, garment_meshes["top-002"], garment_meshes["bottom-002"]]),
        ("3. L2 Navy Open Jacket over White Tee", [person_mesh, garment_meshes["bottom-001"], garment_meshes["top-002"], garment_meshes["outer-001"]]),
        ("4. L2 Charcoal Zip Jacket + Jeans", [person_mesh, garment_meshes["bottom-002"], garment_meshes["top-001"], garment_meshes["outer-002"]]),
    ]
    canvas4 = Image.new("RGB", (cw * 4, (ch + 32) * 2), (241, 245, 249))
    dr4 = ImageDraw.Draw(canvas4)
    cam_front = mid + np.array([0.0, 0.0, 3.0])
    cam_34 = mid + np.array([1.7, 0.15, 2.5])
    for col_i, (label, ms) in enumerate(states):
        x0 = col_i * cw
        dr4.rectangle([x0, 0, x0 + cw - 1, 30], fill=(15, 23, 42))
        dr4.text((x0 + 10, 8), f"{label} (Front)", fill=(248, 250, 252))
        canvas4.paste(render_ortho_smooth(ms, cam_front, mid, up, 0.92, cw, ch), (x0, 32))

        y1 = ch + 32
        dr4.rectangle([x0, y1, x0 + cw - 1, y1 + 30], fill=(15, 23, 42))
        dr4.text((x0 + 10, y1 + 8), f"{label} (3/4 Side)", fill=(248, 250, 252))
        canvas4.paste(render_ortho_smooth(ms, cam_34, mid, up, 0.92, cw, ch), (x0, y1 + 32))
    out4 = renders_dir / "layered_demo_4states.png"
    canvas4.save(out4)

    print(f"DONE! Total elapsed: {time.time() - t0:.1f}s -> {out_dir}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
