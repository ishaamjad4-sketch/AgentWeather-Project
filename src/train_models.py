"""Train and time-validate local models from the historical backfill CSV."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    accuracy_score,
    mean_absolute_error,
    mean_squared_error,
    r2_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from statsmodels.tsa.statespace.sarimax import SARIMAX

from src.config import DATA_DIR


REGRESSION_TARGETS = {
    "temperature_2m": ("target_temperature_2m_h24", "temperature_2m"),
    "precipitation_mm": ("target_precipitation_h24", "precipitation"),
    "humidity_pct": ("target_relative_humidity_2m_h24", "relative_humidity_2m"),
    "aqi": ("target_us_aqi_h24", "us_aqi"),
    "uv_index": ("target_uv_index_h24", "uv_index"),
    "wind_speed_ms": ("target_wind_speed_10m_h24", "wind_speed_10m"),
    "wind_direction_deg": ("target_wind_direction_10m_h24", "wind_direction_10m"),
}
RAIN_TARGET = "target_rain_event_h24"
HORIZON = pd.Timedelta(hours=24)
MINIMUM_ROWS = 240
MINIMUM_RAIN_ROWS = 240


def _regression_scores(actual: np.ndarray, predicted: np.ndarray) -> dict:
    return {
        "rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
        "mae": float(mean_absolute_error(actual, predicted)),
        "r2": float(r2_score(actual, predicted)) if len(actual) > 1 else float("nan"),
    }


def _regressor_pipeline(estimator) -> Pipeline:
    steps = [("imputer", SimpleImputer(strategy="median"))]
    if isinstance(estimator, Ridge):
        steps.append(("scaler", StandardScaler()))
    steps.append(("model", estimator))
    return Pipeline(steps)


def _feature_columns(frame: pd.DataFrame) -> list[str]:
    excluded = {"timestamp"}
    excluded.update(column for column in frame if column.startswith("target_"))
    return [
        column
        for column in frame.columns
        if column not in excluded and pd.api.types.is_numeric_dtype(frame[column])
    ]


def _split_target(
    frame: pd.DataFrame, target: str, baseline_column: str
) -> tuple[pd.DataFrame, pd.DataFrame]:
    # Every candidate and the baseline must be scored on the same rows.
    labelled = frame.dropna(subset=[target, baseline_column]).sort_values("timestamp").copy()
    if len(labelled) < MINIMUM_ROWS:
        return labelled.iloc[0:0], labelled.iloc[0:0]

    split_at = int(len(labelled) * 0.8)
    validation_start = pd.Timestamp(labelled.iloc[split_at]["timestamp"])
    # Purge the 24 rows whose labels would extend across the validation boundary.
    train = labelled[labelled["timestamp"] < validation_start - HORIZON]
    validation = labelled[labelled["timestamp"] >= validation_start]
    return train, validation


def _record_scores(metric: str, model_name: str, split: str, scores: dict) -> dict:
    return {"metric": metric, "model": model_name, "split": split, **scores}


def train_regressor(
    frame: pd.DataFrame,
    metric: str,
    target: str,
    baseline_column: str,
    feature_columns: list[str],
    registry_dir: Path,
) -> list[dict]:
    train, validation = _split_target(frame, target, baseline_column)
    if train.empty or validation.empty:
        print(f"Skipping {metric}: fewer than {MINIMUM_ROWS} labelled rows.")
        return []

    X_train = train[feature_columns]
    X_validation = validation[feature_columns]
    y_train = train[target].astype(float).to_numpy()
    y_validation = validation[target].astype(float).to_numpy()

    baseline = validation[baseline_column].astype(float).to_numpy()
    baseline_mask = np.isfinite(baseline)
    if not baseline_mask.any():
        print(f"Skipping {metric}: no valid 24-hour naive baseline rows.")
        return []

    results = [
        _record_scores(
            metric,
            "naive_24h",
            "validation",
            _regression_scores(y_validation[baseline_mask], baseline[baseline_mask]),
        )
    ]
    candidates = [
        ("ridge", _regressor_pipeline(Ridge(alpha=1.0))),
        (
            "random_forest",
            _regressor_pipeline(
                RandomForestRegressor(
                    n_estimators=120,
                    max_depth=12,
                    max_leaf_nodes=128,
                    min_samples_leaf=5,
                    max_features=0.8,
                    max_samples=0.7,
                    random_state=42,
                    n_jobs=-1,
                )
            ),
        ),
    ]

    fitted = []
    for model_name, model in candidates:
        model.fit(X_train, y_train)
        prediction = model.predict(X_validation)
        scores = _regression_scores(y_validation, prediction)
        results.append(_record_scores(metric, model_name, "validation", scores))
        fitted.append((model_name, model, prediction, scores))

    # Limit the seasonal model to 90 days to keep local training manageable.
    recent_train = train.tail(24 * 90)
    try:
        statistical = SARIMAX(
            recent_train[target].astype(float),
            order=(1, 0, 0),
            seasonal_order=(1, 0, 0, 24),
            trend="c",
            enforce_stationarity=True,
            enforce_invertibility=True,
        ).fit(disp=False, maxiter=40)
        offsets = (
            (validation["timestamp"] - recent_train.iloc[-1]["timestamp"]) / pd.Timedelta(hours=1)
        ).astype(int).to_numpy()
        forecasts = np.asarray(statistical.forecast(steps=int(offsets.max())))
        statistical_prediction = forecasts[offsets - 1]
        statistical_scores = _regression_scores(y_validation, statistical_prediction)
        results.append(_record_scores(metric, "sarimax_seasonal_24", "validation", statistical_scores))
        fitted.append(("sarimax_seasonal_24", statistical, statistical_prediction, statistical_scores))
    except Exception as error:
        print(f"SARIMAX skipped for {metric}: {error}")

    baseline_rmse = next(row["rmse"] for row in results if row["model"] == "naive_24h")
    eligible = [item for item in fitted if item[3]["rmse"] < baseline_rmse]
    if eligible:
        best_name, best_model, _, best_scores = min(eligible, key=lambda item: item[3]["rmse"])
        registry_dir.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "metric": metric,
                "target": target,
                "model_name": best_name,
                "model": best_model,
                "feature_columns": feature_columns,
                "validation_scores": best_scores,
                "trained_at_utc": datetime.now(timezone.utc).isoformat(),
            },
            registry_dir / f"{metric}.joblib",
        )
        print(f"Selected {best_name} for {metric} (validation RMSE {best_scores['rmse']:.3f}, naive {baseline_rmse:.3f}).")
    else:
        print(f"No model beat the 24-hour naive baseline for {metric}; no model was promoted.")
    return results


def train_rain_classifier(
    frame: pd.DataFrame,
    feature_columns: list[str],
    registry_dir: Path,
) -> list[dict]:
    train, validation = _split_target(frame, RAIN_TARGET, "rain_event")
    if len(train) < MINIMUM_RAIN_ROWS or validation.empty:
        print(f"Skipping rain probability: fewer than {MINIMUM_RAIN_ROWS} labelled rows.")
        return []

    y_train = train[RAIN_TARGET].astype(int).to_numpy()
    y_validation = validation[RAIN_TARGET].astype(int).to_numpy()
    baseline = validation["rain_event"].astype(float).to_numpy()
    baseline_mask = np.isfinite(baseline)
    if not baseline_mask.any() or len(np.unique(y_train)) < 2:
        print("Skipping rain probability: baseline unavailable or training labels have one class.")
        return []

    results = []
    baseline_brier = float(np.mean((baseline[baseline_mask] - y_validation[baseline_mask]) ** 2))
    results.append({
        "metric": "rain_probability",
        "model": "naive_24h",
        "split": "validation",
        "brier": baseline_brier,
        "accuracy": float(accuracy_score(y_validation[baseline_mask], baseline[baseline_mask] >= 0.5)),
        "roc_auc": float("nan"),
    })

    candidates = [
        ("logistic_regression", Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("model", LogisticRegression(max_iter=1000, class_weight="balanced")),
        ])),
        ("random_forest_classifier", Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("model", RandomForestClassifier(
                n_estimators=120,
                max_depth=12,
                max_leaf_nodes=128,
                min_samples_leaf=5,
                max_samples=0.7,
                class_weight="balanced_subsample",
                random_state=42,
                n_jobs=-1,
            )),
        ])),
    ]
    fitted = []
    for model_name, model in candidates:
        model.fit(train[feature_columns], y_train)
        probabilities = model.predict_proba(validation[feature_columns])[:, 1]
        brier = float(np.mean((probabilities - y_validation) ** 2))
        auc = float(roc_auc_score(y_validation, probabilities)) if len(np.unique(y_validation)) > 1 else float("nan")
        scores = {
            "brier": brier,
            "accuracy": float(accuracy_score(y_validation, probabilities >= 0.5)),
            "roc_auc": auc,
        }
        results.append({"metric": "rain_probability", "model": model_name, "split": "validation", **scores})
        fitted.append((model_name, model, scores))

    eligible = [item for item in fitted if item[2]["brier"] < baseline_brier]
    if eligible:
        best_name, best_model, scores = min(eligible, key=lambda item: item[2]["brier"])
        registry_dir.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "metric": "rain_probability",
                "target": RAIN_TARGET,
                "model_name": best_name,
                "model": best_model,
                "feature_columns": feature_columns,
                "validation_scores": scores,
                "trained_at_utc": datetime.now(timezone.utc).isoformat(),
            },
            registry_dir / "rain_probability.joblib",
        )
        print(f"Selected {best_name} for rain probability (Brier {scores['brier']:.3f}, naive {baseline_brier:.3f}).")
    else:
        print("No rain classifier beat the 24-hour naive baseline; no model was promoted.")
    return results


def train(data_path: Path, registry_dir: Path, metrics_path: Path) -> pd.DataFrame:
    if not data_path.exists():
        raise FileNotFoundError(f"Training data not found: {data_path}. Run src.historical_backfill first.")

    frame = pd.read_csv(data_path, parse_dates=["timestamp"])
    feature_columns = _feature_columns(frame)
    if not feature_columns:
        raise ValueError("No numeric feature columns were found in the training file.")

    results = []
    metrics_path.parent.mkdir(parents=True, exist_ok=True)

    def save_progress() -> None:
        # Keep completed metrics if a later model takes a long time or fails.
        temporary_path = metrics_path.with_suffix(".tmp")
        pd.DataFrame(results).to_csv(temporary_path, index=False)
        temporary_path.replace(metrics_path)

    for metric, (target, baseline_column) in REGRESSION_TARGETS.items():
        if target not in frame or baseline_column not in frame:
            print(f"Skipping {metric}: required target or baseline column is missing.")
            continue
        print(f"Training {metric}...", flush=True)
        results.extend(train_regressor(frame, metric, target, baseline_column, feature_columns, registry_dir))
        save_progress()
    if RAIN_TARGET in frame and "rain_event" in frame:
        results.extend(train_rain_classifier(frame, feature_columns, registry_dir))
        save_progress()

    result_frame = pd.DataFrame(results)
    save_progress()
    print(f"Saved validation metrics to {metrics_path}")
    return result_frame


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA_DIR / "training_features.csv")
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    parser.add_argument("--registry", type=Path, default=DATA_DIR / "model_registry" / "runs" / run_id)
    parser.add_argument("--metrics", type=Path, default=DATA_DIR / "model_metrics.csv")
    args = parser.parse_args()
    train(args.data, args.registry, args.metrics)


if __name__ == "__main__":
    main()
