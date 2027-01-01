"""Capture and score the Open-Meteo forecast alongside issued project forecasts."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from src.config import DATA_DIR, LATITUDE, LONGITUDE, TIMEZONE
from src.historical_backfill import AIR_URL, AIR_VARIABLES, WEATHER_VARIABLES, _hourly_frame, _request_json
from src.hourly_models import FORECAST_URL, METRICS, _scores
from src.monitoring import _observed, _utc_times


def capture(issued_at, run_id, forecast):
    common = {"latitude": LATITUDE, "longitude": LONGITUDE, "timezone": TIMEZONE, "forecast_hours": 25}
    weather_vars = [*WEATHER_VARIABLES, "precipitation_probability"]
    weather = _hourly_frame(_request_json(FORECAST_URL, {
        **common, "hourly": ",".join(weather_vars), "wind_speed_unit": "ms",
        "precipitation_unit": "mm"}), weather_vars)
    air = _hourly_frame(_request_json(AIR_URL, {**common, "hourly": ",".join(AIR_VARIABLES)}), AIR_VARIABLES)
    frame = weather.merge(air, on="timestamp", how="inner")
    frame["valid_time"] = pd.to_datetime(frame["timestamp"])
    frame["rain_event"] = pd.to_numeric(frame["precipitation_probability"], errors="coerce") / 100
    frame = frame[frame["valid_time"].isin(pd.to_datetime(forecast["valid_time"]))]
    rows = []
    for metric, source in METRICS.items():
        for stamp, value in zip(frame["valid_time"], frame[source]):
            if pd.notna(value) and np.isfinite(value):
                rows.append({"issued_at": issued_at, "run_id": run_id, "valid_time": stamp.isoformat(),
                             "metric": metric, "forecast": float(value)})
    if rows:
        path = DATA_DIR / "provider_forecast_ledger.csv"
        from src.forecast_records import append_forecasts

        append_forecasts(path, pd.DataFrame(rows))


def evaluate(project_path, provider_path, observations_path):
    if not all(p.exists() for p in (project_path, provider_path, observations_path)):
        return []
    def ledger(path):
        data = pd.read_csv(path)
        for col in ("issued_at", "valid_time"):
            data[col] = _utc_times(data[col])
        data["forecast"] = pd.to_numeric(data["forecast"], errors="coerce")
        return data.dropna(subset=["issued_at", "valid_time", "forecast"]).query("issued_at < valid_time")
    project, provider = ledger(project_path), ledger(provider_path)
    keys = ["issued_at", "valid_time", "metric", "run_id"]
    project = project.sort_values("run_id").drop_duplicates(keys, keep="last")
    provider = provider.drop_duplicates(keys, keep="last")
    matched = project.merge(provider, on=keys, suffixes=("_project", "_provider"))
    obs = pd.read_csv(observations_path)
    obs["timestamp"] = _utc_times(obs["timestamp"])
    rows = []
    for metric, source in METRICS.items():
        if source not in obs:
            continue
        actual = pd.DataFrame({"valid_time": obs["timestamp"], "actual": _observed(obs, source)})
        actual = actual.drop_duplicates("valid_time", keep="last")
        data = matched[matched["metric"] == metric].merge(actual, on="valid_time").dropna()
        if data.empty:
            continue
        for label in ("project", "provider"):
            actual_values = data["actual"].to_numpy()
            predictions = data[f"forecast_{label}"].to_numpy()
            if len(data) < 2 and metric != "rain_probability":
                error = predictions - actual_values
                if metric == "wind_direction_deg":
                    error = (error + 180) % 360 - 180
                scores = {"rmse": float(np.sqrt(np.mean(error ** 2))),
                          "mae": float(np.mean(np.abs(error))), "r2": None}
            else:
                scores = _scores(metric, actual_values, predictions)
            rows.append({"metric": metric, "model": label, "matched_pairs": len(data), **scores})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DATA_DIR / "provider_comparison.json")
    args = parser.parse_args()
    rows = evaluate(DATA_DIR / "forecast_ledger.csv", DATA_DIR / "provider_forecast_ledger.csv",
                    DATA_DIR / "observations.csv")
    args.output.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
