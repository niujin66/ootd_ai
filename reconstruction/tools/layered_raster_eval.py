"""Pure-NumPy/SciPy 8-azimuth object-ID & depth offline rasterizer for layered try-on diagnosis.

Honesty boundary:
This module renders **geometric object-ID, depth buffer, and flat-shaded normal lighting**
using pure NumPy + SciPy + stdlib zlib/struct PNG encoding (no PIL/Open3D/WebGL required).
Outputs MUST NOT be presented as PBR WebGL / Android Filament screenshots. Every exported
image carries an explicit caption watermark, and a companion ``b_handoff_manifest.json``
is emitted for B-post PBR WebGL verification at identical camera parameters.

Definitions (SAER — 屏幕异常露出比例 / Screen-space Abnormal Exposure Ratio):
- Camera: fixed perspective orbit camera, radius/target/FOV locked per framing mode,
  8 azimuths: 0, 45, 90, 135, 180, 225, 270, 315 deg (0 deg = front +Z facing origin).
- Object IDs: 0=background, 1=body, 2=inner, 3=outer, 4=bottom.
- Denominator D: pixels where ``outer`` is visible in ``solo_outer`` excluding
  legitimate exposed-edge regions (collar/hem/cuff mask, either A-post annotated or
  auto-derived geometric heuristic).
- Numerator N: pixels inside D where in ``combined`` render:
    (a) frontmost object ID is ``inner`` (2) or ``body`` (1), AND
    (b) ``depth_combined < depth_outer - depth_tolerance_m`` (default 1.5 mm).
- Connected components: 8-connectivity via ``scipy.ndimage.label`` to report
  ``largest_connected_patch_px`` and ``patch_count_ge4px``.
"""

from __future__ import annotations

import json
import math
import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

try:
    from scipy.ndimage import label as _nd_label
except Exception:  # pragma: no cover
    _nd_label = None

ID_BG = 0
ID_BODY = 1
ID_INNER = 2
ID_OUTER = 3
ID_BOTTOM = 4

DEFAULT_AZIMUTHS = (0, 45, 90, 135, 180, 225, 270, 315)
DEFAULT_TOLERANCE_M = 0.0015  # 1.5 mm depth lead

# Base linear RGB colors for clean diagnostic distinction (NOT fabric textures)
OBJECT_COLORS = {
    ID_BG: np.array([242, 244, 248], dtype=np.float32),
    ID_BODY: np.array([216, 178, 152], dtype=np.float32),
    ID_INNER: np.array([235, 242, 248], dtype=np.float32),
    ID_OUTER: np.array([42, 62, 102], dtype=np.float32),
    ID_BOTTOM: np.array([76, 98, 132], dtype=np.float32),
}

# Minimal crisp 5x7 uppercase ASCII bitmap font for PNG annotations
_FONT_5X7: dict[str, list[str]] = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11100", "10010", "10001", "10001", "10001", "10010", "11100"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "J": ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["01110", "10000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00001", "01110"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "_": ["00000", "00000", "00000", "00000", "00000", "00000", "11111"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    ":": ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
    ",": ["00000", "00000", "00000", "00000", "01100", "00100", "01000"],
    "/": ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
    "%": ["11001", "11010", "00010", "00100", "01000", "01011", "10011"],
    "+": ["00000", "00100", "00100", "11111", "00100", "00100", "00000"],
    "=": ["00000", "00000", "11111", "00000", "11111", "00000", "00000"],
    "(": ["00010", "00100", "01000", "01000", "01000", "00100", "00010"],
    ")": ["01000", "00100", "00010", "00010", "00010", "00100", "01000"],
    "|": ["00100", "00100", "00100", "00100", "00100", "00100", "00100"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def write_png_rgb(path: Path, img: np.ndarray) -> None:
    """Encode an HxWx3 uint8 RGB NumPy array to a valid PNG file using stdlib zlib."""
    arr = np.ascontiguousarray(img, dtype=np.uint8)
    h, w, c = arr.shape
    if c != 3:
        raise ValueError(f"Expected RGB HxWx3 image, got {arr.shape}")
    raw = np.concatenate([np.zeros((h, 1), dtype=np.uint8), arr.reshape(h, w * 3)], axis=1).tobytes()
    compressed = zlib.compress(raw, level=6)

    def chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", compressed) + chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def draw_text(img: np.ndarray, text: str, x: int, y: int, color: tuple[int, int, int] = (20, 28, 42), scale: int = 1) -> None:
    h, w, _ = img.shape
    cx = x
    for ch in text.upper():
        glyph = _FONT_5X7.get(ch, _FONT_5X7[" "])
        for ry, row in enumerate(glyph):
            for rx, bit in enumerate(row):
                if bit == "1":
                    y0 = y + ry * scale
                    x0 = cx + rx * scale
                    if 0 <= y0 < h and 0 <= x0 < w:
                        img[y0 : min(y0 + scale, h), x0 : min(x0 + scale, w)] = color
        cx += 6 * scale


@dataclass(frozen=True)
class MeshData:
    object_id: int
    positions: np.ndarray  # [N, 3] float32
    normals: np.ndarray  # [N, 3] float32
    faces: np.ndarray  # [M, 3] int32


@dataclass(frozen=True)
class CameraSpec:
    target: tuple[float, float, float]
    radius: float
    fov_y_deg: float
    width: int
    height: int
    near: float = 0.1
    far: float = 10.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "target": list(self.target),
            "radius": round(self.radius, 4),
            "fov_y_deg": self.fov_y_deg,
            "width": self.width,
            "height": self.height,
            "near": self.near,
            "far": self.far,
            "convention": "Y-up right-handed; azimuth 0 deg sits on +Z looking toward target; CCW around +Y",
        }


