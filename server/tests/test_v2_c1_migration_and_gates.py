"""V2 C-1 SQLite schema migration, dual-catalog isolation, and GLB integrity gate tests.

Covers:
1. Automatic lossless upgrade of a legacy V5 database (pre-catalog_source, pre-V2 tables);
2. Dual-catalog isolation ('personal' vs 'merchant') across DB, importer, and /v1/catalog;
3. Transactional roll-forward of merchant_products.catalog_version on version bump and
   automatic offline transition when a merchant garment is deleted;
4. body_presets and user_preferences CRUD and enum validation;
5. V2 A-1 GLB container integrity gates: unused bufferView dead bytes, missing NORMAL
   attributes, CLI --integrity-gate, and KHR_materials_specular/sheen upload blocking.
"""

from __future__ import annotations

import json
import sqlite3
import struct
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import trimesh
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_asset_validation import build_package, run_cli, valid_manifest, write_minimal_glb  # noqa: E402

import db  # noqa: E402
from app import create_app  # noqa: E402
from asset_validation import validate_package  # noqa: E402
from importer import (  # noqa: E402
    PackageInvalidError,
    delete_published_garment,
    import_package,
    publish_uploaded_asset,
)


def _patch_glb_json(glb_path: Path, mutator) -> bytes:
    """Read a GLB, apply ``mutator(js_dict, bin_bytes) -> (js_dict, bin_bytes)``, and write back."""
    raw = glb_path.read_bytes()
    c0_len, c0_type = struct.unpack_from("<II", raw, 12)
    assert c0_type == 0x4E4F534A
    js = json.loads(raw[20 : 20 + c0_len].decode("utf-8"))
    bin_off = 20 + c0_len
    if bin_off + 8 <= len(raw):
        c1_len, c1_type = struct.unpack_from("<II", raw, bin_off)
        assert c1_type == 0x004E4942
        bin_chunk = raw[bin_off + 8 : bin_off + 8 + c1_len]
    else:
        bin_chunk = b""

    js, bin_chunk = mutator(js, bin_chunk)
    js_bytes = json.dumps(js, separators=(",", ":")).encode("utf-8")
    while len(js_bytes) % 4 != 0:
        js_bytes += b" "
    pad = (4 - len(bin_chunk) % 4) % 4
    bin_chunk = bin_chunk + b"\x00" * pad

    total = 12 + 8 + len(js_bytes) + 8 + len(bin_chunk)
    out = bytearray(struct.pack("<III", 0x46546C67, 2, total))
    out += struct.pack("<II", len(js_bytes), 0x4E4F534A) + js_bytes
    out += struct.pack("<II", len(bin_chunk), 0x004E4942) + bin_chunk
    result = bytes(out)
    glb_path.write_bytes(result)
    return result


