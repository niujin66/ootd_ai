"""V2.3.1 / V2.3.2 tests: public share independent adaptation, layered conflicts, and negative cases."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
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

import app as app_mod  # noqa: E402
import db  # noqa: E402
from importer import import_package  # noqa: E402
from seed_v2_catalog import seed_v2_catalog  # noqa: E402

EIGHT_SKU_DIR = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"
CAND_OVERLAY_DIR = REPO_DIR / "shared-models" / "candidates" / "v23-visual-fixes"
PRESETS_ROOT = REPO_DIR / "shared-models" / "body-presets"


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class TestV231PublicShareAdaptation(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ootd_v232_share_")
        root = Path(self._tmp.name)
        self.db_path = root / "test.db"
        self.assets_root = root / "assets"
        self.jobs_root = root / "jobs"
        # Build isolated temp package with candidate overlay (never touches original 8-SKU)
        self.pkg_dir = root / "pkg_cand"
        shutil.copytree(EIGHT_SKU_DIR, self.pkg_dir)
        if CAND_OVERLAY_DIR.is_dir():
            for g in CAND_OVERLAY_DIR.glob("*.glb"):
                shutil.copy2(g, self.pkg_dir / g.name)
        conn = db.connect(self.db_path)
        db.init_db(conn)
        import_package(conn, self.pkg_dir, self.assets_root, expected_garments=8)
        seed_v2_catalog(conn)
        conn.close()
        self.env_patch = mock.patch.dict(
            os.environ,
            {
                "OOTD_BODY_PRESETS_ROOT": str(PRESETS_ROOT),
                "OOTD_AI_MODE": "mock",
                "OOTD_AUTH_TOKENS_JSON": json.dumps(
                    {
                        "tok-c1": {"principal_id": "user-c1", "role": "consumer"},
                        "tok-m1": {"principal_id": "m-1", "role": "merchant", "merchant_id": "merchant-csu-atelier"},
                    }
                ),
            },
            clear=False,
        )
        self.env_patch.start()
        self.client = TestClient(
            app_mod.create_app(
                db_path=self.db_path,
                assets_root=self.assets_root,
                jobs_root=self.jobs_root,
            )
        )
        self.h_c1 = {"Authorization": "Bearer tok-c1"}
        self.h_m1 = {"Authorization": "Bearer tok-m1"}

    def tearDown(self) -> None:
        self.env_patch.stop()
        self._tmp.cleanup()

    def _create_share(self, garment_ids: list[str], garment_sizes: dict[str, str] | None = None, title: str = "测试分享") -> str:
        payload: dict[str, object] = {
            "person_id": "person-001",
            "catalog_version": "ecommerce-v2-8sku",
            "garment_ids": garment_ids,
            "title": title,
        }
        if garment_sizes is not None:
            payload["garment_sizes"] = garment_sizes
        r = self.client.post("/v1/share/outfits", headers=self.h_c1, json=payload)
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["share_id"]

    def _assert_no_private_leak(self, resp_text: str) -> None:
        low = resp_text.lower()
        for forbidden in (
            "tok-c1",
            "user-c1",
            "person-001",
            "_garment_sizes",
            "_product_snapshots",
            "_owner_principal_id",
            "body_measurements",
            ".adapted_cache",
        ):
            self.assertNotIn(forbidden, low)

    def test_public_share_adapts_independently_and_enforces_lifecycle(self):
        raw_top2 = (EIGHT_SKU_DIR / "top-002.glb").read_bytes()
        raw_top2_sha = _sha(raw_top2)
        zh_title = "秋日叠穿实测·雾霾蓝与深灰夹克（公开分享）"

        sid = self._create_share(
            ["outer-001", "top-002", "bottom-001"],
            garment_sizes={"top-002": "L", "bottom-001": "M", "outer-001": "L"},
            title=zh_title,
        )

        # Unauthenticated read + Chinese title encoding integrity
        r_pub = self.client.get(f"/v1/share/{sid}")
        self.assertEqual(r_pub.status_code, 200, r_pub.text)
        self._assert_no_private_leak(r_pub.text)

        data = r_pub.json()
        self.assertEqual(data["title"], zh_title)
        self.assertNotIn("?", data["title"])

        # Ordered inner_top -> bottom -> outerwear
        self.assertEqual([g["slot"] for g in data["garments"]], ["inner_top", "bottom", "outerwear"])
        top2 = data["garments"][0]
        self.assertTrue(top2["adapted"])
        self.assertEqual(top2["adaptation_status"], "public_preset_adapted")
        self.assertEqual(top2["size"], "L")
        self.assertEqual(top2["product_id"], "sku-top-002")
        self.assertEqual(top2["preset_id"], "preset-m")
        self.assertNotEqual(top2["sha256"], raw_top2_sha, "公开分享不得直接下发未适配原始 top-002.glb")

        # Download without auth matches declared adapted sha256
        dl_top2 = self.client.get(top2["asset_url"])
        self.assertEqual(dl_top2.status_code, 200)
        self.assertEqual(_sha(dl_top2.content), top2["sha256"])
        self.assertNotEqual(_sha(dl_top2.content), raw_top2_sha)

        # Public body works without auth
        self.assertEqual(self.client.get(f"/v1/share/{sid}/body").status_code, 200)

        # Take top-002 offline -> excluded, dependent outerwear also blocked, downloads fail
        r_off = self.client.patch(
            "/v1/merchant/products/sku-top-002",
            headers=self.h_m1,
            json={"listing_status": "offline"},
        )
        if r_off.status_code == 403:
            conn = db.connect(self.db_path)
            conn.execute("UPDATE merchant_products SET listing_status='offline' WHERE product_id='sku-top-002'")
            conn.commit()
            conn.close()
        r_pub2 = self.client.get(f"/v1/share/{sid}")
        self.assertEqual(r_pub2.status_code, 200)
        unavail_map = {u["asset_id"]: u for u in r_pub2.json()["unavailable_garments"]}
        self.assertIn("top-002", unavail_map)
        self.assertIn("outer-001", unavail_map, "内搭下架时依赖该内搭的外套不可静默当成无内搭展示")
        self.assertEqual(self.client.get(f"/v1/share/{sid}/assets/top-002").status_code, 404)
        self.assertEqual(self.client.get(f"/v1/share/{sid}/assets/outer-001").status_code, 409)
        # bottom-001 stays available
        self.assertEqual(self.client.get(f"/v1/share/{sid}/assets/bottom-001").status_code, 200)

        # Invalid share ID -> 404
        self.assertEqual(self.client.get("/v1/share/nonexistent00").status_code, 404)

        # Revoke share -> all 3 endpoints return 404
        self.assertEqual(self.client.delete(f"/v1/share/{sid}", headers=self.h_c1).status_code, 200)
        self.assertEqual(self.client.get(f"/v1/share/{sid}").status_code, 404)
        self.assertEqual(self.client.get(f"/v1/share/{sid}/body").status_code, 404)
        self.assertEqual(self.client.get(f"/v1/share/{sid}/assets/bottom-001").status_code, 404)

    def test_public_share_cases_01_02_07_08_enforce_layered_conflicts(self):
        cases = [
            ("01", "top-002", "M", "outer-001", "M", "none", "render", 200),
            ("02", "top-002", "XL", "outer-001", "M", "incompatible", "keep_previous_and_prompt", 409),
            ("07", "top-002", "M", "outer-002", "M", "none", "render", 200),
            ("08", "top-002", "XL", "outer-002", "M", "incompatible", "keep_previous_and_prompt", 409),
        ]
        for label, inner_id, inner_sz, outer_id, outer_sz, exp_level, exp_action, exp_outer_status in cases:
            with self.subTest(case=label):
                sid = self._create_share(
                    [inner_id, outer_id],
                    garment_sizes={inner_id: inner_sz, outer_id: outer_sz},
                    title=f"用例{label}·{inner_id}({inner_sz})+{outer_id}({outer_sz})",
                )
                r_pub = self.client.get(f"/v1/share/{sid}")
                self.assertEqual(r_pub.status_code, 200, r_pub.text)
                self._assert_no_private_leak(r_pub.text)
                data = r_pub.json()
                g_ids = [g["asset_id"] for g in data["garments"]]
                self.assertIn(inner_id, g_ids)
                self.assertEqual(data.get("layer_conflict_level"), exp_level)
                self.assertEqual(data.get("recommended_client_action"), exp_action)
                self.assertEqual(self.client.get(f"/v1/share/{sid}/assets/{inner_id}").status_code, 200)
                r_outer = self.client.get(f"/v1/share/{sid}/assets/{outer_id}")
                self.assertEqual(r_outer.status_code, exp_outer_status, f"case {label} outer status mismatch: {r_outer.text}")
                if exp_level == "incompatible":
                    self.assertNotIn(outer_id, g_ids, f"case {label}: 冲突外套不得列入可渲染 garments")
                    unavail = [u for u in data["unavailable_garments"] if u["asset_id"] == outer_id]
                    self.assertEqual(len(unavail), 1)
                    self.assertIn("这件外套与内搭尺码冲突，暂未展示", unavail[0]["reason"])
                    self.assertEqual(unavail[0].get("conflict_level"), "incompatible")
                else:
                    self.assertIn(outer_id, g_ids)

    def test_public_share_real_warning_sample_renders_with_readonly_warning(self):
        # Confirmed warning sample on preset-m from cand-288: top-001 L + outer-001 M
        sid = self._create_share(
            ["top-001", "outer-001"],
            garment_sizes={"top-001": "L", "outer-001": "M"},
            title="警告态公开分享实测",
        )
        r_pub = self.client.get(f"/v1/share/{sid}")
        self.assertEqual(r_pub.status_code, 200, r_pub.text)
        data = r_pub.json()
        self.assertEqual([g["asset_id"] for g in data["garments"]], ["top-001", "outer-001"])
        self.assertEqual(data.get("layer_conflict_level"), "warning")
        self.assertEqual(data.get("recommended_client_action"), "render_with_warning")
        self.assertTrue(data.get("layer_conflict_reasons"))
        outer_item = [g for g in data["garments"] if g["asset_id"] == "outer-001"][0]
        self.assertEqual(outer_item.get("layer_conflict_level"), "warning")
        self.assertEqual(self.client.get(f"/v1/share/{sid}/assets/outer-001").status_code, 200)

    def test_public_share_explicit_missing_size_never_silently_falls_back_to_m(self):
        # Explicit nonexistent size "XXL" must fail closed (NOT fall back to "M")
        sid_explicit = self._create_share(
            ["top-002", "bottom-001"],
            garment_sizes={"top-002": "XXL", "bottom-001": "M"},
            title="显式缺失尺码负例",
        )
        r_pub = self.client.get(f"/v1/share/{sid_explicit}")
        self.assertEqual(r_pub.status_code, 200)
        data = r_pub.json()
        self.assertEqual([g["asset_id"] for g in data["garments"]], ["bottom-001"])
        unavail = [u for u in data["unavailable_garments"] if u["asset_id"] == "top-002"]
        self.assertEqual(len(unavail), 1)
        self.assertIn("XXL", unavail[0]["reason"])
        self.assertEqual(self.client.get(f"/v1/share/{sid_explicit}/assets/top-002").status_code, 409)

        # Historical share WITHOUT garment_sizes keeps legacy default "M"
        sid_legacy = self._create_share(
            ["top-002"],
            garment_sizes=None,
            title="历史未传尺码分享兼容",
        )
        r_leg = self.client.get(f"/v1/share/{sid_legacy}")
        self.assertEqual(r_leg.status_code, 200)
        leg_items = r_leg.json()["garments"]
        self.assertEqual(len(leg_items), 1)
        self.assertEqual(leg_items[0]["size"], "M")

    def test_public_share_inner_failure_blocks_outer_silent_bypass(self):
        sid = self._create_share(
            ["top-002", "outer-001"],
            garment_sizes={"top-002": "M", "outer-001": "M"},
            title="内搭失败阻断外套测试",
        )
        orig_adapt = app_mod.adapt_and_cache

        def fail_inner_only(**kwargs):
            if kwargs.get("slot") == "inner_top":
                raise RuntimeError("inner boom")
            return orig_adapt(**kwargs)

        with mock.patch.object(app_mod, "adapt_and_cache", side_effect=fail_inner_only):
            r_pub = self.client.get(f"/v1/share/{sid}")
            self.assertEqual(r_pub.status_code, 200)
            data = r_pub.json()
            self.assertEqual(data["garments"], [])
            unavail_ids = {u["asset_id"] for u in data["unavailable_garments"]}
            self.assertEqual(unavail_ids, {"top-002", "outer-001"})
            self.assertEqual(self.client.get(f"/v1/share/{sid}/assets/top-002").status_code, 409)
            self.assertEqual(self.client.get(f"/v1/share/{sid}/assets/outer-001").status_code, 409)

    def test_public_share_asset_download_avoids_reprocessing_unrelated_slots(self):
        sid = self._create_share(
            ["top-002", "bottom-001", "outer-001"],
            garment_sizes={"top-002": "M", "bottom-001": "M", "outer-001": "M"},
            title="按需单件资源解析计数测试",
        )
        calls: list[str] = []
        orig_adapt = app_mod.adapt_and_cache

        def spy_adapt(**kwargs):
            calls.append(f"{kwargs.get('slot')}:{kwargs.get('product_id')}")
            return orig_adapt(**kwargs)

        with mock.patch.object(app_mod, "adapt_and_cache", side_effect=spy_adapt):
            self.assertEqual(self.client.get(f"/v1/share/{sid}/assets/bottom-001").status_code, 200)
            self.assertEqual(calls, ["bottom:sku-bottom-001"], "下载单件下装不得重复适配上衣或外套")
            calls.clear()
            self.assertEqual(self.client.get(f"/v1/share/{sid}/assets/top-002").status_code, 200)
            self.assertEqual(calls, ["inner_top:sku-top-002"], "下载单件内搭不得重复适配下装或外套")
            calls.clear()
            self.assertEqual(self.client.get(f"/v1/share/{sid}/assets/outer-001").status_code, 200)
            self.assertEqual(
                calls,
                ["inner_top:sku-top-002", "outerwear:sku-outer-001"],
                "下载单件外套仅应校验依赖内搭与自身，不得重复适配下装",
            )

    def test_public_share_adaptation_failure_blocks_unadapted_fallback(self):
        sid = self._create_share(["top-002"], title="失败阻断测试")
        with mock.patch.object(app_mod, "adapt_and_cache", side_effect=RuntimeError("boom")):
            r_pub = self.client.get(f"/v1/share/{sid}")
            self.assertEqual(r_pub.status_code, 200)
            self.assertEqual(r_pub.json()["garments"], [])
            self.assertEqual(len(r_pub.json()["unavailable_garments"]), 1)
            r_dl = self.client.get(f"/v1/share/{sid}/assets/top-002")
            self.assertEqual(r_dl.status_code, 409)


if __name__ == "__main__":
    unittest.main()
