# Improved AQI LSTM experiment

The AQI candidate predicts residuals relative to a persistence or seasonal baseline. It uses 72 hours of past AQI, weather, UV, wind direction and calendar features to forecast the next 24 hours. Each outer fold selects the residual baseline and stopping epoch using an earlier chronological inner validation block. Scaling is fitted on training windows only.

## Results

| Fold | Residual LSTM RMSE | 24-hour naive RMSE |
|---|---:|---:|
| Validation 1 | 17.62 | 26.55 |
| Validation 2 | 17.21 | 28.45 |
| Validation 3 | 10.74 | 12.74 |
| Final block | 13.02 | 25.02 |

Mean validation RMSE was 15.19. On the same final block, the earlier univariate LSTM scored 65.22, Ridge 18.68 and SARIMAX 19.00. The revised model uses additional inputs and a different training procedure, so this comparison does not isolate the effect of any one change.

The final block was previously examined in other experiments. Collect a new prospective holdout before relying on the apparent improvement in production. These results use provider-modelled AQI values. The candidate checkpoint is saved in `data/aqi_lstm_improved/candidate.pt` and has not been promoted to the live model registry.

## Reproduce

Run `python -m src.improve_aqi_lstm` with the main and deep-learning requirements installed. Results, predictions and training diagnostics are saved in `data/aqi_lstm_improved/`.
