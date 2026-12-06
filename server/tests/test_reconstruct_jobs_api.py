"""Tests for asynchronous 2DGS video reconstruction job API and auto-publishing."""

import sys
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_asset_validation import make_valid_package, valid_manifest, write_minimal_glb  # noqa: E402

import db  # noqa: E402
from app import create_app  # noqa: E402
from importer import import_package  # noqa: E402


class ReconstructJobsApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db_path = self.root / "test.db"
        self.assets_root = self.root / "assets"
        self.jobs_root = self.root / "jobs"

        self.conn = db.connect(self.db_path)
        db.init_db(self.conn)
        package = self.root / "package-v1"
        package.mkdir()
        manifest = valid_manifest()
        manifest["catalog_version"] = "v1"
        make_valid_package(package, manifests=manifest)
        import_package(self.conn, package, self.assets_root)

        glb_path = self.root / "minimal.glb"
        write_minimal_glb(glb_path)
        self.minimal_glb = glb_path.read_bytes()

        def fake_runner(job, video_path: Path, on_progress):
            on_progress("extract", 25, "抽取关键帧完成")
            on_progress("train", 70, "2DGS 训练完成")
            on_progress("fit", 90, "自动贴合防穿模完成")
            return self.minimal_glb

        self.app = create_app(
            db_path=self.db_path,
            assets_root=self.assets_root,
            jobs_root=self.jobs_root,
            token="secret-token",
            reconstruct_runner=fake_runner,
        )
        self.client = TestClient(self.app)
        self.auth_headers = {"Authorization": "Bearer secret-token"}
        self.fake_mp4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 64

    def tearDown(self):
        self.conn.close()
        self.temp.cleanup()

    def test_submit_requires_auth_and_rejects_invalid_video_bytes(self):
        unauth = self.client.post(
            "/v1/reconstruct/jobs?mode=garment&display_name=Demo",
            content=self.fake_mp4,
        )
        self.assertEqual(unauth.status_code, 401)

        bad = self.client.post(
            "/v1/reconstruct/jobs?mode=garment&display_name=Demo",
            headers=self.auth_headers,
            content=b"not-a-valid-video-payload",
        )
        self.assertEqual(bad.status_code, 422)

    def test_submit_garment_job_executes_and_publishes_to_catalog(self):
        resp = self.client.post(
            "/v1/reconstruct/jobs?mode=garment&person_id=person-001&display_name=2DGS%20连帽卫衣&slot=outerwear&fast=true",
            headers=self.auth_headers,
            content=self.fake_mp4,
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        job = resp.json()
        job_id = job["job_id"]
        self.assertEqual(job["mode"], "garment")
        self.assertEqual(job["slot"], "outerwear")

        final = None
        for _ in range(40):
            poll = self.client.get(f"/v1/reconstruct/jobs/{job_id}", headers=self.auth_headers)
            self.assertEqual(poll.status_code, 200)
            final = poll.json()
            if final["status"] in ("succeeded", "failed"):
                break
            time.sleep(0.05)

        self.assertIsNotNone(final)
        self.assertEqual(final["status"], "succeeded", final)
        self.assertEqual(final["progress"], 100)
        self.assertIsNotNone(final["published_asset_id"])

        cat = self.client.get("/v1/catalog?person_id=person-001", headers=self.auth_headers).json()
        ids = {a["asset_id"]: a for a in cat["assets"]}
        self.assertIn(final["published_asset_id"], ids)
        self.assertEqual(ids[final["published_asset_id"]]["display_name"], "2DGS 连帽卫衣")

        listing = self.client.get("/v1/reconstruct/jobs", headers=self.auth_headers)
        self.assertEqual(listing.status_code, 200)
        self.assertTrue(any(j["job_id"] == job_id for j in listing.json()["jobs"]))

    def test_unknown_job_returns_404(self):
        resp = self.client.get("/v1/reconstruct/jobs/recon-nonexistent", headers=self.auth_headers)
        self.assertEqual(resp.status_code, 404)


if __name__ == "__main__":
    unittest.main()