@dataclass(frozen=True)
class ViewMetrics:
    azimuth_deg: int
    outer_solo_px: int
    legitimate_excluded_px: int
    denominator_px: int
    inner_exposed_px: int
    body_exposed_px: int
    abnormal_exposed_px: int
    saer_inner: float
    saer_body: float
    saer_total: float
    saer_raw_no_exclusion: float
    largest_connected_patch_px: int
    patch_count_ge4px: int
    backface_hole_px: int
    backface_hole_rate: float
    zone_source: str


@dataclass(frozen=True)
class MultiViewEvalResult:
    views: list[ViewMetrics]
    mean_8view_saer: float
    worst_view_saer: float
    worst_azimuth_deg: int
    worst_inner_saer: float
    worst_body_saer: float
    max_connected_patch_px: int
    mean_backface_hole_rate: float
    zone_source: str
    depth_tolerance_m: float
    camera: dict[str, Any]
    summary_image_path: str | None = None
    strip_image_path: str | None = None
    extra_notes: list[str] = field(default_factory=list)


def build_camera_basis(azimuth_deg: float, cam: CameraSpec) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    rad = math.radians(azimuth_deg)
    target = np.array(cam.target, dtype=np.float64)
    eye = target + np.array([cam.radius * math.sin(rad), 0.0, cam.radius * math.cos(rad)], dtype=np.float64)
    fwd = target - eye
    fwd /= max(np.linalg.norm(fwd), 1e-8)
    up_world = np.array([0.0, 1.0, 0.0], dtype=np.float64)
    right = np.cross(fwd, up_world)
    right /= max(np.linalg.norm(right), 1e-8)
    up = np.cross(right, fwd)
    return eye, right, up, fwd


