"""FastAPI application for Tomato Ads Intelligence (M5).

Serves:
  - POST /api/ask            -> {"answer": "...", "value": <num|null>, "sql": "..."}
  - GET  /health             -> health check
  - GET  /api/metrics        -> semantic YAML metric definitions
  - GET  /api/dashboard/ads  -> Ads-team dashboard JSON
  - GET  /api/dashboard/restaurant -> Restaurant-facing dashboard JSON (filterable)
  - GET  /                   -> Interactive HTML Ads & Restaurant Dashboards + AI Analyst UI
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import duckdb
from fastapi import FastAPI, Query
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel

from app.api.ai_analyst import ask_analyst, get_db_path, load_semantic_layer
from app.api.nemotron_reasoner import get_public_llm_status
from app.api import optimizer as optimizer_mod
from app.api import forecast as forecast_mod
from app.api.ui_design import (
    render_budget_optimizer_html,
    render_forecast_uncertainty_html,
    render_main_dashboard_html,
)
from scripts.bootstrap_db import verify_database


REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DB_PATH = REPO_ROOT / "tomato_ads.duckdb"
M3_SUMMARY_PATH = REPO_ROOT / "analysis" / "03_incrementality" / "incrementality_summary.json"
M4_SUMMARY_PATH = REPO_ROOT / "analysis" / "04_root_cause" / "root_cause_summary.json"
EXEC_PDF_PATH = REPO_ROOT / "docs" / "Tomato_Ads_Executive_Readout.pdf"

app = FastAPI(
    title="Tomato Ads Intelligence API",
    version="1.0.0",
    description="Read-only AI Analyst and Ads/Restaurant dashboards for Tomato Boost.",
)


class AskRequest(BaseModel):
    question: str
    history: list[dict[str, Any]] | None = None


@app.get("/health", response_model=None)
def health() -> dict[str, Any] | JSONResponse:
    check = verify_database(get_db_path())
    if not check["ok"]:
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "database": check["database"],
                "missing_tables": check.get("missing_tables", []),
                "empty_tables": check.get("empty_tables", []),
                "detail": check["detail"],
            },
        )
    return {
        "status": "ok",
        "database": "read_only",
        "tables_verified": check["tables_verified"],
    }


@app.post("/api/ask")
def api_ask(req: AskRequest) -> dict[str, Any]:
    """Exact required hook: POST /api/ask -> {"answer", "value", "sql"}."""
    return ask_analyst(req.question, history=req.history)


@app.get("/api/analyst/status")
def api_analyst_status() -> dict[str, Any]:
    """Public configuration status for the AI Analyst (never exposes credentials)."""
    return get_public_llm_status()


@app.get("/api/metrics")
def api_metrics() -> dict[str, Any]:
    return load_semantic_layer()


# ---------------------------------------------------------------------------
# Budget Optimizer API
# ---------------------------------------------------------------------------
@app.get("/api/optimizer/summary")
def api_optimizer_summary(
    city: str | None = None,
) -> dict[str, Any]:
    """Baseline campaign data and default optimizer scenario (read-only)."""
    try:
        baseline = optimizer_mod.fetch_campaign_baseline(city=city)
        if baseline.empty:
            return JSONResponse(
                status_code=400,
                content={"error": f"No campaigns found{f' for city {city}' if city else ''}."},
            )
        cal = optimizer_mod._load_m3_calibration()
        defaults = optimizer_mod.run_optimization(
            total_budget=float(baseline["allocated_budget"].sum()),
            city=city,
        )
        return {
            "city": city,
            "campaigns": int(len(baseline)),
            "cities": optimizer_mod.list_cities(),
            "total_current_allocation": round(float(baseline["allocated_budget"].sum()), 2),
            "total_actual_spend": round(float(baseline["total_spend"].sum()), 2),
            "total_attributed_gmv": round(float(baseline["attributed_gmv"].sum()), 2),
            "calibration": {
                "portfolio_attributed_roas": round(cal["attributed_roas"], 4),
                "portfolio_causal_iroas": round(cal["incremental_roas"], 4),
                "iroas_ci_95": [
                    round(cal["incremental_roas_ci_low"], 4),
                    round(cal["incremental_roas_ci_high"], 4),
                ],
            },
            "defaults": defaults,
        }
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})


@app.post("/api/optimizer/run")
def api_optimizer_run(payload: dict[str, Any]) -> dict[str, Any]:
    """Run the budget optimizer with user-supplied constraints."""
    try:
        total_budget = float(payload.get("total_budget", 0) or 0)
        max_increase_pct = float(payload.get("max_increase_pct", optimizer_mod.DEFAULT_MAX_INCREASE_PCT))
        max_decrease_pct = float(payload.get("max_decrease_pct", optimizer_mod.DEFAULT_MAX_DECREASE_PCT))
        min_allocation = float(payload.get("min_allocation", optimizer_mod.DEFAULT_MIN_ALLOCATION))
        objective = payload.get("objective", "maximize_incremental_gmv")
        city = payload.get("city")
        response_alpha = float(payload.get("response_alpha", optimizer_mod.DEFAULT_RESPONSE_ALPHA))
        return optimizer_mod.run_optimization(
            total_budget=total_budget,
            max_increase_pct=max_increase_pct,
            max_decrease_pct=max_decrease_pct,
            min_allocation=min_allocation,
            objective=objective,
            city=city,
            response_alpha=response_alpha,
        )
    except (ValueError, TypeError) as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})


# ---------------------------------------------------------------------------
# Forecast & Uncertainty API
# ---------------------------------------------------------------------------
@app.get("/api/forecast/summary")
def api_forecast_summary(
    target: str = "gmv",
    city: str | None = None,
) -> dict[str, Any]:
    """Forecast metadata: available targets, horizon, data coverage."""
    if target not in forecast_mod.VALID_TARGETS:
        return JSONResponse(status_code=400, content={"error": f"target must be one of {forecast_mod.VALID_TARGETS}."})
    coverage = forecast_mod.data_coverage()
    series = forecast_mod.load_weekly_series(target=target, city=city).dropna()
    return {
        "target": target,
        "target_label": forecast_mod.TARGET_LABELS[target],
        "city": city,
        "valid_targets": forecast_mod.VALID_TARGETS,
        "valid_models": forecast_mod.VALID_MODELS,
        "valid_horizons": forecast_mod.VALID_HORIZONS,
        "n_observations": int(len(series)),
        "coverage": coverage,
        "default_horizon": 8,
        "default_model": "auto",
    }


@app.post("/api/forecast/run")
def api_forecast_run(payload: dict[str, Any]) -> dict[str, Any]:
    """Produce a forecast with prediction intervals and evaluation."""
    try:
        target = payload.get("target", "gmv")
        horizon = int(payload.get("horizon", 8))
        model = payload.get("model", "auto")
        city = payload.get("city")
        n_bootstrap = int(payload.get("n_bootstrap", 2000))
        return forecast_mod.run_forecast(
            target=target, horizon=horizon, model=model, city=city, n_bootstrap=n_bootstrap
        )
    except (ValueError, TypeError) as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})


@app.get("/api/forecast/model-comparison")
def api_forecast_model_comparison(
    target: str = "gmv",
    horizon: int = 8,
    city: str | None = None,
) -> dict[str, Any]:
    """Rolling-origin model comparison for the requested target/horizon."""
    if target not in forecast_mod.VALID_TARGETS:
        return JSONResponse(status_code=400, content={"error": f"target must be one of {forecast_mod.VALID_TARGETS}."})
    if horizon not in forecast_mod.VALID_HORIZONS:
        return JSONResponse(status_code=400, content={"error": f"horizon must be one of {forecast_mod.VALID_HORIZONS}."})
    series = forecast_mod.load_weekly_series(target=target, city=city).dropna()
    comparison = forecast_mod.compare_models(series, horizon=horizon)
    return comparison


@app.get("/executive-readout.pdf", response_model=None)
@app.get("/api/executive-readout.pdf", response_model=None)
def executive_readout_pdf() -> FileResponse | JSONResponse:
    """Serve the two-page Executive Readout PDF directly without login."""
    if not EXEC_PDF_PATH.exists() or not EXEC_PDF_PATH.is_file():
        return JSONResponse(
            status_code=404,
            content={"detail": f"Executive readout PDF not found at '{EXEC_PDF_PATH.name}'."},
        )
    return FileResponse(
        path=str(EXEC_PDF_PATH),
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="Tomato_Ads_Executive_Readout.pdf"'},
    )


@app.get("/api/dashboard/ads")
def dashboard_ads() -> dict[str, Any]:
    con = duckdb.connect(str(get_db_path()), read_only=True)
    try:
        kpis = con.execute("""
            SELECT
                (SELECT SUM(impressions) FROM fct_ad_impressions) AS impressions,
                (SELECT COUNT(*) FROM fct_ad_clicks) AS clicks,
                ROUND((SELECT SUM(cost_inr) FROM fct_ad_clicks), 2) AS ad_spend,
                (SELECT COUNT(DISTINCT order_id) FROM int_attribution) AS attributed_orders,
                ROUND((SELECT SUM(order_delivered_gmv) FROM int_attribution), 2) AS attributed_gmv,
                (SELECT COUNT(DISTINCT restaurant_id) FROM dim_campaigns) AS active_restaurants
        """).fetchone()
        impressions, clicks, ad_spend, attr_orders, attr_gmv, active_rest = kpis
        by_city = con.execute("""
            WITH o AS (SELECT city_standardized AS city, ROUND(SUM(delivered_gmv), 2) AS gmv FROM fct_orders WHERE status='delivered' GROUP BY 1),
                 c AS (SELECT restaurant_city AS city, COUNT(*) AS clicks, ROUND(SUM(cost_inr), 2) AS spend FROM fct_ad_clicks GROUP BY 1),
                 i AS (SELECT restaurant_city AS city, SUM(impressions) AS impressions FROM fct_ad_impressions GROUP BY 1),
                 a AS (SELECT o.city_standardized AS city, COUNT(DISTINCT attr.order_id) AS attr_orders, ROUND(SUM(attr.order_delivered_gmv), 2) AS attr_gmv
                       FROM int_attribution attr JOIN fct_orders o ON attr.order_id = o.order_id GROUP BY 1)
            SELECT o.city, o.gmv, i.impressions, c.clicks, c.spend,
                   ROUND(CAST(c.clicks AS DOUBLE) / i.impressions, 5) AS ctr,
                   a.attr_orders, a.attr_gmv,
                   ROUND(a.attr_gmv / c.spend, 3) AS attributed_roas
            FROM o JOIN c ON o.city=c.city JOIN i ON o.city=i.city JOIN a ON o.city=a.city
            ORDER BY c.spend DESC
        """).fetchdf().to_dict(orient="records")
        top_restaurants = con.execute("""
            SELECT c.restaurant_id, r.name, r.city, r.cuisine,
                   COUNT(*) AS clicks, ROUND(SUM(c.cost_inr), 2) AS spend
            FROM fct_ad_clicks c JOIN dim_restaurants r ON c.restaurant_id = r.restaurant_id
            GROUP BY 1, 2, 3, 4 ORDER BY spend DESC LIMIT 10
        """).fetchdf().to_dict(orient="records")
        weekly_trends = con.execute("""
            WITH weeks AS (
                SELECT
                    project_week_number AS week_num,
                    CAST(MIN(date) AS VARCHAR) AS week_start,
                    CAST(MAX(date) AS VARCHAR) AS week_end
                FROM int_dates
                GROUP BY 1
            ),
            o AS (
                SELECT
                    project_week_number AS week_num,
                    COUNT(*) FILTER (WHERE status = 'delivered') AS delivered_orders,
                    COALESCE(ROUND(SUM(delivered_gmv), 2), 0.0) AS gmv
                FROM fct_orders
                GROUP BY 1
            ),
            i AS (
                SELECT
                    d.project_week_number AS week_num,
                    COALESCE(SUM(fi.impressions), 0) AS impressions
                FROM fct_ad_impressions fi
                JOIN int_dates d ON fi.date = d.date
                GROUP BY 1
            ),
            c AS (
                SELECT
                    d.project_week_number AS week_num,
                    COUNT(*) AS clicks,
                    COALESCE(ROUND(SUM(fc.cost_inr), 2), 0.0) AS ad_spend
                FROM fct_ad_clicks fc
                JOIN int_dates d ON fc.click_date = d.date
                GROUP BY 1
            ),
            a AS (
                SELECT
                    d.project_week_number AS week_num,
                    COUNT(DISTINCT attr.order_id) AS attributed_orders,
                    COALESCE(ROUND(SUM(attr.order_delivered_gmv), 2), 0.0) AS attributed_gmv
                FROM int_attribution attr
                JOIN int_dates d ON CAST(attr.order_ts AS DATE) = d.date
                GROUP BY 1
            )
            SELECT
                w.week_num,
                w.week_start,
                w.week_end,
                COALESCE(o.gmv, 0.0) AS gmv,
                COALESCE(o.delivered_orders, 0) AS delivered_orders,
                COALESCE(i.impressions, 0) AS impressions,
                COALESCE(c.clicks, 0) AS clicks,
                COALESCE(c.ad_spend, 0.0) AS ad_spend,
                ROUND(CAST(COALESCE(c.clicks, 0) AS DOUBLE) / NULLIF(i.impressions, 0), 6) AS ctr,
                ROUND(COALESCE(c.ad_spend, 0.0) / NULLIF(c.clicks, 0), 4) AS cpc,
                COALESCE(a.attributed_orders, 0) AS attributed_orders,
                COALESCE(a.attributed_gmv, 0.0) AS attributed_gmv,
                ROUND(COALESCE(a.attributed_gmv, 0.0) / NULLIF(c.ad_spend, 0), 4) AS attributed_roas
            FROM weeks w
            LEFT JOIN o ON w.week_num = o.week_num
            LEFT JOIN i ON w.week_num = i.week_num
            LEFT JOIN c ON w.week_num = c.week_num
            LEFT JOIN a ON w.week_num = a.week_num
            ORDER BY w.week_num ASC
        """).fetchdf().to_dict(orient="records")
        budget_overall_row = con.execute("""
            WITH cs AS (
                SELECT
                    campaign_id,
                    SUM(cost_inr) AS total_spend,
                    SUM(CASE WHEN is_campaign_attributable THEN cost_inr ELSE 0 END) AS inflight_spend
                FROM fct_ad_clicks
                GROUP BY 1
            )
            SELECT
                COUNT(*) AS campaigns,
                ROUND(SUM(cp.daily_budget_inr * cp.campaign_duration_days), 2) AS allocated_budget_inr,
                ROUND(SUM(COALESCE(cs.inflight_spend, 0)), 2) AS inflight_spend_inr,
                ROUND(SUM(COALESCE(cs.total_spend, 0)), 2) AS total_spend_inr,
                ROUND(
                    100.0 * SUM(COALESCE(cs.inflight_spend, 0)) /
                    NULLIF(SUM(cp.daily_budget_inr * cp.campaign_duration_days), 0),
                    2
                ) AS utilization_pct
            FROM dim_campaigns cp
            LEFT JOIN cs ON cp.campaign_id = cs.campaign_id
        """).fetchone()
        budget_by_objective = con.execute("""
            WITH cs AS (
                SELECT
                    campaign_id,
                    SUM(CASE WHEN is_campaign_attributable THEN cost_inr ELSE 0 END) AS inflight_spend
                FROM fct_ad_clicks
                GROUP BY 1
            )
            SELECT
                cp.objective,
                COUNT(*) AS campaigns,
                ROUND(SUM(cp.daily_budget_inr * cp.campaign_duration_days), 2) AS allocated_budget_inr,
                ROUND(SUM(COALESCE(cs.inflight_spend, 0)), 2) AS inflight_spend_inr,
                ROUND(
                    100.0 * SUM(COALESCE(cs.inflight_spend, 0)) /
                    NULLIF(SUM(cp.daily_budget_inr * cp.campaign_duration_days), 0),
                    2
                ) AS utilization_pct
            FROM dim_campaigns cp
            LEFT JOIN cs ON cp.campaign_id = cs.campaign_id
            GROUP BY 1
            ORDER BY campaigns DESC
        """).fetchdf().to_dict(orient="records")
        budget_by_city = con.execute("""
            WITH cs AS (
                SELECT
                    campaign_id,
                    SUM(CASE WHEN is_campaign_attributable THEN cost_inr ELSE 0 END) AS inflight_spend
                FROM fct_ad_clicks
                GROUP BY 1
            )
            SELECT
                cp.restaurant_city AS city,
                COUNT(*) AS campaigns,
                ROUND(SUM(cp.daily_budget_inr * cp.campaign_duration_days), 2) AS allocated_budget_inr,
                ROUND(SUM(COALESCE(cs.inflight_spend, 0)), 2) AS inflight_spend_inr,
                ROUND(
                    100.0 * SUM(COALESCE(cs.inflight_spend, 0)) /
                    NULLIF(SUM(cp.daily_budget_inr * cp.campaign_duration_days), 0),
                    2
                ) AS utilization_pct
            FROM dim_campaigns cp
            LEFT JOIN cs ON cp.campaign_id = cs.campaign_id
            GROUP BY 1
            ORDER BY utilization_pct DESC
        """).fetchdf().to_dict(orient="records")
        spend_recon_row = con.execute("""
            SELECT
                COUNT(*) AS total_clicks,
                ROUND(SUM(cost_inr), 2) AS total_spend_inr,
                COUNT(*) FILTER (WHERE is_campaign_attributable) AS inflight_clicks,
                ROUND(SUM(CASE WHEN is_campaign_attributable THEN cost_inr ELSE 0 END), 2) AS inflight_spend_inr,
                COUNT(*) FILTER (WHERE NOT is_pre_launch AND is_before_campaign_start) AS post_launch_pre_flight_clicks,
                ROUND(SUM(CASE WHEN NOT is_pre_launch AND is_before_campaign_start THEN cost_inr ELSE 0 END), 2) AS post_launch_pre_flight_spend_inr,
                COUNT(*) FILTER (WHERE is_pre_launch) AS pre_launch_clicks,
                ROUND(SUM(CASE WHEN is_pre_launch THEN cost_inr ELSE 0 END), 2) AS pre_launch_spend_inr,
                COUNT(*) FILTER (WHERE NOT is_campaign_attributable) AS out_of_flight_clicks,
                ROUND(SUM(CASE WHEN NOT is_campaign_attributable THEN cost_inr ELSE 0 END), 2) AS out_of_flight_spend_inr
            FROM fct_ad_clicks
        """).fetchone()
        coverage_row = con.execute("""
            SELECT
                CAST(MIN(date) AS VARCHAR) AS start_date,
                CAST(MAX(date) AS VARCHAR) AS end_date,
                COUNT(DISTINCT project_week_number) AS project_weeks,
                (SELECT COUNT(*) FROM dim_cities) AS cities,
                (SELECT COUNT(*) FROM dim_restaurants) AS restaurants
            FROM int_dates
        """).fetchone()
    finally:
        con.close()

    m3 = json.loads(M3_SUMMARY_PATH.read_text(encoding="utf-8")) if M3_SUMMARY_PATH.exists() else {}
    m4 = json.loads(M4_SUMMARY_PATH.read_text(encoding="utf-8")) if M4_SUMMARY_PATH.exists() else {}
    attr_roas_val = round(attr_gmv / ad_spend, 4)
    inc_roas_val = round(float(m3.get("incremental_roas", 0)), 4)
    ci_rest = [
        round(float(m3.get("incremental_roas_ci_low", 0)), 4),
        round(float(m3.get("incremental_roas_ci_high", 0)), 4),
    ]
    ci_city = [
        round(float(m3.get("incremental_roas_ci_low_city", 0)), 4),
        round(float(m3.get("incremental_roas_ci_high_city", 0)), 4),
    ]
    return {
        "dataset_coverage": {
            "start_date": str(coverage_row[0]),
            "end_date": str(coverage_row[1]),
            "project_weeks": int(coverage_row[2]),
            "cities": int(coverage_row[3]),
            "restaurants": int(coverage_row[4]),
            "wave_1_launch_date": "2026-06-01",
            "wave_2_launch_date": "2026-07-27",
        },
        "kpis": {
            "impressions": int(impressions),
            "clicks": int(clicks),
            "ctr": round(clicks / impressions, 6),
            "ad_spend": float(ad_spend),
            "cpc": round(float(ad_spend) / int(clicks), 4) if clicks else None,
            "attributed_orders": int(attr_orders),
            "attributed_gmv": float(attr_gmv),
            "attributed_roas": attr_roas_val,
            "incremental_gmv": round(float(m3.get("incremental_gmv", 0)), 2),
            "incremental_orders": round(float(m3.get("incremental_orders", 0)), 0),
            "incremental_roas": inc_roas_val,
            "incremental_roas_ci_95": ci_rest,
            "incremental_roas_ci_95_city": ci_city,
            "active_restaurants": int(active_rest),
            "budget_utilization_pct": float(budget_overall_row[4]),
        },
        "by_city": by_city,
        "top_restaurants": top_restaurants,
        "weekly_trends": weekly_trends,
        "budget_utilization": {
            "overall": {
                "campaigns": int(budget_overall_row[0]),
                "allocated_budget_inr": float(budget_overall_row[1]),
                "inflight_spend_inr": float(budget_overall_row[2]),
                "total_spend_inr": float(budget_overall_row[3]),
                "utilization_pct": float(budget_overall_row[4]),
                "spend_reconciliation": {
                    "total_clicks": int(spend_recon_row[0]),
                    "total_spend_inr": float(spend_recon_row[1]),
                    "inflight_clicks": int(spend_recon_row[2]),
                    "inflight_spend_inr": float(spend_recon_row[3]),
                    "post_launch_pre_flight_clicks": int(spend_recon_row[4]),
                    "post_launch_pre_flight_spend_inr": float(spend_recon_row[5]),
                    "pre_launch_clicks": int(spend_recon_row[6]),
                    "pre_launch_spend_inr": float(spend_recon_row[7]),
                    "out_of_flight_clicks": int(spend_recon_row[8]),
                    "out_of_flight_spend_inr": float(spend_recon_row[9]),
                    "explanation": (
                        "Executive KPI Total Billed Ad Spend sums all deduplicated billed clicks in fct_ad_clicks "
                        "(804,876 clicks = ₹7,774,394.02). Campaign Budget Utilization measures in-flight campaign "
                        "spend within [campaign_start_date, campaign_end_date] after city launch "
                        "(804,508 clicks = ₹7,770,833.48). The ₹3,560.54 difference comprises 332 post-city-launch "
                        "clicks logged before scheduled campaign_start_date (₹3,222.57) plus 36 pre-city-launch "
                        "clicks on 29-31 May 2026 (₹337.97, UQ-05)."
                    ),
                },
            },
            "by_objective": budget_by_objective,
            "by_city": budget_by_city,
        },
        "roas_comparison": {
            "separation_policy": "D-010 (Attributed ROAS and Causal Incremental ROAS strictly separated)",
            "attributed": {
                "label": "Attributed ROAS (24h Last-Click, Sales)",
                "metric_type": "attributed",
                "value": attr_roas_val,
                "ci_95": None,
                "numerator_inr": float(attr_gmv),
                "denominator_inr": float(ad_spend),
                "note": "Descriptive attribution only — includes organic orders that would have happened without Boost.",
            },
            "causal_incremental": {
                "label": "Causal Incremental ROAS (Callaway-Sant'Anna DiD)",
                "metric_type": "causal",
                "value": inc_roas_val,
                "ci_95_restaurant_clustered": ci_rest,
                "ci_95_city_clustered": ci_city,
                "primary_ci_95": ci_rest,
                "primary_ci_method": (
                    "Restaurant-clustered analytical influence-function 95% CI "
                    "(N = 1,080 restaurants, SE = ₹218.16/wk; designated primary inference per D-009 & D-016)"
                ),
                "sensitivity_ci_95": ci_city,
                "sensitivity_ci_method": (
                    "City-clustered 95% CI (G = 9 cities, SE = ₹152.99/wk; wild cluster bootstrap B = 999 "
                    "SE = ₹155.50/wk; narrower due to negative within-city demeaned covariance across 9 clusters, UQ-02)"
                ),
                "numerator_inr": round(float(m3.get("incremental_gmv", 0)), 2),
                "denominator_inr": float(ad_spend),
                "treated_restaurants": int(m3.get("treated_restaurants", 411)),
                "control_restaurants": int(m3.get("control_restaurants", 669)),
                "treated_post_unit_weeks": int(m3.get("treated_post_unit_weeks", 5089)),
                "overstatement_ratio": round(float(m3.get("attribution_overstatement_ratio", 3.1689)), 4),
                "pretrend_gmv_p_value": round(float(m3.get("pretrend_gmv_p_value", 0)), 4),
                "placebo_gmv_p_value": round(float(m3.get("placebo_gmv_p_rest", 0)), 4),
            },
        },
        "week21_incident": {
            "city": m4.get("city", "Kolkata"),
            "week_20_gmv": float(m4.get("week_20_gmv", 1886167.0)),
            "week_21_gmv": float(m4.get("week_21_gmv", 1495020.0)),
            "total_change_inr": float(m4.get("total_change_inr", -391147.0)),
            "total_change_pct": float(m4.get("total_change_pct", -20.74)),
            "planted_cause": m4.get("planted_cause", ""),
            "android_740_upi_attempts": int(m4.get("android_740_upi_attempts", 940)),
            "android_740_upi_failures": int(m4.get("android_740_upi_failures", 606)),
            "android_740_upi_fail_rate_pct": float(m4.get("android_740_upi_fail_rate_pct", 64.47)),
            "baseline_w20_upi_fail_rate_pct": float(m4.get("baseline_w20_upi_fail_rate_pct", 1.29)),
            "excess_failures": float(m4.get("excess_failures_android_740_upi", 593.9)),
            "estimated_lost_gmv_inr": float(m4.get("estimated_lost_gmv_android_740_upi_inr", 348880.2)),
            "lmdi_factors": m4.get("lmdi_factors", {}),
            "methodology_note": "Exact LMDI decomposition + observational segment isolation (Android 7.4.0 x UPI, 24-29 Aug 2026; resolved 30 Aug on v7.4.1).",
        },
    }


@app.get("/api/restaurants")
def list_restaurants(
    city: str | None = Query(default=None),
    boost_only: bool = Query(default=False),
) -> dict[str, Any]:
    """Directory listing for the single-restaurant selector (identifiers only, no peer performance metrics)."""
    con = duckdb.connect(str(get_db_path()), read_only=True)
    try:
        clauses: list[str] = []
        params: list[Any] = []
        if city:
            clauses.append("LOWER(r.city) = LOWER(?)")
            params.append(city.strip())
        if boost_only:
            clauses.append("cp.campaign_id IS NOT NULL")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = con.execute(
            f"""
            SELECT
                r.restaurant_id,
                r.name,
                r.city,
                r.cuisine,
                (cp.campaign_id IS NOT NULL) AS has_boost_campaign
            FROM dim_restaurants r
            LEFT JOIN dim_campaigns cp ON r.restaurant_id = cp.restaurant_id
            {where}
            ORDER BY (cp.campaign_id IS NOT NULL) DESC, r.city ASC, r.restaurant_id ASC
            """,
            params,
        ).fetchall()
    finally:
        con.close()

    return {
        "count": len(rows),
        "options": [
            {
                "restaurant_id": r[0],
                "name": r[1],
                "city": r[2],
                "cuisine": r[3],
                "has_boost_campaign": bool(r[4]),
            }
            for r in rows
        ],
        "access_note": (
            "Demonstration-level restaurant selector (directory identifiers only; "
            "no cross-restaurant performance metrics exposed)."
        ),
    }


@app.get("/api/dashboard/restaurant", response_model=None)
def dashboard_restaurant(
    restaurant_id: str | None = Query(default=None),
    city: str | None = Query(default=None),
    boost_only: bool = Query(default=False),
) -> dict[str, Any] | JSONResponse:
    """Single-restaurant dashboard strictly scoped to one restaurant_id (no peer listings)."""
    con = duckdb.connect(str(get_db_path()), read_only=True)
    try:
        selected_id = (restaurant_id or "").strip() or None
        if selected_id is None:
            clauses: list[str] = []
            params: list[Any] = []
            if city:
                clauses.append("LOWER(r.city) = LOWER(?)")
                params.append(city.strip())
            if boost_only:
                clauses.append("cp.campaign_id IS NOT NULL")
            where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            default_row = con.execute(
                f"""
                SELECT r.restaurant_id
                FROM dim_restaurants r
                LEFT JOIN dim_campaigns cp ON r.restaurant_id = cp.restaurant_id
                {where}
                ORDER BY (cp.campaign_id IS NOT NULL) DESC, r.restaurant_id ASC
                LIMIT 1
                """,
                params,
            ).fetchone()
            if not default_row:
                return JSONResponse(
                    status_code=404,
                    content={"detail": "No restaurant matched the requested filter."},
                )
            selected_id = str(default_row[0])

        profile = con.execute(
            """
            SELECT
                r.restaurant_id,
                r.name,
                r.city,
                r.cuisine,
                r.rating,
                r.avg_item_price,
                cp.campaign_id,
                cp.campaign_start_date,
                cp.campaign_end_date,
                cp.objective,
                cp.cpc_bid_inr,
                cp.daily_budget_inr
            FROM dim_restaurants r
            LEFT JOIN dim_campaigns cp ON r.restaurant_id = cp.restaurant_id
            WHERE r.restaurant_id = ?
            """,
            [selected_id],
        ).fetchone()
        if not profile:
            return JSONResponse(
                status_code=404,
                content={"detail": f"Restaurant '{selected_id}' not found."},
            )

        # Independent single-restaurant fact aggregations (zero fan-out, zero cross-restaurant rows)
        ord_row = con.execute(
            """
            SELECT
                COUNT(*) AS total_orders,
                COUNT(*) FILTER (WHERE status = 'delivered') AS delivered_orders,
                COALESCE(ROUND(SUM(delivered_gmv), 2), 0.0) AS delivered_gmv,
                ROUND(
                    SUM(delivered_gmv) / NULLIF(COUNT(*) FILTER (WHERE status = 'delivered'), 0),
                    2
                ) AS aov
            FROM fct_orders
            WHERE restaurant_id = ?
            """,
            [selected_id],
        ).fetchone()

        imp_row = con.execute(
            """
            SELECT COALESCE(SUM(impressions), 0) AS impressions
            FROM fct_ad_impressions
            WHERE restaurant_id = ?
            """,
            [selected_id],
        ).fetchone()

        clk_row = con.execute(
            """
            SELECT
                COUNT(*) AS clicks,
                COALESCE(ROUND(SUM(cost_inr), 2), 0.0) AS ad_spend,
                ROUND(SUM(cost_inr) / NULLIF(COUNT(*), 0), 4) AS cpc
            FROM fct_ad_clicks
            WHERE restaurant_id = ?
            """,
            [selected_id],
        ).fetchone()

        attr_row = con.execute(
            """
            SELECT
                COUNT(DISTINCT order_id) AS attributed_orders,
                COALESCE(ROUND(SUM(order_delivered_gmv), 2), 0.0) AS attributed_gmv
            FROM int_attribution
            WHERE restaurant_id = ?
            """,
            [selected_id],
        ).fetchone()

        weekly = con.execute(
            """
            WITH weeks AS (
                SELECT
                    project_week_number AS week_num,
                    MIN(date) AS week_start,
                    MAX(date) AS week_end
                FROM int_dates
                GROUP BY 1
            ),
            o AS (
                SELECT
                    project_week_number AS week_num,
                    COUNT(*) AS orders,
                    COUNT(*) FILTER (WHERE status = 'delivered') AS delivered_orders,
                    COALESCE(ROUND(SUM(delivered_gmv), 2), 0.0) AS gmv
                FROM fct_orders
                WHERE restaurant_id = ?
                GROUP BY 1
            ),
            c AS (
                SELECT
                    d.project_week_number AS week_num,
                    COUNT(*) AS clicks,
                    COALESCE(ROUND(SUM(fc.cost_inr), 2), 0.0) AS ad_spend
                FROM fct_ad_clicks fc
                JOIN int_dates d ON fc.click_date = d.date
                WHERE fc.restaurant_id = ?
                GROUP BY 1
            ),
            i AS (
                SELECT
                    d.project_week_number AS week_num,
                    COALESCE(SUM(fi.impressions), 0) AS impressions
                FROM fct_ad_impressions fi
                JOIN int_dates d ON fi.date = d.date
                WHERE fi.restaurant_id = ?
                GROUP BY 1
            )
            SELECT
                w.week_num,
                CAST(w.week_start AS VARCHAR) AS week_start,
                CAST(w.week_end AS VARCHAR) AS week_end,
                COALESCE(o.orders, 0) AS orders,
                COALESCE(o.delivered_orders, 0) AS delivered_orders,
                COALESCE(o.gmv, 0.0) AS gmv,
                COALESCE(i.impressions, 0) AS impressions,
                COALESCE(c.clicks, 0) AS clicks,
                COALESCE(c.ad_spend, 0.0) AS ad_spend
            FROM weeks w
            LEFT JOIN o ON w.week_num = o.week_num
            LEFT JOIN i ON w.week_num = i.week_num
            LEFT JOIN c ON w.week_num = c.week_num
            ORDER BY w.week_num ASC
            """,
            [selected_id, selected_id, selected_id],
        ).fetchdf().to_dict(orient="records")
    finally:
        con.close()

    total_orders = int(ord_row[0] or 0)
    delivered_orders = int(ord_row[1] or 0)
    gmv = float(ord_row[2] or 0.0)
    aov = float(ord_row[3]) if ord_row[3] is not None else None
    impressions = int(imp_row[0] or 0)
    clicks = int(clk_row[0] or 0)
    ad_spend = float(clk_row[1] or 0.0)
    cpc = float(clk_row[2]) if clk_row[2] is not None else None
    attributed_orders = int(attr_row[0] or 0)
    attributed_gmv = float(attr_row[1] or 0.0)

    ctr = round(clicks / impressions, 6) if impressions > 0 else None
    conversion_rate = round(attributed_orders / clicks, 6) if clicks > 0 else None
    attributed_roas = round(attributed_gmv / ad_spend, 4) if ad_spend > 0 else None

    return {
        "restaurant": {
            "restaurant_id": profile[0],
            "name": profile[1],
            "city": profile[2],
            "cuisine": profile[3],
            "rating": float(profile[4]) if profile[4] is not None else None,
            "avg_item_price": float(profile[5]) if profile[5] is not None else None,
            "has_boost_campaign": profile[6] is not None,
            "campaign_id": profile[6],
            "campaign_start_date": str(profile[7]) if profile[7] is not None else None,
            "campaign_end_date": str(profile[8]) if profile[8] is not None else None,
            "campaign_objective": profile[9],
            "cpc_bid_inr": float(profile[10]) if profile[10] is not None else None,
            "daily_budget_inr": float(profile[11]) if profile[11] is not None else None,
        },
        "metrics": {
            "ad_spend": ad_spend,
            "impressions": impressions,
            "clicks": clicks,
            "orders": delivered_orders,
            "total_order_attempts": total_orders,
            "delivered_orders": delivered_orders,
            "gmv": gmv,
            "aov": aov,
            "cpc": cpc,
            "ctr": ctr,
            "conversion_rate": conversion_rate,
            "attributed_orders": attributed_orders,
            "attributed_gmv": attributed_gmv,
            "attributed_roas": attributed_roas,
        },
        "weekly": weekly,
        "access_note": (
            "Demonstration-level filtering scoped strictly to the selected restaurant_id "
            "(no peer or cross-restaurant listings exposed). Production deployment requires "
            "authenticated restaurant-partner access control."
        ),
    }


@app.get("/budget-optimizer", response_class=HTMLResponse)
def budget_optimizer_page() -> str:
    """Budget Optimizer — constrained budget allocation simulator (login-free)."""
    return render_budget_optimizer_html()


@app.get("/forecast-uncertainty", response_class=HTMLResponse)
def forecast_uncertainty_page() -> str:
    """Forecast & Uncertainty — weekly forecasting with prediction intervals (login-free)."""
    return render_forecast_uncertainty_html()


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    """Main Executive BI Dashboard + Single-Restaurant Portal + AI Analyst UI."""
    return render_main_dashboard_html()
