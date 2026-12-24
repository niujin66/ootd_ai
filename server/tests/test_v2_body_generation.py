"""Tests for online dual-track full-body generation (POST /v1/persons/generate-body)."""

from __future__ import annotations

import json
import os
import struct
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from fastapi.testclient import TestClient

SERVER_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = SERVER_DIR.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

import body_generator
import db
from app import create_app
from asset_validation import _inspect_glb_container
from importer import publish_uploaded_asset, validate_single_glb_bytes


def _build_two_mesh_avatar_glb() -> bytes:
    """Build a valid glTF 2.0 Y-up two-mesh avatar (body + head) meeting at y=1.44 m."""
    def _ring_cylinder(y0: float, y1: float, r0: float, r1: float, segs: int = 12, rings: int = 6):
        verts = []
        norms = []
        indices = []
        for ri in range(rings + 1):
            t = ri / rings
            y = y0 + (y1 - y0) * t
            r = r0 + (r1 - r0) * t
            for si in range(segs):
                ang = 2.0 * np.pi * si / segs
                cx, cz = np.cos(ang), np.sin(ang)
                verts.append([r * cx, y, r * cz])
                norms.append([cx, 0.0, cz])
        for ri in range(rings):
            for si in range(segs):
                s_next = (si + 1) % segs
                a = ri * segs + si
                b = ri * segs + s_next
                c = (ri + 1) * segs + si
                d = (ri + 1) * segs + s_next
                indices.extend([a, c, b, b, c, d])
        return (
            np.asarray(verts, dtype=np.float32),
            np.asarray(norms, dtype=np.float32),
            np.asarray(indices, dtype=np.uint32),
        )

    b_pos, b_nrm, b_idx = _ring_cylinder(0.0, 1.44, 0.16, 0.10, segs=16, rings=12)
    h_pos, h_nrm, h_idx = _ring_cylinder(1.44, 1.68, 0.10, 0.08, segs=16, rings=4)

    buf = bytearray()
    bvs = []
    accs = []

    def _push(arr: np.ndarray, target: int, comp_type: int, acc_type: str):
        while len(buf) % 4 != 0:
            buf.append(0)
        offset = len(buf)
        raw = arr.tobytes()
        buf.extend(raw)
        bvs.append({"buffer": 0, "byteOffset": offset, "byteLength": len(raw), "target": target})
        acc = {
            "bufferView": len(bvs) - 1,
            "componentType": comp_type,
            "count": int(arr.shape[0]),
            "type": acc_type,
        }
        if acc_type == "VEC3":
            acc["min"] = [float(v) for v in arr.min(axis=0)]
            acc["max"] = [float(v) for v in arr.max(axis=0)]
        accs.append(acc)
        return len(accs) - 1

    bp_i = _push(b_pos, 34962, 5126, "VEC3")
    bn_i = _push(b_nrm, 34962, 5126, "VEC3")
    bi_i = _push(b_idx, 34963, 5125, "SCALAR")
    hp_i = _push(h_pos, 34962, 5126, "VEC3")
    hn_i = _push(h_nrm, 34962, 5126, "VEC3")
    hi_i = _push(h_idx, 34963, 5125, "SCALAR")

    gltf = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0, 1]}],
        "nodes": [{"name": "body_mesh", "mesh": 0}, {"name": "head_2dgs_mesh", "mesh": 1}],
        "meshes": [
            {"primitives": [{"attributes": {"POSITION": bp_i, "NORMAL": bn_i}, "indices": bi_i}]},
            {"primitives": [{"attributes": {"POSITION": hp_i, "NORMAL": hn_i}, "indices": hi_i}]},
        ],
        "buffers": [{"byteLength": len(buf)}],
        "bufferViews": bvs,
        "accessors": accs,
    }
    return body_generator._pack_glb(gltf, buf)


def _read_mesh_positions_and_normals(glb_bytes: bytes) -> list[tuple[np.ndarray, np.ndarray]]:
    gltf, bin_buf = body_generator._parse_glb(glb_bytes)
    out = []
    for p_idx, n_idx in body_generator._collect_mesh_accessors(gltf):
        po, ps, pc = body_generator._accessor_layout(gltf, p_idx)
        pos = body_generator._read_vec3(bin_buf, po, ps, pc)
        no, ns, nc = body_generator._accessor_layout(gltf, n_idx)
        nrm = body_generator._read_vec3(bin_buf, no, ns, nc)
        out.append((pos, nrm))
    return out


