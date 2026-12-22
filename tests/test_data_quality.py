"""Data-quality tests for the staging models.

Covers the four investigations from the data-quality report:
  A. Duplicate order IDs (exact + near-duplicates)
  B. City-name standardization
  C. Missing customer IDs
  D. Missing festival names
"""

from __future__ import annotations

import pytest

NEAR_DUPLICATE_ORDER_IDS = ["O0008197", "O0088332", "O0258968", "O0657796", "O0727467"]

CITY_ALIAS_MAP = {
    "Bombay": "Mumbai",
    "New Delhi": "Delhi",
    "Calcutta": "Kolkata",
    "Bangalore": "Bengaluru",
}

CANONICAL_CITIES = {
    "Mumbai", "Delhi", "Kolkata", "Bengaluru", "Ahmedabad", "Pune",
    "Chennai", "Hyderabad", "Jaipur",
}

VALID_STATUSES = {"delivered", "cancelled", "payment_failed"}


@pytest.mark.data_quality
def test_orders_row_count_after_dedup(con):
    """Staging orders has 811,935 rows (813,135 source − 1,200 extra copies)."""
    count = con.execute("SELECT COUNT(*) FROM stg_orders").fetchone()[0]
    assert count == 811935, f"Expected 811,935 staged orders, got {count}"


@pytest.mark.data_quality
def test_no_duplicate_order_ids_in_staging(con):
    """No duplicate order_id remains in stg_orders (grain is order_id)."""
    dups = con.execute(
        "SELECT COUNT(*) FROM (SELECT order_id FROM stg_orders GROUP BY order_id HAVING COUNT(*) > 1)"
    ).fetchone()[0]
    assert dups == 0, f"{dups} duplicate order_ids remain in stg_orders"


@pytest.mark.data_quality
def test_near_duplicates_resolved(con):
    """The 5 near-duplicate order IDs each appear exactly once in staging."""
    for oid in NEAR_DUPLICATE_ORDER_IDS:
        n = con.execute(
            "SELECT COUNT(*) FROM stg_orders WHERE order_id = ?", [oid]
        ).fetchone()[0]
        assert n == 1, f"Near-duplicate {oid} appears {n} times (expected 1)"


@pytest.mark.data_quality
def test_near_duplicates_logged_in_audit(con):
    """All 5 near-duplicate order IDs are logged in the audit table."""
    audit_ids = con.execute(
        "SELECT order_id FROM stg_orders_duplicate_audit ORDER BY order_id"
    ).fetchall()
    audit_ids = [row[0] for row in audit_ids]
    assert set(audit_ids) == set(NEAR_DUPLICATE_ORDER_IDS), (
        f"Audit table contains {audit_ids}, expected {NEAR_DUPLICATE_ORDER_IDS}"
    )


@pytest.mark.data_quality
def test_near_duplicates_audit_retained_flag(con):
    """Audit table explicitly flags exactly one retained copy per near-duplicate ID."""
    retained = con.execute(
        "SELECT order_id, COUNT(*) AS n_retained FROM stg_orders_duplicate_audit "
        "WHERE retained_in_stg_orders = TRUE GROUP BY order_id ORDER BY order_id"
    ).fetchall()
    retained_ids = {row[0] for row in retained}
    assert retained_ids == set(NEAR_DUPLICATE_ORDER_IDS), (
        f"Retained IDs {retained_ids} != expected {set(NEAR_DUPLICATE_ORDER_IDS)}"
    )
    for row in retained:
        assert row[1] == 1, (
            f"Near-duplicate {row[0]} has {row[1]} retained rows (expected exactly 1)"
        )

    excluded = con.execute(
        "SELECT order_id, COUNT(*) AS n_excluded FROM stg_orders_duplicate_audit "
        "WHERE retained_in_stg_orders = FALSE GROUP BY order_id ORDER BY order_id"
    ).fetchall()
    excluded_ids = {row[0] for row in excluded}
    assert excluded_ids == set(NEAR_DUPLICATE_ORDER_IDS), (
        f"Excluded IDs {excluded_ids} != expected {set(NEAR_DUPLICATE_ORDER_IDS)}"
    )
    for row in excluded:
        assert row[1] == 1, (
            f"Near-duplicate {row[0]} has {row[1]} excluded rows (expected exactly 1)"
        )


@pytest.mark.data_quality
def test_city_mapping_applied(con):
    """All 4 city aliases are normalized to canonical cities in city_standardized."""
    for alias, canonical in CITY_ALIAS_MAP.items():
        # Original alias must still exist in `city`
        orig_count = con.execute(
            "SELECT COUNT(*) FROM stg_orders WHERE city = ?", [alias]
        ).fetchone()[0]
        assert orig_count > 0, f"Original alias '{alias}' not preserved in city column"

        # All alias records map to canonical city
        mapped_cities = con.execute(
            "SELECT DISTINCT city_standardized FROM stg_orders WHERE city = ?", [alias]
        ).fetchall()
        mapped = {row[0] for row in mapped_cities}
        assert mapped == {canonical}, (
            f"Alias '{alias}' maps to {mapped}, expected {{'{canonical}'}}"
        )


