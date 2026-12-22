"""Degradable weather context adapter for AI Stylist 2.0 (V2 C-4).

Sources (in priority order):
1. Client-supplied structured weather dict (zero external HTTP call);
2. Live OpenWeatherMap-compatible lookup when ``OOTD_WEATHER_API_KEY`` is set
   and a city name is provided (10-minute in-memory TTL cache, short timeout);
3. Graceful ``None`` fallback when unconfigured, offline, or upstream errors —
   weather must NEVER block core try-on or recommendation flows.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any

import httpx

logger = logging.getLogger(__name__)

_CACHE_TTL_SECONDS = 600.0
_CACHE_LOCK = threading.Lock()
_WEATHER_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}

# Base temperature (°C) below which outerwear is recommended, adjusted by user sensitivity
_BASE_OUTERWEAR_TEMP_C = 18.0
_SENSITIVITY_OFFSET_C = {
    "cold": 4.0,   # gets cold easily -> suggest outerwear up to 22°C
    "normal": 0.0,
    "hot": -3.0,   # runs warm -> suggest outerwear below 15°C
}


def _to_float(val: Any) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    return num


def clear_weather_cache() -> None:
    with _CACHE_LOCK:
        _WEATHER_CACHE.clear()


def build_weather_context(
    raw: dict[str, Any],
    *,
    source: str = "client",
    warm_sensitivity: str = "normal",
) -> dict[str, Any]:
    """Normalize weather fields and derive an honest clothing advisory."""
    city = str(raw.get("city") or "").strip()
    temp_c = _to_float(raw.get("temp_c"))
    temp_min_c = _to_float(raw.get("temp_min_c"))
    temp_max_c = _to_float(raw.get("temp_max_c"))
    rain_prob = _to_float(raw.get("rain_prob"))
    condition = str(raw.get("condition") or "").strip()

    if rain_prob is not None:
        # Accept either [0, 1] fraction or [0, 100] percentage
        if rain_prob > 1.0:
            rain_prob = rain_prob / 100.0
        rain_prob = max(0.0, min(1.0, rain_prob))

    temp_diff_c: float | None = None
    if temp_min_c is not None and temp_max_c is not None and temp_max_c >= temp_min_c:
        temp_diff_c = round(temp_max_c - temp_min_c, 1)

    threshold = _BASE_OUTERWEAR_TEMP_C + _SENSITIVITY_OFFSET_C.get(warm_sensitivity, 0.0)
    suggest_outerwear = False
    notes: list[str] = []

    if temp_c is not None:
        if temp_c <= threshold:
            suggest_outerwear = True
            notes.append(f"气温约 {temp_c:.0f}°C 偏凉，建议叠穿外套")
        elif temp_c >= threshold + 8.0:
            notes.append(f"气温约 {temp_c:.0f}°C 偏暖，优先清爽透气单品")
        else:
            notes.append(f"气温约 {temp_c:.0f}°C 适中")

    if temp_diff_c is not None and temp_diff_c >= 8.0:
        suggest_outerwear = True
        notes.append(f"昼夜温差 {temp_diff_c:.0f}°C，方便穿脱的外套更稳妥")

    if rain_prob is not None and rain_prob >= 0.4:
        notes.append(f"降雨概率 {round(rain_prob * 100)}%，留意耐脏防风")
    elif condition and any(kw in condition for kw in ("雨", "雪", "风", "rain", "snow", "wind")):
        if any(kw in condition for kw in ("风", "雨", "雪", "rain", "snow", "wind")):
            suggest_outerwear = True
        notes.append(f"天气{condition}")

    if warm_sensitivity == "cold":
        notes.append("已按怕冷体感提高保暖权重")
    elif warm_sensitivity == "hot":
        notes.append("已按易热体感优先轻薄透气")

    advisory = "，".join(notes) if notes else (condition or "常规天气")
    return {
        "city": city or None,
        "temp_c": round(temp_c, 1) if temp_c is not None else None,
        "temp_min_c": round(temp_min_c, 1) if temp_min_c is not None else None,
        "temp_max_c": round(temp_max_c, 1) if temp_max_c is not None else None,
        "temp_diff_c": temp_diff_c,
        "rain_prob": round(rain_prob, 2) if rain_prob is not None else None,
        "condition": condition or None,
        "source": source,
        "suggest_outerwear": suggest_outerwear,
        "advisory": advisory,
    }


def fetch_weather_by_city(
    city: str,
    *,
    warm_sensitivity: str = "normal",
    client: httpx.Client | None = None,
) -> dict[str, Any] | None:
    """Fetch live weather for ``city`` when ``OOTD_WEATHER_API_KEY`` is configured; fail silently."""
    cleaned_city = (city or "").strip()
    api_key = os.environ.get("OOTD_WEATHER_API_KEY", "").strip()
    if not cleaned_city or not api_key:
        return None

    cache_key = cleaned_city.lower()
    now = time.monotonic()
    with _CACHE_LOCK:
        cached = _WEATHER_CACHE.get(cache_key)
        if cached is not None and cached[0] > now:
            return build_weather_context(
                cached[1], source="live_cache", warm_sensitivity=warm_sensitivity
            )

    base_url = os.environ.get(
        "OOTD_WEATHER_BASE_URL", "https://api.openweathermap.org/data/2.5"
    ).rstrip("/")
    timeout = float(os.environ.get("OOTD_WEATHER_TIMEOUT_SECONDS", "3.0"))

    owns_client = client is None
    http_client = client if client is not None else httpx.Client(timeout=timeout)
    try:
        resp = http_client.get(
            f"{base_url}/weather",
            params={"q": cleaned_city, "appid": api_key, "units": "metric", "lang": "zh_cn"},
        )
        if resp.status_code >= 400:
            logger.warning("weather lookup HTTP %s for city=%s", resp.status_code, cleaned_city)
            return None
        data = resp.json()
        main = data.get("main") or {}
        weather_list = data.get("weather") or []
        condition = ""
        if isinstance(weather_list, list) and weather_list and isinstance(weather_list[0], dict):
            condition = str(weather_list[0].get("description") or weather_list[0].get("main") or "")
        rain_obj = data.get("rain") or {}
        rain_prob = 0.7 if isinstance(rain_obj, dict) and float(rain_obj.get("1h") or 0) > 0 else 0.0
        raw_norm = {
            "city": data.get("name") or cleaned_city,
            "temp_c": main.get("temp"),
            "temp_min_c": main.get("temp_min"),
            "temp_max_c": main.get("temp_max"),
            "rain_prob": rain_prob,
            "condition": condition,
        }
        with _CACHE_LOCK:
            _WEATHER_CACHE[cache_key] = (now + _CACHE_TTL_SECONDS, raw_norm)
        return build_weather_context(raw_norm, source="live", warm_sensitivity=warm_sensitivity)
    except Exception as exc:  # noqa: BLE001 - weather must degrade cleanly without blocking
        logger.warning("weather lookup degraded cleanly for city=%s: %s", cleaned_city, exc)
        return None
    finally:
        if owns_client:
            http_client.close()


def resolve_weather_context(
    *,
    weather: dict[str, Any] | None = None,
    weather_city: str | None = None,
    warm_sensitivity: str = "normal",
    client: httpx.Client | None = None,
) -> dict[str, Any] | None:
    """Resolve weather context from client payload or optional live lookup; never raises."""
    if isinstance(weather, dict) and weather:
        return build_weather_context(
            weather, source="client", warm_sensitivity=warm_sensitivity
        )
    if weather_city:
        return fetch_weather_by_city(
            weather_city, warm_sensitivity=warm_sensitivity, client=client
        )
    return None
