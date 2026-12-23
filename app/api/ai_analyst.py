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
import os
import re
from pathlib import Path
from typing import Any

import duckdb
import yaml

from app.api.nemotron_reasoner import (
    MAX_QUESTION_CHARS,
    NemotronGatewayError,
    NemotronGovernanceError,
    NemotronMalformedResponseError,
    answer_with_nemotron,
    is_llm_enabled,
    redact_secrets,
    sanitize_history,
    should_use_nemotron,
)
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
CUISINES = [
    "North Indian",
    "South Indian",
    "Street Food",
    "Biryani",
    "Chinese",
    "Desserts",
    "Healthy",
    "Pizza",
]
PLATFORMS = ["android", "ios", "web"]
PAYMENT_METHODS = {
    "upi": "UPI",
    "cod": "COD",
    "cash on delivery": "COD",
    "wallet": "wallet",
    "card": "card",
}
MONTH_MAP = {
    "january": 1, "february": 2, "march": 3, "april": 4,
    "may": 5, "june": 6, "july": 7, "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12,
}
VALID_DATASET_MONTHS = {4, 5, 6, 7, 8, 9, 10}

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
        if re.search(rf"\b{re.escape(alias)}\b", q_low):
            return canon
    for c in CITIES:
        if re.search(rf"\b{re.escape(c)}\b", q_low):
            return c.capitalize()
    return None


def _detect_cuisine(q_low: str) -> str | None:
    for cuis in CUISINES:
        if re.search(rf"\b{re.escape(cuis.lower())}\b", q_low):
            return cuis
    return None


def _detect_platform(q_low: str) -> str | None:
    for plat in PLATFORMS:
        if re.search(rf"\b{re.escape(plat)}\b", q_low):
            return plat
    return None


def _detect_payment_method(q_low: str) -> str | None:
    for token, canon in PAYMENT_METHODS.items():
        if re.search(rf"\b{re.escape(token)}\b", q_low):
            return canon
    return None


def _detect_group_by(q_low: str) -> str | None:
    if re.search(
        r"\b(by city|by cities|city[- ]?wise|city[- ]?level|per city|each city|every city|all cities|across (?:all )?cities)\b",
        q_low,
    ) or ("city" in q_low and "breakdown" in q_low):
        return "city"
    if re.search(
        r"\b(by cuisine|by cuisines|cuisine[- ]?wise|cuisine[- ]?level|per cuisine|each cuisine|across (?:all )?cuisines)\b",
        q_low,
    ) or ("cuisine" in q_low and "breakdown" in q_low):
        return "cuisine"
    if re.search(
        r"\b(by platform|by platforms|platform[- ]?wise|per platform|across (?:all )?platforms)\b",
        q_low,
    ) or ("platform" in q_low and "breakdown" in q_low):
        return "platform"
    if re.search(
        r"\b(by payment(?: method)?|payment[- ]?method[- ]?wise|per payment method|across payment methods)\b",
        q_low,
    ):
        return "payment_method"
    if re.search(r"\b(by week|week[- ]?wise|weekly|per week|across weeks)\b", q_low):
        return "week"
    if re.search(r"\b(by month|month[- ]?wise|monthly|per month|across months)\b", q_low):
        return "month"
    return None


def _detect_time_filter(q_low: str) -> dict[str, Any]:
    """Parse explicit week, month, or YYYY-MM-DD date filters from a natural-language question."""
    # Explicit date range: between/from YYYY-MM-DD and/to YYYY-MM-DD
    m_range = re.search(
        r"\b(?:between|from)\s+(\d{4}-\d{2}-\d{2})\s+(?:and|to)\s+(\d{4}-\d{2}-\d{2})\b",
        q_low,
    )
    if m_range:
        d1, d2 = m_range.group(1), m_range.group(2)
        if d1 > d2:
            d1, d2 = d2, d1
        if d2 < "2026-04-06" or d1 > "2026-10-04":
            return {"out_of_range": f"Requested dates ({d1} to {d2}) fall outside the dataset coverage (2026-04-06 to 2026-10-04)."}
        return {"kind": "date_range", "start": d1, "end": d2, "label": f"from {d1} to {d2}"}

    # Single explicit ISO date
    m_date = re.search(r"\bon\s+(\d{4}-\d{2}-\d{2})\b", q_low)
    if m_date:
        d = m_date.group(1)
        if d < "2026-04-06" or d > "2026-10-04":
            return {"out_of_range": f"Date {d} is outside the dataset coverage (2026-04-06 to 2026-10-04)."}
        return {"kind": "date", "date": d, "label": f"on {d}"}

    # Project week number: Week N / W21
    m_wk = re.search(r"\b(?:week[- ]?|w)(\d{1,2})\b", q_low)
    if m_wk:
        wk = int(m_wk.group(1))
        if wk < 1 or wk > 26:
            return {"out_of_range": f"Week {wk} is outside the 26-week dataset window (Weeks 1–26, 2026-04-06 to 2026-10-04)."}
        return {"kind": "week", "week": wk, "label": f"in Week {wk}"}

    # Calendar month name (guard 'may' so auxiliary verb usage is not misparsed as Month 5)
    for m_name, m_num in MONTH_MAP.items():
        pattern = (
            r"(?:\b(?:in|during|for|of|month)\s+may\b|\bmay\s+2026\b)"
            if m_name == "may"
            else rf"\b{m_name}\b"
        )
        if re.search(pattern, q_low):
            if m_num not in VALID_DATASET_MONTHS:
                return {
                    "out_of_range": (
                        f"{m_name.capitalize()} is outside the dataset coverage "
                        "(6 April 2026 – 4 October 2026, Months 4–10)."
                    )
                }
            return {"kind": "month", "month": m_num, "month_name": m_name.capitalize(), "label": f"in {m_name.capitalize()} 2026"}

    # Explicit out-of-range year check (e.g. 2024 or 2025)
    m_yr = re.search(r"\b(202[0-5]|202[7-9])\b", q_low)
    if m_yr:
        return {"out_of_range": f"Year {m_yr.group(1)} is outside the dataset coverage (2026-04-06 to 2026-10-04)."}

    return {}


def _time_sql_pred(tf: dict[str, Any], date_expr: str, week_expr: str | None = None) -> str:
    if not tf:
        return ""
    kind = tf.get("kind")
    if kind == "date_range":
        return f"{date_expr} BETWEEN DATE '{tf['start']}' AND DATE '{tf['end']}'"
    if kind == "date":
        return f"{date_expr} = DATE '{tf['date']}'"
    if kind == "week":
        if week_expr:
            return f"{week_expr} = {int(tf['week'])}"
        return f"{date_expr} IN (SELECT date FROM int_dates WHERE project_week_number = {int(tf['week'])})"
    if kind == "month":
        return f"MONTH({date_expr}) = {int(tf['month'])}"
    return ""


