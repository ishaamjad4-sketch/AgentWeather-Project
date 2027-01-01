"""Export SHAP explanations for a saved hourly registry run.

Explanations use a small historical background and first-hour inputs. For
multi-output wind direction models the sine component is explained.
"""
import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd


def export_shap(run_dir: Path, frame: pd.DataFrame) -> pd.DataFrame:
    import shap
    from src.hourly_models import _add_lead_features
    from src.historical_backfill import add_rate_features

    frame = add_rate_features(frame).sort_values("timestamp")
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    rows = []
    for metric, info in manifest["metrics"].items():
        kind = info["model"]
        if kind in {"naive_24h", "sarimax", "lstm"}:
            continue
        pipeline = joblib.load(run_dir / f"{metric}.joblib")
        columns = info["features"]
        base = [c for c in columns if c in frame]
        sample = frame.tail(40)
        inputs = _add_lead_features(sample[base], sample["timestamp"], 1)[columns]
        transformed = inputs
        for _, step in pipeline.steps[:-1]:
            transformed = step.transform(transformed)
        names = pipeline.named_steps["imputer"].get_feature_names_out(base if len(base) == len(columns) else columns)
        estimator = pipeline.named_steps["model"]
        background, cases = np.asarray(transformed[:32]), np.asarray(transformed[32:])
        if not len(cases):
            continue
        if kind == "random_forest":
            explainer = shap.TreeExplainer(estimator, data=background, feature_perturbation="interventional")
            values = np.asarray(explainer.shap_values(cases))
            scale = "prediction"
            if values.ndim == 3:
                values = values[:, :, 1 if metric == "rain_probability" else 0]
                scale = "positive-class probability" if metric == "rain_probability" else "wind sine component"
        else:
            explainer = shap.LinearExplainer(estimator, background)
            values = np.asarray(explainer.shap_values(cases))
            scale = "log odds" if kind == "logistic" else "prediction"
            if values.ndim == 3:
                values = values[:, :, 0]
                scale = "wind sine component"
        for i, contributions in enumerate(values):
            for j, value in enumerate(contributions):
                rows.append({"metric": metric, "model": kind, "sample": str(sample.iloc[32 + i]["timestamp"]),
                             "feature": names[j], "shap_value": float(value), "scale": scale})
    result = pd.DataFrame(rows, columns=["metric", "model", "sample", "feature", "shap_value", "scale"])
    result.to_csv(run_dir / "shap_values.csv", index=False)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--data", required=True, type=Path)
    args = parser.parse_args()
    values = export_shap(args.run_dir, pd.read_csv(args.data, parse_dates=["timestamp"]))
    print(f"Exported {len(values)} SHAP contributions.")


if __name__ == "__main__":
    main()
