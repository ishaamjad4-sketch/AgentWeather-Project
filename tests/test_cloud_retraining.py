import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import cloud_runner


class CloudRetrainingTests(unittest.TestCase):
    def test_missing_request_skips_training(self):
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(cloud_runner, "DATA_DIR", Path(directory)),
                patch.object(cloud_runner, "connect"),
                patch.object(cloud_runner, "train_hourly") as train,
                patch("sys.argv", ["cloud_runner", "train-if-requested"]),
            ):
                cloud_runner.main()
            train.assert_not_called()

    def test_pending_request_runs_training_and_records_result(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            (data / "retraining_requested.json").write_text(
                json.dumps({"status": "pending", "time": "2026-12-29T01:00:00+00:00",
                            "run_id": "previous", "events": [
                                {"metric": "aqi", "action": "retrain_requested"}
                            ]}), encoding="utf-8"
            )
            with (
                patch.object(cloud_runner, "DATA_DIR", data),
                patch.object(cloud_runner, "connect"),
                patch.object(cloud_runner, "refresh_history"),
                patch.object(cloud_runner, "train_hourly", return_value=Path("run-1")) as train,
                patch.object(cloud_runner, "push_features"),
                patch.object(cloud_runner, "publish_run", return_value=True),
                patch.object(cloud_runner, "pull_best_run"),
                patch.object(cloud_runner, "push_records"),
                patch("src.monitoring.write_json") as write,
                patch("sys.argv", ["cloud_runner", "train-if-requested"]),
            ):
                cloud_runner.main()
            train.assert_called_once()
            self.assertEqual(write.call_args.args[1]["status"], "completed")
            self.assertTrue(write.call_args.args[1]["promoted"])
            self.assertEqual(write.call_args.args[1]["trigger"], "drift")
            self.assertEqual(write.call_args.args[1]["previous_run_id"], "previous")
            self.assertEqual(write.call_args.args[1]["trigger_metrics"], ["aqi"])

    def test_completed_request_skips_training(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            (data / "retraining_requested.json").write_text(
                json.dumps({"status": "completed"}), encoding="utf-8"
            )
            with (
                patch.object(cloud_runner, "DATA_DIR", data),
                patch.object(cloud_runner, "connect"),
                patch.object(cloud_runner, "train_hourly") as train,
                patch("sys.argv", ["cloud_runner", "train-if-requested"]),
            ):
                cloud_runner.main()
            train.assert_not_called()
