"""V2.3.3 CI anti-regression gate for candidate assets, digests, and layering isolation.

Zero dependency on local ``outputs/`` artifacts — executes 100% deterministically in
clean CI runners after ``git lfs pull``. Covers:
1. All 4 candidate GLBs exist, are materialized binary glTF v2, have no forbidden
   Filament extensions, and match ``manifest.json`` SHA-256 + pinned stable digests.
2. ``bottom-003.glb`` has strictly 0 unused bufferViews and 0 dead bytes.
3. Algorithm version (``garment-adapt-v2.3.3``) and cache schema version
   (``cache-v2.3.3``) are aligned.
4. Core layered regression gates on candidate assets:
   - Case 07 (preset-m top-002 M + outer-002 M): ``none`` and ``ext_io < 0.025``
   - Case 02/08: ``incompatible``
   - Case 06 (preset-l top-001 XL + outer-001 L): ``warning``
5. Public share endpoint and consumer try-on decision consistency.
6. Upper-body / outerwear isolation guard: sequential Gauss-Seidel update in
   ``detect_and_resolve_collisions`` produces exact V2.3.2 Case 07 metric (1.88%).
"""
from __future__ import annotations

import hashlib
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = SERVER_DIR.parent
for _p in (str(SERVER_DIR), str(REPO_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from fastapi.testclient import TestClient  # noqa: E402

import app as app_mod  # noqa: E402
import db  # noqa: E402
import garment_fit_service as gfs  # noqa: E402
from importer import import_package  # noqa: E402
from reconstruction.garment_adaptation import ADAPTATION_ALGO_VERSION, adapt_garment_glb  # noqa: E402
from seed_v2_catalog import seed_v2_catalog  # noqa: E402

CAND_DIR = REPO_DIR / "shared-models" / "candidates" / "v23-visual-fixes"
EIGHT_DIR = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"
PRESETS_DIR = REPO_DIR / "shared-models" / "body-presets"
FORBIDDEN_EXTENSIONS = frozenset(
    {"KHR_materials_pbrSpecularGlossiness", "KHR_draco_mesh_compression", "EXT_meshopt_compression"}
)
EXPECTED_CAND_SHA256 = {
    "outer-002.glb": "392d2e6374d1aca3f805da90b045edfba2c6c434dcf6eb32240d05f767904290",
    "top-003.glb": "5127a00726a964e3d025a6647ac0a1fa0af0578376742730c934af3931712e90",
    "bottom-003.glb": "979d3e534ab39b31d31fe59e2dcee5e3c08e8b7092d1d3b8b5713c529aeffa11",
    "top-002.glb": "7346abcf66cf2f2ea3633955a95d1852261113ace550f9dc586ae92d51d712d1",
}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _parse_glb_json(raw: bytes) -> dict:
    magic, version, total = struct.unpack_from("<4sII", raw, 0)
    if magic != b"glTF" or version != 2 or total > len(raw):
        raise AssertionError("invalid GLB header")
    clen, ctype = struct.unpack_from("<II", raw, 12)
    if ctype != 0x4E4F534A:
        raise AssertionError("missing JSON chunk")
    return json.loads(raw[20 : 20 + clen].decode("utf-8"))


class TestV233CandidateIntegrityAndRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.presets = {
            p["preset_id"]: p
            for p in json.loads((REPO_DIR / "docs/v2-ecommerce/body-presets-v2.json").read_text("utf-8"))["presets"]
            if p["preset_id"].startswith("preset-")
        }
        cls.products = {
            p["asset_id"]: p
            for p in json.loads((REPO_DIR / "docs/v2-ecommerce/catalog-v2-8products.json").read_text("utf-8"))["products"]
        }

    def test_version_alignment(self) -> None:
        self.assertEqual(ADAPTATION_ALGO_VERSION, "garment-adapt-v2.3.3")
        self.assertEqual(gfs.CACHE_SCHEMA_VERSION, "cache-v2.3.3")

    def test_candidate_manifest_digests_integrity_and_zero_dead_bytes(self) -> None:
        manifest = json.loads((CAND_DIR / "manifest.json").read_text("utf-8"))
        entries = {e["file"]: e for e in manifest["edited_assets"]}
        self.assertEqual(set(entries.keys()), set(EXPECTED_CAND_SHA256.keys()))

        for fname, pinned_sha in EXPECTED_CAND_SHA256.items():
            with self.subTest(file=fname):
                fp = CAND_DIR / fname
                self.assertTrue(fp.is_file(), f"missing candidate {fname}")
                raw = fp.read_bytes()
                self.assertTrue(raw.startswith(b"glTF"), f"{fname} is not materialized GLB")
                digest = _sha256(raw)
                self.assertEqual(digest, pinned_sha, f"{fname} SHA drifted from V2.3.3 stable baseline")
                self.assertEqual(digest, entries[fname]["candidate_sha256"])
                self.assertEqual(len(raw), entries[fname]["candidate_size_bytes"])

                js = _parse_glb_json(raw)
                exts = set(js.get("extensionsUsed") or []) | set(js.get("extensionsRequired") or [])
                self.assertFalse(exts & FORBIDDEN_EXTENSIONS, f"{fname} uses forbidden extensions: {exts & FORBIDDEN_EXTENSIONS}")

                if fname == "bottom-003.glb":
                    used_bvs = {a["bufferView"] for a in js.get("accessors", []) if "bufferView" in a}
                    used_bvs |= {im["bufferView"] for im in js.get("images", []) if "bufferView" in im}
                    bvs = js.get("bufferViews", [])
                    unused_bytes = sum(bv.get("byteLength", 0) for i, bv in enumerate(bvs) if i not in used_bvs)
                    self.assertEqual(len(bvs) - len(used_bvs), 0, "bottom-003.glb must have 0 unused bufferViews")
                    self.assertEqual(unused_bytes, 0, "bottom-003.glb must have 0 dead bytes")

    def _run_layered_case(self, preset_id: str, inner_id: str, isz: str, outer_id: str, osz: str):
        p = self.presets[preset_id]
        bm = {k: p[k] for k in ("height_cm", "weight_kg", "chest_cm", "waist_cm", "hip_cm", "shoulder_cm")}
        body_b = (PRESETS_DIR / f"{preset_id}.glb").read_bytes()
        in_p = (CAND_DIR / f"{inner_id}.glb") if (CAND_DIR / f"{inner_id}.glb").is_file() else (EIGHT_DIR / f"{inner_id}.glb")
        out_p = (CAND_DIR / f"{outer_id}.glb") if (CAND_DIR / f"{outer_id}.glb").is_file() else (EIGHT_DIR / f"{outer_id}.glb")
        tc = self.products[inner_id]["size_chart"]
        oc = self.products[outer_id]["size_chart"]
        ib, _ = adapt_garment_glb(
            in_p.read_bytes(), body_b, slot="inner_top", body_measurements=bm,
            target_size=isz, target_size_chart=tc[isz], reference_size_chart=tc["M"],
            size_chart_all=tc, reparse_final=True,
        )
        _, orep = adapt_garment_glb(
            out_p.read_bytes(), body_b, slot="outerwear", body_measurements=bm,
            target_size=osz, target_size_chart=oc[osz], reference_size_chart=oc["M"],
            size_chart_all=oc, inner_garment_glb_bytes=ib, inner_size_chart=tc[isz],
            reparse_final=True,
        )
        return orep

    def test_layered_core_regression_cases_02_06_07_08(self) -> None:
        r07 = self._run_layered_case("preset-m", "top-002", "M", "outer-002", "M")
        ext07 = float(r07.layer_metrics.get("ext_inner_outside_outer_rate", 1.0))
        self.assertEqual(r07.layer_conflict_level, "none")
        self.assertEqual(r07.recommended_client_action, "render")
        self.assertLess(ext07, 0.025)
        # Upper-body / outerwear isolation check: matches V2.3.2 sequential update result (1.88%)
        self.assertAlmostEqual(round(ext07 * 100.0, 2), 1.88, places=2)

        r02 = self._run_layered_case("preset-m", "top-002", "XL", "outer-001", "M")
        self.assertEqual(r02.layer_conflict_level, "incompatible")
        self.assertEqual(r02.recommended_client_action, "keep_previous_and_prompt")

        r08 = self._run_layered_case("preset-m", "top-002", "XL", "outer-002", "M")
        self.assertEqual(r08.layer_conflict_level, "incompatible")
        self.assertEqual(r08.recommended_client_action, "keep_previous_and_prompt")

        r06 = self._run_layered_case("preset-l", "top-001", "XL", "outer-001", "L")
        self.assertEqual(r06.layer_conflict_level, "warning")
        self.assertEqual(r06.recommended_client_action, "render_with_warning")

    def test_share_and_tryon_decision_consistency_on_case07_and_case02(self) -> None:
        import os
        import shutil
        from unittest import mock

        with tempfile.TemporaryDirectory(prefix="ootd_v233_cons_") as tmp:
            troot = Path(tmp)
            pkg = troot / "pkg"
            assets_root = troot / "assets"
            jobs_root = troot / "jobs"
            db_path = troot / "t.db"
            shutil.copytree(EIGHT_DIR, pkg)
            for cg in sorted(CAND_DIR.glob("*.glb")):
                shutil.copy2(cg, pkg / cg.name)
            conn = db.connect(db_path)
            db.init_db(conn)
            import_package(conn, pkg, assets_root, expected_garments=8)
            seed_v2_catalog(conn)
            conn.close()

            with mock.patch.dict(
                os.environ,
                {
                    "OOTD_BODY_PRESETS_ROOT": str(PRESETS_DIR),
                    "OOTD_AI_MODE": "mock",
                    "OOTD_AUTH_TOKENS_JSON": json.dumps(
                        {"tok-c1": {"principal_id": "user-c1", "role": "consumer"}}
                    ),
                },
                clear=False,
            ):
                client = TestClient(
                    app_mod.create_app(db_path=db_path, assets_root=assets_root, jobs_root=jobs_root)
                )
                hdr = {"Authorization": "Bearer tok-c1"}

                for label, inner_id, isz, outer_id, osz, exp_level, exp_action in (
                    ("07", "top-002", "M", "outer-002", "M", "none", "render"),
                    ("02", "top-002", "XL", "outer-001", "M", "incompatible", "keep_previous_and_prompt"),
                ):
                    with self.subTest(case=label):
                        r_in = client.post(
                            "/v1/garments/adapt",
                            headers=hdr,
                            json={"product_id": f"sku-{inner_id}", "preset_id": "preset-m", "size": isz},
                        )
                        self.assertEqual(r_in.status_code, 200, r_in.text)
                        in_key = r_in.json()["cache_key"]
                        r_out = client.post(
                            "/v1/garments/adapt",
                            headers=hdr,
                            json={
                                "product_id": f"sku-{outer_id}",
                                "preset_id": "preset-m",
                                "size": osz,
                                "inner_adaptation_key": in_key,
                                "expected_inner_product_id": f"sku-{inner_id}",
                                "expected_inner_size": isz,
                            },
                        )
                        self.assertEqual(r_out.status_code, 200, r_out.text)
                        rep = r_out.json().get("report") or {}
                        out_level = rep.get("layer_conflict_level") or r_out.json().get("layer_conflict_level")
                        out_action = rep.get("recommended_client_action") or r_out.json().get("recommended_client_action")
                        self.assertEqual(out_level, exp_level)
                        self.assertEqual(out_action, exp_action)

                        r_sh = client.post(
                            "/v1/share/outfits",
                            headers=hdr,
                            json={
                                "person_id": "person-001",
                                "catalog_version": "ecommerce-v2-8sku",
                                "garment_ids": [inner_id, outer_id],
                                "garment_sizes": {inner_id: isz, outer_id: osz},
                                "title": f"consistency-{label}",
                            },
                        )
                        self.assertEqual(r_sh.status_code, 201, r_sh.text)
                        sid = r_sh.json()["share_id"]
                        r_pub = client.get(f"/v1/share/{sid}")
                        self.assertEqual(r_pub.status_code, 200, r_pub.text)
                        pdata = r_pub.json()
                        self.assertEqual(pdata.get("layer_conflict_level"), exp_level)
                        self.assertEqual(pdata.get("recommended_client_action"), exp_action)


if __name__ == "__main__":
    unittest.main()
