"""Structural tests for the intermediate models.

Covers: model existence, expected columns, data types, and grain constraints.
"""

from __future__ import annotations

import pytest


# ---------------------------------------------------------------------------
# Expected schema per intermediate model: {column_name: expected_duckdb_type}
# ---------------------------------------------------------------------------
EXPECTED_SCHEMAS = {
    "int_orders": {
        "order_id": "VARCHAR",
        "restaurant_id": "VARCHAR",
        "customer_id": "VARCHAR",
        "city": "VARCHAR",
        "city_standardized": "VARCHAR",
        "order_ts": "TIMESTAMP",
        "order_date": "DATE",
        "platform": "VARCHAR",
        "app_version": "VARCHAR",
        "payment_method": "VARCHAR",
        "items_value_inr": "DOUBLE",
        "delivery_fee_inr": "DOUBLE",
        "discount_inr": "DOUBLE",
        "status": "VARCHAR",
        "gmv": "DOUBLE",
        "delivered_gmv": "DOUBLE",
    },
    "int_clicks": {
        "click_id": "VARCHAR",
        "restaurant_id": "VARCHAR",
        "customer_id": "VARCHAR",
        "click_ts": "TIMESTAMP",
        "click_date": "DATE",
        "campaign_id": "VARCHAR",
        "campaign_start_date": "DATE",
        "campaign_end_date": "DATE",
        "campaign_objective": "VARCHAR",
        "cost_inr": "DOUBLE",
        "platform": "VARCHAR",
        "restaurant_city": "VARCHAR",
        "restaurant_cuisine": "VARCHAR",
    },
    "int_dates": {
        "date": "DATE",
        "year": "BIGINT",
        "month": "BIGINT",
        "quarter": "BIGINT",
        "day": "BIGINT",
        "weekday_number": "BIGINT",
        "weekday_name": "VARCHAR",
        "week_start": "DATE",
        "week_end": "DATE",
        "project_week_number": "INTEGER",
        "is_festival": "BOOLEAN",
        "festival_names": "VARCHAR",
    },
    "int_attribution": {
        "click_id": "VARCHAR",
        "order_id": "VARCHAR",
        "click_ts": "TIMESTAMP",
        "order_ts": "TIMESTAMP",
        "click_cost": "DOUBLE",
        "order_delivered_gmv": "DOUBLE",
        "customer_id": "VARCHAR",
        "restaurant_id": "VARCHAR",
        "hours_between": "DOUBLE",
        "click_rank_for_order": "BIGINT",
    },
}

# Expected grains (primary key columns that must be unique)
EXPECTED_GRAINS = {
    "int_orders": ["order_id"],
    "int_clicks": ["click_id"],
    "int_dates": ["date"],
    # int_attribution grain: one row per attributed click→order pair;
    # order_id is unique (last-click policy), click_id may repeat
}

INTERMEDIATE_MODELS = sorted(EXPECTED_SCHEMAS.keys())


def _table_columns(con, table: str) -> dict:
    """Return {column_name: data_type} for a table."""
    rows = con.execute(
        f"SELECT column_name, data_type FROM information_schema.columns WHERE table_name='{table}'"
    ).fetchall()
    return {name: dtype for name, dtype in rows}


@pytest.mark.intermediate
@pytest.mark.parametrize("model", INTERMEDIATE_MODELS)
def test_intermediate_model_exists(con, model):
    """Every intermediate model is created as a table."""
    exists = con.execute(
        "SELECT COUNT(*) FROM information_schema.tables WHERE table_name=?",
        [model],
    ).fetchone()[0]
    assert exists == 1, f"Intermediate model {model} was not created"


@pytest.mark.intermediate
@pytest.mark.parametrize("model", INTERMEDIATE_MODELS)
def test_intermediate_model_has_expected_columns(con, model):
    """Intermediate model has all expected columns."""
    actual = _table_columns(con, model)
    expected = EXPECTED_SCHEMAS[model]
    for col in expected:
        assert col in actual, f"Column {col} missing from {model}"


@pytest.mark.intermediate
@pytest.mark.parametrize("model", INTERMEDIATE_MODELS)
def test_intermediate_model_column_types(con, model):
    """Intermediate model columns have expected data types."""
    actual = _table_columns(con, model)
    expected = EXPECTED_SCHEMAS[model]
    for col, exp_type in expected.items():
        assert col in actual, f"Column {col} missing from {model}"
        actual_type = actual[col].upper()
        assert actual_type == exp_type.upper(), (
            f"{model}.{col}: expected {exp_type}, got {actual_type}"
        )


@pytest.mark.intermediate
@pytest.mark.parametrize("model", ["int_orders", "int_clicks", "int_dates"])
def test_intermediate_grain_uniqueness(con, model):
    """Grain columns are unique for single-table grain models."""
    grain_cols = EXPECTED_GRAINS[model]
    cols_sql = ", ".join(grain_cols)
    total = con.execute(f"SELECT COUNT(*) FROM {model}").fetchone()[0]
    distinct = con.execute(f"SELECT COUNT(DISTINCT ({cols_sql})) FROM {model}").fetchone()[0]
    assert total == distinct, (
        f"{model}: grain violation — {total} rows but {distinct} distinct grain keys"
    )


@pytest.mark.intermediate
def test_attribution_order_uniqueness(con):
    """int_attribution: each order attributed at most once (last-click policy)."""
    total = con.execute("SELECT COUNT(*) FROM int_attribution").fetchone()[0]
    distinct_orders = con.execute(
        "SELECT COUNT(DISTINCT order_id) FROM int_attribution"
    ).fetchone()[0]
    assert total == distinct_orders, (
        f"int_attribution: {total} rows but {distinct_orders} distinct orders "
        f"(order_id should be unique per last-click policy)"
    )


@pytest.mark.intermediate
def test_all_four_intermediate_models_created(con):
    """All four intermediate models exist."""
    created = sorted(
        row[0]
        for row in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='main' AND table_name LIKE 'int_%'"
        ).fetchall()
    )
    expected = sorted(INTERMEDIATE_MODELS)
    assert created == expected, f"Expected {expected}, got {created}"
