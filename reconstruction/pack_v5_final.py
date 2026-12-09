# -*- coding: utf-8 -*-
"""统一构建与验收 fullbody-2dgs-v5-final 标准资产包（P0-3）。

原则：
  1. 以唯一 4K 水密人头定版（fullbody-2dgs-v5-head4k/person-001.glb）为参考人体；
  2. 精选视觉质量最高的 6 件衣物（含去青 2DGS 实拍连帽卫衣 outer-001 及 5 件高保真分层基底衣物），
     显式写入真实 source/slot/layer/covers_slots 与 body_measurements；
  3. 绝不覆盖现有 fullbody-2dgs-v4 资产与实验成果；
  4. 执行统一坐标系/尺寸/穿模间隙审计、export_glb_guard、validate_asset_package、
     check_package_seams、content_digest 与全量 SHA-256 生成，并同步到 shared-models/。
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
from typing import Any

import numpy as np
from PIL import Image, ImageDraw
import trimesh

RECON_DIR = Path(__file__).resolve().parent
REPO_ROOT = RECON_DIR.parent
SERVER_DIR = REPO_ROOT / "server"
SERVER_TOOLS_DIR = SERVER_DIR / "tools"
for _p in (str(RECON_DIR), str(SERVER_DIR), str(SERVER_TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from check_package_seams import check_package  # noqa: E402
from export_glb_guard import find_extensions, read_glb, strip_file  # noqa: E402
from garment_pipeline_core import (  # noqa: E402
    compute_signed_body_distance,
    ensure_outward_mesh,
    load_single_mesh_yup,
)
from importer import _content_digest  # noqa: E402
from preview_person_asset import PANEL_HEIGHT, PANEL_WIDTH, render_view  # noqa: E402
from validate_asset_package import validate_package  # noqa: E402


GARMENT_SPECS: list[dict[str, Any]] = [
    {
        "asset_type": "garment",
        "asset_id": "top-001",
        "relative_file": "top-001.glb",
        "source": "fabric-upgraded-standing-tee-v5-seamfix",
        "display_name": "炭黑高密短袖 T 恤",
        "tags": ["dark", "black", "tshirt", "casual", "daily"],
        "available": True,
        "slot": "inner_top",
        "layer": 1,
        "covers_slots": [],
    },
    {
        "asset_type": "garment",
        "asset_id": "top-002",
        "relative_file": "top-002.glb",
        "source": "standing-body-layered-shell-v5-seamfix",
        "display_name": "浅灰白印花短袖",
        "tags": ["white", "light", "tshirt", "casual", "daily"],
        "available": True,
        "slot": "inner_top",
        "layer": 1,
        "covers_slots": [],
    },
    {
        "asset_type": "garment",
        "asset_id": "bottom-001",
        "relative_file": "bottom-001.glb",
        "source": "standing-body-layered-shell-v5-seamfix",
        "display_name": "米白直筒工装裤",
        "tags": ["white", "khaki", "cargo", "casual"],
        "available": True,
        "slot": "bottom",
        "layer": 1,
        "covers_slots": [],
    },
    {
        "asset_type": "garment",
        "asset_id": "bottom-002",
        "relative_file": "bottom-002.glb",
        "source": "standing-body-layered-shell-v5-seamfix",
        "display_name": "深蓝直筒牛仔裤",
        "tags": ["dark", "blue", "jeans", "casual", "commute"],
        "available": True,
        "slot": "bottom",
        "layer": 1,
        "covers_slots": [],
    },
    {
        "asset_type": "garment",
        "asset_id": "outer-001",
        "relative_file": "outer-001.glb",
        "source": "2dgs-real-capture-hoodie-v5-seamfix",
        "display_name": "2DGS 实拍藏青连帽卫衣",
        "tags": ["dark", "navy", "blue", "hoodie", "outerwear", "commute"],
        "available": True,
        "slot": "outerwear",
        "layer": 2,
        "covers_slots": ["inner_top"],
    },
    {
        "asset_type": "garment",
        "asset_id": "outer-002",
        "relative_file": "outer-002.glb",
        "source": "fabric-upgraded-outerwear-v5-seamfix",
        "display_name": "深灰立领拉链夹克",
        "tags": ["dark", "gray", "jacket", "outerwear", "commute", "semi-formal"],
        "available": True,
        "slot": "outerwear",
        "layer": 2,
        "covers_slots": ["inner_top"],
    },
]


def _sha256_hex(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _to_color_mesh(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    if mesh.visual.kind == "texture":
        m = mesh.copy()
        m.visual = m.visual.to_color()
        return m
    return mesh


def _render_combo_4views(
    person_mesh: trimesh.Trimesh,
    garments: list[tuple[str, trimesh.Trimesh]],
    out_png: Path,
    title: str,
) -> None:
    meshes = [_to_color_mesh(person_mesh)] + [_to_color_mesh(gm) for _, gm in garments]
    combined = meshes[0] if len(meshes) == 1 else trimesh.util.concatenate(meshes)
    scale = min(350 / max(person_mesh.extents[0], person_mesh.extents[2]), 400 / person_mesh.extents[1])
    center = person_mesh.bounds.mean(axis=0)
    views = [("Front", 0.0), ("3/4", np.pi / 4), ("Side", np.pi / 2), ("Back", np.pi)]
    sheet = Image.new("RGB", (PANEL_WIDTH * 4, PANEL_HEIGHT + 36), "#eef2f7")
    draw = ImageDraw.Draw(sheet)
    for idx, (label, yaw) in enumerate(views):
        x = idx * PANEL_WIDTH
        sheet.paste(render_view(combined, yaw, scale, center), (x, 0))
        draw.text((x + PANEL_WIDTH // 2, PANEL_HEIGHT + 10), f"{title} / {label}", fill="#21344b", anchor="mt")
    out_png.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_png)


def _mesh_coord_summary(mesh: trimesh.Trimesh) -> dict[str, Any]:
    v = np.asarray(mesh.vertices, dtype=np.float64)
    return {
        "verts": int(len(v)),
        "tris": int(len(mesh.faces)),
        "y_min": round(float(v[:, 1].min()), 4),
        "y_max": round(float(v[:, 1].max()), 4),
        "height_m": round(float(v[:, 1].max() - v[:, 1].min()), 4),
        "cx": round(float(0.5 * (v[:, 0].min() + v[:, 0].max())), 4),
        "cz": round(float(0.5 * (v[:, 2].min() + v[:, 2].max())), 4),
        "bbox_min": v.min(axis=0).round(4).tolist(),
        "bbox_max": v.max(axis=0).round(4).tolist(),
    }


SEAMFIX_GARMENTS = {
    "top-001.glb",
    "top-002.glb",
    "bottom-001.glb",
    "bottom-002.glb",
    "outer-002.glb",
}


def build_v5_final_package(
    head4k_dir: Path,
    fallback_v4_dir: Path,
    out_dir: Path,
    shared_dir: Path | None = None,
    renders_dir: Path | None = None,
    seamfix_dir: Path | None = None,
    person_glb: Path | None = None,
    person_source: str | None = None,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. 复制并剥离禁用扩展（若提供协调版 person_glb 优先使用；其余从 head4k 版，5 件修色基础衣优先采用 seamfix_dir）
    files_to_copy = ["person-001.glb"] + [g["relative_file"] for g in GARMENT_SPECS]
    file_origins: dict[str, str] = {}
    has_custom_person = person_glb is not None and person_glb.is_file()
    for rel in files_to_copy:
        src = Path()
        if rel == "person-001.glb" and has_custom_person:
            src = person_glb
        elif seamfix_dir is not None and rel in SEAMFIX_GARMENTS and (seamfix_dir / rel).is_file():
            src = seamfix_dir / rel
        if not src.is_file():
            src = head4k_dir / rel
        if not src.is_file():
            src = fallback_v4_dir / rel
        if not src.is_file():
            raise FileNotFoundError(f"缺少源文件：{rel}")
        dst = out_dir / rel
        strip_file(str(src), str(dst))
        _, _, js, _ = read_glb(str(dst))
        exts = find_extensions(js)
        if exts:
            raise RuntimeError(f"{dst} 仍存在禁用扩展：{exts}")
        try:
            file_origins[rel] = str(src.relative_to(REPO_ROOT)).replace("\\", "/")
        except ValueError:
            file_origins[rel] = src.name

    # 2. 统一坐标系、姿势、尺寸与间隙审计
    person_mesh = ensure_outward_mesh(load_single_mesh_yup(out_dir / "person-001.glb"))
    person_coord = _mesh_coord_summary(person_mesh)
    fit_audit: dict[str, Any] = {
        "catalog_version": "fullbody-2dgs-v5-final",
        "reference_person": person_coord,
        "garments": {},
    }
    loaded_garments: dict[str, trimesh.Trimesh] = {}
    for spec in GARMENT_SPECS:
        gid = spec["asset_id"]
        g_path = out_dir / spec["relative_file"]
        g_mesh = load_single_mesh_yup(g_path)
        loaded_garments[gid] = g_mesh
        sdist, _, _ = compute_signed_body_distance(np.asarray(g_mesh.vertices, dtype=np.float64), person_mesh)
        clip_pct = float((sdist < 0.0).mean() * 100.0) if len(sdist) else 0.0
        fit_audit["garments"][gid] = {
            "slot": spec["slot"],
            "source": spec["source"],
            "origin_file": file_origins[spec["relative_file"]],
            "coord": _mesh_coord_summary(g_mesh),
            "min_signed_mm": round(float(sdist.min() * 1000.0), 2),
            "p05_signed_mm": round(float(np.percentile(sdist, 5) * 1000.0), 2),
            "median_signed_mm": round(float(np.median(sdist) * 1000.0), 2),
            "clipping_rate_pct": round(clip_pct, 3),
        }

    # 3. 写入规范 manifest.json
    head4k_manifest = json.loads((head4k_dir / "manifest.json").read_text(encoding="utf-8-sig"))
    manifest = {
        "schema_version": 1,
        "person_id": "person-001",
        "catalog_version": "fullbody-2dgs-v5-final",
        "pose_id": "standing-001",
        "body_measurements": head4k_manifest.get("body_measurements", {}),
        "assets": [
            {
                "asset_type": "person",
                "asset_id": "person-001",
                "relative_file": "person-001.glb",
                "source": person_source
                or ("2dgs-4k-closeup-head-graft-v5-harmonized" if has_custom_person else "2dgs-4k-closeup-head-graft-v5"),
                "slot": "body",
                "layer": 0,
                "covers_slots": [],
            },
            *GARMENT_SPECS,
        ],
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 4. 运行官方 validate_package 与 check_package_seams，计算 content_digest 与逐件 SHA-256
    val_report = validate_package(out_dir, expected_garments=len(GARMENT_SPECS), seam_strict=False)
    if not val_report.ok:
        raise RuntimeError(f"validate_package 未通过：{val_report.errors}")
    digest = _content_digest(val_report)
    seam_rep = check_package(out_dir, color_limit=12.0)

    sha_map: dict[str, dict[str, Any]] = {}
    for rel in [*files_to_copy, "manifest.json"]:
        p = out_dir / rel
        sha_map[rel] = {"sha256": _sha256_hex(p), "size_bytes": p.stat().st_size}

    metadata = {
        "schema_version": 1,
        "catalog_version": "fullbody-2dgs-v5-final",
        "person_id": "person-001",
        "content_digest": digest,
        "validation_ok": val_report.ok,
        "validation_warnings": val_report.warnings,
        "file_origins": file_origins,
        "files": sha_map,
        "seam_audit": seam_rep,
        "fit_audit": fit_audit,
    }
    if renders_dir is not None:
        _render_combo_4views(person_mesh, [], renders_dir / "v5_final_person_4views.png", "person-001 (v5-final)")
        _render_combo_4views(
            person_mesh,
            [("top-002", loaded_garments["top-002"]), ("bottom-001", loaded_garments["bottom-001"])],
            renders_dir / "v5_final_light_4views.png",
            "top-002 + bottom-001",
        )
        _render_combo_4views(
            person_mesh,
            [("top-002", loaded_garments["top-002"]), ("bottom-002", loaded_garments["bottom-002"]), ("outer-001", loaded_garments["outer-001"])],
            renders_dir / "v5_final_hoodie_4views.png",
            "top-002 + bottom-002 + outer-001",
        )
        _render_combo_4views(
            person_mesh,
            [("top-001", loaded_garments["top-001"]), ("bottom-002", loaded_garments["bottom-002"]), ("outer-002", loaded_garments["outer-002"])],
            renders_dir / "v5_final_jacket_4views.png",
            "top-001 + bottom-002 + outer-002",
        )

    # 5. 同步到 shared-models/fullbody-2dgs-v5-final 并更新 SHA256SUMS.txt（保留 v4 不动）
    if shared_dir is not None:
        shared_dir.mkdir(parents=True, exist_ok=True)
        for rel in [*files_to_copy, "manifest.json"]:
            shutil.copy2(out_dir / rel, shared_dir / rel)
        sums_path = shared_dir.parent / "SHA256SUMS.txt"
        existing_lines: list[str] = []
        if sums_path.is_file():
            for line in sums_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                if "  fullbody-2dgs-v5-final/" in line:
                    continue
                existing_lines.append(line)
        for rel in sorted(sha_map.keys()):
            existing_lines.append(f"{sha_map[rel]['sha256']}  fullbody-2dgs-v5-final/{rel}")
        sums_path.write_text("\n".join(existing_lines) + "\n", encoding="utf-8")

    return metadata


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="统一构建 fullbody-2dgs-v5-final 标准资产包")
    ap.add_argument("--head4k-dir", type=Path, default=REPO_ROOT / "outputs" / "fullbody-2dgs-v5-head4k")
    ap.add_argument("--seamfix-dir", type=Path, default=None, help="可选：含 v5-seam-color-fixed 5 件修色基础衣物的目录")
    ap.add_argument("--fallback-v4-dir", type=Path, default=REPO_ROOT / "shared-models" / "fullbody-2dgs-v4")
    ap.add_argument("--out-dir", type=Path, default=REPO_ROOT / "outputs" / "fullbody-2dgs-v5-final")
    ap.add_argument("--shared-dir", type=Path, default=REPO_ROOT / "shared-models" / "fullbody-2dgs-v5-final")
    ap.add_argument("--renders-dir", type=Path, default=REPO_ROOT / "outputs" / "fullbody-2dgs-v5-final" / "renders")
    ap.add_argument("--person-glb", type=Path, default=None, help="可选：覆盖 person-001.glb（如 V5 协调版人模）")
    ap.add_argument("--person-source", type=str, default=None, help="可选：自定义 person-001 在 manifest.json 中的 source")
    args = ap.parse_args(argv)

    meta = build_v5_final_package(
        head4k_dir=args.head4k_dir,
        fallback_v4_dir=args.fallback_v4_dir,
        out_dir=args.out_dir,
        shared_dir=args.shared_dir,
        renders_dir=args.renders_dir,
        seamfix_dir=args.seamfix_dir,
        person_glb=args.person_glb,
        person_source=args.person_source,
    )
    meta_out = args.out_dir / "release-metadata.json"
    meta_out.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"content_digest": meta["content_digest"], "files": meta["files"], "warnings": meta["validation_warnings"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
