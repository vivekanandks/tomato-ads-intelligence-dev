"""Forecast & Uncertainty analytical module — Tomato Ads Intelligence.

Time-series forecasting of weekly business performance with quantified
uncertainty (prediction intervals) and rolling-origin validation.

Design principles (documented in docs/DECISIONS.md):
  * Historical weekly data is built from the validated mart_daily_metrics x
    int_dates analytical mart: 26 weekly observations (6 Apr – 4 Oct 2026).
  * Only ~6 months of weekly data are available, which is too short for
    reliable seasonal estimation. Seasonal ETS / SARIMA are therefore NOT used.
    Simpler, interpretable models are compared: Naive (random walk), Drift,
    Simple Exponential Smoothing (SES) and Holt's linear trend.
  * Model selection is by rolling-origin time-series cross-validation on MAE /
    RMSE / sMAPE, with interpretability as tie-breaker — never automatically
    the most complex model.
  * Prediction intervals (80% and 95%) are computed by a residual bootstrap
    (empirical in-sample residuals resampled with replacement), a defensible
    non-parametric method. Prediction intervals are explicitly distinguished
    from confidence intervals.
  * Forecasts are descriptive extrapolations, NOT causal estimates.
  * All database access is read-only DuckDB. Analytics run in Python
    (pandas/numpy); no scipy/statsmodels dependency is introduced.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd

from app.api.ai_analyst import get_db_path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

VALID_TARGETS = ("gmv", "orders", "ad_spend")
VALID_MODELS = ("auto", "naive", "drift", "ses", "holt")
VALID_HORIZONS = (4, 6, 8)
RANDOM_SEED = 42

TARGET_LABELS = {
    "gmv": "Delivered GMV",
    "orders": "Delivered Orders",
    "ad_spend": "Boost Ad Spend",
}
TARGET_COLUMN = {
    "gmv": "gmv",
    "orders": "delivered_orders",
    "ad_spend": "ad_spend",
}


# ---------------------------------------------------------------------------
# Data access (read-only DuckDB)
# ---------------------------------------------------------------------------
def load_weekly_series(target: str = "gmv", city: str | None = None) -> pd.Series:
    """Return a weekly series (project week 1..26) for the requested target.

    Index: project_week_number (int). Values are the weekly aggregate.
    """
    if target not in VALID_TARGETS:
        raise ValueError(f"target must be one of {VALID_TARGETS}.")
    col = TARGET_COLUMN[target]
    city_clause = ""
    params: list[Any] = []
    if city:
        city_clause = "WHERE mdm.city = ?"
        params = [city]
    con = duckdb.connect(str(get_db_path()), read_only=True)
    try:
        df = con.execute(
            f"""
            SELECT
                d.project_week_number AS week,
                SUM(mdm.{col}) AS value
            FROM mart_daily_metrics mdm
            JOIN int_dates d ON mdm.date = d.date
            {city_clause}
            GROUP BY d.project_week_number
            ORDER BY d.project_week_number
            """,
            params,
        ).fetchdf()
    finally:
        con.close()
    if df.empty:
        return pd.Series(dtype=float, name=target)
    s = pd.Series(df["value"].to_numpy(dtype=float), index=df["week"].astype(int), name=target)
    return s.sort_index()


def data_coverage() -> dict[str, Any]:
    con = duckdb.connect(str(get_db_path()), read_only=True)
    try:
        row = con.execute(
            """
            SELECT COUNT(DISTINCT d.project_week_number) AS weeks,
                   MIN(d.date) AS start_date,
                   MAX(d.date) AS end_date
            FROM mart_daily_metrics mdm JOIN int_dates d ON mdm.date = d.date
            """
        ).fetchone()
        cities = [r[0] for r in con.execute(
            "SELECT DISTINCT city FROM mart_daily_metrics ORDER BY 1"
        ).fetchall()]
    finally:
        con.close()
    return {
        "weeks": int(row[0]) if row else 0,
        "start_date": str(row[1]) if row else None,
        "end_date": str(row[2]) if row else None,
        "cities": cities,
    }


# ---------------------------------------------------------------------------
# Exponential smoothing models (numpy only)
# ---------------------------------------------------------------------------
@dataclass
class _FitState:
    model: str
    fitted: np.ndarray  # in-sample one-step-ahead fitted values (len T)
    residuals: np.ndarray  # y - fitted (len T)
    level: float
    trend: float
    sse: float
    params: dict[str, float]


def _series_date_bounds(start_week: int, end_week: int) -> tuple[str | None, str | None]:
    """Return ISO start/end dates for a project week range from int_dates."""
    con = duckdb.connect(str(get_db_path()), read_only=True)
    try:
        row = con.execute(
            """
            SELECT MIN(date), MAX(date)
            FROM int_dates
            WHERE project_week_number BETWEEN ? AND ?
            """,
            [int(start_week), int(end_week)],
        ).fetchone()
    finally:
        con.close()
    if not row or row[0] is None or row[1] is None:
        return None, None
    return str(row[0]), str(row[1])


def _ses_fit(y: np.ndarray) -> _FitState:
    """Simple Exponential Smoothing. Grid-search alpha to minimize in-sample SSE."""
    n = len(y)
    best = None
    for alpha in np.arange(0.05, 0.96, 0.05):
        # One-step-ahead SSE (fitted_ahead[t] predicts y[t] using level from t-1).
        fitted_ahead = np.empty(n)
        level = y[0]
        fitted_ahead[0] = y[0]
        for t in range(1, n):
            fitted_ahead[t] = level
            level = alpha * y[t] + (1.0 - alpha) * level
        resid = y - fitted_ahead
        sse = float(np.sum(resid[1:] ** 2)) if n > 1 else 0.0
        if best is None or sse < best[0]:
            best = (sse, alpha, level, fitted_ahead, resid)
    sse, alpha, level, fitted, resid = best
    return _FitState("ses", fitted, resid, level, 0.0, sse, {"alpha": round(float(alpha), 4)})


def _holt_fit(y: np.ndarray) -> _FitState:
    """Holt's linear trend method. Grid-search (alpha, beta) to minimize SSE."""
    n = len(y)
    best = None
    for alpha in np.arange(0.05, 0.96, 0.10):
        for beta in np.arange(0.05, 0.96, 0.10):
            level = y[0]
            trend = y[1] - y[0] if n > 1 else 0.0
            fitted_ahead = np.empty(n)
            fitted_ahead[0] = y[0]
            for t in range(1, n):
                fitted_ahead[t] = level + trend
                prev_level = level
                level = alpha * y[t] + (1.0 - alpha) * (level + trend)
                trend = beta * (level - prev_level) + (1.0 - beta) * trend
            resid = y - fitted_ahead
            sse = float(np.sum(resid ** 2))
            if best is None or sse < best[0]:
                best = (sse, alpha, beta, level, trend, fitted_ahead, resid)
    sse, alpha, beta, level, trend, fitted, resid = best
    return _FitState("holt", fitted, resid, level, float(trend), sse,
                     {"alpha": round(float(alpha), 4), "beta": round(float(beta), 4)})


