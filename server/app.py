"""Minimal FastAPI + SQLite backend for the OOTD AI LAN demo (task 4).

Four agreed endpoints (docs/architecture.md §6), a unified error body, an
optional bearer-token gate (token configured locally, never logged), and an
explicitly mocked recommender (mode=mock — no AI claims here).
"""

from __future__ import annotations

import hashlib
import inspect
import json
import os
import re
import secrets
import tempfile
import time
from pathlib import Path
from typing import Any, Literal

import auth_service
import db
from body_generator import BodySpec, generate_person_body
from capture_guide import (
    analyze_capture_metrics,
    create_capture_guide_from_env,
    mock_capture_guide,
)
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from dataclasses import dataclass
from fit_evaluator import evaluate_fit
from garment_fit_service import (
    _normalize_numeric_dict,
    adapt_and_cache,
    check_cache_entry_access,
    resolve_cached_adapted_glb,
)
from layered_decision import (
    INCOMPATIBLE_OUTER_MESSAGE,
    INNER_UNAVAILABLE_OUTER_MESSAGE,
    evaluate_layered_decision,
)


@dataclass(frozen=True)
class PrincipalContext:
    """Trusted server-side identity context resolved via user session, token map, or dev mode."""

    role: str  # "admin" | "merchant" | "consumer" | "dev"
    principal_id: str
    merchant_id: str | None = None
    auth_mode: str = "dev_open"  # "user_session" | "principal_token_map" | "dev_shared_token" | "dev_open"
    session_id: str | None = None
    account_masked: str | None = None
    device_label: str = ""
    privacy: dict[str, Any] | None = None

    @property
    def is_strict_principal(self) -> bool:
        return self.auth_mode in ("principal_token_map", "user_session")

    @property
    def cache_scope(self) -> str:
        if not self.is_strict_principal or self.role == "admin":
            return "public"
        if self.role == "merchant" and self.merchant_id:
            return f"merchant:{self.merchant_id}"
        return f"user:{self.principal_id}"
from importer import (
    MAX_UPLOAD_GLB_BYTES,
    PackageInvalidError,
    delete_published_garment,
    publish_generated_person_body,
    publish_uploaded_asset,
)
from pydantic import BaseModel, Field
from reconstruct_jobs import (
    MAX_VIDEO_UPLOAD_BYTES,
    CancelConflictError,
    GpuUnavailableError,
    ReconstructJobManager,
)
from recommender import (
    InvalidModelOutputError,
    RateLimitError,
    RecommenderError,
    RecommenderTimeoutError,
    RecommenderUpstreamError,
    append_call_log,
    check_daily_cap,
    check_minute_cap,
    create_recommender_from_env,
    enforce_deterministic_constraints,
)
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.status import HTTP_307_TEMPORARY_REDIRECT
from weather import resolve_weather_context

SERVER_DIR = Path(__file__).resolve().parent
REPO_DIR = SERVER_DIR.parent


def _default_db_path() -> Path:
    return Path(os.environ.get("OOTD_DB_PATH") or str(REPO_DIR / "outputs" / "ootd.db"))


def _default_assets_root() -> Path:
    return Path(os.environ.get("OOTD_ASSETS_ROOT") or str(REPO_DIR / "outputs" / "server-assets"))


def _default_jobs_root() -> Path:
    return Path(os.environ.get("OOTD_JOBS_ROOT") or str(REPO_DIR / "outputs" / "reconstruct-jobs"))


def _default_presets_root() -> Path:
    return Path(
        os.environ.get("OOTD_BODY_PRESETS_ROOT") or str(REPO_DIR / "shared-models" / "body-presets")
    )


_SAFE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def _check_safe_id(value: str, field_name: str) -> str:
    cleaned = (value or "").strip()
    if not _SAFE_ID_PATTERN.fullmatch(cleaned):
        raise HTTPException(
            422, f"{field_name} 须为 1–64 位字母、数字、下划线或短横线，且以字母或数字开头"
        )
    return cleaned


class MerchantUpsertRequest(BaseModel):
    merchant_id: str = Field(min_length=1, max_length=64)
    shop_name: str = Field(min_length=1, max_length=120)
    contact_hint: str = Field(default="", max_length=120)
    status: Literal["active", "suspended"] = "active"


class MerchantProductCreateRequest(BaseModel):
    product_id: str = Field(min_length=1, max_length=64)
    merchant_id: str = Field(min_length=1, max_length=64)
    person_id: str = Field(default="person-001", min_length=1, max_length=64)
    catalog_version: str | None = Field(default=None, min_length=1, max_length=64)
    asset_id: str = Field(min_length=1, max_length=64)
    brand: str = Field(default="", max_length=80)
    price_cents: int = Field(default=0, ge=0)
    currency: str = Field(default="CNY", min_length=1, max_length=10)
    fabric: str = Field(default="", max_length=200)
    care_tip: str = Field(default="", max_length=300)
    style_tip: str = Field(default="", max_length=300)
    size_chart: dict[str, dict[str, float]] = Field(default_factory=dict)
    listing_status: Literal["draft", "published", "offline"] = "draft"


class MerchantProductPatchRequest(BaseModel):
    brand: str | None = Field(default=None, max_length=80)
    price_cents: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=1, max_length=10)
    fabric: str | None = Field(default=None, max_length=200)
    care_tip: str | None = Field(default=None, max_length=300)
    style_tip: str | None = Field(default=None, max_length=300)
    size_chart: dict[str, dict[str, float]] | None = None
    listing_status: Literal["draft", "published", "offline"] | None = None


class FitEvaluateRequest(BaseModel):
    product_id: str = Field(min_length=1, max_length=64)
    body_measurements: dict[str, Any] | None = None
    preset_id: str | None = Field(default=None, min_length=1, max_length=64)
    fit_type: Literal["slim", "regular", "relaxed", "oversized"] | None = None
    stretch: Literal["none", "low", "medium", "high"] = "none"
    fit_preference: Literal["修身", "合身", "微宽松", "宽松", "slim", "regular", "relaxed", "loose"] | None = None


class GarmentAdaptRequest(BaseModel):
    product_id: str = Field(min_length=1, max_length=64)
    size: str = Field(min_length=1, max_length=12)
    preset_id: str | None = Field(default=None, min_length=1, max_length=64)
    person_id: str | None = Field(default=None, min_length=1, max_length=64)
    body_measurements: dict[str, Any] | None = None
    inner_asset_id: str | None = Field(default=None, min_length=1, max_length=64)
    inner_adaptation_key: str | None = Field(default=None, min_length=24, max_length=64)
    expected_inner_size: str | None = Field(default=None, min_length=1, max_length=12)
    expected_inner_product_id: str | None = Field(default=None, min_length=1, max_length=64)
    reference_size: str | None = Field(default=None, min_length=1, max_length=12)
    adaptation_config: dict[str, Any] | None = None


class TryOnEventRequest(BaseModel):
    event_id: str | None = Field(default=None, min_length=1, max_length=128)


class RecommendationRequest(BaseModel):
    request_id: str = Field(min_length=1)
    person_id: str = Field(min_length=1)
    catalog_version: str = Field(min_length=1)
    scene: str = Field(min_length=1)
    preference: str = Field(min_length=1)
    weather: dict[str, Any] | None = None
    weather_city: str | None = Field(default=None, max_length=64)
    user_key: str | None = Field(default=None, max_length=64)


class UserPreferencesPutRequest(BaseModel):
    preferred_colors: list[str] = Field(default_factory=list)
    avoid_colors: list[str] = Field(default_factory=list)
    preferred_styles: list[str] = Field(default_factory=list)
    warm_sensitivity: Literal["cold", "normal", "hot"] = "normal"
    liked_outfits: list[Any] = Field(default_factory=list)


class OutfitShareCreateRequest(BaseModel):
    person_id: str = Field(min_length=1, max_length=64)
    catalog_version: str = Field(min_length=1, max_length=64)
    garment_ids: list[str] = Field(min_length=1, max_length=12)
    garment_sizes: dict[str, str] | None = None
    title: str = Field(default="", max_length=120)
    reason: str = Field(default="", max_length=300)
    weather_context: dict[str, Any] | None = None
    ttl_hours: int = Field(default=168, ge=1, le=720)
    allow_personal_body: bool = False


class CaptureGuideRequest(BaseModel):
    request_id: str = Field(min_length=1)
    target_type: Literal["head", "garment"]
    subject_label: str = ""
    covered_azimuth_deg: list[float] | None = None
    azimuth_span_deg: float | None = Field(default=None, ge=0.0, le=360.0)
    up_roll_median_deg: float | None = Field(default=None, ge=0.0, le=180.0)
    min_margin_px: dict[str, int] | None = None
    sharpness_p50: float | None = Field(default=None, ge=0.0)
    orbit_continuity_min: float | None = Field(default=None, ge=-1.0, le=1.0)
    roi_detail_px: float | None = Field(default=None, ge=0.0)
    subject_occupancy_max: float | None = Field(default=None, ge=0.0, le=1.0)
    lost_subject_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    has_scale_reference: bool | None = None
    frame_count: int | None = Field(default=None, ge=1)
    registered_frames: int | None = Field(default=None, ge=0)
    missing_closeups: list[str] = Field(default_factory=list)


class AuthPasswordStrengthRequest(BaseModel):
    password: str = Field(min_length=0, max_length=128)
    account: str = Field(default="", max_length=120)


class AuthRegisterRequest(BaseModel):
    account: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=1, max_length=128)
    display_name: str = Field(default="", max_length=48)
    role: Literal["consumer", "merchant"] = "consumer"
    merchant_id: str | None = Field(default=None, min_length=1, max_length=64)
    merchant_invite_code: str | None = Field(default=None, max_length=128)
    device_label: str = Field(default="", max_length=64)
    client_type: Literal["web", "android", "api"] = "web"
    accept_privacy: bool = True
    use_cookie: bool = False


class AuthLoginRequest(BaseModel):
    account: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=128)
    device_label: str = Field(default="", max_length=64)
    client_type: Literal["web", "android", "api"] = "web"
    use_cookie: bool = False


class AuthMfaVerifyRequest(BaseModel):
    mfa_challenge_token: str = Field(min_length=8, max_length=256)
    code: str = Field(min_length=4, max_length=32)


class AuthRefreshRequest(BaseModel):
    refresh_token: str | None = Field(default=None, max_length=256)
    use_cookie: bool = False


class AuthProfilePatchRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=48)


class AuthPasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class AuthStepUpPasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)


class AuthTotpEnableRequest(BaseModel):
    code: str = Field(min_length=6, max_length=16)


class AuthTotpDisableRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=4, max_length=32)


class AuthPrivacyUpdateRequest(BaseModel):
    allow_ai_preference_memory: bool | None = None
    allow_weather_location: bool | None = None
    allow_tryon_analytics: bool | None = None
    allow_public_share: bool | None = None
    allow_personal_body_in_share: bool | None = None


class AuthAccountDeleteRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    confirm_phrase: str = Field(min_length=1, max_length=32)
    mfa_code: str = Field(default="", max_length=32)


ERROR_CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    409: "version_conflict",
    413: "payload_too_large",
    422: "validation_error",
    429: "rate_limited",
    500: "internal",
    502: "bad_gateway",
    503: "service_unavailable",
}


