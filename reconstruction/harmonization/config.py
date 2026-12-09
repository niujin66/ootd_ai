# -*- coding: utf-8 -*-
"""Configuration and core data structures for generalized head-body harmonization."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Any

import numpy as np
import trimesh


@dataclass
class HarmonizationConfig:
    """Configurable, avatar-agnostic parameters for head-body harmonization."""

    # Skin color matching
    color_match_strength: float = 0.72
    color_direction: str = "balanced"  # "balanced" | "body_to_head" | "head_to_body"
    head_anchor_weight: float = 0.65
    max_delta_l: float = 12.0
    max_delta_ab: float = 8.5
    max_chroma_scale: float = 1.22
    min_chroma_scale: float = 0.80
    skin_mask_confidence_threshold: float = 0.45
    min_body_skin_samples: int = 80
    skin_lowfreq_sigma_ratio: float = 0.018  # fraction of min(H, W) for frequency separation

    # Neck seam geometry, normal, and texture repair (relative to detected head_height)
    seam_band_height_ratio: float = 0.14
    seam_normal_blend_ratio: float = 0.14
    seam_texture_blend_ratio: float = 0.12
    seam_geom_smooth_iters: int = 2
    seam_geom_blend_weight: float = 0.35
    seam_max_geom_shift_m: float = 0.0022
    seam_weld_precision_m: float = 1e-5

    # Hair detail & micro-normal refinement
    hair_detail_strength: float = 0.40
    hair_normal_strength: float = 0.34
    hair_specular_clamp: float = 212.0
    hair_face_exclusion_px: int = 10

    # Material & export harmonization
    target_skin_roughness: float = 0.80
    target_metallic: float = 0.0
    jpeg_quality: int = 92
    max_normal_size: int = 2048
    seed: int = 42

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "HarmonizationConfig":
        if not data:
            return cls()
        valid = {k for k in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        filtered = {k: v for k, v in data.items() if k in valid}
        return cls(**filtered)

    @classmethod
    def from_json(cls, path: Path) -> "HarmonizationConfig":
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(payload, dict):
            raise ValueError(f"配置文件必须为 JSON 对象：{path}")
        return cls.from_dict(payload)


@dataclass
class AvatarSubmesh:
    """Normalized representation of a head or body submesh with decoded textures & material."""

    name: str
    role: str  # "head" | "body" | "extra"
    vertices: np.ndarray  # (N, 3) float64
    faces: np.ndarray  # (M, 3) int64
    vertex_normals: np.ndarray  # (N, 3) float64
    uv: np.ndarray  # (N, 2) float64
    albedo_rgb: np.ndarray  # (H, W, 3) float64 in [0, 255]
    normal_rgb: np.ndarray | None  # (Hn, Wn, 3) float64 in [0, 255] or None
    material_params: dict[str, Any]
    source_mesh: trimesh.Trimesh


@dataclass
class HeadBodyAssets:
    """Analyzed head-body pair plus structural and material audit metadata."""

    head: AvatarSubmesh
    body: AvatarSubmesh
    extra_submeshes: list[AvatarSubmesh] = field(default_factory=list)
    input_layout: str = "single_glb_split"
    analysis_report: dict[str, Any] = field(default_factory=dict)


@dataclass
class RegionMask:
    """Semantic mask over mesh vertices and UV texture space with reliability metrics."""

    name: str
    texture_owner: str  # "head" | "body" | "both"
    vertex_mask: np.ndarray  # bool (N,) on owner mesh (or concatenated if both)
    vertex_weights: np.ndarray  # float64 (N,) in [0, 1]
    uv_mask: np.ndarray | None  # float64 (H_tex, W_tex) in [0, 1]
    uv_mask_body: np.ndarray | None = None  # populated when texture_owner == "both"
    confidence: float = 0.0
    sample_count: int = 0
    coverage_ratio: float = 0.0
    fallback_used: bool = False
    notes: str = ""

    def to_summary(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "texture_owner": self.texture_owner,
            "confidence": round(float(self.confidence), 4),
            "sample_count": int(self.sample_count),
            "coverage_ratio": round(float(self.coverage_ratio), 4),
            "fallback_used": bool(self.fallback_used),
            "notes": self.notes,
        }


@dataclass
class SemanticRegions:
    """All eight semantic regions + scale-invariant anatomical landmarks."""

    head_mask: RegionMask
    face_mask: RegionMask
    hair_mask: RegionMask
    ear_mask: RegionMask
    neck_mask: RegionMask
    seam_band_mask: RegionMask
    body_skin_reference_mask: RegionMask
    clothing_mask: RegionMask
    landmarks: dict[str, Any] = field(default_factory=dict)

    def to_report(self) -> dict[str, Any]:
        return {
            "landmarks": self.landmarks,
            "regions": {
                r.name: r.to_summary()
                for r in (
                    self.head_mask,
                    self.face_mask,
                    self.hair_mask,
                    self.ear_mask,
                    self.neck_mask,
                    self.seam_band_mask,
                    self.body_skin_reference_mask,
                    self.clothing_mask,
                )
            },
        }


@dataclass
class InterfaceInfo:
    """Automatically detected head-body geometric & topological interface."""

    y_seam: float
    center_xz: tuple[float, float]
    radius_m: float
    median_edge_m: float
    transition_band_m: float
    normal_band_m: float
    texture_band_m: float
    topology_type: str  # "connected_unwelded" | "separate_overlapping" | "mismatched_gap"
    head_seam_mask: np.ndarray
    body_seam_mask: np.ndarray
    seam_gap_mm_median: float
    seam_gap_mm_p95: float
    interface_vertex_count: int
    meta: dict[str, Any] = field(default_factory=dict)
