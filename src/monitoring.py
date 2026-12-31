"""Persist recent observations and assess feature and forecast drift."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from src.config import DATA_DIR, TIMEZONE


DATA_DRIFT_THRESHOLD = 0.25
MODEL_DRIFT_RATIO = 1.5
MIN_ERROR_HOURS = 168


def append_log(filename: str, record: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with (DATA_DIR / filename).open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")


def write_json(filename: str, record: dict) -> None:
    path = DATA_DIR / filename
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(record, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def save_observations(frame: pd.DataFrame) -> None:
    from src.hourly_models import METRICS

    sources = list(dict.fromkeys(METRICS.values()))
    columns = ["timestamp", *sources, *(f"{source}_was_missing" for source in sources)]
    recent = frame[columns].copy()
    path = DATA_DIR / "observations.csv"
    if path.exists():
        recent = pd.concat([pd.read_csv(path), recent], ignore_index=True)
    recent["timestamp"] = pd.to_datetime(recent["timestamp"])
    recent = recent.drop_duplicates("timestamp", keep="last").sort_values("timestamp")
    temporary = path.with_suffix(".tmp")
    recent.to_csv(temporary, index=False)
    temporary.replace(path)


def _observed(frame: pd.DataFrame, source: str) -> pd.Series:
    values = pd.to_numeric(frame[source], errors="coerce")
    flag = f"{source}_was_missing"
    if flag in frame:
        values = values.mask(frame[flag].astype(str).str.lower().isin(["true", "1"]))
    return values


def parse_utc_time(value) -> pd.Timestamp:
    """Parse ISO or compact UTC timestamps, treating naive values as local."""
    if isinstance(value, str) and len(value) == 22 and value[8] == "T" and value[-1] == "Z":
        stamp = pd.Timestamp(datetime.strptime(value, "%Y%m%dT%H%M%S%fZ").replace(tzinfo=timezone.utc))
    else:
        stamp = pd.Timestamp(value)
    if stamp.tzinfo is None:
        stamp = stamp.tz_localize(TIMEZONE)
    return stamp.tz_convert("UTC")


def _utc_times(values: pd.Series) -> pd.Series:
    """Normalize mixed restored timestamps, treating naive values as local."""
    def convert(value):
        if pd.isna(value):
            return pd.NaT
        try:
            return parse_utc_time(value)
        except (ValueError, TypeError, OverflowError):
            return pd.NaT

    parsed = pd.to_datetime(values.map(convert), utc=True)
    invalid = int((values.notna() & parsed.isna()).sum())
    if invalid:
        logging.getLogger(__name__).warning("Ignoring %d invalid timestamps in drift checks", invalid)
    return parsed


def population_stability(reference: pd.Series, live: pd.Series) -> float | None:
    reference = reference.dropna().to_numpy(dtype=float)
    live = live.dropna().to_numpy(dtype=float)
    if len(reference) < 200 or len(live) < 48 or np.unique(reference).size < 2:
        return None
    unique = np.unique(reference)
    if len(unique) <= 10:
        interior = (unique[:-1] + unique[1:]) / 2
    else:
        interior = np.unique(np.quantile(reference, np.arange(0.1, 1, 0.1)))
    edges = np.r_[-np.inf, interior, np.inf]
    expected = np.histogram(reference, bins=edges)[0] / len(reference)
    actual = np.histogram(live, bins=edges)[0] / len(live)
    expected = np.maximum(expected, 0.0001)
    actual = np.maximum(actual, 0.0001)
    return float(np.sum((actual - expected) * np.log(actual / expected)))


def circular_stability(reference: pd.Series, live: pd.Series) -> float | None:
    """Compare directions relative to the reference mean, across north."""
    angles = np.deg2rad(reference.dropna().to_numpy(dtype=float))
    if len(angles) < 200 or len(live.dropna()) < 48:
        return None
    sine, cosine = np.mean(np.sin(angles)), np.mean(np.cos(angles))
    # A near-uniform reference has no stable mean direction.
    center = np.rad2deg(np.arctan2(sine, cosine)) if np.hypot(sine, cosine) > 0.05 else 0.0

    def rotate(values):
        return (pd.to_numeric(values, errors="coerce") - center + 180) % 360 - 180

    return population_stability(rotate(reference), rotate(live))


def check_drift(run_id: str) -> dict:
    from src.hourly_models import METRICS, REGISTRY

    now = datetime.now(timezone.utc).isoformat()
    reference_path = DATA_DIR / "training_features.csv"
    live_path = DATA_DIR / "observations.csv"
    ledger_path = DATA_DIR / "forecast_ledger.csv"
    manifest_path = REGISTRY / "runs" / run_id / "manifest.json"
    reference = pd.read_csv(reference_path, parse_dates=["timestamp"]) if reference_path.exists() else None
    live = pd.read_csv(live_path).tail(24 * 14) if live_path.exists() else None
    # Parse timestamps via _utc_times so mixed legacy formats are not coerced
    # prematurely by read_csv(parse_dates=...).
    ledger = pd.read_csv(ledger_path) if ledger_path.exists() else None
    if live is not None:
        live["timestamp"] = _utc_times(live["timestamp"])
    if ledger is not None:
        for column in ("issued_at", "valid_time"):
            ledger[column] = _utc_times(ledger[column])
        # Restored CSVs can contain numeric strings alongside legacy values.
        # Exclude invalid forecasts before deduplication and drift scoring.
        ledger["forecast"] = pd.to_numeric(ledger["forecast"], errors="coerce").replace(
            [np.inf, -np.inf], np.nan
        )
        ledger = ledger.dropna(subset=["issued_at", "valid_time", "forecast"])
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {"metrics": {}}
    # Compare the live window with prior years at the same time of year.
    # Distribution shifts are diagnostic only. Weather changes naturally.
    seasonal_reference = None
    if reference is not None and live is not None and not live.empty:
        end = live["timestamp"].max()
        start = live["timestamp"].min()
        if pd.notna(end) and pd.notna(start):
            local = _utc_times(reference["timestamp"])
            day = local.dt.tz_convert(TIMEZONE).dt.day_of_year
            target_day = end.tz_convert(TIMEZONE).day_of_year
            distance = (day - target_day).abs()
            mask = (local < start - pd.Timedelta(days=14)) & (np.minimum(distance, 366 - distance) <= 45)
            seasonal_reference = reference.loc[mask]
            if len(seasonal_reference) < 200:
                seasonal_reference = reference.loc[(local < start - pd.Timedelta(days=14)) &
                                                   (local >= start - pd.Timedelta(days=365))]
    events = []
    for metric, source in METRICS.items():
        data_score = None
        if seasonal_reference is not None and source in seasonal_reference and source in live:
            stability = circular_stability if metric == "wind_direction_deg" else population_stability
            data_score = stability(_observed(seasonal_reference, source), _observed(live, source))
        data_action = "monitor_only" if data_score is not None and data_score > DATA_DRIFT_THRESHOLD else "none"
        events.append({"time": now, "metric": metric, "type": "data", "score": data_score,
                       "threshold": DATA_DRIFT_THRESHOLD, "action": data_action})

        ratio = None
        sample_count = 0
        if live is not None and ledger is not None and source in live and metric in manifest["metrics"]:
            actual = live[["timestamp"]].copy()
            actual["actual"] = _observed(live, source)
            forecasts = ledger[(ledger["metric"] == metric) & (ledger["run_id"] == run_id)
                               & (ledger["issued_at"] < ledger["valid_time"])].copy()
            # Keep each issued lead. A valid hour can have 24 distinct forecasts.
            forecasts = forecasts.drop_duplicates(["issued_at", "valid_time"], keep="last")
            matched = forecasts.merge(actual, left_on="valid_time", right_on="timestamp").dropna(subset=["actual", "forecast"])
            matched["lead"] = ((matched["valid_time"] - matched["issued_at"]).dt.total_seconds() / 3600).round().astype(int)
            matched = matched[matched["lead"].between(1, 24)]
            info = manifest["metrics"][metric]
            references = info.get("test_scores_by_lead", {})
            score_name = "brier" if metric == "rain_probability" else "rmse"
            sample_count = matched["valid_time"].nunique()
            matched = matched[matched["lead"].map(
                lambda h: str(h) in references and references[str(h)].get(score_name, 0) > 0)]
            if sample_count >= MIN_ERROR_HOURS and not matched.empty:
                errors = matched["forecast"].to_numpy(dtype=float) - matched["actual"].to_numpy(dtype=float)
                if metric == "wind_direction_deg":
                    errors = (errors + 180) % 360 - 180
                expected = matched["lead"].map(
                    lambda h: references[str(h)][score_name]).to_numpy(dtype=float)
                # Pool squared errors and lead-specific reference MSEs with
                # identical lead weights. Brier scores already are mean squares.
                denominator = np.mean(expected if metric == "rain_probability" else expected ** 2)
                if denominator > 0:
                    ratio = float(np.mean(errors ** 2) / denominator)
                    if metric != "rain_probability":
                        ratio = float(np.sqrt(ratio))
        model_action = "retrain_requested" if ratio is not None and ratio > MODEL_DRIFT_RATIO else "none"
        events.append({"time": now, "metric": metric, "type": "model", "score": ratio,
                       "threshold": MODEL_DRIFT_RATIO, "action": model_action, "sample_count": sample_count})
    request_path = DATA_DIR / "retraining_requested.json"
    previous = {}
    if request_path.exists():
        previous = json.loads(request_path.read_text(encoding="utf-8"))
        completed_at = previous.get("time") if previous.get("status") == "completed" else None
        if completed_at and (datetime.now(timezone.utc) - datetime.fromisoformat(completed_at)).total_seconds() < 86400:
            for event in events:
                if event["action"] == "retrain_requested":
                    event["action"] = "retraining_cooldown"
    for event in events:
        append_log("drift_log.jsonl", event)
    requested = any(event["action"] == "retrain_requested" for event in events)
    # Preserve the original trigger until a training run consumes it.
    if requested and previous.get("status") != "pending":
        write_json("retraining_requested.json", {"status": "pending", "time": now, "run_id": run_id, "events": [
            event for event in events if event["action"] == "retrain_requested"
        ]})
    return {"events": events, "retrain_requested": requested}
