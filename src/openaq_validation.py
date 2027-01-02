"""Compare issued AQI forecasts with local OpenAQ PM2.5 observations.

The PM2.5-derived index is one pollutant component, not the full US AQI.
Public archive files work without an API key. The optional API provides
more recent hourly measurements when configured.
"""
import argparse
import gzip
import io
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from src.config import DATA_DIR
from src.monitoring import _utc_times

LOCATION_ID = 4855550
SENSOR_ID = 13426452
STATIONS = {
    "gujranwala": {
        "location_id": LOCATION_ID,
        "sensor_id": SENSOR_ID,
        "name": "University of Punjab Gujranwala",
        "scope": "local Gujranwala PM2.5 sub-index proxy",
    },
    "barki-lahore": {
        "location_id": 4515157,
        "sensor_id": 13137726,
        "name": "Barki, Lahore",
        "scope": "regional Lahore PM2.5 comparison; not Gujranwala accuracy",
    },
}
ARCHIVE = "https://openaq-data-archive.s3.amazonaws.com"
API = "https://api.openaq.org/v3"
# US EPA 2024 PM2.5 breakpoints, 24-hour concentration in µg/m³.
BREAKPOINTS = [(0, 9, 0, 50), (9.1, 35.4, 51, 100), (35.5, 55.4, 101, 150),
               (55.5, 125.4, 151, 200), (125.5, 225.4, 201, 300),
               (225.5, 325.4, 301, 500)]


def pm25_index(value):
    """Convert a 24-hour mean to the US PM2.5 sub-index."""
    if not np.isfinite(value) or value < 0:
        return np.nan
    value = np.floor(value * 10 + 1e-8) / 10
    for low, high, index_low, index_high in BREAKPOINTS:
        if value <= high:
            return float(np.floor((index_high - index_low) / (high - low) * (value - low) + index_low + 0.5))
    # Above the published scale, extrapolate the final interval.
    low, high, a, b = BREAKPOINTS[-1]
    return float(np.floor((b - a) / (high - low) * (value - low) + a + 0.5))


def archive_day(day, session=requests, *, location_id=LOCATION_ID, sensor_id=SENSOR_ID):
    day = pd.Timestamp(day)
    key = (f"records/csv.gz/locationid={location_id}/year={day:%Y}/month={day:%m}/"
           f"location-{location_id}-{day:%Y%m%d}.csv.gz")
    response = session.get(f"{ARCHIVE}/{key}", timeout=30)
    if response.status_code == 404:
        return pd.DataFrame(columns=["timestamp", "pm25"])
    response.raise_for_status()
    frame = pd.read_csv(io.BytesIO(gzip.decompress(response.content)))
    selected = frame[(frame["location_id"] == location_id) & (frame["sensors_id"] == sensor_id)
                     & (frame["parameter"] == "pm25")]
    return pd.DataFrame({"timestamp": _utc_times(selected["datetime"]),
                         "pm25": pd.to_numeric(selected["value"], errors="coerce")})


def api_hours(start, end, key, session=requests, *, sensor_id=SENSOR_ID):
    rows = []
    page = 1
    while True:
        response = session.get(f"{API}/sensors/{sensor_id}/hours",
                               headers={"X-API-Key": key},
                               params={"datetime_from": start.isoformat(), "datetime_to": end.isoformat(),
                                       "limit": 1000, "page": page}, timeout=30)
        response.raise_for_status()
        payload = response.json()
        results = payload["results"]
        for row in results:
            period = row.get("period") or {}
            stamp = (period.get("datetimeFrom") or {}).get("utc")
            if stamp and not (row.get("flagInfo") or {}).get("hasFlags", False):
                rows.append({"timestamp": stamp, "pm25": row.get("value")})
        meta = payload.get("meta") or {}
        limit = int(meta.get("limit") or 1000)
        found = meta.get("found")
        if not results or (found is not None and page * limit >= int(found)) or len(results) < limit:
            break
        page += 1
    frame = pd.DataFrame(rows, columns=["timestamp", "pm25"])
    frame["timestamp"] = _utc_times(frame["timestamp"])
    return frame


def observations(frame):
    if frame.empty:
        return pd.DataFrame(columns=["timestamp", "pm25_24h", "pm25_aqi"])
    data = frame.copy()
    data["timestamp"] = _utc_times(data["timestamp"]).dt.floor("h")
    data["pm25"] = pd.to_numeric(data["pm25"], errors="coerce")
    data = data.replace([np.inf, -np.inf], np.nan).dropna(subset=["timestamp", "pm25"])
    data = data[data["pm25"] >= 0]
    hourly = data.groupby("timestamp")["pm25"].mean().sort_index().asfreq("h")
    # Require 18 distinct hours in the preceding 24-hour window.
    mean = hourly.rolling(24, min_periods=18).mean().shift(1)
    result = pd.DataFrame({"timestamp": mean.index, "pm25_24h": mean.to_numpy()})
    result["pm25_aqi"] = result["pm25_24h"].map(pm25_index)
    return result.dropna(subset=["pm25_aqi"])


