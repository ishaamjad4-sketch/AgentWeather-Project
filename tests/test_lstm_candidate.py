import importlib.util
import unittest

import numpy as np
import pandas as pd


@unittest.skipUnless(importlib.util.find_spec("torch"), "PyTorch not installed")
class LSTMCandidateTests(unittest.TestCase):
    def test_future_rows_do_not_change_forecast(self):
        from src.improve_aqi_lstm import SOURCES
        from src.lstm_candidate import LSTMCandidate, predict_rows

        n = 24 * 90
        wave = 50 + 20 * np.sin(np.arange(n) * 2 * np.pi / 24)
        frame = pd.DataFrame({"timestamp": pd.date_range("2026-01-01", periods=n, freq="h")})
        for name in [*SOURCES, "wind_direction_10m"]:
            frame[name] = wave
        model = LSTMCandidate(epochs=1).fit(frame)
        origin = n - 100
        full = model.predict_origins(frame, [origin])
        past = model.predict_origins(frame.iloc[:origin + 1], [origin])
        np.testing.assert_allclose(full, past, rtol=1e-5)
        self.assertEqual(full.shape, (1, 24))
        rows = predict_rows(model, frame, frame["us_aqi"], np.array([origin, origin + 1]))
        self.assertEqual(len(rows), 48)


if __name__ == "__main__":
    unittest.main()
