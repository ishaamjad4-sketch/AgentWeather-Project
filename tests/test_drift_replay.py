import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from src import verify_drift_replay


class DriftReplayTests(unittest.TestCase):
    def test_replay_triggers_isolated_training(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            history = root / "history.csv"
            pd.DataFrame({"timestamp": pd.date_range("2025-01-01", periods=500, freq="h"),
                          "temperature_2m": 20.0}).to_csv(history, index=False)
            def train(path, registry):
                self.assertTrue(path.is_relative_to(root / "replay"))
                candidate = registry / "runs" / "candidate"
                candidate.mkdir(parents=True)
                (candidate / "manifest.json").write_text("{}")
                return candidate
            with patch.object(verify_drift_replay.hourly_models, "train_hourly", side_effect=train):
                result = verify_drift_replay.replay(history, root / "replay")
            self.assertTrue(result["candidate_created"])
            self.assertEqual(result["trigger_metrics"], ["temperature_c"])
            self.assertFalse(result["production_registry_modified"])
