"""End-to-end pure-NumPy GLB garment adaptation pipeline (P0-09 & P0-10)."""

from __future__ import annotations

import json
import struct
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from .collision import CollisionMetrics, detect_and_resolve_collisions
from .deformation import apply_regional_deformation, build_deformation_plan
from .quality import QualityMetrics, assess_geometry_quality
from .regions import compute_region_weights
from .smoothing import compute_welded_normals, laplacian_smooth_with_anchors

ADAPTATION_ALGO_VERSION = "garment-adapt-v1.0"
_GLB_MAGIC = b"glTF"
_CHUNK_JSON = b"JSON"
_CHUNK_BIN = b"BIN\x00"


@dataclass(frozen=True)
class AdaptationReport:
    algo_version: str
    slot: str
    target_size: str
    confidence_level: str
    estimated_mode: bool
    ease_cm: dict[str, float]
    fit_warnings: list[str]
    recommended_alternative: str | None
    clamped_regions: list[str]
    collision_before: dict[str, Any]
    collision_after: dict[str, Any]
    collision_iters: int
    quality: dict[str, Any]
    disclaimer: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _parse_glb(glb_bytes: bytes) -> tuple[dict[str, Any], bytearray]:
    magic, version, total_len = struct.unpack_from("<4sII", glb_bytes, 0)
    if magic != _GLB_MAGIC or version != 2 or total_len > len(glb_bytes):
        raise ValueError("仅支持有效的 glTF 2.0 二进制 GLB")
    off = 12
    gltf = None
    bin_buf = None
    while off + 8 <= total_len:
        clen, ctype = struct.unpack_from("<I4s", glb_bytes, off)
        off += 8
        cend = off + clen
        if cend > total_len:
            raise ValueError("GLB chunk 越界")
        if ctype == _CHUNK_JSON:
            gltf = json.loads(glb_bytes[off:cend].decode("utf-8").rstrip(" \x00"))
        elif ctype == _CHUNK_BIN:
            bin_buf = bytearray(glb_bytes[off:cend])
        off = cend
    if gltf is None or bin_buf is None:
        raise ValueError("GLB 缺少 JSON 或 BIN 块")
    return gltf, bin_buf


