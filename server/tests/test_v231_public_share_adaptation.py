"""V2.3.1 Task 4 tests: public share independent adaptation & fail-closed fallback."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

SERVER_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = SERVER_DIR.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

import app as app_mod  # noqa: E402
import db  # noqa: E402
from importer import import_package  # noqa: E402
from seed_v2_catalog import seed_v2_catalog  # noqa: E402

EIGHT_SKU_DIR = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"
PRESETS_ROOT = REPO_DIR / "shared-models" / "body-presets"


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class TestV231PublicShareAdaptation(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ootd_v231_share_")
        root = Path(self._tmp.name)
        self.db_path = root / "test.db"
        self.assets_root = root / "assets"
        self.jobs_root = root / "jobs"
        conn = db.connect(self.db_path)
        db.init_db(conn)
        import_package(conn, EIGHT_SKU_DIR, self.assets_root, expected_garments=8)
        seed_v2_catalog(conn)
        conn.close()
        self.env_patch = mock.patch.dict(
            os.environ,
            {
                "OOTD_BODY_PRESETS_ROOT": str(PRESETS_ROOT),
                "OOTD_AI_MODE": "mock",
                "OOTD_AUTH_TOKENS_JSON": json.dumps(
                    {
                        "tok-c1": {"principal_id": "user-c1", "role": "consumer"},
                        "tok-m1": {"principal_id": "m-1", "role": "merchant", "merchant_id": "merchant-csu-atelier"},
                    }
                ),
            },
            clear=False,
        )
        self.env_patch.start()
        self.client = TestClient(
            app_mod.create_app(
                db_path=self.db_path,
                assets_root=self.assets_root,
                jobs_root=self.jobs_root,
            )
        )
        self.h_c1 = {"Authorization": "Bearer tok-c1"}
        self.h_m1 = {"Authorization": "Bearer tok-m1"}

    def tearDown(self) -> None:
        self.env_patch.stop()
        self._tmp.cleanup()

    def test_public_share_adapts_independently_and_enforces_lifecycle(self):
        raw_top2 = (EIGHT_SKU_DIR / "top-002.glb").read_bytes()
        raw_top2_sha = _sha(raw_top2)

        r_create = self.client.post(
            "/v1/share/outfits",
            headers=self.h_c1,
            json={
                "person_id": "person-001",
                "catalog_version": "ecommerce-v2-8sku",
                "garment_ids": ["outer-001", "top-002", "bottom-001"],
                "garment_sizes": {"top-002": "L", "bottom-001": "M", "outer-001": "L"},
                "title": "公共分享适配验收",
            },
        )
        self.assertEqual(r_create.status_code, 201, r_create.text)
        sid = r_create.json()["share_id"]

        # Unauthenticated read
        r_pub = self.client.get(f"/v1/share/{sid}")
        self.assertEqual(r_pub.status_code, 200, r_pub.text)
        low = r_pub.text.lower()
        for forbidden in ("tok-c1", "user-c1", "_garment_sizes", "_product_snapshots", "_owner_principal_id", "body_measurements"):
            self.assertNotIn(forbidden, low)

        data = r_pub.json()
        # Ordered inner_top -> bottom -> outerwear
        self.assertEqual([g["slot"] for g in data["garments"]], ["inner_top", "bottom", "outerwear"])
        top2 = data["garments"][0]
        self.assertTrue(top2["adapted"])
        self.assertEqual(top2["adaptation_status"], "public_preset_adapted")
        self.assertEqual(top2["size"], "L")
        self.assertEqual(top2["product_id"], "sku-top-002")
        self.assertEqual(top2["preset_id"], "preset-m")
        self.assertNotEqual(top2["sha256"], raw_top2_sha, "公开分享不得直接下发未适配原始 top-002.glb")

        # Download without auth matches declared adapted sha256
        dl_top2 = self.client.get(top2["asset_url"])
        self.assertEqual(dl_top2.status_code, 200)
        self.assertEqual(_sha(dl_top2.content), top2["sha256"])
        self.assertNotEqual(_sha(dl_top2.content), raw_top2_sha)

        # Public body works without auth
        self.assertEqual(self.client.get(f"/v1/share/{sid}/body").status_code, 200)

        # Take top-002 offline -> excluded & asset download returns 404
        r_off = self.client.patch(
            "/v1/merchant/products/sku-top-002",
            headers=self.h_m1,
            json={"listing_status": "offline"},
        )
        # Try admin or urban-craft if top-002 belongs to other merchant
        if r_off.status_code == 403:
            conn = db.connect(self.db_path)
            conn.execute("UPDATE merchant_products SET listing_status='offline' WHERE product_id='sku-top-002'")
            conn.close()
        r_pub2 = self.client.get(f"/v1/share/{sid}")
        self.assertEqual(r_pub2.status_code, 200)
        self.assertTrue(any(u["asset_id"] == "top-002" for u in r_pub2.json()["unavailable_garments"]))
        self.assertEqual(self.client.get(f"/v1/share/{sid}/assets/top-002").status_code, 404)

        # Invalid share ID -> 404
        self.assertEqual(self.client.get("/v1/share/nonexistent00").status_code, 404)

        # Revoke share -> all 3 endpoints return 404
        self.assertEqual(self.client.delete(f"/v1/share/{sid}", headers=self.h_c1).status_code, 200)
        self.assertEqual(self.client.get(f"/v1/share/{sid}").status_code, 404)
        self.assertEqual(self.client.get(f"/v1/share/{sid}/body").status_code, 404)
        self.assertEqual(self.client.get(f"/v1/share/{sid}/assets/bottom-001").status_code, 404)

    def test_public_share_adaptation_failure_blocks_unadapted_fallback(self):
        r_create = self.client.post(
            "/v1/share/outfits",
            headers=self.h_c1,
            json={
                "person_id": "person-001",
                "catalog_version": "ecommerce-v2-8sku",
                "garment_ids": ["top-002"],
                "title": "失败阻断测试",
            },
        )
        sid = r_create.json()["share_id"]
        with mock.patch.object(app_mod, "adapt_and_cache", side_effect=RuntimeError("boom")):
            r_pub = self.client.get(f"/v1/share/{sid}")
            self.assertEqual(r_pub.status_code, 200)
            self.assertEqual(r_pub.json()["garments"], [])
            self.assertEqual(len(r_pub.json()["unavailable_garments"]), 1)
            r_dl = self.client.get(f"/v1/share/{sid}/assets/top-002")
            self.assertEqual(r_dl.status_code, 409)


if __name__ == "__main__":
    unittest.main()
