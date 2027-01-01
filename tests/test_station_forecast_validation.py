import unittest

import pandas as pd

from src.validate_station_forecasts import examples, prepare_history


class StationForecastTests(unittest.TestCase):
    def test_features_and_naive_baseline_are_causal(self):
        times = pd.date_range("2024-01-01", periods=100, freq="h")
        history = pd.DataFrame({"timestamp": times, "temperature_2m": range(100),
                                "relative_humidity_2m": 50, "wind_speed_10m": 2})
        values, features = prepare_history(history)
        rows = examples(values, features, [48])
        self.assertEqual(rows.iloc[0]["temperature_c"], 48)
        self.assertEqual(rows.iloc[0]["temperature_c_lag24"], 24)
        self.assertEqual(rows.iloc[0]["naive_temperature_c"], 25)
        self.assertEqual(rows.iloc[-1]["naive_temperature_c"], 48)
        self.assertEqual(rows.iloc[-1]["target_temperature_c"], 72)

    def test_imputed_observations_are_not_targets(self):
        history = pd.DataFrame({"timestamp": pd.date_range("2024-01-01", periods=3, freq="h"),
                                "temperature_2m": [10, 10, 12],
                                "temperature_2m_was_missing": [False, True, False],
                                "relative_humidity_2m": 50, "wind_speed_10m": 2})
        values, features = prepare_history(history)
        self.assertTrue(pd.isna(values.iloc[1]["temperature_c"]))
        self.assertEqual(features.iloc[1]["temperature_c"], 10)
