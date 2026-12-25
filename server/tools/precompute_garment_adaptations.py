"""Offline precompute tool for standard-preset single-garment adaptation caches (P1-04).

Precomputes ONLY standard body presets (preset-s/preset-m/preset-l) x single
independent garments x size chart entries into an isolated cache directory.
Never modifies original GLB packages or commits derived GLBs into Git.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import sys
import time
from pathlib import Path
from typing import Any

REPO_DIR = Path(__file__).resolve().parents[2]
SERVER_DIR = REPO_DIR / "server"
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from garment_fit_service import adapt_and_cache  # noqa: E402

DEFAULT_CATALOG = REPO_DIR / "docs" / "v2-ecommerce" / "catalog-v2-8products.json"
DEFAULT_PRESETS = REPO_DIR / "docs" / "v2-ecommerce" / "body-presets-v2.json"
DEFAULT_GARMENTS_DIR = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="预计算标准人台单件服装适配缓存（不覆盖原资产）")
    parser.add_argument("--catalog", default=str(DEFAULT_CATALOG))
    parser.add_argument("--presets", default=str(DEFAULT_PRESETS))
    parser.add_argument("--garments-dir", default=str(DEFAULT_GARMENTS_DIR))
    parser.add_argument("--sizes", default="S,M,L,XL")
    parser.add_argument("--preset-ids", default="preset-s,preset-m,preset-l")
    parser.add_argument("--output", default=str(REPO_DIR / "outputs" / "precomputed-adapt-cache"))
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--resume", action="store_true", default=True)
    parser.add_argument("--validate", action="store_true", default=True)
    parser.add_argument("--dry-run", action="store_true", default=False)
    args = parser.parse_args(argv)

    catalog_doc = json.loads(Path(args.catalog).read_text(encoding="utf-8-sig"))
    presets_doc = json.loads(Path(args.presets).read_text(encoding="utf-8-sig"))
    garments_dir = Path(args.garments_dir)
    out_dir = Path(args.output)

    target_presets = {p.strip().lower() for p in args.preset_ids.split(",") if p.strip()}
    target_sizes = [s.strip().upper() for s in args.sizes.split(",") if s.strip()]
    preset_rows = [p for p in presets_doc["presets"] if str(p["preset_id"]).lower() in target_presets]

    tasks: list[tuple[dict[str, Any], dict[str, Any], str]] = []
    for prod in catalog_doc["products"]:
        for preset in preset_rows:
            for sz in target_sizes:
                if sz in prod.get("size_chart", {}):
                    tasks.append((prod, preset, sz))

    print(json.dumps({
        "mode": "dry-run" if args.dry_run else "execute",
        "scope_note": "仅预计算标准人台独立单件；自定义人台与多层外套组合按需实时计算。",
        "total_tasks": len(tasks),
        "output_dir": str(out_dir),
    }, ensure_ascii=False))
    if args.dry_run:
        return 0

    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    hits = misses = failed = 0
    errors: list[dict[str, str]] = []

    def _run_one(item: tuple[dict[str, Any], dict[str, Any], str]) -> tuple[str, str]:
        prod, preset, sz = item
        g_path = garments_dir / f"{prod['asset_id']}.glb"
        b_path = REPO_DIR / preset["asset_file"]
        res = adapt_and_cache(
            cache_dir=out_dir,
            garment_glb_bytes=g_path.read_bytes(),
            body_glb_bytes=b_path.read_bytes(),
            product_id=prod["product_id"],
            slot=prod["slot"],
            body_measurements={
                "height_cm": float(preset["height_cm"]),
                "weight_kg": float(preset["weight_kg"]),
                "chest_cm": float(preset["chest_cm"]),
                "waist_cm": float(preset["waist_cm"]),
                "hip_cm": float(preset["hip_cm"]),
                "shoulder_cm": float(preset.get("shoulder_cm", 44.0)),
            },
            target_size=sz,
            size_chart=prod["size_chart"],
            asset_version=catalog_doc.get("catalog_target_version", ""),
            owner_scope="public",
        )
        return ("hit" if res["cached"] else "miss"), res["cache_key"]

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = {pool.submit(_run_one, t): t for t in tasks}
        for fut in concurrent.futures.as_completed(futs):
            t = futs[fut]
            try:
                status, _ = fut.result()
                if status == "hit":
                    hits += 1
                else:
                    misses += 1
            except Exception as exc:
                failed += 1
                errors.append({"product_id": t[0]["product_id"], "preset": t[1]["preset_id"], "size": t[2], "error": str(exc)})

    total_bytes = sum(f.stat().st_size for f in out_dir.glob("*.glb"))
    print(json.dumps({
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "cache_hits": hits,
        "generated": misses,
        "failed": failed,
        "total_glb_mib": round(total_bytes / (1024 * 1024), 2),
        "errors": errors,
    }, ensure_ascii=False, indent=2))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
