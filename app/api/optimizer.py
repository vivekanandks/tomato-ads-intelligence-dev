"""Budget Optimizer analytical module — Tomato Ads Intelligence.

Constrained advertising budget allocation simulator.

Design principles (documented in docs/DECISIONS.md):
  * The dataset provides ONLY portfolio-level causal incrementality
    (Callaway-Sant'Anna DiD iROAS ~0.98x, 95% CI [0.70x, 1.26x]). There are
    NO campaign-level causal/incremental estimates. Campaign-level returns are
    *attributed* (descriptive 24h last-click) and must not be relabelled causal.
  * Because campaign-level marginal response cannot be reliably estimated from
    a single spend/return observation per campaign, the optimizer is a
    *scenario-based allocation model* with an optional illustrative
    diminishing-returns (square-root, alpha = 0.5) response curve. This
    assumption is explicitly labelled; it is not presented as a proven optimum.
  * All database access is read-only DuckDB. Business logic runs in Python
    (pandas/numpy); no scipy/statsmodels dependency is introduced.
  * All estimates are deflated from attributed to causal using the portfolio
    causal/attributed ROAS ratio, and uncertainty is propagated from the
    portfolio iROAS 95% confidence interval.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd

from app.api.ai_analyst import get_db_path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
M3_SUMMARY_PATH = REPO_ROOT / "analysis" / "03_incrementality" / "incrementality_summary.json"

# ---------------------------------------------------------------------------
# Analytical assumptions (clearly labelled, not presented as proven facts)
# ---------------------------------------------------------------------------
DEFAULT_RESPONSE_ALPHA = 0.5  # square-root diminishing returns (illustrative)
DEFAULT_MAX_INCREASE_PCT = 0.50  # +50% per campaign
DEFAULT_MAX_DECREASE_PCT = 0.50  # -50% per campaign
DEFAULT_MIN_ALLOCATION = 1000.0  # minimum absolute allocation per campaign (INR)
# Numerical tolerance (INR) within which the proposed allocation must reconcile
# to the requested total budget.
RECONCILIATION_TOLERANCE = 1.0

OBJECTIVES = [
    "maximize_incremental_gmv",
    "attributed_roas_weighted",
    "equal_split",
    "break_even_causal",
]


# ---------------------------------------------------------------------------
# Data access (read-only DuckDB)
# ---------------------------------------------------------------------------
def _load_m3_calibration() -> dict[str, float]:
    """Load portfolio-level M3 CS-DiD calibration values.

    These are AGGREGATE (never campaign-level) estimates used solely to deflate
    campaign-level attributed returns onto a causal scale.
    """
    with open(M3_SUMMARY_PATH, encoding="utf-8") as fh:
        m3 = json.load(fh)
    return {
        "incremental_roas": float(m3["incremental_roas"]),
        "incremental_roas_ci_low": float(m3["incremental_roas_ci_low"]),
        "incremental_roas_ci_high": float(m3["incremental_roas_ci_high"]),
        "attributed_roas": float(m3["attributed_roas"]),
        "total_ad_spend": float(m3["total_ad_spend"]),
        "incremental_gmv": float(m3["incremental_gmv"]),
        "incremental_gmv_ci_low": float(m3["incremental_gmv_ci_low"]),
        "incremental_gmv_ci_high": float(m3["incremental_gmv_ci_high"]),
        "treated_restaurants": int(m3["treated_restaurants"]),
        "control_restaurants": int(m3["control_restaurants"]),
        "attribution_overstatement_ratio": float(m3["attribution_overstatement_ratio"]),
    }


def fetch_campaign_baseline(city: str | None = None) -> pd.DataFrame:
    """Return campaign-level baseline data for the optimizer.

    Columns:
      campaign_id, restaurant_id, restaurant_city, restaurant_cuisine,
      campaign_start_date, campaign_end_date, cpc_bid_inr, daily_budget_inr,
      objective, campaign_duration_days, allocated_budget (current allocation),
      total_spend (actual), clicks, attributed_gmv, attributed_orders,
      attributed_roas.
    """
    con = duckdb.connect(str(get_db_path()), read_only=True)
    try:
        city_clause = ""
        params: list[Any] = []
        if city:
            city_clause = "WHERE cp.restaurant_city = ?"
            params = [city]

        campaigns = con.execute(
            f"""
            SELECT
                campaign_id,
                restaurant_id,
                restaurant_city,
                restaurant_cuisine,
                campaign_start_date,
                campaign_end_date,
                cpc_bid_inr,
                daily_budget_inr,
                objective,
                campaign_duration_days
            FROM dim_campaigns cp
            {city_clause}
            """,
            params,
        ).fetchdf()

        spend = con.execute(
            f"""
            SELECT campaign_id,
                   SUM(cost_inr) AS total_spend,
                   COUNT(*) AS clicks
            FROM fct_ad_clicks
            GROUP BY campaign_id
            """
        ).fetchdf()

        attributed = con.execute(
            f"""
            SELECT c.campaign_id,
                   SUM(a.order_delivered_gmv) AS attributed_gmv,
                   COUNT(DISTINCT a.order_id) AS attributed_orders
            FROM int_attribution a
            JOIN fct_ad_clicks c ON a.click_id = c.click_id
            GROUP BY c.campaign_id
            """
        ).fetchdf()
    finally:
        con.close()

    df = campaigns.merge(spend, on="campaign_id", how="left").merge(
        attributed, on="campaign_id", how="left"
    )
    for col in ("total_spend", "clicks", "attributed_gmv", "attributed_orders"):
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)

    # Current allocation = scheduled flight budget (daily budget x duration).
    df["allocated_budget"] = df["daily_budget_inr"].astype(float) * df[
        "campaign_duration_days"
    ].astype(float)
    df["attributed_roas"] = np.where(
        df["total_spend"] > 0,
        df["attributed_gmv"] / df["total_spend"],
        0.0,
    )
    df["campaign_name"] = (
        df["campaign_id"].astype(str)
        + " · "
        + df["restaurant_city"].astype(str)
    )
    return df


def list_cities() -> list[str]:
    con = duckdb.connect(str(get_db_path()), read_only=True)
    try:
        rows = con.execute(
            "SELECT DISTINCT restaurant_city FROM dim_campaigns ORDER BY 1"
        ).fetchall()
    finally:
        con.close()
    return [r[0] for r in rows]


# ---------------------------------------------------------------------------
# Constrained allocation model
# ---------------------------------------------------------------------------
def _reconcile_budget(
    alloc: np.ndarray,
    lo: np.ndarray,
    hi: np.ndarray,
    total: float,
    k: np.ndarray,
) -> np.ndarray:
    """Nudge `alloc` (clipped to [lo, hi]) so it sums exactly to `total`.

    Bounded iterative implementation (no recursion) distributing the residual to
    campaigns with remaining headroom/footroom, weighted by expected return `k`
    (ties broken evenly). Deterministic.
    """
    alloc = np.array(alloc, dtype=float).copy()
    max_iters = max(20, len(alloc) + 10)
    for _ in range(max_iters):
        diff = total - float(alloc.sum())
        if abs(diff) < 1e-6:
            return alloc
        if diff > 0:
            room = np.maximum(hi - alloc, 0.0)
            mask = room > 1e-9
            if not mask.any():
                return alloc  # cannot spend more; unspent remains
            weights = np.where(mask, np.where(k > 0, k, 1.0), 0.0)
            wsum = float(weights.sum())
            if wsum <= 0:
                weights = np.where(mask, 1.0, 0.0)
                wsum = float(weights.sum())
            add = np.minimum(diff * weights / wsum, room)
            if float(add.sum()) <= 1e-12:
                return alloc
            alloc = alloc + add
        else:
            above = np.maximum(alloc - lo, 0.0)
            mask = above > 1e-9
            if not mask.any():
                return alloc
            weights = np.where(mask, np.where(k > 0, k, 1.0), 0.0)
            wsum = float(weights.sum())
            if wsum <= 0:
                weights = np.where(mask, 1.0, 0.0)
                wsum = float(weights.sum())
            remove = np.minimum((-diff) * weights / wsum, above)
            if float(remove.sum()) <= 1e-12:
                return alloc
            alloc = alloc - remove
    return alloc


def _feasibility_bounds(
    baseline: pd.DataFrame,
    max_inc: float,
    max_dec: float,
    min_alloc: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Per-campaign lower/upper allocation bounds.

    lower_i = max(min_alloc, current_i * (1 - max_dec))
    upper_i = current_i * (1 + max_inc)

    where current_i = daily_budget_inr x campaign_duration_days (the scheduled
    flight-budget proxy, not actual historical spend). These bounds are
    objective-independent: the same feasible budget window applies to every
    optimisation objective. Raises ValueError if any campaign has lower_i > upper_i.
    """
    current = baseline["allocated_budget"].to_numpy(dtype=float)
    lo = np.maximum(min_alloc, current * (1.0 - max_dec))
    hi = current * (1.0 + max_inc)
    infeasible = lo > hi + 1e-9
    if np.any(infeasible):
        count = int(infeasible.sum())
        raise ValueError(
            f"Infeasible per-campaign constraints: {count} campaign(s) have "
            f"lower bound > upper bound (e.g. min_allocation={min_alloc:,.2f} "
            f"exceeds current * (1 + max_increase_pct)). Lower min_allocation "
            f"or increase max_increase_pct."
        )
    return lo, hi


