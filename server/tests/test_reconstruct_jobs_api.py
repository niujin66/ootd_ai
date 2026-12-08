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

    def test_bottom_garment_slot_rejected_with_422(self):
        resp = self.client.post(
            "/v1/reconstruct/jobs?mode=garment&person_id=person-001&display_name=工装裤&slot=bottom",
            headers=self.auth_headers,
            content=self.fake_mp4,
        )
        self.assertEqual(resp.status_code, 422)
        self.assertIn("下装", resp.json()["error"]["message"])

    def test_head_graft_rejects_missing_person_body_without_person001_fallback(self):
        # 仅存在 person-001，提交 person-002 头部重建必须 422 拒绝，禁止回退 person-001
        resp = self.client.post(
            "/v1/reconstruct/jobs?mode=head&person_id=person-002&display_name=二号真人头",
            headers=self.auth_headers,
            content=self.fake_mp4,
        )
        self.assertEqual(resp.status_code, 422)
        self.assertIn("person-002", resp.json()["error"]["message"])

        # 为 person-002 导入身体资产后，再提交 person-002 head 任务应成功发布到 person-002
        pkg2 = self.root / "package-p2"
        pkg2.mkdir()
        m2 = valid_manifest()
        m2["person_id"] = "person-002"
        m2["catalog_version"] = "p2-v1"
        m2["assets"][0]["asset_id"] = "person-002"
        m2["assets"][0]["relative_file"] = "person-002.glb"
        make_valid_package(pkg2, manifests=m2)
        write_minimal_glb(pkg2 / "person-002.glb")
        (pkg2 / "person-001.glb").unlink(missing_ok=True)
        import_package(self.conn, pkg2, self.assets_root)

        ok_resp = self.client.post(
            "/v1/reconstruct/jobs?mode=head&person_id=person-002&display_name=二号新头",
            headers=self.auth_headers,
            content=self.fake_mp4,
        )
        self.assertEqual(ok_resp.status_code, 200, ok_resp.text)
        final = self._wait(ok_resp.json()["job_id"])
        self.assertEqual(final["status"], "succeeded")
        self.assertEqual(final["published_asset_id"], "person-002")

    def test_cancel_during_atomic_publish_returns_409_conflict(self):
        import reconstruct_jobs as rj

        entered_pub = threading.Event()
        release_pub = threading.Event()

        def blocking_publish(*args, **kwargs):
            entered_pub.set()
            release_pub.wait(5)
            from importer import publish_uploaded_asset
            return publish_uploaded_asset(*args, **kwargs)

        jobs_dir = self.root / "jobsPubRace"
        cfg = rj.ReconstructConfig.from_env(jobs_dir)
        mgr = rj.ReconstructJobManager(
            db_path=self.db_path,
            assets_root=self.assets_root,
            jobs_root=jobs_dir,
            runner=lambda job, vp, prog: self.minimal_glb,
            config=cfg,
            publish_fn=blocking_publish,
        )
        sub = mgr.submit_job(
            video_bytes=self.fake_mp4,
            mode="garment",
            person_id="person-001",
            display_name="原子发布竞争测试",
            slot="outerwear",
        )
        jid = sub["job_id"]
        self.assertTrue(entered_pub.wait(5), "应进入发布阶段")
        with self.assertRaises(rj.CancelConflictError):
            mgr.cancel_job(jid)
        release_pub.set()
        for _ in range(60):
            cur = mgr.get_job(jid)
            if cur["status"] in ("succeeded", "failed", "cancelled"):
                break
            time.sleep(0.05)
        self.assertEqual(cur["status"], "succeeded")
        self.assertIsNotNone(cur["published_asset_id"])

    def test_cancel_running_subprocess_tree_and_cleanup_work_dir_and_ttl(self):
        import os
        import reconstruct_jobs as rj

        jobs_dir = self.root / "jobsProcTree"
        ascii_work = self.root / "ascii_work"
        old_val = os.environ.get("OOTD_RECON_ASCII_ROOT")
        os.environ["OOTD_RECON_ASCII_ROOT"] = str(ascii_work)
        try:
            cfg = rj.ReconstructConfig.from_env(jobs_dir)
            child_pid_file = self.root / "grandchild_pid.txt"
            started = threading.Event()

            script = (
                "import subprocess, sys, time, pathlib\n"
                f"p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
                f"pathlib.Path(r'{child_pid_file}').write_text(str(p.pid), encoding='utf-8')\n"
                "print('[Done]', flush=True)\n"
                "time.sleep(60)\n"
            )

            mgr_holder: dict[str, rj.ReconstructJobManager] = {}

            def proc_runner(job, vp, prog):
                started.set()
                wdir = rj._pick_ascii_workdir(job.job_id, cfg, jobs_dir / job.job_id)
                mgr_holder["mgr"]._stream_command(
                    [sys.executable, "-c", script],
                    os.environ.copy(),
                    wdir,
                    wdir / "test.log",
                    prog,
                    job.job_id,
                )
                return self.minimal_glb

            mgr = rj.ReconstructJobManager(
                db_path=self.db_path,
                assets_root=self.assets_root,
                jobs_root=jobs_dir,
                runner=proc_runner,
                config=cfg,
            )
            mgr_holder["mgr"] = mgr

            sub = mgr.submit_job(
                video_bytes=self.fake_mp4,
                mode="garment",
                person_id="person-001",
                display_name="子进程树取消测试",
                slot="inner_top",
            )
            jid = sub["job_id"]
            self.assertTrue(started.wait(5))
            for _ in range(60):
                if child_pid_file.is_file():
                    break
                time.sleep(0.05)
            self.assertTrue(child_pid_file.is_file(), "孙进程应已启动并写入 PID")
            grandchild_pid = int(child_pid_file.read_text(encoding="utf-8").strip())

            mgr.cancel_job(jid)
            for _ in range(80):
                cur = mgr.get_job(jid)
                if cur["status"] in ("succeeded", "failed", "cancelled"):
                    break
                time.sleep(0.05)
            self.assertEqual(cur["status"], "cancelled")
            # 临时 work_dir 必须被彻底清理，且原始视频在取消后被删除
            self.assertFalse((ascii_work / jid).exists())
            self.assertEqual(list((jobs_dir / jid).glob("input.*")), [])

            # 验证孙进程不再存活
            time.sleep(0.2)
            if os.name == "nt":
                res = os.popen(f'tasklist /FI "PID eq {grandchild_pid}" /NH').read()
                self.assertNotIn(str(grandchild_pid), res, "取消后子进程树中的孙进程必须被终止")

            # 测试成功任务临时目录清理与 TTL 原始视频自动回收
            cfg2 = rj.ReconstructConfig(
                python_exe=cfg.python_exe,
                two_dgs_root=cfg.two_dgs_root,
                gs_site_packages=cfg.gs_site_packages,
                hf_home=cfg.hf_home,
                torch_home=cfg.torch_home,
                ascii_work_root=str(ascii_work),
                raw_video_ttl_seconds=10,
            )
            mgr2 = rj.ReconstructJobManager(
                db_path=self.db_path,
                assets_root=self.assets_root,
                jobs_root=self.root / "jobsTTL",
                runner=lambda job, vp, prog: self.minimal_glb,
                config=cfg2,
            )
            s2 = mgr2.submit_job(
                video_bytes=self.fake_mp4,
                mode="garment",
                person_id="person-001",
                display_name="TTL 测试",
                slot="outerwear",
            )
            jid2 = s2["job_id"]
            for _ in range(60):
                if mgr2.get_job(jid2)["status"] == "succeeded":
                    break
                time.sleep(0.05)
            self.assertFalse((ascii_work / jid2).exists())
            raw_v = list((self.root / "jobsTTL" / jid2).glob("input.*"))
            self.assertEqual(len(raw_v), 1)
            # 模拟超过 TTL 10 秒
            removed = mgr2.purge_expired_videos(now_ts=time.time() + 100.0)
            self.assertEqual(removed, 1)
            self.assertFalse(raw_v[0].exists())
        finally:
            if old_val is None:
                os.environ.pop("OOTD_RECON_ASCII_ROOT", None)
            else:
                os.environ["OOTD_RECON_ASCII_ROOT"] = old_val

    def test_upload_and_video_size_limit_returns_413_without_hardcoded_paths(self):
        import app as app_mod
        import reconstruct_jobs as rj

        txt = (Path(rj.__file__)).read_text(encoding="utf-8")
        self.assertNotIn(r"C:\Users\\", txt)
        self.assertNotIn(r"D:\gsscan", txt)

        # 未注入 fake runner 且缺少 OOTD_2DGS_ROOT 时必须提前报错 503
        real_app = create_app(
            db_path=self.db_path,
            assets_root=self.assets_root,
            jobs_root=self.root / "jobsRealNoGpu",
            token="secret-token",
            reconstruct_runner=None,
        )
        real_client = TestClient(real_app)
        old_2dgs = rj.os.environ.pop("OOTD_2DGS_ROOT", None)
        old_skip = rj.os.environ.pop("OOTD_RECON_SKIP_GPU_PREFLIGHT", None)
        try:
            no_gpu_resp = real_client.post(
                "/v1/reconstruct/jobs?mode=garment&person_id=person-001&display_name=缺GPU测试&slot=outerwear",
                headers=self.auth_headers,
                content=self.fake_mp4,
            )
            self.assertEqual(no_gpu_resp.status_code, 503)
        finally:
            if old_2dgs is not None:
                rj.os.environ["OOTD_2DGS_ROOT"] = old_2dgs
            if old_skip is not None:
                rj.os.environ["OOTD_RECON_SKIP_GPU_PREFLIGHT"] = old_skip

        # 验证 /v1/assets/upload 和 /v1/reconstruct/jobs 流式与 Content-Length 拦截 (413)
        orig_glb_max = app_mod.MAX_UPLOAD_GLB_BYTES
        orig_vid_max = app_mod.MAX_VIDEO_UPLOAD_BYTES
        try:
            app_mod.MAX_UPLOAD_GLB_BYTES = 128
            app_mod.MAX_VIDEO_UPLOAD_BYTES = 128
            over_glb = self.client.post(
                "/v1/assets/upload?person_id=person-001&asset_type=garment&display_name=超大GLB&slot=inner_top",
                headers=self.auth_headers,
                content=b"glTF" + b"\x00" * 512,
            )
            self.assertEqual(over_glb.status_code, 413)

            over_vid = self.client.post(
                "/v1/reconstruct/jobs?mode=garment&person_id=person-001&display_name=超大视频&slot=outerwear",
                headers=self.auth_headers,
                content=self.fake_mp4 + b"\x00" * 512,
            )
            self.assertEqual(over_vid.status_code, 413)
        finally:
            app_mod.MAX_UPLOAD_GLB_BYTES = orig_glb_max
            app_mod.MAX_VIDEO_UPLOAD_BYTES = orig_vid_max


if __name__ == "__main__":
    unittest.main()
