# AgentWeather submission checklist

Deadline 10 January 2027.

## Verified locally on 27 December

- Saved model artifacts and validation scores exist for the hourly pipeline.
- An offline smoke run using saved historical inputs generated 24 hourly rows with no missing forecast values.
- Alert generation, fallback report generation and drift scoring completed in that smoke run.
- The offline core tests pass with `python -m unittest discover -s tests -v`.
- `python -m src.eda` generates per-metric coverage, distributions, hourly and monthly summaries, and plots in `data/eda/`.

The smoke run uses historical inputs. It does not verify live API ingestion, cloud services or scheduled execution. Wind-direction summaries in the EDA tables use ordinary arithmetic and should be interpreted with care because angles wrap at 360 degrees.

## Remaining evidence

- [ ] Run the live workflow and confirm forecast timestamps and all metrics.
- [ ] Compare statistical, classical ML and LSTM results against the naive baseline on a common time-based evaluation period. Record metric coverage and limitations.
- [ ] Review EDA plots and model explanations and describe findings in the report.
- [ ] Verify drift-triggered retraining and record alert quality and LLM fallback behavior.
- [ ] Verify Hopsworks feature storage and model registry in the project account.
- [ ] Verify a successful scheduled GitHub Actions run and a drift-triggered training run.
- [ ] Deploy the Streamlit dashboard and verify its public URL.
- [ ] Finish the report with sources, imputation, model choices, issues and fixes, and agent performance.
- [ ] Collect screenshots, validation tables and workflow logs for submission.