def _water_filling_alloc(
    k: np.ndarray,
    current: np.ndarray,
    lo: np.ndarray,
    hi: np.ndarray,
    total: float,
    alpha: float = DEFAULT_RESPONSE_ALPHA,
) -> np.ndarray:
    """Constrained nonlinear allocation maximizing sum k_i * b_i^alpha.

    Concave objective (alpha < 1) solved exactly via bisection on the
    Lagrange multiplier (water-filling), then reconciled to the budget.
    No scipy required. Deterministic and reproducible.
    """
    k = np.array(k, dtype=float)
    n = len(k)

    def alloc_for_lam(lam: float) -> np.ndarray:
        if lam <= 0:
            return hi.copy()
        vals = (alpha * k / lam) ** (1.0 / (1.0 - alpha))
        return np.clip(vals, lo, hi)

    lo_sum = float(lo.sum())
    hi_sum = float(hi.sum())
    if total < lo_sum - 1e-6:
        raise ValueError(
            f"Total budget {total:,.2f} is below the sum of minimum "
            f"allocations {lo_sum:,.2f}."
        )
    if total > hi_sum + 1e-6:
        raise ValueError(
            f"Total budget {total:,.2f} exceeds the maximum feasible "
            f"allocation {hi_sum:,.2f} under the per-campaign caps "
            f"(min allocation per campaign cannot be satisfied within caps)."
        )

    # Bracket the multiplier: low lam -> high allocation, high lam -> low alloc.
    lam_lo, lam_hi = 1e-12, 1e12
    while alloc_for_lam(lam_hi).sum() > total + 1e-6 and lam_hi < 1e18:
        lam_hi *= 10.0
    while alloc_for_lam(lam_lo).sum() < total - 1e-6 and lam_lo > 1e-18:
        lam_lo /= 10.0
    for _ in range(120):
        lam_mid = math.sqrt(lam_lo * lam_hi)
        if alloc_for_lam(lam_mid).sum() > total:
            lam_lo = lam_mid
        else:
            lam_hi = lam_mid
    alloc = alloc_for_lam(0.5 * (lam_lo + lam_hi))
    return _reconcile_budget(alloc, lo, hi, total, k)


