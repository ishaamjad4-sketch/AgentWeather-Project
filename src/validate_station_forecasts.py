"""Backtest weather alert rules against independent nearby station observations.

This retrospective experiment uses historical provider inputs. It does not
measure the deployed model's prospective accuracy or validate AQI and UV.
"""
import argparse
import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src.config import DATA_DIR, TIMEZONE
from src.validate_station_alerts import STATION, URL, decode, flags

SOURCES = {"temperature_c": "temperature_2m",
           "humidity_pct": "relative_humidity_2m", "wind_speed_ms": "wind_speed_10m"}


def prepare_history(history):
    frame = history.copy()
    frame["timestamp"] = pd.to_datetime(frame["timestamp"])
    frame = frame.sort_values("timestamp").drop_duplicates("timestamp").set_index("timestamp").asfreq("h")
    values = pd.DataFrame(index=frame.index)
    for metric, source in SOURCES.items():
        series = pd.to_numeric(frame[source], errors="coerce")
        flag = source + "_was_missing"
        if flag in frame:
            series = series.mask(frame[flag].astype(str).str.lower().isin(["true", "1", "1.0"]))
        values[metric] = series
    features = values.ffill(limit=3)
    for metric in values:
        features[metric + "_lag24"] = features[metric].shift(24)
        features[metric + "_mean24"] = features[metric].rolling(24, min_periods=18).mean()
    return values, features


def examples(values, features, origins):
    origins = np.asarray(origins, dtype=int)
    blocks = []
    for lead in range(1, 25):
        target_indices = origins + lead
        valid_times = values.index[target_indices]
        x = features.iloc[origins].reset_index(drop=True).copy()
        x["lead"] = lead
        x["hour_sin"] = np.sin(2 * np.pi * valid_times.hour / 24)
        x["hour_cos"] = np.cos(2 * np.pi * valid_times.hour / 24)
        x["year_sin"] = np.sin(2 * np.pi * valid_times.dayofyear / 365.25)
        x["year_cos"] = np.cos(2 * np.pi * valid_times.dayofyear / 365.25)
        target = values.iloc[target_indices].reset_index(drop=True).add_prefix("target_")
        base = values.iloc[target_indices - 24].reset_index(drop=True).add_prefix("naive_")
        x["valid_time"] = valid_times
        x["origin"] = values.index[origins]
        blocks.append(pd.concat([x, target, base], axis=1))
    return pd.concat(blocks, ignore_index=True)


def evaluate(history, station, year):
    values, features = prepare_history(history)
    start, end = pd.Timestamp(year, 1, 1), pd.Timestamp(year + 1, 1, 1)
    indices = np.arange(24, len(values) - 24)
    # Sample origins every six hours. Purge all labels crossing the boundary.
    train = indices[(values.index[indices] + pd.Timedelta(hours=24) < start)][::6]
    test = indices[(values.index[indices] >= start) &
                   (values.index[indices] + pd.Timedelta(hours=24) < end)][::6]
    if len(train) < 100 or not len(test):
        raise ValueError("Insufficient history for the requested year")
    training = examples(values, features, train)
    predictions = examples(values, features, test)
    columns = [*features.columns, "lead", "hour_sin", "hour_cos", "year_sin", "year_cos"]
    predicted = predictions[["origin", "valid_time", "lead"]].copy()
    for metric in SOURCES:
        target = training["target_" + metric]
        model = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=10))
        model.fit(training.loc[target.notna(), columns], target.dropna())
        result = model.predict(predictions[columns])
        result = np.clip(result, 0, 100) if metric == "humidity_pct" else np.maximum(result, 0) if metric == "wind_speed_ms" else result
        predicted[metric] = result
        predicted["naive_" + metric] = predictions["naive_" + metric]
    station = station.copy()
    station["valid_time"] = pd.to_datetime(station["timestamp"], utc=True).dt.tz_convert(TIMEZONE).dt.tz_localize(None)
    matched = predicted.merge(station[["valid_time", *SOURCES]], on="valid_time", suffixes=("_model", "_station"))
    results = []
    required = {"heat": ["temperature_c", "humidity_pct"], "cold": ["temperature_c"],
                "humidity": ["humidity_pct"], "wind": ["wind_speed_ms"]}
    for code, metrics in required.items():
        for label, prefix in [("ridge", ""), ("naive_24h", "naive_")]:
            data = pd.DataFrame(index=matched.index)
            truth = pd.DataFrame(index=matched.index)
            for metric in SOURCES:
                data[metric] = matched[("naive_" + metric) if prefix else metric + "_model"]
                truth[metric] = matched[metric + "_station"]
            valid = data[metrics].notna().all(axis=1) & truth[metrics].notna().all(axis=1)
            p, a = flags(data)[code][valid], flags(truth)[code][valid]
            tp, fp, fn, tn = (int((p & a).sum()), int((p & ~a).sum()),
                              int((~p & a).sum()), int((~p & ~a).sum()))
            results.append({"rule": code, "model": label, "pairs": len(p),
                            "unique_hours": int(matched.loc[valid, "valid_time"].nunique()),
                            "tp": tp, "fp": fp, "fn": fn, "tn": tn,
                            "precision": tp / (tp + fp) if tp + fp else None,
                            "recall": tp / (tp + fn) if tp + fn else None})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path, default=DATA_DIR / "air_backfill" / "training_features_air_backfill.csv")
    parser.add_argument("--year", type=int, default=2025)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    url = URL.format(year=args.year, station=STATION)
    response = requests.get(url, timeout=90)
    response.raise_for_status()
    station = decode(gzip.decompress(response.content).decode("ascii").splitlines())
    results = evaluate(pd.read_csv(args.history), station, args.year)
    report = {"year": args.year, "station": "Sialkot City 416000", "source": url,
              "scope": "Retrospective Ridge and 24h naive backtest using provider historical inputs; nearby station truth. Origins every 6 hours, overlapping leads 1–24. Not deployed-model or AQI/UV validation.",
              "rules": results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
