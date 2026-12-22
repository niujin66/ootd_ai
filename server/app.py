"""Minimal FastAPI + SQLite backend for the OOTD AI LAN demo (task 4).

Four agreed endpoints (docs/architecture.md §6), a unified error body, an
optional bearer-token gate (token configured locally, never logged), and an
explicitly mocked recommender (mode=mock — no AI claims here).
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Literal

import db
from capture_guide import (
    analyze_capture_metrics,
    create_capture_guide_from_env,
    mock_capture_guide,
)
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from importer import (
    MAX_UPLOAD_GLB_BYTES,
    PackageInvalidError,
    delete_published_garment,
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

SERVER_DIR = Path(__file__).resolve().parent
REPO_DIR = SERVER_DIR.parent


def _default_db_path() -> Path:
    return Path(os.environ.get("OOTD_DB_PATH") or str(REPO_DIR / "outputs" / "ootd.db"))


def _default_assets_root() -> Path:
    return Path(os.environ.get("OOTD_ASSETS_ROOT") or str(REPO_DIR / "outputs" / "server-assets"))


def _default_jobs_root() -> Path:
    return Path(os.environ.get("OOTD_JOBS_ROOT") or str(REPO_DIR / "outputs" / "reconstruct-jobs"))


class RecommendationRequest(BaseModel):
    request_id: str = Field(min_length=1)
    person_id: str = Field(min_length=1)
    catalog_version: str = Field(min_length=1)
    scene: str = Field(min_length=1)
    preference: str = Field(min_length=1)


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


ERROR_CODES = {
    400: "bad_request",
    401: "unauthorized",
    404: "not_found",
    409: "version_conflict",
    413: "payload_too_large",
    422: "validation_error",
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


def mock_recommend(scene: str, preference: str, garments) -> tuple[str, str | None, str, list[str]]:
    """Deterministic demo behaviour reusing recommender slot/layer/tag rules."""
    candidates = [
        {
            "asset_id": row["asset_id"],
            "display_name": _row_field(row, "display_name", row["asset_id"]),
            "tags": json.loads(row["tags"] or "[]"),
            "slot": _row_field(row, "slot", "inner_top") or "inner_top",
            "layer": int(_row_field(row, "layer", 1) or 1),
            "covers_slots": json.loads(_row_field(row, "covers_slots", "[]") or "[]"),
            "source": _row_field(row, "source", None),
        }
        for row in garments
        if row["available"]
    ]
    if not candidates:
        return "no_match", None, "当前版本没有可用衣物", []

    resolved = enforce_deterministic_constraints(
        {"status": "no_match", "garment_id": None, "outfit_garment_ids": [], "reason": ""},
        scene=scene,
        preference=preference,
        candidates=candidates,
    )
    reason = resolved["reason"]
    if resolved["status"] == "ok" and "demo" not in reason:
        reason = f"{reason}（demo 模拟）"
    return (
        resolved["status"],
        resolved["garment_id"],
        reason,
        resolved.get("outfit_garment_ids") or [],
    )


# ---------------- app factory ----------------

def create_app(
    db_path=None,
    assets_root=None,
    token: str | None = None,
    recommender=None,
    capture_guide=None,
    jobs_root=None,
    reconstruct_runner=None,
) -> FastAPI:
    """Create the FastAPI app.

    ``recommender``: optional pre-built AIModelRecommender used when
    OOTD_AI_MODE=ai (tests inject a fake server here; production builds it
    from environment variables instead).
    """
    db_location = Path(db_path or _default_db_path())
    storage_root = Path(assets_root or _default_assets_root())
    jobs_location = Path(jobs_root or _default_jobs_root())
    auth_token = token if token is not None else os.environ.get("OOTD_AUTH_TOKEN", "")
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
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-Id", "ngrok-skip-browser-warning"],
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

    def require_auth(request: Request):
        # token configured locally; when unset the endpoint is open (dev mode)
        if not auth_token:
            return
        if request.headers.get("authorization") != f"Bearer {auth_token}":
            raise HTTPException(401, "未授权：缺少或错误的访问令牌")

    def open_db():
        conn = db.connect(db_location)
        try:
            yield conn
        finally:
            conn.close()

    @app.get("/v1/health")
    def health():
        return {"status": "ok"}

    @app.get("/v1/persons", dependencies=[Depends(require_auth)])
    def persons():
        conn = db.connect(db_location)
        try:
            return {"persons": db.list_persons(conn)}
        finally:
            conn.close()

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
    def recommendations(body: RecommendationRequest):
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
                }
                for row in garments
                if row["available"]
            ]

            mode = os.environ.get("OOTD_AI_MODE", "mock").lower()
            if mode == "mock":
                status, garment_id, reason, outfit_garment_ids = mock_recommend(
                    body.scene, body.preference, garments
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
                    call = engine.recommend(candidates, body.scene, body.preference)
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
                "mode": response_mode,
            }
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

    return app


app = create_app()