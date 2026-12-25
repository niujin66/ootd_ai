"""Server API tests for cached /v1/garments/adapt and multi-size adaptation matrix."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

SERVER_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = SERVER_DIR.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))
TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

import db
from app import create_app
from importer import publish_uploaded_asset
from test_v2_body_generation import _build_two_mesh_avatar_glb


class TestAdaptationApi(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.db_path = self.root / "ootd.db"
        self.assets_root = self.root / "assets"
        self.jobs_root = self.root / "jobs"
        self.base_glb = self.root / "base.glb"
        self.glb_bytes = _build_two_mesh_avatar_glb()
        self.base_glb.write_bytes(self.glb_bytes)
        self.headers = {"Authorization": "Bearer tok-adapt"}

        self.app = create_app(
            db_path=self.db_path,
            assets_root=self.assets_root,
            jobs_root=self.jobs_root,
            token="tok-adapt",
            base_body_glb=self.base_glb,
        )
        self.client = TestClient(self.app)

        self.client.post("/v1/merchants", headers=self.headers, json={"merchant_id": "shop-x", "shop_name": "测试店"})
        self.client.post(
            "/v1/persons/generate-body",
            headers=self.headers,
            json={"person_id": "person-001", "height_cm": 170, "weight_kg": 62, "chest_cm": 90, "waist_cm": 74, "hip_cm": 92},
        )
        conn = db.connect(self.db_path)
        try:
            pub = publish_uploaded_asset(
                conn, self.assets_root, person_id="person-001", asset_type="garment",
                glb_bytes=self.glb_bytes, display_name="卫衣", slot="outerwear",
                asset_id="outer-x", catalog_source="merchant",
            )
            self.ver = pub["catalog_version"]
        finally:
            conn.close()

        self.client.post(
            "/v1/merchant/products",
            headers=self.headers,
            json={
                "product_id": "sku-outer-x",
                "merchant_id": "shop-x",
                "person_id": "person-001",
                "catalog_version": self.ver,
                "asset_id": "outer-x",
                "listing_status": "published",
                "size_chart": {
                    "S": {"chest_cm": 100, "shoulder_cm": 45, "length_cm": 65},
                    "M": {"chest_cm": 108, "shoulder_cm": 48, "length_cm": 69},
                    "L": {"chest_cm": 116, "shoulder_cm": 51, "length_cm": 73},
                },
            },
        )

    def tearDown(self):
        self._tmp.cleanup()

    def test_adapt_endpoint_generates_caches_and_serves_glb(self):
        payload = {
            "product_id": "sku-outer-x",
            "size": "L",
            "person_id": "person-001",
        }
        r1 = self.client.post("/v1/garments/adapt", headers=self.headers, json=payload)
        self.assertEqual(r1.status_code, 200, r1.text)
        d1 = r1.json()
        self.assertFalse(d1["cached"])
        self.assertIn("report", d1)
        self.assertIn("disclaimer", d1)

        # Second call hits disk cache
        r2 = self.client.post("/v1/garments/adapt", headers=self.headers, json=payload)
        self.assertEqual(r2.status_code, 200)
        self.assertTrue(r2.json()["cached"])
        self.assertEqual(r2.json()["cache_key"], d1["cache_key"])

        # Download adapted GLB
        dl = self.client.get(d1["adapted_asset_url"], headers=self.headers)
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(dl.content[:4], b"glTF")

    def test_adapt_invalid_size_returns_422_and_bad_cache_key_400(self):
        r_bad = self.client.post("/v1/garments/adapt", headers=self.headers, json={"product_id": "sku-outer-x", "size": "5XL"})
        self.assertEqual(r_bad.status_code, 422)
        r_key = self.client.get("/v1/garments/adapted/not-valid-key", headers=self.headers)
        self.assertEqual(r_key.status_code, 400)


if __name__ == "__main__":
    unittest.main()
