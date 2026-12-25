"""Deterministic garment size & fit ease evaluator (V2 C-3).

Compares flat-lay garment measurements from ``merchant_products.size_chart_json``
against target body measurements and returns the best-matching size plus
per-region ease labels (chest/shoulder/length for tops & outerwear;
waist/hip/length for bottoms).

Honesty boundary: this is a deterministic flat-lay ease calculation, NOT a
dynamic cloth-physics or fabric-stretch simulation.  Every response includes an
explicit reference disclaimer.
"""

from __future__ import annotations

from typing import Any

DISCLAIMER_ZH = (
    "基于标准平铺尺码表与人体围度参考估算，不含布料弹力与动态物理仿真，"
    "最终请结合个人穿搭偏好选择。"
)

_SIZE_RANK = {
    "XXS": 0,
    "XS": 1,
    "S": 2,
    "M": 3,
    "L": 4,
    "XL": 5,
    "XXL": 6,
    "2XL": 6,
    "XXXL": 7,
    "3XL": 7,
    "4XL": 8,
}

# Ideal ease ranges in cm (garment_cm - body_cm)
_UPPER_CHEST_EASE = {
    "inner_top": (4.0, 10.0),
    "outerwear": (14.0, 22.0),
}
_RELAXED_TOP_CHEST_EASE = (10.0, 18.0)
_BOTTOM_WAIST_EASE = (2.0, 6.0)
_BOTTOM_HIP_EASE = (6.0, 14.0)

_RELAXED_TAGS = frozenset({"oversize", "oversized", "loose", "relaxed", "hoodie", "宽松", "落肩"})

_FIT_TYPE_OFFSET_CM: dict[str, float] = {
    "slim": -2.5,
    "regular": 0.0,
    "relaxed": 4.0,
    "oversized": 7.5,
}
_STRETCH_EASE_ALLOWANCE_CM: dict[str, float] = {
    "none": 0.0,
    "low": 1.0,
    "medium": 2.5,
    "high": 4.0,
}
_PREFERENCE_OFFSET_CM: dict[str, float] = {
    "修身": -2.5,
    "slim": -2.5,
    "合身": 0.0,
    "regular": 0.0,
    "微宽松": 2.5,
    "relaxed": 2.5,
    "宽松": 5.0,
    "loose": 5.0,
}


def _to_positive_float(val: Any) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    return num if num > 0 else None


def normalize_body_measurements(raw: dict[str, Any] | None) -> dict[str, float]:
    """Accept flat measurements dict or nested manifest ``{'measured': {...}}``."""
    if not isinstance(raw, dict):
        return {}
    source = raw
    for key in ("measured", "target"):
        nested = raw.get(key)
        if isinstance(nested, dict) and any(
            k in nested for k in ("chest_cm", "waist_cm", "hip_cm", "height_cm")
        ):
            source = nested
            break
    out: dict[str, float] = {}
    for field in ("height_cm", "weight_kg", "chest_cm", "waist_cm", "hip_cm", "shoulder_cm"):
        parsed = _to_positive_float(source.get(field))
        if parsed is not None:
            out[field] = parsed
    return out


def _size_sort_key(size_label: str) -> tuple[int, str]:
    upper = str(size_label).strip().upper()
    if upper in _SIZE_RANK:
        return (_SIZE_RANK[upper], upper)
    try:
        return (100 + int(float(upper)), upper)
    except ValueError:
        return (999, upper)


def _range_penalty(ease: float, lo: float, hi: float, *, tight_weight: float = 2.6, loose_weight: float = 1.0) -> float:
    """Asymmetric penalty: negative/under-ease hurts much more than moderate extra room."""
    if ease < 0:
        return abs(ease) * (tight_weight * 1.6) + (lo * tight_weight)
    if ease < lo:
        return (lo - ease) * tight_weight
    if ease > hi:
        return (ease - hi) * loose_weight
    # Small preference toward the midpoint inside the ideal band
    mid = (lo + hi) / 2.0
    return abs(ease - mid) * 0.08


