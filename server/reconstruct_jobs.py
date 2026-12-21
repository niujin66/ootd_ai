"""Asynchronous GPU 2DGS video reconstruction job queue and auto-publishing (P0-2 hardened)."""
from __future__ import annotations

import atexit
import ctypes
from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import queue
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from typing import Callable

try:
    from . import db
    from .importer import (
        PackageInvalidError,
        _ensure_safe_id,
        publish_uploaded_asset,
    )
except ImportError:
    import db
    from importer import (
        PackageInvalidError,
        _ensure_safe_id,
        publish_uploaded_asset,
    )

MAX_VIDEO_UPLOAD_BYTES = 512 * 1024 * 1024  # 512 MiB
ALLOWED_RECON_MODES = ("garment", "head")
SUPPORTED_GARMENT_RECON_SLOTS = ("inner_top", "outerwear")


class _JobCancelled(Exception):
    """Raised internally when a running job observes a cancellation request."""


class CancelConflictError(Exception):
    """Raised when cancelling a job that has already entered atomic publishing."""


class GpuUnavailableError(Exception):
    """Raised before queueing when required GPU / 2DGS environment is missing."""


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
class ReconstructConfig:
    """Environment-driven configuration for 2DGS GPU reconstruction (zero hardcoded PC paths)."""

    python_exe: str
    two_dgs_root: str
    gs_site_packages: str
    hf_home: str
    torch_home: str
    ascii_work_root: str
    raw_video_ttl_seconds: int

    @classmethod
    def from_env(cls, jobs_root: Path) -> "ReconstructConfig":
        cache_base = Path(jobs_root) / ".cache"
        ttl_raw = os.environ.get("OOTD_RAW_VIDEO_TTL_SECONDS", "3600").strip()
        try:
            ttl_sec = int(ttl_raw)
        except ValueError:
            ttl_sec = 3600

        ascii_default = str(Path(tempfile.gettempdir()) / "ootd_recon_work")
        ascii_env = os.environ.get("OOTD_RECON_ASCII_ROOT", "").strip()
        ascii_root = ascii_env if (ascii_env and ascii_env.isascii()) else ascii_default

        return cls(
            python_exe=os.environ.get("OOTD_RECON_PYTHON", "").strip() or sys.executable,
            two_dgs_root=os.environ.get("OOTD_2DGS_ROOT", "").strip(),
            gs_site_packages=os.environ.get("OOTD_GS_SITE_PACKAGES", "").strip(),
            hf_home=os.environ.get("OOTD_HF_HOME", "").strip() or str(cache_base / "hf"),
            torch_home=os.environ.get("OOTD_TORCH_HOME", "").strip() or str(cache_base / "torch"),
            ascii_work_root=ascii_root,
            raw_video_ttl_seconds=ttl_sec,
        )

    def build_subprocess_env(self) -> dict[str, str]:
        env = os.environ.copy()
        extra_paths = [str(_RECON_DIR)]
        if self.gs_site_packages:
            extra_paths.insert(0, self.gs_site_packages)
        if self.two_dgs_root:
            root = Path(self.two_dgs_root)
            extra_paths.extend(
                [
                    str(root),
                    str(root / "submodules" / "diff-surfel-rasterization"),
                    str(root / "submodules" / "simple-knn"),
                ]
            )
        existing_pp = [p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p]
        merged_pp = [p for p in extra_paths if p and Path(p).exists()] + existing_pp
        env["PYTHONPATH"] = os.pathsep.join(dict.fromkeys(merged_pp))
        env.setdefault("HF_HOME", self.hf_home)
        env.setdefault("TORCH_HOME", self.torch_home)
        env["PYTHONUTF8"] = "1"
        return env


