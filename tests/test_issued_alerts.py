import unittest

import pandas as pd

from src.validate_issued_alerts import evaluate


class IssuedAlertTests(unittest.TestCase):
    def test_ignores_late_forecasts_and_counts_hits(self):
        ledger = pd.DataFrame([
            {"issued_at": "2026-06-01T00:00:00Z", "valid_time": "2026-06-01T03:00:00Z",
             "metric": "temperature_c", "forecast": 40},
            {"issued_at": "2026-06-01T04:00:00Z", "valid_time": "2026-06-01T03:00:00Z",
             "metric": "temperature_c", "forecast": 10},
            {"issued_at": "2026-06-01T00:00:00Z", "valid_time": "2026-06-01T03:00:00Z",
             "metric": "humidity_pct", "forecast": 40},
        ])
        observed = pd.DataFrame([{"timestamp": "2026-06-01T03:00:00Z", "temperature_c": 38,
                                  "humidity_pct": 40, "wind_speed_ms": 2}])
        heat = [r for r in evaluate(ledger, observed) if r["rule"] == "heat" and r["leads"] == "1-6"][0]
        self.assertEqual((heat["tp"], heat["fp"], heat["events"]), (1, 0, 1))


if __name__ == "__main__":
    unittest.main()
