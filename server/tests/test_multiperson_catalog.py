"""Multi-person catalog / API isolation regression tests.

Verifies that two different persons can be imported into the same database and
that /v1/persons, /v1/catalog, /v1/assets and /v1/recommendations stay isolated
per person (no cross-person leakage).  Uses tiny synthetic GLB fixtures so the
test is fast and does not depend on the large Git-LFS assets.
"""

import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_asset_validation import build_package, valid_manifest, write_minimal_glb  # noqa: E402

import db  # noqa: E402
from app import create_app  # noqa: E402
from importer import import_package  # noqa: E402


def _make_person_package(root: Path, person_id: str, catalog_version: str):
    """Write a minimal valid 1-person + 2-garment package for the given person."""
    person_file = f"{person_id}.glb"
    manifest = valid_manifest(assets=[
        {"asset_type": "person", "asset_id": person_id, "relative_file": person_file, "source": "synthetic"},
        {"asset_type": "garment", "asset_id": "top-001", "relative_file": "top-001.glb",
         "source": "synthetic", "display_name": "白色短袖", "tags": ["white", "casual"], "available": True},
        {"asset_type": "garment", "asset_id": "top-002", "relative_file": "top-002.glb",
         "source": "synthetic", "display_name": "深色短袖", "tags": ["dark", "casual"], "available": True},
    ])
    manifest["person_id"] = person_id
    manifest["catalog_version"] = catalog_version
    files = {
        person_file: write_minimal_glb(root / person_file),
        "top-001.glb": write_minimal_glb(root / "top-001.glb", scale=0.6),
        "top-002.glb": write_minimal_glb(root / "top-002.glb", scale=0.6),
    }
    build_package(root, manifest, files)
    return manifest, files


class MultiPersonCatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db_path = self.root / "test.db"
        self.assets_root = self.root / "assets"
        self.jobs_root = self.root / "jobs"

        self.conn = db.connect(self.db_path)
        db.init_db(self.conn)

        pkg1 = self.root / "pkg1"
        pkg1.mkdir()
        _make_person_package(pkg1, "person-001", "v1")
        import_package(self.conn, pkg1, self.assets_root)

        pkg2 = self.root / "pkg2"
        pkg2.mkdir()
        _, files2 = _make_person_package(pkg2, "person-002", "v2")
        self.person2_bytes = files2["person-002.glb"]
        import_package(self.conn, pkg2, self.assets_root)

        self.app = create_app(
            db_path=self.db_path,
            assets_root=self.assets_root,
            jobs_root=self.jobs_root,
            token="secret-token",
        )
        self.client = TestClient(self.app)
        self.h = {"Authorization": "Bearer secret-token"}

    def tearDown(self):
        self.conn.close()
        self.temp.cleanup()

    def test_persons_lists_both(self):
        r = self.client.get("/v1/persons", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        persons = r.json()["persons"]
        ids = {p["person_id"] if isinstance(p, dict) else p for p in persons}
        self.assertIn("person-001", ids)
        self.assertIn("person-002", ids)

    def test_catalog_isolated_per_person(self):
        c1 = self.client.get("/v1/catalog?person_id=person-001", headers=self.h).json()
        self.assertEqual(c1["person_id"], "person-001")
        self.assertEqual(c1["catalog_version"], "v1")
        self.assertEqual({a["asset_id"] for a in c1["assets"]}, {"person-001", "top-001", "top-002"})

        c2 = self.client.get("/v1/catalog?person_id=person-002", headers=self.h).json()
        self.assertEqual(c2["person_id"], "person-002")
        self.assertEqual(c2["catalog_version"], "v2")
        self.assertEqual({a["asset_id"] for a in c2["assets"]}, {"person-002", "top-001", "top-002"})

    def test_asset_download_isolated(self):
        r1 = self.client.get("/v1/assets/person-001/v1/person-001", headers=self.h)
        self.assertEqual(r1.status_code, 200, r1.text)
        r2 = self.client.get("/v1/assets/person-002/v2/person-002", headers=self.h)
        self.assertEqual(r2.status_code, 200, r2.text)
        self.assertEqual(r2.content, self.person2_bytes)
        # 用错误的目录版本下载应 404，证明版本/人物被正确隔离
        bad = self.client.get("/v1/assets/person-002/v1/person-002", headers=self.h)
        self.assertEqual(bad.status_code, 404)

    def test_recommendation_isolated_per_person(self):
        for pid, ver in (("person-001", "v1"), ("person-002", "v2")):
            cat = self.client.get(f"/v1/catalog?person_id={pid}", headers=self.h).json()
            cat_ids = {a["asset_id"] for a in cat["assets"] if a["asset_type"] == "garment"}
            body = {
                "request_id": f"req-{pid}",
                "person_id": pid,
                "catalog_version": ver,
                "scene": "上班",
                "preference": "深色",
            }
            r = self.client.post("/v1/recommendations", json=body, headers=self.h)
            self.assertEqual(r.status_code, 200, r.text)
            data = r.json()
            gid = data.get("garment_id")
            if gid is not None:  # 返回的必须属于该人物自己的目录，不能串到别人
                self.assertIn(gid, cat_ids, f"{pid} 推荐串到了别的目录: {gid}")


if __name__ == "__main__":
    unittest.main()
