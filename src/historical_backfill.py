"""Download hourly historical weather and recent air-quality observations.

Weather comes from Open-Meteo's historical reanalysis API. AQI and UV come
from its air-quality API, which provides a shorter recent history. The output
keeps missing values as missing rather than fabricating measurements.
"""

from __future__ import annotations

import argparse
import math
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

from src.config import DATA_DIR, LATITUDE, LONGITUDE, TIMEZONE


WEATHER_URL = "https://archive-api.open-meteo.com/v1/archive"
AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
WEATHER_VARIABLES = [
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "rain",
    "wind_speed_10m",
    "wind_direction_10m",
]
AIR_VARIABLES = ["us_aqi", "uv_index"]


def _request_json(url: str, params: dict) -> dict:
    response = requests.get(url, params=params, timeout=60)
    response.raise_for_status()
    payload = response.json()
    if payload.get("error"):
        raise RuntimeError(payload.get("reason", "Open-Meteo returned an error"))
    return payload


def _hourly_frame(payload: dict, variables: list[str]) -> pd.DataFrame:
    hourly = payload.get("hourly", {})
    times = hourly.get("time", [])
    if not times:
        return pd.DataFrame(columns=["timestamp", *variables])

    data = {"timestamp": times}
    for variable in variables:
        values = hourly.get(variable)
        if values is None or len(values) != len(times):
            raise ValueError(f"Missing or misaligned hourly variable: {variable}")
        data[variable] = values
    return pd.DataFrame(data)


def fetch_weather_history(start: date, end: date) -> pd.DataFrame:
    """Fetch the requested range in yearly chunks to keep responses bounded."""
    frames = []
    chunk_start = start
    while chunk_start <= end:
        chunk_end = min(date(chunk_start.year, 12, 31), end)
        payload = _request_json(
            WEATHER_URL,
            {
                "latitude": LATITUDE,
                "longitude": LONGITUDE,
                "start_date": chunk_start.isoformat(),
                "end_date": chunk_end.isoformat(),
                "hourly": ",".join(WEATHER_VARIABLES),
                "timezone": TIMEZONE,
                "temperature_unit": "celsius",
                "wind_speed_unit": "ms",
                "precipitation_unit": "mm",
            },
        )
        frames.append(_hourly_frame(payload, WEATHER_VARIABLES))
        chunk_start = chunk_end + timedelta(days=1)

    if not frames:
        return pd.DataFrame(columns=["timestamp", *WEATHER_VARIABLES])
    return pd.concat(frames, ignore_index=True)


def fetch_recent_air_history() -> pd.DataFrame:
    """Fetch the most recent 90 days of hourly AQI and UV observations."""
    payload = _request_json(
        AIR_URL,
        {
            "latitude": LATITUDE,
            "longitude": LONGITUDE,
            "hourly": ",".join(AIR_VARIABLES),
            "past_days": 90,
            "forecast_days": 0,
            "timezone": TIMEZONE,
        },
    )
    return _hourly_frame(payload, AIR_VARIABLES)


def add_rate_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Add causal hourly changes. Direction differences wrap at north."""
    frame = frame.copy()
    for column in [*WEATHER_VARIABLES, *AIR_VARIABLES]:
        if column not in frame:
            continue
        values = pd.to_numeric(frame[column], errors="coerce")
        flag = f"{column}_was_missing"
        if flag in frame:
            values = values.mask(frame[flag].astype(str).str.lower().isin(["true", "1", "1.0"]))
        for hours in (1, 3):
            delta = values.diff(hours)
            if column == "wind_direction_10m":
                delta = (delta + 180) % 360 - 180
            frame[f"{column}_change_per_hour_{hours}h"] = delta / hours
    return frame


def build_training_frame(weather: pd.DataFrame, air: pd.DataFrame) -> pd.DataFrame:
    """Align sources by local timestamp and create 24-hour-ahead labels."""
    frame = weather.merge(air, on="timestamp", how="left", validate="one_to_one")
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], errors="coerce")
    frame = frame.dropna(subset=["timestamp"]).sort_values("timestamp")
    frame = frame.drop_duplicates(subset=["timestamp"], keep="last")
    frame = frame.set_index("timestamp").resample("1h").asfreq().reset_index()

    targets = {
        "temperature_2m": "target_temperature_2m_h24",
        "relative_humidity_2m": "target_relative_humidity_2m_h24",
        "precipitation": "target_precipitation_h24",
        "us_aqi": "target_us_aqi_h24",
        "uv_index": "target_uv_index_h24",
        "wind_speed_10m": "target_wind_speed_10m_h24",
        "wind_direction_10m": "target_wind_direction_10m_h24",
    }
    for source, target in targets.items():
        frame[target] = frame[source].shift(-24)

    frame["rain_event"] = frame["rain"].gt(0).where(frame["rain"].notna()).astype(float)
    frame["target_rain_event_h24"] = frame["rain_event"].shift(-24)

    frame["hour"] = frame["timestamp"].dt.hour
    frame["day_of_week"] = frame["timestamp"].dt.day_of_week
    frame["month"] = frame["timestamp"].dt.month
    hour_angle = 2 * math.pi * frame["hour"] / 24
    frame["hour_sin"] = hour_angle.map(math.sin)
    frame["hour_cos"] = hour_angle.map(math.cos)

    # Impute short input gaps only. Labels above retain missing values so
    # synthetic fills are never treated as observed ground truth.
    input_columns = [*WEATHER_VARIABLES, *AIR_VARIABLES]
    for column in input_columns:
        missing_flag = f"{column}_was_missing"
        frame[missing_flag] = frame[column].isna()
        frame[column] = frame[column].ffill(limit=3)
        frame[f"{column}_lag_24h"] = frame[column].shift(24)
        frame[f"{column}_rolling_mean_24h"] = frame[column].rolling(24, min_periods=18).mean()

    frame["rain_event_was_missing"] = frame["rain_event"].isna()
    frame["rain_event"] = frame["rain_event"].ffill(limit=3)

    return frame


def backfill(start: date, end: date, output: Path) -> pd.DataFrame:
    if end < start:
        raise ValueError("End date must be on or after start date")
    latest_weather_date = date.today() - timedelta(days=5)
    if end > latest_weather_date:
        raise ValueError(f"Historical reanalysis is delayed; choose an end date on or before {latest_weather_date}")

    weather = fetch_weather_history(start, end)
    air = fetch_recent_air_history()
    result = build_training_frame(weather, air)
    from src.power_features import enabled, augment
    if enabled():
        result = augment(result)
    output.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(output, index=False)
    print(f"Saved {len(result):,} hourly rows to {output}")
    print("AQI/UV coverage is limited to the recent 90 days; older rows remain blank for those targets.")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2022-08-01", help="Start date (YYYY-MM-DD)")
    parser.add_argument(
        "--end",
        default=(date.today() - timedelta(days=5)).isoformat(),
        help="End date (YYYY-MM-DD); historical weather is delayed by about five days",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DATA_DIR / "training_features.csv",
        help="Output CSV path",
    )
    args = parser.parse_args()
    backfill(date.fromisoformat(args.start), date.fromisoformat(args.end), args.output)


if __name__ == "__main__":
    main()
