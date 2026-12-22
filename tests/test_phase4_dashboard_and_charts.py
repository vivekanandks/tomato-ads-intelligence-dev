"""Phase 4 regression tests: weekly trends, budget utilization, ROAS CIs, W21 panel, and AI chart/table payloads."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.main import app


def test_ads_dashboard_weekly_trends_reconcile_without_fanout():
    client = TestClient(app)
    resp = client.get("/api/dashboard/ads")
    assert resp.status_code == 200
    body = resp.json()

    wt = body["weekly_trends"]
    assert len(wt) == 26
    assert [w["week_num"] for w in wt] == list(range(1, 27))
    assert sum(w["gmv"] for w in wt) == pytest.approx(438146397.0, abs=1.0)
    assert sum(w["ad_spend"] for w in wt) == pytest.approx(7774394.02, abs=0.5)
    assert sum(w["impressions"] for w in wt) == 35090638
    assert sum(w["clicks"] for w in wt) == 804876

    # Pre-launch weeks (e.g. Week 1) have 0 impressions -> CTR must be None (no divide-by-zero)
    assert wt[0]["impressions"] == 0
    assert wt[0]["ctr"] is None


def test_ads_dashboard_budget_utilization_reconciles():
    client = TestClient(app)
    bu = client.get("/api/dashboard/ads").json()["budget_utilization"]

    ov = bu["overall"]
    assert ov["campaigns"] == 411
    assert ov["allocated_budget_inr"] == pytest.approx(21395200.0, abs=1.0)
    assert ov["inflight_spend_inr"] == pytest.approx(7770833.48, abs=0.5)
    assert ov["total_spend_inr"] == pytest.approx(7774394.02, abs=0.5)
    assert ov["utilization_pct"] == pytest.approx(36.32, abs=0.05)

    assert len(bu["by_objective"]) == 2
    assert sum(o["campaigns"] for o in bu["by_objective"]) == 411
    assert len(bu["by_city"]) == 9
    assert sum(c["campaigns"] for c in bu["by_city"]) == 411


def test_ads_dashboard_roas_comparison_and_week21_incident():
    client = TestClient(app)
    body = client.get("/api/dashboard/ads").json()

    rc = body["roas_comparison"]
    assert "D-010" in rc["separation_policy"]
    assert rc["attributed"]["metric_type"] == "attributed"
    assert rc["attributed"]["value"] == pytest.approx(3.1099, abs=1e-3)
    assert rc["causal_incremental"]["metric_type"] == "causal"
    assert rc["causal_incremental"]["value"] == pytest.approx(0.9814, abs=1e-3)
    assert rc["causal_incremental"]["ci_95_restaurant_clustered"] == pytest.approx([0.7015, 1.2613], abs=1e-3)
    assert rc["causal_incremental"]["ci_95_city_clustered"] == pytest.approx([0.7851, 1.1777], abs=1e-3)

    w21 = body["week21_incident"]
    assert w21["city"] == "Kolkata"
    assert w21["total_change_inr"] == pytest.approx(-391147.0, abs=0.1)
    assert w21["total_change_pct"] == pytest.approx(-20.74, abs=0.01)
    assert w21["android_740_upi_attempts"] == 940
    assert w21["android_740_upi_failures"] == 606
    assert w21["estimated_lost_gmv_inr"] == pytest.approx(348880.2, abs=0.1)
    lmdi_sum = sum(f["gmv_contribution_inr"] for f in w21["lmdi_factors"].values())
    assert lmdi_sum == pytest.approx(-391147.0, abs=1.0)


def test_ui_and_ai_analyst_chart_table_contract_preserved():
    client = TestClient(app)
    html = client.get("/").text
    for panel_id in (
        "weeklyTrendChart",
        "roasComparePanel",
        "budgetPanel",
        "week21Panel",
        "askChart",
        "askTbl",
        "renderAskVisuals",
    ):
        assert panel_id in html

    for prompt in (
        "Show CTR by city",
        "What is the causal incremental ROAS of Boost?",
        "Why did Kolkata GMV drop in week 21?",
        "What was Boost restaurant AOV before versus after launch?",
    ):
        data = client.post("/api/ask", json={"question": prompt}).json()
        assert all(k in data for k in ("answer", "value", "sql"))
        assert isinstance(data["rows"], list) and len(data["rows"]) >= 1
