"""Measure overlapping archived and live input differences."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import DATA_DIR, LATITUDE, LONGITUDE, TIMEZONE
from src.hourly_models import METRICS
from src.monitoring import _observed, _utc_times


def compare(history, live):
    history, live = history.copy(), live.copy()
    for frame in (history, live):
        frame["timestamp"] = _utc_times(frame["timestamp"])
    rows = []
    for metric, source in METRICS.items():
        if source not in history or source not in live:
            continue
        a = pd.DataFrame({"timestamp": history["timestamp"], "archive": _observed(history, source)})
        b = pd.DataFrame({"timestamp": live["timestamp"], "live": _observed(live, source)})
        pairs = a.drop_duplicates("timestamp").merge(b.drop_duplicates("timestamp"), on="timestamp").dropna()
        error = pairs["live"] - pairs["archive"]
        if metric == "wind_direction_deg":
            error = (error + 180) % 360 - 180
        rows.append({"metric": metric, "matched_hours": len(error),
                     "mean_absolute_difference": float(error.abs().mean()) if len(error) else None,
                     "mean_difference": float(error.mean()) if len(error) else None})
    return rows


def recent_weather(days=14):
    """Fetch past hours from the same forecast endpoint used by live inference."""
    from src.historical_backfill import WEATHER_VARIABLES, _hourly_frame, _request_json
    from src.hourly_models import FORECAST_URL

    if not 1 <= days <= 92:
        raise ValueError("days must be between 1 and 92")
    payload = _request_json(FORECAST_URL, {
        "latitude": LATITUDE, "longitude": LONGITUDE, "timezone": TIMEZONE,
        "past_days": days, "forecast_days": 1, "hourly": ",".join(WEATHER_VARIABLES),
        "wind_speed_unit": "ms", "precipitation_unit": "mm",
    })
    return _hourly_frame(payload, WEATHER_VARIABLES)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path, default=DATA_DIR / "training_features.csv")
    parser.add_argument("--live", type=Path, default=DATA_DIR / "live_features.csv")
    parser.add_argument("--recent-weather-days", type=int, help="Fetch past hours from the live forecast endpoint")
    args = parser.parse_args()
    live = recent_weather(args.recent_weather_days) if args.recent_weather_days else pd.read_csv(args.live)
    print(json.dumps(compare(pd.read_csv(args.history), live), indent=2))


if __name__ == "__main__":
    main()
