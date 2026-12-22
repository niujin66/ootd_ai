"""Asset package validation for the OOTD AI server (task 3).

Follows the package and manifest conventions in docs/architecture.md (§5):
a package directory contains ``manifest.json`` plus the GLB files it
references.  This module performs the *automatic, machine-checkable*
validation only.  Human checks — person similarity, size truthfulness,
garment fitting and clipping — are listed in ``manual_checks`` and are
explicitly NOT verified here.

The validator never modifies the input package.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import struct
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

import numpy as np
import trimesh

SUPPORTED_SCHEMA_VERSION = 1
TOOL_VERSION = "0.1.0"

REQUIRED_MANIFEST_FIELDS = (
    "schema_version",
    "person_id",
    "catalog_version",
    "pose_id",
    "assets",
)
OPTIONAL_MANIFEST_FIELDS = ("body_measurements", "person_display_name")
REQUIRED_ASSET_FIELDS = ("asset_type", "asset_id", "relative_file", "source")
GARMENT_REQUIRED_FIELDS = ("display_name", "available")
GARMENT_OPTIONAL_FIELDS = ("tags", "slot", "layer", "covers_slots", "catalog_source")
ALLOWED_ASSET_TYPES = ("person", "garment")
ALLOWED_GARMENT_SLOTS = ("inner_top", "outerwear", "bottom")
ALLOWED_CATALOG_SOURCES = ("personal", "merchant")

# Generous sanity bounds.  Violations are reported as warnings only: the tool
# must not turn an unproven threshold into a verdict about the real person.
MAX_PLAUSIBLE_AXIS_METERS = 10.0
MIN_PLAUSIBLE_AXIS_METERS = 1e-3

# --- UV seam-gate thresholds (fullbody-2dgs-v5 目标1：接缝闭合门禁) ---------------
# 同一原始 3D 点被拆成多顶点时，其坐标应几乎重合；接缝两侧端点最大偏移必须
# 小于该阈值，否则视为“未焊接接缝/撕裂”，阻断打包。
SEAM_GAP_TOL_M = 5e-4          # 0.5 mm，任务卡规定的闭合容差
SEAM_MATCH_SEARCH_M = 1.5e-3   # 只在 1.5 mm 邻域内寻找“应当重合”的对侧边界边
SEAM_PARALLEL_DOT = 0.9        # 两条边界边方向须大致平行才认定为同一接缝两侧
DEGENERATE_AREA_M2 = 1e-12     # 面积低于此值的三角面视为退化面
POSITION_GROUP_TOL_M = 1e-4    # 顶点按 0.1 mm 量化分组，用于统计 UV 拆点

MANUAL_CHECKS = [
    "本人相似度：需本人确认面部、头身比与体形能对应本人输入",
    "尺寸真实性：需真实身高数据对照；工具只报告异常范围",
    "穿模与贴合：需人物与衣物在同一场景做 360° 正/侧/背/斜侧检查",
    "门禁边界声明：机器自动校验仅检查几何拓扑、禁用扩展与穿模数值门禁，不代表真人外观与本人相似度通过",
]

FORBIDDEN_GLTF_EXTENSIONS = frozenset(
    {
        "KHR_mesh_quantization",
        "KHR_draco_mesh_compression",
        "EXT_meshopt_compression",
        "KHR_materials_pbrSpecularGlossiness",
        "KHR_materials_specular",
        "KHR_materials_sheen",
        "KHR_texture_basisu",
        "EXT_mesh_gpu_instancing",
    }
)
CLIPPING_DEPTH_TOL_M = 0.002       # 深入体表超过 2 mm 视为穿模顶点
CLIPPING_WARN_RATIO = 0.10         # 超过 10% 发出警告
CLIPPING_STRICT_FAIL_RATIO = 0.35  # strict 模式下超过 35% 阻断

_UNSAFE_PART = re.compile(r"[^0-9A-Za-z._\-]+")


@dataclass
class ValidationReport:
    """Result of validating one asset package."""

    ok: bool = True
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    manifest: dict = field(default_factory=dict)
    assets: list[dict] = field(default_factory=list)
    manual_checks: list[str] = field(default_factory=lambda: list(MANUAL_CHECKS))
    tool_version: str = TOOL_VERSION
    input_dir: str = ""

    def fail(self, *messages: str) -> None:
        self.ok = False
        self.errors.extend(messages)

    def as_dict(self) -> dict:
        return {
            "ok": self.ok,
            "automated_gate_passed": self.ok,
            "manual_visual_acceptance_required": True,
            "manual_visual_acceptance_status": "pending_human_review",
            "human_acceptance_note": "机器自动门禁通过仅表示格式、拓扑与穿模数值达标，不代表真人外观与本人相似度通过。",
            "tool_version": self.tool_version,
            "input_dir": self.input_dir,
            "errors": self.errors,
            "warnings": self.warnings,
            "manifest": self.manifest,
            "assets": self.assets,
            "manual_checks": self.manual_checks,
        }


def _is_safe_relative_path(relative_file: object) -> tuple[bool, str | None]:
    """Check a manifest ``relative_file`` value without touching the disk.

    Rejects empty values, absolute paths (POSIX root, Windows drive/UNC,
    including backslash variants), directory traversal and any path part
    outside the conservative ``[0-9A-Za-z._-]`` character set.
    """
    if not isinstance(relative_file, str) or not relative_file.strip():
        return False, "relative_file 为空或不是字符串"
    text = relative_file.replace("\\", "/").strip()
    if text.startswith("/") or text.startswith("//"):
        return False, "绝对路径"
    if re.match(r"^[A-Za-z]:", text):
        return False, "绝对路径（盘符）"
    candidate = PurePosixPath(text)
    parts = candidate.parts
    if not parts:
        return False, "空路径"
    for part in parts:
        if part == "..":
            return False, "目录穿越（..）"
        if part in ("", "."):
            continue
        if ":" in part:
            return False, f"路径含非法字符（:）于 {part!r}"
        if _UNSAFE_PART.search(part):
            return False, f"路径含非法字符于 {part!r}"
    return True, None


def _resolved_within(package_root: Path, candidate: Path) -> bool:
    """True when ``candidate`` is inside (or equal to) ``package_root``.

    A plain ``commonpath`` equality check is not sufficient: when ``candidate``
    is a file under a *sibling* directory of the root, their common path is
    exactly the root itself.  Use the strict prefix rule instead.
    """
    try:
        root_text = os.path.normcase(os.path.abspath(str(package_root)))
        candidate_text = os.path.normcase(os.path.abspath(str(candidate)))
    except (ValueError, OSError):
        return False
    return candidate_text == root_text or candidate_text.startswith(root_text + os.sep)


def _load_glb(path: Path) -> tuple[trimesh.Trimesh | None, str | None]:
    """Parse a GLB into a single Trimesh, or return a failure message."""
    try:
        loaded = trimesh.load(path, process=False)
    except Exception as exc:  # noqa: BLE001 - any parse failure is a validation error
        return None, f"无法解析 GLB：{exc}"
    if isinstance(loaded, trimesh.Scene):
        meshes = [g for g in loaded.geometry.values() if isinstance(g, trimesh.Trimesh)]
        if not meshes:
            return None, "GLB 场景中没有任何三角网格"
        if len(meshes) == 1:
            loaded = meshes[0]
        else:
            loaded = trimesh.util.concatenate(meshes)
    if not isinstance(loaded, trimesh.Trimesh):
        return None, "GLB 顶层不是网格或场景"
    return loaded, None


def _check_uv_seams(mesh: trimesh.Trimesh) -> tuple[dict, list[str]]:
    """Detect un-welded UV seams, orphan faces and degenerate triangles.

    Background: ``xatlas`` / Blender export splits one 3D coordinate into several
    vertex indices along UV seams.  If those duplicates are later pulled apart
    (e.g. by per-side smoothing), the seam tears open.  We therefore look for
    pairs of *boundary* edges (edges used by a single triangle) that are close
    and parallel but not coincident: their residual gap is the seam gap.  A gap
    above ``SEAM_GAP_TOL_M`` (0.5 mm) is reported as a blocking error.

    Returns ``(record, errors)`` where ``record`` holds machine-readable metrics.
    """
    record: dict = {
        "seam_max_gap_mm": 0.0,
        "open_seam_pairs": 0,
        "orphan_faces": 0,
        "degenerate_faces": 0,
        "uv_split_vertices": 0,
    }
    errors: list[str] = []

    vertices = getattr(mesh, "vertices", None)
    faces = getattr(mesh, "faces", None)
    if vertices is None or faces is None or len(vertices) == 0 or len(faces) == 0:
        return record, errors
    verts = np.asarray(vertices, dtype=float)
    tri = np.asarray(faces, dtype=np.int64)

    # 1) UV 拆点统计：按 0.1 mm 量化后，落在同一格内的重复顶点数。
    keys = np.round(verts / POSITION_GROUP_TOL_M).astype(np.int64)
    _, inverse, counts = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
    record["uv_split_vertices"] = int(len(verts) - len(counts))

    # 2) 退化面（面积≈0）。
    cross = np.cross(verts[tri[:, 1]] - verts[tri[:, 0]], verts[tri[:, 2]] - verts[tri[:, 0]])
    area = 0.5 * np.linalg.norm(cross, axis=1)
    degenerate = int((area < DEGENERATE_AREA_M2).sum())
    record["degenerate_faces"] = degenerate
    if degenerate:
        errors.append(f"存在 {degenerate} 个退化三角面（面积≈0，会导致法线/光照异常）")

    # 3) 边统计，找出只被一个三角面使用的边界边。
    n = len(verts)
    edge_pairs = np.vstack([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    edge_pairs = np.sort(edge_pairs, axis=1)
    edge_keys = edge_pairs[:, 0] * n + edge_pairs[:, 1]
    _, counts_e = np.unique(edge_keys, return_counts=True)
    boundary_mask = counts_e == 1
    if boundary_mask.any():
        boundary_keys = np.unique(edge_keys)[boundary_mask]
        bedges = np.stack([boundary_keys // n, boundary_keys % n], axis=1)

        # 3a) 孤立面：按“精确重合坐标”焊接顶点后，三条边都没有邻接面的面。
        #     （GLB 常把同一位置拆成多顶点，故先按 1e-6 焊接再判邻接。）
        weld_key = np.round(verts / 1e-6).astype(np.int64)
        _, weld_inv = np.unique(weld_key, axis=0, return_inverse=True)
        triw = weld_inv[tri]
        ew = np.sort(np.vstack([triw[:, [0, 1]], triw[:, [1, 2]], triw[:, [2, 0]]]), axis=1)
        ew_keys = ew[:, 0] * (int(weld_inv.max()) + 1) + ew[:, 1]
        uni_u, uni_c = np.unique(ew_keys, return_counts=True)
        aligned = uni_c[np.searchsorted(uni_u, ew_keys)]
        edge_shared = aligned.reshape(3, len(tri)) > 1
        orphan = int((~edge_shared.any(axis=0)).sum())
        record["orphan_faces"] = orphan
        if orphan:
            errors.append(f"存在 {orphan} 个孤立面（三条边均无邻接面，疑似漂浮碎面）")

        # 3b) 未焊接接缝：寻找近邻、平行、非共点的两条边界边。
        mids = (verts[bedges[:, 0]] + verts[bedges[:, 1]]) / 2.0
        dirs = verts[bedges[:, 1]] - verts[bedges[:, 0]]
        dlen = np.linalg.norm(dirs, axis=1)
        unit = np.zeros_like(dirs)
        good = dlen > 1e-9
        unit[good] = dirs[good] / dlen[good, None]

        cell = np.round(mids / SEAM_MATCH_SEARCH_M).astype(np.int64)
        buckets: dict[tuple, list] = {}
        for idx in range(len(bedges)):
            buckets.setdefault((int(cell[idx, 0]), int(cell[idx, 1]), int(cell[idx, 2])), []).append(idx)

        open_pairs = 0
        max_gap = 0.0
        matched: set[int] = set()
        for i in range(len(bedges)):
            if i in matched:
                continue
            ci = cell[i]
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        for j in buckets.get((int(ci[0] + dx), int(ci[1] + dy), int(ci[2] + dz)), ()):  # noqa: E501
                            if j <= i or j in matched:
                                continue
                            if set(bedges[i].tolist()) & set(bedges[j].tolist()):
                                continue
                            if not (good[i] and good[j]):
                                continue
                            if abs(float(np.dot(unit[i], unit[j]))) < SEAM_PARALLEL_DOT:
                                continue
                            a0, a1 = verts[bedges[i, 0]], verts[bedges[i, 1]]
                            b0, b1 = verts[bedges[j, 0]], verts[bedges[j, 1]]
                            gap = min(
                                max(np.linalg.norm(a0 - b0), np.linalg.norm(a1 - b1)),
                                max(np.linalg.norm(a0 - b1), np.linalg.norm(a1 - b0)),
                            )
                            if SEAM_GAP_TOL_M < gap <= SEAM_MATCH_SEARCH_M:
                                open_pairs += 1
                                matched.add(j)
                                max_gap = max(max_gap, gap)
                                break
        record["open_seam_pairs"] = open_pairs
        record["seam_max_gap_mm"] = round(max_gap * 1000.0, 4)
        if open_pairs:
            errors.append(
                f"检测到 {open_pairs} 处未闭合 UV 接缝（最大缝隙 {max_gap * 1000.0:.3f} mm "
                f"> {SEAM_GAP_TOL_M * 1000.0:.1f} mm），可能导致接缝撕裂与侧腰色差"
            )
    return record, errors


def _weld_topology_metrics(
    verts: np.ndarray,
    tri: np.ndarray,
    quant_m: float = POSITION_GROUP_TOL_M,
) -> dict:
    """Compute welded topological metrics (non-manifold edges, boundary loops, watertight, isolated verts)."""
    if len(verts) == 0 or len(tri) == 0:
        return {
            "welded_vertices": int(len(verts)),
            "welded_boundary_edges": 0,
            "welded_boundary_loops": 0,
            "nonmanifold_edges": 0,
            "isolated_vertices": int(len(verts)),
            "is_watertight": False,
        }

    referenced = np.zeros(len(verts), dtype=bool)
    referenced[tri.reshape(-1)] = True
    isolated_vertices = int((~referenced).sum())

    weld_key = np.round(verts / quant_m).astype(np.int64)
    _, weld_inv, _ = np.unique(weld_key, axis=0, return_inverse=True, return_counts=True)
    nw = int(weld_inv.max()) + 1 if len(weld_inv) else 0
    triw = weld_inv[tri]
    valid_tri = (triw[:, 0] != triw[:, 1]) & (triw[:, 1] != triw[:, 2]) & (triw[:, 0] != triw[:, 2])
    triw = triw[valid_tri]
    if len(triw) == 0:
        return {
            "welded_vertices": nw,
            "welded_boundary_edges": 0,
            "welded_boundary_loops": 0,
            "nonmanifold_edges": 0,
            "isolated_vertices": isolated_vertices,
            "is_watertight": False,
        }

    ew = np.sort(np.vstack([triw[:, [0, 1]], triw[:, [1, 2]], triw[:, [2, 0]]]), axis=1)
    ew_keys = ew[:, 0] * nw + ew[:, 1]
    u_keys, u_counts = np.unique(ew_keys, return_counts=True)
    nonmanifold_edges = int((u_counts > 2).sum())
    bnd_keys = u_keys[u_counts == 1]
    welded_boundary_edges = int(len(bnd_keys))

    adj: dict[int, list[int]] = defaultdict(list)
    bnd_verts: set[int] = set()
    for k in bnd_keys:
        a = int(k // nw)
        b = int(k % nw)
        adj[a].append(b)
        adj[b].append(a)
        bnd_verts.add(a)
        bnd_verts.add(b)
    seen: set[int] = set()
    welded_loops = 0
    for sv in sorted(bnd_verts):
        if sv in seen:
            continue
        welded_loops += 1
        stack = [sv]
        seen.add(sv)
        while stack:
            cur = stack.pop()
            for nb in adj[cur]:
                if nb not in seen:
                    seen.add(nb)
                    stack.append(nb)

    is_watertight = bool(welded_boundary_edges == 0 and nonmanifold_edges == 0)
    return {
        "welded_vertices": nw,
        "welded_boundary_edges": welded_boundary_edges,
        "welded_boundary_loops": welded_loops,
        "nonmanifold_edges": nonmanifold_edges,
        "isolated_vertices": isolated_vertices,
        "is_watertight": is_watertight,
    }


def _collect_referenced_bufferviews(js: dict) -> set[int]:
    """Return every glTF 2.0 bufferView index referenced by accessors/images/skins/animations."""
    used: set[int] = set()
    accessors = js.get("accessors") or []

    def _mark_bv(idx: object) -> None:
        if isinstance(idx, int) and not isinstance(idx, bool):
            used.add(idx)

    def _mark_accessor(idx: object) -> None:
        if not isinstance(idx, int) or isinstance(idx, bool):
            return
        if not (0 <= idx < len(accessors)):
            return
        acc = accessors[idx]
        if not isinstance(acc, dict):
            return
        _mark_bv(acc.get("bufferView"))
        sparse = acc.get("sparse")
        if isinstance(sparse, dict):
            for sub in ("indices", "values"):
                part = sparse.get(sub)
                if isinstance(part, dict):
                    _mark_bv(part.get("bufferView"))

    for mesh in js.get("meshes") or []:
        if not isinstance(mesh, dict):
            continue
        for prim in mesh.get("primitives") or []:
            if not isinstance(prim, dict):
                continue
            attrs = prim.get("attributes")
            if isinstance(attrs, dict):
                for acc_idx in attrs.values():
                    _mark_accessor(acc_idx)
            _mark_accessor(prim.get("indices"))
            targets = prim.get("targets")
            if isinstance(targets, list):
                for tgt in targets:
                    if isinstance(tgt, dict):
                        for acc_idx in tgt.values():
                            _mark_accessor(acc_idx)
                    else:
                        _mark_accessor(tgt)
            exts = prim.get("extensions")
            if isinstance(exts, dict):
                for ext_obj in exts.values():
                    if isinstance(ext_obj, dict):
                        _mark_bv(ext_obj.get("bufferView"))

    for img in js.get("images") or []:
        if isinstance(img, dict):
            _mark_bv(img.get("bufferView"))

    for skin in js.get("skins") or []:
        if isinstance(skin, dict):
            _mark_accessor(skin.get("inverseBindMatrices"))

    for anim in js.get("animations") or []:
        if not isinstance(anim, dict):
            continue
        for sampler in anim.get("samplers") or []:
            if isinstance(sampler, dict):
                _mark_accessor(sampler.get("input"))
                _mark_accessor(sampler.get("output"))

    return used


def _inspect_glb_container(
    glb_path: Path,
    *,
    integrity_strict: bool = False,
) -> tuple[dict, list[str], list[str]]:
    """Inspect raw GLB JSON chunk for forbidden extensions, materials, unusedBV, and NORMALs."""
    errors: list[str] = []
    warnings: list[str] = []
    empty_meta = {
        "forbidden_extensions": [],
        "materials_count": 0,
        "textures_count": 0,
        "images_count": 0,
        "unused_bufferview_count": 0,
        "unused_bufferview_bytes": 0,
        "unused_bufferview_kb": 0.0,
        "primitives_total": 0,
        "primitives_missing_normal": 0,
        "has_normals": False,
    }
    data = glb_path.read_bytes()
    if len(data) < 20:
        return empty_meta, ["GLB 文件过短"], warnings
    magic, _, _ = struct.unpack_from("<III", data, 0)
    if magic != 0x46546C67:
        return empty_meta, ["不是合法 GLB 魔数"], warnings

    off = 12
    js: dict | None = None
    while off + 8 <= len(data):
        clen, ctype = struct.unpack_from("<II", data, off)
        off += 8
        chunk = data[off : off + clen]
        off += clen
        if ctype == 0x4E4F534A:
            js = json.loads(chunk.decode("utf-8"))
            break
    if not isinstance(js, dict):
        return empty_meta, ["GLB 缺少 JSON chunk"], warnings

    used = set(js.get("extensionsUsed") or [])
    required = set(js.get("extensionsRequired") or [])
    materials = js.get("materials") or []
    mat_exts: set[str] = set()
    for mat in materials:
        if isinstance(mat, dict) and isinstance(mat.get("extensions"), dict):
            mat_exts.update(mat["extensions"].keys())
    forbidden = sorted((used | required | mat_exts) & FORBIDDEN_GLTF_EXTENSIONS)
    if forbidden:
        errors.append(f"包含移动端/Filament 禁用 glTF 扩展：{', '.join(forbidden)}")

    textures = js.get("textures") or []
    images = js.get("images") or []
    empty_materials = 0
    for mat in materials:
        pbr = (mat or {}).get("pbrMetallicRoughness") or {}
        if pbr.get("baseColorTexture") is None and pbr.get("baseColorFactor") is None:
            empty_materials += 1
    if empty_materials:
        warnings.append(f"存在 {empty_materials} 个既无 baseColorTexture 也无 baseColorFactor 的材质")

    broken_images = 0
    for img in images:
        if not isinstance(img, dict):
            broken_images += 1
            continue
        if img.get("bufferView") is None and not img.get("uri"):
            broken_images += 1
    if broken_images:
        errors.append(f"存在 {broken_images} 个缺少 bufferView/uri 的损坏贴图定义")

    # V2 A-1 integrity check 1: unreferenced bufferViews (dead bytes in BIN chunk)
    buffer_views = js.get("bufferViews") or []
    used_bvs = _collect_referenced_bufferviews(js)
    unused_bv_indices = [i for i in range(len(buffer_views)) if i not in used_bvs]
    unused_bv_bytes = sum(
        int((buffer_views[i] or {}).get("byteLength") or 0)
        for i in unused_bv_indices
        if isinstance(buffer_views[i], dict)
    )
    unused_bv_kb = round(unused_bv_bytes / 1024.0, 2)
    if unused_bv_indices or unused_bv_bytes > 0:
        msg = (
            f"存在 {len(unused_bv_indices)} 个未引用 bufferView"
            f"（死字节 {unused_bv_kb:.2f} KiB / {unused_bv_bytes} B）"
        )
        if integrity_strict:
            errors.append(msg)
        else:
            warnings.append(msg)

    # V2 A-1 integrity check 2: NORMAL vertex attribute completeness on mesh primitives
    primitives_total = 0
    primitives_missing_normal = 0
    for mesh in js.get("meshes") or []:
        if not isinstance(mesh, dict):
            continue
        for prim in mesh.get("primitives") or []:
            if not isinstance(prim, dict):
                continue
            attrs = prim.get("attributes")
            if not isinstance(attrs, dict) or "POSITION" not in attrs:
                continue
            primitives_total += 1
            if "NORMAL" not in attrs:
                primitives_missing_normal += 1
    has_normals = primitives_total > 0 and primitives_missing_normal == 0
    if primitives_missing_normal > 0 and integrity_strict:
        errors.append(
            f"存在 {primitives_missing_normal}/{primitives_total} 个网格图元缺少 NORMAL 顶点法线属性"
            "（会导致移动端 PBR 光照发平或异常高光）"
        )

    return (
        {
            "forbidden_extensions": forbidden,
            "materials_count": len(materials),
            "textures_count": len(textures),
            "images_count": len(images),
            "unused_bufferview_count": len(unused_bv_indices),
            "unused_bufferview_bytes": unused_bv_bytes,
            "unused_bufferview_kb": unused_bv_kb,
            "primitives_total": primitives_total,
            "primitives_missing_normal": primitives_missing_normal,
            "has_normals": has_normals,
        },
        errors,
        warnings,
    )


def _compute_vertex_normals_numpy(verts: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Compute smooth vertex normals purely in NumPy (no scipy sparse dependency)."""
    if len(verts) == 0 or len(faces) == 0:
        return np.zeros_like(verts, dtype=np.float64)
    p0 = verts[faces[:, 0]]
    p1 = verts[faces[:, 1]]
    p2 = verts[faces[:, 2]]
    fn = np.cross(p1 - p0, p2 - p0)
    vn = np.zeros_like(verts, dtype=np.float64)
    for k in range(3):
        np.add.at(vn, faces[:, k], fn)
    norms = np.linalg.norm(vn, axis=1, keepdims=True)
    return np.where(norms > 1e-12, vn / np.maximum(norms, 1e-12), np.array([0.0, 1.0, 0.0]))