def _naive_fit(y: np.ndarray) -> _FitState:
    """Naive / random walk: fitted[t] = y[t-1]; forecast = last value."""
    n = len(y)
    fitted = np.empty(n)
    fitted[0] = y[0]
    fitted[1:] = y[:-1]
    resid = y - fitted
    sse = float(np.sum(resid[1:] ** 2)) if n > 1 else 0.0
    return _FitState("naive", fitted, resid, float(y[-1]), 0.0, sse, {})


def _drift_fit(y: np.ndarray) -> _FitState:
    """Drift method (random walk with drift): one-step-ahead fitted values.

    drift = (y[-1] - y[0]) / (n - 1).
    fitted[t] = y[t - 1] + drift for t >= 1 (fitted[0] = y[0]), matching the
    one-step-ahead random-walk-with-drift recursion used during forecasting and
    sequential residual bootstrap.
    """
    n = len(y)
    drift = (y[-1] - y[0]) / (n - 1) if n > 1 else 0.0
    fitted = np.empty(n, dtype=float)
    fitted[0] = y[0]
    if n > 1:
        fitted[1:] = y[:-1] + drift
    resid = y - fitted
    sse = float(np.sum(resid[1:] ** 2)) if n > 1 else 0.0
    return _FitState("drift", fitted, resid, float(y[-1]), float(drift), sse, {})


def fit_model(y: np.ndarray, model: str) -> _FitState:
    arr = np.asarray(y, dtype=float)
    arr = arr[np.isfinite(arr)]
    if arr.size < 2:
        raise ValueError("At least 2 finite observations are required to fit a forecast model.")
    if model == "naive":
        return _naive_fit(arr)
    if model == "drift":
        return _drift_fit(arr)
    if model == "ses":
        return _ses_fit(arr)
    if model == "holt":
        return _holt_fit(arr)
    raise ValueError(f"Unknown model: {model}")


