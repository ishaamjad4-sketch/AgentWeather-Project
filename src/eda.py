"""Generate exploratory analysis tables and figures from the backfilled data."""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from src.config import DATA_DIR
from src.hourly_models import METRICS
from src.monitoring import _observed


def analyze(source: Path, output: Path) -> None:
    frame = pd.read_csv(source, parse_dates=["timestamp"]).sort_values("timestamp")
    output.mkdir(parents=True, exist_ok=True)
    summaries = []
    for metric, column in METRICS.items():
        values = _observed(frame, column)
        series = pd.Series(values.to_numpy(), index=frame["timestamp"], name=metric)
        available = series.dropna()
        summary = {"metric": metric, "rows": len(series), "observed": len(available),
                   "missing_pct": round(100 * series.isna().mean(), 2),
                   "first_observed": str(available.index.min()), "last_observed": str(available.index.max())}
        if not available.empty:
            summary.update(available.describe(percentiles=[0.05, 0.5, 0.95]).to_dict())
            series.groupby(series.index.hour).agg(["mean", "median", "count"]).to_csv(output / f"{metric}_hourly.csv")
            series.groupby(series.index.month).agg(["mean", "median", "count"]).to_csv(output / f"{metric}_monthly.csv")
            fig, axes = plt.subplots(1, 2, figsize=(10, 3.5))
            series.tail(24 * 14).plot(ax=axes[0], title="Last 14 days", linewidth=1)
            available.hist(ax=axes[1], bins=25)
            axes[1].set_title("Observed distribution")
            fig.suptitle(metric.replace("_", " "))
            fig.tight_layout()
            fig.savefig(output / f"{metric}.png", dpi=130)
            plt.close(fig)
        summaries.append(summary)
    pd.DataFrame(summaries).to_csv(output / "summary.csv", index=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA_DIR / "training_features.csv")
    parser.add_argument("--output", type=Path, default=DATA_DIR / "eda")
    args = parser.parse_args()
    analyze(args.data, args.output)
    print(f"EDA outputs saved to {args.output}")


if __name__ == "__main__":
    main()
