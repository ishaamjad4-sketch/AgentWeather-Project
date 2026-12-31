"""Seasonal SARIMAX candidate for a 24-hour forecast.

For horizons 1 through 24 the seasonal lag is always observed at issuance.
The fitted seasonal AR coefficient and intercept yield the conditional mean.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class SeasonalCandidate:
    intercept: float
    seasonal_ar: float

    def predict(self, seasonal_lag):
        return self.intercept + self.seasonal_ar * np.asarray(seasonal_lag, dtype=float)


def fit_seasonal(series):
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    values = pd.to_numeric(series, errors="coerce").iloc[-24 * 30:].to_numpy(dtype=float)
    if np.isfinite(values).sum() < 48:
        raise ValueError("Insufficient seasonal history")
    fitted = SARIMAX(values, order=(0, 0, 0), seasonal_order=(1, 0, 0, 24),
                     trend="c", enforce_stationarity=True).fit(disp=False, maxiter=60)
    if not fitted.mle_retvals.get("converged", False):
        raise ValueError("Seasonal fit did not converge")
    params = dict(zip(fitted.param_names, fitted.params))
    intercept, seasonal_ar = float(params["intercept"]), float(params["ar.S.L24"])
    if not np.isfinite([intercept, seasonal_ar]).all():
        raise ValueError("Invalid seasonal fit")
    return SeasonalCandidate(intercept, seasonal_ar)
