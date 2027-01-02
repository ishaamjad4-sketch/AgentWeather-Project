import json
import os
import unittest
from unittest.mock import patch

import pandas as pd

from agents.grounding import AUDIENCES, check_report, parse_advice
from agents.hazard_alerts import build_alerts

SUMMARY = {"temperature_c": {"min": 8.0, "max": 16.1}, "rain_probability": {"min": 0.0, "max": 0.2},
           "alerts": [{"code": "air_quality", "message": "US AQI may reach 194."}]}


class GroundingTests(unittest.TestCase):
    def test_accepts_supported_report(self):
        self.assertIsNone(check_report("Highs of 16.1°C. Air quality: AQI near 194. Rain chance 20%.", SUMMARY))

    def test_rejects_invented_number(self):
        self.assertIn("unsupported", check_report("Highs of 31°C with poor air quality.", SUMMARY))

    def test_rejects_denied_or_missing_alert(self):
        self.assertIn("denies", check_report("Poor air quality. There are no official warnings.", SUMMARY))
        self.assertIn("omits", check_report("A mild day with highs of 16.1°C.", SUMMARY))

    def test_advice_needs_every_audience(self):
        with self.assertRaises(ValueError):
            parse_advice('{"uv": {"general public": "Use shade outdoors today."}}', ["uv"])

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test", "KIMI_API_KEY": "", "OPENAI_API_KEY": "",
                             "LOCAL_LLM_PYTHON": "", "AGENTWEATHER_LLM_ENABLED": "1"})
    @patch("src.report_language.append_log")
    @patch("src.report_language._request")
    def test_alert_advice_and_fallback(self, request, log):
        frame = pd.DataFrame([{"valid_time": "2027-01-01T12:00", "temperature_c": 18, "humidity_pct": 95,
                               "aqi": 20, "uv_index": 0, "precipitation_mm": 0, "rain_probability": 0,
                               "wind_speed_ms": 1, "wind_direction_deg": 0}])
        line = "Expect damp, humid conditions today."
        request.return_value = json.dumps({"humidity": {a: line for a in AUDIENCES}})
        self.assertEqual(build_alerts(frame)[0]["audiences"]["outdoor workers"], line)
        request.return_value = "not json"
        self.assertNotIn("written_by", build_alerts(frame)[0])
        self.assertEqual(log.call_args.args[1]["status"], "rejected")
