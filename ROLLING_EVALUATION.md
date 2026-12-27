# Rolling evaluation by metric

Each metric is trained separately using its own observed history. Weather validation folds start on 1 March, 30 May and 28 August 2026. AQI and UV folds start on 15 October, 29 October and 12 November. All use a final 14-day holdout starting 26 November. Each forecast covers 24 hours, issued once per day. Within each fold the four models share the same complete test windows.

The candidates are a 24-hour seasonal naive baseline, direct Ridge regression, SARIMAX and a small per-metric LSTM. Ridge and LSTM use up to 1,000 randomly sampled complete training windows from the available pre-fold history. SARIMAX fits at most 30 days before the fold and updates its state using observations available at each origin. Wind direction is encoded as sine and cosine. Rain probabilities are clipped to [0, 1] and scored using Brier score. Other metrics use RMSE, MAE and R². Wind RMSE and MAE use circular angular errors.

## Validation findings

Mean fold RMSE, or Brier score for rain probability, gives the following leading models across the three validation folds.

| Metric | Leading model | Mean score |
|---|---|---:|
| Temperature | Ridge | 1.8991 °C |
| Humidity | Ridge | 9.6493 percentage points |
| Precipitation | SARIMAX | 0.3625 mm |
| Rain probability | LSTM | 0.0662 Brier |
| AQI | Ridge | 19.9859 |
| UV index | SARIMAX | 0.2541 |
| Wind speed | Ridge | 0.9733 m/s |
| Wind direction | Ridge | 68.0632° |

The LSTM uses calendar features and chronological early stopping within each training fold, with a maximum of 20 epochs. It led on rain probability in these validation folds. The separate final holdout scores are in `data/rolling_evaluation/scores.csv`. That date range was also examined in the earlier common-holdout experiment, so it is not a completely unseen benchmark.

## Limitations

All 36 SARIMAX component fits converged in the improved run. Training data are standardized and the fitter tries an alternative optimizer or simpler seasonal specification if needed. Convergence alone does not establish forecast accuracy. See `model_diagnostics.csv` for convergence and LSTM early-stopping details. AQI and UV still cover only about 86 days and cannot support year-round conclusions. Daily test origins yield 14 forecasts per fold when complete data are available.

## Reproduce

Install the main and deep-learning requirements, then run `python -m src.rolling_evaluation`. Results are written to `data/rolling_evaluation/`, including fold scores, individual forecasts, coverage, settings and SARIMAX diagnostics. The evaluator does not replace the active production model registry.
