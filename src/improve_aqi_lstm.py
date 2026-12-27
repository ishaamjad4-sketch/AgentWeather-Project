"""Evaluate residual AQI LSTMs with causal weather inputs and early stopping."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.preprocessing import StandardScaler
from torch import nn

from src.config import DATA_DIR
from src.hourly_models import _scores
from src.monitoring import _observed

WINDOW, HORIZON = 72, 24
SOURCES = ['us_aqi', 'temperature_2m', 'relative_humidity_2m', 'wind_speed_10m',
           'precipitation', 'uv_index']


class ResidualLSTM(nn.Module):
    def __init__(self, channels):
        super().__init__()
        self.encoder = nn.LSTM(channels, 48, num_layers=2, dropout=0.15, batch_first=True)
        self.head = nn.Linear(48, HORIZON)

    def forward(self, inputs):
        encoded, _ = self.encoder(inputs)
        return self.head(encoded[:, -1])


def prepare(frame):
    times = pd.DatetimeIndex(frame['timestamp'])
    values = np.column_stack([_observed(frame, source).to_numpy(dtype=float) for source in SOURCES])
    # Short input gaps may be filled causally. Targets always retain original AQI.
    inputs = pd.DataFrame(values).ffill(limit=3).to_numpy()
    direction = np.deg2rad(_observed(frame, 'wind_direction_10m').to_numpy(dtype=float))
    direction = pd.Series(direction).ffill(limit=3).to_numpy()
    hour = times.hour.to_numpy() * (2 * np.pi / 24)
    year = times.day_of_year.to_numpy() * (2 * np.pi / 365.25)
    inputs = np.column_stack([inputs, np.sin(direction), np.cos(direction),
                              np.sin(hour), np.cos(hour), np.sin(year), np.cos(year)])
    return times, inputs, values[:, 0]


def valid_origins(inputs, target, low, high, stride):
    return np.array([i for i in range(max(WINDOW - 1, low), min(high - HORIZON, len(target) - HORIZON), stride)
                     if np.isfinite(inputs[i-WINDOW+1:i+1]).all()
                     and np.isfinite(target[i+1:i+HORIZON+1]).all()], dtype=int)


def make_windows(inputs, target, origins, baseline):
    x = np.stack([inputs[i-WINDOW+1:i+1] for i in origins])
    y = np.stack([target[i+1:i+HORIZON+1] for i in origins])
    if baseline == 'seasonal':
        base = np.stack([target[i-HORIZON+1:i+1] for i in origins])
    else:
        base = np.repeat(target[origins, None], HORIZON, axis=1)
    return x, y, base


def train_candidate(inputs, target, train, tune, test, baseline, epochs):
    torch.manual_seed(42)
    x, y, base = make_windows(inputs, target, train, baseline)
    vx, vy, vb = make_windows(inputs, target, tune, baseline)
    tx, _, tb = make_windows(inputs, target, test, baseline)
    scaler = StandardScaler().fit(x.reshape(-1, x.shape[-1]))
    scale = max(float(np.std(y - base)), 1e-6)
    def convert(a):
        return torch.from_numpy(scaler.transform(a.reshape(-1, a.shape[-1])).reshape(a.shape).astype('float32'))
    x, vx, tx = convert(x), convert(vx), convert(tx)
    y = torch.from_numpy(((y - base) / scale).astype('float32'))
    vy = torch.from_numpy(((vy - vb) / scale).astype('float32'))
    model = ResidualLSTM(x.shape[-1])
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.001, weight_decay=0.0001)
    generator = torch.Generator().manual_seed(42)
    best, state, best_epoch, stale = float('inf'), None, 0, 0
    for epoch in range(epochs):
        model.train()
        for indices in torch.randperm(len(x), generator=generator).split(128):
            optimizer.zero_grad()
            loss = nn.functional.mse_loss(model(x[indices]), y[indices])
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.)
            optimizer.step()
        model.eval()
        with torch.no_grad():
            score = float(nn.functional.mse_loss(model(vx), vy))
        if score < best:
            best, best_epoch, stale = score, epoch + 1, 0
            state = {k: v.detach().clone() for k, v in model.state_dict().items()}
        else:
            stale += 1
            if stale >= 6:
                break
    if state is None:
        raise ValueError('Non-finite validation loss')
    model.load_state_dict(state)
    model.eval()
    with torch.no_grad():
        prediction = np.maximum(0, model(tx).numpy() * scale + tb)
    artifact = {'weights': state, 'input_mean': scaler.mean_.tolist(), 'input_scale': scaler.scale_.tolist(),
                'residual_scale': scale, 'baseline': baseline, 'window': WINDOW, 'horizon': HORIZON}
    return prediction, {'baseline': baseline, 'best_epoch': best_epoch, 'inner_mse_scaled': best,
                        'inner_mse': best * scale ** 2}, artifact


def evaluate(data, output, epochs):
    torch.set_num_threads(1)
    frame = pd.read_csv(data, parse_dates=['timestamp']).sort_values('timestamp')
    frame = frame.set_index('timestamp').resample('1h').asfreq().reset_index()
    times, inputs, target = prepare(frame)
    stop = times[-1].floor('D') + pd.Timedelta(days=1) if times[-1].hour == 23 else times[-1].floor('D')
    final = stop - pd.Timedelta(days=14)
    starts = [final - pd.Timedelta(days=90*n) for n in (3, 2, 1, 0)]
    output.mkdir(parents=True, exist_ok=True)
    scores, diagnostics, forecasts = [], [], []
    for fold, start in enumerate(starts):
        label = 'final_holdout' if fold == 3 else f'validation_{fold+1}'
        cut = int(times.searchsorted(start))
        end = int(times.searchsorted(start + pd.Timedelta(days=14)))
        inner = int(times.searchsorted(start - pd.Timedelta(days=28)))
        # Training labels end before the inner validation period. Validation
        # labels end before the outer fold begins.
        train = valid_origins(inputs, target, WINDOW-1, inner, 6)
        tune = valid_origins(inputs, target, inner, cut, 24)
        test = valid_origins(inputs, target, cut-1, end, 24)
        if len(train) < 100 or len(tune) < 5 or not len(test):
            raise ValueError(f'Insufficient complete windows for {label}')
        candidates = []
        for baseline in ['seasonal', 'persistence']:
            pred, info, artifact = train_candidate(inputs, target, train, tune, test, baseline, epochs)
            candidates.append((info['inner_mse'], pred, info, artifact))
            diagnostics.append({'fold': label, **info, 'train_windows': len(train), 'tune_windows': len(tune)})
        _, prediction, info, artifact = min(candidates, key=lambda item: item[0])
        _, actual, naive = make_windows(inputs, target, test, 'seasonal')
        scores.append({'fold': label, 'model': 'residual_lstm', 'origins': len(test),
                       'selected_baseline': info['baseline'], **_scores('aqi', actual.ravel(), prediction.ravel())})
        scores.append({'fold': label, 'model': 'naive_24h', 'origins': len(test),
                       **_scores('aqi', actual.ravel(), naive.ravel())})
        for j, origin in enumerate(test):
            for h in range(HORIZON):
                forecasts.append({'fold': label, 'origin': times[origin], 'lead': h+1,
                    'actual': actual[j, h], 'forecast': prediction[j, h]})
        if label == 'final_holdout':
            torch.save(artifact, output / 'candidate.pt')
        print(f"{label}: selected {info['baseline']}, {len(test)} test origins", flush=True)
    pd.DataFrame(scores).to_csv(output / 'scores.csv', index=False)
    pd.DataFrame(diagnostics).to_csv(output / 'training_diagnostics.csv', index=False)
    pd.DataFrame(forecasts).to_csv(output / 'predictions.csv', index=False)
    (output / 'settings.json').write_text(json.dumps({'window_hours': WINDOW, 'horizon_hours': HORIZON,
        'max_epochs': epochs, 'selection': 'inner chronological validation MSE', 'sources': SOURCES,
        'note': 'Final holdout was examined in earlier experiments. Candidate is not deployed.'}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=DATA_DIR / 'air_backfill' / 'training_features_air_backfill.csv')
    parser.add_argument('--output', type=Path, default=DATA_DIR / 'aqi_lstm_improved')
    parser.add_argument('--epochs', type=int, default=40)
    args = parser.parse_args()
    if args.epochs < 1:
        parser.error('--epochs must be positive')
    evaluate(args.data, args.output, args.epochs)

if __name__ == '__main__':
    main()
