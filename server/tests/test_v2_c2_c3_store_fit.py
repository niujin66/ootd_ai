"""V2 C-2 & C-3 tests: body presets, merchant/store APIs, overview, and fit evaluation."""

from __future__ import annotations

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
from fit_evaluator import DISCLAIMER_ZH, evaluate_fit  # noqa: E402
from importer import import_package  # noqa: E402


class TestFitEvaluatorUnit(unittest.TestCase):
    def test_outerwear_matches_protocol_example(self):
        chart = {
            "M": {"chest_cm": 112, "shoulder_cm": 50, "length_cm": 68},
            "L": {"chest_cm": 116, "shoulder_cm": 52, "length_cm": 70},
            "XL": {"chest_cm": 120, "shoulder_cm": 54, "length_cm": 72},
        }
        res = evaluate_fit(
            product_id="sku-hoodie-001",
            slot="outerwear",
            size_chart=chart,
            body_measurements={
                "height_cm": 172,
                "weight_kg": 74,
                "chest_cm": 98,
                "shoulder_cm": 46,
            },
            tags=["hoodie", "navy"],
            display_name="重磅连帽卫衣",
        )
        self.assertEqual(res["recommended_size"], "L")
        self.assertEqual(res["details"]["chest"]["ease_cm"], 18.0)
        self.assertEqual(res["details"]["shoulder"]["ease_cm"], 6.0)
        self.assertIn("腰胯线", res["details"]["length"]["label"])
        self.assertEqual(res["disclaimer"], DISCLAIMER_ZH)
        self.assertEqual(len(res["alternatives"]), 2)

    def test_inner_top_scales_across_s_m_l(self):
        chart = {
            "S": {"chest_cm": 90, "shoulder_cm": 42, "length_cm": 64},
            "M": {"chest_cm": 98, "shoulder_cm": 45, "length_cm": 67},
            "L": {"chest_cm": 106, "shoulder_cm": 48, "length_cm": 70},
            "XL": {"chest_cm": 114, "shoulder_cm": 51, "length_cm": 73},
        }
        slim = evaluate_fit(
            product_id="sku-tee",
            slot="inner_top",
            size_chart=chart,
            body_measurements={"height_cm": 165, "chest_cm": 84, "shoulder_cm": 41},
        )
        med = evaluate_fit(
            product_id="sku-tee",
            slot="inner_top",
            size_chart=chart,
            body_measurements={"height_cm": 175, "chest_cm": 92, "shoulder_cm": 44},
        )
        large = evaluate_fit(
            product_id="sku-tee",
            slot="inner_top",
            size_chart=chart,
            body_measurements={"height_cm": 182, "chest_cm": 100, "shoulder_cm": 47},
        )
        self.assertEqual(slim["recommended_size"], "S")
        self.assertEqual(med["recommended_size"], "M")
        self.assertEqual(large["recommended_size"], "L")

    def test_bottom_evaluates_waist_hip_and_length_across_s_m_l(self):
        chart = {
            "S": {"waist_cm": 72, "hip_cm": 96, "length_cm": 97},
            "M": {"waist_cm": 80, "hip_cm": 104, "length_cm": 101},
            "L": {"waist_cm": 88, "hip_cm": 112, "length_cm": 105},
            "XL": {"waist_cm": 96, "hip_cm": 120, "length_cm": 108},
        }
        slim = evaluate_fit(
            product_id="sku-cargo",
            slot="bottom",
            size_chart=chart,
            body_measurements={"height_cm": 165, "waist_cm": 68, "hip_cm": 88},
        )
        med = evaluate_fit(
            product_id="sku-cargo",
            slot="bottom",
            size_chart=chart,
            body_measurements={"measured": {"height_cm": 175, "waist_cm": 76, "hip_cm": 95}},
        )
        large = evaluate_fit(
            product_id="sku-cargo",
            slot="bottom",
            size_chart=chart,
            body_measurements={"height_cm": 182, "waist_cm": 84, "hip_cm": 102},
        )
        self.assertEqual(slim["recommended_size"], "S")
        self.assertEqual(med["recommended_size"], "M")
        self.assertEqual(large["recommended_size"], "L")
        self.assertIn("waist", large["details"])
        self.assertIn("hip", large["details"])
        self.assertIn("length", large["details"])
        self.assertNotIn("chest", large["details"])
        self.assertIn("腰围", large["fit_summary"])

    def test_fit_evaluator_rejects_missing_chart_or_incompatible_dims(self):
        with self.assertRaises(ValueError):
            evaluate_fit(
                product_id="sku-empty",
                slot="inner_top",
                size_chart={},
                body_measurements={"chest_cm": 90},
            )
        with self.assertRaises(ValueError):
            evaluate_fit(
                product_id="sku-mismatch",
                slot="bottom",
                size_chart={"M": {"chest_cm": 104}},
                body_measurements={"waist_cm": 78},
            )


