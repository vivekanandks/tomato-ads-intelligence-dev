"""Read-only SQL safety validator for the AI Analyst."""

from __future__ import annotations

import re


APPROVED_TABLES = {
    "dim_cities",
    "dim_restaurants",
    "dim_campaigns",
    "dim_calendar",
    "fct_orders",
    "fct_ad_clicks",
    "fct_ad_impressions",
    "fct_sessions",
    "int_dates",
    "int_orders",
    "int_clicks",
    "int_attribution",
    "mart_daily_metrics",
    "mart_incrementality",
}

FORBIDDEN_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|REPLACE|MERGE|GRANT|REVOKE|"
    r"COPY|ATTACH|DETACH|EXPORT|IMPORT|PRAGMA|CALL|EXECUTE|INSTALL|LOAD|READ_CSV|READ_PARQUET)\b",
    re.IGNORECASE,
)

COMMENT_PATTERN = re.compile(r"(--|/\*|\*/)")
TABLE_REF_PATTERN = re.compile(r"\b(?:FROM|JOIN)\s+([a-zA-Z_][a-zA-Z0-9_]*)", re.IGNORECASE)
CTE_DEF_PATTERN = re.compile(r"(?:\bWITH\s+|,\s*)([a-zA-Z_][a-zA-Z0-9_]*)\s+AS\s*\(", re.IGNORECASE)


def validate_readonly_sql(sql: str) -> tuple[bool, str]:
    """Validate that SQL is a single read-only SELECT/WITH query over approved tables."""
    if not sql or not sql.strip():
        return False, "Empty SQL query."

    cleaned = sql.strip()

    # Reject SQL comments
    if COMMENT_PATTERN.search(cleaned):
        return False, "SQL comments are not allowed."

    # Allow at most one trailing semicolon; reject multiple statements
    body = cleaned[:-1].strip() if cleaned.endswith(";") else cleaned
    if ";" in body:
        return False, "Multiple SQL statements are not allowed."

    # Must start with SELECT or WITH
    if not re.match(r"^(SELECT|WITH)\b", body, re.IGNORECASE):
        return False, "Only read-only SELECT/WITH queries are allowed."

    # Reject destructive / non-readonly keywords
    bad = FORBIDDEN_KEYWORDS.search(body)
    if bad:
        return False, f"Forbidden SQL keyword detected: {bad.group(1).upper()}."

    # Validate table references against allowlist (excluding CTE names)
    cte_names = {m.lower() for m in CTE_DEF_PATTERN.findall(body)}
    for tbl in TABLE_REF_PATTERN.findall(body):
        t_low = tbl.lower()
        if t_low in cte_names:
            continue
        if t_low not in APPROVED_TABLES:
            return False, f"Table '{tbl}' is not in the approved read-only schema allowlist."

    return True, "ok"
