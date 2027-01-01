import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import standalone_runner


class StandaloneTrainingTests(unittest.TestCase):
    def test_pending_trigger_is_preserved_after_training(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            registry = root / "registry"
            registry.mkdir()
            (registry / "current.json").write_text(json.dumps({"run_id": "active"}))
            (root / "retraining_requested.json").write_text(json.dumps({
                "status": "pending", "time": "original", "run_id": "previous",
                "events": [{"metric": "aqi", "action": "retrain_requested"},
                           {"metric": "uv_index", "action": "none"}],
            }))
            with (patch.object(standalone_runner, "DATA_DIR", root),
                  patch.object(standalone_runner, "REGISTRY", registry),
                  patch.object(standalone_runner, "initialize"),
                  patch.object(standalone_runner, "train_hourly", return_value=root / "candidate"),
                  patch("src.cloud_runner.refresh_history"),
                  patch("src.monitoring.write_json") as write,
                  patch("sys.argv", ["standalone_runner", "train"])):
                standalone_runner.main()
            result = write.call_args.args[1]
            self.assertEqual(result["trigger"], "drift")
            self.assertEqual(result["request_time"], "original")
            self.assertEqual(result["previous_run_id"], "previous")
            self.assertEqual(result["trigger_metrics"], ["aqi"])
            self.assertEqual(result["active_run_id"], "active")
