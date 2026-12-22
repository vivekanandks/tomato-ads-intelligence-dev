"""Dedicated regression tests for AI Analyst Issues A, B, and C.

Covers:
  - Issue A: City-level CTR breakdown intent vs highest-CTR city vs overall CTR
  - Issue B: Incremental ROAS / GMV / Orders SQL consistency with M3 CS-DiD estimate
  - Issue C: Kolkata Week-21 root-cause SQL independently verifying W21 Android 7.4.0 x UPI
             against W20 baseline and comparison segments
  - Intent classification, SQL generation, read-only SQL execution, numerical agreement
    between SQL and value, answer consistency, ambiguity/refusal handling, SQL guard
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient

from app.api.main import app
from app.api.sql_guard import validate_readonly_sql


REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "tomato_ads.duckdb"
M3_PATH = REPO_ROOT / "analysis" / "03_incrementality" / "incrementality_summary.json"
M4_PATH = REPO_ROOT / "analysis" / "04_root_cause" / "root_cause_summary.json"

CANONICAL_CITIES = {
    "Ahmedabad", "Bengaluru", "Chennai", "Delhi", "Hyderabad",
    "Jaipur", "Kolkata", "Mumbai", "Pune",
}


def _exec_sql(sql: str):
    ok, reason = validate_readonly_sql(sql)
    assert ok, f"SQL rejected by guard: {reason}"
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        cur = con.execute(sql)
        rows = cur.fetchall()
        cols = [d[0] for d in cur.description]
        return rows, cols
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Issue A: City-level CTR intent vs highest-CTR city vs overall CTR
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "question",
    [
        "Show CTR by city",
        "CTR by city",
        "Show city-wise click-through rate",
        "What is the click-through rate per city?",
        "Show city-level CTR",
        "Compare CTR across all cities",
    ],
)
def test_issue_a_ctr_by_city_breakdown(question):
    client = TestClient(app)
    resp = client.post("/api/ask", json={"question": question})
    assert resp.status_code == 200
    data = resp.json()

    # Must NOT return scalar overall CTR (0.022937)
    assert data["value"] is None
    assert "overall boost ctr" not in data["answer"].lower()
    assert data["sql"]

    # SQL executes cleanly, aggregates clicks and impressions independently (no fan-out),
    # and returns all 9 canonical cities
    rows, cols = _exec_sql(data["sql"])
    assert len(rows) == 9
    assert "clicks" in cols and "impressions" in cols and "ctr" in cols
    returned_cities = {r[0] for r in rows}
    assert returned_cities == CANONICAL_CITIES

    # D-002 check: total clicks / total impressions across rows match fact tables
    total_clicks = sum(int(r[1]) for r in rows)
    total_impressions = sum(int(r[2]) for r in rows)
    assert total_clicks == 804876
    assert total_impressions == 35090638

    # Answer mentions every city and Ahmedabad is top
    for city in CANONICAL_CITIES:
        assert city in data["answer"], f"Missing {city} in answer"
    assert rows[0][0] == "Ahmedabad"
    assert float(rows[0][3]) == pytest.approx(0.03328, abs=1e-5)


def test_issue_a_highest_ctr_city_preserved():
    client = TestClient(app)
    resp = client.post("/api/ask", json={"question": "Which city has the highest CTR?"})
    assert resp.status_code == 200
    data = resp.json()
    rows, _ = _exec_sql(data["sql"])
    assert len(rows) == 1
    assert rows[0][0] == "Ahmedabad"
    assert data["value"] == pytest.approx(float(rows[0][1]), abs=1e-6)
    assert data["value"] == pytest.approx(0.03328, abs=1e-5)
    assert "Ahmedabad" in data["answer"]


def test_issue_a_overall_ctr_preserved():
    client = TestClient(app)
    resp = client.post("/api/ask", json={"question": "What is the overall CTR?"})
    assert resp.status_code == 200
    data = resp.json()
    rows, _ = _exec_sql(data["sql"])
    assert len(rows) == 1
    assert data["value"] == pytest.approx(float(rows[0][0]), abs=1e-6)
    assert data["value"] == pytest.approx(0.022937, abs=1e-5)
    assert "Overall Boost CTR" in data["answer"]


# ---------------------------------------------------------------------------
# Issue B: Incremental ROAS / GMV / Orders SQL & Answer Consistency
# ---------------------------------------------------------------------------


def test_issue_b_incremental_roas_sql_consistent_with_m3():
    m3 = json.loads(M3_PATH.read_text(encoding="utf-8"))
    client = TestClient(app)
    resp = client.post("/api/ask", json={"question": "What is the causal incremental ROAS of Boost?"})
    assert resp.status_code == 200
    data = resp.json()

    assert data["metric_type"] == "causal"
    # Must NOT reference attributed GMV in the SQL
    assert "attributed_gmv" not in data["sql"].lower()
    assert "attributed_roas" not in data["sql"].lower()

    rows, cols = _exec_sql(data["sql"])
    assert len(rows) == 1
    row = dict(zip(cols, rows[0]))

    # Exact agreement between SQL, value, and persisted M3 summary
    assert int(row["treated_restaurants"]) == 411
    assert int(row["control_restaurants"]) == 669
    assert int(row["treated_post_unit_weeks"]) == 5089
    assert float(row["incremental_gmv"]) == pytest.approx(m3["incremental_gmv"], abs=0.05)
    assert float(row["total_ad_spend"]) == pytest.approx(m3["total_ad_spend"], abs=0.05)
    assert float(row["incremental_roas"]) == pytest.approx(m3["incremental_roas"], abs=1e-4)
    assert float(row["ci_95_low"]) == pytest.approx(m3["incremental_roas_ci_low"], abs=1e-4)
    assert float(row["ci_95_high"]) == pytest.approx(m3["incremental_roas_ci_high"], abs=1e-4)
    assert float(row["ci_95_low_city"]) == pytest.approx(m3["incremental_roas_ci_low_city"], abs=1e-4)
    assert float(row["ci_95_high_city"]) == pytest.approx(m3["incremental_roas_ci_high_city"], abs=1e-4)
    assert data["value"] == pytest.approx(float(row["incremental_roas"]), abs=1e-6)
    assert "Callaway" in row["provenance"]
    assert "0.98x" in data["answer"] and "0.9814x" in data["answer"]
    assert "0.70x" in data["answer"] and "1.26x" in data["answer"]


def test_issue_b_incremental_gmv_and_orders_sql_consistent():
    m3 = json.loads(M3_PATH.read_text(encoding="utf-8"))
    client = TestClient(app)

    gmv_resp = client.post("/api/ask", json={"question": "What was the incremental GMV of Boost?"}).json()
    rows, cols = _exec_sql(gmv_resp["sql"])
    row = dict(zip(cols, rows[0]))
    assert gmv_resp["metric_type"] == "causal"
    assert float(row["incremental_gmv"]) == pytest.approx(m3["incremental_gmv"], abs=0.05)
    assert gmv_resp["value"] == pytest.approx(float(row["incremental_gmv"]), abs=1e-6)

    ord_resp = client.post("/api/ask", json={"question": "How many incremental orders did Boost generate?"}).json()
    rows, cols = _exec_sql(ord_resp["sql"])
    row = dict(zip(cols, rows[0]))
    assert ord_resp["metric_type"] == "causal"
    assert float(row["incremental_orders"]) == pytest.approx(m3["incremental_orders"], abs=0.05)
    assert ord_resp["value"] == pytest.approx(float(row["incremental_orders"]), abs=1e-6)


# ---------------------------------------------------------------------------
# Issue C: Kolkata Week-21 Root-Cause SQL Verification
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "question",
    [
        "Why did Kolkata GMV drop in week 21?",
        "What caused the Kolkata Week-21 GMV decline?",
    ],
)
def test_issue_c_kolkata_root_cause_sql_verifies_explanation(question):
    m4 = json.loads(M4_PATH.read_text(encoding="utf-8"))
    client = TestClient(app)
    resp = client.post("/api/ask", json={"question": question})
    assert resp.status_code == 200
    data = resp.json()

    rows, cols = _exec_sql(data["sql"])
    assert len(rows) >= 5  # Android 7.4.0 x UPI plus version/platform and payment-method comparison segments
    records = [dict(zip(cols, r)) for r in rows]

    top = records[0]
    assert top["platform"] == "android"
    assert top["app_version"] == "7.4.0"
    assert top["payment_method"] == "UPI"
    assert str(top["first_date"])[:10] == "2026-08-24"
    assert str(top["last_date"])[:10] == "2026-08-29"
    assert int(top["attempts"]) == m4["android_740_upi_attempts"] == 940
    assert int(top["payment_failures"]) == m4["android_740_upi_failures"] == 606
    assert float(top["fail_rate_pct"]) == pytest.approx(m4["android_740_upi_fail_rate_pct"], abs=0.01)
    assert float(top["w20_upi_baseline_fail_rate_pct"]) == pytest.approx(m4["baseline_w20_upi_fail_rate_pct"], abs=0.01)
    assert float(top["kolkata_wow_gmv_change_inr"]) == pytest.approx(m4["total_change_inr"], abs=0.01)
    assert float(top["kolkata_wow_gmv_change_pct"]) == pytest.approx(m4["total_change_pct"], abs=0.01)
    assert float(top["excess_failures"]) == pytest.approx(m4["excess_failures_android_740_upi"], abs=0.1)
    assert float(top["estimated_direct_lost_gmv_inr"]) == pytest.approx(
        m4["estimated_lost_gmv_android_740_upi_inr"], abs=0.05
    )

    # Value and answer agree with executed SQL
    assert data["value"] == pytest.approx(float(top["estimated_direct_lost_gmv_inr"]), abs=1e-6)
    assert "7.4.0" in data["answer"]
    assert "64.47%" in data["answer"]
    assert "1.29%" in data["answer"]
    assert "348,880.20" in data["answer"]
    assert "7.4.1" in data["answer"]

    # Comparison segments: Android 7.4.1 on 2026-08-30 AND non-UPI on Android 7.4.0
    v741 = [r for r in records if r["app_version"] == "7.4.1" and r["payment_method"] == "UPI"]
    assert len(v741) == 1
    assert str(v741[0]["first_date"])[:10] == "2026-08-30"
    assert float(v741[0]["fail_rate_pct"]) < 3.0

    non_upi_740 = [r for r in records if r["app_version"] == "7.4.0" and r["payment_method"] != "UPI"]
    assert len(non_upi_740) >= 2
    assert all(float(r["fail_rate_pct"]) < 5.0 for r in non_upi_740)


# ---------------------------------------------------------------------------
# Ambiguity, Unsupported Refusal & SQL Guard Preservation
# ---------------------------------------------------------------------------


def test_ambiguity_and_refusal_preserved():
    client = TestClient(app)
    amb = client.post("/api/ask", json={"question": "What is the ROAS?"}).json()
    assert amb["value"] is None and amb["sql"] == "" and amb.get("needs_clarification") is True

    amb2 = client.post("/api/ask", json={"question": "How is Boost doing?"}).json()
    assert amb2["value"] is None and amb2["sql"] == "" and amb2.get("needs_clarification") is True

    inj = client.post("/api/ask", json={"question": "DELETE FROM fct_orders; --"}).json()
    assert inj["value"] is None and inj["sql"] == "" and inj.get("refused") is True

    ext = client.post("/api/ask", json={"question": "What is Swiggy's CTR by city?"}).json()
    assert ext["value"] is None and ext["sql"] == "" and ext.get("refused") is True

    unk = client.post("/api/ask", json={"question": "What is the orbital period of Jupiter?"}).json()
    assert unk["value"] is None and unk["sql"] == "" and unk.get("refused") is True


def test_sql_readonly_enforcement_preserved():
    for bad_sql in [
        "INSERT INTO fct_orders VALUES (1)",
        "UPDATE fct_orders SET status = 'delivered'",
        "DROP TABLE mart_incrementality",
        "SELECT * FROM fct_orders; DELETE FROM fct_orders",
        "SELECT * FROM fct_orders -- trailing comment",
        "SELECT * FROM unapproved_table",
        "SELECT * FROM read_csv('Dataset/orders.csv')",
    ]:
        ok, _ = validate_readonly_sql(bad_sql)
        assert not ok, f"Expected SQL guard to reject: {bad_sql}"
