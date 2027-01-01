# Current status (1 January 2027)

This file is the current summary. Dated notes in other reports are history.

| Area | Evidence | Still open |
| --- | --- | --- |
| Independent AQI validation | OpenAQ station 4855550. The 1-2 December archive check found 15 PM2.5 hours, below the 18 needed in any 24-hour window | No independent AQI accuracy score |
| Hazard accuracy | Sialkot 2025 Ridge backtest: heat precision 0.699, recall 0.489; humidity 0.552, 0.336. The 24h naive baseline had higher heat precision and recall (0.715, 0.536) and higher humidity recall (0.445). `src.validate_issued_alerts` scores issued forecasts | Needs station observations for the forecast period |
| Drift-triggered training | Controlled cloud replay passed (run 53131323082) | No natural production event |
| LSTM in selection | Opt-in with repository variable `AGENTWEATHER_LSTM_ENABLED=1` | Not enabled or deployed |
| Long-term AQI evaluation | Run 53128932535: 374 matched rows, six origin days, about 17 forecast runs at lead 1. Reference is provider-modelled | More days; no comparison with the deployed model |
| Dashboard freshness | Workflows now publish evidence about daily | Confirm the first automated commit |

## LSTM comparison on identical rows

One seed, air backfill August 2022 to December 2026. Validation from June 2025, held-out test from January 2026. AQI RMSE (lower is better):

| Model | Validation | Test |
| --- | --- | --- |
| LSTM | 16.01 | 17.05 |
| Random Forest | 16.79 | 18.00 |
| Ridge (bundled deployed family) | 17.68 | 18.14 |
| 24h naive | 25.12 | 24.25 |

LSTM settings were developed in earlier experiments that looked at recent data, so the test result may be optimistic. Promotion still follows the existing fresh-data rule.

In the prospective run, the LSTM did not beat persistence at lead 1 (RMSE 6.10 against 5.98).
