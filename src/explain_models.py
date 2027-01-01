"""Export feature importance for the selected hourly models."""

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src.config import DATA_DIR


def explain(run_dir: Path) -> pd.DataFrame:
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    rows = []
    for metric, info in manifest["metrics"].items():
        if info["model"] in {"naive_24h", "sarimax", "lstm"}:
            continue
        pipeline = joblib.load(run_dir / f"{metric}.joblib")
        estimator = pipeline.named_steps["model"]
        names = pipeline.named_steps["imputer"].get_feature_names_out(info["features"])
        if hasattr(estimator, "feature_importances_"):
            importance = estimator.feature_importances_
            method = "forest impurity importance"
        elif hasattr(estimator, "coef_"):
            coefficients = np.asarray(estimator.coef_)
            importance = np.abs(coefficients) if coefficients.ndim == 1 else np.abs(coefficients).mean(axis=0)
            method = "absolute standardized coefficient"
        else:
            continue
        for name, value in zip(names, importance):
            rows.append({"metric": metric, "model": info["model"], "feature": name,
                         "importance": float(value), "method": method})
    result = pd.DataFrame(rows, columns=["metric", "model", "feature", "importance", "method"])
    result.to_csv(run_dir / "feature_importance.csv", index=False)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path)
    args = parser.parse_args()
    registry = DATA_DIR / "hourly_models"
    run_dir = args.run_dir
    if run_dir is None:
        run_id = json.loads((registry / "current.json").read_text(encoding="utf-8"))["run_id"]
        run_dir = registry / "runs" / run_id
    result = explain(run_dir)
    print(f"Saved {len(result)} feature importance rows to {run_dir}.")


if __name__ == "__main__":
    main()
