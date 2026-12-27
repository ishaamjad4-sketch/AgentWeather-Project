# Model family comparison

The common holdout compares a 24-hour seasonal naive forecast, Ridge, SARIMAX and the saved LSTM. All four were scored on the same 13 daily origins from 26 November to 8 December 2026, giving 312 forecast hours per metric. The initial training period ends before the LSTM tuning period begins on 13 November. SARIMAX uses a rolling state update with observations available at each origin. Ridge was fitted for this comparison using 1,387 sampled training windows.

## Findings

| Metric | Best model | Score |
|---|---|---|
| Temperature | Naive | RMSE 0.924 °C |
| Humidity | SARIMAX | RMSE 6.157 percentage points |
| Precipitation | SARIMAX | RMSE 0.141 mm |
| Rain probability | Ridge | Brier 0.0629 |
| AQI | SARIMAX | RMSE 12.429 |
| UV index | SARIMAX | RMSE 0.179 |
| Wind speed | Naive | RMSE 0.657 m/s |
| Wind direction | SARIMAX | circular RMSE 68.35° |

LSTM did not lead on this holdout. The sample is small and covers one season, so these results cannot establish year-round superiority. LSTM is a separately evaluated candidate and is not deployed in the active hourly pipeline. Full RMSE, MAE, R² and Brier results are in `data/family_comparison/scores.csv`. Rain probability uses Brier score and wind direction uses circular angular errors for RMSE and MAE.

## Reproduce

Run `python -m src.compare_families --lstm-run <path-to-saved-lstm-run>` with the same training data and installed deep-learning dependencies. The script checks the saved test start against the reconstructed split. The output includes the selected origins in `evaluation.json`.
