"""Append forecast records once per model, origin, valid hour and metric."""

from pathlib import Path

import pandas as pd

from src.monitoring import _utc_times

KEYS = ["issued_at", "run_id", "valid_time", "metric"]


def _keys(frame: pd.DataFrame) -> pd.MultiIndex:
    keys = frame[KEYS].copy()
    for column in ("issued_at", "valid_time"):
        # Each timestamp occurs once per metric, and often across many runs.
        values = keys[column]
        unique = pd.Series(values.dropna().unique())
        parsed = _utc_times(unique)
        keys[column] = values.map(dict(zip(unique, parsed)))
    return pd.MultiIndex.from_frame(keys)


def append_forecasts(path: Path, frame: pd.DataFrame) -> int:
    """Keep the first prediction for each key, including on repeated runs."""
    if frame.empty:
        return 0
    incoming = frame.copy()
    keys = _keys(incoming)
    if keys.to_frame(index=False).isna().any().any():
        raise ValueError("Forecast keys must contain valid timestamps and identifiers")
    valid = ~keys.duplicated()
    if path.exists() and path.stat().st_size:
        existing = pd.read_csv(path, usecols=KEYS)
        valid &= ~keys.isin(_keys(existing))
    incoming = incoming.loc[valid]
    if incoming.empty:
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists() and path.stat().st_size > 0
    if exists:
        # CSV append must follow the existing header order.
        columns = pd.read_csv(path, nrows=0).columns.tolist()
        if set(columns) != set(incoming.columns):
            raise ValueError("Forecast ledger columns do not match")
        incoming = incoming[columns]
    incoming.to_csv(path, mode="a", header=not exists, index=False)
    return len(incoming)
