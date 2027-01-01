# Scheduled AQI evaluation

The `Prospective AQI evaluation` GitHub Actions workflow records forecasts at 17 minutes past each hour. It restores the previous SQLite ledger from the Actions cache, scores matured hours, saves the updated ledger and uploads a 30-day snapshot artifact. The first run starts a separate cloud ledger. The existing local ledger remains on the computer.

The workflow also runs when its file is pushed to `main` or when started manually from the Actions tab. GitHub may delay scheduled runs. The workflow needs Actions enabled and uses hosted runner minutes according to the repository plan.

## Check and recover

Open the workflow in the repository's Actions tab. A successful run includes an `aqi-prospective-*` artifact with the database, scores and status. Inspect `status.json` for matched hours and scored origin days. Overlapping hourly predictions are not independent days.

The Actions cache can be evicted. A scheduled run without a cache stops to avoid silently discarding history. Download the most recent artifact before recovery. Keep that database as a backup. A manual run without a restored cache initializes a new ledger, so preserve prior snapshots for later reconciliation.

The live forecasting registry remains unchanged. Review a fresh collection period before promoting the candidate.

## Updating the dashboard summary

The dashboard reads the compact summary in `dashboard/aqi_evidence` when present.
The full ledger remains in the Actions artifact. The repository's Actions runner
could not publish commits (HTTP 403), so summary publication is currently manual.

Download and extract the latest successful `aqi-prospective-*` artifact, then run
the following from the project root, replacing the source path with its extracted folder.

```powershell
python -m src.publish_aqi_snapshot --source "path-to-extracted-artifact" --destination dashboard/aqi_evidence --origin "GitHub Actions"
```

Commit and push the two files in `dashboard/aqi_evidence` to update Streamlit.
The displayed publication time is the export time. Forecast hours may be recorded
before any hours have matured for scoring.

The summary published from [run 53128932535](https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/runs/53128932535)
contains 432 forecast rows, 374 matched rows and six scored origin days.
The overall residual LSTM RMSE is 10.82, compared with 23.53 for persistence
and 39.07 for the 24-hour naive baseline. These are overlapping forecasts
against provider-modelled AQI. They do not establish independent station accuracy
or long-term performance. Refresh the summary from a newer artifact as the
collection grows.
