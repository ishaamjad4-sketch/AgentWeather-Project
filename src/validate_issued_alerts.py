"""Score alerts from issued forecasts against independent station observations.

The observations CSV needs timestamp (UTC), temperature_c, humidity_pct and
wind_speed_ms columns. Each rule is scored once per valid hour and lead band,
using the latest forecast issued before that hour.
"""
import argparse
import json
from pathlib import Path

import pandas as pd

from src.monitoring import _utc_times
from src.validate_station_alerts import flags

METRICS = ["temperature_c", "humidity_pct", "wind_speed_ms"]
NEEDS = {"heat": METRICS[:2], "cold": METRICS[:1], "humidity": METRICS[1:2], "wind": METRICS[2:]}
BANDS = [(1, 6), (7, 12), (13, 24)]


def evaluate(ledger, observed):
    data = ledger[ledger["metric"].isin(METRICS)].copy()
    for column in ("issued_at", "valid_time"):
        data[column] = _utc_times(data[column])
    data["forecast"] = pd.to_numeric(data["forecast"], errors="coerce")
    data["lead"] = (data["valid_time"] - data["issued_at"]).dt.total_seconds() / 3600
    station = observed.copy()
    station["valid_time"] = _utc_times(station["timestamp"]).dt.round("h")
    station = station.dropna(subset=["valid_time"]).drop_duplicates("valid_time", keep="last").set_index("valid_time")
    results = []
    for low, high in BANDS:
        band = data[data["lead"].between(low, high)].sort_values("issued_at")
        band = band.drop_duplicates(["valid_time", "metric"], keep="last")
        wide = band.pivot(index="valid_time", columns="metric", values="forecast").reindex(columns=METRICS)
        common = wide.index.intersection(station.index)
        predicted = wide.loc[common]
        truth = station.loc[common].reindex(columns=METRICS).apply(pd.to_numeric, errors="coerce")
        for rule, needed in NEEDS.items():
            valid = predicted[needed].notna().all(axis=1) & truth[needed].notna().all(axis=1)
            p, a = flags(predicted[valid])[rule], flags(truth[valid])[rule]
            tp, fp, fn = int((p & a).sum()), int((p & ~a).sum()), int((~p & a).sum())
            results.append({"rule": rule, "leads": f"{low}-{high}", "hours": int(valid.sum()),
                            "events": tp + fn, "tp": tp, "fp": fp, "fn": fn,
                            "precision": tp / (tp + fp) if tp + fp else None,
                            "recall": tp / (tp + fn) if tp + fn else None})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--observations", type=Path, required=True)
    parser.add_argument("--station", required=True, help="Station name and distance, recorded in the report")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = {"station": args.station,
              "rules": evaluate(pd.read_csv(args.ledger), pd.read_csv(args.observations))}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
