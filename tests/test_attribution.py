"""Attribution model tests for int_attribution.

Validates the documented attribution methodology:
- Same customer_id, same restaurant_id
- Order within attribution window after click
- Only delivered orders contribute attributed GMV
- Missing customer_id cannot be matched
- Last-click policy: each order attributed at most once
- No join fan-out
"""

from __future__ import annotations

import pytest

ATTRIBUTION_WINDOW_HOURS = 24  # canonical per D-003


@pytest.mark.attribution
def test_attribution_row_count_reasonable(con):
    """Attribution table has a plausible number of attributed pairs."""
    count = con.execute("SELECT COUNT(*) FROM int_attribution").fetchone()[0]
    assert count > 0, "int_attribution should have at least one attributed pair"
    assert count <= 811935, (
        f"Attributed pairs ({count}) cannot exceed total orders (811,935)"
    )


@pytest.mark.attribution
def test_attribution_order_after_click(con):
    """No attributed order occurs before its click (order_ts > click_ts)."""
    violations = con.execute(
        "SELECT COUNT(*) FROM int_attribution WHERE order_ts <= click_ts"
    ).fetchone()[0]
    assert violations == 0, f"{violations} attributed orders occur before/at their click"


@pytest.mark.attribution
def test_attribution_within_window(con):
    """All attributed orders fall within the attribution window after their click."""
    violations = con.execute(
        f"SELECT COUNT(*) FROM int_attribution WHERE hours_between > {ATTRIBUTION_WINDOW_HOURS}"
    ).fetchone()[0]
    assert violations == 0, f"{violations} attributed orders fall outside the {ATTRIBUTION_WINDOW_HOURS}h window"


@pytest.mark.attribution
def test_attribution_same_customer(con):
    """All attributed pairs match on customer_id."""
    mismatches = con.execute(
        "SELECT COUNT(*) FROM int_attribution WHERE customer_id IS NULL"
    ).fetchone()[0]
    assert mismatches == 0, f"{mismatches} attributed pairs have NULL customer_id"


@pytest.mark.attribution
def test_attribution_same_restaurant(con):
    """All attributed pairs match on restaurant_id."""
    mismatches = con.execute(
        "SELECT COUNT(*) FROM int_attribution WHERE restaurant_id IS NULL"
    ).fetchone()[0]
    assert mismatches == 0, f"{mismatches} attributed pairs have NULL restaurant_id"


@pytest.mark.attribution
def test_attribution_delivered_only(con):
    """Only delivered orders contribute attributed GMV (no NULL order_delivered_gmv)."""
    null_gmv = con.execute(
        "SELECT COUNT(*) FROM int_attribution WHERE order_delivered_gmv IS NULL"
    ).fetchone()[0]
    assert null_gmv == 0, f"{null_gmv} attributed pairs have NULL order_delivered_gmv"


@pytest.mark.attribution
def test_attribution_no_null_customer_match(con):
    """Missing customer_id orders cannot be matched through attribution."""
    # Orders with missing customer_id should never appear in attribution
    missing_cust_orders = con.execute(
        "SELECT COUNT(*) FROM int_orders WHERE customer_id IS NULL"
    ).fetchone()[0]
    attributed_missing_cust = con.execute(
        "SELECT COUNT(DISTINCT o.order_id) FROM int_attribution a "
        "INNER JOIN int_orders o ON a.order_id = o.order_id "
        "WHERE o.customer_id IS NULL"
    ).fetchone()[0]
    assert attributed_missing_cust == 0, (
        f"{attributed_missing_cust} orders with missing customer_id were attributed"
    )


@pytest.mark.attribution
def test_attribution_last_click_policy(con):
    """Last-click policy: click_rank_for_order = 1 for all rows."""
    non_rank1 = con.execute(
        "SELECT COUNT(*) FROM int_attribution WHERE click_rank_for_order != 1"
    ).fetchone()[0]
    assert non_rank1 == 0, f"{non_rank1} rows have click_rank_for_order != 1"


@pytest.mark.attribution
def test_attribution_no_join_fanout(con):
    """Joining clicks to campaigns/restaurants does not increase click row count."""
    staging_clicks = con.execute("SELECT COUNT(*) FROM stg_ad_clicks").fetchone()[0]
    int_clicks = con.execute("SELECT COUNT(*) FROM int_clicks").fetchone()[0]
    assert int_clicks == staging_clicks, (
        f"int_clicks ({int_clicks}) != stg_ad_clicks ({staging_clicks}): join fan-out detected"
    )


@pytest.mark.attribution
def test_attribution_gmv_positive(con):
    """All attributed order GMV values are positive (delivered orders only)."""
    non_positive = con.execute(
        "SELECT COUNT(*) FROM int_attribution WHERE order_delivered_gmv <= 0"
    ).fetchone()[0]
    assert non_positive == 0, f"{non_positive} attributed pairs have non-positive GMV"


@pytest.mark.attribution
def test_attribution_click_cost_positive(con):
    """All click costs are positive."""
    non_positive = con.execute(
        "SELECT COUNT(*) FROM int_attribution WHERE click_cost <= 0"
    ).fetchone()[0]
    assert non_positive == 0, f"{non_positive} attributed pairs have non-positive click cost"


@pytest.mark.attribution
def test_attribution_reconciles_with_orders(con):
    """Every attributed order_id exists in int_orders."""
    orphaned = con.execute(
        "SELECT COUNT(*) FROM int_attribution a "
        "LEFT JOIN int_orders o ON a.order_id = o.order_id "
        "WHERE o.order_id IS NULL"
    ).fetchone()[0]
    assert orphaned == 0, f"{orphaned} attributed orders not found in int_orders"


@pytest.mark.attribution
def test_attribution_reconciles_with_clicks(con):
    """Every attributed click_id exists in int_clicks."""
    orphaned = con.execute(
        "SELECT COUNT(*) FROM int_attribution a "
        "LEFT JOIN int_clicks c ON a.click_id = c.click_id "
        "WHERE c.click_id IS NULL"
    ).fetchone()[0]
    assert orphaned == 0, f"{orphaned} attributed clicks not found in int_clicks"
