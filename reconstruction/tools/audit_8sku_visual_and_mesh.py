"""V2.3 B1: 8-SKU mesh topology, material/texture, and body-poking-through-bottom audit.

Inspects all 8 SKUs in ``shared-models/fullbody-2dgs-v5-ecommerce-8sku/`` (strictly
read-only) plus ``preset-S/M/L.glb`` and quantifies:
- Topology: verts, faces, degenerate faces, duplicate edges / non-manifold edges, boundary edges.
- Materials: baseColor texture, normal texture, roughness/metalness factors, UV bounds.
- Case 06 white-patch root-cause check: measures **both** garment-vs-body AND
  **body-legs-outside-bottom** across S/M/L to detect white baked body pants poking
  through blue denim ``bottom-002`` / cargo ``bottom-001``.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

REPO_DIR = Path(__file__).resolve().parents[2]
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from reconstruction.garment_adaptation import adapt_garment_glb  # noqa: E402
from reconstruction.garment_adaptation.collision import _NearestNeighborIndex, _outer_surface_mask, _signed_distance_and_normals  # noqa: E402
from reconstruction.garment_adaptation.pipeline import _acc_layout, _parse_glb, _read_indices, _read_vec3  # noqa: E402
from reconstruction.garment_adaptation.smoothing import build_position_weld_groups, compute_welded_normals  # noqa: E402

GARMENTS_DIR = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"
PRESETS_DIR = REPO_DIR / "shared-models" / "body-presets"
CATALOG_SPEC = REPO_DIR / "docs" / "v2-ecommerce" / "catalog-v2-8products.json"
PRESETS_SPEC = REPO_DIR / "docs" / "v2-ecommerce" / "body-presets-v2.json"
OUT_DIR = REPO_DIR / "outputs" / "v23-acceptance" / "stage2-audit"


def _load_mesh_full(raw: bytes) -> tuple[dict[str, Any], np.ndarray, np.ndarray, np.ndarray]:
    gltf, bb = _parse_glb(raw)
    ps, ns, fs = [], [], []
    v_off = 0
    for m in gltf.get("meshes") or []:
        for p in m.get("primitives") or []:
            a = p.get("attributes") or {}
            if "POSITION" not in a:
                continue
            pos = _read_vec3(bb, *_acc_layout(gltf, int(a["POSITION"]))[:3]).astype(np.float64)
            faces = _read_indices(gltf, bb, p, len(pos))
            if "NORMAL" in a:
                nrm = _read_vec3(bb, *_acc_layout(gltf, int(a["NORMAL"]))[:3]).astype(np.float64)
                if len(nrm) != len(pos):
                    nrm = compute_welded_normals(pos, faces).astype(np.float64)
            else:
                nrm = compute_welded_normals(pos, faces).astype(np.float64)
            ps.append(pos)
            ns.append(nrm)
            if len(faces):
                fs.append(faces + v_off)
            v_off += len(pos)
    return gltf, np.vstack(ps), np.vstack(ns), np.vstack(fs)


def _topology_stats(pos: np.ndarray, faces: np.ndarray) -> dict[str, Any]:
    # Weld spatially coincident UV-split vertices for true topological edge counts
    quant = np.round(pos * 10000.0).astype(np.int64)
    _, inv = np.unique(quant, axis=0, return_inverse=True)
    wf = inv[faces]

    # Degenerate faces (zero area or repeated welded vertex)
    e1 = pos[faces[:, 1]] - pos[faces[:, 0]]
    e2 = pos[faces[:, 2]] - pos[faces[:, 0]]
    areas = 0.5 * np.linalg.norm(np.cross(e1, e2), axis=1)
    degen = int(np.sum((areas < 1e-10) | (wf[:, 0] == wf[:, 1]) | (wf[:, 1] == wf[:, 2]) | (wf[:, 0] == wf[:, 2])))

    edges: Counter[tuple[int, int]] = Counter()
    for a, b, c in wf:
        if a == b or b == c or a == c:
            continue
        for u, v in ((a, b), (b, c), (c, a)):
            edges[(u, v) if u < v else (v, u)] += 1
    boundary_edges = sum(1 for c in edges.values() if c == 1)
    non_manifold_edges = sum(1 for c in edges.values() if c > 2)
    return {
        "verts": int(len(pos)),
        "faces": int(len(faces)),
        "degenerate_faces": degen,
        "boundary_edges": int(boundary_edges),
        "non_manifold_edges": int(non_manifold_edges),
        "bbox_min": [round(float(x), 4) for x in pos.min(axis=0)],
        "bbox_max": [round(float(x), 4) for x in pos.max(axis=0)],
        "non_finite_verts": int(np.sum(~np.isfinite(pos))),
    }


def _material_stats(gltf: dict[str, Any]) -> list[dict[str, Any]]:
    mats = []
    for m in gltf.get("materials") or []:
        pbr = m.get("pbrMetallicRoughness") or {}
        mats.append(
            {
                "name": m.get("name"),
                "has_base_color_tex": "baseColorTexture" in pbr,
                "has_normal_tex": "normalTexture" in m,
                "has_mr_tex": "metallicRoughnessTexture" in pbr,
                "roughness_factor": pbr.get("roughnessFactor"),
                "metallic_factor": pbr.get("metallicFactor"),
                "double_sided": bool(m.get("doubleSided", False)),
            }
        )
    return mats


def _check_body_leg_protrusion(
    bpts: np.ndarray,
    bnrm: np.ndarray,
    gpts: np.ndarray,
    gnrm: np.ndarray,
) -> dict[str, Any]:
    """Measure how many body vertices inside the pants vertical span sit OUTSIDE the pants.

    Separates designed ankle/shoe zone (y < 0.10m) and lower calf transition (0.10-0.15m)
    from wrapped calf (0.15-0.45m), knee (0.45-0.55m), and thigh (>=0.55m).
    """
    g_ymin = float(gpts[:, 1].min()) + 0.03  # exclude hem edge
    g_ymax = float(gpts[:, 1].max()) - 0.03  # exclude waistband edge
    leg_mask = (bpts[:, 1] >= g_ymin) & (bpts[:, 1] <= g_ymax) & (np.abs(bpts[:, 0]) < 0.25)
    sub_b = bpts[leg_mask]
    if len(sub_b) == 0:
        return {"checked_body_verts": 0, "protruding_gt2mm_count": 0, "protruding_gt2mm_rate": 0.0, "max_protrude_mm": 0.0, "by_band": {}}
    nn = _NearestNeighborIndex(gpts)
    sd, _ = _signed_distance_and_normals(sub_b, nn, gpts, gnrm)
    prot = sd > 0.002
    prot_pts = sub_b[prot]
    y_bands = {}
    for label, lo, hi in (
        ("thigh", 0.55, 1.20),
        ("knee", 0.45, 0.55),
        ("calf", 0.15, 0.45),
        ("lower_calf", 0.10, 0.15),
        ("shoe_ankle", -0.05, 0.10),
    ):
        y_bands[label] = int(np.sum((prot_pts[:, 1] >= lo) & (prot_pts[:, 1] < hi))) if len(prot_pts) else 0
    return {
        "checked_body_verts": int(len(sub_b)),
        "protruding_gt2mm_count": int(prot.sum()),
        "protruding_gt2mm_rate": round(float(prot.sum()) / len(sub_b), 4),
        "max_protrude_mm": round(float(sd.max() * 1000.0), 2) if len(sd) else 0.0,
        "by_band": y_bands,
    }


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="8-SKU topology, material, and 5-band leg protrusion audit")
    parser.add_argument("--output-dir", default=str(OUT_DIR))
    args = parser.parse_args()
    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    catalog = {p["asset_id"]: p for p in json.loads(CATALOG_SPEC.read_text(encoding="utf-8"))["products"]}
    presets = {p["preset_id"]: p for p in json.loads(PRESETS_SPEC.read_text(encoding="utf-8"))["presets"]}

    sku_ids = ["top-001", "top-002", "top-003", "outer-001", "outer-002", "bottom-001", "bottom-002", "bottom-003"]
    sku_rows = []
    for sid in sku_ids:
        raw = (GARMENTS_DIR / f"{sid}.glb").read_bytes()
        gltf, pos, nrm, faces = _load_mesh_full(raw)
        topo = _topology_stats(pos, faces)
        mats = _material_stats(gltf)
        sku_rows.append({"asset_id": sid, "size_bytes": len(raw), "topology": topo, "materials": mats})
        print(
            f"[AUDIT] {sid:11s} verts={topo['verts']:6d} faces={topo['faces']:6d} "
            f"degen={topo['degenerate_faces']:3d} bdry={topo['boundary_edges']:4d} nm={topo['non_manifold_edges']:3d} "
            f"Y=[{topo['bbox_min'][1]:.3f},{topo['bbox_max'][1]:.3f}]"
        )

    print("--- Checking Case 06 / S,M,L body-leg protrusion through bottom-001/002/003 ---")
    leg_checks = []
    for pid, fname in (("preset-s", "preset-S.glb"), ("preset-m", "preset-M.glb"), ("preset-l", "preset-L.glb")):
        braw = (PRESETS_DIR / fname).read_bytes()
        _, bpts, bnrm, _ = _load_mesh_full(braw)
        sz = pid[-1].upper()
        for bid in ("bottom-001", "bottom-002", "bottom-003"):
            graw = (GARMENTS_DIR / f"{bid}.glb").read_bytes()
            g_out, rep = adapt_garment_glb(
                graw, braw, slot="bottom",
                body_measurements=presets[pid], target_size=sz,
                target_size_chart=catalog[bid]["size_chart"][sz],
                reference_size_chart=catalog[bid]["size_chart"]["M"],
                size_chart_all=catalog[bid]["size_chart"],
            )
            _, gpts, gnrm, _ = _load_mesh_full(g_out)
            prot = _check_body_leg_protrusion(bpts, bnrm, gpts, gnrm)
            cf = rep.collision_final
            entry = {
                "preset": pid,
                "bottom_id": bid,
                "size": sz,
                "garment_outer_clip_pct": round(cf.get("outer_surface_visible_clip_rate", 0.0) * 100, 2),
                "garment_all_pen_pct": round(cf.get("all_vertex_penetration_rate", 0.0) * 100, 2),
                "body_prot": prot,
            }
            leg_checks.append(entry)
            print(
                f"[LEGS] {pid} {bid}({sz}) | g_outer_clip={entry['garment_outer_clip_pct']:5.2f}% "
                f"| body_out={prot['protruding_gt2mm_rate']*100:5.2f}% ({prot['protruding_gt2mm_count']} verts) "
                f"max={prot['max_protrude_mm']:5.1f}mm bands={prot['by_band']}"
            )

    report = {"skus": sku_rows, "body_leg_protrusion": leg_checks}
    (out_dir / "8sku_audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    md = [
        "# V2.3.1 八件商品拓扑、材质与下装五分区穿出核验报告",
        "",
        "## 1. 八件原始商品拓扑与材质检查",
        "",
        "| 资产 | 顶点数 | 面数 | 退化面 | 边界边 | 非流形边 | Y 范围 (m) | BaseColor/Normal | Roughness |",
        "| --- | ---: | ---: | ---: | ---: | ---: | :---: | :---: | :---: |",
    ]
    for r in sku_rows:
        t = r["topology"]
        m = r["materials"][0] if r["materials"] else {}
        md.append(
            f"| `{r['asset_id']}` | {t['verts']} | {t['faces']} | {t['degenerate_faces']} | "
            f"{t['boundary_edges']} | {t['non_manifold_edges']} | [{t['bbox_min'][1]:.3f}, {t['bbox_max'][1]:.3f}] | "
            f"{m.get('has_base_color_tex')}/{m.get('has_normal_tex')} | {m.get('roughness_factor')} |"
        )
    md.extend(
        [
            "",
            "## 2. 双向腿部穿出五分区核验（区分鞋踝区与被包裹小腿/膝/大腿）",
            "",
            "| 人台 | 裤装 | 尺码 | 裤→体 外表面穿模 | 体→裤 (>2mm外露) | 最大穿出 (mm) | 分区 (大腿/膝/小腿/踝上/鞋踝) |",
            "| :---: | --- | :---: | ---: | ---: | ---: | :---: |",
        ]
    )
    for lc in leg_checks:
        bp = lc["body_prot"]
        bands = bp.get("by_band") or {}
        md.append(
            f"| `{lc['preset']}` | `{lc['bottom_id']}` | {lc['size']} | {lc['garment_outer_clip_pct']:.2f}% | "
            f"{bp['protruding_gt2mm_rate']*100:.2f}% ({bp['protruding_gt2mm_count']}) | {bp['max_protrude_mm']:.1f} | "
            f"{bands.get('thigh',0)}/{bands.get('knee',0)}/{bands.get('calf',0)}/{bands.get('lower_calf',0)}/{bands.get('shoe_ankle',0)} |"
        )
    (out_dir / "8sku_audit.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"[DONE] audit written to {out_dir / '8sku_audit.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
