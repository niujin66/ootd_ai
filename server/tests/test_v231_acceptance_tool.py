"""V2.3.1 Task 2 unit tests: acceptance tool effective package alignment & strict negative gates."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parents[2]
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from reconstruction.tools import reconcile_v22_offline_and_api as rec  # noqa: E402


class TestV231AcceptanceTool(unittest.TestCase):
    def test_verify_and_inventory_original_vs_overlay_vs_missing(self):
        orig = rec.DEFAULT_GARMENTS_DIR
        inv_orig, diffs_orig = rec._verify_and_inventory_8sku(orig, orig)
        self.assertEqual(inv_orig["checked_count"], 8)
        self.assertEqual(len(diffs_orig), 0)

        with tempfile.TemporaryDirectory(prefix="ootd_v231_inv_") as tmp:
            custom_dir = Path(tmp) / "custom"
            custom_dir.mkdir()
            for p in orig.glob("*.glb"):
                shutil.copy2(p, custom_dir / p.name)
            cand_outer = REPO_DIR / "shared-models" / "candidates" / "v23-visual-fixes" / "outer-002.glb"
            shutil.copy2(cand_outer, custom_dir / "outer-002.glb")

            inv_cand, diffs_cand = rec._verify_and_inventory_8sku(custom_dir, orig)
            self.assertEqual(inv_cand["checked_count"], 8)
            self.assertEqual([d["relative_file"] for d in diffs_cand], ["outer-002.glb"])

            # Missing one file must fail explicitly
            (custom_dir / "bottom-003.glb").unlink()
            with self.assertRaises(SystemExit):
                rec._verify_and_inventory_8sku(custom_dir, orig)

    def test_strict_negative_gates_return_nonzero(self):
        # Compute real single-case offline baseline once
        with tempfile.TemporaryDirectory(prefix="ootd_v231_neg_") as tmp:
            tp = Path(tmp)
            off_dir = tp / "off"
            p = subprocess.run(
                [
                    sys.executable,
                    str(REPO_DIR / "reconstruction" / "tools" / "reconcile_v22_offline_and_api.py"),
                    "--mode", "offline",
                    "--cases", "07",
                    "--output-dir", str(off_dir),
                ],
                cwd=str(REPO_DIR),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(p.returncode, 0, p.stderr)
            off_row = json.loads((off_dir / "offline_reconcile.json").read_text(encoding="utf-8"))["rows"][0]
            off_sha = off_row["offline_full"]["outer_glb_sha256"]
            good_rep = {
                "algo_version": off_row["offline_full"]["algo_version"],
                "layer_conflict_level": off_row["offline_full"]["layer_conflict_level"],
                "recommended_client_action": off_row["offline_full"]["recommended_client_action"],
                "layer_conflict_reasons": off_row["offline_full"]["layer_conflict_reasons"],
            }

            neg_cases = {
                # 1) Asset mismatch (different SHA)
                "asset_mismatch": {
                    "cases": [
                        {
                            "case_id": "07",
                            "cold": {"cached": False, "declared_glb_sha256": "f" * 64, "downloaded_glb_sha256": "f" * 64, "report": good_rep},
                            "warm": {"cached": True, "declared_glb_sha256": "f" * 64, "downloaded_glb_sha256": "f" * 64, "report": good_rep},
                        }
                    ]
                },
                # 2) Missing one digest field
                "missing_digest": {
                    "cases": [
                        {
                            "case_id": "07",
                            "cold": {"cached": False, "declared_glb_sha256": off_sha, "downloaded_glb_sha256": None, "report": good_rep},
                            "warm": {"cached": True, "declared_glb_sha256": off_sha, "downloaded_glb_sha256": off_sha, "report": good_rep},
                        }
                    ]
                },
                # 3) Corrupted download (glb_magic_ok=False)
                "corrupted_download": {
                    "cases": [
                        {
                            "case_id": "07",
                            "cold": {"cached": False, "declared_glb_sha256": off_sha, "downloaded_glb_sha256": off_sha, "glb_magic_ok": False, "report": good_rep},
                            "warm": {"cached": True, "declared_glb_sha256": off_sha, "downloaded_glb_sha256": off_sha, "glb_magic_ok": True, "report": good_rep},
                        }
                    ]
                },
                # 4) Missing case
                "missing_case": {"cases": []},
            }

            for label, payload in neg_cases.items():
                rp = tp / f"{label}.json"
                rp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
                cp = subprocess.run(
                    [
                        sys.executable,
                        str(REPO_DIR / "reconstruction" / "tools" / "reconcile_v22_offline_and_api.py"),
                        "--mode", "compare-files",
                        "--cases", "07",
                        "--responses-json", str(rp),
                        "--check-warm-cache",
                        "--strict",
                        "--output-dir", str(tp / f"cmp_{label}"),
                    ],
                    cwd=str(REPO_DIR),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                )
                self.assertNotEqual(cp.returncode, 0, f"负例 {label} 严格模式必须返回非零退出码")


if __name__ == "__main__":
    unittest.main()
