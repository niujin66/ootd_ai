# -*- coding: utf-8 -*-
"""把衣物重拟合到任意生成人台（跨体型试穿的正确做法）。

为什么不用"缩放衣物"：8 件商品是单尺码（168 cm M 码）。按身高缩放只能把
175 cm 的穿模从 56.8% 降到 11.2%，182/190 cm 仍残留 27–29%。
按**人体表面**重拟合（conform_garment_to_body）可以把 16%–66% 压到 0%–1.1%。

用法：
  python reconstruction/fit_to_body.py <garment.glb> <body.glb> <slot> <out.glb>
  python reconstruction/fit_to_body.py --benchmark <pkg_dir> <body_specs.json> --json out.json

slot: inner_top | outerwear | bottom
"""
from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

import numpy as np
import trimesh

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "reconstruction"))
sys.path.insert(0, str(REPO / "server"))
from garment_pipeline_core import (  # noqa: E402
    compute_signed_body_distance,
    conform_garment_to_body,
)

SLOT_OF = lambda gid: ("outerwear" if gid.startswith("outer")
                       else ("bottom" if gid.startswith("bottom") else "inner_top"))


def load_mesh(path: Path) -> trimesh.Trimesh:
    m = trimesh.load(str(path), process=False)
    if isinstance(m, trimesh.Scene):
        parts = list(m.geometry.values())
        m = trimesh.util.concatenate(parts)
    return trimesh.Trimesh(vertices=np.asarray(m.vertices, float),
                           faces=np.asarray(m.faces), process=False)


def load_mesh_bytes(data: bytes) -> trimesh.Trimesh:
    m = trimesh.load(io.BytesIO(data), file_type="glb", process=False)
    if isinstance(m, trimesh.Scene):
        m = trimesh.util.concatenate(tuple(m.geometry.values()))
    return trimesh.Trimesh(vertices=np.asarray(m.vertices, float),
                           faces=np.asarray(m.faces), process=False)


def fit(src: Path, body_path: Path, slot: str, out: Path) -> dict:
    scene = trimesh.load(str(src), process=False)
    meshes = list(scene.geometry.values()) if isinstance(scene, trimesh.Scene) else [scene]
    body = load_mesh(body_path)
    fitted = []
    for m in meshes:
        v = np.asarray(m.vertices, float)
        f = np.asarray(m.faces)
        v2, _st = conform_garment_to_body(v, f, body, slot)
        nm = trimesh.Trimesh(vertices=v2, faces=f, process=False)
        nm.visual = m.visual
        fitted.append(nm)
    out.parent.mkdir(parents=True, exist_ok=True)
    if len(fitted) == 1:
        fitted[0].export(out)
    else:
        trimesh.Scene(fitted).export(out)
    v = np.vstack([np.asarray(m.vertices) for m in fitted])
    d0, _, _ = compute_signed_body_distance(np.asarray(meshes[0].vertices, float), body)
    d1, _, _ = compute_signed_body_distance(v, body)
    return dict(out=str(out), size_bytes=out.stat().st_size,
                inside_before_pct=round(float((d0 < 0).mean() * 100), 2),
                inside_after_pct=round(float((d1 < 0).mean() * 100), 2),
                min_gap_mm=round(float(d1.min() * 1000), 1))


def benchmark(pkg: Path, specs: dict, out_json: Path | None) -> dict:
    from body_generator import BodySpec, deform_body_glb, resolve_base_body_glb

    base = resolve_base_body_glb(REPO)
    base_bytes = base.read_bytes()
    garments = sorted(p.name[:-4] for p in pkg.glob("*.glb") if p.name != "person-001.glb")
    rows = []
    tmp = REPO / "outputs" / "fit-bench"
    tmp.mkdir(parents=True, exist_ok=True)
    for label, kw in specs.items():
        body_glb = tmp / (label + "-body.glb")
        body_glb.write_bytes(deform_body_glb(base_bytes, BodySpec(**kw))[0])
        body = load_mesh(body_glb)
        row = {"case": label, "height_cm": kw["height_cm"], "garments": {}}
        before_all, after_all = [], []
        for gid in garments:
            src = pkg / (gid + ".glb")
            scene = trimesh.load(str(src), process=False)
            meshes = list(scene.geometry.values()) if isinstance(scene, trimesh.Scene) else [scene]
            v0 = np.asarray(meshes[0].vertices, float)
            d0, _, _ = compute_signed_body_distance(v0, body)
            fitted = []
            for m in meshes:
                v = np.asarray(m.vertices, float)
                f = np.asarray(m.faces)
                v2, _ = conform_garment_to_body(v, f, body, SLOT_OF(gid))
                fitted.append(v2)
            d1, _, _ = compute_signed_body_distance(np.vstack(fitted), body)
            b = round(float((d0 < 0).mean() * 100), 1)
            a = round(float((d1 < 0).mean() * 100), 1)
            row["garments"][gid] = dict(before=b, after=a)
            before_all.append(b)
            after_all.append(a)
        row["mean_before"] = round(float(np.mean(before_all)), 1)
        row["mean_after"] = round(float(np.mean(after_all)), 1)
        row["worst_before"] = round(float(np.max(before_all)), 1)
        row["worst_after"] = round(float(np.max(after_all)), 1)
        rows.append(row)
        print("%-8s 均值 %.1f%% -> %.1f%% | 最差 %.1f%% -> %.1f%%" % (
            label, row["mean_before"], row["mean_after"], row["worst_before"], row["worst_after"]))
    res = dict(base=base.name, cases=rows)
    if out_json:
        out_json.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("args", nargs="*")
    ap.add_argument("--benchmark", type=Path, default=None)
    ap.add_argument("--specs", type=Path, default=None)
    ap.add_argument("--json", type=Path, default=None)
    a = ap.parse_args()
    if a.benchmark:
        specs = json.loads(a.specs.read_text(encoding="utf-8")) if a.specs else {
            "160-偏瘦": dict(height_cm=160, weight_kg=48, chest_cm=80, waist_cm=62, hip_cm=84),
            "168-标准": dict(height_cm=168, weight_kg=60, chest_cm=88, waist_cm=74, hip_cm=90),
            "175-标准": dict(height_cm=175, weight_kg=70, chest_cm=96, waist_cm=80, hip_cm=96),
            "182-微胖": dict(height_cm=182, weight_kg=88, chest_cm=106, waist_cm=92, hip_cm=102),
            "190-壮": dict(height_cm=190, weight_kg=95, chest_cm=112, waist_cm=94, hip_cm=106),
        }
        benchmark(a.benchmark, specs, a.json)
        return 0
    if len(a.args) < 4:
        ap.error("需要 <garment.glb> <body.glb> <slot> <out.glb>")
    print(json.dumps(fit(Path(a.args[0]), Path(a.args[1]), a.args[2], Path(a.args[3])),
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())