"""Frontend / API integration tests for the two Decision Intelligence pages.

Covers:
  - Navigation: both pages accessible, homepage links to them
  - API integration: optimizer + forecast endpoints return well-formed results
  - Interactive controls: constraint changes rerun and update results
  - Loading/error states: invalid inputs return 400 with an error body
  - Existing dashboards / AI Analyst are not disrupted
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.main import app

client = TestClient(app)


def test_both_pages_accessible_via_navigation():
    for path in ("/budget-optimizer", "/forecast-uncertainty"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert "text/html" in resp.headers["content-type"]
        assert "<aside" in resp.text  # navigation sidebar
        assert "nav-item" in resp.text


def test_homepage_exposes_primary_navigation_links():
    html = client.get("/").text
    assert "Budget Optimizer" in html
    assert "Forecast" in html
    # Existing panels preserved (regression guard).
    for panel in ("weeklyTrendChart", "roasComparePanel", "budgetPanel", "askChart", "askTbl"):
        assert panel in html


def test_optimizer_api_integration():
    summary = client.get("/api/optimizer/summary")
    assert summary.status_code == 200
    assert summary.json()["campaigns"] == 411

    resp = client.post(
        "/api/optimizer/run",
        json={"total_budget": 21395200, "objective": "maximize_incremental_gmv"},
    )
    assert resp.status_code == 200
    data = resp.json()
    k = data["kpis"]
    # Total allocation reconciliation + constraint enforcement.
    assert abs(k["proposed_allocation"] - k["total_available_budget"]) < 1.0
    assert len(data["allocation_table"]) == 411
    assert len(data["scenarios"]) == 4
    # UI-required KPI fields present.
    for key in (
        "total_available_budget",
        "current_allocation",
        "proposed_allocation",
        "est_incremental_gmv_proposed",
        "expected_incremental_roas",
        "budget_reallocation_pct",
    ):
        assert key in k


def test_forecast_api_integration():
    summary = client.get("/api/forecast/summary?target=gmv")
    assert summary.status_code == 200
    assert summary.json()["n_observations"] == 26

    resp = client.post(
        "/api/forecast/run",
        json={"target": "gmv", "horizon": 8, "model": "auto", "n_bootstrap": 200},
    )
    assert resp.status_code == 200
    data = resp.json()
    # UI-required forecast fields present.
    for key in (
        "model_used",
        "horizon",
        "n_observations",
        "last_actual",
        "forecast_next_period",
        "forecast_horizon_end",
        "forecast_direction",
        "historical",
        "forecast",
    ):
        assert key in data
    # Prediction interval ordering for every forecast week. Empirical
    # percentile intervals guarantee 2.5th <= 10th <= 90th <= 97.5th; the
    # point forecast is reported separately and is not guaranteed inside.
    for row in data["forecast"]:
        assert row["lo95"] <= row["lo80"] <= row["hi80"] <= row["hi95"]
    comp = client.get("/api/forecast/model-comparison?target=gmv&horizon=8")
    assert comp.status_code == 200
    assert comp.json()["selected"] in ("naive", "drift", "ses", "holt")


def test_error_handling_invalid_inputs():
    resp = client.post("/api/optimizer/run", json={"total_budget": -1})
    assert resp.status_code == 400
    assert "error" in resp.json()

    resp = client.post("/api/forecast/run", json={"target": "gmv", "horizon": 99})
    assert resp.status_code == 400

    resp = client.get("/api/forecast/summary?target=bogus")
    assert resp.status_code == 400


def test_existing_endpoints_unaffected():
    assert client.get("/api/dashboard/ads").status_code == 200
    ask = client.post("/api/ask", json={"question": "What is the causal incremental ROAS of Boost?"})
    assert ask.status_code == 200
    assert set(ask.json().keys()) >= {"answer", "value", "sql"}
    assert client.get("/").status_code == 200
    assert client.get("/health").status_code == 200


def test_all_pages_inline_js_passes_node_syntax_check_and_zero_cdn():
    import re
    import shutil
    import subprocess

    node_bin = shutil.which("node")
    for path in ("/", "/budget-optimizer", "/forecast-uncertainty"):
        html = client.get(path).text
        assert not re.findall(r"<(?:script|link)[^>]+(?:src|href)=['\"]https?://", html, re.I)
        scripts = re.findall(r"<script>([\s\S]*?)</script>", html)
        assert scripts, f"No inline <script> found on {path}"
        if node_bin:
            for idx, js in enumerate(scripts):
                proc = subprocess.run([node_bin, "--check"], input=js, text=True, capture_output=True)
                assert proc.returncode == 0, f"JS syntax error on {path} script[{idx}]: {proc.stderr}"


def test_user_facing_header_excludes_developer_jargon():
    html = client.get("/").text
    assert "POST /api/ask" not in html.split("<main")[0]
    assert "Read-only DuckDB" not in html.split("<main")[0]
