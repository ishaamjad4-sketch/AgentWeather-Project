import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import joblib
import numpy as np
import pandas as pd
from sklearn.dummy import DummyRegressor

from src.hourly_models import train_hourly


class RefitTests(unittest.TestCase):
    def test_selected_model_refits_after_legacy_reset(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            registry = root / "registry"
            old = registry / "runs" / "legacy"
            old.mkdir(parents=True)
            (old / "manifest.json").write_text(json.dumps({"metrics": {"temperature_c": {}}}))
            (registry / "current.json").write_text(json.dumps({"run_id": "legacy"}))
            frame = pd.DataFrame({"timestamp": pd.date_range("2025-01-01", periods=650, freq="h"),
                                  "temperature_2m": np.arange(650, dtype=float)})
            frame.to_csv(root / "data.csv", index=False)
            with (patch("src.hourly_models.METRICS", {"temperature_c": "temperature_2m"}),
                  patch("src.hourly_models.RandomForestRegressor", return_value=DummyRegressor()),
                  patch("src.sarimax_candidate.fit_seasonal", side_effect=ValueError),
                  patch("src.explain_models.explain"), patch("src.explain_shap.export_shap")):
                run = train_hourly(root / "data.csv", registry)
            manifest = json.loads((run / "manifest.json").read_text())
            self.assertEqual(manifest["protocol_version"], 2)
            self.assertEqual(manifest["metrics"]["temperature_c"]["model"], "ridge")
            self.assertEqual(json.loads((registry / "current.json").read_text())["run_id"], run.name)
            model = joblib.load(run / "temperature_c.joblib")
            self.assertGreater(model.named_steps["scaler"].n_samples_seen_, 600 * 24)
            self.assertEqual(len(manifest["metrics"]["temperature_c"]["test_scores_by_lead"]), 24)