class TestV2C1MigrationAndIsolation(unittest.TestCase):
    def test_legacy_v5_db_auto_upgrades_losslessly(self):
        """A legacy V5 DB lacking catalog_source and V2 tables upgrades cleanly & idempotently."""
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "legacy_v5.db"
            conn = db.connect(db_path)
            try:
                # Seed an authentic pre-V2 V5 schema (no catalog_source, no V2 tables)
                conn.executescript(
                    """
                    CREATE TABLE catalog_versions (
                        person_id         TEXT NOT NULL,
                        catalog_version   TEXT NOT NULL,
                        pose_id           TEXT NOT NULL,
                        content_digest    TEXT NOT NULL,
                        storage_dir       TEXT NOT NULL,
                        published_at      TEXT NOT NULL,
                        display_name      TEXT NOT NULL DEFAULT '',
                        body_measurements TEXT NOT NULL DEFAULT '{}',
                        PRIMARY KEY (person_id, catalog_version)
                    );
                    CREATE TABLE assets (
                        person_id       TEXT NOT NULL,
                        catalog_version TEXT NOT NULL,
                        asset_id        TEXT NOT NULL,
                        asset_type      TEXT NOT NULL,
                        relative_file   TEXT NOT NULL,
                        source          TEXT NOT NULL,
                        display_name    TEXT,
                        tags            TEXT NOT NULL DEFAULT '[]',
                        available       INTEGER NOT NULL DEFAULT 0,
                        slot            TEXT NOT NULL DEFAULT 'inner_top',
                        layer           INTEGER NOT NULL DEFAULT 1,
                        covers_slots    TEXT NOT NULL DEFAULT '[]',
                        size_bytes      INTEGER NOT NULL,
                        sha256          TEXT NOT NULL,
                        PRIMARY KEY (person_id, catalog_version, asset_id),
                        FOREIGN KEY (person_id, catalog_version)
                            REFERENCES catalog_versions(person_id, catalog_version) ON DELETE CASCADE
                    );
                    CREATE TABLE recommender_usage (
                        day   TEXT PRIMARY KEY,
                        calls INTEGER NOT NULL DEFAULT 0
                    );
                    INSERT INTO catalog_versions
                    VALUES ('person-001', 'fullbody-2dgs-v5-final', 'standing-001', 'digest-v5',
                            '/tmp/v5', '2026-12-14T00:00:00Z', '标准模特', '{"measured":{"height_cm":168}}');
                    INSERT INTO assets
                    VALUES ('person-001', 'fullbody-2dgs-v5-final', 'person-001', 'person',
                            'person-001.glb', '2dgs-v5', '标准模特', '[]', 1, 'body', 0, '[]', 100, 'aaa');
                    INSERT INTO assets
                    VALUES ('person-001', 'fullbody-2dgs-v5-final', 'top-001', 'garment',
                            'top-001.glb', '2dgs-v5', '炭黑短袖', '["black"]', 1, 'inner_top', 1, '[]', 50, 'bbb');
                    """
                )

                # Run V2 init_db twice to verify both upgrade and idempotency
                db.init_db(conn)
                db.init_db(conn)

                tables = {
                    r["name"]
                    for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
                }
                for required in ("merchants", "merchant_products", "body_presets", "user_preferences"):
                    self.assertIn(required, tables)

                indexes = {
                    r["name"]
                    for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
                }
                self.assertIn("idx_assets_person_ver_source", indexes)
                self.assertIn("idx_merchant_products_status_merchant", indexes)

                rows = db.get_assets(conn, "person-001", "fullbody-2dgs-v5-final")
                self.assertEqual(len(rows), 2)
                for row in rows:
                    self.assertEqual(row["catalog_source"], "personal")
                persons = db.list_persons(conn)
                self.assertEqual(len(persons), 1)
                self.assertEqual(persons[0]["garment_count"], 1)
            finally:
                conn.close()

    def test_dual_catalog_isolation_and_merchant_product_binding(self):
        """Merchant and personal assets stay isolated in DB, /v1/catalog, and merchant_products."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            pkg = root / "pkg"
            pkg.mkdir()
            manifest = valid_manifest(
                assets=[
                    {
                        "asset_type": "person",
                        "asset_id": "person-001",
                        "relative_file": "person-001.glb",
                        "source": "2dgs-v5",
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
                        "asset_id": "outer-shop",
                        "relative_file": "outer-shop.glb",
                        "source": "merchant-scan",
                        "display_name": "商城新款连帽卫衣",
                        "tags": ["navy", "hoodie"],
                        "available": True,
                        "slot": "outerwear",
                        "layer": 2,
                        "covers_slots": ["inner_top"],
                        "catalog_source": "merchant",
                    },
                ]
            )
            files = {
                "person-001.glb": write_minimal_glb(pkg / "person-001.glb"),
                "top-personal.glb": write_minimal_glb(pkg / "top-personal.glb", scale=0.6),
                "outer-shop.glb": write_minimal_glb(pkg / "outer-shop.glb", scale=0.7),
            }
            build_package(pkg, manifest, files)

            db_path = root / "ootd.db"
            assets_root = root / "assets"
            conn = db.connect(db_path)
            try:
                db.init_db(conn)
                res = import_package(conn, pkg, assets_root, expected_garments=2)
                self.assertTrue(res.published)

                # DB-level source filtering
                personal_rows = db.get_assets(conn, "person-001", "v1", catalog_source="personal")
                merchant_rows = db.get_assets(conn, "person-001", "v1", catalog_source="merchant")
                self.assertEqual({r["asset_id"] for r in personal_rows}, {"person-001", "top-personal"})
                self.assertEqual({r["asset_id"] for r in merchant_rows}, {"outer-shop"})

                # Register merchant & verify strict cross-catalog isolation
                db.upsert_merchant(conn, merchant_id="m-001", shop_name="衣序示范店")
                with self.assertRaises(ValueError):
                    db.upsert_merchant_product(
                        conn,
                        product_id="sku-bad-personal",
                        merchant_id="m-001",
                        person_id="person-001",
                        catalog_version="v1",
                        asset_id="top-personal",
                        price_cents=9900,
                    )
                with self.assertRaises(ValueError):
                    db.upsert_merchant_product(
                        conn,
                        product_id="sku-bad-person",
                        merchant_id="m-001",
                        person_id="person-001",
                        catalog_version="v1",
                        asset_id="person-001",
                    )
                with self.assertRaises(sqlite3.IntegrityError):
                    db.upsert_merchant_product(
                        conn,
                        product_id="sku-unknown-merchant",
                        merchant_id="m-nonexistent",
                        person_id="person-001",
                        catalog_version="v1",
                        asset_id="outer-shop",
                    )

                sku = db.upsert_merchant_product(
                    conn,
                    product_id="sku-hoodie-001",
                    merchant_id="m-001",
                    person_id="person-001",
                    catalog_version="v1",
                    asset_id="outer-shop",
                    brand="Atelier Lab",
                    price_cents=19900,
                    fabric="100% 纯棉 380g",
                    care_tip="冷水反面机洗",
                    style_tip="适合配银色锁骨链",
                    size_chart={"M": {"chest_cm": 112, "shoulder_cm": 50, "length_cm": 68}},
                    listing_status="published",
                )
                self.assertEqual(sku["shop_name"], "衣序示范店")
                self.assertEqual(sku["size_chart"]["M"]["chest_cm"], 112)
                self.assertEqual(sku["catalog_source"], "merchant")

                listed = db.list_merchant_products(conn, listing_status="published", slot="outerwear")
                self.assertEqual([p["product_id"] for p in listed], ["sku-hoodie-001"])
                self.assertEqual(db.list_merchant_products(conn, slot="inner_top"), [])
            finally:
                conn.close()

            # HTTP /v1/catalog source filtering (always preserves person body mesh)
            app = create_app(
                db_path=db_path,
                assets_root=assets_root,
                jobs_root=root / "jobs",
                token="tkn",
            )
            client = TestClient(app)
            h = {"Authorization": "Bearer tkn"}

            cat_all = client.get("/v1/catalog?person_id=person-001", headers=h).json()
            self.assertEqual({a["asset_id"] for a in cat_all["assets"]}, {"person-001", "top-personal", "outer-shop"})
            by_id = {a["asset_id"]: a for a in cat_all["assets"]}
            self.assertEqual(by_id["top-personal"]["catalog_source"], "personal")
            self.assertEqual(by_id["outer-shop"]["catalog_source"], "merchant")

            cat_merchant = client.get("/v1/catalog?person_id=person-001&source=merchant", headers=h).json()
            self.assertEqual({a["asset_id"] for a in cat_merchant["assets"]}, {"person-001", "outer-shop"})

            cat_personal = client.get("/v1/catalog?person_id=person-001&source=personal", headers=h).json()
            self.assertEqual({a["asset_id"] for a in cat_personal["assets"]}, {"person-001", "top-personal"})

    def test_merchant_product_survives_catalog_version_bump_and_offline_on_delete(self):
        """Uploading another garment advances merchant SKU FK to new catalog_version; deleting marks it offline."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db_path = root / "ootd.db"
            assets_root = root / "assets"
            glb = write_minimal_glb(root / "sample.glb")
            conn = db.connect(db_path)
            try:
                db.init_db(conn)
                publish_uploaded_asset(
                    conn,
                    assets_root,
                    person_id="person-001",
                    asset_type="person",
                    glb_bytes=glb,
                    display_name="标准人台",
                )
                up1 = publish_uploaded_asset(
                    conn,
                    assets_root,
                    person_id="person-001",
                    asset_type="garment",
                    glb_bytes=glb,
                    display_name="商家卫衣一号",
                    slot="outerwear",
                    asset_id="shop-outer-001",
                    catalog_source="merchant",
                )
                self.assertEqual(up1["catalog_source"], "merchant")
                v1 = up1["catalog_version"]

                db.upsert_merchant(conn, merchant_id="m-001", shop_name="测试服装店")
                db.upsert_merchant_product(
                    conn,
                    product_id="sku-001",
                    merchant_id="m-001",
                    person_id="person-001",
                    catalog_version=v1,
                    asset_id="shop-outer-001",
                    price_cents=15900,
                    listing_status="published",
                )

                # Upload a second personal garment -> catalog_version rolls to v2
                up2 = publish_uploaded_asset(
                    conn,
                    assets_root,
                    person_id="person-001",
                    asset_type="garment",
                    glb_bytes=glb,
                    display_name="个人旧内搭",
                    slot="inner_top",
                    asset_id="my-top-001",
                    catalog_source="personal",
                )
                v2 = up2["catalog_version"]
                self.assertNotEqual(v1, v2)

                # SKU automatically follows v2 and preserves catalog_source='merchant'
                sku_after_bump = db.get_merchant_product(conn, "sku-001")
                self.assertIsNotNone(sku_after_bump)
                self.assertEqual(sku_after_bump["catalog_version"], v2)
                self.assertEqual(sku_after_bump["listing_status"], "published")
                self.assertEqual(sku_after_bump["catalog_source"], "merchant")

                # Deleting the merchant garment takes the SKU offline cleanly
                delete_published_garment(
                    conn, assets_root, person_id="person-001", asset_id="shop-outer-001"
                )
                sku_after_del = db.get_merchant_product(conn, "sku-001")
                self.assertIsNotNone(sku_after_del)
                self.assertEqual(sku_after_del["listing_status"], "offline")
                self.assertEqual(db.list_merchant_products(conn, listing_status="published"), [])
            finally:
                conn.close()

    def test_body_presets_and_user_preferences_crud(self):
        with tempfile.TemporaryDirectory() as td:
            conn = db.connect(Path(td) / "v2.db")
            try:
                db.init_db(conn)
                db.upsert_body_preset(
                    conn,
                    preset_id="preset-l",
                    preset_kind="standard",
                    display_name="微胖 L",
                    height_cm=182.4,
                    weight_kg=80.0,
                    chest_cm=102.0,
                    waist_cm=90.0,
                    hip_cm=102.0,
                    shoulder_cm=48.0,
                    body_person_id="preset-L",
                )
                db.upsert_body_preset(
                    conn,
                    preset_id="preset-s",
                    preset_kind="standard",
                    display_name="偏瘦 S",
                    height_cm=165.3,
                    weight_kg=54.0,
                    chest_cm=84.0,
                    waist_cm=68.0,
                    hip_cm=86.0,
                    shoulder_cm=41.0,
                    body_person_id="preset-S",
                )
                presets = db.list_body_presets(conn, preset_kind="standard")
                self.assertEqual([p["preset_id"] for p in presets], ["preset-s", "preset-l"])
                self.assertEqual(presets[0]["shoulder_cm"], 41.0)

                pref = db.upsert_user_preferences(
                    conn,
                    user_key="anon-device-01",
                    preferred_colors=["navy", "white"],
                    avoid_colors=["red"],
                    preferred_styles=["commute", "minimal"],
                    warm_sensitivity="cold",
                    liked_outfits=[["top-001", "bottom-001"]],
                )
                self.assertEqual(pref["preferred_colors"], ["navy", "white"])
                self.assertEqual(pref["warm_sensitivity"], "cold")
                self.assertEqual(db.get_user_preferences(conn, "anon-device-01"), pref)
                self.assertIsNone(db.get_user_preferences(conn, "missing-user"))

                with self.assertRaises(ValueError):
                    db.upsert_user_preferences(conn, user_key="u2", warm_sensitivity="freezing")
            finally:
                conn.close()


