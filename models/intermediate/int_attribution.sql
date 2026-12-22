-- =============================================================================
-- Intermediate Model: int_attribution
-- Sources: int_clicks, int_orders
-- Grain: one row per attributed click→order pair (each order at most once)
--
-- Purpose: Link advertising clicks to observed delivered orders using the
-- documented attribution methodology (METRIC_DEFINITIONS.md, D-003).
--
-- Attribution rules (all must hold):
--   1. Same customer_id (click.customer_id = order.customer_id)
--   2. Same restaurant_id (click.restaurant_id = order.restaurant_id)
--   3. Click precedes order (order_ts > click_ts)
--   4. Order occurs within attribution window after click (default 24h)
--   5. Only delivered orders qualify for attributed GMV (D-001)
--   6. Missing customer_id cannot be matched (D-007)
--
-- Multi-match policy (operational default, recorded as PD-05):
--   - Multiple qualifying clicks for one order → last-click wins
--     (most recent click_ts before order_ts within the window)
--   - One click may qualify for multiple orders (each order attributed
--     independently; click spend attributed against each order's GMV)
--
-- Attribution window: defined once in the `config` CTE for sensitivity
-- analysis (1h, 6h, 24h, 48h). Change the value in config to retest.
--
-- Output: click-level and order-level identifiers preserved for traceability.
-- Attributed ROAS is kept distinct from incremental ROAS (D-010).
-- =============================================================================

CREATE OR REPLACE TABLE int_attribution AS
WITH config AS (
    -- Attribution window in hours. Change for sensitivity analysis:
    -- 1, 6, 24 (canonical per D-003), or 48.
    SELECT 24 AS attribution_window_hours
),
click_order_pairs AS (
    -- All qualifying click→order pairs within the attribution window
    SELECT
        c.click_id,
        o.order_id,
        c.click_ts,
        o.order_ts,
        c.cost_inr AS click_cost,
        o.delivered_gmv AS order_delivered_gmv,
        c.customer_id,
        c.restaurant_id,
        -- Hours between click and order (positive, since order > click)
        EPOCH(o.order_ts - c.click_ts) / 3600.0 AS hours_between,
        ROW_NUMBER() OVER (
            PARTITION BY o.order_id
            ORDER BY c.click_ts DESC
        ) AS click_rank_for_order  -- 1 = most recent qualifying click (last-click)
    FROM int_clicks c
    CROSS JOIN config cfg
    INNER JOIN int_orders o
        ON c.customer_id = o.customer_id          -- rule 1: same customer
        AND c.restaurant_id = o.restaurant_id     -- rule 2: same restaurant
        AND o.order_ts > c.click_ts               -- rule 3: click precedes order
        AND o.order_ts <= c.click_ts + cfg.attribution_window_hours * INTERVAL 1 HOUR  -- rule 4
    WHERE c.customer_id IS NOT NULL               -- rule 6: no NULL customer match
      AND o.status = 'delivered'                  -- rule 5: delivered only
),
attributed_orders AS (
    -- Last-click policy: each order attributed to at most one click (rank = 1)
    SELECT *
    FROM click_order_pairs
    WHERE click_rank_for_order = 1
)
SELECT
    click_id,
    order_id,
    click_ts,
    order_ts,
    click_cost,
    order_delivered_gmv,
    customer_id,
    restaurant_id,
    hours_between,
    click_rank_for_order
FROM attributed_orders
ORDER BY order_id, click_id;
