"""Verification of L-2 locked catalog & body specs against C-1/C-2/C-3 backend.

Covers:
1. Full 8 products x 3 standard presets (24 pairs) matrix against real
   docs/v2-ecommerce/catalog-v2-8products.json & body-presets-v2.json, verifying
   preset-s -> S, preset-m -> M, preset-l -> L per 04-v2-catalog-and-body-spec.md §4;
2. Idempotent seed_v2_catalog() on both 6-garment (v2a) and 8-garment (A-4) catalogs,
   plus --preserve-personal-defaults mix-and-match mode;
3. Case-insensitive preset GLB lookup ('preset-s' -> 'preset-S.glb') and
   GET /v1/merchant/products listing drafts/offline SKUs for B-2 workbench.
"""

from __future__ import annotations

import json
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
from seed_v2_catalog import DEFAULT_CATALOG_SPEC, DEFAULT_PRESETS_SPEC, seed_v2_catalog  # noqa: E402


def _build_synthetic_l2_package(pkg_dir: Path, product_entries: list[dict], version: str) -> None:
    assets = [
        {
            "asset_type": "person",
            "asset_id": "person-001",
            "relative_file": "person-001.glb",
            "source": "synthetic-v2",
            "display_name": "我的形象",
        }
    ]
    files = {"person-001.glb": write_minimal_glb(pkg_dir / "person-001.glb")}
    for p in product_entries:
        aid = p["asset_id"]
        rel = f"{aid}.glb"
        assets.append(
            {
                "asset_type": "garment",
                "asset_id": aid,
                "relative_file": rel,
                "source": "synthetic-v2",
                "display_name": p["display_name"],
                "tags": p["tags"],
                "available": True,
                "slot": p["slot"],
                "layer": p["layer"],
                "covers_slots": p["covers_slots"],
            }
        )
        files[rel] = write_minimal_glb(pkg_dir / rel, scale=0.65)
    manifest = valid_manifest(assets=assets)
    manifest["catalog_version"] = version
    build_package(pkg_dir, manifest, files)


