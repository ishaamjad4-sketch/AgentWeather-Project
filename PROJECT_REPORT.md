# AgentWeather project report

> For the latest results see [STATUS.md](STATUS.md). Dated notes below are history.

## Scope

AgentWeather produces a 24-hour outlook for Gujranwala, Pakistan. It covers temperature, humidity, precipitation and rain probability, US AQI, UV, and wind speed and direction. The Streamlit dashboard presents hourly forecasts, alerts, evaluation, exploration and explanations. Forecast, alert, report and drift stages are connected through LangGraph.

## Data and preparation

Open-Meteo provides weather and air-quality data. The historical weather archive and CAMS global air series are gridded, modelled estimates. They may differ from local station observations. Timestamps are aligned in Asia/Karachi and resampled to hourly intervals. Missing-value flags retain provenance. The feature pipeline uses limited forward filling and training-time median imputation for model inputs. Missing target values are excluded from scoring. Calendar features, 24-hour lags, rolling means and causal one- and three-hour changes describe recent conditions. Optional lagged NASA POWER inputs provide a secondary weather source. Targets are shifted forward by 24 hours.

The backfilled evaluation dataset spans 1 August 2022 to 9 December 2026, with 38,208 hourly rows. AQI has 38,107 valid hours and UV has 38,131. The backfill overlap agreed with the existing provider series for 2,064 hours per metric. This is a consistency check and does not establish independent accuracy.

## Exploration

The saved EDA summary shows temperature from 2.0 to 45.5 Â°C and humidity from 7 to 100%. At least 95% of hourly precipitation values are at or below 0.2 mm. AQI has a median of 150 and a 95th percentile of 227. UV has a median of zero and a 95th percentile of 6.1. Wind speed has a median of 1.83 m/s. Wind direction is circular, so arithmetic means and percentiles need careful interpretation. See data/eda_backfilled for coverage, hourly and monthly summaries and plots.

## Modelling and evaluation

The project compares a 24-hour seasonal naive baseline, Ridge, SARIMAX and LSTM using time-ordered evaluation blocks. Each daily origin covers 24 hours. Wind errors use angular distance. Rain probability is evaluated with Brier score. Other metrics use RMSE, MAE and RÂ². The table gives mean validation scores from the three backfilled folds in data/rolling_evaluation_backfilled/scores.csv.

| Metric | Leading model | Mean score |
|---|---|---:|
| Temperature | Ridge | 1.8991 Â°C |
| Humidity | Ridge | 9.6493 percentage points |
| Precipitation | SARIMAX | 0.3625 mm |
| Rain probability | LSTM | 0.0662 Brier |
| AQI | SARIMAX | 16.9868 AQI |
| UV | Ridge | 0.3760 |
| Wind speed | Ridge | 0.9733 m/s |
| Wind direction | Ridge | 68.0632Â° |

The hourly trainer compares Ridge, random forests, seasonal SARIMAX and a seasonal naive baseline. The bundled dashboard snapshot may predate these changes. The research comparisons do not automatically replace it. The final block was previously examined during experimentation. A new prospective period is needed for an independent assessment. The residual AQI LSTM uses additional features and remains a candidate.

## Explainability

New training runs export SHAP contributions for selected linear and forest models. The dashboard shows aggregate and individual contributions when available, with saved feature importance as a fallback. Importance describes how a model uses inputs and does not establish causality. Compare importance within a metric and model. The saved explanations may refer to a different run than the research evaluation.

## Agents and monitoring

The forecast agent generates the hourly outlook. Fixed alert rules cover heat, cold, humidity, rain, wind, AQI and UV and provide guidance for the public, sensitive groups and outdoor workers. The report agent produces a daily summary and refreshes it after a new alert. The default report uses a deterministic local template. Gemini, Kimi and OpenAI can supply alert commentary and report text. Local Qwen inference and templates provide fallbacks. Calls record prompt, response, latency and status. Call logs record status and latency. Drift monitoring compares feature distributions and matured forecast errors against validation scores. Insufficient data produces an unscored check. Retraining requests are processed by the cloud pipeline when enabled.

The archived 21 December workflow generated an AQI alert with guidance for all three audiences. This demonstrates rule execution on a saved forecast. Real-world alert precision and recall require independently verified hazard outcomes. No such outcome labels were available in the archived snapshot. Model drift checks with zero matched observations cannot establish model stability. The published prospective AQI summary dated 27 December recorded 48 forecast rows and zero matched rows, so it cannot yet establish prospective accuracy.

