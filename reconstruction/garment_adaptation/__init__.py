"""Lightweight regional garment adaptation and unified clipping pipeline (P0-09 & P0-10)."""

from .collision import (
    CollisionMetrics,
    detect_and_resolve_collisions,
    measure_signed_distance_metrics,
)
from .deformation import DeformationPlan, apply_regional_deformation, build_deformation_plan
from .pipeline import ADAPTATION_ALGO_VERSION, AdaptationReport, adapt_garment_glb
from .quality import QualityMetrics, assess_geometry_quality
from .regions import BOTTOM_REGIONS, UPPER_REGIONS, compute_region_weights
from .smoothing import compute_welded_normals, laplacian_smooth_with_anchors

__all__ = [
    "ADAPTATION_ALGO_VERSION",
    "AdaptationReport",
    "BOTTOM_REGIONS",
    "CollisionMetrics",
    "DeformationPlan",
    "QualityMetrics",
    "UPPER_REGIONS",
    "adapt_garment_glb",
    "apply_regional_deformation",
    "assess_geometry_quality",
    "build_deformation_plan",
    "compute_region_weights",
    "compute_welded_normals",
    "detect_and_resolve_collisions",
    "laplacian_smooth_with_anchors",
    "measure_signed_distance_metrics",
]
