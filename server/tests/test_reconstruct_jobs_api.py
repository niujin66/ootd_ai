"""Tests for asynchronous 2DGS video reconstruction job API and auto-publishing."""

import sys
import tempfile
import threading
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

    # ------------------------------------------------------------------ #
    # Cancellation / concurrency isolation / failure rollback
    # ------------------------------------------------------------------ #
    def _wait(self, job_id, client=None, tries=80):
        c = client or self.client
        final = None
        for _ in range(tries):
            final = c.get(f"/v1/reconstruct/jobs/{job_id}", headers=self.auth_headers).json()
            if final["status"] in ("succeeded", "failed", "cancelled"):
                return final
            time.sleep(0.05)
        return final

    def _submit(self, client, display_name, slot="inner_top"):
        return client.post(
            f"/v1/reconstruct/jobs?mode=garment&person_id=person-001&display_name={display_name}&slot={slot}&fast=true",
            headers=self.auth_headers,
            content=self.fake_mp4,
        )

    def _sub_app(self, name, runner):
        return create_app(
            db_path=self.db_path,
            assets_root=self.assets_root,
            jobs_root=self.root / name,
            token="secret-token",
            reconstruct_runner=runner,
        )

    def test_two_jobs_run_and_publish_distinct_assets(self):
        ids = []
        for nm in ("并发甲卫衣", "并发乙卫衣"):
            r = self._submit(self.client, nm)
            self.assertEqual(r.status_code, 200, r.text)
            ids.append(r.json()["job_id"])
        finals = [self._wait(j) for j in ids]
        for f in finals:
            self.assertEqual(f["status"], "succeeded", f)
            self.assertEqual(f["progress"], 100)
        pubs = {f["published_asset_id"] for f in finals}
        self.assertEqual(len(pubs), 2, "两个任务应各自发布不同资产，互不覆盖")
        cat = self.client.get("/v1/catalog?person_id=person-001", headers=self.auth_headers).json()
        cat_ids = {a["asset_id"] for a in cat["assets"]}
        self.assertTrue(pubs <= cat_ids)

    def test_cancel_queued_job_never_runs(self):
        started = threading.Event()
        release = threading.Event()

        def gated_runner(job, video_path, on_progress):
            started.set()
            release.wait(5)
            on_progress("fit", 90, "贴合完成")
            return self.minimal_glb

        client = TestClient(self._sub_app("jobsQ", gated_runner))
        r1 = self._submit(client, "占位任务")
        self.assertEqual(r1.status_code, 200, r1.text)
        self.assertTrue(started.wait(5), "第一个任务应已开始运行")
        r2 = self._submit(client, "排队任务")
        jid2 = r2.json()["job_id"]
        cr = client.post(f"/v1/reconstruct/jobs/{jid2}/cancel", headers=self.auth_headers)
        self.assertEqual(cr.status_code, 200)
        self.assertEqual(cr.json()["status"], "cancelled")
        release.set()
        f1 = self._wait(r1.json()["job_id"], client=client)
        self.assertEqual(f1["status"], "succeeded", f1)
        f2 = client.get(f"/v1/reconstruct/jobs/{jid2}", headers=self.auth_headers).json()
        self.assertEqual(f2["status"], "cancelled")
        self.assertIsNone(f2["published_asset_id"])

    def test_cancel_running_job_marked_cancelled_without_publish(self):
        started = threading.Event()
        release = threading.Event()

        def gated_runner(job, video_path, on_progress):
            started.set()
            release.wait(5)
            return self.minimal_glb

        client = TestClient(self._sub_app("jobsR", gated_runner))
        r = self._submit(client, "运行中取消")
        self.assertTrue(started.wait(5))
        cr = client.post(f"/v1/reconstruct/jobs/{r.json()['job_id']}/cancel", headers=self.auth_headers)
        self.assertEqual(cr.status_code, 200)
        self.assertIn(cr.json()["status"], ("running", "cancelling", "cancelled"))
        release.set()
        f = self._wait(r.json()["job_id"], client=client)
        self.assertEqual(f["status"], "cancelled", f)
        self.assertIsNone(f["published_asset_id"], "取消的任务不得发布资产")
        cat = client.get("/v1/catalog?person_id=person-001", headers=self.auth_headers).json()
        self.assertNotIn("运行中取消", {a["display_name"] for a in cat["assets"]})

    def test_failed_job_marks_failed_without_publish(self):
        def boom_runner(job, video_path, on_progress):
            on_progress("train", 50, "训练中")
            raise RuntimeError("GPU 显存不足")

        client = TestClient(self._sub_app("jobsF", boom_runner))
        r = self._submit(client, "失败任务")
        f = self._wait(r.json()["job_id"], client=client)
        self.assertEqual(f["status"], "failed", f)
        self.assertIn("显存", f["error"])
        self.assertIsNone(f["published_asset_id"])

    def test_cancel_unknown_job_returns_404(self):
        r = self.client.post("/v1/reconstruct/jobs/recon-nope/cancel", headers=self.auth_headers)
        self.assertEqual(r.status_code, 404)

    def test_cancel_requires_auth(self):
        r = self.client.post("/v1/reconstruct/jobs/recon-x/cancel")
        self.assertEqual(r.status_code, 401)


if __name__ == "__main__":
    unittest.main()
