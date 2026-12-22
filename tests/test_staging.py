"""Structural tests for the staging models.

Covers: model existence, expected columns, data types, and grain constraints.
"""

from __future__ import annotations

import pytest


# ---------------------------------------------------------------------------
# Expected schema per staging model: {column_name: expected_duckdb_type}
# ---------------------------------------------------------------------------
EXPECTED_SCHEMAS = {
    "stg_orders": {
        "order_id": "VARCHAR",
        "restaurant_id": "VARCHAR",
        "customer_id": "VARCHAR",
        "city": "VARCHAR",
        "city_standardized": "VARCHAR",
        "order_ts": "TIMESTAMP",
        "platform": "VARCHAR",
        "app_version": "VARCHAR",
        "payment_method": "VARCHAR",
        "items_value_inr": "DOUBLE",
        "delivery_fee_inr": "DOUBLE",
        "discount_inr": "DOUBLE",
        "status": "VARCHAR",
        "gmv": "DOUBLE",
    },
    "stg_ad_clicks": {
        "click_id": "VARCHAR",
        "restaurant_id": "VARCHAR",
        "customer_id": "VARCHAR",
        "click_ts": "TIMESTAMP",
        "campaign_id": "VARCHAR",
        "cost_inr": "DOUBLE",
        "platform": "VARCHAR",
    },
    "stg_ad_impressions": {
        "campaign_id": "VARCHAR",
        "date": "DATE",
        "impressions": "INTEGER",
        "viewable_impressions": "INTEGER",
    },
    "stg_campaigns": {
        "campaign_id": "VARCHAR",
        "restaurant_id": "VARCHAR",
        "start_date": "DATE",
        "end_date": "DATE",
        "cpc_bid_inr": "DOUBLE",
        "daily_budget_inr": "DOUBLE",
        "objective": "VARCHAR",
    },
    "stg_restaurants": {
        "restaurant_id": "VARCHAR",
        "name": "VARCHAR",
        "city": "VARCHAR",
        "cuisine": "VARCHAR",
        "rating": "DOUBLE",
        "avg_item_price": "DOUBLE",
        "onboarded_at": "DATE",
    },
    "stg_sessions": {
        "city": "VARCHAR",
        "date": "DATE",
        "platform": "VARCHAR",
        "app_version": "VARCHAR",
        "sessions": "INTEGER",
    },
    "stg_calendar": {
        "date": "DATE",
        "city": "VARCHAR",
        "rain_mm": "DOUBLE",
        "is_festival": "BOOLEAN",
        "festival_name": "VARCHAR",
    },
}

# Expected grains (primary key columns that must be unique)
EXPECTED_GRAINS = {
    "stg_orders": ["order_id"],
    "stg_ad_clicks": ["click_id"],
    "stg_ad_impressions": ["campaign_id", "date"],
    "stg_campaigns": ["campaign_id"],
    "stg_restaurants": ["restaurant_id"],
    "stg_sessions": ["city", "date", "platform", "app_version"],
    "stg_calendar": ["date", "city"],
}

ALL_MODELS = sorted(EXPECTED_SCHEMAS.keys())


def _table_columns(con, table: str) -> dict:
    """Return {column_name: data_type} for a table."""
    rows = con.execute(f"SELECT column_name, data_type FROM information_schema.columns WHERE table_name='{table}'").fetchall()
    return {name: dtype for name, dtype in rows}


@pytest.mark.structural
@pytest.mark.parametrize("model", ALL_MODELS)
def test_staging_model_exists(con, model):
    """Every staging model is created as a table."""
    exists = con.execute(
        "SELECT COUNT(*) FROM information_schema.tables WHERE table_name=?",
        [model],
    ).fetchone()[0]
    assert exists == 1, f"Staging model {model} was not created"


@pytest.mark.structural
@pytest.mark.parametrize("model", ALL_MODELS)
def test_staging_model_has_expected_columns(con, model):
    """Staging model has all expected columns with no missing columns."""
    actual = _table_columns(con, model)
    expected = EXPECTED_SCHEMAS[model]
    for col in expected:
        assert col in actual, f"Column {col} missing from {model}"


@pytest.mark.structural
@pytest.mark.parametrize("model", ALL_MODELS)
def test_staging_model_column_types(con, model):
    """Staging model columns have expected data types."""
    actual = _table_columns(con, model)
    expected = EXPECTED_SCHEMAS[model]
    for col, exp_type in expected.items():
        assert col in actual, f"Column {col} missing from {model}"
        actual_type = actual[col].upper()
        assert actual_type == exp_type.upper(), (
            f"{model}.{col}: expected {exp_type}, got {actual_type}"
        )


@pytest.mark.structural
@pytest.mark.parametrize("model", ALL_MODELS)
def test_staging_model_grain_uniqueness(con, model):
    """Grain columns are unique (primary key constraint respected)."""
    grain_cols = EXPECTED_GRAINS[model]
    cols_sql = ", ".join(grain_cols)
    total = con.execute(f"SELECT COUNT(*) FROM {model}").fetchone()[0]
    distinct = con.execute(f"SELECT COUNT(DISTINCT ({cols_sql})) FROM {model}").fetchone()[0]
    assert total == distinct, (
        f"{model}: grain violation — {total} rows but {distinct} distinct grain keys"
    )


@pytest.mark.structural
def test_all_seven_models_created(con):
    """All seven staging models exist (audit table is ancillary, not a model)."""
    created = sorted(
        row[0]
        for row in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='main' AND table_name LIKE 'stg_%' AND table_name != 'stg_orders_duplicate_audit'"
        ).fetchall()
    )
    expected = sorted(ALL_MODELS)
    assert created == expected, f"Expected {expected}, got {created}"
