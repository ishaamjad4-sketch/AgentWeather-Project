"""Compare model families on common held-out 24-hour forecast origins.

Requires the optional deep-learning dependencies and a trusted local LSTM run.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from statsmodels.tsa.statespace.sarimax import SARIMAX

from src.config import DATA_DIR
from src.hourly_models import _bound, _scores
from src.train_lstm import SequenceForecast, _decode, _matrix, _windows, WINDOW, HORIZON


def compare(data: Path, lstm_run: Path, output: Path, max_origins: int) -> None:
    if max_origins < 1:
        raise ValueError('max_origins must be positive')
    frame = pd.read_csv(data, parse_dates=['timestamp']).sort_values('timestamp')
    frame = frame.set_index('timestamp').resample('1h').asfreq().reset_index()
    inputs, continuous = _matrix(frame)
    x, y, naive, origins = _windows(inputs, continuous, frame['timestamp'])
    tune_start, test_start = origins[int(len(origins) * .70)], origins[int(len(origins) * .85)]
    metadata = json.loads((lstm_run / 'metadata.json').read_text())
    if pd.Timestamp(metadata['test_start']) != test_start:
        raise ValueError('Saved LSTM split does not match this data; retrain the LSTM first.')
    training = np.flatnonzero(origins < tune_start - pd.Timedelta(hours=HORIZON))
    if len(training) > 2000:
        training = np.sort(np.random.default_rng(42).choice(training, 2000, replace=False))
    selected = []
    for i in np.flatnonzero(origins >= test_start):
        if not selected or origins[i] >= origins[selected[-1]] + pd.Timedelta(hours=HORIZON):
            selected.append(i)
        if len(selected) >= max_origins:
            break
    if not len(training) or not selected:
        raise ValueError('Insufficient training or test windows.')
    selected = np.asarray(selected)

    saved = torch.load(lstm_run / 'model.pt', map_location='cpu', weights_only=True)
    model = SequenceForecast(saved['input_size'])
    model.load_state_dict(saved['weights'])
    model.eval()
    scaled = ((x[selected] - np.asarray(saved['x_mean'])) / np.asarray(saved['x_scale'])).astype('float32')
    with torch.no_grad():
        lstm = model(torch.from_numpy(scaled)).numpy()
    lstm[..., :8] = lstm[..., :8] * np.asarray(saved['y_scale']) + np.asarray(saved['y_mean'])
    lstm[..., 8] = 1 / (1 + np.exp(-np.clip(lstm[..., 8], -30, 30)))

    scaler = StandardScaler()
    train_x = scaler.fit_transform(x[training].reshape(len(training), -1))
    ridge = Ridge(alpha=10).fit(train_x, y[training].reshape(len(training), -1))
    ridge_x = scaler.transform(x[selected].reshape(len(selected), -1))
    ridge_predictions = ridge.predict(ridge_x).reshape(len(selected), HORIZON, 9)

    # Fit before the tuning period, then update the filtered state with only
    # observations available at each forecast origin. Missing values remain NaN.
    times = pd.DatetimeIndex(frame['timestamp'])
    end = int(times.searchsorted(tune_start))
    start = max(0, end - 24 * 60)
    origin_positions = times.get_indexer(origins[selected])
    statistical = np.empty((len(selected), HORIZON, 9))
    for column in range(9):
        print(f'Fitting SARIMAX component {column + 1}/9', flush=True)
        series = continuous[:, column].astype(float)
        fitted = SARIMAX(series[start:end], order=(1, 0, 0), seasonal_order=(1, 0, 0, 24),
                         trend='c', enforce_stationarity=False,
                         enforce_invertibility=False).fit(disp=False, maxiter=40)
        cursor = end
        for j, position in enumerate(origin_positions):
            if position >= cursor:
                fitted = fitted.extend(series[cursor:position + 1])
                cursor = position + 1
            statistical[j, :, column] = np.asarray(fitted.forecast(HORIZON))

    actual = _decode(y[selected])
    predictions = {'naive_24h': _decode(naive[selected]), 'ridge': _decode(ridge_predictions),
                   'sarimax': _decode(statistical), 'lstm': _decode(lstm)}
    rows = []
    for name, metrics in predictions.items():
        for metric, prediction in metrics.items():
            prediction = _bound(metric, prediction)
            rows.append({'model': name, 'metric': metric, 'origins': len(selected),
                         **_scores(metric, actual[metric].ravel(), prediction.ravel())})
    output.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(output / 'scores.csv', index=False)
    (output / 'evaluation.json').write_text(json.dumps({
        'tune_start': str(tune_start), 'test_start': str(test_start),
        'origins': [str(t) for t in origins[selected]], 'horizon_hours': HORIZON,
        'training_windows_ridge': len(training), 'sarimax_training_hours': end - start,
        'note': 'All models scored on the same selected origins and horizons. LSTM uses its saved tuning selection. SARIMAX updates state with observed values.'
    }, indent=2), encoding='utf-8')
    print(f'Saved common-holdout comparison to {output}', flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=DATA_DIR / 'training_features.csv')
    parser.add_argument('--lstm-run', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=DATA_DIR / 'family_comparison')
    parser.add_argument('--max-origins', type=int, default=14)
    args = parser.parse_args()
    compare(args.data, args.lstm_run, args.output, args.max_origins)


if __name__ == '__main__':
    main()
