# AgentWeather

AgentWeather forecasts hourly weather and air quality for Gujranwala, Pakistan. It combines historical data, local models, a LangGraph workflow and a Streamlit dashboard.

See [Current status](STATUS.md) for the latest results.
See [Project report](PROJECT_REPORT.md) for evaluation findings, agent limitations and submission evidence.
See [Validation status](VALIDATION_STATUS.md) for cloud drift, independent
station backtesting and hosted dashboard verification.
See [Local PM2.5 validation](OPENAQ_VALIDATION.md) for OpenAQ setup and coverage.

## What is implemented

- Hourly forecasts for temperature, humidity, precipitation, rain probability, US AQI, UV, wind speed and wind direction for the next 24 hours.
- A 24-hour seasonal naive baseline, Ridge, Random Forest and seasonal SARIMAX candidates, and logistic and Random Forest rain classifiers. The hourly trainer selects models using chronological validation and records scores by lead hour.
- A separate fixed-horizon comparison script. An optional PyTorch LSTM candidate can run on CPU or CUDA.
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

## Reporting, explanations and secondary data

The four LangGraph nodes run forecast, alert, drift and report processing.
Alert thresholds remain deterministic. Language generation supplies
commentary for triggered alerts and a daily weather briefing. The local
template is used when generation is disabled or fails.

Generation tries Gemini, Kimi, then OpenAI using available keys. Set
`GEMINI_API_KEY`, `KIMI_API_KEY` or `OPENAI_API_KEY` in your untracked
environment. Set `AGENTWEATHER_LLM_ENABLED=0` to disable external generation.
Provider models can be configured with `GEMINI_MODEL`, `KIMI_MODEL` and
`OPENAI_MODEL`. For GitHub Actions, add the corresponding repository secrets
and run **AgentWeather pipeline → verify-llm**. The agent log records the
provider, prompt, response, latency and status for each attempted call.
Forecast summaries are sent to the configured providers. GitHub Actions also
prepares a CPU-based Qwen 2.5 0.5B model with llama.cpp as a local fallback.
It downloads a public model and caches the runtime and weights. Local
inference needs no API key. Templates remain available if all attempts fail.
For local development, set LOCAL_LLM_PYTHON to a Python environment with
llama-cpp-python installed and LOCAL_LLM_MODEL to a compatible GGUF file.

The daily trainer evaluates seasonal SARIMAX on the same held-out rows as
the other candidates. Direction uses circular models and excludes the
seasonal SARIMAX candidate. Rate-of-change features use past one- and
three-hour differences, with circular differences for wind direction.

Training exports SHAP contributions for selected Ridge, logistic and forest
models into the run directory. The Explanations tab shows aggregate and
individual contributions when available. A seasonal or naive selection has
no SHAP plot. Logistic contributions use log odds and wind explanations use
the sine component. To regenerate an export, run

~~~powershell
python -m src.explain_shap --run-dir data/hourly_models/runs/RUN_ID --data data/training_features.csv
~~~

The optional NASA POWER feed adds seven-day-lagged temperature, humidity,
precipitation and wind inputs. Set `AGENTWEATHER_POWER_ENABLED=1` for both
training and inference. Backfilling the full historical range makes multiple
public API requests and may take time. For an existing local history, run

~~~powershell
python -m src.power_features --data data/training_features.csv
python -m src.hourly_models train
~~~

The cloud daily refresh also augments history when enabled. Check the
Hopsworks feature-group schema before enabling new columns on an existing
deployment. If POWER is unavailable during inference, missing secondary
features are imputed. Source data are gridded estimates and may differ from
local observations. See [NASA POWER hourly API](https://power.larc.nasa.gov/docs/services/api/temporal/hourly/).

Hourly alert evaluation compares rule triggers against matched provider
values and reports confusion counts, precision, recall and F1 where defined.
It appears in Agent activity after a workflow run. Independent hazard labels
are needed to establish real-world alert quality.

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
The project and provider ledgers are cached together. Repeated forecasts for
the same model and origin retain the first recorded prediction.
After cache eviction, a new run seeds from the repository and prior local
ledger history is unavailable. The deployed dashboard continues using its
bundled model until a new bundle is published. Standalone operation does not
create a Hopsworks feature store or model registry.

Install the optional dependencies with `python -m pip install -r requirements-cloud.txt`. The cloud runner supports bootstrap, restore, sync, train and train-if-requested actions. Bootstrap creates feature data and publishes model artifacts to the configured Hopsworks project. Configure HOPSWORKS_API_KEY and HOPSWORKS_PROJECT in your environment before running it.

For GitHub Actions, configure the HOPSWORKS_API_KEY secret and HOPSWORKS_PROJECT and AGENTWEATHER_CLOUD_ENABLED=true repository variables. Run the AgentWeather pipeline manually in bootstrap mode first. Hourly forecasts and daily training are scheduled afterward. Keep credentials out of tracked files.

For Streamlit deployment, use dashboard/app.py as the entry point and configure the Hopsworks environment values in the hosting service. See [SUBMISSION_CHECKLIST.md](SUBMISSION_CHECKLIST.md) for evidence and remaining items.

Reports use a local template.
Dispatch the AgentWeather pipeline with `verify-report` to check a fresh
24-hour local report. The template includes weather, air quality, UV, wind
direction and alerts. Local report generation is logged as `local_template`.

## Data and limitations

- [Open-Meteo](https://open-meteo.com/) supplies historical and recent weather and air-quality inputs. Reanalysis is modelled data and may differ from station measurements.
- [OpenWeather](https://openweathermap.org/api) supports the older live collection path.
- [AirNow](https://www.airnow.gov/aqi/aqi-basics/) and [WHO](https://www.who.int/News-Room/Questions-and-Answers/Item/Radiation-the-Ultraviolet-(Uv)-Index) provide AQI and UV background.
- Drift thresholds are initial heuristics. Seasonal changes can trigger alerts. Review them against accumulated observations.
- Review provider terms and usage limits before enabling scheduled collection.

## Evaluation and data-source checks

New training reserves a final 20% block for testing and uses a separate 15% validation block for selection. Both boundaries use a 24-hour purge. The seasonal candidate predicts the intercept plus a fitted coefficient times the 24-hour lag. Data shifts are informational and retraining requires sustained matched forecast error.

The workflow records Open-Meteo forecasts alongside project forecasts. Once observations mature, run `python -m src.provider_benchmark` for matched comparisons. Run `python -m src.compare_data_sources` to measure overlapping archive and live inputs. Zero overlap cannot establish source agreement.
