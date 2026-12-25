"""Isolated HTTP & cache-contract tests for V2.2 T03/T04/T05."""

from __future__ import annotations

import concurrent.futures
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

SERVER_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = SERVER_DIR.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

import app as app_module  # noqa: E402
import db  # noqa: E402
from garment_fit_service import (  # noqa: E402
    adapt_and_cache,
    build_cache_key,
    check_cache_entry_access,
)
from seed_v2_catalog import seed_v2_catalog  # noqa: E402
from importer import import_package  # noqa: E402

EIGHT_SKU_DIR = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"


class TestV22LayeredContract(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ootd_v22_contract_")
        root = Path(self._tmp.name)
        self.db_path = root / "test.db"
        self.assets_root = root / "assets"
        self.jobs_root = root / "jobs"
        self.cache_dir = self.assets_root / ".adapted_cache"
        self.token = "tok-v22-contract"
        conn = db.connect(self.db_path)
        db.init_db(conn)
        import_package(conn, EIGHT_SKU_DIR, self.assets_root, expected_garments=8)
        seed_v2_catalog(conn)
        conn.close()
        self.app = app_module.create_app(
            db_path=self.db_path,
            assets_root=self.assets_root,
            jobs_root=self.jobs_root,
            token=self.token,
        )
        self.client = TestClient(self.app)
        self.headers = {"Authorization": f"Bearer {self.token}"}

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _adapt_pair(self, preset: str, in_pid: str, in_sz: str, out_pid: str, out_sz: str):
        r_in = self.client.post(
            "/v1/garments/adapt",
            headers=self.headers,
            json={"product_id": in_pid, "preset_id": preset, "size": in_sz},
        )
        self.assertEqual(r_in.status_code, 200, r_in.text)
        in_body = r_in.json()
        r_out_cold = self.client.post(
            "/v1/garments/adapt",
            headers=self.headers,
            json={
                "product_id": out_pid,
                "preset_id": preset,
                "size": out_sz,
                "inner_adaptation_key": in_body["cache_key"],
                "expected_inner_product_id": in_pid,
                "expected_inner_size": in_sz,
            },
        )
        self.assertEqual(r_out_cold.status_code, 200, r_out_cold.text)
        r_out_warm = self.client.post(
            "/v1/garments/adapt",
            headers=self.headers,
            json={
                "product_id": out_pid,
                "preset_id": preset,
                "size": out_sz,
                "inner_adaptation_key": in_body["cache_key"],
                "expected_inner_product_id": in_pid,
                "expected_inner_size": in_sz,
            },
        )
        self.assertEqual(r_out_warm.status_code, 200, r_out_warm.text)
        return in_body, r_out_cold.json(), r_out_warm.json()

    def test_cases_01_02_03_06_08_match_expected_levels_and_cold_warm_cache(self):
        expected = [
            ("preset-m", "sku-top-002", "M", "sku-outer-001", "M", "none", "render"),
            ("preset-m", "sku-top-002", "XL", "sku-outer-001", "M", "incompatible", "keep_previous_and_prompt"),
            ("preset-l", "sku-top-002", "L", "sku-outer-001", "L", "none", "render"),
            ("preset-l", "sku-top-001", "XL", "sku-outer-001", "L", "warning", "render_with_warning"),
            ("preset-m", "sku-top-002", "XL", "sku-outer-002", "M", "incompatible", "keep_previous_and_prompt"),
        ]
        for preset, ipid, isz, opid, osz, exp_lvl, exp_act in expected:
            with self.subTest(preset=preset, inner=f"{ipid}:{isz}", outer=f"{opid}:{osz}"):
                _, cold, warm = self._adapt_pair(preset, ipid, isz, opid, osz)
                self.assertFalse(cold["cached"])
                self.assertTrue(warm["cached"])
                self.assertEqual(cold["glb_sha256"], warm["glb_sha256"])
                self.assertEqual(cold["report"]["layer_conflict_level"], exp_lvl)
                self.assertEqual(warm["report"]["layer_conflict_level"], exp_lvl)
                self.assertEqual(cold["report"]["recommended_client_action"], exp_act)
                self.assertEqual(warm["report"]["recommended_client_action"], exp_act)
                self.assertEqual(cold["report"]["layer_validation_status"], "verified")

    def test_stale_inner_reference_rejected_after_chart_edit_size_delete_or_offline(self):
        in_body, _, _ = self._adapt_pair("preset-m", "sku-top-002", "M", "sku-outer-001", "M")
        # 1) Mutate inner size_chart row in DB (same GLB file) -> stale inner key must return 422
        conn = db.connect(self.db_path)
        prod = db.get_merchant_product(conn, "sku-top-002")
        chart = dict(prod["size_chart"])
        chart["M"] = dict(chart["M"], chest_cm=122.0)
        db.upsert_merchant_product(
            conn,
            product_id=prod["product_id"],
            merchant_id=prod["merchant_id"],
            person_id=prod["person_id"],
            catalog_version=prod["catalog_version"],
            asset_id=prod["asset_id"],
            brand=prod["brand"],
            price_cents=prod["price_cents"],
            currency=prod["currency"],
            fabric=prod["fabric"],
            care_tip=prod["care_tip"],
            style_tip=prod["style_tip"],
            size_chart=chart,
            listing_status="published",
        )
        conn.commit()
        conn.close()

        r_stale = self.client.post(
            "/v1/garments/adapt",
            headers=self.headers,
            json={
                "product_id": "sku-outer-001",
                "preset_id": "preset-m",
                "size": "M",
                "inner_adaptation_key": in_body["cache_key"],
            },
        )
        self.assertEqual(r_stale.status_code, 422, r_stale.text)

        # 2) Re-adapt inner with new 122cm chest -> outer M (110cm) MUST now be incompatible!
        _, new_out, _ = self._adapt_pair("preset-m", "sku-top-002", "M", "sku-outer-001", "M")
        self.assertEqual(new_out["report"]["layer_conflict_level"], "incompatible")
        self.assertEqual(new_out["report"]["recommended_client_action"], "keep_previous_and_prompt")

        # 3) Delete size M -> 422
        conn = db.connect(self.db_path)
        chart2 = dict(chart)
        del chart2["M"]
        db.upsert_merchant_product(
            conn,
            product_id=prod["product_id"],
            merchant_id=prod["merchant_id"],
            person_id=prod["person_id"],
            catalog_version=prod["catalog_version"],
            asset_id=prod["asset_id"],
            brand=prod["brand"],
            price_cents=prod["price_cents"],
            currency=prod["currency"],
            fabric=prod["fabric"],
            care_tip=prod["care_tip"],
            style_tip=prod["style_tip"],
            size_chart=chart2,
            listing_status="published",
        )
        conn.commit()
        conn.close()
        r_del = self.client.post(
            "/v1/garments/adapt",
            headers=self.headers,
            json={"product_id": "sku-top-002", "preset_id": "preset-m", "size": "M"},
        )
        self.assertEqual(r_del.status_code, 422)

    def test_legacy_inner_asset_id_marked_unverified_not_passed(self):
        r = self.client.post(
            "/v1/garments/adapt",
            headers=self.headers,
            json={
                "product_id": "sku-outer-001",
                "preset_id": "preset-m",
                "size": "M",
                "inner_asset_id": "top-002",
            },
        )
        self.assertEqual(r.status_code, 200, r.text)
        rep = r.json()["report"]
        self.assertEqual(rep["layer_validation_status"], "unverified")
        self.assertNotEqual(rep["layer_conflict_level"], "none")
        self.assertIn("叠穿尚未校验", " ".join(rep["layer_conflict_reasons"]))

    def test_cache_key_isolates_owner_scope_and_inner_chart_and_fails_closed(self):
        k_pub = build_cache_key(
            body_digest="a" * 64,
            garment_digest="b" * 64,
            product_id="sku-outer-001",
            target_size="M",
            inner_digest="c" * 64,
            inner_size_row={"chest_cm": 98.0},
            owner_scope="public",
            slot="outerwear",
        )
        k_priv = build_cache_key(
            body_digest="a" * 64,
            garment_digest="b" * 64,
            product_id="sku-outer-001",
            target_size="M",
            inner_digest="c" * 64,
            inner_size_row={"chest_cm": 98.0},
            owner_scope="user:u1",
            slot="outerwear",
        )
        k_chart = build_cache_key(
            body_digest="a" * 64,
            garment_digest="b" * 64,
            product_id="sku-outer-001",
            target_size="M",
            inner_digest="c" * 64,
            inner_size_row={"chest_cm": 115.0},
            owner_scope="public",
            slot="outerwear",
        )
        self.assertNotEqual(k_pub, k_priv)
        self.assertNotEqual(k_pub, k_chart)

        # Fail-closed when metadata JSON is missing or corrupted
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        orphan_key = "1" * 40
        (self.cache_dir / f"{orphan_key}.glb").write_bytes(b"glTF" + b"\x00" * 16)
        with self.assertRaises(PermissionError):
            check_cache_entry_access(self.cache_dir, orphan_key, "public")

        corrupt_key = "2" * 40
        (self.cache_dir / f"{corrupt_key}.glb").write_bytes(b"glTF" + b"\x00" * 16)
        (self.cache_dir / f"{corrupt_key}.json").write_text("{not-json", encoding="utf-8")
        with self.assertRaises(PermissionError):
            check_cache_entry_access(self.cache_dir, corrupt_key, "public")

    def test_concurrent_same_key_coalesces_cleanly(self):
        body_bytes = (REPO_DIR / "shared-models" / "body-presets" / "preset-M.glb").read_bytes()
        garment_bytes = (EIGHT_SKU_DIR / "top-002.glb").read_bytes()
        chart = {"M": {"chest_cm": 98.0, "shoulder_cm": 45.0, "length_cm": 68.5}}
        meas = {"height_cm": 175.0, "chest_cm": 92.0, "waist_cm": 76.0, "hip_cm": 92.0, "shoulder_cm": 44.5}

        def call(_):
            return adapt_and_cache(
                cache_dir=self.cache_dir,
                garment_glb_bytes=garment_bytes,
                body_glb_bytes=body_bytes,
                product_id="sku-top-002",
                slot="inner_top",
                body_measurements=meas,
                target_size="M",
                size_chart=chart,
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            results = list(ex.map(call, range(4)))
        shas = {r["glb_sha256"] for r in results}
        self.assertEqual(len(shas), 1)
        self.assertEqual(sum(1 for r in results if not r["cached"]), 1)
        self.assertEqual(sum(1 for r in results if r["cached"]), 3)


if __name__ == "__main__":
    unittest.main()
