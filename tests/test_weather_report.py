import unittest
from unittest.mock import patch

import pandas as pd

from agents.weather_report import write_report


class WeatherReportTests(unittest.TestCase):
    def setUp(self):
        self.forecast = pd.DataFrame([{
            "valid_time": "2026-12-31T12:00:00", "temperature_c": 15,
            "humidity_pct": 60, "precipitation_mm": 0, "rain_probability": 0,
            "aqi": 80, "uv_index": 2, "wind_speed_ms": 3,
        }])

    @patch("agents.weather_report.append_log")
    def test_local_report_and_log(self, log):
        self.forecast["wind_direction_deg"] = 359
        report = write_report(self.forecast, [])
        self.assertIn("weather outlook", report)
        self.assertIn("direction of N", report)
        self.assertIn("US AQI", report)
        self.assertEqual(log.call_args.args[1]["status"], "local")
        self.assertEqual(log.call_args.args[1]["response"], report)

    @patch("agents.weather_report.append_log")
    def test_alerts_included(self, log):
        report = write_report(self.forecast, [{"code": "heat", "message": "Heat alert."}])
        self.assertIn("Heat alert.", report)