def forecast_from_state(state: _FitState, horizon: int) -> np.ndarray:
    """Point forecasts h steps ahead from the fitted state."""
    if state.model == "naive":
        return np.full(horizon, state.level)
    if state.model == "drift":
        # level is last value; trend is drift per step
        return state.level + state.trend * np.arange(1, horizon + 1)
    if state.model == "ses":
        return np.full(horizon, state.level)
    if state.model == "holt":
        return state.level + state.trend * np.arange(1, horizon + 1)
    raise ValueError(f"Unknown model: {state.model}")


# ---------------------------------------------------------------------------
# Bootstrap prediction intervals
# ---------------------------------------------------------------------------
def bootstrap_prediction_intervals(
    y: np.ndarray,
    state: _FitState,
    horizon: int,
    n_boot: int = 2000,
    seed: int = RANDOM_SEED,
) -> dict[str, np.ndarray]:
    """Sequential residual-bootstrap prediction intervals.

    Point forecasts come from the fitted state (deterministic). For each
    bootstrap replicate, a forecast path is simulated step-by-step across the
    full horizon: at each step the next value is the model's one-step-ahead
    forecast from the *current* state plus a resampled, centred in-sample
    residual, and that simulated observation is then fed back into the model
    state (level/trend/last-value) before the next step. This propagates
    uncertainty so that interval width grows with the forecast horizon for
    stateful models (naive, drift, SES, Holt).

    Residuals are centred (mean subtracted) so the bootstrap is anchored on
    the deterministic point forecast. Because these are *empirical percentile*
    intervals, the point forecast is **not guaranteed** to lie between lo80
    and hi80 — in particular with skewed residuals or a short estimation
    sample. The point forecast is therefore reported separately and is never
    artificially forced inside the intervals. The guaranteed ordering is:

        lo95 (2.5th pct) <= lo80 (10th pct) <= hi80 (90th pct) <= hi95 (97.5th pct)

    These are prediction intervals for future *actual values*, not confidence
    intervals for the mean, and they describe uncertainty rather than
    guaranteeing coverage.

    Returns 80% and 95% pointwise percentile intervals plus the raw paths.
    """
    rng = np.random.default_rng(seed)
    # Exclude the artificial t=0 initialization residual (fitted[0] = y[0] -> 0.0)
    # so it is not resampled as a genuine one-step-ahead innovation.
    raw_residuals = state.residuals[1:] if state.residuals.size > 1 else state.residuals
    residuals = raw_residuals[np.isfinite(raw_residuals)]
    if residuals.size == 0:
        residuals = np.array([0.0])
    # Centre residuals so the bootstrap is anchored on the point forecast.
    residuals = residuals - float(np.mean(residuals))
    n = len(residuals)
    paths = np.zeros((n_boot, horizon), dtype=float)

    finite_y = np.asarray(y, dtype=float)
    finite_y = finite_y[np.isfinite(finite_y)]
    for b in range(n_boot):
        # Initialise state from the fitted end-of-sample state.
        level = state.level
        trend = state.trend
        last_observed = float(finite_y[-1]) if finite_y.size else float(state.level)
        for h in range(horizon):
            # One-step-ahead forecast from the current (propagated) state.
            if state.model == "naive":
                yhat = last_observed
            elif state.model == "ses":
                yhat = level
            elif state.model == "holt":
                yhat = level + trend
            elif state.model == "drift":
                # Deterministic drift added to the last (simulated) value.
                yhat = level + state.trend
            else:
                yhat = float(state.level)
            # Simulate the next observation by adding a centred residual.
            e = float(residuals[rng.integers(0, n)])
            y_sim = yhat + e
            paths[b, h] = y_sim
            # Propagate the simulated observation into model state so that
            # uncertainty accumulates across the horizon.
            if state.model == "naive":
                last_observed = y_sim
            elif state.model == "ses":
                alpha = float(state.params.get("alpha", 0.3))
                level = alpha * y_sim + (1.0 - alpha) * level
            elif state.model == "holt":
                alpha = float(state.params.get("alpha", 0.3))
                beta = float(state.params.get("beta", 0.1))
                prev_level = level
                level = alpha * y_sim + (1.0 - alpha) * (level + trend)
                trend = beta * (level - prev_level) + (1.0 - beta) * trend
            elif state.model == "drift":
                # Random-walk-with-drift: next step's base is this step's
                # simulated value; drift is re-added each step.
                level = y_sim

    lo80 = np.percentile(paths, 10.0, axis=0)
    hi80 = np.percentile(paths, 90.0, axis=0)
    lo95 = np.percentile(paths, 2.5, axis=0)
    hi95 = np.percentile(paths, 97.5, axis=0)
    return {"lo80": lo80, "hi80": hi80, "lo95": lo95, "hi95": hi95, "paths": paths}


