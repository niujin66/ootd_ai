"""End-to-end pure-NumPy/SciPy GLB garment adaptation pipeline (V2.1).

Strictly measures quality on the FINAL exported GLB geometry so reported
metrics match independent post-export reparsing within rounding error.
Supports ``ablation_mode`` ("A".."E") for reproducible ablation studies.
"""

from __future__ import annotations

import json
import struct
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from .collision import (
    CollisionMetrics,
    _NearestNeighborIndex,
    _smooth_displacement_field,
    detect_and_resolve_collisions,
    extract_exterior_surface,
    measure_layered_interference,
    measure_signed_distance_metrics,
    resolve_bottom_body_protrusion,
    resolve_residual_collisions,
)
from .deformation import apply_regional_deformation, build_deformation_plan, compute_vertical_anchor_shift
from .quality import QualityMetrics, assess_geometry_quality
from .regions import compute_region_weights, extract_body_cross_sections
from .smoothing import (
    build_position_weld_groups,
    compute_welded_normals,
    constrained_taubin_tangential_smooth,
    enforce_seam_continuity,
    laplacian_smooth_with_anchors,
    measure_seam_continuity,
    pack_seam_index,
)

ADAPTATION_ALGO_VERSION = "garment-adapt-v2.3.3"
METRIC_VERSION = "metric-v2.2"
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
    metric_version: str = METRIC_VERSION
    measurement_method: str = "nearest_vertex_normal_projection_approx"
    fit_category: str = "comfortable"
    collision_after_initial: dict[str, Any] = field(default_factory=dict)
    collision_after_smoothing: dict[str, Any] = field(default_factory=dict)
    collision_final: dict[str, Any] = field(default_factory=dict)
    quality_final: dict[str, Any] = field(default_factory=dict)
    geometry_digest: str = ""
    validation_warnings: list[str] = field(default_factory=list)
    layer_metrics: dict[str, Any] = field(default_factory=dict)
    layer_conflict_level: str = "none"  # none | warning | incompatible
    layer_conflict_reasons: list[str] = field(default_factory=list)
    recommended_client_action: str = "render"  # render | render_with_warning | keep_previous_and_prompt
    vertical_anchor_shift_mm: float = 0.0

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


def _pos_float(d: dict[str, Any] | None, key: str) -> float | None:
    if not isinstance(d, dict):
        return None
    try:
        v = float(d.get(key))
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


