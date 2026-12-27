"""Write a daily weather report with an optional Groq call and a local fallback."""

import json
import os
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

    return {"city": CITY, "start": str(forecast.iloc[0]["valid_time"]), "end": str(forecast.iloc[-1]["valid_time"]),
            "temperature_c": bounds("temperature_c"), "humidity_pct": bounds("humidity_pct"),
            "precipitation_mm": bounds("precipitation_mm"), "rain_probability": bounds("rain_probability"),
            "aqi": bounds("aqi"), "uv_index": bounds("uv_index"), "wind_speed_ms": bounds("wind_speed_ms"),
            "alerts": [{"code": alert["code"], "message": alert["message"]} for alert in alerts]}


def _fallback(summary: dict) -> str:
    def span(name: str, unit: str) -> str:
        value = summary[name]
        return f"{value['min']:g} to {value['max']:g}{unit}" if value else "unavailable"

    alerts = " ".join(alert["message"] for alert in summary["alerts"]) or "No project alert thresholds are reached in this forecast."
    return (f"**{summary['city']} weather outlook**\n\n"
            f"From {summary['start']} to {summary['end']}, temperatures are forecast at {span('temperature_c', '°C')}. "
            f"Humidity ranges from {span('humidity_pct', '%')}, with wind speeds of {span('wind_speed_ms', ' m/s')}. "
            f"The hourly precipitation range is {span('precipitation_mm', ' mm')}, with rain probability {span('rain_probability', ' (0 to 1)')}. "
            f"US AQI is forecast at {span('aqi', '')} and UV at {span('uv_index', '')}. {alerts}")


def write_report(forecast: pd.DataFrame, alerts: list[dict], *, use_llm: bool = True) -> str:
    summary = _summary(forecast, alerts)
    fallback = _fallback(summary)
    key, model = os.getenv("GROQ_API_KEY"), os.getenv("GROQ_MODEL")
    if not use_llm or not key or not model:
        return fallback

    prompt = ("Write a short factual news-style weather report using only the supplied forecast summary. "
              "Mention uncertainty and any listed alerts. Do not invent observations or official warnings.\n"
              + json.dumps(summary, ensure_ascii=False))
    started = time.perf_counter()
    record = {"time": datetime.now(timezone.utc).isoformat(), "agent": "weather_report", "model": model,
              "prompt": prompt, "response": None, "status": "failed"}
    try:
        response = requests.post("https://api.groq.com/openai/v1/chat/completions",
                                 headers={"Authorization": f"Bearer {key}"},
                                 json={"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.2},
                                 timeout=30)
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"].strip()
        if not content:
            raise ValueError("Empty report response")
        record.update({"response": content, "status": "success"})
        return content
    except (requests.RequestException, KeyError, ValueError, TypeError) as error:
        record["error"] = str(error)
        append_log("failure_log.jsonl", {"time": record["time"], "agent": "weather_report", "error": str(error)})
        return fallback
    finally:
        record["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
        append_log("agent_calls.jsonl", record)
