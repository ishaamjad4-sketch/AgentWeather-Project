# Options for extending AQI and UV history

The existing project contains 2,064 observed hours each for AQI and UV. The longer weather archive supports seasonal validation, but these two series still need a longer source to support year-round conclusions.

## AQI

The [CAMS global EAC4 reanalysis](https://atmosphere.copernicus.eu/ads-now-contains-20-year-cams-global-reanalysis-eac4-dataset) provides historical atmospheric composition. The [CAMS validation report](https://atmosphere.copernicus.eu/sites/default/files/publications/CAMS2_82_2023SC2_D82.4.2.1-2025_EAC4_2003-2024.pdf) covers 2003–2024. Check the available pollutants, units, temporal resolution and grid cell for Gujranwala before using it.

EAC4 is a reanalysis product. Derive US AQI only with a documented, consistent calculation matching the chosen pollutant averaging periods and breakpoints. Compare overlapping dates against the existing Open-Meteo series before combining sources. Label interpolated values and avoid scoring interpolated hours as measured observations.

[Open-Meteo's air-quality documentation](https://open-meteo.com/en/docs/air-quality-api) lists global forecast data from August 2022 and a separate European reanalysis. The European product does not cover Pakistan. Availability through the project’s current API request is limited by the actual returned data.

## UV

[TEMIS](https://temis.nl/uvradiation/product/index.php) provides global gridded clear-sky local-noon UV index and daily UV dose products. These can support a separate noon comparison after checking coverage. They do not supply equivalent hourly all-sky UV index labels for the current forecast task.

Continue saving hourly UV values from the existing pipeline. Investigate a compatible hourly archive before merging. Any reconstructed hourly UV series should be marked as estimated and kept separate from observed evaluation labels.

## Next steps

1. Obtain a small historical sample for the project coordinates and an overlapping period.
2. Check units, timestamps, missingness, spatial resolution and source terms.
3. Compare source overlap and document differences before retraining.
4. Rerun the rolling evaluation with a new time-based holdout when compatible data are available.

No external archive has been imported yet.