def _label_chest_ease(ease: float, lo: float, hi: float) -> str:
    if ease < 0:
        return "明显偏紧"
    if ease < lo * 0.6:
        return "偏修身紧绷"
    if ease < lo:
        return "偏修身合体"
    if ease <= hi:
        return "适中宽松" if lo >= 12.0 else "合身舒适"
    if ease <= hi + 6.0:
        return "偏宽松"
    return "明显宽松"


def _label_shoulder_ease(ease: float) -> str:
    if ease < -1.0:
        return "偏窄偏紧"
    if ease < 2.0:
        return "合肩利落"
    if ease <= 6.5:
        return "微落肩"
    return "明显落肩"


def _label_waist_ease(ease: float) -> str:
    if ease < 0:
        return "明显偏紧"
    if ease < 2.0:
        return "贴合偏修身"
    if ease <= 6.0:
        return "适中合身"
    if ease <= 10.0:
        return "偏宽松舒适"
    return "偏肥（建议配腰带）"


def _label_hip_ease(ease: float) -> str:
    if ease < 2.0:
        return "偏紧束缚"
    if ease < 6.0:
        return "修身贴合"
    if ease <= 14.0:
        return "适中宽松"
    return "宽松廓形"


def _label_upper_length(length_cm: float, height_cm: float | None) -> str:
    if height_cm is None:
        return f"衣长约 {length_cm:.0f} cm"
    # Reference hip-top/trouser-waist line ≈ 0.37 * height_cm from shoulder seam (HPS)
    ref_line = height_cm * 0.37
    diff = length_cm - ref_line
    if diff >= 2.0:
        return f"盖过腰胯线约 {round(diff)} cm"
    if diff <= -3.0:
        return f"偏短利落（高于胯线约 {round(-diff)} cm）"
    return "衣长齐胯位置适中"


def _label_bottom_length(length_cm: float, height_cm: float | None) -> str:
    if height_cm is None:
        return f"裤长约 {length_cm:.0f} cm"
    # Reference full outer-leg length ≈ 0.59 * height_cm
    ref_leg = height_cm * 0.59
    diff = length_cm - ref_leg
    if diff >= 4.0:
        return f"偏长堆褶（约长出 {round(diff)} cm）"
    if diff <= -3.0:
        return f"九分/偏短利落（约短 {round(-diff)} cm）"
    return "齐脚踝裤长适中"


def _score_upper_size(
    garment: dict[str, Any],
    body: dict[str, float],
    slot: str,
    relaxed: bool,
    *,
    band_shift: float = 0.0,
    stretch_bonus: float = 0.0,
) -> tuple[float, dict[str, Any]] | None:
    base_lo, base_hi = _UPPER_CHEST_EASE.get(slot, (4.0, 10.0))
    if slot == "inner_top" and relaxed:
        base_lo, base_hi = _RELAXED_TOP_CHEST_EASE
    lo = max(1.0, base_lo + band_shift - stretch_bonus)
    hi = max(lo + 3.0, base_hi + band_shift)

    chest_g = _to_positive_float(garment.get("chest_cm"))
    shoulder_g = _to_positive_float(garment.get("shoulder_cm"))
    length_g = _to_positive_float(garment.get("length_cm"))

    details: dict[str, Any] = {}
    score = 0.0
    matched_dims = 0

    if chest_g is not None and "chest_cm" in body:
        ease = round(chest_g - body["chest_cm"], 1)
        score += _range_penalty(ease, lo, hi)
        details["chest"] = {
            "garment_cm": round(chest_g, 1),
            "body_cm": round(body["chest_cm"], 1),
            "ease_cm": ease,
            "label": _label_chest_ease(ease, lo, hi),
        }
        matched_dims += 1

    if shoulder_g is not None and "shoulder_cm" in body:
        ease = round(shoulder_g - body["shoulder_cm"], 1)
        sh_lo, sh_hi = (2.0, 6.5) if (slot == "outerwear" or relaxed) else (0.0, 4.0)
        score += _range_penalty(ease, sh_lo, sh_hi, tight_weight=2.0, loose_weight=0.7) * 0.7
        details["shoulder"] = {
            "garment_cm": round(shoulder_g, 1),
            "body_cm": round(body["shoulder_cm"], 1),
            "ease_cm": ease,
            "label": _label_shoulder_ease(ease),
        }
        matched_dims += 1

    if length_g is not None:
        details["length"] = {
            "garment_cm": round(length_g, 1),
            "label": _label_upper_length(length_g, body.get("height_cm")),
        }

    if matched_dims == 0:
        return None
    return score, details