def _objective_alloc(
    baseline: pd.DataFrame,
    total_budget: float,
    max_inc: float,
    max_dec: float,
    min_alloc: float,
    objective: str,
    alpha: float,
    cal: dict[str, float],
) -> dict[str, Any]:
    """Compute one allocation scenario."""
    df = baseline.copy()
    current = df["allocated_budget"].to_numpy(dtype=float)
    spend_ref = np.where(
        df["total_spend"].to_numpy(dtype=float) > 0,
        df["total_spend"].to_numpy(dtype=float),
        current,
    )
    spend_ref = np.where(spend_ref > 0, spend_ref, 1.0)
    g_attrib = df["attributed_gmv"].to_numpy(dtype=float)

    delta = cal["incremental_roas"] / cal["attributed_roas"]  # causal deflator

    # k_i in est_causal_gmv_i(b) = k_i * b^alpha = G_i * delta * (b/spend_ref)^alpha
    k = g_attrib * delta * (spend_ref ** (-alpha))
    k = np.where(np.isfinite(k), k, 0.0)

    lo, hi = _feasibility_bounds(baseline, max_inc, max_dec, min_alloc)
    lo_sum = float(lo.sum())
    hi_sum = float(hi.sum())
    if total_budget < lo_sum - 1e-6:
        raise ValueError(
            f"Total budget {total_budget:,.2f} is below the minimum feasible "
            f"budget {lo_sum:,.2f} (sum of per-campaign minimum allocations)."
        )
    if total_budget > hi_sum + 1e-6:
        raise ValueError(
            f"Total budget {total_budget:,.2f} exceeds the maximum feasible "
            f"budget {hi_sum:,.2f} under the per-campaign maximum allocations."
        )

    if objective == "maximize_incremental_gmv":
        alloc = _water_filling_alloc(k, current, lo, hi, total_budget, alpha)
    elif objective == "attributed_roas_weighted":
        weight = np.maximum(df["attributed_roas"].to_numpy(dtype=float), 0.0)
        raw = weight / (weight.sum() if weight.sum() > 0 else 1.0) * total_budget
        alloc = _reconcile_budget(np.clip(raw, lo, hi), lo, hi, total_budget, k)
    elif objective == "equal_split":
        alloc = _reconcile_budget(
            np.full(len(current), total_budget / len(current)), lo, hi, total_budget, k
        )
    elif objective == "break_even_causal":
        causal_roas_now = np.where(
            current > 0,
            (g_attrib * delta / spend_ref),
            0.0,
        )
        desired = np.where(causal_roas_now >= 1.0, hi, lo)
        alloc = _reconcile_budget(np.clip(desired, lo, hi), lo, hi, total_budget, k)
    else:
        raise ValueError(f"Unknown objective: {objective}")

    # Enforce bounds one final time and exact budget reconciliation.
    alloc = np.clip(alloc, lo, hi)
    alloc = _reconcile_budget(alloc, lo, hi, total_budget, k)

    # Estimated causal/incremental GMV at each allocation level:
    #   est_i(b) = G_i * delta * (b / spend_ref_i)^alpha
    with np.errstate(divide="ignore", invalid="ignore"):
        est_gmv = k * (alloc ** alpha)
        est_gmv_now = k * (current ** alpha)
    est_gmv = np.where(np.isfinite(est_gmv), est_gmv, 0.0)
    est_gmv_now = np.where(np.isfinite(est_gmv_now), est_gmv_now, 0.0)
    est_roas = np.where(alloc > 0, est_gmv / np.maximum(alloc, 1e-9), 0.0)

    df["recommended_budget"] = alloc
    df["budget_change"] = alloc - current
    df["est_incremental_gmv"] = est_gmv
    df["est_incremental_gmv_now"] = est_gmv_now
    df["est_incremental_roas"] = est_roas
    df["change_pct"] = np.where(
        current > 0, 100.0 * (alloc - current) / current, 0.0
    )
    return df


