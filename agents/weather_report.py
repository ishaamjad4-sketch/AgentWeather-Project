"""Write a daily weather report with OpenAI or a local fallback."""

import json
import math
import os
import re
import time
from datetime import datetime, timezone

import pandas as pd
import requests

from src.config import CITY
from src.monitoring import append_log


def _summary(forecast: pd.DataFrame, alerts: list[dict]) -> dict:
    def bounds(column: str) -> dict:
        values = pd.to_numeric(forecast[column], errors="coerce").dropna()
        return {"min": round(float(values.min()), 1), "max": round(float(values.max()), 1)} if not values.empty else {}

    directions = pd.to_numeric(forecast["wind_direction_deg"], errors="coerce").dropna() if "wind_direction_deg" in forecast else pd.Series(dtype=float)
    direction = "variable"
    if not directions.empty:
        radians = [math.radians(value % 360) for value in directions if math.isfinite(value)]
        if radians:
            sine = sum(math.sin(value) for value in radians)
            cosine = sum(math.cos(value) for value in radians)
            if math.hypot(sine, cosine) / len(radians) >= 0.1:
                bearing = math.degrees(math.atan2(sine, cosine)) % 360
                direction = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][int((bearing + 22.5) % 360 // 45)]
    return {"city": CITY, "start": str(forecast.iloc[0]["valid_time"]), "end": str(forecast.iloc[-1]["valid_time"]),
            "temperature_c": bounds("temperature_c"), "humidity_pct": bounds("humidity_pct"),
            "precipitation_mm": bounds("precipitation_mm"), "rain_probability": bounds("rain_probability"),
            "aqi": bounds("aqi"), "uv_index": bounds("uv_index"), "wind_speed_ms": bounds("wind_speed_ms"),
            "wind_direction": direction,
            "alerts": [{"code": alert["code"], "message": alert["message"]} for alert in alerts]}


def _fallback(summary: dict) -> str:
    def span(name: str, unit: str) -> str:
        value = summary[name]
        return f"{value['min']:g} to {value['max']:g}{unit}" if value else "unavailable"

    alerts = " ".join(alert["message"] for alert in summary["alerts"]) or "No project alert thresholds are reached in this forecast."
    return (f"**{summary['city']} weather outlook**\n\n"
            f"From {summary['start']} to {summary['end']}, temperatures are forecast at {span('temperature_c', '°C')}. "
            f"Humidity ranges from {span('humidity_pct', '%')}, with wind speeds of {span('wind_speed_ms', ' m/s')} "
            f"and a prevailing direction of {summary['wind_direction']}. "
            f"The hourly precipitation range is {span('precipitation_mm', ' mm')}, with rain probability {span('rain_probability', ' (0 to 1)')}. "
            f"US AQI is forecast at {span('aqi', '')} and UV at {span('uv_index', '')}. {alerts}")


def write_report(forecast: pd.DataFrame, alerts: list[dict], *, use_llm: bool | None = None,
                 require_llm: bool = False) -> str:
    summary = _summary(forecast, alerts)
    fallback = _fallback(summary)
    key = os.getenv("OPENAI_API_KEY")
    model = os.getenv("OPENAI_MODEL") or "gpt-5-mini"
    if use_llm is None:
        use_llm = require_llm or os.getenv("AGENTWEATHER_OPENAI_REPORTS", "0") == "1"
    if not use_llm or not key:
        if require_llm:
            raise RuntimeError("OpenAI reporting is unavailable.")
        append_log("agent_calls.jsonl", {
            "time": datetime.now(timezone.utc).isoformat(), "agent": "weather_report",
            "model": "local_template", "prompt": None, "response": fallback,
            "status": "local", "latency_ms": 0,
        })
        return fallback

    prompt = ("Write a short factual news-style weather report using only the supplied forecast summary. "
              "Mention uncertainty and any listed alerts. Do not invent observations or official warnings.\n"
              + json.dumps(summary, ensure_ascii=False))
    started = time.perf_counter()
    record = {"time": datetime.now(timezone.utc).isoformat(), "agent": "weather_report", "model": model,
              "prompt": prompt, "response": None, "status": "failed"}
    try:
        for candidate in dict.fromkeys([model, "gpt-4o-mini", "gpt-4.1-mini"]):
            response = requests.post("https://api.openai.com/v1/responses",
                                     headers={"Authorization": f"Bearer {key}"},
                                     json={"model": candidate, "input": prompt, "store": False},
                                     timeout=30)
            if response.status_code == 404:
                try:
                    code = response.json().get("error", {}).get("code")
                except (ValueError, AttributeError):
                    code = None
                if code == "model_not_found" and candidate != "gpt-4.1-mini":
                    continue
            break
        record["model"] = candidate
        response.raise_for_status()
        content = "\n".join(
            part["text"]
            for item in response.json()["output"] if item.get("type") == "message"
            for part in item.get("content", []) if part.get("type") == "output_text"
        ).strip()
        if not content:
            raise ValueError("Empty report response")
        record.update({"response": content, "status": "success"})
        return content
    except (requests.RequestException, KeyError, ValueError, TypeError, AttributeError) as error:
        status = getattr(getattr(error, "response", None), "status_code", None)
        detail = f"HTTP {status}" if isinstance(status, int) else type(error).__name__
        if isinstance(status, int):
            try:
                code = error.response.json().get("error", {}).get("code")
                if isinstance(code, str) and re.fullmatch(r"[a-zA-Z0-9_]{1,64}", code):
                    detail += f" {code}"
            except (ValueError, AttributeError):
                pass
        record["error"] = detail
        append_log("failure_log.jsonl", {"time": record["time"], "agent": "weather_report", "error": detail})
        if require_llm:
            raise RuntimeError(f"OpenAI report failed ({detail}).") from None
        return fallback
    finally:
        record["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
        append_log("agent_calls.jsonl", record)
