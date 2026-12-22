"""Automated tests for M1.3 analytical mart models.

Covers:
  - Model existence and expected schemas (all 4 dims, 4 facts, 2 marts)
  - Fact-table grain uniqueness
  - Dimension-key uniqueness
  - Referential integrity (fact -> dimension FKs, zero orphan keys)
  - Duplicate handling & source-to-model reconciliation
  - Missing customer_id preservation (400 raw -> 397 post-dedup, not imputed)
  - Pre-launch vs campaign-attributable clicks (including campaign_end_date boundary)
  - Date boundaries & project week numbers
  - Attribution-window parameterisation (1h, 6h, 24h, 48h)
  - Aggregation correctness / zero join fan-out across marts
  - Metric calculation formulas & division-by-zero protection
"""

from __future__ import annotations

import pytest


EXPECTED_MART_MODELS = [
    "dim_calendar",
    "dim_campaigns",
    "dim_cities",
    "dim_restaurants",
    "fct_ad_clicks",
    "fct_ad_impressions",
    "fct_orders",
    "fct_sessions",
    "mart_daily_metrics",
    "mart_incrementality",
]

EXPECTED_ROW_COUNTS = {
    "dim_cities": 9,
    "dim_restaurants": 1080,
    "dim_campaigns": 411,
    "dim_calendar": 1638,
    "fct_orders": 811935,
    "fct_ad_clicks": 804876,
    "fct_ad_impressions": 30821,
    "fct_sessions": 4920,
    "mart_daily_metrics": 1638,
    "mart_incrementality": 1080,
}

EXPECTED_GRAINS = {
    "dim_cities": ["city"],
    "dim_restaurants": ["restaurant_id"],
    "dim_campaigns": ["campaign_id"],
    "dim_calendar": ["city", "date"],
    "fct_orders": ["order_id"],
    "fct_ad_clicks": ["click_id"],
    "fct_ad_impressions": ["campaign_id", "date"],
    "fct_sessions": ["city", "date", "platform", "app_version"],
    "mart_daily_metrics": ["city", "date"],
    "mart_incrementality": ["restaurant_id"],
}


def _table_columns(con, table: str) -> set[str]:
    return {
        row[0]
        for row in con.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name=?",
            [table],
        ).fetchall()
    }


# ---------------------------------------------------------------------------
# 1. Existence & row count reconciliation
# ---------------------------------------------------------------------------


@pytest.mark.mart
def test_all_ten_mart_models_created(con):
    created = sorted(
        row[0]
        for row in con.execute(
            """
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'main'
              AND (table_name LIKE 'dim_%'
                   OR table_name LIKE 'fct_%'
                   OR table_name LIKE 'mart_%')
            """
        ).fetchall()
    )
    assert created == sorted(EXPECTED_MART_MODELS), f"Expected {EXPECTED_MART_MODELS}, got {created}"


@pytest.mark.mart
@pytest.mark.parametrize("model,expected_rows", sorted(EXPECTED_ROW_COUNTS.items()))
def test_mart_row_counts_reconcile(con, model, expected_rows):
    actual = con.execute(f"SELECT COUNT(*) FROM {model}").fetchone()[0]
    assert actual == expected_rows, f"{model}: expected {expected_rows}, got {actual}"


# ---------------------------------------------------------------------------
# 2. Grain / PK uniqueness (facts, dimensions, marts)
# ---------------------------------------------------------------------------


@pytest.mark.mart
@pytest.mark.parametrize("model,grain_cols", sorted(EXPECTED_GRAINS.items()))
def test_mart_grain_uniqueness(con, model, grain_cols):
    cols_expr = ", ".join(grain_cols)
    total = con.execute(f"SELECT COUNT(*) FROM {model}").fetchone()[0]
    distinct = con.execute(
        f"SELECT COUNT(DISTINCT ({cols_expr})) FROM {model}"
    ).fetchone()[0]
    assert total == distinct, f"{model}: {total} rows but {distinct} distinct keys on ({cols_expr})"


