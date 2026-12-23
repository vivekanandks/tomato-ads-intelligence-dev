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
            return {"error": f"No campaigns found{f' for city {city}' if city else ''}."}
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
    return _PAGE_SHELL(
        title="Budget Optimizer — Tomato Ads Intelligence",
        active="budget-optimizer",
        section_id="budget-optimizer-section",
        section_title="Budget Optimizer",
        section_subtitle="Recommended Boost budget allocation across campaigns",
        content_html=(
            '<div id="optLoading" class="loading-bar" role="status">Loading campaign data…</div>'
            '<div id="optError" class="error-bar" role="alert"></div>'
            '<div id="optKpis" class="grid"></div>'
            '<div class="card" style="margin-bottom:16px;">'
            '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">'
            '<h3 style="margin:0;">Optimization Controls</h3>'
            '<div style="display:flex;gap:8px;">'
            '<button id="optRunBtn" type="button" onclick="runOptimization()">Run Optimization</button>'
            '<button id="optResetBtn" type="button" onclick="resetDefaults()">Reset to Defaults</button>'
            '</div></div><div id="optControls">' + _OPTIMIZER_CONTROLS() + '</div></div>'
            '<div class="two-col">'
            '<div class="card"><h3 style="margin:0;">Current vs. Recommended Allocation</h3>'
            '<div id="optChartAlloc" style="margin-top:10px;"></div></div>'
            '<div class="card"><h3 style="margin:0;">Estimated Incremental GMV by Campaign</h3>'
            '<div id="optChartGmv" style="margin-top:10px;"></div></div>'
            '</div>'
            '<div class="card" style="margin-bottom:16px;margin-top:16px;">'
            '<h3 style="margin:0;">Budget Utilization &amp; Reallocation</h3>'
            '<div id="optChartUtil" style="margin-top:10px;"></div></div>'
            '<div class="card">'
            '<h3 style="margin:0;">Recommended Allocation by Campaign</h3>'
            '<div style="overflow-x:auto;"><table id="optTable"></table></div>'
            '</div>'
            '<div class="card" style="margin-top:16px;">'
            '<h3 style="margin:0;">Scenario Comparison &amp; Sensitivity</h3>'
            '<div id="optScenarios" style="margin-bottom:10px;"></div>'
            '<div id="optSensitivity" style="margin-top:10px;"></div></div>'
            '<div class="card" style="margin-top:16px;">'
            '<h3 style="margin:0;">Explanation, Assumptions &amp; Limitations</h3>'
            '<div id="optExplanation" style="white-space:pre-wrap;line-height:1.5;font-size:13px;color:#374151;"></div>'
            '</div>'
        ),
        script_html=_OPTIMIZER_SCRIPT(),
    )


