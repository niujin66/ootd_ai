"""Tests for P0-13 security/privacy isolation, try-on idempotency, body slice measurement, and explainable fit upgrade."""

from __future__ import annotations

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

import body_generator
import db
from app import create_app
from fit_evaluator import evaluate_fit
from importer import publish_uploaded_asset
from test_v2_body_generation import _build_two_mesh_avatar_glb


class TestSecurityPrivacyAndFitUpgrade(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.db_path = self.root / "ootd.db"
        self.assets_root = self.root / "assets"
        self.jobs_root = self.root / "jobs"
        self.base_glb = self.root / "base.glb"
        self.glb_bytes = _build_two_mesh_avatar_glb()
        self.base_glb.write_bytes(self.glb_bytes)
        self.token = "tok-sec"
        self.headers = {"Authorization": f"Bearer {self.token}"}

        self.app = create_app(
            db_path=self.db_path,
            assets_root=self.assets_root,
            jobs_root=self.jobs_root,
            token=self.token,
            base_body_glb=self.base_glb,
        )
        self.client = TestClient(self.app)

        # Seed merchant A + B and one published SKU under merchant A
        self.client.post("/v1/merchants", headers=self.headers, json={"merchant_id": "shop-a", "shop_name": "A店"})
        self.client.post("/v1/merchants", headers=self.headers, json={"merchant_id": "shop-b", "shop_name": "B店"})
        r_body = self.client.post(
            "/v1/persons/generate-body",
            headers=self.headers,
            json={
                "person_id": "person-001",
                "height_cm": 170.0,
                "weight_kg": 62.0,
                "chest_cm": 90.0,
                "waist_cm": 74.0,
                "hip_cm": 92.0,
            },
        )
        self.assertEqual(r_body.status_code, 200, r_body.text)
        self.cat_ver = r_body.json()["catalog_version"]

        conn = db.connect(self.db_path)
        try:
            pub = publish_uploaded_asset(
                conn,
                self.assets_root,
                person_id="person-001",
                asset_type="garment",
                glb_bytes=self.glb_bytes,
                display_name="测试短袖",
                slot="inner_top",
                asset_id="top-sec-01",
                catalog_source="merchant",
            )
            self.cat_ver = pub["catalog_version"]
        finally:
            conn.close()

        r_prod = self.client.post(
            "/v1/merchant/products",
            headers=self.headers,
            json={
                "product_id": "sku-sec-01",
                "merchant_id": "shop-a",
                "person_id": "person-001",
                "catalog_version": self.cat_ver,
                "asset_id": "top-sec-01",
                "price_cents": 12900,
                "listing_status": "published",
                "size_chart": {
                    "S": {"chest_cm": 92, "shoulder_cm": 42, "length_cm": 65},
                    "M": {"chest_cm": 100, "shoulder_cm": 45, "length_cm": 69},
                    "L": {"chest_cm": 108, "shoulder_cm": 48, "length_cm": 73},
                },
            },
        )
        self.assertEqual(r_prod.status_code, 201, r_prod.text)

    def tearDown(self):
        self._tmp.cleanup()

    def test_tryon_event_id_idempotency(self):
        r1 = self.client.post(
            "/v1/store/products/sku-sec-01/tryon",
            headers=self.headers,
            json={"event_id": "evt-001"},
        )
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()["tryon_count"], 1)
        self.assertFalse(r1.json()["deduplicated"])

        # Duplicate retry with same event_id must NOT double count
        r2 = self.client.post(
            "/v1/store/products/sku-sec-01/tryon",
            headers=self.headers,
            json={"event_id": "evt-001"},
        )
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["tryon_count"], 1)
        self.assertTrue(r2.json()["deduplicated"])

        # New event increments normally
        r3 = self.client.post(
            "/v1/store/products/sku-sec-01/tryon",
            headers=self.headers,
            json={"event_id": "evt-002"},
        )
        self.assertEqual(r3.status_code, 200)
        self.assertEqual(r3.json()["tryon_count"], 2)

        # Legacy call without body still works
        r4 = self.client.post("/v1/store/products/sku-sec-01/tryon", headers=self.headers)
        self.assertEqual(r4.status_code, 200)
        self.assertEqual(r4.json()["tryon_count"], 3)

    def test_cross_merchant_patch_forbidden(self):
        r_forbid = self.client.patch(
            "/v1/merchant/products/sku-sec-01",
            headers={**self.headers, "X-Merchant-Id": "shop-b"},
            json={"price_cents": 1},
        )
        self.assertEqual(r_forbid.status_code, 403)

        r_ok = self.client.patch(
            "/v1/merchant/products/sku-sec-01",
            headers={**self.headers, "X-Merchant-Id": "shop-a"},
            json={"price_cents": 13900},
        )
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(r_ok.json()["product"]["price_cents"], 13900)

    def test_share_privacy_mode_and_cancel(self):
        r_create = self.client.post(
            "/v1/share/outfits",
            headers=self.headers,
            json={
                "person_id": "person-001",
                "catalog_version": self.cat_ver,
                "garment_ids": ["top-sec-01"],
                "title": "通勤短袖",
            },
        )
        self.assertEqual(r_create.status_code, 201, r_create.text)
        sid = r_create.json()["share_id"]
        self.assertEqual(r_create.json()["share_body_mode"], "public_preset")

        # Public GET works without auth
        self.assertEqual(self.client.get(f"/v1/share/{sid}").status_code, 200)
        # Cancel share -> 404 on subsequent reads
        r_del = self.client.delete(f"/v1/share/{sid}", headers=self.headers)
        self.assertEqual(r_del.status_code, 200)
        self.assertEqual(self.client.get(f"/v1/share/{sid}").status_code, 404)

    def test_delete_custom_person_and_protect_reserved(self):
        r_prot = self.client.delete("/v1/persons/person-001", headers=self.headers)
        self.assertEqual(r_prot.status_code, 400)

        r_new = self.client.post(
            "/v1/persons/generate-body",
            headers=self.headers,
            json={
                "person_id": "custom-del-01",
                "height_cm": 172.0,
                "weight_kg": 65.0,
                "chest_cm": 92.0,
                "waist_cm": 78.0,
                "hip_cm": 94.0,
            },
        )
        self.assertEqual(r_new.status_code, 200)
        # Verify slice_check included
        self.assertEqual(r_new.json()["body_measurements"]["measured"]["slice_check"]["method"], "torso_plane_slice_approx")

        # Share with custom person without allow_personal_body -> fallback marker
        r_del = self.client.delete("/v1/persons/custom-del-01", headers=self.headers)
        self.assertEqual(r_del.status_code, 200)
        self.assertTrue(r_del.json()["deleted"])
        persons = self.client.get("/v1/persons", headers=self.headers).json()["persons"]
        self.assertFalse(any(p["person_id"] == "custom-del-01" for p in persons))

    def test_body_slice_measurement_on_real_and_synthetic(self):
        sc = body_generator.measure_body_circumferences(self.glb_bytes)
        self.assertEqual(sc["method"], "torso_plane_slice_approx")
        for key in ("chest_cm", "waist_cm", "hip_cm"):
            self.assertEqual(sc["slices"][key]["status"], "available")
            self.assertGreater(sc["slices"][key]["value_cm"], 40.0)

        real_glb = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku" / "person-001.glb"
        if real_glb.is_file() and real_glb.stat().st_size > 10000:
            sc_real = body_generator.measure_body_circumferences(real_glb.read_bytes())
            self.assertEqual(sc_real["slices"]["chest_cm"]["status"], "available")
            self.assertGreater(sc_real["slices"]["chest_cm"]["value_cm"], 60.0)

    def test_explainable_fit_with_type_stretch_preference_and_missing(self):
        chart = {
            "S": {"chest_cm": 92, "shoulder_cm": 42, "length_cm": 65},
            "M": {"chest_cm": 100, "shoulder_cm": 45, "length_cm": 69},
            "L": {"chest_cm": 108, "shoulder_cm": 48, "length_cm": 73},
        }
        body = {"height_cm": 170, "chest_cm": 90, "shoulder_cm": 43}

        res_slim = evaluate_fit(product_id="p1", slot="inner_top", size_chart=chart, body_measurements=body, fit_preference="修身")
        res_loose = evaluate_fit(product_id="p1", slot="inner_top", size_chart=chart, body_measurements=body, fit_preference="宽松")
        self.assertEqual(res_slim["recommended_size"], "S")
        self.assertIn(res_loose["recommended_size"], ("M", "L"))
        self.assertNotEqual(res_slim["recommended_size"], res_loose["recommended_size"])
        self.assertEqual(res_slim["data_completeness"], 1.0)
        self.assertIn("备选", res_slim["explanation"])

        # High stretch allows tighter garment ease
        res_hi = evaluate_fit(product_id="p1", slot="inner_top", size_chart=chart, body_measurements={"chest_cm": 95}, stretch="high")
        self.assertEqual(res_hi["missing_measurements"], ["shoulder_cm", "height_cm"])
        self.assertAlmostEqual(res_hi["data_completeness"], 0.33, places=2)
        self.assertTrue(any("缺少人体参数" in r for r in res_hi["risks"]))

        # API passthrough
        r_api = self.client.post(
            "/v1/fit/evaluate",
            headers=self.headers,
            json={
                "product_id": "sku-sec-01",
                "body_measurements": body,
                "fit_type": "regular",
                "stretch": "low",
                "fit_preference": "宽松",
            },
        )
        self.assertEqual(r_api.status_code, 200, r_api.text)
        self.assertIn(r_api.json()["recommended_size"], ("M", "L"))
        self.assertIn("explanation", r_api.json())


if __name__ == "__main__":
    unittest.main()
