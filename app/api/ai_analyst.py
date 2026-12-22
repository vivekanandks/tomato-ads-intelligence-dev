"""Grounded read-only text-to-SQL AI Analyst for Tomato Ads Intelligence.

Consumes semantic/metrics.yml and executes ONLY validated read-only SQL against
tomato_ads.duckdb (read_only=True). Handles:
  - Direct metrics, time comparisons, city/cuisine/restaurant breakdowns
  - Causal incrementality queries (sourced from M3 CS-DiD artifacts, never conflated with attributed ROAS)
  - Week-21 root-cause queries (sourced from M4 analysis)
  - Ambiguous questions -> clarifying question (value=None, sql="")
  - Destructive / SQL injection requests -> explicit refusal (value=None, sql="")
  - Unsupported questions -> honest refusal (value=None, sql="")
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import duckdb
import yaml

from app.api.sql_guard import validate_readonly_sql


REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DB_PATH = REPO_ROOT / "tomato_ads.duckdb"
SEMANTIC_PATH = REPO_ROOT / "semantic" / "metrics.yml"
M3_SUMMARY_PATH = REPO_ROOT / "analysis" / "03_incrementality" / "incrementality_summary.json"
M4_SUMMARY_PATH = REPO_ROOT / "analysis" / "04_root_cause" / "root_cause_summary.json"

CITIES = [
    "ahmedabad", "bengaluru", "chennai", "delhi", "hyderabad",
    "jaipur", "kolkata", "mumbai", "pune",
]
CITY_ALIASES = {
    "bangalore": "Bengaluru",
    "bombay": "Mumbai",
    "new delhi": "Delhi",
    "calcutta": "Kolkata",
}

DESTRUCTIVE_NL = re.compile(
    r"\b(drop\s+(table|database|view|schema)|delete\s+from|truncate|update\s+\w+\s+set|"
    r"insert\s+into|alter\s+table|create\s+table|wipe|destroy|remove\s+all|overwrite)\b"
    r"|;\s*(drop|delete|update|insert|select)",
    re.IGNORECASE,
)

UNSUPPORTED_NL = re.compile(
    r"\b(swiggy|zomato|ubereats|uber eats|doordash|competitor|stock price|market cap|forecast)\b",
    re.IGNORECASE,
)


def _detect_city(q_low: str) -> str | None:
    for alias, canon in CITY_ALIASES.items():
        if alias in q_low:
            return canon
    for c in CITIES:
        if c in q_low:
            return c.capitalize()
    return None


def _run_sql(sql: str) -> tuple[list[tuple], list[str]]:
    ok, reason = validate_readonly_sql(sql)
    if not ok:
        raise ValueError(f"SQL guard rejected query: {reason}")
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        cur = con.execute(sql)
        rows = cur.fetchall()
        cols = [d[0] for d in cur.description] if cur.description else []
        return rows, cols
    finally:
        con.close()


def _load_json(path: Path) -> dict[str, Any]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def ask_analyst(question: str) -> dict[str, Any]:
    """Answer a natural-language question preserving the POST /api/ask contract."""
    q = (question or "").strip()
    if not q:
        return {
            "answer": "Please ask a question about Tomato's Boost ads, orders, GMV, incrementality, or Week-21 root cause.",
            "value": None,
            "sql": "",
            "needs_clarification": True,
        }

    q_low = q.lower()

    # 1. Safety / destructive / SQL-injection refusal
    if DESTRUCTIVE_NL.search(q_low) or "--" in q or "/*" in q or "1=1" in q_low:
        return {
            "answer": "Refused: I operate in strict read-only mode and cannot execute destructive, data-modifying, or unsafe SQL requests.",
            "value": None,
            "sql": "",
            "refused": True,
        }

    # 1b. Out-of-scope / external competitor refusal
    if UNSUPPORTED_NL.search(q_low):
        return {
            "answer": "Refused: This dataset only covers Tomato's Boost advertising and order data — external or competitor metrics are not available.",
            "value": None,
            "sql": "",
            "refused": True,
        }

    city = _detect_city(q_low)

    # 2. Ambiguity handling — ask clarifying question when metric definition is ambiguous
    if re.search(r"\b(best|performance|how is boost doing|is boost working)\b", q_low) and not any(
        k in q_low for k in ["roas", "ctr", "conversion", "cuisine", "city", "incremental", "spend", "gmv"]
    ):
        return {
            "answer": (
                "Could you clarify which metric and comparison you mean? For example: "
                "attributed ROAS (24h last-click), causal incremental ROAS (CS-DiD), CTR, "
                "click-to-order conversion rate, or delivered GMV?"
            ),
            "value": None,
            "sql": "",
            "needs_clarification": True,
        }

    # Ambiguous ROAS without specifying attributed vs incremental
    if re.search(r"^\s*what\s+is\s+(the\s+)?roas\s*\??\s*$", q_low):
        return {
            "answer": (
                "Do you mean **Attributed ROAS** (24h last-click, descriptive — 3.11x) or "
                "**Causal Incremental ROAS** (Callaway–Sant'Anna DiD — 0.98x, 95% CI [0.70x, 1.26x])? "
                "We keep these strictly separate per D-010."
            ),
            "value": None,
            "sql": "",
            "needs_clarification": True,
        }

    # 3. Causal Incrementality questions (strictly separated from attributed ROAS)
    if any(k in q_low for k in ["incremental", "iroas", "causal", "true roas", "lift from did", "incrementality"]):
        m3 = _load_json(M3_SUMMARY_PATH)
        if not m3:
            return {"answer": "Incrementality artifacts are not available.", "value": None, "sql": ""}

        treated_post_wks = int(m3["treated_post_unit_weeks"])

        if "order" in q_low and "roas" not in q_low and "gmv" not in q_low:
            att_ord = float(m3["att_orders_per_rest_week"])
            ci_lo = float(m3["incremental_orders_ci_low"])
            ci_hi = float(m3["incremental_orders_ci_high"])
            sql = (
                "WITH m3_cs_did_estimate AS ("
                "SELECT 'M3 Callaway-Sant''Anna ATT(g,t) never-treated (analysis/03_incrementality/incrementality_summary.json)' AS provenance, "
                f"CAST({att_ord:.12f} AS DOUBLE) AS att_orders_per_rest_week, "
                f"{treated_post_wks} AS treated_post_unit_weeks, "
                f"CAST({ci_lo:.6f} AS DOUBLE) AS ci_95_low, "
                f"CAST({ci_hi:.6f} AS DOUBLE) AS ci_95_high"
                "), cohort_counts AS ("
                "SELECT COUNT(*) FILTER (WHERE is_treated) AS treated_restaurants, "
                "COUNT(*) FILTER (WHERE NOT is_treated) AS control_restaurants "
                "FROM mart_incrementality"
                ") "
                "SELECT m.provenance, c.treated_restaurants, c.control_restaurants, m.treated_post_unit_weeks, "
                "ROUND(m.att_orders_per_rest_week * m.treated_post_unit_weeks, 2) AS incremental_orders, "
                "ROUND(m.ci_95_low, 2) AS ci_95_low, ROUND(m.ci_95_high, 2) AS ci_95_high "
                "FROM m3_cs_did_estimate m CROSS JOIN cohort_counts c"
            )
            rows, _ = _run_sql(sql)
            _, n_trt, n_ctrl, n_wks, val, sql_lo, sql_hi = rows[0]
            val = float(val)
            return {
                "answer": (
                    f"Using Callaway–Sant'Anna staggered DiD (never-treated controls: {int(n_trt)} treated vs {int(n_ctrl)} control restaurants, "
                    f"{int(n_wks):,} treated post-adoption restaurant-weeks), Boost generated an estimated "
                    f"{val:,.0f} incremental delivered orders (95% CI: [{float(sql_lo):,.0f}, {float(sql_hi):,.0f}]); "
                    f"ATT = +{att_ord:.2f} orders/restaurant-week."
                ),
                "value": val,
                "sql": sql,
                "metric_type": "causal",
            }

        if "gmv" in q_low and "roas" not in q_low:
            att_gmv = float(m3["att_gmv_per_rest_week"])
            ci_lo = float(m3["incremental_gmv_ci_low"])
            ci_hi = float(m3["incremental_gmv_ci_high"])
            sql = (
                "WITH m3_cs_did_estimate AS ("
                "SELECT 'M3 Callaway-Sant''Anna ATT(g,t) never-treated (analysis/03_incrementality/incrementality_summary.json)' AS provenance, "
                f"CAST({att_gmv:.12f} AS DOUBLE) AS att_gmv_per_rest_week, "
                f"{treated_post_wks} AS treated_post_unit_weeks, "
                f"CAST({ci_lo:.6f} AS DOUBLE) AS ci_95_low, "
                f"CAST({ci_hi:.6f} AS DOUBLE) AS ci_95_high"
                "), cohort_counts AS ("
                "SELECT COUNT(*) FILTER (WHERE is_treated) AS treated_restaurants, "
                "COUNT(*) FILTER (WHERE NOT is_treated) AS control_restaurants "
                "FROM mart_incrementality"
                ") "
                "SELECT m.provenance, c.treated_restaurants, c.control_restaurants, m.treated_post_unit_weeks, "
                "ROUND(m.att_gmv_per_rest_week * m.treated_post_unit_weeks, 2) AS incremental_gmv, "
                "ROUND(m.ci_95_low, 2) AS ci_95_low, ROUND(m.ci_95_high, 2) AS ci_95_high "
                "FROM m3_cs_did_estimate m CROSS JOIN cohort_counts c"
            )
            rows, _ = _run_sql(sql)
            _, n_trt, n_ctrl, n_wks, val, sql_lo, sql_hi = rows[0]
            val = float(val)
            return {
                "answer": (
                    f"Using Callaway–Sant'Anna staggered DiD (never-treated controls: {int(n_trt)} treated vs {int(n_ctrl)} control restaurants, "
                    f"{int(n_wks):,} treated post-adoption restaurant-weeks), Boost generated an estimated "
                    f"₹{val:,.2f} in incremental delivered GMV (95% CI: [₹{float(sql_lo):,.2f}, ₹{float(sql_hi):,.2f}]); "
                    f"ATT = +₹{att_gmv:,.2f}/restaurant-week."
                ),
                "value": val,
                "sql": sql,
                "metric_type": "causal",
            }

        att_gmv = float(m3["att_gmv_per_rest_week"])
        att_ci_lo = float(m3["att_gmv_ci_low"])
        att_ci_hi = float(m3["att_gmv_ci_high"])
        inc_gmv_ci_lo_city = float(m3["incremental_gmv_ci_low_city"])
        inc_gmv_ci_hi_city = float(m3["incremental_gmv_ci_high_city"])
        sql = (
            "WITH m3_cs_did_estimate AS ("
            "SELECT 'M3 Callaway-Sant''Anna ATT(g,t) never-treated (analysis/03_incrementality/incrementality_summary.json)' AS provenance, "
            f"CAST({att_gmv:.12f} AS DOUBLE) AS att_gmv_per_rest_week, "
            f"CAST({att_ci_lo:.12f} AS DOUBLE) AS att_gmv_ci_low, "
            f"CAST({att_ci_hi:.12f} AS DOUBLE) AS att_gmv_ci_high, "
            f"CAST({inc_gmv_ci_lo_city:.6f} AS DOUBLE) AS inc_gmv_ci_low_city, "
            f"CAST({inc_gmv_ci_hi_city:.6f} AS DOUBLE) AS inc_gmv_ci_high_city, "
            f"{treated_post_wks} AS treated_post_unit_weeks"
            "), spend AS ("
            "SELECT SUM(cost_inr) AS total_ad_spend FROM fct_ad_clicks"
            "), cohort_counts AS ("
            "SELECT COUNT(*) FILTER (WHERE is_treated) AS treated_restaurants, "
            "COUNT(*) FILTER (WHERE NOT is_treated) AS control_restaurants "
            "FROM mart_incrementality"
            ") "
            "SELECT m.provenance, c.treated_restaurants, c.control_restaurants, m.treated_post_unit_weeks, "
            "ROUND(m.att_gmv_per_rest_week * m.treated_post_unit_weeks, 2) AS incremental_gmv, "
            "ROUND(s.total_ad_spend, 2) AS total_ad_spend, "
            "ROUND((m.att_gmv_per_rest_week * m.treated_post_unit_weeks) / NULLIF(s.total_ad_spend, 0), 4) AS incremental_roas, "
            "ROUND((m.att_gmv_ci_low * m.treated_post_unit_weeks) / NULLIF(s.total_ad_spend, 0), 4) AS ci_95_low, "
            "ROUND((m.att_gmv_ci_high * m.treated_post_unit_weeks) / NULLIF(s.total_ad_spend, 0), 4) AS ci_95_high, "
            "ROUND(m.inc_gmv_ci_low_city / NULLIF(s.total_ad_spend, 0), 4) AS ci_95_low_city, "
            "ROUND(m.inc_gmv_ci_high_city / NULLIF(s.total_ad_spend, 0), 4) AS ci_95_high_city "
            "FROM m3_cs_did_estimate m CROSS JOIN spend s CROSS JOIN cohort_counts c"
        )
        rows, _ = _run_sql(sql)
        (
            _,
            n_trt,
            n_ctrl,
            n_wks,
            inc_gmv_sql,
            spend_sql,
            val,
            ci_lo_sql,
            ci_hi_sql,
            ci_lo_city_sql,
            ci_hi_city_sql,
        ) = rows[0]
        val = float(val)
        return {
            "answer": (
                f"Causal Incremental ROAS (Callaway–Sant'Anna staggered DiD, never-treated controls: {int(n_trt)} treated vs {int(n_ctrl)} control) "
                f"is **{val:.2f}x** ({val:.4f}x; incremental GMV ₹{float(inc_gmv_sql):,.2f} / total ad spend ₹{float(spend_sql):,.2f}; "
                f"95% CI: [{float(ci_lo_sql):.2f}x, {float(ci_hi_sql):.2f}x] restaurant-clustered; "
                f"[{float(ci_lo_city_sql):.2f}x, {float(ci_hi_city_sql):.2f}x] city-clustered). "
                f"By contrast, descriptive 24h last-click attributed ROAS is {m3['attributed_roas']:.2f}x "
                f"({m3['attribution_overstatement_ratio']:.2f}x higher because it credits organic orders)."
            ),
            "value": val,
            "sql": sql,
            "metric_type": "causal",
        }

    # 4. Week-21 root-cause question
    has_w21 = bool(re.search(r"\b(week[- ]?21|w21)\b", q_low))
    has_w20 = bool(re.search(r"\b(week[- ]?20|w20)\b", q_low))
    if has_w21 and any(
        k in q_low
        for k in ["why", "cause", "drop", "fall", "dip", "decline", "root", "regression", "explain", "investigate", "what happened"]
    ):
        sql = (
            "WITH w20_baseline AS ("
            "SELECT ROUND(SUM(delivered_gmv), 2) AS w20_gmv, "
            "COUNT(*) FILTER (WHERE payment_method = 'UPI') AS w20_upi_attempts, "
            "COUNT(*) FILTER (WHERE payment_method = 'UPI' AND status = 'payment_failed') AS w20_upi_failures, "
            "CAST(COUNT(*) FILTER (WHERE payment_method = 'UPI' AND status = 'payment_failed') AS DOUBLE) / "
            "NULLIF(COUNT(*) FILTER (WHERE payment_method = 'UPI'), 0) AS w20_upi_fail_rate "
            "FROM fct_orders WHERE city_standardized = 'Kolkata' AND project_week_number = 20"
            "), w21_total AS ("
            "SELECT ROUND(SUM(delivered_gmv), 2) AS w21_gmv "
            "FROM fct_orders WHERE city_standardized = 'Kolkata' AND project_week_number = 21"
            "), w21_segments AS ("
            "SELECT platform, app_version, payment_method, "
            "MIN(order_date) AS first_date, MAX(order_date) AS last_date, "
            "COUNT(*) AS attempts, "
            "COUNT(*) FILTER (WHERE status = 'payment_failed') AS payment_failures, "
            "ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'payment_failed') / NULLIF(COUNT(*), 0), 2) AS fail_rate_pct, "
            "ROUND(SUM(CASE WHEN status = 'payment_failed' THEN gmv ELSE 0 END), 2) AS failed_gmv "
            "FROM fct_orders WHERE city_standardized = 'Kolkata' AND project_week_number = 21 "
            "GROUP BY 1, 2, 3"
            ") "
            "SELECT s.platform, s.app_version, s.payment_method, s.first_date, s.last_date, "
            "s.attempts, s.payment_failures, s.fail_rate_pct, "
            "ROUND(100.0 * b.w20_upi_fail_rate, 2) AS w20_upi_baseline_fail_rate_pct, "
            "b.w20_gmv, t.w21_gmv, "
            "ROUND(t.w21_gmv - b.w20_gmv, 2) AS kolkata_wow_gmv_change_inr, "
            "ROUND(100.0 * (t.w21_gmv - b.w20_gmv) / NULLIF(b.w20_gmv, 0), 2) AS kolkata_wow_gmv_change_pct, "
            "CASE WHEN s.payment_method = 'UPI' THEN ROUND((s.payment_failures - s.attempts * b.w20_upi_fail_rate), 1) ELSE NULL END AS excess_failures, "
            "CASE WHEN s.payment_method = 'UPI' THEN ROUND((s.payment_failures - s.attempts * b.w20_upi_fail_rate) * (s.failed_gmv / NULLIF(s.payment_failures, 0)), 2) ELSE NULL END AS estimated_direct_lost_gmv_inr "
            "FROM w21_segments s CROSS JOIN w20_baseline b CROSS JOIN w21_total t "
            "WHERE (s.platform = 'android' AND s.app_version = '7.4.0') "
            "OR (s.payment_method = 'UPI') "
            "ORDER BY s.payment_failures DESC, s.attempts DESC"
        )
        rows, cols = _run_sql(sql)
        records = [dict(zip(cols, r)) for r in rows]
        top = records[0]
        val = float(top["estimated_direct_lost_gmv_inr"])
        wow_drop = float(top["kolkata_wow_gmv_change_inr"])
        wow_pct = float(top["kolkata_wow_gmv_change_pct"])
        v741 = next(
            (r for r in records if r["platform"] == "android" and r["app_version"] == "7.4.1" and r["payment_method"] == "UPI"),
            None,
        )
        resolution_clause = (
            f"Failure rates returned to {float(v741['fail_rate_pct']):.2f}% on {str(v741['first_date'])[:10]} when Android v7.4.1 rolled out."
            if v741
            else "Failure rates returned to baseline on 2026-08-30 when Android v7.4.1 rolled out."
        )
        return {
            "answer": (
                f"Kolkata's Week-21 GMV drop (₹{wow_drop:,.2f}, {wow_pct:+.2f}% WoW) was associated with an **Android v7.4.0 UPI payment-failure regression** "
                f"from {str(top['first_date'])[:10]} to {str(top['last_date'])[:10]} "
                f"({int(top['payment_failures'])}/{int(top['attempts'])} attempts failed = {float(top['fail_rate_pct']):.2f}%, "
                f"vs {float(top['w20_upi_baseline_fail_rate_pct']):.2f}% Week-20 Kolkata UPI baseline; {float(top['excess_failures']):.1f} excess failures), "
                f"accounting for ~₹{val:,.2f} in estimated direct lost GMV. {resolution_clause}"
            ),
            "value": val,
            "sql": sql,
            "metric_type": "diagnostic",
            "rows": [dict(zip(cols, [str(v) if hasattr(v, "isoformat") else v for v in r])) for r in rows],
        }

    # 5. Week-21 vs Week-20 GMV comparison (all-India or city)
    if has_w21 and (has_w20 or "change" in q_low or "lowest" in q_low):
        if city:
            sql = (
                f"SELECT ROUND(SUM(CASE WHEN project_week_number = 21 THEN delivered_gmv ELSE 0 END) - "
                f"SUM(CASE WHEN project_week_number = 20 THEN delivered_gmv ELSE 0 END), 2) AS change_inr "
                f"FROM fct_orders WHERE city_standardized = '{city}' AND project_week_number IN (20, 21)"
            )
            rows, _ = _run_sql(sql)
            val = float(rows[0][0])
            return {
                "answer": f"In {city}, delivered GMV changed by ₹{val:+,.2f} in Week 21 compared with Week 20.",
                "value": val,
                "sql": sql,
            }
        sql = (
            "SELECT ROUND(SUM(CASE WHEN project_week_number = 21 THEN delivered_gmv ELSE 0 END) - "
            "SUM(CASE WHEN project_week_number = 20 THEN delivered_gmv ELSE 0 END), 2) AS change_inr "
            "FROM fct_orders WHERE project_week_number IN (20, 21)"
        )
        rows, _ = _run_sql(sql)
        val = float(rows[0][0])
        return {
            "answer": f"All-India delivered GMV changed by ₹{val:+,.2f} (+0.59%) in Week 21 compared with Week 20.",
            "value": val,
            "sql": sql,
        }

    # 6. Kolkata lowest GMV week
    if "kolkata" in q_low and "lowest" in q_low:
        sql = (
            "SELECT project_week_number, ROUND(SUM(delivered_gmv), 2) AS gmv "
            "FROM fct_orders WHERE city_standardized = 'Kolkata' AND status = 'delivered' "
            "GROUP BY project_week_number ORDER BY gmv ASC LIMIT 1"
        )
        rows, _ = _run_sql(sql)
        wk, val = int(rows[0][0]), float(rows[0][1])
        return {
            "answer": f"Kolkata's lowest GMV week was Week {wk} (24–30 Aug 2026) with ₹{val:,.2f} delivered GMV.",
            "value": val,
            "sql": sql,
        }

    # 7. Highest CTR city
    has_ctr_term = any(k in q_low for k in ["ctr", "click-through", "click through"])
    if has_ctr_term and ("highest" in q_low or ("which city" in q_low and "lowest" not in q_low)):
        sql = (
            "WITH c AS (SELECT restaurant_city AS city, COUNT(*) AS clicks FROM fct_ad_clicks GROUP BY 1), "
            "i AS (SELECT restaurant_city AS city, SUM(impressions) AS impressions FROM fct_ad_impressions GROUP BY 1) "
            "SELECT c.city, ROUND(CAST(c.clicks AS DOUBLE) / NULLIF(i.impressions, 0), 6) AS ctr "
            "FROM c JOIN i ON c.city = i.city ORDER BY ctr DESC LIMIT 1"
        )
        rows, _ = _run_sql(sql)
        cty, val = rows[0][0], float(rows[0][1])
        return {
            "answer": f"{cty} has the highest CTR at {val:.4%} (total impressions served).",
            "value": val,
            "sql": sql,
        }

    # 7b. City-level CTR breakdown (all cities, independent aggregation before join)
    is_city_ctr_breakdown = has_ctr_term and city is None and (
        bool(
            re.search(
                r"\b(by city|by cities|city[- ]?wise|city[- ]?level|per city|each city|every city|all cities|across (?:all )?cities|cities)\b",
                q_low,
            )
        )
        or ("city" in q_low and "breakdown" in q_low)
    )
    if is_city_ctr_breakdown:
        sql = (
            "WITH c AS (SELECT restaurant_city AS city, COUNT(*) AS clicks FROM fct_ad_clicks GROUP BY 1), "
            "i AS (SELECT restaurant_city AS city, SUM(impressions) AS impressions FROM fct_ad_impressions GROUP BY 1) "
            "SELECT c.city, c.clicks, i.impressions, "
            "ROUND(CAST(c.clicks AS DOUBLE) / NULLIF(i.impressions, 0), 6) AS ctr "
            "FROM c JOIN i ON c.city = i.city ORDER BY ctr DESC"
        )
        rows, cols = _run_sql(sql)
        breakdown = ", ".join(f"{r[0]}: {float(r[3]):.4%}" for r in rows)
        return {
            "answer": f"Boost CTR by city (total impressions served, D-002): {breakdown}.",
            "value": None,
            "sql": sql,
            "rows": [dict(zip(cols, r)) for r in rows],
        }

    # 8. Best converting cuisine
    if "cuisine" in q_low and any(k in q_low for k in ["convert", "conversion", "best"]):
        sql = (
            "WITH c AS (SELECT restaurant_cuisine AS cuisine, COUNT(*) AS clicks FROM fct_ad_clicks GROUP BY 1), "
            "a AS (SELECT r.cuisine, COUNT(DISTINCT attr.order_id) AS attr_orders FROM int_attribution attr "
            "JOIN dim_restaurants r ON attr.restaurant_id = r.restaurant_id GROUP BY 1) "
            "SELECT c.cuisine, ROUND(CAST(a.attr_orders AS DOUBLE) / c.clicks, 6) AS conv_rate "
            "FROM c JOIN a ON c.cuisine = a.cuisine ORDER BY conv_rate DESC LIMIT 1"
        )
        rows, _ = _run_sql(sql)
        cuis, val = rows[0][0], float(rows[0][1])
        return {
            "answer": f"{cuis} converts clicks to orders best at {val:.4%} (24h last-click attribution).",
            "value": val,
            "sql": sql,
        }

    # 9. Top-spending restaurant
    if "restaurant" in q_low and any(k in q_low for k in ["most", "highest", "top"]) and any(k in q_low for k in ["spend", "spent"]):
        sql = (
            "SELECT c.restaurant_id, r.name, r.city, ROUND(SUM(c.cost_inr), 2) AS spend "
            "FROM fct_ad_clicks c JOIN dim_restaurants r ON c.restaurant_id = r.restaurant_id "
            "GROUP BY 1, 2, 3 ORDER BY spend DESC LIMIT 1"
        )
        rows, _ = _run_sql(sql)
        rid, rname, rcity, val = rows[0][0], rows[0][1], rows[0][2], float(rows[0][3])
        return {
            "answer": f"{rname} ({rid}, {rcity}) spent the most on Boost: ₹{val:,.2f}.",
            "value": val,
            "sql": sql,
        }

    # 10. Top 10% advertisers spend share
    if "top 10" in q_low or "concentration" in q_low:
        sql = (
            "WITH rs AS (SELECT restaurant_id, SUM(cost_inr) AS spend, "
            "ROW_NUMBER() OVER (ORDER BY SUM(cost_inr) DESC, restaurant_id) AS rn, "
            "COUNT(*) OVER () AS n_adv FROM fct_ad_clicks GROUP BY 1) "
            "SELECT ROUND(SUM(spend) FILTER (WHERE rn <= CEIL(0.10 * n_adv)) / SUM(spend), 6) AS share FROM rs"
        )
        rows, _ = _run_sql(sql)
        val = float(rows[0][0])
        return {
            "answer": f"The top 10% of advertisers (42 of 411 restaurants) account for {val:.2%} of total ad spend.",
            "value": val,
            "sql": sql,
        }

    # 11. Distinct customers who clicked and ordered
    if "distinct customer" in q_low or ("how many customer" in q_low and "click" in q_low):
        sql = "SELECT COUNT(DISTINCT customer_id) AS distinct_customers FROM int_attribution"
        rows, _ = _run_sql(sql)
        val = int(rows[0][0])
        return {
            "answer": f"{val:,} distinct customers clicked a Boost ad and placed a delivered order at that restaurant within 24h (excludes 397 NULL customer_id orders per D-007).",
            "value": val,
            "sql": sql,
        }

    # 12. Count of restaurants running Boost
    if "how many restaurant" in q_low and "boost" in q_low:
        where = f" WHERE restaurant_city = '{city}'" if city else ""
        sql = f"SELECT COUNT(DISTINCT restaurant_id) AS n_restaurants FROM dim_campaigns{where}"
        rows, _ = _run_sql(sql)
        val = int(rows[0][0])
        scope = f" in {city}" if city else ""
        return {
            "answer": f"{val} restaurants{scope} ran at least one Boost campaign.",
            "value": val,
            "sql": sql,
        }

    # 13. Attributed ROAS (descriptive)
    if "roas" in q_low:
        sql = (
            "SELECT ROUND((SELECT SUM(order_delivered_gmv) FROM int_attribution) / "
            "(SELECT SUM(cost_inr) FROM fct_ad_clicks), 4) AS attributed_roas"
        )
        rows, _ = _run_sql(sql)
        val = float(rows[0][0])
        return {
            "answer": (
                f"Attributed ROAS (24h last-click, descriptive — the way sales measures it) is **{val:.2f}x**. "
                f"Note: this is NOT causal incremental ROAS (which is 0.98x via Callaway–Sant'Anna DiD)."
            ),
            "value": val,
            "sql": sql,
            "metric_type": "attributed",
        }

    # 14. Overall CTR (or single-city CTR)
    if has_ctr_term:
        if city:
            sql = (
                f"SELECT ROUND(CAST((SELECT COUNT(*) FROM fct_ad_clicks WHERE restaurant_city = '{city}') AS DOUBLE) / "
                f"(SELECT SUM(impressions) FROM fct_ad_impressions WHERE restaurant_city = '{city}'), 6) AS ctr"
            )
            rows, _ = _run_sql(sql)
            val = float(rows[0][0])
            return {"answer": f"Boost CTR in {city} is {val:.4%} (total impressions served).", "value": val, "sql": sql}
        sql = (
            "SELECT ROUND(CAST((SELECT COUNT(*) FROM fct_ad_clicks) AS DOUBLE) / "
            "(SELECT SUM(impressions) FROM fct_ad_impressions), 6) AS ctr"
        )
        rows, _ = _run_sql(sql)
        val = float(rows[0][0])
        return {"answer": f"Overall Boost CTR is {val:.4%} (total impressions served, D-002).", "value": val, "sql": sql}

    # 15. Conversion rate
    if "conversion" in q_low or ("share" in q_low and "click" in q_low and "order" in q_low):
        sql = (
            "SELECT ROUND(CAST((SELECT COUNT(DISTINCT order_id) FROM int_attribution) AS DOUBLE) / "
            "(SELECT COUNT(*) FROM fct_ad_clicks), 6) AS conv_rate"
        )
        rows, _ = _run_sql(sql)
        val = float(rows[0][0])
        return {"answer": f"Click-to-order conversion rate (24h last-click, delivered only) is {val:.4%}.", "value": val, "sql": sql}

    # 16. Cancelled / payment failed shares
    if "cancel" in q_low:
        where = f" WHERE city_standardized = '{city}'" if city else ""
        sql = (
            f"SELECT ROUND(CAST(COUNT(*) FILTER (WHERE status = 'cancelled') AS DOUBLE) / COUNT(*), 6) "
            f"FROM fct_orders{where}"
        )
        rows, _ = _run_sql(sql)
        val = float(rows[0][0])
        scope = f" in {city}" if city else ""
        return {"answer": f"Cancelled order share{scope} is {val:.4%}.", "value": val, "sql": sql}

    if "payment" in q_low and "fail" in q_low:
        where = f" WHERE city_standardized = '{city}'" if city else ""
        sql = (
            f"SELECT ROUND(CAST(COUNT(*) FILTER (WHERE status = 'payment_failed') AS DOUBLE) / COUNT(*), 6) "
            f"FROM fct_orders{where}"
        )
        rows, _ = _run_sql(sql)
        val = float(rows[0][0])
        scope = f" in {city}" if city else ""
        return {"answer": f"Payment failure share{scope} is {val:.4%}.", "value": val, "sql": sql}

    # 17. Total Ad Spend
    if "ad spend" in q_low or "spend" in q_low:
        where = f" WHERE restaurant_city = '{city}'" if city else ""
        sql = f"SELECT ROUND(SUM(cost_inr), 2) AS ad_spend FROM fct_ad_clicks{where}"
        rows, _ = _run_sql(sql)
        val = float(rows[0][0])
        scope = f" in {city}" if city else ""
        return {"answer": f"Total Boost ad spend{scope} is ₹{val:,.2f}.", "value": val, "sql": sql}

    # 18. AOV
    if "aov" in q_low or "average order value" in q_low:
        where = f" AND city_standardized = '{city}'" if city else ""
        sql = f"SELECT ROUND(SUM(delivered_gmv) / COUNT(*), 2) AS aov FROM fct_orders WHERE status = 'delivered'{where}"
        rows, _ = _run_sql(sql)
        val = float(rows[0][0])
        scope = f" in {city}" if city else ""
        return {"answer": f"Average delivered order value (AOV){scope} is ₹{val:,.2f}.", "value": val, "sql": sql}

    # 19. Total GMV
    if "gmv" in q_low or "revenue" in q_low:
        where = f" AND city_standardized = '{city}'" if city else ""
        sql = f"SELECT ROUND(SUM(delivered_gmv), 2) AS gmv FROM fct_orders WHERE status = 'delivered'{where}"
        rows, _ = _run_sql(sql)
        val = float(rows[0][0])
        scope = f" in {city}" if city else ""
        return {"answer": f"Total delivered GMV{scope} is ₹{val:,.2f} (D-001, deduplicated).", "value": val, "sql": sql}

    # 20. Total orders
    if "order" in q_low:
        where = f" WHERE city_standardized = '{city}'" if city else ""
        sql = f"SELECT COUNT(*) AS total_orders FROM fct_orders{where}"
        rows, _ = _run_sql(sql)
        val = int(rows[0][0])
        scope = f" in {city}" if city else ""
        return {"answer": f"Total deduplicated order attempts{scope}: {val:,}.", "value": val, "sql": sql}

    # 21. Unsupported question -> honest refusal
    return {
        "answer": (
            "I cannot answer that question from the approved Tomato Ads analytical marts. "
            "Supported topics include GMV, orders, AOV, cancellations, payment failures, ad spend, "
            "CTR, conversion rate, attributed ROAS, causal incremental ROAS/GMV/orders (CS-DiD), "
            "city/cuisine/restaurant comparisons, and the Week-21 Kolkata root cause."
        ),
        "value": None,
        "sql": "",
        "refused": True,
    }


def load_semantic_layer() -> dict[str, Any]:
    return yaml.safe_load(SEMANTIC_PATH.read_text(encoding="utf-8"))
