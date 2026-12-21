from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

import db
from fastapi.testclient import TestClient
from reconstruct_jobs import MAX_VIDEO_UPLOAD_BYTES, validate_video_file
from recommender import enforce_deterministic_constraints


class TestWave01Hardening(unittest.TestCase):
    def test_sqlite_wal_and_foreign_keys_enabled(self):
        with tempfile.TemporaryDirectory() as td:
            conn = db.connect(Path(td) / "test.db")
            try:
                db.init_db(conn)
                mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
                fk = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
                timeout = conn.execute("PRAGMA busy_timeout;").fetchone()[0]
                self.assertEqual(str(mode).lower(), "wal")
                self.assertEqual(fk, 1)
                self.assertGreaterEqual(timeout, 5000)
            finally:
                conn.close()

    def test_validate_video_file_mp4_header(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "sample.tmp"
            p.write_bytes(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom")
            self.assertEqual(validate_video_file(p), ".mp4")

    def test_streaming_upload_413_cleans_up_temp_files(self):
        from app import create_app

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            jobs_root = root / "jobs"
            app = create_app(
                db_path=root / "ootd.db",
                assets_root=root / "assets",
                jobs_root=jobs_root,
                token="",
            )
            client = TestClient(app)
            resp = client.post(
                "/v1/reconstruct/jobs?mode=garment&person_id=person-001&display_name=oversize&slot=outerwear",
                content=b"\x00" * 16,
                headers={"content-length": str(MAX_VIDEO_UPLOAD_BYTES + 1024)},
            )
            self.assertEqual(resp.status_code, 413)
            uploads_dir = jobs_root / ".uploads"
            if uploads_dir.exists():
                self.assertEqual(list(uploads_dir.glob("*.tmp")), [])

    def test_ai_reason_regenerated_when_constraints_replace_item(self):
        candidates = [
            {
                "asset_id": "bottom-001",
                "display_name": "米白直筒工装裤",
                "tags": ["white", "cargo", "casual"],
                "slot": "bottom",
                "layer": 1,
                "covers_slots": [],
            },
            {
                "asset_id": "bottom-002",
                "display_name": "深蓝直筒牛仔裤",
                "tags": ["dark", "blue", "jeans", "casual"],
                "slot": "bottom",
                "layer": 1,
                "covers_slots": [],
            },
        ]
        raw_llm = {
            "status": "ok",
            "garment_id": "bottom-002",
            "outfit_garment_ids": ["bottom-002"],
            "reason": "推荐深蓝直筒牛仔裤，百搭耐穿",
        }
        out = enforce_deterministic_constraints(
            raw_llm, scene="日常休闲", preference="优先浅色米白", candidates=candidates
        )
        self.assertEqual(out["outfit_garment_ids"], ["bottom-001"])
        self.assertTrue(out["reason_adjusted"])
        self.assertIn("米白直筒工装裤", out["reason"])
        self.assertNotIn("深蓝直筒牛仔裤", out["reason"])

    def test_ai_reason_preserved_when_no_replacement(self):
        candidates = [
            {
                "asset_id": "bottom-001",
                "display_name": "米白直筒工装裤",
                "tags": ["white", "cargo", "casual"],
                "slot": "bottom",
                "layer": 1,
                "covers_slots": [],
            }
        ]
        raw_llm = {
            "status": "ok",
            "garment_id": "bottom-001",
            "outfit_garment_ids": ["bottom-001"],
            "reason": "米白直筒工装裤色调清爽",
        }
        out = enforce_deterministic_constraints(
            raw_llm, scene="日常", preference="浅色", candidates=candidates
        )
        self.assertFalse(out["reason_adjusted"])
        self.assertEqual(out["reason"], "米白直筒工装裤色调清爽")


if __name__ == "__main__":
    unittest.main()
