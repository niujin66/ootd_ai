"""Replaceable AI recommender adapter with strict output validation (task 5).

- The model only ever receives the current version's *available* garment
  IDs + color/style tags plus the scene and preference.  No photos, no body
  assets, no person data are sent.
- The model is constrained to return a structured result: a garment ID and a
  short reason, or no_match.  The server independently validates structure,
  ID membership, availability and the person/catalog binding; it never trusts
  the model to follow the prompt.
- mode=ai is used only for a real, successful, validated model call.
  Failures surface as errors (502/503); the server never silently substitutes
  a rule-based result and labels it ai.
- API keys live only in server-side env/local config, never in Android,
  source code, or logs.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Sequence

import httpx

SERVER_DIR = Path(__file__).resolve().parent
REPO_DIR = SERVER_DIR.parent


class RecommenderError(Exception):
    """Base class for recommender failures."""


class RecommenderTimeoutError(RecommenderError):
    """Provider did not answer within the configured timeout (503)."""


class RecommenderUpstreamError(RecommenderError):
    """Provider answered with an HTTP/transport error (503)."""


class InvalidModelOutputError(RecommenderError):
    """Output failed structure/ID validation (502)."""


class RateLimitError(RecommenderError):
    """Configured call/cost cap would be exceeded (503)."""


def build_prompt(candidates: Sequence[dict], scene: str, preference: str) -> list[dict]:
    """Build the system/user prompt for an OpenAI-compatible chat API."""
    garment_list = [
        {
            "id": candidate["asset_id"],
            "display_name": candidate.get("display_name"),
            "tags": candidate.get("tags", []),
            "slot": candidate.get("slot", "inner_top"),
            "layer": candidate.get("layer", 1),
            "covers_slots": candidate.get("covers_slots", []),
        }
        for candidate in candidates
    ]
    system = (
        "你是「衣序 OOTD AI」的穿搭推荐助手。你的衣柜清单只包含当前版本可用衣物，"
        "必须且只能从清单中选择合适衣物。"
        "只输出一个严格 JSON 对象：{\"garment_id\": \"<主推ID>\" 或 null, "
        "\"outfit_garment_ids\": [\"<ID>\", ...], \"reason\": \"一句简短理由\"}。"
        "若含多槽位（inner_top/bottom/outerwear），outfit_garment_ids 按 layer 从低到高组合，"
        "同一 slot 至多选一件；若清单中没有合适的衣物，garment_id 必须为 null 且 outfit_garment_ids 为 []，reason 说明原因。"
        "不得输出 JSON 以外的内容，不得引入清单外的衣物，不得改变输出协议。"
    )
    user = (
        f"场合：{scene}\n"
        f"偏好：{preference}\n"
        f"可用衣物：{json.dumps(garment_list, ensure_ascii=False)}"
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def validate_model_output(
    text: str,
    candidate_ids: set[str],
    candidate_slots: dict[str, str] | None = None,
) -> tuple[bool, dict]:
    """Validate the model's raw output against the allowed candidates.

    Returns (ok, result) where result is either
    {"status": "ok"/"no_match", "garment_id": ..., "outfit_garment_ids": [...], "reason": ...}
    or {"error": "<message>"}.
    """
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return False, {"error": "模型输出不是合法 JSON"}
    if not isinstance(data, dict):
        return False, {"error": "模型输出必须是 JSON 对象"}
    # R06：garment_id 键必须显式存在；缺键按协议错误处理，不能滑成 no_match。
    if "garment_id" not in data:
        return False, {"error": "模型输出缺少 garment_id 字段"}
    reason = data.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        return False, {"error": "模型输出缺少非空的 reason"}
    garment_id = data["garment_id"]
    if garment_id is None:
        return True, {
            "status": "no_match",
            "garment_id": None,
            "outfit_garment_ids": [],
            "reason": reason.strip(),
        }
    if not isinstance(garment_id, str):
        return False, {"error": f"模型输出的 garment_id 类型错误：{garment_id!r}"}
    if garment_id not in candidate_ids:
        return False, {"error": f"模型返回未知或不可用的衣物 ID：{garment_id!r}"}

    raw_outfit = data.get("outfit_garment_ids")
    if raw_outfit is None:
        outfit_ids = [garment_id]
    else:
        if not isinstance(raw_outfit, list) or not all(isinstance(x, str) for x in raw_outfit):
            return False, {"error": "模型输出的 outfit_garment_ids 必须是字符串数组"}
        seen_slots: set[str] = set()
        outfit_ids: list[str] = []
        for gid in raw_outfit:
            if gid not in candidate_ids:
                return False, {"error": f"模型返回未知或不可用的套装衣物 ID：{gid!r}"}
            if gid in outfit_ids:
                return False, {"error": f"模型返回重复的套装衣物 ID：{gid!r}"}
            if candidate_slots is not None and gid in candidate_slots:
                slot = candidate_slots[gid]
                if slot in seen_slots:
                    return False, {"error": f"模型在同槽位 {slot} 返回了多件衣物"}
                seen_slots.add(slot)
            outfit_ids.append(gid)
        if garment_id not in outfit_ids:
            outfit_ids.insert(0, garment_id)

    return True, {
        "status": "ok",
        "garment_id": garment_id,
        "outfit_garment_ids": outfit_ids,
        "reason": reason.strip(),
    }


def check_daily_cap(conn, day: str, cap: int) -> None:
    """Atomically reserve one slot against the daily cap (persisted in SQLite).

    R10：检查与增加合并成一条 INSERT..ON CONFLICT..RETURNING 语句，正式调用前先占额度，
    避免两个请求都读到同一个剩余量、然后双双越过上限。超限的这次占用会回退，被拒绝的
    请求不消耗额度。这条边界只在单进程内串行（SQLite 单写者）；跨进程串行不在演示范围内。
    """
    row = conn.execute(
        "INSERT INTO recommender_usage (day, calls) VALUES (?, 1) "
        "ON CONFLICT(day) DO UPDATE SET calls = calls + 1 "
        "RETURNING calls",
        (day,),
    ).fetchone()
    if row["calls"] > cap:
        conn.execute(
            "UPDATE recommender_usage SET calls = calls - 1 WHERE day=?", (day,)
        )
        raise RateLimitError(f"当日 AI 调用已达上限 {cap} 次")


def check_minute_cap(stamps: list[float], now: float, cap: int) -> None:
    """Count a call against the in-process per-minute cap (sliding window)."""
    cutoff = now - 60.0
    stamps[:] = [stamp for stamp in stamps if stamp > cutoff]
    if len(stamps) >= cap:
        raise RateLimitError("每分钟 AI 调用已达上限")
    stamps.append(now)


class AIModelRecommender:
    """OpenAI-compatible chat-completions adapter (e.g. DeepSeek API)."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout_seconds: float = 12.0,
        client: httpx.Client | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self._client = client if client is not None else httpx.Client(timeout=timeout_seconds)

    def recommend(self, candidates: Sequence[dict], scene: str, preference: str):
        from dataclasses import dataclass

        @dataclass
        class ModelCall:
            status: str
            garment_id: str | None
            outfit_garment_ids: list[str]
            reason: str
            latency_seconds: float
            usage: dict | None
            raw: str

        started = time.perf_counter()
        payload = {
            "model": self.model,
            "messages": build_prompt(candidates, scene, preference),
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        try:
            response = self._client.post(
                f"{self.base_url}/chat/completions", headers=headers, json=payload
            )
        except httpx.TimeoutException as exc:
            raise RecommenderTimeoutError(f"模型调用超时（>{self.timeout_seconds}s）") from exc
        except httpx.HTTPError as exc:
            raise RecommenderUpstreamError(f"模型服务连接失败：{exc}") from exc
        latency = round(time.perf_counter() - started, 4)
        if response.status_code >= 400:
            raise RecommenderUpstreamError(
                f"模型服务返回 HTTP {response.status_code}"
            )
        try:
            body = response.json()
            content = body["choices"][0]["message"]["content"]
            usage = body.get("usage")
        except (KeyError, TypeError, ValueError, IndexError) as exc:
            raise InvalidModelOutputError("模型返回缺少 choices/message/content 字段") from exc

        candidate_ids = {c["asset_id"] for c in candidates}
        candidate_slots = {c["asset_id"]: c.get("slot", "inner_top") for c in candidates}
        valid, result = validate_model_output(content, candidate_ids, candidate_slots=candidate_slots)
        if not valid:
            raise InvalidModelOutputError(result["error"])
        return ModelCall(
            status=result["status"],
            garment_id=result["garment_id"],
            outfit_garment_ids=result.get("outfit_garment_ids") or [],
            reason=result["reason"],
            latency_seconds=latency,
            usage=usage,
            raw=content,
        )


def create_recommender_from_env() -> "AIModelRecommender":
    """Build the adapter from server-side environment configuration."""
    base_url = os.environ.get("OOTD_AI_BASE_URL", "").strip()
    api_key = os.environ.get("OOTD_AI_API_KEY", "").strip()
    model = os.environ.get("OOTD_AI_MODEL", "").strip()
    if not (base_url and api_key and model):
        raise RecommenderError(
            "AI 模式未配置：缺少 OOTD_AI_BASE_URL / OOTD_AI_API_KEY / OOTD_AI_MODEL"
        )
    # R10：默认 12s，短于 Android 客户端的 20s 读超时，保证服务端先返回 503。
    timeout = float(os.environ.get("OOTD_AI_TIMEOUT_SECONDS", "12"))
    return AIModelRecommender(base_url=base_url, api_key=api_key, model=model, timeout_seconds=timeout)


def append_call_log(entry: dict) -> None:
    """Append one call record to the local JSONL log (no secrets inside)."""
    log_path = Path(os.environ.get("OOTD_CALL_LOG") or (REPO_DIR / "outputs" / "recommender-calls.jsonl"))
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")