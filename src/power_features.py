"""Optional lagged NASA POWER weather features.

POWER is a gridded secondary source. A seven-day lag reduces availability
risk and prevents future observations from entering forecast features.
"""
import argparse
import os
from datetime import timedelta
from pathlib import Path

import pandas as pd
import requests

from src.config import LATITUDE, LONGITUDE, TIMEZONE

URL = "https://power.larc.nasa.gov/api/temporal/hourly/point"
PARAMETERS = ["T2M", "RH2M", "PRECTOTCORR", "WS10M", "WD10M"]
COLUMNS = [f"power_{name.lower()}_lag_168h" for name in PARAMETERS]
LAG = pd.Timedelta(hours=168)


def enabled():
    return os.getenv("AGENTWEATHER_POWER_ENABLED", "0") == "1"


def fetch(start, end):
    """Fetch UTC date ranges in bounded chunks and convert to project local time."""
    frames = []
    while start <= end:
        stop = min(start + timedelta(days=30), end)
        response = requests.get(URL, params={
            "parameters": ",".join(PARAMETERS), "community": "AG",
            "latitude": LATITUDE, "longitude": LONGITUDE,
            "start": start.strftime("%Y%m%d"), "end": stop.strftime("%Y%m%d"),
            "format": "JSON", "time-standard": "UTC"}, timeout=90)
        response.raise_for_status()
        parameters = response.json()["properties"]["parameter"]
        frame = pd.DataFrame({name: pd.Series(parameters[name]) for name in PARAMETERS})
        frame.index = pd.to_datetime(frame.index, format="%Y%m%d%H", utc=True)
        frame.index = frame.index.tz_convert(TIMEZONE).tz_localize(None) + LAG
        frame = frame.apply(pd.to_numeric, errors="coerce").replace(-999, float("nan"))
        frame.columns = COLUMNS
        frames.append(frame)
        start = stop + timedelta(days=1)
    return pd.concat(frames) if frames else pd.DataFrame(columns=COLUMNS)


def augment(frame, existing=None):
    """Join lagged features, reusing previously stored values when available."""
    result = frame.copy()
    times = pd.DatetimeIndex(pd.to_datetime(result["timestamp"]))
    saved = pd.DataFrame(columns=COLUMNS)
    if existing is not None and all(c in existing for c in COLUMNS):
        saved = existing.set_index(pd.to_datetime(existing["timestamp"]))[COLUMNS]
        saved = saved[~saved.index.duplicated(keep="last")]
    if len(times) == 0:
        return result
    missing_start = max(times.min(), saved.index.max() + pd.Timedelta(hours=1)) if len(saved) else times.min()
    if missing_start <= times.max():
        # Request whole UTC days around the local lagged timestamps.
        start = (missing_start - LAG).tz_localize(TIMEZONE).tz_convert("UTC").date()
        end = (times.max() - LAG).tz_localize(TIMEZONE).tz_convert("UTC").date()
        fresh = fetch(start, end)
        saved = pd.concat([saved, fresh])
        saved = saved[~saved.index.duplicated(keep="last")]
    aligned = saved.reindex(times)
    for column in COLUMNS:
        result[column] = aligned[column].to_numpy()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    args = parser.parse_args()
    frame = pd.read_csv(args.data, parse_dates=["timestamp"])
    result = augment(frame, frame)
    result.to_csv(args.data, index=False)
    print(f"Saved lagged NASA POWER features to {args.data}")


if __name__ == "__main__":
    main()

