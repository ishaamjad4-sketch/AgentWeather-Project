# AgentWeather project report

> For the latest results see [STATUS.md](STATUS.md). Dated notes below are history.

## Results at a glance

The bundled model's historical validation scores were used in selection and can be optimistic. They are not untouched test results.

| Metric | Selected model | Selected score | Seasonal naive |
|---|---|---:|---:|
| temperature_c | random_forest | 2.061 | 2.103 |
| humidity_pct | ridge | 9.636 | 10.566 |
| precipitation_mm | ridge | 0.473 | 0.632 |
| rain_probability | random_forest | 0.072 | 0.132 |
| aqi | ridge | 18.778 | 32.694 |
| uv_index | naive_24h | 0.193 | 0.193 |
| wind_speed_ms | ridge | 0.960 | 1.273 |
| wind_direction_deg | random_forest | 71.904 | 80.568 |

Lower is better. Rain probability uses Brier score and other metrics use RMSE. Temperature offers little improvement and its MAE is worse than naive. Wind direction and precipitation have weak explained variance. AQI shows the clearest improvement.

## Latest operational evidence (2 January 2027)

Forecast-mode workflow run #97 completed cloud-state restore, forecast
generation and record synchronization. Because it ran in
`forecast` mode, its dedicated OpenAQ and METAR validation steps were skipped.
The run verifies the core forecast path; a subsequent restore/validation run
should confirm that the cloud snapshot is valid.

The hosted dashboard was freshly loaded and displayed a live 24-hour
Gujranwala forecast. The first forecast hour shown was 17:00 PKT, with US AQI
185 and a displayed horizon maximum of 187. This demonstrates that the
dashboard was available and rendering current provider output. It does not
independently verify AQI accuracy.

