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
import socket
import subprocess
import sys
import tempfile
import time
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


def main() -> int:
    parser = argparse.ArgumentParser(description="V2.2 隔离本地 HTTP 12 组一键验收工具（T01/T05）")
    parser.add_argument("--cases", default="12cases", help="12cases | key5 | 01,02,06,08")
    parser.add_argument("--output-dir", required=True, help="验收输出目录（建议 outputs/v22-integration/<tag>）")
    parser.add_argument("--package-dir", default=str(DEFAULT_PACKAGE), help="八件商品资产包目录")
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

        env = dict(os.environ)
        env["OOTD_DB_PATH"] = str(db_path)
        env["OOTD_ASSETS_ROOT"] = str(assets_root)
        env["OOTD_JOBS_ROOT"] = str(jobs_root)
        env["OOTD_API_TOKEN"] = temp_token
        env["OOTD_BODY_PRESETS_ROOT"] = str(REPO_DIR / "shared-models" / "body-presets")
        env["OOTD_LLM_MODE"] = "mock"
        env["PYTHONUTF8"] = "1"

        # 1) Seed isolated SQLite & import 8-SKU package
        seed_proc = subprocess.run(
            [
                sys.executable,
                str(SERVER_DIR / "seed_v2_catalog.py"),
                "--db-path", str(db_path),
                "--assets-root", str(assets_root),
                "--import-package", str(args.package_dir),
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
                rec_cmd = [
                    sys.executable,
                    str(REPO_DIR / "reconstruction" / "tools" / "reconcile_v22_offline_and_api.py"),
                    "--mode", "http",
                    "--cases", args.cases,
                    "--server-url", base_url,
                    "--token", temp_token,
                    "--check-warm-cache",
                    "--strict",
                    "--output-dir", str(out_dir),
                ]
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
                meta = {
                    "server_url": base_url,
                    "cases": args.cases,
                    "package_dir": str(args.package_dir),
                    "expected_garments": args.expected_garments,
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
