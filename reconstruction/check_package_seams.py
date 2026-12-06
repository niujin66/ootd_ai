# -*- coding: utf-8 -*-
"""包级接缝门禁：一次扫描整个资产包，输出接缝诊断 + 色差审计。

用法：
  python reconstruction/check_package_seams.py <包目录> [--color-limit 12] [--json out.json]
  python reconstruction/check_package_seams.py <包目录> --fail-on-color   # CI 用，超阈值即 exit 1

判据：
  * 几何：打印边界环数与 glTF 拆顶点数（诊断）；
  * 贴图：UV 接缝两侧 ΔE76 最大值 > --color-limit 视为可见色差（>0 个 offender 即 fail，
    需配 --fail-on-color）。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from mesh_weld import gather_glb_mesh, seam_report  # noqa: E402
from audit_seam_color import audit  # noqa: E402


def check_package(pkg: Path, color_limit: float = 12.0) -> dict:
    rows = []
    for glb in sorted(pkg.glob("*.glb")):
        V, F = gather_glb_mesh(glb)
        geo = seam_report(V, F)
        col = audit(glb, limit=color_limit)
        rows.append(dict(
            asset=glb.stem,
            boundary_loops=geo["boundary_loops"],
            gltf_split_verts=geo["unwelded_pairs"],
            color_delta_max=col["delta_max"],
            color_offenders=col["offenders"],
            color_passed=col["passed"],
        ))
    return dict(package=str(pkg), color_limit=color_limit,
                assets=rows,
                failed=[r["asset"] for r in rows if not r["color_passed"]])


def main(argv=None):
    ap = argparse.ArgumentParser(description="包级接缝/色差门禁")
    ap.add_argument("package", type=Path)
    ap.add_argument("--color-limit", type=float, default=12.0)
    ap.add_argument("--fail-on-color", action="store_true")
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args(argv)

    rep = check_package(args.package, args.color_limit)
    print("%-14s %8s %10s %10s %8s" % ("asset", "loops", "split_verts", "dE_max", "offenders"))
    for r in rep["assets"]:
        print("%-14s %8d %10d %10.2f %8d" % (
            r["asset"], r["boundary_loops"], r["gltf_split_verts"],
            r["color_delta_max"], r["color_offenders"]))
    print("\n色差未达标：%s" % (", ".join(rep["failed"]) if rep["failed"] else "无"))
    if args.json:
        args.json.write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.fail_on_color and rep["failed"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())