@pytest.mark.dimension
@pytest.mark.parametrize("model,pk_cols", [
    ("dim_cities", ["city"]),
    ("dim_restaurants", ["restaurant_id"]),
    ("dim_campaigns", ["campaign_id"]),
    ("dim_calendar", ["city", "date"]),
])
def test_dimension_primary_keys_not_null(con, model, pk_cols):
    for col in pk_cols:
        nulls = con.execute(f"SELECT COUNT(*) FROM {model} WHERE {col} IS NULL").fetchone()[0]
        assert nulls == 0, f"{model}.{col} has {nulls} NULL values"


# ---------------------------------------------------------------------------
# 3. Referential integrity (fact -> dimension)
# ---------------------------------------------------------------------------


@pytest.mark.fact
@pytest.mark.parametrize(
    "child,child_col,parent,parent_col",
    [
        ("fct_orders", "restaurant_id", "dim_restaurants", "restaurant_id"),
        ("fct_orders", "city_standardized", "dim_cities", "city"),
        ("fct_ad_clicks", "restaurant_id", "dim_restaurants", "restaurant_id"),
        ("fct_ad_clicks", "campaign_id", "dim_campaigns", "campaign_id"),
        ("fct_ad_clicks", "restaurant_city", "dim_cities", "city"),
        ("fct_ad_impressions", "campaign_id", "dim_campaigns", "campaign_id"),
        ("fct_ad_impressions", "restaurant_id", "dim_restaurants", "restaurant_id"),
        ("fct_ad_impressions", "restaurant_city", "dim_cities", "city"),
        ("fct_sessions", "city", "dim_cities", "city"),
        ("dim_campaigns", "restaurant_id", "dim_restaurants", "restaurant_id"),
        ("dim_restaurants", "city", "dim_cities", "city"),
        ("dim_calendar", "city", "dim_cities", "city"),
    ],
)
def test_mart_referential_integrity(con, child, child_col, parent, parent_col):
    orphans = con.execute(
        f"""
        SELECT COUNT(*)
        FROM {child} c
        LEFT JOIN {parent} p ON c.{child_col} = p.{parent_col}
        WHERE c.{child_col} IS NOT NULL AND p.{parent_col} IS NULL
        """
    ).fetchone()[0]
    assert orphans == 0, f"{child}.{child_col} -> {parent}.{parent_col}: {orphans} orphan rows"


@pytest.mark.fact
def test_dim_cities_rollout_groups_and_dates(con):
    rows = dict(
        con.execute("SELECT city, (city_group, boost_launch_date) FROM dim_cities").fetchall()
    )
    assert len(rows) == 9
    for city in ("Bengaluru", "Hyderabad", "Pune", "Chennai"):
        grp, dt = rows[city]
        assert grp == 1
        assert str(dt) == "2026-06-01"
    for city in ("Ahmedabad", "Delhi", "Jaipur", "Kolkata", "Mumbai"):
        grp, dt = rows[city]
        assert grp == 2
        assert str(dt) == "2026-07-27"


# ---------------------------------------------------------------------------
# 4. Duplicate handling & missing customer_id preservation
# ---------------------------------------------------------------------------


@pytest.mark.fact
def test_fct_orders_dedup_matches_audit(con):
    stg_count = con.execute("SELECT COUNT(*) FROM stg_orders").fetchone()[0]
    fct_count = con.execute("SELECT COUNT(*) FROM fct_orders").fetchone()[0]
    assert fct_count == stg_count == 811935
    distinct_ids = con.execute("SELECT COUNT(DISTINCT order_id) FROM fct_orders").fetchone()[0]
    assert distinct_ids == 811935


