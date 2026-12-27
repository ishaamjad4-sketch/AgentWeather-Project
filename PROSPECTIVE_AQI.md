# Prospective AQI evaluation

The candidate is evaluated using forecasts issued before their valid times. The evaluator records LSTM, persistence and 24-hour seasonal naive forecasts, then stores the first available provider-modelled AQI value retrieved at least two hours after each valid hour. Hourly forecasts overlap, so the number of pairs exceeds the number of independent days.

## Running

From the project folder, use the existing environment:

```powershell
.\.venv\Scripts\python.exe -B -m src.aqi_prospective record --powershell-fetch
.\.venv\Scripts\python.exe -B -m src.aqi_prospective status
```

The PowerShell fetch option uses the public Open-Meteo endpoints when Python cannot resolve them. `data/aqi_prospective/` contains the SQLite ledger, scores, matched pairs and logs.

A local background runner was started with `python -B -m src.aqi_prospective_loop`. It attempts collection hourly for 21 days from its initial start. The computer must stay on and connected. The runner does not automatically restart after a reboot. Restart it if needed using the same command from the project folder. The initially registered Windows task was disabled after it remained queued, to avoid duplicate collection.

Review `runner.log` and `activity.log` for failures. After at least 14 days of scored origins, review RMSE, MAE and R² by lead against both baselines. This is an initial prospective check. The reference values are modelled provider estimates and independent station validation remains desirable. The live model registry is unchanged.
