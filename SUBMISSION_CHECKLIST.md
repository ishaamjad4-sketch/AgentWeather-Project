# AgentWeather submission checklist

> For the latest results see [STATUS.md](STATUS.md). Dated notes below are history.

Deadline 10 January 2027.

## Verified locally on 27 December

- Saved model artifacts and validation scores exist for the hourly pipeline.
- An offline smoke run using saved historical inputs generated 24 hourly rows with no missing forecast values.
- Alert generation, fallback report generation and drift scoring completed in that smoke run.
- The offline core tests pass with `python -m unittest discover -s tests -v`.
- `python -m src.eda` generates per-metric coverage, distributions, hourly and monthly summaries, and plots in `data/eda/`.

The smoke run uses historical inputs. It does not verify live API ingestion, cloud services or scheduled execution. Wind-direction summaries in the EDA tables use ordinary arithmetic and should be interpreted with care because angles wrap at 360 degrees.

## Submission status

- [x] Run the live workflow. See [run 49](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52500365841).
- [x] Document chronological model comparisons, baseline scores and limitations
  in [MODEL_COMPARISON.md](MODEL_COMPARISON.md) and
  [BACKFILLED_EVALUATION_RESULTS.md](BACKFILLED_EVALUATION_RESULTS.md).
- [x] Document EDA and model explanations in [FINAL_PROJECT_REPORT.md](FINAL_PROJECT_REPORT.md).
- [x] Test drift-request handling and fallback reporting locally.
- [x] Verify Hopsworks feature-group and model-registry metadata in
  [run 45](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52494877460).
