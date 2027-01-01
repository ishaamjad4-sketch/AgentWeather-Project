# AgentWeather completion plan

> For the latest results see [STATUS.md](STATUS.md). Dated notes below are history.

## Requirements and current evidence

The internship brief requires a 24-hour forecast for AQI, temperature,
precipitation and rain probability, humidity, UV, and wind speed and direction.
The project targets Gujranwala. The existing code includes hourly forecasting,
historical backfill, chronological model comparisons, a four-node LangGraph
workflow, drift checks, and a Streamlit dashboard.

| Requirement | Implementation | Evidence still needed |
| --- | --- | --- |
| Hourly ingestion, alignment, imputation and features | `src/historical_backfill.py`, `src/hourly_models.py` | Successful scheduled ingestion and documented missing-value coverage |
| Historical targets | `build_training_frame` | Confirm newest 24 hours have no training labels |
| Statistical, classical and deep models | `src/compare_families.py`, `src/train_lstm.py`, `src/rolling_evaluation.py` | RMSE, MAE and R² per metric on common time splits, with a 24-hour naive baseline |
| Registry promotion | `src/hourly_models.py`, `src/cloud_runner.py` | Verify validation-based promotion in the project account |
| Forecast, alert, report and drift agents | `workflow.py`, `agents/` | Live workflow output, alert review, drift and fallback evidence |
| Feature Store and logs | `src/cloud_runner.py` | Bootstrap and confirm all three groups and a registered model |
| Scheduled automation | `.github/workflows/agentweather.yml` | Successful hourly, daily and drift-requested runs |
| EDA and explainability | `src/eda.py`, `src/explain_models.py` | Review charts and describe findings and limitations |
| Public dashboard | `dashboard/app.py` | Hosted URL and screenshots |
| Final report | Existing evaluation notes and this plan | Sources, imputation, model choices, fixes and agent performance |

## Execution order

1. Install the cloud dependencies with `uv pip install -r requirements-cloud.txt`.
   Set `HOPSWORKS_API_KEY` and `HOPSWORKS_PROJECT` in the environment using
   your local secret management method. Never commit their values.
2. Run `python -m src.cloud_status`. Exit code 0 means the expected groups and
   at least one model version exist. Code 1 means bootstrap is needed. Code 2
   means the check could not complete. This checks registry metadata only.
3. When ready to write cloud data, run
   `python -m src.cloud_runner bootstrap`. This creates or upserts history,
   live features and records, and may publish a model. Review the output and
   rerun the status check. Verify actual rows and model downloads separately.
4. Configure the GitHub Actions secret `HOPSWORKS_API_KEY` and variables
   `HOPSWORKS_PROJECT` and `AGENTWEATHER_CLOUD_ENABLED=true`. Run the
   forecast workflow manually, then inspect scheduled forecast and daily
   training runs. Confirm a drift request triggers training and is logged.
5. Deploy `dashboard/app.py` on the chosen free host with the same cloud
   configuration in its secret settings. Verify the public page, saved-data
   fallback, forecast charts and workflow history.
6. Collect screenshots, run logs and evaluation tables. Review prospective
   AQI evidence as it matures. Provider-modelled reference values are not
   independent station measurements. Submit available evidence with its
   limitations by the deadline.

## Reporting notes

Document source priorities, timestamp alignment, missing-value flags and
causal imputation. Report circular wind-direction errors and use Brier score
for rain probability alongside the brief's regression metrics where applicable.
Record model validation and holdout dates, missing-label coverage and baseline
scores. Explain that project alert thresholds are heuristic and require
official advisories for safety decisions. Report LLM fallback frequency and
latency, drift scores and actions, and examples of reviewed alerts.
