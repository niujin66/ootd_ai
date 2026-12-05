"""Tests for layered garment schema, DB migration, and multi-slot recommendations."""

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_asset_validation import write_minimal_glb  # noqa: E402

import db  # noqa: E402
from app import create_app  # noqa: E402
from asset_validation import validate_package  # noqa: E402
from importer import import_package  # noqa: E402
from recommender import validate_model_output  # noqa: E402


def _make_layered_package(root: Path, version: str = "layered-v1") -> Path:
    root.mkdir(parents=True, exist_ok=True)
    files = [
        ("person-001.glb", 1.75),
        ("top-001.glb", 0.6),
        ("bottom-001.glb", 0.9),
        ("outer-001.glb", 0.7),
    ]
    for fname, scale in files:
        write_minimal_glb(root / fname, scale=scale)
    manifest = {
        "schema_version": 1,
        "person_id": "person-001",
        "catalog_version": version,
        "pose_id": "apose-001",
        "body_measurements": {
            "height_cm": 175.0,
            "weight_kg": 65.0,
            "chest_cm": 94.0,
            "waist_cm": 78.0,
            "hip_cm": 94.0,
        },
        "assets": [
            {
                "asset_type": "person",
                "asset_id": "person-001",
                "relative_file": "person-001.glb",
                "source": "smplx-measurements",
            },
            {
                "asset_type": "garment",
                "asset_id": "top-001",
                "relative_file": "top-001.glb",
                "source": "layered-template",
                "display_name": "白色印花短袖",
                "tags": ["white", "casual"],
                "available": True,
                "slot": "inner_top",
                "layer": 1,
                "covers_slots": [],
            },
            {
                "asset_type": "garment",
                "asset_id": "bottom-001",
                "relative_file": "bottom-001.glb",
                "source": "layered-template",
                "display_name": "深蓝牛仔裤",
                "tags": ["dark", "casual"],
                "available": True,
                "slot": "bottom",
                "layer": 1,
                "covers_slots": [],
            },
            {
                "asset_type": "garment",
                "asset_id": "outer-001",
                "relative_file": "outer-001.glb",
                "source": "layered-template",
                "display_name": "藏青开衫夹克",
                "tags": ["dark", "jacket"],
                "available": True,
                "slot": "outerwear",
                "layer": 2,
                "covers_slots": ["inner_top"],
            },
        ],
    }
    (root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return root


class LayeredCatalogTests(unittest.TestCase):
    def test_validate_layered_package_and_reject_invalid_slot_layer(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = _make_layered_package(Path(tmp) / "ok")
            report = validate_package(pkg, expected_garments=3)
            self.assertTrue(report.ok, report.errors)
            self.assertEqual(report.warnings, [])

            bad_slot_pkg = _make_layered_package(Path(tmp) / "bad-slot")
            m = json.loads((bad_slot_pkg / "manifest.json").read_text(encoding="utf-8"))
            m["assets"][1]["slot"] = "hat"
            (bad_slot_pkg / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
            rep_bad_slot = validate_package(bad_slot_pkg, expected_garments=3)
            self.assertFalse(rep_bad_slot.ok)
            self.assertTrue(any("slot" in err for err in rep_bad_slot.errors))

            bad_layer_pkg = _make_layered_package(Path(tmp) / "bad-layer")
            m2 = json.loads((bad_layer_pkg / "manifest.json").read_text(encoding="utf-8"))
            m2["assets"][3]["layer"] = 9
            (bad_layer_pkg / "manifest.json").write_text(json.dumps(m2), encoding="utf-8")
            rep_bad_layer = validate_package(bad_layer_pkg, expected_garments=3)
            self.assertFalse(rep_bad_layer.ok)
            self.assertTrue(any("layer" in err for err in rep_bad_layer.errors))

    def test_legacy_db_migrates_missing_layered_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "legacy.db"
            conn = sqlite3.connect(str(db_path))
            conn.executescript(
                """
                CREATE TABLE catalog_versions (
                    person_id TEXT NOT NULL, catalog_version TEXT NOT NULL,
                    pose_id TEXT NOT NULL, content_digest TEXT NOT NULL,
                    storage_dir TEXT NOT NULL, published_at TEXT NOT NULL,
                    PRIMARY KEY (person_id, catalog_version)
                );
                CREATE TABLE assets (
                    person_id TEXT NOT NULL, catalog_version TEXT NOT NULL,
                    asset_id TEXT NOT NULL, asset_type TEXT NOT NULL,
                    relative_file TEXT NOT NULL, source TEXT NOT NULL,
                    display_name TEXT, tags TEXT NOT NULL DEFAULT '[]',
                    available INTEGER NOT NULL DEFAULT 0,
                    size_bytes INTEGER NOT NULL, sha256 TEXT NOT NULL,
                    PRIMARY KEY (person_id, catalog_version, asset_id)
                );
                """
            )
            conn.close()

            migrated = db.connect(db_path)
            db.init_db(migrated)
            cols = {row["name"] for row in migrated.execute("PRAGMA table_info(assets)").fetchall()}
            migrated.close()
            self.assertTrue({"slot", "layer", "covers_slots"}.issubset(cols))

    def test_import_catalog_and_layered_mock_recommend(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = root / "test.db"
            assets_root = root / "assets"
            pkg = _make_layered_package(root / "pkg")
            conn = db.connect(db_path)
            db.init_db(conn)
            import_package(conn, pkg, assets_root, expected_garments=3)
            conn.close()

            client = TestClient(create_app(db_path=db_path, assets_root=assets_root, token=None))
            cat = client.get("/v1/catalog", params={"person_id": "person-001"})
            self.assertEqual(cat.status_code, 200)
            by_id = {a["asset_id"]: a for a in cat.json()["assets"]}
            self.assertEqual(by_id["top-001"]["slot"], "inner_top")
            self.assertEqual(by_id["top-001"]["layer"], 1)
            self.assertEqual(by_id["bottom-001"]["slot"], "bottom")
            self.assertEqual(by_id["outer-001"]["slot"], "outerwear")
            self.assertEqual(by_id["outer-001"]["layer"], 2)
            self.assertEqual(by_id["outer-001"]["covers_slots"], ["inner_top"])

            rec_warm = client.post(
                "/v1/recommendations",
                json={
                    "request_id": "req-warm",
                    "person_id": "person-001",
                    "catalog_version": "layered-v1",
                    "scene": "下午上课",
                    "preference": "优先浅色",
                },
            )
            self.assertEqual(rec_warm.status_code, 200)
            self.assertEqual(rec_warm.json()["outfit_garment_ids"], ["bottom-001", "top-001"])

            rec_cold = client.post(
                "/v1/recommendations",
                json={
                    "request_id": "req-cold",
                    "person_id": "person-001",
                    "catalog_version": "layered-v1",
                    "scene": "秋风通勤有点冷",
                    "preference": "需要外套",
                },
            )
            self.assertEqual(rec_cold.status_code, 200)
            self.assertEqual(rec_cold.json()["garment_id"], "outer-001")
            self.assertEqual(
                rec_cold.json()["outfit_garment_ids"],
                ["bottom-001", "top-001", "outer-001"],
            )

    def test_validate_model_output_rejects_duplicate_slot_in_outfit(self):
        c_ids = {"top-001", "top-002", "outer-001"}
        c_slots = {"top-001": "inner_top", "top-002": "inner_top", "outer-001": "outerwear"}
        ok, res = validate_model_output(
            json.dumps(
                {
                    "garment_id": "outer-001",
                    "outfit_garment_ids": ["top-001", "top-002", "outer-001"],
                    "reason": "test",
                }
            ),
            c_ids,
            candidate_slots=c_slots,
        )
        self.assertFalse(ok)
        self.assertIn("同槽位", res["error"])
