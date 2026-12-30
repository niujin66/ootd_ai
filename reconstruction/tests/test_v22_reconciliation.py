"""Unit tests for V2.2 offline-vs-API reconciliation & normal-group stratified audit."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parents[2]
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from reconstruction.tools.reconcile_v22_offline_and_api import (  # noqa: E402
    FORCED_NORMAL_IDS,
    UNVERIFIED_LABEL,
    _adapt_case_pair,
    _load_specs,
    compare_external_responses,
    select_normal_audit_sample,
)
from reconstruction.tools.diagnose_layered_occlusion import CASES_12, DEFAULT_GARMENTS_DIR  # noqa: E402


class TestV22Reconciliation(unittest.TestCase):
    def test_offline_key5_reproduces_02_06_08_divergence(self):
        presets, products = _load_specs()
        body_cache = {
            pid: (REPO_DIR / p["asset_file"]).read_bytes()
            for pid, p in presets.items()
            if pid in ("preset-s", "preset-m", "preset-l")
        }
        garment_cache = {
            aid: (DEFAULT_GARMENTS_DIR / f"{aid}.glb").read_bytes()
            for aid in ("top-001", "top-002", "top-003", "outer-001", "outer-002")
        }
        memo = {}
        rows = {}
        for c in CASES_12:
            if c["id"] in ("01", "02", "03", "06", "08"):
                rows[c["id"]] = _adapt_case_pair(
                    c, presets=presets, products=products,
                    body_cache=body_cache, garment_cache=garment_cache,
                    inner_memo=memo, include_server_baseline=True,
                )

        # 01 and 03 match
        self.assertEqual(rows["01"]["offline_full"]["layer_conflict_level"], "none")
        self.assertEqual(rows["01"]["server_current_params"]["layer_conflict_level"], "none")
        self.assertFalse(rows["01"]["offline_vs_server_params"]["glb_bytes_differ"])

        self.assertEqual(rows["03"]["offline_full"]["layer_conflict_level"], "none")
        self.assertEqual(rows["03"]["server_current_params"]["layer_conflict_level"], "none")

        # 02, 06, 08 diverge in conflict level; 02 & 08 also diverge in GLB bytes!
        self.assertEqual(rows["02"]["offline_full"]["layer_conflict_level"], "incompatible")
        self.assertEqual(rows["02"]["server_current_params"]["layer_conflict_level"], "warning")
        self.assertTrue(rows["02"]["offline_vs_server_params"]["glb_bytes_differ"])

        self.assertEqual(rows["06"]["offline_full"]["layer_conflict_level"], "warning")
        self.assertEqual(rows["06"]["server_current_params"]["layer_conflict_level"], "none")

        self.assertEqual(rows["08"]["offline_full"]["layer_conflict_level"], "incompatible")
        self.assertEqual(rows["08"]["server_current_params"]["layer_conflict_level"], "warning")
        self.assertTrue(rows["08"]["offline_vs_server_params"]["glb_bytes_differ"])

    def test_compare_external_responses_handles_legacy_match_mismatch_and_warm(self):
        base = [
            {
                "case_id": "01",
                "preset": "preset-m",
                "inner": "top-002",
                "inner_size": "M",
                "outer": "outer-001",
                "outer_size": "M",
                "offline_full": {
                    "algo_version": "garment-adapt-v2.2",
                    "layer_conflict_level": "none",
                    "recommended_client_action": "render",
                    "outer_glb_sha256": "a" * 64,
                },
            },
            {
                "case_id": "02",
                "preset": "preset-m",
                "inner": "top-002",
                "inner_size": "XL",
                "outer": "outer-001",
                "outer_size": "M",
                "offline_full": {
                    "algo_version": "garment-adapt-v2.2",
                    "layer_conflict_level": "incompatible",
                    "recommended_client_action": "keep_previous_and_prompt",
                    "outer_glb_sha256": "b" * 64,
                },
            },
            {
                "case_id": "03",
                "preset": "preset-l",
                "inner": "top-002",
                "inner_size": "L",
                "outer": "outer-001",
                "outer_size": "L",
                "offline_full": {
                    "algo_version": "garment-adapt-v2.2",
                    "layer_conflict_level": "none",
                    "recommended_client_action": "render",
                    "outer_glb_sha256": "c" * 64,
                },
            },
            {
                "case_id": "06",
                "preset": "preset-l",
                "inner": "top-001",
                "inner_size": "XL",
                "outer": "outer-001",
                "outer_size": "L",
                "offline_full": {
                    "algo_version": "garment-adapt-v2.2",
                    "layer_conflict_level": "warning",
                    "recommended_client_action": "render_with_warning",
                    "outer_glb_sha256": "d" * 64,
                },
            },
        ]
        payload = {
            "cases": [
                # 01: legacy server missing V2.2 fields -> UNVERIFIED_LEGACY ("叠穿尚未校验")
                {"case_id": "01", "cold": {"cache_hit": False, "report": {"algo_version": "garment-adapt-v2.1"}}},
                # 02: exact cold+warm match
                {
                    "case_id": "02",
                    "cold": {
                        "cache_hit": False,
                        "glb_sha256": "b" * 64,
                        "report": {
                            "algo_version": "garment-adapt-v2.2",
                            "layer_conflict_level": "incompatible",
                            "recommended_client_action": "keep_previous_and_prompt",
                            "layer_conflict_reasons": ["x"],
                        },
                    },
                    "warm": {
                        "cache_hit": True,
                        "glb_sha256": "b" * 64,
                        "report": {
                            "algo_version": "garment-adapt-v2.2",
                            "layer_conflict_level": "incompatible",
                            "recommended_client_action": "keep_previous_and_prompt",
                            "layer_conflict_reasons": ["x"],
                        },
                    },
                },
                # 03: warm cache disagrees with cold -> MISMATCH
                {
                    "case_id": "03",
                    "cold": {
                        "cache_hit": False,
                        "glb_sha256": "c" * 64,
                        "report": {
                            "algo_version": "garment-adapt-v2.2",
                            "layer_conflict_level": "none",
                            "recommended_client_action": "render",
                            "layer_conflict_reasons": [],
                        },
                    },
                    "warm": {
                        "cache_hit": True,
                        "glb_sha256": "c" * 64,
                        "report": {
                            "algo_version": "garment-adapt-v2.2",
                            "layer_conflict_level": "warning",
                            "recommended_client_action": "render_with_warning",
                            "layer_conflict_reasons": ["stale"],
                        },
                    },
                },
                # 06: SHA mismatch -> MISMATCH
                {
                    "case_id": "06",
                    "cold": {
                        "cache_hit": False,
                        "glb_sha256": "f" * 64,
                        "report": {
                            "algo_version": "garment-adapt-v2.2",
                            "layer_conflict_level": "warning",
                            "recommended_client_action": "render_with_warning",
                            "layer_conflict_reasons": [],
                        },
                    },
                },
            ]
        }
        res = {r["case_id"]: r for r in compare_external_responses(base, payload)}
        self.assertEqual(res["01"]["status"], "UNVERIFIED_LEGACY")
        self.assertEqual(res["01"]["api_level"], UNVERIFIED_LABEL)
        self.assertEqual(res["01"]["api_action"], UNVERIFIED_LABEL)

        self.assertEqual(res["02"]["status"], "MATCH")
        self.assertTrue(res["02"]["warm_cache_consistent"])

        self.assertEqual(res["03"]["status"], "MISMATCH")
        self.assertFalse(res["03"]["warm_cache_consistent"])

        self.assertEqual(res["06"]["status"], "MISMATCH")

    def test_compare_external_responses_strict_negative_cases(self):
        base = [
            {
                "case_id": "01",
                "preset": "preset-m",
                "inner": "top-002",
                "inner_size": "M",
                "outer": "outer-001",
                "outer_size": "M",
                "offline_full": {
                    "algo_version": "garment-adapt-v2.2",
                    "layer_conflict_level": "none",
                    "recommended_client_action": "render",
                    "outer_glb_sha256": "a" * 64,
                },
            },
            {
                "case_id": "02",
                "preset": "preset-m",
                "inner": "top-002",
                "inner_size": "XL",
                "outer": "outer-001",
                "outer_size": "M",
                "offline_full": {
                    "algo_version": "garment-adapt-v2.2",
                    "layer_conflict_level": "incompatible",
                    "recommended_client_action": "keep_previous_and_prompt",
                    "outer_glb_sha256": "b" * 64,
                },
            },
        ]
        # 1) Server uses `cached` field (not `cache_hit`), declared != downloaded SHA -> MISMATCH
        # 2) Missing case 02 -> MISSING
        # 3) Cold request cached=True violates require_cold_warm_flags
        payload = {
            "cases": [
                {
                    "case_id": "01",
                    "cold": {
                        "cached": True,
                        "declared_glb_sha256": "a" * 64,
                        "downloaded_glb_sha256": "e" * 64,
                        "report": {
                            "algo_version": "garment-adapt-v2.2",
                            "layer_conflict_level": "none",
                            "recommended_client_action": "render",
                            "layer_conflict_reasons": [],
                        },
                    },
                    "warm": {
                        "cached": False,
                        "declared_glb_sha256": "a" * 64,
                        "downloaded_glb_sha256": "a" * 64,
                        "report": {
                            "algo_version": "garment-adapt-v2.2",
                            "layer_conflict_level": "none",
                            "recommended_client_action": "render",
                            "layer_conflict_reasons": [],
                        },
                    },
                },
                # Duplicate case_id 01
                {
                    "case_id": "01",
                    "cold": None,
                    "warm": None,
                },
            ]
        }
        res = {r["case_id"]: r for r in compare_external_responses(base, payload, require_cold_warm_flags=True)}
        self.assertEqual(res["01"]["status"], "MISMATCH")
        self.assertEqual(res["01"]["api_cold_cached"], True)
        self.assertEqual(res["01"]["api_warm_cached"], False)
        joined = " | ".join(res["01"]["diff_reasons"])
        self.assertIn("重复 case_id", joined)
        self.assertIn("cached=false", joined)
        self.assertIn("cached=true", joined)
        self.assertEqual(res["02"]["status"], "MISSING")

    def test_normal_audit_sampler_covers_strata_and_forced_ids(self):
        rpath = REPO_DIR / "outputs" / "v22-288cases" / "results.jsonl"
        if not rpath.is_file():
            self.skipTest("outputs/v22-288cases/results.jsonl not present")
        sample, total = select_normal_audit_sample(rpath, sample_size=12)
        self.assertEqual(total, 105)
        self.assertEqual(len(sample), 12)
        ids = {r["case_id"] for r in sample}
        for fid in FORCED_NORMAL_IDS:
            self.assertIn(fid, ids)
        self.assertEqual({r["preset"] for r in sample}, {"preset-s", "preset-m", "preset-l"})
        self.assertEqual({r["inner"] for r in sample}, {"top-001", "top-002", "top-003"})
        self.assertEqual({r["outer"] for r in sample}, {"outer-001", "outer-002"})

    def test_normal_audit_sampler_with_synthetic_fixture(self):
        """Runs in clean CI without outputs/: verifies forced IDs & strata coverage."""
        presets = ("preset-s", "preset-m", "preset-l")
        inners = ("top-001", "top-002", "top-003")
        outers = ("outer-001", "outer-002")
        sizes = ("S", "M", "L", "XL")
        rows = []
        idx = 1
        for p in presets:
            for inn in inners:
                for outg in outers:
                    for isz in sizes:
                        for osz in sizes:
                            cid = f"M{idx:03d}"
                            idx += 1
                            is_normal = (cid in FORCED_NORMAL_IDS) or (idx % 3 == 0)
                            rows.append({
                                "case_id": cid,
                                "preset": p,
                                "inner": inn,
                                "inner_size": isz,
                                "outer": outg,
                                "outer_size": osz,
                                "layer_conflict_level": "none" if is_normal else "warning",
                                "geom": {
                                    "ext_inner_outside_outer_rate": 0.01 + (idx % 7) * 0.002,
                                    "ext_outer_vs_inner_clip_rate": 0.005,
                                    "outer_vs_body_clip_rate": 0.001,
                                },
                            })
        with tempfile.TemporaryDirectory(prefix="ootd_sampler_fix_") as tmp:
            fpath = Path(tmp) / "results.jsonl"
            fpath.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
            sample, total = select_normal_audit_sample(fpath, sample_size=12)
            self.assertGreaterEqual(total, 12)
            self.assertEqual(len(sample), 12)
            ids = {r["case_id"] for r in sample}
            for fid in FORCED_NORMAL_IDS:
                self.assertIn(fid, ids)
            self.assertEqual({r["preset"] for r in sample}, set(presets))
            self.assertEqual({r["inner"] for r in sample}, set(inners))
            self.assertEqual({r["outer"] for r in sample}, set(outers))

    def test_http_mode_requires_explicit_server_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(
                [
                    sys.executable,
                    str(REPO_DIR / "reconstruction" / "tools" / "reconcile_v22_offline_and_api.py"),
                    "--mode", "http",
                    "--cases", "01",
                    "--output-dir", tmp,
                ],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("--server-url", (proc.stdout + proc.stderr))


if __name__ == "__main__":
    unittest.main()