def _uncertainty_band(
    base_gmv: float,
    cal: dict[str, float],
) -> tuple[float, float]:
    """Propagate portfolio iROAS 95% CI to an estimated incremental GMV total.

    delta = iROAS / attributed_roas_portfolio. Using the CI bounds on iROAS
    gives a defensible (aggregate-level) uncertainty band.
    """
    attr_roas = cal["attributed_roas"]
    if attr_roas <= 0:
        return (0.0, 0.0)
    delta_low = cal["incremental_roas_ci_low"] / attr_roas
    delta_high = cal["incremental_roas_ci_high"] / attr_roas
    delta_base = cal["incremental_roas"] / attr_roas
    if delta_base <= 0:
        return (0.0, 0.0)
    low = base_gmv * (delta_low / delta_base)
    high = base_gmv * (delta_high / delta_base)
    return (low, high)


def run_optimization(
    total_budget: float,
    max_increase_pct: float = DEFAULT_MAX_INCREASE_PCT,
    max_decrease_pct: float = DEFAULT_MAX_DECREASE_PCT,
    min_allocation: float = DEFAULT_MIN_ALLOCATION,
    objective: str = "maximize_incremental_gmv",
    city: str | None = None,
    response_alpha: float = DEFAULT_RESPONSE_ALPHA,
) -> dict[str, Any]:
    """Run the budget optimization and return a serializable result dict."""
    if total_budget <= 0:
        raise ValueError("total_budget must be positive.")
    if not (0.0 <= max_increase_pct <= 3.0):
        raise ValueError("max_increase_pct must be between 0 and 3.")
    if not (0.0 <= max_decrease_pct <= 1.0):
        raise ValueError("max_decrease_pct must be between 0 and 1.")
    if min_allocation < 0:
        raise ValueError("min_allocation must be non-negative.")
    if objective not in OBJECTIVES:
        raise ValueError(f"objective must be one of {OBJECTIVES}.")
    if not (0.05 <= response_alpha <= 0.95):
        raise ValueError("response_alpha must be between 0.05 and 0.95.")

    baseline = fetch_campaign_baseline(city=city)
    if baseline.empty:
        raise ValueError(f"No campaigns found{f' for city {city}' if city else ''}.")
    cal = _load_m3_calibration()

    result = _objective_alloc(
        baseline,
        total_budget,
        max_increase_pct,
        max_decrease_pct,
        min_allocation,
        objective,
        response_alpha,
        cal,
    )

    total_current = float(result["allocated_budget"].sum())
    total_proposed = float(result["recommended_budget"].sum())
    # Verify the allocation reconciles to the requested budget within tolerance.
    # Feasibility is enforced in _objective_alloc, so this is a defensive check.
    if abs(total_proposed - total_budget) > RECONCILIATION_TOLERANCE:
        raise ValueError(
            f"Allocation reconciliation failed: proposed {total_proposed:,.2f} "
            f"differs from requested {total_budget:,.2f} by more than "
            f"{RECONCILIATION_TOLERANCE} INR."
        )
    inc_gmv_now = float(result["est_incremental_gmv_now"].sum())
    inc_gmv_prop = float(result["est_incremental_gmv"].sum())
    inc_roas_prop = inc_gmv_prop / total_proposed if total_proposed > 0 else 0.0

    reallocation_pct = (
        100.0 * float(np.abs(result["budget_change"]).sum()) / (2.0 * total_proposed)
        if total_proposed > 0
        else 0.0
    )

    ci_low, ci_high = _uncertainty_band(inc_gmv_prop, cal)

    n_increased = int((result["budget_change"] > 1.0).sum())
    n_decreased = int((result["budget_change"] < -1.0).sum())
    n_unchanged = int(len(result) - n_increased - n_decreased)

    table = []
    for _, r in result.iterrows():
        g_low, g_high = _uncertainty_band(float(r["est_incremental_gmv"]), cal)
        table.append(
            {
                "campaign_id": str(r["campaign_id"]),
                "campaign_name": str(r["campaign_name"]),
                "city": str(r["restaurant_city"]),
                "cuisine": str(r["restaurant_cuisine"]),
                "current_budget": round(float(r["allocated_budget"]), 2),
                "recommended_budget": round(float(r["recommended_budget"]), 2),
                "budget_change": round(float(r["budget_change"]), 2),
                "change_pct": round(float(r["change_pct"]), 2),
                "attributed_roas": round(float(r["attributed_roas"]), 4),
                "est_incremental_gmv": round(float(r["est_incremental_gmv"]), 2),
                "est_incremental_gmv_ci_low": round(g_low, 2),
                "est_incremental_gmv_ci_high": round(g_high, 2),
                "est_incremental_roas": round(float(r["est_incremental_roas"]), 4),
                "total_spend": round(float(r["total_spend"]), 2),
                "attributed_gmv": round(float(r["attributed_gmv"]), 2),
            }
        )

    # Scenario comparison across objectives.
    scenarios = []
    for obj in OBJECTIVES:
        try:
            res = _objective_alloc(
                baseline,
                total_budget,
                max_increase_pct,
                max_decrease_pct,
                min_allocation,
                obj,
                response_alpha,
                cal,
            )
            ig = float(res["est_incremental_gmv"].sum())
            tb = float(res["recommended_budget"].sum())
            scenarios.append(
                {
                    "objective": obj,
                    "objective_label": _objective_label(obj),
                    "est_incremental_gmv": round(ig, 2),
                    "expected_incremental_roas": round(ig / tb if tb > 0 else 0.0, 4),
                    "total_allocated": round(tb, 2),
                    "reallocation_pct": round(
                        100.0 * float(np.abs(res["budget_change"]).sum())
                        / (2.0 * tb)
                        if tb > 0
                        else 0.0,
                        2,
                    ),
                    "is_selected": obj == objective,
                }
            )
        except ValueError:
            scenarios.append(
                {"objective": obj, "objective_label": _objective_label(obj), "error": "infeasible under constraints"}
            )

    # Sensitivity: how the recommendation changes with total budget.
    sensitivity = []
    for factor in (0.8, 0.9, 1.0, 1.1, 1.2):
        tb = total_budget * factor
        try:
            res = _objective_alloc(
                baseline,
                tb,
                max_increase_pct,
                max_decrease_pct,
                min_allocation,
                objective,
                response_alpha,
                cal,
            )
            sensitivity.append(
                {
                    "total_budget": round(tb, 2),
                    "est_incremental_gmv": round(float(res["est_incremental_gmv"].sum()), 2),
                    "expected_incremental_roas": round(
                        float(res["est_incremental_gmv"].sum()) / tb if tb > 0 else 0.0,
                        4,
                    ),
                    "reallocation_pct": round(
                        100.0 * float(np.abs(res["budget_change"]).sum()) / (2.0 * tb)
                        if tb > 0
                        else 0.0,
                        2,
                    ),
                }
            )
        except ValueError:
            sensitivity.append(
                {"total_budget": round(tb, 2), "error": "infeasible under constraints"}
            )

    explanation = _build_explanation(result, cal, objective, response_alpha)

    return {
        "objective": objective,
        "objective_label": _objective_label(objective),
        "city": city,
        "response_alpha": response_alpha,
        "assumptions": _ASSUMPTIONS_TEXT,
        "calibration": {
            "portfolio_attributed_roas": round(cal["attributed_roas"], 4),
            "portfolio_causal_iroas": round(cal["incremental_roas"], 4),
            "causal_deflator_delta": round(cal["incremental_roas"] / cal["attributed_roas"], 6),
            "iroas_ci_95": [
                round(cal["incremental_roas_ci_low"], 4),
                round(cal["incremental_roas_ci_high"], 4),
            ],
            "attribution_overstatement_ratio": round(cal["attribution_overstatement_ratio"], 2),
        },
        "kpis": {
            "total_available_budget": round(total_budget, 2),
            "current_allocation": round(total_current, 2),
            "current_allocation_basis": (
                "scheduled_flight_budget_proxy = daily_budget_inr x "
                "campaign_duration_days (not actual historical spend)"
            ),
            "proposed_allocation": round(total_proposed, 2),
            "est_incremental_gmv_current": round(inc_gmv_now, 2),
            "est_incremental_gmv_proposed": round(inc_gmv_prop, 2),
            "est_incremental_gmv_lift": round(inc_gmv_prop - inc_gmv_now, 2),
            "est_incremental_gmv_ci_low": round(ci_low, 2),
            "est_incremental_gmv_ci_high": round(ci_high, 2),
            "expected_incremental_roas": round(inc_roas_prop, 4),
            "expected_incremental_roas_ci": [
                round(ci_low / total_proposed, 4) if total_proposed > 0 else 0.0,
                round(ci_high / total_proposed, 4) if total_proposed > 0 else 0.0,
            ],
            "budget_reallocation_pct": round(reallocation_pct, 2),
            "campaigns": int(len(result)),
            "campaigns_increased": n_increased,
            "campaigns_decreased": n_decreased,
            "campaigns_unchanged": n_unchanged,
        },
        "allocation_table": table,
        "scenarios": scenarios,
        "sensitivity": sensitivity,
        "explanation": explanation,
    }


