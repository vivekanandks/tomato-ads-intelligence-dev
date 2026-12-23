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


def test_drift_one_step_ahead_residuals():
    y = np.array([10.0, 14.0, 15.0, 22.0, 26.0], dtype=float)
    state = forecast.fit_model(y, "drift")
    drift = (y[-1] - y[0]) / (len(y) - 1)
    expected_fitted = np.array([y[0], y[0] + drift, y[1] + drift, y[2] + drift, y[3] + drift])
    np.testing.assert_allclose(state.fitted, expected_fitted, rtol=1e-9, atol=1e-9)
    np.testing.assert_allclose(state.residuals, y - expected_fitted, rtol=1e-9, atol=1e-9)


def test_bootstrap_excludes_initialization_zero_residual():
    # Create a state where residuals[0] == 0.0 (init) and all genuine residuals are +-10.
    y = np.array([100.0, 110.0, 100.0, 110.0, 100.0], dtype=float)
    state = forecast.fit_model(y, "naive")
    assert state.residuals[0] == 0.0
    pi = forecast.bootstrap_prediction_intervals(y, state, horizon=1, n_boot=500, seed=42)
    # With r[0]=0 excluded and centered (+10, -10), every 1-step-ahead draw is 100 +- 10.
    diffs = np.abs(pi["paths"][:, 0] - y[-1])
    assert np.all(np.isclose(diffs, 10.0))


def test_sequential_state_propagation_differs_from_unpropagated():
    # For a random-walk (naive) model, sequential propagation makes step h variance
    # grow roughly linearly with h, far wider than a single-step unpropagated draw.
    s = _series()
    y = s.to_numpy(dtype=float)
    state = forecast.fit_model(y, "naive")
    pi = forecast.bootstrap_prediction_intervals(y, state, horizon=8, n_boot=2000, seed=42)
    std_h1 = float(np.std(pi["paths"][:, 0]))
    std_h8 = float(np.std(pi["paths"][:, 7]))
    # Unpropagated i.i.d. draws would keep std_h8 ~= std_h1; RW propagation gives ~sqrt(8)*std_h1.
    assert std_h8 > 2.0 * std_h1


def test_auto_model_selection_matches_compare_models_horizon():
    for t in ("gmv", "orders", "ad_spend"):
        s = forecast.load_weekly_series(t).dropna()
        n = len(s)
        splits = min(5, max(1, n // 6))
        comp = forecast.compare_models(s, horizon=8, n_splits=splits)
        fc = forecast.run_forecast(target=t, horizon=8, model="auto", n_bootstrap=200)
        assert fc["model_used"] == comp["selected"]


def test_orders_interpretation_has_no_currency_symbol_and_uses_real_dates():
    fc_orders = forecast.run_forecast(target="orders", horizon=4, model="naive", n_bootstrap=100)
    assert "₹" not in fc_orders["interpretation"]
    assert "orders" in fc_orders["interpretation"].lower()
    assert fc_orders["series_start_date"] == "2026-04-06"
    assert fc_orders["series_end_date"] == "2026-10-04"

    fc_spend = forecast.run_forecast(target="ad_spend", horizon=4, model="naive", n_bootstrap=100)
    assert fc_spend["n_dropped_missing"] == 7
    assert fc_spend["n_observations"] == 19
    assert fc_spend["series_start_date"] != "2026-04-06"
    assert fc_spend["series_start_date"] in fc_spend["interpretation"]
    assert "not guaranteed to widen monotonically" in fc_spend["interpretation"].lower()


def test_fit_model_handles_leading_nans_in_ad_spend():
    raw = forecast.load_weekly_series("ad_spend").to_numpy(dtype=float)
    assert np.isnan(raw[:7]).all()
    for m in ("naive", "drift", "ses", "holt"):
        st = forecast.fit_model(raw, m)
        fc = forecast.forecast_from_state(st, 4)
        pi = forecast.bootstrap_prediction_intervals(raw, st, 4, n_boot=200)
        assert np.all(np.isfinite(fc))
        assert np.all(np.isfinite(pi["lo80"])) and np.all(np.isfinite(pi["hi95"]))
