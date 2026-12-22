-- =============================================================================
-- Mart Fact: fct_orders
-- Source: int_orders (which builds on stg_orders / deduplicated orders.csv)
-- Grain: one row per order (order_id)
--
-- Purpose: Order fact table preserving all original source records (after
-- documented staging deduplication). No records are silently imputed or
-- discarded beyond the staging dedup recorded in stg_orders_duplicate_audit.
--
-- Data quality notes (carried forward from staging / M1.1-M1.2):
--   - 1,200 duplicate order_ids removed in staging (1,195 exact, 5 near-dup);
--     audit trail preserved in stg_orders_duplicate_audit (see D-006).
--   - 400 source orders missing customer_id (397 after dedup); retained, NOT
--     imputed. Cannot be matched in attribution (D-007); affects Q15 only.
--   - Original `city` (13 variants) preserved; `city_standardized` (9 canonical)
--     provided for cross-table joins (D-005).
--   - GMV = items_value_inr + delivery_fee_inr - discount_inr (D-001);
--     delivered_gmv isolates GMV of delivered orders only.
--
-- Transformations:
--   1. Pass-through of int_orders columns
--   2. Derive order_date from order_ts (re-exposed for mart joins)
--   3. Join int_dates to attach project_week_number (week 1 = 2026-04-06..2026-04-12)
--      — 1:1 join on order_date = date, no fan-out
-- =============================================================================

CREATE OR REPLACE TABLE fct_orders AS
SELECT
    o.order_id,
    o.restaurant_id,
    o.customer_id,
    o.city,
    o.city_standardized,
    o.order_ts,
    CAST(o.order_ts AS DATE) AS order_date,
    d.project_week_number,
    o.platform,
    o.app_version,
    o.payment_method,
    o.items_value_inr,
    o.delivery_fee_inr,
    o.discount_inr,
    o.status,
    o.gmv,
    o.delivered_gmv
FROM int_orders o
LEFT JOIN int_dates d
    ON CAST(o.order_ts AS DATE) = d.date;

-- Primary key: order_id