def check_gpu_environment(cfg: ReconstructConfig) -> tuple[bool, str]:
    """Preflight check ensuring 2DGS root, Python interpreter, and CUDA GPU exist before queuing."""
    if os.environ.get("OOTD_RECON_SKIP_GPU_PREFLIGHT", "").strip() == "1":
        return True, "skipped"

    if not cfg.python_exe or not Path(cfg.python_exe).is_file():
        return False, f"重建 Python 解释器不存在（OOTD_RECON_PYTHON={cfg.python_exe!r}）"

    if not cfg.two_dgs_root or not Path(cfg.two_dgs_root).is_dir():
        return (
            False,
            "未配置有效的 2DGS 根目录，请设置环境变量 OOTD_2DGS_ROOT 指向 2d-gaussian-splatting 目录",
        )

    probe_code = (
        "import sys; "
        "import torch; "
        "sys.exit(0 if (hasattr(torch, 'cuda') and torch.cuda.is_available()) else 3)"
    )
    try:
        res = subprocess.run(
            [cfg.python_exe, "-c", probe_code],
            env=cfg.build_subprocess_env(),
            capture_output=True,
            text=True,
            timeout=15,
        )
        if res.returncode == 0:
            return True, "ok"
        return False, "当前环境缺少可用 NVIDIA CUDA GPU，无法执行 2DGS 视频重建"
    except Exception as exc:
        return False, f"GPU 环境探测失败：{exc}"


