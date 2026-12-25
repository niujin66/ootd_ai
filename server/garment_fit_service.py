"""Thread-safe, atomic, integrity-checked server-side garment adaptation cache (V2.1).

Addresses P0-07 (trusted inner-layer references) and P0-08 (complete canonical
cache key, per-key locking, atomic temp-file publish, corruption self-healing,
and access-scope enforcement).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import threading
from pathlib import Path
from typing import Any

SERVER_DIR = Path(__file__).resolve().parent
REPO_DIR = SERVER_DIR.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from reconstruction.garment_adaptation import ADAPTATION_ALGO_VERSION, adapt_garment_glb
from reconstruction.garment_adaptation.pipeline import METRIC_VERSION

CACHE_SCHEMA_VERSION = "cache-v2.3.2"
_CACHE_KEY_RE = re.compile(r"^[0-9a-f]{24,64}$")
_GLB_MAGIC = b"glTF"
UNVERIFIED_LAYER_REASON = "叠穿尚未校验：缺少服务端可信内搭尺码表"

_LOCK_GUARD = threading.Lock()
_KEY_LOCKS: dict[str, threading.Lock] = {}


def _get_key_lock(cache_key: str) -> threading.Lock:
    with _LOCK_GUARD:
        lock = _KEY_LOCKS.get(cache_key)
        if lock is None:
            lock = threading.Lock()
            _KEY_LOCKS[cache_key] = lock
        return lock


def _normalize_numeric_dict(raw: dict[str, Any] | None) -> dict[str, float]:
    out: dict[str, float] = {}
    if not isinstance(raw, dict):
        return out
    for k in sorted(raw.keys()):
        try:
            out[str(k).strip().lower()] = round(float(raw[k]), 4)
        except (TypeError, ValueError):
            continue
    return out


def _normalize_size_chart(raw: dict[str, dict[str, float]] | None) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    if not isinstance(raw, dict):
        return out
    for sz in sorted(raw.keys(), key=lambda x: str(x).strip().upper()):
        out[str(sz).strip().upper()] = _normalize_numeric_dict(raw.get(sz))
    return out


def build_cache_key(
    *,
    body_digest: str,
    garment_digest: str,
    product_id: str,
    target_size: str,
    inner_digest: str = "",
    inner_product_id: str = "",
    inner_asset_version: str = "",
    inner_size: str = "",
    inner_size_row: dict[str, Any] | None = None,
    inner_chart_verified: bool = False,
    owner_scope: str = "public",
    slot: str = "inner_top",
    asset_version: str = "",
    reference_size: str = "M",
    size_chart: dict[str, dict[str, float]] | None = None,
    body_measurements: dict[str, Any] | None = None,
    adaptation_config: dict[str, Any] | None = None,
    algo_version: str = ADAPTATION_ALGO_VERSION,
    metric_version: str = METRIC_VERSION,
    schema_version: str = CACHE_SCHEMA_VERSION,
) -> str:
    """Build a canonical 40-hex SHA-256 cache key covering every output-affecting input."""
    canonical = {
        "schema_version": schema_version,
        "algorithm_version": algo_version,
        "metric_version": metric_version,
        "owner_scope": (owner_scope or "public").strip(),
        "body_geometry_digest": body_digest.strip().lower(),
        "garment_geometry_digest": garment_digest.strip().lower(),
        "product_id": product_id.strip(),
        "asset_version": str(asset_version or "").strip(),
        "slot": (slot or "inner_top").strip().lower(),
        "size": target_size.strip().upper(),
        "reference_size": (reference_size or "M").strip().upper(),
        "size_chart": _normalize_size_chart(size_chart),
        "body_measurements": _normalize_numeric_dict(body_measurements),
        "inner_geometry_digest": inner_digest.strip().lower(),
        "inner_product_id": str(inner_product_id or "").strip(),
        "inner_asset_version": str(inner_asset_version or "").strip(),
        "inner_size": str(inner_size or "").strip().upper(),
        "inner_size_row": _normalize_numeric_dict(inner_size_row),
        "inner_chart_verified": bool(inner_chart_verified),
        "adaptation_config": adaptation_config or {},
    }
    encoded = json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:40]


def is_valid_cache_key(cache_key: str) -> bool:
    return bool(_CACHE_KEY_RE.fullmatch((cache_key or "").strip().lower()))


def _atomic_write_bytes(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.parent / f".{target.name}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        with tmp.open("wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, target)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _read_verified_cache_entry(cache_dir: Path, cache_key: str) -> tuple[bytes, dict[str, Any]] | None:
    """Verify both GLB and JSON metadata exist, parse cleanly, and match SHA-256."""
    glb_path = cache_dir / f"{cache_key}.glb"
    meta_path = cache_dir / f"{cache_key}.json"
    if not glb_path.is_file() or not meta_path.is_file():
        return None
    try:
        glb_bytes = glb_path.read_bytes()
        if len(glb_bytes) < 12 or glb_bytes[:4] != _GLB_MAGIC:
            raise ValueError("invalid glTF header")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if not isinstance(meta, dict) or "report" not in meta:
            raise ValueError("invalid cache metadata shape")
        expected_sha = str(meta.get("glb_sha256") or "").strip().lower()
        if expected_sha and hashlib.sha256(glb_bytes).hexdigest().lower() != expected_sha:
            raise ValueError("glb sha256 mismatch")
        return glb_bytes, meta
    except Exception:
        # Self-heal corrupted cache artifacts so the caller cleanly regenerates
        glb_path.unlink(missing_ok=True)
        meta_path.unlink(missing_ok=True)
        return None


def resolve_cached_adapted_glb(
    *,
    cache_dir: Path,
    cache_key: str,
    expected_body_digest: str | None = None,
    expected_owner_scope: str | None = None,
    target_slot: str | None = None,
    expected_inner_size: str | None = None,
    expected_inner_product_id: str | None = None,
) -> tuple[bytes, dict[str, Any]]:
    """Resolve and validate a trusted cached adapted GLB (e.g., for outerwear inner layering).

    A cache key is purely an identifier, NEVER an authorization token.
    Raises ``PermissionError`` for access-scope violations and ``ValueError`` for
    missing/corrupted/incompatible references.
    """
    key = (cache_key or "").strip().lower()
    if not is_valid_cache_key(key):
        raise ValueError("无效的 inner_adaptation_key 格式")
    resolved_dir = cache_dir.resolve()
    entry = _read_verified_cache_entry(resolved_dir, key)
    if entry is None:
        raise ValueError(f"引用的内层适配缓存不存在或已损坏失效：{key}")
    glb_bytes, meta = entry

    owner_scope = str(meta.get("owner_scope") or "").strip()
    if not owner_scope:
        raise PermissionError("适配缓存缺少归属元数据，已拒绝访问")
    if owner_scope != "public" and expected_owner_scope != owner_scope:
        raise PermissionError("无权引用其他用户的私有适配缓存")

    cached_schema = str(meta.get("schema_version") or "").strip()
    cached_algo = str((meta.get("report") or {}).get("algo_version") or "").strip()
    if cached_schema != CACHE_SCHEMA_VERSION or cached_algo != ADAPTATION_ALGO_VERSION:
        raise ValueError(
            f"内层适配缓存版本已过期（cached={cached_schema or 'unknown'}/{cached_algo or 'unknown'}，"
            f"current={CACHE_SCHEMA_VERSION}/{ADAPTATION_ALGO_VERSION}），请先重新适配内层衣物"
        )

    if expected_body_digest and str(meta.get("body_digest") or "").lower() != expected_body_digest.lower():
        raise ValueError("内层适配缓存与当前人体模型不一致，请先重适配内层衣物")

    cached_slot = str(meta.get("slot") or "").strip().lower()
    if target_slot == "outerwear" and cached_slot != "inner_top":
        raise ValueError(f"外套仅支持引用 inner_top 内层缓存，当前槽位为 {cached_slot or 'unknown'}")

    if expected_inner_size and str(meta.get("target_size") or "").upper() != expected_inner_size.strip().upper():
        raise ValueError("内层适配缓存尺码与当前请求不一致")

    if expected_inner_product_id and str(meta.get("product_id") or "") != expected_inner_product_id.strip():
        raise ValueError("内层适配缓存商品 ID 与当前请求不一致")

    return glb_bytes, meta


def check_cache_entry_access(cache_dir: Path, cache_key: str, caller_scope: str) -> Path:
    """Validate existence and caller access scope before serving `/v1/garments/adapted/{key}`.

    Fail-closed: missing or corrupted metadata MUST NOT default to ``public``.
    """
    key = (cache_key or "").strip().lower()
    if not is_valid_cache_key(key):
        raise ValueError("无效的适配缓存键")
    resolved_dir = cache_dir.resolve()
    glb_path = (resolved_dir / f"{key}.glb").resolve()
    meta_path = (resolved_dir / f"{key}.json").resolve()
    if not glb_path.is_relative_to(resolved_dir) or not glb_path.is_file():
        raise FileNotFoundError(f"适配模型缓存不存在：{key}")
    if not meta_path.is_file():
        raise PermissionError("适配缓存元数据缺失，已拒绝访问")
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if not isinstance(meta, dict):
            raise ValueError("invalid metadata")
        owner_scope = str(meta.get("owner_scope") or "").strip()
        if not owner_scope:
            raise PermissionError("适配缓存缺少归属元数据，已拒绝访问")
        if owner_scope != "public" and caller_scope not in (owner_scope, "admin"):
            raise PermissionError("无权访问该私有适配缓存")
    except PermissionError:
        raise
    except Exception:
        raise PermissionError("适配缓存元数据损坏，已拒绝访问")
    return glb_path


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
    inner_size_chart: dict[str, Any] | None = None,
    inner_product_id: str | None = None,
    inner_asset_version: str | None = None,
    inner_size: str | None = None,
    inner_chart_verified: bool | None = None,
    asset_version: str = "",
    reference_size: str = "M",
    adaptation_config: dict[str, Any] | None = None,
    owner_scope: str = "public",
    inner_adaptation_key_used: str | None = None,
) -> dict[str, Any]:
    norm_size = target_size.strip().upper()
    chart_upper = {str(k).strip().upper(): v for k, v in (size_chart or {}).items()}
    # Validate requested size BEFORE checking cache so deleted sizes never return stale cache
    if norm_size not in chart_upper:
        raise ValueError(f"商品 {product_id} 尺码表中不包含尺码 {target_size}")

    norm_slot = (slot or "inner_top").strip().lower()
    norm_scope = (owner_scope or "public").strip()
    norm_inner_row = _normalize_numeric_dict(inner_size_chart) if inner_size_chart else {}
    has_inner = inner_garment_glb_bytes is not None and len(inner_garment_glb_bytes) > 0
    if inner_chart_verified is None:
        resolved_inner_verified = bool(has_inner and norm_inner_row)
    else:
        resolved_inner_verified = bool(inner_chart_verified and norm_inner_row)

    body_digest = hashlib.sha256(body_glb_bytes).hexdigest()
    garment_digest = hashlib.sha256(garment_glb_bytes).hexdigest()
    inner_digest = hashlib.sha256(inner_garment_glb_bytes).hexdigest() if has_inner else ""
    ref_key = (reference_size or "M").strip().upper()
    ref_dims = chart_upper.get(ref_key) or chart_upper.get("M") or next(iter(chart_upper.values()), None)
    resolved_ref_key = ref_key if ref_key in chart_upper else ("M" if "M" in chart_upper else next(iter(chart_upper.keys()), "M"))

    cache_key = build_cache_key(
        body_digest=body_digest,
        garment_digest=garment_digest,
        product_id=product_id,
        target_size=norm_size,
        inner_digest=inner_digest,
        inner_product_id=inner_product_id or "",
        inner_asset_version=inner_asset_version or "",
        inner_size=inner_size or "",
        inner_size_row=norm_inner_row,
        inner_chart_verified=resolved_inner_verified,
        owner_scope=norm_scope,
        slot=norm_slot,
        asset_version=asset_version,
        reference_size=resolved_ref_key,
        size_chart=chart_upper,
        body_measurements=body_measurements,
        adaptation_config=adaptation_config,
    )

    resolved_dir = cache_dir.resolve()
    resolved_dir.mkdir(parents=True, exist_ok=True)
    glb_path = resolved_dir / f"{cache_key}.glb"
    meta_path = resolved_dir / f"{cache_key}.json"

    lock = _get_key_lock(cache_key)
    with lock:
        hit = _read_verified_cache_entry(resolved_dir, cache_key)
        if hit is not None:
            glb_bytes, meta = hit
            return {
                "cache_key": cache_key,
                "cached": True,
                "adapted_asset_url": f"/v1/garments/adapted/{cache_key}",
                "size_bytes": len(glb_bytes),
                "glb_sha256": meta.get("glb_sha256"),
                "body_digest": meta.get("body_digest", body_digest),
                "geometry_digest": (meta.get("report") or {}).get("geometry_digest", ""),
                "inner_adaptation_key_used": meta.get("inner_adaptation_key_used"),
                "report": meta["report"],
            }

        target_dims = chart_upper[norm_size]
        cfg = adaptation_config or {}
        adapted_bytes, report_obj = adapt_garment_glb(
            garment_glb_bytes,
            body_glb_bytes,
            slot=norm_slot,
            body_measurements=body_measurements,
            target_size=norm_size,
            target_size_chart=target_dims,
            reference_size_chart=ref_dims,
            size_chart_all=chart_upper,
            inner_garment_glb_bytes=inner_garment_glb_bytes,
            inner_size_chart=(norm_inner_row if (norm_slot == "outerwear" and norm_inner_row) else None),
            clearance_m=float(cfg.get("clearance_m", 0.0045)),
            ablation_mode=str(cfg.get("ablation_mode", "E")),
            reparse_final=True,
        )
        if len(adapted_bytes) < 12 or adapted_bytes[:4] != _GLB_MAGIC:
            raise RuntimeError("生成的适配 GLB 未通过文件头校验")

        glb_sha = hashlib.sha256(adapted_bytes).hexdigest()
        report_dict = report_obj.to_dict()
        # Honest validation status for outerwear layering: never claim verified without trusted inner size row
        if norm_slot == "outerwear" and has_inner:
            if resolved_inner_verified:
                report_dict["layer_validation_status"] = "verified"
            else:
                report_dict["layer_validation_status"] = "unverified"
                reasons = list(report_dict.get("layer_conflict_reasons") or [])
                if UNVERIFIED_LAYER_REASON not in reasons:
                    reasons.insert(0, UNVERIFIED_LAYER_REASON)
                report_dict["layer_conflict_reasons"] = reasons
                if report_dict.get("layer_conflict_level") == "none":
                    report_dict["layer_conflict_level"] = "unverified"
                    report_dict["recommended_client_action"] = "render_with_warning"
                    if report_dict.get("confidence_level") == "high":
                        report_dict["confidence_level"] = "medium"
        else:
            report_dict["layer_validation_status"] = "not_applicable"

        meta_envelope = {
            "schema_version": CACHE_SCHEMA_VERSION,
            "product_id": product_id.strip(),
            "asset_version": str(asset_version or "").strip(),
            "slot": norm_slot,
            "target_size": norm_size,
            "reference_size": resolved_ref_key,
            "size_row_snapshot": _normalize_numeric_dict(target_dims),
            "body_digest": body_digest,
            "garment_digest": garment_digest,
            "inner_digest": inner_digest,
            "inner_product_id": (inner_product_id or "").strip() or None,
            "inner_asset_version": (inner_asset_version or "").strip() or None,
            "inner_size": (inner_size or "").strip().upper() or None,
            "inner_size_row": norm_inner_row or None,
            "inner_chart_verified": resolved_inner_verified,
            "inner_adaptation_key_used": inner_adaptation_key_used,
            "owner_scope": norm_scope,
            "glb_sha256": glb_sha,
            "size_bytes": len(adapted_bytes),
            "report": report_dict,
        }
        # Publish GLB first, then metadata JSON atomically so readers never see orphan metadata
        _atomic_write_bytes(glb_path, adapted_bytes)
        _atomic_write_bytes(meta_path, json.dumps(meta_envelope, ensure_ascii=False, indent=2).encode("utf-8"))

        return {
            "cache_key": cache_key,
            "cached": False,
            "adapted_asset_url": f"/v1/garments/adapted/{cache_key}",
            "size_bytes": len(adapted_bytes),
            "glb_sha256": glb_sha,
            "body_digest": body_digest,
            "geometry_digest": report_dict.get("geometry_digest", ""),
            "inner_adaptation_key_used": inner_adaptation_key_used,
            "report": report_dict,
        }
