# -*- coding: utf-8 -*-
"""预计算 S/M/L 三档人台的已拟合衣物包（v2 A 岗）。

为什么要预计算：`conform_garment_to_body` 单件 10–15 s，端上现算会拖慢切换。
这里离线把 3 档 × 8 件全部算好，B 端按人台直接换资产即可。

产出结构：
  <out>/
    S/{person-S.glb, top-001.glb ... bottom-003.glb, manifest.json, validation-report.json}
    M/...  L/...
    README.txt

用法：
  python reconstruction/pack_preset_fits.py <8sku_pkg> <out_dir>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import trimesh

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "reconstruction"))
sys.path.insert(0, str(REPO / "server"))
from garment_pipeline_core import conform_garment_to_body  # noqa: E402

PRESETS = {
    "S": dict(label="偏瘦 S", height_cm=165, weight_kg=52, chest_cm=84, waist_cm=68, hip_cm=86),
    "M": dict(label="标准 M", height_cm=175, weight_kg=70, chest_cm=96, waist_cm=80, hip_cm=96),
    "L": dict(label="微胖 L", height_cm=182, weight_kg=88, chest_cm=106, waist_cm=92, hip_cm=102),
}
SLOT_OF = lambda g: ("outerwear" if g.startswith("outer")
                     else ("bottom" if g.startswith("bottom") else "inner_top"))


def glb_info(p: Path) -> dict:
    b = p.read_bytes()
    import struct
    off, js = 12, None
    while off < len(b):
        clen, ctype = struct.unpack("<II", b[off:off + 8])
        off += 8
        if ctype == 0x4E4F534A:
            js = json.loads(b[off:off + clen].decode("utf-8"))
        off += clen
    attrs = set()
    for m in js.get("meshes", []):
        for pr in m.get("primitives", []):
            attrs |= set(pr.get("attributes", {}).keys())
    tris = sum(js["accessors"][pr["indices"]]["count"] // 3
               for m in js["meshes"] for pr in m["primitives"] if "indices" in pr)
    return dict(size_bytes=len(b), sha256=hashlib.sha256(b).hexdigest(),
                triangle_count=tris, attributes=sorted(attrs),
                extensions_used=js.get("extensionsUsed") or [])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pkg", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    from body_generator import BodySpec, deform_body_glb, resolve_base_body_glb

    base_bytes = resolve_base_body_glb(REPO).read_bytes()
    garments = sorted(p.stem for p in args.pkg.glob("*.glb") if p.stem != "person-001")
    cat = json.loads((REPO / "docs/v2-ecommerce/catalog-v2-8products.json").read_text(encoding="utf-8"))
    sizes = {p["asset_id"]: p["size_chart"] for p in cat["products"]}
    shop = {p["asset_id"]: p for p in cat["products"]}

    args.out.mkdir(parents=True, exist_ok=True)
    summary = {}
    for key, spec_kw in PRESETS.items():
        d = args.out / key
        d.mkdir(parents=True, exist_ok=True)
        body_kw = {k: v for k, v in spec_kw.items() if k != "label"}
        body_bytes, _meta = deform_body_glb(base_bytes, BodySpec(**body_kw))
        (d / ("person-" + key + ".glb")).write_bytes(body_bytes)
        body = trimesh.load(str(d / ("person-" + key + ".glb")), process=False)
        if isinstance(body, trimesh.Scene):
            body = trimesh.util.concatenate(tuple(body.geometry.values()))

        assets = [dict(asset_type="person", asset_id="person-" + key,
                       relative_file="person-" + key + ".glb",
                       source="parametric-body-deform-v2", slot="body", layer=0, covers_slots=[])]
        for gid in garments:
            scene = trimesh.load(str(args.pkg / (gid + ".glb")), process=False)
            meshes = list(scene.geometry.values()) if isinstance(scene, trimesh.Scene) else [scene]
            fitted = []
            for m in meshes:
                v = np.asarray(m.vertices, float)
                f = np.asarray(m.faces)
                v2, _st = conform_garment_to_body(v, f, body, SLOT_OF(gid))
                nm = trimesh.Trimesh(vertices=v2, faces=f, process=False)
                nm.visual = m.visual
                fitted.append(nm)
            out_glb = d / (gid + ".glb")
            (fitted[0] if len(fitted) == 1 else trimesh.Scene(fitted)).export(out_glb)
            p = shop[gid]
            assets.append(dict(asset_type="garment", asset_id=gid, relative_file=gid + ".glb",
                               source="preset-conformed-" + key,
                               display_name=p["display_name"], tags=p["tags"], available=True,
                               slot=p["slot"], layer=p["layer"],
                               covers_slots=p.get("covers_slots", []),
                               price_cents=p["price_cents"], merchant_id=p["merchant_id"]))
        manifest = dict(schema_version=1, person_id="person-" + key,
                        catalog_version="ecommerce-v2-8sku-fitted-" + key,
                        pose_id="standing-001", body_measurements=body_kw, assets=assets)
        (d / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                         encoding="utf-8")
        (d / "size-charts.json").write_text(
            json.dumps(dict(note="平铺参考值，不宣称动态布料弹力仿真", size_charts=sizes),
                       ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        rep = []
        for a in assets:
            info = glb_info(d / a["relative_file"])
            rep.append(dict(asset_id=a["asset_id"], relative_file=a["relative_file"], **info))
        dg = hashlib.sha256()
        dg.update(json.dumps(manifest, sort_keys=True, ensure_ascii=False).encode())
        for a in sorted(rep, key=lambda x: x["relative_file"]):
            dg.update(a["relative_file"].encode()); dg.update(a["sha256"].encode("ascii"))
        total = sum(a["size_bytes"] for a in rep)
        (d / "validation-report.json").write_text(json.dumps(dict(
            catalog_version=manifest["catalog_version"], person_id=manifest["person_id"],
            assets=rep, content_digest=dg.hexdigest(), total_bytes=total),
            ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        summary[key] = dict(digest=dg.hexdigest(), total_bytes=total, assets=len(rep))
        print("%s（%s）%d 件 %.2f MiB digest=%s" % (
            key, spec_kw["label"], len(rep), total / 1048576, dg.hexdigest()[:16]))

    (args.out / "README.txt").write_text(
        "ecommerce-v2-8sku-fitted：S/M/L 三档人台 + 每档 8 件已重拟合衣物\n"
        "生成方式：body_generator.deform_body_glb 出人台 -> conform_garment_to_body 重拟合衣物\n"
        "用途：端上切换身材时直接换目录，无需运行时计算（单件现算约 10-15 s）\n"
        "口径：人台为比例变形（preset-standin），尺码为平铺参考值，不宣称布料弹力仿真\n",
        encoding="utf-8")
    (args.out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                          encoding="utf-8")
    print("DONE")


if __name__ == "__main__":
    main()