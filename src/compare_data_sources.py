"""Measure overlapping archived and live input differences."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import DATA_DIR
from src.hourly_models import METRICS
from src.monitoring import _observed, _utc_times


def compare(history, live):
    history, live = history.copy(), live.copy()
    for frame in (history, live):
        frame["timestamp"] = _utc_times(frame["timestamp"])
    rows = []
    for metric, source in METRICS.items():
        if source not in history or source not in live:
            continue
        a = pd.DataFrame({"timestamp": history["timestamp"], "archive": _observed(history, source)})
        b = pd.DataFrame({"timestamp": live["timestamp"], "live": _observed(live, source)})
        pairs = a.drop_duplicates("timestamp").merge(b.drop_duplicates("timestamp"), on="timestamp").dropna()
        error = pairs["live"] - pairs["archive"]
        if metric == "wind_direction_deg":
            error = (error + 180) % 360 - 180
        rows.append({"metric": metric, "matched_hours": len(error),
                     "mean_absolute_difference": float(error.abs().mean()) if len(error) else None,
                     "mean_difference": float(error.mean()) if len(error) else None})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path, default=DATA_DIR / "training_features.csv")
    parser.add_argument("--live", type=Path, default=DATA_DIR / "live_features.csv")
    args = parser.parse_args()
    print(json.dumps(compare(pd.read_csv(args.history), pd.read_csv(args.live)), indent=2))


if __name__ == "__main__":
    main()