def score(ledger, observed):
    if ledger.empty or observed.empty:
        return {"matched_pairs": 0, "unique_hours": 0, "scores": None}
    data = ledger[ledger["metric"].eq("aqi")].copy()
    for col in ("issued_at", "valid_time"):
        data[col] = _utc_times(data[col])
    data["forecast"] = pd.to_numeric(data["forecast"], errors="coerce")
    data = data.replace([np.inf, -np.inf], np.nan).dropna(subset=["issued_at", "valid_time", "forecast"])
    data = data[data["issued_at"] < data["valid_time"]]
    data = data.drop_duplicates(["issued_at", "run_id", "valid_time"], keep="first")
    matched = data.merge(observed, left_on="valid_time", right_on="timestamp")
    if matched.empty:
        return {"matched_pairs": 0, "unique_hours": 0, "scores": None}
    error = matched["forecast"] - matched["pm25_aqi"]
    p, a = matched["forecast"] >= 100.5, matched["pm25_aqi"] >= 101
    tp, fp, fn, tn = (int((p & a).sum()), int((p & ~a).sum()),
                      int((~p & a).sum()), int((~p & ~a).sum()))
    return {"matched_pairs": len(matched), "unique_hours": int(matched["valid_time"].nunique()),
            "scores": {"rmse": float(np.sqrt(np.mean(error ** 2))), "mae": float(np.mean(abs(error))),
                       "tp": tp, "fp": fp, "fn": fn, "tn": tn,
                       "precision": tp / (tp + fp) if tp + fp else None,
                       "recall": tp / (tp + fn) if tp + fn else None}}


def validate(ledger_path, days=7, station="gujranwala"):
    if station not in STATIONS:
        raise ValueError(f"Unknown OpenAQ station: {station}")
    selected = STATIONS[station]
    location_id, sensor_id = selected["location_id"], selected["sensor_id"]
    now = pd.Timestamp.now(tz="UTC").floor("h")
    start = now - pd.Timedelta(days=days)
    ledger = pd.read_csv(ledger_path) if ledger_path.exists() else pd.DataFrame()
    if not ledger.empty:
        times = _utc_times(ledger["valid_time"])
        ledger = ledger[(times >= start) & (times < now)]
    key = os.getenv("OPENAQ_API_KEY", "").strip()
    if key:
        raw = api_hours(start - pd.Timedelta(hours=23), now, key, sensor_id=sensor_id)
        source = f"OpenAQ hourly API ({selected['name']})"
    else:
        # Archive dates may use the station's local calendar day.
        frames = [archive_day(day, location_id=location_id, sensor_id=sensor_id) for day in pd.date_range(
            (start - pd.Timedelta(hours=23)).tz_convert("Asia/Karachi").floor("D"),
            now.tz_convert("Asia/Karachi").floor("D"), freq="D")]
        raw = pd.concat(frames, ignore_index=True)
        source = f"OpenAQ public archive ({selected['name']})"
    reference = observations(raw)
    reference = reference[(reference["timestamp"] >= start) & (reference["timestamp"] < now)]
    result = score(ledger, reference)
    return {"location_id": location_id, "sensor_id": sensor_id, "station": selected["name"],
            "station_option": station, "comparison_scope": selected["scope"], "source": source,
            "window_start": start.isoformat(), "window_end": now.isoformat(),
            "raw_rows": len(raw), "latest_observation": None if raw.empty else str(raw["timestamp"].max()),
            "reference_hours": len(reference), **result,
            "scope": "Full forecast US AQI versus local PM2.5 sub-index proxy. "
                     "24h trailing mean requires 18 hours. Overlapping leads are not independent."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, default=DATA_DIR / "forecast_ledger.csv")
    parser.add_argument("--output", type=Path, default=DATA_DIR / "openaq_validation.json")
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--station", choices=sorted(STATIONS), default="gujranwala",
                        help="Use Barki, Lahore only for an explicitly regional comparison")
    parser.add_argument("--cloud", action="store_true", help="Load the issued ledger from the cloud feature store")
    args = parser.parse_args()
    if not 1 <= args.days <= 90:
        parser.error("--days must be between 1 and 90")
    if args.cloud:
        from src import cloud_runner
        cloud_runner.pull_records(cloud_runner.connect())
        args.ledger = cloud_runner.DATA_DIR / "forecast_ledger.csv"
    result = validate(args.ledger, args.days, station=args.station)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