class TestL2SpecFitMatrixAndSeeder(unittest.TestCase):
    def test_all_8_l2_products_naturally_map_s_m_l_presets(self):
        """Every L-2 product (24 pairs total) must map preset-s->S, preset-m->M, preset-l->L."""
        presets_doc = json.loads(DEFAULT_PRESETS_SPEC.read_text(encoding="utf-8-sig"))
        catalog_doc = json.loads(DEFAULT_CATALOG_SPEC.read_text(encoding="utf-8-sig"))

        presets_by_id = {p["preset_id"]: p for p in presets_doc["presets"]}
        products = catalog_doc["products"]
        self.assertEqual(len(products), 8)

        expected_map = [("preset-s", "S"), ("preset-m", "M"), ("preset-l", "L")]
        for prod in products:
            for preset_id, expected_size in expected_map:
                preset = presets_by_id[preset_id]
                res = evaluate_fit(
                    product_id=prod["product_id"],
                    slot=prod["slot"],
                    size_chart=prod["size_chart"],
                    body_measurements=preset,
                    tags=prod.get("tags") or [],
                    display_name=prod.get("display_name") or "",
                )
                self.assertEqual(
                    res["recommended_size"],
                    expected_size,
                    msg=f"{prod['product_id']} ({prod['slot']}) on {preset_id}: got {res['recommended_size']}, details={res['details']}",
                )
                self.assertEqual(res["disclaimer"], DISCLAIMER_ZH)

    def test_seed_v2_catalog_6sku_8sku_mixmatch_and_b2_endpoints(self):
        catalog_doc = json.loads(DEFAULT_CATALOG_SPEC.read_text(encoding="utf-8-sig"))
        all_products = catalog_doc["products"]
        v2a_products = [p for p in all_products if p["asset_id"] not in ("top-003", "bottom-003")]
        self.assertEqual(len(v2a_products), 6)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db_path = root / "ootd.db"
            assets_root = root / "assets"
            presets_root = root / "body-presets"
            presets_root.mkdir()
            # Intentionally create uppercase preset-S.glb while L-2 uses lowercase preset-s
            preset_s_bytes = write_minimal_glb(presets_root / "preset-S.glb", scale=1.65)
            write_minimal_glb(presets_root / "preset-M.glb", scale=1.75)
            write_minimal_glb(presets_root / "preset-L.glb", scale=1.82)

            pkg6 = root / "pkg6"
            pkg6.mkdir()
            _build_synthetic_l2_package(pkg6, v2a_products, "v5-final-v2a")

            conn = db.connect(db_path)
            db.init_db(conn)
            import_package(conn, pkg6, assets_root, expected_garments=6)

            # Seed twice (idempotent) against 6-garment v2a catalog
            s1 = seed_v2_catalog(conn)
            s2 = seed_v2_catalog(conn)
            self.assertEqual(s1, s2)
            self.assertEqual(len(s1["presets_seeded"]), 4)
            self.assertEqual(len(s1["merchants_seeded"]), 2)
            self.assertEqual(len(s1["products_seeded"]), 6)
            self.assertEqual(s1["pending_a4_products"], ["sku-top-003", "sku-bottom-003"])

            # Now test preserve_personal_defaults mode on a separate temp DB
            db_mix_path = root / "mix.db"
            conn_mix = db.connect(db_mix_path)
            db.init_db(conn_mix)
            import_package(conn_mix, pkg6, root / "assets-mix", expected_garments=6)
            smix = seed_v2_catalog(conn_mix, preserve_personal_defaults=True)
            self.assertEqual(set(smix["personal_preserved"]), {"top-001", "bottom-001"})
            self.assertEqual(len(smix["products_seeded"]), 4)
            conn_mix.close()

            # Upgrade primary DB with full 8-garment A-4 package -> 8/8 seeded, 0 pending
            pkg8 = root / "pkg8"
            pkg8.mkdir()
            _build_synthetic_l2_package(pkg8, all_products, "ecommerce-v2-8sku")
            import_package(conn, pkg8, assets_root, expected_garments=8)
            s8 = seed_v2_catalog(conn)
            self.assertEqual(len(s8["products_seeded"]), 8)
            self.assertEqual(s8["pending_a4_products"], [])
            conn.close()

            # Test live API endpoints against the seeded 8-SKU DB
            app = create_app(
                db_path=db_path,
                assets_root=assets_root,
                jobs_root=root / "jobs",
                presets_root=presets_root,
                token="t",
            )
            client = TestClient(app)
            h = {"Authorization": "Bearer t"}

            # Case-insensitive preset-s -> preset-S.glb lookup & download
            rp = client.get("/v1/presets/bodies?kind=standard", headers=h)
            self.assertEqual(rp.status_code, 200)
            by_pid = {p["preset_id"]: p for p in rp.json()["presets"]}
            self.assertEqual(set(by_pid.keys()), {"preset-s", "preset-m", "preset-l"})
            for pid in ("preset-s", "preset-m", "preset-l"):
                self.assertTrue(by_pid[pid]["asset_available"], pid)
                self.assertEqual(by_pid[pid]["body_asset_url"], f"/v1/presets/bodies/{pid}/asset")
            dl = client.get("/v1/presets/bodies/preset-s/asset", headers=h)
            self.assertEqual(dl.status_code, 200)
            self.assertEqual(dl.content, preset_s_bytes)

            # Store returns all 8 published SKUs; merchant endpoint also shows drafts after PATCH
            st = client.get("/v1/store/products", headers=h)
            self.assertEqual(st.status_code, 200)
            self.assertEqual(st.json()["total"], 8)

            client.patch(
                "/v1/merchant/products/sku-top-003",
                json={"listing_status": "draft"},
                headers=h,
            )
            self.assertEqual(client.get("/v1/store/products", headers=h).json()["total"], 7)
            mp_all = client.get("/v1/merchant/products", headers=h).json()
            self.assertEqual(mp_all["total"], 8)
            mp_draft = client.get("/v1/merchant/products?listing_status=draft", headers=h).json()
            self.assertEqual([p["product_id"] for p in mp_draft["products"]], ["sku-top-003"])

            # End-to-end HTTP fit evaluation on newly seeded pants & shirt
            for sku_id in ("sku-top-003", "sku-outer-002", "sku-bottom-003"):
                for pid, exp in (("preset-s", "S"), ("preset-m", "M"), ("preset-l", "L")):
                    rf = client.post(
                        "/v1/fit/evaluate",
                        json={"product_id": sku_id, "preset_id": pid},
                        headers=h,
                    )
                    self.assertEqual(rf.status_code, 200, rf.text)
                    self.assertEqual(rf.json()["recommended_size"], exp, f"{sku_id} on {pid}")


if __name__ == "__main__":
    unittest.main()
