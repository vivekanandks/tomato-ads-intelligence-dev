"""Read-only SQL and semantic governance validator for the AI Analyst.

Enforces:
  1. Single read-only SELECT/WITH statement (no comments, multi-statements, DDL/DML,
     PRAGMA, file/network readers, or system-catalog probing).
  2. Strict table allowlist across the 14 approved analytical tables.
  3. Column allowlist validation on qualified table/alias references + optional
     DuckDB read-only EXPLAIN binder verification.
  4. Semantic constraints:
     - Causal vs. attributed strict separation (D-010): blocks attributed or raw
       pre/post lift columns from being presented as causal incrementality.
     - Delivered-only GMV (D-001): blocks summing unfiltered `gmv` across non-delivered orders.
     - Total-served CTR denominator (D-002): blocks `viewable_impressions` as `ctr`
       unless explicitly requested as a viewable sensitivity check.
     - Ratio-of-sums rule: blocks unweighted `AVG(...)` of daily ratio columns.
     - Multi-fact join fan-out guard (D-015): blocks direct base-table joins across
       distinct multi-row fact tables without CTE pre-aggregation.
"""

from __future__ import annotations

import re
from pathlib import Path

import duckdb

MAX_SQL_LENGTH = 6000

APPROVED_TABLE_COLUMNS: dict[str, set[str]] = {
    "dim_calendar": {"date", "city", "rain_mm", "is_festival", "festival_name"},
    "dim_campaigns": {
        "campaign_id", "restaurant_id", "restaurant_city", "restaurant_cuisine",
        "campaign_start_date", "campaign_end_date", "cpc_bid_inr", "daily_budget_inr",
        "objective", "campaign_duration_days",
    },
    "dim_cities": {"city", "city_group", "boost_launch_date", "launch_note"},
    "dim_restaurants": {
        "restaurant_id", "name", "city", "cuisine", "rating", "avg_item_price", "onboarded_at",
    },
    "fct_ad_clicks": {
        "click_id", "restaurant_id", "customer_id", "click_ts", "click_date",
        "campaign_id", "campaign_start_date", "campaign_end_date", "campaign_objective",
        "cost_inr", "platform", "restaurant_city", "restaurant_cuisine",
        "boost_launch_date", "is_pre_launch", "is_before_campaign_start", "is_campaign_attributable",
    },
    "fct_ad_impressions": {
        "campaign_id", "date", "impressions", "viewable_impressions", "restaurant_id",
        "restaurant_city", "restaurant_cuisine", "campaign_start_date", "campaign_end_date",
        "campaign_objective",
    },
    "fct_orders": {
        "order_id", "restaurant_id", "customer_id", "city", "city_standardized",
        "order_ts", "order_date", "project_week_number", "platform", "app_version",
        "payment_method", "items_value_inr", "delivery_fee_inr", "discount_inr",
        "status", "gmv", "delivered_gmv",
    },
    "fct_sessions": {"city", "date", "platform", "app_version", "sessions"},
    "int_attribution": {
        "click_id", "order_id", "click_ts", "order_ts", "click_cost",
        "order_delivered_gmv", "customer_id", "restaurant_id", "hours_between", "click_rank_for_order",
    },
    "int_clicks": {
        "click_id", "restaurant_id", "customer_id", "click_ts", "click_date",
        "campaign_id", "campaign_start_date", "campaign_end_date", "campaign_objective",
        "cost_inr", "platform", "restaurant_city", "restaurant_cuisine",
    },
    "int_dates": {
        "date", "year", "month", "quarter", "day", "weekday_number", "weekday_name",
        "week_start", "week_end", "project_week_number", "is_festival", "festival_names",
    },
    "int_orders": {
        "order_id", "restaurant_id", "customer_id", "city", "city_standardized",
        "order_ts", "order_date", "platform", "app_version", "payment_method",
        "items_value_inr", "delivery_fee_inr", "discount_inr", "status", "gmv", "delivered_gmv",
    },
    "mart_daily_metrics": {
        "city", "date", "rain_mm", "is_festival", "festival_name", "sessions",
        "total_orders", "delivered_orders", "cancelled_orders", "payment_failed_orders",
        "gmv", "aov", "cancellation_rate", "payment_failure_rate", "clicks",
        "pre_launch_clicks", "campaign_attributable_clicks", "ad_spend", "attributable_ad_spend",
        "impressions", "viewable_impressions", "ctr", "cpc", "attributed_orders",
        "attributed_gmv", "campaign_attributed_orders", "campaign_attributed_gmv",
        "conversion_rate", "attributed_roas",
    },
    "mart_incrementality": {
        "restaurant_id", "city", "city_group", "boost_launch_date", "campaign_id",
        "campaign_start_date", "campaign_end_date", "campaign_objective", "is_treated",
        "treatment_start_date", "total_orders", "pre_orders", "post_orders",
        "pre_delivered_orders", "post_delivered_orders", "pre_gmv", "post_gmv",
        "total_clicks", "pre_clicks", "post_clicks", "pre_spend", "post_spend",
        "campaign_attributable_clicks", "attributable_spend", "attributed_orders",
        "attributed_gmv", "campaign_attributed_orders", "campaign_attributed_gmv",
        "raw_gmv_lift", "raw_orders_lift", "post_period_attributed_roas", "campaign_attributed_roas",
    },
}

