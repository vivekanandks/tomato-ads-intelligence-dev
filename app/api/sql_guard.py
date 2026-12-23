"""Read-only SQL and semantic governance validator for the AI Analyst.

Enforces:
  1. Single read-only SELECT/WITH statement (no comments, multi-statements, DDL/DML,
     PRAGMA, file/network readers, or system-catalog probing).
  2. Strict table allowlist across the 14 approved analytical tables (covering
     FROM, JOIN, comma-joins, quoted identifiers, schema-qualified names, nested CTEs,
     and subqueries).
  3. Per-scope column allowlist validation on qualified table/alias references +
     optional DuckDB read-only EXPLAIN binder verification.
  4. Semantic constraints:
     - Causal vs. attributed strict separation (D-010): blocks attributed or raw
       pre/post lift columns (directly or via tainted CTEs/aliases) from being
       presented as causal incrementality.
     - Delivered-only GMV (D-001): blocks summing unfiltered `gmv` across non-delivered
       orders (directly, inside nested expressions, or via pass-through CTEs).
     - Total-served CTR denominator (D-002): blocks `viewable_impressions` in CTR
       queries unless explicitly requested as a viewable sensitivity check.
     - Ratio-of-sums rule: blocks unweighted `AVG`/`MEDIAN`/`QUANTILE` or `SUM` over
       pre-computed ratio columns (including nested expressions and CTE ratio aliases).
     - Multi-fact join fan-out guard (D-015): blocks direct and pass-through CTE /
       derived-subquery / comma joins across distinct multi-row fact tables without
       grain-collapsing pre-aggregation.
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
    "int_attribution",
}

BAD_MULTIFACT_PAIRS: list[tuple[str, str]] = [
    ("fct_ad_clicks", "fct_ad_impressions"),
    ("int_clicks", "fct_ad_impressions"),
    ("fct_orders", "fct_ad_clicks"),
    ("fct_orders", "int_clicks"),
    ("fct_orders", "fct_ad_impressions"),
    ("fct_orders", "fct_sessions"),
    ("int_orders", "fct_ad_clicks"),
    ("int_orders", "int_clicks"),
    ("int_orders", "fct_ad_impressions"),
    ("int_orders", "fct_sessions"),
    ("fct_ad_clicks", "fct_sessions"),
    ("int_clicks", "fct_sessions"),
    ("fct_ad_impressions", "fct_sessions"),
    ("int_attribution", "fct_ad_clicks"),
    ("int_attribution", "int_clicks"),
    ("int_attribution", "fct_ad_impressions"),
    ("int_attribution", "fct_sessions"),
]

RATIO_COLUMNS = {
    "ctr",
    "cpc",
    "aov",
    "conversion_rate",
    "attributed_roas",
    "post_period_attributed_roas",
    "campaign_attributed_roas",
    "cancellation_rate",
    "payment_failure_rate",
}

FORBIDDEN_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|REPLACE|MERGE|GRANT|REVOKE|"
    r"COPY|ATTACH|DETACH|EXPORT|IMPORT|PRAGMA|CALL|EXECUTE|INSTALL|LOAD|"
    r"READ_CSV|READ_CSV_AUTO|READ_PARQUET|READ_JSON|READ_JSON_AUTO|READ_TEXT|READ_BLOB|GLOB|"
    r"PARQUET_SCAN|CSV_AUTO|SQLITE_SCAN|POSTGRES_SCAN|MYSQL_SCAN|ICEBERG_SCAN|DELTA_SCAN|"
    r"CURRENT_SETTING|GETENV|SET|RESET|USE|DESCRIBE|SHOW|SUMMARIZE|EXPLAIN|"
    r"BEGIN|COMMIT|ROLLBACK|VACUUM|CHECKPOINT|FORCE)\b",
    re.IGNORECASE,
)

FORBIDDEN_SCHEMAS = re.compile(
    r"\b(information_schema|pg_catalog|sqlite_master|sqlite_temp_master|duckdb_\w+|pragma_\w+|system|temp)\b",
    re.IGNORECASE,
)

COMMENT_PATTERN = re.compile(r"(--|/\*|\*/)")
STRING_LITERAL_PATTERN = re.compile(r"'(?:''|[^'])*'")
QUOTED_IDENT_PATTERN = re.compile(r'"([a-zA-Z_][a-zA-Z0-9_]*)"')
EXTRACT_FROM_PATTERN = re.compile(
    r"\bEXTRACT\s*\(\s*[a-zA-Z_]+\s+FROM\s+[^)]+\)",
    re.IGNORECASE,
)
CTE_DEF_PATTERN = re.compile(
    r"(?:\bWITH\s+(?:RECURSIVE\s+)?|,\s*)([a-zA-Z_][a-zA-Z0-9_]*)\s+AS\s*\(",
    re.IGNORECASE,
)
QUALIFIED_COL_PATTERN = re.compile(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\.([a-zA-Z_][a-zA-Z0-9_]*)\b")

CLAUSE_BOUNDARY_KEYWORDS = {
    "where", "group", "order", "limit", "offset", "having", "on", "using",
    "inner", "left", "right", "full", "cross", "outer", "natural", "join",
    "union", "except", "intersect", "qualify", "window", "values", "select",
}
SQL_KEYWORDS_NOT_ALIASES = CLAUSE_BOUNDARY_KEYWORDS | {"as", "asc", "desc", "by", "all", "distinct"}

JOIN_ITEM_PATTERN = re.compile(
    r"\bJOIN\s+([a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*)?)"
    r"(?:\s+(?:AS\s+)?([a-zA-Z_][a-zA-Z0-9_]*))?",
    re.IGNORECASE,
)
FROM_CLAUSE_START_PATTERN = re.compile(r"\bFROM\s+", re.IGNORECASE)
TABLE_ITEM_HEAD_PATTERN = re.compile(
    r"^\s*([a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*)?)"
    r"(?:\s+(?:AS\s+)?([a-zA-Z_][a-zA-Z0-9_]*))?",
    re.IGNORECASE,
)

ATTRIBUTED_OR_RAW_LIFT_PATTERN = re.compile(
    r"\b(int_attribution|attributed_gmv|campaign_attributed_gmv|order_delivered_gmv|"
    r"attributed_roas|post_period_attributed_roas|campaign_attributed_roas|"
    r"raw_gmv_lift|raw_orders_lift)\b",
    re.IGNORECASE,
)

CAUSAL_ALIAS_TOKEN_PATTERN = re.compile(
    r"(?:incremental|iroas|causal|did_roas|did_lift)",
    re.IGNORECASE,
)
AS_ALIAS_PATTERN = re.compile(r"\bAS\s+([a-zA-Z_][a-zA-Z0-9_]*)\b", re.IGNORECASE)

M3_PROVENANCE_CTE_PATTERN = re.compile(
    r"\bm3_cs_did_estimate\s+AS\s*\(",
    re.IGNORECASE,
)
M3_ATT_CONSTANT_PATTERN = re.compile(
    r"\b(?:1499\.25\d*|7629698\.64\d*|2\.7079\d*|13780\.61\d*|0\.9814\d*)\b"
)

AGG_FUNC_HEAD_PATTERN = re.compile(
    r"\b(AVG|MEDIAN|QUANTILE|QUANTILE_CONT|QUANTILE_DISC|SUM)\s*\(",
    re.IGNORECASE,
)
ANY_AGG_PATTERN = re.compile(
    r"\b(COUNT|SUM|AVG|MIN|MAX|MEDIAN|QUANTILE|QUANTILE_CONT|QUANTILE_DISC|CORR|STDDEV|VARIANCE)\s*\(",
    re.IGNORECASE,
)
INNERMOST_PAREN_PATTERN = re.compile(r"\([^()]*\)")
SELECT_KEYWORD_PATTERN = re.compile(r"\bSELECT\b", re.IGNORECASE)


def _strip_literals(sql: str) -> str:
    return STRING_LITERAL_PATTERN.sub("''", sql)


def _normalize_identifiers(no_lit_sql: str) -> tuple[bool, str]:
    """Unwrap safe double-quoted identifiers and reject backticks or irregular quoted escapes."""
    if "`" in no_lit_sql:
        return False, "Backtick-quoted SQL identifiers are not allowed."
    unwrapped = QUOTED_IDENT_PATTERN.sub(r"\1", no_lit_sql)
    if '"' in unwrapped:
        return False, "Irregular double-quoted SQL identifiers are not allowed."
    return True, unwrapped


def _extract_balanced_parens(text: str, open_paren_idx: int) -> tuple[str, int]:
    """Return substring inside balanced `(...)` starting at `open_paren_idx`, plus end index."""
    depth = 0
    i = open_paren_idx
    while i < len(text):
        ch = text[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return text[open_paren_idx + 1 : i], i + 1
        i += 1
    return text[open_paren_idx + 1 :], len(text)


def _extract_cte_bodies(no_lit_sql: str) -> list[tuple[str, str]]:
    """Return ordered `(cte_name_lower, cte_body)` pairs across all WITH clauses."""
    ctes: list[tuple[str, str]] = []
    for m in CTE_DEF_PATTERN.finditer(no_lit_sql):
        name = m.group(1).lower()
        open_idx = m.end() - 1
        body, _ = _extract_balanced_parens(no_lit_sql, open_idx)
        ctes.append((name, body))
    return ctes


def _extract_table_refs_in_block(scan_block: str) -> list[tuple[str, str]]:
    """Extract all `(table_or_schema_table, alias)` items from `FROM a, b` and `JOIN c` in `scan_block`."""
    cleaned = EXTRACT_FROM_PATTERN.sub("EXTRACT_EXPR()", scan_block)
    refs: list[tuple[str, str]] = []

    # 1. Explicit JOIN items
    for raw_tbl, raw_alias in JOIN_ITEM_PATTERN.findall(cleaned):
        alias = raw_alias if raw_alias and raw_alias.lower() not in SQL_KEYWORDS_NOT_ALIASES else ""
        refs.append((raw_tbl, alias))

    # 2. Full FROM clauses (including comma-separated table lists: `FROM t1 a, t2 b WHERE ...`)
    for fm in FROM_CLAUSE_START_PATTERN.finditer(cleaned):
        pos = fm.end()
        while pos < len(cleaned):
            while pos < len(cleaned) and cleaned[pos].isspace():
                pos += 1
            if pos >= len(cleaned):
                break
            if cleaned[pos] == "(":
                # Derived subquery `(SELECT ...) [AS] alias` -> skip balanced parens and optional alias
                _, next_pos = _extract_balanced_parens(cleaned, pos)
                pos = next_pos
                alias_m = re.match(r"^\s*(?:AS\s+)?([a-zA-Z_][a-zA-Z0-9_]*)", cleaned[pos:], re.IGNORECASE)
                if alias_m and alias_m.group(1).lower() not in SQL_KEYWORDS_NOT_ALIASES:
                    pos += alias_m.end()
            else:
                tm = TABLE_ITEM_HEAD_PATTERN.match(cleaned[pos:])
                if not tm:
                    break
                raw_tbl = tm.group(1)
                if raw_tbl.lower() in CLAUSE_BOUNDARY_KEYWORDS:
                    break
                raw_alias = tm.group(2) or ""
                if raw_alias.lower() in SQL_KEYWORDS_NOT_ALIASES:
                    # The second token was actually WHERE / JOIN / GROUP / ORDER, not an alias
                    refs.append((raw_tbl, ""))
                    break
                refs.append((raw_tbl, raw_alias))
                pos += tm.end()

            while pos < len(cleaned) and cleaned[pos].isspace():
                pos += 1
            if pos < len(cleaned) and cleaned[pos] == ",":
                pos += 1
                continue
            break

    return refs


def _validate_scope_tables_and_columns(
    scope_sql: str,
    cte_names: set[str],
) -> tuple[bool, str]:
    """Validate table allowlist and qualified `alias.col` references inside one isolated SELECT scope."""
    refs = _extract_table_refs_in_block(scope_sql)
    alias_to_table: dict[str, str] = {}
    referenced_schemas_dot_tables: set[tuple[str, str]] = set()

    for raw_tbl, raw_alias in refs:
        if "." in raw_tbl:
            schema_part, tbl_part = raw_tbl.split(".", 1)
            if schema_part.lower() != "main":
                return False, f"Unapproved schema '{schema_part}' is not allowed."
            referenced_schemas_dot_tables.add((schema_part.lower(), tbl_part.lower()))
            tbl_name = tbl_part
        else:
            tbl_name = raw_tbl

        t_low = tbl_name.lower()
        if t_low.startswith("__unagg_fact_") or t_low == "__scope__":
            continue
        if t_low in cte_names:
            continue
        if t_low not in APPROVED_TABLES:
            return False, f"Table '{tbl_name}' is not in the approved read-only schema allowlist."
        alias_to_table[t_low] = t_low
        if raw_alias and raw_alias.lower() not in cte_names:
            alias_to_table[raw_alias.lower()] = t_low

    scan_cols = EXTRACT_FROM_PATTERN.sub("EXTRACT_EXPR()", scope_sql)
    for qualifier, col in QUALIFIED_COL_PATTERN.findall(scan_cols):
        q_low = qualifier.lower()
        c_low = col.lower()
        if (q_low, c_low) in referenced_schemas_dot_tables:
            continue
        if q_low in alias_to_table:
            base_tbl = alias_to_table[q_low]
            if c_low not in APPROVED_TABLE_COLUMNS[base_tbl]:
                return (
                    False,
                    f"Column '{qualifier}.{col}' does not exist in approved table '{base_tbl}'.",
                )

    return True, "ok"


def validate_readonly_sql(sql: str) -> tuple[bool, str]:
    """Validate that SQL is a single read-only SELECT/WITH query over approved tables and columns."""
    if not sql or not sql.strip():
        return False, "Empty SQL query."

    cleaned = sql.strip()
    if len(cleaned) > MAX_SQL_LENGTH:
        return False, f"SQL exceeds maximum permitted length ({MAX_SQL_LENGTH} characters)."

    # Reject SQL comments (checked before literal stripping to block comment-hiding tricks)
    if COMMENT_PATTERN.search(cleaned):
        return False, "SQL comments are not allowed."

    no_lit = _strip_literals(cleaned)
    ident_ok, norm_sql = _normalize_identifiers(no_lit)
    if not ident_ok:
        return False, norm_sql

    # Allow at most one trailing semicolon; reject multiple statements
    body = norm_sql[:-1].strip() if norm_sql.endswith(";") else norm_sql
    if ";" in body:
        return False, "Multiple SQL statements are not allowed."

    # Must start with SELECT or WITH
    if not re.match(r"^(SELECT|WITH)\b", body, re.IGNORECASE):
        return False, "Only read-only SELECT/WITH queries are allowed."

    # Reject recursive CTEs (resource exhaustion / infinite loop vector)
    if re.search(r"\bWITH\s+RECURSIVE\b", body, re.IGNORECASE):
        return False, "Recursive CTEs are not allowed."

    # Reject system catalogs / metadata schemas
    bad_schema = FORBIDDEN_SCHEMAS.search(body)
    if bad_schema:
        return False, f"System schema or metadata catalog access is not allowed: {bad_schema.group(1)}."

    # Reject destructive / non-readonly keywords
    bad = FORBIDDEN_KEYWORDS.search(body)
    if bad:
        return False, f"Forbidden SQL keyword detected: {bad.group(1).upper()}."

    cte_names = {name for name, _ in _extract_cte_bodies(body)}

    # Validate every innermost SELECT scope independently (prevents alias shadowing across CTEs/subqueries)
    working = body
    for _ in range(250):
        matches = list(INNERMOST_PAREN_PATTERN.finditer(working))
        if not matches:
            break
        for m in matches:
            frag = m.group(0)[1:-1]
            if SELECT_KEYWORD_PATTERN.search(frag):
                for union_part in re.split(r"\b(?:UNION|EXCEPT|INTERSECT)\b", frag, flags=re.IGNORECASE):
                    ok, reason = _validate_scope_tables_and_columns(union_part, cte_names)
                    if not ok:
                        return False, reason
        working = INNERMOST_PAREN_PATTERN.sub(" __SCOPE__ ", working)

    for union_part in re.split(r"\b(?:UNION|EXCEPT|INTERSECT)\b", working, flags=re.IGNORECASE):
        ok, reason = _validate_scope_tables_and_columns(union_part, cte_names)
        if not ok:
            return False, reason

    # Also Require at least one approved table or CTE reference (blocks tableless function probing like `SELECT version()`)
    all_refs = _extract_table_refs_in_block(body)
    if not all_refs and not cte_names:
        return False, "Query must reference at least one approved analytical table."

    return True, "ok"


def _collapses_fact_grain(flat_select_scope: str) -> bool:
    """True when an isolated SELECT scope collapses multi-row fact grain via GROUP BY, DISTINCT, or scalar aggregation."""
    if re.search(r"\bGROUP\s+BY\b", flat_select_scope, re.IGNORECASE):
        return True
    if re.search(r"\bSELECT\s+DISTINCT\b", flat_select_scope, re.IGNORECASE):
        return True
    # Scalar aggregate check on original scope before function-arg collapsing is passed separately
    return False


def _scope_fact_tables(
    raw_scope: str,
    cte_fact_lineage: dict[str, set[str]],
) -> set[str]:
    """Return all underlying multi-row fact tables referenced in `raw_scope` (including pass-through CTEs/subqueries)."""
    facts: set[str] = set()
    for raw_tbl, _ in _extract_table_refs_in_block(raw_scope):
        tbl = raw_tbl.split(".", 1)[-1].lower()
        if tbl in MULTI_ROW_FACT_TABLES:
            facts.add(tbl)
        elif tbl in cte_fact_lineage:
            facts.update(cte_fact_lineage[tbl])
        elif tbl.startswith("__unagg_fact_") and tbl.endswith("__"):
            facts.add(tbl[len("__unagg_fact_") : -2])
    return facts


def _facts_violate_fanout(facts: set[str], raw_scope: str) -> bool:
    if len(facts) < 2:
        return False
    if any(f1 in facts and f2 in facts for f1, f2 in BAD_MULTIFACT_PAIRS):
        return True
    # `int_attribution` + `fct_orders`/`int_orders` is 1:1 ONLY when joined on `order_id`
    if "int_attribution" in facts and ("fct_orders" in facts or "int_orders" in facts):
        if not re.search(r"\border_id\b", raw_scope, re.IGNORECASE):
            return True
    return False


AGG_CALL_MARKER_PATTERN = re.compile(
    r"\b(COUNT|SUM|AVG|MIN|MAX|MEDIAN|QUANTILE|QUANTILE_CONT|QUANTILE_DISC|CORR|STDDEV|VARIANCE)\s*\(",
    re.IGNORECASE,
)


def _scope_is_aggregated(flat_scope: str) -> bool:
    """True if an isolated SELECT scope (with inner parens already collapsed) aggregates rows."""
    if _collapses_fact_grain(flat_scope):
        return True
    if "__AGG_CALL__" in flat_scope:
        return True
    return False


def _evaluate_sql_tree_for_fanout(
    sql_fragment: str,
    cte_fact_lineage: dict[str, set[str]],
) -> tuple[bool, set[str]]:
    """Evaluate nested subqueries inside `sql_fragment`, returning `(has_fanout, unaggregated_fact_lineage)`."""
    working = AGG_CALL_MARKER_PATTERN.sub(r"\1__AGG_CALL__(", sql_fragment)
    for _ in range(250):
        matches = list(INNERMOST_PAREN_PATTERN.finditer(working))
        if not matches:
            break
        # Replace from right to left so indices stay valid across mixed expression & subquery parens
        for m in reversed(matches):
            inner = m.group(0)[1:-1]
            if not SELECT_KEYWORD_PATTERN.search(inner):
                working = working[: m.start()] + " __ARGS__ " + working[m.end() :]
                continue
            sub_lineage: set[str] = set()
            for part in re.split(r"\b(?:UNION|EXCEPT|INTERSECT)\b", inner, flags=re.IGNORECASE):
                facts = _scope_fact_tables(part, cte_fact_lineage)
                if _facts_violate_fanout(facts, part):
                    return True, set()
                if not _scope_is_aggregated(part):
                    sub_lineage.update(facts)
            if len(sub_lineage) == 1:
                only_fact = next(iter(sub_lineage))
                replacement = f" __unagg_fact_{only_fact}__ "
            elif len(sub_lineage) >= 2:
                return True, set()
            else:
                replacement = " __SCOPE__ "
            working = working[: m.start()] + replacement + working[m.end() :]

    outer_lineage: set[str] = set()
    for part in re.split(r"\b(?:UNION|EXCEPT|INTERSECT)\b", working, flags=re.IGNORECASE):
        facts = _scope_fact_tables(part, cte_fact_lineage)
        if _facts_violate_fanout(facts, part):
            return True, set()
        if not _scope_is_aggregated(part):
            outer_lineage.update(facts)
    return False, outer_lineage


def _has_multifact_fanout(norm_no_lit_sql: str) -> bool:
    """Detect direct OR indirect (unaggregated CTE / derived subquery / comma-join) multi-fact fan-out."""
    ctes = _extract_cte_bodies(norm_no_lit_sql)
    cte_fact_lineage: dict[str, set[str]] = {}

    # Strip top-level WITH (...) definitions as we evaluate each CTE in topological order
    remaining = norm_no_lit_sql
    for cte_name, cte_body in ctes:
        bad, lineage = _evaluate_sql_tree_for_fanout(cte_body, cte_fact_lineage)
        if bad:
            return True
        if lineage:
            cte_fact_lineage[cte_name] = lineage

    # Remove CTE definitions from `remaining` to evaluate the final outer SELECT cleanly
    if ctes:
        pos = 0
        wm = re.search(r"\bWITH\b", remaining, re.IGNORECASE)
        if wm:
            idx = wm.end()
            for _ in ctes:
                open_p = remaining.find("(", idx)
                if open_p == -1:
                    break
                _, idx = _extract_balanced_parens(remaining, open_p)
            remaining = remaining[idx:]

    bad_outer, _ = _evaluate_sql_tree_for_fanout(remaining, cte_fact_lineage)
    return bad_outer


def _has_verified_m3_provenance_cte(no_lit_sql: str) -> bool:
    """True only if a `m3_cs_did_estimate` CTE is defined whose body embeds persisted M3 constants without attributed columns."""
    m = M3_PROVENANCE_CTE_PATTERN.search(no_lit_sql)
    if not m:
        return False
    body, _ = _extract_balanced_parens(no_lit_sql, m.end() - 1)
    return bool(M3_ATT_CONSTANT_PATTERN.search(body)) and not ATTRIBUTED_OR_RAW_LIFT_PATTERN.search(body)


def _causal_alias_expressions(no_lit_sql: str) -> list[tuple[str, str]]:
    """Return `(alias_name, preceding_select_expression)` for every causal select-list alias."""
    results: list[tuple[str, str]] = []
    for m in AS_ALIAS_PATTERN.finditer(no_lit_sql):
        alias = m.group(1)
        if not CAUSAL_ALIAS_TOKEN_PATTERN.search(alias):
            continue
        # Ignore table aliases (`FROM mart_incrementality AS causal_tbl`) and CTE headers (`WITH causal_cte AS (`)
        after = no_lit_sql[m.end() :].lstrip()
        if after.startswith("("):
            continue
        before_tail = no_lit_sql[max(0, m.start() - 40) : m.start()]
        if re.search(r"\b(?:FROM|JOIN)\s+[a-zA-Z_][a-zA-Z0-9_.]*\s*$", before_tail, re.IGNORECASE):
            continue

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
        results.append((alias, no_lit_sql[j + 1 : m.start()]))
    return results


def _find_unweighted_ratio_aggregation(norm_no_lit_sql: str) -> str | None:
    """Detect `AVG/MEDIAN/QUANTILE/SUM` over pre-computed ratio columns (including nested expressions & CTE aliases)."""
    effective_ratios = set(RATIO_COLUMNS)
    # Track pass-through CTE aliases of ratio columns (e.g. `SELECT ctr AS daily_rate FROM mart_daily_metrics`)
    ratio_alt = "|".join(sorted(RATIO_COLUMNS))
    alias_pat = re.compile(
        rf"(?:^|,|\bSELECT\s+)\s*(?:[a-zA-Z_][a-zA-Z0-9_]*\.)?({ratio_alt})\s+AS\s+([a-zA-Z_][a-zA-Z0-9_]*)",
        re.IGNORECASE,
    )
    for _, cte_body in _extract_cte_bodies(norm_no_lit_sql):
        for _, alias_name in alias_pat.findall(cte_body):
            effective_ratios.add(alias_name.lower())

    col_pat = re.compile(
        r"\b(?:" + "|".join(re.escape(c) for c in sorted(effective_ratios)) + r")\b",
        re.IGNORECASE,
    )
    for fm in AGG_FUNC_HEAD_PATTERN.finditer(norm_no_lit_sql):
        func_name = fm.group(1).upper()
        arg_body, _ = _extract_balanced_parens(norm_no_lit_sql, fm.end() - 1)
        hit = col_pat.search(arg_body)
        if hit:
            return f"{func_name}({hit.group(0)})"
    return None


def _violates_delivered_gmv_rule(norm_no_lit_sql: str) -> bool:
    """True if `SUM(... gmv ...)` over `fct_orders`/`int_orders` (directly or via un-filtered CTE) lacks a status filter."""
    if not re.search(r"\b(?:fct_orders|int_orders)\b", norm_no_lit_sql, re.IGNORECASE):
        return False

    raw_gmv_aliases = {"gmv"}
    for _, cte_body in _extract_cte_bodies(norm_no_lit_sql):
        if re.search(r"\b(?:fct_orders|int_orders)\b", cte_body, re.IGNORECASE) and not re.search(
            r"\bstatus\s*(?:=|!=|<>|\bIN\b)", cte_body, re.IGNORECASE
        ):
            for m in re.finditer(
                r"\b(?:[a-zA-Z_][a-zA-Z0-9_]*\.)?gmv\s+AS\s+([a-zA-Z_][a-zA-Z0-9_]*)",
                cte_body,
                re.IGNORECASE,
            ):
                raw_gmv_aliases.add(m.group(1).lower())

    gmv_pat = re.compile(
        r"\b(?:" + "|".join(re.escape(a) for a in sorted(raw_gmv_aliases)) + r")\b",
        re.IGNORECASE,
    )
    for sm in re.finditer(r"\bSUM\s*\(", norm_no_lit_sql, re.IGNORECASE):
        arg_body, end_idx = _extract_balanced_parens(norm_no_lit_sql, sm.end() - 1)
        if gmv_pat.search(arg_body):
            # Allow `SUM(CASE WHEN status = ... THEN gmv ...)` or `SUM(gmv) FILTER (WHERE status = ...)`
            # or an explicit `status = / IN` predicate in the query
            after_tail = norm_no_lit_sql[end_idx : end_idx + 80]
            has_local_status = bool(
                re.search(r"\bstatus\s*(?:=|!=|<>|\bIN\b)", arg_body, re.IGNORECASE)
                or re.match(r"^\s*FILTER\s*\(\s*WHERE\b[^)]*\bstatus\b", after_tail, re.IGNORECASE)
            )
            has_query_status = bool(
                re.search(r"\bWHERE\b[\s\S]*?\bstatus\s*(?:=|!=|<>|\bIN\b)", norm_no_lit_sql, re.IGNORECASE)
            )
            if not (has_local_status or has_query_status):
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

    _, norm_no_lit = _normalize_identifiers(_strip_literals(sql.strip()))
    q_low = (question or "").lower()

    # 1. Ratio-of-sums rule: forbid unweighted AVG/MEDIAN/QUANTILE or SUM over pre-computed ratio columns
    bad_ratio_agg = _find_unweighted_ratio_aggregation(norm_no_lit)
    if bad_ratio_agg:
        return (
            False,
            f"Semantic violation: unweighted {bad_ratio_agg} over a pre-computed ratio column is forbidden; "
            "compute ratios as aggregated numerator divided by aggregated denominator.",
        )

    # 2. Multi-fact join fan-out guard (D-015 — covers direct, comma-join, pass-through CTE, and subquery joins)
    if _has_multifact_fanout(norm_no_lit):
        return (
            False,
            "Semantic violation (D-015): joining multi-row fact tables without grain-collapsing pre-aggregation "
            "risks row fan-out; aggregate each fact table in independent CTEs before joining.",
        )

    # 3. Causal vs. Attributed strict separation (D-010 — including tainted CTE propagation)
    asks_causal = (metric_type == "causal") or any(
        k in q_low
        for k in ("incremental roas", "iroas", "causal", "incremental gmv", "incremental order", "did lift")
    )
    asks_side_by_side = "attributed" in q_low and any(k in q_low for k in ("incremental", "iroas", "causal"))
    has_m3_cte = _has_verified_m3_provenance_cte(norm_no_lit)

    tainted_ctes: set[str] = set()
    for cte_name, cte_body in _extract_cte_bodies(norm_no_lit):
        if ATTRIBUTED_OR_RAW_LIFT_PATTERN.search(cte_body) or any(
            re.search(rf"\b{re.escape(tc)}\b", cte_body, re.IGNORECASE) for tc in tainted_ctes
        ):
            tainted_ctes.add(cte_name)

    # Map outer/inner aliases of tainted CTEs (e.g. `FROM attr_agg a` -> `a` is tainted)
    tainted_qualifiers = set(tainted_ctes)
    for raw_tbl, raw_alias in _extract_table_refs_in_block(norm_no_lit):
        base = raw_tbl.split(".", 1)[-1].lower()
        if base in tainted_ctes and raw_alias:
            tainted_qualifiers.add(raw_alias.lower())

    # Also track any unqualified output column projected by a tainted CTE (e.g. `WITH x AS (SELECT SUM(attributed_gmv) AS val ...) SELECT val / spend AS incremental_roas`)
    tainted_projected_cols: set[str] = set()
    for cte_name, cte_body in _extract_cte_bodies(norm_no_lit):
        if cte_name in tainted_ctes:
            for am in AS_ALIAS_PATTERN.finditer(cte_body):
                col_alias = am.group(1).lower()
                if col_alias not in {"double", "varchar", "bigint", "integer", "date", "decimal"}:
                    tainted_projected_cols.add(col_alias)

    causal_exprs = _causal_alias_expressions(norm_no_lit)
    for alias_name, expr in causal_exprs:
        if ATTRIBUTED_OR_RAW_LIFT_PATTERN.search(expr):
            return (
                False,
                f"Semantic violation (D-010): causal alias '{alias_name}' is computed from attributed GMV/ROAS "
                "or descriptive raw pre/post lift columns.",
            )
        for tq in tainted_qualifiers:
            if re.search(rf"\b{re.escape(tq)}\.", expr, re.IGNORECASE):
                return (
                    False,
                    f"Semantic violation (D-010): causal alias '{alias_name}' references attributed/raw-lift "
                    f"CTE '{tq}'.",
                )
        for tc_col in tainted_projected_cols:
            if re.search(rf"(?<![a-zA-Z0-9_.]){re.escape(tc_col)}(?![a-zA-Z0-9_])", expr, re.IGNORECASE):
                return (
                    False,
                    f"Semantic violation (D-010): causal alias '{alias_name}' references attributed/raw-lift "
                    f"column '{tc_col}'.",
                )

    if causal_exprs and not has_m3_cte:
        return (
            False,
            "Semantic violation (D-010): causal incremental metrics cannot be independently estimated in SQL; "
            "they must be sourced from a `m3_cs_did_estimate` provenance CTE embedding the persisted M3 "
            "Callaway-Sant'Anna ATT.",
        )
    if asks_causal and not asks_side_by_side:
        if (ATTRIBUTED_OR_RAW_LIFT_PATTERN.search(norm_no_lit) or tainted_ctes) and not has_m3_cte:
            return (
                False,
                "Semantic violation (D-010): attributed GMV/ROAS or descriptive raw pre/post differences "
                "must never be used to estimate or alias causal incremental metrics.",
            )

    # 4. Delivered-only GMV rule (D-001)
    if _violates_delivered_gmv_rule(norm_no_lit):
        return (
            False,
            "Semantic violation (D-001): use SUM(delivered_gmv) (or explicit status filter) "
            "rather than summing unfiltered gmv across cancelled/failed orders.",
        )

    # 5. Total-served CTR denominator rule (D-002 — covers direct and CTE-preaggregated viewable_impressions)
    if "viewable" not in q_low:
        asks_ctr_sql = bool(re.search(r"\bAS\s+[a-zA-Z0-9_]*ctr[a-zA-Z0-9_]*\b", norm_no_lit, re.IGNORECASE)) or (
            "ctr" in q_low or "click-through" in q_low or "click through" in q_low
        )
        if asks_ctr_sql and re.search(r"\bviewable_impressions\b", norm_no_lit, re.IGNORECASE):
            if not re.search(r"\bimpressions\b", re.sub(r"\bviewable_impressions\b", "", norm_no_lit, flags=re.IGNORECASE), re.IGNORECASE):
                return (
                    False,
                    "Semantic violation (D-002): canonical CTR uses total served `impressions` as denominator, "
                    "not `viewable_impressions`.",
                )
            if re.search(r"viewable_impressions[^,]*\bAS\s+[a-zA-Z0-9_]*ctr\b", norm_no_lit, re.IGNORECASE):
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
