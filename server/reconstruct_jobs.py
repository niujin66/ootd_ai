"""Asynchronous GPU 2DGS video reconstruction job queue and auto-publishing."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import queue
import secrets
import shutil
import subprocess
import sys
import threading
import time
from typing import Callable

try:
    from . import db
    from .importer import (
        ALLOWED_GARMENT_SLOTS,
        PackageInvalidError,
        _ensure_safe_id,
        publish_uploaded_asset,
    )
except ImportError:
    import db
    from importer import (
        ALLOWED_GARMENT_SLOTS,
        PackageInvalidError,
        _ensure_safe_id,
        publish_uploaded_asset,
    )

MAX_VIDEO_UPLOAD_BYTES = 512 * 1024 * 1024  # 512 MiB
ALLOWED_RECON_MODES = ("garment", "head")


class _JobCancelled(Exception):
    """Raised internally when a running job observes a cancellation request."""

_REPO_ROOT = Path(__file__).resolve().parent.parent
_RECON_DIR = _REPO_ROOT / "reconstruction"

_STAGE_PROGRESS: list[tuple[str, str, int, str]] = [
    ("[Extract]", "extract", 15, "正在抽取关键帧并过滤动态模糊画面"),
    ("[Priors", "priors", 30, "正在运行 SegFormer 衣物/人像语义分割"),
    ("[SfM", "sfm", 48, "正在执行 SuperPoint + LightGlue 相机位姿解算"),
    ("V9 Garment 2DGS", "train", 66, "正在进行 2DGS 高斯辐射场训练"),
    ("2DGS", "train", 66, "正在进行 2DGS 高斯辐射场训练"),
    ("[Mesh", "mesh", 78, "正在提取三维网格并清除浮噪"),
    ("[Bake", "bake", 86, "正在烘焙 2048px 漫反射与法线贴图"),
    ("[Done]", "fit", 90, "2DGS 重建完成，正在配准并防穿模贴合"),
]


@dataclass
class ReconstructJob:
    job_id: str
    mode: str
    person_id: str
    asset_id: str
    display_name: str
    slot: str
    tags: list[str]
    fast: bool
    status: str = "queued"  # queued | running | succeeded | failed
    stage: str = "queued"
    progress: int = 0
    message: str = "任务已入队，等待 GPU 空闲"
    catalog_version: str | None = None
    published_asset_id: str | None = None
    error: str | None = None
    created_at: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    updated_at: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))

    def to_dict(self) -> dict:
        return asdict(self)


def validate_video_bytes(video_bytes: bytes) -> str:
    """Validate uploaded video header (MP4/MOV/WebM/MKV/AVI) and return canonical extension."""
    if not video_bytes:
        raise PackageInvalidError("视频内容为空，请上传有效 MP4/MOV/WebM 环拍视频")
    if len(video_bytes) > MAX_VIDEO_UPLOAD_BYTES:
        raise PackageInvalidError(f"视频过大，最大支持 {MAX_VIDEO_UPLOAD_BYTES // (1024 * 1024)} MB")
    head = video_bytes[:32]
    if len(head) >= 12 and head[4:8] == b"ftyp":
        return ".mp4"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return ".webm"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"AVI ":
        return ".avi"
    raise PackageInvalidError("不支持的视频格式，请上传 MP4 / MOV / WebM / AVI 视频文件")


def _pick_ascii_workdir(job_id: str, fallback_dir: Path) -> Path:
    """Return a pure-ASCII working directory (required by C++ OpenCV & pycolmap on Windows)."""
    candidates = [
        os.environ.get("OOTD_RECON_ASCII_ROOT", "").strip(),
        r"D:\gsscan\_recon_jobs" if Path(r"D:\gsscan").exists() else "",
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "ootd_recon_jobs") if os.environ.get("LOCALAPPDATA") else "",
    ]
    for root in candidates:
        if root and root.isascii():
            p = (Path(root) / job_id).resolve()
            p.mkdir(parents=True, exist_ok=True)
            return p
    p = (fallback_dir / "_work").resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def _pick_gpu_python_and_env() -> tuple[str, dict[str, str]]:
    """Locate the CUDA 2DGS Python interpreter and inject gsscan PYTHONPATH cleanly."""
    py_env = os.environ.get("OOTD_RECON_PYTHON", "").strip()
    py_candidates = [
        py_env,
        r"C:\Users\73246\anaconda3\envs\dl_env\python.exe",
        sys.executable,
    ]
    python_exe = next((p for p in py_candidates if p and Path(p).is_file()), sys.executable)

    env = os.environ.copy()
    extra_paths = [
        r"D:\gsscan\envs\gs\Lib\site-packages",
        r"D:\gsscan\vendor\2d-gaussian-splatting",
        r"D:\gsscan\vendor\2d-gaussian-splatting\submodules\diff-surfel-rasterization",
        r"D:\gsscan\vendor\2d-gaussian-splatting\submodules\simple-knn",
        r"D:\gsscan\src\eval",
        str(_RECON_DIR),
    ]
    existing_pp = [p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p]
    merged_pp = [p for p in extra_paths if Path(p).exists()] + existing_pp
    env["PYTHONPATH"] = os.pathsep.join(dict.fromkeys(merged_pp))
    if Path(r"D:\gsscan\.hf-cache").exists():
        env.setdefault("HF_HOME", r"D:\gsscan\.hf-cache")
    if Path(r"D:\gsscan\.torch-cache").exists():
        env.setdefault("TORCH_HOME", r"D:\gsscan\.torch-cache")
    env["PYTHONUTF8"] = "1"
    return python_exe, env


class ReconstructJobManager:
    """Thread-safe single-GPU-queue orchestrator for video -> 2DGS -> try-on publishing."""

    def __init__(
        self,
        db_path: Path,
        assets_root: Path,
        jobs_root: Path,
        runner: Callable[[ReconstructJob, Path, Callable[[str, int, str], None]], bytes] | None = None,
    ) -> None:
        self._db_path = Path(db_path)
        self._assets_root = Path(assets_root)
        self._jobs_root = Path(jobs_root)
        self._jobs_root.mkdir(parents=True, exist_ok=True)
        self._runner = runner or self._default_gpu_runner
        self._lock = threading.RLock()
        self._queue: queue.Queue[tuple[str, Path]] = queue.Queue()
        self._jobs: dict[str, ReconstructJob] = {}
        # Cancellation + concurrency-isolation bookkeeping (per-job subprocess handle).
        self._cancel_flags: set[str] = set()
        self._procs: dict[str, subprocess.Popen] = {}
        self._load_existing_jobs()
        self._worker = threading.Thread(target=self._worker_loop, name="ootd-2dgs-worker", daemon=True)
        self._worker.start()

    def _worker_loop(self) -> None:
        while True:
            job_id, video_path = self._queue.get()
            try:
                with self._lock:
                    queued_job = self._jobs.get(job_id)
                    skip = queued_job is not None and queued_job.status == "cancelled"
                if not skip:
                    self._run_job(job_id, video_path)
            finally:
                self._queue.task_done()

    def _load_existing_jobs(self) -> None:
        for meta_file in sorted(self._jobs_root.glob("*/job.json")):
            try:
                raw = json.loads(meta_file.read_text(encoding="utf-8"))
                job = ReconstructJob(**raw)
                # Interrupted jobs from a crashed server process cannot resume mid-subprocess
                if job.status in ("queued", "running"):
                    job.status = "failed"
                    job.stage = "failed"
                    job.error = "服务重启，重建任务已中断"
                    job.message = job.error
                    self._persist_job(job)
                self._jobs[job.job_id] = job
            except Exception:
                continue

    def _persist_job(self, job: ReconstructJob) -> None:
        job.updated_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        jdir = self._jobs_root / job.job_id
        jdir.mkdir(parents=True, exist_ok=True)
        (jdir / "job.json").write_text(json.dumps(job.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    def _update_progress(self, job_id: str, stage: str, progress: int, message: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            job.stage = stage
            job.progress = max(job.progress, min(100, int(progress)))
            job.message = message
            self._persist_job(job)

    def submit_job(
        self,
        *,
        video_bytes: bytes,
        mode: str,
        person_id: str,
        display_name: str,
        slot: str = "outerwear",
        tags: list[str] | None = None,
        asset_id: str | None = None,
        fast: bool = False,
    ) -> dict:
        if mode not in ALLOWED_RECON_MODES:
            raise PackageInvalidError(f"不支持的重建模式：{mode}（仅支持 garment / head）")
        pid = _ensure_safe_id(person_id, "person_id")
        clean_name = (display_name or "").strip()
        if not clean_name:
            raise PackageInvalidError("display_name 不能为空")

        if mode == "garment":
            if slot not in ALLOWED_GARMENT_SLOTS:
                raise PackageInvalidError(f"不支持的服装槽位：{slot}")
            effective_slot = slot
            effective_id = _ensure_safe_id(
                asset_id.strip() if asset_id else f"gs2d-{slot.replace('_', '-')}-{secrets.token_hex(3)}",
                "asset_id",
            )
            if effective_id == pid:
                raise PackageInvalidError("成衣 asset_id 不能与 person_id 相同")
        else:
            effective_slot = "body"
            effective_id = pid

        ext = validate_video_bytes(video_bytes)

        # Verify person exists before starting expensive GPU reconstruction for garments
        conn = db.connect(self._db_path)
        try:
            cur_ver = db.get_current_version(conn, pid)
            if cur_ver is None and mode == "garment":
                raise PackageInvalidError(f"人物 {pid} 尚未初始化，请先上传人台或导入基础目录")
        finally:
            conn.close()

        job_id = f"recon-{time.strftime('%Y%m%d%H%M%S', time.gmtime())}-{secrets.token_hex(3)}"
        job_dir = self._jobs_root / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        video_path = job_dir / f"input{ext}"
        video_path.write_bytes(video_bytes)

        clean_tags = [str(t).strip() for t in (tags or []) if str(t).strip()]
        if "2dgs" not in clean_tags:
            clean_tags.append("2dgs")

        job = ReconstructJob(
            job_id=job_id,
            mode=mode,
            person_id=pid,
            asset_id=effective_id,
            display_name=clean_name,
            slot=effective_slot,
            tags=clean_tags,
            fast=bool(fast),
        )
        with self._lock:
            self._jobs[job_id] = job
            self._persist_job(job)

        self._queue.put((job_id, video_path))
        return job.to_dict()

    def get_job(self, job_id: str) -> dict | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return job.to_dict() if job is not None else None

    def list_jobs(self, limit: int = 20) -> list[dict]:
        with self._lock:
            items = sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)
            return [j.to_dict() for j in items[:max(1, limit)]]

    # ------------------------------------------------------------------ #
    # Cancellation & failure rollback
    # ------------------------------------------------------------------ #
    def cancel_job(self, job_id: str) -> dict | None:
        """Request cancellation of a queued/running job.

        - queued  -> immediately marked cancelled, worker will skip it.
        - running -> cancellation flag set and the active subprocess terminated;
                     the job then settles as ``cancelled`` (never ``failed``),
                     and no asset is published.
        Jobs already in a terminal state are returned unchanged (idempotent).
        """
        proc = None
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            if job.status in ("succeeded", "failed", "cancelled"):
                return job.to_dict()
            self._cancel_flags.add(job_id)
            proc = self._procs.get(job_id)
            if job.status == "queued":
                job.status = "cancelled"
                job.stage = "cancelled"
                job.progress = 0
                job.error = "用户取消"
                job.message = "任务已取消（尚未开始）"
                self._persist_job(job)
                return job.to_dict()
            # running
            job.stage = "cancelling"
            job.message = "正在取消重建任务…"
            self._persist_job(job)
        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass
        return self.get_job(job_id)

    def _cleanup_partial(self, job_id: str) -> None:
        """Best-effort removal of partial reconstruction artifacts (rollback)."""
        try:
            work_dir = _pick_ascii_workdir(job_id, self._jobs_root / job_id)
            shutil.rmtree(work_dir / "recon_out", ignore_errors=True)
            for f in work_dir.glob("fitted_*.glb"):
                try:
                    f.unlink()
                except OSError:
                    pass
        except Exception:
            pass

    def _register_proc(self, job_id: str, proc: subprocess.Popen) -> None:
        with self._lock:
            self._procs[job_id] = proc

    def _unregister_proc(self, job_id: str) -> None:
        with self._lock:
            self._procs.pop(job_id, None)

    def _is_cancelled(self, job_id: str) -> bool:
        with self._lock:
            return job_id in self._cancel_flags

    def _run_job(self, job_id: str, video_path: Path) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.status = "running"
            job.stage = "prepare"
            job.progress = 5
            job.message = "正在准备 GPU 2DGS 重建工作区"
            self._persist_job(job)

        try:
            glb_bytes = self._runner(
                job,
                video_path,
                lambda st, pct, msg: self._update_progress(job_id, st, pct, msg),
            )
            if self._is_cancelled(job_id):
                raise _JobCancelled(job_id)
            self._update_progress(job_id, "publish", 95, "正在校验并发布资产到试穿衣橱")

            asset_type = "person" if job.mode == "head" else "garment"
            conn = db.connect(self._db_path)
            try:
                pub_meta = publish_uploaded_asset(
                    conn,
                    self._assets_root,
                    person_id=job.person_id,
                    asset_type=asset_type,
                    glb_bytes=glb_bytes,
                    display_name=job.display_name,
                    slot="inner_top" if asset_type == "person" else job.slot,
                    tags=job.tags,
                    asset_id=None if asset_type == "person" else job.asset_id,
                )
            finally:
                conn.close()

            with self._lock:
                job.status = "succeeded"
                job.stage = "done"
                job.progress = 100
                job.catalog_version = pub_meta["catalog_version"]
                job.published_asset_id = pub_meta["asset_id"]
                job.message = "2DGS 重建完成并已自动加入试穿列表"
                self._persist_job(job)
        except Exception as exc:
            cancelled = self._is_cancelled(job_id) or isinstance(exc, _JobCancelled)
            with self._lock:
                if cancelled:
                    job.status = "cancelled"
                    job.stage = "cancelled"
                    job.error = None
                    job.message = "任务已取消，未发布任何资产"
                else:
                    job.status = "failed"
                    job.stage = "failed"
                    job.error = str(exc) or type(exc).__name__
                    job.message = f"重建失败：{job.error}"
                self._persist_job(job)
            self._cleanup_partial(job_id)

    def _stream_command(
        self,
        cmd: list[str],
        env: dict[str, str],
        cwd: Path,
        log_path: Path,
        on_progress: Callable[[str, int, str], None],
        job_id: str | None = None,
    ) -> None:
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if job_id is not None:
            self._register_proc(job_id, proc)
        lines: list[str] = []
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                lines.append(line)
                for token, st, pct, msg in _STAGE_PROGRESS:
                    if token in line:
                        on_progress(st, pct, msg)
                        break
            rc = proc.wait()
        finally:
            if job_id is not None:
                self._unregister_proc(job_id)
        log_path.write_text("".join(lines), encoding="utf-8")
        if rc != 0:
            tail = "".join(lines[-15:]).strip()
            raise RuntimeError(f"重建脚本退出码 {rc}：{tail[-400:]}")

    def _default_gpu_runner(
        self,
        job: ReconstructJob,
        video_path: Path,
        on_progress: Callable[[str, int, str], None],
    ) -> bytes:
        python_exe, env = _pick_gpu_python_and_env()
        work_dir = _pick_ascii_workdir(job.job_id, self._jobs_root / job.job_id)
        local_video = work_dir / f"input{video_path.suffix}"
        shutil.copy2(video_path, local_video)

        recon_out = work_dir / "recon_out"
        recon_out.mkdir(parents=True, exist_ok=True)
        final_glb = work_dir / f"fitted_{job.asset_id}.glb"

        # Resolve current active person-001.glb as standing reference frame
        conn = db.connect(self._db_path)
        person_glb_src: Path | None = None
        inner_glb_src: Path | None = None
        try:
            ver = db.get_current_version(conn, job.person_id)
            if ver is not None:
                rows = db.get_assets(conn, job.person_id, ver["catalog_version"])
                for r in rows:
                    if r["asset_id"] == job.person_id:
                        person_glb_src = Path(ver["storage_dir"]) / r["relative_file"]
                    elif r["slot"] == "inner_top" and inner_glb_src is None:
                        inner_glb_src = Path(ver["storage_dir"]) / r["relative_file"]
        finally:
            conn.close()

        if person_glb_src is None or not person_glb_src.is_file():
            fallback_p = _REPO_ROOT / "outputs" / "fullbody-real-03-fixed" / "person-001.glb"
            if not fallback_p.is_file():
                raise FileNotFoundError("找不到参考站姿人台 person-001.glb")
            person_glb_src = fallback_p

        local_person = work_dir / "ref_person.glb"
        shutil.copy2(person_glb_src, local_person)

        if job.mode == "garment":
            part = "lower" if job.slot == "bottom" else "upper"
            cmd = [
                python_exe,
                str(_RECON_DIR / "reconstruct_garment_v9.py"),
                "--video",
                str(local_video),
                "--output-dir",
                str(recon_out),
                "--garment-part",
                part,
                "--target-frames",
                "48" if job.fast else "72",
                "--iterations",
                "8000" if job.fast else "12000",
                "--enable-pose-refine",
            ]
            if job.fast:
                cmd.append("--fast")
            self._stream_command(cmd, env, work_dir, work_dir / "recon.log", on_progress, job.job_id)

            raw_glb = recon_out / "final" / "garment-textured.glb"
            if not raw_glb.is_file():
                raise RuntimeError("2DGS 衣物重建未生成 garment-textured.glb")

            on_progress("fit", 90, "正在将 2DGS 实拍衣物配准并防穿模贴合至人台")
            fit_cmd = [
                python_exe,
                str(_RECON_DIR / "fit_2dgs_garment_to_avatar.py"),
                "--garment-glb",
                str(raw_glb),
                "--person-glb",
                str(local_person),
                "--output-glb",
                str(final_glb),
                "--slot",
                "outerwear" if job.slot == "outerwear" else "inner_top",
            ]
            poses_p = recon_out / "2dgs_out" / "refined_poses.json"
            if poses_p.is_file():
                fit_cmd.extend(["--refined-poses", str(poses_p)])
            if job.slot == "outerwear" and inner_glb_src is not None and inner_glb_src.is_file():
                local_inner = work_dir / "ref_inner.glb"
                shutil.copy2(inner_glb_src, local_inner)
                fit_cmd.extend(["--inner-glb", str(local_inner)])
            self._stream_command(fit_cmd, env, work_dir, work_dir / "fit.log", on_progress, job.job_id)
        else:
            cmd = [
                python_exe,
                str(_RECON_DIR / "reconstruct_head_v9.py"),
                "--video",
                str(local_video),
                "--output-dir",
                str(recon_out),
                "--target-frames",
                "48" if job.fast else "72",
                "--iterations",
                "8000" if job.fast else "12000",
            ]
            if job.fast:
                cmd.extend(["--fast", "--no-sapiens"])
            self._stream_command(cmd, env, work_dir, work_dir / "recon.log", on_progress, job.job_id)

            raw_head = recon_out / "final" / "head-textured.glb"
            if not raw_head.is_file():
                raise RuntimeError("2DGS 头部重建未生成 head-textured.glb")

            on_progress("fit", 90, "正在将 2DGS 扫描头像无缝嫁接至站姿身体")
            graft_cmd = [
                python_exe,
                str(_RECON_DIR / "graft_2dgs_upperbody_to_standing.py"),
                "--upperbody-glb",
                str(raw_head),
                "--standing-glb",
                str(local_person),
                "--output-glb",
                str(final_glb),
            ]
            self._stream_command(graft_cmd, env, work_dir, work_dir / "graft.log", on_progress, job.job_id)

        if not final_glb.is_file():
            raise RuntimeError("最终装配后的 GLB 未生成")
        return final_glb.read_bytes()
