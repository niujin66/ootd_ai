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


def _make_person_package(
    root: Path,
    person_id: str,
    catalog_version: str,
    *,
    display_name: str | None = None,
    height_cm: float = 168.0,
    weight_kg: float = 60.0,
    garment_prefix: str = "top",
    source_tag: str = "synthetic",
):
    """Write a minimal valid 1-person + 2-garment package for the given person."""
    person_file = f"{person_id}.glb"
    g1_id = f"{garment_prefix}-001"
    g2_id = f"{garment_prefix}-002"
    manifest = valid_manifest(assets=[
        {"asset_type": "person", "asset_id": person_id, "relative_file": person_file, "source": source_tag},
        {"asset_type": "garment", "asset_id": g1_id, "relative_file": f"{g1_id}.glb",
         "source": f"{source_tag}-g1", "display_name": f"{person_id} 白色短袖", "tags": ["white", "casual"], "available": True},
        {"asset_type": "garment", "asset_id": g2_id, "relative_file": f"{g2_id}.glb",
         "source": f"{source_tag}-g2", "display_name": f"{person_id} 深色短袖", "tags": ["dark", "casual"], "available": True},
    ])
    manifest["person_id"] = person_id
    manifest["catalog_version"] = catalog_version
    if display_name:
        manifest["person_display_name"] = display_name
    manifest["body_measurements"] = {"measured": {"height_cm": height_cm, "weight_kg": weight_kg}}
    files = {
        person_file: write_minimal_glb(root / person_file),
        f"{g1_id}.glb": write_minimal_glb(root / f"{g1_id}.glb", scale=0.6),
        f"{g2_id}.glb": write_minimal_glb(root / f"{g2_id}.glb", scale=0.6),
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
        _make_person_package(
            pkg1,
            "person-001",
            "v1",
            display_name="标准模特 A",
            height_cm=168.0,
            weight_kg=60.0,
            garment_prefix="p1top",
            source_tag="2dgs-v5",
        )
        import_package(self.conn, pkg1, self.assets_root)

        pkg2 = self.root / "pkg2"
        pkg2.mkdir()
        _, files2 = _make_person_package(
            pkg2,
            "person-002",
            "v2",
            display_name="高挑模特 B",
            height_cm=178.5,
            weight_kg=68.5,
            garment_prefix="p2top",
            source_tag="smplx-fit",
        )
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
        persons = {p["person_id"]: p for p in r.json()["persons"]}
        self.assertEqual(set(persons.keys()), {"person-001", "person-002"})
        self.assertEqual(persons["person-001"]["display_name"], "标准模特 A")
        self.assertEqual(persons["person-002"]["display_name"], "高挑模特 B")
        self.assertEqual(persons["person-002"]["body_measurements"]["measured"]["height_cm"], 178.5)
        self.assertEqual(persons["person-002"]["person_source"], "smplx-fit")

    def test_catalog_isolated_per_person(self):
        c1 = self.client.get("/v1/catalog?person_id=person-001", headers=self.h).json()
        self.assertEqual(c1["person_id"], "person-001")
        self.assertEqual(c1["display_name"], "标准模特 A")
        self.assertEqual(c1["catalog_version"], "v1")
        self.assertEqual(c1["body_measurements"]["measured"]["height_cm"], 168.0)
        self.assertEqual({a["asset_id"] for a in c1["assets"]}, {"person-001", "p1top-001", "p1top-002"})
        self.assertTrue(all(a.get("source") for a in c1["assets"]))

        c2 = self.client.get("/v1/catalog?person_id=person-002", headers=self.h).json()
        self.assertEqual(c2["person_id"], "person-002")
        self.assertEqual(c2["display_name"], "高挑模特 B")
        self.assertEqual(c2["catalog_version"], "v2")
        self.assertEqual(c2["body_measurements"]["measured"]["height_cm"], 178.5)
        self.assertEqual({a["asset_id"] for a in c2["assets"]}, {"person-002", "p2top-001", "p2top-002"})
        self.assertEqual(next(a for a in c2["assets"] if a["asset_id"] == "p2top-001")["source"], "smplx-fit-g1")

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
