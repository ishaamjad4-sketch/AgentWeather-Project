# Rolling evaluation with backfilled AQI and UV

The evaluator used `data/air_backfill/training_features_air_backfill.csv` and generated a separate result set in `data/rolling_evaluation_backfilled/`. AQI and UV now use season-spaced validation folds when sufficient history exists.

## Coverage

Both metrics have 14 daily forecast origins in each validation block starting 1 March, 30 May and 28 August 2026. The final block covers 26 November through 9 December 2026. Each origin forecasts 24 hours. All 36 SARIMAX component fits converged.

## Final holdout comparison

RMSE on the same 14-day final block, before and after backfilling.

| Metric | Model | Before | After |
|---|---|---:|---:|
| AQI | Naive | 25.0157 | 25.0157 |
| AQI | Ridge | 28.7479 | 18.6771 |
| AQI | SARIMAX | 18.9969 | 18.9969 |
| AQI | LSTM | 36.9042 | 65.2210 |
| UV index | Naive | 0.2025 | 0.2025 |
| UV index | Ridge | 0.2294 | 0.2199 |
| UV index | SARIMAX | 0.2018 | 0.2018 |
| UV index | LSTM | 0.8730 | 0.5689 |

Across the three seasonal validation blocks, mean RMSE was 16.99 for SARIMAX and 17.05 for Ridge on AQI. For UV, naive and Ridge were approximately 0.38, and SARIMAX was 0.40. See `scores.csv` for all metrics and folds.

Ridge improved on this AQI holdout and modestly on UV. LSTM results varied, with worse AQI error and improved UV error. SARIMAX uses only the most recent 30 training days, which explains why its final-block scores remained unchanged. The final dates were examined previously, so these results are a retrospective comparison. The expanded data are provider-modelled estimates and do not establish independent accuracy. No model was promoted to the live registry.

## Reproduce

Run `python -m src.rolling_evaluation --data data/air_backfill/training_features_air_backfill.csv --output data/rolling_evaluation_backfilled` with the main and deep-learning dependencies installed.