def _objective_label(obj: str) -> str:
    return {
        "maximize_incremental_gmv": "Maximize estimated incremental GMV (diminishing returns)",
        "attributed_roas_weighted": "Weight by attributed ROAS (descriptive — not causal)",
        "equal_split": "Equal allocation across campaigns",
        "break_even_causal": "Causal break-even (portfolio-deflated historical avg ROAS >= 1.0x)",
    }[obj]


_ASSUMPTIONS_TEXT = (
    "1. Campaign-level causal (incremental) estimates are NOT available in this "
    "dataset; incrementality is estimated only at the portfolio level via "
    "Callaway-Sant'Anna DiD (iROAS ~0.98x, 95% CI [0.70x, 1.26x]).\n"
    "2. Campaign-level returns are therefore taken from *attributed* (descriptive, "
    "24h last-click) GMV and spend, then deflated to a causal scale using the "
    "portfolio causal/attributed ROAS ratio (~0.32x). This is an approximation, "
    "not a campaign-level causal estimate.\n"
    "3. The 'maximize_incremental_gmv' objective uses an illustrative "
    "square-root diminishing-returns response curve (alpha = 0.5): estimated "
    "incremental GMV from budget b is G_i * delta * (b / spend_ref_i)^0.5. "
    "This response curve is an assumption, not an empirically estimated marginal "
    "response.\n"
    "4. 'Current allocation' is the scheduled flight budget proxy "
    "(daily_budget_inr x campaign_duration_days, ₹21.40M total); actual realized "
    "historical spend is lower (₹7.77M, ~36% utilization). Evaluating the "
    "diminishing-returns curve at the larger scheduled flight budget scales "
    "estimated incremental GMV above realized M3 incremental GMV (₹7.63M) and "
    "lowers implied average iROAS (~0.60–0.63x vs. realized M3 0.98x).\n"
    "5. The 'break_even_causal' objective classifies campaigns using "
    "portfolio-deflated historical average ROAS (attributed_gmv * delta / "
    "actual_spend >= 1.0x), not marginal or experimentally measured ROAS.\n"
    "6. Optimizer output is a decision-support simulation, not a guaranteed "
    "outcome. Validate any reallocation against holdout/experiment results."
)