# ---------------------------------------------------------------------------
# Accuracy metrics
# ---------------------------------------------------------------------------
def smape(actual: np.ndarray, forecast: np.ndarray) -> float:
    a = np.asarray(actual, dtype=float)
    f = np.asarray(forecast, dtype=float)
    denom = np.abs(a) + np.abs(f)
    with np.errstate(divide="ignore", invalid="ignore"):
        vals = 2.0 * np.abs(a - f) / np.where(denom > 0, denom, np.nan)
    vals = vals[~np.isnan(vals)]
    if vals.size == 0:
        return 0.0
    return float(np.mean(vals)) * 100.0


def mae(actual: np.ndarray, forecast: np.ndarray) -> float:
    return float(np.mean(np.abs(np.asarray(actual, float) - np.asarray(forecast, float))))


def rmse(actual: np.ndarray, forecast: np.ndarray) -> float:
    return float(np.sqrt(np.mean((np.asarray(actual, float) - np.asarray(forecast, float)) ** 2)))


# ---------------------------------------------------------------------------
# Rolling-origin time-series cross-validation
# ---------------------------------------------------------------------------
def rolling_origin_cv(
    y: pd.Series,
    model: str,
    horizon: int,
    n_splits: int = 5,
    min_train: int | None = None,
) -> dict[str, Any]:
    """Time-series cross-validation with expanding training origins.

    For each origin, train on y[:origin], forecast `horizon` steps, and score
    against the following `horizon` observations. Returns per-fold and
    aggregated metrics plus the list of origins used.
    """
    y = y.dropna()
    n = len(y)
    if n < min(8, horizon + 2):
        return {
            "model": model,
            "horizon": horizon,
            "n_folds": 0,
            "error": "insufficient observations for rolling-origin CV",
            "folds": [],
        }
    if min_train is None:
        min_train = max(8, n - horizon - n_splits + 1)
    origins = list(range(min_train, n - horizon + 1))
    if len(origins) > n_splits:
        origins = origins[-n_splits:]
    folds = []
    for origin in origins:
        train = y.iloc[:origin].to_numpy(dtype=float)
        test = y.iloc[origin:origin + horizon].to_numpy(dtype=float)
        if len(test) < horizon:
            continue
        try:
            state = fit_model(train, model)
            fcst = forecast_from_state(state, horizon)
        except ValueError:
            continue
        folds.append(
            {
                "origin": int(y.index[origin - 1]),
                "origin_end_date": str(y.index[origin - 1]),
                "train_n": int(len(train)),
                "horizon": int(horizon),
                "mae": round(mae(test, fcst), 4),
                "rmse": round(rmse(test, fcst), 4),
                "smape": round(smape(test, fcst), 4),
            }
        )
    if not folds:
        return {"model": model, "horizon": horizon, "n_folds": 0, "error": "no valid folds", "folds": []}
    return {
        "model": model,
        "horizon": horizon,
        "n_folds": len(folds),
        "mae": round(float(np.mean([f["mae"] for f in folds])), 4),
        "rmse": round(float(np.mean([f["rmse"] for f in folds])), 4),
        "smape": round(float(np.mean([f["smape"] for f in folds])), 4),
        "mae_std": round(float(np.std([f["mae"] for f in folds])), 4),
        "rmse_std": round(float(np.std([f["rmse"] for f in folds])), 4),
        "folds": folds,
    }


