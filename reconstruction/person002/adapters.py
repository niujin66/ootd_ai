# -*- coding: utf-8 -*-
"""Modular body and face model adapters so non-commercial research models can be swapped cleanly."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import math
import os
from pathlib import Path
from typing import Any

import numpy as np

_ENV_SMPLX_NPZ = os.environ.get("OOTD_SMPLX_NPZ", "").strip()
DEFAULT_SMPLX_NPZ = (
    Path(_ENV_SMPLX_NPZ) if _ENV_SMPLX_NPZ else Path("__UNCONFIGURED_OOTD_SMPLX_NPZ__")
)


def has_smplx_weights(npz_path: Path | str | None = None) -> bool:
    """Return True when SMPL-X weight file path is explicitly configured and exists."""
    if npz_path is None:
        env_val = os.environ.get("OOTD_SMPLX_NPZ", "").strip()
        if not env_val:
            return False
        target = Path(env_val)
    else:
        target = Path(npz_path)
    return bool(str(target) and str(target) != "__UNCONFIGURED_OOTD_SMPLX_NPZ__" and target.is_file())


def verify_kintree_table(raw_kintree: Any, expected_joints: int = 55) -> np.ndarray:
    """Validate and normalize SMPL-X kintree_table row-0 parent indices.

    Real SMPLX_NEUTRAL_2020.npz stores root parent as uint32 4294967295 (0xFFFFFFFF),
    which becomes +4294967295 if naively cast to int64. Normalize root sentinel to -1
    and enforce strict parent-before-child DAG ordering plus SMPL-X core hierarchy.
    """
    arr = np.asarray(raw_kintree)
    if arr.ndim != 2 or arr.shape[0] < 1 or arr.shape[1] < expected_joints:
        raise ValueError(f"kintree_table 维度非法：{arr.shape}，期望 (2, >={expected_joints})")
    if not np.issubdtype(arr.dtype, np.integer):
        raise ValueError(f"kintree_table 必须为整数类型，实际：{arr.dtype}")

    row0 = arr[0, :expected_joints]
    parents = row0.astype(np.int64, copy=True)
    if parents[0] == 0xFFFFFFFF:
        parents[0] = -1
    if int(parents[0]) != -1:
        raise ValueError(f"kintree_table 根节点父索引必须为 -1 或 0xFFFFFFFF，实际：{int(row0[0])}")

    for j in range(1, expected_joints):
        p = int(parents[j])
        if p < 0 or p >= j:
            raise ValueError(
                f"kintree_table 关节 {j} 的父索引 {p} 非法（必须满足 0 <= parent < {j} 以保证前向运动学拓扑序）"
            )

    if expected_joints >= 22:
        expected_core = {
            1: 0,   # L_HIP -> PELVIS
            2: 0,   # R_HIP -> PELVIS
            3: 0,   # SPINE1 -> PELVIS
            12: 9,  # NECK -> SPINE3
            15: 12, # HEAD -> NECK
            18: 16, # L_SHOULDER -> L_COLLAR
            19: 17, # R_SHOULDER -> R_COLLAR
        }
        for child_idx, exp_parent in expected_core.items():
            if int(parents[child_idx]) != exp_parent:
                raise ValueError(
                    f"kintree_table 核心骨骼映射异常：joint[{child_idx}] parent={int(parents[child_idx])} != 期望 {exp_parent}"
                )
    return parents

# Canonical SMPL-X joint indices
J_PELVIS = 0
J_L_HIP, J_R_HIP = 1, 2
J_SPINE1, J_SPINE2, J_SPINE3 = 3, 6, 9
J_L_KNEE, J_R_KNEE = 4, 5
J_L_ANKLE, J_R_ANKLE = 7, 8
J_NECK, J_HEAD = 12, 15
J_L_COLLAR, J_R_COLLAR = 13, 14
J_L_SHOULDER, J_R_SHOULDER = 16, 17
J_L_ELBOW, J_R_ELBOW = 18, 19
J_L_WRIST, J_R_WRIST = 20, 21
J_L_EYE, J_R_EYE = 23, 24


def rodrigues(rotvec: np.ndarray) -> np.ndarray:
    """Convert 3D axis-angle vector into a 3x3 rotation matrix."""
    theta = float(np.linalg.norm(rotvec))
    if theta < 1e-10:
        return np.eye(3, dtype=np.float64)
    k = rotvec / theta
    K = np.array(
        [
            [0.0, -k[2], k[1]],
            [k[2], 0.0, -k[0]],
            [-k[1], k[0], 0.0],
        ],
        dtype=np.float64,
    )
    return np.eye(3, dtype=np.float64) + math.sin(theta) * K + (1.0 - math.cos(theta)) * (K @ K)


@dataclass
class BodyMeshResult:
    """Output of a parametric body adapter in canonical project coordinates."""

    vertices: np.ndarray
    faces: np.ndarray
    joints: np.ndarray
    weights: np.ndarray
    adapter_name: str
    license_notice: str
    params: dict[str, Any] = field(default_factory=dict)


class BodyModelAdapter(ABC):
    """Abstract interface for parametric full-body models (SMPL-X or commercial alternatives)."""

    @property
    @abstractmethod
    def num_betas(self) -> int:
        """Number of identity shape coefficients supported by this adapter."""

    @abstractmethod
    def default_apose_rotvecs(self) -> np.ndarray:
        """Return canonical relaxed standing A-pose joint rotations."""

    @abstractmethod
    def generate_mesh(
        self,
        betas: np.ndarray,
        rotvecs: np.ndarray | None = None,
        global_scale: float = 1.0,
        align_foot_origin: bool = True,
    ) -> BodyMeshResult:
        """Synthesize a posed body mesh in metric, Y-up, +Z front coordinates."""


class FaceModelAdapter(ABC):
    """Abstract interface for parametric face models (FLAME 2023 Open or compliant alternatives)."""

    @property
    @abstractmethod
    def num_identity_params(self) -> int:
        """Number of identity shape coefficients."""

    @abstractmethod
    def generate_neutral_head(self, identity_params: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Return (vertices, faces) for a neutral facial expression."""