def _score_bottom_size(
    garment: dict[str, Any],
    body: dict[str, float],
    *,
    band_shift: float = 0.0,
    stretch_bonus: float = 0.0,
) -> tuple[float, dict[str, Any]] | None:
    waist_g = _to_positive_float(garment.get("waist_cm"))
    hip_g = _to_positive_float(garment.get("hip_cm"))
    length_g = _to_positive_float(garment.get("length_cm") or garment.get("outseam_cm"))

    details: dict[str, Any] = {}
    score = 0.0
    matched_dims = 0

    if waist_g is not None and "waist_cm" in body:
        ease = round(waist_g - body["waist_cm"], 1)
        w_lo = max(0.0, _BOTTOM_WAIST_EASE[0] + band_shift * 0.4 - stretch_bonus * 0.7)
        w_hi = max(w_lo + 2.0, _BOTTOM_WAIST_EASE[1] + band_shift * 0.6)
        score += _range_penalty(ease, w_lo, w_hi, tight_weight=3.0, loose_weight=1.1)
        details["waist"] = {
            "garment_cm": round(waist_g, 1),
            "body_cm": round(body["waist_cm"], 1),
            "ease_cm": ease,
            "label": _label_waist_ease(ease),
        }
        matched_dims += 1

    if hip_g is not None and "hip_cm" in body:
        ease = round(hip_g - body["hip_cm"], 1)
        h_lo = max(2.0, _BOTTOM_HIP_EASE[0] + band_shift * 0.6 - stretch_bonus * 0.8)
        h_hi = max(h_lo + 3.0, _BOTTOM_HIP_EASE[1] + band_shift * 0.8)
        score += _range_penalty(ease, h_lo, h_hi, tight_weight=2.4, loose_weight=0.9) * 0.85
        details["hip"] = {
            "garment_cm": round(hip_g, 1),
            "body_cm": round(body["hip_cm"], 1),
            "ease_cm": ease,
            "label": _label_hip_ease(ease),
        }
        matched_dims += 1

    if length_g is not None:
        details["length"] = {
            "garment_cm": round(length_g, 1),
            "label": _label_bottom_length(length_g, body.get("height_cm")),
        }

    if matched_dims == 0:
        return None
    return score, details


def _build_fit_summary(slot: str, details: dict[str, Any]) -> str:
    if slot == "bottom":
        parts = []
        if "waist" in details:
            parts.append(f"腰围{details['waist']['label']}")
        if "hip" in details:
            parts.append(f"臀围{details['hip']['label']}")
        if "length" in details:
            parts.append(details["length"]["label"])
        return "，".join(parts) if parts else "已按平铺尺码匹配"
    parts = []
    if "chest" in details:
        parts.append(f"整体{details['chest']['label']}")
    if "shoulder" in details:
        parts.append(f"肩部{details['shoulder']['label']}")
    if "length" in details and "chest" not in details:
        parts.append(details["length"]["label"])
    return "，".join(parts) if parts else "已按平铺尺码匹配"


