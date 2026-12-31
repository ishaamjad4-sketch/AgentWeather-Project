"""Exercise the local drift-to-training handoff with simulated observations."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from src import cloud_runner, monitoring


class DriftTrainingIntegrationTests(unittest.TestCase):
    def test_simulated_drift_reaches_training_and_keeps_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pd.DataFrame({
                "timestamp": pd.date_range("2026-01-01", periods=300, freq="h"),
                "temperature_2m": range(300),
            }).to_csv(root / "training_features.csv", index=False)
            pd.DataFrame({
                "timestamp": pd.date_range("2026-02-01", periods=72, freq="h"),
                "temperature_2m": [1000.] * 72,
            }).to_csv(root / "observations.csv", index=False)
            times = pd.date_range("2026-02-01", periods=168, freq="h")
            pd.DataFrame({"timestamp": times, "temperature_2m": 10.}).to_csv(
                root / "observations.csv", index=False)
            pd.DataFrame({"issued_at": times - pd.Timedelta(hours=24), "valid_time": times,
                          "metric": "temperature_c", "run_id": "previous", "forecast": 20.}).to_csv(
                root / "forecast_ledger.csv", index=False)
            registry = root / "registry" / "runs" / "previous"
            registry.mkdir(parents=True)
            (registry / "manifest.json").write_text(json.dumps({
                "metrics": {"temperature_c": {"scores": {"rmse": 2.0},
                    "test_scores_by_lead": {str(h): {"rmse": 2.0} for h in range(1, 25)}}}
            }), encoding="utf-8")
            with (
                patch.object(monitoring, "DATA_DIR", root),
                patch("src.hourly_models.REGISTRY", root / "registry"),
                patch.object(cloud_runner, "DATA_DIR", root),
                patch.object(cloud_runner, "connect"),
                patch.object(cloud_runner, "refresh_history"),
                patch.object(cloud_runner, "train_hourly", return_value=Path("candidate")) as train,
                patch.object(cloud_runner, "push_features"),
                patch.object(cloud_runner, "publish_run", return_value=False),
                patch.object(cloud_runner, "pull_best_run"),
                patch.object(cloud_runner, "push_records"),
                patch("sys.argv", ["cloud_runner", "train-if-requested"]),
            ):
                drift = monitoring.check_drift("previous")
                self.assertTrue(drift["retrain_requested"])
                cloud_runner.main()
            train.assert_called_once()
            result = json.loads((root / "retraining_requested.json").read_text(encoding="utf-8"))
            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["trigger"], "drift")
            self.assertEqual(result["previous_run_id"], "previous")
            self.assertIn("temperature_c", result["trigger_metrics"])
