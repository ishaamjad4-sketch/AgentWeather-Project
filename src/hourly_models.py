"""Train and generate forecasts for each of the next 24 hours."""

from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import requests
from sklearn.base import clone
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from src.config import DATA_DIR, LATITUDE, LONGITUDE, TIMEZONE
from src.historical_backfill import (
    AIR_URL,
    AIR_VARIABLES,
    WEATHER_VARIABLES,
    _hourly_frame,
    _request_json,
    build_training_frame,
    add_rate_features,
)


METRICS = {
    "temperature_c": "temperature_2m",
    "humidity_pct": "relative_humidity_2m",
    "precipitation_mm": "precipitation",
    "rain_probability": "rain_event",
    "aqi": "us_aqi",
    "uv_index": "uv_index",
    "wind_speed_ms": "wind_speed_10m",
    "wind_direction_deg": "wind_direction_10m",
}
FORECAST_FEATURES = ["lead_hours", "valid_hour_sin", "valid_hour_cos", "valid_day_of_week", "valid_month"]
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
REGISTRY = DATA_DIR / "hourly_models"


def _observations(frame: pd.DataFrame, source: str) -> pd.Series:
    values = pd.to_numeric(frame[source], errors="coerce")
    flag = f"{source}_was_missing"
    return values.mask(frame[flag].astype(bool)) if flag in frame else values


def _base_features(frame: pd.DataFrame) -> list[str]:
    return [
        name for name in frame
        if name != "timestamp" and not name.startswith("target_")
        and pd.api.types.is_numeric_dtype(frame[name])
    ]


def _add_lead_features(features: pd.DataFrame, origins: pd.Series, lead: int) -> pd.DataFrame:
    valid = pd.to_datetime(origins).reset_index(drop=True) + pd.Timedelta(hours=lead)
    angle = 2 * math.pi * valid.dt.hour / 24
    features = features.reset_index(drop=True).copy()
    features["lead_hours"] = lead
    features["valid_hour_sin"] = np.sin(angle)
    features["valid_hour_cos"] = np.cos(angle)
    features["valid_day_of_week"] = valid.dt.day_of_week
    features["valid_month"] = valid.dt.month
    return features


def _sample_origins(indices: np.ndarray, limit: int, seed: int) -> np.ndarray:
    if len(indices) <= limit:
        return indices
    return np.sort(np.random.default_rng(seed).choice(indices, size=limit, replace=False))


def _examples(
    frame: pd.DataFrame, observed: pd.Series, origins: np.ndarray, features: list[str]
) -> tuple[pd.DataFrame, np.ndarray, np.ndarray, np.ndarray]:
    inputs, labels, baselines, leads = [], [], [], []
    for lead in range(1, 25):
        target = observed.shift(-lead).iloc[origins].reset_index(drop=True)
        baseline = observed.shift(24 - lead).iloc[origins].reset_index(drop=True)
        valid = target.notna() & baseline.notna()
        if not valid.any():
            continue
        selected = frame.iloc[origins].reset_index(drop=True).loc[valid]
        x = _add_lead_features(selected[features], selected["timestamp"], lead)
        inputs.append(x)
        labels.append(target[valid].to_numpy(dtype=float))
        baselines.append(baseline[valid].to_numpy(dtype=float))
        leads.append(np.full(int(valid.sum()), lead))
    if not inputs:
        raise ValueError("No aligned labels and seasonal baseline values are available.")
    return pd.concat(inputs, ignore_index=True), np.concatenate(labels), np.concatenate(baselines), np.concatenate(leads)


def _pipeline(model, scale: bool) -> Pipeline:
    steps = [("imputer", SimpleImputer(strategy="median"))]
    if scale:
        steps.append(("scaler", StandardScaler()))
    return Pipeline([*steps, ("model", model)])


def _encode_direction(values: np.ndarray) -> np.ndarray:
    radians = np.deg2rad(values)
    return np.column_stack([np.sin(radians), np.cos(radians)])