class TestBodyGeneratorGeometry(unittest.TestCase):
    def test_deform_heights_width_neck_seam_and_normals(self):
        base = _build_two_mesh_avatar_glb()
        small = body_generator.BodySpec(height_cm=158.0, weight_kg=48.0, chest_cm=80.0, waist_cm=62.0, hip_cm=84.0)
        large = body_generator.BodySpec(height_cm=188.0, weight_kg=88.0, chest_cm=106.0, waist_cm=92.0, hip_cm=104.0)

        small_glb, small_meta = body_generator.deform_body_glb(base, small)
        large_glb, large_meta = body_generator.deform_body_glb(base, large)

        self.assertLessEqual(abs(small_meta["measured_height_cm"] - 158.0), 0.5)
        self.assertLessEqual(abs(large_meta["measured_height_cm"] - 188.0), 0.5)
        self.assertLessEqual(abs(small_meta["min_y_m"]), 0.002)
        self.assertLessEqual(abs(large_meta["min_y_m"]), 0.002)
        self.assertLess(small_meta["neck_seam_max_gap_m"], 0.001)
        self.assertLess(large_meta["neck_seam_max_gap_m"], 0.001)
        self.assertGreater(large_meta["chest_x_span_cm"], small_meta["chest_x_span_cm"])
        self.assertGreater(large_meta["hip_x_span_cm"], small_meta["hip_x_span_cm"])

        # GLB validation & unit-length normals
        for glb_bytes in (small_glb, large_glb):
            validate_single_glb_bytes(glb_bytes)
            with tempfile.NamedTemporaryFile(suffix=".glb", delete=False) as tf:
                tf.write(glb_bytes)
                tmp = Path(tf.name)
            try:
                _, errs, warns = _inspect_glb_container(tmp)
                self.assertEqual(errs, [])
                self.assertFalse(any("未引用 bufferView" in w for w in warns))
            finally:
                tmp.unlink(missing_ok=True)
            for _, nrm in _read_mesh_positions_and_normals(glb_bytes):
                norms = np.linalg.norm(nrm, axis=1)
                self.assertTrue(np.allclose(norms, 1.0, atol=1e-3))

    def test_smplx_explicit_engine_fails_honestly_without_weights(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "base.glb"
            base.write_bytes(_build_two_mesh_avatar_glb())
            spec = body_generator.BodySpec(172.0, 65.0, 92.0, 78.0, 94.0)
            with mock.patch.dict(os.environ, {"OOTD_SMPLX_MODEL_DIR": ""}, clear=False):
                with self.assertRaises(RuntimeError):
                    body_generator.generate_person_body(spec, engine="smplx", repo_dir=REPO_DIR, base_body_glb=base)

    def test_real_person_001_if_present(self):
        real_glb = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku" / "person-001.glb"
        if not real_glb.is_file() or real_glb.stat().st_size < 10000:
            self.skipTest("real person-001.glb not present")
        spec = body_generator.BodySpec(height_cm=180.0, weight_kg=76.0, chest_cm=98.0, waist_cm=84.0, hip_cm=98.0)
        res = body_generator.generate_person_body(spec, engine="parametric", repo_dir=REPO_DIR, base_body_glb=real_glb)
        self.assertEqual(res.generation_engine, "parametric-deform")
        self.assertLessEqual(abs(res.measured_measurements["height_cm"] - 180.0), 0.5)
        self.assertLess(res.neck_seam_max_gap_m, 0.001)
        validate_single_glb_bytes(res.glb_bytes)


class TestGenerateBodyEndpoint(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.db_path = self.root / "ootd.db"
        self.assets_root = self.root / "assets"
        self.jobs_root = self.root / "jobs"
        self.base_glb = self.root / "base_person.glb"
        self.base_glb_bytes = _build_two_mesh_avatar_glb()
        self.base_glb.write_bytes(self.base_glb_bytes)
        self.token = "test-secret-token"

        def _fake_runner(job, video_path, on_progress):
            on_progress("grafting", 60, "fake head graft")
            return self.base_glb_bytes

        self.app = create_app(
            db_path=self.db_path,
            assets_root=self.assets_root,
            jobs_root=self.jobs_root,
            token=self.token,
            reconstruct_runner=_fake_runner,
            base_body_glb=self.base_glb,
        )
        self.client = TestClient(self.app)
        self.headers = {"Authorization": f"Bearer {self.token}"}

    def tearDown(self):
        self._tmp.cleanup()

    def test_generate_body_then_download_list_and_graft_head(self):
        resp = self.client.post(
            "/v1/persons/generate-body",
            headers=self.headers,
            json={
                "person_id": "person-custom-01",
                "display_name": "测试用户 A",
                "height_cm": 176.0,
                "weight_kg": 70.0,
                "chest_cm": 96.0,
                "waist_cm": 80.0,
                "hip_cm": 95.0,
            },
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        data = resp.json()
        self.assertEqual(data["person_id"], "person-custom-01")
        self.assertEqual(data["generation_engine"], "parametric-deform")
        self.assertEqual(data["preset_id"], "person-custom-01")
        self.assertIn("parametric-deform", data["disclaimer"])
        self.assertLessEqual(abs(data["body_measurements"]["measured"]["height_cm"] - 176.0), 0.5)

        # Download GLB
        dl = self.client.get(data["asset_url"], headers=self.headers)
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(dl.content[:4], b"glTF")

        # Listed in /v1/persons and /v1/presets/bodies
        persons = self.client.get("/v1/persons", headers=self.headers).json()["persons"]
        self.assertTrue(any(p["person_id"] == "person-custom-01" for p in persons))
        presets = self.client.get("/v1/presets/bodies", headers=self.headers).json()["presets"]
        found = next((p for p in presets if p["preset_id"] == "person-custom-01"), None)
        self.assertIsNotNone(found)
        self.assertTrue(found["asset_available"])

        # Key end-to-end closure: head reconstruction job now accepts the generated body!
        fake_mp4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 128
        job_resp = self.client.post(
            "/v1/reconstruct/jobs?mode=head&person_id=person-custom-01&display_name=本人头像",
            headers={**self.headers, "Content-Type": "video/mp4"},
            content=fake_mp4,
        )
        self.assertEqual(job_resp.status_code, 200, job_resp.text)
        job_id = job_resp.json()["job_id"]
        deadline = time.time() + 10.0
        status = None
        while time.time() < deadline:
            cur = self.client.get(f"/v1/reconstruct/jobs/{job_id}", headers=self.headers).json()
            status = cur["status"]
            if status in ("succeeded", "failed", "cancelled"):
                break
            time.sleep(0.1)
        self.assertEqual(status, "succeeded")

    def test_regenerate_existing_person_preserves_garments(self):
        # First create person + garment
        r1 = self.client.post(
            "/v1/persons/generate-body",
            headers=self.headers,
            json={
                "person_id": "person-keep",
                "height_cm": 168.0,
                "weight_kg": 60.0,
                "chest_cm": 88.0,
                "waist_cm": 74.0,
                "hip_cm": 90.0,
            },
        )
        self.assertEqual(r1.status_code, 200)
        conn = db.connect(self.db_path)
        try:
            publish_uploaded_asset(
                conn,
                self.assets_root,
                person_id="person-keep",
                asset_type="garment",
                glb_bytes=self.base_glb_bytes,
                display_name="已有短袖",
                slot="inner_top",
                asset_id="top-keep-01",
            )
        finally:
            conn.close()

        # Regenerate with new measurements -> existing garment must survive
        r2 = self.client.post(
            "/v1/persons/generate-body",
            headers=self.headers,
            json={
                "person_id": "person-keep",
                "height_cm": 178.0,
                "weight_kg": 72.0,
                "chest_cm": 96.0,
                "waist_cm": 82.0,
                "hip_cm": 96.0,
            },
        )
        self.assertEqual(r2.status_code, 200)
        cat = self.client.get("/v1/catalog?person_id=person-keep", headers=self.headers).json()
        asset_ids = {a["asset_id"] for a in cat["assets"]}
        self.assertIn("person-keep", asset_ids)
        self.assertIn("top-keep-01", asset_ids)

    def test_validation_auth_and_reserved_ids(self):
        # Missing auth -> 401
        r_unauth = self.client.post(
            "/v1/persons/generate-body",
            json={"height_cm": 170, "weight_kg": 60, "chest_cm": 90, "waist_cm": 74, "hip_cm": 92},
        )
        self.assertEqual(r_unauth.status_code, 401)

        # Reserved preset ID -> 400
        r_res = self.client.post(
            "/v1/persons/generate-body",
            headers=self.headers,
            json={"person_id": "preset-s", "height_cm": 170, "weight_kg": 60, "chest_cm": 90, "waist_cm": 74, "hip_cm": 92},
        )
        self.assertEqual(r_res.status_code, 400)

        # Out-of-range height -> 422
        r_bad = self.client.post(
            "/v1/persons/generate-body",
            headers=self.headers,
            json={"height_cm": 90, "weight_kg": 60, "chest_cm": 90, "waist_cm": 74, "hip_cm": 92},
        )
        self.assertEqual(r_bad.status_code, 422)

        # Explicit smplx without weights -> 422
        with mock.patch.dict(os.environ, {"OOTD_SMPLX_MODEL_DIR": ""}, clear=False):
            r_smplx = self.client.post(
                "/v1/persons/generate-body",
                headers=self.headers,
                json={
                    "height_cm": 170,
                    "weight_kg": 60,
                    "chest_cm": 90,
                    "waist_cm": 74,
                    "hip_cm": 92,
                    "engine": "smplx",
                },
            )
            self.assertEqual(r_smplx.status_code, 422)


if __name__ == "__main__":
    unittest.main()
