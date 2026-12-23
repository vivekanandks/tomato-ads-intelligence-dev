"""Tests for the Budget Optimizer analytical module.

Covers:
  - Budget constraint enforcement / total allocation reconciliation
  - Per-campaign minimum and maximum constraints
  - Invalid input handling
  - Reproducibility (deterministic output)
  - Scenario comparison across objectives
  - No fabricated campaign-level causal returns (uses portfolio-level CS-DiD only)
"""

from __future__ import annotations

import pytest

from app.api import optimizer

TOTAL_BUDGET = 21395200.0  # sum of scheduled flight budgets (daily_budget x duration)


def _baseline():
    return optimizer.fetch_campaign_baseline()


def test_budget_constraint_enforcement():
    """Total proposed allocation must equal the available budget (reconciled)."""
    base = _baseline()
    total = float(base["allocated_budget"].sum())
    res = optimizer.run_optimization(
        total_budget=total, objective="maximize_incremental_gmv"
    )
    k = res["kpis"]
    assert abs(k["proposed_allocation"] - total) < 1.0
    assert abs(k["proposed_allocation"] - k["total_available_budget"]) < 1.0


def test_min_and_max_constraints():
    """Every campaign stays within [current*(1-max_dec), current*(1+max_inc)]."""
    base = _baseline()
    total = float(base["allocated_budget"].sum())
    cur = dict(zip(base["campaign_id"], base["allocated_budget"]))
    res = optimizer.run_optimization(
        total_budget=total,
        max_increase_pct=0.20,
        max_decrease_pct=0.20,
        min_allocation=0.0,
    )
    for row in res["allocation_table"]:
        cb = cur[row["campaign_id"]]
        assert row["recommended_budget"] <= cb * 1.20 + 1e-6
        assert row["recommended_budget"] >= cb * 0.80 - 1e-6
        assert row["recommended_budget"] >= 0.0


def test_min_allocation_floor():
    """No campaign falls below the absolute minimum allocation (feasible floor)."""
    res = optimizer.run_optimization(
        total_budget=TOTAL_BUDGET, min_allocation=10000.0
    )
    for row in res["allocation_table"]:
        assert row["recommended_budget"] >= 10000.0 - 1e-6


def test_invalid_input_handling():
    with pytest.raises(ValueError):
        optimizer.run_optimization(total_budget=-100.0)
    with pytest.raises(ValueError):
        optimizer.run_optimization(total_budget=100.0, objective="bogus")
    with pytest.raises(ValueError):
        optimizer.run_optimization(total_budget=100.0, max_increase_pct=5.0)
    with pytest.raises(ValueError):
        optimizer.run_optimization(total_budget=100.0, response_alpha=2.0)


def test_reproducibility():
    """Same inputs produce identical outputs (deterministic, no RNG drift)."""
    r1 = optimizer.run_optimization(total_budget=TOTAL_BUDGET)
    r2 = optimizer.run_optimization(total_budget=TOTAL_BUDGET)
    assert r1["kpis"] == r2["kpis"]
    assert r1["allocation_table"] == r2["allocation_table"]
    assert r1["scenarios"] == r2["scenarios"]


def test_scenario_comparison():
    """All four objectives are evaluated and exactly one is selected."""
    res = optimizer.run_optimization(total_budget=TOTAL_BUDGET)
    objs = {s["objective"] for s in res["scenarios"]}
    assert objs == set(optimizer.OBJECTIVES)
    selected = [s for s in res["scenarios"] if s["is_selected"]]
    assert len(selected) == 1
    assert selected[0]["objective"] == res["objective"]


def test_city_filter_scopes_campaigns():
    base = optimizer.fetch_campaign_baseline(city="Pune")
    total = float(base["allocated_budget"].sum())
    # min_allocation=0 keeps every current allocation within [lo, hi], so the
    # sum of current allocations is feasible for the filtered campaign set.
    res = optimizer.run_optimization(
        total_budget=total, min_allocation=0.0, city="Pune"
    )
    assert res["city"] == "Pune"
    for row in res["allocation_table"]:
        assert row["city"] == "Pune"


def test_no_fabricated_campaign_level_causal_returns():
    """Campaign-level returns are deflated from attributed via the portfolio
    causal/attributed ROAS ratio (never presented as campaign-level causal)."""
    res = optimizer.run_optimization(total_budget=TOTAL_BUDGET)
    cal = res["calibration"]
    assert cal["portfolio_causal_iroas"] < cal["portfolio_attributed_roas"]
    assert 0.0 < cal["causal_deflator_delta"] < 1.0
    # Uncertainty band is propagated from the portfolio iROAS 95% CI.
    lo, hi = res["kpis"]["est_incremental_gmv_ci_low"], res["kpis"]["est_incremental_gmv_ci_high"]
    assert lo < res["kpis"]["est_incremental_gmv_proposed"] < hi


def _feasible_window():
    """Return (baseline, lo_sum, hi_sum) for the full campaign set at defaults."""
    base = _baseline()
    lo, hi = optimizer._feasibility_bounds(
        base,
        optimizer.DEFAULT_MAX_INCREASE_PCT,
        optimizer.DEFAULT_MAX_DECREASE_PCT,
        optimizer.DEFAULT_MIN_ALLOCATION,
    )
    return base, float(lo.sum()), float(hi.sum())