def _decode_direction(values: np.ndarray) -> np.ndarray:
    return np.rad2deg(np.arctan2(values[:, 0], values[:, 1])) % 360


def _bound(metric: str, values: np.ndarray) -> np.ndarray:
    if metric == "wind_direction_deg":
        return values % 360
    if metric == "humidity_pct":
        return np.clip(values, 0, 100)
    if metric == "rain_probability":
        return np.clip(values, 0, 1)
    if metric in {"precipitation_mm", "aqi", "uv_index", "wind_speed_ms"}:
        return np.maximum(values, 0)
    return values


def _scores(metric: str, actual: np.ndarray, prediction: np.ndarray) -> dict:
    if metric == "rain_probability":
        return {"brier": float(np.mean((actual - prediction) ** 2))}
    if metric == "wind_direction_deg":
        error = (prediction - actual + 180) % 360 - 180
        encoded_actual = _encode_direction(actual)
        encoded_prediction = _encode_direction(prediction)
        return {
            "rmse": float(np.sqrt(np.mean(error ** 2))),
            "mae": float(np.mean(np.abs(error))),
            "r2": float(r2_score(encoded_actual, encoded_prediction)),
        }
    return {
        "rmse": float(np.sqrt(mean_squared_error(actual, prediction))),
        "mae": float(mean_absolute_error(actual, prediction)),
        "r2": float(r2_score(actual, prediction)),
    }


def _predict(model, metric: str, features: pd.DataFrame) -> np.ndarray:
    if metric == "rain_probability":
        prediction = model.predict_proba(features)[:, 1]
    elif metric == "wind_direction_deg":
        prediction = _decode_direction(model.predict(features))
    else:
        prediction = model.predict(features)
    return _bound(metric, np.asarray(prediction))


def _fresh_comparison(metric, selected, previous_metrics, previous_manifest, previous_dir, run_dir,
                      frame, observed, available, features, columns, score_key, test_start):
    if previous_manifest.get("protocol_version") == 2 and metric in previous_metrics:
        # The incumbent was refitted on all history through its cutoff.
        # Compare only on newly arrived observations beyond that cutoff.
        previous_end = pd.Timestamp(previous_manifest["training_data_end"])
        fresh_start = max(previous_end, pd.Timestamp(test_start) + pd.Timedelta(hours=24))
        fresh = available[(frame.iloc[available]["timestamp"] > fresh_start).to_numpy()]
        if len(fresh) < 168:
            return None
        x_fresh, y_fresh, fresh_baseline, _ = _examples(frame, observed, fresh, features)
        fresh_base_score = _scores(metric, y_fresh, fresh_baseline)[score_key]
        if fresh_base_score <= 0:
            # A dry spell gives the baseline zero error. Count the metric as a
            # tie so it cannot block promotion of every other model.
            return (metric, 1.0, 1.0)
        if selected["model"] == "naive_24h":
            candidate_prediction = fresh_baseline
        elif selected["model"] == "sarimax":
            candidate_prediction = _bound(metric, joblib.load(run_dir / f"{metric}.joblib").predict(fresh_baseline))
        elif selected["model"] == "lstm":
            from src.lstm_candidate import predict_rows
            candidate_prediction = predict_rows(joblib.load(run_dir / f"{metric}.joblib"), frame, observed, fresh)
        else:
            candidate_prediction = _predict(joblib.load(run_dir / f"{metric}.joblib"), metric, x_fresh[columns])
        previous = previous_metrics[metric]
        if previous["model"] == "naive_24h":
            prior_prediction = fresh_baseline
        elif previous["model"] == "sarimax":
            prior_prediction = _bound(metric, joblib.load(previous_dir / f"{metric}.joblib").predict(fresh_baseline))
        elif previous["model"] == "lstm":
            from src.lstm_candidate import predict_rows
            prior_prediction = predict_rows(joblib.load(previous_dir / f"{metric}.joblib"), frame, observed, fresh)
        else:
            prior_prediction = _predict(joblib.load(previous_dir / f"{metric}.joblib"), metric,
                                        x_fresh.reindex(columns=previous["features"]))
        candidate_score = _scores(metric, y_fresh, candidate_prediction)[score_key]
        prior_score = _scores(metric, y_fresh, prior_prediction)[score_key]
        return (metric, candidate_score / fresh_base_score, prior_score / fresh_base_score)

    return None

