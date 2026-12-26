"""V2.3.1 Task 1 TDD tests: adaptation algorithm/cache version upgrade invalidation.

Simulates an existing valid v2.2 cache entry on disk (without checking out git
history) and verifies that the upgraded version recomputes on first request,
matches a fresh empty cache dir byte-for-byte, preserves historical files,
rejects stale cross-version inner_adaptation_key references, self-heals
corrupted entries, handles same-key concurrency, and preserves owner isolation.
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SERVER_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = SERVER_DIR.parent
for p in (str(SERVER_DIR), str(REPO_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi.testclient import TestClient  # noqa: E402

import app as app_mod  # noqa: E402
import db  # noqa: E402
import garment_fit_service as gfs  # noqa: E402
from importer import import_package  # noqa: E402
from reconstruction.garment_adaptation import ADAPTATION_ALGO_VERSION  # noqa: E402
from seed_v2_catalog import seed_v2_catalog  # noqa: E402


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class TestV231CacheUpgradeInvalidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkg_dir = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"
        cls.presets_root = REPO_DIR / "shared-models" / "body-presets"
        cls.catalog = json.loads((REPO_DIR / "docs" / "v2-ecommerce" / "catalog-v2-8products.json").read_text(encoding="utf-8"))
        cls.presets = {
            p["preset_id"]: p
            for p in json.loads((REPO_DIR / "docs" / "v2-ecommerce" / "body-presets-v2.json").read_text(encoding="utf-8"))["presets"]
        }
        cls.products = {p["product_id"]: p for p in cls.catalog["products"]}
        cls.body_bytes = (REPO_DIR / cls.presets["preset-l"]["asset_file"]).read_bytes()
        cls.bottom_bytes = (cls.pkg_dir / "bottom-002.glb").read_bytes()
        cls.inner_bytes = (cls.pkg_dir / "top-002.glb").read_bytes()
        cls.fake_old_glb = b"glTF\x02\x00\x00\x00\x14\x00\x00\x00OLD_V22_STALE_BIN!"

    def _seed_old_v22_entry(
        self,
        cache_dir: Path,
        *,
        garment_bytes: bytes,
        product_id: str,
        slot: str,
        target_size: str,
        owner_scope: str = "public",
    ) -> tuple[str, Path, Path]:
        prod = self.products[product_id]
        old_key = gfs.build_cache_key(
            body_digest=_sha256(self.body_bytes),
            garment_digest=_sha256(garment_bytes),
            product_id=product_id,
            target_size=target_size,
            owner_scope=owner_scope,
            slot=slot,
            asset_version="",
            reference_size="M",
            size_chart=prod["size_chart"],
            body_measurements=self.presets["preset-l"],
            algo_version="garment-adapt-v2.2",
            metric_version="metric-v2.2",
            schema_version="cache-v2.2",
        )
        cache_dir.mkdir(parents=True, exist_ok=True)
        glb_path = cache_dir / f"{old_key}.glb"
        meta_path = cache_dir / f"{old_key}.json"
        glb_path.write_bytes(self.fake_old_glb)
        meta = {
            "schema_version": "cache-v2.2",
            "product_id": product_id,
            "asset_version": "",
            "slot": slot,
            "target_size": target_size,
            "body_digest": _sha256(self.body_bytes),
            "garment_digest": _sha256(garment_bytes),
            "owner_scope": owner_scope,
            "glb_sha256": _sha256(self.fake_old_glb),
            "size_bytes": len(self.fake_old_glb),
            "report": {
                "algo_version": "garment-adapt-v2.2",
                "metric_version": "metric-v2.2",
                "slot": slot,
                "target_size": target_size,
                "layer_conflict_level": "none",
            },
        }
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        return old_key, glb_path, meta_path

    def test_upgrade_does_not_hit_old_v22_cache_and_matches_fresh_dir(self):
        with tempfile.TemporaryDirectory(prefix="ootd_v231_upg_") as tmp:
            upgrade_dir = Path(tmp) / "upgrade"
            fresh_dir = Path(tmp) / "fresh"
            old_key, old_glb_path, old_meta_path = self._seed_old_v22_entry(
                upgrade_dir,
                garment_bytes=self.bottom_bytes,
                product_id="sku-bottom-002",
                slot="bottom",
                target_size="L",
                owner_scope="public",
            )
            prod = self.products["sku-bottom-002"]
            # Must NOT stay on v2.2 version string
            self.assertNotEqual(ADAPTATION_ALGO_VERSION, "garment-adapt-v2.2")
            self.assertNotEqual(gfs.CACHE_SCHEMA_VERSION, "cache-v2.2")

            first = gfs.adapt_and_cache(
                cache_dir=upgrade_dir,
                garment_glb_bytes=self.bottom_bytes,
                body_glb_bytes=self.body_bytes,
                product_id="sku-bottom-002",
                slot="bottom",
                body_measurements=self.presets["preset-l"],
                target_size="L",
                size_chart=prod["size_chart"],
                owner_scope="public",
            )
            self.assertFalse(first["cached"], "升级后首次请求必须重算，不得命中旧 v2.2 缓存")
            self.assertNotEqual(first["cache_key"], old_key, "升级后缓存键必须与旧 v2.2 键区分")
            self.assertNotEqual(first["glb_sha256"], _sha256(self.fake_old_glb))
            self.assertTrue(old_glb_path.is_file() and old_meta_path.is_file(), "历史旧缓存文件不应被删除")

            fresh = gfs.adapt_and_cache(
                cache_dir=fresh_dir,
                garment_glb_bytes=self.bottom_bytes,
                body_glb_bytes=self.body_bytes,
                product_id="sku-bottom-002",
                slot="bottom",
                body_measurements=self.presets["preset-l"],
                target_size="L",
                size_chart=prod["size_chart"],
                owner_scope="public",
            )
            self.assertFalse(fresh["cached"])
            self.assertEqual(first["cache_key"], fresh["cache_key"])
            self.assertEqual(first["glb_sha256"], fresh["glb_sha256"])

            second = gfs.adapt_and_cache(
                cache_dir=upgrade_dir,
                garment_glb_bytes=self.bottom_bytes,
                body_glb_bytes=self.body_bytes,
                product_id="sku-bottom-002",
                slot="bottom",
                body_measurements=self.presets["preset-l"],
                target_size="L",
                size_chart=prod["size_chart"],
                owner_scope="public",
            )
            self.assertTrue(second["cached"], "第二次请求必须命中新版本缓存")
            self.assertEqual(second["cache_key"], first["cache_key"])
            self.assertEqual(second["glb_sha256"], fresh["glb_sha256"])

    def test_stale_cross_version_inner_ref_rejected(self):
        with tempfile.TemporaryDirectory(prefix="ootd_v231_ref_") as tmp:
            cache_dir = Path(tmp) / "cache"
            old_inner_key, _, _ = self._seed_old_v22_entry(
                cache_dir,
                garment_bytes=self.inner_bytes,
                product_id="sku-top-002",
                slot="inner_top",
                target_size="L",
                owner_scope="public",
            )
            with self.assertRaises(ValueError):
                gfs.resolve_cached_adapted_glb(
                    cache_dir=cache_dir,
                    cache_key=old_inner_key,
                    expected_body_digest=_sha256(self.body_bytes),
                    expected_owner_scope="public",
                    target_slot="outerwear",
                    expected_inner_size="L",
                    expected_inner_product_id="sku-top-002",
                )

    def test_corrupted_cache_self_heals_and_concurrency_and_isolation(self):
        with tempfile.TemporaryDirectory(prefix="ootd_v231_edge_") as tmp:
            cache_dir = Path(tmp) / "cache"
            prod = self.products["sku-bottom-002"]

            def _run(owner: str):
                return gfs.adapt_and_cache(
                    cache_dir=cache_dir,
                    garment_glb_bytes=self.bottom_bytes,
                    body_glb_bytes=self.body_bytes,
                    product_id="sku-bottom-002",
                    slot="bottom",
                    body_measurements=self.presets["preset-l"],
                    target_size="L",
                    size_chart=prod["size_chart"],
                    owner_scope=owner,
                )

            # 1) Same-key concurrency
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
                results = list(ex.map(_run, ["user-a"] * 4))
            keys = {r["cache_key"] for r in results}
            shas = {r["glb_sha256"] for r in results}
            self.assertEqual(len(keys), 1)
            self.assertEqual(len(shas), 1)
            key_a = next(iter(keys))
            sha_a = next(iter(shas))

            # 2) Owner isolation: user-b cannot read or reference user-a's entry
            with self.assertRaises(PermissionError):
                gfs.check_cache_entry_access(cache_dir, key_a, caller_scope="user-b")
            with self.assertRaises(PermissionError):
                gfs.resolve_cached_adapted_glb(
                    cache_dir=cache_dir,
                    cache_key=key_a,
                    expected_owner_scope="user-b",
                )

            # 3) Corrupted GLB self-heals on next call
            (cache_dir / f"{key_a}.glb").write_bytes(b"glTF_CORRUPTED_BYTES")
            healed = _run("user-a")
            self.assertFalse(healed["cached"])
            self.assertEqual(healed["cache_key"], key_a)
            self.assertEqual(healed["glb_sha256"], sha_a)

    def test_http_upgrade_download_sha_and_stale_inner_ref_422(self):
        with tempfile.TemporaryDirectory(prefix="ootd_v231_http_") as tmp:
            tp = Path(tmp)
            db_path = tp / "test.db"
            assets_root = tp / "assets"
            jobs_root = tp / "jobs"
            env = {
                "OOTD_DB_PATH": str(db_path),
                "OOTD_ASSETS_ROOT": str(assets_root),
                "OOTD_JOBS_ROOT": str(jobs_root),
                "OOTD_BODY_PRESETS_ROOT": str(self.presets_root),
                "OOTD_AI_MODE": "mock",
                "OOTD_AUTH_TOKENS_JSON": json.dumps(
                    {
                        "tok-c1": {"principal_id": "user-c1", "role": "consumer"},
                        "tok-c2": {"principal_id": "user-c2", "role": "consumer"},
                    }
                ),
            }
            conn = db.connect(db_path)
            db.init_db(conn)
            import_package(conn, self.pkg_dir, assets_root, expected_garments=8)
            seed_v2_catalog(conn)
            conn.close()
            with mock.patch.dict(os.environ, env, clear=False):
                client = TestClient(
                    app_mod.create_app(
                        db_path=db_path,
                        assets_root=assets_root,
                        jobs_root=jobs_root,
                    )
                )
                h1 = {"Authorization": "Bearer tok-c1"}
                h2 = {"Authorization": "Bearer tok-c2"}
                cache_dir = assets_root / ".adapted_cache"
                old_inner_key, _, _ = self._seed_old_v22_entry(
                    cache_dir,
                    garment_bytes=self.inner_bytes,
                    product_id="sku-top-002",
                    slot="inner_top",
                    target_size="L",
                    owner_scope="public",
                )
                # Bottom upgrade check via HTTP download SHA
                r1 = client.post(
                    "/v1/garments/adapt",
                    headers=h1,
                    json={"product_id": "sku-bottom-002", "preset_id": "preset-l", "size": "L"},
                )
                self.assertEqual(r1.status_code, 200, r1.text)
                j1 = r1.json()
                self.assertFalse(j1["cached"])
                dl1 = client.get(j1["adapted_asset_url"], headers=h1)
                self.assertEqual(dl1.status_code, 200)
                self.assertEqual(_sha256(dl1.content), j1["glb_sha256"])

                # Second request hits new cache
                r2 = client.post(
                    "/v1/garments/adapt",
                    headers=h1,
                    json={"product_id": "sku-bottom-002", "preset_id": "preset-l", "size": "L"},
                )
                self.assertEqual(r2.status_code, 200)
                self.assertTrue(r2.json()["cached"])
                self.assertEqual(r2.json()["glb_sha256"], j1["glb_sha256"])

                # Stale cross-version inner_adaptation_key rejected
                r_stale = client.post(
                    "/v1/garments/adapt",
                    headers=h1,
                    json={
                        "product_id": "sku-outer-001",
                        "preset_id": "preset-l",
                        "size": "L",
                        "inner_adaptation_key": old_inner_key,
                        "expected_inner_product_id": "sku-top-002",
                        "expected_inner_size": "L",
                    },
                )
                self.assertIn(r_stale.status_code, (400, 409, 422), r_stale.text)

                # Another user cannot read private custom/user-scoped entry if created
                old_priv_key, _, _ = self._seed_old_v22_entry(
                    cache_dir,
                    garment_bytes=self.bottom_bytes,
                    product_id="sku-bottom-002",
                    slot="bottom",
                    target_size="L",
                    owner_scope="user-c1",
                )
                r_forbid = client.get(f"/v1/garments/adapted/{old_priv_key}", headers=h2)
                self.assertEqual(r_forbid.status_code, 403, r_forbid.text)


if __name__ == "__main__":
    unittest.main()
