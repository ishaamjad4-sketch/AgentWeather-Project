# Validation status

> For the latest results see [STATUS.md](STATUS.md). Dated notes below are history.

## Cloud drift

[Cloud verification run 53130567501](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/53130567501)
found zero completed drift-triggered training records with provenance.
The recent scheduled forecast runs reported no retraining request.
A daily cloud training run succeeded, but its trigger was scheduled training.

The cloud handoff now skips training when the request file is absent.
The optional **verify-drift-replay** workflow mode injects a synthetic error
into an isolated copy of real cloud history, runs drift detection and trains
a candidate on that history. It does not publish the candidate or modify
production cloud records. A successful replay verifies the handoff under
cloud execution. A genuine production trigger still requires observed
forecast error to cross the configured threshold.

[Replay run 53131323082](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/53131323082)
completed successfully. Its synthetic temperature error triggered training
and produced a candidate using real cloud history. The production registry
was unchanged. This is a controlled replay, not a genuine drift event.

## Independent station backtest

[Station forecast backtest](submission_evidence/station-forecast-backtest.json)
compares a historical Ridge model and the 24-hour naive baseline with
independent NOAA Sialkot City observations for 2025. Training labels end
before 2025. Origins occur every six hours and their 24-hour forecasts
overlap. Sialkot is a different location from Gujranwala.

Ridge heat precision was 0.699 and recall 0.489. Humidity precision was
0.552 and recall 0.336. The naive baseline scored 0.715 and 0.536 for heat,
and 0.497 and 0.445 for humidity. Cold and wind had no positive events
in the matched sample, so precision and recall were undefined.

This is a retrospective model experiment using historical provider inputs.
It does not validate the deployed model's issued forecasts or AQI, UV and
rain alerts. The recent Sialkot archive requests for 2026 and 2027 returned
404 and the recent NOAA service query returned no rows. Independent
target-location observations are still needed for prospective validation.

Reproduce with

```powershell
python -m src.validate_station_forecasts --year 2025 --output submission_evidence/station-forecast-backtest.json
```

## Hosted dashboard

The [hosted dashboard](https://agentweather-gujranwala.streamlit.app/) was
woken from inactivity and rendered live 24-hour forecast charts, alerts,
the weather briefing, agent activity and the published prospective AQI
summary. The agent activity view showed an archived workflow snapshot
without a recorded completion time.

## Fresh evidence check (2 January 2027)

Forecast-mode run #97 completed cloud-state restore, hourly forecast
generation and record sync. Its METAR and local PM2.5 validation
steps were skipped because the selected mode was `forecast`. This establishes
that the core forecast path ran; a later restore/validation run should confirm
that the cloud snapshot is valid.

The hosted dashboard was woken and checked again. It rendered the live
24-hour Gujranwala forecast, showing a first forecast hour of 17:00 PKT,
US AQI 185 and a 24-hour forecast maximum of 187. This is a freshness and
rendering check, not independent AQI accuracy evidence.

Dedicated [OpenAQ workflow run #98](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/53290059387)
was dispatched. Its PM2.5 validation step failed and the run had not produced
a result artifact at the last check, so no AQI forecast score can be read from
that run. The recent Gujranwala archive check found no daily files from
26 December through 2 January; the older 15-hour sample remains insufficient.

The Barki, Lahore OpenAQ archive ([location 4515157](https://explore.openaq.org/locations/4515157),
sensor 13137726) returned 119 raw rows in the same seven-day window. Running
the project validator against those independent observations extracted 80
usable PM2.5 reference hours; its latest archived observation was 29 December
2026 19:00 UTC. That is enough observation coverage to attempt a regional
comparison, not to claim Gujranwala accuracy. The coverage-only run used an
empty local forecast ledger, so it correctly returned zero matched pairs and
no score. The new `verify-openaq-lahore` mode explicitly labels that scope and
loads the issued ledger from Hopsworks. If that run cannot produce matched
pairs, report `not validated: insufficient matched observations`. Do not use
Open-Meteo air data as the independent check.

The dedicated METAR validation has not been confirmed as run. The next check
is `verify-issued-alerts` against the cloud ledger. If ledger access blocks
it, validate against an exported ledger artifact and document METAR station
distance and matched coverage.

Natural drift remains unobserved. The successful synthetic replay is
pipeline evidence only. Continue collecting at least 168 matched
forecast/observation hours and wait for a real error threshold crossing;
until then, report natural drift-triggered training as pending.
