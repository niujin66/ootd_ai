"""V2.3 A1 tests: Git LFS GLB binary preflight checker & auth contract checks."""

from __future__ import annotations

import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

SERVER_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = SERVER_DIR.parent
TOOLS_DIR = SERVER_DIR / "tools"
for p in (SERVER_DIR, TOOLS_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import app as app_module  # noqa: E402
import check_glb_lfs_assets as checker  # noqa: E402
import db  # noqa: E402
from importer import import_package  # noqa: E402
from seed_v2_catalog import seed_v2_catalog  # noqa: E402


def _make_minimal_glb(version: int = 2, declare_extra: int = 0) -> bytes:
    jbytes = b'{"asset":{"version":"2.0"}} '
    header_len = 12
    chunk_len = 8 + len(jbytes)
    total = header_len + chunk_len
    out = bytearray(total)
    struct.pack_into("<4sII", out, 0, b"glTF", version, total + declare_extra)
    struct.pack_into("<I4s", out, 12, len(jbytes), b"JSON")
    out[20:] = jbytes
    return bytes(out)


class TestV23LfsPreflightAndAuth(unittest.TestCase):
    def test_check_glb_valid_and_negative_cases(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ootd_v23_glbchk_") as tmp:
            root = Path(tmp)
            valid = root / "valid.glb"
            valid.write_bytes(_make_minimal_glb(version=2, declare_extra=0))
            self.assertIsNone(checker.check_glb_file(valid, repo_root=root))

            lfs_ptr = root / "ptr.glb"
            lfs_ptr.write_text(
                "version https://git-lfs.github.com/spec/v1\noid sha256:0000\nsize 12345\n",
                encoding="utf-8",
            )
            err = checker.check_glb_file(lfs_ptr, repo_root=root)
            self.assertIsNotNone(err)
            self.assertIn("LFS_POINTER", err)

            trunc = root / "truncated.glb"
            trunc.write_bytes(_make_minimal_glb(version=2, declare_extra=64))
            err_t = checker.check_glb_file(trunc, repo_root=root)
            self.assertIsNotNone(err_t)
            self.assertIn("SIZE_MISMATCH", err_t)

            bad_ver = root / "v1.glb"
            bad_ver.write_bytes(_make_minimal_glb(version=1, declare_extra=0))
            err_v = checker.check_glb_file(bad_ver, repo_root=root)
            self.assertIsNotNone(err_v)
            self.assertIn("BAD_VERSION", err_v)

            tiny = root / "tiny.glb"
            tiny.write_bytes(b"glTF")
            err_s = checker.check_glb_file(tiny, repo_root=root)
            self.assertIsNotNone(err_s)
            self.assertIn("TRUNCATED", err_s)

            missing = root / "missing.glb"
            err_m = checker.check_glb_file(missing, repo_root=root)
            self.assertIsNotNone(err_m)
            self.assertIn("MISSING", err_m)

    def test_reconcile_http_mode_fails_fast_without_server_url(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ootd_v23_rec_") as tmp:
            proc = subprocess.run(
                [
                    sys.executable,
                    str(REPO_DIR / "reconstruction" / "tools" / "reconcile_v22_offline_and_api.py"),
                    "--mode", "http",
                    "--output-dir", tmp,
                ],
                cwd=str(REPO_DIR),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("--server-url", proc.stdout + proc.stderr)

    def test_protected_endpoint_rejects_missing_and_invalid_token_and_accepts_valid(self) -> None:
        pkg = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"
        with tempfile.TemporaryDirectory(prefix="ootd_v23_auth_") as tmp:
            root = Path(tmp)
            db_path = root / "auth.db"
            conn = db.connect(db_path)
            db.init_db(conn)
            import_package(conn, pkg, root / "assets", expected_garments=8)
            seed_v2_catalog(conn)
            conn.close()
            app = app_module.create_app(
                db_path=db_path,
                assets_root=root / "assets",
                jobs_root=root / "jobs",
                token="isolated-unit-token",
            )
            client = TestClient(app)
            self.assertEqual(client.get("/v1/merchant/overview").status_code, 401)
            self.assertEqual(
                client.get("/v1/merchant/overview", headers={"Authorization": "Bearer wrong"}).status_code,
                401,
            )
            self.assertEqual(
                client.get("/v1/merchant/overview", headers={"Authorization": "Bearer isolated-unit-token"}).status_code,
                200,
            )


if __name__ == "__main__":
    unittest.main()