def evaluate_fit(
    *,
    product_id: str,
    slot: str,
    size_chart: dict[str, Any] | None,
    body_measurements: dict[str, Any] | None,
    tags: list[str] | None = None,
    display_name: str = "",
    fit_type: str | None = None,
    stretch: str = "none",
    fit_preference: str | None = None,
) -> dict[str, Any]:
    """Evaluate every size in ``size_chart`` and return an explainable recommendation."""
    if not isinstance(size_chart, dict) or not size_chart:
        raise ValueError("该商品尚未录入尺码表（size_chart），暂无法评估推荐尺码")

    body = normalize_body_measurements(body_measurements)
    if not body:
        raise ValueError("缺少有效人体围度数据（body_measurements）")

    norm_slot = (slot or "inner_top").strip().lower()
    if norm_slot not in ("inner_top", "outerwear", "bottom"):
        raise ValueError(f"不支持的服装槽位：{slot!r}")

    tag_tokens = {str(t).strip().lower() for t in (tags or []) if str(t).strip()}
    name_lower = (display_name or "").lower()
    relaxed = bool(tag_tokens & _RELAXED_TAGS) or any(
        kw in name_lower for kw in ("宽松", "落肩", "卫衣", "oversize")
    )

    norm_fit_type = (fit_type or ("relaxed" if relaxed else "regular")).strip().lower()
    norm_stretch = (stretch or "none").strip().lower()
    norm_pref = (fit_preference or "").strip().lower()
    band_shift = _FIT_TYPE_OFFSET_CM.get(norm_fit_type, 0.0) + _PREFERENCE_OFFSET_CM.get(norm_pref, 0.0)
    stretch_bonus = _STRETCH_EASE_ALLOWANCE_CM.get(norm_stretch, 0.0)

    expected_fields = ("waist_cm", "hip_cm", "height_cm") if norm_slot == "bottom" else ("chest_cm", "shoulder_cm", "height_cm")
    missing_measurements = [f for f in expected_fields if f not in body]
    data_completeness = round((len(expected_fields) - len(missing_measurements)) / len(expected_fields), 2)

    scored: list[tuple[float, str, dict[str, Any]]] = []
    for raw_size, raw_dims in sorted(size_chart.items(), key=lambda kv: _size_sort_key(kv[0])):
        if not isinstance(raw_dims, dict):
            continue
        res = (
            _score_bottom_size(raw_dims, body, band_shift=band_shift, stretch_bonus=stretch_bonus)
            if norm_slot == "bottom"
            else _score_upper_size(raw_dims, body, norm_slot, relaxed, band_shift=band_shift, stretch_bonus=stretch_bonus)
        )
        if res is None:
            continue
        score, details = res
        scored.append((score, str(raw_size).strip(), details))

    if not scored:
        expected_dims = "waist_cm/hip_cm" if norm_slot == "bottom" else "chest_cm/shoulder_cm"
        raise ValueError(
            f"尺码表与人体围度缺少可比较的共同维度（{norm_slot} 需要 {expected_dims}）"
        )

    scored.sort(key=lambda item: (item[0], _size_sort_key(item[1])))
    best_score, best_size, best_details = scored[0]
    alternatives = [
        {
            "size": sz,
            "fit_summary": _build_fit_summary(norm_slot, det),
            "details": det,
            "score": round(sc, 2),
        }
        for sc, sz, det in scored[1:]
    ]
    risks: list[str] = []
    for region, label_zh in (("chest", "胸围"), ("waist", "腰围"), ("hip", "臀围"), ("shoulder", "肩宽")):
        if region in best_details and float(best_details[region].get("ease_cm", 0.0)) < 0:
            risks.append(f"{label_zh}余量为负（{best_details[region]['ease_cm']} cm），存在明显偏紧风险")
    if missing_measurements:
        risks.append(f"缺少人体参数：{', '.join(missing_measurements)}，本次按可用维度估算")

    alt_size = alternatives[0]["size"] if alternatives else None
    summary = _build_fit_summary(norm_slot, best_details)
    explanation = f"推荐 {best_size} 码：{summary}"
    if alt_size is not None:
        explanation += f"；若偏好略有不同，可备选 {alt_size} 码（{alternatives[0]['fit_summary']}）"
    if risks:
        explanation += f"。注意：{risks[0]}"

    return {
        "product_id": product_id,
        "slot": norm_slot,
        "recommended_size": best_size,
        "alternative_size": alt_size,
        "fit_summary": summary,
        "explanation": explanation,
        "details": best_details,
        "alternatives": alternatives,
        "risks": risks,
        "missing_measurements": missing_measurements,
        "data_completeness": data_completeness,
        "fit_type": norm_fit_type,
        "stretch": norm_stretch,
        "fit_preference": fit_preference,
        "disclaimer": DISCLAIMER_ZH,
        "score": round(best_score, 2),
    }
