# Local PM2.5 validation

The validator compares previously issued US AQI forecasts with a PM2.5-derived
index from the University of Punjab Gujranwala OpenAQ station
([location 4855550](https://explore.openaq.org/locations/4855550),
sensor 13426452). The station is approximately 4 km from the forecast point.
This is a local pollutant-specific proxy. The full US AQI may be driven by
other pollutants, and low-cost sensor measurements have their own uncertainty.

Run locally with an existing forecast ledger

```powershell
python -m src.openaq_validation --ledger data/forecast_ledger.csv --days 7
```

The default source is the [public OpenAQ archive](https://docs.openaq.org/aws/about).
No key is needed. If `OPENAQ_API_KEY` is set, the validator uses the
[hourly API](https://docs.openaq.org/api/operations/sensor_hourly_measurements_aggregated_get_hourly_v3_sensors__sensors_id__measurements_hourly_get)
instead. Add the key as a GitHub Actions secret named `OPENAQ_API_KEY` to
enable the live API in scheduled runs. Never put the key in a tracked file.
Use **AgentWeather pipeline → verify-openaq** to load the cloud ledger and
evaluate the last 30 days. Scheduled forecast runs evaluate the last seven days.
The resulting JSON is included in the workflow artifact when available.

The validator uses the preceding 24 hours of measurements, requiring at least
18 distinct hourly values. It applies the [US EPA PM2.5 breakpoints](https://document.airnow.gov/technical-assistance-document-for-the-reporting-of-daily-air-quailty.pdf)
and matches only forecasts issued before the valid hour. RMSE, MAE and
threshold-based precision and recall are reported when matched hours exist.
Overlapping forecasts are correlated. Undefined precision or recall is null.

## Current coverage

The public archive check found 15 PM2.5 hours across the December 1–2, 2026
station files. No 24-hour window met the 18-hour coverage requirement.
The recent two-day archive check returned zero rows. An API key may provide
newer data, but station coverage must still be checked. No independent AQI
accuracy score has been established from these checks.

## Regional Lahore fallback checked 2 January 2027

The public archive for [Barki, Lahore](https://explore.openaq.org/locations/4515157)
(location 4515157, PM2.5 sensor 13137726) returned 119 raw rows over the
seven-day check window. This validator extracted 80 usable PM2.5 reference
hours under its preceding-24-hour window with at least 18 observations. The
latest archived observation was 29 December 2026 19:00 UTC; the archive had
no daily file for 30 December through 2 January at check time. This supports
a possible regional Lahore comparison, not Gujranwala accuracy.

Use the dedicated workflow mode **verify-openaq-lahore**, or locally run

```powershell
python -m src.openaq_validation --ledger data/forecast_ledger.csv --days 30 --station barki-lahore
```

No forecast/observation score is claimed until issued forecast hours from the
cloud ledger match those Lahore reference hours. If the ledger read or the
OpenAQ request fails, report `not validated: insufficient matched observations`
and keep the station scope explicitly regional. Do not use Open-Meteo air
quality values as the independent reference.
