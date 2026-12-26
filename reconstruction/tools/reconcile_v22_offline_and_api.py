"""Independent V2.2 offline-vs-API reconciliation & normal-group stratified visual audit tool.

Modes:
1. ``offline`` (default):
   Recomputes the exact same garment adaptation twice using the identical adapted inner GLB:
   - ``A_offline_full``: passes the real ``inner_size_chart`` row (offline canonical baseline).
   - ``B_server_current``: passes ``inner_size_chart=None`` (reproduces current ``server/garment_fit_service.py``).
   Cross-checks against ``outputs/v22-after-12cases/summary.csv``, records actual cm rows,
   ``algo_version``, ``metric_version``, ``layer_conflict_level``, ``recommended_client_action``,
   exported GLB SHA-256, byte differences, diff reasons, and emits ``bc_response_template.json``.
   Never claims offline suggested actions are real UI popups or client rollbacks.

2. ``compare-files``:
   Reads B/C-delivered JSON responses (supports single response or ``cold``/``warm`` pair per case),
   flags missing ``report.recommended_client_action`` / ``report.layer_conflict_level`` strictly as
   ``"叠穿尚未校验"`` (never fakes ``"none"``/``"render"``), and compares against ``A_offline_full``.

3. ``http``:
   Connects ONLY to an explicitly passed isolated test server (``--server-url``). Runs two-step
   POST ``/v1/garments/adapt`` (inner first -> ``inner_adaptation_key`` -> outer, optional warm-cache
   repeat call) + GET ``/v1/garments/adapted/{cache_key}`` SHA-256 verification, then compares against
   ``A_offline_full``.

4. ``normal-audit``:
   Deterministically samples ``layer_conflict_level == "none"`` combinations from
   ``outputs/v22-288cases/results.jsonl`` (force-includes ``M258``, ``M145``, ``M163`` and ensures
   coverage of all 3 presets x 3 inners x 2 outers), runs real chained GLB adaptation + 8-azimuth
   offline depth/object-ID rasterization, saves annotated contact sheets, and explicitly reports
   audited vs untested denominators.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import urllib.error
import urllib.request
from dataclasses import asdict
from pathlib import Path
from typing import Any

REPO_DIR = Path(__file__).resolve().parents[2]
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from reconstruction.garment_adaptation import adapt_garment_glb  # noqa: E402
from reconstruction.tools.diagnose_layered_occlusion import (  # noqa: E402
    CASES_12,
    DEFAULT_CATALOG_SPEC,
    DEFAULT_GARMENTS_DIR,
    DEFAULT_PRESETS_SPEC,
    _extract_mesh,
)
from reconstruction.tools.layered_raster_eval import (  # noqa: E402
    ID_BODY,
    ID_INNER,
    ID_OUTER,
    build_default_camera,
    evaluate_layered_8view,
)

KEY_5_IDS = ("01", "02", "03", "06", "08")
FORCED_NORMAL_IDS = ("M258", "M145", "M163")
UNVERIFIED_LABEL = "叠穿尚未校验"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _select_cases(spec: str) -> list[dict[str, str]]:
    s = spec.strip().lower()
    if s == "12cases":
        return list(CASES_12)
    if s == "key5":
        return [c for c in CASES_12 if c["id"] in KEY_5_IDS]
    wanted = {x.strip() for x in spec.split(",") if x.strip()}
    chosen = [c for c in CASES_12 if c["id"] in wanted]
    if not chosen:
        raise ValueError(f"无法解析 --cases={spec}")
    return chosen


ALL_8_GARMENT_IDS = (
    "top-001", "top-002", "top-003",
    "outer-001", "outer-002",
    "bottom-001", "bottom-002", "bottom-003",
)


def _load_specs(catalog_spec_path: Path | None = None) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    presets_raw = json.loads(DEFAULT_PRESETS_SPEC.read_text(encoding="utf-8"))["presets"]
    presets = {p["preset_id"]: p for p in presets_raw}
    cat_path = catalog_spec_path if catalog_spec_path is not None else DEFAULT_CATALOG_SPEC
    catalog_raw = json.loads(cat_path.read_text(encoding="utf-8"))["products"]
    products = {p["asset_id"]: p for p in catalog_raw}
    return presets, products


def _verify_and_inventory_8sku(
    garments_dir: Path,
    default_dir: Path = DEFAULT_GARMENTS_DIR,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Verify all 8 garment GLBs exist & are valid glTF v2 binaries, and diff against default package."""
    import struct

    if not garments_dir.is_dir():
        raise SystemExit(f"资产包目录不存在：{garments_dir}")
    manifest_version = ""
    mf = garments_dir / "manifest.json"
    if mf.is_file():
        try:
            mobj = json.loads(mf.read_text(encoding="utf-8"))
            manifest_version = str(mobj.get("catalog_version") or mobj.get("version") or "")
        except Exception:
            manifest_version = "invalid_manifest"

    items: list[dict[str, Any]] = []
    diffs: list[dict[str, Any]] = []
    for aid in ALL_8_GARMENT_IDS:
        rel = f"{aid}.glb"
        gp = garments_dir / rel
        if not gp.is_file():
            raise SystemExit(f"生效资产包缺少必要模型文件：{gp}")
        raw = gp.read_bytes()
        if len(raw) < 12 or raw[:4] != b"glTF":
            raise SystemExit(f"生效资产包模型不是有效 GLB（可能为 LFS 指针或已损坏）：{gp}")
        ver, declared_len = struct.unpack_from("<II", raw, 4)
        if ver != 2 or declared_len != len(raw):
            raise SystemExit(f"GLB 头校验失败 ({gp}): version={ver} declared={declared_len} actual={len(raw)}")
        sha = _sha256(raw)
        dp = default_dir / rel
        def_sha = _sha256(dp.read_bytes()) if dp.is_file() else ""
        differs = bool(def_sha and sha != def_sha)
        entry = {
            "asset_id": aid,
            "relative_file": rel,
            "sha256": sha,
            "size_bytes": len(raw),
            "manifest_version": manifest_version,
            "default_sha256": def_sha,
            "differs_from_default": differs,
        }
        items.append(entry)
        if differs:
            diffs.append(entry)

    inventory = {
        "garments_dir": str(garments_dir.resolve()),
        "default_garments_dir": str(default_dir.resolve()),
        "manifest_version": manifest_version,
        "checked_count": len(items),
        "diff_count_vs_default": len(diffs),
        "assets": items,
    }
    return inventory, diffs