def _check_garment_body_clearance(
    body_mesh: trimesh.Trimesh,
    garment_mesh: trimesh.Trimesh,
    max_samples: int = 3000,
    min_facing_dot: float = 0.20,
) -> dict:
    """Signed tangent-plane clearance with Y-band crop & same-facing normal filtering (pure NumPy)."""
    gv = np.asarray(garment_mesh.vertices, dtype=np.float64)
    gf = np.asarray(getattr(garment_mesh, "faces", []), dtype=np.int64)
    bv = np.asarray(body_mesh.vertices, dtype=np.float64)
    bf = np.asarray(getattr(body_mesh, "faces", []), dtype=np.int64)
    if len(gv) == 0 or len(bv) == 0 or len(bf) == 0:
        return {
            "sampled_vertices": 0,
            "clipping_ratio": 0.0,
            "min_signed_clearance_mm": 0.0,
            "p05_signed_clearance_mm": 0.0,
            "median_signed_clearance_mm": 0.0,
        }

    bn_all = _compute_vertex_normals_numpy(bv, bf)
    gn_all = _compute_vertex_normals_numpy(gv, gf) if len(gf) else None

    # Crop body to garment Y band (+/- 3 cm) so high-density head/shoe vertices don't dilute sampling
    g_ymin = float(gv[:, 1].min()) - 0.03
    g_ymax = float(gv[:, 1].max()) + 0.03
    y_mask = (bv[:, 1] >= g_ymin) & (bv[:, 1] <= g_ymax)
    if int(y_mask.sum()) >= 50:
        bv_crop = bv[y_mask]
        bn_crop = bn_all[y_mask]
    else:
        bv_crop = bv
        bn_crop = bn_all

    if len(bv_crop) > 12000:
        bstep = max(1, len(bv_crop) // 12000)
        bv_crop = bv_crop[::bstep][:12000]
        bn_crop = bn_crop[::bstep][:12000]

    if len(gv) > max_samples:
        step = max(1, len(gv) // max_samples)
        gv_s = gv[::step][:max_samples]
        gn_s = gn_all[::step][:max_samples] if gn_all is not None else None
    else:
        gv_s = gv
        gn_s = gn_all

    bv_sq = np.sum(bv_crop * bv_crop, axis=1)
    signed_list = []
    batch = 350
    for start in range(0, len(gv_s), batch):
        chunk = gv_s[start : start + batch]
        c_sq = np.sum(chunk * chunk, axis=1, keepdims=True)
        d2 = np.maximum(c_sq + bv_sq[None, :] - 2.0 * (chunk @ bv_crop.T), 0.0)

        if gn_s is not None:
            chunk_n = gn_s[start : start + batch]
            ndot = np.abs(chunk_n @ bn_crop.T)
            has_same = (ndot >= min_facing_dot).any(axis=1)
            d2_filtered = np.where(ndot >= min_facing_dot, d2, d2 + 1e9)
            nn_same = np.argmin(d2_filtered, axis=1)
            nn_raw = np.argmin(d2, axis=1)
            nn_idx = np.where(has_same, nn_same, nn_raw)
        else:
            nn_idx = np.argmin(d2, axis=1)

        diff = chunk - bv_crop[nn_idx]
        # True local tangent-plane signed projection (avoids chord-length inflation on curved torso/legs)
        signed_chunk = np.sum(diff * bn_crop[nn_idx], axis=1)
        signed_list.append(signed_chunk)

    signed = np.concatenate(signed_list, axis=0)
    clipping_ratio = float((signed < -CLIPPING_DEPTH_TOL_M).mean())
    return {
        "sampled_vertices": int(len(signed)),
        "clipping_ratio": round(clipping_ratio, 4),
        "min_signed_clearance_mm": round(float(signed.min()) * 1000.0, 2),
        "p05_signed_clearance_mm": round(float(np.percentile(signed, 5)) * 1000.0, 2),
        "median_signed_clearance_mm": round(float(np.median(signed)) * 1000.0, 2),
    }


def inspect_head_and_fused_pair(
    head_scan_path: str | Path,
    fused_person_path: str | Path,
) -> dict:
    """Compare raw scanned head mesh and final fused person model side by side."""
    results: dict = {}
    for key, path_val in (("head_scan", Path(head_scan_path)), ("fused_person", Path(fused_person_path))):
        mesh, err = _load_glb(path_val)
        if err is not None or mesh is None:
            raise ValueError(f"无法读取 {key}（{path_val}）：{err}")
        geom, g_errs, g_warns = _check_geometry(mesh, seam_strict=False)
        glb_meta, c_errs, c_warns = _inspect_glb_container(path_val)
        results[key] = {
            "file": str(path_val),
            **(geom or {}),
            **glb_meta,
            "errors": g_errs + c_errs,
            "warnings": g_warns + c_warns,
        }
    return {
        **results,
        "manual_visual_acceptance_required": True,
        "human_acceptance_note": "头扫与融合模型均须另行完成正面/侧面/3/4/背面真人相似度与颈部衔接人工目视验收。",
    }


def _check_geometry(mesh: trimesh.Trimesh, seam_strict: bool = False) -> tuple[dict | None, list[str], list[str]]:
    """Validate finite, non-empty, manifold, UV quality, and well-referenced geometry."""
    errors: list[str] = []
    warnings: list[str] = []
    vertices = getattr(mesh, "vertices", None)
    if vertices is None or len(vertices) == 0:
        return None, ["几何为空（无顶点）"], warnings
    arr = np.asarray(vertices)
    if not np.isfinite(arr).all():
        return None, ["几何包含非有限坐标（NaN/Inf）"], warnings
    minimum = arr.min(axis=0)
    maximum = arr.max(axis=0)
    bounds = [minimum.tolist(), maximum.tolist()]
    spans = maximum - minimum
    for label, span in zip("XYZ", spans):
        if span < MIN_PLAUSIBLE_AXIS_METERS or span > MAX_PLAUSIBLE_AXIS_METERS:
            warnings.append(
                f"几何 {label} 轴尺寸 {span:.4f} m 超出常规范围，需人工核对尺寸真实性"
            )
    faces = getattr(mesh, "faces", None)
    triangles = 0
    tri_arr = np.zeros((0, 3), dtype=np.int64)
    if faces is not None and len(faces):
        triangles = int(len(faces))
        tri_arr = np.asarray(faces, dtype=np.int64)
        if int(tri_arr.min()) < 0 or int(tri_arr.max()) >= len(arr):
            errors.append("面索引越界")
            tri_arr = np.zeros((0, 3), dtype=np.int64)
    else:
        errors.append("网格无三角形面")

    seam_record, seam_messages = _check_uv_seams(mesh)
    topo_record = _weld_topology_metrics(arr, tri_arr)
    if topo_record["nonmanifold_edges"] > 0:
        msg = f"存在 {topo_record['nonmanifold_edges']} 条非流形边（共享面数 > 2）"
        if seam_strict:
            errors.append(msg)
        else:
            warnings.append(msg)
    if topo_record["isolated_vertices"] > 0:
        warnings.append(f"存在 {topo_record['isolated_vertices']} 个未被引用的孤立顶点")

    # UV validity & bounds check
    uv_raw = getattr(getattr(mesh, "visual", None), "uv", None)
    has_uv = uv_raw is not None and len(uv_raw) == len(arr)
    uv_invalid_count = 0
    uv_out_of_unit_ratio = 0.0
    if has_uv:
        uv_arr = np.asarray(uv_raw, dtype=np.float64)
        bad_uv = (~np.isfinite(uv_arr).all(axis=1)) | (np.abs(uv_arr) > 10.0).any(axis=1)
        uv_invalid_count = int(bad_uv.sum())
        if uv_invalid_count > 0:
            msg = f"存在 {uv_invalid_count} 个异常 UV 顶点（NaN/Inf 或超出 [-10, 10]）"
            if seam_strict:
                errors.append(msg)
            else:
                warnings.append(msg)
        finite_uv = uv_arr[np.isfinite(uv_arr).all(axis=1)]
        if len(finite_uv):
            outside = (finite_uv < -0.05).any(axis=1) | (finite_uv > 1.05).any(axis=1)
            uv_out_of_unit_ratio = round(float(outside.mean()), 4)
            if uv_out_of_unit_ratio > 0.15:
                warnings.append(f"UV 坐标超出 [0,1] 占比偏高（{uv_out_of_unit_ratio * 100:.1f}%）")

    if seam_strict:
        errors.extend(seam_messages)
    return (
        {
            "vertices": int(len(arr)),
            "triangles": triangles,
            "bounds": bounds,
            "has_uv": bool(has_uv),
            "uv_invalid_count": uv_invalid_count,
            "uv_out_of_unit_ratio": uv_out_of_unit_ratio,
            **seam_record,
            **topo_record,
        },
        errors,
        warnings,
    )


def validate_package(
    package_dir: str | os.PathLike,
    expected_garments: int = 2,
    seam_strict: bool = False,
    integrity_strict: bool = False,
) -> ValidationReport:
    """Validate one asset package directory.  Never writes into the package.

    ``seam_strict`` enables the UV seam-gate as *blocking* errors (un-welded
    seams / degenerate / orphan faces).  ``integrity_strict`` enables the V2 A-1
    GLB container integrity gate as *blocking* errors (``unused_bufferview_bytes
    == 0`` and every mesh primitive carrying ``NORMAL``).  Both default to
    ``False`` so legacy v4/v5 packages remain importable while always recording
    per-asset metrics and warnings.
    """
    given = Path(package_dir)
    report = ValidationReport(input_dir=str(given))
    try:
        root = given.resolve()
    except OSError:
        report.fail(f"资产包目录无法解析：{given}")
        return report
    if not root.is_dir():
        report.fail(f"资产包目录不存在：{given}")
        return report

    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        report.fail("缺少 manifest.json")
        return report
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        report.fail(f"manifest.json 不是有效 JSON：{exc}")
        return report
    if not isinstance(manifest, dict):
        report.fail("manifest.json 顶层必须是 JSON 对象")
        return report
    report.manifest = manifest

    for key in manifest:
        if key not in REQUIRED_MANIFEST_FIELDS + OPTIONAL_MANIFEST_FIELDS:
            report.warnings.append(f"manifest 未知字段（忽略）：{key}")
    for field_name in REQUIRED_MANIFEST_FIELDS:
        if field_name not in manifest:
            report.fail(f"缺少必需字段：{field_name}")

    schema = manifest.get("schema_version")
    if schema != SUPPORTED_SCHEMA_VERSION:
        report.fail(f"不支持的 schema_version：{schema!r}（当前支持 {SUPPORTED_SCHEMA_VERSION}）")

    for field_name in ("person_id", "catalog_version", "pose_id"):
        value = manifest.get(field_name)
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", value):
            report.fail(f"{field_name} 必须为 1–64 位字母、数字、下划线或短横线，且以字母或数字开头")

    assets = manifest.get("assets")
    if not isinstance(assets, list):
        report.fail("assets 必须是数组")
        assets = []

    seen_ids: dict[str, int] = {}
    seen_files: dict[Path, str] = {}
    garment_count = 0
    person_count = 0
    person_mesh_obj: trimesh.Trimesh | None = None
    garment_mesh_items: list[tuple[dict, trimesh.Trimesh]] = []

    for index, asset in enumerate(assets):
        record: dict = {
            "index": index,
            "asset_id": None,
            "asset_type": None,
            "relative_file": None,
            "errors": [],
            "warnings": [],
            "size_bytes": None,
            "sha256": None,
            "vertices": None,
            "triangles": None,
            "bounds": None,
        }
        if not isinstance(asset, dict):
            report.fail(f"assets[{index}] 必须是对象")
            record["errors"].append("assets 元素不是对象")
            report.assets.append(record)
            continue

        for key in asset:
            if key not in REQUIRED_ASSET_FIELDS + GARMENT_REQUIRED_FIELDS + GARMENT_OPTIONAL_FIELDS:
                record["warnings"].append(f"资产 {index} 未知字段（忽略）：{key}")
        for field_name in REQUIRED_ASSET_FIELDS:
            if field_name not in asset:
                report.fail(f"assets[{index}] 缺少必需字段：{field_name}")

        asset_type = asset.get("asset_type")
        asset_id = asset.get("asset_id")
        relative_file = asset.get("relative_file")
        record.update(
            asset_id=asset_id,
            asset_type=asset_type,
            relative_file=relative_file,
        )

        if asset_type not in ALLOWED_ASSET_TYPES:
            report.fail(f"assets[{index}] asset_type 不支持：{asset_type!r}（允许 {'/'.join(ALLOWED_ASSET_TYPES)}）")
        if not isinstance(asset_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", asset_id):
            report.fail(f"assets[{index}] asset_id 格式无效")
        else:
            if asset_id in seen_ids:
                report.fail(f"重复的 asset_id：{asset_id}")
            seen_ids[asset_id] = index

        if asset_type == "garment":
            garment_count += 1
            for field_name in GARMENT_REQUIRED_FIELDS:
                if field_name not in asset:
                    report.fail(f"衣物资产 {asset_id or index} 缺少字段：{field_name}")
            display_name = asset.get("display_name")
            if display_name is not None and (not isinstance(display_name, str) or not display_name.strip()):
                report.fail(f"衣物资产 {asset_id or index} display_name 必须是非空字符串")
            available = asset.get("available")
            if available is not None and not isinstance(available, bool):
                report.fail(f"衣物资产 {asset_id or index} available 必须是布尔值")
            if "tags" in asset:
                tags = asset["tags"]
                if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
                    record["warnings"].append("tags 应为字符串数组（按原样接受，建议修正）")
            else:
                record["warnings"].append("衣物缺少 tags（推荐功能需要颜色/风格标签）")
            slot = asset.get("slot", "inner_top")
            if not isinstance(slot, str) or slot not in ALLOWED_GARMENT_SLOTS:
                report.fail(
                    f"衣物资产 {asset_id or index} slot 无效：{slot!r}（允许 {'/'.join(ALLOWED_GARMENT_SLOTS)}）"
                )
            default_layer = 2 if slot == "outerwear" else 1
            layer = asset.get("layer", default_layer)
            if isinstance(layer, bool) or not isinstance(layer, int) or not (1 <= layer <= 3):
                report.fail(f"衣物资产 {asset_id or index} layer 必须为 1–3 的整数，实际 {layer!r}")
            default_covers = ["inner_top"] if slot == "outerwear" else []
            covers_slots = asset.get("covers_slots", default_covers)
            if not isinstance(covers_slots, list) or not all(
                isinstance(s, str) and s in ALLOWED_GARMENT_SLOTS for s in covers_slots
            ):
                report.fail(
                    f"衣物资产 {asset_id or index} covers_slots 必须为合法槽位列表，实际 {covers_slots!r}"
                )
            if "catalog_source" in asset:
                cs = asset["catalog_source"]
                if not isinstance(cs, str) or cs not in ALLOWED_CATALOG_SOURCES:
                    report.fail(
                        f"衣物资产 {asset_id or index} catalog_source 无效：{cs!r}"
                        f"（允许 {'/'.join(ALLOWED_CATALOG_SOURCES)}）"
                    )
        elif asset_type == "person":
            person_count += 1
            person_id = manifest.get("person_id")
            if person_id is not None and asset.get("asset_id") != person_id:
                report.fail(
                    f"人物资产 asset_id {asset.get('asset_id')!r} 与 manifest person_id {person_id!r} 不一致"
                )

        # ---- file-level checks ----
        if relative_file is None:
            record["errors"].append("relative_file 缺失")
            report.assets.append(record)
            continue
        safe, reason = _is_safe_relative_path(relative_file)
        if not safe:
            report.fail(f"资产 {asset_id or index} 路径不安全：{reason}（{relative_file!r}）")
            record["errors"].append(f"路径不安全：{reason}")
            report.assets.append(record)
            continue
        if PurePosixPath(relative_file.replace("\\", "/")).suffix.lower() != ".glb":
            report.fail(f"资产 {asset_id or index} 不是 GLB 文件：{relative_file!r}")
            record["errors"].append("不是 .glb 文件")
            report.assets.append(record)
            continue

        target = root / relative_file.replace("\\", "/")
        try:
            resolved = target.resolve()
        except OSError as exc:
            report.fail(f"资产 {asset_id or index} 路径无法解析：{exc}")
            record["errors"].append("路径无法解析")
            report.assets.append(record)
            continue
        if not _resolved_within(root, resolved):
            report.fail(f"资产 {asset_id or index} 路径解析后逃出资产包目录：{relative_file!r}")
            record["errors"].append("路径逃出资产包目录")
            report.assets.append(record)
            continue
        real_root = Path(os.path.realpath(root))
        real_target = Path(os.path.realpath(resolved))
        if not _resolved_within(real_root, real_target):
            report.fail(f"资产 {asset_id or index} 符号链接/junction 指向资产包外：{relative_file!r}")
            record["errors"].append("符号链接/junction 指向包外")
            report.assets.append(record)
            continue
        if not resolved.is_file():
            report.fail(f"资产 {asset_id or index} 文件缺失：{relative_file}")
            record["errors"].append("文件缺失")
            report.assets.append(record)
            continue
        try:
            content = resolved.read_bytes()
        except OSError as exc:
            report.fail(f"资产 {asset_id or index} 无法读取：{exc}")
            record["errors"].append("无法读取")
            report.assets.append(record)
            continue
        record["size_bytes"] = len(content)
        record["sha256"] = hashlib.sha256(content).hexdigest()
        if resolved in seen_files:
            record["warnings"].append(f"多个资产引用同一文件：{relative_file}")
        seen_files[resolved] = asset_id or str(index)

        mesh, load_error = _load_glb(resolved)
        if load_error is not None:
            report.fail(f"资产 {asset_id or index}（{relative_file}）：{load_error}")
            record["errors"].append(load_error)
            report.assets.append(record)
            continue
        geometry, geometry_errors, geometry_warnings = _check_geometry(mesh, seam_strict=seam_strict)
        glb_meta, container_errors, container_warnings = _inspect_glb_container(
            resolved, integrity_strict=integrity_strict
        )
        record["warnings"].extend(geometry_warnings)
        record["warnings"].extend(container_warnings)
        all_mesh_errors = geometry_errors + container_errors
        if all_mesh_errors:
            for message in all_mesh_errors:
                report.fail(f"资产 {asset_id or index}（{relative_file}）：{message}")
            record["errors"].extend(all_mesh_errors)
        if geometry is not None:
            record.update(geometry)
        record.update(glb_meta)
        if mesh is not None:
            if asset_type == "person" and person_mesh_obj is None:
                person_mesh_obj = mesh
            elif asset_type == "garment":
                garment_mesh_items.append((record, mesh))
        report.warnings.extend(record["warnings"])
        report.assets.append(record)

    if person_mesh_obj is not None:
        for grecord, gmesh in garment_mesh_items:
            clearance = _check_garment_body_clearance(person_mesh_obj, gmesh)
            grecord["fit_clearance"] = clearance
            if seam_strict:
                clip_r = clearance["clipping_ratio"]
                gid = grecord.get("asset_id") or "?"
                if clip_r > CLIPPING_STRICT_FAIL_RATIO:
                    msg = f"衣物 {gid} 对人体有符号穿模比例过高（{clip_r * 100:.1f}% > {CLIPPING_STRICT_FAIL_RATIO * 100:.0f}%）"
                    report.fail(msg)
                    grecord["errors"].append(msg)
                elif clip_r > CLIPPING_WARN_RATIO:
                    wmsg = f"衣物 {gid} 存在 {clip_r * 100:.1f}% 顶点深入人体超过 {CLIPPING_DEPTH_TOL_M * 1000:.0f} mm，需人工检查贴合"
                    grecord["warnings"].append(wmsg)
                    report.warnings.append(wmsg)

    if person_count != 1:
        report.fail(f"必须恰好包含 1 个人物资产，实际 {person_count} 个")
    if garment_count != expected_garments:
        report.fail(f"当前版本要求恰好 {expected_garments} 件衣物，实际 {garment_count} 件")

    return report
