## Current evidence

The [forecast Actions run](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52976487095)
completed forecast, agent processing, synchronization and drift-request processing
on commit 8540d33. The [strict live LLM verification](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52975732247)
succeeded on commit dfcf052. The public status does not identify the provider.

- [Actions run](screenshots/forecast-actions.png)
- [Local dashboard forecast](screenshots/local-forecast.png)
- [Local agent activity](screenshots/local-agent-activity.png)
- [Local SHAP explanations](screenshots/local-shap.png)

The local screenshots use a fresh local workflow and live weather inputs on
31 December 2026. The local workflow used the template because no provider
or local model was configured in that environment. The hosted Streamlit app
was asleep and its application view did not load after waking, so these
screenshots do not establish the hosted dashboard's current state.

The forecast run reported successful drift-request processing. This does
not establish a genuine drift-triggered training event. Independent hazard
labels remain unavailable. The separate strict LLM check proves generation
worked in its verification run, not that the forecast run used an LLM.

# Submission evidence

## Dashboard

Screenshots were captured from the [public dashboard](https://agentweather-gujranwala.streamlit.app/)
in Microsoft Edge on 29 December 2026. Browser tabs and the sidebar were
cropped out.

- [Live forecast](dashboard-forecast.png) shows the forecast summary.
- [Model evaluation](dashboard-evaluation.png) shows temperature errors across evaluation blocks. The final block was previously examined.
- [Agent activity](dashboard-activity.png) shows the archived workflow snapshot dated 21 December. It is historical evidence.

## Cloud workflow logs

- [Run 44](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52486395506)
  succeeded with manually requested cloud training.
- [Run 45](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52494877460)
  succeeded with the read-only registry check. Its verification step reported
  all three expected feature groups present and one registered model version
  in AgentWeatherGujranwala.
- [Run 42](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52431282499)
  was scheduled and failed on a compact timestamp in the drift check. The
  subsequent fix explicitly parses that format and has regression coverage.
- [Run 48](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52498582522)
  succeeded with a manually requested live forecast and cloud synchronization.
  The drift check reported no retraining request. It logged 192 invalid
  timestamps from legacy rows, which the subsequent ledger restoration fix
  recovers using the original field mapping.
- [Run 49](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52500365841)
  succeeded after that change. Its drift check reported no new retraining
  request and still logged 192 invalid timestamps. Scoring coverage needs
  further review.

## Verified scheduled training

- [Scheduled run 55](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52723239627)
  completed daily training, managed feature and record writes, and registry
  verification on 30 December 2026 (the 02:30 UTC cron event started at 09:40 UTC
  after a GitHub scheduler delay).

## Awaiting verification

- A genuine drift request linked to a completed cloud training run. The
  historical completed record has no trigger provenance.

## Local reporting and drift tests

The local regression suite checks the keyless report and a simulated drift
request through the training handoff. Cloud writes and training are mocked
in that test. A real cloud drift event remains unverified.

[Scheduled run 66](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52955190397)
completed successfully. The `verify-report` workflow mode checks a fresh
local report without external credentials.
[Run 68](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52961952677)
completed the cloud restore and local report verification successfully.

## Independent station comparison

[Station comparison](station-alert-validation.json) compares 2025 historical
provider values with NOAA Sialkot City observations. The station is near
Gujranwala and differs in location. Heat and humidity rule agreement can
be measured on matched hours. Cold and wind have no positive events in this
sample, so precision and recall are undefined. This retrospective comparison
does not measure issued forecast accuracy or validate AQI and UV alerts.

Reproduce with `python -m src.validate_station_alerts --history
data/air_backfill/training_features_air_backfill.csv`.
The [NOAA archive](https://www.ncei.noaa.gov/products/land-based-station/integrated-surface-database)
contains station observations. Future forecast validation needs timestamped
issued forecasts matched to independent observations for the target location.

Use **AgentWeather pipeline â†’ verify-cloud-evidence** to inspect stored
completed training records with drift trigger provenance. A zero count
leaves genuine drift-triggered training unconfirmed. The check only reads
cloud records.

## Source and forecast comparison

[Source overlap check](source-comparison.json) records the local archive and
recent-input overlap on 31 December. No matching hours were available in
this check, so the source difference is unmeasured. The archive has a
publication delay. The comparison command can score overlapping timestamps
when available.

The workflow now records Open-Meteo forecasts alongside project forecasts.
Use `python -m src.provider_benchmark` after observations mature. Comparisons
require the same issuance, valid hour, metric and model run. Provider
observations remain modelled estimates.


### Recent input consistency

The [recent comparison](source-comparison-recent.json) uses past hours from
the live weather forecast endpoint and the saved archive. It matched 240
hours for five weather fields with zero reported difference. This does not
validate accuracy against independent observations. AQI and UV were not
included in this weather-only check.


### Historical holdout

[Protocol v2 holdout results](holdout-v2.json) contain the local run's
selected families, final-block scores, naive comparisons and lead-specific
references. These scores precede deployment refitting and do not establish
prospective accuracy or cloud publication.
