# AgentWeather project report

## Scope

AgentWeather forecasts the next 24 hours for Gujranwala, Pakistan. Outputs
cover temperature, humidity, precipitation and rain probability, US AQI, UV,
and wind speed and direction. The system combines hourly features, model
selection, a LangGraph workflow and a Streamlit report.

## Data and preparation

Open-Meteo supplies weather reanalysis and CAMS-based air-quality estimates.
The older live collector also supports OpenWeather. Provider-modelled values
can differ from station observations. Agreement with the same provider is
not independent validation.

The historical pipeline aligns timestamps, flags missing inputs and forward
fills up to three hours. Targets are shifted 24 hours ahead. The last 24 hours
have no mature targets and are excluded from supervised training. Features
include calendar values, 24-hour lags and rolling means. Missing target
values are retained as missing. Review coverage by metric before training.

## Models and evaluation

The project compares the 24-hour seasonal naive baseline with Ridge,
SARIMAX and LSTM experiments using chronological splits. The active hourly
pipeline also evaluates tree models and rain classifiers. Selection uses
validation scores, with separate candidate runs and promotion only when the
comparable score improves.

The earlier common holdout covered 13 daily origins in late November and early
December. Naive led temperature at 0.924 °C RMSE and wind speed at 0.657 m/s.
SARIMAX led humidity at 6.157 percentage points, precipitation at 0.141 mm,
and UV at 0.179 RMSE. Ridge led rain probability at 0.0629 Brier score.
Wind-direction error is measured on a circle. See [MODEL_COMPARISON.md](MODEL_COMPARISON.md)
for AQI and wind-direction results and the split details.

The later seasonal air backfill supported a residual AQI LSTM experiment.
Its final-block RMSE was 13.02 versus 25.02 for seasonal naive. That block had
already been examined, and the candidate used additional weather inputs.
These results are retrospective. The candidate has not been promoted.
See [AQI_LSTM_IMPROVEMENT.md](AQI_LSTM_IMPROVEMENT.md) and
[BACKFILLED_EVALUATION_RESULTS.md](BACKFILLED_EVALUATION_RESULTS.md).
Prospective AQI comparisons are published separately as outcomes mature.

## Agents and monitoring

The forecast node produces the hourly outlook. The alert node applies
project thresholds and provides guidance for three audiences. The report
node generates a daily briefing and refreshes it for new alerts. A fallback
report is available without an LLM. The drift node compares feature
distributions and recent forecast errors with validation references.
Insufficient observations produce unscored checks. Thresholds are
heuristics and should be reviewed against real outcomes.

A local workflow run produced 24 forecast hours. The hosted dashboard
displayed an archived agent run with eight scored checks, six retraining
flags and eight model checks. These counts describe one snapshot and do
not establish alert precision or model degradation. Review alert examples,
false positives, LLM latency and failures over a longer period.

## Cloud and deployment evidence

- Hopsworks project `AgentWeatherGujranwala` reported
  `agentweather_history`, `agentweather_live_features` and
  `agentweather_records` at version 1, plus one registered model version.
- Managed history and records bootstrap jobs both finished successfully.
  Local Windows Delta writes failed to reach HopsFS, so the import ran in
  managed Python jobs using staged datasets.
- [Public Streamlit dashboard](https://agentweather-gujranwala.streamlit.app/)
  rendered live model output and the archived agent activity panel.
- [AgentWeather run 36](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52319702615)
  succeeded manually in standalone mode. Earlier scheduled AgentWeather
  runs were skipped. [Prospective AQI run 7](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52269311886)
  succeeded on its schedule.
- Local regression tests verify that a pending drift request invokes
  training and records the result, and that a completed request skips it.
  Hosted drift-triggered training remains unverified.
- [Cloud training run 44](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52486395506)
  succeeded manually, including managed feature writes. The daily cloud
  training schedule was restored to 02:30 UTC on the default branch.
  A successful automatic training run has not yet been observed.
- On 29 December, all 19 local regression tests passed. A fresh local
  registry metadata check returned unavailable, so the feature-group and
  model counts above are historical evidence.
- On 29 December the public dashboard woke from inactivity and displayed
  live model output, an air-quality alert and a weather briefing. Its first
  displayed forecast hour was 15:00 PKT. This verifies the rendered forecast
  page and does not establish forecast accuracy.
- [Run 45](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52494877460)
  verified the three feature groups and one registered model version.
- [Run 48](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52498582522)
  completed a manual live forecast and cloud synchronization. It reported no
  drift-triggered retraining. A subsequent fix recovers 192 legacy ledger
  rows with misordered fields when restoring the cloud state.
- The current local suite passes 24 tests. Dashboard screenshots and links
  to workflow logs are in [submission evidence](submission_evidence/README.md).
- [Run 49](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52500365841)
  succeeded after the ledger recovery change. It was manually started and
  reported no new drift retraining request. The log still reported 192 invalid
  timestamps, so drift scoring coverage needs further review.
- A cloud record preview showed one pending request with four flagged events
  and one completed training record without trigger provenance. The records
  do not establish that drift caused the completed training.
- [Scheduled run 53](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52704935703)
  failed before training when drift scoring subtracted a numeric observation
  from a string forecast. The scorer now converts forecasts to numeric values
  and excludes invalid values before deduplication. All 24 local tests passed.

## Remaining operational work

Automatic daily training and genuine drift-triggered training are awaiting
verification. Daily training is configured for 02:30 UTC (07:30 PKT).
The latest observed scheduled run, run 53, failed before training. Manual
cloud training and forecast runs have since succeeded. GitHub may delay
scheduled events. Record the scheduled run result and, when drift occurs,
the request and corresponding completed training with its trigger provenance.
Verify model download and sample feature rows from the cloud environment.
Dashboard screenshots and workflow links are collected in
[submission evidence](submission_evidence/README.md). Keep credentials and
raw private logs out of Git.

## Reproduction

Install dependencies with `uv pip install -r requirements-cloud.txt`.
With the project environment configured, run
`python -m src.cloud_status` to inspect registry metadata and
`python -m unittest discover -s tests -v` for local checks.
Managed bootstrap scripts are in `src/hops_history_job.py` and
`src/hops_records_job.py`. They read staged files from
`Resources/agentweather_bootstrap` and currently target Gujranwala.
