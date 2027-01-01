"""Evaluate issued alerts using recent independent airport METAR observations."""
import argparse
import json
import math
from pathlib import Path

import pandas as pd
import requests

from src.config import DATA_DIR
from src.validate_issued_alerts import evaluate

URL = "https://aviationweather.gov/api/data/metar"
STATION = "OPST"


def observations(reports):
    """Map METAR observations to UTC hours and convert knots to m/s."""
    rows = []
    for report in reports:
        try:
            stamp = pd.to_datetime(report["obsTime"], unit="s", utc=True)
            temp = float(report["temp"])
            dew = float(report["dewp"])
            if not (-80 <= dew <= temp + 1 and -80 <= temp <= 65):
                continue
            humidity = min(100.0, 100 * math.exp(
                17.625 * dew / (243.04 + dew) - 17.625 * temp / (243.04 + temp)
            ))
            speed = report.get("wspd")
            speed = float(speed) * 0.514444 if speed is not None else float("nan")
            if not math.isfinite(speed) or speed < 0:
                speed = float("nan")
            hour = stamp.floor("h")
            rows.append((hour, temp, humidity, speed, (stamp - hour).total_seconds()))
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    columns = ["timestamp", "temperature_c", "humidity_pct", "wind_speed_ms", "offset"]
    frame = pd.DataFrame(rows, columns=columns)
    if frame.empty:
        return frame.drop(columns="offset")
    return (frame.sort_values("offset").drop_duplicates("timestamp")
            .sort_values("timestamp").drop(columns="offset"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, default=DATA_DIR / "forecast_ledger.csv")
    parser.add_argument("--cloud", action="store_true")
    parser.add_argument("--output", type=Path, default=DATA_DIR / "issued_alert_validation.json")
    args = parser.parse_args()
    if args.cloud:
        from src import cloud_runner
        cloud_runner.pull_records(cloud_runner.connect())
        args.ledger = cloud_runner.DATA_DIR / "forecast_ledger.csv"
    response = requests.get(URL, params={"ids": STATION, "format": "json", "hours": 96}, timeout=60)
    if response.status_code == 204:
        reports = []
    else:
        response.raise_for_status()
        reports = response.json()
    station = observations(reports)
    if args.ledger.exists() and not station.empty:
        rules = evaluate(pd.read_csv(args.ledger), station)
    else:
        rules = []
    result = {
        "station": STATION,
        "source": URL,
        "observed_hours": len(station),
        "matched_rule_hours": sum(row["hours"] for row in rules),
        "scope": "Nearby airport METAR; humidity derived from temperature and dew point. "
                 "Reports assigned to UTC hour of observation. Rule-hours overlap across rules and lead bands.",
        "rules": rules,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
