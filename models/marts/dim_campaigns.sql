-- =============================================================================
-- Mart Dimension: dim_campaigns
-- Source: stg_campaigns joined to stg_restaurants (1:1, no fan-out)
-- Grain: one row per campaign (campaign_id)
--
-- Purpose: Campaign dimension with restaurant/city context and campaign flight
-- dates, used to (a) dimension ad clicks and impressions and (b) determine
-- whether a click falls within a live campaign window.
--
-- Transformations:
--   1. Join stg_campaigns to stg_restaurants on restaurant_id (1:1 FK, no fan-out)
--   2. Compute campaign_duration_days = end_date - start_date + 1
--   3. Preserve all source columns
-- =============================================================================

CREATE OR REPLACE TABLE dim_campaigns AS
SELECT
    cp.campaign_id,
    cp.restaurant_id,
    r.city AS restaurant_city,
    r.cuisine AS restaurant_cuisine,
    cp.start_date AS campaign_start_date,
    cp.end_date AS campaign_end_date,
    cp.cpc_bid_inr,
    cp.daily_budget_inr,
    cp.objective,
    CAST(cp.end_date - cp.start_date + 1 AS INTEGER) AS campaign_duration_days
FROM stg_campaigns cp
LEFT JOIN stg_restaurants r ON cp.restaurant_id = r.restaurant_id;

-- Primary key: campaign_id
