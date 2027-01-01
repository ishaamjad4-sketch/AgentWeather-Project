"""Residual LSTM as an optional AQI candidate for the hourly trainer.

Enable with AGENTWEATHER_LSTM_ENABLED=1. PyTorch is needed to train and, if the
LSTM is selected, wherever forecasts are generated.
"""
import os

import numpy as np
import pandas as pd


def enabled():
    return os.getenv("AGENTWEATHER_LSTM_ENABLED", "0") == "1"


class LSTMCandidate:
    def __init__(self, epochs=40):
        self.epochs = epochs

    def fit(self, frame):
        """Fit on the given rows only. The last 28 days drive early stopping."""
        from src.improve_aqi_lstm import prepare, train_candidate, valid_origins, WINDOW

        times, inputs, target = prepare(frame)
        if not (times.to_series().diff().dropna() == pd.Timedelta(hours=1)).all():
            raise ValueError("LSTM needs contiguous hourly history")
        inner = len(frame) - 28 * 24
        train = valid_origins(inputs, target, WINDOW - 1, inner, 6)
        tune = valid_origins(inputs, target, inner, len(frame), 24)
        if len(train) < 100 or len(tune) < 5:
            raise ValueError("Insufficient complete windows for the LSTM")
        fits = [train_candidate(inputs, target, train, tune, tune, base, self.epochs)
                for base in ("seasonal", "persistence")]
        self.artifact = min(fits, key=lambda item: item[1]["inner_mse"])[2]
        return self

    def predict_origins(self, frame, origins):
        """Return [origins, 24] forecasts using only rows up to each origin."""
        import torch
        from src.improve_aqi_lstm import prepare, ResidualLSTM, HORIZON, WINDOW

        _, inputs, target = prepare(frame)
        a = self.artifact
        mean, scale = np.asarray(a["input_mean"]), np.asarray(a["input_scale"])
        filled = pd.Series(target).ffill().to_numpy()
        windows, bases = [], []
        for i in origins:
            window = inputs[max(0, i - WINDOW + 1):i + 1]
            window = np.pad(window, ((WINDOW - len(window), 0), (0, 0)), constant_values=np.nan)
            # Missing inputs take the training mean.
            windows.append(np.nan_to_num((window - mean) / scale))
            if a["baseline"] == "seasonal":
                bases.append(filled[np.maximum(np.arange(i - HORIZON + 1, i + 1), 0)])
            else:
                bases.append(np.repeat(filled[i], HORIZON))
        model = ResidualLSTM(inputs.shape[1])
        model.load_state_dict(a["weights"])
        model.eval()
        with torch.no_grad():
            residual = model(torch.from_numpy(np.stack(windows).astype("float32"))).numpy()
        return np.maximum(0, residual * a["residual_scale"] + np.stack(bases))


def predict_rows(model, frame, observed, origins):
    """Predictions in the same row order as hourly_models._examples."""
    matrix = model.predict_origins(frame, origins)
    rows = []
    for lead in range(1, 25):
        valid = (observed.shift(-lead).iloc[origins].notna().to_numpy()
                 & observed.shift(24 - lead).iloc[origins].notna().to_numpy())
        rows.append(matrix[valid, lead - 1])
    return np.concatenate(rows)
