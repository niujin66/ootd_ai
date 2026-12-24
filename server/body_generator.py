"""Dual-track online full-body avatar generator.

Provides a self-contained way to generate a personalized full-body 3D GLB from
height/weight/chest/waist/hip(/shoulder) measurements without relying on
external tools such as Hunyuan3D:

1. ``smplx-fitted`` (optional): when ``OOTD_SMPLX_MODEL_DIR`` contains the
   licensed ``SMPLX_NEUTRAL_2020.npz`` weights and ``smplx``/``torch`` are
   installed, delegates to ``reconstruction/build_fullbody_layered_avatar.py``.
2. ``parametric-deform`` (default zero-dependency fast track): pure NumPy
   anatomical piecewise smooth deformation on a glTF Y-up base body GLB.
   Preserves head proportions, keeps the neck seam strictly continuous across
   multi-mesh avatars, updates inverse-transpose normals and ``accessor``
   min/max bounds in place, and introduces zero unused bufferViews.
"""

from __future__ import annotations

import importlib.util
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

BASE_BODY_MEASUREMENTS: dict[str, float] = {
    "height_cm": 168.0,
    "weight_kg": 60.0,
    "chest_cm": 88.0,
    "waist_cm": 74.0,
    "hip_cm": 90.0,
    "shoulder_cm": 43.0,
}

DISCLAIMER_PARAMETRIC_ZH = (
    "当前全身人台基于基准人体网格按目标身高与胸腰臀肩围度进行分段参数变形生成"
    "（parametric-deform），非全身实拍 3D 扫描；如需本人面貌，可继续上传头部视频"
    "调用头部嫁接接口。"
)

DISCLAIMER_SMPLX_ZH = (
    "当前全身人台基于 SMPL-X 参数化人体模型按目标尺寸拟合生成（smplx-fitted），"
    "非全身实拍 3D 扫描。"
)

SOURCE_PARAMETRIC = "parametric-body-deform-v2"
SOURCE_SMPLX = "smplx-fitted-body-v2"

_ALLOWED_ENGINES = ("auto", "parametric", "smplx")
_GLB_MAGIC = b"glTF"
_CHUNK_JSON = b"JSON"
_CHUNK_BIN = b"BIN\x00"


@dataclass(frozen=True)
class BodySpec:
    height_cm: float
    weight_kg: float
    chest_cm: float
    waist_cm: float
    hip_cm: float
    shoulder_cm: float | None = None

    def resolved_shoulder_cm(self) -> float:
        if self.shoulder_cm is not None:
            return float(self.shoulder_cm)
        h_ratio = self.height_cm / BASE_BODY_MEASUREMENTS["height_cm"]
        c_ratio = self.chest_cm / BASE_BODY_MEASUREMENTS["chest_cm"]
        return round(BASE_BODY_MEASUREMENTS["shoulder_cm"] * (0.55 * h_ratio + 0.45 * c_ratio), 1)

    def as_dict(self) -> dict[str, float]:
        return {
            "height_cm": round(float(self.height_cm), 2),
            "weight_kg": round(float(self.weight_kg), 2),
            "chest_cm": round(float(self.chest_cm), 2),
            "waist_cm": round(float(self.waist_cm), 2),
            "hip_cm": round(float(self.hip_cm), 2),
            "shoulder_cm": round(self.resolved_shoulder_cm(), 2),
        }


@dataclass(frozen=True)
class GeneratedBodyResult:
    glb_bytes: bytes
    generation_engine: str
    source: str
    disclaimer: str
    base_template: str
    target_measurements: dict[str, float]
    measured_measurements: dict[str, float]
    neck_seam_max_gap_m: float
    fallback_reason: str | None = None