@pytest.mark.fact
def test_fct_orders_missing_customer_id_preserved(con):
    total_null, delivered_null, null_gmv = con.execute(
        """
        SELECT
            COUNT(*),
            COUNT(*) FILTER (WHERE status = 'delivered'),
            ROUND(SUM(delivered_gmv), 2)
        FROM fct_orders
        WHERE customer_id IS NULL
        """
    ).fetchone()
    # 400 in raw CSV - 3 superseded near-duplicate NULL copies = 397 retained
    assert total_null == 397
    assert delivered_null == 382
    assert null_gmv == pytest.approx(214164.0, abs=0.01)


# ---------------------------------------------------------------------------
# 5. Pre-launch vs campaign-attributable clicks & end-date boundary
# ---------------------------------------------------------------------------


@pytest.mark.fact
def test_fct_ad_clicks_pre_launch_and_end_date_boundary(con):
    total, pre_launch, before_start, in_flight, on_end_date = con.execute(
        """
        SELECT
            COUNT(*),
            COUNT(*) FILTER (WHERE is_pre_launch),
            COUNT(*) FILTER (WHERE is_before_campaign_start),
            COUNT(*) FILTER (WHERE is_campaign_attributable),
            COUNT(*) FILTER (WHERE click_date = campaign_end_date)
        FROM fct_ad_clicks
        """
    ).fetchone()
    assert total == 804876
    assert pre_launch == 36
    assert before_start == 368
    assert on_end_date == 10896
    # All non-before-start clicks must be campaign_attributable (none after end_date)
    assert in_flight == total - before_start == 804508


@pytest.mark.fact
def test_fct_ad_clicks_pre_launch_mutually_exclusive_with_attributable(con):
    overlap = con.execute(
        """
        SELECT COUNT(*)
        FROM fct_ad_clicks
        WHERE is_pre_launch AND is_campaign_attributable
        """
    ).fetchone()[0]
    assert overlap == 0


@pytest.mark.fact
def test_pre_launch_spend_exact(con):
    pre_spend = con.execute(
        "SELECT ROUND(SUM(cost_inr), 2) FROM fct_ad_clicks WHERE is_pre_launch"
    ).fetchone()[0]
    assert pre_spend == pytest.approx(337.97, abs=0.01)


# ---------------------------------------------------------------------------
# 6. Date boundaries & week numbering in fct_orders
# ---------------------------------------------------------------------------


@pytest.mark.fact
def test_fct_orders_date_boundaries_and_weeks(con):
    min_d, max_d, null_weeks = con.execute(
        """
        SELECT MIN(order_date), MAX(order_date), COUNT(*) FILTER (WHERE project_week_number IS NULL)
        FROM fct_orders
        """
    ).fetchone()
    assert str(min_d) == "2026-04-06"
    assert str(max_d) == "2026-10-04"
    assert null_weeks == 0

    w21_min, w21_max = con.execute(
        "SELECT MIN(order_date), MAX(order_date) FROM fct_orders WHERE project_week_number = 21"
    ).fetchone()
    assert str(w21_min) == "2026-08-24"
    assert str(w21_max) == "2026-08-30"


# ---------------------------------------------------------------------------
# 7. Attribution-window parameterisation (1h, 6h, 24h, 48h)
# ---------------------------------------------------------------------------


