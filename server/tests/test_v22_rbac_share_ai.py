"""V2.2 RBAC (T19), Public Share privacy/lifecycle (T18), and AI Guide rules/degrade (T20) tests."""

from __future__ import annotations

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

import app as app_module  # noqa: E402
import db  # noqa: E402
from importer import import_package  # noqa: E402
from seed_v2_catalog import seed_v2_catalog  # noqa: E402

EIGHT_SKU_DIR = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"


class TestV22RbacShareAi(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ootd_v22_rbac_")
        root = Path(self._tmp.name)
        self.db_path = root / "test.db"
        self.assets_root = root / "assets"
        self.jobs_root = root / "jobs"
        conn = db.connect(self.db_path)
        db.init_db(conn)
        import_package(conn, EIGHT_SKU_DIR, self.assets_root, expected_garments=8)
        seed_v2_catalog(conn)
        conn.close()

        self.tokens = {
            "tok-m1": {"role": "merchant", "principal_id": "m1", "merchant_id": "merchant-csu-atelier"},
            "tok-m2": {"role": "merchant", "principal_id": "m2", "merchant_id": "merchant-urban-craft"},
            "tok-c1": {"role": "consumer", "principal_id": "consumer-1"},
            "tok-c2": {"role": "consumer", "principal_id": "consumer-2"},
            "tok-admin": {"role": "admin", "principal_id": "admin-1"},
        }
        self.app = app_module.create_app(
            db_path=self.db_path,
            assets_root=self.assets_root,
            jobs_root=self.jobs_root,
            principal_tokens=self.tokens,
        )
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _h(self, tok: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {tok}"}

    def test_t19_merchant_and_consumer_rbac_boundaries(self):
        # Anonymous rejected on private/protected routes
        self.assertEqual(
            self.client.get("/v1/merchant/overview", params={"merchant_id": "merchant-csu-atelier"}).status_code,
            401,
        )
        self.assertEqual(
            self.client.post(
                "/v1/garments/adapt",
                json={"product_id": "sku-top-001", "preset_id": "preset-m", "size": "M"},
            ).status_code,
            401,
        )

        # Merchant 1 cannot modify Merchant 2's product or view Merchant 2's overview
        r_cross_patch = self.client.patch(
            "/v1/merchant/products/sku-top-003",  # owned by merchant-urban-craft
            headers=self._h("tok-m1"),
            json={"price_cents": 1},
        )
        self.assertEqual(r_cross_patch.status_code, 403)

        r_cross_overview = self.client.get(
            "/v1/merchant/overview",
            params={"merchant_id": "merchant-urban-craft"},
            headers=self._h("tok-m1"),
        )
        self.assertEqual(r_cross_overview.status_code, 403)

        # Merchant 1 CAN read own overview (explicit or auto-scoped)
        r_own_overview = self.client.get(
            "/v1/merchant/overview",
            params={"merchant_id": "merchant-csu-atelier"},
            headers=self._h("tok-m1"),
        )
        self.assertEqual(r_own_overview.status_code, 200, r_own_overview.text)
        self.assertEqual(r_own_overview.json()["merchant_id"], "merchant-csu-atelier")

        r_scoped_overview = self.client.get("/v1/merchant/overview", headers=self._h("tok-m1"))
        self.assertEqual(r_scoped_overview.status_code, 200, r_scoped_overview.text)
        self.assertEqual(r_scoped_overview.json()["merchant_id"], "merchant-csu-atelier")

        # Consumer cannot access merchant overview or write endpoint
        self.assertEqual(
            self.client.get("/v1/merchant/overview", headers=self._h("tok-c1")).status_code,
            403,
        )
        self.assertEqual(
            self.client.patch(
                "/v1/merchant/products/sku-top-001",
                headers=self._h("tok-c1"),
                json={"price_cents": 1},
            ).status_code,
            403,
        )

        # Admin can query overview across merchants
        r_admin = self.client.get("/v1/merchant/overview", headers=self._h("tok-admin"))
        self.assertEqual(r_admin.status_code, 200, r_admin.text)
        self.assertIsNone(r_admin.json()["merchant_id"])
        self.assertGreaterEqual(r_admin.json()["merchants_count"], 2)

    def test_t18_public_share_privacy_offline_and_revoke_lifecycle(self):
        # Consumer 1 creates share for outfit
        r_create = self.client.post(
            "/v1/share/outfits",
            headers=self._h("tok-c1"),
            json={
                "person_id": "person-001",
                "catalog_version": "ecommerce-v2-8sku",
                "garment_ids": ["top-001", "bottom-001"],
                "title": "日常公开分享",
                "weather_context": {"temp_c": 22, "city": "长沙"},
            },
        )
        self.assertEqual(r_create.status_code, 201, r_create.text)
        sid = r_create.json()["share_id"]

        # Anonymous user CAN read public share — verify NO private measurements/tokens/owner ids leak
        r_pub = self.client.get(f"/v1/share/{sid}")
        self.assertEqual(r_pub.status_code, 200, r_pub.text)
        raw_text = r_pub.text.lower()
        self.assertNotIn("tok-c1", raw_text)
        self.assertNotIn("bearer", raw_text)
        self.assertNotIn("_owner_principal_id", raw_text)
        self.assertNotIn("consumer-1", raw_text)
        pub_data = r_pub.json()
        self.assertIsNotNone(pub_data.get("public_body") or pub_data.get("share_body_mode"))
        self.assertEqual(pub_data.get("unavailable_garments"), [])

        # When a merchant product is taken offline, public share flags it unavailable
        r_off = self.client.patch(
            "/v1/merchant/products/sku-top-001",
            headers=self._h("tok-m1"),
            json={"listing_status": "offline"},
        )
        self.assertEqual(r_off.status_code, 200, r_off.text)
        r_pub_off = self.client.get(f"/v1/share/{sid}")
        self.assertEqual(r_pub_off.status_code, 200, r_pub_off.text)
        pub_off = r_pub_off.json()
        self.assertEqual([g["asset_id"] for g in pub_off["garments"]], ["bottom-001"])
        self.assertEqual(
            pub_off["unavailable_garments"],
            [{"asset_id": "top-001", "slot": "inner_top", "reason": "商品已下架"}],
        )
        low_off = r_pub_off.text.lower()
        for forbidden in ("tok-c1", "tok-c2", "user-c1", "person-001", "_owner_principal_id", "_garment_sizes", "body_measurements"):
            self.assertNotIn(forbidden, low_off)

        # Consumer 2 CANNOT delete Consumer 1's share
        r_del_other = self.client.delete(f"/v1/share/{sid}", headers=self._h("tok-c2"))
        self.assertEqual(r_del_other.status_code, 403, r_del_other.text)

        # Owner revokes share -> subsequent public read returns 404
        r_del_ok = self.client.delete(f"/v1/share/{sid}", headers=self._h("tok-c1"))
        self.assertEqual(r_del_ok.status_code, 200, r_del_ok.text)
        r_after = self.client.get(f"/v1/share/{sid}")
        self.assertIn(r_after.status_code, (404, 410))

    def test_t20_ai_recommend_deterministic_guard_and_honest_degrade(self):
        # Mock recommender returns valid constrained outfit from catalog
        with mock.patch.dict(os.environ, {"OOTD_AI_MODE": "mock"}, clear=False):
            r_rec = self.client.post(
                "/v1/recommendations",
                headers=self._h("tok-c1"),
                json={
                    "person_id": "person-001",
                    "catalog_version": "ecommerce-v2-8sku",
                    "request_id": "req-v22-t20-1",
                    "scene": "通勤",
                    "preference": "深色利落",
                },
            )
        self.assertEqual(r_rec.status_code, 200, r_rec.text)
        data = r_rec.json()
        self.assertEqual(data.get("mode"), "mock")
        garment_ids = data.get("outfit_garment_ids") or ([data["garment_id"]] if data.get("garment_id") else [])
        self.assertTrue(len(garment_ids) >= 1, data)
        known = {"top-001", "top-002", "top-003", "outer-001", "outer-002", "bottom-001", "bottom-002", "bottom-003"}
        for gid in garment_ids:
            self.assertIn(gid, known)

        # In ai mode without API key, server must honestly return 503 (never fake success)
        env_patch = {"OOTD_AI_MODE": "ai", "OOTD_AI_API_KEY": "", "GEMINI_API_KEY": "", "OPENAI_API_KEY": ""}
        with mock.patch.dict(os.environ, env_patch, clear=False):
            r_fail = self.client.post(
                "/v1/recommendations",
                headers=self._h("tok-c1"),
                json={
                    "person_id": "person-001",
                    "catalog_version": "ecommerce-v2-8sku",
                    "request_id": "req-v22-t20-nokey",
                    "scene": "通勤",
                    "preference": "深色利落",
                },
            )
        self.assertEqual(r_fail.status_code, 503, r_fail.text)


if __name__ == "__main__":
    unittest.main()
