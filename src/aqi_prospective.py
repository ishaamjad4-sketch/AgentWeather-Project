"""Record future AQI forecasts and score them when later values arrive."""

import argparse
import hashlib
import json
import logging
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

import numpy as np
import pandas as pd
import torch

from src.config import DATA_DIR, LATITUDE, LONGITUDE, TIMEZONE
from src.hourly_models import _scores, fetch_recent_frame, FORECAST_URL
from src.historical_backfill import AIR_URL, AIR_VARIABLES, WEATHER_VARIABLES, _hourly_frame, build_training_frame
from src.improve_aqi_lstm import HORIZON, WINDOW, ResidualLSTM, prepare

DEFAULT_MODEL = DATA_DIR / 'aqi_lstm_improved' / 'candidate.pt'
DEFAULT_OUTPUT = DATA_DIR / 'aqi_prospective'


def connect(output):
    output.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(output / 'evaluation.sqlite3')
    db.executescript('''
        CREATE TABLE IF NOT EXISTS forecasts (
            model_id TEXT, origin TEXT, issued_at TEXT, valid_time TEXT, lead INTEGER,
            prediction REAL, persistence REAL, seasonal REAL,
            PRIMARY KEY (model_id, origin, lead));
        CREATE TABLE IF NOT EXISTS actuals (
            valid_time TEXT PRIMARY KEY, available_at TEXT, aqi REAL);
    ''')
    return db


def utc_string(local):
    return pd.Timestamp(local).tz_localize(TIMEZONE).tz_convert('UTC').isoformat()


def fetch_with_powershell():
    """Fetch public API data using Windows PowerShell when Python DNS is unavailable."""
    common = {'latitude': LATITUDE, 'longitude': LONGITUDE, 'timezone': TIMEZONE,
              'past_hours': 72, 'forecast_hours': 1}
    def request(url, params):
        address = url + '?' + urlencode(params)
        command = "$ErrorActionPreference='Stop'; Invoke-RestMethod -Uri '" + address.replace("'", "''") + "' -TimeoutSec 60 | ConvertTo-Json -Depth 20 -Compress"
        result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', command],
                                capture_output=True, text=True, check=True, timeout=90)
        return json.loads(result.stdout)
    weather = _hourly_frame(request(FORECAST_URL, {**common, 'hourly': ','.join(WEATHER_VARIABLES),
        'wind_speed_unit': 'ms', 'precipitation_unit': 'mm'}), WEATHER_VARIABLES)
    air = _hourly_frame(request(AIR_URL, {**common, 'hourly': ','.join(AIR_VARIABLES)}), AIR_VARIABLES)
    frame = build_training_frame(weather, air)
    now = pd.Timestamp.now(tz=TIMEZONE).floor('h').tz_localize(None)
    return frame[frame['timestamp'] <= now].reset_index(drop=True)


