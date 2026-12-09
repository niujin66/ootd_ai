# -*- coding: utf-8 -*-
"""Generalized, avatar-agnostic head-body harmonization and seamless fusion subsystem."""
from harmonization.color_science import (
    ciede2000,
    decompose_color_discrepancy,
    frequency_separated_lab_transfer,
    lab_to_srgb,
    robust_lab_statistics,
    srgb_to_lab,
)
from harmonization.config import (
    AvatarSubmesh,
    HarmonizationConfig,
    HeadBodyAssets,
    InterfaceInfo,
    RegionMask,
    SemanticRegions,
)
from harmonization.qa import (
    evaluate_hair_quality,
    evaluate_mesh_integrity,
    evaluate_seam_visibility,
    evaluate_skin_consistency,
    render_visual_regression_sheet,
)
from harmonization.seam_repair import (
    blend_neck_textures,
    detect_head_body_interface,
    recalculate_local_normals,
    repair_head_body_geometry,
    repair_head_body_seam,
)
from harmonization.semantics import analyze_head_body_assets, detect_semantic_regions
from harmonization.skin_hair_material import (
    build_head_skin_uv_mask,
    estimate_skin_color_difference,
    harmonize_material_properties,
    harmonize_skin_color,
    refine_hair_region,
)

__all__ = [
    "AvatarSubmesh",
    "HarmonizationConfig",
    "HeadBodyAssets",
    "InterfaceInfo",
    "RegionMask",
    "SemanticRegions",
    "analyze_head_body_assets",
    "blend_neck_textures",
    "build_head_skin_uv_mask",
    "ciede2000",
    "decompose_color_discrepancy",
    "detect_head_body_interface",
    "detect_semantic_regions",
    "estimate_skin_color_difference",
    "evaluate_hair_quality",
    "evaluate_mesh_integrity",
    "evaluate_seam_visibility",
    "evaluate_skin_consistency",
    "frequency_separated_lab_transfer",
    "harmonize_material_properties",
    "harmonize_skin_color",
    "lab_to_srgb",
    "recalculate_local_normals",
    "refine_hair_region",
    "render_visual_regression_sheet",
    "repair_head_body_geometry",
    "repair_head_body_seam",
    "robust_lab_statistics",
    "srgb_to_lab",
]
