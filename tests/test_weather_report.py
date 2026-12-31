import os
import unittest
from unittest.mock import Mock, patch

import pandas as pd
import requests

from agents.weather_report import write_report


class WeatherReportTests(unittest.TestCase):
    def setUp(self):
        self.forecast = pd.DataFrame([{
            "valid_time": "2026-12-31T12:00:00", "temperature_c": 15,
            "humidity_pct": 60, "precipitation_mm": 0, "rain_probability": 0,
            "aqi": 80, "uv_index": 2, "wind_speed_ms": 3,
        }])

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test-key", "OPENAI_MODEL": "test-model"})
    @patch("agents.weather_report.append_log")
    @patch("agents.weather_report.requests.post")
    def test_openai_response(self, post, log):
        post.return_value.json.return_value = {"output": [
            {"type": "reasoning"}, {"type": "message", "content": [
                {"type": "output_text", "text": "A mild outlook."}
            ]}
        ]}
        self.assertEqual(write_report(self.forecast, []), "A mild outlook.")
        self.assertEqual(post.call_args.args[0], "https://api.openai.com/v1/responses")
        self.assertEqual(post.call_args.kwargs["json"]["model"], "test-model")
        self.assertEqual(log.call_args.args[1]["status"], "success")

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"})
    @patch("agents.weather_report.append_log")
    @patch("agents.weather_report.requests.post", side_effect=requests.Timeout)
    def test_timeout_uses_fallback(self, post, log):
        self.assertIn("weather outlook", write_report(self.forecast, []))
        self.assertEqual(log.call_count, 2)

    @patch.dict(os.environ, {"OPENAI_API_KEY": ""})
    @patch("agents.weather_report.requests.post")
    def test_missing_key_uses_fallback(self, post):
        self.assertIn("weather outlook", write_report(self.forecast, []))
        post.assert_not_called()
        with self.assertRaisesRegex(RuntimeError, "unavailable"):
            write_report(self.forecast, [], require_llm=True)

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"})
    @patch("agents.weather_report.append_log")
    @patch("agents.weather_report.requests.post", side_effect=requests.Timeout)
    def test_verification_fails_on_api_error(self, post, log):
        with self.assertRaisesRegex(RuntimeError, "Timeout"):
            write_report(self.forecast, [], require_llm=True)
