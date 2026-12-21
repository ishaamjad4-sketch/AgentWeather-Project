"""Train a 24-hour sequence model using PyTorch on CPU or CUDA."""

from __future__ import annotations

import argparse
import json
import math
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.preprocessing import StandardScaler
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from src.config import DATA_DIR
from src.hourly_models import _bound, _scores


WINDOW = 24
HORIZON = 24
SOURCES = ["temperature_2m", "relative_humidity_2m", "precipitation", "us_aqi", "uv_index",
           "wind_speed_10m", "wind_direction_10m", "rain_event"]
OUTPUTS = ["temperature_c", "humidity_pct", "precipitation_mm", "aqi", "uv_index", "wind_speed_ms",
           "wind_direction_deg", "rain_probability"]


class SequenceForecast(nn.Module):
    def __init__(self, input_size: int, hidden_size: int = 64):
        super().__init__()
        self.encoder = nn.LSTM(input_size, hidden_size, batch_first=True)
        self.head = nn.Linear(hidden_size, HORIZON * 9)

    def forward(self, inputs):
        encoded, _ = self.encoder(inputs)
        return self.head(encoded[:, -1]).reshape(-1, HORIZON, 9)


def _matrix(frame: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    values = frame[SOURCES].apply(pd.to_numeric, errors="coerce").copy()
    for source in SOURCES:
        flag = f"{source}_was_missing"
        if flag in frame:
            missing = frame[flag].astype(str).str.lower().isin(["true", "1", "1.0"])
            values[source] = values[source].mask(missing)
    direction = np.deg2rad(values.pop("wind_direction_10m").to_numpy())
    rain = values.pop("rain_event").to_numpy()
    continuous = np.column_stack([values.to_numpy(), np.sin(direction), np.cos(direction), rain])
    hour = pd.to_datetime(frame["timestamp"]).dt.hour.to_numpy() * (2 * math.pi / 24)
    month = (pd.to_datetime(frame["timestamp"]).dt.month.to_numpy() - 1) * (2 * math.pi / 12)
    inputs = np.column_stack([continuous, np.sin(hour), np.cos(hour), np.sin(month), np.cos(month)])
    return inputs.astype("float32"), continuous.astype("float32")


def _windows(inputs: np.ndarray, targets: np.ndarray, timestamps: pd.Series):
    x, y, baseline, origins = [], [], [], []
    for origin in range(WINDOW - 1, len(inputs) - HORIZON):
        past = inputs[origin - WINDOW + 1:origin + 1]
        future = targets[origin + 1:origin + HORIZON + 1]
        naive = targets[origin - WINDOW + 1:origin + 1]
        if np.isfinite(past).all() and np.isfinite(future).all() and np.isfinite(naive).all():
            x.append(past)
            y.append(future)
            baseline.append(naive)
            origins.append(timestamps.iloc[origin])
    if len(x) < 480:
        raise ValueError("At least 480 complete hourly windows are required for LSTM training.")
    return np.asarray(x), np.asarray(y), np.asarray(baseline), pd.to_datetime(origins)


def _decode(values: np.ndarray) -> dict[str, np.ndarray]:
    # Matrix order follows SOURCES with direction replaced by sine and cosine.
    return {
        "temperature_c": values[..., 0], "humidity_pct": values[..., 1],
        "precipitation_mm": values[..., 2], "aqi": values[..., 3], "uv_index": values[..., 4],
        "wind_speed_ms": values[..., 5],
        "wind_direction_deg": np.rad2deg(np.arctan2(values[..., 6], values[..., 7])) % 360,
        "rain_probability": values[..., 8],
    }


def train(data_path: Path, output: Path, epochs: int, device_name: str) -> Path:
    torch.manual_seed(42)
    frame = pd.read_csv(data_path, parse_dates=["timestamp"]).sort_values("timestamp").reset_index(drop=True)
    frame = frame.set_index("timestamp").resample("1h").asfreq().reset_index()
    inputs, targets = _matrix(frame)
    x, y, naive, origins = _windows(inputs, targets, frame["timestamp"])
    tune_start, test_start = origins[int(len(origins) * 0.70)], origins[int(len(origins) * 0.85)]
    train_mask = origins < tune_start - pd.Timedelta(hours=HORIZON)
    tune_mask = (origins >= tune_start) & (origins < test_start - pd.Timedelta(hours=HORIZON))
    test_mask = origins >= test_start
    if not all(mask.any() for mask in [train_mask, tune_mask, test_mask]):
        raise ValueError("Insufficient windows after the chronological split and purge.")

    x_scaler, y_scaler = StandardScaler(), StandardScaler()
    x_scaler.fit(x[train_mask].reshape(-1, x.shape[-1]))
    y_scaler.fit(y[train_mask, :, :8].reshape(-1, 8))
    scaled_x = x_scaler.transform(x.reshape(-1, x.shape[-1])).reshape(x.shape).astype("float32")
    scaled_y = y.copy()
    scaled_y[..., :8] = y_scaler.transform(y[..., :8].reshape(-1, 8)).reshape(y.shape[0], HORIZON, 8)
    device = torch.device("cuda" if device_name == "auto" and torch.cuda.is_available() else
                          "cpu" if device_name == "auto" else device_name)
    model = SequenceForecast(x.shape[-1]).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=0.001)
    binary_loss = nn.BCEWithLogitsLoss()

    def loader(mask, shuffle):
        return DataLoader(TensorDataset(torch.from_numpy(scaled_x[mask]), torch.from_numpy(scaled_y[mask])),
                          batch_size=64, shuffle=shuffle)

    def loss_for(prediction, target):
        return nn.functional.mse_loss(prediction[..., :8], target[..., :8]) + binary_loss(prediction[..., 8], target[..., 8])

    training, tuning = loader(train_mask, True), loader(tune_mask, False)
    best_loss, best_weights, stale = float("inf"), None, 0
    for epoch in range(epochs):
        model.train()
        for batch_x, batch_y in training:
            optimizer.zero_grad()
            loss = loss_for(model(batch_x.to(device)), batch_y.to(device))
            loss.backward()
            optimizer.step()
        model.eval()
        with torch.no_grad():
            losses = [float(loss_for(model(bx.to(device)), by.to(device)).cpu()) for bx, by in tuning]
        tune_loss = float(np.mean(losses))
        print(f"Epoch {epoch + 1}: validation loss {tune_loss:.4f}", flush=True)
        if tune_loss < best_loss:
            best_loss, best_weights, stale = tune_loss, deepcopy(model.state_dict()), 0
        else:
            stale += 1
            if stale >= 5:
                break
    model.load_state_dict(best_weights)
    model.eval()
    with torch.no_grad():
        prediction = model(torch.from_numpy(scaled_x[test_mask]).to(device)).cpu().numpy()
    prediction[..., :8] = y_scaler.inverse_transform(prediction[..., :8].reshape(-1, 8)).reshape(-1, HORIZON, 8)
    prediction[..., 8] = 1 / (1 + np.exp(-np.clip(prediction[..., 8], -30, 30)))
    actual_metrics, baseline_metrics, predicted_metrics = _decode(y[test_mask]), _decode(naive[test_mask]), _decode(prediction)
    rows = []
    for metric in OUTPUTS:
        for name, values in [("naive_24h", baseline_metrics[metric]), ("lstm", predicted_metrics[metric])]:
            values = _bound(metric, values)
            for lead in range(HORIZON):
                rows.append({"metric": metric, "model": name, "lead_hours": lead + 1,
                             **_scores(metric, actual_metrics[metric][:, lead], values[:, lead])})
            rows.append({"metric": metric, "model": name, "lead_hours": "all",
                         **_scores(metric, actual_metrics[metric].ravel(), values.ravel())})
    output.mkdir(parents=True, exist_ok=True)
    torch.save({"weights": {k: v.cpu() for k, v in model.state_dict().items()}, "input_size": x.shape[-1],
                "x_mean": x_scaler.mean_.tolist(), "x_scale": x_scaler.scale_.tolist(),
                "y_mean": y_scaler.mean_.tolist(), "y_scale": y_scaler.scale_.tolist()}, output / "model.pt")
    pd.DataFrame(rows).to_csv(output / "metrics.csv", index=False)
    (output / "metadata.json").write_text(json.dumps({"device": str(device), "test_start": str(test_start),
        "window_hours": WINDOW, "horizon_hours": HORIZON, "validation_loss": best_loss}, indent=2), encoding="utf-8")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA_DIR / "training_features.csv")
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    args = parser.parse_args()
    if args.epochs < 1:
        parser.error("--epochs must be positive")
    output = DATA_DIR / "lstm_runs" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    train(args.data, output, args.epochs, args.device)
    print(f"Saved LSTM candidate and held-out metrics to {output}.")


if __name__ == "__main__":
    main()
