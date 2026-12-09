# -*- coding: utf-8 -*-
"""Generalized Head-Body Harmonization & Seamless Fusion Pipeline.

Public facade & CLI exposing all modular stages without any person-specific hardcoding.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys
from typing import Any

import numpy as np
from PIL import Image
import trimesh
from trimesh.visual.material import PBRMaterial

RECON_DIR = Path(__file__).resolve().parent
REPO_ROOT = RECON_DIR.parent
SERVER_TOOLS_DIR = REPO_ROOT / "server" / "tools"
for _p in (str(RECON_DIR), str(SERVER_TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from export_glb_guard import find_extensions, read_glb, strip_file  # noqa: E402
from harmonization import (  # noqa: E402
    AvatarSubmesh,
    HarmonizationConfig,
    HeadBodyAssets,
    InterfaceInfo,
    RegionMask,
    SemanticRegions,
    analyze_head_body_assets,
    blend_neck_textures,
    build_head_skin_uv_mask,
    detect_head_body_interface,
    detect_semantic_regions,
    estimate_skin_color_difference,
    evaluate_hair_quality,
    evaluate_mesh_integrity,
    evaluate_seam_visibility,
    evaluate_skin_consistency,
    harmonize_material_properties,
    harmonize_skin_color,
    recalculate_local_normals,
    refine_hair_region,
    render_visual_regression_sheet,
    repair_head_body_geometry,
    repair_head_body_seam,
)
from import_fullbody_glb import recompress_glb_albedo_to_jpeg  # noqa: E402


def _clone_assets(assets: HeadBodyAssets) -> HeadBodyAssets:
    def _clone_sub(sub: AvatarSubmesh) -> AvatarSubmesh:
        return AvatarSubmesh(
            name=sub.name,
            role=sub.role,
            vertices=sub.vertices.copy(),
            faces=sub.faces.copy(),
            vertex_normals=sub.vertex_normals.copy(),
            uv=sub.uv.copy(),
            albedo_rgb=sub.albedo_rgb.copy(),
            normal_rgb=sub.normal_rgb.copy() if sub.normal_rgb is not None else None,
            material_params=copy.deepcopy(sub.material_params),
            source_mesh=sub.source_mesh,
        )

    return HeadBodyAssets(
        head=_clone_sub(assets.head),
        body=_clone_sub(assets.body),
        extra_submeshes=[_clone_sub(s) for s in assets.extra_submeshes],
        input_layout=assets.input_layout,
        analysis_report=copy.deepcopy(assets.analysis_report),
    )


def _submesh_to_trimesh(sub: AvatarSubmesh) -> trimesh.Trimesh:
    albedo_img = Image.fromarray(np.clip(np.rint(sub.albedo_rgb), 0, 255).astype(np.uint8), mode="RGB")
    normal_img = (
        Image.fromarray(np.clip(np.rint(sub.normal_rgb), 0, 255).astype(np.uint8), mode="RGB")
        if sub.normal_rgb is not None
        else None
    )
    mat = PBRMaterial(
        name=sub.material_params.get("name", f"{sub.role}_mat"),
        baseColorTexture=albedo_img,
        normalTexture=normal_img,
        baseColorFactor=sub.material_params.get("baseColorFactor", [1.0, 1.0, 1.0, 1.0]),
        metallicFactor=float(sub.material_params.get("metallicFactor", 0.0)),
        roughnessFactor=float(sub.material_params.get("roughnessFactor", 0.80)),
        doubleSided=bool(sub.material_params.get("doubleSided", True)),
    )
    return trimesh.Trimesh(
        vertices=sub.vertices.astype(np.float32),
        faces=sub.faces.astype(np.int32),
        vertex_normals=sub.vertex_normals.astype(np.float32),
        visual=trimesh.visual.TextureVisuals(uv=sub.uv.astype(np.float32), material=mat),
        process=False,
    )


def export_harmonized_avatar(
    assets: HeadBodyAssets,
    output_glb: Path | str,
    config: HarmonizationConfig | None = None,
) -> Path:
    """Export harmonized multi-submesh avatar GLB with forbidden-extension stripping and JPEG albedo compression."""
    cfg = config or HarmonizationConfig()
    out_path = Path(output_glb)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    scene = trimesh.Scene()
    for sub in (assets.body, assets.head, *assets.extra_submeshes):
        node_name = sub.name or f"{sub.role}_mesh"
        scene.add_geometry(_submesh_to_trimesh(sub), node_name=node_name, geom_name=node_name)

    raw_path = out_path.parent / f"_raw_{out_path.name}"
    scene.export(str(raw_path))
    strip_file(str(raw_path), str(out_path))
    raw_path.unlink(missing_ok=True)

    _, _, js, _ = read_glb(str(out_path))
    forbidden = find_extensions(js)
    if forbidden:
        raise RuntimeError(f"{out_path.name} 仍含禁用 glTF 扩展：{forbidden}")

    if cfg.jpeg_quality > 0:
        recompress_glb_albedo_to_jpeg(out_path, quality=cfg.jpeg_quality)
    return out_path


def run_harmonization_pipeline(
    head_or_avatar_glb: Path | str,
    output_glb: Path | str,
    *,
    body_glb: Path | str | None = None,
    config: HarmonizationConfig | None = None,
    seam_metadata: dict[str, Any] | None = None,
    source_views: list[Any] | None = None,
    renders_dir: Path | str | None = None,
    report_json: Path | str | None = None,
    tag: str = "avatar",
) -> dict[str, Any]:
    """Execute full generalized head-body harmonization pipeline & quantitative QA."""
    cfg = config or HarmonizationConfig()
    before_assets = analyze_head_body_assets(head_or_avatar_glb, body_glb=body_glb, config=cfg)
    after_assets = _clone_assets(before_assets)

    # Phase 1: Automatic semantic region detection
    regions = detect_semantic_regions(after_assets, cfg)
    interface = detect_head_body_interface(after_assets, regions, cfg, seam_metadata=seam_metadata)

    # Phase 2: Adaptive skin color harmonization (exclude neck bridge patch from arm-scale shift;
    # neck seam blending handles the neck bridge gradient directly in Phase 3)
    head_skin_uv = build_head_skin_uv_mask(after_assets, regions)
    body_skin_uv_raw = (
        regions.body_skin_reference_mask.uv_mask
        if regions.body_skin_reference_mask.uv_mask is not None
        else np.zeros(after_assets.body.albedo_rgb.shape[:2], dtype=np.float64)
    )
    body_neck_uv = (
        regions.neck_mask.uv_mask_body
        if regions.neck_mask.uv_mask_body is not None
        else np.zeros_like(body_skin_uv_raw)
    )
    body_skin_uv = np.clip(body_skin_uv_raw * (1.0 - np.clip(body_neck_uv * 1.2, 0.0, 1.0)), 0.0, 1.0)
    if float(np.sum(body_skin_uv > 0.35)) < cfg.min_body_skin_samples:
        body_skin_uv = body_skin_uv_raw
    h_harm_rgb, b_harm_rgb, skin_proc_rep = harmonize_skin_color(
        after_assets.head.albedo_rgb,
        after_assets.body.albedo_rgb,
        head_skin_uv,
        body_skin_uv,
        head_confidence=regions.face_mask.confidence,
        body_confidence=regions.body_skin_reference_mask.confidence,
        config=cfg,
    )
    after_assets.head.albedo_rgb = h_harm_rgb
    after_assets.body.albedo_rgb = b_harm_rgb

    # Phase 3: Generalized neck seam repair (geometry + welded cross-seam normals + dual-UV texture blending)
    geom_rep = repair_head_body_geometry(after_assets, interface, regions, cfg)
    norm_rep = recalculate_local_normals(after_assets, interface, cfg)
    tex_seam_rep = blend_neck_textures(after_assets, interface, regions, cfg)

    # Phase 4: Hair detail & micro-normal refinement (strictly isolated from face/forehead/ears)
    hair_uv = (
        regions.hair_mask.uv_mask
        if regions.hair_mask.uv_mask is not None
        else np.zeros(after_assets.head.albedo_rgb.shape[:2], dtype=np.float64)
    )
    h_hair_rgb, h_hair_norm, hair_proc_rep = refine_hair_region(
        after_assets.head,
        after_assets.head.albedo_rgb,
        hair_uv,
        head_normal_tex=after_assets.head.normal_rgb,
        source_views=source_views,
        config=cfg,
    )
    after_assets.head.albedo_rgb = h_hair_rgb
    if h_hair_norm is not None:
        after_assets.head.normal_rgb = h_hair_norm

    # Phase 5: Unified PBR material harmonization & GLB export
    h_mat, b_mat, mat_rep = harmonize_material_properties(
        after_assets.head.material_params,
        after_assets.body.material_params,
        regions=regions,
        config=cfg,
        head_normal=after_assets.head.normal_rgb,
        body_normal=after_assets.body.normal_rgb,
    )
    after_assets.head.material_params = h_mat
    after_assets.body.material_params = b_mat

    out_glb = export_harmonized_avatar(after_assets, output_glb, cfg)
    out_sha = hashlib.sha256(out_glb.read_bytes()).hexdigest()

    # Automated Quantitative QA
    qa_skin = evaluate_skin_consistency(before_assets, after_assets, regions)
    qa_seam = evaluate_seam_visibility(before_assets, after_assets, interface, regions)
    qa_hair = evaluate_hair_quality(before_assets, after_assets, regions)
    qa_mesh = evaluate_mesh_integrity(out_glb, cfg.seam_weld_precision_m)

    render_paths: dict[str, str] = {}
    if renders_dir is not None:
        render_paths = render_visual_regression_sheet(
            before_assets, after_assets, interface, regions, Path(renders_dir), tag=tag
        )

    report: dict[str, Any] = {
        "input_path": str(head_or_avatar_glb),
        "body_path": str(body_glb) if body_glb is not None else None,
        "output_glb": str(out_glb),
        "output_sha256": out_sha,
        "config": cfg.to_dict(),
        "asset_analysis": before_assets.analysis_report,
        "semantic_regions": regions.to_report(),
        "processing": {
            "skin_color": skin_proc_rep,
            "seam_geometry": geom_rep,
            "seam_normals": norm_rep,
            "seam_texture": tex_seam_rep,
            "hair_refinement": hair_proc_rep,
            "material": mat_rep,
        },
        "qa": {
            "skin_consistency": qa_skin,
            "seam_visibility": qa_seam,
            "hair_quality": qa_hair,
            "mesh_integrity": qa_mesh,
        },
        "renders": render_paths,
    }

    if report_json is not None:
        rp = Path(report_json)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Generalized Head-Body Harmonization & Seamless Fusion Pipeline")
    ap.add_argument("input_glb", type=Path, help="Input avatar GLB (multi-part) or standalone head GLB")
    ap.add_argument("output_glb", type=Path, help="Output harmonized GLB path")
    ap.add_argument("--body-glb", type=Path, default=None, help="Optional separate standing body GLB")
    ap.add_argument("--config-json", type=Path, default=None, help="Optional HarmonizationConfig JSON override")
    ap.add_argument("--renders-dir", type=Path, default=None, help="Output directory for 7-view before/after renders")
    ap.add_argument("--report-json", type=Path, default=None, help="Output path for quantitative QA JSON report")
    ap.add_argument("--tag", type=str, default="avatar", help="Prefix tag for rendered comparison sheets")
    ap.add_argument("--color-direction", type=str, default=None, choices=["balanced", "body_to_head", "head_to_body"])
    ap.add_argument("--color-strength", type=float, default=None)
    args = ap.parse_args(argv)

    cfg = HarmonizationConfig.from_json(args.config_json) if args.config_json else HarmonizationConfig()
    if args.color_direction is not None:
        cfg.color_direction = args.color_direction
    if args.color_strength is not None:
        cfg.color_match_strength = float(args.color_strength)

    rep = run_harmonization_pipeline(
        args.input_glb,
        args.output_glb,
        body_glb=args.body_glb,
        config=cfg,
        renders_dir=args.renders_dir,
        report_json=args.report_json,
        tag=args.tag,
    )
    print(
        json.dumps(
            {
                "output_glb": rep["output_glb"],
                "output_sha256": rep["output_sha256"],
                "skin_de2000_before": rep["qa"]["skin_consistency"]["before"]["median_de2000"],
                "skin_de2000_after": rep["qa"]["skin_consistency"]["after"]["median_de2000"],
                "seam_score_before": rep["qa"]["seam_visibility"]["before"]["seam_visibility_score"],
                "seam_score_after": rep["qa"]["seam_visibility"]["after"]["seam_visibility_score"],
                "hair_albedo_lap_before": rep["qa"]["hair_quality"].get("before_albedo", {}).get("lap_mean"),
                "hair_albedo_lap_after": rep["qa"]["hair_quality"].get("after_albedo", {}).get("lap_mean"),
                "mesh_nonmanifold": rep["qa"]["mesh_integrity"]["nonmanifold_edges"],
                "mesh_errors": rep["qa"]["mesh_integrity"]["errors"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
