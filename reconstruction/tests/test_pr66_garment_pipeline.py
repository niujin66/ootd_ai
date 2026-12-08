# -*- coding: utf-8 -*-
"""PR #66 衣物生成与人体贴合管线全量单元测试与集成测试（P0-1）。"""
from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np
import trimesh

RECON_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = RECON_DIR.parent
SERVER_TOOLS_DIR = REPO_ROOT / "server" / "tools"
for _p in (str(RECON_DIR), str(SERVER_TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import build_procedural_garment as bpg  # noqa: E402
import conform_to_body as ctb  # noqa: E402
import fit_scanned_garment as fsg  # noqa: E402
import garment_pipeline_core as gpc  # noqa: E402
import reconstruct_from_pointcloud as rfp  # noqa: E402
from export_glb_guard import find_extensions, read_glb  # noqa: E402


def _make_articulated_synthetic_body(scale_h: float = 1.0, scale_w: float = 1.0) -> trimesh.Trimesh:
    """构造含头/躯干/裆部/左右双腿/左右双臂的多体元 Y-up 合成人体（用于验证多横截面分区）。"""
    parts: list[trimesh.Trimesh] = []

    def _cyl(rx: float, rz: float, y0: float, y1: float, cx: float = 0.0, cz: float = 0.0) -> trimesh.Trimesh:
        m = trimesh.creation.cylinder(radius=1.0, height=(y1 - y0), sections=32)
        # trimesh cylinder 默认 Z 轴为高，转到 Y 轴
        v = np.asarray(m.vertices, dtype=np.float64)
        vy = np.column_stack([v[:, 0] * rx, v[:, 2] + 0.5 * (y0 + y1), v[:, 1] * rz])
        vy[:, 0] += cx
        vy[:, 2] += cz
        return trimesh.Trimesh(vertices=vy, faces=m.faces, process=True)

    # 双腿 (0.04 .. 0.78)
    leg_x = 0.095 * scale_w
    parts.append(_cyl(0.055 * scale_w, 0.055 * scale_w, 0.02 * scale_h, 0.78 * scale_h, cx=leg_x))
    parts.append(_cyl(0.055 * scale_w, 0.055 * scale_w, 0.02 * scale_h, 0.78 * scale_h, cx=-leg_x))
    # 骨盆裆部桥接 (0.76 .. 0.90)
    parts.append(_cyl(0.155 * scale_w, 0.105 * scale_w, 0.76 * scale_h, 0.92 * scale_h, cx=0.0))
    # 躯干 (0.88 .. 1.42)
    parts.append(_cyl(0.145 * scale_w, 0.100 * scale_w, 0.88 * scale_h, 1.42 * scale_h, cx=0.0))
    # 双臂（在肩下留出真实腋下空隙，0.78 .. 1.38）
    arm_x = (0.145 + 0.075) * scale_w
    parts.append(_cyl(0.042 * scale_w, 0.042 * scale_w, 0.78 * scale_h, 1.38 * scale_h, cx=arm_x))
    parts.append(_cyl(0.042 * scale_w, 0.042 * scale_w, 0.78 * scale_h, 1.38 * scale_h, cx=-arm_x))
    # 颈与头 (1.42 .. 1.68)
    parts.append(_cyl(0.052 * scale_w, 0.052 * scale_w, 1.42 * scale_h, 1.50 * scale_h, cx=0.0))
    parts.append(_cyl(0.090 * scale_w, 0.100 * scale_w, 1.50 * scale_h, 1.68 * scale_h, cx=0.0))

    combined = trimesh.util.concatenate(parts)
    return gpc.ensure_outward_mesh(combined)


def _make_cylinder_shell(radius: float, y0: float, y1: float, cx: float = 0.0, segs: int = 36, rings: int = 20) -> tuple[np.ndarray, np.ndarray]:
    ys = np.linspace(y0, y1, rings)
    thetas = np.linspace(0.0, 2.0 * np.pi, segs, endpoint=False)
    verts = []
    for yy in ys:
        for th in thetas:
            verts.append([cx + radius * np.cos(th), yy, radius * np.sin(th)])
    faces = []
    for r in range(rings - 1):
        for s in range(segs):
            s2 = (s + 1) % segs
            i0 = r * segs + s
            i1 = r * segs + s2
            i2 = (r + 1) * segs + s2
            i3 = (r + 1) * segs + s
            faces.append([i0, i1, i2])
            faces.append([i0, i2, i3])
    return np.array(verts, dtype=np.float64), np.array(faces, dtype=np.int64)


class Pr66PlyReaderTests(unittest.TestCase):
    def _write_ply(self, path: Path, header_lines: list[str], payload: bytes) -> None:
        hdr = ("\n".join(header_lines) + "\n").encode("ascii")
        path.write_bytes(hdr + payload)

    def test_reads_valid_2dgs_and_mixed_dtype_ply(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "mixed.ply"
            dt = np.dtype([
                ("x", "<f4"), ("y", "<f4"), ("z", "<f4"),
                ("red", "u1"), ("green", "u1"), ("blue", "u1"),
                ("nx", "<f4"), ("ny", "<f4"), ("nz", "<f4"),
            ])
            arr = np.zeros(4, dtype=dt)
            arr["x"] = [0.0, 1.0, 0.0, 1.0]
            arr["y"] = [0.0, 0.0, 1.0, 1.0]
            arr["red"] = [255, 128, 0, 64]
            arr["nz"] = [1.0, 1.0, 1.0, 1.0]
            self._write_ply(
                p,
                [
                    "ply",
                    "format binary_little_endian 1.0",
                    "element vertex 4",
                    "property float x",
                    "property float y",
                    "property float z",
                    "property uchar red",
                    "property uchar green",
                    "property uchar blue",
                    "property float nx",
                    "property float ny",
                    "property float nz",
                    "end_header",
                ],
                arr.tobytes(),
            )
            xyz, rgb, nrm = rfp.read_ply(p)
            self.assertEqual(xyz.shape, (4, 3))
            self.assertAlmostEqual(float(rgb[0, 0]), 1.0, places=3)
            self.assertAlmostEqual(float(rgb[1, 0]), 128 / 255.0, places=3)
            self.assertIsNotNone(nrm)

    def test_eof_missing_end_header_raises_not_hangs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "no_end.ply"
            p.write_bytes(b"ply\nformat binary_little_endian 1.0\nelement vertex 3\nproperty float x\n")
            with self.assertRaisesRegex(ValueError, "end_header"):
                rfp.read_ply(p)

    def test_truncated_data_and_missing_xyz_and_nan_raise(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p_trunc = Path(tmp) / "trunc.ply"
            self._write_ply(
                p_trunc,
                [
                    "ply",
                    "format binary_little_endian 1.0",
                    "element vertex 10",
                    "property float x",
                    "property float y",
                    "property float z",
                    "property float f_dc_0",
                    "property float f_dc_1",
                    "property float f_dc_2",
                    "end_header",
                ],
                b"\x00" * 24,
            )
            with self.assertRaisesRegex(ValueError, "截断"):
                rfp.read_ply(p_trunc)

            p_ascii = Path(tmp) / "ascii.ply"
            self._write_ply(p_ascii, ["ply", "format ascii 1.0", "element vertex 1", "end_header"], b"")
            with self.assertRaisesRegex(ValueError, "不支持的 PLY 格式"):
                rfp.read_ply(p_ascii)

            p_noxyz = Path(tmp) / "noxyz.ply"
            self._write_ply(
                p_noxyz,
                [
                    "ply",
                    "format binary_little_endian 1.0",
                    "element vertex 1",
                    "property float x",
                    "property float y",
                    "end_header",
                ],
                b"\x00" * 8,
            )
            with self.assertRaisesRegex(ValueError, "z"):
                rfp.read_ply(p_noxyz)

            p_nan = Path(tmp) / "nan.ply"
            dt = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("f_dc_0", "<f4"), ("f_dc_1", "<f4"), ("f_dc_2", "<f4")])
            arr = np.zeros(1, dtype=dt)
            arr["x"] = [np.nan]
            self._write_ply(
                p_nan,
                [
                    "ply",
                    "format binary_little_endian 1.0",
                    "element vertex 1",
                    "property float x",
                    "property float y",
                    "property float z",
                    "property float f_dc_0",
                    "property float f_dc_1",
                    "property float f_dc_2",
                    "end_header",
                ],
                arr.tobytes(),
            )
            with self.assertRaisesRegex(ValueError, "NaN"):
                rfp.read_ply(p_nan)


class Pr66PipelineCoreTests(unittest.TestCase):
    def test_no_hardcoded_personal_paths_in_scripts(self) -> None:
        forbidden = (r"D:\Desktop", r"C:\Users\\", r"D:\gsscan", r"E:\python")
        scripts = (
            RECON_DIR / "garment_pipeline_core.py",
            RECON_DIR / "reconstruct_from_pointcloud.py",
            RECON_DIR / "build_procedural_garment.py",
            RECON_DIR / "fit_scanned_garment.py",
            RECON_DIR / "conform_to_body.py",
        )
        for s in scripts:
            txt = s.read_text(encoding="utf-8")
            for bad in forbidden:
                self.assertFalse(re.search(re.escape(bad), txt, re.IGNORECASE), f"{s.name} 不得包含个人路径 {bad}")

    def test_fit_scanned_garment_e2e_sideways_pants_and_top(self) -> None:
        body = _make_articulated_synthetic_body()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            body_glb = root / "body.glb"
            body.export(str(body_glb))

            # 构造侧躺放置(长度沿 X)的测试衣物网格，验证自动定向 + 按槽位定位 + 贴合收敛
            v_side, f_side = _make_cylinder_shell(0.16, 0.0, 0.90)
            v_side = np.column_stack([v_side[:, 1], v_side[:, 0], v_side[:, 2]])
            raw_glb = root / "raw_pants.glb"
            trimesh.Trimesh(vertices=v_side, faces=f_side, process=False).export(str(raw_glb))

            out_pants = root / "fitted_pants.glb"
            rep_pants = fsg.fit_scanned_garment(raw_glb, body_glb, out_pants, slot="bottom", target_cm=95.0)
            self.assertEqual(rep_pants["clipping_rate_pct"], 0.0)
            fitted_m = gpc.load_single_mesh_yup(out_pants)
            self.assertLess(float(fitted_m.vertices[:, 1].max()), 1.15, "下装拟合后不得挂到肩部")

            out_top = root / "fitted_top.glb"
            rep_top = fsg.fit_scanned_garment(raw_glb, body_glb, out_top, slot="inner_top", target_cm=64.0)
            self.assertEqual(rep_top["clipping_rate_pct"], 0.0)
            fitted_t = gpc.load_single_mesh_yup(out_top)
            self.assertGreater(float(fitted_t.vertices[:, 1].max()), 1.25, "上衣拟合后必须位于肩-躯干区")

    def test_solidify_welds_uv_seams_without_internal_wall(self) -> None:
        # 构造带 UV 接缝拆分（theta=0 与 theta=2pi 共位置但不同索引、不同 U）的开筒网格
        segs, rings = 24, 6
        verts, uvs = [], []
        for r in range(rings):
            yy = 0.9 + 0.1 * r
            for s in range(segs + 1):  # s=segs 与 s=0 XYZ 相同但 U 分别为 0 和 1
                th = (2.0 * np.pi * s) / segs
                verts.append([0.16 * np.cos(th), yy, 0.16 * np.sin(th)])
                uvs.append([s / segs, r / (rings - 1)])
        faces = []
        stride = segs + 1
        for r in range(rings - 1):
            for s in range(segs):
                i0, i1 = r * stride + s, r * stride + s + 1
                i2, i3 = (r + 1) * stride + s + 1, (r + 1) * stride + s
                faces.append([i0, i1, i2])
                faces.append([i0, i2, i3])
        v_arr = np.array(verts, dtype=np.float64)
        f_arr = np.array(faces, dtype=np.int64)
        uv_arr = np.array(uvs, dtype=np.float32)

        v_out, f_out, uv_out = gpc.solidify_mesh(v_arr, f_arr, thickness=0.005, uv=uv_arr)
        self.assertIsNotNone(uv_out)
        self.assertEqual(len(uv_out), len(v_out))
        self.assertTrue(np.isfinite(uv_out).all())

        # UV 接缝边不应生成多余内壁：仅顶圈(24条) + 底圈(24条) = 48 条真实边界边 * 2 封口三角 = 96 个封口面
        expected_faces = len(f_arr) * 2 + segs * 2 * 2
        self.assertEqual(len(f_out), expected_faces, "UV 接缝处不得生成多余内部壁")

        # 接缝两侧拆分顶点外扩/内收完全重合（0 裂缝）
        for r in range(rings):
            p_u0 = v_out[r * stride + 0]
            p_u1 = v_out[r * stride + segs]
            self.assertLess(float(np.linalg.norm(p_u0 - p_u1)), 1e-9)

    def test_place_garment_respects_slot_regions(self) -> None:
        body = _make_articulated_synthetic_body()
        anatomy = gpc.analyze_body_anatomy(body)
        v_box, _ = _make_cylinder_shell(0.18, 0.0, 0.65)

        v_top = gpc.place_garment_on_body(v_box, anatomy, "inner_top")
        v_outer = gpc.place_garment_on_body(v_box, anatomy, "outerwear")
        v_bot = gpc.place_garment_on_body(v_box, anatomy, "bottom")

        # 下装顶部必须在腰线附近，显著低于上衣肩线
        self.assertLess(float(v_bot[:, 1].max()), anatomy.y_shoulder - 0.15)
        self.assertGreater(float(v_top[:, 1].max()), anatomy.y_waist + 0.15)
        self.assertGreater(float(v_outer[:, 1].max()), float(v_top[:, 1].max()) - 0.01)

    def test_push_out_signed_rescues_deep_interior_vertices(self) -> None:
        body = trimesh.creation.icosphere(subdivisions=3, radius=0.20)
        body = gpc.ensure_outward_mesh(body)
        # 构造从深内部(r=0.05 < r_body 0.20, 此时无符号距离 d=0.15 > min_clear 0.01!)到外缘的点
        pts = np.array([
            [0.05, 0.0, 0.0],
            [-0.08, 0.02, 0.01],
            [0.195, 0.0, 0.0],
            [0.23, 0.0, 0.0],
        ], dtype=np.float64)
        v_out, stats = gpc.push_out_signed(pts, body, min_clear=0.010, rounds=10, cap=0.05)
        self.assertEqual(stats["clipping_rate_pct"], 0.0)
        self.assertGreaterEqual(stats["min_signed_mm"], 9.5)
        # 深内部点不能反向向原点收缩，必须被推到 radius >= 0.209
        self.assertGreater(float(np.linalg.norm(v_out[0])), 0.208)
        self.assertGreater(float(np.linalg.norm(v_out[1])), 0.208)

    def test_conform_preserves_max_gap_and_distinguishes_near_vs_far_arm(self) -> None:
        body = _make_articulated_synthetic_body(scale_h=1.0, scale_w=1.0)
        anatomy = gpc.analyze_body_anatomy(body)
        # 躯干半径 0.145m，手臂在 x=0.22m 附近（中间在 0.145..0.178 之间有空隙）
        # 构造环绕躯干、半径 0.180m（与躯干相距 35mm，正好落在 outerwear [22mm, 55mm] 安全带内）的外套筒
        v_jacket, f_jacket = _make_cylinder_shell(0.180, anatomy.y_waist, anatomy.y_armpit - 0.03, segs=36, rings=10)
        v_conf, stats = gpc.conform_garment_to_body(
            v_jacket, f_jacket, body, slot="outerwear", min_gap=0.022, max_gap=0.055
        )
        # 关键断言：1) 不应因 max_gap Bug 被压扁；2) 近躯干点绝不能跳到远侧手臂外侧 (x>0.24)
        self.assertGreater(stats["kept_in_band"], 0, "区间 [min_gap, max_gap] 内顶点必须保留，不得强压至 min_gap")
        self.assertLess(float(np.abs(v_conf[:, 0]).max()), 0.235, "近侧顶点不得被射线远侧手臂外缘拉走")
        self.assertEqual(stats["clipping_rate_pct"], 0.0)

        # 超出 max_gap (0.09m > 0.055m) 的松垮顶点应被有效拉回到 max_gap 附近
        v_loose, f_loose = _make_cylinder_shell(0.240, anatomy.y_waist, anatomy.y_armpit - 0.03, segs=24, rings=6)
        v_pulled, stats_loose = gpc.conform_garment_to_body(
            v_loose, f_loose, body, slot="outerwear", min_gap=0.022, max_gap=0.055
        )
        self.assertGreater(stats_loose["moved_in"], 0)
        self.assertLessEqual(stats_loose["max_signed_mm"], 62.0)

    def test_multi_size_bodies_and_non_single_cross_section_regions(self) -> None:
        """覆盖内搭/外套/长裤、腋下/肩部/裆部/左右腿内侧、三种人体尺寸（160/168/182cm 近似）。"""
        sizes = [
            ("slim_160", 0.95, 0.92),
            ("std_168", 1.00, 1.00),
            ("tall_182", 1.08, 1.08),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for tag, sh, sw in sizes:
                body = _make_articulated_synthetic_body(scale_h=sh, scale_w=sw)
                body_glb = root / f"body_{tag}.glb"
                body.export(str(body_glb))
                out_dir = root / f"garments_{tag}"
                summary = bpg.build_procedural_garments(body_glb, out_dir)
                self.assertEqual(set(summary.keys()), {"top-004", "outer-004", "bottom-003", "bottom-004"})
                for gid, info in summary.items():
                    self.assertLess(info["clipping_rate_pct"], 1.0, f"{tag}/{gid} 穿模率过高")
                    self.assertTrue(info["uv_valid"])
                    self.assertTrue(info["seam_drift_passed"])
                    g_path = Path(info["file"])
                    _, _, js, _ = read_glb(g_path)
                    self.assertEqual(find_extensions(js), [], f"{gid} 存在禁用扩展")
                    if info["slot"] == "bottom":
                        # 裤装绝不能切入垂在腰旁的手臂/手掌面片
                        bm = gpc.load_single_mesh_yup(g_path)
                        anat = gpc.analyze_body_anatomy(body)
                        upper_pants = bm.vertices[bm.vertices[:, 1] > anat.y_min + 0.36 * anat.height]
                        self.assertLess(
                            float(np.abs(upper_pants[:, 0] - anat.cx).max()),
                            anat.torso_half_width + 0.095,
                            f"{tag}/{gid} 裤装腰胯处不应误切入手掌",
                        )

                    # 再独立跑一次 conform_to_body.conform_file 验证双腿/腋下/肩部拟合收敛
                    conformed_glb = out_dir / f"{gid}_conf.glb"
                    c_stats = ctb.conform_file(g_path, body_glb, conformed_glb, info["slot"])
                    self.assertEqual(c_stats["clipping_rate_pct"], 0.0, f"{tag}/{gid} conform 后仍穿模: {c_stats}")


@unittest.skipUnless(shutil.which("blender") is not None, "当前环境未安装 Blender，跳过 Blender Headless 集成测试")
class BlenderHeadlessIntegrationTests(unittest.TestCase):
    def test_blender_procedural_build_headless(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            body = _make_articulated_synthetic_body()
            body_glb = root / "body.glb"
            body.export(str(body_glb))
            out_dir = root / "blender_out"
            cmd = [
                "blender",
                "-b",
                "-P",
                str(RECON_DIR / "build_procedural_garment.py"),
                "--",
                "--body",
                str(body_glb),
                "--out-dir",
                str(out_dir),
                "--slots",
                "bottom",
                "--blender",
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=True)
            self.assertIn("bottom-003", res.stdout)
            self.assertTrue((out_dir / "bottom-003.glb").is_file())


if __name__ == "__main__":
    unittest.main()