def _load_summary_csv(path: Path) -> dict[str, dict[str, str]]:
    if not path.is_file():
        return {}
    out: dict[str, dict[str, str]] = {}
    with path.open(encoding="utf-8") as cf:
        for row in csv.DictReader(cf):
            out[str(row["case_id"])] = row
    return out


def _adapt_case_pair(
    case: dict[str, str],
    *,
    presets: dict[str, dict[str, Any]],
    products: dict[str, dict[str, Any]],
    body_cache: dict[str, bytes],
    garment_cache: dict[str, bytes],
    inner_memo: dict[tuple[str, str, str], tuple[bytes, dict[str, Any]]],
    include_server_baseline: bool = True,
) -> dict[str, Any]:
    pid = case["preset"]
    iid, isz = case["inner"], case["inner_size"]
    oid, osz = case["outer"], case["outer_size"]
    body_bytes = body_cache[pid]
    body_meas = presets[pid]
    in_prod = products[iid]
    out_prod = products[oid]
    in_chart_all = in_prod["size_chart"]
    out_chart_all = out_prod["size_chart"]
    in_row = in_chart_all[isz]
    out_row = out_chart_all[osz]

    ikey = (pid, iid, isz)
    if ikey in inner_memo:
        inner_bytes, inner_rep = inner_memo[ikey]
    else:
        inner_bytes, irep = adapt_garment_glb(
            garment_cache[iid],
            body_bytes,
            slot="inner_top",
            body_measurements=body_meas,
            target_size=isz,
            target_size_chart=in_row,
            reference_size_chart=in_chart_all["M"],
            size_chart_all=in_chart_all,
            reparse_final=True,
        )
        inner_rep = irep.to_dict()
        inner_memo[ikey] = (inner_bytes, inner_rep)

    # A: Offline full parameters (passes inner_size_chart)
    outer_a_bytes, rep_a_obj = adapt_garment_glb(
        garment_cache[oid],
        body_bytes,
        slot="outerwear",
        body_measurements=body_meas,
        target_size=osz,
        target_size_chart=out_row,
        reference_size_chart=out_chart_all["M"],
        size_chart_all=out_chart_all,
        inner_garment_glb_bytes=inner_bytes,
        inner_size_chart=in_row,
        reparse_final=True,
    )
    rep_a = rep_a_obj.to_dict()
    sha_a = _sha256(outer_a_bytes)
    sha_inner = _sha256(inner_bytes)

    row: dict[str, Any] = {
        "case_id": case["id"],
        "preset": pid,
        "inner": iid,
        "inner_product_id": in_prod["product_id"],
        "inner_size": isz,
        "inner_dims_cm": dict(in_row),
        "outer": oid,
        "outer_product_id": out_prod["product_id"],
        "outer_size": osz,
        "outer_dims_cm": dict(out_row),
        "inner_glb_sha256": sha_inner,
        "offline_full": {
            "algo_version": rep_a["algo_version"],
            "metric_version": rep_a["metric_version"],
            "layer_conflict_level": rep_a["layer_conflict_level"],
            "recommended_client_action": rep_a["recommended_client_action"],
            "confidence_level": rep_a["confidence_level"],
            "layer_conflict_reasons": rep_a["layer_conflict_reasons"],
            "layer_metrics": rep_a["layer_metrics"],
            "outer_glb_sha256": sha_a,
            "cache_hit": "N/A_offline",
        },
        "http_status": "PENDING_C_DELIVERY",
        "web_status": "PENDING_B_DELIVERY",
        "android_status": "PENDING_DEVICE",
        "honesty_note": "离线 recommended_client_action 仅为算法建议值，不代表客户端真实弹窗或成功回滚。",
    }

    if include_server_baseline:
        # B: Current server parameter set (omits inner_size_chart)
        outer_b_bytes, rep_b_obj = adapt_garment_glb(
            garment_cache[oid],
            body_bytes,
            slot="outerwear",
            body_measurements=body_meas,
            target_size=osz,
            target_size_chart=out_row,
            reference_size_chart=out_chart_all["M"],
            size_chart_all=out_chart_all,
            inner_garment_glb_bytes=inner_bytes,
            inner_size_chart=None,
            reparse_final=True,
        )
        rep_b = rep_b_obj.to_dict()
        sha_b = _sha256(outer_b_bytes)
        diffs: list[str] = []
        if rep_a["layer_conflict_level"] != rep_b["layer_conflict_level"]:
            diffs.append(
                f"conflict_level: {rep_a['layer_conflict_level']} vs {rep_b['layer_conflict_level']}"
            )
        if rep_a["recommended_client_action"] != rep_b["recommended_client_action"]:
            diffs.append(
                f"action: {rep_a['recommended_client_action']} vs {rep_b['recommended_client_action']}"
            )
        if sha_a != sha_b:
            diffs.append("outer_glb_bytes_differ (missing inner_size_chart altered collision cap/path)")
        row["server_current_params"] = {
            "algo_version": rep_b["algo_version"],
            "metric_version": rep_b["metric_version"],
            "layer_conflict_level": rep_b["layer_conflict_level"],
            "recommended_client_action": rep_b["recommended_client_action"],
            "confidence_level": rep_b["confidence_level"],
            "layer_conflict_reasons": rep_b["layer_conflict_reasons"],
            "outer_glb_sha256": sha_b,
            "cache_hit": "N/A_offline_simulated",
        }
        row["offline_vs_server_params"] = {
            "conflict_differs": rep_a["layer_conflict_level"] != rep_b["layer_conflict_level"],
            "action_differs": rep_a["recommended_client_action"] != rep_b["recommended_client_action"],
            "glb_bytes_differ": sha_a != sha_b,
            "diff_reasons": diffs,
        }
    return row