async def _read_bounded_body(request: Request, max_bytes: int, label: str) -> bytes:
    """Preflight Content-Length and stream body in bounded chunks to avoid OOM DoS."""
    cl_raw = request.headers.get("content-length")
    if cl_raw is not None:
        try:
            cl_val = int(cl_raw)
        except ValueError:
            raise HTTPException(400, f"无效的 Content-Length 请求头：{cl_raw!r}")
        if cl_val > max_bytes:
            limit_mb = max(1, max_bytes // (1024 * 1024))
            raise HTTPException(413, f"{label}体积超过上限（最大 {limit_mb} MiB）")

    buf = bytearray()
    async for chunk in request.stream():
        if not chunk:
            continue
        if len(buf) + len(chunk) > max_bytes:
            limit_mb = max(1, max_bytes // (1024 * 1024))
            raise HTTPException(413, f"{label}体积超过上限（最大 {limit_mb} MiB）")
        buf.extend(chunk)
    return bytes(buf)


async def _stream_bounded_to_tempfile(request: Request, max_bytes: int, label: str, target_dir: Path) -> Path:
    """Stream upload body directly to disk with Content-Length preflight to avoid RAM spikes."""
    cl_raw = request.headers.get("content-length")
    if cl_raw is not None:
        try:
            cl_val = int(cl_raw)
        except ValueError:
            raise HTTPException(400, f"无效的 Content-Length 请求头：{cl_raw!r}")
        if cl_val > max_bytes:
            limit_mb = max(1, max_bytes // (1024 * 1024))
            raise HTTPException(413, f"{label}体积超过上限（最大 {limit_mb} MiB）")

    target_dir.mkdir(parents=True, exist_ok=True)
    total = 0
    fd, tmp_name = tempfile.mkstemp(prefix="upload-", suffix=".tmp", dir=str(target_dir))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            async for chunk in request.stream():
                if not chunk:
                    continue
                total += len(chunk)
                if total > max_bytes:
                    limit_mb = max(1, max_bytes // (1024 * 1024))
                    raise HTTPException(413, f"{label}体积超过上限（最大 {limit_mb} MiB）")
                f.write(chunk)
        return tmp_path
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def _error_response(status: int, message: str, request_id: str | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={
            "error": {
                "code": ERROR_CODES.get(status, "error"),
                "message": message,
                "request_id": request_id,
            }
        },
    )


def _request_id(request: Request) -> str | None:
    return request.headers.get("x-request-id")


def _log_entry(request_id: str, status: str, garment_id, reason, latency_seconds, usage=None) -> dict:
    """R10：成功和失败都记一条调用日志，统一字段，含耗时。"""
    return {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "mode": "ai",
        "status": status,
        "garment_id": garment_id,
        "reason": reason,
        "request_id": request_id,
        "latency_seconds": latency_seconds,
        "usage": usage,
    }


# ---------------- explicit mock recommender (mode=mock) ----------------

def _row_field(row, key: str, default):
    try:
        val = row[key]
        return val if val is not None else default
    except (KeyError, IndexError):
        return default


def mock_recommend(
    scene: str,
    preference: str,
    garments,
    *,
    weather_context: dict[str, Any] | None = None,
    user_preferences: dict[str, Any] | None = None,
) -> tuple[str, str | None, str, list[str], bool]:
    """Deterministic demo behaviour reusing recommender slot/layer/tag/weather rules."""
    candidates = [
        {
            "asset_id": row["asset_id"],
            "display_name": _row_field(row, "display_name", row["asset_id"]),
            "tags": json.loads(row["tags"] or "[]"),
            "slot": _row_field(row, "slot", "inner_top") or "inner_top",
            "layer": int(_row_field(row, "layer", 1) or 1),
            "covers_slots": json.loads(_row_field(row, "covers_slots", "[]") or "[]"),
            "source": _row_field(row, "source", None),
            "catalog_source": _row_field(row, "catalog_source", "personal"),
        }
        for row in garments
        if row["available"]
    ]
    if not candidates:
        return "no_match", None, "当前版本没有可用衣物", [], False

    resolved = enforce_deterministic_constraints(
        {"status": "no_match", "garment_id": None, "outfit_garment_ids": [], "reason": ""},
        scene=scene,
        preference=preference,
        candidates=candidates,
        weather_context=weather_context,
        user_preferences=user_preferences,
    )
    reason = resolved["reason"]
    if resolved["status"] == "ok" and "demo" not in reason:
        reason = f"{reason}（demo 模拟）"
    return (
        resolved["status"],
        resolved["garment_id"],
        reason,
        resolved.get("outfit_garment_ids") or [],
        bool(resolved.get("reason_adjusted", False)),
    )


class GenerateBodyRequest(BaseModel):
    person_id: str | None = Field(default=None, min_length=1, max_length=64)
    display_name: str | None = Field(default=None, max_length=80)
    height_cm: float = Field(..., ge=140.0, le=210.0)
    weight_kg: float = Field(..., ge=35.0, le=150.0)
    chest_cm: float = Field(..., ge=65.0, le=140.0)
    waist_cm: float = Field(..., ge=50.0, le=135.0)
    hip_cm: float = Field(..., ge=70.0, le=145.0)
    shoulder_cm: float | None = Field(default=None, ge=34.0, le=60.0)
    engine: Literal["auto", "parametric", "smplx"] = "auto"
    register_preset: bool = True


_RESERVED_PRESET_IDS = frozenset({"preset-s", "preset-m", "preset-l"})


# ---------------- app factory ----------------

def create_app(
    db_path=None,
    assets_root=None,
    token: str | None = None,
    recommender=None,
    capture_guide=None,
    jobs_root=None,
    reconstruct_runner=None,
    presets_root=None,
    base_body_glb=None,
    principal_tokens: dict[str, dict[str, Any]] | None = None,
    auth_config: auth_service.AuthConfig | None = None,
) -> FastAPI:
    """Create the FastAPI app.

    ``recommender``: optional pre-built AIModelRecommender used when
    OOTD_AI_MODE=ai (tests inject a fake server here; production builds it
    from environment variables instead).
    ``principal_tokens``: optional static token map
    ``{bearer_token: {"role": "merchant|consumer|admin", "principal_id": "...", "merchant_id": "..."}}``.
    """
    db_location = Path(db_path or _default_db_path())
    storage_root = Path(assets_root or _default_assets_root())
    jobs_location = Path(jobs_root or _default_jobs_root())
    presets_location = Path(presets_root or _default_presets_root()).resolve()
    auth_token = token if token is not None else os.environ.get("OOTD_AUTH_TOKEN", "")
    token_map: dict[str, dict[str, Any]] = {}
    if principal_tokens is not None:
        token_map = dict(principal_tokens)
    else:
        raw_map = (os.environ.get("OOTD_PRINCIPAL_TOKENS_JSON") or "").strip()
        if raw_map:
            parsed_map = json.loads(raw_map)
            if isinstance(parsed_map, dict):
                token_map = {str(k): dict(v) for k, v in parsed_map.items() if isinstance(v, dict)}
    auth_cfg = auth_config or auth_service.AuthConfig.from_env()
    auth_mode = (
        "principal_token_map"
        if token_map
        else ("dev_shared_token" if auth_token else "dev_open")
    )
    minute_window: list[float] = []

    # make sure the schema exists before serving
    conn = db.connect(db_location)
    db.init_db(conn)
    conn.close()

    recon_manager = ReconstructJobManager(
        db_path=db_location,
        assets_root=storage_root,
        jobs_root=jobs_location,
        runner=reconstruct_runner,
    )

    app = FastAPI(title="OOTD AI 服务端", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-Id", "ngrok-skip-browser-warning"],
    )

    @app.exception_handler(auth_service.AuthError)
    async def handle_auth_error(request: Request, exc: auth_service.AuthError):
        headers = {
            "Cache-Control": "no-store",
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
        }
        if exc.retry_after is not None:
            headers["Retry-After"] = str(exc.retry_after)
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.error_code,
                    "message": exc.message,
                    "request_id": _request_id(request),
                }
            },
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError):
        return _error_response(422, "请求字段错误", _request_id(request))

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(request: Request, exc: StarletteHTTPException):
        if exc.status_code == HTTP_307_TEMPORARY_REDIRECT:
            return exc  # keep redirects (e.g. docs) intact
        code = ERROR_CODES.get(exc.status_code, "error")
        return _error_response(exc.status_code, str(exc.detail) or code, _request_id(request))

    _TRUSTED_PROXY_HOSTS = frozenset({"127.0.0.1", "::1", "localhost", "testclient"})

    def _is_trusted_proxy_request(request: Request | None) -> bool:
        if request is None or not auth_cfg.trust_proxy_headers:
            return False
        peer = (request.client.host if request.client else "").strip().lower()
        return peer in _TRUSTED_PROXY_HOSTS

    def _is_https_request(request: Request | None) -> bool:
        if request is None:
            return False
        if request.url.scheme == "https":
            return True
        if _is_trusted_proxy_request(request):
            xfp = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
            return xfp == "https"
        return False

    def _client_ip(request: Request) -> str:
        if _is_trusted_proxy_request(request):
            xff = (request.headers.get("x-forwarded-for") or "").strip()
            if xff:
                return xff.split(",")[0].strip()
        return request.client.host if request.client else ""

    def _enforce_cookie_csrf(request: Request) -> None:
        """Guard state-changing HttpOnly-cookie requests against cross-site/cross-origin CSRF."""
        if request.method.upper() in ("GET", "HEAD", "OPTIONS"):
            return
        sec_fetch_site = (request.headers.get("sec-fetch-site") or "").strip().lower()
        if sec_fetch_site == "cross-site":
            raise HTTPException(403, "跨站 Cookie 请求已被 CSRF 防护拦截")
        origin = (request.headers.get("origin") or "").strip()
        if origin:
            if origin.lower() == "null":
                raise HTTPException(403, "匿名来源 Cookie 请求已被 CSRF 防护拦截")
            from urllib.parse import urlparse
            parsed_origin = urlparse(origin)
            origin_scheme = (parsed_origin.scheme or "").lower()
            origin_netloc = (parsed_origin.netloc or "").lower()
            expected_scheme = "https" if _is_https_request(request) else (request.url.scheme or "http").lower()
            expected_host = (request.headers.get("host") or request.url.netloc or "").strip().lower()
            if not origin_scheme or not origin_netloc or origin_scheme != expected_scheme or origin_netloc != expected_host:
                raise HTTPException(403, "跨源 Cookie 请求已被 CSRF 防护拦截")

    def _auth_json_response(
        content: dict[str, Any],
        *,
        status_code: int = 200,
        request: Request | None = None,
        set_session_cookies: dict[str, Any] | None = None,
        clear_cookies: bool = False,
    ) -> JSONResponse:
        resp = JSONResponse(
            status_code=status_code,
            content=content,
            headers={
                "Cache-Control": "no-store",
                "Pragma": "no-cache",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
            },
        )
        is_https = _is_https_request(request)
        if clear_cookies:
            resp.delete_cookie("ootd_access_token", path="/")
            resp.delete_cookie("ootd_refresh_token", path="/v1/auth")
        elif set_session_cookies:
            resp.set_cookie(
                key="ootd_access_token",
                value=str(set_session_cookies["access_token"]),
                max_age=int(set_session_cookies["expires_in"]),
                httponly=True,
                secure=is_https,
                samesite="lax",
                path="/",
            )
            resp.set_cookie(
                key="ootd_refresh_token",
                value=str(set_session_cookies["refresh_token"]),
                max_age=int(set_session_cookies["refresh_expires_in"]),
                httponly=True,
                secure=is_https,
                samesite="lax",
                path="/v1/auth",
            )
        return resp

    def require_auth(request: Request) -> PrincipalContext:
        auth_header = request.headers.get("authorization") or ""
        presented = auth_header[7:].strip() if auth_header.startswith("Bearer ") else ""
        cookie_token = (request.cookies.get("ootd_access_token") or "").strip()
        using_cookie_auth = bool(not presented and cookie_token.startswith(auth_service.ACCESS_TOKEN_PREFIX))
        candidate_user_token = presented if presented.startswith(auth_service.ACCESS_TOKEN_PREFIX) else (
            cookie_token if using_cookie_auth else ""
        )
        if candidate_user_token:
            if using_cookie_auth:
                _enforce_cookie_csrf(request)
            conn = db.connect(db_location)
            try:
                resolved = auth_service.verify_access_token(conn, candidate_user_token)
            finally:
                conn.close()
            if resolved is None:
                raise HTTPException(401, "登录凭证无效或已过期，请刷新会话或重新登录")
            return PrincipalContext(
                role=resolved["role"],
                principal_id=resolved["user_id"],
                merchant_id=resolved["merchant_id"],
                auth_mode="user_session",
                session_id=resolved["session_id"],
                account_masked=resolved["account_masked"],
                device_label=resolved["device_label"],
                privacy=resolved["privacy"],
            )

        if token_map:
            if not auth_header.startswith("Bearer "):
                raise HTTPException(401, "未授权：缺少 Bearer 访问令牌")
            entry = None
            for known_tok, info in token_map.items():
                if secrets.compare_digest(presented, known_tok):
                    entry = info
                    break
            if entry is None:
                raise HTTPException(401, "未授权：访问令牌无效")
            return PrincipalContext(
                role=str(entry.get("role") or "consumer").strip().lower(),
                principal_id=str(entry.get("principal_id") or "unknown").strip(),
                merchant_id=(str(entry["merchant_id"]).strip() if entry.get("merchant_id") else None),
                auth_mode="principal_token_map",
            )
        # dev shared-token / open mode (non-production)
        if not auth_token:
            return PrincipalContext(role="dev", principal_id="dev-local", merchant_id=None, auth_mode="dev_open")
        if not secrets.compare_digest(auth_header, f"Bearer {auth_token}"):
            raise HTTPException(401, "未授权：缺少或错误的访问令牌")
        return PrincipalContext(role="dev", principal_id="dev-shared", merchant_id=None, auth_mode="dev_shared_token")

    def require_user_session(principal: PrincipalContext = Depends(require_auth)) -> PrincipalContext:
        if principal.auth_mode != "user_session" or not principal.session_id:
            raise HTTPException(401, "该操作需要使用已登录的衣序账号会话")
        return principal

    def open_db():
        conn = db.connect(db_location)
        try:
            yield conn
        finally:
            conn.close()

    @app.get("/v1/health")
    def health():
        from reconstruction.garment_adaptation import ADAPTATION_ALGO_VERSION
        return {
            "status": "ok",
            "auth_mode": auth_mode,
            "account_auth_enabled": True,
            "algo_version": ADAPTATION_ALGO_VERSION,
            "asset_overlay": os.environ.get("OOTD_ASSET_OVERLAY_LABEL", "original-8sku"),
        }

    # ---------------- Apple / Google-grade Account & Privacy Center (/v1/auth/*) ----------------

    @app.get("/v1/auth/policy")
    def auth_policy():
        return _auth_json_response(
            {
                "account_auth_enabled": True,
                "password_policy": {
                    "min_length": auth_service.MIN_PASSWORD_LEN,
                    "max_length": auth_service.MAX_PASSWORD_LEN,
                    "summary": "10 位以上密码（含大小写/数字/符号至少 3 类）或 14 位以上混合短语，自动拦截常见弱口令",
                },
                "session_policy": {
                    "access_ttl_seconds": auth_cfg.access_ttl_seconds,
                    "refresh_ttl_seconds": auth_cfg.refresh_ttl_seconds,
                    "refresh_token_rotation": True,
                    "reuse_detection": True,
                    "mfa_methods": ["totp", "recovery_code"],
                    "mfa_configured": len(auth_cfg.pepper) >= auth_service.MIN_MFA_PEPPER_LEN,
                    "merchant_invite_required": True,
                },
                "privacy_policy": {
                    "consent_version": auth_service.PRIVACY_CONSENT_VERSION,
                    "guarantees": [
                        "密码采用抗 GPU 暴力破解的 scrypt 独立加盐哈希存储，永不留存明文",
                        "会话令牌仅存单向哈希，支持多设备管理、一键下线与刷新令牌重放熔断",
                        "账号与身材/穿搭偏好通过匿名编号隔离，公开分享绝不泄露账号、身材围度或个人人台",
                        "支持细粒度隐私开关、随时一键导出个人数据副本及一键永久注销擦除",
                    ],
                },
            }
        )

    @app.post("/v1/auth/password-strength")
    def auth_password_strength(body: AuthPasswordStrengthRequest):
        return _auth_json_response(
            auth_service.evaluate_password_strength(body.password, body.account)
        )

    @app.post("/v1/auth/register")
    def auth_register(request: Request, body: AuthRegisterRequest):
        conn = db.connect(db_location)
        try:
            result = auth_service.register_user(
                conn,
                account=body.account,
                password=body.password,
                display_name=body.display_name,
                role=body.role,
                merchant_id=body.merchant_id,
                merchant_invite_code=body.merchant_invite_code,
                device_label=body.device_label,
                client_type=body.client_type,
                raw_ip=_client_ip(request),
                user_agent=request.headers.get("user-agent"),
                accept_privacy=body.accept_privacy,
                config=auth_cfg,
            )
            return _auth_json_response(
                result,
                status_code=201,
                request=request,
                set_session_cookies=result["session"] if body.use_cookie else None,
            )
        finally:
            conn.close()

    @app.post("/v1/auth/login")
    def auth_login(request: Request, body: AuthLoginRequest):
        conn = db.connect(db_location)
        try:
            result = auth_service.login_with_password(
                conn,
                account=body.account,
                password=body.password,
                device_label=body.device_label,
                client_type=body.client_type,
                raw_ip=_client_ip(request),
                user_agent=request.headers.get("user-agent"),
                use_cookie=body.use_cookie,
                config=auth_cfg,
            )
            set_cookies = result["session"] if (body.use_cookie and result.get("status") == "authenticated") else None
            return _auth_json_response(result, request=request, set_session_cookies=set_cookies)
        finally:
            conn.close()

    @app.post("/v1/auth/login/mfa")
    def auth_login_mfa(request: Request, body: AuthMfaVerifyRequest):
        conn = db.connect(db_location)
        try:
            result = auth_service.complete_mfa_login(
                conn,
                challenge_token=body.mfa_challenge_token,
                code=body.code,
                raw_ip=_client_ip(request),
                config=auth_cfg,
            )
            use_cookie = bool(result.pop("use_cookie", False))
            return _auth_json_response(
                result,
                request=request,
                set_session_cookies=result["session"] if use_cookie else None,
            )
        finally:
            conn.close()

    @app.post("/v1/auth/refresh")
    def auth_refresh(request: Request, body: AuthRefreshRequest | None = None):
        cookie_rt = (request.cookies.get("ootd_refresh_token") or "").strip()
        body_rt = ((body.refresh_token if body else None) or "").strip()
        using_cookie_rt = bool(cookie_rt and not body_rt)
        if using_cookie_rt:
            _enforce_cookie_csrf(request)
        raw_rt = body_rt or cookie_rt
        use_cookie = bool((body and body.use_cookie) or using_cookie_rt)
        conn = db.connect(db_location)
        try:
            result = auth_service.refresh_session(
                conn,
                refresh_token=raw_rt,
                raw_ip=_client_ip(request),
                config=auth_cfg,
            )
            return _auth_json_response(
                result,
                request=request,
                set_session_cookies=result["session"] if use_cookie else None,
            )
        finally:
            conn.close()

    @app.post("/v1/auth/logout")
    def auth_logout(
        request: Request,
        principal: PrincipalContext = Depends(require_user_session),
    ):
        conn = db.connect(db_location)
        try:
            revoked = auth_service.logout_session(
                conn,
                user_id=principal.principal_id,
                session_id=principal.session_id or "",
                device_label=principal.device_label,
                raw_ip=_client_ip(request),
            )
            return _auth_json_response(
                {"logged_out": True, "revoked": revoked},
                request=request,
                clear_cookies=True,
            )
        finally:
            conn.close()

    @app.get("/v1/auth/me")
    def auth_me(principal: PrincipalContext = Depends(require_user_session)):
        conn = db.connect(db_location)
        try:
            profile = auth_service.get_user_profile(conn, principal.principal_id)
            if profile is None:
                raise HTTPException(401, "账号不存在或已注销")
            return _auth_json_response(
                {
                    "user": profile,
                    "current_session_id": principal.session_id,
                    "device_label": principal.device_label,
                }
            )
        finally:
            conn.close()

    @app.patch("/v1/auth/me")
    def auth_update_me(
        body: AuthProfilePatchRequest,
        principal: PrincipalContext = Depends(require_user_session),
    ):
        conn = db.connect(db_location)
        try:
            profile = auth_service.update_user_profile(
                conn, user_id=principal.principal_id, display_name=body.display_name
            )
            return _auth_json_response({"user": profile})
        finally:
            conn.close()

    @app.post("/v1/auth/password/change")
    def auth_change_password(
        request: Request,
        body: AuthPasswordChangeRequest,
        principal: PrincipalContext = Depends(require_user_session),
    ):
        conn = db.connect(db_location)
        try:
            result = auth_service.change_password(
                conn,
                user_id=principal.principal_id,
                current_session_id=principal.session_id,
                current_password=body.current_password,
                new_password=body.new_password,
                raw_ip=_client_ip(request),
                device_label=principal.device_label,
                config=auth_cfg,
            )
            return _auth_json_response(result)
        finally:
            conn.close()

    @app.get("/v1/auth/sessions")
    def auth_list_sessions(principal: PrincipalContext = Depends(require_user_session)):
        conn = db.connect(db_location)
        try:
            sessions = auth_service.list_user_sessions(
                conn, user_id=principal.principal_id, current_session_id=principal.session_id
            )
            return _auth_json_response({"total": len(sessions), "sessions": sessions})
        finally:
            conn.close()

    @app.delete("/v1/auth/sessions/{session_id}")
    def auth_revoke_session(
        request: Request,
        session_id: str,
        principal: PrincipalContext = Depends(require_user_session),
    ):
        sid = _check_safe_id(session_id, "session_id")
        conn = db.connect(db_location)
        try:
            revoked = auth_service.revoke_session_by_id(
                conn,
                user_id=principal.principal_id,
                target_session_id=sid,
                raw_ip=_client_ip(request),
            )
            if not revoked:
                raise HTTPException(404, f"会话不存在或已下线：{sid}")
            return _auth_json_response(
                {"revoked": True, "session_id": sid},
                request=request,
                clear_cookies=(sid == principal.session_id),
            )
        finally:
            conn.close()

    @app.post("/v1/auth/sessions/revoke-others")
    def auth_revoke_other_sessions(
        request: Request,
        principal: PrincipalContext = Depends(require_user_session),
    ):
        conn = db.connect(db_location)
        try:
            count = auth_service.revoke_other_sessions(
                conn,
                user_id=principal.principal_id,
                keep_session_id=principal.session_id,
                raw_ip=_client_ip(request),
            )
            return _auth_json_response({"revoked_count": count})
        finally:
            conn.close()

    @app.post("/v1/auth/mfa/totp/setup")
    def auth_mfa_totp_setup(
        body: AuthStepUpPasswordRequest,
        principal: PrincipalContext = Depends(require_user_session),
    ):
        conn = db.connect(db_location)
        try:
            setup = auth_service.begin_totp_setup(
                conn,
                user_id=principal.principal_id,
                current_password=body.current_password,
                config=auth_cfg,
            )
            return _auth_json_response(setup)
        finally:
            conn.close()

    @app.post("/v1/auth/mfa/totp/enable")
    def auth_mfa_totp_enable(
        request: Request,
        body: AuthTotpEnableRequest,
        principal: PrincipalContext = Depends(require_user_session),
    ):
        conn = db.connect(db_location)
        try:
            res = auth_service.enable_totp(
                conn,
                user_id=principal.principal_id,
                code=body.code,
                device_label=principal.device_label,
                raw_ip=_client_ip(request),
                config=auth_cfg,
            )
            return _auth_json_response(res)
        finally:
            conn.close()

    @app.post("/v1/auth/mfa/totp/disable")
    def auth_mfa_totp_disable(
        request: Request,
        body: AuthTotpDisableRequest,
        principal: PrincipalContext = Depends(require_user_session),
    ):
        conn = db.connect(db_location)
        try:
            res = auth_service.disable_totp(
                conn,
                user_id=principal.principal_id,
                current_password=body.current_password,
                code=body.code,
                device_label=principal.device_label,
                raw_ip=_client_ip(request),
                config=auth_cfg,
            )
            return _auth_json_response(res)
        finally:
            conn.close()

    @app.get("/v1/auth/privacy")
    def auth_get_privacy(principal: PrincipalContext = Depends(require_user_session)):
        conn = db.connect(db_location)
        try:
            profile = auth_service.get_user_profile(conn, principal.principal_id)
            if profile is None:
                raise HTTPException(401, "账号不存在或已注销")
            return _auth_json_response({"privacy": profile["privacy"]})
        finally:
            conn.close()

    @app.put("/v1/auth/privacy")
    def auth_put_privacy(
        request: Request,
        body: AuthPrivacyUpdateRequest,
        principal: PrincipalContext = Depends(require_user_session),
    ):
        conn = db.connect(db_location)
        try:
            updated = auth_service.update_privacy_settings(
                conn,
                user_id=principal.principal_id,
                updates=body.model_dump(exclude_none=True),
                device_label=principal.device_label,
                raw_ip=_client_ip(request),
            )
            return _auth_json_response({"privacy": updated})
        finally:
            conn.close()

    @app.post("/v1/auth/privacy/export")
    def auth_export_data(
        request: Request,
        body: AuthStepUpPasswordRequest,
        principal: PrincipalContext = Depends(require_user_session),
    ):
        conn = db.connect(db_location)
        try:
            bundle = auth_service.export_user_data(
                conn,
                user_id=principal.principal_id,
                current_password=body.current_password,
                device_label=principal.device_label,
                raw_ip=_client_ip(request),
                config=auth_cfg,
            )
            return _auth_json_response(bundle)
        finally:
            conn.close()

    @app.get("/v1/auth/security-events")
    def auth_security_events(
        limit: int = Query(default=30, ge=1, le=100),
        principal: PrincipalContext = Depends(require_user_session),
    ):
        conn = db.connect(db_location)
        try:
            events = auth_service.list_security_events(conn, user_id=principal.principal_id, limit=limit)
            return _auth_json_response({"total": len(events), "events": events})
        finally:
            conn.close()

    @app.post("/v1/auth/account/delete")
    def auth_delete_account(
        request: Request,
        body: AuthAccountDeleteRequest,
        principal: PrincipalContext = Depends(require_user_session),
    ):
        conn = db.connect(db_location)
        try:
            res = auth_service.delete_user_account(
                conn,
                user_id=principal.principal_id,
                current_password=body.current_password,
                confirm_phrase=body.confirm_phrase,
                mfa_code=body.mfa_code,
                raw_ip=_client_ip(request),
                config=auth_cfg,
            )
            return _auth_json_response(res, request=request, clear_cookies=True)
        finally:
            conn.close()

    @app.get("/v1/persons", dependencies=[Depends(require_auth)])
    def persons():
        conn = db.connect(db_location)
        try:
            return {"persons": db.list_persons(conn)}
        finally:
            conn.close()

    @app.post("/v1/persons/generate-body", dependencies=[Depends(require_auth)])
    def generate_body_endpoint(body: GenerateBodyRequest):
        raw_pid = (body.person_id or "").strip() or f"custom-body-{secrets.token_hex(3)}"
        pid = _check_safe_id(raw_pid, "person_id")
        if pid.lower() in _RESERVED_PRESET_IDS:
            raise HTTPException(400, f"不允许覆盖系统保留人台 ID：{pid}")

        eff_name = (body.display_name or "").strip() or f"自定义体型 ({body.height_cm:.0f}cm)"
        spec = BodySpec(
            height_cm=body.height_cm,
            weight_kg=body.weight_kg,
            chest_cm=body.chest_cm,
            waist_cm=body.waist_cm,
            hip_cm=body.hip_cm,
            shoulder_cm=body.shoulder_cm,
        )
        try:
            gen = generate_person_body(
                spec,
                engine=body.engine,
                repo_dir=REPO_DIR,
                base_body_glb=base_body_glb,
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        except RuntimeError as exc:
            raise HTTPException(422, str(exc))
        except FileNotFoundError as exc:
            raise HTTPException(503, str(exc))

        body_measurements = {
            "target": gen.target_measurements,
            "measured": gen.measured_measurements,
        }
        conn = db.connect(db_location)
        try:
            published = publish_generated_person_body(
                conn,
                storage_root,
                person_id=pid,
                glb_bytes=gen.glb_bytes,
                display_name=eff_name,
                source=gen.source,
                body_measurements=body_measurements,
            )
            preset_id: str | None = None
            if body.register_preset:
                preset_row = db.upsert_body_preset(
                    conn,
                    preset_id=pid,
                    preset_kind="personal",
                    display_name=eff_name,
                    height_cm=gen.measured_measurements["height_cm"],
                    weight_kg=gen.target_measurements["weight_kg"],
                    chest_cm=gen.target_measurements["chest_cm"],
                    waist_cm=gen.target_measurements["waist_cm"],
                    hip_cm=gen.target_measurements["hip_cm"],
                    shoulder_cm=gen.target_measurements["shoulder_cm"],
                    body_person_id=pid,
                )
                preset_id = preset_row["preset_id"]
        except PackageInvalidError as exc:
            raise HTTPException(422, str(exc))
        finally:
            conn.close()

        return {
            "person_id": published["person_id"],
            "catalog_version": published["catalog_version"],
            "pose_id": published["pose_id"],
            "asset_url": published["asset_url"],
            "preset_id": preset_id,
            "generation_engine": gen.generation_engine,
            "source": gen.source,
            "base_template": gen.base_template,
            "neck_seam_max_gap_m": gen.neck_seam_max_gap_m,
            "fallback_reason": gen.fallback_reason,
            "body_measurements": body_measurements,
            "next_steps": [
                f"可直接用 GET /v1/assets/{pid}/{published['catalog_version']}/{pid} 加载人台试穿",
                f"如需本人面貌，可继续调用 POST /v1/reconstruct/jobs?mode=head&person_id={pid} 上传头部视频嫁接",
            ],
            "disclaimer": gen.disclaimer,
        }

    def _build_catalog_payload(conn, person_id: str, source: str = "all") -> dict:
        version = db.get_current_version(conn, person_id)
        if version is None:
            raise HTTPException(404, f"人物不存在或未发布：{person_id}")
        rows = db.get_assets(conn, person_id, version["catalog_version"])
        person_row = next((r for r in rows if r["asset_type"] == "person"), None)
        ver_display = (version["display_name"] if "display_name" in version.keys() else "") or ""
        asset_display = (person_row["display_name"] if person_row is not None else None) or ""
        display_name = ver_display.strip() or asset_display.strip() or person_id
        body_measurements = db.parse_measurements_json(
            version["body_measurements"] if "body_measurements" in version.keys() else "{}"
        )
        assets = []
        for row in rows:
            cat_source = row["catalog_source"] if "catalog_source" in row.keys() else "personal"
            if source != "all" and row["asset_type"] == "garment" and cat_source != source:
                continue
            assets.append(
                {
                    "asset_id": row["asset_id"],
                    "asset_type": row["asset_type"],
                    "catalog_source": cat_source,
                    "display_name": row["display_name"],
                    "source": row["source"] or "",
                    "tags": json.loads(row["tags"]),
                    "available": bool(row["available"]),
                    "slot": row["slot"],
                    "layer": row["layer"],
                    "covers_slots": json.loads(row["covers_slots"]),
                    "asset_url": (
                        f"/v1/assets/{person_id}/{version['catalog_version']}/{row['asset_id']}"
                    ),
                    "size_bytes": row["size_bytes"],
                    "sha256": row["sha256"],
                }
            )
        return {
            "person_id": person_id,
            "display_name": display_name,
            "catalog_version": version["catalog_version"],
            "pose_id": version["pose_id"],
            "body_measurements": body_measurements,
            "assets": assets,
        }

    @app.delete("/v1/persons/{person_id}", dependencies=[Depends(require_auth)])
    def delete_custom_person(person_id: str):
        pid = _check_safe_id(person_id, "person_id")
        if pid.lower() in (_RESERVED_PRESET_IDS | {"person-001"}):
            raise HTTPException(400, f"不允许删除系统保留人台：{pid}")
        conn = db.connect(db_location)
        try:
            deleted_count, dirs = db.delete_person_data(conn, pid)
            if deleted_count == 0:
                raise HTTPException(404, f"人物不存在：{pid}")
        finally:
            conn.close()
        import shutil
        root_resolved = storage_root.resolve()
        for d in dirs:
            p = Path(d).resolve()
            if p.is_relative_to(root_resolved) and p != root_resolved and p.exists():
                shutil.rmtree(p, ignore_errors=True)
        person_dir = (root_resolved / pid).resolve()
        if person_dir.is_relative_to(root_resolved) and person_dir != root_resolved and person_dir.exists():
            shutil.rmtree(person_dir, ignore_errors=True)
        return {"deleted": True, "person_id": pid, "deleted_versions": deleted_count}

    @app.get("/v1/catalog", dependencies=[Depends(require_auth)])
    def catalog(
        person_id: str = Query(..., min_length=1),
        source: Literal["all", "personal", "merchant"] = Query("all"),
    ):
        conn = db.connect(db_location)
        try:
            return _build_catalog_payload(conn, person_id, source=source)
        finally:
            conn.close()

    @app.post("/v1/assets/upload", dependencies=[Depends(require_auth)])
    async def upload_asset(
        request: Request,
        person_id: str = Query("person-001", min_length=1),
        asset_type: Literal["person", "garment"] = Query(...),
        display_name: str = Query(..., min_length=1),
        slot: Literal["inner_top", "outerwear", "bottom"] = Query("inner_top"),
        tags: str = Query(""),
        asset_id: str | None = Query(default=None),
        catalog_source: Literal["personal", "merchant"] = Query("personal"),
    ):
        glb_bytes = await _read_bounded_body(request, MAX_UPLOAD_GLB_BYTES, "GLB 模型")
        tag_list = [t.strip() for t in tags.split(",") if t.strip()]
        conn = db.connect(db_location)
        try:
            meta = publish_uploaded_asset(
                conn,
                storage_root,
                person_id=person_id,
                asset_type=asset_type,
                glb_bytes=glb_bytes,
                display_name=display_name,
                slot=slot,
                tags=tag_list,
                asset_id=asset_id,
                catalog_source=catalog_source,
            )
            cat_payload = _build_catalog_payload(conn, meta["person_id"])
            return {**meta, "catalog": cat_payload}
        except PackageInvalidError as exc:
            raise HTTPException(422, str(exc))
        finally:
            conn.close()

    @app.delete("/v1/assets/{person_id}/{asset_id}", dependencies=[Depends(require_auth)])
    def delete_asset(person_id: str, asset_id: str):
        conn = db.connect(db_location)
        try:
            meta = delete_published_garment(
                conn,
                storage_root,
                person_id=person_id,
                asset_id=asset_id,
            )
            cat_payload = _build_catalog_payload(conn, meta["person_id"])
            return {**meta, "catalog": cat_payload}
        except LookupError as exc:
            raise HTTPException(404, str(exc))
        except PackageInvalidError as exc:
            raise HTTPException(422, str(exc))
        finally:
            conn.close()

    @app.get(
        "/v1/assets/{person_id}/{catalog_version}/{asset_id}",
        dependencies=[Depends(require_auth)],
    )
    def asset_file(person_id: str, catalog_version: str, asset_id: str):
        conn = db.connect(db_location)
        try:
            version = db.get_version(conn, person_id, catalog_version)
            if version is None:
                raise HTTPException(404, f"未找到资产：{person_id}/{catalog_version}/{asset_id}")
            row = db.get_asset(conn, person_id, catalog_version, asset_id)
            if row is None:
                raise HTTPException(404, f"未找到资产：{person_id}/{catalog_version}/{asset_id}")
            path = Path(version["storage_dir"]) / row["relative_file"]
            if not path.is_file():
                raise HTTPException(500, "已发布资产文件缺失，请重新导入")
            return FileResponse(path, media_type="model/gltf-binary")
        finally:
            conn.close()

    @app.post("/v1/recommendations", dependencies=[Depends(require_auth)])
    def recommendations(
        body: RecommendationRequest,
        principal: PrincipalContext = Depends(require_auth),
    ):
        conn = db.connect(db_location)
        try:
            version = db.get_version(conn, body.person_id, body.catalog_version)
            if version is None:
                raise HTTPException(404, f"人物不存在：{body.person_id}")
            current = db.get_current_version(conn, body.person_id)
            current_version = current["catalog_version"] if current else None
            if current_version != body.catalog_version:
                raise HTTPException(
                    409,
                    f"目录版本已过期：客户端 {body.catalog_version}，当前 {current_version}",
                )
            garments = [
                row
                for row in db.get_assets(conn, body.person_id, body.catalog_version)
                if row["asset_type"] == "garment"
            ]
            candidates = [
                {
                    "asset_id": row["asset_id"],
                    "display_name": row["display_name"],
                    "tags": json.loads(row["tags"]),
                    "slot": row["slot"],
                    "layer": row["layer"],
                    "covers_slots": json.loads(row["covers_slots"]),
                    "catalog_source": _row_field(row, "catalog_source", "personal"),
                }
                for row in garments
                if row["available"]
            ]

            privacy = principal.privacy if principal.auth_mode == "user_session" and isinstance(principal.privacy, dict) else None
            allow_pref_mem = privacy.get("allow_ai_preference_memory", True) if privacy is not None else True
            allow_weather_loc = privacy.get("allow_weather_location", True) if privacy is not None else True

            requested_ukey = (body.user_key or "").strip()
            if principal.auth_mode == "user_session":
                if not requested_ukey or requested_ukey == "me":
                    effective_ukey = principal.principal_id
                elif requested_ukey != principal.principal_id and principal.role != "admin":
                    raise HTTPException(403, "无权读取他人的穿搭偏好")
                else:
                    effective_ukey = requested_ukey
            else:
                effective_ukey = requested_ukey

            user_prefs = (
                db.get_user_preferences(conn, effective_ukey)
                if (allow_pref_mem and effective_ukey)
                else None
            )
            warm_sensitivity = (user_prefs or {}).get("warm_sensitivity") or "normal"
            weather_context = resolve_weather_context(
                weather=body.weather,
                weather_city=(body.weather_city if allow_weather_loc else None),
                warm_sensitivity=warm_sensitivity,
            )
            preferences_applied = user_prefs is not None

            mode = os.environ.get("OOTD_AI_MODE", "mock").lower()
            reason_adjusted = False
            if mode == "mock":
                status, garment_id, reason, outfit_garment_ids, reason_adjusted = mock_recommend(
                    body.scene,
                    body.preference,
                    garments,
                    weather_context=weather_context,
                    user_preferences=user_prefs,
                )
                response_mode = "mock"
            elif mode == "ai":
                try:
                    engine = recommender if recommender is not None else create_recommender_from_env()
                    daily_cap = int(os.environ.get("OOTD_AI_MAX_CALLS_PER_DAY", "1000"))
                    minute_cap = int(os.environ.get("OOTD_AI_MAX_CALLS_PER_MINUTE", "30"))
                    check_daily_cap(conn, time.strftime("%Y-%m-%d"), daily_cap)
                    check_minute_cap(minute_window, time.time(), minute_cap)
                    started = time.perf_counter()
                    rec_params = inspect.signature(engine.recommend).parameters
                    rec_kwargs: dict[str, Any] = {}
                    if "weather_context" in rec_params:
                        rec_kwargs["weather_context"] = weather_context
                    if "user_preferences" in rec_params:
                        rec_kwargs["user_preferences"] = user_prefs
                    call = engine.recommend(candidates, body.scene, body.preference, **rec_kwargs)
                except RecommenderTimeoutError as exc:
                    append_call_log(
                        _log_entry(
                            body.request_id, "timeout", None, str(exc),
                            round(time.perf_counter() - started, 4),
                        )
                    )
                    raise HTTPException(503, f"推荐超时：{exc}")
                except RecommenderUpstreamError as exc:
                    append_call_log(
                        _log_entry(
                            body.request_id, "upstream_error", None, str(exc),
                            round(time.perf_counter() - started, 4),
                        )
                    )
                    raise HTTPException(503, f"模型服务不可用：{exc}")
                except InvalidModelOutputError as exc:
                    append_call_log(
                        _log_entry(
                            body.request_id, "invalid_output", None, str(exc),
                            round(time.perf_counter() - started, 4),
                        )
                    )
                    raise HTTPException(502, f"模型输出校验失败：{exc}")
                except RateLimitError as exc:
                    raise HTTPException(503, str(exc))
                except RecommenderError as exc:
                    raise HTTPException(503, str(exc))
                status, garment_id, reason = call.status, call.garment_id, call.reason
                outfit_garment_ids = getattr(call, "outfit_garment_ids", None) or (
                    [garment_id] if garment_id else []
                )
                reason_adjusted = bool(getattr(call, "reason_adjusted", False))
                response_mode = "ai"
                append_call_log(
                    _log_entry(
                        body.request_id, status, garment_id, reason,
                        call.latency_seconds, call.usage,
                    )
                )
            else:
                raise HTTPException(503, f"未知 OOTD_AI_MODE：{mode}")

            return {
                "request_id": body.request_id,
                "person_id": body.person_id,
                "catalog_version": body.catalog_version,
                "status": status,
                "garment_id": garment_id,
                "outfit_garment_ids": outfit_garment_ids,
                "reason": reason,
                "reason_adjusted": reason_adjusted,
                "weather_context": weather_context,
                "preferences_applied": preferences_applied,
                "mode": response_mode,
            }
        finally:
            conn.close()

    def _resolve_scoped_user_key(user_key: str, principal: PrincipalContext) -> str:
        raw = (user_key or "").strip()
        if principal.auth_mode == "user_session":
            if raw == "me":
                return principal.principal_id
            ukey = _check_safe_id(raw, "user_key")
            if ukey != principal.principal_id and principal.role != "admin":
                raise HTTPException(403, "无权访问或修改他人的个人穿搭偏好")
            return ukey
        return _check_safe_id(raw, "user_key")

    @app.get("/v1/preferences/{user_key}", dependencies=[Depends(require_auth)])
    def get_preferences_endpoint(
        user_key: str,
        principal: PrincipalContext = Depends(require_auth),
    ):
        ukey = _resolve_scoped_user_key(user_key, principal)
        conn = db.connect(db_location)
        try:
            pref = db.get_user_preferences(conn, ukey)
            if pref is None:
                return {
                    "preferences": {
                        "user_key": ukey,
                        "preferred_colors": [],
                        "avoid_colors": [],
                        "preferred_styles": [],
                        "warm_sensitivity": "normal",
                        "liked_outfits": [],
                        "updated_at": None,
                    }
                }
            return {"preferences": pref}
        finally:
            conn.close()

    @app.put("/v1/preferences/{user_key}", dependencies=[Depends(require_auth)])
    def put_preferences_endpoint(
        user_key: str,
        body: UserPreferencesPutRequest,
        principal: PrincipalContext = Depends(require_auth),
    ):
        ukey = _resolve_scoped_user_key(user_key, principal)
        conn = db.connect(db_location)
        try:
            pref = db.upsert_user_preferences(
                conn,
                user_key=ukey,
                preferred_colors=body.preferred_colors,
                avoid_colors=body.avoid_colors,
                preferred_styles=body.preferred_styles,
                warm_sensitivity=body.warm_sensitivity,
                liked_outfits=body.liked_outfits,
            )
            return {"preferences": pref}
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        finally:
            conn.close()

    @app.delete("/v1/preferences/{user_key}", dependencies=[Depends(require_auth)])
    def delete_preferences_endpoint(
        user_key: str,
        principal: PrincipalContext = Depends(require_auth),
    ):
        ukey = _resolve_scoped_user_key(user_key, principal)
        conn = db.connect(db_location)
        try:
            deleted = db.delete_user_preferences(conn, ukey)
            return {"user_key": ukey, "deleted": deleted}
        finally:
            conn.close()

    def _is_share_expired(expires_at: str) -> bool:
        now_utc = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return bool(expires_at and expires_at <= now_utc)

    @app.post("/v1/share/outfits", dependencies=[Depends(require_auth)])
    def create_outfit_share_endpoint(
        body: OutfitShareCreateRequest,
        principal: PrincipalContext = Depends(require_auth),
    ):
        if principal.auth_mode == "user_session" and isinstance(principal.privacy, dict):
            if not principal.privacy.get("allow_public_share", True):
                raise HTTPException(403, "你已在隐私中心关闭公开分享卡片功能，请开启后再试")
            if body.allow_personal_body and not principal.privacy.get("allow_personal_body_in_share", False):
                raise HTTPException(403, "隐私保护已禁止在公开分享中附带个人体型模型")
        pid = _check_safe_id(body.person_id, "person_id")
        ver_id = _check_safe_id(body.catalog_version, "catalog_version")
        conn = db.connect(db_location)
        try:
            version = db.get_version(conn, pid, ver_id)
            if version is None:
                raise HTTPException(404, f"目录版本不存在：{pid}/{ver_id}")
            assets_by_id = {
                r["asset_id"]: r
                for r in db.get_assets(conn, pid, ver_id)
                if r["asset_type"] == "garment"
            }
            dedup_ids: list[str] = []
            for raw_gid in body.garment_ids:
                gid = _check_safe_id(raw_gid, "garment_id")
                if gid not in assets_by_id:
                    raise HTTPException(422, f"分享成衣不存在或非衣物资产：{gid}")
                if gid not in dedup_ids:
                    dedup_ids.append(gid)
            share_id = secrets.token_hex(6)
            public_preset_ids = {"preset-s", "preset-m", "preset-l", "person-001"}
            share_body_mode = (
                "personal_authorized"
                if body.allow_personal_body
                else ("public_preset" if pid.lower() in public_preset_ids else "public_preset_fallback")
            )
            weather_meta = dict(body.weather_context) if isinstance(body.weather_context, dict) else {}
            weather_meta["_share_body_mode"] = share_body_mode
            weather_meta["_owner_principal_id"] = principal.principal_id
            if isinstance(body.garment_sizes, dict) and body.garment_sizes:
                clean_sizes: dict[str, str] = {}
                for k, v in body.garment_sizes.items():
                    sk = _check_safe_id(str(k), "garment_id")
                    sv = str(v or "").strip().upper()[:16]
                    if sk in dedup_ids and sv:
                        clean_sizes[sk] = sv
                if clean_sizes:
                    weather_meta["_garment_sizes"] = clean_sizes
            prod_snaps: dict[str, dict[str, str]] = {}
            for p_row in conn.execute(
                "SELECT product_id, asset_id, catalog_version FROM merchant_products "
                "WHERE person_id=? AND catalog_version=?",
                (pid, ver_id),
            ).fetchall():
                aid_k = str(p_row["asset_id"])
                if aid_k in dedup_ids:
                    prod_snaps[aid_k] = {
                        "product_id": str(p_row["product_id"]),
                        "asset_version": str(p_row["catalog_version"] or ""),
                    }
            if prod_snaps:
                weather_meta["_product_snapshots"] = prod_snaps
            share = db.create_outfit_share(
                conn,
                share_id=share_id,
                person_id=pid,
                catalog_version=ver_id,
                garment_ids=dedup_ids,
                title=body.title,
                reason=body.reason,
                weather_context=weather_meta,
                ttl_hours=body.ttl_hours,
            )
            return JSONResponse(
                status_code=201,
                content={
                    "share_id": share["share_id"],
                    "share_url": f"/share/{share['share_id']}",
                    "api_url": f"/v1/share/{share['share_id']}",
                    "share_body_mode": share_body_mode,
                    "expires_at": share["expires_at"],
                },
            )
        finally:
            conn.close()

    @app.delete("/v1/share/{share_id}", dependencies=[Depends(require_auth)])
    def delete_outfit_share_endpoint(
        share_id: str,
        principal: PrincipalContext = Depends(require_auth),
    ):
        sid = _check_safe_id(share_id, "share_id")
        conn = db.connect(db_location)
        try:
            existing = db.get_outfit_share(conn, sid)
            if existing is None:
                raise HTTPException(404, f"分享链接不存在：{sid}")
            if principal.is_strict_principal and principal.role != "admin":
                meta = existing.get("weather_context") or {}
                owner_id = meta.get("_owner_principal_id") if isinstance(meta, dict) else None
                if owner_id != principal.principal_id:
                    raise HTTPException(403, "无权撤销他人的分享链接")
            deleted = db.delete_outfit_share(conn, sid)
            if not deleted:
                raise HTTPException(404, f"分享链接不存在：{sid}")
            return {"deleted": True, "share_id": sid}
        finally:
            conn.close()

    def _resolve_public_share_preset(conn) -> tuple[str, Path, dict[str, Any]] | None:
        """Resolve a strictly public standard preset body (NEVER personal scans or measurements)."""
        spec_by_id: dict[str, dict[str, Any]] = {}
        spec_path = Path(__file__).resolve().parents[1] / "docs" / "v2-ecommerce" / "body-presets-v2.json"
        if spec_path.is_file():
            try:
                spec_by_id = {
                    p["preset_id"]: p
                    for p in json.loads(spec_path.read_text(encoding="utf-8")).get("presets", [])
                }
            except Exception:
                spec_by_id = {}
        for candidate_pid in ("preset-m", "preset-s", "preset-l"):
            glb_path = _resolve_preset_glb(candidate_pid)
            if glb_path is None:
                continue
            preset_row = db.get_body_preset(conn, candidate_pid)
            if preset_row is not None and preset_row.get("preset_kind") == "standard":
                meas = {
                    "height_cm": preset_row["height_cm"],
                    "weight_kg": preset_row["weight_kg"],
                    "chest_cm": preset_row["chest_cm"],
                    "waist_cm": preset_row["waist_cm"],
                    "hip_cm": preset_row["hip_cm"],
                    "shoulder_cm": preset_row["shoulder_cm"],
                }
            elif candidate_pid in spec_by_id:
                sp = spec_by_id[candidate_pid]
                meas = {
                    "height_cm": sp.get("height_cm", 172.0),
                    "weight_kg": sp.get("weight_kg", 65.0),
                    "chest_cm": sp.get("chest_cm", 94.0),
                    "waist_cm": sp.get("waist_cm", 78.0),
                    "hip_cm": sp.get("hip_cm", 94.0),
                    "shoulder_cm": sp.get("shoulder_cm", 44.0),
                }
            else:
                meas = {"height_cm": 172.0, "weight_kg": 65.0, "chest_cm": 94.0, "waist_cm": 78.0, "hip_cm": 94.0, "shoulder_cm": 44.0}
            return candidate_pid, glb_path, meas
        return None

    def _resolve_public_share_garments(
        conn,
        share: dict[str, Any],
        *,
        target_asset_id: str | None = None,
    ) -> tuple[
        tuple[str, Path, dict[str, Any]] | None,
        list[dict[str, Any]],
        list[dict[str, Any]],
        dict[str, dict[str, Any]],
        dict[str, Any],
    ]:
        """Resolve public share garments with independent public-preset adaptation (inner->bottom->outer).

        Never reads personal body scans, personal measurements, or private try-on caches.
        Never silently falls back to unadapted GLB bytes for catalog products when adaptation fails.
        Never silently replaces an explicitly requested missing/delisted size with ``M``.
        Enforces shared layered conflict decisions so incompatible outerwear is excluded from
        both the manifest and asset download route (HTTP 409).

        When ``target_asset_id`` is provided, only that asset (and its ``inner_top`` dependency
        if the target is ``outerwear``) is resolved, avoiding full-outfit reprocessing per file request.
        """
        sid = share["share_id"]
        version = db.get_version(conn, share["person_id"], share["catalog_version"])
        base_dir = Path(version["storage_dir"]).resolve() if version is not None else None
        asset_rows = {
            r["asset_id"]: dict(r)
            for r in db.get_assets(conn, share["person_id"], share["catalog_version"])
            if r["asset_type"] == "garment"
        }
        prod_rows: dict[str, dict[str, Any]] = {}
        for pr in conn.execute(
            "SELECT * FROM merchant_products WHERE person_id=? AND catalog_version=?",
            (share["person_id"], share["catalog_version"]),
        ).fetchall():
            prod_rows[str(pr["asset_id"])] = dict(pr)

        raw_weather = share["weather_context"] if isinstance(share["weather_context"], dict) else {}
        saved_sizes = raw_weather.get("_garment_sizes") if isinstance(raw_weather.get("_garment_sizes"), dict) else {}
        prod_snaps = raw_weather.get("_product_snapshots") if isinstance(raw_weather.get("_product_snapshots"), dict) else {}

        slot_order = {"inner_top": 0, "bottom": 1, "outerwear": 2}
        all_ordered_ids = sorted(
            share["garment_ids"],
            key=lambda gid: slot_order.get(str((asset_rows.get(gid) or {}).get("slot") or "inner_top"), 9),
        )
        share_inner_ids = [
            gid for gid in all_ordered_ids
            if str((asset_rows.get(gid) or {}).get("slot") or "").strip().lower() == "inner_top"
        ]
        share_had_inner = bool(share_inner_ids)

        if target_asset_id is not None:
            target_row = asset_rows.get(target_asset_id)
            target_slot = str((target_row or {}).get("slot") or "inner_top").strip().lower()
            if target_slot == "outerwear" and share_inner_ids:
                ordered_ids = list(dict.fromkeys([*share_inner_ids, target_asset_id]))
            else:
                ordered_ids = [target_asset_id]
        else:
            ordered_ids = all_ordered_ids

        preset_bundle = _resolve_public_share_preset(conn)
        cache_dir = storage_root.resolve() / ".adapted_cache"

        garments_out: list[dict[str, Any]] = []
        unavailable_out: list[dict[str, Any]] = []
        file_map: dict[str, dict[str, Any]] = {}

        public_inner_bytes: bytes | None = None
        public_inner_row: dict[str, Any] | None = None
        public_inner_pid: str | None = None
        public_inner_ver: str | None = None
        public_inner_size: str | None = None
        public_inner_key: str | None = None
        inner_failed_reason: str | None = None

        summary_decision: dict[str, Any] = {
            "layer_conflict_level": "none",
            "layer_validation_status": "not_applicable",
            "recommended_client_action": "render",
            "layer_conflict_reasons": [],
        }

        for gid in ordered_ids:
            row = asset_rows.get(gid)
            if row is None or base_dir is None:
                reason = "资产已移除"
                unavailable_out.append({"asset_id": gid, "reason": reason})
                file_map[gid] = {"error_status": 404, "error": reason}
                if gid in share_inner_ids:
                    inner_failed_reason = reason
                continue
            norm_slot = str(row["slot"] or "inner_top").strip().lower()
            p_row = prod_rows.get(gid)
            if p_row is not None and str(p_row.get("listing_status")) != "published":
                reason = "商品已下架"
                unavailable_out.append({"asset_id": gid, "slot": norm_slot, "reason": reason})
                file_map[gid] = {"error_status": 404, "error": reason}
                if norm_slot == "inner_top":
                    inner_failed_reason = reason
                continue
            raw_path = (base_dir / row["relative_file"]).resolve()
            if not raw_path.is_relative_to(base_dir) or not raw_path.is_file():
                reason = "资产文件缺失"
                unavailable_out.append({"asset_id": gid, "slot": norm_slot, "reason": reason})
                file_map[gid] = {"error_status": 404, "error": reason}
                if norm_slot == "inner_top":
                    inner_failed_reason = reason
                continue

            if p_row is not None:
                if preset_bundle is None:
                    reason = "公开标准展示人台不可用"
                    unavailable_out.append({"asset_id": gid, "slot": norm_slot, "reason": reason})
                    file_map[gid] = {"error_status": 409, "error": reason}
                    if norm_slot == "inner_top":
                        inner_failed_reason = reason
                    continue
                preset_id, preset_path, preset_meas = preset_bundle
                try:
                    raw_chart = json.loads(p_row.get("size_chart_json") or "{}")
                except Exception:
                    raw_chart = {}
                chart_upper = {str(k).strip().upper(): v for k, v in raw_chart.items() if isinstance(v, dict)}
                if not chart_upper:
                    reason = "商品缺少尺码表，无法适配公开人台"
                    unavailable_out.append({"asset_id": gid, "slot": norm_slot, "reason": reason})
                    file_map[gid] = {"error_status": 409, "error": reason}
                    if norm_slot == "inner_top":
                        inner_failed_reason = reason
                    continue

                # Distinguish explicit requested size (fail closed if missing) vs legacy share without size
                has_explicit_size = gid in saved_sizes and str(saved_sizes.get(gid) or "").strip() != ""
                if has_explicit_size:
                    req_sz = str(saved_sizes[gid]).strip().upper()
                    if req_sz not in chart_upper:
                        reason = f"指定尺码 {req_sz} 已下架或不存在"
                        unavailable_out.append({
                            "asset_id": gid,
                            "product_id": str(p_row.get("product_id") or gid),
                            "display_name": row["display_name"],
                            "slot": norm_slot,
                            "size": req_sz,
                            "reason": reason,
                        })
                        file_map[gid] = {"error_status": 409, "error": reason}
                        if norm_slot == "inner_top":
                            inner_failed_reason = reason
                        continue
                    chosen_sz = req_sz
                else:
                    chosen_sz = "M" if "M" in chart_upper else next(iter(chart_upper.keys()))

                # Never silently evaluate outerwear as standalone when its share inner_top failed/disappeared
                if norm_slot == "outerwear" and share_had_inner and public_inner_bytes is None:
                    reason = INNER_UNAVAILABLE_OUTER_MESSAGE
                    if inner_failed_reason:
                        reason = f"{INNER_UNAVAILABLE_OUTER_MESSAGE}（{inner_failed_reason}）"
                    unavailable_out.append({
                        "asset_id": gid,
                        "product_id": str(p_row.get("product_id") or gid),
                        "display_name": row["display_name"],
                        "slot": norm_slot,
                        "size": chosen_sz,
                        "reason": reason,
                        "conflict_level": "unverified",
                        "recommended_client_action": "keep_previous_and_prompt",
                    })
                    file_map[gid] = {"error_status": 409, "error": reason}
                    summary_decision = {
                        "layer_conflict_level": "unverified",
                        "layer_validation_status": "unverified",
                        "recommended_client_action": "keep_previous_and_prompt",
                        "layer_conflict_reasons": [reason],
                    }
                    continue

                snap = prod_snaps.get(gid) if isinstance(prod_snaps.get(gid), dict) else {}
                prod_id = str(p_row.get("product_id") or snap.get("product_id") or gid)
                asset_ver = str(p_row.get("catalog_version") or snap.get("asset_version") or "")
                try:
                    body_bytes = preset_path.read_bytes()
                    garment_bytes = raw_path.read_bytes()
                    adapt_res = adapt_and_cache(
                        cache_dir=cache_dir,
                        garment_glb_bytes=garment_bytes,
                        body_glb_bytes=body_bytes,
                        product_id=prod_id,
                        slot=norm_slot,
                        body_measurements=preset_meas,
                        target_size=chosen_sz,
                        size_chart=chart_upper,
                        inner_garment_glb_bytes=(public_inner_bytes if norm_slot == "outerwear" else None),
                        inner_size_chart=(public_inner_row if norm_slot == "outerwear" else None),
                        inner_product_id=(public_inner_pid if norm_slot == "outerwear" else None),
                        inner_asset_version=(public_inner_ver if norm_slot == "outerwear" else None),
                        inner_size=(public_inner_size if norm_slot == "outerwear" else None),
                        inner_chart_verified=bool(norm_slot == "outerwear" and public_inner_bytes and public_inner_row),
                        asset_version=asset_ver,
                        reference_size="M",
                        owner_scope="public_share",
                        inner_adaptation_key_used=(public_inner_key if norm_slot == "outerwear" else None),
                    )
                    adapted_path = (cache_dir / f"{adapt_res['cache_key']}.glb").resolve()
                    if not adapted_path.is_file():
                        raise RuntimeError("适配缓存文件缺失")
                    if norm_slot == "inner_top":
                        public_inner_bytes = adapted_path.read_bytes()
                        public_inner_row = chart_upper[chosen_sz]
                        public_inner_pid = prod_id
                        public_inner_ver = asset_ver
                        public_inner_size = chosen_sz
                        public_inner_key = adapt_res["cache_key"]
                except Exception:
                    reason = "公开标准人台适配失败，已拦截未适配穿模模型"
                    unavailable_out.append({"asset_id": gid, "slot": norm_slot, "reason": reason})
                    file_map[gid] = {"error_status": 409, "error": "公开标准人台适配失败"}
                    if norm_slot == "inner_top":
                        inner_failed_reason = reason
                    continue

                item_decision: dict[str, Any] | None = None
                if norm_slot == "outerwear":
                    item_decision = evaluate_layered_decision(
                        adapt_res.get("report"),
                        has_inner=bool(public_inner_bytes),
                    )
                    summary_decision = {
                        "layer_conflict_level": item_decision["level"],
                        "layer_validation_status": item_decision["validation_status"],
                        "recommended_client_action": item_decision["recommended_client_action"],
                        "layer_conflict_reasons": item_decision["reasons"],
                    }
                    if item_decision["block_outer_in_share"]:
                        unavailable_out.append({
                            "asset_id": gid,
                            "product_id": prod_id,
                            "display_name": row["display_name"],
                            "slot": norm_slot,
                            "size": chosen_sz,
                            "reason": INCOMPATIBLE_OUTER_MESSAGE,
                            "conflict_level": item_decision["level"],
                            "recommended_client_action": item_decision["recommended_client_action"],
                            "conflict_reasons": item_decision["reasons"],
                        })
                        file_map[gid] = {
                            "error_status": 409,
                            "error": INCOMPATIBLE_OUTER_MESSAGE,
                        }
                        continue

                item = {
                    "asset_id": gid,
                    "product_id": prod_id,
                    "display_name": row["display_name"],
                    "asset_version": asset_ver,
                    "size": chosen_sz,
                    "slot": norm_slot,
                    "layer": row["layer"],
                    "tags": json.loads(row["tags"]),
                    "catalog_source": _row_field(row, "catalog_source", "merchant"),
                    "asset_url": f"/v1/share/{sid}/assets/{gid}",
                    "sha256": adapt_res["glb_sha256"],
                    "adapted": True,
                    "adaptation_status": "public_preset_adapted",
                    "preset_id": preset_id,
                }
                if item_decision is not None:
                    item["layer_conflict_level"] = item_decision["level"]
                    item["layer_validation_status"] = item_decision["validation_status"]
                    item["recommended_client_action"] = item_decision["recommended_client_action"]
                    item["layer_conflict_reasons"] = item_decision["reasons"]
                garments_out.append(item)
                file_map[gid] = {"path": adapted_path, "meta": item}
            else:
                # Legacy non-catalog personal static asset compatibility (explicitly marked unadapted)
                item = {
                    "asset_id": gid,
                    "product_id": None,
                    "display_name": row["display_name"],
                    "asset_version": "",
                    "size": saved_sizes.get(gid),
                    "slot": norm_slot,
                    "layer": row["layer"],
                    "tags": json.loads(row["tags"]),
                    "catalog_source": _row_field(row, "catalog_source", "personal"),
                    "asset_url": f"/v1/share/{sid}/assets/{gid}",
                    "sha256": row["sha256"],
                    "adapted": False,
                    "adaptation_status": "personal_unadapted",
                }
                garments_out.append(item)
                file_map[gid] = {"path": raw_path, "meta": item}

        return preset_bundle, garments_out, unavailable_out, file_map, summary_decision

    # Public read-only share endpoints (NO auth required, strictly sanitized — NEVER exposes person-*.glb or body metrics)
    @app.get("/v1/share/{share_id}")
    def get_outfit_share_public(share_id: str):
        sid = _check_safe_id(share_id, "share_id")
        conn = db.connect(db_location)
        try:
            share = db.get_outfit_share(conn, sid)
            if share is None or _is_share_expired(share["expires_at"]):
                raise HTTPException(404, f"分享链接不存在或已过期：{sid}")
            preset_bundle, garments, unavailable_garments, _, layered_decision = _resolve_public_share_garments(conn, share)
            raw_weather = share["weather_context"] if isinstance(share["weather_context"], dict) else {}
            share_body_mode = raw_weather.get("_share_body_mode")
            public_weather = {k: v for k, v in raw_weather.items() if not str(k).startswith("_")}
            public_body = (
                {
                    "preset_id": preset_bundle[0],
                    "display_name": f"标准 {preset_bundle[0].split('-')[-1].upper()}（公开分享人台）",
                    "asset_url": f"/v1/share/{sid}/body",
                }
                if preset_bundle is not None
                else None
            )
            return {
                "share_id": sid,
                "title": share["title"],
                "reason": share["reason"],
                "share_body_mode": share_body_mode or "public_preset",
                "weather_context": public_weather or None,
                "public_body": public_body,
                "garments": garments,
                "unavailable_garments": unavailable_garments,
                "layer_conflict_level": layered_decision["layer_conflict_level"],
                "layer_validation_status": layered_decision["layer_validation_status"],
                "recommended_client_action": layered_decision["recommended_client_action"],
                "layer_conflict_reasons": layered_decision["layer_conflict_reasons"],
                "created_at": share["created_at"],
                "expires_at": share["expires_at"],
            }
        finally:
            conn.close()

    @app.get("/v1/share/{share_id}/body")
    def get_outfit_share_public_body(share_id: str):
        """Public read-only standard preset body for share 3D preview.

        NEVER exposes personal ``person-*.glb`` scans or body measurements.
        """
        sid = _check_safe_id(share_id, "share_id")
        conn = db.connect(db_location)
        try:
            share = db.get_outfit_share(conn, sid)
            if share is None or _is_share_expired(share["expires_at"]):
                raise HTTPException(404, f"分享链接不存在或已过期：{sid}")
            preset_bundle = _resolve_public_share_preset(conn)
            if preset_bundle is None:
                raise HTTPException(404, "公开标准展示人台不可用")
            return FileResponse(preset_bundle[1], media_type="model/gltf-binary")
        finally:
            conn.close()

    @app.get("/v1/share/{share_id}/assets/{asset_id}")
    def get_outfit_share_garment_glb(share_id: str, asset_id: str):
        sid = _check_safe_id(share_id, "share_id")
        aid = _check_safe_id(asset_id, "asset_id")
        conn = db.connect(db_location)
        try:
            share = db.get_outfit_share(conn, sid)
            if share is None or _is_share_expired(share["expires_at"]):
                raise HTTPException(404, f"分享链接不存在或已过期：{sid}")
            if aid not in share["garment_ids"]:
                raise HTTPException(404, f"该分享不包含此资产：{aid}")
            _, _, _, file_map, _ = _resolve_public_share_garments(conn, share, target_asset_id=aid)
            entry = file_map.get(aid)
            if entry is None:
                raise HTTPException(404, f"分享成衣已下架或不可用：{aid}")
            if "error_status" in entry:
                raise HTTPException(int(entry["error_status"]), str(entry["error"]))
            path = Path(entry["path"]).resolve()
            if not path.is_file():
                raise HTTPException(404, f"分享成衣文件缺失：{aid}")
            return FileResponse(path, media_type="model/gltf-binary")
        finally:
            conn.close()

    @app.post("/v1/capture/guide", dependencies=[Depends(require_auth)])
    def capture_guide_endpoint(body: CaptureGuideRequest):
        diagnosis = analyze_capture_metrics(body.model_dump())
        conn = db.connect(db_location)
        try:
            mode = os.environ.get("OOTD_AI_MODE", "mock").lower()
            if mode == "mock":
                guide = mock_capture_guide(diagnosis)
                response_mode = "mock"
            elif mode == "ai":
                started = time.perf_counter()
                try:
                    engine = (
                        capture_guide
                        if capture_guide is not None
                        else create_capture_guide_from_env()
                    )
                    daily_cap = int(os.environ.get("OOTD_AI_MAX_CALLS_PER_DAY", "1000"))
                    minute_cap = int(os.environ.get("OOTD_AI_MAX_CALLS_PER_MINUTE", "30"))
                    check_daily_cap(conn, time.strftime("%Y-%m-%d"), daily_cap)
                    check_minute_cap(minute_window, time.time(), minute_cap)
                    started = time.perf_counter()
                    call = engine.generate(diagnosis)
                except RecommenderTimeoutError as exc:
                    entry = _log_entry(
                        body.request_id, "timeout", None, str(exc),
                        round(time.perf_counter() - started, 4),
                    )
                    entry["endpoint"] = "capture_guide"
                    append_call_log(entry)
                    raise HTTPException(503, f"补拍指导超时：{exc}")
                except RecommenderUpstreamError as exc:
                    entry = _log_entry(
                        body.request_id, "upstream_error", None, str(exc),
                        round(time.perf_counter() - started, 4),
                    )
                    entry["endpoint"] = "capture_guide"
                    append_call_log(entry)
                    raise HTTPException(503, f"模型服务不可用：{exc}")
                except InvalidModelOutputError as exc:
                    entry = _log_entry(
                        body.request_id, "invalid_output", None, str(exc),
                        round(time.perf_counter() - started, 4),
                    )
                    entry["endpoint"] = "capture_guide"
                    append_call_log(entry)
                    raise HTTPException(502, f"补拍指导输出校验失败：{exc}")
                except RateLimitError as exc:
                    raise HTTPException(503, str(exc))
                except RecommenderError as exc:
                    raise HTTPException(503, str(exc))
                guide = {
                    "summary": call.summary,
                    "can_reuse_existing": call.can_reuse_existing,
                    "steps": call.steps,
                }
                response_mode = "ai"
                entry = _log_entry(
                    body.request_id, diagnosis["readiness"], None, call.summary,
                    call.latency_seconds, call.usage,
                )
                entry["endpoint"] = "capture_guide"
                append_call_log(entry)
            else:
                raise HTTPException(503, f"未知 OOTD_AI_MODE：{mode}")

            return {
                "request_id": body.request_id,
                "target_type": diagnosis["target_type"],
                "subject_label": diagnosis["subject_label"],
                "readiness": diagnosis["readiness"],
                "diagnosis": diagnosis,
                "guide": guide,
                "mode": response_mode,
            }
        finally:
            conn.close()

    def _attach_product_url(item: dict[str, Any]) -> dict[str, Any]:
        return {
            **item,
            "asset_url": f"/v1/assets/{item['person_id']}/{item['catalog_version']}/{item['asset_id']}",
        }

    def _resolve_preset_glb(body_person_id: str) -> Path | None:
        if not presets_location.is_dir():
            return None
        if not _SAFE_ID_PATTERN.fullmatch(body_person_id or ""):
            return None
        exact = (presets_location / f"{body_person_id}.glb").resolve()
        if exact.is_relative_to(presets_location) and exact.is_file():
            return exact
        # Support case-insensitive match on Linux (e.g., L-2 lowercase 'preset-s' -> 'preset-S.glb')
        target_lower = f"{body_person_id.lower()}.glb"
        for entry in sorted(presets_location.iterdir(), key=lambda p: p.name):
            if entry.name.lower() == target_lower:
                resolved = entry.resolve()
                if resolved.is_relative_to(presets_location) and resolved.is_file():
                    return resolved
        return None

    @app.get("/v1/presets/bodies", dependencies=[Depends(require_auth)])
    def list_presets_bodies(kind: Literal["all", "standard", "personal"] = Query("all")):
        conn = db.connect(db_location)
        try:
            preset_kind = None if kind == "all" else kind
            rows = db.list_body_presets(conn, preset_kind=preset_kind)
            out = []
            for row in rows:
                body_pid = row["body_person_id"]
                ver = db.get_current_version(conn, body_pid)
                person_asset = (
                    db.get_asset(conn, body_pid, ver["catalog_version"], body_pid)
                    if ver is not None
                    else None
                )
                asset_url = None
                sha256 = None
                asset_available = False
                if ver is not None and person_asset is not None:
                    asset_url = f"/v1/assets/{body_pid}/{ver['catalog_version']}/{body_pid}"
                    sha256 = person_asset["sha256"]
                    asset_available = True
                else:
                    preset_file = _resolve_preset_glb(body_pid)
                    if preset_file is not None:
                        asset_url = f"/v1/presets/bodies/{row['preset_id']}/asset"
                        sha256 = hashlib.sha256(preset_file.read_bytes()).hexdigest()
                        asset_available = True
                out.append(
                    {
                        **row,
                        "body_asset_url": asset_url,
                        "asset_available": asset_available,
                        "sha256": sha256,
                    }
                )
            return {"presets": out}
        finally:
            conn.close()

    @app.get("/v1/presets/bodies/{preset_id}/asset", dependencies=[Depends(require_auth)])
    def preset_body_asset(preset_id: str):
        pid = _check_safe_id(preset_id, "preset_id")
        conn = db.connect(db_location)
        try:
            row = db.get_body_preset(conn, pid)
            if row is None:
                raise HTTPException(404, f"体型预设不存在：{pid}")
            preset_file = _resolve_preset_glb(row["body_person_id"])
            if preset_file is None:
                raise HTTPException(404, f"体型预设模型文件缺失：{pid}")
            return FileResponse(preset_file, media_type="model/gltf-binary")
        finally:
            conn.close()

    @app.get("/v1/store/products", dependencies=[Depends(require_auth)])
    def store_products(
        slot: Literal["inner_top", "outerwear", "bottom"] | None = Query(default=None),
        style: str | None = Query(default=None, min_length=1),
        q: str | None = Query(default=None, min_length=1),
        min_price_cents: int | None = Query(default=None, ge=0),
        max_price_cents: int | None = Query(default=None, ge=0),
        merchant_id: str | None = Query(default=None, min_length=1),
        person_id: str | None = Query(default=None, min_length=1),
        limit: int = Query(default=50, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ):
        if min_price_cents is not None and max_price_cents is not None and min_price_cents > max_price_cents:
            raise HTTPException(422, "min_price_cents 不能大于 max_price_cents")
        conn = db.connect(db_location)
        try:
            items, total = db.search_store_products(
                conn,
                slot=slot,
                style=style,
                keyword=q,
                min_price_cents=min_price_cents,
                max_price_cents=max_price_cents,
                merchant_id=merchant_id,
                person_id=person_id,
                limit=limit,
                offset=offset,
            )
            return {
                "total": total,
                "limit": limit,
                "offset": offset,
                "products": [_attach_product_url(item) for item in items],
            }
        finally:
            conn.close()

    @app.post("/v1/store/products/{product_id}/tryon", dependencies=[Depends(require_auth)])
    def record_product_tryon(
        product_id: str,
        body: TryOnEventRequest | None = None,
        principal: PrincipalContext = Depends(require_auth),
    ):
        pid = _check_safe_id(product_id, "product_id")
        event_id = body.event_id if body is not None else None
        conn = db.connect(db_location)
        try:
            if (
                principal.auth_mode == "user_session"
                and isinstance(principal.privacy, dict)
                and not principal.privacy.get("allow_tryon_analytics", True)
            ):
                prod = db.get_merchant_product(conn, pid)
                if prod is None or prod.get("listing_status") != "published":
                    raise HTTPException(404, f"已上架商品不存在：{pid}")
                return {
                    "product_id": pid,
                    "tryon_count": int(prod.get("tryon_count") or 0),
                    "deduplicated": False,
                    "analytics_opted_out": True,
                }
            count, deduplicated = db.increment_product_tryon_count(conn, pid, event_id=event_id)
            if count is None:
                raise HTTPException(404, f"已上架商品不存在：{pid}")
            return {
                "product_id": pid,
                "tryon_count": count,
                "deduplicated": deduplicated,
            }
        finally:
            conn.close()

    @app.get("/v1/merchants", dependencies=[Depends(require_auth)])
    def list_merchants_endpoint(principal: PrincipalContext = Depends(require_auth)):
        conn = db.connect(db_location)
        try:
            if principal.is_strict_principal:
                if principal.role == "consumer":
                    raise HTTPException(403, "消费者身份无权查看商家管理列表")
                if principal.role == "merchant":
                    row = db.get_merchant(conn, principal.merchant_id or "")
                    return {"merchants": [row] if row is not None else []}
            rows = conn.execute(
                "SELECT merchant_id, shop_name, contact_hint, status, created_at "
                "FROM merchants ORDER BY merchant_id ASC"
            ).fetchall()
            return {"merchants": [dict(r) for r in rows]}
        finally:
            conn.close()

    @app.post("/v1/merchants", dependencies=[Depends(require_auth)])
    def upsert_merchant_endpoint(
        body: MerchantUpsertRequest,
        principal: PrincipalContext = Depends(require_auth),
    ):
        mid = _check_safe_id(body.merchant_id, "merchant_id")
        if principal.is_strict_principal:
            if principal.role == "consumer":
                raise HTTPException(403, "普通用户身份无权创建或修改商家店铺")
            if principal.role == "merchant" and principal.merchant_id and principal.merchant_id != mid:
                raise HTTPException(403, f"无权修改其他店铺资料：{mid}")
        conn = db.connect(db_location)
        try:
            existed = db.get_merchant(conn, mid) is not None
            merchant = db.upsert_merchant(
                conn,
                merchant_id=mid,
                shop_name=body.shop_name,
                contact_hint=body.contact_hint,
                status=body.status,
            )
            return JSONResponse(status_code=200 if existed else 201, content={"merchant": merchant})
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        finally:
            conn.close()

    @app.get("/v1/merchant/products", dependencies=[Depends(require_auth)])
    def list_merchant_products_endpoint(
        merchant_id: str | None = Query(default=None, min_length=1),
        listing_status: Literal["draft", "published", "offline"] | None = Query(default=None),
        slot: Literal["inner_top", "outerwear", "bottom"] | None = Query(default=None),
        person_id: str | None = Query(default=None, min_length=1),
        principal: PrincipalContext = Depends(require_auth),
    ):
        scoped_merchant_id = merchant_id
        if principal.is_strict_principal:
            if principal.role == "consumer":
                raise HTTPException(403, "普通用户身份无权查看商家内部商品列表")
            if principal.role == "merchant":
                if merchant_id is not None and principal.merchant_id and merchant_id != principal.merchant_id:
                    raise HTTPException(403, "无权查看其他店铺的商品列表")
                scoped_merchant_id = principal.merchant_id
        conn = db.connect(db_location)
        try:
            items = db.list_merchant_products(
                conn,
                merchant_id=scoped_merchant_id,
                listing_status=listing_status,
                slot=slot,
                person_id=person_id,
            )
            return {
                "total": len(items),
                "products": [_attach_product_url(item) for item in items],
            }
        finally:
            conn.close()

    @app.post("/v1/merchant/products", dependencies=[Depends(require_auth)])
    def create_merchant_product(
        body: MerchantProductCreateRequest,
        principal: PrincipalContext = Depends(require_auth),
    ):
        product_id = _check_safe_id(body.product_id, "product_id")
        merchant_id = _check_safe_id(body.merchant_id, "merchant_id")
        if principal.is_strict_principal:
            if principal.role == "consumer":
                raise HTTPException(403, "消费者身份无权创建商家商品")
            if principal.role == "merchant" and principal.merchant_id != merchant_id:
                raise HTTPException(403, f"无权代表其他店铺创建商品：{merchant_id}")
        person_id = _check_safe_id(body.person_id, "person_id")
        asset_id = _check_safe_id(body.asset_id, "asset_id")
        conn = db.connect(db_location)
        try:
            if db.get_merchant(conn, merchant_id) is None:
                raise HTTPException(404, f"商家不存在：{merchant_id}，请先创建店铺")
            if db.get_merchant_product(conn, product_id) is not None:
                raise HTTPException(409, f"商品编号已存在：{product_id}")
            cat_ver = body.catalog_version
            if cat_ver is None:
                cur = db.get_current_version(conn, person_id)
                if cur is None:
                    raise HTTPException(404, f"人物目录不存在：{person_id}")
                cat_ver = cur["catalog_version"]
            else:
                cat_ver = _check_safe_id(cat_ver, "catalog_version")
            item = db.upsert_merchant_product(
                conn,
                product_id=product_id,
                merchant_id=merchant_id,
                person_id=person_id,
                catalog_version=cat_ver,
                asset_id=asset_id,
                brand=body.brand,
                price_cents=body.price_cents,
                currency=body.currency,
                fabric=body.fabric,
                care_tip=body.care_tip,
                style_tip=body.style_tip,
                size_chart=body.size_chart,
                listing_status=body.listing_status,
            )
            return JSONResponse(status_code=201, content={"product": _attach_product_url(item)})
        except LookupError as exc:
            raise HTTPException(404, str(exc))
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        finally:
            conn.close()

    @app.patch("/v1/merchant/products/{product_id}", dependencies=[Depends(require_auth)])
    def patch_merchant_product(
        request: Request,
        product_id: str,
        body: MerchantProductPatchRequest,
        principal: PrincipalContext = Depends(require_auth),
    ):
        pid = _check_safe_id(product_id, "product_id")
        fields_set = body.model_fields_set
        updates: dict[str, Any] = {k: getattr(body, k) for k in fields_set}
        conn = db.connect(db_location)
        try:
            existing = db.get_merchant_product(conn, pid)
            if existing is None:
                raise HTTPException(404, f"商品不存在：{pid}")
            if principal.is_strict_principal:
                if principal.role == "consumer":
                    raise HTTPException(403, "消费者身份无权编辑商家商品")
                if principal.role == "merchant" and existing["merchant_id"] != principal.merchant_id:
                    raise HTTPException(403, f"无权编辑其他店铺商品：{pid}")
            else:
                caller_merchant = (request.headers.get("x-merchant-id") or "").strip() or None
                if caller_merchant is not None and existing["merchant_id"] != caller_merchant:
                    raise HTTPException(403, f"无权编辑其他店铺商品：{pid}")
            updated = db.update_merchant_product(conn, pid, **updates)
            if updated is None:
                raise HTTPException(404, f"商品不存在：{pid}")
            return {"product": _attach_product_url(updated)}
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        finally:
            conn.close()

    @app.get("/v1/merchant/overview", dependencies=[Depends(require_auth)])
    def merchant_overview(
        merchant_id: str | None = Query(default=None, min_length=1),
        principal: PrincipalContext = Depends(require_auth),
    ):
        scoped_merchant_id = merchant_id
        if principal.is_strict_principal:
            if principal.role == "consumer":
                raise HTTPException(403, "消费者身份无权查看商家统计")
            if principal.role == "merchant":
                if merchant_id is not None and merchant_id != principal.merchant_id:
                    raise HTTPException(403, "无权查看其他店铺统计")
                scoped_merchant_id = principal.merchant_id
        conn = db.connect(db_location)
        try:
            overview = db.get_merchant_overview(conn, merchant_id=scoped_merchant_id)
            jobs = recon_manager.list_jobs(limit=100)
            pending_jobs = sum(1 for j in jobs if j.get("status") in ("queued", "running"))
            overview["pending_recon_jobs"] = pending_jobs
            return overview
        finally:
            conn.close()

    @app.post("/v1/fit/evaluate", dependencies=[Depends(require_auth)])
    def fit_evaluate(body: FitEvaluateRequest):
        pid = _check_safe_id(body.product_id, "product_id")
        conn = db.connect(db_location)
        try:
            product = db.get_merchant_product(conn, pid)
            if product is None:
                raise HTTPException(404, f"商品不存在：{pid}")

            body_meas = body.body_measurements
            used_preset_id = None
            if body_meas is None and body.preset_id:
                preset_id = _check_safe_id(body.preset_id, "preset_id")
                preset = db.get_body_preset(conn, preset_id)
                if preset is None:
                    raise HTTPException(404, f"体型预设不存在：{preset_id}")
                used_preset_id = preset_id
                body_meas = {
                    "height_cm": preset["height_cm"],
                    "weight_kg": preset["weight_kg"],
                    "chest_cm": preset["chest_cm"],
                    "waist_cm": preset["waist_cm"],
                    "hip_cm": preset["hip_cm"],
                    "shoulder_cm": preset["shoulder_cm"],
                }

            result = evaluate_fit(
                product_id=pid,
                slot=product["slot"],
                size_chart=product["size_chart"],
                body_measurements=body_meas,
                tags=product.get("tags") or [],
                display_name=product.get("display_name") or "",
                fit_type=body.fit_type,
                stretch=body.stretch,
                fit_preference=body.fit_preference,
            )
            if used_preset_id is not None:
                result["preset_id"] = used_preset_id
            return result
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        finally:
            conn.close()

    @app.post("/v1/garments/adapt", dependencies=[Depends(require_auth)])
    def adapt_garment_endpoint(
        body: GarmentAdaptRequest,
        principal: PrincipalContext = Depends(require_auth),
    ):
        pid = _check_safe_id(body.product_id, "product_id")
        conn = db.connect(db_location)
        try:
            product = db.get_merchant_product(conn, pid)
            if product is None:
                raise HTTPException(404, f"商品不存在：{pid}")
            g_ver = db.get_version(conn, product["person_id"], product["catalog_version"])
            g_row = db.get_asset(conn, product["person_id"], product["catalog_version"], product["asset_id"])
            if g_ver is None or g_row is None:
                raise HTTPException(404, f"商品三维资产缺失：{pid}")
            g_path = (Path(g_ver["storage_dir"]).resolve() / g_row["relative_file"]).resolve()
            if not g_path.is_file():
                raise HTTPException(404, f"商品三维文件缺失：{product['asset_id']}")

            # Resolve target body GLB + measurements
            body_path: Path | None = None
            body_meas = body.body_measurements
            is_public_preset = False
            if body.preset_id:
                preset_id = _check_safe_id(body.preset_id, "preset_id")
                preset = db.get_body_preset(conn, preset_id)
                if preset is None:
                    raise HTTPException(404, f"体型预设不存在：{preset_id}")
                is_public_preset = preset.get("preset_kind") == "standard"
                body_pid = preset["body_person_id"]
                if body_meas is None:
                    body_meas = {
                        "height_cm": preset["height_cm"],
                        "weight_kg": preset["weight_kg"],
                        "chest_cm": preset["chest_cm"],
                        "waist_cm": preset["waist_cm"],
                        "hip_cm": preset["hip_cm"],
                        "shoulder_cm": preset["shoulder_cm"],
                    }
                pv = db.get_current_version(conn, body_pid)
                pa = db.get_asset(conn, body_pid, pv["catalog_version"], body_pid) if pv else None
                if pv and pa:
                    cand = (Path(pv["storage_dir"]).resolve() / pa["relative_file"]).resolve()
                    if cand.is_file():
                        body_path = cand
                if body_path is None:
                    body_path = _resolve_preset_glb(body_pid)
            else:
                target_pid = _check_safe_id(body.person_id or product["person_id"], "person_id")
                pv = db.get_current_version(conn, target_pid)
                pa = db.get_asset(conn, target_pid, pv["catalog_version"], target_pid) if pv else None
                if pv and pa:
                    cand = (Path(pv["storage_dir"]).resolve() / pa["relative_file"]).resolve()
                    if cand.is_file():
                        body_path = cand
                if body_meas is None and pv is not None:
                    raw_m = json.loads(pv["body_measurements"] or "{}")
                    body_meas = raw_m.get("measured") or raw_m.get("target") or raw_m

            if body_path is None or not body_path.is_file():
                raise HTTPException(404, "未找到目标人体 GLB 文件")
            if not isinstance(body_meas, dict) or not body_meas:
                body_meas = {"height_cm": 168.0, "chest_cm": 88.0, "waist_cm": 74.0, "hip_cm": 90.0, "shoulder_cm": 43.0}

            body_bytes = body_path.read_bytes()
            body_digest = hashlib.sha256(body_bytes).hexdigest()
            cache_dir = storage_root.resolve() / ".adapted_cache"
            owner_scope = "public" if is_public_preset else principal.cache_scope

            inner_bytes: bytes | None = None
            inner_key_used: str | None = None
            inner_size_row: dict[str, Any] | None = None
            inner_pid_verified: str | None = None
            inner_ver_verified: str | None = None
            inner_size_verified: str | None = None
            inner_chart_verified = False

            if body.inner_adaptation_key:
                try:
                    inner_bytes, inner_meta = resolve_cached_adapted_glb(
                        cache_dir=cache_dir,
                        cache_key=body.inner_adaptation_key,
                        expected_body_digest=body_digest,
                        expected_owner_scope=principal.cache_scope,
                        target_slot=product["slot"],
                        expected_inner_size=body.expected_inner_size,
                        expected_inner_product_id=body.expected_inner_product_id,
                    )
                    inner_key_used = body.inner_adaptation_key.strip().lower()
                except PermissionError as exc:
                    raise HTTPException(403, str(exc))
                except ValueError as exc:
                    raise HTTPException(422, str(exc))

                # T03: Re-verify trusted inner product, version, size & chart snapshot from SQLite
                inner_pid = str(inner_meta.get("product_id") or "").strip()
                inner_ver = str(inner_meta.get("asset_version") or "").strip()
                inner_sz = str(inner_meta.get("target_size") or "").strip().upper()
                if not inner_pid or not inner_sz:
                    raise HTTPException(422, "内层适配缓存缺少商品或尺码元数据，请先重适配内层衣物")
                inner_prod = db.get_merchant_product(conn, inner_pid)
                if inner_prod is None:
                    raise HTTPException(422, f"引用的内搭商品已不存在：{inner_pid}")
                if str(inner_prod.get("catalog_version") or "").strip() != inner_ver:
                    raise HTTPException(422, "内搭商品目录版本已变更，请先重适配内层衣物")
                if inner_prod.get("listing_status") == "offline":
                    raise HTTPException(422, f"引用的内搭商品已下架：{inner_pid}")
                inner_chart_map = {
                    str(k).strip().upper(): v
                    for k, v in (inner_prod.get("size_chart") or {}).items()
                }
                if inner_sz not in inner_chart_map:
                    raise HTTPException(422, f"内搭商品 {inner_pid} 已删除尺码 {inner_sz}，请重新选择")
                auth_row = _normalize_numeric_dict(inner_chart_map[inner_sz])
                cached_row = inner_meta.get("size_row_snapshot")
                if isinstance(cached_row, dict) and cached_row and _normalize_numeric_dict(cached_row) != auth_row:
                    raise HTTPException(422, "内搭商品尺码表已修改，请先重适配内层衣物")
                inner_size_row = auth_row
                inner_pid_verified = inner_pid
                inner_ver_verified = inner_ver
                inner_size_verified = inner_sz
                inner_chart_verified = bool(auth_row)
            elif body.inner_asset_id:
                inner_id = _check_safe_id(body.inner_asset_id, "inner_asset_id")
                iv = db.get_current_version(conn, product["person_id"])
                ia = db.get_asset(conn, product["person_id"], iv["catalog_version"], inner_id) if iv else None
                if iv and ia:
                    ip = (Path(iv["storage_dir"]).resolve() / ia["relative_file"]).resolve()
                    if ip.is_file():
                        inner_bytes = ip.read_bytes()
                        # Legacy client raw inner_asset_id has no trusted size selection -> keep unverified
                        inner_chart_verified = False

            res = adapt_and_cache(
                cache_dir=cache_dir,
                garment_glb_bytes=g_path.read_bytes(),
                body_glb_bytes=body_bytes,
                product_id=pid,
                slot=product["slot"],
                body_measurements=body_meas,
                target_size=body.size,
                size_chart=product.get("size_chart") or {},
                inner_garment_glb_bytes=inner_bytes,
                inner_size_chart=inner_size_row,
                inner_product_id=inner_pid_verified,
                inner_asset_version=inner_ver_verified,
                inner_size=inner_size_verified,
                inner_chart_verified=inner_chart_verified,
                asset_version=product["catalog_version"],
                reference_size=body.reference_size or "M",
                adaptation_config=body.adaptation_config,
                owner_scope=owner_scope,
                inner_adaptation_key_used=inner_key_used,
            )
            rep = res["report"]
            return {
                **res,
                "confidence_level": rep["confidence_level"],
                "fit_warnings": rep["fit_warnings"],
                "layer_conflict_level": rep.get("layer_conflict_level"),
                "recommended_client_action": rep.get("recommended_client_action"),
                "layer_conflict_reasons": rep.get("layer_conflict_reasons", []),
                "layer_validation_status": rep.get("layer_validation_status", "not_applicable"),
                "disclaimer": rep["disclaimer"],
            }
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        finally:
            conn.close()

    @app.get("/v1/garments/adapted/{cache_key}", dependencies=[Depends(require_auth)])
    def get_adapted_garment_glb(
        cache_key: str,
        principal: PrincipalContext = Depends(require_auth),
    ):
        cache_dir = (storage_root.resolve() / ".adapted_cache").resolve()
        try:
            path = check_cache_entry_access(cache_dir, cache_key, principal.cache_scope)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        except FileNotFoundError as exc:
            raise HTTPException(404, str(exc))
        except PermissionError as exc:
            raise HTTPException(403, str(exc))
        return FileResponse(path, media_type="model/gltf-binary")

    @app.post("/v1/reconstruct/jobs", dependencies=[Depends(require_auth)])
    async def submit_reconstruct_job(
        request: Request,
        mode: Literal["garment", "head"] = Query("garment"),
        person_id: str = Query("person-001", min_length=1),
        display_name: str = Query(..., min_length=1),
        slot: Literal["inner_top", "outerwear", "bottom"] = Query("outerwear"),
        tags: str = Query(""),
        asset_id: str | None = Query(default=None),
        fast: bool = Query(False),
    ):
        tmp_video = await _stream_bounded_to_tempfile(
            request, MAX_VIDEO_UPLOAD_BYTES, "环拍视频", jobs_location / ".uploads"
        )
        tag_list = [t.strip() for t in tags.split(",") if t.strip()]
        try:
            job = recon_manager.submit_job(
                video_file=tmp_video,
                mode=mode,
                person_id=person_id,
                display_name=display_name,
                slot=slot,
                tags=tag_list,
                asset_id=asset_id,
                fast=fast,
            )
            return job
        except PackageInvalidError as exc:
            raise HTTPException(422, str(exc))
        except GpuUnavailableError as exc:
            raise HTTPException(503, str(exc))
        finally:
            tmp_video.unlink(missing_ok=True)

    @app.get("/v1/reconstruct/jobs", dependencies=[Depends(require_auth)])
    def list_reconstruct_jobs(limit: int = Query(20, ge=1, le=100)):
        return {"jobs": recon_manager.list_jobs(limit=limit)}

    @app.get("/v1/reconstruct/jobs/{job_id}", dependencies=[Depends(require_auth)])
    def get_reconstruct_job(job_id: str):
        job = recon_manager.get_job(job_id)
        if job is None:
            raise HTTPException(404, f"重建任务不存在：{job_id}")
        return job

    @app.post("/v1/reconstruct/jobs/{job_id}/cancel", dependencies=[Depends(require_auth)])
    def cancel_reconstruct_job(job_id: str):
        try:
            job = recon_manager.cancel_job(job_id)
        except CancelConflictError as exc:
            raise HTTPException(409, str(exc))
        if job is None:
            raise HTTPException(404, f"重建任务不存在：{job_id}")
        return job

    # ---------------- Same-Origin Static Hosting (Web Fitting Room + Download Portal + Demo GLBs) ----------------
    # Only serves explicit front-end routes outside `/v1/*`, keeping every backend API & 404 contract intact.
    web_dist_dir = (REPO_DIR / "web" / "dist").resolve()
    download_site_dir = (REPO_DIR / "download").resolve()
    demo_candidates = [
        REPO_DIR / "shared-models" / "fullbody-2dgs-v5-final",
        REPO_DIR / "outputs" / "fullbody-2dgs-v5-final",
        REPO_DIR / "android" / "app" / "src" / "main" / "assets" / "local-demo",
    ]
    demo_assets_dir = next(
        (p.resolve() for p in demo_candidates if (p / "manifest.json").is_file()),
        demo_candidates[0].resolve(),
    )

    _STATIC_MIME = {
        ".html": "text/html; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".glb": "model/gltf-binary",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".svg": "image/svg+xml",
        ".woff2": "font/woff2",
        ".ico": "image/x-icon",
    }

    def _serve_safe_static(root_dir: Path, rel_path: str) -> FileResponse:
        clean = (rel_path or "").lstrip("/").replace("\\", "/")
        target = (root_dir / clean).resolve()
        try:
            target.relative_to(root_dir)
        except ValueError:
            raise HTTPException(404, "静态资源不存在")
        if not target.is_file():
            raise HTTPException(404, "静态资源不存在")
        mime = _STATIC_MIME.get(target.suffix.lower(), "application/octet-stream")
        headers = {"Cache-Control": "no-cache" if target.suffix.lower() in (".html", ".json", ".js", ".css") else "public, max-age=3600"}
        return FileResponse(target, media_type=mime, headers=headers)

    @app.get("/", include_in_schema=False)
    def serve_root_download_portal(request: Request):
        # 公开只读 3D 穿搭分享链接（?share=...）仍兼容直达 Web 3D 试衣分享页
        if "share" in request.query_params and (web_dist_dir / "index.html").is_file():
            return _serve_safe_static(web_dist_dir, "index.html")
        return _serve_safe_static(download_site_dir, "index.html")

    @app.get("/styles.css", include_in_schema=False)
    def serve_download_root_css():
        return _serve_safe_static(download_site_dir, "styles.css")

    @app.get("/app.js", include_in_schema=False)
    def serve_download_root_js():
        return _serve_safe_static(download_site_dir, "app.js")

    @app.get("/floating-garment-demo.html", include_in_schema=False)
    def serve_floating_garment_demo():
        return _serve_safe_static(REPO_DIR, "floating-garment-demo.html")

    @app.get("/assets/{file_path:path}", include_in_schema=False)
    def serve_shared_static_assets(file_path: str):
        # 优先提供下载官网摄影与吉祥物素材，同时兼容 Web 3D 工作台打包产物（文件名互不冲突）
        clean = (file_path or "").lstrip("/").replace("\\", "/")
        dl_candidate = (download_site_dir / "assets" / clean).resolve()
        try:
            dl_candidate.relative_to(download_site_dir / "assets")
            if dl_candidate.is_file():
                return _serve_safe_static(download_site_dir / "assets", clean)
        except ValueError:
            pass
        return _serve_safe_static(web_dist_dir / "assets", clean)

    @app.get("/studio", include_in_schema=False)
    @app.get("/studio/", include_in_schema=False)
    def serve_3d_studio_workbench():
        if not (web_dist_dir / "index.html").is_file():
            raise HTTPException(404, "Web 3D 工作台尚未构建，请先运行 npm run build")
        return _serve_safe_static(web_dist_dir, "index.html")

    @app.get("/demo-assets/{file_path:path}", include_in_schema=False)
    def serve_demo_glb_assets(file_path: str):
        return _serve_safe_static(demo_assets_dir, file_path)

    @app.get("/download", include_in_schema=False)
    def redirect_download_index():
        return RedirectResponse(url="/", status_code=307)

    @app.get("/download/", include_in_schema=False)
    def serve_download_index():
        return _serve_safe_static(download_site_dir, "index.html")

    @app.get("/download/{file_path:path}", include_in_schema=False)
    def serve_download_static(file_path: str):
        return _serve_safe_static(download_site_dir, file_path)

    return app


app = create_app()