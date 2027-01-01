"""Read-only inference for the deployed dashboard."""
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src.config import TIMEZONE
from src.hourly_models import (
    FORECAST_FEATURES, _add_lead_features, _bound, _predict, fetch_recent_frame,
)


def forecast_from_bundle(registry: Path) -> pd.DataFrame:
    pointer = json.loads((registry / "current.json").read_text(encoding="utf-8"))
    run_dir = registry / "runs" / pointer["run_id"]
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    frame = fetch_recent_frame()
    if len(frame) < 48:
        raise ValueError("At least 48 hours of recent data are required.")
    origin = pd.Timestamp(frame.iloc[-1]["timestamp"])
    now = pd.Timestamp.now(tz=TIMEZONE).floor("h").tz_localize(None)
    if origin > now or now - origin > pd.Timedelta(hours=2):
        raise ValueError("Recent inputs are outside the accepted forecast window.")
    forecast = pd.DataFrame({"valid_time": [origin + pd.Timedelta(hours=h) for h in range(1, 25)]})
    for metric, info in manifest["metrics"].items():
        if info["model"] == "naive_24h":
            history = frame[info["source"]].ffill(limit=3)
            predictions = [history.iloc[-1 - (24 - lead)] for lead in range(1, 25)]
        elif info["model"] == "sarimax":
            model = joblib.load(run_dir / f"{metric}.joblib")
            history = frame[info["source"]].ffill(limit=3)
            baseline = [history.iloc[-1 - (24 - lead)] for lead in range(1, 25)]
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
    if not np.isfinite(forecast.drop(columns="valid_time").to_numpy(dtype=float)).all():
        raise ValueError("The forecast contains missing or non-finite values.")
    return forecast
