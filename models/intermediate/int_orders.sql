-- =============================================================================
-- Intermediate Model: int_orders
-- Source: stg_orders
-- Grain: one row per order (order_id)
--
-- Purpose: Clean, consistent order-level analytical dataset built on top of
-- the deduplicated, city-normalized staging orders.
--
-- Transformations:
--   1. Preserve all stg_orders columns
--   2. Derive order_date from order_ts
--   3. Create delivered_gmv: GMV only for delivered orders, NULL otherwise
--      (per D-001: GMV = items_value + delivery_fee - discount, delivered only)
--   4. Retain non-delivered orders for cancellation/payment-failure analysis
--   5. Retain missing customer_id (not imputed) -- affects Q15 only (D-007)
--   6. Preserve original city and city_standardized for traceability
-- =============================================================================

CREATE OR REPLACE TABLE int_orders AS
SELECT
    order_id,
    restaurant_id,
    customer_id,
    city,
    city_standardized,
    CAST(order_ts AS TIMESTAMP) AS order_ts,
    CAST(order_ts AS DATE) AS order_date,
    platform,
    app_version,
    payment_method,
    items_value_inr,
    delivery_fee_inr,
    discount_inr,
    status,
    gmv,
    CASE WHEN status = 'delivered' THEN gmv ELSE NULL END AS delivered_gmv
FROM stg_orders;
