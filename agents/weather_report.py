"""Write a daily weather report from a local template."""

import json
import math
from datetime import datetime, timezone

import pandas as pd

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


def _fallback(summary: dict) -> str:
    def span(name: str, unit: str) -> str:
        value = summary[name]
        return f"{value['min']:g} to {value['max']:g}{unit}" if value else "unavailable"

    alerts = " ".join(alert["message"] for alert in summary["alerts"]) or "No project alert thresholds are reached in this forecast."
    probability = summary["rain_probability"]
    probability_span = (f"{probability['min'] * 100:g} to {probability['max'] * 100:g}%"
                        if probability else "unavailable")
    return (f"**{summary['city']} weather outlook**\n\n"
            f"From {summary['start']} to {summary['end']}, temperatures are forecast at {span('temperature_c', '°C')}. "
            f"Humidity ranges from {span('humidity_pct', '%')}, with wind speeds of {span('wind_speed_ms', ' m/s')} "
            f"and a prevailing direction of {summary['wind_direction']}. "
            f"The hourly precipitation range is {span('precipitation_mm', ' mm')}, with rain probability {probability_span}. "
            f"US AQI is forecast at {span('aqi', '')} and UV at {span('uv_index', '')}. {alerts}")


def write_report(forecast: pd.DataFrame, alerts: list[dict]) -> str:
    summary = _summary(forecast, alerts)
    report = _fallback(summary)
    prompt = ("Write a concise factual weather outlook using only this forecast. "
              "State uncertainty and include listed alerts. Do not invent observations, "
              "official warnings or measurements.\n" + json.dumps(summary, ensure_ascii=False))
    generated = generate_text("weather_report", prompt)
    if generated:
        return generated
    append_log("agent_calls.jsonl", {
        "time": datetime.now(timezone.utc).isoformat(), "agent": "weather_report",
        "model": "local_template", "prompt": None, "response": report,
        "status": "local", "latency_ms": 0,
    })
    return report