## Operations and limitations

The hourly and daily GitHub Actions workflow requires the Hopsworks project configuration and cloud enablement. The prospective AQI workflow maintains a separate ledger. Scheduled runs can be delayed and cached ledgers can expire. Preserve artifacts for recovery. The dashboard uses saved examples when live inputs fail and labels them accordingly.

The local source changes were syntax-checked. Live API execution, Hopsworks, scheduled jobs and the public deployment require verification in the owning accounts. No new cloud run or public deployment is claimed here. The dashboard rejects live inputs older than two hours and non-finite forecasts.

## Submission evidence to collect

- Capture the deployed forecast, agent alerts, evaluation, EDA and explanation tabs with visible timestamps.
- Include successful workflow run links and cloud feature-store and model-registry evidence.
- Record actual alert outcomes and matched forecast errors before reporting alert quality or model drift performance.
- Export the latest prospective AQI snapshot after sufficient scored origin days accumulate.

## Verification scope

New functionality is covered by offline tests. Hosted provider calls require configured keys. Local Qwen inference can run without one. Alert quality is scored against matched provider values, which cannot establish independent hazard accuracy. Existing saved evaluation tables describe earlier model runs.

## Live language verification

[GitHub Actions verification](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52975732247) succeeded on commit dfcf052. The strict check requires generated text from a configured provider or local Qwen inference. The public run status does not identify which provider responded. A full forecast-and-agent cloud run on this commit remains to be verified.

## Evaluation protocol

New training reserves the final 20% of available origins for testing after selecting candidates on the middle 15%. A 24-hour purge separates fitting, selection and test periods. Saved historical results predate this protocol. Data-distribution shifts are informational. Retraining requires at least 168 matched forecast hours with error over 1.5 times the reference score.


## Protocol v2 and source comparison

The hourly trainer selects on the middle chronological block, scores the
untouched final block, and then refits the selected model on all eligible
history. The seasonal conditional-mean model uses all observed 24-hour lag
pairs for its final least-squares fit. The stored test scores are from the
pre-refit model and remain the monitoring reference.

Monitoring matches each forecast to its own lead-hour reference. It retains
all issued leads and requires 168 distinct observed hours. Legacy models
without lead-specific references do not trigger retraining. The first
protocol-v2 run establishes a new baseline in a separate Hopsworks registry.
Later promotions require at least 168 fresh origins beyond the incumbent's
training cutoff and compare both models on the same observations. Until
then, the incumbent stays active.

The [recent source comparison](submission_evidence/source-comparison-recent.json)
matched 240 hours for temperature, humidity, precipitation, wind speed and
wind direction. The reported differences were zero. These Open-Meteo products
may share model inputs, so the result establishes consistency only. AQI and
UV were not included in this weather-endpoint comparison. The prospective
Open-Meteo forecast benchmark still needs matched matured forecasts.


## Protocol v2 holdout results

A local run on the saved historical dataset completed on 31 December 2026.
The final 20% of origins was reserved for testing. Model selection used the
middle block, with 24-hour purges. The selected models were refitted after
scoring. These scores describe the pre-refit models. Historical data had
been explored previously, so this is a holdout evaluation within the new
protocol and a prospective evaluation is still needed.

| Metric | Selected model | Test score | 24-hour naive |
|---|---|---:|---:|
| temperature_c | naive_24h | 2.1058 RMSE | 2.1058 RMSE |
| humidity_pct | random_forest | 9.6008 RMSE | 10.5611 RMSE |
| precipitation_mm | ridge | 0.4624 RMSE | 0.6377 RMSE |
| rain_probability | random_forest | 0.0822 Brier | 0.1401 Brier |
| aqi | random_forest | 18.1566 RMSE | 26.0669 RMSE |
| uv_index | random_forest | 0.5394 RMSE | 0.5915 RMSE |
| wind_speed_ms | ridge | 0.9703 RMSE | 1.2798 RMSE |
| wind_direction_deg | random_forest | 70.6691 RMSE | 79.7191 RMSE |

The [full results](submission_evidence/holdout-v2.json) include MAE, R²
and lead-specific references where applicable. Temperature selected the
naive baseline. Precipitation and wind direction have weak R² despite
lower RMSE than the baseline. The local run does not establish that the
new model has been published to Hopsworks.