def _pack_glb(gltf: dict[str, Any], bin_buf: bytes | bytearray) -> bytes:
    jraw = json.dumps(gltf, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    jpad = (4 - (len(jraw) % 4)) % 4
    jchunk = jraw + (b" " * jpad)
    bpad = (4 - (len(bin_buf) % 4)) % 4
    bchunk = bytes(bin_buf) + (b"\x00" * bpad)
    total = 12 + 8 + len(jchunk) + 8 + len(bchunk)
    out = bytearray(total)
    struct.pack_into("<4sII", out, 0, _GLB_MAGIC, 2, total)
    pos = 12
    struct.pack_into("<I4s", out, pos, len(jchunk), _CHUNK_JSON)
    pos += 8
    out[pos : pos + len(jchunk)] = jchunk
    pos += len(jchunk)
    struct.pack_into("<I4s", out, pos, len(bchunk), _CHUNK_BIN)
    pos += 8
    out[pos : pos + len(bchunk)] = bchunk
    return bytes(out)


def _acc_layout(gltf: dict[str, Any], acc_idx: int) -> tuple[int, int, int, int]:
    acc = gltf["accessors"][acc_idx]
    bv = gltf["bufferViews"][acc["bufferView"]]
    offset = int(bv.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
    stride = int(bv.get("byteStride") or 12)
    return offset, stride, int(acc["count"]), int(acc["componentType"])


def _read_vec3(bin_buf: bytearray, offset: int, stride: int, count: int) -> np.ndarray:
    if count == 0:
        return np.zeros((0, 3), dtype=np.float32)
    if stride == 12:
        return np.frombuffer(bin_buf, dtype=np.float32, count=count * 3, offset=offset).reshape(count, 3).copy()
    raw = np.frombuffer(bin_buf, dtype=np.uint8, count=(count - 1) * stride + 12, offset=offset)
    strided = np.lib.stride_tricks.as_strided(raw, shape=(count, 12), strides=(stride, 1))
    return np.ascontiguousarray(strided).view(np.float32).reshape(count, 3).copy()


def _write_vec3(bin_buf: bytearray, offset: int, stride: int, arr: np.ndarray) -> None:
    src = np.asarray(arr, dtype=np.float32)
    if len(src) == 0:
        return
    if stride == 12:
        bin_buf[offset : offset + len(src) * 12] = src.tobytes()
        return
    for i in range(len(src)):
        b = offset + i * stride
        bin_buf[b : b + 12] = src[i].tobytes()


def _read_indices(gltf: dict[str, Any], bin_buf: bytearray, prim: dict[str, Any], vcount: int) -> np.ndarray:
    if "indices" not in prim:
        return np.arange((vcount // 3) * 3, dtype=np.int64).reshape(-1, 3)
    acc = gltf["accessors"][int(prim["indices"])]
    bv = gltf["bufferViews"][acc["bufferView"]]
    off = int(bv.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
    cnt = int(acc["count"])
    dtype = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32}.get(int(acc["componentType"]))
    if dtype is None or cnt < 3:
        return np.zeros((0, 3), dtype=np.int64)
    arr = np.frombuffer(bin_buf, dtype=dtype, count=cnt, offset=off).astype(np.int64)
    return arr[: (len(arr) // 3) * 3].reshape(-1, 3)


def _extract_reference_surface(glb_bytes: bytes) -> tuple[np.ndarray, np.ndarray, tuple[np.ndarray, np.ndarray]]:
    """Extract combined (points, normals, (bbox_min, bbox_max)) from a GLB."""
    gltf, bin_buf = _parse_glb(glb_bytes)
    pts_all: list[np.ndarray] = []
    nrm_all: list[np.ndarray] = []
    for mesh in gltf.get("meshes") or []:
        for prim in mesh.get("primitives") or []:
            attrs = prim.get("attributes") or {}
            if "POSITION" not in attrs:
                continue
            po, ps, pc, _ = _acc_layout(gltf, int(attrs["POSITION"]))
            pos = _read_vec3(bin_buf, po, ps, pc).astype(np.float64)
            if "NORMAL" in attrs:
                no, ns, nc, _ = _acc_layout(gltf, int(attrs["NORMAL"]))
                nrm = _read_vec3(bin_buf, no, ns, nc).astype(np.float64)
                if len(nrm) != len(pos):
                    nrm = compute_welded_normals(pos, _read_indices(gltf, bin_buf, prim, len(pos))).astype(np.float64)
            else:
                nrm = compute_welded_normals(pos, _read_indices(gltf, bin_buf, prim, len(pos))).astype(np.float64)
            pts_all.append(pos)
            nrm_all.append(nrm)
    if not pts_all:
        raise ValueError("参考模型不含任何网格顶点")
    pts = np.vstack(pts_all)
    nrm = np.vstack(nrm_all)
    return pts, nrm, (pts.min(axis=0), pts.max(axis=0))


def adapt_garment_glb(
    garment_glb_bytes: bytes,
    body_glb_bytes: bytes,
    *,
    slot: str,
    body_measurements: dict[str, Any],
    target_size: str,
    target_size_chart: dict[str, Any],
    reference_size_chart: dict[str, Any] | None = None,
    size_chart_all: dict[str, dict[str, float]] | None = None,
    inner_garment_glb_bytes: bytes | None = None,
    clearance_m: float = 0.004,
) -> tuple[bytes, AdaptationReport]:
    """Adapt a garment GLB regionally for target body & size with unified collision correction."""
    body_pts, body_nrm, body_bounds = _extract_reference_surface(body_glb_bytes)
    inner_pts = inner_nrm = None
    if inner_garment_glb_bytes:
        inner_pts, inner_nrm, _ = _extract_reference_surface(inner_garment_glb_bytes)

    plan = build_deformation_plan(
        slot=slot,
        body_measurements=body_measurements,
        target_size=target_size,
        target_dims=target_size_chart,
        reference_dims=reference_size_chart,
        size_chart_all=size_chart_all,
    )

    gltf, bin_buf = _parse_glb(garment_glb_bytes)
    prim_entries = []
    for mesh in gltf.get("meshes") or []:
        for prim in mesh.get("primitives") or []:
            attrs = prim.get("attributes") or {}
            if "POSITION" not in attrs:
                continue
            pos_idx = int(attrs["POSITION"])
            nrm_idx = int(attrs["NORMAL"]) if "NORMAL" in attrs else None
            prim_entries.append((prim, pos_idx, nrm_idx))

    if not prim_entries:
        raise ValueError("服装 GLB 不含可用网格")

    # Concatenate for unified collision/quality assessment while mapping back cleanly
    slices: list[tuple[int, int, int, int | None, int, int, np.ndarray]] = []
    orig_chunks: list[np.ndarray] = []
    nrm_chunks: list[np.ndarray] = []
    face_chunks: list[np.ndarray] = []
    v_offset = 0

    for prim, pos_idx, nrm_idx in prim_entries:
        po, ps, pc, _ = _acc_layout(gltf, pos_idx)
        pos = _read_vec3(bin_buf, po, ps, pc).astype(np.float64)
        faces = _read_indices(gltf, bin_buf, prim, len(pos))
        if nrm_idx is not None:
            no, ns, nc, _ = _acc_layout(gltf, nrm_idx)
            nrm = _read_vec3(bin_buf, no, ns, nc).astype(np.float64) if nc == len(pos) else compute_welded_normals(pos, faces).astype(np.float64)
        else:
            nrm = compute_welded_normals(pos, faces).astype(np.float64)
        orig_chunks.append(pos)
        nrm_chunks.append(nrm)
        if len(faces) > 0:
            face_chunks.append(faces + v_offset)
        slices.append((v_offset, v_offset + len(pos), pos_idx, nrm_idx, po, ps, faces))
        v_offset += len(pos)

    orig_all = np.vstack(orig_chunks)
    nrm_all = np.vstack(nrm_chunks)
    faces_all = np.vstack(face_chunks) if face_chunks else np.zeros((0, 3), dtype=np.int64)

    region_names, region_weights = compute_region_weights(orig_all, body_bounds, slot)
    deformed = apply_regional_deformation(orig_all, region_names, region_weights, plan, body_bounds)

    # Protect collar/hem/waistband extremes lightly during smoothing
    g_min_y = float(deformed[:, 1].min())
    g_max_y = float(deformed[:, 1].max())
    anchor_mask = (deformed[:, 1] <= g_min_y + 0.015) | (deformed[:, 1] >= g_max_y - 0.015)

    # Resolve collisions against body (+ optional inner garment layer)
    resolved, col_before, col_after, iters_run = detect_and_resolve_collisions(
        deformed,
        nrm_all,
        body_pts,
        body_nrm,
        inner_garment_pts=inner_pts,
        inner_garment_normals=inner_nrm,
        clearance_m=clearance_m,
    )
    smoothed = laplacian_smooth_with_anchors(
        resolved, faces_all, iterations=1, strength=0.18, anchor_mask=anchor_mask
    )
    new_normals = compute_welded_normals(smoothed, faces_all)

    quality = assess_geometry_quality(
        orig_all,
        smoothed,
        faces_all,
        collision_after=col_after,
        fit_warnings=plan.fit_warnings,
        clamped_regions=plan.clamped_regions,
    )

    # Write updated positions & normals back in place (zero dead bytes)
    for start, end, pos_idx, nrm_idx, po, ps, _ in slices:
        sub_pos = smoothed[start:end].astype(np.float32)
        _write_vec3(bin_buf, po, ps, sub_pos)
        if len(sub_pos) > 0:
            gltf["accessors"][pos_idx]["min"] = [round(float(v), 6) for v in sub_pos.min(axis=0)]
            gltf["accessors"][pos_idx]["max"] = [round(float(v), 6) for v in sub_pos.max(axis=0)]
        if nrm_idx is not None:
            no, ns, nc, _ = _acc_layout(gltf, nrm_idx)
            if nc == len(sub_pos):
                _write_vec3(bin_buf, no, ns, new_normals[start:end])

    out_bytes = _pack_glb(gltf, bin_buf)
    report = AdaptationReport(
        algo_version=ADAPTATION_ALGO_VERSION,
        slot=(slot or "inner_top").strip().lower(),
        target_size=target_size,
        confidence_level=quality.confidence_level,
        estimated_mode=plan.estimated_mode,
        ease_cm=plan.ease_cm,
        fit_warnings=plan.fit_warnings,
        recommended_alternative=plan.recommended_alternative,
        clamped_regions=plan.clamped_regions,
        collision_before=asdict(col_before),
        collision_after=asdict(col_after),
        collision_iters=iters_run,
        quality=asdict(quality),
        disclaimer=(
            "基于分区域非均匀参数变形与阻尼碰撞修正生成（非动态布料物理仿真），"
            "仅作多体型/多尺码上身轮廓参考；穿模指标同时报告全顶点与可见外表面两套口径。"
        ),
    )
    return out_bytes, report
