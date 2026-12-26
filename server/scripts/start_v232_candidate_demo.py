"""Start an isolated local V2.3.2 candidate demo server (FastAPI + candidate overlay + UTF-8 shares).

Safety hardening:
- Defaults to a fresh OS temp directory stamped with ``.ootd_v232_demo_workspace.json``.
- Refuses to clean or reuse any existing directory that lacks a valid ownership marker
  or contains any non-allowlisted entry.
- Rejects repository root, ``shared-models``, source/output directories, drive roots,
  user home directory, and any symlink or Windows junction/reparse point.
- Never mutates ``shared-models/fullbody-2dgs-v5-ecommerce-8sku/`` or any production DB.
- Never prints plaintext auth tokens to stdout/logs.
- Supports explicit rollback by passing ``--candidate-overlay-dir ""``.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import sys
import tempfile
from datetime import datetime, timezone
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

WORKSPACE_MARKER_NAME = ".ootd_v232_demo_workspace.json"
WORKSPACE_MARKER_APP = "ootd_v232_candidate_demo"
WORKSPACE_MARKER_SCHEMA = 1
ALLOWED_WORKSPACE_ENTRIES = frozenset(
    {
        WORKSPACE_MARKER_NAME,
        "pkg",
        "assets",
        "jobs",
        "demo.db",
        "demo.db-wal",
        "demo.db-shm",
    }
)
FILE_ATTRIBUTE_REPARSE_POINT = 0x400


def _norm_path(path: str | Path) -> str:
    return os.path.normcase(os.path.abspath(str(path)))


def _norm_realpath(path: str | Path) -> str:
    return os.path.normcase(os.path.realpath(str(path)))


def _is_within_or_equal(child: str, parent: str) -> bool:
    c = os.path.normcase(os.path.abspath(child)).rstrip("\\/")
    p = os.path.normcase(os.path.abspath(parent)).rstrip("\\/")
    if not p:
        return True
    return c == p or c.startswith(p + os.sep)


def _is_link_or_junction(path: Path) -> bool:
    """Detect POSIX symlinks and Windows junctions / reparse points without following them."""
    if not path.exists() and not path.is_symlink():
        return False
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    if attrs and (attrs & FILE_ATTRIBUTE_REPARSE_POINT):
        return True
    if hasattr(os.path, "isjunction"):
        try:
            if os.path.isjunction(path):
                return True
        except OSError:
            pass
    return False


def _has_reparse_ancestor(path: Path) -> Path | None:
    """Return the path or any existing ancestor that is a symlink/junction, if any."""
    cur = Path(os.path.abspath(str(path)))
    seen: set[str] = set()
    while True:
        key = _norm_path(cur)
        if key in seen:
            break
        seen.add(key)
        if _is_link_or_junction(cur):
            return cur
        parent = cur.parent
        if parent == cur:
            break
        cur = parent
    return None


def _is_valid_marker(marker_path: Path) -> bool:
    if not marker_path.is_file() or _is_link_or_junction(marker_path):
        return False
    try:
        data = json.loads(marker_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return False
    return (
        isinstance(data, dict)
        and data.get("app") == WORKSPACE_MARKER_APP
        and data.get("schema_version") == WORKSPACE_MARKER_SCHEMA
    )


def _write_marker(work_root: Path) -> None:
    marker_path = work_root / WORKSPACE_MARKER_NAME
    if marker_path.exists():
        return
    payload = {
        "app": WORKSPACE_MARKER_APP,
        "schema_version": WORKSPACE_MARKER_SCHEMA,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    marker_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _assert_not_protected_path(target_real: str, *, repo_dir: Path, label: str) -> None:
    repo_real = _norm_realpath(repo_dir)
    home_real = _norm_realpath(Path.home())
    drive_root = os.path.normcase(os.path.splitdrive(target_real)[0] + os.sep)

    # Reject drive root / filesystem root / home dir
    if target_real.rstrip("\\/") == drive_root.rstrip("\\/"):
        raise ValueError(f"Refusing to use drive/filesystem root as {label}: {target_real}")
    if target_real.rstrip("\\/") == home_real.rstrip("\\/"):
        raise ValueError(f"Refusing to use user home directory as {label}: {target_real}")

    # Reject repository root and any ancestor containing the repository
    if _is_within_or_equal(repo_real, target_real):
        raise ValueError(f"Refusing to use repository root or ancestor as {label}: {target_real}")

    # Reject sensitive repository subdirectories (and their ancestors/descendants)
    protected_subdirs = (
        repo_dir / "shared-models",
        repo_dir / "server",
        repo_dir / "web",
        repo_dir / "android",
        repo_dir / "reconstruction",
        repo_dir / "docs",
        repo_dir / "outputs",
        repo_dir / ".git",
    )
    for sub in protected_subdirs:
        sub_real = _norm_realpath(sub)
        if _is_within_or_equal(target_real, sub_real) or _is_within_or_equal(sub_real, target_real):
            raise ValueError(f"Refusing to use protected directory ({sub.name}) as {label}: {target_real}")

    # Also disallow placing custom demo cleanup dir anywhere inside the repo tree
    if _is_within_or_equal(target_real, repo_real):
        raise ValueError(f"Refusing to use a directory inside the repository as {label}: {target_real}")


def validate_and_prepare_work_root(
    raw_work_dir: str | Path | None = None,
    *,
    repo_dir: Path = REPO_DIR,
) -> Path:
    """Validate ownership and safety of demo work directory, creating and stamping it if needed."""
    raw_str = str(raw_work_dir).strip() if raw_work_dir is not None else ""
    if not raw_str:
        work_root = Path(tempfile.mkdtemp(prefix="ootd_v232_demo_")).resolve()
        _write_marker(work_root)
        return work_root

    candidate = Path(os.path.abspath(raw_str))
    reparse_hit = _has_reparse_ancestor(candidate)
    if reparse_hit is not None:
        raise ValueError(f"Refusing symlink/junction in --work-dir path: {reparse_hit}")

    target_real = _norm_realpath(candidate)
    _assert_not_protected_path(target_real, repo_dir=repo_dir, label="demo work-dir")

    work_root = Path(os.path.realpath(candidate))
    if work_root.exists():
        if not work_root.is_dir():
            raise ValueError(f"--work-dir exists and is not a directory: {work_root}")
        entries = list(work_root.iterdir())
        if entries:
            marker_path = work_root / WORKSPACE_MARKER_NAME
            if not _is_valid_marker(marker_path):
                raise ValueError(
                    f"Refusing to reuse/clean directory without valid {WORKSPACE_MARKER_NAME}: {work_root}"
                )
            unexpected = sorted(p.name for p in entries if p.name not in ALLOWED_WORKSPACE_ENTRIES)
            if unexpected:
                raise ValueError(
                    f"Refusing to clean demo directory containing unexpected entries {unexpected}: {work_root}"
                )
            for entry in entries:
                if _is_link_or_junction(entry):
                    raise ValueError(f"Refusing symlink/junction inside demo directory: {entry}")
        else:
            _write_marker(work_root)
    else:
        work_root.mkdir(parents=True, exist_ok=True)
        _write_marker(work_root)

    return work_root


def _validate_overlay_dir(overlay_dir: Path | None, work_root: Path) -> Path | None:
    if overlay_dir is None:
        return None
    reparse_hit = _has_reparse_ancestor(overlay_dir)
    if reparse_hit is not None:
        raise ValueError(f"Refusing symlink/junction in --candidate-overlay-dir path: {reparse_hit}")
    resolved = Path(os.path.realpath(overlay_dir))
    if not resolved.is_dir():
        raise FileNotFoundError(
            f"Candidate overlay directory not found: {resolved}. "
            'Pass --candidate-overlay-dir "" explicitly to run original 8-SKU.'
        )
    work_real = _norm_realpath(work_root)
    ov_real = _norm_realpath(resolved)
    if _is_within_or_equal(work_real, ov_real) or _is_within_or_equal(ov_real, work_real):
        raise ValueError("demo work-dir and candidate overlay directory must not overlap or nest")
    return resolved


def _safe_remove_tree(path: Path, work_root: Path) -> None:
    if not path.exists() and not path.is_symlink():
        return
    if _is_link_or_junction(path):
        raise ValueError(f"Refusing to delete symlink/junction inside demo directory: {path}")
    if not _is_within_or_equal(_norm_realpath(path), _norm_realpath(work_root)):
        raise ValueError(f"Refusing to delete path outside demo work-dir: {path}")
    if _norm_realpath(path) == _norm_realpath(work_root):
        raise ValueError(f"Refusing to delete demo work-dir itself: {path}")
    shutil.rmtree(path)


def build_demo_app(
    overlay_dir: Path | None,
    work_root: Path,
    *,
    auth_token: str,
    auth_token_source: str,
    host: str,
    port: int,
):
    work_root = validate_and_prepare_work_root(work_root)
    overlay_dir = _validate_overlay_dir(overlay_dir, work_root)

    pkg_dir = work_root / "pkg"
    if _norm_realpath(pkg_dir) == _norm_realpath(EIGHT_SKU_DIR):
        raise ValueError("work_root/pkg must not point at original 8-SKU directory")
    _safe_remove_tree(pkg_dir, work_root)
    shutil.copytree(EIGHT_SKU_DIR, pkg_dir)

    applied: list[str] = []
    if overlay_dir is not None:
        for g in sorted(overlay_dir.glob("*.glb")):
            if _is_link_or_junction(g):
                raise ValueError(f"Refusing symlink/junction GLB in overlay directory: {g}")
            shutil.copy2(g, pkg_dir / g.name)
            applied.append(g.name)
        if not applied:
            raise ValueError(f"No .glb files found in candidate overlay directory: {overlay_dir}")

    for db_name in ("demo.db", "demo.db-wal", "demo.db-shm"):
        db_file = work_root / db_name
        if db_file.exists() or db_file.is_symlink():
            if _is_link_or_junction(db_file):
                raise ValueError(f"Refusing symlink/junction DB file inside demo directory: {db_file}")
            db_file.unlink()
    db_path = work_root / "demo.db"

    assets_root = work_root / "assets"
    _safe_remove_tree(assets_root, work_root)
    jobs_root = work_root / "jobs"
    if jobs_root.exists() or jobs_root.is_symlink():
        if _is_link_or_junction(jobs_root):
            raise ValueError(f"Refusing symlink/junction jobs dir inside demo directory: {jobs_root}")
    jobs_root.mkdir(parents=True, exist_ok=True)
    _write_marker(work_root)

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

    work_root = validate_and_prepare_work_root(args.work_dir or None)
    overlay_arg = args.candidate_overlay_dir.strip()
    overlay = Path(os.path.abspath(overlay_arg)) if overlay_arg else None
    app = build_demo_app(overlay, work_root, auth_token=auth_token, auth_token_source=auth_source, host=args.host, port=args.port)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
