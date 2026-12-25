"""Shared layered-outfit decision evaluator for both try-on room and public share.

Aligns 1:1 with ``web/src/v2ConsumerBar.ts::resolveLayeredDecision`` so public share
rendering never diverges from the interactive try-on room rules. No garment-id
special cases are allowed here.
"""

from __future__ import annotations

from typing import Any

UNVERIFIED_REASON = "叠穿尚未校验（服务端未返回完整叠穿判定字段）"
INCOMPATIBLE_OUTER_MESSAGE = "这件外套与内搭尺码冲突，暂未展示"
INNER_UNAVAILABLE_OUTER_MESSAGE = "内搭不可用，无法校验外套叠穿安全性，暂未展示"


def evaluate_layered_decision(report: dict[str, Any] | None, *, has_inner: bool) -> dict[str, Any]:
    """Classify an outerwear adaptation report into a unified client/share decision.

    Returns dict with keys:
      - ``level``: ``"none" | "warning" | "incompatible" | "unverified"``
      - ``validation_status``: ``"verified" | "unverified" | "not_applicable"``
      - ``recommended_client_action``: ``"render" | "render_with_warning" | "keep_previous_and_prompt"``
      - ``block_outer_in_share``: ``bool``
      - ``is_unverified``: ``bool``
      - ``reasons``: ``list[str]``
    """
    if not has_inner:
        return {
            "level": "none",
            "validation_status": "not_applicable",
            "recommended_client_action": "render",
            "block_outer_in_share": False,
            "is_unverified": False,
            "reasons": [],
        }

    rep = report if isinstance(report, dict) else {}
    raw_action = rep.get("recommended_client_action")
    raw_level = rep.get("layer_conflict_level")
    val_status = rep.get("layer_validation_status")
    raw_reasons = rep.get("layer_conflict_reasons")
    reasons = [str(r).strip() for r in (raw_reasons or []) if str(r).strip()]

    if not raw_action or not raw_level or raw_level == "unverified" or val_status == "unverified":
        return {
            "level": "unverified",
            "validation_status": "unverified",
            "recommended_client_action": "render_with_warning",
            "block_outer_in_share": False,
            "is_unverified": True,
            "reasons": reasons or [UNVERIFIED_REASON],
        }

    if raw_level == "incompatible" or raw_action == "keep_previous_and_prompt":
        return {
            "level": "incompatible",
            "validation_status": str(val_status or "verified"),
            "recommended_client_action": "keep_previous_and_prompt",
            "block_outer_in_share": True,
            "is_unverified": False,
            "reasons": reasons or [INCOMPATIBLE_OUTER_MESSAGE],
        }

    if raw_level == "warning" or raw_action == "render_with_warning":
        return {
            "level": "warning",
            "validation_status": str(val_status or "verified"),
            "recommended_client_action": "render_with_warning",
            "block_outer_in_share": False,
            "is_unverified": False,
            "reasons": reasons,
        }

    return {
        "level": "none",
        "validation_status": str(val_status or "verified"),
        "recommended_client_action": "render",
        "block_outer_in_share": False,
        "is_unverified": False,
        "reasons": reasons,
    }
