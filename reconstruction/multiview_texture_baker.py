# -*- coding: utf-8 -*-
"""Pure numpy + PIL multi-view full-body & head texture baker onto unified SMPL-X Front+Back UV atlas.

Supports A's 11/30 capture specification (`docs/a-1130-fullbody-capture-spec.md`):
  <multiview_dir>/
    fullbody/frames/{front,left,back,right}.png   (or fullbody/{...}.png)
    head/frames/{front,left45,right45,crown}.png (or head/{...}.png)
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
from PIL import Image, ImageOps


VIEW_SPECS = {
    # Fullbody orbit views (~2.1 m from subject center)
    "fb_front": ("fullbody", "front"),
    "fb_left": ("fullbody", "left"),
    "fb_back": ("fullbody", "back"),
    "fb_right": ("fullbody", "right"),
    # Head closeup views (~0.45 m - 1.0 m around head)
    "hd_front": ("head", "front"),
    "hd_left45": ("head", "left45"),
    "hd_right45": ("head", "right45"),
    "hd_crown": ("head", "crown"),
}


@dataclass
class CameraModel:
    name: str
    cam_pos: np.ndarray
    fwd: np.ndarray
    right: np.ndarray
    true_up: np.ndarray
    fx: float
    fy: float
    cx: float
    cy: float
    img_w: int
    img_h: int
    rgb: np.ndarray          # float64 (H, W, 3) in [0, 255]
    fg_matte: np.ndarray     # float64 (H, W) in [0, 1]
    z_buf: np.ndarray        # float64 (zh, zw) depth map
    zh: int
    zw: int
    is_head: bool
    is_crown: bool
    base_weight: float


def resolve_view_path(multiview_dir: Path, group: str, view_name: str) -> Path | None:
    """Resolve view file flexibly across frames/, direct subfolder, or flat naming (.png/.jpg/.webp)."""
    exts = (".png", ".jpg", ".jpeg", ".webp")
    candidates: list[Path] = []
    for ext in exts:
        candidates.append(multiview_dir / group / "frames" / f"{view_name}{ext}")
        candidates.append(multiview_dir / group / f"{view_name}{ext}")
        candidates.append(multiview_dir / f"{group}_{view_name}{ext}")
    for p in candidates:
        if p.is_file():
            return p
    return None


def discover_multiview_images(multiview_dir: Path) -> dict[str, Path]:
    """Return mapping from canonical view key (e.g. 'fb_front', 'hd_crown') to existing image file."""
    found: dict[str, Path] = {}
    if not multiview_dir or not multiview_dir.is_dir():
        return found
    for key, (group, name) in VIEW_SPECS.items():
        p = resolve_view_path(multiview_dir, group, name)
        if p is not None:
            found[key] = p
    return found


def _erode_binary(mask: np.ndarray, iters: int = 2) -> np.ndarray:
    """Pure numpy 3x3 binary erosion."""
    out = mask.astype(bool).copy()
    for _ in range(iters):
        p = np.pad(out, 1, mode="edge")
        out = (
            p[0:-2, 0:-2] & p[0:-2, 1:-1] & p[0:-2, 2:]
            & p[1:-1, 0:-2] & p[1:-1, 1:-1] & p[1:-1, 2:]
            & p[2:, 0:-2] & p[2:, 1:-1] & p[2:, 2:]
        )
    return out


def _dilate_binary(mask: np.ndarray, iters: int = 2) -> np.ndarray:
    """Pure numpy 3x3 binary dilation."""
    out = mask.astype(bool).copy()
    for _ in range(iters):
        p = np.pad(out, 1, mode="constant", constant_values=False)
        out = (
            p[0:-2, 0:-2] | p[0:-2, 1:-1] | p[0:-2, 2:]
            | p[1:-1, 0:-2] | p[1:-1, 1:-1] | p[1:-1, 2:]
            | p[2:, 0:-2] | p[2:, 1:-1] | p[2:, 2:]
        )
    return out


def _box_blur(arr: np.ndarray, iters: int = 2) -> np.ndarray:
    """Pure numpy 3x3 separable-like box filter for soft matte feathering."""
    out = arr.astype(np.float64).copy()
    for _ in range(iters):
        p = np.pad(out, 1, mode="edge")
        out = (
            p[0:-2, 0:-2] + p[0:-2, 1:-1] + p[0:-2, 2:]
            + p[1:-1, 0:-2] + p[1:-1, 1:-1] + p[1:-1, 2:]
            + p[2:, 0:-2] + p[2:, 1:-1] + p[2:, 2:]
        ) / 9.0
    return out


def _flood_border_background(bg_cand: np.ndarray, work_size: int = 220) -> np.ndarray:
    """Fast pure-numpy flood fill from outer image borders through background candidate pixels."""
    H, W = bg_cand.shape
    scale = min(1.0, work_size / float(max(H, W)))
    wh = max(16, int(round(H * scale)))
    ww = max(16, int(round(W * scale)))
    if scale < 1.0:
        cand_im = Image.fromarray((bg_cand.astype(np.uint8) * 255), mode="L").resize((ww, wh), Image.NEAREST)
        cand_s = np.array(cand_im) > 127
    else:
        cand_s = bg_cand.copy()

    visited = np.zeros((wh, ww), dtype=bool)
    visited[0, :] = cand_s[0, :]
    visited[-1, :] = cand_s[-1, :]
    visited[:, 0] = cand_s[:, 0]
    visited[:, -1] = cand_s[:, -1]
    # Expand within candidate background via 4-neighborhood dilation
    max_iters = wh + ww
    for _ in range(max_iters):
        p = np.pad(visited, 1, mode="constant", constant_values=False)
        nxt = visited | (
            (p[0:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, 0:-2] | p[1:-1, 2:]) & cand_s
        )
        if np.array_equal(nxt, visited):
            break
        visited = nxt

    if scale < 1.0:
        out_im = Image.fromarray((visited.astype(np.uint8) * 255), mode="L").resize((W, H), Image.NEAREST)
        return np.array(out_im) > 127
    return visited


def _extract_foreground_and_bbox_mask(pil_img: Image.Image) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (rgb, eroded_color_matte, exact_geometry_bbox_mask) handling studio walls & blue doors."""
    pil_img = ImageOps.exif_transpose(pil_img)
    if pil_img.mode == "RGBA":
        arr = np.array(pil_img, dtype=np.float64)
        rgb = arr[:, :, :3]
        alpha = arr[:, :, 3] / 255.0
        if float(alpha.min()) < 0.90 and float(alpha.max()) > 0.95:
            exact = alpha > 0.45
            hard = _erode_binary(exact, iters=2)
            soft = np.clip(_box_blur(hard.astype(np.float64), iters=2), 0.0, 1.0)
            return rgb, np.minimum(alpha, soft), exact.astype(np.float64)
    else:
        rgb = np.array(pil_img.convert("RGB"), dtype=np.float64)

    H, W = rgb.shape[:2]
    bh = max(4, int(H * 0.04))
    bw = max(4, int(W * 0.04))
    border = np.concatenate([
        rgb[:bh, :, :].reshape(-1, 3),
        rgb[-bh:, :, :].reshape(-1, 3),
        rgb[:, :bw, :].reshape(-1, 3),
        rgb[:, -bw:, :].reshape(-1, 3),
    ], axis=0)
    bg_med = np.median(border, axis=0)
    bg_mad = np.median(np.abs(border - bg_med[None, :]), axis=0)
    bg_scale = float(np.clip(np.linalg.norm(bg_mad) * 2.5, 10.0, 28.0))

    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    top_med = np.median(rgb[:bh, :max(8, int(W * 0.78)), :].reshape(-1, 3), axis=0)
    is_blue_backdrop = (float(bg_med[2] - bg_med[0]) > 14.0) or (float(top_med[2] - top_med[0]) > 14.0)

    if is_blue_backdrop:
        # Mixed blue door + glare + side white plaster wall + door frame top strip
        is_blue_door = (b > r + 20.0) & (b >= g + 2.0) & (b > 72.0)
        lum = (r + g + b) / 3.0
        # Top-edge strip may hold dark door-frame shadow; include pixels close to local top/blue border tone
        door_ref = top_med if float(top_med[2] - top_med[0]) > float(bg_med[2] - bg_med[0]) else bg_med
        is_bright_neutral_bg = (lum > 155.0) & (np.abs(r - b) < 22.0) & (np.abs(g - b) < 22.0)
        is_near_border_tone = (
            (np.linalg.norm(rgb - door_ref[None, None, :], axis=2) < max(bg_scale * 1.8, 34.0))
            | ((np.linalg.norm(rgb - top_med[None, None, :], axis=2) < 28.0) & (lum > 48.0))
        )
        bg_cand = is_blue_door | is_bright_neutral_bg | is_near_border_tone
        bg_flood = _flood_border_background(bg_cand, work_size=240)
        # Never allow genuinely saturated blue door pixels (e.g. armpit gaps) inside foreground mask,
        # while sparing dark hair/black fabric cool highlights.
        hard = ~(bg_flood | ((b > r + 28.0) & (b > g + 12.0) & (b > 85.0)))
        # Suppress stray top-border door-frame bar artifacts (<2.5% top)
        hard[:max(2, int(H * 0.025)), :] = False
        # Despill subtle blue door bounce on dark hair/border silhouette pixels
        edge_zone = _dilate_binary(~hard, iters=5) & hard & (lum < 110.0) & (b > np.maximum(r, g))
        rgb = rgb.copy()
        rgb[edge_zone, 2] = np.minimum(rgb[edge_zone, 2], np.maximum(rgb[edge_zone, 0], rgb[edge_zone, 1]) + 2.0)
    else:
        diff = np.linalg.norm(rgb - bg_med[None, None, :], axis=2)
        c_max = rgb.max(axis=2)
        c_min = rgb.min(axis=2)
        bg_sat = float(bg_med.max() - bg_med.min())
        sat_diff = np.maximum(0.0, (c_max - c_min) - bg_sat)
        score = diff + 0.6 * sat_diff
        hard = score > max(bg_scale * 1.45, 22.0)

    # 1px open removes isolated speckles with zero net boundary shrinkage
    exact_mask = _dilate_binary(_erode_binary(hard, iters=1), iters=1)
    # Eroded matte used for color blending prevents background halo leakage
    shrunk = _erode_binary(exact_mask, iters=2)
    color_matte = np.clip(_box_blur(shrunk.astype(np.float64), iters=2), 0.0, 1.0)
    return rgb, color_matte, exact_mask.astype(np.float64)