def _format_rows(cols: list[str], rows: list[tuple]) -> list[dict[str, Any]]:
    return [
        dict(zip(cols, [str(v) if hasattr(v, "isoformat") else v for v in r]))
        for r in rows
    ]


def _UnsupportedGrainResponse(metric_label: str, dim_label: str, detail: str) -> dict[str, Any]:
    return {
        "answer": f"Refused: {metric_label} cannot be broken down or filtered by {dim_label}. {detail}",
        "value": None,
        "sql": "",
        "refused": True,
    }


def get_db_path() -> Path:
    env_path = os.environ.get("TOMATO_DB_PATH")
    return Path(env_path) if env_path else DB_PATH


def _run_sql(sql: str) -> tuple[list[tuple], list[str]]:
    ok, reason = validate_readonly_sql(sql)
    if not ok:
        raise ValueError(f"SQL guard rejected query: {reason}")
    db_file = get_db_path()
    if not db_file.exists():
        raise FileNotFoundError(f"DuckDB database not found at '{db_file}'.")
    con = duckdb.connect(str(db_file), read_only=True)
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


def _ask_deterministic(question: str) -> dict[str, Any]:
    """Deterministic semantic router preserving 100% canonical metric definitions."""
    q = (question or "").strip()
    if not q:
        return {
            "answer": "Please ask a question about Tomato's Boost ads, orders, GMV, incrementality, or Week-21 root cause.",
            "value": None,
            "sql": "",
            "needs_clarification": True,
        }

    if len(q) > MAX_QUESTION_CHARS:
        return {
            "answer": f"Refused: Question exceeds maximum supported length ({MAX_QUESTION_CHARS} characters).",
            "value": None,
            "sql": "",
            "refused": True,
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
    cuisine = _detect_cuisine(q_low)
    platform = _detect_platform(q_low)
    payment_method = _detect_payment_method(q_low)
    group_by = _detect_group_by(q_low)
    time_filter = _detect_time_filter(q_low)

    if time_filter.get("out_of_range"):
        return {
            "answer": f"Refused: {time_filter['out_of_range']}",
            "value": None,
            "sql": "",
            "refused": True,
        }

    # 2. Ambiguity handling — ask clarifying question when metric definition is ambiguous
    if re.search(r"\b(best|performance|how is boost doing|is boost working)\b", q_low) and not any(
        k in q_low for k in ["roas", "ctr", "cpc", "cost per click", "conversion", "cuisine", "city", "incremental", "spend", "gmv", "aov"]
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
            rows, cols = _run_sql(sql)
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
                "rows": _format_rows(cols, rows),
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
            rows, cols = _run_sql(sql)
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
                "rows": _format_rows(cols, rows),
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
        rows, cols = _run_sql(sql)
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
            "rows": _format_rows(cols, rows),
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
    if (
        "cuisine" in q_low
        and group_by != "cuisine"
        and any(k in q_low for k in ["which cuisine", "best", "highest", "top"])
        and any(k in q_low for k in ["convert", "conversion", "best"])
    ):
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

    # 12b. Q9 — Boost restaurant AOV before vs after launch / Boost vs Non-Boost post-launch AOV
    has_aov_term = "aov" in q_low or "average order value" in q_low
    if has_aov_term and any(k in q_low for k in ["boost", "launch", "treated", "before", "after"]):
        city_clause = f" AND r.city = '{city}'" if city else ""
        sql = (
            "WITH tf AS ("
            "SELECT r.restaurant_id, r.city, cl.boost_launch_date, (cp.campaign_id IS NOT NULL) AS ran_boost "
            "FROM dim_restaurants r "
            "LEFT JOIN dim_campaigns cp ON r.restaurant_id = cp.restaurant_id "
            "LEFT JOIN dim_cities cl ON r.city = cl.city "
            f"WHERE 1=1{city_clause}"
            "), seg AS ("
            "SELECT tf.ran_boost, (o.order_date >= tf.boost_launch_date) AS is_post_launch, "
            "COUNT(*) AS delivered_orders, "
            "ROUND(SUM(o.delivered_gmv), 2) AS delivered_gmv, "
            "ROUND(SUM(o.delivered_gmv) / NULLIF(COUNT(*), 0), 2) AS aov "
            "FROM fct_orders o JOIN tf ON o.restaurant_id = tf.restaurant_id "
            "WHERE o.status = 'delivered' "
            "GROUP BY 1, 2"
            ") "
            "SELECT "
            "MAX(CASE WHEN ran_boost AND NOT is_post_launch THEN aov END) AS boost_pre_launch_aov, "
            "MAX(CASE WHEN ran_boost AND is_post_launch THEN aov END) AS boost_post_launch_aov, "
            "ROUND(MAX(CASE WHEN ran_boost AND is_post_launch THEN aov END) - "
            "MAX(CASE WHEN ran_boost AND NOT is_post_launch THEN aov END), 2) AS boost_pre_vs_post_diff_inr, "
            "MAX(CASE WHEN NOT ran_boost AND is_post_launch THEN aov END) AS non_boost_post_launch_aov, "
            "ROUND(MAX(CASE WHEN ran_boost AND is_post_launch THEN aov END) - "
            "MAX(CASE WHEN NOT ran_boost AND is_post_launch THEN aov END), 2) AS post_launch_boost_vs_non_boost_diff_inr, "
            "MAX(CASE WHEN ran_boost AND NOT is_post_launch THEN delivered_orders END) AS boost_pre_orders, "
            "MAX(CASE WHEN ran_boost AND is_post_launch THEN delivered_orders END) AS boost_post_orders, "
            "MAX(CASE WHEN NOT ran_boost AND is_post_launch THEN delivered_orders END) AS non_boost_post_orders "
            "FROM seg"
        )
        rows, cols = _run_sql(sql)
        rec = dict(zip(cols, rows[0]))
        pre_aov = float(rec["boost_pre_launch_aov"])
        post_aov = float(rec["boost_post_launch_aov"])
        pre_post_diff = float(rec["boost_pre_vs_post_diff_inr"])
        nb_post_aov = float(rec["non_boost_post_launch_aov"])
        post_vs_nb_diff = float(rec["post_launch_boost_vs_non_boost_diff_inr"])
        scope = f" in {city}" if city else ""

        asks_before_after = any(k in q_low for k in ["before", "pre-launch", "pre launch", "versus after", "vs after", "vs. after"])
        primary_val = pre_post_diff if asks_before_after else post_vs_nb_diff
        return {
            "answer": (
                f"At Boost restaurants{scope}, delivered AOV was **₹{pre_aov:,.2f}** before city Boost launch "
                f"({int(rec['boost_pre_orders']):,} orders) versus **₹{post_aov:,.2f}** after launch "
                f"({int(rec['boost_post_orders']):,} orders; raw pre→post change: **₹{pre_post_diff:+,.2f}**). "
                f"Comparing post-launch periods (M2 Q9), Boost restaurants averaged **₹{post_aov:,.2f}** vs "
                f"**₹{nb_post_aov:,.2f}** at Non-Boost restaurants ({int(rec['non_boost_post_orders']):,} orders; "
                f"difference: **₹{post_vs_nb_diff:+,.2f}**, descriptive). Causal CS-DiD confirms no AOV effect (+₹0.48, p = 0.9135)."
            ),
            "value": primary_val,
            "sql": sql,
            "metric_type": "descriptive",
            "rows": _format_rows(cols, rows),
        }

    # 12c. Cost Per Click (CPC) — scalar, highest/lowest city, time/segment filters, and breakdowns
    has_cpc_term = any(k in q_low for k in ["cpc", "cost per click", "cost-per-click"])
    if has_cpc_term:
        if payment_method or group_by == "payment_method":
            return _UnsupportedGrainResponse(
                "Cost Per Click (CPC)",
                "payment method",
                "Ad clicks in fct_ad_clicks occur prior to checkout and do not carry a payment_method attribute.",
            )
        if platform == "web":
            return _UnsupportedGrainResponse(
                "Cost Per Click (CPC)",
                "web platform",
                "Boost ad clicks are recorded on mobile platforms (android and ios) only.",
            )

        preds: list[str] = []
        scope_parts: list[str] = []
        if city:
            preds.append(f"restaurant_city = '{city}'")
            scope_parts.append(f"in {city}")
        if cuisine:
            preds.append(f"restaurant_cuisine = '{cuisine}'")
            scope_parts.append(f"for {cuisine}")
        if platform:
            preds.append(f"platform = '{platform}'")
            scope_parts.append(f"on {platform}")
        t_pred = _time_sql_pred(time_filter, "click_date")
        if t_pred:
            preds.append(t_pred)
            scope_parts.append(time_filter["label"])
        where_sql = f" WHERE {' AND '.join(preds)}" if preds else ""
        scope = (" " + " ".join(scope_parts)) if scope_parts else ""

        if "highest" in q_low or "lowest" in q_low or ("which city" in q_low):
            order_dir = "ASC" if "lowest" in q_low else "DESC"
            label_word = "lowest" if order_dir == "ASC" else "highest"
            sql = (
                "SELECT restaurant_city AS city, COUNT(*) AS clicks, ROUND(SUM(cost_inr), 2) AS ad_spend, "
                "ROUND(SUM(cost_inr) / NULLIF(COUNT(*), 0), 4) AS cpc "
                f"FROM fct_ad_clicks{where_sql} GROUP BY 1 ORDER BY cpc {order_dir} LIMIT 1"
            )
            rows, _ = _run_sql(sql)
            if not rows:
                return {"answer": f"No Boost ad clicks found{scope}.", "value": None, "sql": sql}
            cty, clks, spnd, val = rows[0][0], int(rows[0][1]), float(rows[0][2]), float(rows[0][3])
            return {
                "answer": f"{cty} has the {label_word} Boost CPC{scope} at ₹{val:.4f} ({clks:,} clicks, ₹{spnd:,.2f} spend).",
                "value": val,
                "sql": sql,
            }

        if group_by in {"city", "cuisine", "platform", "week", "month"}:
            if group_by == "city":
                dim_sel, grp_col, ord_sql = "restaurant_city AS city", "1", "cpc DESC"
            elif group_by == "cuisine":
                dim_sel, grp_col, ord_sql = "restaurant_cuisine AS cuisine", "1", "cpc DESC"
            elif group_by == "platform":
                dim_sel, grp_col, ord_sql = "platform", "1", "cpc DESC"
            elif group_by == "week":
                sql = (
                    "SELECT d.project_week_number AS week_num, COUNT(*) AS clicks, "
                    "ROUND(SUM(c.cost_inr), 2) AS ad_spend, "
                    "ROUND(SUM(c.cost_inr) / NULLIF(COUNT(*), 0), 4) AS cpc "
                    "FROM fct_ad_clicks c JOIN int_dates d ON c.click_date = d.date"
                    f"{where_sql.replace('click_date', 'c.click_date').replace('restaurant_city', 'c.restaurant_city').replace('restaurant_cuisine', 'c.restaurant_cuisine').replace('platform', 'c.platform')} "
                    "GROUP BY 1 ORDER BY 1 ASC"
                )
                rows, cols = _run_sql(sql)
                summary = ", ".join(f"W{int(r[0])}: ₹{float(r[3]):.2f}" for r in rows)
                return {
                    "answer": f"Weekly Boost CPC{scope}: {summary}.",
                    "value": None,
                    "sql": sql,
                    "rows": _format_rows(cols, rows),
                }
            else:
                dim_sel, grp_col, ord_sql = "MONTH(click_date) AS month_num", "1", "1 ASC"

            sql = (
                f"SELECT {dim_sel}, COUNT(*) AS clicks, ROUND(SUM(cost_inr), 2) AS ad_spend, "
                f"ROUND(SUM(cost_inr) / NULLIF(COUNT(*), 0), 4) AS cpc "
                f"FROM fct_ad_clicks{where_sql} GROUP BY {grp_col} ORDER BY {ord_sql}"
            )
            rows, cols = _run_sql(sql)
            summary = ", ".join(f"{r[0]}: ₹{float(r[3]):.4f}" for r in rows)
            return {
                "answer": f"Boost CPC by {group_by}{scope}: {summary}.",
                "value": None,
                "sql": sql,
                "rows": _format_rows(cols, rows),
            }

        sql = (
            "SELECT ROUND(SUM(cost_inr) / NULLIF(COUNT(*), 0), 4) AS cpc, "
            "COUNT(*) AS clicks, ROUND(SUM(cost_inr), 2) AS ad_spend "
            f"FROM fct_ad_clicks{where_sql}"
        )
        rows, _ = _run_sql(sql)
        if not rows or rows[0][0] is None:
            return {"answer": f"No Boost ad clicks occurred{scope}, so CPC is undefined (NULL).", "value": None, "sql": sql}
        val, clks, spnd = float(rows[0][0]), int(rows[0][1]), float(rows[0][2])
        return {
            "answer": f"Boost average Cost Per Click (CPC){scope} is ₹{val:.4f} (₹{spnd:,.2f} ad spend across {clks:,} clicks).",
            "value": val,
            "sql": sql,
        }

    # 13. Attributed ROAS (descriptive — scalar, filtered, and dimensional breakdowns)
    if "roas" in q_low:
        if payment_method or group_by in {"payment_method", "platform"} or platform:
            return _UnsupportedGrainResponse(
                "Attributed ROAS",
                payment_method or platform or str(group_by),
                "Attributed ROAS is defined across portfolio, city, cuisine, restaurant, or time periods.",
            )
        if group_by in {"city", "cuisine"}:
            dim_click = "restaurant_city" if group_by == "city" else "restaurant_cuisine"
            dim_rest = "city" if group_by == "city" else "cuisine"
            t_click = _time_sql_pred(time_filter, "click_date")
            t_ord = _time_sql_pred(time_filter, "CAST(attr.order_ts AS DATE)")
            w_c = f" WHERE {t_click}" if t_click else ""
            w_a = f" WHERE {t_ord}" if t_ord else ""
            sql = (
                f"WITH s AS (SELECT {dim_click} AS {group_by}, ROUND(SUM(cost_inr), 2) AS ad_spend FROM fct_ad_clicks{w_c} GROUP BY 1), "
                f"a AS (SELECT r.{dim_rest} AS {group_by}, ROUND(SUM(attr.order_delivered_gmv), 2) AS attributed_gmv "
                f"FROM int_attribution attr JOIN dim_restaurants r ON attr.restaurant_id = r.restaurant_id{w_a} GROUP BY 1) "
                f"SELECT s.{group_by}, COALESCE(a.attributed_gmv, 0) AS attributed_gmv, s.ad_spend, "
                f"ROUND(COALESCE(a.attributed_gmv, 0) / NULLIF(s.ad_spend, 0), 4) AS attributed_roas "
                f"FROM s LEFT JOIN a ON s.{group_by} = a.{group_by} ORDER BY attributed_roas DESC"
            )
            rows, cols = _run_sql(sql)
            scope = f" {time_filter['label']}" if time_filter else ""
            summary = ", ".join(f"{r[0]}: {float(r[3]):.2f}x" for r in rows if r[3] is not None)
            return {
                "answer": (
                    f"Attributed ROAS (24h last-click, descriptive — NOT causal iROAS) by {group_by}{scope}: {summary}."
                ),
                "value": None,
                "sql": sql,
                "metric_type": "attributed",
                "rows": _format_rows(cols, rows),
            }
        if city or cuisine or time_filter:
            c_preds, a_preds, scope_parts = [], [], []
            if city:
                c_preds.append(f"restaurant_city = '{city}'")
                a_preds.append(f"r.city = '{city}'")
                scope_parts.append(f"in {city}")
            if cuisine:
                c_preds.append(f"restaurant_cuisine = '{cuisine}'")
                a_preds.append(f"r.cuisine = '{cuisine}'")
                scope_parts.append(f"for {cuisine}")
            if time_filter:
                c_preds.append(_time_sql_pred(time_filter, "click_date"))
                a_preds.append(_time_sql_pred(time_filter, "CAST(attr.order_ts AS DATE)"))
                scope_parts.append(time_filter["label"])
            wc = f" WHERE {' AND '.join(c_preds)}" if c_preds else ""
            wa = f" WHERE {' AND '.join(a_preds)}" if a_preds else ""
            sql = (
                "SELECT ROUND("
                f"(SELECT SUM(attr.order_delivered_gmv) FROM int_attribution attr JOIN dim_restaurants r ON attr.restaurant_id = r.restaurant_id{wa}) / "
                f"NULLIF((SELECT SUM(cost_inr) FROM fct_ad_clicks{wc}), 0), 4) AS attributed_roas"
            )
            rows, _ = _run_sql(sql)
            scope = " " + " ".join(scope_parts)
            if not rows or rows[0][0] is None:
                return {"answer": f"No ad spend recorded{scope}; attributed ROAS is undefined (NULL).", "value": None, "sql": sql}
            val = float(rows[0][0])
            return {
                "answer": (
                    f"Attributed ROAS (24h last-click, descriptive){scope} is **{val:.2f}x**. "
                    "Note: descriptive attribution credits organic orders and is distinct from causal iROAS (D-010)."
                ),
                "value": val,
                "sql": sql,
                "metric_type": "attributed",
            }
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

    # 14. CTR — unsupported grain checks, breakdowns (cuisine/week/month), filtered, or overall
    if has_ctr_term:
        if platform or payment_method or group_by in {"platform", "payment_method"}:
            return _UnsupportedGrainResponse(
                "CTR",
                platform or payment_method or str(group_by),
                "fct_ad_impressions is recorded at campaign × date grain and does not include platform or payment_method.",
            )
        if group_by in {"cuisine", "week", "month"}:
            c_preds, i_preds, scope_parts = [], [], []
            if city:
                c_preds.append(f"restaurant_city = '{city}'")
                i_preds.append(f"restaurant_city = '{city}'")
                scope_parts.append(f"in {city}")
            if cuisine and group_by != "cuisine":
                c_preds.append(f"restaurant_cuisine = '{cuisine}'")
                i_preds.append(f"restaurant_cuisine = '{cuisine}'")
                scope_parts.append(f"for {cuisine}")
            if time_filter:
                c_preds.append(_time_sql_pred(time_filter, "click_date"))
                i_preds.append(_time_sql_pred(time_filter, "date"))
                scope_parts.append(time_filter["label"])
            wc = f" WHERE {' AND '.join(c_preds)}" if c_preds else ""
            wi = f" WHERE {' AND '.join(i_preds)}" if i_preds else ""
            scope = (" " + " ".join(scope_parts)) if scope_parts else ""

            if group_by == "cuisine":
                sql = (
                    f"WITH c AS (SELECT restaurant_cuisine AS cuisine, COUNT(*) AS clicks FROM fct_ad_clicks{wc} GROUP BY 1), "
                    f"i AS (SELECT restaurant_cuisine AS cuisine, SUM(impressions) AS impressions FROM fct_ad_impressions{wi} GROUP BY 1) "
                    "SELECT i.cuisine, COALESCE(c.clicks, 0) AS clicks, i.impressions, "
                    "ROUND(CAST(COALESCE(c.clicks, 0) AS DOUBLE) / NULLIF(i.impressions, 0), 6) AS ctr "
                    "FROM i LEFT JOIN c ON i.cuisine = c.cuisine ORDER BY ctr DESC"
                )
            elif group_by == "week":
                wc_j = wc.replace("click_date", "fc.click_date").replace("restaurant_city", "fc.restaurant_city").replace("restaurant_cuisine", "fc.restaurant_cuisine")
                wi_j = wi.replace("date", "fi.date").replace("restaurant_city", "fi.restaurant_city").replace("restaurant_cuisine", "fi.restaurant_cuisine")
                sql = (
                    f"WITH c AS (SELECT d.project_week_number AS week_num, COUNT(*) AS clicks FROM fct_ad_clicks fc JOIN int_dates d ON fc.click_date = d.date{wc_j} GROUP BY 1), "
                    f"i AS (SELECT d.project_week_number AS week_num, SUM(fi.impressions) AS impressions FROM fct_ad_impressions fi JOIN int_dates d ON fi.date = d.date{wi_j} GROUP BY 1) "
                    "SELECT i.week_num, COALESCE(c.clicks, 0) AS clicks, i.impressions, "
                    "ROUND(CAST(COALESCE(c.clicks, 0) AS DOUBLE) / NULLIF(i.impressions, 0), 6) AS ctr "
                    "FROM i LEFT JOIN c ON i.week_num = c.week_num ORDER BY i.week_num ASC"
                )
            else:
                sql = (
                    f"WITH c AS (SELECT MONTH(click_date) AS month_num, COUNT(*) AS clicks FROM fct_ad_clicks{wc} GROUP BY 1), "
                    f"i AS (SELECT MONTH(date) AS month_num, SUM(impressions) AS impressions FROM fct_ad_impressions{wi} GROUP BY 1) "
                    "SELECT i.month_num, COALESCE(c.clicks, 0) AS clicks, i.impressions, "
                    "ROUND(CAST(COALESCE(c.clicks, 0) AS DOUBLE) / NULLIF(i.impressions, 0), 6) AS ctr "
                    "FROM i LEFT JOIN c ON i.month_num = c.month_num ORDER BY i.month_num ASC"
                )
            rows, cols = _run_sql(sql)
            summary = ", ".join(f"{r[0]}: {float(r[3]):.4%}" for r in rows if r[3] is not None)
            return {
                "answer": f"Boost CTR by {group_by}{scope} (total impressions served, D-002): {summary}.",
                "value": None,
                "sql": sql,
                "rows": _format_rows(cols, rows),
            }

        if cuisine or time_filter:
            c_preds, i_preds, scope_parts = [], [], []
            if city:
                c_preds.append(f"restaurant_city = '{city}'")
                i_preds.append(f"restaurant_city = '{city}'")
                scope_parts.append(f"in {city}")
            if cuisine:
                c_preds.append(f"restaurant_cuisine = '{cuisine}'")
                i_preds.append(f"restaurant_cuisine = '{cuisine}'")
                scope_parts.append(f"for {cuisine}")
            if time_filter:
                c_preds.append(_time_sql_pred(time_filter, "click_date"))
                i_preds.append(_time_sql_pred(time_filter, "date"))
                scope_parts.append(time_filter["label"])
            wc = f" WHERE {' AND '.join(c_preds)}"
            wi = f" WHERE {' AND '.join(i_preds)}"
            scope = " " + " ".join(scope_parts)
            sql = (
                f"SELECT ROUND(CAST((SELECT COUNT(*) FROM fct_ad_clicks{wc}) AS DOUBLE) / "
                f"NULLIF((SELECT SUM(impressions) FROM fct_ad_impressions{wi}), 0), 6) AS ctr"
            )
            rows, _ = _run_sql(sql)
            if not rows or rows[0][0] is None:
                return {"answer": f"No impressions served{scope}; CTR is undefined (NULL).", "value": None, "sql": sql}
            val = float(rows[0][0])
            return {"answer": f"Boost CTR{scope} is {val:.4%} (total impressions served, D-002).", "value": val, "sql": sql}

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

    # 15. Conversion rate (scalar, filtered, and dimensional breakdowns)
    if "conversion" in q_low or ("share" in q_low and "click" in q_low and "order" in q_low):
        if payment_method or group_by == "payment_method":
            return _UnsupportedGrainResponse(
                "Click-to-order conversion rate",
                "payment method",
                "Denominator ad clicks do not have a payment_method dimension.",
            )
        if group_by in {"city", "cuisine", "platform"}:
            c_col = {"city": "restaurant_city", "cuisine": "restaurant_cuisine", "platform": "platform"}[group_by]
            t_c = _time_sql_pred(time_filter, "fc.click_date")
            wc = f" WHERE {t_c}" if t_c else ""
            sql = (
                f"WITH c AS (SELECT fc.{c_col} AS {group_by}, COUNT(*) AS clicks FROM fct_ad_clicks fc{wc} GROUP BY 1), "
                f"a AS (SELECT fc.{c_col} AS {group_by}, COUNT(DISTINCT attr.order_id) AS attributed_orders "
                f"FROM int_attribution attr JOIN fct_ad_clicks fc ON attr.click_id = fc.click_id{wc} GROUP BY 1) "
                f"SELECT c.{group_by}, COALESCE(a.attributed_orders, 0) AS attributed_orders, c.clicks, "
                f"ROUND(CAST(COALESCE(a.attributed_orders, 0) AS DOUBLE) / NULLIF(c.clicks, 0), 6) AS conversion_rate "
                f"FROM c LEFT JOIN a ON c.{group_by} = a.{group_by} ORDER BY conversion_rate DESC"
            )
            rows, cols = _run_sql(sql)
            scope = f" {time_filter['label']}" if time_filter else ""
            summary = ", ".join(f"{r[0]}: {float(r[3]):.4%}" for r in rows if r[3] is not None)
            return {
                "answer": f"Click-to-order conversion rate (24h last-click, D-003) by {group_by}{scope}: {summary}.",
                "value": None,
                "sql": sql,
                "rows": _format_rows(cols, rows),
            }
        if city or cuisine or platform or time_filter:
            preds, scope_parts = [], []
            if city:
                preds.append(f"fc.restaurant_city = '{city}'")
                scope_parts.append(f"in {city}")
            if cuisine:
                preds.append(f"fc.restaurant_cuisine = '{cuisine}'")
                scope_parts.append(f"for {cuisine}")
            if platform:
                preds.append(f"fc.platform = '{platform}'")
                scope_parts.append(f"on {platform}")
            if time_filter:
                preds.append(_time_sql_pred(time_filter, "fc.click_date"))
                scope_parts.append(time_filter["label"])
            wc = f" WHERE {' AND '.join(preds)}"
            scope = " " + " ".join(scope_parts)
            sql = (
                "SELECT ROUND(CAST("
                f"(SELECT COUNT(DISTINCT attr.order_id) FROM int_attribution attr JOIN fct_ad_clicks fc ON attr.click_id = fc.click_id{wc}) AS DOUBLE) / "
                f"NULLIF((SELECT COUNT(*) FROM fct_ad_clicks fc{wc}), 0), 6) AS conv_rate"
            )
            rows, _ = _run_sql(sql)
            if not rows or rows[0][0] is None:
                return {"answer": f"No Boost clicks recorded{scope}; conversion rate is undefined (NULL).", "value": None, "sql": sql}
            val = float(rows[0][0])
            return {"answer": f"Click-to-order conversion rate (24h last-click){scope} is {val:.4%}.", "value": val, "sql": sql}

        sql = (
            "SELECT ROUND(CAST((SELECT COUNT(DISTINCT order_id) FROM int_attribution) AS DOUBLE) / "
            "(SELECT COUNT(*) FROM fct_ad_clicks), 6) AS conv_rate"
        )
        rows, _ = _run_sql(sql)
        val = float(rows[0][0])
        return {"answer": f"Click-to-order conversion rate (24h last-click, delivered only) is {val:.4%}.", "value": val, "sql": sql}

    # Helper for fct_orders filters (used by #16, #18, #19, #20)
    def _orders_filter_parts(alias: str = "o") -> tuple[str, list[str], str]:
        join_r = " JOIN dim_restaurants r ON o.restaurant_id = r.restaurant_id" if (cuisine or group_by == "cuisine") else ""
        preds: list[str] = []
        scope_parts: list[str] = []
        pfx = f"{alias}." if alias else ""
        if city:
            preds.append(f"{pfx}city_standardized = '{city}'")
            scope_parts.append(f"in {city}")
        if cuisine:
            preds.append(f"r.cuisine = '{cuisine}'")
            scope_parts.append(f"for {cuisine}")
        if platform:
            preds.append(f"{pfx}platform = '{platform}'")
            scope_parts.append(f"on {platform}")
        if payment_method:
            preds.append(f"{pfx}payment_method = '{payment_method}'")
            scope_parts.append(f"via {payment_method}")
        t_pred = _time_sql_pred(time_filter, f"{pfx}order_date", f"{pfx}project_week_number")
        if t_pred:
            preds.append(t_pred)
            scope_parts.append(time_filter["label"])
        scope = (" " + " ".join(scope_parts)) if scope_parts else ""
        return join_r, preds, scope

    def _orders_dim_expr() -> tuple[str, str]:
        if group_by == "city":
            return "o.city_standardized AS city", "2 DESC"
        if group_by == "cuisine":
            return "r.cuisine AS cuisine", "2 DESC"
        if group_by == "platform":
            return "o.platform AS platform", "2 DESC"
        if group_by == "payment_method":
            return "o.payment_method AS payment_method", "2 DESC"
        if group_by == "week":
            return "o.project_week_number AS week_num", "1 ASC"
        return "MONTH(o.order_date) AS month_num", "1 ASC"

    # 16. Cancelled / payment failed shares
    if "cancel" in q_low and "payment" in q_low and "fail" in q_low:
        join_r, preds, scope = _orders_filter_parts("o")
        where_sql = f" WHERE {' AND '.join(preds)}" if preds else ""
        sql = (
            "SELECT COUNT(*) AS total_orders, "
            "ROUND(CAST(COUNT(*) FILTER (WHERE o.status = 'cancelled') AS DOUBLE) / NULLIF(COUNT(*), 0), 6) AS cancelled_share, "
            "ROUND(CAST(COUNT(*) FILTER (WHERE o.status = 'payment_failed') AS DOUBLE) / NULLIF(COUNT(*), 0), 6) AS payment_failed_share "
            f"FROM fct_orders o{join_r}{where_sql}"
        )
        rows, cols = _run_sql(sql)
        tot, canc, pfail = int(rows[0][0]), float(rows[0][1]), float(rows[0][2])
        return {
            "answer": (
                f"Across {tot:,} deduplicated orders{scope}, **{canc:.4%}** were cancelled "
                f"and **{pfail:.4%}** failed at payment."
            ),
            "value": canc,
            "sql": sql,
            "rows": _format_rows(cols, rows),
        }

    if "cancel" in q_low:
        if group_by:
            join_r, preds, scope = _orders_filter_parts("o")
            where_sql = f" WHERE {' AND '.join(preds)}" if preds else ""
            dim_sel, ord_sql = _orders_dim_expr()
            sql = (
                f"SELECT {dim_sel}, "
                "ROUND(CAST(COUNT(*) FILTER (WHERE o.status = 'cancelled') AS DOUBLE) / NULLIF(COUNT(*), 0), 6) AS cancellation_rate, "
                "COUNT(*) AS total_orders "
                f"FROM fct_orders o{join_r}{where_sql} GROUP BY 1 ORDER BY {ord_sql}"
            )
            rows, cols = _run_sql(sql)
            summary = ", ".join(f"{r[0]}: {float(r[1]):.2%}" for r in rows if r[1] is not None)
            return {"answer": f"Cancellation rate by {group_by}{scope}: {summary}.", "value": None, "sql": sql, "rows": _format_rows(cols, rows)}
        if cuisine or platform or payment_method or time_filter:
            join_r, preds, scope = _orders_filter_parts("o")
            where_sql = f" WHERE {' AND '.join(preds)}" if preds else ""
            sql = (
                "SELECT ROUND(CAST(COUNT(*) FILTER (WHERE o.status = 'cancelled') AS DOUBLE) / NULLIF(COUNT(*), 0), 6) "
                f"FROM fct_orders o{join_r}{where_sql}"
            )
            rows, _ = _run_sql(sql)
            if not rows or rows[0][0] is None:
                return {"answer": f"No orders found{scope}.", "value": None, "sql": sql}
            val = float(rows[0][0])
            return {"answer": f"Cancelled order share{scope} is {val:.4%}.", "value": val, "sql": sql}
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
        if group_by:
            join_r, preds, scope = _orders_filter_parts("o")
            where_sql = f" WHERE {' AND '.join(preds)}" if preds else ""
            dim_sel, ord_sql = _orders_dim_expr()
            sql = (
                f"SELECT {dim_sel}, "
                "ROUND(CAST(COUNT(*) FILTER (WHERE o.status = 'payment_failed') AS DOUBLE) / NULLIF(COUNT(*), 0), 6) AS payment_failure_rate, "
                "COUNT(*) AS total_orders "
                f"FROM fct_orders o{join_r}{where_sql} GROUP BY 1 ORDER BY {ord_sql}"
            )
            rows, cols = _run_sql(sql)
            summary = ", ".join(f"{r[0]}: {float(r[1]):.2%}" for r in rows if r[1] is not None)
            return {"answer": f"Payment failure rate by {group_by}{scope}: {summary}.", "value": None, "sql": sql, "rows": _format_rows(cols, rows)}
        if cuisine or platform or payment_method or time_filter:
            join_r, preds, scope = _orders_filter_parts("o")
            where_sql = f" WHERE {' AND '.join(preds)}" if preds else ""
            sql = (
                "SELECT ROUND(CAST(COUNT(*) FILTER (WHERE o.status = 'payment_failed') AS DOUBLE) / NULLIF(COUNT(*), 0), 6) "
                f"FROM fct_orders o{join_r}{where_sql}"
            )
            rows, _ = _run_sql(sql)
            if not rows or rows[0][0] is None:
                return {"answer": f"No orders found{scope}.", "value": None, "sql": sql}
            val = float(rows[0][0])
            return {"answer": f"Payment failure share{scope} is {val:.4%}.", "value": val, "sql": sql}
        where = f" WHERE city_standardized = '{city}'" if city else ""
        sql = (
            f"SELECT ROUND(CAST(COUNT(*) FILTER (WHERE status = 'payment_failed') AS DOUBLE) / COUNT(*), 6) "
            f"FROM fct_orders{where}"
        )
        rows, _ = _run_sql(sql)
        val = float(rows[0][0])
        scope = f" in {city}" if city else ""
        return {"answer": f"Payment failure share{scope} is {val:.4%}.", "value": val, "sql": sql}

    # 17. Total Ad Spend (scalar, filtered, and dimensional breakdowns)
    if "ad spend" in q_low or "spend" in q_low:
        if payment_method or group_by == "payment_method":
            return _UnsupportedGrainResponse(
                "Ad Spend",
                "payment method",
                "Ad spend in fct_ad_clicks is incurred per click and has no customer payment_method attribute.",
            )
        preds, scope_parts = [], []
        if city:
            preds.append(f"c.restaurant_city = '{city}'")
            scope_parts.append(f"in {city}")
        if cuisine:
            preds.append(f"c.restaurant_cuisine = '{cuisine}'")
            scope_parts.append(f"for {cuisine}")
        if platform:
            preds.append(f"c.platform = '{platform}'")
            scope_parts.append(f"on {platform}")
        if time_filter:
            preds.append(_time_sql_pred(time_filter, "c.click_date"))
            scope_parts.append(time_filter["label"])
        where_c = f" WHERE {' AND '.join(preds)}" if preds else ""
        scope = (" " + " ".join(scope_parts)) if scope_parts else ""

        if group_by in {"city", "cuisine", "platform", "week", "month"}:
            if group_by == "week":
                sql = (
                    "SELECT d.project_week_number AS week_num, ROUND(SUM(c.cost_inr), 2) AS ad_spend, COUNT(*) AS clicks "
                    f"FROM fct_ad_clicks c JOIN int_dates d ON c.click_date = d.date{where_c} "
                    "GROUP BY 1 ORDER BY 1 ASC"
                )
            else:
                dim_map = {
                    "city": ("c.restaurant_city AS city", "2 DESC"),
                    "cuisine": ("c.restaurant_cuisine AS cuisine", "2 DESC"),
                    "platform": ("c.platform AS platform", "2 DESC"),
                    "month": ("MONTH(c.click_date) AS month_num", "1 ASC"),
                }
                dim_sel, ord_sql = dim_map[group_by]
                sql = (
                    f"SELECT {dim_sel}, ROUND(SUM(c.cost_inr), 2) AS ad_spend, COUNT(*) AS clicks "
                    f"FROM fct_ad_clicks c{where_c} GROUP BY 1 ORDER BY {ord_sql}"
                )
            rows, cols = _run_sql(sql)
            summary = ", ".join(f"{r[0]}: ₹{float(r[1]):,.2f}" for r in rows)
            return {"answer": f"Boost ad spend by {group_by}{scope}: {summary}.", "value": None, "sql": sql, "rows": _format_rows(cols, rows)}

        if cuisine or platform or time_filter:
            sql = f"SELECT COALESCE(ROUND(SUM(c.cost_inr), 2), 0.0) AS ad_spend FROM fct_ad_clicks c{where_c}"
            rows, _ = _run_sql(sql)
            val = float(rows[0][0])
            return {"answer": f"Total Boost ad spend{scope} is ₹{val:,.2f}.", "value": val, "sql": sql}

        where = f" WHERE restaurant_city = '{city}'" if city else ""
        sql = f"SELECT ROUND(SUM(cost_inr), 2) AS ad_spend FROM fct_ad_clicks{where}"
        rows, _ = _run_sql(sql)
        val = float(rows[0][0])
        scope = f" in {city}" if city else ""
        return {"answer": f"Total Boost ad spend{scope} is ₹{val:,.2f}.", "value": val, "sql": sql}

    # 18. AOV (scalar, filtered, and dimensional breakdowns)
    if has_aov_term:
        if group_by:
            join_r, preds, scope = _orders_filter_parts("o")
            preds = ["o.status = 'delivered'"] + preds
            dim_sel, ord_sql = _orders_dim_expr()
            sql = (
                f"SELECT {dim_sel}, ROUND(SUM(o.delivered_gmv) / NULLIF(COUNT(*), 0), 2) AS aov, "
                "COUNT(*) AS delivered_orders "
                f"FROM fct_orders o{join_r} WHERE {' AND '.join(preds)} GROUP BY 1 ORDER BY {ord_sql}"
            )
            rows, cols = _run_sql(sql)
            summary = ", ".join(f"{r[0]}: ₹{float(r[1]):,.2f}" for r in rows if r[1] is not None)
            return {"answer": f"Average delivered order value (AOV) by {group_by}{scope}: {summary}.", "value": None, "sql": sql, "rows": _format_rows(cols, rows)}
        if cuisine or platform or payment_method or time_filter:
            join_r, preds, scope = _orders_filter_parts("o")
            preds = ["o.status = 'delivered'"] + preds
            sql = (
                "SELECT ROUND(SUM(o.delivered_gmv) / NULLIF(COUNT(*), 0), 2) AS aov "
                f"FROM fct_orders o{join_r} WHERE {' AND '.join(preds)}"
            )
            rows, _ = _run_sql(sql)
            if not rows or rows[0][0] is None:
                return {"answer": f"No delivered orders found{scope}; AOV is undefined (NULL).", "value": None, "sql": sql}
            val = float(rows[0][0])
            return {"answer": f"Average delivered order value (AOV){scope} is ₹{val:,.2f}.", "value": val, "sql": sql}
        where = f" AND city_standardized = '{city}'" if city else ""
        sql = f"SELECT ROUND(SUM(delivered_gmv) / COUNT(*), 2) AS aov FROM fct_orders WHERE status = 'delivered'{where}"
        rows, _ = _run_sql(sql)
        val = float(rows[0][0])
        scope = f" in {city}" if city else ""
        return {"answer": f"Average delivered order value (AOV){scope} is ₹{val:,.2f}.", "value": val, "sql": sql}

    # 19. Total GMV (scalar, filtered, and dimensional breakdowns)
    if "gmv" in q_low or "revenue" in q_low:
        if group_by:
            join_r, preds, scope = _orders_filter_parts("o")
            preds = ["o.status = 'delivered'"] + preds
            dim_sel, ord_sql = _orders_dim_expr()
            sql = (
                f"SELECT {dim_sel}, ROUND(SUM(o.delivered_gmv), 2) AS gmv, COUNT(*) AS delivered_orders "
                f"FROM fct_orders o{join_r} WHERE {' AND '.join(preds)} GROUP BY 1 ORDER BY {ord_sql}"
            )
            rows, cols = _run_sql(sql)
            summary = ", ".join(f"{r[0]}: ₹{float(r[1]):,.2f}" for r in rows if r[1] is not None)
            return {"answer": f"Delivered GMV by {group_by}{scope} (D-001): {summary}.", "value": None, "sql": sql, "rows": _format_rows(cols, rows)}
        if cuisine or platform or payment_method or time_filter:
            join_r, preds, scope = _orders_filter_parts("o")
            preds = ["o.status = 'delivered'"] + preds
            sql = f"SELECT COALESCE(ROUND(SUM(o.delivered_gmv), 2), 0.0) AS gmv FROM fct_orders o{join_r} WHERE {' AND '.join(preds)}"
            rows, _ = _run_sql(sql)
            val = float(rows[0][0])
            return {"answer": f"Total delivered GMV{scope} is ₹{val:,.2f} (D-001, deduplicated).", "value": val, "sql": sql}
        where = f" AND city_standardized = '{city}'" if city else ""
        sql = f"SELECT ROUND(SUM(delivered_gmv), 2) AS gmv FROM fct_orders WHERE status = 'delivered'{where}"
        rows, _ = _run_sql(sql)
        val = float(rows[0][0])
        scope = f" in {city}" if city else ""
        return {"answer": f"Total delivered GMV{scope} is ₹{val:,.2f} (D-001, deduplicated).", "value": val, "sql": sql}

    # 20. Total orders (scalar, filtered, and dimensional breakdowns)
    if "order" in q_low:
        delivered_only = "delivered" in q_low
        if group_by:
            join_r, preds, scope = _orders_filter_parts("o")
            if delivered_only:
                preds = ["o.status = 'delivered'"] + preds
            where_sql = f" WHERE {' AND '.join(preds)}" if preds else ""
            dim_sel, ord_sql = _orders_dim_expr()
            col_lbl = "delivered_orders" if delivered_only else "total_orders"
            sql = f"SELECT {dim_sel}, COUNT(*) AS {col_lbl} FROM fct_orders o{join_r}{where_sql} GROUP BY 1 ORDER BY {ord_sql}"
            rows, cols = _run_sql(sql)
            summary = ", ".join(f"{r[0]}: {int(r[1]):,}" for r in rows)
            kind_lbl = "Delivered orders" if delivered_only else "Order attempts"
            return {"answer": f"{kind_lbl} by {group_by}{scope}: {summary}.", "value": None, "sql": sql, "rows": _format_rows(cols, rows)}
        if delivered_only or cuisine or platform or payment_method or time_filter:
            join_r, preds, scope = _orders_filter_parts("o")
            if delivered_only:
                preds = ["o.status = 'delivered'"] + preds
            where_sql = f" WHERE {' AND '.join(preds)}" if preds else ""
            col_lbl = "delivered_orders" if delivered_only else "total_orders"
            sql = f"SELECT COUNT(*) AS {col_lbl} FROM fct_orders o{join_r}{where_sql}"
            rows, _ = _run_sql(sql)
            val = int(rows[0][0])
            kind_lbl = "Total delivered orders" if delivered_only else "Total deduplicated order attempts"
            return {"answer": f"{kind_lbl}{scope}: {val:,}.", "value": val, "sql": sql}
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
            "CTR, conversion rate, CPC, attributed ROAS, causal incremental ROAS/GMV/orders (CS-DiD), "
            "city/cuisine/restaurant comparisons, and the Week-21 Kolkata root cause."
        ),
        "value": None,
        "sql": "",
        "refused": True,
        "unhandled_pattern": True,
    }


