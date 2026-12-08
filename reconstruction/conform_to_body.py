# -*- coding: utf-8 -*-
"""把衣物顶点按人体多分支解剖剖面与有符号表面场约束到目标间隙带 [min_gap, max_gap]。

P0-1 修复点：
  1. 修复原第 74 行 ``target = min(max(best + MIN_GAP, MIN_GAP), best + MAX_GAP)``
     导致的 ``MAX_GAP`` 恒等失效问题（区间内保留原半径，低于下界推至 ``min_gap``，高于上界拉回 ``max_gap``）；
  2. 区分近侧命中与远侧命中（取从所属分支轴心向外穿出的最近体表，绝不跨过空隙瞬移到人体另一侧）；
  3. 对左右腿、裆部分叉、腋下、手臂、肩顶采用分区中心轴 + 有符号表面场；
  4. 导出后自动剥离禁用 glTF 扩展并输出穿模率统计 JSON。

用法：
  python reconstruction/conform_to_body.py <garment.glb> <person.glb> <out.glb> <slot> [--min-gap M] [--max-gap M]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

import numpy as np

RECON_DIR = Path(__file__).resolve().parent
if str(RECON_DIR) not in sys.path:
    sys.path.insert(0, str(RECON_DIR))

from garment_pipeline_core import (  # noqa: E402
    SLOT_GAP_BANDS,
    conform_garment_to_body,
    load_single_mesh_yup,
    strip_glb_in_place,
)


def conform_file(
    garment_path: Path,
    person_path: Path,
    out_path: Path,
    slot: str,
    min_gap: float | None = None,
    max_gap: float | None = None,
) -> dict[str, Any]:
    if slot not in SLOT_GAP_BANDS:
        raise ValueError(f"不支持的服装槽位：{slot}")
    person_mesh = load_single_mesh_yup(person_path)
    garment_mesh = load_single_mesh_yup(garment_path)

    v_out, stats = conform_garment_to_body(
        np.asarray(garment_mesh.vertices, dtype=np.float64),
        np.asarray(garment_mesh.faces, dtype=np.int64),
        person_mesh,
        slot=slot,
        min_gap=min_gap,
        max_gap=max_gap,
    )
    res_mesh = garment_mesh.copy()
    res_mesh.vertices = v_out
    out_path.parent.mkdir(parents=True, exist_ok=True)
    res_mesh.export(str(out_path))
    strip_glb_in_place(out_path)

    stats["garment"] = garment_path.name
    stats["size_bytes"] = out_path.stat().st_size
    return stats


def main(argv: list[str] | None = None) -> int:
    raw_argv = argv if argv is not None else (
        sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    )
    ap = argparse.ArgumentParser(description="将衣物网格按多分支人体剖面重定位至 [min_gap, max_gap] 安全间隙带")
    ap.add_argument("garment", type=Path)
    ap.add_argument("person", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("slot", choices=("inner_top", "outerwear", "bottom"))
    ap.add_argument("--min-gap", type=float, default=None)
    ap.add_argument("--max-gap", type=float, default=None)
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args(raw_argv)

    rep = conform_file(
        garment_path=args.garment,
        person_path=args.person,
        out_path=args.out,
        slot=args.slot,
        min_gap=args.min_gap,
        max_gap=args.max_gap,
    )
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