def train_hourly(data_path: Path, registry: Path) -> Path:
    frame = pd.read_csv(data_path, parse_dates=["timestamp"]).sort_values("timestamp").reset_index(drop=True)
    frame = add_rate_features(frame)
    from src.power_features import enabled, COLUMNS
    if not enabled():
        frame = frame.drop(columns=COLUMNS, errors="ignore")
    features = _base_features(frame)
    previous_dir, previous_metrics, previous_manifest = None, {}, {}
    pointer_path = registry / "current.json"
    if pointer_path.exists():
        previous_id = json.loads(pointer_path.read_text(encoding="utf-8"))["run_id"]
        previous_dir = registry / "runs" / previous_id
        previous_manifest = json.loads((previous_dir / "manifest.json").read_text(encoding="utf-8"))
        previous_metrics = previous_manifest["metrics"]
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    run_dir = registry / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    manifest = {"run_id": run_id, "timezone": TIMEZONE, "protocol_version": 2,
                "training_data_end": str(frame["timestamp"].max()), "metrics": {}}
    score_rows = []
    comparisons = []

    for metric, source in METRICS.items():
        observed = _observations(frame, source)
        available = np.flatnonzero(observed.shift(-1).notna().to_numpy())
        if len(available) < 480:
            print(f"Skipping {metric}, insufficient observed history.", flush=True)
            continue
        cutoff = frame.iloc[available[int(len(available) * 0.65)]]["timestamp"]
        test_start = frame.iloc[available[int(len(available) * 0.80)]]["timestamp"]
        times = frame.iloc[available]["timestamp"]
        train_indices = available[(times < cutoff - pd.Timedelta(hours=24)).to_numpy()]
        val_indices = available[((times >= cutoff) & (times < test_start - pd.Timedelta(hours=24))).to_numpy()]
        test_indices = available[(times >= test_start).to_numpy()]
        train_indices = _sample_origins(train_indices, 4000, 42)
        val_indices = _sample_origins(val_indices, 1000, 43)
        x_train, y_train, _, _ = _examples(frame, observed, train_indices, features)
        x_val_all, y_val, baseline, leads = _examples(frame, observed, val_indices, features)
        columns = [column for column in x_train if x_train[column].notna().mean() >= 0.5]
        x_train, x_val = x_train[columns], x_val_all[columns]
        score_key = "brier" if metric == "rain_probability" else "rmse"
        baseline_scores = _scores(metric, y_val, baseline)
        score_rows.append({"metric": metric, "model": "naive_24h", "lead_hours": "all", **baseline_scores})
        for lead in range(1, 25):
            mask = leads == lead
            if mask.any():
                score_rows.append({"metric": metric, "model": "naive_24h", "lead_hours": lead,
                                   **_scores(metric, y_val[mask], baseline[mask])})
        selected = {"source": source, "model": "naive_24h", "scores": baseline_scores, "features": columns}
        best_score = baseline_scores[score_key]
        if metric == "rain_probability":
            if len(np.unique(y_train)) < 2:
                _, y_test, test_baseline, _ = _examples(frame, observed, test_indices, features)
                selected["test_scores"] = _scores(metric, y_test, test_baseline)
                selected["test_baseline_scores"] = selected["test_scores"]
                selected["test_start"] = str(test_start)
                _, y_test, test_baseline, test_leads = _examples(frame, observed, test_indices, features)
                selected["test_scores_by_lead"] = {
                    str(lead): _scores(metric, y_test[test_leads == lead], test_baseline[test_leads == lead])
                    for lead in range(1, 25) if np.sum(test_leads == lead) >= 2
                }
                manifest["metrics"][metric] = selected
                continue
            candidates = [
                ("logistic", _pipeline(LogisticRegression(max_iter=1000), True)),
                ("random_forest", _pipeline(RandomForestClassifier(n_estimators=100, max_leaf_nodes=128, min_samples_leaf=8, n_jobs=-1, random_state=42), False)),
            ]
            fit_target = y_train.astype(int)
        else:
            candidates = [
                ("ridge", _pipeline(Ridge(alpha=1.0), True)),
                ("random_forest", _pipeline(RandomForestRegressor(n_estimators=100, max_leaf_nodes=128, min_samples_leaf=8, n_jobs=-1, random_state=42), False)),
            ]
            fit_target = _encode_direction(y_train) if metric == "wind_direction_deg" else y_train

        if metric != "wind_direction_deg":
            from src.sarimax_candidate import fit_seasonal
            try:
                seasonal = fit_seasonal(observed.loc[frame["timestamp"] < cutoff - pd.Timedelta(hours=24)])
                seasonal_prediction = _bound(metric, seasonal.predict(baseline))
                seasonal_scores = _scores(metric, y_val, seasonal_prediction)
                score_rows.append({"metric": metric, "model": "sarimax", "lead_hours": "all", **seasonal_scores})
                for lead in range(1, 25):
                    mask = leads == lead
                    if mask.any():
                        score_rows.append({"metric": metric, "model": "sarimax", "lead_hours": lead,
                                           **_scores(metric, y_val[mask], seasonal_prediction[mask])})
                if seasonal_scores[score_key] < best_score:
                    best_score = seasonal_scores[score_key]
                    selected.update({"model": "sarimax", "scores": seasonal_scores})
                    joblib.dump(seasonal, run_dir / f"{metric}.joblib")
            except (ValueError, ArithmeticError, np.linalg.LinAlgError) as error:
                print(f"SARIMAX skipped for {metric}: {type(error).__name__}", flush=True)

        print(f"Training hourly forecasts for {metric}...", flush=True)
        for name, model in candidates:
            model.fit(x_train, fit_target)
            prediction = _predict(model, metric, x_val)
            scores = _scores(metric, y_val, prediction)
            score_rows.append({"metric": metric, "model": name, "lead_hours": "all", **scores})
            for lead in range(1, 25):
                mask = leads == lead
                if mask.any():
                    score_rows.append({"metric": metric, "model": name, "lead_hours": lead, **_scores(metric, y_val[mask], prediction[mask])})
            if scores[score_key] < best_score:
                best_score = scores[score_key]
                selected.update({"model": name, "scores": scores})
                joblib.dump(model, run_dir / f"{metric}.joblib")
        from src import lstm_candidate
        if metric == "aqi" and lstm_candidate.enabled():
            try:
                lstm = lstm_candidate.LSTMCandidate().fit(
                    frame[frame["timestamp"] < cutoff - pd.Timedelta(hours=24)])
                prediction = lstm_candidate.predict_rows(lstm, frame, observed, val_indices)
                scores = _scores(metric, y_val, prediction)
                score_rows.append({"metric": metric, "model": "lstm", "lead_hours": "all", **scores})
                for lead in range(1, 25):
                    mask = leads == lead
                    if mask.any():
                        score_rows.append({"metric": metric, "model": "lstm", "lead_hours": lead,
                                           **_scores(metric, y_val[mask], prediction[mask])})
                if scores[score_key] < best_score:
                    best_score = scores[score_key]
                    selected.update({"model": "lstm", "scores": scores})
                    joblib.dump(lstm, run_dir / f"{metric}.joblib")
            except (ImportError, ValueError, RuntimeError) as error:
                print(f"LSTM skipped for {metric}: {error}", flush=True)
        if selected["model"] == "naive_24h":
            artifact = run_dir / f"{metric}.joblib"
            if artifact.exists():
                artifact.unlink()
        # The final block is scored only after model selection. It never
        # participates in fitting, feature selection or candidate selection.
        x_test_all, y_test, test_baseline, test_leads = _examples(frame, observed, test_indices, features)
        if selected["model"] == "naive_24h":
            test_prediction = test_baseline
        elif selected["model"] == "sarimax":
            test_prediction = _bound(metric, joblib.load(run_dir / f"{metric}.joblib").predict(test_baseline))
        elif selected["model"] == "lstm":
            test_prediction = lstm_candidate.predict_rows(
                joblib.load(run_dir / f"{metric}.joblib"), frame, observed, test_indices)
        else:
            test_model = joblib.load(run_dir / f"{metric}.joblib")
            test_prediction = _predict(test_model, metric, x_test_all[columns])
        selected["test_scores"] = _scores(metric, y_test, test_prediction)
        selected["test_baseline_scores"] = _scores(metric, y_test, test_baseline)
        selected["test_start"] = str(test_start)
        selected["test_scores_by_lead"] = {
            str(lead): _scores(metric, y_test[test_leads == lead], test_prediction[test_leads == lead])
            for lead in range(1, 25) if np.sum(test_leads == lead) >= 2
        }
        manifest["metrics"][metric] = selected
        comparison = _fresh_comparison(metric, selected, previous_metrics, previous_manifest, previous_dir,
                                       run_dir, frame, observed, available, features, columns, score_key, test_start)
        if comparison is not None:
            comparisons.append(comparison)
        # Refit the selected family after recording the untouched test scores.
        # The deployed artifact uses all eligible labels, including recent data.
        if selected["model"] == "sarimax":
            from src.sarimax_candidate import refit_seasonal
            joblib.dump(refit_seasonal(observed), run_dir / f"{metric}.joblib")
        elif selected["model"] == "lstm":
            joblib.dump(lstm_candidate.LSTMCandidate().fit(frame), run_dir / f"{metric}.joblib")
        elif selected["model"] != "naive_24h":
            all_indices = np.arange(len(frame) - 1)
            x_all, y_all, _, _ = _examples(frame, observed, all_indices, features)
            final_model = clone(joblib.load(run_dir / f"{metric}.joblib"))
            target = (y_all.astype(int) if metric == "rain_probability" else
                      _encode_direction(y_all) if metric == "wind_direction_deg" else y_all)
            final_model.fit(x_all[columns], target)
            joblib.dump(final_model, run_dir / f"{metric}.joblib")
            del x_all, y_all, final_model, target

    if not manifest["metrics"]:
        raise ValueError("No metrics had enough history to train.")
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False), encoding="utf-8")
    pd.DataFrame(score_rows).to_csv(run_dir / "validation_metrics.csv", index=False)
    from src.explain_models import explain

    explain(run_dir)
    try:
        from src.explain_shap import export_shap
        export_shap(run_dir, frame)
    except (ImportError, ValueError, RuntimeError, TypeError, AttributeError) as error:
        print(f"SHAP export unavailable: {type(error).__name__}", flush=True)
    registry.mkdir(parents=True, exist_ok=True)
    # The old protocol's models have seen the new validation period.
    # Establish one new baseline without comparing against those scores.
    promote = not previous_metrics or previous_manifest.get("protocol_version") != 2
    if not promote and len(comparisons) == len(previous_metrics) == len(manifest["metrics"]):
        promote = np.mean([item[1] for item in comparisons]) < np.mean([item[2] for item in comparisons])
    if promote:
        pointer = registry / "current.tmp"
        pointer.write_text(json.dumps({"run_id": run_id}), encoding="utf-8")
        pointer.replace(pointer_path)
    else:
        print("Candidate retained for review. The active run was kept because fresh comparable evidence was insufficient or did not improve.")
    print(f"Saved hourly model run to {run_dir}", flush=True)
    return run_dir