APPROVED_TABLES = set(APPROVED_TABLE_COLUMNS.keys())

MULTI_ROW_FACT_TABLES = {
    "fct_orders",
    "fct_ad_clicks",
    "fct_ad_impressions",
    "fct_sessions",
    "int_orders",
    "int_clicks",
}

FORBIDDEN_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|REPLACE|MERGE|GRANT|REVOKE|"
    r"COPY|ATTACH|DETACH|EXPORT|IMPORT|PRAGMA|CALL|EXECUTE|INSTALL|LOAD|"
    r"READ_CSV|READ_CSV_AUTO|READ_PARQUET|READ_JSON|READ_JSON_AUTO|GLOB|"
    r"CURRENT_SETTING|GETENV)\b",
    re.IGNORECASE,
)

FORBIDDEN_SCHEMAS = re.compile(
    r"\b(information_schema|pg_catalog|sqlite_master|duckdb_\w+|pragma_\w+)\b",
    re.IGNORECASE,
)

COMMENT_PATTERN = re.compile(r"(--|/\*|\*/)")
STRING_LITERAL_PATTERN = re.compile(r"'(?:''|[^'])*'")
EXTRACT_FROM_PATTERN = re.compile(
    r"\bEXTRACT\s*\(\s*[a-zA-Z_]+\s+FROM\s+[^)]+\)",
    re.IGNORECASE,
)
TABLE_REF_PATTERN = re.compile(
    r"\b(?:FROM|JOIN)\s+([a-zA-Z_][a-zA-Z0-9_]*)(?:\s+(?:AS\s+)?([a-zA-Z_][a-zA-Z0-9_]*))?",
    re.IGNORECASE,
)
CTE_DEF_PATTERN = re.compile(r"(?:\bWITH\s+|,\s*)([a-zA-Z_][a-zA-Z0-9_]*)\s+AS\s*\(", re.IGNORECASE)
QUALIFIED_COL_PATTERN = re.compile(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\.([a-zA-Z_][a-zA-Z0-9_]*)\b")
SQL_KEYWORDS_NOT_ALIASES = {
    "where", "group", "order", "limit", "having", "on", "using", "inner", "left",
    "right", "full", "cross", "outer", "join", "union", "Qualify", "qualify", "window",
}

UNWEIGHTED_RATIO_AVG_PATTERN = re.compile(
    r"\bAVG\s*\(\s*(?:[a-zA-Z_][a-zA-Z0-9_]*\.)?"
    r"(ctr|cpc|aov|conversion_rate|attributed_roas|post_period_attributed_roas|"
    r"campaign_attributed_roas|cancellation_rate|payment_failure_rate)\s*\)",
    re.IGNORECASE,
)

ATTRIBUTED_OR_RAW_LIFT_PATTERN = re.compile(
    r"\b(int_attribution|attributed_gmv|campaign_attributed_gmv|order_delivered_gmv|"
    r"attributed_roas|post_period_attributed_roas|campaign_attributed_roas|"
    r"raw_gmv_lift|raw_orders_lift)\b",
    re.IGNORECASE,
)

CAUSAL_ALIAS_PATTERN = re.compile(
    r"\bAS\s+(incremental_roas|iroas|causal_roas|incremental_gmv|incremental_orders|causal_lift)\b",
    re.IGNORECASE,
)

M3_PROVENANCE_CTE_PATTERN = re.compile(
    r"\bm3_cs_did_estimate\s+AS\s*\(",
    re.IGNORECASE,
)
M3_ATT_CONSTANT_PATTERN = re.compile(
    r"\b(?:1499\.25\d*|7629698\.64\d*|2\.7079\d*|13780\.61\d*|0\.9814\d*)\b"
)


def _has_verified_m3_provenance_cte(no_lit_sql: str) -> bool:
    """True only if a `m3_cs_did_estimate` CTE is defined whose body embeds the persisted M3 ATT.

    Checked on literal-stripped SQL so string literals (e.g. `'Callaway' AS note`) cannot
    spoof provenance, and the CTE body itself must not derive from attributed columns.
    """
    m = M3_PROVENANCE_CTE_PATTERN.search(no_lit_sql)
    if not m:
        return False
    depth, i = 1, m.end()
    while i < len(no_lit_sql) and depth > 0:
        ch = no_lit_sql[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        i += 1
    body = no_lit_sql[m.end() : i - 1]
    return bool(M3_ATT_CONSTANT_PATTERN.search(body)) and not ATTRIBUTED_OR_RAW_LIFT_PATTERN.search(body)


def _causal_alias_expressions(no_lit_sql: str) -> list[str]:
    """Return the select-list expression text preceding each causal alias (paren-aware)."""
    exprs: list[str] = []
    for m in CAUSAL_ALIAS_PATTERN.finditer(no_lit_sql):
        depth, j = 0, m.start() - 1
        while j >= 0:
            ch = no_lit_sql[j]
            if ch == ")":
                depth += 1
            elif ch == "(":
                if depth == 0:
                    break
                depth -= 1
            elif ch == "," and depth == 0:
                break
            elif depth == 0 and re.match(r"(?i)select\b", no_lit_sql[j : j + 7]) and (
                j == 0 or not (no_lit_sql[j - 1].isalnum() or no_lit_sql[j - 1] == "_")
            ):
                j += 5
                break
            j -= 1
        exprs.append(no_lit_sql[j + 1 : m.start()])
    return exprs


def _strip_literals(sql: str) -> str:
    return STRING_LITERAL_PATTERN.sub("''", sql)


def validate_readonly_sql(sql: str) -> tuple[bool, str]:
    """Validate that SQL is a single read-only SELECT/WITH query over approved tables."""
    if not sql or not sql.strip():
        return False, "Empty SQL query."

    cleaned = sql.strip()
    if len(cleaned) > MAX_SQL_LENGTH:
        return False, f"SQL exceeds maximum permitted length ({MAX_SQL_LENGTH} characters)."

    # Reject SQL comments (checked before literal stripping to block comment-hiding tricks)
    if COMMENT_PATTERN.search(cleaned):
        return False, "SQL comments are not allowed."

    no_lit = _strip_literals(cleaned)

    # Allow at most one trailing semicolon; reject multiple statements
    body = no_lit[:-1].strip() if no_lit.endswith(";") else no_lit
    if ";" in body:
        return False, "Multiple SQL statements are not allowed."

    # Must start with SELECT or WITH
    if not re.match(r"^(SELECT|WITH)\b", body, re.IGNORECASE):
        return False, "Only read-only SELECT/WITH queries are allowed."

    # Reject system catalogs / metadata schemas
    bad_schema = FORBIDDEN_SCHEMAS.search(body)
    if bad_schema:
        return False, f"System schema or metadata catalog access is not allowed: {bad_schema.group(1)}."

    # Reject destructive / non-readonly keywords
    bad = FORBIDDEN_KEYWORDS.search(body)
    if bad:
        return False, f"Forbidden SQL keyword detected: {bad.group(1).upper()}."

    # Neutralize EXTRACT(... FROM col) before scanning FROM/JOIN table references
    scan_body = EXTRACT_FROM_PATTERN.sub("EXTRACT_EXPR()", body)

    # Validate table references against allowlist (excluding CTE names)
    cte_names = {m.lower() for m in CTE_DEF_PATTERN.findall(scan_body)}
    alias_to_table: dict[str, str] = {}
    for tbl, alias in TABLE_REF_PATTERN.findall(scan_body):
        t_low = tbl.lower()
        if t_low in cte_names:
            continue
        if t_low not in APPROVED_TABLES:
            return False, f"Table '{tbl}' is not in the approved read-only schema allowlist."
        alias_to_table[t_low] = t_low
        if alias and alias.lower() not in SQL_KEYWORDS_NOT_ALIASES and alias.lower() not in cte_names:
            alias_to_table[alias.lower()] = t_low

    # Validate qualified column references against approved table column sets
    for qualifier, col in QUALIFIED_COL_PATTERN.findall(scan_body):
        q_low = qualifier.lower()
        c_low = col.lower()
        if q_low in alias_to_table:
            base_tbl = alias_to_table[q_low]
            if c_low not in APPROVED_TABLE_COLUMNS[base_tbl]:
                return (
                    False,
                    f"Column '{qualifier}.{col}' does not exist in approved table '{base_tbl}'.",
                )

    return True, "ok"


def _check_single_select_block_fanout(block: str) -> bool:
    scan_blk = EXTRACT_FROM_PATTERN.sub("EXTRACT_EXPR()", block)
    referenced_facts = {
        tbl.lower()
        for tbl, _ in TABLE_REF_PATTERN.findall(scan_blk)
        if tbl.lower() in MULTI_ROW_FACT_TABLES
    }
    bad_pairs = [
        ("fct_ad_clicks", "fct_ad_impressions"),
        ("int_clicks", "fct_ad_impressions"),
        ("fct_orders", "fct_ad_clicks"),
        ("fct_orders", "fct_ad_impressions"),
        ("fct_orders", "fct_sessions"),
        ("fct_ad_clicks", "fct_sessions"),
        ("fct_ad_impressions", "fct_sessions"),
    ]
    return any(f1 in referenced_facts and f2 in referenced_facts for f1, f2 in bad_pairs)


INNERMOST_PAREN_PATTERN = re.compile(r"\([^()]*\)")
SELECT_KEYWORD_PATTERN = re.compile(r"\bSELECT\b", re.IGNORECASE)


def _has_direct_multifact_join(no_lit_sql: str) -> bool:
    """Detect direct joins between two distinct multi-row fact tables in the same SELECT block.

    Independent CTEs (`WITH a AS (...), b AS (...)`) and independent scalar subqueries
    (`(SELECT ... FROM fct_ad_clicks) / (SELECT ... FROM fct_ad_impressions)`) are evaluated
    as isolated scopes so zero-fan-out pre-aggregated queries pass while direct multi-fact
    joins are rejected.
    """
    working = no_lit_sql
    for _ in range(200):
        matches = list(INNERMOST_PAREN_PATTERN.finditer(working))
        if not matches:
            break
        for m in matches:
            if SELECT_KEYWORD_PATTERN.search(m.group(0)) and _check_single_select_block_fanout(m.group(0)):
                return True
        # Collapse innermost scopes (function args, CTE bodies, subqueries) so each
        # SELECT block is evaluated in isolation from its siblings.
        working = INNERMOST_PAREN_PATTERN.sub(" __SCOPE__ ", working)

    for blk in re.split(r"\bUNION\b", working, flags=re.IGNORECASE):
        if _check_single_select_block_fanout(blk):
            return True
    return False


def validate_semantic_sql(
    sql: str,
    metric_type: str | None = None,
    question: str = "",
    db_path: str | Path | None = None,
) -> tuple[bool, str]:
    """Full syntax + schema + column + semantic-definition + DuckDB binder check."""
    ok, reason = validate_readonly_sql(sql)
    if not ok:
        return False, reason

    no_lit = _strip_literals(sql.strip())
    q_low = (question or "").lower()

    # 1. Ratio-of-sums rule: forbid unweighted AVG() over ratio columns
    bad_avg = UNWEIGHTED_RATIO_AVG_PATTERN.search(no_lit)
    if bad_avg:
        return (
            False,
            f"Semantic violation: unweighted AVG({bad_avg.group(1)}) is forbidden; "
            "compute ratios as aggregated numerator divided by aggregated denominator.",
        )

    # 2. Multi-fact join fan-out guard (D-015)
    if _has_direct_multifact_join(no_lit):
        return (
            False,
            "Semantic violation (D-015): direct join across multi-row fact tables risks row fan-out; "
            "aggregate each fact table in independent CTEs before joining.",
        )

    # 3. Causal vs. Attributed strict separation (D-010)
    asks_causal = (metric_type == "causal") or any(
        k in q_low for k in ("incremental roas", "iroas", "causal", "incremental gmv", "incremental order", "did lift")
    )
    asks_side_by_side = "attributed" in q_low and any(k in q_low for k in ("incremental", "iroas", "causal"))
    has_m3_cte = _has_verified_m3_provenance_cte(no_lit)
    causal_exprs = _causal_alias_expressions(no_lit)
    for expr in causal_exprs:
        if ATTRIBUTED_OR_RAW_LIFT_PATTERN.search(expr):
            return (
                False,
                "Semantic violation (D-010): a causal/incremental alias is computed from attributed GMV/ROAS "
                "or descriptive raw pre/post lift columns.",
            )
    if causal_exprs and not has_m3_cte:
        return (
            False,
            "Semantic violation (D-010): causal incremental metrics cannot be independently estimated in SQL; "
            "they must be sourced from a `m3_cs_did_estimate` provenance CTE embedding the persisted M3 "
            "Callaway-Sant'Anna ATT.",
        )
    if asks_causal and not asks_side_by_side:
        if ATTRIBUTED_OR_RAW_LIFT_PATTERN.search(no_lit) and not has_m3_cte:
            return (
                False,
                "Semantic violation (D-010): attributed GMV/ROAS or descriptive raw pre/post differences "
                "must never be used to estimate or alias causal incremental metrics.",
            )

    # 4. Delivered-only GMV rule (D-001): forbid SUM(gmv) on fct_orders/int_orders without status filter
    if re.search(r"\b(?:fct_orders|int_orders)\b", no_lit, re.IGNORECASE):
        if re.search(r"\bSUM\s*\(\s*(?:[a-zA-Z_][a-zA-Z0-9_]*\.)?gmv\s*\)", no_lit, re.IGNORECASE):
            if not re.search(r"\bstatus\s*=", no_lit, re.IGNORECASE):
                return (
                    False,
                    "Semantic violation (D-001): use SUM(delivered_gmv) (or explicit status filter) "
                    "rather than summing unfiltered gmv across cancelled/failed orders.",
                )

    # 5. Total-served CTR denominator rule (D-002)
    if "viewable" not in q_low:
        if re.search(r"viewable_impressions[^,]*\bAS\s+ctr\b", no_lit, re.IGNORECASE):
            return (
                False,
                "Semantic violation (D-002): canonical CTR uses total served `impressions` as denominator, "
                "not `viewable_impressions`.",
            )

    # 6. Read-only DuckDB binder verification (validates all unqualified columns, types, and functions)
    if db_path is not None and Path(db_path).exists():
        con = duckdb.connect(str(db_path), read_only=True)
        try:
            explain_target = sql.strip()[:-1] if sql.strip().endswith(";") else sql.strip()
            con.execute(f"EXPLAIN {explain_target}")
        except Exception as exc:  # noqa: BLE001
            return False, f"DuckDB schema/binder check failed: {exc}"
        finally:
            con.close()

    return True, "ok"