def _build_explanation(
    result: pd.DataFrame,
    cal: dict[str, float],
    objective: str,
    alpha: float,
) -> str:
    lines = []
    delta = cal["incremental_roas"] / cal["attributed_roas"]
    top_gain = result.loc[result["budget_change"].idxmax()]
    top_cut = result.loc[result["budget_change"].idxmin()]
    lines.append(
        f"Objective: {_objective_label(objective)}. Response curve: square-root "
        f"diminishing returns (alpha={alpha:.2f}). Causal deflator delta = "
        f"{delta:.4f} (portfolio iROAS {cal['incremental_roas']:.2f}x / "
        f"attributed ROAS {cal['attributed_roas']:.2f}x)."
    )
    lines.append(
        f"Largest increase: {top_gain['campaign_id']} ({top_gain['restaurant_city']}, "
        f"{top_gain['restaurant_cuisine']}) — +₹{top_gain['budget_change']:,.0f} "
        f"({top_gain['change_pct']:+.1f}%), attributed ROAS "
        f"{top_gain['attributed_roas']:.2f}x."
    )
    lines.append(
        f"Largest decrease: {top_cut['campaign_id']} ({top_cut['restaurant_city']}, "
        f"{top_cut['restaurant_cuisine']}) — ₹{top_cut['budget_change']:,.0f} "
        f"({top_cut['change_pct']:+.1f}%), attributed ROAS "
        f"{top_cut['attributed_roas']:.2f}x."
    )
    n_pos = int((result["budget_change"] > 1).sum())
    n_neg = int((result["budget_change"] < -1).sum())
    lines.append(
        f"{n_pos} campaign(s) recommended for additional budget, {n_neg} for "
        f"reduction. Increases are directed toward campaigns with higher "
        f"attributed returns under the diminishing-returns assumption; reductions "
        f"toward lower-return or overfunded campaigns."
    )
    lines.append(
        "Interpret campaign-level figures as directional guidance only: the "
        "causal deflator is portfolio-level, so campaign-level uncertainty is "
        "not statistically identified. Use the portfolio iROAS 95% CI "
        f"[{cal['incremental_roas_ci_low']:.2f}x, {cal['incremental_roas_ci_high']:.2f}x] "
        "as the uncertainty basis."
    )
    return " ".join(lines)