def fetch_recent_frame() -> pd.DataFrame:
    common = {"latitude": LATITUDE, "longitude": LONGITUDE, "timezone": TIMEZONE, "past_hours": 72, "forecast_hours": 1}
    weather = _hourly_frame(_request_json(FORECAST_URL, {
        **common, "hourly": ",".join(WEATHER_VARIABLES), "wind_speed_unit": "ms", "precipitation_unit": "mm",
    }), WEATHER_VARIABLES)
    air = _hourly_frame(_request_json(AIR_URL, {**common, "hourly": ",".join(AIR_VARIABLES)}), AIR_VARIABLES)
    frame = build_training_frame(weather, air)
    now = pd.Timestamp.now(tz=TIMEZONE).floor("h").tz_localize(None)
    frame = add_rate_features(frame[frame["timestamp"] <= now].reset_index(drop=True))
    from src.power_features import enabled, augment, COLUMNS
    if enabled():
        try:
            frame = augment(frame)
        except requests.RequestException:
            for column in COLUMNS:
                frame[column] = np.nan
    return frame


def generate_forecast(
    registry: Path = REGISTRY, output: Path | None = None, recent_frame: pd.DataFrame | None = None,
    persist: bool = True,
) -> pd.DataFrame:
    pointer = json.loads((registry / "current.json").read_text(encoding="utf-8"))
    run_dir = registry / "runs" / pointer["run_id"]
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    frame = fetch_recent_frame() if recent_frame is None else recent_frame
    if len(frame) < 48:
        raise ValueError("At least 48 hours of recent data are required for forecasting.")
    origin = pd.Timestamp(frame.iloc[-1]["timestamp"])
    forecast = pd.DataFrame({"valid_time": [origin + pd.Timedelta(hours=h) for h in range(1, 25)]})
    for metric, info in manifest["metrics"].items():
        if info["model"] == "naive_24h":
            history = frame[info["source"]].ffill(limit=3)
            predictions = [history.iloc[-1 - (24 - lead)] for lead in range(1, 25)]
        elif info["model"] == "sarimax":
            model = joblib.load(run_dir / f"{metric}.joblib")
            history = frame[info["source"]].ffill(limit=3)
            baseline = np.asarray([history.iloc[-1 - (24 - lead)] for lead in range(1, 25)], dtype=float)
            predictions = model.predict(baseline)
        elif info["model"] == "lstm":
            model = joblib.load(run_dir / f"{metric}.joblib")
            predictions = model.predict_origins(frame, [len(frame) - 1])[0]
        else:
            model = joblib.load(run_dir / f"{metric}.joblib")
            columns = info["features"]
            base_columns = [column for column in columns if column not in FORECAST_FEATURES]
            inputs = pd.concat([
                _add_lead_features(frame.iloc[[-1]].reindex(columns=base_columns), pd.Series([origin]), lead)
                for lead in range(1, 25)
            ], ignore_index=True)[columns]
            predictions = _predict(model, metric, inputs)
        forecast[metric] = _bound(metric, np.asarray(predictions, dtype=float))
    if not persist:
        return forecast

    output = output or DATA_DIR / "hourly_forecast.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    forecast.to_csv(output, index=False)
    ledger = forecast.melt(id_vars="valid_time", var_name="metric", value_name="forecast")
    ledger.insert(0, "issued_at", origin.isoformat())
    ledger.insert(1, "run_id", pointer["run_id"])
    ledger_path = DATA_DIR / "forecast_ledger.csv"
    from src.forecast_records import append_forecasts

    append_forecasts(ledger_path, ledger)
    print(f"Saved 24 hourly forecasts to {output} and appended the forecast ledger.")
    return forecast


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["train", "forecast"])
    parser.add_argument("--data", type=Path, default=DATA_DIR / "training_features.csv")
    parser.add_argument("--registry", type=Path, default=REGISTRY)
    args = parser.parse_args()
    if args.action == "train":
        train_hourly(args.data, args.registry)
    else:
        generate_forecast(args.registry)


if __name__ == "__main__":
    main()
