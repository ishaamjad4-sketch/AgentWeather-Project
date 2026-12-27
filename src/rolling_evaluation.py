"""Evaluate separate metric models with expanding chronological splits.

The last block is a final holdout. Each earlier block is a validation fold.
Requires requirements.txt and requirements-deep.txt.
"""

import argparse
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from statsmodels.tsa.statespace.sarimax import SARIMAX
from torch import nn

from src.config import DATA_DIR
from src.hourly_models import METRICS, _bound, _scores
from src.monitoring import _observed

WINDOW = HORIZON = 24


class MetricLSTM(nn.Module):
    def __init__(self, channels: int, output_channels: int):
        super().__init__()
        self.encoder = nn.LSTM(channels, 32, batch_first=True)
        self.head = nn.Linear(32, HORIZON * output_channels)
        self.channels = output_channels

    def forward(self, x):
        encoded, _ = self.encoder(x)
        return self.head(encoded[:, -1]).reshape(-1, HORIZON, self.channels)


def encode(values: np.ndarray, metric: str) -> np.ndarray:
    if metric == 'wind_direction_deg':
        radians = np.deg2rad(values)
        return np.column_stack([np.sin(radians), np.cos(radians)])
    return values[:, None]


def decode(values: np.ndarray, metric: str) -> np.ndarray:
    if metric == 'wind_direction_deg':
        return np.rad2deg(np.arctan2(values[..., 0], values[..., 1])) % 360
    return values[..., 0]