@pytest.mark.attribution
def test_attribution_window_parameterisation_monotonic(con):
    counts = {}
    gmvs = {}
    for w in (1, 6, 24, 48):
        n, g = con.execute(
            f"""
            WITH pairs AS (
                SELECT
                    o.order_id,
                    o.delivered_gmv,
                    ROW_NUMBER() OVER (PARTITION BY o.order_id ORDER BY c.click_ts DESC) AS rn
                FROM int_clicks c
                INNER JOIN int_orders o
                    ON c.customer_id = o.customer_id
                   AND c.restaurant_id = o.restaurant_id
                   AND o.order_ts > c.click_ts
                   AND o.order_ts <= c.click_ts + {w} * INTERVAL 1 HOUR
                WHERE c.customer_id IS NOT NULL
                  AND o.status = 'delivered'
            )
            SELECT COUNT(*), COALESCE(SUM(delivered_gmv), 0.0)
            FROM pairs
            WHERE rn = 1
            """
        ).fetchone()
        counts[w] = n
        gmvs[w] = g

    assert counts[1] < counts[6] < counts[24] < counts[48]
    assert gmvs[1] < gmvs[6] < gmvs[24] < gmvs[48]

    int_attr_count, int_attr_gmv = con.execute(
        "SELECT COUNT(*), SUM(order_delivered_gmv) FROM int_attribution"
    ).fetchone()
    assert counts[24] == int_attr_count
    assert gmvs[24] == pytest.approx(int_attr_gmv, abs=0.01)


# ---------------------------------------------------------------------------
# 8. Aggregation correctness & zero join fan-out in marts
# ---------------------------------------------------------------------------


@pytest.mark.mart
def test_mart_daily_metrics_reconciles_to_facts(con):
    expected_cols = {
        "city", "date", "rain_mm", "is_festival", "festival_name",
        "sessions", "total_orders", "delivered_orders", "cancelled_orders",
        "payment_failed_orders", "gmv", "aov", "cancellation_rate",
        "payment_failure_rate", "clicks", "pre_launch_clicks",
        "campaign_attributable_clicks", "ad_spend", "attributable_ad_spend",
        "impressions", "viewable_impressions", "ctr", "cpc",
        "attributed_orders", "attributed_gmv",
        "campaign_attributed_orders", "campaign_attributed_gmv",
        "conversion_rate", "attributed_roas",
    }
    assert expected_cols.issubset(_table_columns(con, "mart_daily_metrics"))

    m = con.execute(
        """
        SELECT
            SUM(sessions),
            SUM(total_orders),
            SUM(delivered_orders),
            ROUND(SUM(gmv), 2),
            SUM(clicks),
            SUM(pre_launch_clicks),
            SUM(campaign_attributable_clicks),
            ROUND(SUM(ad_spend), 2),
            SUM(impressions),
            SUM(viewable_impressions),
            SUM(attributed_orders),
            ROUND(SUM(attributed_gmv), 2)
        FROM mart_daily_metrics
        """
    ).fetchone()

    f_sessions = con.execute("SELECT SUM(sessions) FROM fct_sessions").fetchone()[0]
    f_orders, f_deliv, f_gmv = con.execute(
        "SELECT COUNT(*), COUNT(*) FILTER (WHERE status='delivered'), ROUND(SUM(delivered_gmv), 2) FROM fct_orders"
    ).fetchone()
    f_clicks, f_pre, f_attr_c, f_spend = con.execute(
        """
        SELECT
            COUNT(*),
            COUNT(*) FILTER (WHERE is_pre_launch),
            COUNT(*) FILTER (WHERE is_campaign_attributable),
            ROUND(SUM(cost_inr), 2)
        FROM fct_ad_clicks
        """
    ).fetchone()
    f_imp, f_vimp = con.execute(
        "SELECT SUM(impressions), SUM(viewable_impressions) FROM fct_ad_impressions"
    ).fetchone()
    a_orders, a_gmv = con.execute(
        "SELECT COUNT(*), ROUND(SUM(order_delivered_gmv), 2) FROM int_attribution"
    ).fetchone()

    assert m[0] == f_sessions
    assert m[1] == f_orders
    assert m[2] == f_deliv
    assert m[3] == pytest.approx(f_gmv, abs=0.01)
    assert m[4] == f_clicks
    assert m[5] == f_pre
    assert m[6] == f_attr_c
    assert m[7] == pytest.approx(f_spend, abs=0.01)
    assert m[8] == f_imp
    assert m[9] == f_vimp
    assert m[10] == a_orders
    assert m[11] == pytest.approx(a_gmv, abs=0.01)