def _extract_response_fields(resp: dict[str, Any] | None) -> dict[str, Any]:
    """Normalize a B/C HTTP response dict; mark missing V2.2 fields strictly as UNVERIFIED_LABEL.

    Preserves server-declared ``glb_sha256`` separately from any freshly downloaded
    ``downloaded_glb_sha256`` so callers never mask a mismatch by overwriting the declared hash.
    """
    if not isinstance(resp, dict):
        return {
            "present": False,
            "algo_version": None,
            "metric_version": None,
            "layer_conflict_level": UNVERIFIED_LABEL,
            "recommended_client_action": UNVERIFIED_LABEL,
            "layer_conflict_reasons": [],
            "declared_glb_sha256": None,
            "downloaded_glb_sha256": None,
            "cache_hit": None,
            "cache_key": None,
            "missing_v22_fields": ["report"],
        }
    rep = resp.get("report") if isinstance(resp.get("report"), dict) else {}
    missing: list[str] = []
    lvl = rep.get("layer_conflict_level")
    if not lvl:
        lvl = UNVERIFIED_LABEL
        missing.append("report.layer_conflict_level")
    action = rep.get("recommended_client_action")
    if not action:
        action = UNVERIFIED_LABEL
        missing.append("report.recommended_client_action")
    # Support server canonical `cached` field (preferred) and legacy `cache_hit`
    cache_flag = resp.get("cached") if "cached" in resp else resp.get("cache_hit")
    declared_sha = (resp.get("declared_glb_sha256") or resp.get("glb_sha256") or resp.get("outer_glb_sha256") or "").strip().lower() or None
    downloaded_sha = (resp.get("downloaded_glb_sha256") or "").strip().lower() or None
    return {
        "present": True,
        "algo_version": rep.get("algo_version"),
        "metric_version": rep.get("metric_version"),
        "layer_conflict_level": str(lvl),
        "recommended_client_action": str(action),
        "layer_conflict_reasons": list(rep.get("layer_conflict_reasons") or []),
        "declared_glb_sha256": declared_sha,
        "downloaded_glb_sha256": downloaded_sha,
        "cache_hit": cache_flag,
        "cache_key": resp.get("cache_key"),
        "missing_v22_fields": missing,
    }


