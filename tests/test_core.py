"""Offline checks for data preparation, scoring and agent outputs."""

import os
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from agents.hazard_alerts import build_alerts
from agents.weather_report import write_report
from src.historical_backfill import AIR_VARIABLES, WEATHER_VARIABLES, build_training_frame
from src.hourly_models import _scores
from src.monitoring import population_stability


class CoreTests(unittest.TestCase):
    def test_alignment_and_missing_labels(self):
        times = pd.date_range("2026-01-01", periods=72, freq="h")
        weather = pd.DataFrame({"timestamp": times, **{v: np.arange(72, dtype=float) for v in WEATHER_VARIABLES}})
        air = pd.DataFrame({"timestamp": times, **{v: np.ones(72) for v in AIR_VARIABLES}})
        weather.loc[25, "temperature_2m"] = np.nan
        frame = build_training_frame(weather, air)
        self.assertEqual(frame.loc[0, "target_temperature_2m_h24"], 24)
        self.assertTrue(pd.isna(frame.loc[1, "target_temperature_2m_h24"]))
        self.assertEqual(frame.loc[25, "temperature_2m"], 24)
        self.assertTrue(frame.loc[25, "temperature_2m_was_missing"])
        self.assertTrue(frame["target_temperature_2m_h24"].tail(24).isna().all())

    def test_wind_direction_wraps(self):
        scores = _scores("wind_direction_deg", np.array([359., 1.]), np.array([1., 359.]))
        self.assertAlmostEqual(scores["mae"], 2.0)

    def test_alerts_and_fallback_report(self):
        forecast = pd.DataFrame([{"valid_time": "2026-01-01 12:00", "temperature_c": 38.,
            "humidity_pct": 75., "precipitation_mm": 12., "rain_probability": 0.9,
            "aqi": 150., "uv_index": 7., "wind_speed_ms": 18., "wind_direction_deg": 359.}])
        alerts = build_alerts(forecast)
        self.assertEqual({a["code"] for a in alerts}, {"heat", "rain", "air_quality", "uv", "wind"})
        self.assertTrue(all(len(a["audiences"]) == 3 for a in alerts))
        with patch.dict(os.environ, {"GROQ_API_KEY": "", "GROQ_MODEL": ""}):
            self.assertIn("weather outlook", write_report(forecast, alerts))

    def test_drift_reference_and_insufficient_data(self):
        reference = pd.Series(np.tile(np.arange(10), 50), dtype=float)
        self.assertAlmostEqual(population_stability(reference, reference), 0.0)
        self.assertGreater(population_stability(reference, reference + 20), 0.25)
        self.assertIsNone(population_stability(reference, reference.head(10)))


if __name__ == "__main__":
    unittest.main()
