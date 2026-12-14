# -*- coding: utf-8 -*-
"""Inspect local cache status and download third-party pretrained weights for 2DGS / person002.

Keeps multi-GB open-source weights (SegFormer, Depth-Anything-V2, SuperPoint-LightGlue, PIXIE/SMPL-X)
outside Git history while letting any teammate bootstrap a local GPU workstation in one command.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

HF_MODELS = [
    {
        "name": "SegFormer Clothes Segmentation",
        "repo_id": "mattmdjaga/segformer_b2_clothes",
        "purpose": "前景人体/衣物精细语义分割（避免地板与人体肢体误融入衣物掩码）",
        "loader": "segformer",
    },
    {
        "name": "Depth-Anything-V2 Base",
        "repo_id": "depth-anything/Depth-Anything-V2-Base-hf",
        "purpose": "单目深度/视差先验，辅助 2DGS 薄褶皱与深度边缘收敛",
        "loader": "depth",
    },
    {
        "name": "SuperPoint + LightGlue",
        "repo_id": "ETH-CVG/lightglue_superpoint",
        "purpose": "无纹理/纯色织物前景特征提取与匹配（SfM 位姿恢复）",
        "loader": "transformers_auto",
    },
]

MANUAL_WEIGHTS = [
    {
        "name": "PIXIE / SMPL-X 预训练权重包",
        "default_rel_or_env": ("OOTD_PIXIE_TAR", str(Path(__file__).resolve().parent.parent / "weights" / "pixie" / "pixie_model.tar")),
        "purpose": "person-002 参数化体型重建（需作者授权站点手动下载并放置本地）",
        "docs": "https://pixie.is.tue.mpg.de/ （下载后放至 weights/pixie/ 并设置 OOTD_PIXIE_TAR）",
    },
]


def _check_hf_cached(cache_dir: Path, repo_id: str) -> bool:
    slug = "models--" + repo_id.replace("/", "--")
    snap_dir = cache_dir / "hub" / slug / "snapshots"
    if not snap_dir.is_dir():
        snap_dir = cache_dir / slug / "snapshots"
    if not snap_dir.is_dir():
        return False
    return any(p.is_dir() and any(p.iterdir()) for p in snap_dir.iterdir())


def _download_hf_model(entry: dict, cache_dir: Path) -> None:
    import transformers

    repo_id = entry["repo_id"]
    loader = entry["loader"]
    cache_dir.mkdir(parents=True, exist_ok=True)
    os.environ["HF_HOME"] = str(cache_dir)

    print(f"[Download] 拉取 {entry['name']} ({repo_id}) -> {cache_dir} ...", flush=True)
    if loader == "segformer":
        transformers.AutoImageProcessor.from_pretrained(repo_id, cache_dir=str(cache_dir))
        transformers.SegformerForSemanticSegmentation.from_pretrained(repo_id, cache_dir=str(cache_dir))
    elif loader == "depth":
        transformers.AutoImageProcessor.from_pretrained(repo_id, cache_dir=str(cache_dir))
        transformers.AutoModelForDepthEstimation.from_pretrained(repo_id, cache_dir=str(cache_dir))
    else:
        try:
            transformers.AutoImageProcessor.from_pretrained(repo_id, cache_dir=str(cache_dir))
            transformers.AutoModelForKeypointMatching.from_pretrained(repo_id, cache_dir=str(cache_dir))
        except Exception:
            from huggingface_hub import snapshot_download

            snapshot_download(repo_id=repo_id, cache_dir=str(cache_dir))
    print(f"[OK] {repo_id} 已就绪。", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="检查并下载 2DGS / person-002 所需第三方开源预训练权重")
    parser.add_argument(
        "--hf-cache",
        type=Path,
        default=Path(os.environ.get("HF_HOME") or (Path(__file__).resolve().parent.parent / "weights" / ".hf-cache")),
        help="HuggingFace 缓存目录（默认读取 HF_HOME 或 weights/.hf-cache）",
    )
    parser.add_argument(
        "--torch-cache",
        type=Path,
        default=Path(os.environ.get("TORCH_HOME") or (Path(__file__).resolve().parent.parent / "weights" / ".torch-cache")),
        help="PyTorch Hub 缓存目录（默认读取 TORCH_HOME 或 weights/.torch-cache）",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="仅检查本地缓存状态并输出权重清单，不发起联网下载",
    )
    args = parser.parse_args(argv)

    print("=== OOTD AI 第三方开源预训练权重清单 ===", flush=True)
    print(f"HF_HOME    : {args.hf_cache}", flush=True)
    print(f"TORCH_HOME : {args.torch_cache}", flush=True)
    print("", flush=True)

    missing_hf: list[dict] = []
    for item in HF_MODELS:
        cached = _check_hf_cached(args.hf_cache, item["repo_id"])
        status = "CACHED" if cached else "MISSING"
        print(f"  [{status:7s}] {item['repo_id']} — {item['purpose']}", flush=True)
        if not cached:
            missing_hf.append(item)

    print("", flush=True)
    for item in MANUAL_WEIGHTS:
        env_key, fallback = item["default_rel_or_env"]
        target = Path(os.environ.get(env_key, fallback))
        status = "FOUND" if target.is_file() else "MANUAL"
        print(f"  [{status:7s}] {item['name']} ({target}) — {item['purpose']}", flush=True)
        if not target.is_file():
            print(f"            指引: {item['docs']}", flush=True)

    if args.dry_run:
        print("\n[--dry-run] 仅检查清单完成，未执行联网下载。", flush=True)
        return 0

    if not missing_hf:
        print("\n全部 HuggingFace 预训练权重均已本地缓存，无需重复下载。", flush=True)
        return 0

    for item in missing_hf:
        _download_hf_model(item, args.hf_cache)
    print("\n全部开源预训练权重同步完成。", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
