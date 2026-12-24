"""Cached server-side regional garment adaptation service (P0-09 & P0-10)."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

SERVER_DIR = Path(__file__).resolve().parent
REPO_DIR = SERVER_DIR.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from reconstruction.garment_adaptation import ADAPTATION_ALGO_VERSION, adapt_garment_glb


def build_cache_key(
    *,
    body_digest: str,
    garment_digest: str,
    product_id: str,
    target_size: str,
    inner_digest: str = "",
    algo_version: str = ADAPTATION_ALGO_VERSION,
) -> str:
    h = hashlib.sha256()
    payload = "|".join(
        [
            algo_version,
            body_digest,
            garment_digest,
            product_id.strip(),
            target_size.strip().upper(),
            inner_digest,
        ]
    )
    h.update(payload.encode("utf-8"))
    return h.hexdigest()[:24]


def adapt_and_cache(
    *,
    cache_dir: Path,
    garment_glb_bytes: bytes,
    body_glb_bytes: bytes,
    product_id: str,
    slot: str,
    body_measurements: dict[str, Any],
    target_size: str,
    size_chart: dict[str, dict[str, float]],
    inner_garment_glb_bytes: bytes | None = None,
) -> dict[str, Any]:
    body_digest = hashlib.sha256(body_glb_bytes).hexdigest()
    garment_digest = hashlib.sha256(garment_glb_bytes).hexdigest()
    inner_digest = hashlib.sha256(inner_garment_glb_bytes).hexdigest() if inner_garment_glb_bytes else ""
    cache_key = build_cache_key(
        body_digest=body_digest,
        garment_digest=garment_digest,
        product_id=product_id,
        target_size=target_size,
        inner_digest=inner_digest,
    )

    cache_dir.mkdir(parents=True, exist_ok=True)
    glb_path = cache_dir / f"{cache_key}.glb"
    meta_path = cache_dir / f"{cache_key}.json"
    if glb_path.is_file() and meta_path.is_file():
        report = json.loads(meta_path.read_text(encoding="utf-8"))
        return {
            "cache_key": cache_key,
            "cached": True,
            "adapted_asset_url": f"/v1/garments/adapted/{cache_key}",
            "size_bytes": glb_path.stat().st_size,
            "report": report,
        }

    norm_size = target_size.strip().upper()
    # Case-insensitive lookup in size_chart
    chart_upper = {str(k).strip().upper(): v for k, v in (size_chart or {}).items()}
    if norm_size not in chart_upper:
        raise ValueError(f"商品 {product_id} 尺码表中不包含尺码 {target_size}")
    target_dims = chart_upper[norm_size]
    ref_dims = chart_upper.get("M") or next(iter(chart_upper.values()), None)

    adapted_bytes, report_obj = adapt_garment_glb(
        garment_glb_bytes,
        body_glb_bytes,
        slot=slot,
        body_measurements=body_measurements,
        target_size=norm_size,
        target_size_chart=target_dims,
        reference_size_chart=ref_dims,
        size_chart_all=chart_upper,
        inner_garment_glb_bytes=inner_garment_glb_bytes,
    )
    report_dict = report_obj.to_dict()
    glb_path.write_bytes(adapted_bytes)
    meta_path.write_text(json.dumps(report_dict, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "cache_key": cache_key,
        "cached": False,
        "adapted_asset_url": f"/v1/garments/adapted/{cache_key}",
        "size_bytes": len(adapted_bytes),
        "report": report_dict,
    }