def record(model_path, output, powershell=False):
    torch.set_num_threads(1)
    frame = fetch_with_powershell() if powershell else fetch_recent_frame()
    times, inputs, target = prepare(frame)
    now = datetime.now(timezone.utc)
    local_hour = pd.Timestamp(now).tz_convert(TIMEZONE).floor('h').tz_localize(None)
    if not len(times) or times[-1] != local_hour:
        raise ValueError('Latest API hour does not match the current local hour; no forecast recorded')
    if len(inputs) < WINDOW or not np.isfinite(inputs[-WINDOW:]).all() or not np.isfinite(target[-HORIZON:]).all():
        raise ValueError('Incomplete recent input window; no forecast recorded')
    saved = torch.load(model_path, map_location='cpu', weights_only=True)
    model = ResidualLSTM(inputs.shape[-1])
    model.load_state_dict(saved['weights'])
    model.eval()
    scaled = ((inputs[-WINDOW:] - np.asarray(saved['input_mean'])) / np.asarray(saved['input_scale'])).astype('float32')
    seasonal = target[-HORIZON:]
    persistence = np.repeat(target[-1], HORIZON)
    base = seasonal if saved['baseline'] == 'seasonal' else persistence
    with torch.no_grad():
        prediction = np.maximum(0, model(torch.from_numpy(scaled[None])).numpy()[0] * saved['residual_scale'] + base)
    model_id = hashlib.sha256(model_path.read_bytes()).hexdigest()[:16]
    origin = utc_string(times[-1])
    issued = now.isoformat()
    rows = []
    for h in range(1, HORIZON + 1):
        valid = utc_string(times[-1] + pd.Timedelta(hours=h))
        if pd.Timestamp(valid) <= pd.Timestamp(now):
            continue
        rows.append((model_id, origin, issued, valid, h, float(prediction[h-1]),
                     float(persistence[h-1]), float(seasonal[h-1])))
    with connect(output) as db:
        # Keep the first available modelled value at least two hours after its hour.
        for t, value in zip(times, target):
            valid = utc_string(t)
            if pd.notna(value) and pd.Timestamp(valid) <= pd.Timestamp(now) - pd.Timedelta(hours=2):
                db.execute('INSERT OR IGNORE INTO actuals VALUES (?, ?, ?)', (valid, issued, float(value)))
        db.executemany('INSERT OR IGNORE INTO forecasts VALUES (?, ?, ?, ?, ?, ?, ?, ?)', rows)
    logging.info('Recorded %s forecast hours for origin %s, model %s', len(rows), origin, model_id)
    status(output)


def status(output):
    if not (output / 'evaluation.sqlite3').exists():
        print('No prospective forecasts recorded yet.')
        return
    with connect(output) as db:
        forecasts = pd.read_sql_query('SELECT * FROM forecasts', db)
        actuals = pd.read_sql_query('SELECT * FROM actuals', db)
    if forecasts.empty:
        print('No prospective forecasts recorded yet.')
        return
    matched = forecasts.merge(actuals, on='valid_time', how='inner')
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    for model_id, group in matched.groupby('model_id'):
        for lead in ['all', *range(1, HORIZON + 1)]:
            selected = group if lead == 'all' else group[group['lead'] == lead]
            if selected.empty:
                continue
            for model, column in [('residual_lstm', 'prediction'), ('persistence', 'persistence'), ('naive_24h', 'seasonal')]:
                rows.append({'model_id': model_id, 'lead': lead, 'model': model, 'pairs': len(selected),
                             **_scores('aqi', selected['aqi'].to_numpy(), selected[column].to_numpy())})
    pd.DataFrame(rows).to_csv(output / 'scores.csv', index=False)
    matched.to_csv(output / 'matched.csv', index=False)
    origin_times = pd.to_datetime(matched['origin'], utc=True)
    days = origin_times.dt.date.nunique() if not matched.empty else 0
    daily = [{'model_id': model_id, 'day': str(day), 'model': model, 'pairs': len(group),
              'origins': int(group['origin'].nunique()), **_scores('aqi', group['aqi'].to_numpy(), group[column].to_numpy())}
             for (model_id, day), group in matched.groupby(['model_id', origin_times.dt.date])
             for model, column in [('residual_lstm', 'prediction'), ('persistence', 'persistence'), ('naive_24h', 'seasonal')]]
    pd.DataFrame(daily).to_csv(output / 'daily.csv', index=False)
    summary = {'forecast_rows': len(forecasts), 'matched_rows': len(matched), 'scored_origin_days': int(days),
               'scored_origins': int(matched['origin'].nunique()),
               'note': 'Prospective provider-modelled values, first retrieved at least two hours later. Hourly forecasts overlap.'}
    (output / 'status.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['record', 'status'])
    parser.add_argument('--model', type=Path, default=DEFAULT_MODEL)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--powershell-fetch', action='store_true')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=args.output / 'activity.log', level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s')
    try:
        record(args.model, args.output, args.powershell_fetch) if args.action == 'record' else status(args.output)
    except Exception:
        logging.exception('Prospective evaluation failed')
        raise

if __name__ == '__main__':
    main()
