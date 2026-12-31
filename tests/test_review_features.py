import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

import joblib
import numpy as np
import pandas as pd
import requests
from sklearn.linear_model import Ridge
from sklearn.ensemble import RandomForestRegressor

from agents.hazard_alerts import build_alerts
from src.historical_backfill import add_rate_features
from src.report_language import generate_text
from src.sarimax_candidate import SeasonalCandidate
from src.hourly_models import _pipeline, _add_lead_features


class ReviewFeatureTests(unittest.TestCase):
    def test_causal_rate_and_circular_direction(self):
        frame = pd.DataFrame({"wind_direction_10m": [359., 1., 4.],
                              "temperature_2m": [10., 12., 15.]})
        result = add_rate_features(frame)
        self.assertEqual(result.loc[1, "wind_direction_10m_change_per_hour_1h"], 2)
        self.assertEqual(result.loc[2, "temperature_2m_change_per_hour_1h"], 3)
        self.assertTrue(pd.isna(result.loc[0, "temperature_2m_change_per_hour_1h"]))

    def test_humidity_alert_without_heat(self):
        frame = pd.DataFrame([{"valid_time": "2026-01-01", "temperature_c": 18,
             "humidity_pct": 95, "aqi": 20, "uv_index": 0, "precipitation_mm": 0,
             "rain_probability": 0, "wind_speed_ms": 1, "wind_direction_deg": 0}])
        with patch.dict(os.environ, {"AGENTWEATHER_OPENAI_ENABLED": "0"}):
            alerts = build_alerts(frame)
        self.assertEqual([a["code"] for a in alerts], ["humidity"])

    @patch.dict(os.environ, {"AGENTWEATHER_OPENAI_ENABLED": "1", "OPENAI_API_KEY": "test"})
    @patch("src.report_language.append_log")
    @patch("src.report_language.requests.post")
    def test_language_success_and_failure_logged(self, post, log):
        post.return_value.json.return_value = {"choices": [{"message": {"content": "Forecast summary"}}]}
        self.assertEqual(generate_text("test", "forecast prompt"), "Forecast summary")
        self.assertEqual(log.call_args.args[1]["status"], "success")
        post.side_effect = requests.Timeout()
        self.assertIsNone(generate_text("test", "forecast prompt"))
        self.assertEqual(log.call_args.args[1]["status"], "failed")

    def test_seasonal_prediction(self):
        np.testing.assert_allclose(SeasonalCandidate(2, .5).predict([2, 4]), [3, 4])

    def test_shap_export_linear_and_tree(self):
        from src.explain_shap import export_shap
        frame = pd.DataFrame({"timestamp": pd.date_range("2026-01-01", periods=50, freq="h"),
                              "temperature_2m": np.arange(50, dtype=float)})
        columns = ["temperature_2m", "lead_hours", "valid_hour_sin", "valid_hour_cos",
                   "valid_day_of_week", "valid_month"]
        x = _add_lead_features(frame[["temperature_2m"]], frame["timestamp"], 1)[columns]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            manifest = {"metrics": {}}
            for metric, kind, estimator in [("temperature_c", "ridge", Ridge()),
                 ("humidity_pct", "random_forest", RandomForestRegressor(n_estimators=3, random_state=1))]:
                model = _pipeline(estimator, kind == "ridge").fit(x, np.arange(50))
                joblib.dump(model, path / f"{metric}.joblib")
                manifest["metrics"][metric] = {"model": kind, "features": columns}
            (path / "manifest.json").write_text(json.dumps(manifest))
            values = export_shap(path, frame)
            self.assertEqual(set(values["metric"]), {"temperature_c", "humidity_pct"})
            self.assertTrue(np.isfinite(values["shap_value"]).all())
            self.assertTrue((path / "shap_values.csv").exists())

    def test_alert_evaluation_matches_hourly_rules(self):
        from src.alert_evaluation import evaluate
        from src.hourly_models import METRICS
        valid = "2026-01-01T12:00:00"
        values = {"temperature_c": 20, "humidity_pct": 95, "precipitation_mm": 0,
                  "rain_probability": 0, "aqi": 50, "uv_index": 1,
                  "wind_speed_ms": 2, "wind_direction_deg": 0}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            pd.DataFrame([{"issued_at": "2026-01-01T11:00:00", "valid_time": valid,
                           "metric": k, "forecast": v} for k, v in values.items()]).to_csv(path / "ledger.csv", index=False)
            pd.DataFrame([{"timestamp": valid, **{source: values[metric] for metric, source in METRICS.items()}}]).to_csv(path / "observations.csv", index=False)
            rows = evaluate(path / "ledger.csv", path / "observations.csv")
            humidity = next(r for r in rows if r["code"] == "humidity")
            self.assertEqual(humidity["true_positive"], 1)
            self.assertEqual(humidity["f1"], 1)

    @patch("src.power_features.fetch")
    def test_power_features_are_lagged_and_reused(self, fetch):
        from src.power_features import augment, COLUMNS
        times = pd.date_range("2026-01-08", periods=3, freq="h")
        existing = pd.DataFrame({"timestamp": times[:2], **{c: [1., 2.] for c in COLUMNS}})
        fetch.return_value = pd.DataFrame({c: [3.] for c in COLUMNS}, index=times[2:])
        result = augment(pd.DataFrame({"timestamp": times}), existing)
        self.assertEqual(result[COLUMNS[0]].tolist(), [1., 2., 3.])
        self.assertEqual(fetch.call_count, 1)

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test", "KIMI_API_KEY": "test",
                             "OPENAI_API_KEY": "", "AGENTWEATHER_LLM_ENABLED": "1"})
    @patch("src.report_language.append_log")
    @patch("src.report_language._request")
    def test_provider_fallback(self, request, log):
        request.side_effect = [requests.Timeout(), "Weather summary"]
        self.assertEqual(generate_text("report", "forecast"), "Weather summary")
        self.assertEqual([call.args[0] for call in request.call_args_list], ["gemini", "kimi"])

    @patch.dict(os.environ, {"GEMINI_API_KEY": "", "KIMI_API_KEY": "", "OPENAI_API_KEY": "",
                             "AGENTWEATHER_LLM_ENABLED": "1", "LOCAL_LLM_PYTHON": "python",
                             "LOCAL_LLM_MODEL": "model.gguf"})
    @patch("src.report_language.append_log")
    @patch("src.report_language._local_request", return_value="Local model response")
    def test_local_model_fallback(self, request, log):
        self.assertEqual(generate_text("report", "forecast"), "Local model response")
        self.assertEqual(log.call_args.args[1]["provider"], "local_llama_cpp")

    def test_source_comparison_wraps_direction(self):
        from src.compare_data_sources import compare
        history = pd.DataFrame({"timestamp": ["2026-01-01"], "wind_direction_10m": [359.]})
        live = pd.DataFrame({"timestamp": ["2026-01-01"], "wind_direction_10m": [1.]})
        result = compare(history, live)[0]
        self.assertEqual(result["matched_hours"], 1)
        self.assertEqual(result["mean_absolute_difference"], 2)

    def test_selected_model_has_separate_test_scores(self):
        from src.hourly_models import train_hourly
        times = pd.date_range("2025-01-01", periods=650, freq="h")
        frame = pd.DataFrame({"timestamp": times, "temperature_2m": np.sin(np.arange(650) / 24) * 5 + 20})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frame.to_csv(root / "data.csv", index=False)
            with (patch("src.hourly_models.METRICS", {"temperature_c": "temperature_2m"}),
                  patch("src.hourly_models.RandomForestRegressor",
                        return_value=RandomForestRegressor(n_estimators=3, random_state=1)),
                  patch("src.sarimax_candidate.fit_seasonal", side_effect=ValueError),
                  patch("src.explain_models.explain"), patch("src.explain_shap.export_shap")):
                run = train_hourly(root / "data.csv", root / "registry")
            info = json.loads((run / "manifest.json").read_text())["metrics"]["temperature_c"]
            self.assertIn("test_scores", info)
            self.assertIn("test_baseline_scores", info)
            self.assertGreater(pd.Timestamp(info["test_start"]), times[400])

    def test_provider_benchmark_matches_issuance_and_run(self):
        from src.provider_benchmark import evaluate
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            row = {"issued_at": "2026-01-01T00:00:00", "valid_time": "2026-01-01T01:00:00",
                   "metric": "temperature_c", "run_id": "run", "forecast": 20.}
            pd.DataFrame([row, {**row, "valid_time": "2026-01-01T02:00:00"}]).to_csv(root / "project.csv", index=False)
            pd.DataFrame([{**row, "forecast": 22.},
                          {**row, "valid_time": "2026-01-01T02:00:00", "run_id": "other"}]).to_csv(root / "provider.csv", index=False)
            pd.DataFrame({"timestamp": ["2026-01-01T01:00:00"], "temperature_2m": [21.]}).to_csv(root / "actual.csv", index=False)
            result = evaluate(root / "project.csv", root / "provider.csv", root / "actual.csv")
            self.assertEqual(len(result), 2)
            self.assertEqual(result[0]["matched_pairs"], 1)