def _create_win_job_object(proc: subprocess.Popen) -> int | None:
    """Attach Windows subprocess to an anonymous Job Object so the entire tree can be terminated."""
    if os.name != "nt":
        return None
    try:
        kernel32 = ctypes.windll.kernel32
        h_job = kernel32.CreateJobObjectW(None, None)
        if not h_job:
            return None
        # JOBOBJECT_BASIC_LIMIT_INFORMATION + IO_COUNTERS + JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        class _IO_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("ReadOperationCount", ctypes.c_uint64),
                ("WriteOperationCount", ctypes.c_uint64),
                ("OtherOperationCount", ctypes.c_uint64),
                ("ReadTransferCount", ctypes.c_uint64),
                ("WriteTransferCount", ctypes.c_uint64),
                ("OtherTransferCount", ctypes.c_uint64),
            ]

        class _BASIC_LIMIT(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", ctypes.c_uint32),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", ctypes.c_uint32),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", ctypes.c_uint32),
                ("SchedulingClass", ctypes.c_uint32),
            ]

        class _EXTENDED_LIMIT(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", _BASIC_LIMIT),
                ("IoInfo", _IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
        JobObjectExtendedLimitInformation = 9
        info = _EXTENDED_LIMIT()
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        kernel32.SetInformationJobObject(
            h_job, JobObjectExtendedLimitInformation, ctypes.byref(info), ctypes.sizeof(info)
        )
        PROCESS_ALL_ACCESS = 0x1F0FFF
        h_proc = kernel32.OpenProcess(PROCESS_ALL_ACCESS, False, proc.pid)
        if h_proc:
            try:
                kernel32.AssignProcessToJobObject(h_job, h_proc)
            finally:
                kernel32.CloseHandle(h_proc)
        return int(h_job)
    except Exception:
        return None


def _close_win_job_object(h_job: int | None, terminate: bool = False) -> None:
    if os.name != "nt" or not h_job:
        return
    try:
        kernel32 = ctypes.windll.kernel32
        if terminate:
            kernel32.TerminateJobObject(ctypes.c_void_p(h_job), 1)
        kernel32.CloseHandle(ctypes.c_void_p(h_job))
    except Exception:
        pass


def _terminate_process_tree(
    proc: subprocess.Popen, grace_sec: float = 0.8, win_job_handle: int | None = None
) -> None:
    """Terminate subprocess and its entire child process tree with force-kill escalation."""
    pid = proc.pid
    if os.name == "nt":
        # 1) 优先通过进程组发送 CTRL_BREAK_EVENT 给整棵树做优雅退出尝试
        if proc.poll() is None:
            try:
                proc.send_signal(signal.CTRL_BREAK_EVENT)
            except Exception:
                pass
            deadline = time.monotonic() + grace_sec
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    break
                time.sleep(0.05)

        # 2) 先按树强杀 taskkill /T /F（必须在父进程或 Job 关闭前执行），再通过 JobObject 保底灭绝所有子孙进程
        try:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True,
                timeout=8,
            )
        except Exception:
            pass
        if win_job_handle:
            _close_win_job_object(win_job_handle, terminate=True)
        if proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass
        try:
            proc.wait(timeout=5)
        except Exception:
            pass
    else:
        if proc.poll() is None:
            try:
                os.killpg(os.getpgid(pid), signal.SIGTERM)
            except Exception:
                try:
                    proc.terminate()
                except Exception:
                    pass
            deadline = time.monotonic() + grace_sec
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    return
                time.sleep(0.05)
        try:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        try:
            proc.wait(timeout=5)
        except Exception:
            pass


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
    status: str = "queued"  # queued | running | succeeded | failed | cancelled
    stage: str = "queued"
    progress: int = 0
    message: str = "任务已入队，等待 GPU 空闲"
    catalog_version: str | None = None
    published_asset_id: str | None = None
    error: str | None = None
    created_at: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    updated_at: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    finished_at: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def validate_video_file(video_path: Path) -> str:
    """Validate uploaded video file size and header without loading the whole file into memory."""
    if not video_path.is_file():
        raise PackageInvalidError("视频文件不存在，请重新上传")
    size = video_path.stat().st_size
    if size <= 0:
        raise PackageInvalidError("视频内容为空，请上传有效 MP4/MOV/WebM 环拍视频")
    if size > MAX_VIDEO_UPLOAD_BYTES:
        raise PackageInvalidError(f"视频过大，最大支持 {MAX_VIDEO_UPLOAD_BYTES // (1024 * 1024)} MB")
    with video_path.open("rb") as f:
        head = f.read(32)
    return _detect_video_ext(head)


def _detect_video_ext(head: bytes) -> str:
    if len(head) >= 12 and head[4:8] == b"ftyp":
        return ".mp4"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return ".webm"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"AVI ":
        return ".avi"
    raise PackageInvalidError("不支持的视频格式，请上传 MP4 / MOV / WebM / AVI 视频文件")


def validate_video_bytes(video_bytes: bytes) -> str:
    """Validate uploaded video header (MP4/MOV/WebM/MKV/AVI) and return canonical extension."""
    if not video_bytes:
        raise PackageInvalidError("视频内容为空，请上传有效 MP4/MOV/WebM 环拍视频")
    if len(video_bytes) > MAX_VIDEO_UPLOAD_BYTES:
        raise PackageInvalidError(f"视频过大，最大支持 {MAX_VIDEO_UPLOAD_BYTES // (1024 * 1024)} MB")
    return _detect_video_ext(video_bytes[:32])


def _pick_ascii_workdir(job_id: str, cfg: ReconstructConfig, fallback_dir: Path) -> Path:
    """Return a pure-ASCII working directory (required by C++ OpenCV & pycolmap on Windows)."""
    if cfg.ascii_work_root and cfg.ascii_work_root.isascii():
        p = (Path(cfg.ascii_work_root) / job_id).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p
    p = (fallback_dir / "_work").resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


class ReconstructJobManager:
    """Thread-safe single-GPU-queue orchestrator for video -> 2DGS -> try-on publishing."""

    def __init__(
        self,
        db_path: Path,
        assets_root: Path,
        jobs_root: Path,
        runner: Callable[[ReconstructJob, Path, Callable[[str, int, str], None]], bytes] | None = None,
        config: ReconstructConfig | None = None,
        publish_fn: Callable[..., dict] | None = None,
    ) -> None:
        self._db_path = Path(db_path)
        self._assets_root = Path(assets_root)
        self._jobs_root = Path(jobs_root)
        self._jobs_root.mkdir(parents=True, exist_ok=True)
        self._config = config or ReconstructConfig.from_env(self._jobs_root)
        self._custom_runner = runner is not None
        self._runner = runner or self._default_gpu_runner
        self._publish_fn = publish_fn or publish_uploaded_asset
        self._lock = threading.RLock()
        self._queue: queue.Queue[tuple[str, Path]] = queue.Queue()
        self._jobs: dict[str, ReconstructJob] = {}
        self._body_sources: dict[str, Path] = {}
        self._cancel_flags: set[str] = set()
        self._procs: dict[str, subprocess.Popen] = {}
        self._win_jobs: dict[str, int] = {}
        self._load_existing_jobs()
        self.purge_expired_videos()
        self._worker = threading.Thread(target=self._worker_loop, name="ootd-2dgs-worker", daemon=True)
        self._worker.start()

    def _worker_loop(self) -> None:
        while True:
            job_id, video_path = self._queue.get()
            try:
                with self._lock:
                    queued_job = self._jobs.get(job_id)
                    skip = (
                        queued_job is not None
                        and (queued_job.status == "cancelled" or job_id in self._cancel_flags)
                    )
                if not skip:
                    self._run_job(job_id, video_path)
            finally:
                self._queue.task_done()

    def _load_existing_jobs(self) -> None:
        known_fields = set(ReconstructJob.__dataclass_fields__.keys())
        for meta_file in sorted(self._jobs_root.glob("*/job.json")):
            try:
                raw = json.loads(meta_file.read_text(encoding="utf-8"))
                filtered = {k: v for k, v in raw.items() if k in known_fields}
                job = ReconstructJob(**filtered)
                if job.status in ("queued", "running"):
                    job.status = "failed"
                    job.stage = "failed"
                    job.error = "服务重启，重建任务已中断"
                    job.message = job.error
                    job.finished_at = job.finished_at or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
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
            if job is None or job.status in ("cancelled", "succeeded", "failed"):
                return
            if job.stage == "cancelling":
                return
            job.stage = stage
            job.progress = max(job.progress, min(94, int(progress)))
            job.message = message
            self._persist_job(job)

    def _resolve_person_body_asset(self, person_id: str, explicit_body: Path | None) -> tuple[Path | None, Path | None]:
        """Resolve person's published body GLB and optional inner garment without cross-person fallback."""
        if explicit_body is not None:
            resolved = Path(explicit_body).resolve()
            if not resolved.is_file():
                raise PackageInvalidError(f"显式指定的人台身体资产不存在：{explicit_body}")
            return resolved, None

        conn = db.connect(self._db_path)
        try:
            ver = db.get_current_version(conn, person_id)
            if ver is None:
                return None, None
            rows = db.get_assets(conn, person_id, ver["catalog_version"])
            person_glb: Path | None = None
            inner_glb: Path | None = None
            for r in rows:
                if r["asset_type"] == "person":
                    cand = Path(ver["storage_dir"]) / r["relative_file"]
                    if cand.is_file():
                        person_glb = cand
                elif r["slot"] == "inner_top" and inner_glb is None:
                    cand = Path(ver["storage_dir"]) / r["relative_file"]
                    if cand.is_file():
                        inner_glb = cand
            return person_glb, inner_glb
        finally:
            conn.close()

    def _delete_raw_video(self, job_id: str) -> None:
        jdir = self._jobs_root / job_id
        if not jdir.is_dir():
            return
        for f in jdir.glob("input.*"):
            try:
                f.unlink(missing_ok=True)
            except OSError:
                pass

    def purge_expired_videos(self, now_ts: float | None = None) -> int:
        """Delete raw acquisition videos for terminal jobs whose retention TTL has expired."""
        ttl = self._config.raw_video_ttl_seconds
        now = time.time() if now_ts is None else float(now_ts)
        removed = 0
        with self._lock:
            jobs_snapshot = list(self._jobs.values())
        for job in jobs_snapshot:
            if job.status not in ("succeeded", "failed", "cancelled"):
                continue
            jdir = self._jobs_root / job.job_id
            for vf in jdir.glob("input.*"):
                if not vf.is_file():
                    continue
                if ttl <= 0:
                    should_delete = True
                else:
                    age = now - vf.stat().st_mtime
                    should_delete = age >= ttl
                if should_delete:
                    try:
                        vf.unlink(missing_ok=True)
                        removed += 1
                    except OSError:
                        pass
        return removed

    def submit_job(
        self,
        *,
        video_bytes: bytes | None = None,
        video_file: Path | None = None,
        mode: str,
        person_id: str,
        display_name: str,
        slot: str = "outerwear",
        tags: list[str] | None = None,
        asset_id: str | None = None,
        fast: bool = False,
        body_glb_path: Path | None = None,
    ) -> dict:
        if mode not in ALLOWED_RECON_MODES:
            raise PackageInvalidError(f"不支持的重建模式：{mode}（仅支持 garment / head）")
        pid = _ensure_safe_id(person_id, "person_id")
        clean_name = (display_name or "").strip()
        if not clean_name:
            raise PackageInvalidError("display_name 不能为空")

        if mode == "garment":
            if slot not in SUPPORTED_GARMENT_RECON_SLOTS:
                raise PackageInvalidError(
                    f"暂不支持对下装或非上身槽位（{slot}）执行自动 2DGS 视频重建，当前仅支持 inner_top / outerwear"
                )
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

        if video_file is not None:
            ext = validate_video_file(Path(video_file))
        elif video_bytes is not None:
            ext = validate_video_bytes(video_bytes)
        else:
            raise PackageInvalidError("缺少环拍视频内容")

        # 严格校验目标人物已存在身体资产（禁止 person-002 等新人物静默回退 person-001）
        person_body, _ = self._resolve_person_body_asset(pid, body_glb_path)
        if person_body is None:
            if mode == "garment":
                raise PackageInvalidError(f"人物 {pid} 尚未初始化或缺少人台身体资产，请先上传人台或导入基础目录")
            raise PackageInvalidError(
                f"人物 {pid} 缺少对应人台身体资产，禁止跨人物回退到 person-001；请先导入身体模型或显式提供 body_glb_path"
            )

        # 真实 GPU 管线提前检查 GPU 与 2DGS 根目录，缺少则直接报错拒绝入队
        if not self._custom_runner:
            ok_gpu, gpu_msg = check_gpu_environment(self._config)
            if not ok_gpu:
                raise GpuUnavailableError(gpu_msg)

        self.purge_expired_videos()

        job_id = f"recon-{time.strftime('%Y%m%d%H%M%S', time.gmtime())}-{secrets.token_hex(3)}"
        job_dir = self._jobs_root / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        video_path = job_dir / f"input{ext}"
        if video_file is not None:
            shutil.move(str(video_file), str(video_path))
        else:
            assert video_bytes is not None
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
            if body_glb_path is not None:
                self._body_sources[job_id] = Path(body_glb_path).resolve()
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
            return [j.to_dict() for j in items[: max(1, limit)]]

    def cancel_job(self, job_id: str) -> dict | None:
        """Atomically cancel a queued/running job or reject with CancelConflictError if publishing."""
        proc: subprocess.Popen | None = None
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            if job.status in ("succeeded", "failed", "cancelled"):
                return job.to_dict()
            if job.status == "running" and job.stage == "publishing":
                raise CancelConflictError("任务已进入原子发布阶段，无法取消")

            self._cancel_flags.add(job_id)
            proc = self._procs.get(job_id)
            win_job = self._win_jobs.get(job_id)
            if job.status == "queued":
                job.status = "cancelled"
                job.stage = "cancelled"
                job.progress = 0
                job.error = "用户取消"
                job.message = "任务在排队阶段已取消"
                job.finished_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                self._persist_job(job)
                self._delete_raw_video(job_id)
                return job.to_dict()

            job.stage = "cancelling"
            job.message = "正在终止重建子进程树并清理临时文件…"
            self._persist_job(job)

        if proc is not None:
            _terminate_process_tree(proc, win_job_handle=win_job)

        with self._lock:
            job = self._jobs.get(job_id)
            return job.to_dict() if job is not None else None

    def _cleanup_work_dir(self, job_id: str) -> None:
        """Remove temporary ASCII work directory after job ends (succeeded, failed, or cancelled)."""
        if os.environ.get("OOTD_RECON_KEEP_WORK_DIR", "").strip() == "1":
            return
        try:
            work_dir = _pick_ascii_workdir(job_id, self._config, self._jobs_root / job_id)
            if work_dir.is_dir():
                shutil.rmtree(work_dir, ignore_errors=True)
        except Exception:
            pass

    def _register_proc(self, job_id: str, proc: subprocess.Popen, win_job: int | None = None) -> None:
        with self._lock:
            self._procs[job_id] = proc
            if win_job is not None:
                self._win_jobs[job_id] = win_job
            cancelled = job_id in self._cancel_flags
        if cancelled:
            _terminate_process_tree(proc, win_job_handle=win_job)

    def _unregister_proc(self, job_id: str) -> None:
        with self._lock:
            self._procs.pop(job_id, None)
            win_job = self._win_jobs.pop(job_id, None)
        if win_job is not None:
            _close_win_job_object(win_job, terminate=False)

    def _is_cancelled(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            return (job_id in self._cancel_flags) or (job is not None and job.status == "cancelled")

    def _run_job(self, job_id: str, video_path: Path) -> None:
        with self._lock:
            job = self._jobs[job_id]
            if job_id in self._cancel_flags or job.status == "cancelled":
                job.status = "cancelled"
                job.stage = "cancelled"
                job.finished_at = job.finished_at or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                self._persist_job(job)
                self._delete_raw_video(job_id)
                return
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

            # 原子切换：取消检查与进入 publishing 阶段必须在同一把锁内完成，避免前端取消成功但服务端发布
            with self._lock:
                if job_id in self._cancel_flags or job.status == "cancelled":
                    raise _JobCancelled(job_id)
                job.stage = "publishing"
                job.progress = 95
                job.message = "正在校验并原子发布资产到试穿衣橱"
                self._persist_job(job)

            asset_type = "person" if job.mode == "head" else "garment"
            conn = db.connect(self._db_path)
            try:
                pub_meta = self._publish_fn(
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
                job.finished_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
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
                job.finished_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                self._persist_job(job)
            if cancelled:
                self._delete_raw_video(job_id)
        finally:
            self._unregister_proc(job_id)
            self._cleanup_work_dir(job_id)
            self.purge_expired_videos()

    def _stream_command(
        self,
        cmd: list[str],
        env: dict[str, str],
        cwd: Path,
        log_path: Path,
        on_progress: Callable[[str, int, str], None],
        job_id: str | None = None,
    ) -> None:
        popen_kwargs: dict = {
            "cwd": str(cwd),
            "env": env,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            popen_kwargs["start_new_session"] = True

        proc = subprocess.Popen(cmd, **popen_kwargs)
        win_job = _create_win_job_object(proc)
        if job_id is not None:
            self._register_proc(job_id, proc, win_job=win_job)
        else:
            if win_job is not None:
                atexit.register(_close_win_job_object, win_job, False)
        lines: list[str] = []
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                lines.append(line)
                for token, st, pct, msg in _STAGE_PROGRESS:
                    if token in line:
                        on_progress(st, pct, msg)
                        break
                if job_id is not None and self._is_cancelled(job_id):
                    _terminate_process_tree(proc, win_job_handle=win_job)
                    break
            rc = proc.wait()
        finally:
            if job_id is not None:
                self._unregister_proc(job_id)
        log_path.write_text("".join(lines), encoding="utf-8")
        if job_id is not None and self._is_cancelled(job_id):
            raise _JobCancelled(job_id)
        if rc != 0:
            tail = "".join(lines[-15:]).strip()
            raise RuntimeError(f"重建脚本退出码 {rc}：{tail[-400:]}")

    def _default_gpu_runner(
        self,
        job: ReconstructJob,
        video_path: Path,
        on_progress: Callable[[str, int, str], None],
    ) -> bytes:
        python_exe = self._config.python_exe
        env = self._config.build_subprocess_env()
        work_dir = _pick_ascii_workdir(job.job_id, self._config, self._jobs_root / job.job_id)
        local_video = work_dir / f"input{video_path.suffix}"
        shutil.copy2(video_path, local_video)

        recon_out = work_dir / "recon_out"
        recon_out.mkdir(parents=True, exist_ok=True)
        final_glb = work_dir / f"fitted_{job.asset_id}.glb"

        with self._lock:
            explicit_body = self._body_sources.get(job.job_id)
        person_glb_src, inner_glb_src = self._resolve_person_body_asset(job.person_id, explicit_body)
        if person_glb_src is None or not person_glb_src.is_file():
            raise FileNotFoundError(f"找不到人物 {job.person_id} 对应的站姿身体资产，拒绝跨人物回退")

        local_person = work_dir / "ref_person.glb"
        shutil.copy2(person_glb_src, local_person)

        if job.mode == "garment":
            if job.slot not in SUPPORTED_GARMENT_RECON_SLOTS:
                raise PackageInvalidError(f"不支持的视频重建衣物槽位：{job.slot}")
            cmd = [
                python_exe,
                str(_RECON_DIR / "reconstruct_garment_v9.py"),
                "--video",
                str(local_video),
                "--output-dir",
                str(recon_out),
                "--garment-part",
                "upper",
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
                job.slot,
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