- [x] Verify the [public Streamlit dashboard](https://agentweather-gujranwala.streamlit.app/).
- [x] Document sources, imputation, model choices, issues and agent behavior
  in the final report.
- [x] Collect dashboard screenshots and link validation tables and workflow logs
  in [submission evidence](submission_evidence/README.md).
- [x] Verify automatic daily training: [scheduled run 55](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52723239627)
  completed daily training, managed cloud writes, and registry verification.
  GitHub started the 02:30 UTC cron event at 09:40 UTC due to scheduler load;
  daily training now uses off-peak `37 2 * * *` and hourly forecasts `23 * * * *`.
- [ ] Await verification of genuine drift-triggered cloud training. A stored
  pending request has four flagged events, but the historical completed
  record lacks trigger provenance. Runs 49, 54 and 56 each reported no new
  drift request and no pending request, so the earlier pending request was
  consumed before the provenance fix. The mechanism is covered by local
  tests; end-to-end cloud evidence awaits a natural drift event.
- [ ] Collect independently verified alert outcomes before reporting precision
  or recall. Existing alert and fallback tests verify execution only.

## Verification update — 29 December 2026

- [x] Local regression suite passed, 29 tests.
- [x] Cloud training and managed writes succeeded in
  [manual run 44](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52486395506).
- [x] Daily training schedule restored and later moved off-peak to `37 2 * * *` (02:37 UTC).
- [x] [Streamlit deployment](https://agentweather-gujranwala.streamlit.app/)
  displayed live forecast output, an air-quality alert and a briefing after
  waking from inactivity. The first displayed forecast hour was
  29 December, 15:00 PKT.
- [x] Observe a successful automatic daily training run: scheduled run 55
  (30 December) completed training, managed writes and registry verification.
- [ ] Observe a genuine drift-triggered cloud training run with trigger
  provenance in the completed record.
- [x] Refresh registry metadata from an authenticated environment in run 45.
- [x] Capture dashboard screenshots and link workflow logs in
  [submission evidence](submission_evidence/README.md).

## Verification update — 30 December 2026 (evening)

- [x] Confirmed the scheduled-run failure root cause from the
  [run 53](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52704935703)
  log: `TypeError: unsupported operand type(s) for -: 'str' and 'float'`
  in drift scoring, caused by restored ledger rows with string forecast
  values and mixed timestamp formats. Runs 51 and 52 failed identically.
  Run 50 failed separately on a transient Hopsworks writer job error
  (`JobExecutionException`), now covered by the managed-writer retries.
- [x] Verified the fix end to end:
  [manual run 56](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52772822818)
  on the fixed HEAD completed the previously failing step (forecast,
  air-quality alert, fallback report, drift check, managed cloud writes
  and sync). The drift check ignored 192 legacy invalid timestamps instead
  of crashing.
- [x] All 29 local regression tests pass on the fixed HEAD.
- [x] Confirmed GitHub scheduler drops most hourly cron events (only three
  schedule events fired on 30 December). Ingestion self-heals because every
  run re-fetches the past 72 hours and deduplicates observations; each run
  issues a fresh 24-hour forecast from the latest available hour.
- [x] Verified the updated workflow in
  [run 58](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52784760726):
  forecast, alert, drift check and managed writes succeeded, and the new
  agent-log artifact uploaded. `setup-uv` is pinned to v10.4.2 (run 57
  failed at job setup because no floating `v10` tag exists).
- [x] Confirmed from the run 58 artifact that wind-direction data drift is
  currently detected (PSI 0.93 > 0.25) but held by the 24-hour retraining
  cooldown after run 55's training. If it persists after 31 December
  09:44 UTC, the next hourly run will create and consume a drift request
  with trigger provenance — check the drift log and retraining record then.
- [x] Local template reporting is the default.
- [ ] Observe a scheduled hourly forecast run on the fixed HEAD (runs 56
  and 58 verified the same code path but were manually started).

Evaluation tables and limitations are documented in
[FINAL_PROJECT_REPORT.md](FINAL_PROJECT_REPORT.md),
[MODEL_COMPARISON.md](MODEL_COMPARISON.md) and
[BACKFILLED_EVALUATION_RESULTS.md](BACKFILLED_EVALUATION_RESULTS.md).

## Verification update — 31 December 2026

- [Scheduled run 52889388806](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52889388806)
  succeeded on commit `8523264`. Cloud restore, hourly forecast and agents,
  and log upload all completed. This run preceded the changes in this update.
- Wind-direction data drift now compares angles relative to the reference
  circular mean. A near-uniform reference uses north as the fixed origin.
  The earlier linear PSI of 0.93 should be reassessed with this method.
- Pending retraining requests retain their original trigger until consumed.
  The offline suite passes 31 tests, including circular rotation and pending
  request regression tests. A push-triggered test workflow is included.
- A genuine drift-triggered cloud training run and independently labelled
  alert outcomes remain unverified.

## Reporting verification

- [x] The forecast and cloud workflow succeeded in
  [run 62](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52944333068).
  The run reported no drift retraining request.
- [x] Local reporting is covered by automated tests. Use `verify-report`
  for a fresh forecast and local report check without external credentials.
  [Run 68](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52961952677)
  completed the local report verification in the cloud pipeline.
- [x] A simulated drift-to-training test checks the request, training handoff
  and recorded trigger provenance with cloud and training calls mocked.
  This establishes local behavior only.
- [ ] Observe genuine drift-triggered cloud training when drift crosses the
  threshold outside the cooldown. Independently labelled alert outcomes
  remain unavailable for measuring real-world precision or recall.

## Review follow-up

- [x] Implement optional language generation for alerts and reports with call logging and local fallback.
- [x] Add seasonal SARIMAX to daily candidate selection and SHAP exports for selected linear and forest models.
- [x] Add causal rate features, optional NASA POWER inputs and a standalone humidity rule.
- [x] Add matched provider-based alert quality assessment to workflow state and dashboard.
- [x] [Live LLM verification](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52975732247) succeeded on commit dfcf052. The strict check requires generated text and accepts local Qwen inference or a configured API provider.
- [x] [Forecast and agent cloud run](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/52976487095) completed on commit 8540d33.
- [x] Capture local live-weather dashboard, agent activity and SHAP evidence in [submission evidence](submission_evidence/README.md).
- [ ] Confirm the hosted dashboard is awake and current. Updated daily training remains unverified.
- [ ] Review independent hazard outcomes when labels become available.

## Verification update — 1 January 2027

- The latest inspected scheduled workflows on commit `6332c83` completed
  successfully, including [prospective AQI run 53128932535](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/53128932535).
- The dashboard's published AQI summary now contains 432 forecast rows,
  374 matched rows and six scored origin days from that run. Forecasts overlap
  and the reference is provider-modelled. See [scheduled AQI evaluation](PROSPECTIVE_AQI_CLOUD.md).
- Repeated runs now retain one forecast per model, origin, valid hour and metric.
  Standalone cache state includes the provider ledger, and completed standalone
  training records retain drift trigger provenance.
- The graph runs forecast, alert, drift and report in brief order. An isolated
  live smoke check completed twice with 24 forecast hours and 192 unique rows
  in each of the project and provider ledgers.
- Genuine drift-triggered cloud training, independent target-location hazard
  labels and a fresh hosted dashboard visual check remain unverified. Scheduled
  runs and a published summary do not establish those outcomes.
