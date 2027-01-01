"""Run an isolated, explicitly simulated drift handoff on cloud history.

The error injection is synthetic. Training uses real historical features.
No replay forecasts, requests or models are published to the cloud registry.
"""
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from src import cloud_runner, hourly_models, monitoring


def replay(history_path, root):
    data = pd.read_csv(history_path, parse_dates=["timestamp"]).sort_values("timestamp").tail(60 * 24).copy()
    root.mkdir(parents=True, exist_ok=True)
    data.to_csv(root / "training_features.csv", index=False)
    actual = data[["timestamp", "temperature_2m"]].copy()
    if "temperature_2m_was_missing" in data:
        missing = data["temperature_2m_was_missing"].astype(str).str.lower().isin(["true", "1", "1.0"])
        actual = actual.loc[~missing]
    actual = actual.dropna().tail(168)
    if len(actual) < 168:
        raise ValueError("At least 168 observed temperature hours are required")
    actual.to_csv(root / "observations.csv", index=False)
    registry = root / "registry"
    manifest_dir = registry / "runs" / "replay-reference"
    manifest_dir.mkdir(parents=True)
    (manifest_dir / "manifest.json").write_text(json.dumps({"metrics": {
        "temperature_c": {"test_scores_by_lead": {"1": {"rmse": 1.0}}}
    }}), encoding="utf-8")
    ledger = pd.DataFrame({"issued_at": actual["timestamp"] - pd.Timedelta(hours=1),
                           "valid_time": actual["timestamp"], "run_id": "replay-reference",
                           "metric": "temperature_c", "forecast": actual["temperature_2m"] + 10})
    ledger.to_csv(root / "forecast_ledger.csv", index=False)
    with (patch.object(monitoring, "DATA_DIR", root),
          patch.object(hourly_models, "REGISTRY", registry)):
        drift = monitoring.check_drift("replay-reference")
        if not drift["retrain_requested"]:
            raise RuntimeError("Synthetic error replay did not request training")
        request = json.loads((root / "retraining_requested.json").read_text(encoding="utf-8"))
        candidate = hourly_models.train_hourly(root / "training_features.csv", registry)
    return {"mode": "synthetic_error_replay", "real_training_data": True,
            "trigger_metrics": [event["metric"] for event in request["events"]],
            "candidate_created": (candidate / "manifest.json").is_file(),
            "production_registry_modified": False}


def main():
    project = cloud_runner.connect()
    cloud_runner.pull_history(project)
    with tempfile.TemporaryDirectory() as directory:
        result = replay(cloud_runner.DATA_DIR / "training_features.csv", Path(directory))
    print(json.dumps(result, indent=2))
    if not result["candidate_created"]:
        raise RuntimeError("Replay training did not produce a candidate")


if __name__ == "__main__":
    main()
