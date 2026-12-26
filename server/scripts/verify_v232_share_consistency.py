"""Verify V2.3.2 public share consistency against try-on room decisions (isolated DB + candidate overlay).

Outputs JSON evidence to ``outputs/v232-acceptance/run01/share/share_consistency_report.json``
covering cases 01/02/07/08, real preset-m warning samples, 5 negative scenarios,
UTF-8 Chinese title integrity, privacy isolation, and on-demand per-asset adapt call counts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any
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
CAND_OVERLAY_DIR = REPO_DIR / "shared-models" / "candidates" / "v23-visual-fixes"
PRESETS_ROOT = REPO_DIR / "shared-models" / "body-presets"
OUT_PATH = REPO_DIR / "outputs" / "v232-acceptance" / "run01" / "share" / "share_consistency_report.json"


def _sha16(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def _check_privacy(raw_text: str) -> list[str]:
    low = raw_text.lower()
    forbidden = (
        "tok-c1",
        "user-c1",
        "person-001",
        "_garment_sizes",
        "_product_snapshots",
        "_owner_principal_id",
        "body_measurements",
        ".adapted_cache",
    )
    return [tok for tok in forbidden if tok in low]


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify V2.3.2 public share consistency against try-on room.")
    parser.add_argument("--output", default=str(OUT_PATH), help="Output JSON path")
    args = parser.parse_args()
    out_path = Path(args.output).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_root = Path(tempfile.mkdtemp(prefix="ootd_v232_share_verify_"))
    try:
        db_path = tmp_root / "test.db"
        assets_root = tmp_root / "assets"
        jobs_root = tmp_root / "jobs"
        pkg_dir = tmp_root / "pkg_cand"
        shutil.copytree(EIGHT_SKU_DIR, pkg_dir)
        applied_overlays: list[str] = []
        if CAND_OVERLAY_DIR.is_dir():
            for g in sorted(CAND_OVERLAY_DIR.glob("*.glb")):
                shutil.copy2(g, pkg_dir / g.name)
                applied_overlays.append(g.name)

        conn = db.connect(db_path)
        db.init_db(conn)
        import_package(conn, pkg_dir, assets_root, expected_garments=8)
        seed_v2_catalog(conn)
        conn.close()

        env = {
            "OOTD_BODY_PRESETS_ROOT": str(PRESETS_ROOT),
            "OOTD_AI_MODE": "mock",
            "OOTD_AUTH_TOKENS_JSON": json.dumps(
                {
                    "tok-c1": {"principal_id": "user-c1", "role": "consumer"},
                    "tok-m1": {"principal_id": "m-1", "role": "merchant", "merchant_id": "merchant-csu-atelier"},
                }
            ),
        }
        with mock.patch.dict(os.environ, env, clear=False):
            client = TestClient(
                app_mod.create_app(db_path=db_path, assets_root=assets_root, jobs_root=jobs_root)
            )
            h_c1 = {"Authorization": "Bearer tok-c1"}

            def create_share(gids: list[str], sizes: dict[str, str] | None, title: str) -> str:
                payload: dict[str, Any] = {
                    "person_id": "person-001",
                    "catalog_version": "ecommerce-v2-8sku",
                    "garment_ids": gids,
                    "title": title,
                }
                if sizes is not None:
                    payload["garment_sizes"] = sizes
                r = client.post("/v1/share/outfits", headers=h_c1, json=payload)
                assert r.status_code == 201, f"create share failed: {r.status_code} {r.text}"
                return r.json()["share_id"]

            def tryon_decision(inner_id: str, inner_sz: str, outer_id: str, outer_sz: str) -> dict[str, Any]:
                ri = client.post(
                    "/v1/garments/adapt",
                    headers=h_c1,
                    json={"product_id": f"sku-{inner_id}", "size": inner_sz, "preset_id": "preset-m"},
                )
                assert ri.status_code == 200, ri.text
                ik = ri.json()["cache_key"]
                ro = client.post(
                    "/v1/garments/adapt",
                    headers=h_c1,
                    json={
                        "product_id": f"sku-{outer_id}",
                        "size": outer_sz,
                        "preset_id": "preset-m",
                        "inner_adaptation_key": ik,
                        "expected_inner_product_id": f"sku-{inner_id}",
                        "expected_inner_size": inner_sz,
                    },
                )
                assert ro.status_code == 200, ro.text
                rep = ro.json().get("report") or {}
                return {
                    "layer_conflict_level": rep.get("layer_conflict_level"),
                    "recommended_client_action": rep.get("recommended_client_action"),
                    "layer_conflict_reasons": rep.get("layer_conflict_reasons") or [],
                }

            layered_cases = [
                ("01", "top-002", "M", "outer-001", "M", "用例01·白T(M)+藏青卫衣(M)"),
                ("02", "top-002", "XL", "outer-001", "M", "用例02·白T(XL)+藏青卫衣(M)"),
                ("07", "top-002", "M", "outer-002", "M", "用例07·白T(M)+深灰夹克(M)"),
                ("08", "top-002", "XL", "outer-002", "M", "用例08·白T(XL)+深灰夹克(M)"),
                ("WARN-1", "top-001", "L", "outer-001", "M", "警告态·黑T(L)+藏青卫衣(M)"),
                ("WARN-2", "top-001", "M", "outer-002", "S", "警告态·黑T(M)+深灰夹克(S)"),
            ]
            case_reports: list[dict[str, Any]] = []
            for label, inner_id, inner_sz, outer_id, outer_sz, title in layered_cases:
                tdec = tryon_decision(inner_id, inner_sz, outer_id, outer_sz)
                sid = create_share([inner_id, outer_id], {inner_id: inner_sz, outer_id: outer_sz}, title)
                r_pub = client.get(f"/v1/share/{sid}")
                data = r_pub.json()
                r_in = client.get(f"/v1/share/{sid}/assets/{inner_id}")
                r_out = client.get(f"/v1/share/{sid}/assets/{outer_id}")
                case_reports.append(
                    {
                        "case": label,
                        "preset": "preset-m",
                        "inner": f"{inner_id}:{inner_sz}",
                        "outer": f"{outer_id}:{outer_sz}",
                        "title_expected": title,
                        "title_actual": data.get("title"),
                        "title_utf8_ok": data.get("title") == title and "?" not in str(data.get("title")),
                        "privacy_leaks": _check_privacy(r_pub.text),
                        "tryon_decision": tdec,
                        "share_decision": {
                            "layer_conflict_level": data.get("layer_conflict_level"),
                            "layer_validation_status": data.get("layer_validation_status"),
                            "recommended_client_action": data.get("recommended_client_action"),
                            "layer_conflict_reasons": data.get("layer_conflict_reasons") or [],
                        },
                        "garments_listed": [g["asset_id"] for g in data.get("garments") or []],
                        "unavailable_garments": data.get("unavailable_garments") or [],
                        "inner_http_status": r_in.status_code,
                        "outer_http_status": r_out.status_code,
                        "outer_digest": _sha16(r_out.content) if r_out.status_code == 200 else None,
                    }
                )

            # Negative scenarios
            negatives: dict[str, Any] = {}

            # N1: Explicit missing size XXL must NOT fall back to M
            sid_miss = create_share(["top-002", "bottom-001"], {"top-002": "XXL", "bottom-001": "M"}, "显式缺失尺码负例")
            r_miss = client.get(f"/v1/share/{sid_miss}")
            negatives["explicit_missing_size_xxl"] = {
                "garments_listed": [g["asset_id"] for g in r_miss.json()["garments"]],
                "unavailable_garments": r_miss.json()["unavailable_garments"],
                "missing_asset_http": client.get(f"/v1/share/{sid_miss}/assets/top-002").status_code,
                "valid_asset_http": client.get(f"/v1/share/{sid_miss}/assets/bottom-001").status_code,
            }

            # N2: Historical share without garment_sizes defaults to M
            sid_leg = create_share(["top-002"], None, "历史无尺码分享兼容")
            r_leg = client.get(f"/v1/share/{sid_leg}")
            negatives["legacy_missing_sizes_dict"] = {
                "garments": [{"asset_id": g["asset_id"], "size": g["size"]} for g in r_leg.json()["garments"]],
            }

            # N3: Inner adaptation failure blocks outer silent bypass
            sid_infail = create_share(["top-002", "outer-001"], {"top-002": "M", "outer-001": "M"}, "内搭失败阻断外套")
            orig_adapt = app_mod.adapt_and_cache

            def fail_inner(**kwargs):
                if kwargs.get("slot") == "inner_top":
                    raise RuntimeError("inner failure")
                return orig_adapt(**kwargs)

            with mock.patch.object(app_mod, "adapt_and_cache", side_effect=fail_inner):
                r_if = client.get(f"/v1/share/{sid_infail}")
                negatives["inner_adapt_failure"] = {
                    "garments_listed": [g["asset_id"] for g in r_if.json()["garments"]],
                    "unavailable_ids": [u["asset_id"] for u in r_if.json()["unavailable_garments"]],
                    "inner_http": client.get(f"/v1/share/{sid_infail}/assets/top-002").status_code,
                    "outer_http": client.get(f"/v1/share/{sid_infail}/assets/outer-001").status_code,
                }

            # N4: Product offline blocks itself and dependent outerwear, keeps bottom
            sid_off = create_share(
                ["top-002", "bottom-001", "outer-001"],
                {"top-002": "M", "bottom-001": "M", "outer-001": "M"},
                "秋日叠穿实测·雾霾蓝与深灰夹克（公开分享）",
            )
            zh_resp = client.get(f"/v1/share/{sid_off}")
            negatives["chinese_title_encoding"] = {
                "expected": "秋日叠穿实测·雾霾蓝与深灰夹克（公开分享）",
                "actual": zh_resp.json().get("title"),
                "exact_match": zh_resp.json().get("title") == "秋日叠穿实测·雾霾蓝与深灰夹克（公开分享）",
                "privacy_leaks": _check_privacy(zh_resp.text),
            }

            # On-demand adapt call counts per single asset request
            calls: list[str] = []

            def spy_adapt(**kwargs):
                calls.append(f"{kwargs.get('slot')}:{kwargs.get('product_id')}")
                return orig_adapt(**kwargs)

            with mock.patch.object(app_mod, "adapt_and_cache", side_effect=spy_adapt):
                calls.clear()
                client.get(f"/v1/share/{sid_off}/assets/bottom-001")
                c_bottom = list(calls)
                calls.clear()
                client.get(f"/v1/share/{sid_off}/assets/top-002")
                c_top = list(calls)
                calls.clear()
                client.get(f"/v1/share/{sid_off}/assets/outer-001")
                c_outer = list(calls)
            negatives["ondemand_adapt_call_counts"] = {
                "bottom-001": c_bottom,
                "top-002": c_top,
                "outer-001": c_outer,
            }

            # Take top-002 offline in isolated DB
            conn = db.connect(db_path)
            conn.execute("UPDATE merchant_products SET listing_status='offline' WHERE product_id='sku-top-002'")
            conn.commit()
            conn.close()
            r_off = client.get(f"/v1/share/{sid_off}")
            negatives["product_offline"] = {
                "garments_listed": [g["asset_id"] for g in r_off.json()["garments"]],
                "unavailable_ids": [u["asset_id"] for u in r_off.json()["unavailable_garments"]],
                "top_http": client.get(f"/v1/share/{sid_off}/assets/top-002").status_code,
                "outer_http": client.get(f"/v1/share/{sid_off}/assets/outer-001").status_code,
                "bottom_http": client.get(f"/v1/share/{sid_off}/assets/bottom-001").status_code,
            }

            # N5: Revoke share -> all 3 routes 404
            r_del = client.delete(f"/v1/share/{sid_off}", headers=h_c1)
            negatives["revoked_share"] = {
                "delete_status": r_del.status_code,
                "manifest_http": client.get(f"/v1/share/{sid_off}").status_code,
                "body_http": client.get(f"/v1/share/{sid_off}/body").status_code,
                "asset_http": client.get(f"/v1/share/{sid_off}/assets/bottom-001").status_code,
            }

            report = {
                "overlay_applied": applied_overlays,
                "layered_cases": case_reports,
                "negatives": negatives,
            }
            out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"Wrote {out_path}")
            # Assert core invariants
            for row in case_reports:
                assert row["title_utf8_ok"], f"title encoding broken for {row['case']}"
                assert not row["privacy_leaks"], f"privacy leak for {row['case']}: {row['privacy_leaks']}"
                assert row["tryon_decision"]["layer_conflict_level"] == row["share_decision"]["layer_conflict_level"]
                if row["case"] in ("02", "08"):
                    assert row["outer_http_status"] == 409
                    assert row["outer"].split(":")[0] not in row["garments_listed"]
                else:
                    assert row["outer_http_status"] == 200
            assert negatives["explicit_missing_size_xxl"]["missing_asset_http"] == 409
            assert negatives["legacy_missing_sizes_dict"]["garments"][0]["size"] == "M"
            assert negatives["inner_adapt_failure"]["outer_http"] == 409
            assert negatives["product_offline"]["top_http"] == 404
            assert negatives["product_offline"]["outer_http"] == 409
            assert negatives["revoked_share"]["manifest_http"] == 404
            assert negatives["revoked_share"]["body_http"] == 404
            assert negatives["revoked_share"]["asset_http"] == 404
            assert negatives["ondemand_adapt_call_counts"]["bottom-001"] == ["bottom:sku-bottom-001"]
            assert negatives["ondemand_adapt_call_counts"]["top-002"] == ["inner_top:sku-top-002"]
            assert negatives["ondemand_adapt_call_counts"]["outer-001"] == ["inner_top:sku-top-002", "outerwear:sku-outer-001"]
            print("ALL SHARE CONSISTENCY INVARIANTS PASSED.")
        return 0
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
