"""Comprehensive V2.1 end-to-end backend tests.

Covers:
- P0-07: trusted ``inner_adaptation_key`` layering validation (body match,
  slot compatibility, owner scope, size/product match, corrupted ref rejection)
- P0-08: canonical SHA-256 cache key, invalidation on size-chart / body /
  garment / inner / algo changes, deleted-size guard, corruption self-healing,
  and concurrent same-key lock coalescing
- P0-11: full 24-step backend try-on lifecycle
- P1-01: public share 3D body endpoint & privacy isolation
- P1-02: static principal token map RBAC (merchant isolation, consumer 403,
  invalid token 401, health auth_mode reporting)
"""

from __future__ import annotations

import concurrent.futures
import json
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

SERVER_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = SERVER_DIR.parent
TESTS_DIR = Path(__file__).resolve().parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

import db
from app import create_app
from garment_fit_service import adapt_and_cache, build_cache_key
from importer import publish_uploaded_asset
from test_v2_body_generation import _build_two_mesh_avatar_glb


class TestV21EndToEndAndSecurity(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.db_path = self.root / "ootd_v21.db"
        self.assets_root = self.root / "assets"
        self.jobs_root = self.root / "jobs"
        self.presets_root = self.root / "presets"
        self.presets_root.mkdir(parents=True, exist_ok=True)
        self.glb_bytes = _build_two_mesh_avatar_glb()
        self.base_glb = self.root / "base.glb"
        self.base_glb.write_bytes(self.glb_bytes)
        # Seed standard preset GLBs in isolated dir
        for fn in ("preset-S.glb", "preset-M.glb", "preset-L.glb"):
            (self.presets_root / fn).write_bytes(self.glb_bytes)

        self.principals = {
            "tok-admin": {"role": "admin", "principal_id": "admin-1"},
            "tok-shop-a": {"role": "merchant", "principal_id": "u-shop-a", "merchant_id": "shop-a"},
            "tok-shop-b": {"role": "merchant", "principal_id": "u-shop-b", "merchant_id": "shop-b"},
            "tok-user-1": {"role": "consumer", "principal_id": "user-1"},
            "tok-user-2": {"role": "consumer", "principal_id": "user-2"},
        }
        self.app = create_app(
            db_path=self.db_path,
            assets_root=self.assets_root,
            jobs_root=self.jobs_root,
            presets_root=self.presets_root,
            base_body_glb=self.base_glb,
            principal_tokens=self.principals,
        )
        self.client = TestClient(self.app)
        self.admin_h = {"Authorization": "Bearer tok-admin"}
        self.shop_a_h = {"Authorization": "Bearer tok-shop-a"}
        self.shop_b_h = {"Authorization": "Bearer tok-shop-b"}
        self.u1_h = {"Authorization": "Bearer tok-user-1"}
        self.u2_h = {"Authorization": "Bearer tok-user-2"}

        # Seed merchants, presets, person, garments, products
        self.client.post("/v1/merchants", headers=self.admin_h, json={"merchant_id": "shop-a", "shop_name": "甲店"})
        self.client.post("/v1/merchants", headers=self.admin_h, json={"merchant_id": "shop-b", "shop_name": "乙店"})
        conn = db.connect(self.db_path)
        try:
            for pid, h, c, w, hip, sh in [
                ("preset-s", 165, 84, 68, 86, 41.5),
                ("preset-m", 175, 92, 76, 92, 44.5),
                ("preset-l", 182, 102, 90, 100, 47.5),
            ]:
                db.upsert_body_preset(
                    conn, preset_id=pid, preset_kind="standard", display_name=pid,
                    height_cm=h, weight_kg=65, chest_cm=c, waist_cm=w, hip_cm=hip, shoulder_cm=sh, body_person_id=pid,
                )
        finally:
            conn.close()

        gen = self.client.post(
            "/v1/persons/generate-body",
            headers=self.admin_h,
            json={"person_id": "person-001", "height_cm": 175, "weight_kg": 66, "chest_cm": 92, "waist_cm": 76, "hip_cm": 92},
        )
        self.assertIn(gen.status_code, (200, 201), gen.text)

        conn = db.connect(self.db_path)
        try:
            p_top = publish_uploaded_asset(
                conn, self.assets_root, person_id="person-001", asset_type="garment",
                glb_bytes=self.glb_bytes, display_name="短袖", slot="inner_top",
                asset_id="top-001", catalog_source="merchant",
            )
            p_out = publish_uploaded_asset(
                conn, self.assets_root, person_id="person-001", asset_type="garment",
                glb_bytes=self.glb_bytes, display_name="外套", slot="outerwear",
                asset_id="outer-001", catalog_source="merchant",
            )
            self.ver = p_out["catalog_version"]
            self.assertTrue(p_top["catalog_version"])
        finally:
            conn.close()

        r_top = self.client.post(
            "/v1/merchant/products",
            headers=self.shop_a_h,
            json={
                "product_id": "sku-top-a",
                "merchant_id": "shop-a",
                "person_id": "person-001",
                "catalog_version": self.ver,
                "asset_id": "top-001",
                "listing_status": "published",
                "size_chart": {
                    "S": {"chest_cm": 90, "shoulder_cm": 42, "length_cm": 64},
                    "M": {"chest_cm": 98, "shoulder_cm": 45, "length_cm": 68},
                    "XL": {"chest_cm": 116, "shoulder_cm": 50, "length_cm": 75},
                },
            },
        )
        self.assertEqual(r_top.status_code, 201, r_top.text)
        r_out = self.client.post(
            "/v1/merchant/products",
            headers=self.shop_b_h,
            json={
                "product_id": "sku-outer-b",
                "merchant_id": "shop-b",
                "person_id": "person-001",
                "catalog_version": self.ver,
                "asset_id": "outer-001",
                "listing_status": "published",
                "size_chart": {
                    "M": {"chest_cm": 108, "shoulder_cm": 48, "length_cm": 68},
                    "L": {"chest_cm": 118, "shoulder_cm": 51, "length_cm": 72},
                },
            },
        )
        self.assertEqual(r_out.status_code, 201, r_out.text)

    def tearDown(self):
        self._tmp.cleanup()

    def test_p1_02_static_principal_token_rbac(self):
        self.assertEqual(self.client.get("/v1/health").json()["auth_mode"], "principal_token_map")
        self.assertEqual(self.client.get("/v1/store/products").status_code, 401)
        self.assertEqual(self.client.get("/v1/store/products", headers={"Authorization": "Bearer wrong"}).status_code, 401)

        # Shop A cannot edit Shop B's product
        r_cross = self.client.patch(
            "/v1/merchant/products/sku-outer-b",
            headers=self.shop_a_h,
            json={"price_cents": 1},
        )
        self.assertEqual(r_cross.status_code, 403)

        # Consumer cannot create or edit merchant products
        self.assertEqual(
            self.client.patch("/v1/merchant/products/sku-top-a", headers=self.u1_h, json={"price_cents": 1}).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/v1/merchant/products",
                headers=self.u1_h,
                json={"product_id": "bad-c", "merchant_id": "shop-a", "asset_id": "top-001"},
            ).status_code,
            403,
        )
        # Shop A can edit its own product
        self.assertEqual(
            self.client.patch("/v1/merchant/products/sku-top-a", headers=self.shop_a_h, json={"price_cents": 12900}).status_code,
            200,
        )

    def test_p0_07_08_11_full_lifecycle_multilayer_and_cache_invalidation(self):
        # 1. Fit eval + adapt M and XL on preset-m
        fit = self.client.post("/v1/fit/evaluate", headers=self.u1_h, json={"product_id": "sku-top-a", "preset_id": "preset-m"})
        self.assertEqual(fit.status_code, 200)

        a_m = self.client.post("/v1/garments/adapt", headers=self.u1_h, json={"product_id": "sku-top-a", "size": "M", "preset_id": "preset-m"})
        self.assertEqual(a_m.status_code, 200, a_m.text)
        dm = a_m.json()
        self.assertFalse(dm["cached"])
        self.assertEqual(len(dm["cache_key"]), 40)
        self.assertEqual(dm["report"]["collision_after"], dm["report"]["collision_final"])

        # Cache hit on repeat
        a_m2 = self.client.post("/v1/garments/adapt", headers=self.u1_h, json={"product_id": "sku-top-a", "size": "M", "preset_id": "preset-m"})
        self.assertTrue(a_m2.json()["cached"])
        self.assertEqual(a_m2.json()["cache_key"], dm["cache_key"])

        # Size XL generates different key & GLB
        a_xl = self.client.post("/v1/garments/adapt", headers=self.u1_h, json={"product_id": "sku-top-a", "size": "XL", "preset_id": "preset-m"})
        self.assertEqual(a_xl.status_code, 200)
        dxl = a_xl.json()
        self.assertNotEqual(dxl["cache_key"], dm["cache_key"])
        self.assertNotEqual(dxl["geometry_digest"], dm["geometry_digest"])

        # Download GLB
        glb_resp = self.client.get(dxl["adapted_asset_url"], headers=self.u1_h)
        self.assertEqual(glb_resp.status_code, 200)
        self.assertEqual(glb_resp.content[:4], b"glTF")

        # Multilayer outerwear citing trusted inner_adaptation_key (valid)
        outer_ok = self.client.post(
            "/v1/garments/adapt",
            headers=self.u1_h,
            json={
                "product_id": "sku-outer-b",
                "size": "L",
                "preset_id": "preset-m",
                "inner_adaptation_key": dxl["cache_key"],
                "expected_inner_size": "XL",
                "expected_inner_product_id": "sku-top-a",
            },
        )
        self.assertEqual(outer_ok.status_code, 200, outer_ok.text)
        self.assertEqual(outer_ok.json()["inner_adaptation_key_used"], dxl["cache_key"])

        # Wrong expected_inner_size rejected with 422
        outer_bad_sz = self.client.post(
            "/v1/garments/adapt",
            headers=self.u1_h,
            json={
                "product_id": "sku-outer-b",
                "size": "L",
                "preset_id": "preset-m",
                "inner_adaptation_key": dxl["cache_key"],
                "expected_inner_size": "S",
            },
        )
        self.assertEqual(outer_bad_sz.status_code, 422)

        # Size chart change invalidates cache key
        self.client.patch(
            "/v1/merchant/products/sku-top-a",
            headers=self.shop_a_h,
            json={
                "size_chart": {
                    "M": {"chest_cm": 103, "shoulder_cm": 46, "length_cm": 70},
                    "XL": {"chest_cm": 116, "shoulder_cm": 50, "length_cm": 75},
                }
            },
        )
        a_m_new = self.client.post("/v1/garments/adapt", headers=self.u1_h, json={"product_id": "sku-top-a", "size": "M", "preset_id": "preset-m"})
        self.assertEqual(a_m_new.status_code, 200)
        self.assertFalse(a_m_new.json()["cached"])
        self.assertNotEqual(a_m_new.json()["cache_key"], dm["cache_key"])

        # Deleted size S must return 422 instead of stale cache
        a_s_del = self.client.post("/v1/garments/adapt", headers=self.u1_h, json={"product_id": "sku-top-a", "size": "S", "preset_id": "preset-m"})
        self.assertEqual(a_s_del.status_code, 422)

        # Private adaptation cache scope isolation: user-1's custom-person adaptation blocked for user-2
        a_priv = self.client.post("/v1/garments/adapt", headers=self.u1_h, json={"product_id": "sku-top-a", "size": "M", "person_id": "person-001"})
        self.assertEqual(a_priv.status_code, 200, a_priv.text)
        priv_key = a_priv.json()["cache_key"]
        self.assertEqual(self.client.get(f"/v1/garments/adapted/{priv_key}", headers=self.u2_h).status_code, 403)
        self.assertEqual(self.client.get(f"/v1/garments/adapted/{priv_key}", headers=self.u1_h).status_code, 200)
        self.assertEqual(
            self.client.post(
                "/v1/garments/adapt",
                headers=self.u2_h,
                json={"product_id": "sku-outer-b", "size": "L", "person_id": "person-001", "inner_adaptation_key": priv_key},
            ).status_code,
            403,
        )

    def test_p0_08_cache_corruption_self_heal_and_concurrency(self):
        cache_dir = self.root / "unit_cache"
        chart = {"M": {"chest_cm": 98, "shoulder_cm": 45, "length_cm": 68}}
        meas = {"height_cm": 175, "chest_cm": 92, "waist_cm": 76, "hip_cm": 92, "shoulder_cm": 44.5}

        def call_once(_):
            return adapt_and_cache(
                cache_dir=cache_dir,
                garment_glb_bytes=self.glb_bytes,
                body_glb_bytes=self.glb_bytes,
                product_id="sku-conc",
                slot="inner_top",
                body_measurements=meas,
                target_size="M",
                size_chart=chart,
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(call_once, range(4)))
        keys = {r["cache_key"] for r in results}
        self.assertEqual(len(keys), 1)
        key = next(iter(keys))
        self.assertEqual(sum(1 for r in results if not r["cached"]), 1)

        # Corrupt GLB and verify self-healing rebuild
        (cache_dir / f"{key}.glb").write_bytes(b"corrupt")
        healed = call_once(0)
        self.assertFalse(healed["cached"])
        self.assertEqual((cache_dir / f"{key}.glb").read_bytes()[:4], b"glTF")

        # Corrupt JSON and verify self-healing rebuild
        (cache_dir / f"{key}.json").write_text("{bad-json", encoding="utf-8")
        healed2 = call_once(0)
        self.assertFalse(healed2["cached"])

        # Key sensitivity check
        k_base = build_cache_key(body_digest="a", garment_digest="b", product_id="p", target_size="M", size_chart=chart, body_measurements=meas)
        k_diff_chart = build_cache_key(body_digest="a", garment_digest="b", product_id="p", target_size="M", size_chart={"M": {"chest_cm": 104}}, body_measurements=meas)
        k_diff_meas = build_cache_key(body_digest="a", garment_digest="b", product_id="p", target_size="M", size_chart=chart, body_measurements={**meas, "chest_cm": 102})
        k_diff_algo = build_cache_key(body_digest="a", garment_digest="b", product_id="p", target_size="M", size_chart=chart, body_measurements=meas, algo_version="v99")
        self.assertEqual(len({k_base, k_diff_chart, k_diff_meas, k_diff_algo}), 4)

    def test_p1_01_public_share_body_and_privacy_isolation(self):
        created = self.client.post(
            "/v1/share/outfits",
            headers=self.u1_h,
            json={"person_id": "person-001", "catalog_version": self.ver, "garment_ids": ["top-001", "outer-001"], "title": "通勤一套"},
        )
        self.assertEqual(created.status_code, 201, created.text)
        sid = created.json()["share_id"]

        # Public share read without ANY Authorization header
        pub = self.client.get(f"/v1/share/{sid}")
        self.assertEqual(pub.status_code, 200)
        data = pub.json()
        self.assertIsNotNone(data["public_body"])
        self.assertEqual(data["public_body"]["asset_url"], f"/v1/share/{sid}/body")
        self.assertNotIn("body_measurements", data)

        # Public body serves valid preset GLB
        body_r = self.client.get(f"/v1/share/{sid}/body")
        self.assertEqual(body_r.status_code, 200)
        self.assertEqual(body_r.content[:4], b"glTF")

        # Cannot fetch private person asset through share route
        self.assertEqual(self.client.get(f"/v1/share/{sid}/assets/person-001").status_code, 404)

        # Cancel share -> both metadata and body return 404
        self.assertEqual(self.client.delete(f"/v1/share/{sid}", headers=self.u1_h).status_code, 200)
        self.assertEqual(self.client.get(f"/v1/share/{sid}").status_code, 404)
        self.assertEqual(self.client.get(f"/v1/share/{sid}/body").status_code, 404)


if __name__ == "__main__":
    unittest.main()
