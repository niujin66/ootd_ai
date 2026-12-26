"""Repeatable isolated local HTTP acceptance runner for V2.2 T01/T05.

Creates a fresh temporary directory for SQLite, assets, jobs, and adaptation cache,
imports ``shared-models/fullbody-2dgs-v5-ecommerce-8sku``, runs ``seed_v2_catalog.py``,
starts an isolated localhost-only uvicorn server on a free port, invokes
``reconcile_v22_offline_and_api.py --mode http --check-warm-cache --strict``,
and shuts down the server cleanly.

Never touches existing databases, user assets, or running servers.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = SERVER_DIR.parent
DEFAULT_PACKAGE = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_health(url: str, timeout_s: float = 20.0) -> None:
    deadline = time.time() + timeout_s
    last_err = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/v1/health", timeout=2) as r:
                if r.status == 200:
                    return
        except Exception as exc:
            last_err = exc
            time.sleep(0.25)
    raise RuntimeError(f"隔离测试服务健康检查超时：{last_err}")


def _check_auth_contract(base_url: str, valid_token: str) -> dict[str, int]:
    """Verify protected routes reject missing/invalid tokens and accept valid token (never logs tokens)."""
    results: dict[str, int] = {}
    url = f"{base_url}/v1/merchant/overview"
    for label, headers in [
        ("missing_token", {}),
        ("invalid_token", {"Authorization": "Bearer invalid-probe-token"}),
        ("valid_token", {"Authorization": f"Bearer {valid_token}"}),
    ]:
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                results[label] = r.status
        except urllib.error.HTTPError as exc:
            results[label] = exc.code
    if results["missing_token"] != 401 or results["invalid_token"] != 401 or results["valid_token"] != 200:
        raise RuntimeError(f"鉴权契约异常：{results}")
    return results


def _materialize_overlay_package(base_pkg: Path, overlay_dir: Path | None, dest_dir: Path) -> Path:
    if overlay_dir is None:
        return base_pkg
    if not overlay_dir.is_dir():
        raise FileNotFoundError(f"候选覆盖目录不存在：{overlay_dir}")
    dest_dir.mkdir(parents=True, exist_ok=True)
    for src in base_pkg.iterdir():
        if src.is_file():
            shutil.copy2(src, dest_dir / src.name)
    for ov in sorted(overlay_dir.glob("*.glb")):
        shutil.copy2(ov, dest_dir / ov.name)
    # Refresh manifest.json sha256/size_bytes for overlaid GLBs when manifest exists
    mf = dest_dir / "manifest.json"
    if mf.is_file():
        import hashlib
        meta = json.loads(mf.read_text(encoding="utf-8"))
        for entry in (meta.get("garments") or []):
            rel = entry.get("file") or ""
            gp = dest_dir / rel
            if gp.is_file():
                raw = gp.read_bytes()
                entry["sha256"] = hashlib.sha256(raw).hexdigest()
                entry["size_bytes"] = len(raw)
        mf.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return dest_dir


def _inventory_effective_pkg(effective_pkg: Path, overlay_dir: Path | None) -> list[dict[str, object]]:
    import hashlib
    overlaid = {p.name for p in overlay_dir.glob("*.glb")} if overlay_dir else set()
    rows: list[dict[str, object]] = []
    manifest_ver = ""
    mf = effective_pkg / "manifest.json"
    if mf.is_file():
        try:
            mobj = json.loads(mf.read_text(encoding="utf-8"))
            manifest_ver = str(mobj.get("catalog_version") or mobj.get("version") or "")
        except Exception:
            manifest_ver = "invalid_manifest"
    for gp in sorted(effective_pkg.glob("*.glb")):
        if gp.name.startswith("person"):
            continue
        raw = gp.read_bytes()
        rows.append(
            {
                "relative_file": gp.name,
                "sha256": hashlib.sha256(raw).hexdigest(),
                "size_bytes": len(raw),
                "manifest_version": manifest_ver,
                "source": "overlay" if gp.name in overlaid else ("custom" if effective_pkg.resolve() != DEFAULT_PACKAGE.resolve() and overlay_dir is None else "original"),
            }
        )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="V2.2/V2.3 隔离本地 HTTP 12 组一键验收工具（T01/T05/A1/B2）")
    parser.add_argument("--cases", default="12cases", help="12cases | key5 | 01,02,06,08")
    parser.add_argument("--output-dir", required=True, help="验收输出目录（建议 outputs/v23-acceptance/<tag>）")
    parser.add_argument("--package-dir", default=str(DEFAULT_PACKAGE), help="八件商品资产包目录")
    parser.add_argument("--candidate-overlay-dir", default="", help="可选：候选单品 GLB 叠加目录（仅在临时包中覆盖，不动原资产）")
    parser.add_argument("--expected-garments", type=int, default=8)
    args = parser.parse_args()

    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    temp_token = f"v22-test-{secrets.token_hex(12)}"

    with tempfile.TemporaryDirectory(prefix="ootd_v22_http_") as tmp:
        tmp_path = Path(tmp)
        db_path = tmp_path / "ootd_isolated.db"
        assets_root = tmp_path / "server-assets"
        jobs_root = tmp_path / "reconstruct-jobs"
        overlay_path = Path(args.candidate_overlay_dir).resolve() if args.candidate_overlay_dir.strip() else None
        effective_pkg = _materialize_overlay_package(Path(args.package_dir).resolve(), overlay_path, tmp_path / "effective-pkg")

        env = dict(os.environ)
        env["OOTD_DB_PATH"] = str(db_path)
        env["OOTD_ASSETS_ROOT"] = str(assets_root)
        env["OOTD_JOBS_ROOT"] = str(jobs_root)
        env["OOTD_AUTH_TOKEN"] = temp_token
        env["OOTD_BODY_PRESETS_ROOT"] = str(REPO_DIR / "shared-models" / "body-presets")
        env["OOTD_AI_MODE"] = "mock"
        env["PYTHONUTF8"] = "1"

        # 1) Seed isolated SQLite & import 8-SKU package (or temp overlay copy)
        seed_proc = subprocess.run(
            [
                sys.executable,
                str(SERVER_DIR / "seed_v2_catalog.py"),
                "--db-path", str(db_path),
                "--assets-root", str(assets_root),
                "--import-package", str(effective_pkg),
                "--expected-garments", str(args.expected_garments),
            ],
            cwd=str(REPO_DIR),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if seed_proc.returncode != 0:
            (out_dir / "seed_error.log").write_text(seed_proc.stdout + "\n" + seed_proc.stderr, encoding="utf-8")
            print(f"[SEED-FAIL] exit={seed_proc.returncode}")
            return seed_proc.returncode

        # 2) Start isolated localhost-only uvicorn
        srv_log = out_dir / "server.log"
        with srv_log.open("w", encoding="utf-8") as lf:
            proc = subprocess.Popen(
                [
                    sys.executable,
                    "-m", "uvicorn",
                    "app:app",
                    "--host", "127.0.0.1",
                    "--port", str(port),
                ],
                cwd=str(SERVER_DIR),
                env=env,
                stdout=lf,
                stderr=subprocess.STDOUT,
            )
            try:
                _wait_health(base_url, timeout_s=25.0)
                auth_check = _check_auth_contract(base_url, temp_token)
                print(f"[AUTH-CHECK] {auth_check}")
                rec_cmd = [
                    sys.executable,
                    str(REPO_DIR / "reconstruction" / "tools" / "reconcile_v22_offline_and_api.py"),
                    "--mode", "http",
                    "--cases", args.cases,
                    "--garments-dir", str(effective_pkg),
                    "--server-url", base_url,
                    "--token", temp_token,
                    "--check-warm-cache",
                    "--strict",
                    "--output-dir", str(out_dir),
                ]
                custom_cat_spec = effective_pkg / "catalog_spec.json"
                if custom_cat_spec.is_file():
                    rec_cmd.extend(["--catalog-spec", str(custom_cat_spec)])
                rec_proc = subprocess.run(
                    rec_cmd,
                    cwd=str(REPO_DIR),
                    env=env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                print(rec_proc.stdout.strip())
                if rec_proc.stderr.strip():
                    print(rec_proc.stderr.strip(), file=sys.stderr)
                sys.path.insert(0, str(REPO_DIR))
                sys.path.insert(0, str(SERVER_DIR))
                from garment_fit_service import CACHE_SCHEMA_VERSION
                from reconstruction.garment_adaptation import ADAPTATION_ALGO_VERSION
                meta = {
                    "server_url": base_url,
                    "cases": args.cases,
                    "package_dir": str(args.package_dir),
                    "candidate_overlay_dir": str(overlay_path) if overlay_path else None,
                    "expected_garments": args.expected_garments,
                    "algo_version": ADAPTATION_ALGO_VERSION,
                    "cache_schema_version": CACHE_SCHEMA_VERSION,
                    "effective_assets": _inventory_effective_pkg(effective_pkg, overlay_path),
                    "ai_mode": env["OOTD_AI_MODE"],
                    "auth_check": auth_check,
                    "seed_exit": seed_proc.returncode,
                    "reconcile_exit": rec_proc.returncode,
                    "note": "临时隔离 SQLite/缓存/资产目录已随进程自动销毁，未记录任何令牌明文。",
                }
                (out_dir / "run_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
                return rec_proc.returncode
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())
