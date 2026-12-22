"""Phase 2 regression tests: single-restaurant dashboard isolation, metrics, and edge cases."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient

from app.api.main import app

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "tomato_ads.duckdb"


def test_restaurant_selector_directory_exposes_no_peer_metrics():
    client = TestClient(app)
    resp = client.get("/api/restaurants")
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 1080
    assert len(body["options"]) == 1080
    allowed_keys = {"restaurant_id", "name", "city", "cuisine", "has_boost_campaign"}
    forbidden_keys = {"ad_spend", "gmv", "total_gmv", "orders", "clicks", "impressions", "ctr", "attributed_roas"}
    for opt in body["options"]:
        assert set(opt.keys()) == allowed_keys
        assert forbidden_keys.isdisjoint(opt.keys())


def test_single_boost_restaurant_metrics_reconcile_and_isolated():
    client = TestClient(app)
    resp = client.get("/api/dashboard/restaurant?restaurant_id=RCHE093")
    assert resp.status_code == 200
    body = resp.json()

    # Must not expose multi-restaurant listings or cross-restaurant aggregates
    assert "restaurants" not in body
    assert "summary" not in body
    assert body["restaurant"]["restaurant_id"] == "RCHE093"
    assert body["restaurant"]["has_boost_campaign"] is True
    assert "demonstration-level" in body["access_note"].lower()

    m = body["metrics"]
    for required_key in (
        "ad_spend",
        "impressions",
        "clicks",
        "orders",
        "gmv",
        "ctr",
        "conversion_rate",
        "attributed_roas",
    ):
        assert required_key in m

    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        exp_spend, exp_clicks = con.execute(
            "SELECT ROUND(SUM(cost_inr), 2), COUNT(*) FROM fct_ad_clicks WHERE restaurant_id = 'RCHE093'"
        ).fetchone()
        exp_imp = con.execute(
            "SELECT SUM(impressions) FROM fct_ad_impressions WHERE restaurant_id = 'RCHE093'"
        ).fetchone()[0]
        exp_deliv, exp_gmv = con.execute(
            "SELECT COUNT(*) FILTER (WHERE status = 'delivered'), ROUND(SUM(delivered_gmv), 2) "
            "FROM fct_orders WHERE restaurant_id = 'RCHE093'"
        ).fetchone()
        exp_attr_ord, exp_attr_gmv = con.execute(
            "SELECT COUNT(DISTINCT order_id), ROUND(SUM(order_delivered_gmv), 2) "
            "FROM int_attribution WHERE restaurant_id = 'RCHE093'"
        ).fetchone()
    finally:
        con.close()

    assert m["ad_spend"] == pytest.approx(float(exp_spend), abs=0.01)
    assert m["ad_spend"] == pytest.approx(40783.67, abs=0.01)
    assert m["clicks"] == int(exp_clicks) == 3345
    assert m["impressions"] == int(exp_imp)
    assert m["orders"] == int(exp_deliv)
    assert m["gmv"] == pytest.approx(float(exp_gmv), abs=0.01)
    assert m["ctr"] == pytest.approx(int(exp_clicks) / int(exp_imp), abs=1e-6)
    assert m["conversion_rate"] == pytest.approx(int(exp_attr_ord) / int(exp_clicks), abs=1e-6)
    assert m["attributed_roas"] == pytest.approx(float(exp_attr_gmv) / float(exp_spend), abs=1e-4)

    # Weekly series scoped strictly to RCHE093
    assert len(body["weekly"]) == 26
    assert sum(w["gmv"] for w in body["weekly"]) == pytest.approx(m["gmv"], abs=0.05)
    assert sum(w["ad_spend"] for w in body["weekly"]) == pytest.approx(m["ad_spend"], abs=0.05)


def test_single_control_restaurant_handles_zero_ad_activity():
    client = TestClient(app)
    opts = client.get("/api/restaurants").json()["options"]
    control_id = next(o["restaurant_id"] for o in opts if not o["has_boost_campaign"])

    resp = client.get(f"/api/dashboard/restaurant?restaurant_id={control_id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["restaurant"]["restaurant_id"] == control_id
    assert body["restaurant"]["has_boost_campaign"] is False

    m = body["metrics"]
    assert m["ad_spend"] == 0.0
    assert m["impressions"] == 0
    assert m["clicks"] == 0
    assert m["ctr"] is None
    assert m["conversion_rate"] is None
    assert m["attributed_roas"] is None
    assert m["orders"] > 0
    assert m["gmv"] > 0


def test_restaurant_dashboard_not_found_and_injection_safe():
    client = TestClient(app)
    assert client.get("/api/dashboard/restaurant?restaurant_id=UNKNOWN999").status_code == 404
    assert client.get("/api/dashboard/restaurant?restaurant_id=' OR 1=1 --").status_code == 404

    html = client.get("/").text
    assert "restSelect" in html
    assert "Single-Restaurant View" in html
    assert "not authenticated production access control" in html