def compare_external_responses(
    offline_rows: list[dict[str, Any]],
    responses_payload: Any,
    *,
    require_cold_warm_flags: bool = False,
    require_both_digests: bool = False,
) -> list[dict[str, Any]]:
    """Compare B/C-delivered or live HTTP responses against offline canonical baseline rows."""
    by_case: dict[str, dict[str, Any]] = {}
    duplicate_ids: set[str] = set()
    raw_list: list[Any] | None = None
    if isinstance(responses_payload, list):
        raw_list = responses_payload
    elif isinstance(responses_payload, dict) and isinstance(responses_payload.get("cases"), list):
        raw_list = responses_payload["cases"]
    if raw_list is not None:
        for item in raw_list:
            if isinstance(item, dict) and item.get("case_id"):
                k = str(item["case_id"])
                if k in by_case:
                    duplicate_ids.add(k)
                else:
                    by_case[k] = item
    elif isinstance(responses_payload, dict):
        for k, v in responses_payload.items():
            if isinstance(v, dict):
                by_case[str(k)] = v

    compared: list[dict[str, Any]] = []
    for base in offline_rows:
        cid = base["case_id"]
        off = base["offline_full"]
        ext = by_case.get(cid)
        if ext is None:
            compared.append({
                "case_id": cid,
                "preset": base["preset"],
                "inner": f"{base['inner']}({base['inner_size']})",
                "outer": f"{base['outer']}({base['outer_size']})",
                "offline_level": off["layer_conflict_level"],
                "offline_action": off["recommended_client_action"],
                "offline_sha256": off["outer_glb_sha256"][:16],
                "api_level": "NOT_PROVIDED",
                "api_action": "NOT_PROVIDED",
                "api_declared_sha256": "",
                "api_downloaded_sha256": "",
                "api_sha256": "",
                "api_algo_version": "",
                "api_cold_cached": None,
                "api_warm_cached": None,
                "api_cache_hit": None,
                "warm_cache_consistent": None,
                "status": "MISSING",
                "diff_reasons": ["未在外部响应文件中提供该用例"],
            })
            continue

        # Support either {cold: {...}, warm: {...}} or flat response dict
        if "cold" in ext:
            cold_f = _extract_response_fields(ext.get("cold"))
            warm_f = _extract_response_fields(ext.get("warm")) if isinstance(ext.get("warm"), dict) else None
        else:
            resp_obj = ext.get("response") if isinstance(ext.get("response"), dict) else ext
            cold_f = _extract_response_fields(resp_obj)
            warm_f = None

        diffs: list[str] = []
        status = "MATCH"
        if cid in duplicate_ids:
            status = "MISMATCH"
            diffs.append(f"响应中存在重复 case_id: {cid}")

        if not cold_f["present"]:
            status = "MISMATCH"
            diffs.append("HTTP/外部响应为空或请求失败")
        elif cold_f["missing_v22_fields"]:
            status = "UNVERIFIED_LEGACY"
            diffs.append(f"缺少字段 -> 按「{UNVERIFIED_LABEL}」处理: {', '.join(cold_f['missing_v22_fields'])}")
        else:
            if cold_f["layer_conflict_level"] != off["layer_conflict_level"]:
                status = "MISMATCH"
                diffs.append(
                    f"layer_conflict_level 不一致: offline={off['layer_conflict_level']} vs api={cold_f['layer_conflict_level']}"
                )
            if cold_f["recommended_client_action"] != off["recommended_client_action"]:
                status = "MISMATCH"
                diffs.append(
                    f"recommended_client_action 不一致: offline={off['recommended_client_action']} vs api={cold_f['recommended_client_action']}"
                )
            if cold_f["algo_version"] and cold_f["algo_version"] != off["algo_version"]:
                status = "MISMATCH"
                diffs.append(f"algo_version 不一致: offline={off['algo_version']} vs api={cold_f['algo_version']}")

            # Verify declared vs downloaded SHA-256 FIRST, then compare against offline SHA-256
            dec_sha = cold_f["declared_glb_sha256"]
            dl_sha = cold_f["downloaded_glb_sha256"]
            cold_raw_obj = ext.get("cold") if "cold" in ext else (ext.get("response") if isinstance(ext.get("response"), dict) else ext)
            if isinstance(cold_raw_obj, dict) and cold_raw_obj.get("glb_magic_ok") is False:
                status = "MISMATCH"
                diffs.append("下载的冷请求 GLB 文件损坏（非有效 glTF 二进制）")
            if require_both_digests and (not dec_sha or not dl_sha):
                status = "MISMATCH"
                missing_dig = [
                    name for name, val in (("declared_glb_sha256", dec_sha), ("downloaded_glb_sha256", dl_sha)) if not val
                ]
                diffs.append(f"严格模式缺少必要摘要字段: {', '.join(missing_dig)}")
            if dec_sha and dl_sha and dec_sha != dl_sha:
                status = "MISMATCH"
                diffs.append(
                    f"服务端声明 glb_sha256 与实际下载不一致: declared={dec_sha[:16]} vs downloaded={dl_sha[:16]}"
                )
            effective_sha = dl_sha or dec_sha
            if effective_sha and effective_sha != off["outer_glb_sha256"]:
                status = "MISMATCH"
                diffs.append(
                    f"outer_glb_sha256 不一致: offline={off['outer_glb_sha256'][:16]} vs api={effective_sha[:16]}"
                )

        if require_cold_warm_flags and cold_f["present"]:
            if cold_f["cache_hit"] is not False:
                status = "MISMATCH"
                diffs.append(f"首次冷请求预期 cached=false，实测 {cold_f['cache_hit']!r}")
            if warm_f is None or not warm_f["present"]:
                status = "MISMATCH"
                diffs.append("缺少热缓存重复请求结果")
            elif warm_f["cache_hit"] is not True:
                status = "MISMATCH"
                diffs.append(f"重复热请求预期 cached=true，实测 {warm_f['cache_hit']!r}")

        warm_ok: bool | None = None
        if warm_f is not None:
            w_dec = warm_f["declared_glb_sha256"]
            w_dl = warm_f["downloaded_glb_sha256"]
            warm_raw_obj = ext.get("warm") if isinstance(ext.get("warm"), dict) else None
            if warm_raw_obj is not None and warm_raw_obj.get("glb_magic_ok") is False:
                status = "MISMATCH"
                diffs.append("下载的热请求 GLB 文件损坏（非有效 glTF 二进制）")
            if require_both_digests and (not w_dec or not w_dl):
                status = "MISMATCH"
                missing_wdig = [
                    name for name, val in (("declared_glb_sha256", w_dec), ("downloaded_glb_sha256", w_dl)) if not val
                ]
                diffs.append(f"严格模式热请求缺少必要摘要字段: {', '.join(missing_wdig)}")
            w_sha_ok = (not w_dec or not w_dl or w_dec == w_dl) and (not require_both_digests or (bool(w_dec) and bool(w_dl)))
            if not w_sha_ok:
                status = "MISMATCH"
                diffs.append(
                    f"热请求声明与下载摘要不一致: declared={str(w_dec)[:16]} vs downloaded={str(w_dl)[:16]}"
                )
            c_eff = cold_f["downloaded_glb_sha256"] or cold_f["declared_glb_sha256"]
            w_eff = w_dl or w_dec
            warm_ok = (
                w_sha_ok
                and cold_f["layer_conflict_level"] == warm_f["layer_conflict_level"]
                and cold_f["recommended_client_action"] == warm_f["recommended_client_action"]
                and cold_f["layer_conflict_reasons"] == warm_f["layer_conflict_reasons"]
                and (not c_eff or not w_eff or c_eff == w_eff)
            )
            if not warm_ok:
                status = "MISMATCH"
                diffs.append("冷热缓存返回的分级/动作/原因/摘要不一致")

        eff_display = (cold_f["downloaded_glb_sha256"] or cold_f["declared_glb_sha256"] or "")[:16]
        compared.append({
            "case_id": cid,
            "preset": base["preset"],
            "inner": f"{base['inner']}({base['inner_size']})",
            "outer": f"{base['outer']}({base['outer_size']})",
            "offline_level": off["layer_conflict_level"],
            "offline_action": off["recommended_client_action"],
            "offline_sha256": off["outer_glb_sha256"][:16],
            "api_level": cold_f["layer_conflict_level"],
            "api_action": cold_f["recommended_client_action"],
            "api_declared_sha256": (cold_f["declared_glb_sha256"] or "")[:16],
            "api_downloaded_sha256": (cold_f["downloaded_glb_sha256"] or "")[:16],
            "api_sha256": eff_display,
            "api_algo_version": cold_f["algo_version"] or "",
            "api_cold_cached": cold_f["cache_hit"],
            "api_warm_cached": warm_f["cache_hit"] if warm_f else None,
            "api_cache_hit": cold_f["cache_hit"],
            "warm_cache_consistent": warm_ok,
            "status": status,
            "diff_reasons": diffs,
        })
    return compared


