"""Tests for the 30+20 AI benchmark evaluation tool (server/tools/eval_ai_benchmark.py)."""

import sys
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parents[1] / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from eval_ai_benchmark import (  # noqa: E402
    CAPTURE_GUIDE_CASES,
    RECOMMEND_CASES,
    _check_recommend_result,
    format_markdown,
    run_benchmark,
)


class EvalBenchmarkTests(unittest.TestCase):
    def test_case_counts_and_unique_ids(self):
        self.assertEqual(len(RECOMMEND_CASES), 54)
        self.assertEqual(len(CAPTURE_GUIDE_CASES), 20)
        rec_ids = [c["case_id"] for c in RECOMMEND_CASES]
        cap_ids = [c["payload"]["request_id"] for c in CAPTURE_GUIDE_CASES]
        self.assertEqual(len(set(rec_ids)), 54)
        self.assertEqual(len(set(cap_ids)), 20)

    def test_mock_benchmark_end_to_end_and_markdown(self):
        report = run_benchmark()
        rs = report["recommendations_summary"]
        cs = report["capture_guide_summary"]
        self.assertEqual(rs["total"], 54)
        self.assertEqual(rs["http_200_count"], 54)
        self.assertEqual(rs["valid_return_rate"], 1.0)
        self.assertEqual(rs["condition_compliance_rate"], 1.0)
        self.assertEqual(rs["condition_violation_rate"], 0.0)
        self.assertEqual(cs["total"], 20)
        self.assertEqual(cs["http_200_count"], 20)
        self.assertEqual(cs["valid_return_rate"], 1.0)
        self.assertEqual(cs["condition_violation_rate"], 0.0)

        md = format_markdown(report)
        self.assertIn("54/54 (100.0%)", md)
        self.assertIn("20/20 (100.0%)", md)

    def test_v5_final_package_benchmark_passes(self):
        v5_dir = Path(__file__).resolve().parents[2] / "shared-models" / "fullbody-2dgs-v5-final"
        person_glb = v5_dir / "person-001.glb"
        if (
            not (v5_dir / "manifest.json").is_file()
            or not person_glb.is_file()
            or person_glb.stat().st_size < 1024
            or person_glb.read_bytes()[:4] != b"glTF"
        ):
            self.skipTest("fullbody-2dgs-v5-final GLB is not materialized (Git LFS pointer)")
        report = run_benchmark(package_dir=v5_dir)
        rs = report["recommendations_summary"]
        self.assertEqual(rs["total"], 54)
        self.assertEqual(rs["valid_return_rate"], 1.0)
        self.assertGreaterEqual(rs["condition_compliance_rate"], 0.95)

    def test_violation_detection_flags_unknown_id_slots_layers_and_wrong_choice(self):
        valid_ids = {"top-001", "top-002", "outer-001"}
        slot_by_id = {"top-001": "inner_top", "top-002": "inner_top", "outer-001": "outerwear"}
        layer_by_id = {"top-001": 1, "top-002": 1, "outer-001": 2}
        case = {"expected_status": "ok", "allowed_ids": ["top-002"]}

        p_ok, c_ok, _ = _check_recommend_result(case, {"status": "ok", "garment_id": "top-999", "reason": "bad"}, valid_ids, "ai")
        self.assertFalse(p_ok)
        self.assertFalse(c_ok)

        p_ok2, c_ok2, _ = _check_recommend_result(case, {"status": "ok", "garment_id": "top-001", "reason": "wrong tag"}, valid_ids, "ai")
        self.assertTrue(p_ok2)
        self.assertFalse(c_ok2)

        # Duplicate slot rejection
        p_dup, _, _ = _check_recommend_result(
            case,
            {"status": "ok", "garment_id": "top-002", "outfit_garment_ids": ["top-001", "top-002"], "reason": "dup slot"},
            valid_ids,
            "ai",
            slot_by_id=slot_by_id,
            layer_by_id=layer_by_id,
        )
        self.assertFalse(p_dup)

        # Inverted layer rejection (layer 2 before layer 1)
        p_lay, _, _ = _check_recommend_result(
            case,
            {"status": "ok", "garment_id": "top-002", "outfit_garment_ids": ["outer-001", "top-002"], "reason": "bad layer"},
            valid_ids,
            "ai",
            slot_by_id=slot_by_id,
            layer_by_id=layer_by_id,
        )
        self.assertFalse(p_lay)

        # no_match with non-empty outfit rejection
        p_nm, _, _ = _check_recommend_result(
            {"expected_status": "no_match", "allowed_ids": []},
            {"status": "no_match", "garment_id": None, "outfit_garment_ids": ["top-002"], "reason": "inconsistent"},
            valid_ids,
            "ai",
        )
        self.assertFalse(p_nm)


if __name__ == "__main__":
    unittest.main()
