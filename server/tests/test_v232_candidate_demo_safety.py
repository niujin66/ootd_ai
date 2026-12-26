"""Safety and functional regression tests for server/scripts/start_v232_candidate_demo.py."""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from fastapi.testclient import TestClient

SERVER_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = SERVER_DIR.parent
SCRIPTS_DIR = SERVER_DIR / "scripts"
for p in (str(SERVER_DIR), str(SCRIPTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import start_v232_candidate_demo as demo  # noqa: E402


def _dir_sha256(directory: Path) -> dict[str, str]:
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(directory.iterdir())
        if p.is_file()
    }


def _create_link_or_junction(link_path: Path, target_path: Path) -> bool:
    if os.name == "nt":
        proc = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link_path), str(target_path)],
            capture_output=True,
            text=True,
        )
        return proc.returncode == 0
    try:
        os.symlink(target_path, link_path, target_is_directory=True)
        return True
    except OSError:
        return False


class CandidateDemoSafetyTests(unittest.TestCase):
    def test_first_start_reuse_shares_health_no_token_leak_and_originals_intact(self):
        before_hashes = _dir_sha256(demo.EIGHT_SKU_DIR)
        secret_token = "tok-super-secret-demo-check-9988"
        saved_env = {
            k: os.environ.get(k)
            for k in ("OOTD_BODY_PRESETS_ROOT", "OOTD_AI_MODE", "OOTD_AUTH_TOKENS_JSON", "OOTD_ASSET_OVERLAY_LABEL")
        }
        try:
            with tempfile.TemporaryDirectory(prefix="ootd_demo_safety_") as td:
                work_root = demo.validate_and_prepare_work_root(Path(td) / "ws")
                marker = work_root / demo.WORKSPACE_MARKER_NAME
                self.assertTrue(marker.is_file())
                marker_data = json.loads(marker.read_text(encoding="utf-8"))
                self.assertEqual(marker_data["app"], demo.WORKSPACE_MARKER_APP)

                # First start
                buf1 = io.StringIO()
                with redirect_stdout(buf1):
                    app1 = demo.build_demo_app(
                        demo.DEFAULT_CAND_DIR,
                        work_root,
                        auth_token=secret_token,
                        auth_token_source="env:OOTD_DEMO_TOKEN",
                        host="127.0.0.1",
                        port=8019,
                    )
                self.assertNotIn(secret_token, buf1.getvalue())

                # Second start reusing the same marked demo workspace
                buf2 = io.StringIO()
                with redirect_stdout(buf2):
                    app2 = demo.build_demo_app(
                        demo.DEFAULT_CAND_DIR,
                        work_root,
                        auth_token=secret_token,
                        auth_token_source="env:OOTD_DEMO_TOKEN",
                        host="127.0.0.1",
                        port=8019,
                    )
                self.assertNotIn(secret_token, buf2.getvalue())

                with TestClient(app2) as client:
                    h = client.get("/v1/health")
                    self.assertEqual(h.status_code, 200)
                    h_json = h.json()
                    self.assertIn("v2.3.2-cand", str(h_json.get("asset_overlay", "")))

                    # Verify public shares 01, 02, 07, 08
                    for sid, expect_outer_status, expect_level in (
                        ("SHARE_01", 200, "none"),
                        ("SHARE_02", 409, "incompatible"),
                        ("SHARE_07", 200, "none"),
                        ("SHARE_08", 409, "incompatible"),
                    ):
                        sr = client.get(f"/v1/share/{sid}")
                        self.assertEqual(sr.status_code, 200, msg=f"{sid}: {sr.text}")
                        body = sr.json()
                        self.assertEqual(body.get("layer_conflict_level"), expect_level, msg=sid)
                        outer_id = "outer-001" if sid in ("SHARE_01", "SHARE_02") else "outer-002"
                        ar = client.get(f"/v1/share/{sid}/assets/{outer_id}")
                        self.assertEqual(ar.status_code, expect_outer_status, msg=f"{sid} {outer_id}: {ar.text}")
                        self.assertNotIn(secret_token, sr.text)

                # Confirm app1 object wasn't left referencing deleted files (smoke)
                self.assertIsNotNone(app1)
        finally:
            for k, v in saved_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

        after_hashes = _dir_sha256(demo.EIGHT_SKU_DIR)
        self.assertEqual(before_hashes, after_hashes)

    def test_refuses_directory_with_unrelated_files_without_deleting(self):
        with tempfile.TemporaryDirectory(prefix="ootd_demo_unrelated_") as td:
            target = Path(td)
            keep_file = target / "important_notes.txt"
            keep_file.write_text("do not delete me", encoding="utf-8")
            with self.assertRaises(ValueError):
                demo.validate_and_prepare_work_root(target)
            self.assertTrue(keep_file.is_file())
            self.assertEqual(keep_file.read_text(encoding="utf-8"), "do not delete me")

            # Even if a marker is present, unexpected entries must block cleanup
            (target / demo.WORKSPACE_MARKER_NAME).write_text(
                json.dumps({"app": demo.WORKSPACE_MARKER_APP, "schema_version": demo.WORKSPACE_MARKER_SCHEMA}),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                demo.validate_and_prepare_work_root(target)
            self.assertTrue(keep_file.is_file())

    def test_refuses_repo_root_and_protected_directories(self):
        for bad in (
            REPO_DIR,
            REPO_DIR.parent,
            demo.EIGHT_SKU_DIR,
            REPO_DIR / "shared-models",
            REPO_DIR / "server",
            REPO_DIR / "web",
            REPO_DIR / "outputs",
            REPO_DIR / "some-nested-demo-dir",
            Path.home(),
        ):
            with self.subTest(bad=str(bad)):
                with self.assertRaises(ValueError):
                    demo.validate_and_prepare_work_root(bad)

    def test_refuses_symlink_or_junction_work_dir(self):
        with tempfile.TemporaryDirectory(prefix="ootd_demo_junc_") as td:
            real_target = Path(td) / "real_target"
            real_target.mkdir()
            link_path = Path(td) / "linked_ws"
            if not _create_link_or_junction(link_path, real_target):
                self.skipTest("OS/permissions do not permit creating symlink/junction")
            try:
                with self.assertRaises(ValueError):
                    demo.validate_and_prepare_work_root(link_path)
            finally:
                if os.name == "nt":
                    subprocess.run(["cmd", "/c", "rmdir", str(link_path)], capture_output=True)
                elif link_path.is_symlink():
                    link_path.unlink()

    def test_default_temp_dir_is_marked(self):
        ws = demo.validate_and_prepare_work_root(None)
        try:
            self.assertTrue(ws.is_dir())
            self.assertTrue((ws / demo.WORKSPACE_MARKER_NAME).is_file())
        finally:
            if ws.exists():
                import shutil
                shutil.rmtree(ws)


if __name__ == "__main__":
    unittest.main()