def select_normal_audit_sample(
    results_jsonl: Path,
    *,
    sample_size: int = 12,
    forced_ids: tuple[str, ...] = FORCED_NORMAL_IDS,
) -> tuple[list[dict[str, Any]], int]:
    """Deterministically stratify sample from ``layer_conflict_level == 'none'``.

    Always includes ``forced_ids`` (M258, M145, M163) and ensures every preset (S/M/L),
    every inner (top-001/002/003), and every outer (outer-001/002) is represented,
    prioritizing highest geometric residual inside each stratum to catch false negatives.
    """
    all_rows = [json.loads(l) for l in results_jsonl.read_text(encoding="utf-8").splitlines() if l.strip()]
    normal_rows = [r for r in all_rows if r.get("layer_conflict_level") == "none"]
    total_normal = len(normal_rows)

    def risk_score(r: dict[str, Any]) -> float:
        g = r["geom"]
        return max(
            float(g.get("ext_inner_outside_outer_rate", 0.0)),
            float(g.get("ext_outer_vs_inner_clip_rate", 0.0)),
            float(g.get("outer_vs_body_clip_rate", 0.0)),
        )

    by_id = {r["case_id"]: r for r in normal_rows}
    selected: list[dict[str, Any]] = []
    seen: set[str] = set()

    for fid in forced_ids:
        if fid in by_id and fid not in seen:
            selected.append(by_id[fid])
            seen.add(fid)

    # Guarantee coverage across presets, inners, outers, picking highest-risk candidate per bucket
    sorted_normal = sorted(normal_rows, key=risk_score, reverse=True)
    for preset in ("preset-s", "preset-m", "preset-l"):
        for outer in ("outer-001", "outer-002"):
            for r in sorted_normal:
                if r["case_id"] not in seen and r["preset"] == preset and r["outer"] == outer:
                    selected.append(r)
                    seen.add(r["case_id"])
                    break

    for inner in ("top-001", "top-002", "top-003"):
        if not any(x["inner"] == inner for x in selected):
            for r in sorted_normal:
                if r["case_id"] not in seen and r["inner"] == inner:
                    selected.append(r)
                    seen.add(r["case_id"])
                    break

    # Fill remaining quota with diverse (preset, inner, outer) combos sorted by risk
    covered_combos = {(x["preset"], x["inner"], x["outer"]) for x in selected}
    for r in sorted_normal:
        if len(selected) >= sample_size:
            break
        key = (r["preset"], r["inner"], r["outer"])
        if r["case_id"] not in seen and key not in covered_combos:
            selected.append(r)
            seen.add(r["case_id"])
            covered_combos.add(key)

    for r in sorted_normal:
        if len(selected) >= sample_size:
            break
        if r["case_id"] not in seen:
            selected.append(r)
            seen.add(r["case_id"])

    return selected[: max(sample_size, len(forced_ids))], total_normal


