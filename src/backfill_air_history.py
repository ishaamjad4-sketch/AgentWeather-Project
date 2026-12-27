"""Backfill CAMS-based AQI and UV through Open-Meteo in monthly chunks.

Writes a separate training file and keeps the original history unchanged.
"""

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from src.config import DATA_DIR, LATITUDE, LONGITUDE, TIMEZONE
from src.monitoring import _observed
from src.validate_air_history import URL

FIELDS = ['us_aqi', 'uv_index']


def chunks(start, end):
    cursor = pd.Timestamp(start).normalize()
    end = pd.Timestamp(end).normalize()
    while cursor <= end:
        last = min(cursor + pd.offsets.MonthEnd(0), end)
        yield cursor, last
        cursor = last + pd.Timedelta(days=1)


def fetch(start, end):
    params = {'latitude': LATITUDE, 'longitude': LONGITUDE, 'hourly': ','.join(FIELDS),
              'domains': 'cams_global', 'timezone': TIMEZONE, 'start_date': start.date().isoformat(),
              'end_date': end.date().isoformat()}
    for attempt in range(4):
        response = requests.get(URL, params=params, timeout=90)
        if response.status_code not in (429, 500, 502, 503, 504):
            response.raise_for_status()
            break
        if attempt == 3:
            response.raise_for_status()
        delay = response.headers.get('Retry-After', '')
        time.sleep(min(60, int(delay)) if delay.isdigit() else 2 ** (attempt + 1))
    payload = response.json()
    hourly = pd.DataFrame(payload['hourly']).rename(columns={'time': 'timestamp'})
    hourly['timestamp'] = pd.to_datetime(hourly['timestamp'])
    expected = pd.date_range(start, end + pd.Timedelta(hours=23), freq='h')
    if not pd.DatetimeIndex(hourly['timestamp']).equals(expected):
        raise ValueError(f'Unexpected timestamps for {start.date()} to {end.date()}')
    for field in FIELDS:
        hourly[field] = pd.to_numeric(hourly[field], errors='coerce')
    return hourly[['timestamp', *FIELDS]], {'grid_latitude': payload.get('latitude'),
        'grid_longitude': payload.get('longitude'), 'units': payload.get('hourly_units', {})}


def run(data: Path, output: Path, start: str, end: str):
    if pd.Timestamp(end) < pd.Timestamp(start):
        raise ValueError('End must be on or after start')
    output.mkdir(parents=True, exist_ok=True)
    cache = output / 'chunks'
    cache.mkdir(exist_ok=True)
    frames, manifest = [], []
    for first, last in chunks(start, end):
        name = f'{first.date()}_{last.date()}'
        path, info_path = cache / f'{name}.csv', cache / f'{name}.json'
        if path.exists() and info_path.exists():
            frame = pd.read_csv(path, parse_dates=['timestamp'])
            info = json.loads(info_path.read_text(encoding='utf-8'))
        else:
            frame, info = fetch(first, last)
            frame.to_csv(path, index=False)
            info_path.write_text(json.dumps(info, indent=2), encoding='utf-8')
            time.sleep(0.5)
        expected = pd.date_range(first, last + pd.Timedelta(hours=23), freq='h')
        if not pd.DatetimeIndex(frame['timestamp']).equals(expected):
            raise ValueError(f'Incomplete timestamp grid in {name}')
        missing = {field: int(frame[field].isna().sum()) for field in FIELDS}
        # The archive begins partway through the first month. Keep those
        # unavailable hours missing and reject substantial later gaps.
        if any(count == len(frame) or (manifest and count / len(frame) > 0.05) for count in missing.values()):
            raise ValueError(f'Insufficient data coverage in {name}: {missing}')
        if (frame[FIELDS] < 0).any().any():
            raise ValueError(f'Negative values in {name}')
        if manifest and info != manifest[0]['source_info']:
            raise ValueError(f'Grid or units changed in {name}')
        frames.append(frame)
        manifest.append({'range': name, 'hours': len(frame), 'missing': missing, 'source_info': info})
        print(f'Validated {name}: {len(frame)} hours, missing={missing}', flush=True)
    if not frames:
        raise ValueError('No chunks requested')
    air = pd.concat(frames, ignore_index=True)
    original = pd.read_csv(data, parse_dates=['timestamp']).sort_values('timestamp').reset_index(drop=True)
    if original['timestamp'].duplicated().any():
        raise ValueError('Duplicate timestamps in original history')
    aligned = air.set_index('timestamp').reindex(original['timestamp'])
    comparison = []
    for field in FIELDS:
        observed = _observed(original, field)
        incoming = pd.Series(aligned[field].to_numpy(), index=original.index)
        overlap = observed.notna() & incoming.notna()
        error = incoming[overlap] - observed[overlap]
        comparison.append({'metric': field, 'overlap_hours': int(overlap.sum()),
            'mae': float(error.abs().mean()) if len(error) else None,
            'rmse': float(np.sqrt((error ** 2).mean())) if len(error) else None})
    # Refuse to create a merged dataset without a meaningful, close overlap.
    if any(row['overlap_hours'] < 24 or row['mae'] > 0.1 for row in comparison):
        pd.DataFrame(comparison).to_csv(output / 'overlap.csv', index=False)
        raise ValueError('Insufficient overlap or MAE above 0.1; samples retained for review')
    for field in FIELDS:
        observed = _observed(original, field)
        incoming = pd.Series(aligned[field].to_numpy(), index=original.index)
        fill = observed.isna() & incoming.notna()
        original.loc[fill, field] = incoming[fill]
        original.loc[fill, f'{field}_was_missing'] = False
        original[f'{field}_source'] = np.where(fill, 'open_meteo_cams_global_backfill',
            np.where(observed.notna(), 'existing_open_meteo', 'missing'))
        original[f'{field}_lag_24h'] = original[field].shift(24)
        original[f'{field}_rolling_mean_24h'] = original[field].rolling(24, min_periods=18).mean()
        original[f'target_{field}_h24'] = original[field].shift(-24)
        original.loc[original[f'{field}_source'].eq('missing').shift(-24, fill_value=True),
                     f'target_{field}_h24'] = np.nan
    air.to_csv(output / 'air_history.csv', index=False)
    pd.DataFrame(comparison).to_csv(output / 'overlap.csv', index=False)
    original.to_csv(output / 'training_features_air_backfill.csv', index=False)
    (output / 'manifest.json').write_text(json.dumps({'source': URL, 'domain': 'cams_global',
        'timezone': TIMEZONE, 'chunks': manifest, 'overlap': comparison,
        'note': 'Modelled Open-Meteo values. Original training file was not modified.'}, indent=2), encoding='utf-8')
    print(pd.DataFrame(comparison).to_string(index=False))
    print(f'Saved separate backfilled training file to {output}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start', required=True)
    parser.add_argument('--end', required=True)
    parser.add_argument('--data', type=Path, default=DATA_DIR / 'training_features.csv')
    parser.add_argument('--output', type=Path, default=DATA_DIR / 'air_backfill')
    args = parser.parse_args()
    run(args.data, args.output, args.start, args.end)

if __name__ == '__main__':
    main()