def windows(values: np.ndarray, end: int, limit: int):
    origins = [i for i in range(WINDOW - 1, end - HORIZON)
               if np.isfinite(values[i-WINDOW+1:i+HORIZON+1]).all()]
    if len(origins) > limit:
        recent = [i for i in origins if i >= end - HORIZON - 24 * 7]
        recent = recent[-min(len(recent), max(1, limit // 4)):]
        older = [i for i in origins if i < end - HORIZON - 24 * 7]
        take = min(len(older), limit - len(recent))
        origins = sorted([*np.random.default_rng(42).choice(older, take, replace=False), *recent])
    if len(origins) < 50:
        raise ValueError('Fewer than 50 complete training windows')
    return (np.stack([values[i-WINDOW+1:i+1] for i in origins]),
            np.stack([values[i+1:i+HORIZON+1] for i in origins]), np.asarray(origins))


def calendar_features(times, origins):
    positions = origins[:, None] + np.arange(-WINDOW + 1, 1)[None, :]
    dates = times.take(positions.ravel())
    hour = dates.hour.to_numpy() * (2 * np.pi / 24)
    year = dates.day_of_year.to_numpy() * (2 * np.pi / 365.25)
    return np.column_stack([np.sin(hour), np.cos(hour), np.sin(year), np.cos(year)]).reshape(len(origins), WINDOW, 4)


def fit_neural(x, y, test_x, origins, test_origins, times, epochs):
    torch.manual_seed(42)
    channels = x.shape[-1]
    split = origins[-1] - 24 * 7
    training = origins + HORIZON < split
    validation = origins >= split
    if training.sum() < 30 or validation.sum() < 5:
        raise ValueError('Insufficient chronological windows for LSTM early stopping')
    mean, scale = x[training].reshape(-1, channels).mean(axis=0), x[training].reshape(-1, channels).std(axis=0)
    scale = np.where(scale < 1e-6, 1., scale)
    def tensor(a):
        return torch.from_numpy(((a - mean) / scale).astype('float32'))
    def inputs(a, positions):
        return torch.from_numpy(np.concatenate([(a - mean) / scale, calendar_features(times, positions)], axis=-1).astype('float32'))
    tx, ty = inputs(x[training], origins[training]), tensor(y[training])
    vx, vy = inputs(x[validation], origins[validation]), tensor(y[validation])
    test = inputs(test_x, test_origins)
    model = MetricLSTM(channels + 4, channels)
    optimizer = torch.optim.Adam(model.parameters(), lr=0.001)
    generator = torch.Generator().manual_seed(42)
    best, best_state, best_epoch, stale = float('inf'), None, 0, 0
    for epoch in range(epochs):
        model.train()
        for indices in torch.randperm(len(tx), generator=generator).split(128):
            optimizer.zero_grad()
            loss = nn.functional.mse_loss(model(tx[indices]), ty[indices])
            loss.backward()
            optimizer.step()
        model.eval()
        with torch.no_grad():
            loss = float(nn.functional.mse_loss(model(vx), vy))
        if loss < best:
            best, best_epoch, stale = loss, epoch + 1, 0
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
        else:
            stale += 1
            if stale >= 4:
                break
    if best_state is None:
        raise ValueError('LSTM validation loss was non-finite')
    model.load_state_dict(best_state)
    model.eval()
    with torch.no_grad():
        return model(test).numpy() * scale + mean, {'best_epoch': best_epoch, 'validation_loss': best}


def fit_statistical(series):
    """Choose a converged fit using training data only, with a simpler fallback."""
    finite = series[np.isfinite(series)]
    if len(finite) < 48:
        raise ValueError('Insufficient SARIMAX training observations')
    mean, scale = float(finite.mean()), float(finite.std())
    if scale < 1e-8:
        scale = 1.
    normalized = (series - mean) / scale
    attempts = []
    best = None
    for seasonal in [(1, 0, 0, 24), (0, 0, 0, 0)]:
        specification = SARIMAX(normalized, order=(1, 0, 0), seasonal_order=seasonal, trend='c',
                                enforce_stationarity=True, enforce_invertibility=True)
        for method in ['lbfgs', 'powell']:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                try:
                    fitted = specification.fit(disp=False, method=method, maxiter=150)
                except (ValueError, np.linalg.LinAlgError) as error:
                    attempts.append(f'{seasonal}/{method}: {error}')
                    continue
            converged = bool(fitted.mle_retvals.get('converged', False)) and np.isfinite(fitted.params).all()
            attempts.append(f'{seasonal}/{method}: converged={converged}')
            if converged:
                return fitted, mean, scale, {'converged': True, 'seasonal_order': str(seasonal),
                    'optimizer': method, 'attempts': ' | '.join(attempts)}
            if np.isfinite(fitted.params).all() and np.isfinite(fitted.llf):
                if best is None or fitted.llf > best.llf:
                    best = fitted
    if best is None:
        raise ValueError('All SARIMAX fits failed')
    return best, mean, scale, {'converged': False, 'seasonal_order': 'unresolved',
        'optimizer': 'unresolved', 'attempts': ' | '.join(attempts)}


def evaluate(data: Path, output: Path, folds: int, days: int, epochs: int, limit: int):
    if min(folds, days, epochs, limit) < 1:
        raise ValueError('All evaluation parameters must be positive')
    torch.set_num_threads(1)
    frame = pd.read_csv(data, parse_dates=['timestamp']).sort_values('timestamp')
    frame = frame.set_index('timestamp').resample('1h').asfreq().reset_index()
    times = pd.DatetimeIndex(frame['timestamp'])
    # Use whole days for comparable forecast origins. Exclude an incomplete last day.
    stop = times[-1].floor('D') + pd.Timedelta(days=1) if times[-1].hour == 23 else times[-1].floor('D')
    scores, predictions, coverage, diagnostics = [], [], [], []
    for metric, source in METRICS.items():
        raw = _observed(frame, source).to_numpy(dtype=float)
        # Space folds across seasons when the metric has enough history.
        final_start = stop - pd.Timedelta(days=days)
        observed_times = times[np.isfinite(raw)]
        seasonal_start = final_start - pd.Timedelta(days=max(days, 90) * folds + 30)
        enough_history = len(observed_times) and observed_times.min() <= seasonal_start
        spacing = max(days, 90) if enough_history else days
        starts = [final_start - pd.Timedelta(days=spacing * n) for n in range(folds, -1, -1)]
        values = encode(raw, metric)
        for fold, start in enumerate(starts):
            end = start + pd.Timedelta(days=days)
            cut = int(times.searchsorted(start))
            last = int(times.searchsorted(end))
            # Forecast once per day. The input and all 24 labels must be observed.
            origins = [i for i in range(max(WINDOW-1, cut-1), min(last-HORIZON, len(values)-HORIZON))
                       if times[i].hour == 23 and np.isfinite(values[i-WINDOW+1:i+HORIZON+1]).all()]
            label = 'final_holdout' if fold == folds else f'validation_{fold+1}'
            if not origins:
                coverage.append({'metric': metric, 'fold': label, 'status': 'no complete test windows'})
                continue
            try:
                x, y, train_origins = windows(values, cut, limit)
            except ValueError as error:
                coverage.append({'metric': metric, 'fold': label, 'status': str(error)})
                continue
            print(f'{metric} {label}: {len(origins)} origins', flush=True)
            test_x = np.stack([values[i-WINDOW+1:i+1] for i in origins])
            actual = np.stack([values[i+1:i+HORIZON+1] for i in origins])
            scaler = StandardScaler()
            train_flat = scaler.fit_transform(x.reshape(len(x), -1))
            ridge = Ridge(alpha=10).fit(train_flat, y.reshape(len(y), -1))
            ridge_pred = ridge.predict(scaler.transform(test_x.reshape(len(test_x), -1))).reshape(actual.shape)
            neural, neural_info = fit_neural(x, y, test_x, train_origins, np.asarray(origins), times, epochs)
            diagnostics.append({'metric': metric, 'fold': label, 'component': 'lstm', **neural_info})
            # Fit SARIMAX on at most 30 days before the fold. State updates use
            # only observations available at each origin.
            sar = np.empty_like(actual)
            for channel in range(values.shape[1]):
                series = values[:, channel]
                fitted, mean, scale, fit_info = fit_statistical(series[max(0, cut-24*30):cut])
                diagnostics.append({'metric': metric, 'fold': label, 'component': f'sarimax_{channel}', **fit_info})
                normalized = (series - mean) / scale
                cursor = cut
                for j, origin in enumerate(origins):
                    if origin >= cursor:
                        fitted = fitted.extend(normalized[cursor:origin+1])
                        cursor = origin + 1
                    sar[j, :, channel] = np.asarray(fitted.forecast(HORIZON)) * scale + mean
            truth = decode(actual, metric)
            for model, forecast in [('naive_24h', test_x), ('ridge', ridge_pred), ('sarimax', sar), ('lstm', neural)]:
                forecast = _bound(metric, decode(forecast, metric))
                result = _scores(metric, truth.ravel(), forecast.ravel())
                scores.append({'metric': metric, 'fold': label, 'model': model, 'origins': len(origins), **result})
                for j, origin in enumerate(origins):
                    for h in range(HORIZON):
                        predictions.append({'metric': metric, 'fold': label, 'model': model,
                            'origin': times[origin], 'valid_time': times[origin+h+1], 'lead': h+1,
                            'actual': truth[j, h], 'forecast': forecast[j, h]})
            coverage.append({'metric': metric, 'fold': label, 'status': 'scored',
                             'start': str(start), 'end_exclusive': str(end), 'origins': len(origins)})
    output.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(scores).to_csv(output / 'scores.csv', index=False)
    pd.DataFrame(predictions).to_csv(output / 'predictions.csv', index=False)
    pd.DataFrame(coverage).to_csv(output / 'coverage.csv', index=False)
    pd.DataFrame(diagnostics).to_csv(output / 'model_diagnostics.csv', index=False)
    (output / 'settings.json').write_text(json.dumps({'folds': folds, 'days': days, 'epochs': epochs,
        'max_training_windows': limit, 'final_end_exclusive': str(stop),
        'fold_spacing': '90 days or longer when history permits, otherwise contiguous blocks',
        'note': 'Separate metric models; daily origins, 24-hour horizon. SARIMAX uses up to 30 days of training history.'}, indent=2))
    print(f'Saved rolling evaluation to {output}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=DATA_DIR / 'training_features.csv')
    parser.add_argument('--output', type=Path, default=DATA_DIR / 'rolling_evaluation')
    parser.add_argument('--folds', type=int, default=3)
    parser.add_argument('--days', type=int, default=14)
    parser.add_argument('--epochs', type=int, default=20)
    parser.add_argument('--max-windows', type=int, default=1000)
    args = parser.parse_args()
    evaluate(args.data, args.output, args.folds, args.days, args.epochs, args.max_windows)


if __name__ == '__main__':
    main()
