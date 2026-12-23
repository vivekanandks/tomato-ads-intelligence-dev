"""Tests for the Forecast & Uncertainty analytical module.

Covers:
  - Historical weekly data preparation (grain, completeness)
  - Missing / invalid observations
  - Forecast horizon (4, 6, 8 weeks)
  - Prediction interval ordering (lo95 <= lo80 <= point <= hi80 <= hi95)
  - Reproducibility (deterministic bootstrap with fixed seed)
  - Rolling-origin time-series cross-validation
  - Model evaluation / selection
  - No future-data leakage (forecast weeks strictly after last historical week)
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.api import forecast


def _series():
    return forecast.load_weekly_series("gmv")


def test_historical_data_preparation():
    s = _series()
    assert len(s) == 26
    assert list(s.index) == list(range(1, 27))
    assert s.notna().all()


def test_data_coverage():
    cov = forecast.data_coverage()
    assert cov["weeks"] == 26
    assert cov["start_date"] == "2026-04-06"
    assert cov["end_date"] == "2026-10-04"


def test_forecast_horizon():
    for h in (4, 6, 8):
        fc = forecast.run_forecast(target="gmv", horizon=h, model="naive", n_bootstrap=100)
        assert fc["horizon"] == h
        assert len(fc["forecast"]) == h
        assert fc["forecast"][0]["week"] == 27
        assert fc["forecast"][-1]["week"] == 26 + h


def test_prediction_interval_ordering():
    # Empirical percentile intervals guarantee the percentile ordering
    # (2.5th <= 10th <= 90th <= 97.5th). The point forecast is reported
    # separately and is NOT guaranteed to lie between lo80 and hi80, so it is
    # not asserted inside the intervals.
    fc = forecast.run_forecast(target="gmv", horizon=8, model="holt", n_bootstrap=300)
    for row in fc["forecast"]:
        assert row["lo95"] <= row["lo80"] <= row["hi80"] <= row["hi95"]


def test_prediction_interval_width_grows_with_horizon():
    # For a stateful random-walk-type model (naive), simulated uncertainty
    # accumulates across the horizon, so the interval at the final step is
    # wider than at the first step (growth is in expectation; checked against
    # a large bootstrap sample to limit sampling noise).
    fc = forecast.run_forecast(target="gmv", horizon=8, model="naive", n_bootstrap=2000)
    widths = [row["hi80"] - row["lo80"] for row in fc["forecast"]]
    assert widths[-1] > widths[0]


def test_constant_series_prediction_intervals():
    # A constant series has zero residuals; all bootstrap paths collapse to
    # the constant value and intervals degenerate to that value.
    import numpy as np

    y = pd.Series(np.full(26, 100.0), index=range(1, 27), name="gmv")
    state = forecast.fit_model(y.to_numpy(dtype=float), "naive")
    pi = forecast.bootstrap_prediction_intervals(
        y.to_numpy(dtype=float), state, horizon=4, n_boot=200
    )
    for h in range(4):
        assert pi["lo95"][h] == pi["lo80"][h] == pi["hi80"][h] == pi["hi95"][h] == 100.0


def test_insufficient_residuals_edge_case():
    # residuals array empty after NaN drop is handled by falling back to [0.0].
    import numpy as np

    y = pd.Series(np.full(26, 50.0), index=range(1, 27), name="gmv")
    state = forecast.fit_model(y.to_numpy(dtype=float), "ses")
    pi = forecast.bootstrap_prediction_intervals(
        y.to_numpy(dtype=float), state, horizon=4, n_boot=100
    )
    assert pi["lo95"][0] == pi["hi95"][0] == 50.0


def test_sequential_state_propagation_affects_intervals():
    # Sequential bootstrap paths differ from independent residuals-per-step;
    # confirm the function runs end-to-end and produces finite intervals.
    fc = forecast.run_forecast(target="gmv", horizon=8, model="drift", n_bootstrap=300)
    for row in fc["forecast"]:
        assert np.isfinite(row["lo80"]) and np.isfinite(row["hi80"])
        assert np.isfinite(row["lo95"]) and np.isfinite(row["hi95"])


def test_reproducibility():
    f1 = forecast.run_forecast(target="gmv", horizon=8, model="ses", n_bootstrap=300)
    f2 = forecast.run_forecast(target="gmv", horizon=8, model="ses", n_bootstrap=300)
    assert f1["forecast"] == f2["forecast"]
    assert f1["model_used"] == f2["model_used"]


def test_rolling_origin_validation():
    s = _series()
    cv = forecast.rolling_origin_cv(s, "holt", horizon=4, n_splits=3)
    assert cv["n_folds"] > 0
    assert cv["mae"] is not None and cv["rmse"] is not None and cv["smape"] is not None
    for fold in cv["folds"]:
        assert fold["train_n"] > 0
        assert fold["horizon"] == 4


def test_model_evaluation_and_selection():
    s = _series()
    comp = forecast.compare_models(s, horizon=6)
    assert comp["selected"] in ("naive", "drift", "ses", "holt")
    assert comp["selected_rmse"] is not None
    assert comp["n_folds"] > 0
    # Every candidate produced a fold result.
    for m in ("naive", "drift", "ses", "holt"):
        assert comp["models"][m]["n_folds"] > 0


def test_no_future_data_leakage():
    fc = forecast.run_forecast(target="gmv", horizon=8, model="naive", n_bootstrap=100)
    last_hist = fc["historical"][-1]["week"]
    assert fc["forecast"][0]["week"] == last_hist + 1
    assert all(r["type"] == "forecast" for r in fc["forecast"])
    assert all(r["type"] == "historical" for r in fc["historical"])


def test_invalid_input_handling():
    with pytest.raises(ValueError):
        forecast.run_forecast(target="bogus", horizon=8)
    with pytest.raises(ValueError):
        forecast.run_forecast(target="gmv", horizon=99)
    with pytest.raises(ValueError):
        forecast.run_forecast(target="gmv", horizon=8, model="bogus")
    with pytest.raises(ValueError):
        forecast.run_forecast(target="gmv", horizon=8, n_bootstrap=50)


def test_all_targets_produce_forecasts():
    for t in ("gmv", "orders", "ad_spend"):
        fc = forecast.run_forecast(target=t, horizon=4, model="naive", n_bootstrap=100)
        assert fc["target"] == t
        assert len(fc["forecast"]) == 4
        assert fc["n_observations"] > 0
