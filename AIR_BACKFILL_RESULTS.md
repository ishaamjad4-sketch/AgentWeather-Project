# AQI and UV backfill results

The monthly Open-Meteo `cams_global` backfill ran for 1 August 2022 through 9 December 2026 at the project coordinates. The returned grid was 32.200005, 74.2, with local `Asia/Karachi` timestamps. The source values are modelled estimates.

## Verification

The October 2026 pilot returned 744 complete hours for each metric and matched the existing series exactly. June 2024 returned 720 complete hours. Across the full backfill, 2,064 existing hours per metric matched with zero MAE and RMSE.

| Metric | Original valid hours | Backfilled valid hours | Missing hours |
|---|---:|---:|---:|
| US AQI | 2,064 | 38,107 | 101 |
| UV index | 2,064 | 38,131 | 77 |

The missing values occur at the beginning of August 2022. AQI starts on 5 August at 05:00 and UV on 4 August at 05:00. All 38,208 timestamps align with the original file. Existing valid values were preserved, and the final 24 target hours remain missing.

## Files and next steps

`data/air_backfill/training_features_air_backfill.csv` is a separate candidate training dataset. It contains per-metric source labels. The original `training_features.csv` remains unchanged. `air_history.csv`, `overlap.csv` and `manifest.json` record the returned values and checks.

The zero overlap error shows consistency with the same provider. It does not establish accuracy against independent measurements. Reevaluate the models using the candidate dataset before promoting any model or changing the live pipeline.

To reproduce with monthly cache files, run `python -m src.backfill_air_history --start 2022-08-01 --end 2026-12-09 --output data/air_backfill`. The script validates timestamps, units, grid consistency, missingness and overlap before writing the candidate dataset.
