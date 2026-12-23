"""Idempotent L-2 V2 e-commerce catalog & body-preset seeder (C-1/C-2/C-3).

Reads the locked L-2 single-source-of-truth JSON specs:
  - ``docs/v2-ecommerce/body-presets-v2.json`` (4 body presets: preset-s/m/l + person-001)
  - ``docs/v2-ecommerce/catalog-v2-8products.json`` (2 demo shops + 8 cross-category SKUs)

Never fabricates missing 3D GLB files: any product whose ``asset_id`` is not yet
imported into the target person's current catalog (e.g. ``top-003`` / ``bottom-003``
prior to A-4 delivery) is reported honestly in ``pending_a4_products``.

Usage:
    python server/seed_v2_catalog.py [--db-path PATH] [--assets-root DIR]
                                     [--import-package DIR --expected-garments N]
                                     [--preserve-personal-defaults]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

SERVER_DIR = Path(__file__).resolve().parent
REPO_DIR = SERVER_DIR.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

import db
from importer import import_package

DEFAULT_PRESETS_SPEC = REPO_DIR / "docs" / "v2-ecommerce" / "body-presets-v2.json"
DEFAULT_CATALOG_SPEC = REPO_DIR / "docs" / "v2-ecommerce" / "catalog-v2-8products.json"


def seed_v2_catalog(
    conn,
    *,
    presets_spec_path: str | Path = DEFAULT_PRESETS_SPEC,
    catalog_spec_path: str | Path = DEFAULT_CATALOG_SPEC,
    person_id: str = "person-001",
    preserve_personal_defaults: bool = False,
    sync_asset_metadata: bool = True,
) -> dict[str, Any]:
    """Seed L-2 body presets, demo merchants, and available showcase products idempotently."""
    presets_doc = json.loads(Path(presets_spec_path).read_text(encoding="utf-8-sig"))
    catalog_doc = json.loads(Path(catalog_spec_path).read_text(encoding="utf-8-sig"))

    # 1. Seed body presets (normalized lowercase IDs per L-2 spec)
    presets_seeded: list[str] = []
    for entry in presets_doc.get("presets") or []:
        preset = db.upsert_body_preset(
            conn,
            preset_id=str(entry["preset_id"]).strip().lower(),
            preset_kind=str(entry["preset_kind"]).strip().lower(),
            display_name=str(entry["display_name"]).strip(),
            height_cm=float(entry["height_cm"]),
            weight_kg=float(entry["weight_kg"]),
            chest_cm=float(entry["chest_cm"]),
            waist_cm=float(entry["waist_cm"]),
            hip_cm=float(entry["hip_cm"]),
            shoulder_cm=float(entry.get("shoulder_cm", 44.0)),
            body_person_id=str(entry["body_person_id"]).strip().lower(),
        )
        presets_seeded.append(preset["preset_id"])

    # 2. Seed demo merchants
    merchants_seeded: list[str] = []
    for m in catalog_doc.get("merchants") or []:
        saved = db.upsert_merchant(
            conn,
            merchant_id=str(m["merchant_id"]).strip(),
            shop_name=str(m["shop_name"]).strip(),
            contact_hint=str(m.get("contact_hint") or "").strip(),
            status=str(m.get("status") or "active").strip(),
        )
        merchants_seeded.append(saved["merchant_id"])

    # 3. Seed products for all currently imported assets of person_id
    cur_ver = db.get_current_version(conn, person_id)
    if cur_ver is None:
        all_skus = [str(p["product_id"]) for p in (catalog_doc.get("products") or [])]
        return {
            "person_id": person_id,
            "catalog_version": None,
            "presets_seeded": presets_seeded,
            "merchants_seeded": merchants_seeded,
            "products_seeded": [],
            "personal_preserved": [],
            "pending_a4_products": all_skus,
        }

    catalog_version = cur_ver["catalog_version"]
    existing_assets = {
        r["asset_id"]: r
        for r in db.get_assets(conn, person_id, catalog_version)
        if r["asset_type"] == "garment"
    }
    personal_default_ids = set(
        (catalog_doc.get("personal_mixmatch_defaults") or {}).get("personal_asset_ids") or []
    )

    products_seeded: list[str] = []
    personal_preserved: list[str] = []
    pending_a4_products: list[str] = []

    for prod in catalog_doc.get("products") or []:
        product_id = str(prod["product_id"]).strip()
        asset_id = str(prod["asset_id"]).strip()
        if asset_id not in existing_assets:
            pending_a4_products.append(product_id)
            continue

        if preserve_personal_defaults and asset_id in personal_default_ids:
            conn.execute(
                "UPDATE assets SET catalog_source = 'personal' "
                "WHERE person_id = ? AND catalog_version = ? AND asset_id = ?",
                (person_id, catalog_version, asset_id),
            )
            conn.execute(
                "DELETE FROM merchant_products WHERE product_id = ?",
                (product_id,),
            )
            personal_preserved.append(asset_id)
            continue

        # Promote existing garment asset to merchant catalog source (and optionally align display/tags)
        if sync_asset_metadata:
            conn.execute(
                "UPDATE assets SET catalog_source = 'merchant', display_name = ?, tags = ? "
                "WHERE person_id = ? AND catalog_version = ? AND asset_id = ?",
                (
                    str(prod.get("display_name") or existing_assets[asset_id]["display_name"]),
                    json.dumps(prod.get("tags") or [], ensure_ascii=False),
                    person_id,
                    catalog_version,
                    asset_id,
                ),
            )
        else:
            conn.execute(
                "UPDATE assets SET catalog_source = 'merchant' "
                "WHERE person_id = ? AND catalog_version = ? AND asset_id = ?",
                (person_id, catalog_version, asset_id),
            )

        db.upsert_merchant_product(
            conn,
            product_id=product_id,
            merchant_id=str(prod["merchant_id"]).strip(),
            person_id=person_id,
            catalog_version=catalog_version,
            asset_id=asset_id,
            brand=str(prod.get("brand") or ""),
            price_cents=int(prod.get("price_cents") or 0),
            currency=str(prod.get("currency") or "CNY"),
            fabric=str(prod.get("fabric") or ""),
            care_tip=str(prod.get("care_tip") or ""),
            style_tip=str(prod.get("style_tip") or ""),
            size_chart=prod.get("size_chart") or {},
            listing_status=str(prod.get("listing_status") or "published"),
        )
        products_seeded.append(product_id)

    conn.commit()
    return {
        "person_id": person_id,
        "catalog_version": catalog_version,
        "presets_seeded": presets_seeded,
        "merchants_seeded": merchants_seeded,
        "products_seeded": products_seeded,
        "personal_preserved": personal_preserved,
        "pending_a4_products": pending_a4_products,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="按 L-2 规格 JSON 幂等写入衣序 2.0 体型预设与示范商品。")
    parser.add_argument("--db-path", default=None, help="覆盖 OOTD_DB_PATH")
    parser.add_argument("--assets-root", default=None, help="覆盖 OOTD_ASSETS_ROOT")
    parser.add_argument("--person-id", default="person-001", help="目标绑定人台 person_id（默认 person-001）")
    parser.add_argument("--presets-spec", default=str(DEFAULT_PRESETS_SPEC), help="body-presets-v2.json 路径")
    parser.add_argument("--catalog-spec", default=str(DEFAULT_CATALOG_SPEC), help="catalog-v2-8products.json 路径")
    parser.add_argument(
        "--import-package",
        default=None,
        help="可选：在写入种子前先整包导入指定资产包目录（如 shared-models/fullbody-2dgs-v5-final-v2a）",
    )
    parser.add_argument("--expected-garments", type=int, default=6, help="配合 --import-package 使用的期望成衣件数")
    parser.add_argument(
        "--preserve-personal-defaults",
        action="store_true",
        help="保留 personal_mixmatch_defaults（top-001/bottom-001）为 personal 旧衣，用于跨来源混搭演示",
    )
    args = parser.parse_args(argv)

    db_path = Path(args.db_path or os.environ.get("OOTD_DB_PATH") or (REPO_DIR / "outputs" / "ootd.db"))
    assets_root = Path(
        args.assets_root or os.environ.get("OOTD_ASSETS_ROOT") or (REPO_DIR / "outputs" / "server-assets")
    )

    conn = db.connect(db_path)
    db.init_db(conn)
    try:
        if args.import_package:
            import_package(conn, args.import_package, assets_root, expected_garments=args.expected_garments)
        summary = seed_v2_catalog(
            conn,
            presets_spec_path=args.presets_spec,
            catalog_spec_path=args.catalog_spec,
            person_id=args.person_id,
            preserve_personal_defaults=args.preserve_personal_defaults,
        )
    finally:
        conn.close()

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
