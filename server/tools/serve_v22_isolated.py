"""Start a temporary isolated localhost-only FastAPI server for V2.2 manual/browser E2E.

Creates a fresh temporary directory for SQLite, assets, and jobs, imports
``shared-models/fullbody-2dgs-v5-ecommerce-8sku``, seeds the V2 catalog and body
presets via ``seed_v2_catalog.py``, and serves on ``127.0.0.1:<port>`` until
terminated. Cleans up the temporary directory on exit.
"""

from __future__ import annotations

import argparse
import os
import secrets
import shutil
import signal
import sys
import tempfile
from pathlib import Path

import uvicorn

SERVER_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = SERVER_DIR.parent
DEFAULT_PACKAGE = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"


def main() -> int:
    parser = argparse.ArgumentParser(description="Start isolated localhost V2.2 server for browser/perf E2E")
    parser.add_argument("--port", type=int, default=18082)
    parser.add_argument("--package-dir", default=str(DEFAULT_PACKAGE))
    parser.add_argument("--candidate-overlay-dir", default="", help="Optional candidate GLB overlay dir (copied into temp package)")
    parser.add_argument("--expected-garments", type=int, default=8)
    parser.add_argument("--token-env", default="OOTD_E2E_TOKEN", help="Env var holding local test token")
    parser.add_argument("--ready-file", default="", help="Optional path to write JSON readiness marker")
    args = parser.parse_args()

    token = os.environ.get(args.token_env, "").strip() or f"v22-e2e-{secrets.token_hex(8)}"
    tmp_dir = Path(tempfile.mkdtemp(prefix="ootd_v22_live_"))

    def _cleanup(*_args) -> None:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    try:
        db_path = tmp_dir / "ootd_isolated.db"
        assets_root = tmp_dir / "server-assets"
        jobs_root = tmp_dir / "reconstruct-jobs"

        os.environ["OOTD_DB_PATH"] = str(db_path)
        os.environ["OOTD_ASSETS_ROOT"] = str(assets_root)
        os.environ["OOTD_JOBS_ROOT"] = str(jobs_root)
        os.environ["OOTD_AUTH_TOKEN"] = token
        os.environ["OOTD_BODY_PRESETS_ROOT"] = str(REPO_DIR / "shared-models" / "body-presets")
        os.environ["OOTD_AI_MODE"] = "mock"

        if str(SERVER_DIR) not in sys.path:
            sys.path.insert(0, str(SERVER_DIR))

        import db  # noqa: E402
        from importer import import_package  # noqa: E402
        from seed_v2_catalog import seed_v2_catalog  # noqa: E402

        effective_pkg = Path(args.package_dir).resolve()
        overlaid_files: list[str] = []
        if args.candidate_overlay_dir.strip():
            ov_dir = Path(args.candidate_overlay_dir).resolve()
            os.environ["OOTD_ASSET_OVERLAY_LABEL"] = ov_dir.name
            if not ov_dir.is_dir():
                raise FileNotFoundError(f"候选覆盖目录不存在：{ov_dir}")
            tmp_pkg = tmp_dir / "effective-pkg"
            tmp_pkg.mkdir(parents=True, exist_ok=True)
            for src in effective_pkg.iterdir():
                if src.is_file():
                    shutil.copy2(src, tmp_pkg / src.name)
            for ov in sorted(ov_dir.glob("*.glb")):
                shutil.copy2(ov, tmp_pkg / ov.name)
                overlaid_files.append(ov.name)
            mf = tmp_pkg / "manifest.json"
            if mf.is_file():
                import hashlib, json as _json
                meta = _json.loads(mf.read_text(encoding="utf-8"))
                for entry in (meta.get("garments") or []):
                    gp = tmp_pkg / (entry.get("file") or "")
                    if gp.is_file():
                        raw = gp.read_bytes()
                        entry["sha256"] = hashlib.sha256(raw).hexdigest()
                        entry["size_bytes"] = len(raw)
                mf.write_text(_json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            effective_pkg = tmp_pkg

        conn = db.connect(db_path)
        db.init_db(conn)
        import_package(conn, effective_pkg, assets_root, expected_garments=args.expected_garments)
        seed_v2_catalog(conn)
        conn.close()

        import app as app_module  # noqa: E402

        if args.ready_file:
            import json
            rf = Path(args.ready_file)
            rf.parent.mkdir(parents=True, exist_ok=True)
            rf.write_text(
                json.dumps(
                    {
                        "url": f"http://127.0.0.1:{args.port}",
                        "token_set": True,
                        "isolated_dir": str(tmp_dir),
                        "package_dir": str(args.package_dir),
                        "candidate_overlay_dir": args.candidate_overlay_dir.strip() or None,
                        "overlaid_files": overlaid_files,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

        print(f"[ISOLATED-READY] url=http://127.0.0.1:{args.port} db={db_path}", flush=True)
        signal.signal(signal.SIGTERM, lambda s, f: sys.exit(0))
        uvicorn.run(app_module.app, host="127.0.0.1", port=args.port, log_level="warning")
        return 0
    finally:
        _cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
