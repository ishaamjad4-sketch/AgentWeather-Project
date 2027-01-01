import gzip
import unittest
from unittest.mock import Mock

import pandas as pd

from src.openaq_validation import api_hours, archive_day, observations, pm25_index, score


class OpenAQValidationTests(unittest.TestCase):
    def test_epa_breakpoints_and_invalid_values(self):
        for concentration, index in [(0, 0), (9, 50), (9.1, 51), (35.4, 100),
                                     (35.5, 101), (55.4, 150), (125.4, 200), (225.4, 300)]:
            self.assertEqual(pm25_index(concentration), index)
        self.assertTrue(pd.isna(pm25_index(-1)))

    def test_rolling_reference_requires_coverage_and_uses_prior_hours(self):
        times = pd.date_range("2026-01-01", periods=25, freq="h", tz="UTC")
        raw = pd.DataFrame({"timestamp": times, "pm25": [35.4] * 24 + [500]})
        result = observations(raw)
        self.assertEqual(result.iloc[-1]["timestamp"], times[-1])
        self.assertEqual(result.iloc[-1]["pm25_aqi"], 100)
        self.assertTrue(observations(raw.iloc[:17]).empty)

    def test_only_issued_forecasts_are_scored_and_duplicates_removed(self):
        stamp = pd.Timestamp("2026-01-02T00:00:00Z")
        row = {"issued_at": stamp - pd.Timedelta(hours=1), "valid_time": stamp,
               "run_id": "r", "metric": "aqi", "forecast": 120}
        ledger = pd.DataFrame([row, row, {**row, "issued_at": stamp + pd.Timedelta(hours=1)}])
        observed = pd.DataFrame({"timestamp": [stamp], "pm25_aqi": [100], "pm25_24h": [35.4]})
        result = score(ledger, observed)
        self.assertEqual(result["matched_pairs"], 1)
        self.assertEqual(result["scores"]["rmse"], 20)
        self.assertEqual(result["scores"]["fp"], 1)

    def test_archive_filters_to_selected_pm25_sensor(self):
        csv = ("location_id,sensors_id,datetime,parameter,value\n"
               "4855550,13426452,2026-01-01T01:00:00+05:00,pm25,20\n"
               "4855550,1,2026-01-01T01:00:00+05:00,pm25,99\n")
        session = Mock()
        session.get.return_value = Mock(status_code=200, content=gzip.compress(csv.encode()))
        frame = archive_day("2026-01-01", session)
        self.assertEqual(frame["pm25"].tolist(), [20])
        self.assertEqual(frame.iloc[0]["timestamp"], pd.Timestamp("2025-12-31T20:00:00Z"))

    def test_api_handles_missing_period_and_flags(self):
        session = Mock()
        session.get.return_value.json.return_value = {"results": [
            {"period": None, "value": 2},
            {"period": {"datetimeFrom": {"utc": "2026-01-01T00:00:00Z"}},
             "value": 3, "flagInfo": {"hasFlags": True}},
            {"period": {"datetimeFrom": {"utc": "2026-01-01T01:00:00Z"}}, "value": 4},
        ]}
        frame = api_hours(pd.Timestamp("2026-01-01", tz="UTC"),
                          pd.Timestamp("2026-01-02", tz="UTC"), "test", session)
        self.assertEqual(frame["pm25"].tolist(), [4])