def _write_clean_glb_with_normals(path: Path, scale: float = 0.5) -> bytes:
    """Export a clean GLB that includes NORMAL attributes and zero unused bufferViews."""
    box = trimesh.creation.box(extents=[scale, scale, scale])
    verts = np.asarray(box.vertices, dtype=np.float64)
    norms = verts / np.maximum(np.linalg.norm(verts, axis=1, keepdims=True), 1e-12)
    mesh = trimesh.Trimesh(vertices=verts, faces=box.faces, vertex_normals=norms, process=False)
    mesh.export(path, file_type="glb", include_normals=True)
    return path.read_bytes()


class TestV2GlbIntegrityGates(unittest.TestCase):
    def test_clean_glb_passes_integrity_gate(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            manifest = valid_manifest()
            files = {
                "person-001.glb": _write_clean_glb_with_normals(root / "person-001.glb"),
                "top-001.glb": _write_clean_glb_with_normals(root / "top-001.glb", scale=0.6),
                "top-002.glb": _write_clean_glb_with_normals(root / "top-002.glb", scale=0.6),
            }
            build_package(root, manifest, files)
            rep = validate_package(root, expected_garments=2, integrity_strict=True)
            self.assertTrue(rep.ok, msg=str(rep.errors))
            for a in rep.assets:
                self.assertEqual(a["unused_bufferview_bytes"], 0)
                self.assertEqual(a["unused_bufferview_count"], 0)
                self.assertTrue(a["has_normals"])
                self.assertEqual(a["primitives_missing_normal"], 0)

    def test_unused_bufferview_and_missing_normal_warn_default_and_block_strict(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            manifest = valid_manifest()
            files = {
                "person-001.glb": _write_clean_glb_with_normals(root / "person-001.glb"),
                "top-001.glb": _write_clean_glb_with_normals(root / "top-001.glb", scale=0.6),
                "top-002.glb": _write_clean_glb_with_normals(root / "top-002.glb", scale=0.6),
            }
            build_package(root, manifest, files)

            # Inject 256 dead bytes into top-001.glb via an unreferenced bufferView
            def add_dead_bv(js, binc):
                off = len(binc)
                binc = binc + b"\xAB" * 256
                js.setdefault("bufferViews", []).append(
                    {"buffer": 0, "byteOffset": off, "byteLength": 256}
                )
                js["buffers"][0]["byteLength"] = len(binc)
                return js, binc

            _patch_glb_json(root / "top-001.glb", add_dead_bv)

            # Strip NORMAL from top-002.glb
            def strip_normal(js, binc):
                for mesh in js.get("meshes", []):
                    for prim in mesh.get("primitives", []):
                        prim.get("attributes", {}).pop("NORMAL", None)
                return js, binc

            _patch_glb_json(root / "top-002.glb", strip_normal)

            # Default mode: backward-compatible (ok=True) with explicit metrics; unusedBV warns
            rep_soft = validate_package(root, expected_garments=2, integrity_strict=False)
            self.assertTrue(rep_soft.ok, msg=str(rep_soft.errors))
            by_id = {a["asset_id"]: a for a in rep_soft.assets}
            self.assertEqual(by_id["top-001"]["unused_bufferview_count"], 1)
            self.assertEqual(by_id["top-001"]["unused_bufferview_bytes"], 256)
            self.assertFalse(by_id["top-002"]["has_normals"])
            self.assertEqual(by_id["top-002"]["primitives_missing_normal"], 1)
            self.assertTrue(any("未引用 bufferView" in w for w in rep_soft.warnings))

            # Strict integrity gate: blocks both defects
            rep_strict = validate_package(root, expected_garments=2, integrity_strict=True)
            self.assertFalse(rep_strict.ok)
            self.assertTrue(any("未引用 bufferView" in e for e in rep_strict.errors), rep_strict.errors)
            self.assertTrue(any("NORMAL" in e for e in rep_strict.errors), rep_strict.errors)

            # CLI --integrity-gate exits 1
            cli_res = run_cli(str(root), "--expected-garments", "2", "--integrity-gate")
            self.assertEqual(cli_res.returncode, 1, cli_res.stdout + cli_res.stderr)

    def test_invalid_catalog_source_rejected_in_manifest(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            manifest = valid_manifest()
            manifest["assets"][1]["catalog_source"] = "illegal_source"
            files = {
                "person-001.glb": write_minimal_glb(root / "person-001.glb"),
                "top-001.glb": write_minimal_glb(root / "top-001.glb", scale=0.6),
                "top-002.glb": write_minimal_glb(root / "top-002.glb", scale=0.6),
            }
            build_package(root, manifest, files)
            rep = validate_package(root, expected_garments=2)
            self.assertFalse(rep.ok)
            self.assertTrue(any("catalog_source" in e for e in rep.errors))

    def test_single_upload_blocks_forbidden_filament_extensions(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            glb_path = root / "bad_ext.glb"
            write_minimal_glb(glb_path)

            def inject_specular(js, binc):
                js["extensionsUsed"] = ["KHR_materials_specular"]
                return js, binc

            bad_bytes = _patch_glb_json(glb_path, inject_specular)
            conn = db.connect(root / "ootd.db")
            try:
                db.init_db(conn)
                with self.assertRaises(PackageInvalidError) as ctx:
                    publish_uploaded_asset(
                        conn,
                        root / "assets",
                        person_id="person-001",
                        asset_type="person",
                        glb_bytes=bad_bytes,
                        display_name="非法扩展模型",
                    )
                self.assertIn("KHR_materials_specular", str(ctx.exception))
            finally:
                conn.close()


if __name__ == "__main__":
    unittest.main()