def _evaluate_layer_compatibility(
    *,
    outer_dims: dict[str, Any] | None,
    inner_dims: dict[str, Any] | None,
    layer_metrics: dict[str, float | int] | None,
    body_measurements: dict[str, Any] | None = None,
) -> tuple[str, list[str], str]:
    """Classify layering compatibility using physical garment dimensions (cm) & final GLB residuals.

    Never compares letter sizes (S/M/L/XL). Returns ``(level, reasons, client_action)``.
    """
    reasons: list[str] = []
    level = "none"

    def _bump(target: str) -> None:
        nonlocal level
        order = {"none": 0, "warning": 1, "incompatible": 2}
        if order[target] > order[level]:
            level = target

    if isinstance(outer_dims, dict) and isinstance(inner_dims, dict):
        o_chest = _pos_float(outer_dims, "chest_cm")
        i_chest = _pos_float(inner_dims, "chest_cm")
        if o_chest is not None and i_chest is not None:
            margin = round(o_chest - i_chest, 1)
            if margin < 0.0:
                _bump("incompatible")
                reasons.append(f"外套胸围比内搭小 {abs(margin):.1f} cm（外套 {o_chest:.1f} vs 内搭 {i_chest:.1f} cm）")
            elif margin < 6.0:
                _bump("warning")
                reasons.append(f"外套与内搭胸围差仅 {margin:.1f} cm（低于宽松叠穿建议 6.0 cm）")

        o_sh = _pos_float(outer_dims, "shoulder_cm")
        i_sh = _pos_float(inner_dims, "shoulder_cm")
        if o_sh is not None and i_sh is not None:
            sh_margin = round(o_sh - i_sh, 1)
            if sh_margin < 0.0:
                _bump("warning")
                reasons.append(f"外套肩宽比内搭窄 {abs(sh_margin):.1f} cm（外套 {o_sh:.1f} vs 内搭 {i_sh:.1f} cm）")

        o_len = _pos_float(outer_dims, "length_cm")
        i_len = _pos_float(inner_dims, "length_cm")
        if o_len is not None and i_len is not None:
            len_margin = round(o_len - i_len, 1)
            if len_margin < -2.0:
                _bump("warning")
                reasons.append(f"外套衣长比内搭短 {abs(len_margin):.1f} cm，下摆可能明显外露")

    if layer_metrics:
        ext_io = float(layer_metrics.get("ext_inner_outside_outer_rate", 0.0))
        ext_oi = float(layer_metrics.get("ext_outer_vs_inner_clip_rate", 0.0))
        max_prot = float(layer_metrics.get("ext_inner_max_protrude_mm", 0.0))
        outer_tight_on_body = False
        if isinstance(outer_dims, dict) and isinstance(body_measurements, dict):
            oc = _pos_float(outer_dims, "chest_cm")
            bc = _pos_float(body_measurements, "chest_cm")
            os_ = _pos_float(outer_dims, "shoulder_cm")
            bs = _pos_float(body_measurements, "shoulder_cm")
            if oc is not None and bc is not None and os_ is not None and bs is not None:
                # Jacket is smaller than the wearer's own torso in BOTH chest and shoulder
                outer_tight_on_body = (oc - bc) < 0.0 and (os_ - bs) < 0.0
        if ext_io >= 0.08 or ext_oi >= 0.08:
            _bump("incompatible")
            reasons.append(
                f"导出 GLB 双向外表面残留叠穿严重（内穿外 {ext_io*100:.1f}%，外陷内 {ext_oi*100:.1f}%，最大穿出 {max_prot:.1f} mm）"
            )
        elif outer_tight_on_body and (ext_io >= 0.035 or max_prot >= 50.0):
            _bump("incompatible")
            reasons.append(
                f"外套胸围与肩宽相对当前体型均为负余量且存在显著内穿外风险（内穿外 {ext_io*100:.1f}%，最大穿出 {max_prot:.1f} mm），建议升码重试"
            )
        elif ext_io >= 0.025 or ext_oi >= 0.025:
            _bump("warning")
            reasons.append(
                f"导出 GLB 存在局部层间接触（内穿外 {ext_io*100:.1f}%，外陷内 {ext_oi*100:.1f}%，最大穿出 {max_prot:.1f} mm）"
            )

    action = (
        "keep_previous_and_prompt"
        if level == "incompatible"
        else ("render_with_warning" if level == "warning" else "render")
    )
    return level, reasons, action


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
    inner_size_chart: dict[str, Any] | None = None,
    clearance_m: float = 0.0045,
    ablation_mode: str = "E",
    reparse_final: bool = True,
) -> tuple[bytes, AdaptationReport]:
    """Adapt a garment GLB regionally for target body & size with final-GLB quality re-measurement."""
    mode = (ablation_mode or "E").strip().upper()
    if mode not in ("A", "B", "C", "D", "E"):
        raise ValueError(f"不支持的 ablation_mode：{ablation_mode}")

    body_pts, body_nrm, body_bounds = _extract_reference_surface(body_glb_bytes)
    cross_sections = extract_body_cross_sections(body_pts, body_bounds)
    body_center_xz = np.array([float(body_pts[:, 0].mean()), float(body_pts[:, 2].mean())], dtype=np.float64)
    body_tree = _NearestNeighborIndex(body_pts) if len(body_pts) > 0 else None

    inner_pts = inner_nrm = None
    inner_ext_pts = inner_ext_nrm = None
    inner_ext_frac = None
    inner_tree = None
    if inner_garment_glb_bytes:
        inner_pts, inner_nrm, _ = _extract_reference_surface(inner_garment_glb_bytes)
        if len(inner_pts) > 0:
            inner_ext_pts, inner_ext_nrm, inner_ext_mask = extract_exterior_surface(
                inner_pts, inner_nrm, body_center_xz
            )
            inner_ext_frac = round(float(inner_ext_mask.mean()), 4)
            inner_tree = _NearestNeighborIndex(inner_ext_pts)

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
            nrm = (
                _read_vec3(bin_buf, no, ns, nc).astype(np.float64)
                if nc == len(pos)
                else compute_welded_normals(pos, faces).astype(np.float64)
            )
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

    # Identify UV-seam coincident vertex groups (normal-compatible only so inner linings stay distinct)
    weld_groups = build_position_weld_groups(orig_all, nrm_all)
    seam_index = pack_seam_index(weld_groups) if weld_groups else None

    if mode == "A":
        final_pts = orig_all.copy()
        y_shift_m = 0.0
        col_before = measure_signed_distance_metrics(final_pts, nrm_all, body_pts, body_nrm, body_center_xz=body_center_xz, ref_tree=body_tree)
        col_after_initial = col_before
        col_after_smoothing = col_before
        iters_run = 0
    else:
        # V2.2: Proportional anatomical vertical anchor alignment before section sampling & weights
        use_cs = cross_sections if mode == "E" else None
        align_v = mode == "E"
        y_anchor_orig = float(orig_all[:, 1].max())
        y_shift_m = compute_vertical_anchor_shift(y_anchor_orig, body_bounds) if align_v else 0.0
        orig_for_weights = orig_all.copy()
        if y_shift_m != 0.0:
            orig_for_weights[:, 1] += y_shift_m

        region_names, region_weights = compute_region_weights(
            orig_for_weights, body_bounds, slot, cross_sections=use_cs
        )
        deformed = apply_regional_deformation(
            orig_all,
            region_names,
            region_weights,
            plan,
            body_bounds,
            cross_sections=use_cs,
            align_vertical_anchor=align_v,
        )
        if mode == "E" and seam_index is not None:
            deformed = enforce_seam_continuity(deformed, seam_index)

        # Protect collar/hem/waistband extremes during smoothing
        g_min_y = float(deformed[:, 1].min())
        g_max_y = float(deformed[:, 1].max())
        anchor_mask = (deformed[:, 1] <= g_min_y + 0.015) | (deformed[:, 1] >= g_max_y - 0.015)

        # Pre-check physical cm layering mismatch (never compares letter sizes)
        pre_layer_level, _, _ = _evaluate_layer_compatibility(
            outer_dims=target_size_chart if (slot or "").strip().lower() == "outerwear" else None,
            inner_dims=inner_size_chart if (slot or "").strip().lower() == "outerwear" else None,
            layer_metrics=None,
        )
        layer_physically_incompatible = pre_layer_level == "incompatible"

        if mode == "B":
            col_before = measure_signed_distance_metrics(deformed, nrm_all, body_pts, body_nrm, body_center_xz=body_center_xz, ref_tree=body_tree)
            final_pts = deformed
            col_after_initial = col_before
            col_after_smoothing = col_before
            iters_run = 0
        else:
            # Stage-1 collision resolution (cap displacement on physically incompatible fits — never inflate wildly)
            is_bottom_slot = (slot or "").strip().lower() == "bottom"
            total_cap = 0.016 if (plan.fit_category == "incompatible" or layer_physically_incompatible) else 0.024
            resolved, col_before, col_after_initial, iters_run = detect_and_resolve_collisions(
                deformed,
                nrm_all,
                body_pts,
                body_nrm,
                inner_garment_pts=None if layer_physically_incompatible else inner_pts,
                inner_garment_normals=None if layer_physically_incompatible else inner_nrm,
                clearance_m=clearance_m,
                max_total_disp_m=total_cap,
                body_tree=body_tree,
                inner_ext_pts=None if layer_physically_incompatible else inner_ext_pts,
                inner_ext_nrm=None if layer_physically_incompatible else inner_ext_nrm,
                inner_tree=None if layer_physically_incompatible else inner_tree,
                faces=faces_all if is_bottom_slot else None,
                use_leg_axes=is_bottom_slot,
                seam_index=seam_index if (is_bottom_slot and mode == "E") else None,
            )
            if mode == "E" and seam_index is not None:
                resolved = enforce_seam_continuity(resolved, seam_index)

            # V2.3.3: Exterior-only, leg-axis-aware, displacement-smoothed leg protrusion fix
            if is_bottom_slot and mode == "E":
                pre_bnrm = compute_welded_normals(resolved, faces_all).astype(np.float64)
                resolved, _ = resolve_bottom_body_protrusion(
                    resolved,
                    pre_bnrm,
                    body_pts,
                    clearance_m=0.006,
                    max_total_disp_m=0.028,
                    max_iters=4,
                    ankle_preserve_margin_m=0.030,
                    slice_height_m=0.050,
                    faces=faces_all,
                    seam_index=seam_index,
                )
                if seam_index is not None:
                    resolved = enforce_seam_continuity(resolved, seam_index)

            if mode == "C":
                final_pts = resolved
                col_after_smoothing = col_after_initial
            elif mode == "D":
                smoothed = laplacian_smooth_with_anchors(
                    resolved, faces_all, iterations=1, strength=0.18, anchor_mask=anchor_mask
                )
                snrm = compute_welded_normals(smoothed, faces_all).astype(np.float64)
                col_after_smoothing = measure_signed_distance_metrics(smoothed, snrm, body_pts, body_nrm, body_center_xz=body_center_xz, ref_tree=body_tree)
                final_pts = smoothed
            else:
                # Mode E (full V2.2/V2.3.3):
                # For bottom multi-island meshes (e.g., bottom-001 with 0.93mm short edges),
                # smooth the relative displacement field instead of absolute coordinates so
                # UV island seams never shrink inward and flip back during seam welding.
                if is_bottom_slot:
                    disp_smooth = _smooth_displacement_field(
                        resolved - deformed,
                        faces_all,
                        iterations=3,
                        alpha=0.45,
                        max_outlier_diff_m=0.004,
                        seam_index=seam_index,
                    )
                    smoothed = deformed + disp_smooth
                    if seam_index is not None:
                        smoothed = enforce_seam_continuity(smoothed, seam_index)
                else:
                    cur_nrm = compute_welded_normals(resolved, faces_all).astype(np.float64)
                    smoothed = constrained_taubin_tangential_smooth(
                        resolved,
                        faces_all,
                        cur_nrm,
                        iterations=2,
                        lam=0.28,
                        mu=-0.29,
                        tangent_weight=0.75,
                        anchor_mask=anchor_mask,
                        weld_groups=seam_index,
                    )
                snrm = compute_welded_normals(smoothed, faces_all).astype(np.float64)
                col_after_smoothing = measure_signed_distance_metrics(smoothed, snrm, body_pts, body_nrm, body_center_xz=body_center_xz, ref_tree=body_tree)

                polished = resolve_residual_collisions(
                    smoothed,
                    snrm,
                    body_pts,
                    body_nrm,
                    inner_garment_pts=None if layer_physically_incompatible else inner_pts,
                    inner_garment_normals=None if layer_physically_incompatible else inner_nrm,
                    clearance_m=0.0028,
                    max_step_m=0.0025,
                    max_total_disp_m=(0.005 if (plan.fit_category == "incompatible" or layer_physically_incompatible) else 0.010),
                    body_tree=body_tree,
                    inner_ext_pts=None if layer_physically_incompatible else inner_ext_pts,
                    inner_ext_nrm=None if layer_physically_incompatible else inner_ext_nrm,
                    inner_tree=None if layer_physically_incompatible else inner_tree,
                    faces=faces_all if is_bottom_slot else None,
                    use_leg_axes=is_bottom_slot,
                    seam_index=seam_index if (is_bottom_slot and mode == "E") else None,
                )
                if seam_index is not None:
                    polished = enforce_seam_continuity(polished, seam_index)
                final_pts = polished

    new_normals = compute_welded_normals(final_pts, faces_all)

    # Write updated positions & normals back in place (zero dead bytes)
    for start, end, pos_idx, nrm_idx, po, ps, _ in slices:
        sub_pos = final_pts[start:end].astype(np.float32)
        _write_vec3(bin_buf, po, ps, sub_pos)
        if len(sub_pos) > 0:
            gltf["accessors"][pos_idx]["min"] = [round(float(v), 6) for v in sub_pos.min(axis=0)]
            gltf["accessors"][pos_idx]["max"] = [round(float(v), 6) for v in sub_pos.max(axis=0)]
        if nrm_idx is not None:
            no, ns, nc, _ = _acc_layout(gltf, nrm_idx)
            if nc == len(sub_pos):
                _write_vec3(bin_buf, no, ns, new_normals[start:end])

    out_bytes = _pack_glb(gltf, bin_buf)

    # P0-05: Always evaluate final quality against the FINAL exported GLB geometry!
    if reparse_final:
        eval_pts, eval_nrm, _ = _extract_reference_surface(out_bytes)
    else:
        eval_pts, eval_nrm = final_pts.astype(np.float32).astype(np.float64), new_normals.astype(np.float64)

    col_final = measure_signed_distance_metrics(eval_pts, eval_nrm, body_pts, body_nrm, body_center_xz=body_center_xz, ref_tree=body_tree)
    seam_metrics = measure_seam_continuity(eval_pts, eval_nrm, seam_index if seam_index is not None else weld_groups)
    quality_final = assess_geometry_quality(
        orig_all,
        eval_pts,
        faces_all,
        collision_after=col_final,
        fit_warnings=plan.fit_warnings,
        clamped_regions=plan.clamped_regions,
        seam_metrics=seam_metrics,
    )

    norm_slot = (slot or "inner_top").strip().lower()
    layer_metrics: dict[str, Any] = {}
    layer_conflict_level = "none"
    layer_conflict_reasons: list[str] = []
    recommended_client_action = "render"
    if norm_slot == "outerwear" and inner_pts is not None and inner_nrm is not None:
        layer_metrics = measure_layered_interference(
            eval_pts,
            eval_nrm,
            inner_pts,
            inner_nrm,
            body_center_xz=body_center_xz,
            inner_ext_pts=inner_ext_pts,
            inner_ext_nrm=inner_ext_nrm,
            inner_tree=inner_tree,
            inner_ext_fraction=inner_ext_frac,
        )
        layer_conflict_level, layer_conflict_reasons, recommended_client_action = _evaluate_layer_compatibility(
            outer_dims=target_size_chart,
            inner_dims=inner_size_chart,
            layer_metrics=layer_metrics,
            body_measurements=body_measurements,
        )

    final_confidence = quality_final.confidence_level
    if layer_conflict_level == "incompatible":
        final_confidence = "low"
    elif layer_conflict_level == "warning" and final_confidence == "high":
        final_confidence = "medium"

    col_final_dict = asdict(col_final)
    quality_final_dict = asdict(quality_final)
    quality_final_dict["confidence_level"] = final_confidence
    report = AdaptationReport(
        algo_version=ADAPTATION_ALGO_VERSION,
        metric_version=METRIC_VERSION,
        measurement_method="nearest_vertex_normal_projection_approx",
        slot=norm_slot,
        target_size=target_size,
        fit_category=plan.fit_category,
        confidence_level=final_confidence,
        estimated_mode=plan.estimated_mode,
        ease_cm=plan.ease_cm,
        fit_warnings=plan.fit_warnings,
        recommended_alternative=plan.recommended_alternative,
        clamped_regions=plan.clamped_regions,
        collision_before=asdict(col_before),
        collision_after_initial=asdict(col_after_initial),
        collision_after_smoothing=asdict(col_after_smoothing),
        collision_final=col_final_dict,
        collision_after=col_final_dict,
        collision_iters=iters_run,
        quality=quality_final_dict,
        quality_final=quality_final_dict,
        geometry_digest=quality_final.geometry_digest,
        validation_warnings=quality_final.validation_warnings,
        layer_metrics=layer_metrics,
        layer_conflict_level=layer_conflict_level,
        layer_conflict_reasons=layer_conflict_reasons,
        recommended_client_action=recommended_client_action,
        vertical_anchor_shift_mm=round(y_shift_m * 1000.0, 2),
        disclaimer=(
            "基于解剖垂直锚点对齐、截面驱动分区域变形、防收缩约束平滑与双面外表面过滤的两阶段碰撞复查生成"
            "（非动态布料物理仿真），最终质量与叠穿冲突严格基于导出 GLB 重新解析测量。"
        ),
    )
    return out_bytes, report
