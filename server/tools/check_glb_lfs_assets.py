"""Lightweight preflight checker for Git LFS GLB binary assets (V2.3 A1).

Verifies that required GLB assets exist, are NOT Git LFS pointer text files,
have valid glTF v2 binary headers (magic ``glTF``, version ``2``), and have
declared header lengths equal to actual file sizes on disk.
"""

from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path
from typing import Iterable

REPO_DIR = Path(__file__).resolve().parents[2]
LFS_POINTER_PREFIX = b"version https://git-lfs"
GLB_MAGIC = b"glTF"

DEFAULT_DIRS: tuple[str, ...] = (
    "shared-models/fullbody-2dgs-v5-ecommerce-8sku",
    "shared-models/body-presets",
    "shared-models/fullbody-2dgs-v5-final",
)


def check_glb_file(path: Path, *, repo_root: Path = REPO_DIR) -> str | None:
    """Return an error description if invalid, or ``None`` if valid glTF 2.0 GLB."""
    try:
        rel = path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        rel = path.as_posix()

    if not path.is_file():
        return f"MISSING: {rel} 不存在（请确认仓库完整或运行 git lfs pull）"

    actual_size = path.stat().st_size
    if actual_size < 12:
        return f"TRUNCATED: {rel} 仅 {actual_size} 字节（小于 12 字节 GLB 头，请执行 git lfs pull）"

    with path.open("rb") as f:
        header = f.read(32)

    if header.startswith(LFS_POINTER_PREFIX):
        return f"LFS_POINTER: {rel} 为 Git LFS 指针文本（请在本地/CI 启用 lfs: true 并执行 git lfs pull）"

    magic, version, declared_len = struct.unpack_from("<4sII", header, 0)
    if magic != GLB_MAGIC:
        return f"BAD_MAGIC: {rel} 文件头非 glTF（实测 {magic!r}，可能损坏或未拉取 LFS）"
    if version != 2:
        return f"BAD_VERSION: {rel} glTF 版本非 2（实测 {version}）"
    if declared_len != actual_size:
        return (
            f"SIZE_MISMATCH: {rel} 头部声明长度 {declared_len} 字节 != 实际大小 {actual_size} 字节"
            f"（文件截断或追加脏数据，请重新 git lfs pull）"
        )
    return None


def collect_glb_paths(dirs: Iterable[Path]) -> list[Path]:
    found: list[Path] = []
    for d in dirs:
        if not d.is_dir():
            found.append(d)
            continue
        glbs = sorted(d.glob("*.glb"))
        if not glbs:
            found.append(d / "__missing__.glb")
        else:
            found.extend(glbs)
    return found


def validate_directories(dir_paths: Iterable[Path], *, repo_root: Path = REPO_DIR) -> tuple[int, list[str]]:
    errors: list[str] = []
    checked = 0
    for d in dir_paths:
        if not d.is_dir():
            try:
                rel = d.resolve().relative_to(repo_root.resolve()).as_posix()
            except ValueError:
                rel = d.as_posix()
            errors.append(f"MISSING_DIR: 目录不存在：{rel}（请运行 git lfs pull 或检查分支）")
            continue
        glbs = sorted(d.glob("*.glb"))
        if not glbs:
            try:
                rel = d.resolve().relative_to(repo_root.resolve()).as_posix()
            except ValueError:
                rel = d.as_posix()
            errors.append(f"EMPTY_DIR: 目录内未找到 .glb 文件：{rel}")
            continue
        for g in glbs:
            checked += 1
            err = check_glb_file(g, repo_root=repo_root)
            if err:
                errors.append(err)
    return checked, errors


def main() -> int:
    parser = argparse.ArgumentParser(description="检查仓库 GLB 二进制资产是否已真实拉取且结构完整（V2.3 A1）")
    parser.add_argument(
        "dirs",
        nargs="*",
        help="要检查的目录（相对仓库根或绝对路径）；默认检查 8sku、body-presets、v5-final",
    )
    args = parser.parse_args()
    targets = [
        Path(p) if Path(p).is_absolute() else (REPO_DIR / p)
        for p in (args.dirs if args.dirs else DEFAULT_DIRS)
    ]
    checked, errors = validate_directories(targets, repo_root=REPO_DIR)
    if errors:
        print(f"[GLB-PREFLIGHT-FAIL] checked={checked} errors={len(errors)}", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        print("修复建议：确认 GitHub Actions actions/checkout 设置 `lfs: true`，或在本地执行 `git lfs install && git lfs pull`。", file=sys.stderr)
        return 1
    print(f"[GLB-PREFLIGHT-OK] checked={checked} errors=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