Dedicated [OpenAQ workflow run #98](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/53290059387)
was started to compare issued AQI forecasts with OpenAQ PM2.5 observations.
Its validation step failed without producing a result artifact, so it provides
no matched-hour metrics. The Gujranwala archive had no recent daily files from
26 December through 2 January; the previous 15-hour sample was insufficient.

The [Barki, Lahore OpenAQ station](https://explore.openaq.org/locations/4515157)
had 119 raw rows over the seven-day check window. The project validator
extracted 80 usable PM2.5 reference hours; the latest archived observation
was 29 December 2026 19:00 UTC. A coverage-only run with an empty forecast
ledger therefore produced no matched pairs or score. The workflow now offers
`verify-openaq-lahore` to load the issued ledger and attempt a regional
comparison. Any resulting score must be described as regional Lahore, not
Gujranwala accuracy. Until forecast hours match, report `not validated:
insufficient matched observations`. Open-Meteo air data is not used as
independent validation.

The dedicated METAR comparison is still pending. Run `verify-issued-alerts`
after ledger access is available; an exported ledger artifact is a practical
fallback if Hopsworks retrieval blocks the workflow. Report the station
distance and matched hours with any alert metrics.

Natural drift-triggered training is also pending. The controlled replay
successfully exercised the request-to-training path with injected error, but
it is not a natural production event. Collect at least 168 matched
forecast/observation hours and wait for a real configured error threshold
crossing. Until then, keep the replay labeled as controlled pipeline evidence.

New training uses chronological training, validation and final test blocks with a 24-hour purge at boundaries. Test scores are saved in each new manifest. Existing screenshots and scores predate this change. A new cloud training run is needed for updated test results.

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

## Reproduction

Install dependencies with `uv pip install -r requirements-cloud.txt`.
With the project environment configured, run
`python -m src.cloud_status` to inspect registry metadata and
`python -m unittest discover -s tests -v` for local checks.
Managed bootstrap scripts are in `src/hops_history_job.py` and
`src/hops_records_job.py`. They read staged files from
`Resources/agentweather_bootstrap` and currently target Gujranwala.

## Evaluation update

The seasonal candidate fits an intercept and one 24-hour lag coefficient using a seasonal AR model. At leads 1–24 its conditional prediction is the intercept plus the coefficient times the observed seasonal lag. The current code adds daily seasonal comparison, causal rate features, a standalone humidity alert, optional NASA POWER inputs and SHAP exports. Agent activity includes matched hourly alert quality when observations exist. Existing score tables and screenshots describe earlier runs. A fresh cloud training run is needed to verify the new test protocol in deployment.

## Live language verification

[GitHub Actions verification](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52975732247) succeeded on commit dfcf052. The strict check requires generated text from a configured provider or local Qwen inference. The public run status does not identify which provider responded. A full forecast-and-agent cloud run on this commit remains to be verified.

## Appendix: historical cloud runs and deployment evidence

### Cloud and deployment evidence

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
  training schedule was restored to 02:30 UTC on the default branch and was
  later moved to off-peak `37 2 * * *` after multi-hour GitHub cron delays.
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
- The local regression suite passes 29 tests. Dashboard screenshots and links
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
  and excludes invalid values before deduplication.
- [Manual run 54](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52706046602)
  succeeded after that fix, and [scheduled run 55](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52723239627)
  completed daily training, managed feature and record writes, and registry
  metadata verification. GitHub started the `30 2 * * *` event at 09:40 UTC
  (about 7 hours 10 minutes late), confirming scheduler-level queue delays.
- Hopsworks writer execution `359167` failed on a transient Delta/HDFS read
  error (`Generic HdfsObjectStore error`). Managed writer jobs now retry failed
  or exception-raising executions (3 attempts with backoff), and the writer
  script retries transient Delta/HDFS upsert errors while failing fast on
  schema mismatches. Staged CSV folders are deleted after successful writes.
  Hourly cloud forecasts are scheduled at `23 * * * *` and daily training at
  `37 2 * * *` (02:37 UTC / 07:37 PKT) to avoid top-of-hour and half-hour load.
  All 29 local tests pass.
- [Manual run 56](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52772822818)
  on 30 December verified the hardened pipeline end to end on the fixed HEAD:
  24-hour forecast, an air-quality alert (US AQI near 166), the fallback
  report, drift scoring that ignored 192 legacy invalid timestamps, managed
  cloud writes and synchronization. It found no pending retraining request;
  runs 49 and 54 also found none, so the earlier pending request was consumed
  before trigger provenance was recorded. The report used the deterministic
  fallback because the optional LLM key was unset. Cloud runs now upload agent state,
  drift, call and failure logs as workflow artifacts for submission evidence.
- [Run 58](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52784760726)
  verified the updated workflow, including the agent-log artifact upload.
  Run 57 failed at job setup because `setup-uv` has no floating `v10` tag;
  the action is now pinned to v10.4.2. The run 58 artifact shows the daily
  training candidate was retained but not promoted (the active model scored
  better), and wind-direction data drift (PSI 0.93) is currently held by the
  24-hour retraining cooldown. If that drift persists after 31 December
  09:44 UTC, the next hourly run will create and consume a drift request
  with trigger provenance.

### Historical operational notes

Automatic daily training is verified by scheduled run 55 and the hourly
forecast by scheduled run 60. A genuine drift-triggered training run remains
to be observed. GitHub `schedule` events are best-effort and can be delayed or
dropped under platform load regardless of runner health; only three schedule
events fired on 30 December. Dropped hourly events do not create data gaps
because each run re-fetches the past 72 hours and deduplicates observations.
When genuine drift occurs, record the pending request and corresponding
completed training with its trigger provenance. The default report uses a
local template covering temperature, humidity, precipitation, rain probability,
AQI, UV and wind. The template runs locally without external API credentials. Optional OpenAI generation is available for alert commentary and reports. Live generation requires a configured key.
Verify model download and sample feature rows from the cloud environment.
Dashboard screenshots and workflow links are collected in
[submission evidence](submission_evidence/README.md). Keep credentials and
raw private logs out of Git.

The Open-Meteo comparison is prospective. A live capture succeeded locally, and scores require matured matched observations. Archive and recent forecast inputs have different time coverage. The comparison tool reports overlap explicitly.
