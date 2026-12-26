"""Start an isolated local V2.3.2 candidate demo server (FastAPI + candidate overlay + UTF-8 shares).

Never mutates ``shared-models/fullbody-2dgs-v5-ecommerce-8sku/`` or any production DB.
Never prints plaintext auth tokens to stdout/logs.
Supports explicit rollback by passing ``--candidate-overlay-dir ""``.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import uvicorn

SERVER_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = SERVER_DIR.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

import app as app_mod  # noqa: E402
import db  # noqa: E402
from importer import import_package  # noqa: E402
from seed_v2_catalog import seed_v2_catalog  # noqa: E402

EIGHT_SKU_DIR = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"
DEFAULT_CAND_DIR = REPO_DIR / "shared-models" / "candidates" / "v23-visual-fixes"
PRESETS_ROOT = REPO_DIR / "shared-models" / "body-presets"
DEFAULT_DEMO_TOKEN = "demo-v232-token"


def build_demo_app(overlay_dir: Path | None, work_root: Path, *, auth_token: str, auth_token_source: str, host: str, port: int):
    pkg_dir = (work_root / "pkg").resolve()
    if pkg_dir == EIGHT_SKU_DIR.resolve():
        raise ValueError("work_root/pkg must not point at original 8-SKU directory")
    if pkg_dir.exists():
        shutil.rmtree(pkg_dir)
    shutil.copytree(EIGHT_SKU_DIR, pkg_dir)

    applied: list[str] = []
    if overlay_dir is not None:
        if not overlay_dir.is_dir():
            raise FileNotFoundError(
                f"Candidate overlay directory not found: {overlay_dir}. "
                'Pass --candidate-overlay-dir "" explicitly to run original 8-SKU.'
            )
        for g in sorted(overlay_dir.glob("*.glb")):
            shutil.copy2(g, pkg_dir / g.name)
            applied.append(g.name)
        if not applied:
            raise ValueError(f"No .glb files found in candidate overlay directory: {overlay_dir}")

    db_path = work_root / "demo.db"
    if db_path.exists():
        db_path.unlink()
    assets_root = work_root / "assets"
    if assets_root.exists():
        shutil.rmtree(assets_root)
    jobs_root = work_root / "jobs"
    jobs_root.mkdir(parents=True, exist_ok=True)

    conn = db.connect(db_path)
    db.init_db(conn)
    import_package(conn, pkg_dir, assets_root, expected_garments=8)
    seed_v2_catalog(conn)
    # Pre-seed public shares with UTF-8 Chinese titles for immediate demo / browser verification
    seeds = [
        ("SHARE_01", ["top-002", "outer-001", "bottom-001"], {"top-002": "M", "outer-001": "M", "bottom-001": "M"}, "用例01·白T(M)+藏青卫衣(M)"),
        ("SHARE_02", ["top-002", "outer-001", "bottom-001"], {"top-002": "XL", "outer-001": "M", "bottom-001": "M"}, "用例02·白T(XL)+藏青卫衣(M)冲突拦截"),
        ("SHARE_07", ["top-002", "outer-002", "bottom-001"], {"top-002": "M", "outer-002": "M", "bottom-001": "M"}, "用例07·白T(M)+深灰夹克(M)"),
        ("SHARE_08", ["top-002", "outer-002", "bottom-001"], {"top-002": "XL", "outer-002": "M", "bottom-001": "M"}, "用例08·白T(XL)+深灰夹克(M)冲突拦截"),
        ("SHARE_WARN", ["top-001", "outer-001", "bottom-001"], {"top-001": "L", "outer-001": "M", "bottom-001": "M"}, "警告态·黑T(L)+藏青卫衣(M)"),
        ("SHARE_WHITE", ["top-002", "bottom-001"], {"top-002": "M", "bottom-001": "M"}, "白T下摆袖口实测·中文标题编码验收"),
    ]
    for sid, gids, sz_map, title in seeds:
        db.create_outfit_share(
            conn,
            share_id=sid,
            person_id="person-001",
            catalog_version="ecommerce-v2-8sku",
            garment_ids=gids,
            title=title,
            reason="V2.3.2 演示预置分享",
            weather_context={"_garment_sizes": sz_map, "_share_body_mode": "public_preset", "_owner_principal_id": "demo-user"},
            ttl_hours=24,
        )
    conn.close()

    os.environ["OOTD_BODY_PRESETS_ROOT"] = str(PRESETS_ROOT)
    os.environ["OOTD_AI_MODE"] = "mock"
    os.environ["OOTD_AUTH_TOKENS_JSON"] = json.dumps(
        {auth_token: {"principal_id": "demo-user", "role": "admin"}}
    )
    os.environ["OOTD_ASSET_OVERLAY_LABEL"] = (
        f"v2.3.2-cand({len(applied)}files)" if applied else "original-8sku"
    )
    app = app_mod.create_app(db_path=db_path, assets_root=assets_root, jobs_root=jobs_root, token=auth_token)
    print(f"[DEMO] backend=http://{host}:{port} health=/v1/health", flush=True)
    print(f"[DEMO] overlay={applied or 'NONE (explicit original 8-SKU)'}", flush=True)
    print(f"[DEMO] auth_token_source={auth_token_source} (plaintext omitted from logs)", flush=True)
    print(f"[DEMO] work_root={work_root}", flush=True)
    print(f"[DEMO] shares={[s[0] for s in seeds]}", flush=True)
    print(
        f"[DEMO] readonly_example=http://127.0.0.1:5179/?share=SHARE_02&api=http://{host}:{port}",
        flush=True,
    )
    return app


def main() -> int:
    parser = argparse.ArgumentParser(description="Run isolated V2.3.2 candidate demo backend")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8019)
    parser.add_argument(
        "--candidate-overlay-dir",
        default=str(DEFAULT_CAND_DIR),
        help='Candidate GLB overlay directory; pass "" explicitly to run original 8-SKU.',
    )
    parser.add_argument("--work-dir", default="")
    parser.add_argument("--token", default="", help="Optional bearer token override (prefer OOTD_DEMO_TOKEN env var).")
    args = parser.parse_args()

    if args.token:
        auth_token, auth_source = args.token, "cli_arg"
    elif os.environ.get("OOTD_DEMO_TOKEN"):
        auth_token, auth_source = os.environ["OOTD_DEMO_TOKEN"], "env:OOTD_DEMO_TOKEN"
    else:
        auth_token, auth_source = DEFAULT_DEMO_TOKEN, "local_loopback_default"

    work_root = Path(args.work_dir).resolve() if args.work_dir else Path(tempfile.mkdtemp(prefix="ootd_v232_demo_"))
    work_root.mkdir(parents=True, exist_ok=True)
    overlay_arg = args.candidate_overlay_dir.strip()
    overlay = Path(overlay_arg).resolve() if overlay_arg else None
    app = build_demo_app(overlay, work_root, auth_token=auth_token, auth_token_source=auth_source, host=args.host, port=args.port)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
