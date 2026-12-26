"""V2.2 server-side adaptation, warm-cache, download, and trimesh-reparse benchmark (T22).

Starts its own isolated localhost uvicorn instance (or targets ``--server-url``),
runs the 12 fixed layered test cases (cold + warm + GLB download + trimesh load),
and emits P50/P95/Max latency JSON and Markdown reports without exposing tokens.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import os
import secrets
import socket
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

SERVER_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = SERVER_DIR.parent
DEFAULT_PACKAGE = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"

CASES = [
    ("01", "preset-m", "top-002", "M", "outer-001", "M"),
    ("02", "preset-m", "top-002", "XL", "outer-001", "M"),
    ("03", "preset-l", "top-002", "L", "outer-001", "L"),
    ("04", "preset-l", "top-002", "XL", "outer-001", "L"),
    ("05", "preset-l", "top-001", "L", "outer-001", "L"),
    ("06", "preset-l", "top-001", "XL", "outer-001", "L"),
    ("07", "preset-m", "top-002", "M", "outer-002", "M"),
    ("08", "preset-m", "top-002", "XL", "outer-002", "M"),
    ("09", "preset-s", "top-002", "S", "outer-001", "L"),
    ("10", "preset-s", "top-002", "M", "outer-001", "L"),
    ("11", "preset-l", "top-003", "L", "outer-002", "L"),
    ("12", "preset-l", "top-003", "XL", "outer-002", "L"),
]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = (len(s) - 1) * (p / 100.0)
    lo = int(math.floor(idx))
    hi = int(math.ceil(idx))
    if lo == hi:
        return round(s[lo], 2)
    frac = idx - lo
    return round(s[lo] + (s[hi] - s[lo]) * frac, 2)


def _stats(values: list[float]) -> dict[str, float]:
    if not values:
        return {"count": 0, "p50_ms": 0.0, "p95_ms": 0.0, "max_ms": 0.0, "mean_ms": 0.0}
    return {
        "count": len(values),
        "p50_ms": _pct(values, 50.0),
        "p95_ms": _pct(values, 95.0),
        "max_ms": round(max(values), 2),
        "mean_ms": round(statistics.mean(values), 2),
    }


def _http_json(url: str, token: str, payload: dict[str, Any]) -> tuple[dict[str, Any], float]:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
    ms = (time.perf_counter() - t0) * 1000.0
    return json.loads(raw.decode("utf-8")), ms


def _http_bytes(url: str, token: str) -> tuple[bytes, float]:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
    ms = (time.perf_counter() - t0) * 1000.0
    return raw, ms


def _wait_health(base_url: str, timeout_s: float = 25.0) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/v1/health", timeout=2) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError("隔离服务健康检查超时")


def _run_bench(base_url: str, token: str, out_dir: Path) -> dict[str, Any]:
    import trimesh

    cold_inner_ms: list[float] = []
    cold_outer_ms: list[float] = []
    warm_inner_ms: list[float] = []
    warm_outer_ms: list[float] = []
    download_ms: list[float] = []
    reparse_ms: list[float] = []
    size_bytes_list: list[int] = []
    rows: list[dict[str, Any]] = []

    for cid, preset_id, inner_asset, inner_size, outer_asset, outer_size in CASES:
        inner_pid = f"sku-{inner_asset}"
        outer_pid = f"sku-{outer_asset}"

        # Cold pass (note: inner sku-top-002+M etc. may hit cache across cases; record actual cached flag)
        ci, ci_ms = _http_json(
            f"{base_url}/v1/garments/adapt",
            token,
            {"product_id": inner_pid, "preset_id": preset_id, "size": inner_size},
        )
        co, co_ms = _http_json(
            f"{base_url}/v1/garments/adapt",
            token,
            {
                "product_id": outer_pid,
                "preset_id": preset_id,
                "size": outer_size,
                "inner_adaptation_key": ci["cache_key"],
                "expected_inner_product_id": inner_pid,
                "expected_inner_size": inner_size,
            },
        )
        if not ci.get("cached"):
            cold_inner_ms.append(ci_ms)
        if not co.get("cached"):
            cold_outer_ms.append(co_ms)

        # Download + trimesh reparse on outer adapted GLB
        glb_url = f"{base_url}{co['adapted_asset_url']}"
        glb_bytes, dl_ms = _http_bytes(glb_url, token)
        download_ms.append(dl_ms)
        size_bytes_list.append(len(glb_bytes))

        t0 = time.perf_counter()
        _ = trimesh.load(io.BytesIO(glb_bytes), file_type="glb", force="mesh")
        rp_ms = (time.perf_counter() - t0) * 1000.0
        reparse_ms.append(rp_ms)

        # Warm pass (guaranteed cache hit)
        wi, wi_ms = _http_json(
            f"{base_url}/v1/garments/adapt",
            token,
            {"product_id": inner_pid, "preset_id": preset_id, "size": inner_size},
        )
        wo, wo_ms = _http_json(
            f"{base_url}/v1/garments/adapt",
            token,
            {
                "product_id": outer_pid,
                "preset_id": preset_id,
                "size": outer_size,
                "inner_adaptation_key": wi["cache_key"],
                "expected_inner_product_id": inner_pid,
                "expected_inner_size": inner_size,
            },
        )
        warm_inner_ms.append(wi_ms)
        warm_outer_ms.append(wo_ms)

        rows.append(
            {
                "case_id": cid,
                "preset_id": preset_id,
                "inner": f"{inner_asset} {inner_size}",
                "outer": f"{outer_asset} {outer_size}",
                "cold_inner_cached": bool(ci.get("cached")),
                "cold_inner_ms": round(ci_ms, 2),
                "cold_outer_cached": bool(co.get("cached")),
                "cold_outer_ms": round(co_ms, 2),
                "warm_inner_cached": bool(wi.get("cached")),
                "warm_inner_ms": round(wi_ms, 2),
                "warm_outer_cached": bool(wo.get("cached")),
                "warm_outer_ms": round(wo_ms, 2),
                "download_ms": round(dl_ms, 2),
                "reparse_ms": round(rp_ms, 2),
                "outer_glb_bytes": len(glb_bytes),
            }
        )

    cold_all = cold_inner_ms + cold_outer_ms
    warm_all = warm_inner_ms + warm_outer_ms
    summary = {
        "cases_total": len(CASES),
        "cold_uncached_adapt": _stats(cold_all),
        "cold_uncached_outer": _stats(cold_outer_ms),
        "warm_cache_hit": _stats(warm_all),
        "warm_cache_hit_outer": _stats(warm_outer_ms),
        "glb_download": _stats(download_ms),
        "glb_trimesh_reparse": _stats(reparse_ms),
        "outer_glb_size_bytes": {
            "min": min(size_bytes_list) if size_bytes_list else 0,
            "max": max(size_bytes_list) if size_bytes_list else 0,
            "mean": int(round(statistics.mean(size_bytes_list))) if size_bytes_list else 0,
        },
        "targets": {
            "uncached_p95_target_ms": 1500.0,
            "uncached_p95_pass": _pct(cold_all, 95.0) < 1500.0 if cold_all else None,
            "warm_p95_target_ms": 1000.0,
            "warm_p95_pass": _pct(warm_all, 95.0) < 1000.0 if warm_all else None,
        },
        "android_device_bench": "BLOCKED (no connected Android device via adb devices)",
        "rows": rows,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "perf_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    md_lines = [
        "# V2.2 服务端适配与下载性能基准（T22）",
        "",
        "| 指标项 | 样本数 | P50 (ms) | P95 (ms) | Max (ms) | 均值 (ms) | 参考目标 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
        f"| 未缓存几何适配（全部槽位） | {summary['cold_uncached_adapt']['count']} | {summary['cold_uncached_adapt']['p50_ms']} | {summary['cold_uncached_adapt']['p95_ms']} | {summary['cold_uncached_adapt']['max_ms']} | {summary['cold_uncached_adapt']['mean_ms']} | P95 < 1500 ms ({'通过' if summary['targets']['uncached_p95_pass'] else '超标'}) |",
        f"| 未缓存几何适配（仅外套叠穿） | {summary['cold_uncached_outer']['count']} | {summary['cold_uncached_outer']['p50_ms']} | {summary['cold_uncached_outer']['p95_ms']} | {summary['cold_uncached_outer']['max_ms']} | {summary['cold_uncached_outer']['mean_ms']} | 仅参考 |",
        f"| 热缓存命中（全部槽位） | {summary['warm_cache_hit']['count']} | {summary['warm_cache_hit']['p50_ms']} | {summary['warm_cache_hit']['p95_ms']} | {summary['warm_cache_hit']['max_ms']} | {summary['warm_cache_hit']['mean_ms']} | P95 < 1000 ms ({'通过' if summary['targets']['warm_p95_pass'] else '超标'}) |",
        f"| 外套 GLB 本机下载 | {summary['glb_download']['count']} | {summary['glb_download']['p50_ms']} | {summary['glb_download']['p95_ms']} | {summary['glb_download']['max_ms']} | {summary['glb_download']['mean_ms']} | 本机 loopback |",
        f"| 外套 GLB trimesh 重解析 | {summary['glb_trimesh_reparse']['count']} | {summary['glb_trimesh_reparse']['p50_ms']} | {summary['glb_trimesh_reparse']['p95_ms']} | {summary['glb_trimesh_reparse']['max_ms']} | {summary['glb_trimesh_reparse']['mean_ms']} | CPU 解析开销 |",
        "",
        f"- **Android 真机 20 次切换 / 10 分钟 FPS & PSS 压测**：`BLOCKED`（`adb devices` 为空）。",
        "",
        "## 明细",
        "",
        "| 用例 | 体型 | 内搭 | 外套 | 冷内(ms/cache) | 冷外(ms/cache) | 热内(ms) | 热外(ms) | 下载(ms) | 解析(ms) | 体积(MiB) |",
        "| :---: | :---: | --- | --- | :---: | :---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in rows:
        md_lines.append(
            f"| {r['case_id']} | {r['preset_id']} | {r['inner']} | {r['outer']} | "
            f"{r['cold_inner_ms']}/{int(r['cold_inner_cached'])} | {r['cold_outer_ms']}/{int(r['cold_outer_cached'])} | "
            f"{r['warm_inner_ms']} | {r['warm_outer_ms']} | {r['download_ms']} | {r['reparse_ms']} | {r['outer_glb_bytes']/1048576:.2f} |"
        )
    (out_dir / "perf_summary.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark V2.2 isolated adaptation & warm cache latency")
    parser.add_argument("--output-dir", default=str(REPO_DIR / "outputs" / "v22-integration" / "t22-perf"))
    parser.add_argument("--package-dir", default=str(DEFAULT_PACKAGE))
    args = parser.parse_args()

    out_dir = Path(args.output_dir).resolve()
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    token = f"v22-perf-{secrets.token_hex(8)}"

    with tempfile.TemporaryDirectory(prefix="ootd_v22_perf_") as tmp:
        tmp_path = Path(tmp)
        env = dict(os.environ)
        env["OOTD_DB_PATH"] = str(tmp_path / "perf.db")
        env["OOTD_ASSETS_ROOT"] = str(tmp_path / "assets")
        env["OOTD_JOBS_ROOT"] = str(tmp_path / "jobs")
        env["OOTD_AUTH_TOKEN"] = token
        env["OOTD_BODY_PRESETS_ROOT"] = str(REPO_DIR / "shared-models" / "body-presets")
        env["OOTD_AI_MODE"] = "mock"
        env["PYTHONUTF8"] = "1"

        subprocess.run(
            [
                sys.executable,
                str(SERVER_DIR / "seed_v2_catalog.py"),
                "--db-path", env["OOTD_DB_PATH"],
                "--assets-root", env["OOTD_ASSETS_ROOT"],
                "--import-package", str(args.package_dir),
                "--expected-garments", "8",
            ],
            cwd=str(REPO_DIR),
            env=env,
            check=True,
        )

        out_dir.mkdir(parents=True, exist_ok=True)
        with (out_dir / "server.log").open("w", encoding="utf-8") as lf:
            proc = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", str(port)],
                cwd=str(SERVER_DIR),
                env=env,
                stdout=lf,
                stderr=subprocess.STDOUT,
            )
            try:
                _wait_health(base_url, timeout_s=25.0)
                summary = _run_bench(base_url, token, out_dir)
                print(
                    f"[T22-PERF] cold_p50={summary['cold_uncached_adapt']['p50_ms']}ms "
                    f"cold_p95={summary['cold_uncached_adapt']['p95_ms']}ms "
                    f"warm_p50={summary['warm_cache_hit']['p50_ms']}ms "
                    f"warm_p95={summary['warm_cache_hit']['p95_ms']}ms "
                    f"dl_p95={summary['glb_download']['p95_ms']}ms "
                    f"reparse_p95={summary['glb_trimesh_reparse']['p95_ms']}ms"
                )
                return 0
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())
