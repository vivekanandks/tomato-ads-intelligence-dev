"""Phase 3 regression tests: Q9 Boost AOV, CPC, dimensional breakdowns, time filters, and edge cases."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient

from app.api.main import app
from app.api.sql_guard import validate_readonly_sql

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "tomato_ads.duckdb"


def _exec(sql: str):
    ok, reason = validate_readonly_sql(sql)
    assert ok, f"SQL guard rejected query: {reason}"
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        cur = con.execute(sql)
        return cur.fetchall(), [d[0] for d in cur.description]
    finally:
        con.close()


# ---------------------------------------------------------------------------
# 1. Q9 — Boost restaurant AOV before vs after launch & Boost vs Non-Boost
# ---------------------------------------------------------------------------


def test_q9_post_launch_boost_vs_non_boost_aov():
    client = TestClient(app)
    resp = client.post(
        "/api/ask",
        json={"question": "After launch, is the average order value different at restaurants that ran Boost?"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["value"] == pytest.approx(-0.43, abs=0.01)
    rows, cols = _exec(data["sql"])
    rec = dict(zip(cols, rows[0]))
    assert float(rec["boost_post_launch_aov"]) == pytest.approx(570.85, abs=0.01)
    assert float(rec["non_boost_post_launch_aov"]) == pytest.approx(571.28, abs=0.01)
    assert float(rec["post_launch_boost_vs_non_boost_diff_inr"]) == pytest.approx(-0.43, abs=0.01)
    assert "570.85" in data["answer"] and "571.28" in data["answer"]


def test_q9_boost_aov_before_versus_after_launch():
    client = TestClient(app)
    resp = client.post(
        "/api/ask",
        json={"question": "What was Boost restaurant AOV before versus after launch?"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["value"] == pytest.approx(-10.47, abs=0.01)
    rows, cols = _exec(data["sql"])
    rec = dict(zip(cols, rows[0]))
    assert float(rec["boost_pre_launch_aov"]) == pytest.approx(581.32, abs=0.01)
    assert float(rec["boost_post_launch_aov"]) == pytest.approx(570.85, abs=0.01)
    assert float(rec["boost_pre_vs_post_diff_inr"]) == pytest.approx(-10.47, abs=0.01)
    assert "581.32" in data["answer"] and "570.85" in data["answer"]


# ---------------------------------------------------------------------------
# 2. Cost Per Click (CPC) — overall, highest city, breakdown, filtered
# ---------------------------------------------------------------------------


def test_cpc_overall_highest_and_breakdown():
    client = TestClient(app)

    overall = client.post("/api/ask", json={"question": "What is the overall CPC of Boost?"}).json()
    assert overall["value"] == pytest.approx(9.6591, abs=1e-4)
    rows, _ = _exec(overall["sql"])
    assert float(rows[0][0]) == pytest.approx(overall["value"], abs=1e-6)

    highest = client.post("/api/ask", json={"question": "Which city has the highest cost per click?"}).json()
    assert highest["value"] == pytest.approx(9.9288, abs=1e-4)
    assert "Mumbai" in highest["answer"]

    by_city = client.post("/api/ask", json={"question": "Show cost per click by city"}).json()
    assert by_city["value"] is None
    rows, cols = _exec(by_city["sql"])
    assert len(rows) == 9
    assert "cpc" in cols
    assert sum(int(r[1]) for r in rows) == 804876

    filtered = client.post("/api/ask", json={"question": "What was Boost CPC in Mumbai in August?"}).json()
    assert isinstance(filtered["value"], float) and filtered["value"] > 0
    rows, _ = _exec(filtered["sql"])
    assert float(rows[0][0]) == pytest.approx(filtered["value"], abs=1e-6)


# ---------------------------------------------------------------------------
# 3. Dimensional breakdowns & time/segment filters
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "question,expected_rows",
    [
        ("Show GMV by city", 9),
        ("Show ad spend by cuisine", 8),
        ("Show conversion rate by cuisine", 8),
        ("Show orders by payment method", 4),
        ("Show GMV by week", 26),
        ("Show attributed ROAS by city", 9),
        ("Show payment failure rate by platform", 3),
    ],
)
def test_dimensional_breakdowns_execute_and_reconcile(question, expected_rows):
    client = TestClient(app)
    resp = client.post("/api/ask", json={"question": question})
    assert resp.status_code == 200
    data = resp.json()
    assert data["value"] is None
    assert data["sql"]
    rows, _ = _exec(data["sql"])
    assert len(rows) == expected_rows
    assert len(data["rows"]) == expected_rows


def test_time_and_segment_filters_reconcile():
    client = TestClient(app)

    w21_all = client.post("/api/ask", json={"question": "What was total GMV in Week 21?"}).json()
    assert w21_all["value"] == pytest.approx(17270468.0, abs=1.0)

    w21_kol = client.post("/api/ask", json={"question": "What was Kolkata GMV in Week 21?"}).json()
    assert w21_kol["value"] == pytest.approx(1495020.0, abs=1.0)

    w21_range = client.post(
        "/api/ask",
        json={"question": "What was Kolkata GMV between 2026-08-24 and 2026-08-30?"},
    ).json()
    assert w21_range["value"] == pytest.approx(1495020.0, abs=1.0)

    kol_upi_pf = client.post(
        "/api/ask",
        json={"question": "What was the UPI payment failure rate in Kolkata in Week 21?"},
    ).json()
    assert kol_upi_pf["value"] == pytest.approx(0.261756, abs=1e-5)
    rows, _ = _exec(kol_upi_pf["sql"])
    assert float(rows[0][0]) == pytest.approx(kol_upi_pf["value"], abs=1e-6)

    kol_and_upi_pf = client.post(
        "/api/ask",
        json={"question": "What was the UPI payment failure rate on android in Kolkata in Week 21?"},
    ).json()
    assert isinstance(kol_and_upi_pf["value"], float) and kol_and_upi_pf["value"] > 0.35
    rows, _ = _exec(kol_and_upi_pf["sql"])
    assert float(rows[0][0]) == pytest.approx(kol_and_upi_pf["value"], abs=1e-6)


# ---------------------------------------------------------------------------
# 4. Edge cases: out-of-range dates, unsupported grains, NULL denominators
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "question",
    [
        "What was GMV in Week 40?",
        "What was ad spend in January?",
        "What was GMV in 2024?",
        "Show CTR by payment method",
        "Show CTR by platform",
        "What is CPC by payment method?",
    ],
)
def test_unsupported_grain_and_out_of_range_time_refused(question):
    client = TestClient(app)
    data = client.post("/api/ask", json={"question": question}).json()
    assert data["value"] is None
    assert data["sql"] == ""
    assert data.get("refused") is True


def test_zero_denominator_ctr_before_boost_launch_handled_gracefully():
    client = TestClient(app)
    # Boost launched June 2026, so April 2026 has 0 impressions -> NULL CTR
    data = client.post("/api/ask", json={"question": "What was Boost CTR in April?"}).json()
    assert data["value"] is None
    assert data["sql"]
    rows, _ = _exec(data["sql"])
    assert rows[0][0] is None


def test_modal_verb_may_not_misparsed_as_month_may():
    client = TestClient(app)
    data = client.post("/api/ask", json={"question": "How many restaurants may have run Boost?"}).json()
    assert data["value"] == 411