def compare_models(
    y: pd.Series,
    horizon: int,
    n_splits: int = 5,
) -> dict[str, Any]:
    """Compare candidate models by rolling-origin CV and select the best.

    Selection rule: lowest CV RMSE; ties broken by interpretability
    (naive < drift < ses < holt).
    """
    complexity_order = {"naive": 0, "drift": 1, "ses": 2, "holt": 3}
    results = {}
    for model in VALID_MODELS:
        if model == "auto":
            continue
        results[model] = rolling_origin_cv(y, model, horizon, n_splits=n_splits)
    valid = {
        m: r for m, r in results.items()
        if r.get("n_folds", 0) > 0 and "rmse" in r
    }
    if not valid:
        return {"horizon": horizon, "models": results, "selected": None, "error": "no model produced valid CV folds"}
    # Select by lowest RMSE, then interpretability.
    selected = min(
        valid.keys(),
        key=lambda m: (valid[m]["rmse"], complexity_order.get(m, 9)),
    )
    return {
        "horizon": horizon,
        "models": results,
        "selected": selected,
        "selected_rmse": valid[selected]["rmse"],
        "n_folds": valid[selected]["n_folds"],
    }


# ---------------------------------------------------------------------------
# Top-level forecast run
# ---------------------------------------------------------------------------
def run_forecast(
    target: str = "gmv",
    horizon: int = 8,
    model: str = "auto",
    city: str | None = None,
    n_bootstrap: int = 2000,
) -> dict[str, Any]:
    """Produce a forecast with prediction intervals and evaluation.

    Returns a JSON-serializable dict with:
      series (historical), forecast, prediction intervals, metrics, model info,
      and an interpretation text.
    """
    if target not in VALID_TARGETS:
        raise ValueError(f"target must be one of {VALID_TARGETS}.")
    if horizon not in VALID_HORIZONS:
        raise ValueError(f"horizon must be one of {VALID_HORIZONS}.")
    if model not in VALID_MODELS:
        raise ValueError(f"model must be one of {VALID_MODELS}.")
    if n_bootstrap < 100 or n_bootstrap > 10000:
        raise ValueError("n_bootstrap must be between 100 and 10000.")

    raw_series = load_weekly_series(target=target, city=city)
    n_dropped = int(raw_series.isna().sum())
    series = raw_series.dropna()
    n = len(series)
    coverage = data_coverage()
    if n < 4:
        raise ValueError("Insufficient weekly observations for forecasting.")

    series_start_date, series_end_date = _series_date_bounds(
        int(series.index[0]), int(series.index[-1])
    )
    cv_splits = min(5, max(1, n // 6))

    # Model selection (auto) uses the exact same horizon as rolling-origin
    # model comparison so API responses stay consistent.
    if model == "auto":
        comp = compare_models(series, horizon=horizon, n_splits=cv_splits)
        chosen = comp.get("selected") or "holt"
        cv_summary = comp
    else:
        chosen = model
        cv_summary = rolling_origin_cv(series, chosen, horizon, n_splits=cv_splits)

    y = series.to_numpy(dtype=float)
    state = fit_model(y, chosen)
    point_forecast = forecast_from_state(state, horizon)
    pi = bootstrap_prediction_intervals(y, state, horizon, n_boot=n_bootstrap)

    last_actual = float(y[-1])
    horizon_end_actual = None  # no future actuals (all forecast)
    direction = "up" if point_forecast[-1] > last_actual else ("down" if point_forecast[-1] < last_actual else "flat")

    # In-sample fit metrics (exclude t=0 initialization point when n > 1).
    fitted = state.fitted
    in_sample_mae = mae(y[1:], fitted[1:]) if n > 1 else mae(y, fitted)
    in_sample_rmse = rmse(y[1:], fitted[1:]) if n > 1 else rmse(y, fitted)
    in_sample_smape = smape(y[1:], fitted[1:]) if n > 1 else smape(y, fitted)

    # Rolling-origin evaluation at the requested horizon.
    cv = rolling_origin_cv(series, chosen, horizon, n_splits=cv_splits)

    # Build weekly rows for historical + forecast.
    historical = [
        {
            "week": int(w),
            "week_start": None,
            "week_end": None,
            "value": round(float(v), 2),
            "type": "historical",
        }
        for w, v in zip(series.index, series.values)
    ]
    forecast_rows = []
    for h in range(horizon):
        forecast_rows.append(
            {
                "week": int(series.index[-1] + h + 1),
                "value": round(float(point_forecast[h]), 2),
                "lo80": round(float(pi["lo80"][h]), 2),
                "hi80": round(float(pi["hi80"][h]), 2),
                "lo95": round(float(pi["lo95"][h]), 2),
                "hi95": round(float(pi["hi95"][h]), 2),
                "type": "forecast",
            }
        )

    # 80/95 interval width at horizon end as uncertainty summary.
    hi_end = int(horizon - 1)
    uncertainty = {
        "pi_80_width_at_h": round(float(pi["hi80"][hi_end] - pi["lo80"][hi_end]), 2),
        "pi_95_width_at_h": round(float(pi["hi95"][hi_end] - pi["lo95"][hi_end]), 2),
        "forecast_value_at_h": round(float(point_forecast[hi_end]), 2),
    }

    interpretation = _build_interpretation(
        target,
        chosen,
        cv,
        last_actual,
        point_forecast,
        direction,
        n,
        horizon,
        start_date=series_start_date,
        end_date=series_end_date,
        n_dropped=n_dropped,
    )

    return {
        "target": target,
        "target_label": TARGET_LABELS[target],
        "city": city,
        "model_used": chosen,
        "model_selection": cv_summary if model == "auto" else None,
        "horizon": horizon,
        "n_observations": int(n),
        "n_dropped_missing": n_dropped,
        "series_start_date": series_start_date,
        "series_end_date": series_end_date,
        "data_coverage": coverage,
        "last_actual": round(last_actual, 2),
        "last_actual_week": int(series.index[-1]),
        "forecast_next_period": round(float(point_forecast[0]), 2),
        "forecast_horizon_end": round(float(point_forecast[hi_end]), 2),
        "forecast_direction": direction,
        "uncertainty": uncertainty,
        "in_sample": {
            "mae": round(in_sample_mae, 4),
            "rmse": round(in_sample_rmse, 4),
            "smape": round(in_sample_smape, 4),
        },
        "rolling_origin_cv": cv,
        "historical": historical,
        "forecast": forecast_rows,
        "prediction_intervals": {
            "note": "Pointwise sequential residual-bootstrap prediction intervals (80% and 95%). "
                    "Simulated observations are propagated through model state so uncertainty "
                    "accumulates across the horizon. Prediction intervals quantify uncertainty in "
                    "future actual values; they are not confidence intervals for the mean. The "
                    "point forecast is reported separately and is not guaranteed to lie inside the "
                    "empirical percentile intervals (skewed residuals or a short estimation sample "
                    "can place it outside); the guaranteed ordering is lo95 <= lo80 <= hi80 <= hi95."
        },
        "interpretation": interpretation,
    }


def _build_interpretation(
    target: str,
    model: str,
    cv: dict[str, Any],
    last_actual: float,
    point_forecast: np.ndarray,
    direction: str,
    n: int,
    horizon: int,
    start_date: str | None = None,
    end_date: str | None = None,
    n_dropped: int = 0,
) -> str:
    parts = []
    date_span = f"{start_date} to {end_date}" if (start_date and end_date) else "available history"
    dropped_note = (
        f" ({n_dropped} missing/pre-launch week(s) excluded)" if n_dropped > 0 else ""
    )
    parts.append(
        f"Forecasting {TARGET_LABELS[target].lower()} over {n} valid weekly "
        f"observations ({date_span}){dropped_note} using {model.upper()}."
    )
    if cv.get("n_folds", 0) > 0:
        parts.append(
            f"Rolling-origin validation ({cv['n_folds']} folds, {horizon}-week "
            f"horizon): MAE = {cv.get('mae', 0):,.2f}, RMSE = {cv.get('rmse', 0):,.2f}, "
            f"sMAPE = {cv.get('smape', 0):.2f}%."
        )
    else:
        parts.append("Rolling-origin validation could not be completed (insufficient folds).")
    if target == "orders":
        latest_str = f"{last_actual:,.0f} orders"
    else:
        latest_str = f"₹{last_actual:,.2f}"
    parts.append(
        f"Latest actual: {latest_str}. Forecast direction over the next "
        f"{horizon} weeks: {direction}. Prediction interval width generally "
        f"increases in expectation across the horizon for stateful models, though "
        f"empirical percentile bands are not guaranteed to widen monotonically at "
        f"every step on short samples; treat them as descriptive uncertainty bands, "
        f"not statistically guaranteed coverage."
    )
    parts.append(
        f"Limitation: only {n} weekly observations are available, which is too "
        "short to estimate seasonality reliably; seasonal ETS/SARIMA are not used. "
        "This is a descriptive extrapolation, not a causal estimate, and should "
        "not be used alone for budget commitments."
    )
    return " ".join(parts)
