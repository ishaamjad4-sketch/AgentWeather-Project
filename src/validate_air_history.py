"""Probe CAMS-global data via Open-Meteo and compare overlap with project data."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from src.config import DATA_DIR, LATITUDE, LONGITUDE, TIMEZONE
from src.monitoring import _observed

URL = 'https://air-quality-api.open-meteo.com/v1/air-quality'
DEFAULT_DATES = ['2023-01-15', '2024-06-01', '2025-06-01', '2025-12-15', '2026-08-01',
                 '2026-09-15', '2026-10-01', '2026-10-02', '2026-11-15', '2026-12-01']


def validate(data: Path, output: Path, dates: list[str]):
    output.mkdir(parents=True, exist_ok=True)
    reference = pd.read_csv(data, parse_dates=['timestamp']).drop_duplicates('timestamp').set_index('timestamp')
    for metric in ['us_aqi', 'uv_index']:
        reference[metric] = _observed(reference, metric)
    samples, coverage, comparisons = [], [], []
    for day in dates:
        response = requests.get(URL, params={'latitude': LATITUDE, 'longitude': LONGITUDE,
            'hourly': 'us_aqi,uv_index,pm2_5,pm10', 'domains': 'cams_global',
            'timezone': TIMEZONE, 'start_date': day, 'end_date': day}, timeout=60)
        response.raise_for_status()
        payload = response.json()
        sample = pd.DataFrame(payload['hourly']).rename(columns={'time': 'timestamp'})
        sample['timestamp'] = pd.to_datetime(sample['timestamp'])
        if not sample['timestamp'].dt.date.eq(pd.Timestamp(day).date()).all():
            raise ValueError(f'Unexpected timestamps for {day}')
        sample['requested_date'] = day
        samples.append(sample)
        for metric in ['us_aqi', 'uv_index']:
            sample[metric] = pd.to_numeric(sample[metric], errors='coerce')
            coverage.append({'date': day, 'metric': metric, 'rows': len(sample),
                'nonmissing': int(sample[metric].notna().sum()), 'min': sample[metric].min(),
                'max': sample[metric].max(), 'unit': payload.get('hourly_units', {}).get(metric),
                'grid_latitude': payload.get('latitude'), 'grid_longitude': payload.get('longitude')})
            project = reference[[metric]].rename(columns={metric: f'{metric}_project'})
            pair = sample.set_index('timestamp')[[metric]].join(project).dropna()
            error = pair[metric] - pair[f'{metric}_project']
            comparisons.append({'date': day, 'metric': metric, 'overlap_hours': len(pair),
                'bias': float(error.mean()) if len(pair) else None,
                'mae': float(error.abs().mean()) if len(pair) else None,
                'rmse': float(np.sqrt((error ** 2).mean())) if len(pair) else None})
    pd.concat(samples, ignore_index=True).to_csv(output / 'samples.csv', index=False)
    pd.DataFrame(coverage).to_csv(output / 'coverage.csv', index=False)
    pd.DataFrame(comparisons).to_csv(output / 'overlap.csv', index=False)
    (output / 'source.json').write_text(json.dumps({'source': URL, 'domain': 'cams_global',
        'latitude': LATITUDE, 'longitude': LONGITUDE, 'timezone': TIMEZONE, 'dates': dates,
        'note': 'Open-Meteo CAMS-based API data. These are modelled values. Overlap is with the project API series.'}, indent=2), encoding='utf-8')
    print(pd.DataFrame(coverage).to_string(index=False))
    print(pd.DataFrame(comparisons).to_string(index=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=DATA_DIR / 'training_features.csv')
    parser.add_argument('--output', type=Path, default=DATA_DIR / 'air_history_validation')
    parser.add_argument('--dates', nargs='+', default=DEFAULT_DATES)
    args = parser.parse_args()
    validate(args.data, args.output, args.dates)


if __name__ == '__main__':
    main()
