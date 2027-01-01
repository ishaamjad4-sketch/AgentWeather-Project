import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.forecast_records import append_forecasts


class ForecastRecordTests(unittest.TestCase):
    def test_repeated_origins_and_equivalent_timezones_are_not_counted_twice(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ledger.csv"
            row = {"issued_at": "2026-01-01T12:00:00", "run_id": "run",
                   "valid_time": "2026-01-01T13:00:00", "metric": "aqi", "forecast": 80.0}
            self.assertEqual(append_forecasts(path, pd.DataFrame([row, row])), 1)
            repeated = {**row, "issued_at": "2026-01-01T07:00:00Z",
                        "valid_time": "2026-01-01T08:00:00Z", "forecast": 99.0}
            self.assertEqual(append_forecasts(path, pd.DataFrame([repeated])), 0)
            different = {**repeated, "run_id": "new-run"}
            self.assertEqual(append_forecasts(path, pd.DataFrame([different])), 1)
            saved = pd.read_csv(path)
            self.assertEqual(saved["forecast"].tolist(), [80.0, 99.0])

    def test_append_respects_existing_header_order(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ledger.csv"
            row = {"issued_at": "2026-01-01T12:00:00", "run_id": "run",
                   "valid_time": "2026-01-01T13:00:00", "metric": "aqi", "forecast": 80.0}
            pd.DataFrame([row])[list(reversed(row))].to_csv(path, index=False)
            self.assertEqual(append_forecasts(path, pd.DataFrame([{**row, "metric": "uv_index"}])), 1)
            self.assertEqual(pd.read_csv(path)["metric"].tolist(), ["aqi", "uv_index"])

    def test_invalid_timestamp_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            row = {"issued_at": "invalid", "run_id": "run", "valid_time": "2026-01-01",
                   "metric": "aqi", "forecast": 80.0}
            with self.assertRaises(ValueError):
                append_forecasts(Path(directory) / "ledger.csv", pd.DataFrame([row]))
