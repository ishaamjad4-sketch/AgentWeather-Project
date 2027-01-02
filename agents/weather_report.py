"""Write a daily weather report from a local template."""

import json
import math
from datetime import datetime, timezone

import pandas as pd

from agents.grounding import check_report
from src.config import CITY
from src.monitoring import append_log
from src.report_language import generate_text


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


def _when(value: str) -> str:
    stamp = pd.Timestamp(value)
    return f"{stamp.day} {stamp:%B} at {stamp:%H:%M}"


def _fallback(summary: dict) -> str:
    def span(name: str, unit: str, scale: float = 1) -> str:
        value = summary[name]
        if not value:
            return "unavailable"
        return f"{value['min'] * scale:g} to {value['max'] * scale:g}{unit}"

    if summary["alerts"]:
        names = ", ".join(alert["code"].replace("_", " ") for alert in summary["alerts"])
        headline = f"{summary['city']} weather outlook: watch {names}"
        advisory = "**What to watch.** " + " ".join(alert["message"] for alert in summary["alerts"])
    else:
        headline = f"{summary['city']} weather outlook: no alert thresholds reached"
        advisory = "No project alert thresholds are reached in this forecast."
    return (f"**{headline}**\n\n"
            f"Between {_when(summary['start'])} and {_when(summary['end'])}, {summary['city']} can expect "
            f"temperatures of {span('temperature_c', '°C')} and humidity of {span('humidity_pct', '%')}. "
            f"Winds of {span('wind_speed_ms', ' m/s')} have a prevailing direction of {summary['wind_direction']}.\n\n"
            f"Hourly rainfall is forecast at {span('precipitation_mm', ' mm')}, with a rain probability of "
            f"{span('rain_probability', '%', 100)}. US AQI ranges from {span('aqi', '')} and the UV index from "
            f"{span('uv_index', '')}.\n\n{advisory}\n\n"
            f"*This is a model forecast, not an official warning.*")


def write_report(forecast: pd.DataFrame, alerts: list[dict]) -> str:
    summary = _summary(forecast, alerts)
    report = _fallback(summary)
    prompt = ("Write a short news-style weather report with a headline, using only this forecast. "
              "Mention every listed alert. Give numbers exactly as supplied, with their units "
              "(wind is in m/s). Say it is a forecast. Do not invent observations, official "
              "warnings or measurements.\n" + json.dumps(summary, ensure_ascii=False))
    generated = generate_text("weather_report", prompt, validate=lambda text: check_report(text, summary))
    if generated:
        return generated
    append_log("agent_calls.jsonl", {
        "time": datetime.now(timezone.utc).isoformat(), "agent": "weather_report",
        "model": "local_template", "prompt": None, "response": report,
        "status": "local", "latency_ms": 0,
    })
    return report
