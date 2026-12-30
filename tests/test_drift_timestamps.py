import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from src import monitoring


class DriftTimestampTests(unittest.TestCase):
    def test_restored_mixed_timestamps_match_observations(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            registry = root / "registry"
            run = registry / "runs" / "test"
            run.mkdir(parents=True)
            (run / "manifest.json").write_text(json.dumps({
                "metrics": {"temperature_c": {"scores": {"rmse": 2.0}}}
            }), encoding="utf-8")
            times = pd.date_range("2026-01-02", periods=24, freq="h")
            pd.DataFrame({"timestamp": times, "temperature_2m": 10.0}).to_csv(
                root / "observations.csv", index=False
            )
            pd.DataFrame({
                "issued_at": ["2026-01-01T23:00:00"] * 23 + ["20260101T130736634466Z", "2026-01-01T23:30:00"],
                "valid_time": [t.isoformat() if i % 2 else str(t) for i, t in enumerate(times)] + [str(times[0])],
                "metric": ["temperature_c"] * 25,
                "run_id": ["test"] * 25,
                "forecast": ["11.0"] * 24 + ["invalid"],
            }).to_csv(root / "forecast_ledger.csv", index=False)
            with patch.object(monitoring, "DATA_DIR", root), patch(
                "src.hourly_models.REGISTRY", registry
            ):
                result = monitoring.check_drift("test")
            event = next(e for e in result["events"]
                         if e["metric"] == "temperature_c" and e["type"] == "model")
            self.assertEqual(event["sample_count"], 24)
            self.assertAlmostEqual(event["score"], 0.5)

    def test_compact_utc_and_invalid_timestamps(self):
        parsed = monitoring._utc_times(pd.Series(["20261221T130736634466Z", "invalid"]))
        self.assertEqual(parsed.iloc[0], pd.Timestamp("2026-12-21T13:07:36.634466Z"))
        self.assertTrue(pd.isna(parsed.iloc[1]))
