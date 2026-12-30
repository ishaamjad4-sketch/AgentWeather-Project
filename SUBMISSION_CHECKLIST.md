# AgentWeather submission checklist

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
  record lacks trigger provenance. Run 49 reported no new drift request.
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
- [ ] Observe a successful automatic daily training run and a genuine
  drift-triggered cloud training run.
- [x] Refresh registry metadata from an authenticated environment in run 45.
- [x] Capture dashboard screenshots and link workflow logs in
  [submission evidence](submission_evidence/README.md).

Evaluation tables and limitations are documented in
[FINAL_PROJECT_REPORT.md](FINAL_PROJECT_REPORT.md),
[MODEL_COMPARISON.md](MODEL_COMPARISON.md) and
[BACKFILLED_EVALUATION_RESULTS.md](BACKFILLED_EVALUATION_RESULTS.md).