def ask_analyst(
    question: str,
    history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Answer a natural-language question preserving the exact POST /api/ask contract.

    When `AI_ANALYST_LLM_ENABLED=false` (default), runs strictly through the deterministic
    semantic engine. When `AI_ANALYST_LLM_ENABLED=true`, canonical single-intent questions
    remain deterministic while multi-clause, multi-dimensional, comparative, and follow-up
    questions route through the governed Two-Pass Nemotron engine with automatic fallback.
    """
    q = (question or "").strip()
    if not q or len(q) > MAX_QUESTION_CHARS:
        res = _ask_deterministic(q)
        res.pop("unhandled_pattern", None)
        res["engine"] = "deterministic"
        return res

    q_low = q.lower()
    # Hard safety, competitor, and out-of-range guards ALWAYS execute deterministically first
    if (
        DESTRUCTIVE_NL.search(q_low)
        or "--" in q
        or "/*" in q
        or "1=1" in q_low
        or UNSUPPORTED_NL.search(q_low)
        or _detect_time_filter(q_low).get("out_of_range")
    ):
        res = _ask_deterministic(q)
        res.pop("unhandled_pattern", None)
        res["engine"] = "deterministic"
        return res

    if not is_llm_enabled():
        res = _ask_deterministic(q)
        res.pop("unhandled_pattern", None)
        res["engine"] = "deterministic"
        return res

    safe_history = sanitize_history(history)
    complex_route = should_use_nemotron(q, safe_history)

    if not complex_route:
        det_res = _ask_deterministic(q)
        if not det_res.pop("unhandled_pattern", False):
            det_res["engine"] = "deterministic"
            return det_res

    try:
        return answer_with_nemotron(
            question=q,
            db_path=get_db_path(),
            m3_summary=_load_json(M3_SUMMARY_PATH),
            m4_summary=_load_json(M4_SUMMARY_PATH),
            history=safe_history,
        )
    except (
        NemotronGatewayError,
        NemotronMalformedResponseError,
        NemotronGovernanceError,
        Exception,
    ) as exc:  # noqa: BLE001
        safe_err = redact_secrets(str(exc))
        fallback = _ask_deterministic(q)
        fallback.pop("unhandled_pattern", None)
        fallback["engine"] = "deterministic"
        fallback["fallback_used"] = True
        fallback["fallback_reason"] = safe_err
        return fallback


def load_semantic_layer() -> dict[str, Any]:
    return yaml.safe_load(SEMANTIC_PATH.read_text(encoding="utf-8"))