def extract_foreground_matte(pil_img: Image.Image) -> tuple[np.ndarray, np.ndarray]:
    """Return (rgb float64 (H,W,3), fg_matte float64 (H,W) in [0,1]) with clean contour erosion."""
    rgb, color_matte, _ = _extract_foreground_and_bbox_mask(pil_img)
    return rgb, color_matte


def _compute_camera_basis(cam_pos: np.ndarray, target: np.ndarray, world_up: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    if world_up is None:
        world_up = np.array([0.0, 1.0, 0.0], dtype=np.float64)
    fwd = target - cam_pos
    fwd /= max(float(np.linalg.norm(fwd)), 1e-12)
    right = np.cross(fwd, world_up)
    rn = float(np.linalg.norm(right))
    if rn < 1e-6:
        right = np.array([-1.0, 0.0, 0.0], dtype=np.float64)
    else:
        right /= rn
    true_up = np.cross(right, fwd)
    true_up /= max(float(np.linalg.norm(true_up)), 1e-12)
    return fwd, right, true_up


def _largest_fg_bbox(matte: np.ndarray, thresh: float = 0.35) -> tuple[int, int, int, int]:
    """Return (y0, y1, x0, x1) bounding box of foreground pixels."""
    H, W = matte.shape
    ys, xs = np.where(matte > thresh)
    if len(ys) < 25:
        return int(H * 0.05), int(H * 0.95), int(W * 0.15), int(W * 0.85)
    return int(ys.min()), int(ys.max()), int(xs.min()), int(xs.max())


def _render_perspective_zbuf(
    verts: np.ndarray,
    faces: np.ndarray,
    cam_pos: np.ndarray,
    fwd: np.ndarray,
    right: np.ndarray,
    true_up: np.ndarray,
    fx: float,
    fy: float,
    cx: float,
    cy: float,
    img_w: int,
    img_h: int,
    zw: int = 256,
    zh: int = 256,
) -> np.ndarray:
    """Rasterize mesh depth map onto compact (zh, zw) buffer for occlusion checking."""
    sx = zw / float(img_w)
    sy = zh / float(img_h)
    rel = verts - cam_pos[None, :]
    x_c = rel @ right
    y_c = rel @ true_up
    z_c = rel @ fwd
    inv_z = 1.0 / np.maximum(z_c, 0.08)
    px = (fx * x_c * inv_z + cx) * sx
    py = (cy - fy * y_c * inv_z) * sy

    z_buf = np.full((zh, zw), np.inf, dtype=np.float64)
    x0, x1, x2 = px[faces[:, 0]], px[faces[:, 1]], px[faces[:, 2]]
    y0, y1, y2 = py[faces[:, 0]], py[faces[:, 1]], py[faces[:, 2]]
    z0, z1, z2 = z_c[faces[:, 0]], z_c[faces[:, 1]], z_c[faces[:, 2]]

    valid_z = (z0 > 0.08) & (z1 > 0.08) & (z2 > 0.08)
    area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
    valid_tri = np.where(valid_z & (np.abs(area) > 1e-4))[0]

    min_x = np.clip(np.floor(np.minimum(np.minimum(x0, x1), x2)).astype(int), 0, zw - 1)
    max_x = np.clip(np.ceil(np.maximum(np.maximum(x0, x1), x2)).astype(int), 0, zw - 1)
    min_y = np.clip(np.floor(np.minimum(np.minimum(y0, y1), y2)).astype(int), 0, zh - 1)
    max_y = np.clip(np.ceil(np.maximum(np.maximum(y0, y1), y2)).astype(int), 0, zh - 1)

    for ti in valid_tri:
        ix0, ix1 = min_x[ti], max_x[ti]
        iy0, iy1 = min_y[ti], max_y[ti]
        if ix1 < ix0 or iy1 < iy0:
            continue
        gx, gy = np.meshgrid(np.arange(ix0, ix1 + 1) + 0.5, np.arange(iy0, iy1 + 1) + 0.5)
        inv_a = 1.0 / area[ti]
        w0 = ((x1[ti] - gx) * (y2[ti] - gy) - (y1[ti] - gy) * (x2[ti] - gx)) * inv_a
        w1 = ((x2[ti] - gx) * (y0[ti] - gy) - (y2[ti] - gy) * (x0[ti] - gx)) * inv_a
        w2 = 1.0 - w0 - w1
        inside = (w0 >= -0.02) & (w1 >= -0.02) & (w2 >= -0.02)
        if not np.any(inside):
            continue
        ys_i, xs_i = np.where(inside)
        py_s, px_s = iy0 + ys_i, ix0 + xs_i
        z_s = w0[ys_i, xs_i] * z0[ti] + w1[ys_i, xs_i] * z1[ti] + w2[ys_i, xs_i] * z2[ti]
        z_buf[py_s, px_s] = np.minimum(z_buf[py_s, px_s], z_s)
    return z_buf


def _extract_head_roi_from_matte(matte: np.ndarray, is_crown: bool = False) -> tuple[int, int, float, float]:
    """Locate pure head (excluding shoulders/chest) in close-up head or crown captures.

    Returns (y_head_top, y_head_bot, head_width_px, head_center_x_px).
    """
    H, W = matte.shape
    y0, y1, x0, x1 = _largest_fg_bbox(matte, thresh=0.35)
    fg_h = max(1, y1 - y0)

    row_w = np.zeros(H, dtype=np.float64)
    row_xl = np.full(H, float(x1), dtype=np.float64)
    row_xr = np.full(H, float(x0), dtype=np.float64)
    for r in range(y0, y1 + 1):
        xs = np.where(matte[r] > 0.35)[0]
        if len(xs) >= 4:
            xl, xr = float(xs.min()), float(xs.max())
            row_w[r] = xr - xl + 1.0
            row_xl[r] = xl
            row_xr[r] = xr

    if is_crown:
        # Crown shot: top is back of scalp, widens smoothly across skull, then spikes sharply if shoulders enter
        upper_stop = min(y1 + 1, y0 + max(16, int(fg_h * 0.45)))
        valid_u = row_w[y0:upper_stop]
        valid_u = valid_u[valid_u > 0]
        scalp_w = float(np.percentile(valid_u, 90)) if len(valid_u) else float(x1 - x0)
        # Walk downward until shoulders widen beyond 1.28x scalp width (or until skull aspect ~1.22 ends)
        shoulder_y = y1
        for r in range(y0 + max(8, int(scalp_w * 0.45)), y1 + 1):
            if row_w[r] > scalp_w * 1.28:
                shoulder_y = r - 1
                break
        max_crown_bot = min(shoulder_y, y0 + int(scalp_w * 1.32))
        band = slice(y0, max(y0 + 10, max_crown_bot + 1))
        bw = row_w[band]
        good = bw > (scalp_w * 0.45)
        w_res = float(np.percentile(bw[good], 95)) if np.any(good) else scalp_w
        if np.any(good):
            cx_res = 0.5 * (float(row_xl[band][good].min()) + float(row_xr[band][good].max()))
        else:
            cx_res = float(0.5 * (x0 + x1))
        return y0, max_crown_bot, w_res, cx_res

    # Head/neck/shoulders shot: top 42% of foreground (capped at 45% image height) stays strictly above shoulders
    est_stop = min(y1 + 1, y0 + max(20, int(min(fg_h * 0.42, H * 0.45))))
    upper_w = row_w[y0:est_stop]
    upper_w = upper_w[upper_w > 0]
    w_est = float(np.percentile(upper_w, 92)) if len(upper_w) else float(x1 - x0)

    # Search for neck constriction below cheekbone/ears (around 0.85x..1.55x of head width down from top)
    s_lo = min(y1, y0 + max(10, int(w_est * 0.85)))
    s_hi = min(y1 + 1, y0 + max(16, int(w_est * 1.65)))
    y_neck = min(y1, y0 + int(w_est * 1.38))
    if s_hi > s_lo + 4:
        seg = row_w[s_lo:s_hi]
        pos = np.where(seg > 0)[0]
        if len(pos) > 0:
            y_neck = s_lo + int(pos[np.argmin(seg[pos])])
    # If shoulders appear below neck, clamp at y_neck; measure ear-to-ear width cleanly above neck
    span_h = max(12, y_neck - y0)
    ear_lo = y0 + int(span_h * 0.14)
    ear_hi = max(ear_lo + 6, y0 + int(span_h * 0.78))
    ew = row_w[ear_lo:ear_hi]
    good_e = ew > (w_est * 0.50)
    head_w_px = float(np.percentile(ew[good_e], 92)) if np.any(good_e) else w_est
    if np.any(good_e):
        head_cx_px = 0.5 * (float(row_xl[ear_lo:ear_hi][good_e].min()) + float(row_xr[ear_lo:ear_hi][good_e].max()))
    else:
        head_cx_px = float(0.5 * (x0 + x1))
    return y0, y_neck, head_w_px, head_cx_px


def extract_smplx_3d_landmarks(
    verts: np.ndarray,
    joints: np.ndarray,
    weights: np.ndarray,
) -> dict[str, np.ndarray]:
    """Derive canonical 3D facial & head landmarks on fitted SMPL-X surface."""
    neck_y = float(joints[12, 1])
    eye_y = float(0.5 * (joints[23, 1] + joints[24, 1]))
    # Eye corneas sit ~2.2 cm in front of eyeball centers
    l_eye = joints[23] + np.array([0.0, 0.0, 0.022], dtype=np.float64)
    r_eye = joints[24] + np.array([0.0, 0.0, 0.022], dtype=np.float64)

    nose_m = (np.abs(verts[:, 0]) < 0.020) & (verts[:, 1] > eye_y - 0.045) & (verts[:, 1] < eye_y + 0.005) & (verts[:, 2] > 0.05)
    nose_tip = verts[nose_m][np.argmax(verts[nose_m][:, 2])] if np.any(nose_m) else np.array([0.0, eye_y - 0.028, 0.12], dtype=np.float64)

    mouth_m = (np.abs(verts[:, 0]) < 0.015) & (verts[:, 1] > eye_y - 0.080) & (verts[:, 1] < eye_y - 0.050) & (verts[:, 2] > 0.05)
    mouth_center = verts[mouth_m].mean(axis=0) if np.any(mouth_m) else np.array([0.0, eye_y - 0.064, 0.10], dtype=np.float64)

    chin_m = (np.abs(verts[:, 0]) < 0.022) & (verts[:, 1] > neck_y + 0.02) & (verts[:, 1] < eye_y - 0.08) & (verts[:, 2] > 0.055)
    chin_tip = verts[chin_m][np.argmin(verts[chin_m][:, 1])] if np.any(chin_m) else np.array([0.0, eye_y - 0.11, 0.08], dtype=np.float64)

    crown_top = verts[int(np.argmax(verts[:, 1]))]
    head_band = verts[np.abs(verts[:, 1] - eye_y) < 0.020]
    head_x_min = float(head_band[:, 0].min()) if len(head_band) else -0.09
    head_x_max = float(head_band[:, 0].max()) if len(head_band) else +0.09
    left_ear = np.array([head_x_max, eye_y - 0.012, 0.005], dtype=np.float64)
    right_ear = np.array([head_x_min, eye_y - 0.012, 0.005], dtype=np.float64)
    neck_center = np.array([0.0, neck_y + 0.020, 0.005], dtype=np.float64)

    return {
        "left_eye": l_eye,
        "right_eye": r_eye,
        "nose_tip": nose_tip,
        "mouth_center": mouth_center,
        "chin_tip": chin_tip,
        "crown_top": crown_top,
        "left_ear": left_ear,
        "right_ear": right_ear,
        "neck_center": neck_center,
    }


def _fit_pinhole_from_landmarks(
    pts_3d: np.ndarray,
    pts_2d: np.ndarray,
    cam_pos: np.ndarray,
    fwd: np.ndarray,
    right: np.ndarray,
    true_up: np.ndarray,
) -> tuple[float, float, float]:
    """Closed-form least-squares fit of (fx=fy, cx, cy) mapping pts_3d -> pts_2d."""
    rel = pts_3d - cam_pos[None, :]
    zc = np.maximum(rel @ fwd, 0.08)
    xn = (rel @ right) / zc
    yn = (rel @ true_up) / zc
    u = pts_2d[:, 0]
    v = pts_2d[:, 1]
    dx = xn - xn.mean()
    dy = (-yn) - (-yn).mean()
    du = u - u.mean()
    dv = v - v.mean()
    denom = float(np.sum(dx * dx + dy * dy))
    f_px = float(np.sum(dx * du + dy * dv) / max(denom, 1e-8))
    f_px = max(f_px, 50.0)
    cx = float(u.mean() - f_px * xn.mean())
    cy = float(v.mean() + f_px * yn.mean())
    return f_px, cx, cy


def calibrate_camera_for_view(
    view_key: str,
    pil_img: Image.Image,
    verts: np.ndarray,
    faces: np.ndarray,
    joints: np.ndarray,
    weights: np.ndarray,
    height_m: float,
    landmarks: dict | None = None,
) -> CameraModel:
    """Calibrate pinhole intrinsics/extrinsics by aligning 3D body/head projection to image foreground/landmarks."""
    pil_t = ImageOps.exif_transpose(pil_img)
    orig_w, orig_h = pil_t.size
    max_work = 1280
    scale_work = min(1.0, max_work / float(max(orig_w, orig_h)))
    if scale_work < 1.0:
        pil_t = pil_t.resize((max(64, int(round(orig_w * scale_work))), max(64, int(round(orig_h * scale_work)))), Image.BILINEAR)

    rgb, fg_matte, bbox_mask = _extract_foreground_and_bbox_mask(pil_t)
    img_h, img_w = rgb.shape[:2]
    y0_fg, y1_fg, x0_fg, x1_fg = _largest_fg_bbox(bbox_mask, thresh=0.35)
    fg_h = max(float(y1_fg - y0_fg), img_h * 0.20)
    fg_w = max(float(x1_fg - x0_fg), img_w * 0.10)

    neck_y = float(joints[12, 1])  # J_NECK = 12
    head_y_top = float(verts[:, 1].max())
    head_mask = (weights[:, 12] + weights[:, 15]) > 0.35
    if not np.any(head_mask):
        head_mask = verts[:, 1] >= (neck_y - 0.02)
    head_pts = verts[head_mask]
    head_z_mid = float(0.5 * (head_pts[:, 2].min() + head_pts[:, 2].max()))
    head_h_m = max(float(head_pts[:, 1].max() - (neck_y - 0.025)), 0.18)
    head_w_m = max(float(head_pts[:, 0].max() - head_pts[:, 0].min()), 0.14)
    head_center = np.array([0.0, float(0.5 * (head_pts[:, 1].max() + (neck_y - 0.025))), head_z_mid], dtype=np.float64)

    is_head = view_key.startswith("hd_")
    is_crown = view_key == "hd_crown"

    if not is_head:
        cam_dist = 2.15
        dir_map = {
            "fb_front": np.array([0.0, 0.0, 1.0]),
            "fb_left": np.array([1.0, 0.0, 0.0]),
            "fb_back": np.array([0.0, 0.0, -1.0]),
            "fb_right": np.array([-1.0, 0.0, 0.0]),
        }
        d_vec = dir_map[view_key]
        target = np.array([0.0, height_m * 0.50, 0.0], dtype=np.float64)
        cam_pos = target + d_vec * cam_dist
        fwd, right, true_up = _compute_camera_basis(cam_pos, target)

        # Project mesh verts at unit focal length to align bounding box accurately
        rel = verts - cam_pos[None, :]
        x_n = (rel @ right) / np.maximum(rel @ fwd, 0.1)
        y_n = (rel @ true_up) / np.maximum(rel @ fwd, 0.1)
        span_y = max(float(y_n.max() - y_n.min()), 1e-4)
        span_x = max(float(x_n.max() - x_n.min()), 1e-4)
        # Prefer vertical fit because fullbody capture always contains foot-to-head
        f_px = fg_h / span_y
        # Center vertically on foreground bbox midpoint & horizontally using matched torso region
        mid_n_y = 0.5 * (y_n.max() + y_n.min())
        torso_v = (verts[:, 1] >= height_m * 0.45) & (verts[:, 1] <= height_m * 0.82)
        torso_nx = float(x_n[torso_v].mean()) if np.any(torso_v) else 0.5 * float(x_n.max() + x_n.min())
        ys_t, xs_t = np.where(bbox_mask[int(y0_fg + fg_h * 0.18):int(y0_fg + fg_h * 0.55), :] > 0.35)
        fg_cx = float(xs_t.mean()) if len(xs_t) > 50 else 0.5 * (x0_fg + x1_fg)
        fg_cy = 0.5 * (y0_fg + y1_fg)
        cx = fg_cx - f_px * torso_nx
        cy = fg_cy + f_px * mid_n_y
        base_weight = 1.0
    elif not is_crown:
        cam_dist = 0.85
        ang_map = {
            "hd_front": 0.0,
            "hd_left45": math.radians(45.0),
            "hd_right45": -math.radians(45.0),
        }
        ang = ang_map[view_key]
        d_vec = np.array([math.sin(ang), 0.0, math.cos(ang)], dtype=np.float64)
        target = head_center.copy()
        cam_pos = target + d_vec * cam_dist
        fwd, right, true_up = _compute_camera_basis(cam_pos, target)

        # Restrict calibration points strictly to skull/face above chin-neck crease (matches _extract_head_roi_from_matte)
        skull_pts = verts[(verts[:, 1] >= (neck_y + 0.020)) & ((weights[:, 12] + weights[:, 15]) > 0.35)]
        if len(skull_pts) < 30:
            skull_pts = head_pts
        rel_h = skull_pts - cam_pos[None, :]
        x_n = (rel_h @ right) / np.maximum(rel_h @ fwd, 0.08)
        y_n = (rel_h @ true_up) / np.maximum(rel_h @ fwd, 0.08)
        span_x = max(float(x_n.max() - x_n.min()), 1e-4)

        y_hd_top, y_hd_bot, head_fg_w, head_fg_cx = _extract_head_roi_from_matte(bbox_mask, is_crown=False)
        # Head ear-to-ear width is invariant regardless of how much shoulder/chest appears at frame bottom
        f_px = head_fg_w / span_x
        cx = head_fg_cx - f_px * (0.5 * (x_n.max() + x_n.min()))
        if y_hd_top <= 2:
            # Top of scalp clipped at upper image border -> anchor vertically on neck constriction instead
            neck_anchor = np.array([0.0, neck_y + 0.030, head_z_mid], dtype=np.float64) - cam_pos
            yn_neck = float((neck_anchor @ true_up) / max(float(neck_anchor @ fwd), 0.08))
            cy = float(y_hd_bot) + f_px * yn_neck
        else:
            cy = float(y_hd_top) + f_px * float(y_n.max())
        base_weight = 5.0 if view_key == "hd_front" else 3.8
    else:
        # hd_crown: overhead front-tilted camera looking down onto scalp/crown
        target = np.array([0.0, head_y_top - 0.075, head_z_mid], dtype=np.float64)
        cam_pos = np.array([0.0, head_y_top + 0.48, head_z_mid + 0.24], dtype=np.float64)
        fwd, right, true_up = _compute_camera_basis(cam_pos, target)

        crown_pts = verts[verts[:, 1] >= (neck_y + 0.035)]
        if len(crown_pts) < 20:
            crown_pts = head_pts
        rel_c = crown_pts - cam_pos[None, :]
        x_n = (rel_c @ right) / np.maximum(rel_c @ fwd, 0.08)
        y_n = (rel_c @ true_up) / np.maximum(rel_c @ fwd, 0.08)
        span_x = max(float(x_n.max() - x_n.min()), 1e-4)

        y_cr_top, y_cr_bot, crown_fg_w, crown_fg_cx = _extract_head_roi_from_matte(bbox_mask, is_crown=True)
        f_px = crown_fg_w / span_x
        cx = crown_fg_cx - f_px * 0.5 * (x_n.max() + x_n.min())
        # Anchor scalp back-top edge accurately to y_cr_top
        cy = float(y_cr_top) + f_px * float(y_n.max())
        base_weight = 3.8

    zw = zh = 256
    # Optional landmark-guided closed-form least-squares refinement for sub-pixel alignment
    if landmarks:
        lm3d_map = extract_smplx_3d_landmarks(verts, joints, weights)
        if view_key == "hd_crown":
            pitch_deg = float(landmarks.get("pitch_deg", 86.0))
            rad = math.radians(pitch_deg)
            target = np.array([0.0, head_y_top - 0.095, head_z_mid - 0.010], dtype=np.float64)
            cam_pos = target + np.array([0.0, 0.55 * math.sin(rad), 0.55 * math.cos(rad)], dtype=np.float64)
            fwd, right, true_up = _compute_camera_basis(cam_pos, target)
            # In overhead crown photos, top edge corresponds to upper-back hair whirl rather than anatomical vertex apex
            lm3d_map["crown_top"] = np.array([0.0, head_y_top - 0.022, head_z_mid - 0.078], dtype=np.float64)
        elif view_key in ("hd_left45", "hd_right45") and "yaw_deg" in landmarks:
            ang = math.radians(float(landmarks["yaw_deg"]))
            d_vec = np.array([math.sin(ang), 0.0, math.cos(ang)], dtype=np.float64)
            cam_pos = head_center + d_vec * 0.85
            fwd, right, true_up = _compute_camera_basis(cam_pos, head_center)

        pts3, pts2 = [], []
        for k_name, p3 in lm3d_map.items():
            if k_name in landmarks and isinstance(landmarks[k_name], (list, tuple)) and len(landmarks[k_name]) == 2:
                pts3.append(p3)
                pts2.append([float(landmarks[k_name][0]) * scale_work, float(landmarks[k_name][1]) * scale_work])
        if len(pts3) >= 2:
            f_px, cx, cy = _fit_pinhole_from_landmarks(
                np.array(pts3, dtype=np.float64),
                np.array(pts2, dtype=np.float64),
                cam_pos, fwd, right, true_up,
            )
            if not is_head and "crown_top" in landmarks and "neck_center" in landmarks:
                # 2 vertical landmarks can overestimate focal length so lateral skull spills into background
                crown_v = float(landmarks["crown_top"][1]) * scale_work
                neck_v = float(landmarks["neck_center"][1]) * scale_work
                r_lo = max(0, int(round(crown_v + 12.0)))
                r_hi = min(img_h, int(round(crown_v + 0.60 * max(neck_v - crown_v, 30.0))))
                head_widths = []
                for rr in range(r_lo, r_hi):
                    xs_fg = np.where(bbox_mask[rr] > 0.35)[0]
                    if len(xs_fg) >= 4:
                        head_widths.append(float(xs_fg.max() - xs_fg.min() + 1.0))
                if head_widths:
                    fg_head_w_px = float(np.percentile(head_widths, 85))
                    rel_hd = head_pts - cam_pos[None, :]
                    uh = f_px * ((rel_hd @ right) / np.maximum(rel_hd @ fwd, 0.08))
                    proj_head_w_px = max(float(uh.max() - uh.min()), 1e-4)
                    if proj_head_w_px > fg_head_w_px * 1.06 and fg_head_w_px > 20.0:
                        f_px = max(f_px * (fg_head_w_px * 0.98 / proj_head_w_px), 50.0)
                        rel_anc = np.array(pts3[0], dtype=np.float64) - cam_pos
                        za = max(float(rel_anc @ fwd), 0.08)
                        cx = float(pts2[0][0] - f_px * ((rel_anc @ right) / za))
                        cy = float(pts2[0][1] + f_px * ((rel_anc @ true_up) / za))

    z_buf = _render_perspective_zbuf(
        verts, faces, cam_pos, fwd, right, true_up, f_px, f_px, cx, cy, img_w, img_h, zw=zw, zh=zh
    )
    return CameraModel(
        name=view_key,
        cam_pos=cam_pos,
        fwd=fwd,
        right=right,
        true_up=true_up,
        fx=f_px,
        fy=f_px,
        cx=cx,
        cy=cy,
        img_w=img_w,
        img_h=img_h,
        rgb=rgb,
        fg_matte=fg_matte,
        z_buf=z_buf,
        zh=zh,
        zw=zw,
        is_head=is_head,
        is_crown=is_crown,
        base_weight=base_weight,
    )


def rasterize_mesh_uv_gbuffer(
    uv_verts: np.ndarray,
    uv_coords: np.ndarray,
    uv_faces: np.ndarray,
    uv_normals: np.ndarray,
    gsize: int = 1024,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Rasterize Front+Back split UV mesh onto a (gsize, gsize) 3D pos & normal G-buffer with 4px seam dilation."""
    pos_buf = np.zeros((gsize, gsize, 3), dtype=np.float64)
    norm_buf = np.zeros((gsize, gsize, 3), dtype=np.float64)
    valid_buf = np.zeros((gsize, gsize), dtype=bool)

    px = uv_coords[:, 0] * (gsize - 1)
    py = (1.0 - uv_coords[:, 1]) * (gsize - 1)

    x0, x1, x2 = px[uv_faces[:, 0]], px[uv_faces[:, 1]], px[uv_faces[:, 2]]
    y0, y1, y2 = py[uv_faces[:, 0]], py[uv_faces[:, 1]], py[uv_faces[:, 2]]
    v0, v1, v2 = uv_verts[uv_faces[:, 0]], uv_verts[uv_faces[:, 1]], uv_verts[uv_faces[:, 2]]
    n0, n1, n2 = uv_normals[uv_faces[:, 0]], uv_normals[uv_faces[:, 1]], uv_normals[uv_faces[:, 2]]

    area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
    valid_tri = np.where(np.abs(area) > 1e-4)[0]

    min_x = np.clip(np.floor(np.minimum(np.minimum(x0, x1), x2)).astype(int), 0, gsize - 1)
    max_x = np.clip(np.ceil(np.maximum(np.maximum(x0, x1), x2)).astype(int), 0, gsize - 1)
    min_y = np.clip(np.floor(np.minimum(np.minimum(y0, y1), y2)).astype(int), 0, gsize - 1)
    max_y = np.clip(np.ceil(np.maximum(np.maximum(y0, y1), y2)).astype(int), 0, gsize - 1)

    for ti in valid_tri:
        ix0, ix1 = min_x[ti], max_x[ti]
        iy0, iy1 = min_y[ti], max_y[ti]
        if ix1 < ix0 or iy1 < iy0:
            continue
        gx, gy = np.meshgrid(np.arange(ix0, ix1 + 1) + 0.5, np.arange(iy0, iy1 + 1) + 0.5)
        inv_a = 1.0 / area[ti]
        w0 = ((x1[ti] - gx) * (y2[ti] - gy) - (y1[ti] - gy) * (x2[ti] - gx)) * inv_a
        w1 = ((x2[ti] - gx) * (y0[ti] - gy) - (y2[ti] - gy) * (x0[ti] - gx)) * inv_a
        w2 = 1.0 - w0 - w1
        inside = (w0 >= -0.02) & (w1 >= -0.02) & (w2 >= -0.02)
        if not np.any(inside):
            continue
        ys_i, xs_i = np.where(inside)
        py_s, px_s = iy0 + ys_i, ix0 + xs_i
        cw0 = w0[ys_i, xs_i][:, None]
        cw1 = w1[ys_i, xs_i][:, None]
        cw2 = w2[ys_i, xs_i][:, None]
        pos_buf[py_s, px_s] = cw0 * v0[ti] + cw1 * v1[ti] + cw2 * v2[ti]
        n_s = cw0 * n0[ti] + cw1 * n1[ti] + cw2 * n2[ti]
        norm_buf[py_s, px_s] = n_s / np.maximum(np.linalg.norm(n_s, axis=1, keepdims=True), 1e-12)
        valid_buf[py_s, px_s] = True

    # Pull-fill UV borders by 4 px so mipmapping/bilinear sampling never bleeds unfilled UV gutters
    for _ in range(4):
        need = ~valid_buf
        if not np.any(need):
            break
        vp = np.pad(valid_buf, 1, mode="constant", constant_values=False)
        pp = np.pad(pos_buf, ((1, 1), (1, 1), (0, 0)), mode="constant", constant_values=0.0)
        np_p = np.pad(norm_buf, ((1, 1), (1, 1), (0, 0)), mode="constant", constant_values=0.0)
        cnt = np.zeros((gsize, gsize), dtype=np.float64)
        p_acc = np.zeros_like(pos_buf)
        n_acc = np.zeros_like(norm_buf)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy == 0 and dx == 0:
                    continue
                ys_sl = slice(1 + dy, gsize + 1 + dy)
                xs_sl = slice(1 + dx, gsize + 1 + dx)
                m_nbr = vp[ys_sl, xs_sl]
                cnt += m_nbr
                p_acc += pp[ys_sl, xs_sl]
                n_acc += np_p[ys_sl, xs_sl]
        fill = need & (cnt > 0)
        if not np.any(fill):
            break
        pos_buf[fill] = p_acc[fill] / cnt[fill, None]
        nf = n_acc[fill]
        norm_buf[fill] = nf / np.maximum(np.linalg.norm(nf, axis=1, keepdims=True), 1e-12)
        valid_buf[fill] = True

    return pos_buf, norm_buf, valid_buf


def _upsample_gbuffer(arr: np.ndarray, valid: np.ndarray, target_size: int) -> tuple[np.ndarray, np.ndarray]:
    """Bilinear upsample float32/64 3-channel map & mask from gsize to target_size in pure numpy."""
    gh, gw = arr.shape[:2]
    if gh == target_size and gw == target_size:
        return arr, valid
    coords = np.linspace(0.0, gh - 1.0001, target_size)
    ci = coords.astype(int)
    cf = coords - ci
    wy = cf[:, None, None]
    wx = cf[None, :, None]
    out = (
        (1.0 - wy) * (1.0 - wx) * arr[np.ix_(ci, ci)]
        + (1.0 - wy) * wx * arr[np.ix_(ci, ci + 1)]
        + wy * (1.0 - wx) * arr[np.ix_(ci + 1, ci)]
        + wy * wx * arr[np.ix_(ci + 1, ci + 1)]
    )
    vm = (
        valid[np.ix_(ci, ci)]
        & valid[np.ix_(ci, ci + 1)]
        & valid[np.ix_(ci + 1, ci)]
        & valid[np.ix_(ci + 1, ci + 1)]
    )
    return out, vm


def _sample_bilinear(img: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    H, W = img.shape[:2]
    xc = np.clip(x, 0.0, W - 1.001)
    yc = np.clip(y, 0.0, H - 1.001)
    xi = xc.astype(int)
    yi = yc.astype(int)
    fx = xc - xi
    fy = yc - yi
    if img.ndim == 3:
        fx = fx[:, None]
        fy = fy[:, None]
    return (
        (1.0 - fx) * (1.0 - fy) * img[yi, xi]
        + fx * (1.0 - fy) * img[yi, xi + 1]
        + (1.0 - fx) * fy * img[yi + 1, xi]
        + fx * fy * img[yi + 1, xi + 1]
    )


def _project_camera_onto_atlas(
    cam: CameraModel,
    pos_atlas: np.ndarray,
    norm_atlas: np.ndarray,
    valid_atlas: np.ndarray,
    neck_y: float,
    head_y_top: float,
    chunk_rows: int = 256,
) -> tuple[np.ndarray, np.ndarray]:
    """Project one calibrated view onto (H, W) atlas -> (rgb_layer (H,W,3), weight_layer (H,W))."""
    H, W = pos_atlas.shape[:2]
    rgb_out = np.zeros((H, W, 3), dtype=np.float64)
    w_out = np.zeros((H, W), dtype=np.float64)

    for r0 in range(0, H, chunk_rows):
        r1 = min(r0 + chunk_rows, H)
        vm = valid_atlas[r0:r1]
        if not np.any(vm):
            continue
        p = pos_atlas[r0:r1][vm]
        n = norm_atlas[r0:r1][vm]

        rel = p - cam.cam_pos[None, :]
        dist = np.linalg.norm(rel, axis=1)
        v_dir = -rel / np.maximum(dist[:, None], 1e-8)
        cos_view = np.einsum("ij,ij->i", n, v_dir)
        if cam.name == "hd_front":
            # Keep recessed eyelids/nostrils/mouth creases filled by hd_front while protecting outer ear rims
            cos_thresh = np.where((np.abs(p[:, 0]) < 0.055) & (p[:, 1] > neck_y + 0.075), 0.10, 0.30)
        elif cam.is_head and not cam.is_crown:
            cos_thresh = 0.24
        else:
            cos_thresh = 0.22
        keep = cos_view > cos_thresh
        if not np.any(keep):
            continue

        z_c = rel @ cam.fwd
        keep &= z_c > 0.08
        if not np.any(keep):
            continue

        x_c = rel @ cam.right
        y_c = rel @ cam.true_up
        u_px = cam.fx * (x_c / np.maximum(z_c, 0.08)) + cam.cx
        v_px = cam.cy - cam.fy * (y_c / np.maximum(z_c, 0.08))
        keep &= (u_px >= 1.0) & (u_px < cam.img_w - 2.0) & (v_px >= 1.0) & (v_px < cam.img_h - 2.0)
        if not np.any(keep):
            continue

        idx_k = np.where(keep)[0]
        uk = u_px[idx_k]
        vk = v_px[idx_k]
        zk = z_c[idx_k]
        pk = p[idx_k]
        cvk = cos_view[idx_k]

        # Z-buffer visibility check (1.8 cm tolerance for perspective mesh discretization)
        zx = np.clip((uk * (cam.zw / cam.img_w)).astype(int), 0, cam.zw - 1)
        zy = np.clip((vk * (cam.zh / cam.img_h)).astype(int), 0, cam.zh - 1)
        z_ref = cam.z_buf[zy, zx]
        vis = zk <= (z_ref + 0.018)
        if not np.any(vis):
            continue

        idx_v = idx_k[vis]
        uv_f = uk[vis]
        vv_f = vk[vis]
        pv = pk[vis]
        cvv = cvk[vis]

        fg_w = _sample_bilinear(cam.fg_matte, uv_f, vv_f)
        good_fg = fg_w > 0.08
        if not np.any(good_fg):
            continue

        idx_g = idx_v[good_fg]
        ug = uv_f[good_fg]
        vg = vv_f[good_fg]
        pg = pv[good_fg]
        cvg = cvv[good_fg]
        fg_g = fg_w[good_fg]

        # Smooth grazing-angle falloff + anatomical region weighting
        if cam.is_head and not cam.is_crown:
            floor_cos = np.where((cam.name == "hd_front") & (np.abs(pg[:, 0]) < 0.055), 0.08, 0.24)
            ang_w = np.clip((cvg - floor_cos) / np.maximum(1.0 - floor_cos, 1e-4), 0.0, 1.0) ** 2.4
        else:
            ang_w = np.clip((cvg - 0.18) / 0.82, 0.0, 1.0) ** 2.2
        w_pix = cam.base_weight * ang_w * fg_g

        if cam.is_head:
            # Smooth feather at lower neck so head closeup blends cleanly into fullbody neck/chest
            if not cam.is_crown:
                head_blend = np.clip((pg[:, 1] - (neck_y - 0.015)) / 0.055, 0.0, 1.0)
            else:
                crown_y_lo = head_y_top - 0.145
                head_blend = np.clip((pg[:, 1] - crown_y_lo) / 0.045, 0.0, 1.0)
            w_pix *= head_blend

        cols = _sample_bilinear(cam.rgb, ug, vg)
        rs, cs = np.where(vm)
        rs_g = rs[idx_g] + r0
        cs_g = cs[idx_g]
        rgb_out[rs_g, cs_g] = cols
        w_out[rs_g, cs_g] = w_pix

    return rgb_out, w_out


def _harmonize_body_skin_atlas(
    base_atlas: np.ndarray,
    pos_atlas: np.ndarray,
    valid_atlas: np.ndarray,
    sampled_skin_rgb: np.ndarray,
    joints: np.ndarray,
    height_m: float,
    sampled_hair_rgb: np.ndarray | None = None,
) -> np.ndarray:
    """Re-tint unified body skin + realistic scalp hair base matched to the user's photos."""
    H, W = base_atlas.shape[:2]
    px = np.arange(W, dtype=np.float64) + 0.5
    py = np.arange(H, dtype=np.float64) + 0.5
    u_grid, py_grid = np.meshgrid(px / W, py / H)
    v_grid = 1.0 - py_grid
    y_world = np.where(valid_atlas, pos_atlas[:, :, 1], ((v_grid - 0.02) / 0.96) * height_m)
    is_front_half = u_grid < 0.50
    x_world = np.where(
        valid_atlas,
        pos_atlas[:, :, 0],
        np.where(is_front_half, ((u_grid - 0.25) / 0.46) * 1.30, -((u_grid - 0.75) / 0.46) * 1.30),
    )
    z_world = np.where(valid_atlas, pos_atlas[:, :, 2], np.where(is_front_half, 0.05, -0.05))

    rng = np.random.default_rng(7)
    grain = rng.normal(0.0, 1.8, size=(H, W, 1))
    neck_y = float(joints[12, 1])
    eye_y = float(0.5 * (joints[23, 1] + joints[24, 1])) if len(joints) > 24 else float(neck_y + 0.20)
    pelvis_y = float(joints[0, 1])
    lhip_y = float(joints[1, 1])

    out = np.empty_like(base_atlas, dtype=np.float64)
    out[:, :, :] = sampled_skin_rgb[None, None, :] + grain

    # Subtle anatomical collarbone & upper chest ambient contour matched to user's skin tone
    neck_band = np.exp(-((y_world - (neck_y - 0.010)) / 0.036) ** 2) * (np.abs(x_world) < 0.12)
    out -= neck_band[:, :, None] * np.array([12.0, 11.0, 10.0])

    # Soft scalp & back-head hair base (prevents bald beige patches on upper back / crown gaps)
    hair_rgb = np.array([30.0, 27.0, 26.0], dtype=np.float64) if sampled_hair_rgb is None else sampled_hair_rgb
    in_head_x = np.abs(x_world) < 0.135
    back_hair_a = np.clip((y_world - (neck_y + 0.045)) / 0.020, 0.0, 1.0) * (z_world < 0.015) * in_head_x
    front_hair_a = np.clip((y_world - (eye_y + 0.024)) / 0.018, 0.0, 1.0) * (z_world >= 0.015) * in_head_x
    sideburn_a = (
        np.clip((y_world - (eye_y - 0.008)) / 0.016, 0.0, 1.0)
        * np.clip((np.abs(x_world) - 0.064) / 0.012, 0.0, 1.0)
        * (z_world < 0.045)
        * in_head_x
    )
    # Keep outer ears skin-colored
    ear_keep = ((np.abs(x_world) > 0.070) & (z_world > -0.022) & (y_world < eye_y + 0.022) & (y_world > neck_y + 0.06))
    hair_alpha = np.maximum(np.maximum(back_hair_a, front_hair_a), sideburn_a) * np.where(ear_keep, 0.0, 1.0)
    strand = np.sin(x_world * 380.0 + y_world * 90.0) * 3.8
    hair_layer = np.clip(hair_rgb[None, None, :] + grain * 1.1 + strand[:, :, None], 0.0, 255.0)
    out = out * (1.0 - hair_alpha[:, :, None]) + hair_layer * hair_alpha[:, :, None]

    # Keep fitted athletic briefs and sneakers clean on pelvis/feet
    brief_top = pelvis_y + 0.035
    brief_bot = lhip_y - 0.095
    in_brief = (y_world <= brief_top) & (y_world >= brief_bot) & (np.abs(x_world) < 0.23)
    out[in_brief] = np.array([34.0, 40.0, 52.0]) + grain[in_brief] * 0.6

    in_shoe = (y_world <= 0.088) & (np.abs(x_world) < 0.28)
    out[in_shoe] = np.array([218.0, 218.0, 216.0]) + grain[in_shoe] * 0.6
    in_sole = (y_world <= 0.022) & (np.abs(x_world) < 0.28)
    out[in_sole] = np.array([138.0, 114.0, 92.0])
    return np.clip(out, 0.0, 255.0)


def bake_multiview_onto_atlas(
    base_atlas: np.ndarray,
    uv_verts: np.ndarray,
    uv_coords: np.ndarray,
    uv_faces: np.ndarray,
    uv_normals: np.ndarray,
    raw_verts: np.ndarray,
    raw_faces: np.ndarray,
    joints: np.ndarray,
    weights: np.ndarray,
    height_m: float,
    multiview_dir: Path,
    body_bake_mode: str = "full",
) -> tuple[np.ndarray, list[str]]:
    """Bake discovered multi-view fullbody + head photos seamlessly onto unified PBR atlas."""
    found = discover_multiview_images(multiview_dir)
    if not found:
        return base_atlas, []

    landmarks_all: dict = {}
    lm_path = multiview_dir / "landmarks.json"
    if lm_path.is_file():
        landmarks_all = json.loads(lm_path.read_text(encoding="utf-8"))

    H, W = base_atlas.shape[:2]
    neck_y = float(joints[12, 1])
    head_y_top = float(raw_verts[:, 1].max())

    # 1) Build exact UV G-buffer (at 1024 -> upsample to HxW for sub-pixel sharp projection)
    gsize = min(1024, H)
    pos_g, norm_g, valid_g = rasterize_mesh_uv_gbuffer(uv_verts, uv_coords, uv_faces, uv_normals, gsize=gsize)
    pos_atlas, valid_atlas = _upsample_gbuffer(pos_g, valid_g, H)
    norm_atlas, _ = _upsample_gbuffer(norm_g, valid_g, H)
    norm_atlas /= np.maximum(np.linalg.norm(norm_atlas, axis=2, keepdims=True), 1e-12)

    # 2) Calibrate each discovered view and project (high-res head closeups first)
    if body_bake_mode == "head_skin":
        # Project head closeups + back/side fullbody views restricted to head/hair/neck collar zone
        order = ["hd_front", "hd_left45", "hd_right45", "hd_crown", "fb_back", "fb_left", "fb_right"]
    else:
        order = ["hd_front", "hd_left45", "hd_right45", "hd_crown", "fb_front", "fb_left", "fb_right", "fb_back"]

    # Precompute strict neck/shoulder collar cutoff for head_skin mode (keeps black T-shirt collar off clavicles & traps)
    px_w = pos_atlas[:, :, 0]
    py_w = pos_atlas[:, :, 1]
    pz_w = pos_atlas[:, :, 2]
    eye_y_w = float(0.5 * (joints[23, 1] + joints[24, 1])) if len(joints) > 24 else float(neck_y + 0.20)
    is_nape = (pz_w < -0.042) & (np.abs(px_w) < 0.072)
    front_neck_f = np.clip((py_w - (neck_y + 0.043)) / 0.032, 0.0, 1.0)
    neck_lat_below = np.where(py_w < neck_y + 0.088, np.clip((0.068 - np.abs(px_w)) / 0.018, 0.0, 1.0), 1.0)
    front_neck_mask = front_neck_f * neck_lat_below
    nape_neck_mask = np.clip((py_w - (neck_y + 0.026)) / 0.030, 0.0, 1.0)
    head_skin_neck_mask = np.where(is_nape, nape_neck_mask, front_neck_mask)

    layers: list[tuple[str, np.ndarray, np.ndarray]] = []
    for key in order:
        if key not in found:
            continue
        with Image.open(found[key]) as pim:
            cam = calibrate_camera_for_view(
                key, pim, raw_verts, raw_faces, joints, weights, height_m,
                landmarks=landmarks_all.get(key) if isinstance(landmarks_all, dict) else None,
            )
        l_rgb, l_w = _project_camera_onto_atlas(cam, pos_atlas, norm_atlas, valid_atlas, neck_y, head_y_top)
        if body_bake_mode == "head_skin":
            if key.startswith("fb_"):
                l_w = l_w * head_skin_neck_mask * 1.8
            elif key != "hd_crown":
                l_w = l_w * head_skin_neck_mask

        if key in ("hd_left45", "hd_right45") and any(name == "hd_front" for name, _, _ in layers):
            # Preserve 100% crisp frontal eyes/nose/mouth from hd_front without 45-deg parallax ghosting
            cx_m = np.clip((0.052 - np.abs(px_w)) / 0.018, 0.0, 1.0)
            cy_m = (
                np.clip((py_w - (neck_y + 0.075)) / 0.025, 0.0, 1.0)
                * np.clip(((eye_y_w + 0.036) - py_w) / 0.020, 0.0, 1.0)
            )
            cz_m = np.clip((norm_atlas[:, :, 2] - 0.50) / 0.25, 0.0, 1.0)
            l_w = l_w * (1.0 - 0.88 * cx_m * cy_m * cz_m)

        if float(l_w.max()) > 1e-4:
            layers.append((key, l_rgb, l_w))

    if not layers:
        return base_atlas, []

    # 3) Harmonize exposure/white-balance across views against primary frontal anchor
    anchor_name, anchor_rgb, anchor_w = layers[0]
    sampled_skin_rgb = np.array([218.0, 173.0, 148.0], dtype=np.float64)
    skin_ref_mask = (
        (anchor_w > np.percentile(anchor_w[anchor_w > 0], 55))
        & (pos_atlas[:, :, 1] >= neck_y + 0.03)
        & (pos_atlas[:, :, 1] <= neck_y + 0.16)
        & (anchor_rgb[:, :, 0] > anchor_rgb[:, :, 2] + 12.0)
    )
    if int(skin_ref_mask.sum()) < 80:
        skin_ref_mask = (anchor_w > (0.45 * float(anchor_w.max()))) & (anchor_rgb[:, :, 0] > anchor_rgb[:, :, 2] + 10.0)
    if int(skin_ref_mask.sum()) > 30:
        lum = anchor_rgb[skin_ref_mask].mean(axis=1)
        # Mid-to-bright cheeks/neck (exclude shadow crevices and specular spikes)
        sel = (lum >= np.percentile(lum, 35)) & (lum <= np.percentile(lum, 85))
        sampled_skin_rgb = np.median(anchor_rgb[skin_ref_mask][sel if np.any(sel) else slice(None)], axis=0)

    sampled_hair_rgb = np.array([30.0, 27.0, 26.0], dtype=np.float64)
    hair_samples = []
    for lname, lrgb, lw in layers:
        if lname in ("hd_front", "hd_crown") and float(lw.max()) > 0:
            llum = lrgb.mean(axis=2)
            hm = (
                (lw > np.percentile(lw[lw > 0], 45))
                & (pos_atlas[:, :, 1] >= head_y_top - 0.09)
                & (llum < 95.0)
                & ((lrgb[:, :, 2] - lrgb[:, :, 0]) < 18.0)
            )
            if int(hm.sum()) > 20:
                hair_samples.append(lrgb[hm])
    if hair_samples:
        hair_cat = np.concatenate(hair_samples, axis=0)
        if len(hair_cat) >= 50:
            sampled_hair_rgb = np.median(hair_cat, axis=0)

    if body_bake_mode == "head_skin":
        harmonized_base = _harmonize_body_skin_atlas(
            base_atlas, pos_atlas, valid_atlas, sampled_skin_rgb, joints, height_m,
            sampled_hair_rgb=sampled_hair_rgb,
        )
    else:
        harmonized_base = base_atlas.copy()
        if int(skin_ref_mask.sum()) > 30:
            lum = anchor_rgb[skin_ref_mask].mean(axis=1)
            bright_cut = np.percentile(lum, 55)
            ref_skin = np.median(anchor_rgb[skin_ref_mask][lum >= bright_cut], axis=0)
            base_skin = np.median(harmonized_base[skin_ref_mask][lum >= bright_cut], axis=0)
            skin_gain = np.clip(ref_skin / np.maximum(base_skin, 12.0), 0.72, 1.38)
            harmonized_base = np.clip(harmonized_base * skin_gain[None, None, :], 0.0, 255.0)

    # Match each subsequent camera's exposure gain on overlapping high-confidence region
    accum_rgb = anchor_rgb * anchor_w[:, :, None]
    accum_w = anchor_w.copy()
    hd_conf = anchor_w.copy() if anchor_name.startswith("hd_") else np.zeros((H, W), dtype=np.float64)
    for name, l_rgb, l_w in layers[1:]:
        cur_mean_rgb = accum_rgb / np.maximum(accum_w[:, :, None], 1e-6)
        overlap = (accum_w > 0.20) & (l_w > 0.20)
        if int(overlap.sum()) > 200:
            tgt_med = np.median(cur_mean_rgb[overlap], axis=0)
            src_med = np.median(l_rgb[overlap], axis=0)
            gain = np.clip(tgt_med / np.maximum(src_med, 12.0), 0.80, 1.25)
            l_rgb = np.clip(l_rgb * gain[None, None, :], 0.0, 255.0)
        if name.startswith("hd_"):
            hd_conf += l_w
            w_eff = l_w
        else:
            w_eff = l_w / (1.0 + (hd_conf / 0.85) ** 2)
        accum_rgb += l_rgb * w_eff[:, :, None]
        accum_w += w_eff

    # 4) Blend cleanly onto harmonized base layer (sharp photo contrast where confident, smooth fill in seams)
    if body_bake_mode == "head_skin":
        base_prior_w = np.where(accum_w > 0.35, 0.05, 0.22)[:, :, None]
    else:
        base_prior_w = 0.10
    final_rgb = (accum_rgb + base_prior_w * harmonized_base) / (accum_w[:, :, None] + base_prior_w)
    return np.clip(final_rgb, 0.0, 255.0), [name for name, _, _ in layers]


def resolve_garment_photos(garments_dir: Path | None, asset_id: str) -> tuple[Path | None, Path | None]:
    """Resolve front & back flat-lay garment photos matching A's capture spec naming."""
    if garments_dir is None or not garments_dir.is_dir():
        return None, None
    exts = (".png", ".jpg", ".jpeg", ".webp")
    front_names = (f"{asset_id}_front_open", f"{asset_id}_front") if asset_id == "outer-001" else (f"{asset_id}_front",)
    front_path: Path | None = None
    for name in front_names:
        for ext in exts:
            cand = garments_dir / f"{name}{ext}"
            if cand.is_file():
                front_path = cand
                break
        if front_path is not None:
            break

    back_path: Path | None = None
    for ext in exts:
        cand = garments_dir / f"{asset_id}_back{ext}"
        if cand.is_file():
            back_path = cand
            break
    return front_path, back_path


def bake_flatlay_garment_texture(
    base_tex: Image.Image,
    uv_coords: np.ndarray,
    uv_faces: np.ndarray,
    front_path: Path | None,
    back_path: Path | None,
) -> Image.Image:
    """Map real flat-lay front/back garment photos onto Front [0..0.5) & Back [0.5..1.0] UV regions."""
    if front_path is None and back_path is None:
        return base_tex

    base_arr = np.array(base_tex.convert("RGB"), dtype=np.float64)
    H, W = base_arr.shape[:2]

    def load_fg(path: Path) -> tuple[np.ndarray, np.ndarray, tuple[int, int, int, int], np.ndarray]:
        with Image.open(path) as pim:
            rgb, matte, bbox_mask = _extract_foreground_and_bbox_mask(pim)
        y0, y1, x0, x1 = _largest_fg_bbox(bbox_mask, thresh=0.35)
        fg_pixels = rgb[matte > 0.55]
        med_rgb = np.median(fg_pixels, axis=0) if len(fg_pixels) > 20 else np.median(rgb[y0:y1 + 1, x0:x1 + 1].reshape(-1, 3), axis=0)
        return rgb, matte, (y0, y1, x0, x1), med_rgb

    loaded_sides: dict[str, tuple[np.ndarray, np.ndarray, tuple[int, int, int, int], np.ndarray]] = {}
    if front_path is not None and front_path.is_file():
        loaded_sides["front"] = load_fg(front_path)
    if back_path is not None and back_path.is_file():
        loaded_sides["back"] = load_fg(back_path)
    if not loaded_sides:
        return base_tex

    # Calibrate synthetic weave base color to dominant flatlay fabric color so seams match 100%
    ref_med = loaded_sides.get("front", loaded_sides.get("back"))[3]
    base_med = np.median(base_arr.reshape(-1, 3), axis=0)
    tint_gain = np.clip(ref_med / np.maximum(base_med, 12.0), 0.25, 4.0)
    out = np.clip(base_arr * tint_gain[None, None, :], 0.0, 255.0)
    # Center weave variation tightly around true fabric color
    weave_delta = base_arr - base_med[None, None, :]
    out = np.clip(ref_med[None, None, :] + weave_delta * 0.45, 0.0, 255.0)

    if "front" in loaded_sides and "back" in loaded_sides:
        f_med = loaded_sides["front"][3]
        b_rgb, b_m, b_box, b_med = loaded_sides["back"]
        b_gain = np.clip(f_med / np.maximum(b_med, 12.0), 0.85, 1.18)
        loaded_sides["back"] = (np.clip(b_rgb * b_gain[None, None, :], 0.0, 255.0), b_m, b_box, f_med)

    used_v = np.unique(uv_faces)
    uv_used = uv_coords[used_v]

    for side, is_front_side in (("front", True), ("back", False)):
        if side not in loaded_sides:
            continue
        s_rgb, s_matte, (y0, y1, x0, x1), s_med = loaded_sides[side]
        half_u = (uv_used[:, 0] < 0.50) if is_front_side else (uv_used[:, 0] >= 0.50)
        pts = uv_used[half_u]
        if len(pts) < 4:
            continue
        u_min, u_max = float(pts[:, 0].min()), float(pts[:, 0].max())
        v_min, v_max = float(pts[:, 1].min()), float(pts[:, 1].max())

        px_lo = max(0, int(math.floor(u_min * (W - 1))))
        px_hi = min(W - 1, int(math.ceil(u_max * (W - 1))))
        py_lo = max(0, int(math.floor((1.0 - v_max) * (H - 1))))
        py_hi = min(H - 1, int(math.ceil((1.0 - v_min) * (H - 1))))
        if px_hi <= px_lo or py_hi <= py_lo:
            continue

        u_span = max(u_max - u_min, 1e-4)
        v_span = max(v_max - v_min, 1e-4)
        xs_grid = np.arange(px_lo, px_hi + 1, dtype=np.float64) / max(W - 1, 1)
        ys_grid = 1.0 - (np.arange(py_lo, py_hi + 1, dtype=np.float64) / max(H - 1, 1))
        ug, vg = np.meshgrid(xs_grid, ys_grid)

        nx = np.clip((ug - u_min) / u_span, 0.0, 1.0)
        ny = np.clip((v_max - vg) / v_span, 0.0, 1.0)
        sx = x0 + nx * max(x1 - x0, 1)
        sy = y0 + ny * max(y1 - y0, 1)

        sampled_rgb = _sample_bilinear(s_rgb, sx.ravel(), sy.ravel()).reshape(ny.shape + (3,))
        sampled_m = _sample_bilinear(s_matte, sx.ravel(), sy.ravel()).reshape(ny.shape)
        w_blend = np.clip((sampled_m - 0.10) / 0.70, 0.0, 1.0)[:, :, None]
        patch_base = out[py_lo:py_hi + 1, px_lo:px_hi + 1]
        out[py_lo:py_hi + 1, px_lo:px_hi + 1] = w_blend * sampled_rgb + (1.0 - w_blend) * patch_base

    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