@app.get("/forecast-uncertainty", response_class=HTMLResponse)
def forecast_uncertainty_page() -> str:
    """Forecast & Uncertainty — weekly forecasting with prediction intervals (login-free)."""
    return _PAGE_SHELL(
        title="Forecast & Uncertainty — Tomato Ads Intelligence",
        active="forecast-uncertainty",
        section_id="forecast-uncertainty-section",
        section_title="Forecast & Uncertainty",
        section_subtitle="Weekly business performance forecast with 80% and 95% prediction intervals",
        content_html=(
            '<div id="fcLoading" class="loading-bar" role="status">Preparing forecast…</div>'
            '<div id="fcError" class="error-bar" role="alert"></div>'
            '<div id="fcKpis" class="grid"></div>'
            '<div class="card" style="margin-bottom:16px;">'
            '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">'
            '<h3 style="margin:0;">Forecast Controls</h3>'
            '<div style="display:flex;gap:8px;">'
            '<button id="fcRunBtn" type="button" onclick="runForecast()">Run Forecast</button>'
            '<button id="fcResetBtn" type="button" onclick="resetForecastDefaults()">Reset to Defaults</button>'
            '</div></div><div id="fcControls">' + _FORECAST_CONTROLS() + '</div></div>'
            '<div class="card"><h3 style="margin:0;">Forecast with Prediction Intervals</h3>'
            '<div id="fcChart" style="margin-top:10px;"></div>'
            '<p class="sub-note" style="margin-top:6px;">Historical = observed weekly actuals. Forecast = model extrapolation. '
            'Shaded bands are residual-bootstrap prediction intervals (80% / 95%), not confidence intervals.</p>'
            '</div>'
            '<div class="two-col">'
            '<div class="card"><h3 style="margin:0;">Forecast Summary</h3>'
            '<div id="fcSummary" style="margin-top:10px;"></div></div>'
            '<div class="card"><h3 style="margin:0;">Model Evaluation (Rolling-Origin CV)</h3>'
            '<div id="fcEval" style="margin-top:10px;"></div></div>'
            '</div>'
            '<div class="card" style="margin-top:16px;">'
            '<h3 style="margin:0;">Model Comparison</h3>'
            '<div id="fcModelComparison" style="margin-top:10px;"></div></div>'
            '<div class="card" style="margin-top:16px;">'
            '<h3 style="margin:0;">Interpretation &amp; Limitations</h3>'
            '<div id="fcInterpretation" style="white-space:pre-wrap;line-height:1.5;font-size:13px;color:#374151;"></div>'
            '</div>'
        ),
        script_html=_FORECAST_SCRIPT(),
    )


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Tomato Ads Intelligence</title>
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; margin: 0; background: #f6f7fb; color: #1f2937; }
    header { background: #111827; color: #fff; padding: 16px 28px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; }
    main { max-width: 1220px; margin: 22px auto; padding: 0 20px 36px; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(185px, 1fr)); gap: 12px; margin-bottom: 18px; }
    .two-col { display: grid; grid-template-columns: repeat(auto-fit, minmax(460px, 1fr)); gap: 16px; margin-bottom: 18px; }
    .card { background: #fff; border-radius: 10px; padding: 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.08); }
    .label { font-size: 11px; color: #6b7280; text-transform: uppercase; letter-spacing: .04em; }
    .val { font-size: 22px; font-weight: 700; margin-top: 5px; }
    .warn { color: #b45309; } .good { color: #047857; } .danger { color: #be123c; }
    table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
    th, td { text-align: left; padding: 7px 9px; border-bottom: 1px solid #e5e7eb; }
    th { background: #f9fafb; font-weight: 600; }
    .ask { display: flex; gap: 8px; margin: 10px 0; }
    input[type=text] { flex: 1; padding: 10px; border: 1px solid #d1d5db; border-radius: 8px; font-size: 14px; }
    button { background: #e11d48; color: #fff; border: 0; border-radius: 8px; padding: 10px 16px; font-weight: 600; cursor: pointer; }
    .pill { background: #f3f4f6; color: #374151; border: 1px solid #e5e7eb; border-radius: 999px; padding: 5px 11px; font-size: 12px; font-weight: 500; cursor: pointer; }
    .pill:hover { background: #e5e7eb; }
    pre { background: #111827; color: #e5e7eb; padding: 12px; border-radius: 8px; overflow-x: auto; font-size: 12px; margin-top: 8px; }
    .badge { display: inline-block; padding: 3px 8px; border-radius: 6px; font-size: 11px; font-weight: 600; background: #ecfdf5; color: #065f46; margin-right: 6px; }
    .bar-row { display: flex; align-items: center; gap: 8px; margin: 5px 0; font-size: 12px; }
    .bar-track { flex: 1; background: #f3f4f6; height: 10px; border-radius: 6px; overflow: hidden; }
    .bar-fill { height: 100%; border-radius: 6px; background: #2563eb; }
    .sub-note { font-size: 11px; color: #6b7280; margin-top: 4px; line-height: 1.35; }
    .coverage-bar { background: #eef2ff; color: #1e3a8a; border: 1px solid #dbeafe; border-radius: 8px; padding: 7px 12px; font-size: 12px; margin-bottom: 12px; display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px; }
    .ask-input-zone { background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 8px; padding: 10px 12px; }
    .ask-answer-zone { background: #f8fafc; border: 1px solid #e5e7eb; border-radius: 8px; padding: 12px 14px; margin-top: 12px; display: none; }
    .conv-header { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; padding-bottom: 8px; border-bottom: 1px solid #e5e7eb; font-size: 12px; color: #4b5563; }
    .conv-exchange { background: #ffffff; border: 1px solid #e5e7eb; border-left: 4px solid #2563eb; border-radius: 8px; padding: 12px 14px; margin-bottom: 12px; }
    .conv-exchange.is-followup { border-left-color: #7c3aed; }
    .conv-q { font-size: 13px; color: #111827; background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 6px; padding: 7px 10px; margin-bottom: 8px; }
    .followup-zone { background: #f9fafb; border: 1px dashed #cbd5e1; border-radius: 8px; padding: 10px 12px; margin-top: 10px; display: none; }
    .loading-bar { display: none; margin-top: 10px; padding: 9px 12px; border-radius: 8px; background: #eff6ff; border: 1px solid #bfdbfe; color: #1e40af; font-size: 13px; font-weight: 500; }
    .error-bar { display: none; margin-top: 10px; padding: 9px 12px; border-radius: 8px; background: #fef2f2; border: 1px solid #fecaca; color: #991b1b; font-size: 13px; }
    button:disabled, input:disabled { opacity: 0.58; cursor: not-allowed; }
    details.sql-inspector { margin-top: 10px; border-top: 1px solid #e5e7eb; padding-top: 8px; font-size: 12px; color: #374151; }
    details.sql-inspector summary { cursor: pointer; font-weight: 600; color: #1f2937; }
  </style>
</head>
<body>
  <header>
    <div><strong>Tomato Ads Intelligence</strong> — Boost Incrementality & Diagnostic Platform</div>
    <div id="hdrLinks" style="font-size:13px;display:flex;align-items:center;gap:14px;">
      <span style="opacity:.82">Read-only DuckDB • Callaway–Sant'Anna DiD • POST /api/ask</span>
      <a href="/budget-optimizer" style="background:#fff;color:#111827;text-decoration:none;padding:6px 12px;border-radius:6px;font-weight:600;font-size:12px;">Budget Optimizer</a>
      <a href="/forecast-uncertainty" style="background:#fff;color:#111827;text-decoration:none;padding:6px 12px;border-radius:6px;font-weight:600;font-size:12px;">Forecast &amp; Uncertainty</a>
      <a href="/executive-readout.pdf" aria-label="Open two-page Executive Readout PDF" target="_blank" rel="noopener" style="background:#fff;color:#111827;text-decoration:none;padding:6px 12px;border-radius:6px;font-weight:600;font-size:12px;">Executive Readout PDF (2p)</a>
    </div>
  </header>
  <main>
    <div id="datasetRangeBar" class="coverage-bar">
      <span><strong>Observation Window:</strong> 6 Apr – 4 Oct 2026 (<code>2026-04-06</code> to <code>2026-10-04</code>) • 26 Project Weeks • 9 Cities • 1,080 Restaurants</span>
      <span>Wave 1 Rollout: 1 Jun 2026 (W9) • Wave 2 Rollout: 27 Jul 2026 (W17)</span>
    </div>
    <div class="grid" id="kpis"></div>

    <div class="card" style="margin-bottom:18px;">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:8px;margin-bottom:6px;">
        <div>
          <h3 style="margin:0 0 3px 0;">AI Analyst — Read-Only Semantic Analytics</h3>
          <div style="font-size:12px;color:#6b7280;">Natural-language question interpretation grounded in governed semantic definitions (<code>semantic/metrics.yml</code>), validated SQL governance, and read-only DuckDB execution.</div>
        </div>
        <span id="analystModeBadge" class="badge" style="background:#f3f4f6;color:#374151;">Mode: Deterministic Semantic Engine</span>
      </div>
      <div class="ask-input-zone">
        <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px;align-items:center;">
          <button class="pill ask-quick-pill" type="button" onclick="quickAsk('Show CTR by city')">CTR by city</button>
          <button class="pill ask-quick-pill" type="button" onclick="quickAsk('What is the causal incremental ROAS of Boost?')">Causal iROAS (CS-DiD)</button>
          <button class="pill ask-quick-pill" type="button" onclick="quickAsk('Why did Kolkata GMV drop in week 21?')">Kolkata Week-21 Root Cause</button>
          <button class="pill ask-quick-pill" type="button" onclick="quickAsk('What was Boost restaurant AOV before versus after launch?')">Q9 Boost Pre/Post AOV</button>
          <button class="pill ask-quick-pill" type="button" onclick="quickAsk('Show cost per click by city')">CPC by city</button>
          <button class="pill ask-quick-pill" type="button" onclick="quickAsk('Show GMV by week')">Weekly GMV</button>
          <button id="clearConvTopBtn" class="pill" type="button" onclick="clearConversation()" style="display:none;background:#fee2e2;color:#991b1b;border-color:#fecaca;">Clear conversation</button>
        </div>
        <div class="ask" style="margin:4px 0 0 0;">
          <input id="q" type="text" maxlength="1000" onkeydown="if(event.key==='Enter')ask()" placeholder="Ask an initial question e.g. Show CTR by city, What is the incremental ROAS?, or Why did Kolkata GMV drop in week 21?" />
          <button id="askSubmitBtn" type="button" onclick="ask()">Ask</button>
        </div>
      </div>
      <div id="askLoading" class="loading-bar" role="status" aria-live="polite">Analyzing question against governed read-only semantic layer…</div>
      <div id="askError" class="error-bar" role="alert"></div>
      <div id="ansPanel" class="ask-answer-zone">
        <div class="conv-header">
          <span id="convContextInfo"><strong>Session Conversation</strong> (in-memory only • cleared on refresh • up to 4 most recent turns sent as context)</span>
          <button id="clearConvBtn" class="pill" type="button" onclick="clearConversation()" style="background:#fee2e2;color:#991b1b;border-color:#fecaca;font-weight:600;">Clear conversation</button>
        </div>
        <div id="conversationThread">
          <div id="ansProvenance" style="margin-bottom:6px;"></div>
          <div id="ans" style="font-size:14px;line-height:1.5;"></div>
          <div id="ansCaveats" style="font-size:12px;color:#4b5563;margin-top:6px;"></div>
          <div id="askChart" style="display:none;margin-top:12px;"></div>
          <div id="askTblWrap" style="display:none;margin-top:12px;overflow-x:auto;"><table id="askTbl"></table></div>
          <details id="sqlDetails" class="sql-inspector" style="display:none;" open>
            <summary>Validated Read-Only SQL &amp; Methodology Provenance</summary>
            <div id="sqlMeta" style="font-size:11.5px;color:#6b7280;margin-top:5px;"></div>
            <pre id="sqlbox" style="display:none;"></pre>
          </details>
        </div>
        <div id="followUpZone" class="followup-zone">
          <div class="label" style="margin-bottom:5px;">Follow-up Question (uses up to 4 recent turns • retains earlier exchanges above)</div>
          <div class="ask" style="margin:0;">
            <input id="followUpInput" type="text" maxlength="1000" onkeydown="if(event.key==='Enter')askFollowUp()" placeholder="Ask a follow-up question e.g. And what about week 21?, Compare that with Mumbai, or Filter to Android UPI…" />
            <button id="followUpBtn" type="button" onclick="askFollowUp()" style="background:#4f46e5;">Ask Follow-up</button>
          </div>
        </div>
      </div>
    </div>

    <div class="card" style="margin-bottom:18px;">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
        <h3 style="margin:0;">Ads Team — Weekly Performance Trends (Weeks 1–26)</h3>
        <select id="trendMetric" onchange="renderWeeklyTrends()" style="padding:7px 10px;border:1px solid #d1d5db;border-radius:8px;font-size:13px;">
          <option value="gmv">Delivered GMV (INR)</option>
          <option value="ad_spend">Boost Ad Spend (INR)</option>
          <option value="ctr">CTR (Served %)</option>
          <option value="attributed_roas">Attributed ROAS (x)</option>
        </select>
      </div>
      <div id="weeklyTrendChart" style="margin-top:10px;"></div>
    </div>

    <div class="two-col">
      <div class="card">
        <h3 style="margin-top:0;">Attributed ROAS vs. Causal Incremental ROAS (95% CIs)</h3>
        <div id="roasComparePanel"></div>
      </div>
      <div class="card">
        <h3 style="margin-top:0;">Campaign Budget Utilization (411 Campaigns)</h3>
        <div id="budgetPanel"></div>
      </div>
    </div>

    <div class="card" style="margin-bottom:18px;">
      <h3 style="margin-top:0;">Kolkata Week-21 GMV Incident Summary (M4 Root-Cause Audit)</h3>
      <div id="week21Panel"></div>
    </div>

    <div class="card" style="margin-bottom:18px;">
      <h3 style="margin-top:0">Ads Team — Performance by City</h3>
      <div style="overflow-x:auto;"><table id="cityTbl"></table></div>
    </div>

    <div class="card">
      <h3 style="margin-top:0">Restaurant-Facing Dashboard — Single-Restaurant View</h3>
      <p style="font-size:12px;color:#6b7280;margin-top:0;">
        <strong>Scope Note:</strong> All queries below are scoped strictly to the selected restaurant (no peer listings or cross-restaurant metrics are exposed). Demonstration-level selector for login-free review — not authenticated production access control.
      </p>
      <div class="ask" style="flex-wrap:wrap;">
        <select id="restCityFilter" onchange="filterRestaurantOptions()" style="padding:10px;border:1px solid #d1d5db;border-radius:8px;">
          <option value="">All Cities</option>
        </select>
        <select id="restSelect" onchange="loadSingleRestaurant()" style="flex:1;min-width:260px;padding:10px;border:1px solid #d1d5db;border-radius:8px;"></select>
      </div>
      <div id="restMeta" style="font-size:13px;color:#374151;margin:8px 0 12px;"></div>
      <div class="grid" id="restKpis"></div>
      <div id="restWeeklyChart" style="margin-top:10px;"></div>
    </div>
  </main>
  <script>
    let allRestOptions = [];
    let cachedAdsData = null;
    // Session-only in-memory conversation state (never written to web storage, cookies, or backend sessions)
    const MAX_HISTORY_TURNS = 4;
    const MAX_HISTORY_CHARS = 350;
    const MAX_QUESTION_CHARS = 1000;
    let conversationExchanges = [];
    let isAskPending = false;
    function esc(s) { return String(s ?? '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m])); }
    function fmtPct(v) { return v === null || v === undefined ? 'N/A' : (v * 100).toFixed(2) + '%'; }
    function fmtRoas(v) { return v === null || v === undefined ? 'N/A' : v.toFixed(2) + 'x'; }

    function renderSvgBars(items, fmtVal, color) {
      if (!items.length) return '';
      const maxV = Math.max(...items.map(d => Math.abs(d.value)), 1e-9);
      const rowH = 26, w = 720, lblW = 155, barMaxW = 430;
      const h = items.length * rowH + 16;
      const bars = items.map((d, idx) => {
        const y = 10 + idx * rowH;
        const bw = Math.max(2, (Math.abs(d.value) / maxV) * barMaxW);
        const fill = d.color || color || '#e11d48';
        return `<text x="${lblW - 8}" y="${y + 15}" text-anchor="end" font-size="11.5" fill="#374151">${esc(d.label)}</text>` +
               `<rect x="${lblW}" y="${y + 3}" width="${bw.toFixed(1)}" height="16" rx="4" fill="${fill}" />` +
               `<text x="${lblW + bw + 7}" y="${y + 15}" font-size="11.5" font-weight="600" fill="#111827">${esc(fmtVal(d.value))}</text>`;
      }).join('');
      return `<svg role="img" aria-label="Result chart" viewBox="0 0 ${w} ${h}" style="width:100%;max-width:${w}px;height:auto;background:#f9fafb;border-radius:8px;padding:6px;">${bars}</svg>`;
    }

    function renderWeeklyTrends() {
      if (!cachedAdsData || !cachedAdsData.weekly_trends) return;
      const metric = document.getElementById('trendMetric').value;
      const series = cachedAdsData.weekly_trends;
      const vals = series.map(r => Number(r[metric] || 0));
      const maxV = Math.max(...vals, 1e-9);
      const w = 960, h = 225, padL = 70, padR = 20, padT = 28, padB = 38;
      const plotW = w - padL - padR, plotH = h - padT - padB;
      const bw = Math.max(10, (plotW / series.length) - 6);
      const fmt = v => metric === 'ctr' ? (v * 100).toFixed(2) + '%'
                    : metric === 'attributed_roas' ? v.toFixed(2) + 'x'
                    : v >= 1e6 ? '₹' + (v / 1e6).toFixed(2) + 'M' : (v > 0 ? '₹' + Math.round(v / 1e3) + 'K' : '₹0');
      const grid = [0, 0.5, 1.0].map(frac => {
        const gy = padT + plotH * (1 - frac);
        const gv = maxV * frac;
        return `<line x1="${padL}" y1="${gy.toFixed(1)}" x2="${w - padR}" y2="${gy.toFixed(1)}" stroke="#e5e7eb" stroke-dasharray="${frac === 0 ? '0' : '3,3'}" stroke-width="1"/>` +
               `<text x="${padL - 6}" y="${(gy + 3.5).toFixed(1)}" text-anchor="end" font-size="10" fill="#6b7280">${esc(fmt(gv))}</text>`;
      }).join('');
      const rects = series.map((r, i) => {
        const v = Number(r[metric] || 0);
        const bh = (v / maxV) * plotH;
        const x = padL + i * (plotW / series.length) + 3;
        const y = padT + (plotH - bh);
        const fill = r.week_num === 21 ? '#be123c' : (r.week_num >= 17 ? '#047857' : (r.week_num >= 9 ? '#2563eb' : '#9ca3af'));
        const tip = `W${r.week_num} (${r.week_start} to ${r.week_end}) | ${metric}: ${fmt(v)} | Orders: ${Number(r.delivered_orders || 0).toLocaleString()} | Ad Spend: ₹${Number(r.ad_spend || 0).toLocaleString()}`;
        return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(1, bh).toFixed(1)}" rx="3" fill="${fill}"><title>${esc(tip)}</title></rect>` +
               `<text x="${(x + bw/2).toFixed(1)}" y="${h - 16}" text-anchor="middle" font-size="10" fill="#6b7280">W${r.week_num}</text>`;
      }).join('');
      document.getElementById('weeklyTrendChart').innerHTML =
        `<svg role="img" aria-label="Weekly performance trend" viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;">` +
        `<text x="${padL}" y="15" font-size="11" fill="#6b7280">Peak: ${fmt(maxV)} • Grey: Pre-Boost (W1–W8) • Blue: Wave 1 Cities (W9–W16) • Green: Full 9-City Rollout (W17–W26) • Red: W21 Kolkata Incident</text>` +
        grid + rects + `</svg>`;
    }

    function renderRoasComparison(rc) {
      if (!rc) return;
      const attr = rc.attributed, caus = rc.causal_incremental;
      const ciR = caus.ci_95_restaurant_clustered, ciC = caus.ci_95_city_clustered;
      const maxX = 3.6, w = 520, barW = 340, x0 = 150;
      const sx = v => x0 + (v / maxX) * barW;
      const svg =
        `<svg role="img" aria-label="Attributed vs Causal iROAS with 95% CI" viewBox="0 0 ${w} 130" style="width:100%;height:auto;background:#f9fafb;border-radius:8px;">` +
        `<line x1="${sx(1.0)}" y1="14" x2="${sx(1.0)}" y2="108" stroke="#6b7280" stroke-dasharray="4,3" stroke-width="1.5"/>` +
        `<text x="${sx(1.0)}" y="12" text-anchor="middle" font-size="10" fill="#4b5563">1.0x Break-even</text>` +
        `<text x="${x0 - 8}" y="42" text-anchor="end" font-size="11.5" fill="#374151">Attributed (Sales)</text>` +
        `<rect x="${x0}" y="27" width="${(attr.value/maxX)*barW}" height="20" rx="4" fill="#d97706"/>` +
        `<text x="${sx(attr.value) + 6}" y="42" font-size="12" font-weight="700" fill="#b45309">${attr.value.toFixed(2)}x</text>` +
        `<text x="${x0 - 8}" y="84" text-anchor="end" font-size="11.5" fill="#374151">Causal iROAS (DiD)</text>` +
        `<rect x="${x0}" y="69" width="${(caus.value/maxX)*barW}" height="20" rx="4" fill="#059669"/>` +
        `<line x1="${sx(ciR[0])}" y1="79" x2="${sx(ciR[1])}" y2="79" stroke="#064e3b" stroke-width="2.5"/>` +
        `<line x1="${sx(ciR[0])}" y1="73" x2="${sx(ciR[0])}" y2="85" stroke="#064e3b" stroke-width="2.5"/>` +
        `<line x1="${sx(ciR[1])}" y1="73" x2="${sx(ciR[1])}" y2="85" stroke="#064e3b" stroke-width="2.5"/>` +
        `<text x="${sx(ciR[1]) + 8}" y="83" font-size="11" font-weight="700" fill="#047857">${caus.value.toFixed(2)}x (Primary CI ${ciR[0].toFixed(2)}–${ciR[1].toFixed(2)}x)</text>` +
        `</svg>`;
      document.getElementById('roasComparePanel').innerHTML =
        svg +
        `<div style="margin-top:10px;font-size:12.5px;color:#374151;line-height:1.5;">` +
        `<span class="badge">Pre-trends Wald p = ${caus.pretrend_gmv_p_value}</span>` +
        `<span class="badge">Placebo (-6w) p = ${caus.placebo_gmv_p_value}</span>` +
        `<span class="badge" style="background:#fef3c7;color:#92400e;">${caus.overstatement_ratio.toFixed(2)}× Attribution Overstatement</span>` +
        `<div style="margin-top:6px;"><strong>Primary Inference (D-016):</strong> Restaurant-clustered 95% CI <strong>[${ciR[0].toFixed(2)}x, ${ciR[1].toFixed(2)}x]</strong> (N = 1,080 restaurants; matches Executive KPI card).<br/>` +
        `<strong>Sensitivity Inference (UQ-02):</strong> City-clustered 95% CI <strong>[${ciC[0].toFixed(2)}x, ${ciC[1].toFixed(2)}x]</strong> (G = 9 cities, wild-bootstrap verified; ${caus.treated_restaurants} treated vs ${caus.control_restaurants} never-treated controls across ${caus.treated_post_unit_weeks.toLocaleString()} post-adoption restaurant-weeks; D-010 strict separation).</div></div>`;
    }

    function renderBudgetPanel(bu) {
      if (!bu) return;
      const ov = bu.overall;
      const sr = ov.spend_reconciliation || {};
      const outSpend = Number(sr.out_of_flight_spend_inr ?? (ov.total_spend_inr - ov.inflight_spend_inr));
      const objHtml = bu.by_objective.map(o =>
        `<span class="badge" style="background:#eff6ff;color:#1e40af;">${esc(o.objective)}: ${o.utilization_pct.toFixed(2)}% (${o.campaigns} campaigns)</span>`
      ).join('');
      const cityBars = bu.by_city.map(c =>
        `<div class="bar-row"><span style="width:82px;">${esc(c.city)}</span>` +
        `<div class="bar-track"><div class="bar-fill" style="width:${Math.min(100, c.utilization_pct)}%;"></div></div>` +
        `<span style="width:52px;text-align:right;font-weight:600;">${c.utilization_pct.toFixed(1)}%</span></div>`
      ).join('');
      document.getElementById('budgetPanel').innerHTML =
        `<div style="font-size:13px;margin-bottom:6px;"><strong>In-Flight Campaign Spend:</strong> <strong>₹${ov.inflight_spend_inr.toLocaleString()}</strong> of <strong>₹${ov.allocated_budget_inr.toLocaleString()}</strong> scheduled flight budget (<strong>${ov.utilization_pct.toFixed(2)}%</strong> utilized across ${ov.campaigns} campaigns).</div>` +
        `<div style="font-size:11.5px;color:#4b5563;background:#f9fafb;border:1px solid #e5e7eb;border-radius:6px;padding:6px 8px;margin-bottom:8px;">` +
        `<strong>Spend Reconciliation vs. Executive KPI:</strong> ₹${ov.inflight_spend_inr.toLocaleString()} in-flight (${Number(sr.inflight_clicks || 804508).toLocaleString()} clicks) + ` +
        `₹${outSpend.toLocaleString(undefined, {minimumFractionDigits:2, maximumFractionDigits:2})} out-of-flight ` +
        `(${Number(sr.post_launch_pre_flight_clicks || 332)} pre-campaign-start clicks = ₹${Number(sr.post_launch_pre_flight_spend_inr || 3222.57).toLocaleString()} + ` +
        `${Number(sr.pre_launch_clicks || 36)} pre-city-launch clicks = ₹${Number(sr.pre_launch_spend_inr || 337.97).toLocaleString()}) = ` +
        `<strong>₹${ov.total_spend_inr.toLocaleString()}</strong> Total Billed Ad Spend.</div>` +
        `<div style="margin-bottom:8px;">${objHtml}</div>` + cityBars;
    }

    function renderWeek21Panel(w21) {
      if (!w21) return;
      const f = w21.lmdi_factors || {};
      const factorList = Object.values(f).map(x =>
        `<li><strong>${esc(x.label)}</strong>: ${x.pct_change >= 0 ? '+' : ''}${Number(x.pct_change).toFixed(2)}% → GMV contribution <strong>₹${Math.round(x.gmv_contribution_inr).toLocaleString()}</strong> (${Number(x.share_of_drop_pct).toFixed(1)}% of drop)</li>`
      ).join('');
      document.getElementById('week21Panel').innerHTML =
        `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px;font-size:13px;line-height:1.5;">` +
        `<div><strong>Observed Anomaly (${esc(w21.city)}, Week 21: 24–30 Aug 2026)</strong><br/>` +
        `Week-20 GMV: ₹${w21.week_20_gmv.toLocaleString()} → Week-21 GMV: ₹${w21.week_21_gmv.toLocaleString()} (<strong class="danger">₹${w21.total_change_inr.toLocaleString()} / ${w21.total_change_pct}% WoW</strong>).<br/>` +
        `Isolated segment: <strong>Android v7.4.0 × UPI</strong> failed <strong>${w21.android_740_upi_failures}/${w21.android_740_upi_attempts}</strong> attempts (<strong>${w21.android_740_upi_fail_rate_pct}%</strong> vs <strong>${w21.baseline_w20_upi_fail_rate_pct}%</strong> W20 baseline → ${w21.excess_failures} excess failures, <strong>~₹${w21.estimated_lost_gmv_inr.toLocaleString()}</strong> direct lost GMV). Resolved 2026-08-30 on Android v7.4.1.</div>` +
        `<div><strong>Exact LMDI Decomposition</strong><ul style="margin:4px 0 0 18px;padding:0;">${factorList}</ul></div></div>`;
    }

    function buildAskVisualsParts(res) {
      const rows = res && res.rows;
      if (!Array.isArray(rows) || rows.length === 0) return {chartHtml: '', tableHtml: ''};

      const cols = Object.keys(rows[0]);
      const tableHtml = '<tr>' + cols.map(c => `<th>${esc(c)}</th>`).join('') + '</tr>' +
        rows.map(r => '<tr>' + cols.map(c => `<td>${esc(r[c])}</td>`).join('') + '</tr>').join('');

      let chartHtml = '';
      if (rows.length > 1) {
        const labelCols = cols.filter(c => typeof rows[0][c] === 'string' || c === 'week_num' || c === 'month_num');
        const numCols = cols.filter(c => typeof rows[0][c] === 'number' && c !== 'week_num' && c !== 'month_num');
        if (numCols.length > 0) {
          const valCol = numCols[numCols.length - 1];
          const items = rows.slice(0, 26).map(r => ({
            label: labelCols.map(lc => lc === 'week_num' ? 'W' + r[lc] : r[lc]).join(' · ') || String(r[cols[0]]),
            value: Number(r[valCol] || 0)
          }));
          const fmt = v => valCol.includes('ctr') || valCol.includes('rate') ? (v * 100).toFixed(2) + '%'
                        : valCol.includes('pct') ? v.toFixed(2) + '%'
                        : valCol.includes('roas') ? v.toFixed(2) + 'x'
                        : Math.abs(v) >= 100 ? '₹' + v.toLocaleString() : String(v);
          chartHtml = `<div class="label" style="margin-bottom:4px;">Chart — ${esc(valCol)}</div>` + renderSvgBars(items, fmt, '#2563eb');
        }
      } else if (rows.length === 1) {
        const r0 = rows[0];
        if ('incremental_roas' in r0 && 'ci_95_low' in r0) {
          chartHtml = renderSvgBars([
            {label: '95% CI Low (Rest)', value: Number(r0.ci_95_low), color: '#6ee7b7'},
            {label: 'Causal iROAS (CS-DiD)', value: Number(r0.incremental_roas), color: '#059669'},
            {label: '95% CI High (Rest)', value: Number(r0.ci_95_high), color: '#6ee7b7'}
          ], v => v.toFixed(4) + 'x');
        } else if ('boost_pre_launch_aov' in r0 && 'boost_post_launch_aov' in r0) {
          chartHtml = renderSvgBars([
            {label: 'Boost Pre-Launch AOV', value: Number(r0.boost_pre_launch_aov), color: '#6b7280'},
            {label: 'Boost Post-Launch AOV', value: Number(r0.boost_post_launch_aov), color: '#2563eb'},
            {label: 'Non-Boost Post-Launch AOV', value: Number(r0.non_boost_post_launch_aov), color: '#059669'}
          ], v => '₹' + v.toFixed(2));
        }
      }
      return {chartHtml, tableHtml};
    }

    function renderAskVisuals(res) {
      const chartBox = document.getElementById('askChart');
      const tblWrap = document.getElementById('askTblWrap');
      const tbl = document.getElementById('askTbl');
      if (!chartBox || !tblWrap || !tbl) return;
      const parts = buildAskVisualsParts(res);
      chartBox.innerHTML = parts.chartHtml;
      chartBox.style.display = parts.chartHtml ? 'block' : 'none';
      tbl.innerHTML = parts.tableHtml;
      tblWrap.style.display = parts.tableHtml ? 'block' : 'none';
    }

    function filterRestaurantOptions() {
      const city = document.getElementById('restCityFilter').value;
      const sel = document.getElementById('restSelect');
      const filtered = city ? allRestOptions.filter(o => o.city === city) : allRestOptions;
      sel.innerHTML = filtered.map(o =>
        `<option value="${o.restaurant_id}">${esc(o.name)} (${o.restaurant_id} • ${o.city} • ${o.cuisine}${o.has_boost_campaign ? ' • Boost' : ' • Non-Boost'})</option>`
      ).join('');
      if (filtered.length > 0) loadSingleRestaurant();
    }

    async function loadSingleRestaurant() {
      const rid = document.getElementById('restSelect').value;
      if (!rid) return;
      const data = await (await fetch('/api/dashboard/restaurant?restaurant_id=' + encodeURIComponent(rid))).json();
      const r = data.restaurant;
      const m = data.metrics;
      document.getElementById('restMeta').innerHTML =
        `<strong>${esc(r.name)}</strong> (${esc(r.restaurant_id)}) • ${esc(r.city)} • ${esc(r.cuisine)} • ` +
        (r.has_boost_campaign
          ? `Boost Campaign <code>${esc(r.campaign_id)}</code> (${esc(r.campaign_start_date)} to ${esc(r.campaign_end_date)}, budget ₹${r.daily_budget_inr.toLocaleString()}/day)`
          : 'No Boost campaign run during period');
      document.getElementById('restKpis').innerHTML = [
        ['Ad Spend', '₹' + m.ad_spend.toLocaleString()],
        ['Impressions', m.impressions.toLocaleString()],
        ['Clicks', m.clicks.toLocaleString()],
        ['Delivered Orders', m.orders.toLocaleString() + ` (${m.total_order_attempts.toLocaleString()} attempts)`],
        ['Delivered GMV', '₹' + m.gmv.toLocaleString()],
        ['CTR (Served)', fmtPct(m.ctr)],
        ['Conversion Rate (24h)', fmtPct(m.conversion_rate)],
        ['Attributed ROAS (24h)', fmtRoas(m.attributed_roas), m.attributed_roas !== null ? 'warn' : '']
      ].map(([l,v,c]) => `<div class="card" style="background:#f9fafb;"><div class="label">${l}</div><div class="val ${c||''}" style="font-size:20px;">${v}</div></div>`).join('');

      if (Array.isArray(data.weekly) && data.weekly.length) {
        const wkItems = data.weekly.map(w => ({label: 'W' + w.week_num, value: Number(w.gmv || 0), color: w.ad_spend > 0 ? '#2563eb' : '#9ca3af'}));
        const maxG = Math.max(...wkItems.map(x => x.value), 1);
        const bars = wkItems.map((d, i) => {
          const bh = (d.value / maxG) * 70;
          const x = 30 + i * 33;
          return `<rect x="${x}" y="${85 - bh}" width="22" height="${Math.max(1, bh)}" rx="2" fill="${d.color}"><title>${d.label}: ₹${d.value.toLocaleString()}</title></rect>` +
                 `<text x="${x + 11}" y="100" text-anchor="middle" font-size="9" fill="#6b7280">${d.label}</text>`;
        }).join('');
        document.getElementById('restWeeklyChart').innerHTML =
          `<div class="label" style="margin-bottom:4px;">Selected Restaurant Weekly Delivered GMV (Blue = Active Ad Spend Week)</div>` +
          `<svg role="img" aria-label="Selected restaurant weekly GMV" viewBox="0 0 900 108" style="width:100%;height:auto;background:#f9fafb;border-radius:8px;">${bars}</svg>`;
      }
    }

    async function load() {
      try {
        const st = await (await fetch('/api/analyst/status')).json();
        const badge = document.getElementById('analystModeBadge');
        if (st && st.llm_enabled) {
          badge.textContent = 'Mode: Hybrid (Deterministic + Nemotron Governed SQL)';
          badge.style.background = '#eef2ff';
          badge.style.color = '#3730a3';
        } else {
          badge.textContent = 'Mode: Deterministic Semantic Engine';
          badge.style.background = '#ecfdf5';
          badge.style.color = '#065f46';
        }
      } catch (_) {}

      const ads = await (await fetch('/api/dashboard/ads')).json();
      cachedAdsData = ads;
      if (ads.dataset_coverage) {
        const dc = ads.dataset_coverage;
        document.getElementById('datasetRangeBar').innerHTML =
          `<span><strong>Observation Window:</strong> ${esc(dc.start_date)} to ${esc(dc.end_date)} • ${dc.project_weeks} Project Weeks • ${dc.cities} Cities • ${dc.restaurants.toLocaleString()} Restaurants</span>` +
          `<span>Wave 1 Rollout: ${esc(dc.wave_1_launch_date)} (W9) • Wave 2 Rollout: ${esc(dc.wave_2_launch_date)} (W17)</span>`;
      }
      const k = ads.kpis;
      document.getElementById('kpis').innerHTML = [
        ['Total Billed Ad Spend', '₹' + k.ad_spend.toLocaleString(), '', `All ${k.clicks.toLocaleString()} billed clicks`],
        ['CTR / CPC', (k.ctr*100).toFixed(2) + '% • ₹' + k.cpc.toFixed(2), '', 'Served impressions (D-002)'],
        ['In-Flight Budget Utilized', k.budget_utilization_pct.toFixed(1) + '%', '', '₹7.77M of ₹21.40M flight budget'],
        ['Attributed ROAS (Sales)', k.attributed_roas.toFixed(2) + 'x', 'warn', '24h last-click descriptive (D-010)'],
        ['Causal Incremental ROAS', k.incremental_roas.toFixed(2) + 'x (CI ' + k.incremental_roas_ci_95[0].toFixed(2) + '–' + k.incremental_roas_ci_95[1].toFixed(2) + 'x)', 'good', 'Primary restaurant-clustered 95% CI (D-016)'],
        ['Incremental GMV', '₹' + Math.round(k.incremental_gmv).toLocaleString(), '', "Callaway–Sant'Anna DiD"],
        ['Incremental Orders', Math.round(k.incremental_orders).toLocaleString(), '', '411 treated vs 669 controls']
      ].map(([l,v,c,sub]) => `<div class="card"><div class="label">${l}</div><div class="val ${c||''}">${v}</div>${sub ? `<div class="sub-note">${sub}</div>` : ''}</div>`).join('');

      renderWeeklyTrends();
      renderRoasComparison(ads.roas_comparison);
      renderBudgetPanel(ads.budget_utilization);
      renderWeek21Panel(ads.week21_incident);

      document.getElementById('cityTbl').innerHTML =
        '<tr><th>City</th><th>GMV</th><th>Impressions</th><th>Clicks</th><th>CTR</th><th>Spend</th><th>Attributed ROAS</th></tr>' +
        ads.by_city.map(r => `<tr><td>${esc(r.city)}</td><td>₹${r.gmv.toLocaleString()}</td><td>${r.impressions.toLocaleString()}</td><td>${r.clicks.toLocaleString()}</td><td>${(r.ctr*100).toFixed(2)}%</td><td>₹${r.spend.toLocaleString()}</td><td>${r.attributed_roas.toFixed(2)}x</td></tr>`).join('');
      const dir = await (await fetch('/api/restaurants')).json();
      allRestOptions = dir.options || [];
      const cities = [...new Set(allRestOptions.map(o => o.city))].sort();
      document.getElementById('restCityFilter').innerHTML =
        '<option value="">All Cities</option>' + cities.map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join('');
      filterRestaurantOptions();
    }

    function buildBoundedHistory() {
      return conversationExchanges.slice(-MAX_HISTORY_TURNS).map(ex => ({
        question: String(ex.question || '').slice(0, MAX_HISTORY_CHARS),
        answer: String((ex.response && ex.response.answer) || '').slice(0, MAX_HISTORY_CHARS)
      }));
    }

    function setAskLoading(loading) {
      isAskPending = loading;
      const loadingEl = document.getElementById('askLoading');
      if (loadingEl) loadingEl.style.display = loading ? 'block' : 'none';
      ['q', 'askSubmitBtn', 'followUpInput', 'followUpBtn', 'clearConvBtn', 'clearConvTopBtn'].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.disabled = loading;
      });
      document.querySelectorAll('.ask-quick-pill').forEach(btn => { btn.disabled = loading; });
    }

    function showAskError(msg) {
      const errEl = document.getElementById('askError');
      if (!errEl) return;
      if (msg) {
        errEl.textContent = msg;
        errEl.style.display = 'block';
      } else {
        errEl.textContent = '';
        errEl.style.display = 'none';
      }
    }

    function renderConversation() {
      const panel = document.getElementById('ansPanel');
      const thread = document.getElementById('conversationThread');
      const followZone = document.getElementById('followUpZone');
      const topClear = document.getElementById('clearConvTopBtn');
      const info = document.getElementById('convContextInfo');

      if (!conversationExchanges.length) {
        panel.style.display = 'none';
        followZone.style.display = 'none';
        if (topClear) topClear.style.display = 'none';
        thread.innerHTML =
          `<div id="ansProvenance" style="margin-bottom:6px;"></div>` +
          `<div id="ans" style="font-size:14px;line-height:1.5;"></div>` +
          `<div id="ansCaveats" style="font-size:12px;color:#4b5563;margin-top:6px;"></div>` +
          `<div id="askChart" style="display:none;margin-top:12px;"></div>` +
          `<div id="askTblWrap" style="display:none;margin-top:12px;overflow-x:auto;"><table id="askTbl"></table></div>` +
          `<details id="sqlDetails" class="sql-inspector" style="display:none;" open>` +
          `<summary>Validated Read-Only SQL &amp; Methodology Provenance</summary>` +
          `<div id="sqlMeta" style="font-size:11.5px;color:#6b7280;margin-top:5px;"></div>` +
          `<pre id="sqlbox" style="display:none;"></pre></details>`;
        return;
      }

      panel.style.display = 'block';
      followZone.style.display = 'block';
      if (topClear) topClear.style.display = 'inline-block';
      const sentCount = Math.min(conversationExchanges.length, MAX_HISTORY_TURNS);
      if (info) {
        info.innerHTML = `<strong>Session Conversation (${conversationExchanges.length} ${conversationExchanges.length === 1 ? 'exchange' : 'exchanges'})</strong> ` +
          `<span style="color:#6b7280;">• in-memory only (cleared on page reload) • ${sentCount}/${MAX_HISTORY_TURNS} recent turn(s) active for follow-up context</span>`;
      }

      const lastIdx = conversationExchanges.length - 1;
      thread.innerHTML = conversationExchanges.map((ex, idx) => {
        const res = ex.response || {};
        const isLast = idx === lastIdx;
        const isNemotron = String(res.engine || '').startsWith('nemotron');
        let provHtml = isNemotron
          ? `<span class="badge" style="background:#eef2ff;color:#3730a3;">Engine: Nemotron-Assisted (Governed Read-Only SQL)</span>`
          : `<span class="badge" style="background:#ecfdf5;color:#065f46;">Engine: Deterministic Semantic Router</span>`;
        if (res.fallback_used) {
          provHtml += `<span class="badge" style="background:#fef3c7;color:#92400e;">Fallback to Deterministic Engine</span>`;
        }
        if (res.value !== null && res.value !== undefined) {
          provHtml += `<span class="badge" style="background:#f3f4f6;color:#1f2937;">Scalar Value: ${esc(res.value)}</span>`;
        }

        const cavParts = [];
        if (res.plan_summary) cavParts.push(`<strong>Query Plan:</strong> ${esc(res.plan_summary)}`);
        if (Array.isArray(res.caveats) && res.caveats.length) {
          cavParts.push(`<strong>Analytical Caveats:</strong> ${res.caveats.map(esc).join(' • ')}`);
        }

        const visuals = buildAskVisualsParts(res);
        const hasSql = Boolean(res.sql);
        const metaItems = [
          'Execution Mode: Read-Only DuckDB',
          'Governance: semantic/metrics.yml + sql_guard.py',
          isNemotron ? `Model: ${res.model || 'Nemotron'}` : 'Router: Deterministic Semantic Templates'
        ];
        if (res.latency_ms) metaItems.push(`Latency: ${Math.round(res.latency_ms)} ms`);

        const provId = isLast ? ' id="ansProvenance"' : '';
        const ansId = isLast ? ' id="ans"' : '';
        const cavId = isLast ? ' id="ansCaveats"' : '';
        const chartId = isLast ? ' id="askChart"' : '';
        const tblWrapId = isLast ? ' id="askTblWrap"' : '';
        const tblId = isLast ? ' id="askTbl"' : '';
        const sqlDetId = isLast ? ' id="sqlDetails"' : '';
        const sqlMetaId = isLast ? ' id="sqlMeta"' : '';
        const sqlBoxId = isLast ? ' id="sqlbox"' : '';
        const turnBadge = ex.isFollowUp ? `Follow-up #${idx}` : 'Initial Question';

        return (
          `<div class="conv-exchange${ex.isFollowUp ? ' is-followup' : ''}" data-turn="${idx + 1}">` +
          `<div class="conv-q"><span class="label" style="margin-right:6px;">Turn ${idx + 1} (${turnBadge}):</span><strong>${esc(ex.question)}</strong></div>` +
          `<div${provId} class="turn-provenance" style="margin-bottom:6px;">${provHtml}</div>` +
          `<div${ansId} class="turn-answer" style="font-size:14px;line-height:1.5;"><strong>Answer:</strong> ${esc(res.answer)}</div>` +
          `<div${cavId} class="turn-caveats" style="font-size:12px;color:#4b5563;margin-top:6px;">${cavParts.join('<br/>')}</div>` +
          `<div${chartId} class="turn-chart" style="display:${visuals.chartHtml ? 'block' : 'none'};margin-top:12px;">${visuals.chartHtml}</div>` +
          `<div${tblWrapId} class="turn-tbl-wrap" style="display:${visuals.tableHtml ? 'block' : 'none'};margin-top:12px;overflow-x:auto;"><table${tblId} class="turn-tbl">${visuals.tableHtml}</table></div>` +
          `<details${sqlDetId} class="sql-inspector" style="display:${hasSql ? 'block' : 'none'};"${isLast ? ' open' : ''}>` +
          `<summary>Validated Read-Only SQL &amp; Methodology Provenance</summary>` +
          `<div${sqlMetaId} class="turn-sql-meta" style="font-size:11.5px;color:#6b7280;margin-top:5px;">${hasSql ? esc(metaItems.join(' • ')) : ''}</div>` +
          `<pre${sqlBoxId} class="turn-sqlbox" style="display:${hasSql ? 'block' : 'none'};">${hasSql ? esc(res.sql) : ''}</pre>` +
          `</details></div>`
        );
      }).join('');
    }

    function clearConversation() {
      if (isAskPending) return;
      conversationExchanges = [];
      showAskError('');
      const qEl = document.getElementById('q');
      const fuEl = document.getElementById('followUpInput');
      if (qEl) qEl.value = '';
      if (fuEl) fuEl.value = '';
      renderConversation();
    }

    async function submitQuestion(rawQuestion, isFollowUp) {
      if (isAskPending) return false;
      const trimmed = String(rawQuestion || '').trim();
      if (!trimmed) return false;
      if (trimmed.length > MAX_QUESTION_CHARS) {
        showAskError(`Question exceeds the ${MAX_QUESTION_CHARS}-character safety limit (${trimmed.length} characters). Please shorten your question.`);
        return false;
      }

      showAskError('');
      const historyPayload = buildBoundedHistory();
      setAskLoading(true);
      try {
        const resp = await fetch('/api/ask', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({question: trimmed, history: historyPayload})
        });
        if (!resp.ok) {
          throw new Error(`API returned HTTP ${resp.status}`);
        }
        const res = await resp.json();
        if (!res || typeof res.answer !== 'string') {
          throw new Error('Malformed response from /api/ask');
        }
        conversationExchanges.push({
          question: trimmed,
          isFollowUp: Boolean(isFollowUp && conversationExchanges.length > 0),
          response: res
        });
        renderConversation();
        return true;
      } catch (err) {
        showAskError(`Unable to complete request (${err && err.message ? err.message : 'network error'}). Earlier conversation turns have been preserved.`);
        return false;
      } finally {
        setAskLoading(false);
      }
    }

    function quickAsk(text) {
      if (isAskPending) return;
      if (conversationExchanges.length === 0) {
        document.getElementById('q').value = text;
        ask();
      } else {
        const fu = document.getElementById('followUpInput');
        fu.value = text;
        askFollowUp();
      }
    }

    async function ask() {
      const q = document.getElementById('q').value;
      await submitQuestion(q, conversationExchanges.length > 0);
    }

    async function askFollowUp() {
      const fu = document.getElementById('followUpInput');
      const ok = await submitQuestion(fu.value, true);
      if (ok) fu.value = '';
    }
    load();
  </script>
</body>
</html>"""


# ---------------------------------------------------------------------------
# Shared page shell + CSS (used by the two Decision Intelligence pages)
# ---------------------------------------------------------------------------
def _esc_html(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#39;")


def _PAGE_CSS() -> str:
    return """
* { box-sizing: border-box; }
body { font-family: system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 0; background: #f6f7fb; color: #1f2937; }
a { color: #2563eb; text-decoration: none; }
a:hover { text-decoration: underline; }
header { background: #111827; color: #fff; padding: 12px 24px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; position: sticky; top: 0; z-index: 20; box-shadow: 0 1px 3px rgba(0,0,0,0.08); }
.shell { display: flex; flex-direction: column; }
.sidebar-wrap { display: flex; }
aside#sidebar { width: 250px; flex-shrink: 0; background: #111827; color: #e5e7eb; border-right: 1px solid #1f2937; overflow-y: auto; }
.nav-brand { padding: 16px 18px; font-weight: 700; font-size: 15px; color: #fff; border-bottom: 1px solid #1f2937; background: #0f172a; }
.nav-brand .sub { font-size: 11px; color: #9ca3af; font-weight: 400; display: block; margin-top: 2px; }
nav { padding: 12px 8px; }
.nav-section { font-size: 10px; text-transform: uppercase; letter-spacing: .06em; color: #9ca3af; padding: 10px 16px 4px 16px; display: block; }
.nav-item { display: block; padding: 8px 14px; border-radius: 6px; color: #cbd5e1; font-size: 13px; margin: 1px 8px; }
.nav-item:hover { background: #1f2937; color: #fff; text-decoration: none; }
.nav-item.active { background: #2563eb; color: #fff; }
.nav-footer { padding: 14px 16px; font-size: 11px; color: #9ca3af; border-top: 1px solid #1f2937; }
.nav-footer .nav-item { color: #fff; margin: 6px 0; display: inline-block; }
.nav-footer .nav-item:hover { background: #1f2937; }
.nav-note { margin-top: 8px; font-size: 10.5px; line-height: 1.4; color: #9ca3af; }
.page-main { flex: 1; min-height: 60vh; overflow-y: auto; padding: 22px 26px 40px; }
.page-header { margin-bottom: 14px; }
.page-header h1 { margin: 0 0 2px 0; font-size: 20px; font-weight: 700; color: #111827; }
.page-header .subtitle { font-size: 12.5px; color: #6b7280; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin-bottom: 16px; }
.two-col { display: grid; grid-template-columns: repeat(auto-fit, minmax(430px, 1fr)); gap: 16px; margin-bottom: 16px; }
.card { background: #fff; border-radius: 10px; border: 1px solid #e5e7eb; padding: 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.06); margin-bottom: 14px; }
.card h3 { margin: 0 0 8px 0; font-size: 14px; color: #111827; }
.label { font-size: 11px; color: #6b7280; text-transform: uppercase; letter-spacing: .04em; margin-bottom: 4px; display: block; }
.val { font-size: 21px; font-weight: 700; color: #111827; }
.sub-note { font-size: 11px; color: #6b7280; line-height: 1.4; }
table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
th, td { text-align: left; padding: 7px 9px; border-bottom: 1px solid #e5e7eb; }
th { background: #f9fafb; font-weight: 600; color: #374151; font-size: 11.5px; text-transform: uppercase; letter-spacing: .03em; }
tr:hover { background: #f9fafb; }
.num { text-align: right; }
.btn-group { display: flex; gap: 8px; flex-wrap: wrap; }
button { background: #e11d48; color: #fff; border: 0; border-radius: 8px; padding: 8px 14px; font-weight: 600; font-size: 13px; cursor: pointer; }
button.secondary { background: #2563eb; }
button.ghost { background: #f3f4f6; color: #374151; border: 1px solid #e5e7eb; }
button:hover { opacity: 0.9; }
button:disabled { opacity: 0.6; cursor: not-allowed; }
.control-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin-top: 8px; }
.control-group { display: flex; flex-direction: column; gap: 4px; }
.control-label { font-size: 12px; color: #374151; font-weight: 600; }
select, input[type=number] { padding: 8px 10px; border: 1px solid #d1d5db; border-radius: 8px; font-size: 13px; background: #fff; }
select { cursor: pointer; }
.loading-bar { display: none; margin: 8px 0; padding: 10px 14px; border-radius: 8px; background: #eff6ff; border: 1px solid #bfdbfe; color: #1e40af; font-size: 13px; font-weight: 500; }
.error-bar { display: none; margin: 8px 0; padding: 10px 14px; border-radius: 8px; background: #fef2f2; border: 1px solid #fecaca; color: #991b1b; font-size: 13px; font-weight: 500; }
.bar-row { display: flex; align-items: center; gap: 8px; margin: 6px 0; font-size: 12px; }
.bar-track { flex: 1; background: #f3f4f6; height: 10px; border-radius: 6px; overflow: hidden; }
.bar-fill { height: 100%; border-radius: 6px; background: #2563eb; }
svg { overflow: visible; }
@media (max-width: 900px) {
  .sidebar-wrap { flex-direction: column; }
  aside#sidebar { width: 100%; border-right: 0; border-bottom: 1px solid #1f2937; }
  .page-main { padding: 16px 18px 40px; }
}
"""


def _SIDEBAR(active: str) -> str:
    def item(href: str, label: str, match: str) -> str:
        mark = " active" if active == match else ""
        return '<a href="' + _esc_html(href) + '" class="nav-item' + mark + '">' + _esc_html(label) + '</a>'
    return (
        '<aside id="sidebar">'
        '<div class="nav-brand">Tomato Ads Intelligence<div class="sub">Decision Intelligence Platform</div></div>'
        '<nav>'
        '<span class="nav-section">Decision Intelligence</span>'
        + item('/', 'Business Intelligence', 'bi')
        + item('/budget-optimizer', 'Budget Optimizer', 'budget-optimizer')
        + item('/forecast-uncertainty', 'Forecast & Uncertainty', 'forecast-uncertainty')
        + '<span class="nav-section">Analytics</span>'
        + item('/', 'AI Analyst (Semantic)', 'ai')
        + '</nav>'
        '<div class="nav-footer">'
        '<a href="/executive-readout.pdf" target="_blank" rel="noopener" class="nav-item">Executive Readout PDF</a>'
        '<div class="nav-note">Login-free public access \u2022 Read-only DuckDB \u2022 No signup required</div>'
        '</div>'
        '</aside>'
    )


def _PAGE_SHELL(title: str, active: str, section_id: str, section_title: str, section_subtitle: str, content_html: str, script_html: str) -> str:
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"/>'
        '<title>' + _esc_html(title) + '</title>'
        '<style>' + _PAGE_CSS() + '</style>'
        '</head><body>'
        '<header>'
        '<div style="display:flex;align-items:center;gap:10px;"><strong>Tomato Ads Intelligence</strong> <span style="opacity:.75;font-size:12px;">\u2022 Decision Intelligence</span></div>'
        '<div style="font-size:13px;display:flex;align-items:center;gap:10px;">'
        '<a href="/" style="padding:6px 10px;border-radius:6px;font-weight:600;">Home / Business Intelligence</a>'
        '<a href="/executive-readout.pdf" target="_blank" rel="noopener" style="padding:6px 10px;border-radius:6px;font-weight:600;">Executive Readout PDF</a>'
        '</div>'
        '</header>'
        '<div class="shell"><div class="sidebar-wrap">'
        + _SIDEBAR(active) +
        '<main class="page-main">'
        '<div class="page-header"><h1 id="pageTitle">' + _esc_html(section_title) + '</h1>'
        '<div class="subtitle">' + _esc_html(section_subtitle) + '</div></div>'
        + content_html +
        '</main></div></div>'
        '<script>' + script_html + '</script>'
        '</body></html>'
    )


# ---------------------------------------------------------------------------
# Budget Optimizer controls + script
# ---------------------------------------------------------------------------
def _OPTIMIZER_CONTROLS() -> str:
    return (
        '<div class="card" style="margin-bottom:16px;">'
        '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">'
        '<h3 style="margin:0;">Optimization Controls</h3>'
        '<div style="display:flex;gap:8px;">'
        '<button id="optRunBtn" type="button" onclick="runOptimization()">Run Optimization</button>'
        '<button id="optResetBtn" type="button" onclick="resetDefaults()">Reset to Defaults</button>'
        '</div></div>'
        '<div class="control-row">'
        '<div class="control-group"><label class="control-label">Total Budget (INR)</label>'
        '<input id="optTotalBudget" type="number" step="100000"/></div>'
        '<div class="control-group"><label class="control-label">Max Increase per Campaign (%)</label>'
        '<input id="optMaxInc" type="number" step="5"/></div>'
        '<div class="control-group"><label class="control-label">Max Decrease per Campaign (%)</label>'
        '<input id="optMaxDec" type="number" step="5"/></div>'
        '<div class="control-group"><label class="control-label">Min Allocation per Campaign (INR)</label>'
        '<input id="optMinAlloc" type="number" step="500"/></div>'
        '<div class="control-group"><label class="control-label">Objective</label>'
        '<select id="optObjective">'
        '<option value="maximize_incremental_gmv">Maximize est. incremental GMV (diminishing returns)</option>'
        '<option value="attributed_roas_weighted">Weight by attributed ROAS (descriptive)</option>'
        '<option value="equal_split">Equal allocation across campaigns</option>'
        '<option value="break_even_causal">Causal break-even (iROAS &gt;= 1.0x)</option>'
        '</select></div>'
        '<div class="control-group"><label class="control-label">City Filter</label>'
        '<select id="optCity"><option value="">All Cities</option></select></div>'
        '<div class="control-group"><label class="control-label">Response Curve Alpha (diminishing returns)</label>'
        '<input id="optAlpha" type="number" step="0.05" min="0.05" max="0.95"/></div>'
        '</div>'
        '</div>'
    )


def _OPTIMIZER_SCRIPT() -> str:
    return """
const optState = { cities: [], defaults: null, result: null };
const $ = (id) => document.getElementById(id);
function esc(s){ return String(s ?? '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m])); }
function fmtInr(v){ const x = Number(v); if (!Number.isFinite(x)) return '\\u20b90'; return (x < 0 ? '\\u2212\\u20b9' : '\\u20b9') + Math.abs(x).toLocaleString(undefined,{maximumFractionDigits:0}); }
function fmtRoas(v){ const x = Number(v); return Number.isFinite(x) ? x.toFixed(2) + 'x' : 'N/A'; }
function fmtPct(v){ const x = Number(v); return Number.isFinite(x) ? x.toFixed(2) + '%' : 'N/A'; }
function setLoading(show){ $('optLoading').style.display = show ? 'block' : 'none'; $('optRunBtn').disabled = show; }
function setError(msg){ const el = $('optError'); el.textContent = msg; el.style.display = msg ? 'block' : 'none'; }

async function loadOptimizer(){
  setLoading(true); setError('');
  try {
    const resp = await fetch('/api/optimizer/summary');
    const data = await resp.json();
    if (data.error) throw new Error(data.error);
    optState.cities = data.cities || [];
    const citySel = $('optCity');
    citySel.innerHTML = '<option value="">All Cities</option>' + optState.cities.map(c => '<option value="' + esc(c) + '">' + esc(c) + '</option>').join('');
    optState.defaults = data.defaults;
    const k = optState.defaults.kpis;
    $('optTotalBudget').value = k.total_available_budget;
    $('optMaxInc').value = 50;
    $('optMaxDec').value = 50;
    $('optMinAlloc').value = 1000;
    $('optObjective').value = optState.defaults.objective || 'maximize_incremental_gmv';
    $('optAlpha').value = 0.5;
    await runOptimization();
  } catch (err) {
    setError('Failed to load optimizer: ' + (err && err.message ? err.message : 'network error'));
  } finally { setLoading(false); }
}

async function runOptimization(){
  setLoading(true); setError('');
  try {
    const payload = {
      total_budget: parseFloat($('optTotalBudget').value) || 0,
      max_increase_pct: parseFloat($('optMaxInc').value) || 0,
      max_decrease_pct: parseFloat($('optMaxDec').value) || 0,
      min_allocation: parseFloat($('optMinAlloc').value) || 0,
      objective: $('optObjective').value,
      city: $('optCity').value || null,
      response_alpha: parseFloat($('optAlpha').value) || 0.5,
    };
    const resp = await fetch('/api/optimizer/run', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const data = await resp.json();
    if (data.error) throw new Error(data.error);
    optState.result = data;
    renderResult(data);
  } catch (err) {
    setError('Optimization failed: ' + (err && err.message ? err.message : 'network error'));
  } finally { setLoading(false); }
}

function resetDefaults(){
  if (!optState.defaults) return;
  const k = optState.defaults.kpis;
  $('optTotalBudget').value = k.total_available_budget;
  $('optMaxInc').value = 50;
  $('optMaxDec').value = 50;
  $('optMinAlloc').value = 1000;
  $('optObjective').value = 'maximize_incremental_gmv';
  $('optAlpha').value = 0.5;
  runOptimization();
}

function renderKPIs(k){
  $('optKpis').innerHTML =
    '<div class="card" style="background:#f9fafb;"><div class="label">Total Available Budget</div><div class="val">' + fmtInr(k.total_available_budget) + '</div></div>'
    + '<div class="card" style="background:#f9fafb;"><div class="label">Current Allocation</div><div class="val">' + fmtInr(k.current_allocation) + '</div><div class="sub-note" style="font-size:10px;">scheduled flight budget (daily x days), not actual spend</div></div>'
    + '<div class="card" style="background:#f9fafb;"><div class="label">Proposed Allocation</div><div class="val">' + fmtInr(k.proposed_allocation) + '</div></div>'
    + '<div class="card" style="background:#f9fafb;"><div class="label">Est. Incremental GMV (Current)</div><div class="val">' + fmtInr(k.est_incremental_gmv_current) + '</div></div>'
    + '<div class="card" style="background:#f9fafb;"><div class="label">Est. Incremental GMV (Proposed)</div><div class="val">' + fmtInr(k.est_incremental_gmv_proposed) + '</div></div>'
    + '<div class="card" style="background:#f9fafb;"><div class="label">Expected Incremental ROAS</div><div class="val">' + fmtRoas(k.expected_incremental_roas) + '</div></div>'
    + '<div class="card" style="background:#f9fafb;"><div class="label">Budget Reallocation</div><div class="val">' + fmtPct(k.budget_reallocation_pct) + '</div></div>'
    + '<div class="card" style="background:#f9fafb;"><div class="label">Campaigns</div><div class="val">' + k.campaigns + '</div></div>';
}

function renderAllocChart(table){
  const items = [...table].sort((a,b) => b.current_budget - a.current_budget).slice(0, 14).reverse();
  const w = 740, padL = 150, padR = 50, padT = 14, padB = 26;
  const rowH = 32;
  const h = padT + padB + items.length * rowH;
  const allVals = items.flatMap(d => [d.current_budget, d.recommended_budget]);
  const maxV = Math.max(...allVals, 1);
  const x = v => padL + (v / maxV) * (w - padL - padR);
  let rows = '';
  items.forEach((d, i) => {
    const cy = padT + i * rowH + rowH / 2;
    const x1 = x(d.current_budget), x2 = x(d.recommended_budget);
    rows += '<line x1="' + padL + '" y1="' + cy + '" x2="' + (w - padR) + '" y2="' + cy + '" stroke="#e5e7eb"/>'
      + '<rect x="' + padL + '" y="' + (cy - 7) + '" width="' + Math.max(1, x1 - padL) + '" height="14" rx="4" fill="#9ca3af" opacity="0.55"/>'
      + '<rect x="' + padL + '" y="' + (cy - 7) + '" width="' + Math.max(1, x2 - padL) + '" height="14" rx="4" fill="#2563eb"/>'
      + '<text x="' + (padL - 8) + '" y="' + (cy + 5) + '" text-anchor="end" font-size="11" fill="#374151" title="' + esc(d.campaign_name) + '">' + esc(d.campaign_id) + '</text>'
      + '<text x="' + (Math.max(x1, x2) + 7) + '" y="' + (cy + 5) + '" font-size="11" font-weight="600" fill="#1f2937">' + fmtInr(d.recommended_budget) + '</text>';
  });
  const maxLabel = Math.max(...allVals);
  $('optChartAlloc').innerHTML =
    '<svg role="img" aria-label="Current vs recommended allocation" viewBox="0 0 ' + w + ' ' + h + '" style="width:100%;height:auto;background:#fff;border-radius:8px;border:1px solid #e5e7eb;">'
    + '<text x="12" y="16" font-size="12" font-weight="700" fill="#1f2937">Grey = current • Blue = recommended</text>'
    + rows
    + '<defs><linearGradient id="gx" x1="0" y1="0" x2="1" y2="0"><stop offset="0%" stop-color="#e5e7eb"/><stop offset="100%" stop-color="#e5e7eb"/></linearGradient></defs>'
    + '</svg>';
}

function renderGmvChart(table){
  const items = [...table].sort((a,b) => b.est_incremental_gmv - a.est_incremental_gmv).slice(0, 14).reverse();
  const w = 740, padL = 150, padR = 50, padT = 14, padB = 26;
  const rowH = 32;
  const h = padT + padB + items.length * rowH;
  const maxV = Math.max(...items.map(d => d.est_incremental_gmv), 1);
  const x = v => padL + (v / maxV) * (w - padL - padR);
  let rows = '';
  items.forEach((d, i) => {
    const cy = padT + i * rowH + rowH / 2;
    const xv = x(d.est_incremental_gmv);
    rows += '<line x1="' + padL + '" y1="' + cy + '" x2="' + (w - padR) + '" y2="' + cy + '" stroke="#e5e7eb"/>'
      + '<rect x="' + padL + '" y="' + (cy - 7) + '" width="' + Math.max(1, xv - padL) + '" height="14" rx="4" fill="#059669"/>'
      + '<text x="' + (padL - 8) + '" y="' + (cy + 5) + '" text-anchor="end" font-size="11" fill="#374151" title="' + esc(d.campaign_name) + '">' + esc(d.campaign_id) + '</text>'
      + '<text x="' + (xv + 7) + '" y="' + (cy + 5) + '" font-size="11" font-weight="600" fill="#1f2937">' + fmtInr(d.est_incremental_gmv) + '</text>';
  });
  $('optChartGmv').innerHTML =
    '<svg role="img" aria-label="Estimated incremental GMV by campaign" viewBox="0 0 ' + w + ' ' + h + '" style="width:100%;height:auto;background:#fff;border-radius:8px;border:1px solid #e5e7eb;">'
    + '<text x="12" y="16" font-size="12" font-weight="700" fill="#1f2937">Estimated incremental GMV (causal-scaled)</text>'
    + rows + '</svg>';
}

function renderUtilChart(k){
  const w = 360, h = 180, padL = 10, padR = 10, padT = 30, padB = 30;
  const items = [
    { label: 'Current Allocation', value: k.current_allocation, color: '#9ca3af' },
    { label: 'Proposed Allocation', value: k.proposed_allocation, color: '#2563eb' },
    { label: 'Total Available Budget', value: k.total_available_budget, color: '#b45309' },
  ];
  const maxV = Math.max(...items.map(d => d.value), 1);
  const x = v => padL + (v / maxV) * (w - padL - padR);
  let bars = '';
  items.forEach((d, i) => {
    const cy = padT + i * 44 + 20;
    const xv = x(d.value);
    bars += '<rect x="' + padL + '" y="' + (cy - 7) + '" width="' + Math.max(1, xv - padL) + '" height="14" rx="4" fill="' + d.color + '"/>'
      + '<text x="' + (padL - 8) + '" y="' + (cy + 5) + '" text-anchor="end" font-size="11.5" fill="#374151">' + esc(d.label) + '</text>'
      + '<text x="' + (xv + 7) + '" y="' + (cy + 5) + '" font-size="11.5" font-weight="600" fill="#1f2937">' + fmtInr(d.value) + '</text>';
  });
  $('optChartUtil').innerHTML =
    '<svg role="img" aria-label="Budget utilization" viewBox="0 0 ' + w + ' ' + h + '" style="width:100%;height:auto;background:#fff;border-radius:8px;border:1px solid #e5e7eb;">'
    + bars + '</svg>';
}

function renderTable(table){
  let th = '<tr><th>Campaign</th><th>City</th><th>Current Budget</th><th>Recommended Budget</th><th>Change</th><th>Change %</th><th>Attr. ROAS</th><th>Est. Incr. GMV</th><th>Est. Incr. ROAS</th></tr>';
  let rows = '';
  for (const d of table) {
    const cls = d.budget_change > 1 ? 'good' : (d.budget_change < -1 ? 'danger' : '');
    rows += '<tr>'
      + '<td>' + esc(d.campaign_id) + '</td>'
      + '<td>' + esc(d.city) + '</td>'
      + '<td class="num">' + fmtInr(d.current_budget) + '</td>'
      + '<td class="num">' + fmtInr(d.recommended_budget) + '</td>'
      + '<td class="num ' + cls + '">' + fmtInr(d.budget_change) + '</td>'
      + '<td class="num ' + cls + '">' + fmtPct(d.change_pct) + '</td>'
      + '<td class="num">' + fmtRoas(d.attributed_roas) + '</td>'
      + '<td class="num">' + fmtInr(d.est_incremental_gmv) + '</td>'
      + '<td class="num">' + fmtRoas(d.est_incremental_roas) + '</td>'
      + '</tr>';
  }
  $('optTable').innerHTML = '<table>' + th + rows + '</table>';
  // simple color classes
  const style = document.createElement('style');
  style.textContent = '.good{color:#047857;font-weight:600;} .danger{color:#be123c;font-weight:600;}';
  document.head.appendChild(style);
}

function renderScenarios(scenarios){
  let rows = '';
  for (const s of scenarios) {
    if (s.error) {
      rows += '<tr><td>' + esc(s.objective_label) + '</td><td colspan="4" class="sub-note">Infeasible under constraints</td></tr>';
      continue;
    }
    rows += '<tr>'
      + '<td>' + esc(s.objective_label) + (s.is_selected ? ' <span style="color:#047857;font-weight:700;">(selected)</span>' : '') + '</td>'
      + '<td class="num">' + fmtInr(s.est_incremental_gmv) + '</td>'
      + '<td class="num">' + fmtRoas(s.expected_incremental_roas) + '</td>'
      + '<td class="num">' + fmtInr(s.total_allocated) + '</td>'
      + '<td class="num">' + fmtPct(s.reallocation_pct) + '</td>'
      + '</tr>';
  }
  $('optScenarios').innerHTML =
    '<table><tr><th>Scenario / Objective</th><th>Est. Incremental GMV</th><th>Exp. Incr. ROAS</th><th>Total Allocated</th><th>Reallocation %</th></tr>' + rows + '</table>';
}

function renderSensitivity(sens){
  let rows = '';
  for (const s of sens) {
    if (s.error) {
      rows += '<tr><td>' + fmtInr(s.total_budget) + '</td><td colspan="3" class="sub-note">Infeasible under constraints</td></tr>';
      continue;
    }
    rows += '<tr>'
      + '<td class="num">' + fmtInr(s.total_budget) + '</td>'
      + '<td class="num">' + fmtInr(s.est_incremental_gmv) + '</td>'
      + '<td class="num">' + fmtRoas(s.expected_incremental_roas) + '</td>'
      + '<td class="num">' + fmtPct(s.reallocation_pct) + '</td>'
      + '</tr>';
  }
  $('optSensitivity').innerHTML =
    '<table><tr><th>Total Budget</th><th>Est. Incremental GMV</th><th>Exp. Incr. ROAS</th><th>Reallocation %</th></tr>' + rows + '</table>';
}

function renderExplanation(data){
  const k = data.kpis;
  const ci = data.kpis;
  $('optExplanation').innerHTML =
    '<strong>Why these changes:</strong> ' + esc(data.explanation) + '\n\n'
    + '<strong>Scenario vs. current:</strong> Moving from current allocation (' + fmtInr(k.current_allocation)
    + ') to proposed (' + fmtInr(k.proposed_allocation) + ') reallocates ' + fmtPct(k.budget_reallocation_pct)
    + ' of the budget. Estimated incremental GMV changes from ' + fmtInr(k.est_incremental_gmv_current)
    + ' to ' + fmtInr(k.est_incremental_gmv_proposed)
    + ' (lift ' + fmtInr(k.est_incremental_gmv_lift) + ').\n'
    + '<strong>Expected incremental ROAS:</strong> ' + fmtRoas(k.expected_incremental_roas)
    + ' (95% range ' + fmtRoas(k.expected_incremental_roas_ci[0]) + '\u2013' + fmtRoas(k.expected_incremental_roas_ci[1]) + ').\n\n'
    + '<strong>Assumptions &amp; limitations:</strong>\n' + esc(data.assumptions);
}

loadOptimizer();
"""


# ---------------------------------------------------------------------------
# Forecast & Uncertainty controls + script
# ---------------------------------------------------------------------------
def _FORECAST_CONTROLS() -> str:
    return (
        '<div class="card" style="margin-bottom:16px;">'
        '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">'
        '<h3 style="margin:0;">Forecast Controls</h3>'
        '<div class="btn-group">'
        '<button id="fcRunBtn" type="button" class="secondary" onclick="runForecast()">Run Forecast</button>'
        '<button id="fcResetBtn" type="button" class="ghost" onclick="resetForecastDefaults()">Reset to Defaults</button>'
        '</div>'
        '</div>'
        '<div class="control-row">'
        '<div class="control-group"><label class="control-label">Forecast Target</label>'
        '<select id="fcTarget">'
        '<option value="gmv">Delivered GMV</option>'
        '<option value="orders">Delivered Orders</option>'
        '<option value="ad_spend">Boost Ad Spend</option>'
        '</select></div>'
        '<div class="control-group"><label class="control-label">Forecast Horizon (weeks)</label>'
        '<select id="fcHorizon">'
        '<option value="4">4 weeks</option>'
        '<option value="6">6 weeks</option>'
        '<option value="8">8 weeks</option>'
        '</select></div>'
        '<div class="control-group"><label class="control-label">Forecast Model</label>'
        '<select id="fcModel">'
        '<option value="auto">Auto-select (rolling-origin CV)</option>'
        '<option value="naive">Naive (random walk)</option>'
        '<option value="drift">Drift (linear extrapolation)</option>'
        '<option value="ses">Simple Exponential Smoothing</option>'
        '<option value="holt">Holt\'s Linear Trend</option>'
        '</select></div>'
        '<div class="control-group"><label class="control-label">City Filter</label>'
        '<select id="fcCity"><option value="">All Cities</option></select></div>'
        '<div class="control-group"><label class="control-label">Bootstrap Samples</label>'
        '<input id="fcBootstrap" type="number" value="2000" step="500"/></div>'
        '</div>'
        '</div>'
    )


def _FORECAST_SCRIPT() -> str:
    return """
const fcState = { cities: [], result: null };
const $ = (id) => document.getElementById(id);
function esc(s){ return String(s ?? '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m])); }
function fmtInr(v){ const x = Number(v); if (!Number.isFinite(x)) return '\\u20b90'; return (x < 0 ? '\\u2212\\u20b9' : '\\u20b9') + Math.abs(x).toLocaleString(undefined,{maximumFractionDigits:0}); }
function fmtNum(v){ const x = Number(v); return Number.isFinite(x) ? x.toLocaleString(undefined,{maximumFractionDigits:2}) : '\\u2014'; }
function setLoading(show){ $('fcLoading').style.display = show ? 'block' : 'none'; $('fcRunBtn').disabled = show; }
function setError(msg){ const el = $('fcError'); el.textContent = msg; el.style.display = msg ? 'block' : 'none'; }

async function loadForecast(){
  setLoading(true); setError('');
  try {
    const resp = await fetch('/api/forecast/summary?target=gmv');
    const data = await resp.json();
    if (data.error) throw new Error(data.error);
    fcState.cities = data.coverage.cities || [];
    const citySel = $('fcCity');
    citySel.innerHTML = '<option value="">All Cities</option>' + fcState.cities.map(c => '<option value="' + esc(c) + '">' + esc(c) + '</option>').join('');
    $('fcHorizon').value = 8;
    $('fcModel').value = 'auto';
    $('fcBootstrap').value = 2000;
    await runForecast();
  } catch (err) {
    setError('Failed to load forecast: ' + (err && err.message ? err.message : 'network error'));
  } finally { setLoading(false); }
}

async function runForecast(){
  setLoading(true); setError('');
  try {
    const payload = {
      target: $('fcTarget').value,
      horizon: parseInt($('fcHorizon').value) || 8,
      model: $('fcModel').value,
      city: $('fcCity').value || null,
      n_bootstrap: parseInt($('fcBootstrap').value) || 2000,
    };
    const resp = await fetch('/api/forecast/run', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const data = await resp.json();
    if (data.error) throw new Error(data.error);
    fcState.result = data;
    renderForecast(data);
    const compResp = await fetch('/api/forecast/model-comparison?target=' + encodeURIComponent(payload.target) + '&horizon=' + payload.horizon + (payload.city ? '&city=' + encodeURIComponent(payload.city) : ''));
    const comp = await compResp.json();
    renderModelComparison(comp);
  } catch (err) {
    setError('Forecast failed: ' + (err && err.message ? err.message : 'network error'));
  } finally { setLoading(false); }
}

function resetForecastDefaults(){
  $('fcTarget').value = 'gmv';
  $('fcHorizon').value = 8;
  $('fcModel').value = 'auto';
  $('fcCity').value = '';
  $('fcBootstrap').value = 2000;
  runForecast();
}

function renderKPIs(data){
  const cards = [
    ['Latest Actual', fmtInr(data.last_actual) + ' (W' + data.last_actual_week + ')'],
    ['Forecast Next Period', fmtInr(data.forecast_next_period)],
    ['Forecast Horizon-End', fmtInr(data.forecast_horizon_end)],
    ['Direction', data.forecast_direction.charAt(0).toUpperCase() + data.forecast_direction.slice(1)],
    ['Model Used', data.model_used.toUpperCase()],
    ['Observations', data.n_observations + ' weeks'],
  ];
  $('fcKpis').innerHTML = cards.map(([l,v]) =>
    '<div class="card" style="background:#f9fafb;"><div class="label">' + esc(l) + '</div><div class="val">' + esc(v) + '</div></div>').join('');
}

function renderForecastChart(data){
  const hist = data.historical;
  const fc = data.forecast;
  const width = 920, height = 300, padL = 70, padR = 50, padT = 30, padB = 42;
  const allX = hist.map(d => d.week).concat(fc.map(d => d.week));
  const allY = hist.map(d => d.value).concat(fc.map(d => d.value), fc.map(d => d.lo95), fc.map(d => d.hi95));
  const minX = Math.min(...allX), maxX = Math.max(...allX);
  const minY = Math.min(...allY), maxY = Math.max(...allY);
  const rangeY = maxY - minY || 1;
  const x = w => padL + ((w - minX) / (maxX - minX || 1)) * (width - padL - padR);
  const y = v => padT + (maxY - v) / rangeY * (height - padT - padB);
  const band95 = fc.map(d => '<rect x="' + (x(d.week) - 6) + '" y="' + y(d.hi95) + '" width="12" height="' + Math.max(1, y(d.lo95) - y(d.hi95)) + '" fill="#fecaca" rx="2"/>').join('');
  const band80 = fc.map(d => '<rect x="' + (x(d.week) - 4) + '" y="' + y(d.hi80) + '" width="8" height="' + Math.max(1, y(d.lo80) - y(d.hi80)) + '" fill="#fcd34d" rx="2"/>').join('');
  const histPts = hist.map(d => x(d.week) + ',' + y(d.value)).join(' ');
  const fcPts = fc.map(d => x(d.week) + ',' + y(d.value)).join(' ');
  const connector = hist.length && fc.length ? hist[hist.length - 1].week + ',' + y(hist[hist.length - 1].value) + ' ' + fc[0].week + ',' + y(fc[0].value) : '';
  let histLine = '', fcLine = '';
  if (histPts) histLine = '<polyline points="' + histPts + '" fill="none" stroke="#2563eb" stroke-width="2.5"/>';
  if (fcPts) fcLine = '<polyline points="' + (connector ? connector + ' ' : '') + fcPts + '" fill="none" stroke="#b45309" stroke-width="2.5" stroke-dasharray="6,4"/>';
  const yTicks = 5;
  let grid = '', yaxis = '';
  for (let i = 0; i <= yTicks; i++){
    const v = minY + (maxY - minY) * (i / yTicks);
    const yy = y(v);
    grid += '<line x1="' + padL + '" y1="' + yy + '" x2="' + (width - padR) + '" y2="' + yy + '" stroke="#e5e7eb" stroke-dasharray="3,3"/>';
    yaxis += '<text x="' + (padL - 8) + '" y="' + (yy + 4) + '" text-anchor="end" font-size="10" fill="#6b7280">' + fmtInr(v).replace(/\\u20b9/g,'') + '</text>';
  }
  let xaxis = '';
  const xTicks = hist.length > 0 ? [hist[0].week, hist[Math.floor(hist.length/2)].week, hist[hist.length-1].week, fc[fc.length-1].week] : [];
  xTicks.forEach(w => {
    xaxis += '<text x="' + x(w) + '" y="' + (height - padB + 16) + '" text-anchor="middle" font-size="10" fill="#6b7280">W' + w + '</text>';
    xaxis += '<line x1="' + x(w) + '" y1="' + (height - padB) + '" x2="' + x(w) + '" y2="' + (height - padB + 4) + '" stroke="#9ca3af" stroke-width="1"/>';
  });
  $('fcChart').innerHTML =
    '<svg role="img" aria-label="Forecast with prediction intervals" viewBox="0 0 ' + width + ' ' + (height + 30) + '" style="width:100%;height:auto;background:#fff;border-radius:8px;border:1px solid #e5e7eb;">'
    + '<defs><clipPath id="plot"><rect x="' + padL + '" y="' + padT + '" width="' + (width - padL - padR) + '" height="' + (height - padT - padB) + '"/></clipPath></defs>'
    + grid
    + '<g clip-path="url(#plot)">' + band95 + band80 + histLine + fcLine + '</g>'
    + yaxis + xaxis
    + '<text x="12" y="18" font-size="12" font-weight="700" fill="#1f2937">' + esc(data.target_label) + '</text>'
    + '<text x="12" y="36" font-size="11" fill="#6b7280">Solid = historical actuals \u2022 Orange dashed = forecast \u2022 Red band = 95% PI \u2022 Amber band = 80% PI</text>'
    + '</svg>';
}

function renderSummary(data){
  const u = data.uncertainty;
  $('fcSummary').innerHTML =
    '<div style="display:flex;gap:16px;flex-wrap:wrap;">'
    + '<div class="card" style="background:#f9fafb;padding:10px;"><div class="label">Latest Actual (' + esc(data.target_label) + ')</div><div class="val">' + fmtInr(data.last_actual) + '</div><div class="sub-note">Week ' + data.last_actual_week + '</div></div>'
    + '<div class="card" style="background:#f9fafb;padding:10px;"><div class="label">Next-Period Forecast</div><div class="val">' + fmtInr(data.forecast_next_period) + '</div><div class="sub-note">Week ' + (data.last_actual_week + 1) + '</div></div>'
    + '<div class="card" style="background:#f9fafb;padding:10px;"><div class="label">Horizon-End Forecast</div><div class="val">' + fmtInr(data.forecast_horizon_end) + '</div><div class="sub-note">Week ' + (data.last_actual_week + data.horizon) + '</div></div>'
    + '<div class="card" style="background:#f9fafb;padding:10px;"><div class="label">Forecast Direction</div><div class="val" style="font-size:18px;">' + esc(data.forecast_direction.charAt(0).toUpperCase() + data.forecast_direction.slice(1)) + '</div><div class="sub-note">over ' + data.horizon + ' weeks</div></div>'
    + '<div class="card" style="background:#f9fafb;padding:10px;"><div class="label">Model</div><div class="val">' + esc(data.model_used) + '</div><div class="sub-note">' + esc(data.forecast_direction) + ' trajectory</div></div>'
    + '<div class="card" style="background:#f9fafb;padding:10px;"><div class="label">Uncertainty (PI width at horizon end)</div><div class="val">' + fmtInr(u.pi_95_width_at_h) + '</div><div class="sub-note">95% PI \u2192 ' + fmtInr(u.pi_80_width_at_h) + ' 80% PI</div></div>'
    + '</div>';
}

function renderEval(data){
  const cv = data.rolling_origin_cv || {};
  const ins = data.in_sample || {};
  $('fcEval').innerHTML =
    '<table>'
    + '<tr><th>Metric</th><th>In-Sample Fit</th><th>Rolling-Origin CV (' + (cv.n_folds || 0) + ' folds)</th></tr>'
    + '<tr><td>MAE</td><td class="num">' + fmtNum(ins.mae) + '</td><td class="num">' + fmtNum(cv.mae) + '</td></tr>'
    + '<tr><td>RMSE</td><td class="num">' + fmtNum(ins.rmse) + '</td><td class="num">' + fmtNum(cv.rmse) + '</td></tr>'
    + '<tr><td>sMAPE (%)</td><td class="num">' + fmtNum(ins.smape) + '</td><td class="num">' + fmtNum(cv.smape) + '</td></tr>'
    + '<tr><td colspan="3" style="font-size:12px;color:#6b7280;">Rolling-origin: train on expanding prefix, forecast ' + data.horizon + '-week ahead; MAE/RMSE/sMAPE averaged across folds. sMAPE uses a symmetric zero-safe denominator.</td></tr>'
    + '</table>';
}

function renderModelComparison(comp){
  if (!comp || comp.error) {
    $('fcModelComparison').innerHTML = '<div class="sub-note">Model comparison unavailable: ' + esc(comp && comp.error ? comp.error : '') + '</div>';
    return;
  }
  const models = comp.models || {};
  const rows = Object.entries(models).map(([name, r]) => {
    if (!r || r.error) return '<tr><td>' + esc(name) + '</td><td colspan="4" class="sub-note">' + esc(r && r.error ? r.error : '') + '</td></tr>';
    return '<tr>'
      + '<td>' + esc(name) + '</td>'
      + '<td class="num">' + (r.mae != null ? fmtNum(r.mae) : '\\u2014') + '</td>'
      + '<td class="num">' + (r.rmse != null ? fmtNum(r.rmse) : '\\u2014') + '</td>'
      + '<td class="num">' + (r.smape != null ? fmtNum(r.smape) : '\\u2014') + '</td>'
      + '<td class="num">' + r.n_folds + ' folds</td>'
      + '</tr>';
  }).join('');
  $('fcModelComparison').innerHTML =
    '<div style="font-size:12px;color:#6b7280;margin-bottom:6px;">Selected model: <strong>' + esc(comp.selected || 'none') + '</strong> (lowest CV RMSE; ties broken by interpretability)</div>'
    + '<table><tr><th>Model</th><th>MAE</th><th>RMSE</th><th>sMAPE (%)</th><th>Folds</th></tr>' + rows + '</table>';
}

function renderForecast(data){
  renderKPIs(data);
  renderForecastChart(data);
  renderSummary(data);
  renderEval(data);
  $('fcInterpretation').innerHTML = esc(data.interpretation);
}

loadForecast();
"""
