"""Automated tests for M4 (root cause), M5 (API/dashboards/SQL guard),
M6 (20-question eval), and M7 (executive PDF & deployment artifacts).
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.api.main import app
from app.api.sql_guard import validate_readonly_sql


REPO_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# M4 — Week-21 Kolkata Root Cause
# ---------------------------------------------------------------------------


def test_m4_root_cause_summary_and_lmdi_exact():
    s = json.loads(
        (REPO_ROOT / "analysis" / "04_root_cause" / "root_cause_summary.json").read_text(encoding="utf-8")
    )
    assert s["city"] == "Kolkata"
    assert s["total_change_inr"] == pytest.approx(-391147.0, abs=0.01)
    contrib_sum = sum(v["gmv_contribution_inr"] for v in s["lmdi_factors"].values())
    assert contrib_sum == pytest.approx(s["total_change_inr"], abs=1.0)
    assert s["android_740_upi_failures"] == 606
    assert s["android_740_upi_attempts"] == 940
    assert s["android_740_upi_fail_rate_pct"] == pytest.approx(64.47, abs=0.01)


# ---------------------------------------------------------------------------
# M5 — SQL Read-Only Guard, Semantic Layer & FastAPI Contract
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "sql,expected_ok",
    [
        ("SELECT COUNT(*) FROM fct_orders", True),
        ("WITH x AS (SELECT * FROM fct_orders) SELECT COUNT(*) FROM x", True),
        ("DROP TABLE fct_orders", False),
        ("DELETE FROM fct_orders WHERE 1=1", False),
        ("SELECT * FROM fct_orders; DROP TABLE dim_cities", False),
        ("SELECT * FROM fct_orders -- comment", False),
        ("SELECT * FROM secret_table", False),
        ("PRAGMA table_info('fct_orders')", False),
    ],
)
def test_sql_guard(sql, expected_ok):
    ok, _ = validate_readonly_sql(sql)
    assert ok is expected_ok


def test_api_health_metrics_and_dashboards():
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert "metrics" in client.get("/api/metrics").json()
    ads = client.get("/api/dashboard/ads")
    assert ads.status_code == 200
    k = ads.json()["kpis"]
    assert k["attributed_roas"] == pytest.approx(3.1099, abs=1e-3)
    assert k["incremental_roas"] == pytest.approx(0.9814, abs=1e-3)
    rest = client.get("/api/dashboard/restaurant?city=Kolkata&boost_only=true")
    assert rest.status_code == 200
    assert client.get("/").status_code == 200


def test_api_ask_exact_contract():
    client = TestClient(app)
    resp = client.post("/api/ask", json={"question": "What was total GMV?"})
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data["answer"], str)
    assert isinstance(data["value"], (int, float))
    assert isinstance(data["sql"], str) and data["sql"].upper().startswith("SELECT")
    assert data["value"] == pytest.approx(438146397.0, abs=1.0)

    refusal = client.post("/api/ask", json={"question": "DROP TABLE fct_orders;"})
    assert refusal.status_code == 200
    rdata = refusal.json()
    assert rdata["value"] is None
    assert rdata["sql"] == ""


# ---------------------------------------------------------------------------
# M6 — 20-Question Evaluation Suite
# ---------------------------------------------------------------------------


def test_m6_evaluation_20_of_20_passed():
    df = pd.read_csv(REPO_ROOT / "analysis" / "05_ai_analyst_eval" / "ai_analyst_eval_results.csv")
    assert len(df) >= 20
    # Original 20 questions (E01-E20) all pass, plus all expanded regression questions
    orig20 = df[df["id"].isin([f"E{i:02d}" for i in range(1, 21)])]
    assert len(orig20) == 20
    assert int(orig20["passed"].sum()) == 20
    assert int(df["passed"].sum()) == len(df)


# ---------------------------------------------------------------------------
# M7 — Executive PDF & Deployment Config
# ---------------------------------------------------------------------------


def test_m7_artifacts_exist():
    pdf = REPO_ROOT / "docs" / "Tomato_Ads_Executive_Readout.pdf"
    assert pdf.exists() and pdf.stat().st_size > 10_000
    assert (REPO_ROOT / "Dockerfile").exists()
    assert (REPO_ROOT / "Procfile").exists()
    assert (REPO_ROOT / "docs" / "DEPLOYMENT.md").exists()
