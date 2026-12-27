# CAMS-based air history sample validation

The Open-Meteo air-quality endpoint was queried with `domains=cams_global` for Gujranwala (32.1877, 74.1945), using `Asia/Karachi` timestamps. The returned grid point was approximately 32.200005, 74.2. The sample includes US AQI, UV index, PM2.5 and PM10.

## Results

Ten single-day requests returned 24 nonmissing AQI and UV values each. Sample dates include January 2023, June 2024, June and December 2025, and August through December 2026. Daytime UV values were present.

Five sampled dates overlap the existing project history. Across 120 matching hours per metric, both AQI and UV had zero MAE and RMSE against the stored series. This is consistent with the project using the same provider and grid point. It does not establish independent accuracy or equivalence to CAMS EAC4 reanalysis.

## Recommendation

The sample supports testing a larger backfill from the existing Open-Meteo endpoint. First request a bounded month, check completeness, timestamps and units, then compare several overlapping periods. Retain source provenance and keep the original training data unchanged until the checks pass. Historical API availability may vary by date and provider policy. Review [Open-Meteo's documentation and usage terms](https://open-meteo.com/en/docs/air-quality-api) before scheduling bulk requests.

The sample has not been merged into `training_features.csv`. A longer backfill and a fresh chronological evaluation remain outstanding.

## Reproduce

Run `python -m src.validate_air_history`. Results are saved in `data/air_history_validation/`. Use `--dates` to select different dates and `--data` to point to a different project history CSV.