def _http_json(method: str, url: str, *, token: str = "", payload: dict[str, Any] | None = None) -> dict[str, Any]:
    headers = {"Accept": "application/json"}
    data: bytes | None = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_bytes(url: str, *, token: str = "") -> bytes:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def _write_compare_outputs(out_dir: Path, compared: list[dict[str, Any]], title: str) -> None:
    (out_dir / "reconcile_compare.json").write_text(
        json.dumps({"title": title, "rows": compared}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    fields = [
        "case_id", "preset", "inner", "outer",
        "offline_level", "offline_action", "offline_sha256",
        "api_level", "api_action", "api_declared_sha256", "api_downloaded_sha256",
        "api_sha256", "api_algo_version",
        "api_cold_cached", "api_warm_cached", "api_cache_hit",
        "warm_cache_consistent", "status", "diff_reasons",
    ]
    with (out_dir / "reconcile_compare.csv").open("w", newline="", encoding="utf-8") as cf:
        w = csv.DictWriter(cf, fieldnames=fields)
        w.writeheader()
        for r in compared:
            row = dict(r)
            row["diff_reasons"] = "; ".join(r.get("diff_reasons") or [])
            w.writerow(row)
    lines = [
        f"# {title}",
        "",
        "| Case | 组合 | 离线分级 / 动作 | 接口分级 / 动作 | 离线 SHA | 接口 SHA | 冷热一致 | 状态 | 差异说明 |",
        "| :---: | --- | --- | --- | --- | --- | :---: | :---: | --- |",
    ]
    for r in compared:
        lines.append(
            f"| {r['case_id']} | {r['preset']} {r['inner']}+{r['outer']} | "
            f"`{r['offline_level']}` / `{r['offline_action']}` | "
            f"`{r['api_level']}` / `{r['api_action']}` | "
            f"`{r['offline_sha256']}` | `{r['api_sha256'] or '-'}` | "
            f"{r['warm_cache_consistent'] if r['warm_cache_consistent'] is not None else '-'} | "
            f"**{r['status']}** | {'; '.join(r['diff_reasons']) or '-'} |"
        )
    (out_dir / "reconcile_compare.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="V2.2 离线复核、接口对照与正常组分层抽样工具")
    parser.add_argument("--mode", choices=("offline", "compare-files", "http", "normal-audit"), default="offline")
    parser.add_argument("--cases", default="12cases", help="12cases | key5 | 01,02,06,08")
    parser.add_argument("--output-dir", required=True, help="派生输出目录（请放 outputs/ 下）")
    parser.add_argument("--baseline-csv", default=str(REPO_DIR / "outputs" / "v22-after-12cases" / "summary.csv"))
    parser.add_argument("--garments-dir", default=str(DEFAULT_GARMENTS_DIR), help="生效八件商品资产包目录（默认原版 8-SKU）")
    parser.add_argument("--catalog-spec", default=str(DEFAULT_CATALOG_SPEC), help="商品尺码规范 JSON（默认 catalog-v2-8products.json）")
    parser.add_argument("--responses-json", default="", help="compare-files 模式读取的 B/C 响应 JSON 路径")
    parser.add_argument("--server-url", default="", help="http 模式显式指定的隔离测试服务地址")
    parser.add_argument("--token", default="", help="http 模式 Bearer Token（仅隔离测试环境）")
    parser.add_argument("--check-warm-cache", action="store_true", help="http 模式连调两次验证冷热缓存一致性")
    parser.add_argument("--strict", action="store_true", help="严格验收模式：缺样本、HTTP 失败、未验证、缓存标志错误、声明/下载/离线摘要不一致均返回非零")
    parser.add_argument("--results-288", default=str(REPO_DIR / "outputs" / "v22-288cases" / "results.jsonl"))
    parser.add_argument("--sample-size", type=int, default=12, help="normal-audit 分层抽样数量")
    parser.add_argument("--width", type=int, default=240)
    parser.add_argument("--height", type=int, default=320)
    args = parser.parse_args()

    # Validate mode-required CLI args BEFORE expensive offline geometry calculations
    if args.mode == "http" and not args.server_url.strip():
        raise SystemExit("http 模式必须显式指定已授权的隔离测试服务 --server-url")
    if args.mode == "compare-files":
        if not args.responses_json.strip():
            raise SystemExit("compare-files 模式必须指定 --responses-json")
        if not Path(args.responses_json).is_file():
            raise SystemExit(f"找不到响应文件：{args.responses_json}")

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    garments_dir = Path(args.garments_dir).resolve()
    catalog_spec_path = Path(args.catalog_spec).resolve()
    if not catalog_spec_path.is_file():
        raise SystemExit(f"找不到商品尺码规范文件：{catalog_spec_path}")
    effective_inventory, cross_diffs = _verify_and_inventory_8sku(garments_dir, DEFAULT_GARMENTS_DIR)
    (out_dir / "effective_assets.json").write_text(
        json.dumps(effective_inventory, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if cross_diffs:
        (out_dir / "cross_version_asset_diff.json").write_text(
            json.dumps({"diff_count": len(cross_diffs), "assets": cross_diffs}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        diff_lines = [
            "# 跨版本资产差异表（相对于默认原版 8-SKU）",
            "",
            "| 资产文件 | 默认原版 SHA-256 | 生效包 SHA-256 | 字节数 | 版本 |",
            "| --- | --- | --- | ---: | --- |",
        ]
        for d in cross_diffs:
            diff_lines.append(
                f"| `{d['relative_file']}` | `{d['default_sha256'][:16]}` | `{d['sha256'][:16]}` | {d['size_bytes']} | `{d['manifest_version'] or '-'}` |"
            )
        (out_dir / "cross_version_asset_diff.md").write_text("\n".join(diff_lines) + "\n", encoding="utf-8")

    presets, products = _load_specs(catalog_spec_path)

    body_cache: dict[str, bytes] = {
        pid: (REPO_DIR / pinfo["asset_file"]).read_bytes()
        for pid, pinfo in presets.items()
        if pid in ("preset-s", "preset-m", "preset-l")
    }
    garment_cache: dict[str, bytes] = {
        aid: (garments_dir / f"{aid}.glb").read_bytes()
        for aid in ("top-001", "top-002", "top-003", "outer-001", "outer-002")
    }

    if args.mode == "normal-audit":
        rpath = Path(args.results_288)
        if not rpath.is_file():
            raise SystemExit(f"找不到 288 组结果文件：{rpath}")
        sample, total_normal = select_normal_audit_sample(rpath, sample_size=args.sample_size)
        body_meshes = {pid: _extract_mesh(raw, ID_BODY) for pid, raw in body_cache.items()}
        inner_memo: dict[tuple[str, str, str], tuple[bytes, dict[str, Any]]] = {}
        audit_rows: list[dict[str, Any]] = []

        for idx, item in enumerate(sample, start=1):
            cid = item["case_id"]
            pid = item["preset"]
            iid, isz = item["inner"], item["inner_size"]
            oid, osz = item["outer"], item["outer_size"]
            in_all = products[iid]["size_chart"]
            out_all = products[oid]["size_chart"]
            b_bytes = body_cache[pid]
            b_meas = presets[pid]

            ikey = (pid, iid, isz)
            if ikey in inner_memo:
                in_bytes, _ = inner_memo[ikey]
            else:
                in_bytes, irep = adapt_garment_glb(
                    garment_cache[iid], b_bytes, slot="inner_top",
                    body_measurements=b_meas, target_size=isz,
                    target_size_chart=in_all[isz], reference_size_chart=in_all["M"],
                    size_chart_all=in_all, reparse_final=True,
                )
                inner_memo[ikey] = (in_bytes, irep.to_dict())

            out_bytes, orep_obj = adapt_garment_glb(
                garment_cache[oid], b_bytes, slot="outerwear",
                body_measurements=b_meas, target_size=osz,
                target_size_chart=out_all[osz], reference_size_chart=out_all["M"],
                size_chart_all=out_all, inner_garment_glb_bytes=in_bytes,
                inner_size_chart=in_all[isz], reparse_final=True,
            )
            orep = orep_obj.to_dict()
            bm = body_meshes[pid]
            im = _extract_mesh(in_bytes, ID_INNER)
            om = _extract_mesh(out_bytes, ID_OUTER)
            cam = build_default_camera(
                (bm.positions.min(axis=0).astype("float64"), bm.positions.max(axis=0).astype("float64")),
                include_bottom=False, width=args.width, height=args.height,
            )
            prefix = out_dir / "png" / f"normal_{idx:02d}_{cid}_{pid}_{iid}_{isz}_{oid}_{osz}"
            mv = evaluate_layered_8view(
                body_mesh=bm, inner_mesh=im, outer_mesh=om, camera=cam,
                save_png_prefix=prefix,
                title_label=f"NORMAL-{idx:02d} {cid}: {pid} {iid}({isz})+{oid}({osz})",
            )
            rec = {
                "rank": idx,
                "case_id": cid,
                "forced": cid in FORCED_NORMAL_IDS,
                "preset": pid,
                "inner": iid,
                "inner_size": isz,
                "outer": oid,
                "outer_size": osz,
                "layer_conflict_level": orep["layer_conflict_level"],
                "recommended_client_action": orep["recommended_client_action"],
                "ext_oi": orep["layer_metrics"]["ext_outer_vs_inner_clip_rate"],
                "ext_io": orep["layer_metrics"]["ext_inner_outside_outer_rate"],
                "obody": orep["collision_final"]["outer_surface_visible_clip_rate"],
                "mean_8view_saer": mv.mean_8view_saer,
                "worst_view_saer": mv.worst_view_saer,
                "worst_azimuth_deg": mv.worst_azimuth_deg,
                "worst_inner_saer": mv.worst_inner_saer,
                "worst_body_saer": mv.worst_body_saer,
                "max_connected_patch_px": mv.max_connected_patch_px,
                "summary_png": mv.summary_image_path,
                "strip_png": mv.strip_image_path,
            }
            audit_rows.append(rec)
            print(
                f"[NORMAL {idx:2d}/{len(sample)}] {cid} {pid} {iid}({isz})+{oid}({osz}) | "
                f"extOI={rec['ext_oi']*100:.2f}% extIO={rec['ext_io']*100:.2f}% OBody={rec['obody']*100:.2f}% | "
                f"SAER mean={mv.mean_8view_saer*100:.2f}% worst={mv.worst_view_saer*100:.2f}%@{mv.worst_azimuth_deg}deg "
                f"(in={mv.worst_inner_saer*100:.2f}% bd={mv.worst_body_saer*100:.2f}%) patch={mv.max_connected_patch_px}px",
                flush=True,
            )

        summary = {
            "total_normal_pool": total_normal,
            "audited_count": len(audit_rows),
            "untested_count": total_normal - len(audit_rows),
            "forced_included": [fid for fid in FORCED_NORMAL_IDS if any(r["case_id"] == fid for r in audit_rows)],
            "covered_presets": sorted({r["preset"] for r in audit_rows}),
            "covered_inners": sorted({r["inner"] for r in audit_rows}),
            "covered_outers": sorted({r["outer"] for r in audit_rows}),
            "rows": audit_rows,
        }
        (out_dir / "normal_audit.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"DONE normal-audit audited={len(audit_rows)}/{total_normal} untested={total_normal - len(audit_rows)} out={out_dir}")
        return 0

    # Shared offline baseline computation for offline / compare-files / http modes
    cases = _select_cases(args.cases)
    baseline_csv_map = _load_summary_csv(Path(args.baseline_csv))
    inner_memo = {}
    offline_rows: list[dict[str, Any]] = []
    for c in cases:
        row = _adapt_case_pair(
            c, presets=presets, products=products,
            body_cache=body_cache, garment_cache=garment_cache,
            inner_memo=inner_memo, include_server_baseline=True,
        )
        csv_ref = baseline_csv_map.get(c["id"])
        if csv_ref:
            row["summary_csv_match"] = (
                csv_ref.get("layer_conflict_level") == row["offline_full"]["layer_conflict_level"]
                and csv_ref.get("recommended_client_action") == row["offline_full"]["recommended_client_action"]
            )
            row["summary_csv_level"] = csv_ref.get("layer_conflict_level")
        else:
            row["summary_csv_match"] = None
        offline_rows.append(row)

    diff_cases = [r["case_id"] for r in offline_rows if r["offline_vs_server_params"]["conflict_differs"]]
    glb_diff_cases = [r["case_id"] for r in offline_rows if r["offline_vs_server_params"]["glb_bytes_differ"]]

    (out_dir / "offline_reconcile.json").write_text(
        json.dumps(
            {
                "mode": args.mode,
                "case_count": len(offline_rows),
                "effective_assets": effective_inventory,
                "cross_version_diff_count": len(cross_diffs),
                "conflict_diff_cases": diff_cases,
                "glb_bytes_diff_cases": glb_diff_cases,
                "http_status": "PENDING_C_DELIVERY" if args.mode == "offline" else args.mode,
                "honesty_note": "离线 recommended_client_action 仅为算法建议值；未连接真服务与客户端前不可宣称已完成弹窗或回滚。",
                "rows": offline_rows,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    fields = [
        "case_id", "preset", "inner", "inner_size", "inner_chest_cm", "outer", "outer_size", "outer_chest_cm",
        "algo_version", "offline_level", "offline_action", "offline_sha16",
        "server_param_level", "server_param_action", "server_param_sha16",
        "conflict_differs", "glb_bytes_differ", "summary_csv_match", "http_status", "diff_reasons",
    ]
    with (out_dir / "offline_reconcile.csv").open("w", newline="", encoding="utf-8") as cf:
        w = csv.DictWriter(cf, fieldnames=fields)
        w.writeheader()
        for r in offline_rows:
            w.writerow({
                "case_id": r["case_id"],
                "preset": r["preset"],
                "inner": r["inner"],
                "inner_size": r["inner_size"],
                "inner_chest_cm": r["inner_dims_cm"].get("chest_cm"),
                "outer": r["outer"],
                "outer_size": r["outer_size"],
                "outer_chest_cm": r["outer_dims_cm"].get("chest_cm"),
                "algo_version": r["offline_full"]["algo_version"],
                "offline_level": r["offline_full"]["layer_conflict_level"],
                "offline_action": r["offline_full"]["recommended_client_action"],
                "offline_sha16": r["offline_full"]["outer_glb_sha256"][:16],
                "server_param_level": r["server_current_params"]["layer_conflict_level"],
                "server_param_action": r["server_current_params"]["recommended_client_action"],
                "server_param_sha16": r["server_current_params"]["outer_glb_sha256"][:16],
                "conflict_differs": r["offline_vs_server_params"]["conflict_differs"],
                "glb_bytes_differ": r["offline_vs_server_params"]["glb_bytes_differ"],
                "summary_csv_match": r["summary_csv_match"],
                "http_status": r["http_status"],
                "diff_reasons": "; ".join(r["offline_vs_server_params"]["diff_reasons"]),
            })

    # Template for B/C delivery
    tpl = {
        "schema_version": 1,
        "instructions": "请 C/B 岗交付隔离测试服务对 POST /v1/garments/adapt 的真实返回（含 cold 与可选 warm 两次返回及 GET 下载校验的 glb_sha256）。",
        "cases": [
            {
                "case_id": r["case_id"],
                "cold": {
                    "cache_key": "<40-hex>",
                    "cache_hit": False,
                    "glb_sha256": "<sha256>",
                    "report": {
                        "algo_version": "<garment-adapt-v2.2>",
                        "layer_conflict_level": "<none|warning|incompatible>",
                        "recommended_client_action": "<render|render_with_warning|keep_previous_and_prompt>",
                        "layer_conflict_reasons": [],
                    },
                },
                "warm": None,
            }
            for r in offline_rows
        ],
    }
    (out_dir / "bc_response_template.json").write_text(json.dumps(tpl, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.mode == "offline":
        print(
            f"DONE offline cases={len(offline_rows)} conflict_diff={diff_cases} "
            f"glb_diff={glb_diff_cases} http=PENDING_C_DELIVERY out={out_dir}"
        )
        return 0

    if args.mode == "compare-files":
        rp = Path(args.responses_json)
        payload = json.loads(rp.read_text(encoding="utf-8"))
        compared = compare_external_responses(
            offline_rows,
            payload,
            require_cold_warm_flags=args.strict and args.check_warm_cache,
            require_both_digests=args.strict,
        )
        _write_compare_outputs(out_dir, compared, "V2.2 离线基线 vs B/C 交付响应对照")
        bad = [r for r in compared if r["status"] != "MATCH"]
        mismatch = sum(1 for r in compared if r["status"] == "MISMATCH")
        unv = sum(1 for r in compared if r["status"] == "UNVERIFIED_LEGACY")
        missing = sum(1 for r in compared if r["status"] == "MISSING")
        print(
            f"DONE compare-files total={len(compared)} match={len(compared)-len(bad)} "
            f"mismatch={mismatch} unverified_legacy={unv} missing={missing} out={out_dir}"
        )
        if args.strict:
            return 1 if bad else 0
        return 1 if mismatch > 0 else 0

    # http mode — strictly requires explicit isolated server URL
    if not args.server_url:
        raise SystemExit("http 模式必须显式指定已授权的隔离测试服务 --server-url")
    base_url = args.server_url.rstrip("/")
    live_cases: list[dict[str, Any]] = []
    http_errors: list[dict[str, str]] = []
    for r in offline_rows:
        try:
            in_resp = _http_json(
                "POST",
                f"{base_url}/v1/garments/adapt",
                token=args.token,
                payload={
                    "product_id": r["inner_product_id"],
                    "preset_id": r["preset"],
                    "size": r["inner_size"],
                },
            )
            in_key = in_resp["cache_key"]
            out_payload = {
                "product_id": r["outer_product_id"],
                "preset_id": r["preset"],
                "size": r["outer_size"],
                "inner_adaptation_key": in_key,
                "expected_inner_product_id": r["inner_product_id"],
                "expected_inner_size": r["inner_size"],
            }
            cold_resp = _http_json("POST", f"{base_url}/v1/garments/adapt", token=args.token, payload=out_payload)
            cold_declared = (cold_resp.get("glb_sha256") or "").strip().lower() or None
            cold_glb = _http_bytes(f"{base_url}/v1/garments/adapted/{cold_resp['cache_key']}", token=args.token)
            cold_magic_ok = len(cold_glb) >= 12 and cold_glb[:4] == b"glTF"
            cold_resp["declared_glb_sha256"] = cold_declared
            cold_resp["downloaded_glb_sha256"] = _sha256(cold_glb)
            cold_resp["glb_magic_ok"] = cold_magic_ok
            if not cold_magic_ok:
                http_errors.append({"case_id": r["case_id"], "error": "cold GLB header corrupted"})

            warm_resp = None
            if args.check_warm_cache:
                warm_resp = _http_json("POST", f"{base_url}/v1/garments/adapt", token=args.token, payload=out_payload)
                warm_declared = (warm_resp.get("glb_sha256") or "").strip().lower() or None
                warm_glb = _http_bytes(f"{base_url}/v1/garments/adapted/{warm_resp['cache_key']}", token=args.token)
                warm_magic_ok = len(warm_glb) >= 12 and warm_glb[:4] == b"glTF"
                warm_resp["declared_glb_sha256"] = warm_declared
                warm_resp["downloaded_glb_sha256"] = _sha256(warm_glb)
                warm_resp["glb_magic_ok"] = warm_magic_ok
                if not warm_magic_ok:
                    http_errors.append({"case_id": r["case_id"], "error": "warm GLB header corrupted"})

            live_cases.append({"case_id": r["case_id"], "cold": cold_resp, "warm": warm_resp})
        except (urllib.error.URLError, KeyError, ValueError, OSError) as exc:
            print(f"[HTTP-FAIL] case={r['case_id']}: {exc}", flush=True)
            http_errors.append({"case_id": r["case_id"], "error": str(exc)})
            live_cases.append({"case_id": r["case_id"], "cold": None, "warm": None})

    (out_dir / "raw_http_responses.json").write_text(
        json.dumps({"server_url": base_url, "errors": http_errors, "cases": live_cases}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    compared = compare_external_responses(
        offline_rows,
        {"cases": live_cases},
        require_cold_warm_flags=args.strict and args.check_warm_cache,
        require_both_digests=args.strict,
    )
    _write_compare_outputs(out_dir, compared, f"V2.2 离线基线 vs 隔离测试服务 ({base_url}) 对照")
    bad = [x for x in compared if x["status"] != "MATCH"]
    mismatch = sum(1 for x in compared if x["status"] == "MISMATCH")
    print(
        f"DONE http total={len(compared)} match={len(compared)-len(bad)} "
        f"mismatch={mismatch} errors={len(http_errors)} out={out_dir}"
    )
    if args.strict:
        return 1 if (bad or http_errors) else 0
    return 1 if mismatch > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