class TestV2C2C3ApiEndpoints(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db_path = self.root / "ootd.db"
        self.assets_root = self.root / "assets"
        self.jobs_root = self.root / "jobs"
        self.presets_root = self.root / "body-presets"
        self.presets_root.mkdir()

        # Prepare preset GLBs for fallback download check
        self.preset_s_bytes = write_minimal_glb(self.presets_root / "preset-S.glb", scale=1.65)
        write_minimal_glb(self.presets_root / "preset-M.glb", scale=1.75)

        # Prepare 1 person + 1 personal top + 2 merchant garments (1 hoodie, 1 pants)
        pkg = self.root / "pkg"
        pkg.mkdir()
        manifest = valid_manifest(
            assets=[
                {
                    "asset_type": "person",
                    "asset_id": "person-001",
                    "relative_file": "person-001.glb",
                    "source": "2dgs-v5",
                    "display_name": "我的形象",
                },
                {
                    "asset_type": "garment",
                    "asset_id": "top-personal",
                    "relative_file": "top-personal.glb",
                    "source": "personal-scan",
                    "display_name": "我的旧白T",
                    "tags": ["white", "casual"],
                    "available": True,
                    "slot": "inner_top",
                    "layer": 1,
                    "covers_slots": [],
                    "catalog_source": "personal",
                },
                {
                    "asset_type": "garment",
                    "asset_id": "outer-shop-01",
                    "relative_file": "outer-shop-01.glb",
                    "source": "merchant-scan",
                    "display_name": "重磅藏青连帽卫衣",
                    "tags": ["navy", "hoodie", "commute"],
                    "available": True,
                    "slot": "outerwear",
                    "layer": 2,
                    "covers_slots": ["inner_top"],
                    "catalog_source": "merchant",
                },
                {
                    "asset_type": "garment",
                    "asset_id": "bottom-shop-01",
                    "relative_file": "bottom-shop-01.glb",
                    "source": "merchant-scan",
                    "display_name": "米白直筒工装裤",
                    "tags": ["khaki", "cargo", "casual"],
                    "available": True,
                    "slot": "bottom",
                    "layer": 1,
                    "covers_slots": [],
                    "catalog_source": "merchant",
                },
            ]
        )
        files = {
            "person-001.glb": write_minimal_glb(pkg / "person-001.glb"),
            "top-personal.glb": write_minimal_glb(pkg / "top-personal.glb", scale=0.6),
            "outer-shop-01.glb": write_minimal_glb(pkg / "outer-shop-01.glb", scale=0.7),
            "bottom-shop-01.glb": write_minimal_glb(pkg / "bottom-shop-01.glb", scale=0.65),
        }
        build_package(pkg, manifest, files)

        conn = db.connect(self.db_path)
        db.init_db(conn)
        import_package(conn, pkg, self.assets_root, expected_garments=3)
        db.upsert_body_preset(
            conn,
            preset_id="preset-s",
            preset_kind="standard",
            display_name="偏瘦 S",
            height_cm=165.3,
            weight_kg=54.0,
            chest_cm=84.0,
            waist_cm=68.0,
            hip_cm=88.0,
            shoulder_cm=41.0,
            body_person_id="preset-S",
        )
        db.upsert_body_preset(
            conn,
            preset_id="preset-l",
            preset_kind="standard",
            display_name="微胖 L",
            height_cm=182.4,
            weight_kg=80.0,
            chest_cm=102.0,
            waist_cm=88.0,
            hip_cm=104.0,
            shoulder_cm=48.0,
            body_person_id="preset-L",
        )
        db.upsert_body_preset(
            conn,
            preset_id="person-001",
            preset_kind="personal",
            display_name="我的形象",
            height_cm=168.0,
            weight_kg=60.0,
            chest_cm=88.0,
            waist_cm=74.0,
            hip_cm=90.0,
            shoulder_cm=43.0,
            body_person_id="person-001",
        )
        conn.close()

        self.app = create_app(
            db_path=self.db_path,
            assets_root=self.assets_root,
            jobs_root=self.jobs_root,
            token="test-token",
            presets_root=self.presets_root,
        )
        self.client = TestClient(self.app)
        self.h = {"Authorization": "Bearer test-token"}

    def tearDown(self):
        self.tmp.cleanup()

    def test_auth_required_on_v2_endpoints(self):
        self.assertEqual(self.client.get("/v1/presets/bodies").status_code, 401)
        self.assertEqual(self.client.get("/v1/store/products").status_code, 401)
        self.assertEqual(self.client.get("/v1/merchant/overview").status_code, 401)
        self.assertEqual(
            self.client.post("/v1/fit/evaluate", json={"product_id": "x"}).status_code, 401
        )

    def test_body_presets_list_and_glb_download(self):
        r = self.client.get("/v1/presets/bodies?kind=standard", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        items = {p["preset_id"]: p for p in r.json()["presets"]}
        self.assertEqual(set(items.keys()), {"preset-s", "preset-l"})
        self.assertTrue(items["preset-s"]["asset_available"])
        self.assertEqual(items["preset-s"]["body_asset_url"], "/v1/presets/bodies/preset-s/asset")
        self.assertIsNotNone(items["preset-s"]["sha256"])
        # preset-L GLB not created -> honest asset_available=False
        self.assertFalse(items["preset-l"]["asset_available"])
        self.assertIsNone(items["preset-l"]["body_asset_url"])

        # Personal preset points directly to versioned /v1/assets/... endpoint
        rp = self.client.get("/v1/presets/bodies?kind=personal", headers=self.h)
        p0 = rp.json()["presets"][0]
        self.assertEqual(p0["body_asset_url"], "/v1/assets/person-001/v1/person-001")
        self.assertTrue(p0["asset_available"])

        # Download preset-s GLB bytes verbatim
        dl = self.client.get("/v1/presets/bodies/preset-s/asset", headers=self.h)
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(dl.content, self.preset_s_bytes)
        self.assertEqual(
            self.client.get("/v1/presets/bodies/preset-l/asset", headers=self.h).status_code, 404
        )

    def test_merchant_lifecycle_store_filter_cors_and_overview(self):
        # CORS preflight allows PATCH for Web merchant workbench
        preflight = self.client.options(
            "/v1/merchant/products/sku-hoodie-01",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "PATCH",
            },
        )
        self.assertIn("PATCH", preflight.headers.get("access-control-allow-methods", ""))

        # Register merchant (201 create, 200 update)
        cm = self.client.post(
            "/v1/merchants",
            json={"merchant_id": "shop-01", "shop_name": "衣序旗舰店"},
            headers=self.h,
        )
        self.assertEqual(cm.status_code, 201, cm.text)
        um = self.client.post(
            "/v1/merchants",
            json={"merchant_id": "shop-01", "shop_name": "衣序严选旗舰店"},
            headers=self.h,
        )
        self.assertEqual(um.status_code, 200)
        self.assertEqual(um.json()["merchant"]["shop_name"], "衣序严选旗舰店")

        # Reject personal asset binding to merchant SKU
        bad_src = self.client.post(
            "/v1/merchant/products",
            json={
                "product_id": "sku-bad",
                "merchant_id": "shop-01",
                "asset_id": "top-personal",
                "price_cents": 9900,
            },
            headers=self.h,
        )
        self.assertEqual(bad_src.status_code, 422)

        # Unknown merchant -> 404
        bad_m = self.client.post(
            "/v1/merchant/products",
            json={
                "product_id": "sku-bad-m",
                "merchant_id": "shop-missing",
                "asset_id": "outer-shop-01",
            },
            headers=self.h,
        )
        self.assertEqual(bad_m.status_code, 404)

        # Create 1 draft hoodie + 1 published pants (auto-resolving catalog_version)
        c1 = self.client.post(
            "/v1/merchant/products",
            json={
                "product_id": "sku-hoodie-01",
                "merchant_id": "shop-01",
                "asset_id": "outer-shop-01",
                "brand": "Atelier",
                "price_cents": 19900,
                "fabric": "100% 纯棉 380g",
                "care_tip": "冷水反面轻柔机洗",
                "style_tip": "可搭银色细链",
                "size_chart": {
                    "M": {"chest_cm": 112, "shoulder_cm": 50, "length_cm": 68},
                    "L": {"chest_cm": 116, "shoulder_cm": 52, "length_cm": 70},
                },
                "listing_status": "draft",
            },
            headers=self.h,
        )
        self.assertEqual(c1.status_code, 201, c1.text)
        self.assertEqual(c1.json()["product"]["asset_url"], "/v1/assets/person-001/v1/outer-shop-01")

        # Duplicate product_id -> 409
        dup = self.client.post(
            "/v1/merchant/products",
            json={
                "product_id": "sku-hoodie-01",
                "merchant_id": "shop-01",
                "asset_id": "outer-shop-01",
            },
            headers=self.h,
        )
        self.assertEqual(dup.status_code, 409)

        c2 = self.client.post(
            "/v1/merchant/products",
            json={
                "product_id": "sku-cargo-01",
                "merchant_id": "shop-01",
                "asset_id": "bottom-shop-01",
                "price_cents": 15900,
                "fabric": "斜纹棉布",
                "size_chart": {
                    "S": {"waist_cm": 72, "hip_cm": 96, "length_cm": 97},
                    "M": {"waist_cm": 80, "hip_cm": 104, "length_cm": 101},
                    "L": {"waist_cm": 88, "hip_cm": 112, "length_cm": 105},
                },
                "listing_status": "published",
            },
            headers=self.h,
        )
        self.assertEqual(c2.status_code, 201, c2.text)

        # Draft hoodie is hidden from consumer store
        st0 = self.client.get("/v1/store/products", headers=self.h).json()
        self.assertEqual(st0["total"], 1)
        self.assertEqual(st0["products"][0]["product_id"], "sku-cargo-01")

        # Publish hoodie + update price via PATCH
        patch = self.client.patch(
            "/v1/merchant/products/sku-hoodie-01",
            json={"listing_status": "published", "price_cents": 21900},
            headers=self.h,
        )
        self.assertEqual(patch.status_code, 200, patch.text)
        self.assertEqual(patch.json()["product"]["price_cents"], 21900)
        self.assertEqual(patch.json()["product"]["listing_status"], "published")
        self.assertEqual(patch.json()["product"]["fabric"], "100% 纯棉 380g")  # untouched field preserved

        # Store filters: slot / style / keyword / price range
        self.assertEqual(
            self.client.get("/v1/store/products?slot=outerwear", headers=self.h).json()["total"], 1
        )
        self.assertEqual(
            self.client.get("/v1/store/products?style=commute", headers=self.h).json()["total"], 1
        )
        self.assertEqual(
            self.client.get("/v1/store/products?q=工装裤", headers=self.h).json()["total"], 1
        )
        self.assertEqual(
            self.client.get("/v1/store/products?min_price_cents=20000", headers=self.h).json()["total"], 1
        )
        self.assertEqual(
            self.client.get(
                "/v1/store/products?min_price_cents=30000&max_price_cents=10000", headers=self.h
            ).status_code,
            422,
        )

        # Record try-on count & check merchant overview
        t1 = self.client.post("/v1/store/products/sku-hoodie-01/tryon", headers=self.h)
        self.assertEqual(t1.status_code, 200)
        self.assertEqual(t1.json()["tryon_count"], 1)

        ov = self.client.get("/v1/merchant/overview?merchant_id=shop-01", headers=self.h)
        self.assertEqual(ov.status_code, 200)
        data = ov.json()
        self.assertEqual(data["merchants_count"], 1)
        self.assertEqual(data["total_products"], 2)
        self.assertEqual(data["published_products"], 2)
        self.assertEqual(data["draft_products"], 0)
        self.assertEqual(data["total_tryon_count"], 1)
        self.assertEqual(data["by_slot"], {"inner_top": 0, "bottom": 1, "outerwear": 1})
        self.assertEqual(data["pending_recon_jobs"], 0)

        # Fit evaluate via preset_id (bottom & outerwear)
        fit_bottom = self.client.post(
            "/v1/fit/evaluate",
            json={"product_id": "sku-cargo-01", "preset_id": "preset-l"},
            headers=self.h,
        )
        self.assertEqual(fit_bottom.status_code, 200, fit_bottom.text)
        self.assertEqual(fit_bottom.json()["recommended_size"], "L")
        self.assertEqual(fit_bottom.json()["preset_id"], "preset-l")

        fit_hoodie = self.client.post(
            "/v1/fit/evaluate",
            json={
                "product_id": "sku-hoodie-01",
                "body_measurements": {"height_cm": 172, "chest_cm": 98, "shoulder_cm": 46},
            },
            headers=self.h,
        )
        self.assertEqual(fit_hoodie.status_code, 200, fit_hoodie.text)
        self.assertEqual(fit_hoodie.json()["recommended_size"], "L")

        # Missing both measurements and preset_id -> 422
        self.assertEqual(
            self.client.post(
                "/v1/fit/evaluate", json={"product_id": "sku-hoodie-01"}, headers=self.h
            ).status_code,
            422,
        )
        # Unknown product -> 404
        self.assertEqual(
            self.client.post(
                "/v1/fit/evaluate",
                json={"product_id": "sku-missing", "preset_id": "preset-s"},
                headers=self.h,
            ).status_code,
            404,
        )


if __name__ == "__main__":
    unittest.main()