def _rasterize_meshes(
    meshes: list[MeshData],
    azimuth_deg: float,
    cam: CameraSpec,
    *,
    cull_backface: bool = False,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Rasterize meshes into (depth[H,W], obj_id[H,W], hit_world[H,W,3], rgb[H,W,3]).

    Depth is positive camera-space Z distance along the forward axis.
    """
    h, w = cam.height, cam.width
    depth_buf = np.full((h, w), np.inf, dtype=np.float32)
    id_buf = np.zeros((h, w), dtype=np.uint8)
    world_buf = np.zeros((h, w, 3), dtype=np.float32)
    rgb_buf = np.broadcast_to(OBJECT_COLORS[ID_BG], (h, w, 3)).copy()

    eye, right, up, fwd = build_camera_basis(azimuth_deg, cam)
    fy = 0.5 * h / math.tan(math.radians(cam.fov_y_deg) * 0.5)
    fx = fy
    cx = 0.5 * w
    cy = 0.5 * h
    light_dir = (0.35 * right + 0.55 * up - 0.76 * fwd)
    light_dir /= max(np.linalg.norm(light_dir), 1e-8)
    light_fill = (-0.55 * right + 0.25 * up - 0.79 * fwd)
    light_fill /= max(np.linalg.norm(light_fill), 1e-8)

    for mesh in meshes:
        if len(mesh.faces) == 0 or len(mesh.positions) == 0:
            continue
        pos = mesh.positions.astype(np.float64)
        rel = pos - eye[None, :]
        vx = rel @ right
        vy = rel @ up
        vz = rel @ fwd  # positive in front of camera

        f = mesh.faces
        z0, z1, z2 = vz[f[:, 0]], vz[f[:, 1]], vz[f[:, 2]]
        valid = (z0 > cam.near) & (z1 > cam.near) & (z2 > cam.near)
        if not np.any(valid):
            continue
        fv = f[valid]
        p0w, p1w, p2w = pos[fv[:, 0]], pos[fv[:, 1]], pos[fv[:, 2]]
        tri_nrm = np.cross(p1w - p0w, p2w - p0w)
        nlen = np.linalg.norm(tri_nrm, axis=1)
        valid2 = nlen > 1e-10
        if not np.any(valid2):
            continue
        fv = fv[valid2]
        p0w, p1w, p2w = p0w[valid2], p1w[valid2], p2w[valid2]
        tri_nrm = tri_nrm[valid2] / nlen[valid2, None]

        # Camera-space winding / normal test
        view_dot = -(tri_nrm @ fwd)  # >0 when face normal faces camera
        if cull_backface:
            front = view_dot > 0.0
            if not np.any(front):
                continue
            fv = fv[front]
            p0w, p1w, p2w = p0w[front], p1w[front], p2w[front]
            tri_nrm = tri_nrm[front]
            view_dot = view_dot[front]
        else:
            # Flip lighting normal for double-sided shading
            flip = view_dot < 0.0
            tri_nrm = np.where(flip[:, None], -tri_nrm, tri_nrm)

        # Two-light matte diagnostic shading
        diff1 = np.clip(tri_nrm @ light_dir, 0.0, 1.0)
        diff2 = np.clip(tri_nrm @ light_fill, 0.0, 1.0)
        shade = np.clip(0.32 + 0.56 * diff1 + 0.22 * diff2, 0.20, 1.0).astype(np.float32)
        base_col = OBJECT_COLORS[mesh.object_id]

        # Project vertices of surviving triangles
        inv_z = 1.0 / np.maximum(vz, cam.near)
        sx = cx + vx * fx * inv_z
        sy = cy - vy * fy * inv_z

        x0, x1, x2 = sx[fv[:, 0]], sx[fv[:, 1]], sx[fv[:, 2]]
        y0, y1, y2 = sy[fv[:, 0]], sy[fv[:, 1]], sy[fv[:, 2]]
        tz0, tz1, tz2 = vz[fv[:, 0]], vz[fv[:, 1]], vz[fv[:, 2]]

        area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        non_zero = np.abs(area) > 0.05
        if not np.any(non_zero):
            continue

        x0, x1, x2 = x0[non_zero], x1[non_zero], x2[non_zero]
        y0, y1, y2 = y0[non_zero], y1[non_zero], y2[non_zero]
        tz0, tz1, tz2 = tz0[non_zero], tz1[non_zero], tz2[non_zero]
        p0w, p1w, p2w = p0w[non_zero], p1w[non_zero], p2w[non_zero]
        shade = shade[non_zero]
        inv_area = 1.0 / area[non_zero]

        # Bounding boxes clipped to viewport
        min_x = np.maximum(np.floor(np.minimum(np.minimum(x0, x1), x2)).astype(np.int32), 0)
        max_x = np.minimum(np.ceil(np.maximum(np.maximum(x0, x1), x2)).astype(np.int32), w - 1)
        min_y = np.maximum(np.floor(np.minimum(np.minimum(y0, y1), y2)).astype(np.int32), 0)
        max_y = np.minimum(np.ceil(np.maximum(np.maximum(y0, y1), y2)).astype(np.int32), h - 1)

        in_view = (min_x <= max_x) & (min_y <= max_y)
        x0 = x0[in_view]; x1 = x1[in_view]; x2 = x2[in_view]
        y0 = y0[in_view]; y1 = y1[in_view]; y2 = y2[in_view]
        tz0 = tz0[in_view]; tz1 = tz1[in_view]; tz2 = tz2[in_view]
        p0w = p0w[in_view]; p1w = p1w[in_view]; p2w = p2w[in_view]
        shade = shade[in_view]
        inv_area = inv_area[in_view]
        min_x = min_x[in_view]; max_x = max_x[in_view]
        min_y = min_y[in_view]; max_y = max_y[in_view]
        oid = np.uint8(mesh.object_id)

        # Fast vectorized path for tiny triangles (<= 1px bbox) — huge speedup for 100k+ body meshes
        is_tiny = (min_x == max_x) & (min_y == max_y)
        if np.any(is_tiny):
            tx = min_x[is_tiny]
            ty = min_y[is_tiny]
            px_f = tx + 0.5
            py_f = ty + 0.5
            ia_t = inv_area[is_tiny]
            w0t = ((x1[is_tiny] - px_f) * (y2[is_tiny] - py_f) - (x2[is_tiny] - px_f) * (y1[is_tiny] - py_f)) * ia_t
            w1t = ((x2[is_tiny] - px_f) * (y0[is_tiny] - py_f) - (x0[is_tiny] - px_f) * (y2[is_tiny] - py_f)) * ia_t
            w2t = 1.0 - w0t - w1t
            hit_t = (w0t >= -1e-4) & (w1t >= -1e-4) & (w2t >= -1e-4)
            if np.any(hit_t):
                hx = tx[hit_t]
                hy = ty[hit_t]
                hz = (w0t[hit_t] * tz0[is_tiny][hit_t] + w1t[hit_t] * tz1[is_tiny][hit_t] + w2t[hit_t] * tz2[is_tiny][hit_t]).astype(np.float32)
                hsh = shade[is_tiny][hit_t]
                hpw = (
                    w0t[hit_t, None] * p0w[is_tiny][hit_t]
                    + w1t[hit_t, None] * p1w[is_tiny][hit_t]
                    + w2t[hit_t, None] * p2w[is_tiny][hit_t]
                ).astype(np.float32)
                # Keep closest hit per pixel deterministically
                order = np.argsort(hz)[::-1]
                hx = hx[order]; hy = hy[order]; hz = hz[order]; hsh = hsh[order]; hpw = hpw[order]
                cur_z = depth_buf[hy, hx]
                upd_t = hz < cur_z
                # Since order is descending in z, last write wins if same pixel appears twice
                px_key = hy * w + hx
                # Deduplicate keeping minimum z (last index in descending order)
                _, rev_idx = np.unique(px_key[::-1], return_index=True)
                keep = (len(px_key) - 1) - rev_idx
                kx, ky, kz, ksh, kpw = hx[keep], hy[keep], hz[keep], hsh[keep], hpw[keep]
                better = kz < depth_buf[ky, kx]
                if np.any(better):
                    kx, ky, kz, ksh, kpw = kx[better], ky[better], kz[better], ksh[better], kpw[better]
                    depth_buf[ky, kx] = kz
                    id_buf[ky, kx] = oid
                    world_buf[ky, kx] = kpw
                    rgb_buf[ky, kx] = base_col[None, :] * ksh[:, None]

        # Standard path for multi-pixel triangles
        big_idxs = np.nonzero(~is_tiny)[0]
        for ti in big_idxs:
            bx0, bx1 = int(min_x[ti]), int(max_x[ti])
            by0, by1 = int(min_y[ti]), int(max_y[ti])
            ax, ay = x0[ti], y0[ti]
            bx, by = x1[ti], y1[ti]
            cxp, cyp = x2[ti], y2[ti]
            ia = inv_area[ti]
            sh = shade[ti]

            xs = np.arange(bx0, bx1 + 1, dtype=np.float64) + 0.5
            ys = np.arange(by0, by1 + 1, dtype=np.float64) + 0.5
            px, py = np.meshgrid(xs, ys)
            w0 = ((bx - px) * (cyp - py) - (cxp - px) * (by - py)) * ia
            w1 = ((cxp - px) * (ay - py) - (ax - px) * (cyp - py)) * ia
            w2 = 1.0 - w0 - w1
            inside = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
            if not np.any(inside):
                continue

            sub_z = depth_buf[by0 : by1 + 1, bx0 : bx1 + 1]
            z = (w0 * tz0[ti] + w1 * tz1[ti] + w2 * tz2[ti]).astype(np.float32)
            upd = inside & (z < sub_z)
            if not np.any(upd):
                continue

            sub_z[upd] = z[upd]
            id_buf[by0 : by1 + 1, bx0 : bx1 + 1][upd] = oid
            w_sub = world_buf[by0 : by1 + 1, bx0 : bx1 + 1]
            ww0 = w0[upd, None]
            ww1 = w1[upd, None]
            ww2 = w2[upd, None]
            w_sub[upd] = (ww0 * p0w[ti] + ww1 * p1w[ti] + ww2 * p2w[ti]).astype(np.float32)
            rgb_buf[by0 : by1 + 1, bx0 : bx1 + 1][upd] = base_col * sh

    return depth_buf, id_buf, world_buf, np.clip(rgb_buf, 0, 255).astype(np.uint8)


def _compute_legitimate_edge_mask(
    outer_solo_id: np.ndarray,
    outer_solo_world: np.ndarray,
    outer_bounds: tuple[np.ndarray, np.ndarray],
    zone_annotation: dict[str, Any] | None = None,
) -> tuple[np.ndarray, str]:
    """Build pixel mask of legitimate exposed edges (collar / hem / cuffs)."""
    outer_mask = outer_solo_id == ID_OUTER
    if not np.any(outer_mask):
        return np.zeros_like(outer_mask, dtype=bool), "auto_geometric_heuristic"

    o_min, o_max = outer_bounds
    oy_min = float(o_min[1])
    oy_span = max(float(o_max[1] - oy_min), 1e-4)
    ox_c = 0.5 * float(o_min[0] + o_max[0])
    ox_half = max(0.5 * float(o_max[0] - o_min[0]), 0.15)

    wy = outer_solo_world[:, :, 1]
    wx = outer_solo_world[:, :, 0]
    uy = (wy - oy_min) / oy_span
    abs_dx = np.abs(wx - ox_c)

    if zone_annotation and isinstance(zone_annotation.get("legitimate_edges"), dict):
        le = zone_annotation["legitimate_edges"]
        collar_u = float(le.get("collar_u_min", 0.92))
        collar_rx = float(le.get("collar_half_width_m", 0.13))
        hem_u = float(le.get("hem_u_max", 0.05))
        cuff_dx_ratio = float(le.get("cuff_abs_dx_ratio_min", 0.72))
        cuff_u_max = float(le.get("cuff_u_max", 0.18))
        mask = outer_mask & (
            ((uy >= collar_u) & (abs_dx <= collar_rx))
            | (uy <= hem_u)
            | ((abs_dx >= cuff_dx_ratio * ox_half) & (uy <= cuff_u_max))
        )
        return mask, "a_post_annotated"

    # Default geometric heuristic (clearly labelled so A-post can tighten/replace it)
    # Cuff band is strictly the distal bottom opening of the sleeve (NOT the whole outer arm!)
    collar = (uy >= 0.92) & (abs_dx <= 0.13)
    hem = uy <= 0.05
    cuff = (abs_dx >= 0.72 * ox_half) & (uy <= 0.18)
    return outer_mask & (collar | hem | cuff), "auto_geometric_heuristic"


def _connected_stats(mask: np.ndarray) -> tuple[int, int]:
    if not np.any(mask):
        return 0, 0
    if _nd_label is None:
        return int(mask.sum()), 1
    struct8 = np.ones((3, 3), dtype=np.int8)
    labeled, count = _nd_label(mask, structure=struct8)
    if count == 0:
        return 0, 0
    sizes = np.bincount(labeled.ravel())[1:]
    return int(sizes.max()), int(np.sum(sizes >= 4))


def _make_heatmap(
    comb_rgb: np.ndarray,
    outer_mask: np.ndarray,
    legit_mask: np.ndarray,
    inner_exp: np.ndarray,
    body_exp: np.ndarray,
) -> np.ndarray:
    out = (comb_rgb.astype(np.float32) * 0.48 + 130.0 * 0.52).astype(np.uint8)
    # Soft tint for legitimate excluded edges
    out[legit_mask] = (out[legit_mask].astype(np.float32) * 0.55 + np.array([60, 200, 110]) * 0.45).astype(np.uint8)
    # Subtle blue outline tint for valid outer region
    valid_ok = outer_mask & (~legit_mask) & (~inner_exp) & (~body_exp)
    out[valid_ok] = comb_rgb[valid_ok]
    # Bright magenta/red for abnormal INNER exposure
    out[inner_exp] = np.array([235, 32, 112], dtype=np.uint8)
    # Vivid orange for abnormal BODY exposure
    out[body_exp] = np.array([255, 145, 0], dtype=np.uint8)
    return out


def _compose_panel_sheet(
    title: str,
    subtitle: str,
    panels: list[tuple[str, np.ndarray]],
) -> np.ndarray:
    pw = panels[0][1].shape[1]
    ph = panels[0][1].shape[0]
    pad = 8
    header_h = 46
    cap_h = 20
    footer_h = 18
    total_w = len(panels) * pw + (len(panels) + 1) * pad
    total_h = header_h + cap_h + ph + footer_h + pad
    canvas = np.full((total_h, total_w, 3), 248, dtype=np.uint8)
    canvas[:header_h, :] = np.array([20, 38, 68], dtype=np.uint8)
    draw_text(canvas, title, pad + 2, 9, (255, 255, 255), scale=2)
    draw_text(canvas, subtitle, pad + 2, 29, (190, 215, 245), scale=1)

    for idx, (label, pimg) in enumerate(panels):
        x0 = pad + idx * (pw + pad)
        y0 = header_h + cap_h
        draw_text(canvas, label, x0 + 2, header_h + 6, (28, 42, 68), scale=1)
        canvas[y0 : y0 + ph, x0 : x0 + pw] = pimg
        # thin border
        canvas[y0, x0 : x0 + pw] = (180, 190, 206)
        canvas[y0 + ph - 1, x0 : x0 + pw] = (180, 190, 206)
        canvas[y0 : y0 + ph, x0] = (180, 190, 206)
        canvas[y0 : y0 + ph, x0 + pw - 1] = (180, 190, 206)

    draw_text(
        canvas,
        "OFFLINE GEOMETRIC DEPTH/OBJECT-ID RASTER - NOT PBR WEBGL OR FILAMENT SCREENSHOT",
        pad + 2,
        total_h - 13,
        (110, 120, 138),
        scale=1,
    )
    return canvas


def build_default_camera(
    body_bounds: tuple[np.ndarray, np.ndarray],
    *,
    include_bottom: bool = False,
    width: int = 240,
    height: int = 320,
) -> CameraSpec:
    b_min, b_max = body_bounds
    cx = 0.5 * float(b_min[0] + b_max[0])
    cz = 0.5 * float(b_min[2] + b_max[2])
    by_min, by_max = float(b_min[1]), float(b_max[1])
    bh = max(by_max - by_min, 1.0)
    if include_bottom:
        # Full-body framing so knees, torso, collar, and cuffs are all visible
        return CameraSpec(
            target=(cx, by_min + 0.50 * bh, cz),
            radius=2.95,
            fov_y_deg=38.0,
            width=width,
            height=height,
        )
    # Upper-body framing tuned for chest, abdomen, shoulders, armpits, sleeves
    return CameraSpec(
        target=(cx, by_min + 0.66 * bh, cz),
        radius=1.82,
        fov_y_deg=36.0,
        width=width,
        height=height,
    )


def evaluate_layered_8view(
    *,
    body_mesh: MeshData,
    inner_mesh: MeshData,
    outer_mesh: MeshData,
    bottom_mesh: MeshData | None = None,
    camera: CameraSpec | None = None,
    azimuths: tuple[int, ...] = DEFAULT_AZIMUTHS,
    depth_tolerance_m: float = DEFAULT_TOLERANCE_M,
    zone_annotation: dict[str, Any] | None = None,
    save_png_prefix: Path | None = None,
    title_label: str = "CASE",
) -> MultiViewEvalResult:
    b_min = body_mesh.positions.min(axis=0).astype(np.float64)
    b_max = body_mesh.positions.max(axis=0).astype(np.float64)
    o_min = outer_mesh.positions.min(axis=0).astype(np.float64)
    o_max = outer_mesh.positions.max(axis=0).astype(np.float64)
    cam = camera or build_default_camera((b_min, b_max), include_bottom=bottom_mesh is not None)

    combined_list = [body_mesh, inner_mesh, outer_mesh]
    if bottom_mesh is not None:
        combined_list.append(bottom_mesh)

    view_metrics: list[ViewMetrics] = []
    worst_idx = 0
    worst_saer = -1.0
    worst_bundle: tuple[int, np.ndarray, np.ndarray, np.ndarray, np.ndarray] | None = None
    strip_panels: list[tuple[str, np.ndarray]] = []
    zone_source = "auto_geometric_heuristic"

    for idx, az in enumerate(azimuths):
        d_outer_ds, id_outer_ds, w_outer_ds, rgb_outer = _rasterize_meshes(
            [outer_mesh], az, cam, cull_backface=False
        )
        _, id_outer_cull, _, _ = _rasterize_meshes(
            [outer_mesh], az, cam, cull_backface=True
        )
        if save_png_prefix is not None:
            _, _, _, rgb_inner = _rasterize_meshes([inner_mesh], az, cam, cull_backface=False)
        else:
            rgb_inner = None
        d_comb, id_comb, _, rgb_comb = _rasterize_meshes(combined_list, az, cam, cull_backface=False)

        outer_mask = id_outer_ds == ID_OUTER
        outer_solo_px = int(outer_mask.sum())
        cull_hole = outer_mask & (id_outer_cull != ID_OUTER)
        backface_hole_px = int(cull_hole.sum())
        backface_hole_rate = round(backface_hole_px / max(outer_solo_px, 1), 4)

        legit_mask, zone_source = _compute_legitimate_edge_mask(
            id_outer_ds, w_outer_ds, (o_min, o_max), zone_annotation
        )
        legit_px = int(legit_mask.sum())
        denom_mask = outer_mask & (~legit_mask)
        denom_px = int(denom_mask.sum())

        beats_outer = d_comb < (d_outer_ds - depth_tolerance_m)
        inner_exp = denom_mask & (id_comb == ID_INNER) & beats_outer
        body_exp = denom_mask & (id_comb == ID_BODY) & beats_outer
        abnormal = inner_exp | body_exp

        raw_abn = outer_mask & ((id_comb == ID_INNER) | (id_comb == ID_BODY)) & beats_outer

        inner_px = int(inner_exp.sum())
        body_px = int(body_exp.sum())
        abn_px = int(abnormal.sum())
        saer_in = round(inner_px / max(denom_px, 1), 4)
        saer_bd = round(body_px / max(denom_px, 1), 4)
        saer_tot = round(abn_px / max(denom_px, 1), 4)
        saer_raw = round(int(raw_abn.sum()) / max(outer_solo_px, 1), 4)
        largest_patch, patch_cnt = _connected_stats(abnormal)

        vm = ViewMetrics(
            azimuth_deg=int(az),
            outer_solo_px=outer_solo_px,
            legitimate_excluded_px=legit_px,
            denominator_px=denom_px,
            inner_exposed_px=inner_px,
            body_exposed_px=body_px,
            abnormal_exposed_px=abn_px,
            saer_inner=saer_in,
            saer_body=saer_bd,
            saer_total=saer_tot,
            saer_raw_no_exclusion=saer_raw,
            largest_connected_patch_px=largest_patch,
            patch_count_ge4px=patch_cnt,
            backface_hole_px=backface_hole_px,
            backface_hole_rate=backface_hole_rate,
            zone_source=zone_source,
        )
        view_metrics.append(vm)

        heatmap = _make_heatmap(rgb_comb, outer_mask, legit_mask, inner_exp, body_exp)
        if save_png_prefix is not None:
            strip_panels.append((f"AZ {az:3d} SAER {saer_tot*100:.1f}%", heatmap))

        if saer_tot > worst_saer:
            worst_saer = saer_tot
            worst_idx = idx
            worst_bundle = (int(az), rgb_outer, rgb_inner, rgb_comb, heatmap)

    mean_saer = round(float(np.mean([v.saer_total for v in view_metrics])), 4)
    worst_v = view_metrics[worst_idx]
    summary_path: str | None = None
    strip_path: str | None = None

    if save_png_prefix is not None and worst_bundle is not None:
        waz, r_out, r_in, r_cmb, r_hm = worst_bundle
        subtitle = (
            f"WORST AZ={waz}DEG  SAER={worst_v.saer_total*100:.2f}% "
            f"(INNER={worst_v.saer_inner*100:.2f}% BODY={worst_v.saer_body*100:.2f}%)  "
            f"PATCH={worst_v.largest_connected_patch_px}PX  MEAN8={mean_saer*100:.2f}%  "
            f"BFHOLE={worst_v.backface_hole_rate*100:.1f}%"
        )
        sheet = _compose_panel_sheet(
            title_label,
            subtitle,
            [
                ("SOLO OUTER", r_out),
                ("SOLO INNER", r_in),
                ("COMBINED (ID/DEPTH)", r_cmb),
                ("HEATMAP (PINK=IN, ORG=BD, GRN=EDGE)", r_hm),
            ],
        )
        sp = Path(f"{save_png_prefix}_worst_panels.png")
        write_png_rgb(sp, sheet)
        summary_path = str(sp)

        if strip_panels:
            row1 = strip_panels[:4]
            row2 = strip_panels[4:8]
            s1 = _compose_panel_sheet(
                f"{title_label} - AZIMUTHS 0-135",
                f"MEAN8 SAER={mean_saer*100:.2f}%  WORST={worst_v.saer_total*100:.2f}% AT {worst_v.azimuth_deg}DEG  TOL={depth_tolerance_m*1000:.1f}MM",
                row1,
            )
            if row2:
                s2 = _compose_panel_sheet(
                    f"{title_label} - AZIMUTHS 180-315",
                    f"ZONE={zone_source.upper()}  MAXPATCH={max(v.largest_connected_patch_px for v in view_metrics)}PX",
                    row2,
                )
                stacked = np.vstack([s1, s2])
            else:
                stacked = s1
            stp = Path(f"{save_png_prefix}_8view_heatmap.png")
            write_png_rgb(stp, stacked)
            strip_path = str(stp)

    return MultiViewEvalResult(
        views=view_metrics,
        mean_8view_saer=mean_saer,
        worst_view_saer=worst_v.saer_total,
        worst_azimuth_deg=worst_v.azimuth_deg,
        worst_inner_saer=worst_v.saer_inner,
        worst_body_saer=worst_v.saer_body,
        max_connected_patch_px=max(v.largest_connected_patch_px for v in view_metrics),
        mean_backface_hole_rate=round(float(np.mean([v.backface_hole_rate for v in view_metrics])), 4),
        zone_source=zone_source,
        depth_tolerance_m=depth_tolerance_m,
        camera=cam.to_dict(),
        summary_image_path=summary_path,
        strip_image_path=strip_path,
    )


def build_a_zone_annotation_template(out_path: Path, outer_ids: tuple[str, ...] = ("outer-001", "outer-002")) -> None:
    """Emit a structured template for A-post to fill in exact covered zones & legitimate edges."""
    template = {
        "schema_version": 1,
        "owner": "A-post (3D asset owner)",
        "instructions": (
            "请为每件外套补充覆盖区与允许正常露出的边缘阈值（单位：归一化外套高度 u_y ∈ [0,1] "
            "与水平距离/半径比例），或替换为逐面/UV掩码说明。在人工标注提供前，离线评估脚本默认标记为 "
            "auto_geometric_heuristic。"
        ),
        "garments": {
            oid: {
                "coverage_zones": ["chest", "abdomen", "shoulder", "back", "armpit", "sleeve"],
                "legitimate_edges": {
                    "collar_u_min": 0.92,
                    "collar_half_width_m": 0.13,
                    "hem_u_max": 0.05,
                    "cuff_abs_dx_ratio_min": 0.72,
                    "cuff_u_max": 0.18,
                    "front_opening_note": "开襟款式请补充门襟 x/z 区间；套头卫衣填 null",
                },
                "status": "pending_a_post_review",
            }
            for oid in outer_ids
        },
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")
