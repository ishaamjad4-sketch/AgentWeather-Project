"""Generate transparent project alerts from hourly forecasts."""

import json

import pandas as pd

from agents.grounding import parse_advice
from src.report_language import generate_text


def _direction(degrees: float) -> str:
    return ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][int((degrees + 22.5) % 360 // 45)]


def build_alerts(forecast: pd.DataFrame, *, generate_commentary: bool = True) -> list[dict]:
    alerts = []

    def add(code: str, row: pd.Series, message: str, public: str, sensitive: str, workers: str) -> None:
        alerts.append({
            "code": code,
            "valid_time": str(row["valid_time"]),
            "message": message,
            "audiences": {"general public": public, "sensitive groups": sensitive, "outdoor workers": workers},
        })

    aqi = forecast.dropna(subset=["aqi"])
    if not aqi.empty:
        row = aqi.loc[aqi["aqi"].idxmax()]
        if row["aqi"] >= 100.5:
            add("air_quality", row, f"US AQI may reach {row['aqi']:.0f}.",
                "Check local air quality guidance before strenuous outdoor activity.",
                "Consider reducing prolonged outdoor exertion and follow local guidance.",
                "Plan rest breaks and review workplace air quality guidance.")

    uv = forecast.dropna(subset=["uv_index"])
    if not uv.empty:
        row = uv.loc[uv["uv_index"].idxmax()]
        if row["uv_index"] >= 3:
            add("uv", row, f"UV index may reach {row['uv_index']:.1f}.",
                "Use shade, protective clothing and sunscreen outdoors.",
                "Take extra care with sun protection outdoors.",
                "Plan shade and sun protection during outdoor shifts.")

    heat = forecast.dropna(subset=["temperature_c", "humidity_pct"])
    if not heat.empty:
        hot = heat[(heat["temperature_c"] >= 35) | ((heat["temperature_c"] >= 30) & (heat["humidity_pct"] >= 70))]
        if not hot.empty:
            row = hot.loc[hot["temperature_c"].idxmax()]
            add("heat", row, f"Heat and humidity may be elevated at {row['temperature_c']:.1f}°C and {row['humidity_pct']:.0f}%.",
                "Take breaks in a cool place and drink water regularly.",
                "Limit time in heat and follow your usual care guidance.",
                "Arrange water, shade and rest breaks during hot periods.")
        cold = heat[heat["temperature_c"] <= 0]
        if not cold.empty:
            row = cold.loc[cold["temperature_c"].idxmin()]
            add("cold", row, f"Temperature may fall to {row['temperature_c']:.1f}°C.",
                "Dress warmly and watch for icy surfaces.", "Keep warm and limit prolonged cold exposure.",
                "Plan warm breaks and check surfaces for ice.")

    humidity = forecast.dropna(subset=["humidity_pct"])
    if not humidity.empty:
        row = humidity.loc[humidity["humidity_pct"].idxmax()]
        if row["humidity_pct"] >= 90:
            add("humidity", row, f"Relative humidity may reach {row['humidity_pct']:.0f}%.",
                "Expect humid conditions and allow for slower drying.",
                "Consider a comfortable indoor environment if humidity causes discomfort.",
                "Plan breaks and monitor local conditions during humid periods.")

    rain = forecast.dropna(subset=["precipitation_mm", "rain_probability"])
    if not rain.empty:
        row = rain.loc[rain["precipitation_mm"].idxmax()]
        probability = rain.loc[rain["rain_probability"].idxmax(), "rain_probability"]
        if row["precipitation_mm"] >= 10 or probability >= 0.8:
            if row["precipitation_mm"] < 10:
                row = rain.loc[rain["rain_probability"].idxmax()]
            peak_amount = rain["precipitation_mm"].max()
            add("rain", row, f"Rain is possible, with up to {peak_amount:.1f} mm in an hour and a peak probability of {probability:.0%}.",
                "Check local conditions and travel guidance if rain becomes heavy.",
                "Allow extra time and avoid flooded routes.", "Review outdoor plans and local weather guidance.")

    wind = forecast.dropna(subset=["wind_speed_ms", "wind_direction_deg"])
    if not wind.empty:
        row = wind.loc[wind["wind_speed_ms"].idxmax()]
        if row["wind_speed_ms"] >= 15:
            add("wind", row, f"Wind may reach {row['wind_speed_ms']:.1f} m/s from {_direction(row['wind_direction_deg'])}.",
                "Secure loose outdoor items and check local advisories.", "Take care around exposed areas and loose objects.",
                "Review work at height and secure outdoor equipment.")
    # Rules decide which alerts exist. The language model only words the advice,
    # and the fixed advice above stays in place if its output is unusable.
    if alerts and generate_commentary:
        _write_advice(alerts)
    return alerts


def _write_advice(alerts: list[dict]) -> None:
    codes = [alert["code"] for alert in alerts]

    def validate(text: str) -> str | None:
        try:
            parse_advice(text, codes)
        except ValueError as error:
            return str(error)
        return None

    facts = [{"code": a["code"], "message": a["message"], "baseline_advice": a["audiences"]} for a in alerts]
    prompt = ("Rewrite the advice for each weather alert in plain language. Return only JSON shaped as "
              '{"<code>": {"general public": "...", "sensitive groups": "...", "outdoor workers": "..."}}. '
              "Keep the meaning of the baseline advice. Use one sentence per audience, with no numbers "
              "and no new medical claims.\n" + json.dumps(facts, ensure_ascii=False))
    generated = generate_text("hazard_alerts", prompt, validate=validate)
    if generated:
        advice = parse_advice(generated, codes)
        for alert in alerts:
            alert["audiences"] = advice[alert["code"]]
            alert["written_by"] = "language_model"
