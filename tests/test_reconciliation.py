"""Reconciliation tests for the staging pipeline.

Validates that source and staging row counts match expectations, with any
expected differences (deduplication) documented and explained.
"""

from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent

# Source CSV row counts (verified by data audit)
SOURCE_ROW_COUNTS = {
    "orders": 813135,
    "ad_clicks": 804876,
    "ad_impressions": 30821,
    "campaigns": 411,
    "restaurants": 1080,
    "sessions": 4920,
    "calendar": 1638,
}

# Expected staging row counts (after documented cleaning)
STAGING_ROW_COUNTS = {
    "stg_orders": 811935,      # 813,135 − 1,200 extra duplicate copies
    "stg_ad_clicks": 804876,   # unchanged
    "stg_ad_impressions": 30821,  # unchanged
    "stg_campaigns": 411,      # unchanged
    "stg_restaurants": 1080,   # unchanged
    "stg_sessions": 4920,      # unchanged
    "stg_calendar": 1638,      # unchanged
}


@pytest.mark.reconciliation
@pytest.mark.parametrize("model,expected", STAGING_ROW_COUNTS.items())
def test_staging_row_count(con, model, expected):
    """Each staging model has the expected row count."""
    actual = con.execute(f"SELECT COUNT(*) FROM {model}").fetchone()[0]
    assert actual == expected, (
        f"{model}: expected {expected} rows, got {actual}"
    )


@pytest.mark.reconciliation
def test_orders_dedup_row_count_difference(con):
    """Orders staging has exactly 1,200 fewer rows than source (extra copies removed)."""
    source = SOURCE_ROW_COUNTS["orders"]
    staged = con.execute("SELECT COUNT(*) FROM stg_orders").fetchone()[0]
    assert source - staged == 1200, (
        f"Expected 1,200 rows removed by dedup, got {source - staged}"
    )


@pytest.mark.reconciliation
def test_no_unexplained_row_loss(con):
    """No staging model loses rows except orders deduplication (documented)."""
    for model, expected in STAGING_ROW_COUNTS.items():
        actual = con.execute(f"SELECT COUNT(*) FROM {model}").fetchone()[0]
        assert actual == expected, (
            f"{model}: unexpected row count {actual} (expected {expected})"
        )


@pytest.mark.reconciliation
def test_gmv_reconciliation_no_unexplained_loss(con):
    """Total GMV in staging equals source GMV minus extra-copy GMV (documented loss only)."""
    source_gmv = con.execute(
        "SELECT SUM(CAST(items_value_inr AS DOUBLE) + CAST(delivery_fee_inr AS DOUBLE) - CAST(discount_inr AS DOUBLE)) "
        "FROM read_csv_auto('Dataset/orders.csv', header=true)"
    ).fetchone()[0] or 0
    staged_gmv = con.execute("SELECT SUM(gmv) FROM stg_orders").fetchone()[0] or 0
    # Extra-copy GMV (delivered only) = 644,571 INR; all statuses = 682,460 INR
    expected_diff = 682460.0
    actual_diff = source_gmv - staged_gmv
    assert abs(actual_diff - expected_diff) < 1.0, (
        f"GMV difference {actual_diff:.2f} INR differs from expected {expected_diff:.2f} INR"
    )


@pytest.mark.reconciliation
def test_ad_spend_reconciled(con):
    """Total ad spend in staging equals source (no click deduplication or loss)."""
    source_spend = con.execute(
        "SELECT SUM(CAST(cost_inr AS DOUBLE)) FROM read_csv_auto('Dataset/ad_clicks.csv', header=true)"
    ).fetchone()[0] or 0
    staged_spend = con.execute("SELECT SUM(cost_inr) FROM stg_ad_clicks").fetchone()[0] or 0
    assert abs(source_spend - staged_spend) < 0.01, (
        f"Ad spend mismatch: source={source_spend:.2f}, staged={staged_spend:.2f}"
    )


@pytest.mark.reconciliation
def test_reconciliation_report_exists(tmp_path):
    """The pipeline writes a staging reconciliation CSV report."""
    # This test verifies the reconciliation artifact can be produced.
    # It is created by scripts/run_pipeline.py.
    import subprocess
    result = subprocess.run(
        [sys_executable(), "scripts/run_pipeline.py", "--db-path", str(tmp_path / "test.duckdb")],
        capture_output=True, text=True, cwd=str(REPO_ROOT),
    )
    assert result.returncode == 0, f"Pipeline failed: {result.stderr}"
    report = REPO_ROOT / "data" / "staging_reconciliation.csv"
    assert report.exists(), "staging_reconciliation.csv was not created"


def sys_executable():
    import sys
    return sys.executable
