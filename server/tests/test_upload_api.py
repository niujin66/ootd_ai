"""Tests for user-uploaded GLB garments, avatars, listing persons, and deletion."""

import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_asset_validation import make_valid_package, valid_manifest, write_minimal_glb  # noqa: E402

import db  # noqa: E402
from app import create_app  # noqa: E402
from importer import import_package  # noqa: E402


class UploadApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db_path = self.root / "test.db"
        self.assets_root = self.root / "assets"
        self.app = create_app(
            db_path=self.db_path, assets_root=self.assets_root, token="secret-token"
        )
        self.client = TestClient(self.app)
        self.auth_headers = {"Authorization": "Bearer secret-token"}
        self.conn = db.connect(self.db_path)
        db.init_db(self.conn)

        package = self.root / "package-v1"
        package.mkdir()
        manifest = valid_manifest()
        manifest["catalog_version"] = "v1"
        make_valid_package(package, manifests=manifest)
        import_package(self.conn, package, self.assets_root)

        self.glb_path = self.root / "sample.glb"
        write_minimal_glb(self.glb_path)
        self.sample_glb = self.glb_path.read_bytes()

    def tearDown(self):
        self.conn.close()
        self.temp.cleanup()

    def test_upload_requires_bearer_token(self):
        resp = self.client.post(
            "/v1/assets/upload",
            params={
                "person_id": "person-001",
                "asset_type": "garment",
                "display_name": "我的卫衣",
                "slot": "outerwear",
            },
            content=self.sample_glb,
        )
        self.assertEqual(resp.status_code, 401)

    def test_upload_invalid_bytes_returns_422(self):
        resp = self.client.post(
            "/v1/assets/upload",
            params={
                "person_id": "person-001",
                "asset_type": "garment",
                "display_name": "坏文件",
                "slot": "inner_top",
            },
            headers=self.auth_headers,
            content=b"not-a-glb-file-at-all-bytes",
        )
        self.assertEqual(resp.status_code, 422)

    def test_upload_custom_garment_publishes_and_downloads(self):
        resp = self.client.post(
            "/v1/assets/upload",
            params={
                "person_id": "person-001",
                "asset_type": "garment",
                "display_name": "自制条纹短袖",
                "slot": "inner_top",
                "tags": "custom,stripe",
            },
            headers=self.auth_headers,
            content=self.sample_glb,
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["asset_type"], "garment")
        new_id = body["asset_id"]
        asset_url = body["asset_url"]
        cat = body["catalog"]
        self.assertEqual(cat["catalog_version"], body["catalog_version"])
        self.assertEqual(len(cat["assets"]), 4)
        dl = self.client.get(asset_url, headers=self.auth_headers)
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(dl.content, self.sample_glb)

    def test_upload_custom_person_replaces_avatar_and_preserves_garments(self):
        resp = self.client.post(
            "/v1/assets/upload",
            params={
                "person_id": "person-001",
                "asset_type": "person",
                "display_name": "我的三维分身",
            },
            headers=self.auth_headers,
            content=self.sample_glb,
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["asset_id"], "person-001")
        assets = body["catalog"]["assets"]
        garments = [a for a in assets if a["asset_type"] == "garment"]
        self.assertEqual(len(garments), 2)

        persons_resp = self.client.get("/v1/persons", headers=self.auth_headers)
        self.assertEqual(persons_resp.status_code, 200)
        self.assertEqual(len(persons_resp.json()["persons"]), 1)
        self.assertEqual(persons_resp.json()["persons"][0]["garment_count"], 2)

    def test_delete_published_garment(self):
        up = self.client.post(
            "/v1/assets/upload",
            params={
                "person_id": "person-001",
                "asset_type": "garment",
                "display_name": "临时外套",
                "slot": "outerwear",
            },
            headers=self.auth_headers,
            content=self.sample_glb,
        ).json()
        aid = up["asset_id"]

        del_resp = self.client.delete(
            f"/v1/assets/person-001/{aid}", headers=self.auth_headers
        )
        self.assertEqual(del_resp.status_code, 200)
        remaining_ids = [a["asset_id"] for a in del_resp.json()["catalog"]["assets"]]
        self.assertNotIn(aid, remaining_ids)

        person_del = self.client.delete(
            "/v1/assets/person-001/person-001", headers=self.auth_headers
        )
        self.assertEqual(person_del.status_code, 422)