@pytest.mark.data_quality
def test_original_city_preserved(con):
    """Original `city` field is preserved alongside `city_standardized`."""
    both = con.execute(
        "SELECT COUNT(*) FROM stg_orders WHERE city IS NOT NULL AND city_standardized IS NOT NULL"
    ).fetchone()[0]
    total = con.execute("SELECT COUNT(*) FROM stg_orders").fetchone()[0]
    assert both == total, "Some rows missing either city or city_standardized"


@pytest.mark.data_quality
def test_city_standardized_only_contains_canonical(con):
    """city_standardized contains only the 9 canonical cities."""
    cities = con.execute(
        "SELECT DISTINCT city_standardized FROM stg_orders"
    ).fetchall()
    actual = {row[0] for row in cities}
    assert actual == CANONICAL_CITIES, f"Unexpected canonical cities: {actual - CANONICAL_CITIES}"


@pytest.mark.data_quality
def test_city_records_count_preserved(con):
    """Total order records unchanged by standardization (813,135 source rows → 811,935 after dedup)."""
    count = con.execute("SELECT COUNT(*) FROM stg_orders").fetchone()[0]
    assert count == 811935


@pytest.mark.data_quality
def test_missing_customer_ids_retained(con):
    """397 orders with missing customer_id are retained (not imputed or dropped).

    Source has 400 missing customer_id. After deterministic dedup that prefers
    the copy WITH customer_id for the 3 near-duplicate IDs (O0258968, O0657796,
    O0727467), 3 missing-customer rows are superseded by complete copies,
    leaving 397 missing customer_id values in staging.
    """
    missing = con.execute(
        "SELECT COUNT(*) FROM stg_orders WHERE customer_id IS NULL"
    ).fetchone()[0]
    assert missing == 397, f"Expected 397 missing customer_id, got {missing}"


@pytest.mark.data_quality
def test_no_customer_id_imputation(con):
    """Missing customer_id values remain NULL (no imputation)."""
    nulls = con.execute(
        "SELECT COUNT(*) FROM stg_orders WHERE customer_id IS NULL OR customer_id = ''"
    ).fetchone()[0]
    assert nulls == 397


@pytest.mark.data_quality
def test_missing_customer_id_gmv_retained(con):
    """Missing-customer orders still contribute to GMV aggregate (0.0488% of total)."""
    total_gmv = con.execute("SELECT SUM(gmv) FROM stg_orders").fetchone()[0] or 0
    missing_gmv = con.execute(
        "SELECT SUM(gmv) FROM stg_orders WHERE customer_id IS NULL"
    ).fetchone()[0] or 0
    share = missing_gmv / total_gmv if total_gmv else 0
    assert abs(share - 0.000488) < 0.0001, (
        f"Missing-customer GMV share {share:.6f} differs from expected ~0.000488"
    )


@pytest.mark.data_quality
def test_order_status_values_valid(con):
    """All order status values are in the allowed set."""
    invalid = con.execute(
        "SELECT COUNT(*) FROM stg_orders WHERE status NOT IN ('delivered', 'cancelled', 'payment_failed')"
    ).fetchone()[0]
    assert invalid == 0, f"{invalid} orders have invalid status values"


@pytest.mark.data_quality
def test_numeric_fields_valid(con):
    """Numeric order fields contain no NULLs or negative item values."""
    null_items = con.execute(
        "SELECT COUNT(*) FROM stg_orders WHERE items_value_inr IS NULL"
    ).fetchone()[0]
    assert null_items == 0, f"{null_items} orders have NULL items_value_inr"

    neg_items = con.execute(
        "SELECT COUNT(*) FROM stg_orders WHERE items_value_inr < 0"
    ).fetchone()[0]
    assert neg_items == 0, f"{neg_items} orders have negative items_value_inr"


@pytest.mark.data_quality
def test_festival_is_festival_consistency(con):
    """is_festival perfectly predicts festival_name presence (structural missingness)."""
    # Festival days all have a name
    fest_no_name = con.execute(
        "SELECT COUNT(*) FROM stg_calendar WHERE is_festival = TRUE AND festival_name IS NULL"
    ).fetchone()[0]
    assert fest_no_name == 0, f"{fest_no_name} festival days missing festival_name"

    # Non-festival days all have NULL name
    nonfest_with_name = con.execute(
        "SELECT COUNT(*) FROM stg_calendar WHERE is_festival = FALSE AND festival_name IS NOT NULL"
    ).fetchone()[0]
    assert nonfest_with_name == 0, (
        f"{nonfest_with_name} non-festival days unexpectedly have festival_name"
    )


@pytest.mark.data_quality
def test_festival_days_count(con):
    """Calendar has exactly 20 festival days."""
    fest_days = con.execute(
        "SELECT COUNT(*) FROM stg_calendar WHERE is_festival = TRUE"
    ).fetchone()[0]
    assert fest_days == 20, f"Expected 20 festival days, got {fest_days}"


@pytest.mark.data_quality
def test_festival_name_not_imputed(con):
    """festival_name remains NULL on non-festival days (not imputed)."""
    total = con.execute("SELECT COUNT(*) FROM stg_calendar").fetchone()[0]
    named = con.execute(
        "SELECT COUNT(*) FROM stg_calendar WHERE festival_name IS NOT NULL"
    ).fetchone()[0]
    assert named == 20, f"Expected 20 rows with festival_name, got {named}"
    assert total - named == 1618, f"Expected 1618 rows without festival_name, got {total - named}"