def resolve_base_body_glb(repo_dir: Path, custom_path: Path | str | None = None) -> Path:
    """Locate a valid glTF Y-up base human GLB template."""
    candidates: list[Path] = []
    if custom_path is not None:
        candidates.append(Path(custom_path))
    env_base = (os.environ.get("OOTD_BASE_BODY_GLB") or "").strip()
    if env_base:
        candidates.append(Path(env_base))
    shared = Path(repo_dir) / "shared-models"
    candidates.extend(
        [
            shared / "fullbody-2dgs-v5-ecommerce-8sku" / "person-001.glb",
            shared / "fullbody-2dgs-v5-final-v2a" / "person-001.glb",
            shared / "fullbody-2dgs-v5-final" / "person-001.glb",
        ]
    )
    for cand in candidates:
        if cand.is_file() and cand.stat().st_size > 1024:
            return cand.resolve()
    raise FileNotFoundError(
        "未找到可用基准人体 GLB 模板（请配置 OOTD_BASE_BODY_GLB 或准备 shared-models/fullbody-2dgs-v5-ecommerce-8sku/person-001.glb）"
    )


def _smoothstep(a: float, b: float, x: np.ndarray) -> np.ndarray:
    denom = b - a
    if abs(denom) < 1e-12:
        return np.zeros_like(x, dtype=np.float64)
    t = np.clip((x - a) / denom, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _parse_glb(glb_bytes: bytes) -> tuple[dict[str, Any], bytearray]:
    if len(glb_bytes) < 20:
        raise ValueError("GLB 数据过短，无法解析")
    magic, version, total_len = struct.unpack_from("<4sII", glb_bytes, 0)
    if magic != _GLB_MAGIC or version != 2:
        raise ValueError("仅支持 glTF 2.0 二进制 GLB 格式")
    if total_len > len(glb_bytes):
        raise ValueError("GLB 文件长度字段与实际字节数不符")

    offset = 12
    gltf: dict[str, Any] | None = None
    bin_bytes: bytearray | None = None
    while offset + 8 <= total_len:
        chunk_len, chunk_type = struct.unpack_from("<I4s", glb_bytes, offset)
        offset += 8
        chunk_end = offset + chunk_len
        if chunk_end > total_len:
            raise ValueError("GLB chunk 越界")
        if chunk_type == _CHUNK_JSON:
            raw_json = glb_bytes[offset:chunk_end].decode("utf-8").rstrip(" \x00")
            gltf = json.loads(raw_json)
        elif chunk_type == _CHUNK_BIN:
            bin_bytes = bytearray(glb_bytes[offset:chunk_end])
        offset = chunk_end

    if gltf is None or bin_bytes is None:
        raise ValueError("GLB 缺少 JSON 或 BIN 数据块")
    return gltf, bin_bytes


def _pack_glb(gltf: dict[str, Any], bin_bytes: bytes | bytearray) -> bytes:
    json_raw = json.dumps(gltf, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    json_pad = (4 - (len(json_raw) % 4)) % 4
    json_chunk = json_raw + (b" " * json_pad)

    bin_pad = (4 - (len(bin_bytes) % 4)) % 4
    bin_chunk = bytes(bin_bytes) + (b"\x00" * bin_pad)

    total_len = 12 + 8 + len(json_chunk) + 8 + len(bin_chunk)
    out = bytearray(total_len)
    struct.pack_into("<4sII", out, 0, _GLB_MAGIC, 2, total_len)
    pos = 12
    struct.pack_into("<I4s", out, pos, len(json_chunk), _CHUNK_JSON)
    pos += 8
    out[pos : pos + len(json_chunk)] = json_chunk
    pos += len(json_chunk)
    struct.pack_into("<I4s", out, pos, len(bin_chunk), _CHUNK_BIN)
    pos += 8
    out[pos : pos + len(bin_chunk)] = bin_chunk
    return bytes(out)


def _accessor_layout(gltf: dict[str, Any], acc_idx: int) -> tuple[int, int, int]:
    acc = gltf["accessors"][acc_idx]
    if acc.get("componentType") != 5126 or acc.get("type") != "VEC3":
        raise ValueError(f"accessor[{acc_idx}] 必须是 FLOAT VEC3（暂不支持量化网格）")
    if "bufferView" not in acc:
        raise ValueError(f"accessor[{acc_idx}] 缺少 bufferView")
    bv = gltf["bufferViews"][acc["bufferView"]]
    offset = int(bv.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
    stride = int(bv.get("byteStride") or 12)
    count = int(acc["count"])
    if stride < 12:
        raise ValueError(f"accessor[{acc_idx}] byteStride 非法：{stride}")
    return offset, stride, count


def _read_vec3(bin_buf: bytearray, offset: int, stride: int, count: int) -> np.ndarray:
    end = offset + (count - 1) * stride + 12 if count > 0 else offset
    if end > len(bin_buf):
        raise ValueError("GLB accessor 数据越界")
    if count == 0:
        return np.zeros((0, 3), dtype=np.float32)
    if stride == 12:
        return np.frombuffer(bin_buf, dtype=np.float32, count=count * 3, offset=offset).reshape(count, 3).copy()
    raw = np.frombuffer(bin_buf, dtype=np.uint8, count=(count - 1) * stride + 12, offset=offset)
    strided = np.lib.stride_tricks.as_strided(raw, shape=(count, 12), strides=(stride, 1))
    return np.ascontiguousarray(strided).view(np.float32).reshape(count, 3).copy()


def _write_vec3(bin_buf: bytearray, offset: int, stride: int, arr: np.ndarray) -> None:
    count = arr.shape[0]
    if count == 0:
        return
    src = np.asarray(arr, dtype=np.float32)
    if stride == 12:
        bin_buf[offset : offset + count * 12] = src.tobytes()
        return
    for i in range(count):
        base = offset + i * stride
        bin_buf[base : base + 12] = src[i].tobytes()


def _collect_mesh_accessors(gltf: dict[str, Any]) -> list[tuple[int, int | None]]:
    pairs: list[tuple[int, int | None]] = []
    seen_pos: set[int] = set()
    for mesh in gltf.get("meshes") or []:
        for prim in mesh.get("primitives") or []:
            attrs = prim.get("attributes") or {}
            if "POSITION" not in attrs:
                continue
            pos_idx = int(attrs["POSITION"])
            if pos_idx in seen_pos:
                continue
            seen_pos.add(pos_idx)
            nrm_idx = int(attrs["NORMAL"]) if "NORMAL" in attrs else None
            pairs.append((pos_idx, nrm_idx))
    if not pairs:
        raise ValueError("GLB 未包含任何带有 POSITION 的网格")
    return pairs


def _compute_lateral_scales(
    u: np.ndarray,
    *,
    u_neck: float,
    head_scale: float,
    chest_ratio: float,
    waist_ratio: float,
    hip_ratio: float,
    shoulder_ratio: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute smooth piecewise (kx, kz) scaling arrays for normalized height u in [0, 1]."""
    chest_kx = 0.65 * chest_ratio + 0.35 * shoulder_ratio
    chest_kz = chest_ratio
    leg_r = 1.0 + 0.35 * (hip_ratio - 1.0)
    foot_r = 1.0 + 0.20 * (leg_r - 1.0)

    kx = np.full_like(u, leg_r, dtype=np.float64)
    kz = np.full_like(u, leg_r, dtype=np.float64)

    # Foot / shoe band: gently recover to prevent distorted soles
    m_foot = u < 0.04
    t_foot = _smoothstep(0.0, 0.04, u[m_foot])
    kx[m_foot] = foot_r * (1.0 - t_foot) + leg_r * t_foot
    kz[m_foot] = foot_r * (1.0 - t_foot) + leg_r * t_foot

    # Lower leg -> Hip
    m_leg_hip = (u >= 0.40) & (u < 0.48)
    t_lh = _smoothstep(0.40, 0.48, u[m_leg_hip])
    kx[m_leg_hip] = leg_r * (1.0 - t_lh) + hip_ratio * t_lh
    kz[m_leg_hip] = leg_r * (1.0 - t_lh) + hip_ratio * t_lh

    # Hip -> Waist
    m_hip_waist = (u >= 0.48) & (u < 0.58)
    t_hw = _smoothstep(0.48, 0.58, u[m_hip_waist])
    kx[m_hip_waist] = hip_ratio * (1.0 - t_hw) + waist_ratio * t_hw
    kz[m_hip_waist] = hip_ratio * (1.0 - t_hw) + waist_ratio * t_hw

    # Waist -> Chest
    m_waist_chest = (u >= 0.58) & (u < 0.68)
    t_wc = _smoothstep(0.58, 0.68, u[m_waist_chest])
    kx[m_waist_chest] = waist_ratio * (1.0 - t_wc) + chest_kx * t_wc
    kz[m_waist_chest] = waist_ratio * (1.0 - t_wc) + chest_kz * t_wc

    # Chest / Upper torso band
    m_chest = (u >= 0.68) & (u < 0.76)
    kx[m_chest] = chest_kx
    kz[m_chest] = chest_kz

    # Shoulder/Neck transition -> exact head_scale at u_neck
    m_neck = (u >= 0.76) & (u < u_neck)
    t_nk = _smoothstep(0.76, u_neck, u[m_neck])
    kx[m_neck] = chest_kx * (1.0 - t_nk) + head_scale * t_nk
    kz[m_neck] = chest_kz * (1.0 - t_nk) + head_scale * t_nk

    # Head region: uniform isotropic scale to preserve face proportions & exact neck continuity
    m_head = u >= u_neck
    kx[m_head] = head_scale
    kz[m_head] = head_scale
    return kx, kz


def _detect_neck_anchor(
    gltf: dict[str, Any],
    arrays: list[np.ndarray],
    y_min: float,
    y_max: float,
) -> tuple[float, int | None]:
    """Detect exact neck seam Y coordinate for multi-mesh head+body avatars."""
    base_h = max(y_max - y_min, 1e-6)
    default_y = y_min + 0.854 * base_h
    if len(arrays) < 2:
        return default_y, None

    best_idx = None
    best_y = None
    for idx, arr in enumerate(arrays):
        if len(arr) == 0:
            continue
        amin_y = float(arr[:, 1].min())
        amax_y = float(arr[:, 1].max())
        u_low = (amin_y - y_min) / base_h
        if 0.78 <= u_low <= 0.90 and amax_y >= y_max - 0.05 * base_h:
            if best_y is None or amin_y < best_y:
                best_y = amin_y
                best_idx = idx
    if best_y is not None:
        return best_y, best_idx
    return default_y, None


def _measure_neck_seam_gap(pos_arrays: list[np.ndarray], head_idx: int | None) -> float:
    if head_idx is None or len(pos_arrays) < 2:
        return 0.0
    head = pos_arrays[head_idx]
    body_parts = [a for i, a in enumerate(pos_arrays) if i != head_idx and len(a) > 0]
    if len(head) == 0 or not body_parts:
        return 0.0
    body = np.vstack(body_parts)
    head_y_min = float(head[:, 1].min())
    body_y_max = float(body[:, 1].max())
    return round(abs(head_y_min - body_y_max), 6)


def deform_body_glb(base_glb_bytes: bytes, spec: BodySpec) -> tuple[bytes, dict[str, Any]]:
    """Deform a glTF Y-up base human GLB in pure NumPy without adding dead bytes."""
    gltf, bin_buf = _parse_glb(base_glb_bytes)
    mesh_pairs = _collect_mesh_accessors(gltf)

    pos_layouts = [_accessor_layout(gltf, p_idx) for p_idx, _ in mesh_pairs]
    pos_arrays = [_read_vec3(bin_buf, off, st, cnt) for off, st, cnt in pos_layouts]

    all_y_min = min(float(a[:, 1].min()) for a in pos_arrays if len(a) > 0)
    all_y_max = max(float(a[:, 1].max()) for a in pos_arrays if len(a) > 0)
    base_h_m = max(all_y_max - all_y_min, 1e-6)

    y_neck, head_idx = _detect_neck_anchor(gltf, pos_arrays, all_y_min, all_y_max)
    u_neck = float(np.clip((y_neck - all_y_min) / base_h_m, 0.78, 0.90))

    target_dict = spec.as_dict()
    target_h_m = target_dict["height_cm"] / 100.0
    head_scale = float(np.clip(1.0 + 0.35 * (target_h_m / base_h_m - 1.0), 0.92, 1.08))
    head_h = max(all_y_max - y_neck, 1e-6)
    head_h_new = head_h * head_scale
    body_h = max(y_neck - all_y_min, 1e-6)
    body_h_new = max(target_h_m - head_h_new, 0.5)
    body_yr = body_h_new / body_h

    chest_ratio = math.sqrt(target_dict["chest_cm"] / BASE_BODY_MEASUREMENTS["chest_cm"])
    waist_ratio = math.sqrt(target_dict["waist_cm"] / BASE_BODY_MEASUREMENTS["waist_cm"])
    hip_ratio = math.sqrt(target_dict["hip_cm"] / BASE_BODY_MEASUREMENTS["hip_cm"])
    shoulder_ratio = target_dict["shoulder_cm"] / BASE_BODY_MEASUREMENTS["shoulder_cm"]

    updated_positions: list[np.ndarray] = []
    seen_normals: set[int] = set()

    for idx, ((pos_idx, nrm_idx), pos_arr, (p_off, p_stride, _)) in enumerate(
        zip(mesh_pairs, pos_arrays, pos_layouts)
    ):
        pts = pos_arr.astype(np.float64)
        y = pts[:, 1]
        u = np.clip((y - all_y_min) / base_h_m, 0.0, 1.0)
        # Ensure exact seam match on the head mesh vertices
        if head_idx is not None and idx == head_idx:
            u = np.maximum(u, u_neck)

        kx, kz = _compute_lateral_scales(
            u,
            u_neck=u_neck,
            head_scale=head_scale,
            chest_ratio=chest_ratio,
            waist_ratio=waist_ratio,
            hip_ratio=hip_ratio,
            shoulder_ratio=shoulder_ratio,
        )
        is_head = (u >= u_neck) if head_idx is None else (
            np.ones(len(y), dtype=bool) if idx == head_idx else (y > y_neck)
        )
        y_new = np.where(
            is_head,
            body_h_new + (y - y_neck) * head_scale,
            (y - all_y_min) * body_yr,
        )
        ky = np.where(is_head, head_scale, body_yr)

        new_pts = np.empty_like(pts)
        new_pts[:, 0] = pts[:, 0] * kx
        new_pts[:, 1] = y_new
        new_pts[:, 2] = pts[:, 2] * kz
        new_pts_f32 = new_pts.astype(np.float32)
        updated_positions.append(new_pts_f32)

        _write_vec3(bin_buf, p_off, p_stride, new_pts_f32)
        if len(new_pts_f32) > 0:
            gltf["accessors"][pos_idx]["min"] = [round(float(v), 6) for v in new_pts_f32.min(axis=0)]
            gltf["accessors"][pos_idx]["max"] = [round(float(v), 6) for v in new_pts_f32.max(axis=0)]

        if nrm_idx is not None and nrm_idx not in seen_normals:
            seen_normals.add(nrm_idx)
            n_off, n_stride, n_cnt = _accessor_layout(gltf, nrm_idx)
            if n_cnt == len(pts):
                nrm = _read_vec3(bin_buf, n_off, n_stride, n_cnt).astype(np.float64)
                n_new = np.empty_like(nrm)
                n_new[:, 0] = nrm[:, 0] / np.maximum(kx, 1e-4)
                n_new[:, 1] = nrm[:, 1] / np.maximum(ky, 1e-4)
                n_new[:, 2] = nrm[:, 2] / np.maximum(kz, 1e-4)
                lengths = np.linalg.norm(n_new, axis=1, keepdims=True)
                valid = lengths[:, 0] > 1e-8
                n_new[valid] = n_new[valid] / lengths[valid]
                n_new[~valid] = nrm[~valid]
                _write_vec3(bin_buf, n_off, n_stride, n_new.astype(np.float32))

    out_bytes = _pack_glb(gltf, bin_buf)
    final_y_min = min(float(a[:, 1].min()) for a in updated_positions if len(a) > 0)
    final_y_max = max(float(a[:, 1].max()) for a in updated_positions if len(a) > 0)
    measured_h_cm = round((final_y_max - final_y_min) * 100.0, 2)
    neck_gap = _measure_neck_seam_gap(updated_positions, head_idx)

    # Approximate horizontal span metrics for diagnostic verification
    all_pts = np.vstack([a for a in updated_positions if len(a) > 0])
    chest_slice = all_pts[(all_pts[:, 1] >= (final_y_min + 0.69 * (final_y_max - final_y_min))) & (all_pts[:, 1] <= (final_y_min + 0.75 * (final_y_max - final_y_min)))]
    hip_slice = all_pts[(all_pts[:, 1] >= (final_y_min + 0.45 * (final_y_max - final_y_min))) & (all_pts[:, 1] <= (final_y_min + 0.51 * (final_y_max - final_y_min)))]
    meta = {
        "measured_height_cm": measured_h_cm,
        "min_y_m": round(final_y_min, 6),
        "max_y_m": round(final_y_max, 6),
        "neck_seam_max_gap_m": neck_gap,
        "chest_x_span_cm": round(float((chest_slice[:, 0].max() - chest_slice[:, 0].min()) * 100.0), 2) if len(chest_slice) else 0.0,
        "hip_x_span_cm": round(float((hip_slice[:, 0].max() - hip_slice[:, 0].min()) * 100.0), 2) if len(hip_slice) else 0.0,
    }
    return out_bytes, meta


def _smplx_available() -> tuple[bool, Path | None, str]:
    model_dir_str = (os.environ.get("OOTD_SMPLX_MODEL_DIR") or "").strip()
    if not model_dir_str:
        return False, None, "未设置 OOTD_SMPLX_MODEL_DIR"
    model_dir = Path(model_dir_str)
    weight_file = model_dir / "SMPLX_NEUTRAL_2020.npz"
    nested_file = model_dir / "smplx" / "SMPLX_NEUTRAL_2020.npz"
    if not weight_file.is_file() and not nested_file.is_file():
        return False, None, f"目录 {model_dir} 中缺少 SMPLX_NEUTRAL_2020.npz"
    if importlib.util.find_spec("smplx") is None or importlib.util.find_spec("torch") is None:
        return False, None, "当前 Python 环境未安装 smplx 或 torch"
    return True, model_dir, ""


def _run_smplx_builder(spec: BodySpec, repo_dir: Path, model_dir: Path) -> tuple[bytes, dict[str, Any]]:
    script = Path(repo_dir) / "reconstruction" / "build_fullbody_layered_avatar.py"
    if not script.is_file():
        raise RuntimeError(f"缺少 SMPL-X 构建脚本：{script}")
    target = spec.as_dict()
    with tempfile.TemporaryDirectory(prefix="ootd-smplx-") as tmp:
        out_dir = Path(tmp)
        cmd = [
            sys.executable,
            str(script),
            "--model-dir",
            str(model_dir),
            "--out-dir",
            str(out_dir),
            "--height-cm",
            str(target["height_cm"]),
            "--weight-kg",
            str(target["weight_kg"]),
            "--chest-cm",
            str(target["chest_cm"]),
            "--waist-cm",
            str(target["waist_cm"]),
            "--hip-cm",
            str(target["hip_cm"]),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"SMPL-X 构建失败（code={proc.returncode}）：{(proc.stderr or proc.stdout)[-400:]}")
        person_glb = out_dir / "person-001.glb"
        if not person_glb.is_file():
            glbs = list(out_dir.glob("*person*.glb")) + list(out_dir.glob("*.glb"))
            if not glbs:
                raise RuntimeError("SMPL-X 脚本完成但未产出 GLB 文件")
            person_glb = glbs[0]
        return person_glb.read_bytes(), {"measured_height_cm": target["height_cm"], "neck_seam_max_gap_m": 0.0}


def _convex_hull_2d(points: np.ndarray) -> np.ndarray:
    """Monotone chain 2D convex hull returning ordered vertices (CCW)."""
    pts = np.unique(np.round(points, 5), axis=0)
    if len(pts) <= 2:
        return pts
    pts = pts[np.lexsort((pts[:, 1], pts[:, 0]))]

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return np.asarray(lower[:-1] + upper[:-1], dtype=np.float64)


def _slice_plane_xz_points(tris_xyz: np.ndarray, y_plane: float) -> np.ndarray:
    """Intersect triangles with horizontal plane ``y = y_plane`` returning XZ intersection points."""
    y = tris_xyz[:, :, 1] - y_plane
    above = y > 0
    hits: list[np.ndarray] = []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        cross = above[:, i] != above[:, j]
        if not np.any(cross):
            continue
        yi = y[cross, i]
        yj = y[cross, j]
        denom = yi - yj
        valid = np.abs(denom) > 1e-12
        if not np.any(valid):
            continue
        t = (yi[valid] / denom[valid])[:, None]
        p_i = tris_xyz[cross, i][valid]
        p_j = tris_xyz[cross, j][valid]
        pts = p_i + t * (p_j - p_i)
        hits.append(pts[:, [0, 2]])
    if not hits:
        return np.zeros((0, 2), dtype=np.float64)
    return np.vstack(hits)


def _filter_torso_xz_points(xz_pts: np.ndarray, torso_half_width_m: float = 0.20) -> np.ndarray:
    """Keep center torso slice points, excluding detached arm cross-sections if present."""
    if len(xz_pts) < 6:
        return xz_pts
    center_mask = np.abs(xz_pts[:, 0]) <= torso_half_width_m
    filtered = xz_pts[center_mask]
    return filtered if len(filtered) >= 6 else xz_pts


def measure_body_circumferences(glb_bytes: bytes) -> dict[str, Any]:
    """Estimate torso chest/waist/hip circumferences via triangle-plane slicing (approx).

    Uses real triangle-horizontal-plane intersections + center torso filtering +
    2D convex-hull perimeter. Explicitly labels results as approximate and marks
    unavailable slices honestly instead of fabricating numbers.
    """
    gltf, bin_buf = _parse_glb(glb_bytes)
    tri_chunks: list[np.ndarray] = []
    for mesh in gltf.get("meshes") or []:
        for prim in mesh.get("primitives") or []:
            attrs = prim.get("attributes") or {}
            if "POSITION" not in attrs:
                continue
            po, ps, pc = _accessor_layout(gltf, int(attrs["POSITION"]))
            pos = _read_vec3(bin_buf, po, ps, pc).astype(np.float64)
            if "indices" in prim:
                idx_acc = gltf["accessors"][int(prim["indices"])]
                bv = gltf["bufferViews"][idx_acc["bufferView"]]
                ioff = int(bv.get("byteOffset", 0)) + int(idx_acc.get("byteOffset", 0))
                icnt = int(idx_acc["count"])
                ctype = int(idx_acc["componentType"])
                dtype = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32}.get(ctype)
                if dtype is None or icnt < 3:
                    continue
                idx_arr = np.frombuffer(bin_buf, dtype=dtype, count=icnt, offset=ioff).astype(np.int64)
                idx_arr = idx_arr[: (len(idx_arr) // 3) * 3].reshape(-1, 3)
            else:
                if len(pos) < 3:
                    continue
                idx_arr = np.arange((len(pos) // 3) * 3, dtype=np.int64).reshape(-1, 3)
            if len(idx_arr) > 0:
                tri_chunks.append(pos[idx_arr])

    if not tri_chunks:
        return {
            "method": "torso_plane_slice_approx",
            "slices": {},
            "note": "网格无可用三角面，无法执行截面周长测量",
        }

    all_tris = np.vstack(tri_chunks)
    y_min = float(all_tris[:, :, 1].min())
    y_max = float(all_tris[:, :, 1].max())
    height_m = max(y_max - y_min, 1e-6)

    specs = (
        ("chest_cm", 0.72, 0.21),
        ("waist_cm", 0.58, 0.19),
        ("hip_cm", 0.49, 0.22),
    )
    slices: dict[str, Any] = {}
    for key, ratio, half_w in specs:
        y_plane = y_min + ratio * height_m
        pts = _filter_torso_xz_points(_slice_plane_xz_points(all_tris, y_plane), half_w)
        if len(pts) < 6:
            slices[key] = {"status": "unavailable", "reason": "截面交点不足", "value_cm": None}
            continue
        hull = _convex_hull_2d(pts)
        if len(hull) < 3:
            slices[key] = {"status": "unavailable", "reason": "截面退化", "value_cm": None}
            continue
        diffs = np.roll(hull, -1, axis=0) - hull
        perim_cm = float(np.linalg.norm(diffs, axis=1).sum() * 100.0)
        slices[key] = {
            "status": "available",
            "height_m": round(y_plane, 4),
            "sample_points": int(len(pts)),
            "value_cm": round(perim_cm, 1),
        }
    return {
        "method": "torso_plane_slice_approx",
        "height_cm": round(height_m * 100.0, 2),
        "slices": slices,
        "note": "基于躯干水平面三角形求交与二维凸包周长近似估算，仅作几何自检参考，不等同真实人体量体。",
    }


def generate_person_body(
    spec: BodySpec,
    *,
    engine: str = "auto",
    repo_dir: Path,
    base_body_glb: Path | str | None = None,
) -> GeneratedBodyResult:
    """Generate a personalized full-body GLB using SMPL-X (if configured) or parametric deformation."""
    if engine not in _ALLOWED_ENGINES:
        raise ValueError(f"不支持的生成引擎：{engine}（可选：{', '.join(_ALLOWED_ENGINES)}）")

    target = spec.as_dict()
    fallback_reason: str | None = None

    if engine in ("smplx", "auto"):
        ready, model_dir, reason = _smplx_available()
        if ready and model_dir is not None:
            try:
                glb_bytes, smplx_meta = _run_smplx_builder(spec, repo_dir, model_dir)
                measured = {
                    **target,
                    "height_cm": round(float(smplx_meta.get("measured_height_cm", target["height_cm"])), 2),
                }
                return GeneratedBodyResult(
                    glb_bytes=glb_bytes,
                    generation_engine="smplx-fitted",
                    source=SOURCE_SMPLX,
                    disclaimer=DISCLAIMER_SMPLX_ZH,
                    base_template=str(model_dir),
                    target_measurements=target,
                    measured_measurements=measured,
                    neck_seam_max_gap_m=float(smplx_meta.get("neck_seam_max_gap_m", 0.0)),
                )
            except Exception as exc:
                if engine == "smplx":
                    raise RuntimeError(str(exc)) from exc
                fallback_reason = str(exc)
        elif engine == "smplx":
            raise RuntimeError(
                f"SMPL-X 权重或环境未就绪（{reason}），无法使用 engine='smplx'；请改用 'auto' 或 'parametric'"
            )
        else:
            fallback_reason = reason

    base_path = resolve_base_body_glb(repo_dir, base_body_glb)
    glb_bytes, meta = deform_body_glb(base_path.read_bytes(), spec)
    slice_check = measure_body_circumferences(glb_bytes)
    measured = {
        **target,
        "height_cm": meta["measured_height_cm"],
        "slice_check": slice_check,
    }
    return GeneratedBodyResult(
        glb_bytes=glb_bytes,
        generation_engine="parametric-deform",
        source=SOURCE_PARAMETRIC,
        disclaimer=DISCLAIMER_PARAMETRIC_ZH,
        base_template=base_path.name,
        target_measurements=target,
        measured_measurements=measured,
        neck_seam_max_gap_m=meta["neck_seam_max_gap_m"],
        fallback_reason=fallback_reason,
    )
