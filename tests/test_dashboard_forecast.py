"""Check dashboard freshness and missing-value handling without network access."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from dashboard.live_forecast import forecast_from_bundle
from src.config import TIMEZONE


class DashboardForecastTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.registry = Path(self.temp.name)
        run = self.registry / "runs" / "test"
        run.mkdir(parents=True)
        (self.registry / "current.json").write_text(json.dumps({"run_id": "test"}))
        (run / "manifest.json").write_text(json.dumps({
            "metrics": {"uv_index": {"source": "uv_index", "model": "naive_24h"}}
        }))

    def frame(self, age=0, value=1.0):
        end = pd.Timestamp.now(tz=TIMEZONE).floor("h").tz_localize(None) - pd.Timedelta(hours=age)
        return pd.DataFrame({"timestamp": pd.date_range(end=end, periods=72, freq="h"),
                             "uv_index": np.full(72, value)})

    def test_fresh_forecast_has_24_hours(self):
        with patch("dashboard.live_forecast.fetch_recent_frame", return_value=self.frame()):
            forecast = forecast_from_bundle(self.registry)
        self.assertEqual(len(forecast), 24)
        self.assertTrue(forecast["uv_index"].eq(1).all())

    def test_stale_inputs_are_rejected(self):
        with patch("dashboard.live_forecast.fetch_recent_frame", return_value=self.frame(age=3)):
            with self.assertRaises(ValueError):
                forecast_from_bundle(self.registry)

    def test_missing_values_are_rejected(self):
        with patch("dashboard.live_forecast.fetch_recent_frame", return_value=self.frame(value=np.nan)):
            with self.assertRaises(ValueError):
                forecast_from_bundle(self.registry)


if __name__ == "__main__":
    unittest.main()