def test_budget_below_min_feasible():
    _, lo_sum, _ = _feasible_window()
    with pytest.raises(ValueError, match="minimum feasible"):
        optimizer.run_optimization(total_budget=lo_sum - 1.0)


def test_budget_above_max_feasible():
    _, _, hi_sum = _feasible_window()
    with pytest.raises(ValueError, match="maximum feasible"):
        optimizer.run_optimization(total_budget=hi_sum + 1.0)


def test_exactly_min_feasible_budget():
    base, lo_sum, _ = _feasible_window()
    res = optimizer.run_optimization(
        total_budget=lo_sum, min_allocation=optimizer.DEFAULT_MIN_ALLOCATION
    )
    k = res["kpis"]
    assert abs(k["proposed_allocation"] - lo_sum) < optimizer.RECONCILIATION_TOLERANCE
    assert abs(k["proposed_allocation"] - k["total_available_budget"]) < 1.0


def test_exactly_max_feasible_budget():
    _, _, hi_sum = _feasible_window()
    res = optimizer.run_optimization(total_budget=hi_sum)
    k = res["kpis"]
    assert abs(k["proposed_allocation"] - hi_sum) < optimizer.RECONCILIATION_TOLERANCE


def test_feasible_intermediate_budget():
    _, lo_sum, hi_sum = _feasible_window()
    total = 0.5 * (lo_sum + hi_sum)
    res = optimizer.run_optimization(total_budget=total)
    k = res["kpis"]
    assert abs(k["proposed_allocation"] - total) < optimizer.RECONCILIATION_TOLERANCE


def test_budget_reconciliation_within_tolerance_all_objectives():
    base, lo_sum, hi_sum = _feasible_window()
    total = 0.5 * (lo_sum + hi_sum)
    for obj in optimizer.OBJECTIVES:
        res = optimizer.run_optimization(total_budget=total, objective=obj)
        k = res["kpis"]
        assert abs(k["proposed_allocation"] - total) < optimizer.RECONCILIATION_TOLERANCE


def test_campaign_min_max_constraints_at_feasible_budget():
    _, lo_sum, hi_sum = _feasible_window()
    total = 0.5 * (lo_sum + hi_sum)
    base = _baseline()
    cur = dict(zip(base["campaign_id"], base["allocated_budget"]))
    res = optimizer.run_optimization(total_budget=total)
    for row in res["allocation_table"]:
        cb = cur[row["campaign_id"]]
        lo_i = max(optimizer.DEFAULT_MIN_ALLOCATION, cb * 0.5)
        hi_i = cb * 1.5
        assert lo_i - 1e-6 <= row["recommended_budget"] <= hi_i + 1e-6


def test_per_campaign_infeasible_bounds_rejected_even_when_aggregate_feasible():
    # max_inc=0, max_dec=0.2, min_alloc=10000 creates lo_i > hi_i for 4 campaigns
    # even though sum(lo) <= total <= sum(hi). Must raise ValueError explicitly.
    with pytest.raises(ValueError, match="Infeasible per-campaign constraints"):
        optimizer.run_optimization(
            total_budget=TOTAL_BUDGET,
            max_increase_pct=0.0,
            max_decrease_pct=0.2,
            min_allocation=10000.0,
        )


def test_reconcile_budget_bounded_with_zero_weights():
    import numpy as np

    lo = np.array([100.0, 100.0, 100.0])
    hi = np.array([500.0, 500.0, 500.0])
    k = np.zeros(3)
    alloc = optimizer._reconcile_budget(lo.copy(), lo, hi, 900.0, k)
    assert abs(float(alloc.sum()) - 900.0) < 1e-6
    assert np.all(alloc >= lo - 1e-6) and np.all(alloc <= hi + 1e-6)


def test_city_filtered_feasibility_all_objectives():
    base = optimizer.fetch_campaign_baseline(city="Pune")
    lo, hi = optimizer._feasibility_bounds(base, 0.5, 0.5, 1000.0)
    lo_sum, hi_sum = float(lo.sum()), float(hi.sum())
    mid = 0.5 * (lo_sum + hi_sum)
    for obj in optimizer.OBJECTIVES:
        res = optimizer.run_optimization(total_budget=mid, objective=obj, city="Pune")
        assert abs(res["kpis"]["proposed_allocation"] - mid) < optimizer.RECONCILIATION_TOLERANCE
    with pytest.raises(ValueError, match="minimum feasible"):
        optimizer.run_optimization(total_budget=lo_sum - 1.0, city="Pune")
    with pytest.raises(ValueError, match="maximum feasible"):
        optimizer.run_optimization(total_budget=hi_sum + 1.0, city="Pune")


def test_optimizer_summary_invalid_city_returns_400():
    from fastapi.testclient import TestClient
    from app.api.main import app

    client = TestClient(app)
    resp = client.get("/api/optimizer/summary?city=Atlantis")
    assert resp.status_code == 400
    assert "error" in resp.json()


def test_optimizer_assumptions_explain_scheduled_vs_realized():
    res = optimizer.run_optimization(total_budget=TOTAL_BUDGET)
    text = res["assumptions"].lower()
    assert "scheduled flight budget" in text
    assert "7.77m" in text or "actual realized" in text
    assert "portfolio-deflated historical average roas" in text
