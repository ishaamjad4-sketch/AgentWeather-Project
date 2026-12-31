"""Compare historical provider alert rules with independent NOAA station values.

This is retrospective rule agreement across locations, not forecast skill.
"""
import argparse
import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from src.config import DATA_DIR, TIMEZONE

STATION = "416000"
URL = "https://www.ncei.noaa.gov/pub/data/noaa/{year}/{station}-99999-{year}.gz"


def decode(lines):
    rows = []
    for line in lines:
        if len(line) < 99:
            continue
        try:
            stamp = pd.to_datetime(line[15:27], format="%Y%m%d%H%M", utc=True)
            def value(start, end, quality, divisor):
                if line[quality] not in "0145":
                    return np.nan
                raw = int(line[start:end])
                return np.nan if abs(raw) >= 9999 else raw / divisor
            temp = value(87, 92, 92, 10)
            dew = value(93, 98, 98, 10)
            speed = value(65, 69, 69, 10)
            if not np.isfinite(temp) or not np.isfinite(dew) or dew > temp + 1:
                humidity = np.nan
            else:
                humidity = min(100., 100 * np.exp(17.625 * dew / (243.04 + dew)
                                                  - 17.625 * temp / (243.04 + temp)))
            rows.append((stamp, temp, humidity, speed))
        except (ValueError, OverflowError):
            continue
    frame = pd.DataFrame(rows, columns=["timestamp", "temperature_c", "humidity_pct", "wind_speed_ms"])
    if frame.empty:
        return frame
    frame["timestamp"] = frame["timestamp"].dt.round("h")
    return frame.sort_values("timestamp").drop_duplicates("timestamp", keep="last")


def flags(frame):
    t, h, w = frame["temperature_c"], frame["humidity_pct"], frame["wind_speed_ms"]
    return {"heat": (t >= 35) | ((t >= 30) & (h >= 70)), "cold": t <= 0,
            "humidity": h >= 90, "wind": w >= 15}


def evaluate(station, provider):
    matched = station.merge(provider, on="timestamp", suffixes=("_station", "_provider"))
    results = []
    for code in ("heat", "cold", "humidity", "wind"):
        cols = {"heat": ["temperature_c", "humidity_pct"], "cold": ["temperature_c"],
                "humidity": ["humidity_pct"], "wind": ["wind_speed_ms"]}[code]
        valid = matched.dropna(subset=[f"{c}_{side}" for c in cols for side in ("station", "provider")])
        def side_frame(side):
            return pd.DataFrame({c: valid[f"{c}_{side}"] for c in ["temperature_c", "humidity_pct", "wind_speed_ms"]})
        truth, pred = flags(side_frame("station"))[code], flags(side_frame("provider"))[code]
        tp, fp, fn, tn = (int((pred & truth).sum()), int((pred & ~truth).sum()),
                          int((~pred & truth).sum()), int((~pred & ~truth).sum()))
        results.append({"rule": code, "matched_hours": len(valid), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
                        "precision": tp / (tp + fp) if tp + fp else None,
                        "recall": tp / (tp + fn) if tp + fn else None})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, default=2025)
    parser.add_argument("--history", type=Path, default=DATA_DIR / "training_features.csv")
    parser.add_argument("--output", type=Path, default=DATA_DIR / "station_alert_validation.json")
    args = parser.parse_args()
    response = requests.get(URL.format(year=args.year, station=STATION), timeout=90)
    response.raise_for_status()
    station = decode(gzip.decompress(response.content).decode("ascii").splitlines())
    history = pd.read_csv(args.history)
    provider = pd.DataFrame({"timestamp": pd.to_datetime(history["timestamp"]).dt.tz_localize(TIMEZONE).dt.tz_convert("UTC"),
        "temperature_c": history["temperature_2m"], "humidity_pct": history["relative_humidity_2m"],
        "wind_speed_ms": history["wind_speed_10m"]})
    for metric, source in [("temperature_c", "temperature_2m"), ("humidity_pct", "relative_humidity_2m"),
                           ("wind_speed_ms", "wind_speed_10m")]:
        flag = source + "_was_missing"
        if flag in history:
            provider[metric] = provider[metric].mask(history[flag].astype(str).str.lower().isin(["true", "1", "1.0"]))
    provider = provider[provider["timestamp"].dt.year == args.year]
    results = {"station": "Sialkot City 416000", "source": URL.format(year=args.year, station=STATION),
               "scope": "Historical provider reanalysis versus nearby station; not forecast accuracy. No AQI or UV labels.",
               "rules": evaluate(station, provider)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
