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
REPO_ROOT = HERE.parent
SERVER_DIR = REPO_ROOT / "server"
for _p in (str(HERE), str(SERVER_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from asset_validation import (  # noqa: E402
    _check_garment_body_clearance,
    _inspect_glb_container,
    _load_glb,
    inspect_head_and_fused_pair,
)
from audit_seam_color import audit  # noqa: E402
from mesh_weld import gather_glb_mesh, seam_report  # noqa: E402


def check_package(
    pkg: Path,
    color_limit: float = 12.0,
    head_scan: Path | None = None,
) -> dict:
    glbs = sorted(pkg.glob("*.glb"))
    body_glb = next((g for g in glbs if g.stem.startswith("person")), None)
    body_mesh = None
    if body_glb is not None:
        body_mesh, _ = _load_glb(body_glb)

    rows = []
    for glb in glbs:
        V, F = gather_glb_mesh(glb)
        geo = seam_report(V, F)
        col = audit(glb, limit=color_limit)
        container, c_errs, _ = _inspect_glb_container(glb)
        clearance = None
        if body_mesh is not None and body_glb is not None and glb != body_glb:
            gmesh, g_err = _load_glb(glb)
            if gmesh is not None and g_err is None:
                clearance = _check_garment_body_clearance(body_mesh, gmesh)
        rows.append(
            dict(
                asset=glb.stem,
                boundary_loops=geo["boundary_loops"],
                welded_boundary_loops=geo["welded_boundary_loops"],
                nonmanifold_edges=geo["nonmanifold_edges"],
                degenerate_faces=geo["degenerate_faces"],
                isolated_vertices=geo["isolated_vertices"],
                is_watertight=geo["is_watertight"],
                gltf_split_verts=geo["unwelded_pairs"],
                forbidden_extensions=container["forbidden_extensions"],
                container_errors=c_errs,
                color_delta_max=col["delta_max"],
                color_offenders=col["offenders"],
                color_passed=col["passed"],
                fit_clearance=clearance,
            )
        )

    head_vs_fused = None
    if head_scan is not None and body_glb is not None:
        head_vs_fused = inspect_head_and_fused_pair(head_scan, body_glb)
        head_col = audit(head_scan, limit=color_limit)
        fused_col = audit(body_glb, limit=color_limit)
        head_vs_fused["head_scan"]["color_delta_max"] = head_col["delta_max"]
        head_vs_fused["fused_person"]["color_delta_max"] = fused_col["delta_max"]

    topo_failed = [
        r["asset"]
        for r in rows
        if r["nonmanifold_edges"] > 0 or r["degenerate_faces"] > 0 or bool(r["container_errors"])
    ]
    color_failed = [r["asset"] for r in rows if not r["color_passed"]]
    return dict(
        package=str(pkg),
        color_limit=color_limit,
        automated_gate_passed=len(topo_failed) == 0,
        manual_visual_acceptance_required=True,
        assets=rows,
        failed=color_failed,
        topology_failed=topo_failed,
        head_scan_vs_fused=head_vs_fused,
    )


def main(argv=None):
    ap = argparse.ArgumentParser(description="包级接缝/拓扑/穿模/色差与头扫融合对比门禁")
    ap.add_argument("package", type=Path)
    ap.add_argument("--color-limit", type=float, default=12.0)
    ap.add_argument("--fail-on-color", action="store_true")
    ap.add_argument("--head-scan", type=Path, default=None, help="可选原始头部扫描 GLB，并排对比头扫与融合人物拓扑")
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args(argv)

    rep = check_package(args.package, args.color_limit, head_scan=args.head_scan)
    print(
        "%-14s %7s %7s %7s %7s %8s %8s %8s"
        % ("asset", "raw_lp", "wld_lp", "nonman", "wt", "dE_max", "clip%", "min_mm")
    )
    for r in rep["assets"]:
        clr = r["fit_clearance"]
        clip_str = f"{clr['clipping_ratio']*100:.1f}%" if clr else "-"
        min_str = f"{clr['min_signed_clearance_mm']:.1f}" if clr else "-"
        print(
            "%-14s %7d %7d %7d %7s %8.2f %8s %8s"
            % (
                r["asset"],
                r["boundary_loops"],
                r["welded_boundary_loops"],
                r["nonmanifold_edges"],
                str(r["is_watertight"]),
                r["color_delta_max"],
                clip_str,
                min_str,
            )
        )
    if rep["head_scan_vs_fused"] is not None:
        hs = rep["head_scan_vs_fused"]["head_scan"]
        fp = rep["head_scan_vs_fused"]["fused_person"]
        print("\n[头扫 vs 头身融合对比]")
        print(
            f"  head_scan:    welded_loops={hs.get('welded_boundary_loops')}, "
            f"nonman={hs.get('nonmanifold_edges')}, watertight={hs.get('is_watertight')}, "
            f"dE_max={hs.get('color_delta_max')}"
        )
        print(
            f"  fused_person: welded_loops={fp.get('welded_boundary_loops')}, "
            f"nonman={fp.get('nonmanifold_edges')}, watertight={fp.get('is_watertight')}, "
            f"dE_max={fp.get('color_delta_max')}"
        )
    print("\n色差未达标：%s" % (", ".join(rep["failed"]) if rep["failed"] else "无"))
    print("拓扑/容器未达标：%s" % (", ".join(rep["topology_failed"]) if rep["topology_failed"] else "无"))
    if args.json:
        args.json.write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.fail_on_color and rep["failed"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())