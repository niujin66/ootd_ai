# -*- coding: utf-8 -*-
"""组装 ecommerce-v2-8sku 交付包（A-4）。

内容：person-001 + 8 件商品（top-001/002/003、outer-001/002、bottom-001/002/003）
      + size-charts.json（来自 L-2 冻结清单）+ manifest + validation-report。

用法：
  python reconstruction/pack_ecommerce_8sku.py <base_pkg> <new_products> <out>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import struct
from pathlib import Path

CATALOG = {
    "top-001": ("inner_top", 1), "top-002": ("inner_top", 1),
    "top-003": ("inner_top", 1), "outer-001": ("outerwear", 2),
    "outer-002": ("outerwear", 2), "bottom-001": ("bottom", 1),
    "bottom-002": ("bottom", 1), "bottom-003": ("bottom", 1),
}
SOURCE = {
    "top-001": "v5-final-v2a", "top-002": "v5-final-v2a",
    "top-003": "parametric-oxford-shirt-v2a4",
    "outer-001": "v5-final-v2a-2dgs-hoodie",
    "outer-002": "parametric-stand-collar-jacket-v2a4",
    "bottom-001": "v5-final-v2a-refit", "bottom-002": "v5-final-v2a-refit",
    "bottom-003": "parametric-tapered-trousers-v2a4",
}
TAGS = {
    "top-001": ["dark", "black", "tshirt", "casual"],
    "top-002": ["white", "light", "tshirt", "casual"],
    "top-003": ["blue", "shirt", "commute", "semi-formal"],
    "outer-001": ["dark", "navy", "hoodie", "outerwear"],
    "outer-002": ["dark", "gray", "jacket", "outerwear"],
    "bottom-001": ["white", "khaki", "cargo", "casual"],
    "bottom-002": ["dark", "blue", "jeans", "casual"],
    "bottom-003": ["dark", "gray", "trousers", "commute"],
}


def glb_info(path: Path) -> dict:
    b = path.read_bytes()
    off, js = 12, None
    while off < len(b):
        clen, ctype = struct.unpack("<II", b[off:off + 8])
        off += 8
        if ctype == 0x4E4F534A:
            js = json.loads(b[off:off + clen].decode("utf-8"))
        off += clen
    verts = sum(js["accessors"][pr["attributes"]["POSITION"]]["count"]
                for m in js["meshes"] for pr in m["primitives"])
    tris = sum(js["accessors"][pr["indices"]]["count"] // 3
               for m in js["meshes"] for pr in m["primitives"] if "indices" in pr)
    attrs = set()
    for m in js["meshes"]:
        for pr in m["primitives"]:
            attrs |= set(pr.get("attributes", {}).keys())
    return dict(size_bytes=len(b), sha256=hashlib.sha256(b).hexdigest(),
                vertex_count=verts, triangle_count=tris,
                extensions_used=js.get("extensionsUsed") or [],
                attributes=sorted(attrs))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base", type=Path)
    ap.add_argument("new", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--catalog", type=Path,
                    default=Path("docs/v2-ecommerce/catalog-v2-8products.json"))
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    shutil.copy2(args.base / "person-001.glb", args.out / "person-001.glb")
    for gid in CATALOG:
        src = (args.new / (gid + ".glb")) if (args.new / (gid + ".glb")).exists() \
            else (args.base / (gid + ".glb"))
        shutil.copy2(src, args.out / (gid + ".glb"))

    cat = json.loads(args.catalog.read_text(encoding="utf-8"))
    sizes = {p["asset_id"]: p["size_chart"] for p in cat["products"]}
    (args.out / "size-charts.json").write_text(
        json.dumps(dict(catalog_target_version=cat["catalog_target_version"],
                        note="平铺参考值，不宣称动态布料弹力仿真", size_charts=sizes),
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    assets = [dict(asset_type="person", asset_id="person-001", relative_file="person-001.glb",
                   source="v5-final-v2a-harmonized", slot="body", layer=0, covers_slots=[])]
    for gid, (slot, layer) in CATALOG.items():
        assets.append(dict(asset_type="garment", asset_id=gid, relative_file=gid + ".glb",
                           source=SOURCE[gid], display_name=gid, tags=TAGS[gid],
                           available=True, slot=slot, layer=layer,
                           covers_slots=["inner_top"] if slot == "outerwear" else [],
                           size_chart_ref="size-charts.json#" + gid))
    manifest = dict(schema_version=1, person_id="person-001",
                    catalog_version="ecommerce-v2-8sku", pose_id="standing-001", assets=assets)
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    rep = []
    for a in assets:
        info = glb_info(args.out / a["relative_file"])
        rep.append(dict(asset_id=a["asset_id"], relative_file=a["relative_file"], **info))
    d = hashlib.sha256()
    d.update(json.dumps(manifest, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    for a in sorted(rep, key=lambda x: x["relative_file"]):
        d.update(a["relative_file"].encode())
        d.update(a["sha256"].encode("ascii"))
    total = sum(a["size_bytes"] for a in rep)
    report = dict(catalog_version="ecommerce-v2-8sku", person_id="person-001",
                  pose_id="standing-001", assets=rep, content_digest=d.hexdigest(),
                  total_bytes=total)
    (args.out / "validation-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("包：%d 件 %.2f MiB  digest=%s" % (len(rep), total / 1048576, d.hexdigest()[:16]))
    for a in rep:
        flag = "" if a["size_bytes"] <= 4 * 1048576 else "  >4MiB!"
        print("  %-12s %8d B %6dv/%6dt ext=%s%s" % (
            a["asset_id"], a["size_bytes"], a["vertex_count"], a["triangle_count"],
            a["extensions_used"] or "无", flag))


if __name__ == "__main__":
    main()