@pytest.mark.mart
def test_mart_daily_metrics_ratio_formulas_and_zero_division(con):
    bad = con.execute(
        """
        SELECT COUNT(*)
        FROM mart_daily_metrics
        WHERE (impressions IS NULL OR impressions = 0) AND ctr IS NOT NULL
           OR (clicks IS NULL OR clicks = 0) AND (cpc IS NOT NULL OR conversion_rate IS NOT NULL)
           OR (ad_spend IS NULL OR ad_spend = 0) AND attributed_roas IS NOT NULL
           OR (delivered_orders IS NULL OR delivered_orders = 0) AND aov IS NOT NULL
           OR (total_orders IS NULL OR total_orders = 0) AND (cancellation_rate IS NOT NULL OR payment_failure_rate IS NOT NULL)
        """
    ).fetchone()[0]
    assert bad == 0

    mismatches = con.execute(
        """
        SELECT COUNT(*)
        FROM mart_daily_metrics
        WHERE (ctr IS NOT NULL AND ABS(ctr - CAST(clicks AS DOUBLE) / impressions) > 1e-9)
           OR (cpc IS NOT NULL AND ABS(cpc - CAST(ad_spend AS DOUBLE) / clicks) > 1e-9)
           OR (aov IS NOT NULL AND ABS(aov - CAST(gmv AS DOUBLE) / delivered_orders) > 1e-9)
           OR (cancellation_rate IS NOT NULL AND ABS(cancellation_rate - CAST(cancelled_orders AS DOUBLE) / total_orders) > 1e-9)
           OR (payment_failure_rate IS NOT NULL AND ABS(payment_failure_rate - CAST(payment_failed_orders AS DOUBLE) / total_orders) > 1e-9)
        """
    ).fetchone()[0]
    assert mismatches == 0


@pytest.mark.mart
def test_mart_incrementality_reconciles_to_facts(con):
    treated, control, total_orders, pre_plus_post_orders, total_gmv, total_clicks, total_spend, attr_orders, attr_gmv = con.execute(
        """
        SELECT
            COUNT(*) FILTER (WHERE is_treated),
            COUNT(*) FILTER (WHERE NOT is_treated),
            SUM(total_orders),
            SUM(pre_orders + post_orders),
            ROUND(SUM(pre_gmv + post_gmv), 2),
            SUM(total_clicks),
            ROUND(SUM(pre_spend + post_spend), 2),
            SUM(attributed_orders),
            ROUND(SUM(attributed_gmv), 2)
        FROM mart_incrementality
        """
    ).fetchone()

    assert treated == 411
    assert control == 669
    assert treated + control == 1080
    assert total_orders == 811935
    assert pre_plus_post_orders == total_orders

    f_gmv = con.execute("SELECT ROUND(SUM(delivered_gmv), 2) FROM fct_orders").fetchone()[0]
    f_clicks, f_spend = con.execute(
        "SELECT COUNT(*), ROUND(SUM(cost_inr), 2) FROM fct_ad_clicks"
    ).fetchone()
    a_orders, a_gmv = con.execute(
        "SELECT COUNT(*), ROUND(SUM(order_delivered_gmv), 2) FROM int_attribution"
    ).fetchone()

    assert total_gmv == pytest.approx(f_gmv, abs=0.01)
    assert total_clicks == f_clicks
    assert total_spend == pytest.approx(f_spend, abs=0.01)
    assert attr_orders == a_orders
    assert attr_gmv == pytest.approx(a_gmv, abs=0.01)


@pytest.mark.mart
def test_mart_incrementality_one_campaign_per_treated_restaurant(con):
    multi = con.execute(
        "SELECT COUNT(*) FROM (SELECT restaurant_id FROM dim_campaigns GROUP BY 1 HAVING COUNT(*) > 1)"
    ).fetchone()[0]
    assert multi == 0
