# AgentWeather

AgentWeather forecasts hourly weather and air quality for Gujranwala, Pakistan. It combines historical data, local models, a LangGraph workflow and a Streamlit dashboard.

See [Project report](PROJECT_REPORT.md) for evaluation findings, agent limitations and submission evidence.

## What is implemented

- Hourly forecasts for temperature, humidity, precipitation, rain probability, US AQI, UV, wind speed and wind direction for the next 24 hours.
- A 24-hour seasonal naive baseline, Ridge and Random Forest regressors, and logistic and Random Forest rain classifiers. The hourly trainer selects models using chronological validation and records scores by lead hour.
- A separate SARIMAX and fixed-horizon comparison script. An optional PyTorch LSTM candidate can run on CPU or CUDA.
- Forecast, alert, report and drift nodes. Alerts are project heuristics and should not be treated as official warnings.
- Local model versions, forecast and observation records, drift checks, logs, feature importance and dashboard exploration.
- Optional Hopsworks storage and model registry integration, and scheduled GitHub Actions workflows.

## Local setup on Windows

Open PowerShell in the project folder. For a new environment, run

~~~powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
~~~

If you already have a working .venv or .env, keep it. Set the location and timezone in .env. OpenWeather is used by the older live collection command when its API key is supplied. The hourly modeling pipeline uses Open-Meteo.

## Build and run

~~~powershell
python -m src.historical_backfill
python -m src.hourly_models train
python workflow.py
streamlit run dashboard/app.py
~~~

The backfill can take time. It uses weather reanalysis and recent air-quality and UV data. Older air-quality and UV labels may be missing. Local outputs live in data/ and are excluded from Git. The workflow requires a trained active model and an internet connection for recent inputs.

To generate a forecast directly, run

~~~powershell
python -m src.hourly_models forecast
~~~

The fixed-horizon comparison is available through `python -m src.train_models`. The hourly trainer retains a candidate run and only promotes it over an existing run when the comparable validation score improves. Model comparisons use a shared chronological validation period within a run. Check the per-metric and per-lead scores before relying on a forecast.

## Optional GPU experiment

~~~powershell
python -m pip install -r requirements-deep.txt
python -m src.train_lstm --device auto
~~~

Use `--device cuda` to require a compatible CUDA GPU. Install a PyTorch build compatible with your GPU environment. LSTM outputs and held-out scores are saved under data/lstm_runs/. This experiment is separate from the active hourly model and is not automatically deployed.

## Cloud and scheduling

The scheduled workflow also supports standalone operation when the cloud
enablement variable is unset. It seeds the model from
`dashboard/model_registry` and history from the saved air backfill, then runs
the forecast and agents hourly. Daily training and pending drift requests
refresh the local model state. GitHub Actions cache carries state between runs.
Use the workflow's manual bootstrap mode to initialize it immediately.

Standalone state is subject to cache eviction. Download workflow artifacts for
evidence and keep a separate backup of model and ledger state when needed.
After cache eviction, a new run seeds from the repository and prior local
ledger history is unavailable. The deployed dashboard continues using its
bundled model until a new bundle is published. Standalone operation does not
create a Hopsworks feature store or model registry.

Install the optional dependencies with `python -m pip install -r requirements-cloud.txt`. The cloud runner supports bootstrap, restore, sync, train and train-if-requested actions. Bootstrap creates feature data and publishes model artifacts to the configured Hopsworks project. Configure HOPSWORKS_API_KEY and HOPSWORKS_PROJECT in your environment before running it.

For GitHub Actions, configure the HOPSWORKS_API_KEY secret and HOPSWORKS_PROJECT and AGENTWEATHER_CLOUD_ENABLED=true repository variables. Run the AgentWeather pipeline manually in bootstrap mode first. Hourly forecasts and daily training are scheduled afterward. Optional OpenAI reporting uses the OPENAI_API_KEY secret. OPENAI_MODEL defaults to gpt-5-mini and can be overridden with a repository variable. Keep credentials out of tracked files.

For Streamlit deployment, use dashboard/app.py as the entry point and configure the Hopsworks environment values in the hosting service. See [SUBMISSION_CHECKLIST.md](SUBMISSION_CHECKLIST.md) for evidence and remaining items.

Reports use a local template by default and need no OpenAI key or credits.
Dispatch the AgentWeather pipeline with `verify-report` to check a fresh
24-hour local report. The template includes weather, air quality, UV, wind
direction and alerts. Local report generation is logged as `local_template`.

For optional OpenAI generation, set `AGENTWEATHER_OPENAI_REPORTS=1` and
configure `OPENAI_API_KEY`. Dispatch `verify-openai` to require a successful
API response. Normal runs fall back to the local template if the API fails.

## Data and limitations

- [Open-Meteo](https://open-meteo.com/) supplies historical and recent weather and air-quality inputs. Reanalysis is modelled data and may differ from station measurements.
- [OpenWeather](https://openweathermap.org/api) supports the older live collection path.
- [AirNow](https://www.airnow.gov/aqi/aqi-basics/) and [WHO](https://www.who.int/News-Room/Questions-and-Answers/Item/Radiation-the-Ultraviolet-(Uv)-Index) provide AQI and UV background.
- Drift thresholds are initial heuristics. Seasonal changes can trigger alerts. Review them against accumulated observations.
- Review provider terms and usage limits before enabling scheduled collection.