class SmplxBodyAdapter(BodyModelAdapter):
    """Pure-NumPy SMPL-X forward LBS adapter.

    License notice: SMPLX_NEUTRAL_2020.npz is governed by the Max Planck Institute
    non-commercial scientific research license. Replace this adapter before commercial release.
    """

    LICENSE_NOTICE = (
        "SMPL-X (SMPLX_NEUTRAL_2020.npz): non-commercial scientific research license only; "
        "do not redistribute weights or deploy commercially without commercial license."
    )

    def __init__(self, npz_path: Path | str | None = None, num_betas: int = 16) -> None:
        if npz_path is None and not os.environ.get("OOTD_SMPLX_NPZ", "").strip():
            raise FileNotFoundError(
                "未配置 SMPL-X 模型路径：请设置环境变量 OOTD_SMPLX_NPZ 或显式传入 --smplx-npz"
            )
        self.npz_path = Path(npz_path) if npz_path is not None else Path(os.environ["OOTD_SMPLX_NPZ"].strip())
        if not self.npz_path.is_file():
            raise FileNotFoundError(f"未找到 SMPL-X 模型文件：{self.npz_path}")
        if num_betas <= 0:
            raise ValueError("num_betas must be positive")

        npz = np.load(str(self.npz_path), allow_pickle=True)
        max_betas = int(npz["shapedirs"].shape[2])
        self._num_betas = min(int(num_betas), max_betas)
        self.v_template = npz["v_template"].astype(np.float64)
        self.faces = npz["f"].astype(np.int64)
        self.shapedirs = npz["shapedirs"][:, :, : self._num_betas].astype(np.float64)
        self.posedirs = npz["posedirs"].astype(np.float64)
        self.J_regressor = npz["J_regressor"].astype(np.float64)
        self.parents = verify_kintree_table(npz["kintree_table"], expected_joints=55)
        self.weights = npz["weights"].astype(np.float64)
        self.kintree_verified = True

    @property
    def num_betas(self) -> int:
        return self._num_betas

    def default_apose_rotvecs(self) -> np.ndarray:
        """Relaxed standing A-pose (arms 30 deg down, slight hip/ankle alignment)."""
        rv = np.zeros((55, 3), dtype=np.float64)
        rv[J_L_COLLAR] = [0.0, 0.0, -math.radians(4.0)]
        rv[J_R_COLLAR] = [0.0, 0.0, +math.radians(4.0)]
        rv[J_L_SHOULDER] = [0.0, 0.0, -math.radians(30.0)]
        rv[J_R_SHOULDER] = [0.0, 0.0, +math.radians(30.0)]
        rv[J_L_ELBOW] = [0.0, -math.radians(8.0), 0.0]
        rv[J_R_ELBOW] = [0.0, +math.radians(8.0), 0.0]
        rv[J_L_HIP] = [0.0, 0.0, +math.radians(2.2)]
        rv[J_R_HIP] = [0.0, 0.0, -math.radians(2.2)]
        rv[J_L_ANKLE] = [0.0, 0.0, -math.radians(2.2)]
        rv[J_R_ANKLE] = [0.0, 0.0, +math.radians(2.2)]
        return rv

    def generate_mesh(
        self,
        betas: np.ndarray,
        rotvecs: np.ndarray | None = None,
        global_scale: float = 1.0,
        align_foot_origin: bool = True,
    ) -> BodyMeshResult:
        b = np.zeros(self._num_betas, dtype=np.float64)
        betas_arr = np.asarray(betas, dtype=np.float64).reshape(-1)
        n_copy = min(len(betas_arr), self._num_betas)
        b[:n_copy] = betas_arr[:n_copy]

        rv = self.default_apose_rotvecs() if rotvecs is None else np.asarray(rotvecs, dtype=np.float64)
        if rv.shape != (55, 3):
            raise ValueError(f"rotvecs shape must be (55, 3), got {rv.shape}")

        v_shaped = self.v_template + self.shapedirs @ b
        joints_rest = self.J_regressor @ v_shaped

        R_local = np.stack([rodrigues(r) for r in rv], axis=0)
        pose_feat = (R_local[1:] - np.eye(3, dtype=np.float64)).reshape(-1)
        v_posed = v_shaped + self.posedirs @ pose_feat

        G = np.zeros((55, 4, 4), dtype=np.float64)
        G[0, :3, :3] = R_local[0]
        G[0, :3, 3] = joints_rest[0]
        G[0, 3, 3] = 1.0
        for i in range(1, 55):
            p = int(self.parents[i])
            T_rel = np.eye(4, dtype=np.float64)
            T_rel[:3, :3] = R_local[i]
            T_rel[:3, 3] = joints_rest[i] - joints_rest[p]
            G[i] = G[p] @ T_rel

        joints_posed = G[:, :3, 3].copy()
        G_rel = G.copy()
        for i in range(55):
            G_rel[i, :3, 3] -= G[i, :3, :3] @ joints_rest[i]

        T_v = np.einsum("vj,jkl->vkl", self.weights, G_rel)
        v_homo = np.concatenate([v_posed, np.ones((len(v_posed), 1), dtype=np.float64)], axis=1)
        verts_out = np.einsum("vkl,vl->vk", T_v, v_homo)[:, :3]

        scale = float(global_scale)
        if scale != 1.0:
            verts_out = verts_out * scale
            joints_posed = joints_posed * scale

        if align_foot_origin:
            y_min = float(verts_out[:, 1].min())
            foot = verts_out[verts_out[:, 1] <= y_min + 0.03]
            cx = float(foot[:, 0].mean()) if len(foot) else float(verts_out[:, 0].mean())
            cz = float(foot[:, 2].mean()) if len(foot) else float(verts_out[:, 2].mean())
            shift = np.array([-cx, -y_min, -cz], dtype=np.float64)
            verts_out = verts_out + shift[None, :]
            joints_posed = joints_posed + shift[None, :]

        return BodyMeshResult(
            vertices=verts_out,
            faces=self.faces.copy(),
            joints=joints_posed,
            weights=self.weights.copy(),
            adapter_name="smplx-neutral-2020-numpy",
            license_notice=self.LICENSE_NOTICE,
            params={
                "betas": b.tolist(),
                "global_scale": round(scale, 6),
                "npz_path": str(self.npz_path),
            },
        )
