# Current status (2 January 2027)

This file is the current summary. Dated notes in other reports are history.

| Area | Evidence | Still open |
| --- | --- | --- |
| Forecast workflow and cloud snapshot | Forecast-mode run #97 completed cloud restore, forecast generation and record sync. Dedicated validation steps did not run in forecast mode. | Confirm a valid saved snapshot with a subsequent restore/validation run; #97 does not establish AQI or METAR validation |
| Independent AQI validation | OpenAQ station 4855550. The Dec 1–2 archive check found 15 PM2.5 hours, below the 18 needed in a 24-hour window. Dedicated [run #98](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/53290059387) was started; the last observed log was still paging the Hopsworks forecast ledger. | No fresh independent AQI score until #98 returns matched-hour metrics. If ledger retrieval stalls, export a bounded 30-day ledger artifact and validate against it; try the OpenAQ hourly API or another nearby observed PM2.5 source if archive coverage remains sparse. Label PM2.5-derived AQI as a pollutant-specific proxy |
| Hazard accuracy | Sialkot 2025 Ridge backtest: heat precision 0.699, recall 0.489; humidity 0.552, 0.336. The 24h naive baseline had higher heat precision and recall (0.715, 0.536) and higher humidity recall (0.445). | Dedicated `verify-issued-alerts` run against METAR has not been confirmed. Run it against the cloud ledger; if Hopsworks is the blocker, use an exported ledger artifact and state station distance/coverage |
| Drift-triggered training | Controlled cloud replay passed (run 53131323082), using injected error and real cloud history. | No natural production threshold crossing is confirmed. Continue collecting at least 168 matched forecast/observation hours. Report replay as pipeline verification only; it does not substitute for natural drift evidence |
| LSTM in selection | Opt-in with repository variable `AGENTWEATHER_LSTM_ENABLED=1` | Not enabled or deployed |
| Long-term AQI evaluation | Run 53128932535: 374 matched rows, six origin days, about 17 forecast runs at lead 1. Reference is provider-modelled | More days; no comparison with the deployed model |
| Dashboard freshness | On 2 Jan 2027, the hosted dashboard loaded and showed the live 24-hour Gujranwala forecast; first displayed hour 17:00 PKT, US AQI 185 and forecast maximum 187. | This confirms availability/rendering, not forecast accuracy. Record this as a fresh dashboard check; confirm a later automated evidence commit separately |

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
