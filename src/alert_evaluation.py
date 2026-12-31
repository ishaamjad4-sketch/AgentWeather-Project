"""Evaluate hourly rule triggers against matched provider values.

This measures agreement with the provider, not verified real-world hazards.
"""
from pathlib import Path

import pandas as pd

from agents.hazard_alerts import build_alerts
from src.hourly_models import METRICS
from src.monitoring import _observed, _utc_times

REQUIRED = {
    "heat": ["temperature_c", "humidity_pct"], "cold": ["temperature_c", "humidity_pct"],
    "humidity": ["humidity_pct"], "rain": ["precipitation_mm", "rain_probability"],
    "air_quality": ["aqi"], "uv": ["uv_index"], "wind": ["wind_speed_ms", "wind_direction_deg"],
}


def evaluate(ledger_path: Path, observations_path: Path, limit: int = 500) -> list[dict]:
    if not ledger_path.exists() or not observations_path.exists():
        return []
    ledger = pd.read_csv(ledger_path)
    observed = pd.read_csv(observations_path)
    if ledger.empty or observed.empty:
        return []
    ledger["valid_time"] = _utc_times(ledger["valid_time"])
    ledger["issued_at"] = _utc_times(ledger["issued_at"])
    ledger["forecast"] = pd.to_numeric(ledger["forecast"], errors="coerce")
    ledger = ledger.dropna(subset=["valid_time", "issued_at", "forecast"])
    ledger = ledger[ledger["issued_at"] < ledger["valid_time"]]
    ledger = ledger.sort_values("issued_at").drop_duplicates(["valid_time", "metric"], keep="last")
    predictions = ledger.pivot(index="valid_time", columns="metric", values="forecast").tail(limit)
    observed["timestamp"] = _utc_times(observed["timestamp"])
    actual = pd.DataFrame({"timestamp": observed["timestamp"]})
    for metric, source in METRICS.items():
        if source in observed:
            actual[metric] = _observed(observed, source)
    actual = actual.dropna(subset=["timestamp"]).drop_duplicates("timestamp", keep="last").set_index("timestamp")
    common = predictions.index.intersection(actual.index)
    counts = {code: [0, 0, 0, 0] for code in REQUIRED}
    for stamp in common:
        pred, truth = predictions.loc[stamp], actual.loc[stamp]
        eligible = {code for code, cols in REQUIRED.items()
                    if all(c in pred and c in truth and pd.notna(pred[c]) and pd.notna(truth[c]) for c in cols)}
        if not eligible:
            continue
        def codes(row):
            data = row.to_dict()
            data["valid_time"] = stamp
            # Alert rules require the full schema even if a particular metric is unavailable.
            for metric in METRICS:
                data.setdefault(metric, float("nan"))
            return {a["code"] for a in build_alerts(pd.DataFrame([data]), generate_commentary=False)}
        predicted_codes, actual_codes = codes(pred), codes(truth)
        for code in eligible:
            p, a = code in predicted_codes, code in actual_codes
            counts[code][0 if p and a else 1 if p else 2 if a else 3] += 1
    rows = []
    for code, (tp, fp, fn, tn) in counts.items():
        if not tp + fp + fn + tn:
            continue
        precision = tp / (tp + fp) if tp + fp else None
        recall = tp / (tp + fn) if tp + fn else None
        f1 = (2 * precision * recall / (precision + recall) if precision + recall else 0.0) if precision is not None and recall is not None else None
        rows.append({"code": code, "true_positive": tp, "false_positive": fp, "false_negative": fn,
                     "true_negative": tn, "precision": precision, "recall": recall, "f1": f1})
    return rows


if __name__ == "__main__":
    import json
    from src.config import DATA_DIR
    print(json.dumps(evaluate(DATA_DIR / "forecast_ledger.csv", DATA_DIR / "observations.csv"), indent=2))
