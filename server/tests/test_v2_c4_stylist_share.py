"""V2 C-4 tests: AI Stylist 2.0 (degradable weather, preferences memory, reason_adjusted) & public share links."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_asset_validation import build_package, valid_manifest, write_minimal_glb  # noqa: E402

import db  # noqa: E402
from app import create_app  # noqa: E402
from importer import import_package  # noqa: E402
from recommender import AIModelRecommender, build_prompt, enforce_deterministic_constraints  # noqa: E402
from weather import build_weather_context, clear_weather_cache, fetch_weather_by_city  # noqa: E402


CANDIDATES = [
    {
        "asset_id": "top-001",
        "display_name": "炭黑高密短袖",
        "tags": ["dark", "black", "tshirt", "casual"],
        "slot": "inner_top",
        "layer": 1,
        "covers_slots": [],
        "catalog_source": "personal",
    },
    {
        "asset_id": "top-002",
        "display_name": "浅灰白印花短袖",
        "tags": ["white", "light", "tshirt", "casual"],
        "slot": "inner_top",
        "layer": 1,
        "covers_slots": [],
        "catalog_source": "personal",
    },
    {
        "asset_id": "bottom-001",
        "display_name": "米白直筒工装裤",
        "tags": ["white", "khaki", "cargo", "casual"],
        "slot": "bottom",
        "layer": 1,
        "covers_slots": [],
        "catalog_source": "personal",
    },
    {
        "asset_id": "bottom-002",
        "display_name": "深蓝直筒牛仔裤",
        "tags": ["dark", "blue", "jeans", "commute"],
        "slot": "bottom",
        "layer": 1,
        "covers_slots": [],
        "catalog_source": "merchant",
    },
    {
        "asset_id": "outer-001",
        "display_name": "藏青连帽卫衣",
        "tags": ["dark", "navy", "hoodie", "outerwear", "commute"],
        "slot": "outerwear",
        "layer": 2,
        "covers_slots": ["inner_top"],
        "catalog_source": "merchant",
    },
]


class TestWeatherAdapter(unittest.TestCase):
    def setUp(self):
        clear_weather_cache()

    def test_degrades_gracefully_without_key_or_on_network_failure(self):
        with patch.dict(os.environ, {"OOTD_WEATHER_API_KEY": ""}, clear=False):
            self.assertIsNone(fetch_weather_by_city("北京"))

        def boom_handler(request: httpx.Request):
            raise httpx.ConnectTimeout("timed out")

        mock_client = httpx.Client(transport=httpx.MockTransport(boom_handler))
        with patch.dict(os.environ, {"OOTD_WEATHER_API_KEY": "fake-key"}, clear=False):
            self.assertIsNone(fetch_weather_by_city("上海", client=mock_client))
        mock_client.close()

    def test_live_lookup_caches_and_respects_warm_sensitivity(self):
        calls = {"n": 0}

        def ok_handler(request: httpx.Request):
            calls["n"] += 1
            return httpx.Response(
                200,
                json={
                    "name": "杭州",
                    "main": {"temp": 20.0, "temp_min": 14.0, "temp_max": 23.0},
                    "weather": [{"description": "多云"}],
                },
            )

        mock_client = httpx.Client(transport=httpx.MockTransport(ok_handler))
        with patch.dict(os.environ, {"OOTD_WEATHER_API_KEY": "fake-key"}, clear=False):
            ctx_normal = fetch_weather_by_city("杭州", warm_sensitivity="normal", client=mock_client)
            ctx_cold = fetch_weather_by_city("杭州", warm_sensitivity="cold", client=mock_client)
        mock_client.close()

        self.assertEqual(calls["n"], 1)  # served from TTL cache on second call
        self.assertEqual(ctx_normal["source"], "live")
        self.assertEqual(ctx_cold["source"], "live_cache")
        # 20°C + diff 9°C triggers outerwear hint for both, cold note added for cold sensitivity
        self.assertTrue(ctx_cold["suggest_outerwear"])
        self.assertIn("怕冷", ctx_cold["advisory"])

        # 20°C with small diff: normal -> no outerwear; cold -> outerwear!
        w_norm = build_weather_context({"temp_c": 20, "temp_min_c": 18, "temp_max_c": 22}, warm_sensitivity="normal")
        w_cold = build_weather_context({"temp_c": 20, "temp_min_c": 18, "temp_max_c": 22}, warm_sensitivity="cold")
        self.assertFalse(w_norm["suggest_outerwear"])
        self.assertTrue(w_cold["suggest_outerwear"])


class TestRecommenderV2(unittest.TestCase):
    def test_prompt_includes_weather_and_preferences_only_when_given(self):
        base_msgs = build_prompt(CANDIDATES, "通勤", "简洁")
        self.assertNotIn("天气提示", base_msgs[1]["content"])
        self.assertNotIn("历史偏好", base_msgs[1]["content"])

        wctx = build_weather_context({"city": "北京", "temp_c": 10, "condition": "小风"})
        prefs = {"preferred_colors": ["navy"], "avoid_colors": ["white"], "preferred_styles": ["commute"], "warm_sensitivity": "cold"}
        rich_msgs = build_prompt(CANDIDATES, "通勤", "简洁", weather_context=wctx, user_preferences=prefs)
        self.assertIn("天气提示", rich_msgs[1]["content"])
        self.assertIn("历史偏好", rich_msgs[1]["content"])
        self.assertIn("避开色系=white", rich_msgs[1]["content"])

    def test_weather_adds_outerwear_and_regenerates_consistent_reason(self):
        wctx = build_weather_context({"temp_c": 9, "temp_min_c": 5, "temp_max_c": 14})
        raw_llm = {
            "status": "ok",
            "garment_id": "top-002",
            "outfit_garment_ids": ["top-002", "bottom-001"],
            "reason": "单穿浅灰白短袖配米白工装裤",
        }
        out = enforce_deterministic_constraints(
            raw_llm,
            scene="出门逛街",
            preference="休闲",
            candidates=CANDIDATES,
            weather_context=wctx,
        )
        self.assertIn("outer-001", out["outfit_garment_ids"])
        self.assertTrue(out["reason_adjusted"])
        self.assertIn("藏青连帽卫衣", out["reason"])
        self.assertIn("偏凉", out["reason"])

    def test_ai_model_recommender_propagates_reason_adjusted_end_to_end(self):
        def handler(request: httpx.Request):
            body = json.loads(request.content.decode("utf-8"))
            self.assertIn("天气提示", body["messages"][1]["content"])
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "garment_id": "bottom-002",
                                        "outfit_garment_ids": ["bottom-002"],
                                        "reason": "推荐深蓝直筒牛仔裤",
                                    },
                                    ensure_ascii=False,
                                )
                            }
                        }
                    ],
                    "usage": {"total_tokens": 42},
                },
            )

        client = httpx.Client(transport=httpx.MockTransport(handler))
        rec = AIModelRecommender(
            base_url="http://fake.local/v1", api_key="k", model="m", client=client
        )
        wctx = build_weather_context({"temp_c": 22})
        call = rec.recommend(CANDIDATES, "日常", "只要浅色", weather_context=wctx)
        client.close()

        self.assertTrue(call.reason_adjusted)
        self.assertEqual(call.garment_id, "bottom-001")
        self.assertIn("米白直筒工装裤", call.reason)
        self.assertNotIn("深蓝直筒牛仔裤", call.reason)


class TestC4ApiPreferencesAndShare(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db_path = self.root / "ootd.db"
        self.assets_root = self.root / "assets"
        pkg = self.root / "pkg"
        pkg.mkdir()
        manifest = valid_manifest(
            assets=[
                {"asset_type": "person", "asset_id": "person-001", "relative_file": "person-001.glb", "source": "2dgs"},
                {
                    "asset_type": "garment",
                    "asset_id": "top-001",
                    "relative_file": "top-001.glb",
                    "source": "personal",
                    "display_name": "炭黑高密短袖",
                    "tags": ["dark", "black", "tshirt"],
                    "available": True,
                    "slot": "inner_top",
                    "layer": 1,
                    "covers_slots": [],
                    "catalog_source": "personal",
                },
                {
                    "asset_type": "garment",
                    "asset_id": "outer-001",
                    "relative_file": "outer-001.glb",
                    "source": "merchant",
                    "display_name": "藏青连帽卫衣",
                    "tags": ["dark", "navy", "hoodie", "outerwear"],
                    "available": True,
                    "slot": "outerwear",
                    "layer": 2,
                    "covers_slots": ["inner_top"],
                    "catalog_source": "merchant",
                },
            ]
        )
        self.person_bytes = write_minimal_glb(pkg / "person-001.glb")
        self.outer_bytes = write_minimal_glb(pkg / "outer-001.glb", scale=0.7)
        files = {
            "person-001.glb": self.person_bytes,
            "top-001.glb": write_minimal_glb(pkg / "top-001.glb", scale=0.6),
            "outer-001.glb": self.outer_bytes,
        }
        build_package(pkg, manifest, files)

        conn = db.connect(self.db_path)
        db.init_db(conn)
        import_package(conn, pkg, self.assets_root, expected_garments=2)
        conn.close()

        self.app = create_app(
            db_path=self.db_path,
            assets_root=self.assets_root,
            jobs_root=self.root / "jobs",
            token="tok",
        )
        self.client = TestClient(self.app)
        self.h = {"Authorization": "Bearer tok"}

    def tearDown(self):
        self.tmp.cleanup()

    def test_preferences_crud_and_recommendation_weather_integration(self):
        # Default empty preferences
        g0 = self.client.get("/v1/preferences/demo-user", headers=self.h)
        self.assertEqual(g0.status_code, 200)
        self.assertEqual(g0.json()["preferences"]["warm_sensitivity"], "normal")

        # Save preferences
        p1 = self.client.put(
            "/v1/preferences/demo-user",
            json={
                "preferred_colors": ["navy"],
                "avoid_colors": ["white"],
                "preferred_styles": ["commute"],
                "warm_sensitivity": "cold",
            },
            headers=self.h,
        )
        self.assertEqual(p1.status_code, 200, p1.text)
        self.assertEqual(p1.json()["preferences"]["warm_sensitivity"], "cold")

        # Recommend with client weather (20°C -> cold sensitivity triggers outerwear!)
        with patch.dict(os.environ, {"OOTD_AI_MODE": "mock"}, clear=False):
            r = self.client.post(
                "/v1/recommendations",
                json={
                    "request_id": "req-c4-01",
                    "person_id": "person-001",
                    "catalog_version": "v1",
                    "scene": "出门逛街",
                    "preference": "休闲",
                    "user_key": "demo-user",
                    "weather": {"city": "北京", "temp_c": 20, "temp_min_c": 18, "temp_max_c": 22},
                },
                headers=self.h,
            )
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertTrue(data["preferences_applied"])
        self.assertIsNotNone(data["weather_context"])
        self.assertTrue(data["weather_context"]["suggest_outerwear"])
        self.assertIn("outer-001", data["outfit_garment_ids"])
        self.assertIn("reason_adjusted", data)

        # Delete preferences cleanly
        d1 = self.client.delete("/v1/preferences/demo-user", headers=self.h)
        self.assertEqual(d1.status_code, 200)
        self.assertTrue(d1.json()["deleted"])

    def test_public_outfit_share_never_exposes_person_asset_or_requires_auth(self):
        # Cannot include person-001 in garment_ids
        bad = self.client.post(
            "/v1/share/outfits",
            json={
                "person_id": "person-001",
                "catalog_version": "v1",
                "garment_ids": ["person-001"],
            },
            headers=self.h,
        )
        self.assertEqual(bad.status_code, 422)

        # Create share link (requires auth)
        self.assertEqual(
            self.client.post(
                "/v1/share/outfits",
                json={"person_id": "person-001", "catalog_version": "v1", "garment_ids": ["outer-001"]},
            ).status_code,
            401,
        )
        created = self.client.post(
            "/v1/share/outfits",
            json={
                "person_id": "person-001",
                "catalog_version": "v1",
                "garment_ids": ["top-001", "outer-001"],
                "title": "周五通勤混搭",
                "reason": "藏青卫衣叠穿炭黑内搭",
            },
            headers=self.h,
        )
        self.assertEqual(created.status_code, 201, created.text)
        sid = created.json()["share_id"]

        # Public read WITHOUT Authorization header works & omits private fields
        pub = self.client.get(f"/v1/share/{sid}")
        self.assertEqual(pub.status_code, 200, pub.text)
        payload = pub.json()
        self.assertEqual(payload["title"], "周五通勤混搭")
        self.assertEqual([g["asset_id"] for g in payload["garments"]], ["top-001", "outer-001"])
        self.assertNotIn("person_id", payload)
        self.assertNotIn("body_measurements", payload)

        # Public garment GLB download works for shared garment ONLY
        glb_ok = self.client.get(f"/v1/share/{sid}/assets/outer-001")
        self.assertEqual(glb_ok.status_code, 200)
        self.assertEqual(glb_ok.content, self.outer_bytes)
        self.assertEqual(self.client.get(f"/v1/share/{sid}/assets/person-001").status_code, 404)

        # Expired share returns 404
        conn = db.connect(self.db_path)
        conn.execute("UPDATE outfit_shares SET expires_at='2020-01-01T00:00:00Z' WHERE share_id=?", (sid,))
        conn.close()
        self.assertEqual(self.client.get(f"/v1/share/{sid}").status_code, 404)
        self.assertEqual(self.client.get(f"/v1/share/{sid}/assets/outer-001").status_code, 404)


if __name__ == "__main__":
    unittest.main()
