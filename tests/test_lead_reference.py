import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from src import monitoring


class LeadReferenceTests(unittest.TestCase):
    def test_mixed_leads_use_matching_reference(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            run = root / "registry" / "runs" / "run"
            run.mkdir(parents=True)
            (run / "manifest.json").write_text(json.dumps({"metrics": {
                "temperature_c": {"test_scores_by_lead": {"1": {"rmse": 1.0}, "24": {"rmse": 4.0}}}
            }}), encoding="utf-8")
            times = pd.date_range("2026-01-01", periods=168, freq="h")
            pd.DataFrame({"timestamp": times, "temperature_2m": 0.0}).to_csv(root / "observations.csv", index=False)
            rows = [{"issued_at": t - pd.Timedelta(hours=h), "valid_time": t,
                     "metric": "temperature_c", "run_id": "run", "forecast": error}
                    for t in times for h, error in [(1, 1.0), (24, 4.0)]]
            ledger = root / "forecast_ledger.csv"
            pd.DataFrame(rows).to_csv(ledger, index=False)
            with patch.object(monitoring, "DATA_DIR", root), patch("src.hourly_models.REGISTRY", root / "registry"):
                result = monitoring.check_drift("run")
                event = next(e for e in result["events"] if e["metric"] == "temperature_c" and e["type"] == "model")
                self.assertEqual(event["sample_count"], 168)
                self.assertAlmostEqual(event["score"], 1.0)
                for row in rows:
                    if row["forecast"] == 4.0:
                        row["forecast"] = 12.0
                pd.DataFrame(rows).to_csv(ledger, index=False)
                self.assertTrue(monitoring.check_drift("run")["retrain_requested"])
