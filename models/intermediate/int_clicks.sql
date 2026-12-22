-- =============================================================================
-- Intermediate Model: int_clicks
-- Source: stg_ad_clicks (joined to stg_campaigns and stg_restaurants for context)
-- Grain: one row per click (click_id)
--
-- Purpose: Clean click-level analytical dataset with campaign and restaurant
-- context. All pre-launch clicks are preserved (see UQ-05: clicks begin
-- 2026-05-29, before earliest city launch date of 2026-06-01).
--
-- Transformations:
--   1. Preserve all stg_ad_clicks columns
--   2. Derive click_date from click_ts
--   3. Join to stg_campaigns for campaign context (start_date, end_date, objective)
--   4. Join to stg_restaurants for restaurant context (city, cuisine)
--   5. No deduplication; click_id is unique in source
--   6. Joins are 1:1 (click.campaign_id → campaigns.campaign_id,
--      click.restaurant_id → restaurants.restaurant_id), so no join fan-out
-- =============================================================================

CREATE OR REPLACE TABLE int_clicks AS
SELECT
    c.click_id,
    c.restaurant_id,
    c.customer_id,
    CAST(c.click_ts AS TIMESTAMP) AS click_ts,
    CAST(c.click_ts AS DATE) AS click_date,
    c.campaign_id,
    cp.start_date AS campaign_start_date,
    cp.end_date AS campaign_end_date,
    cp.objective AS campaign_objective,
    c.cost_inr,
    c.platform,
    r.city AS restaurant_city,
    r.cuisine AS restaurant_cuisine
FROM stg_ad_clicks c
LEFT JOIN stg_campaigns cp ON c.campaign_id = cp.campaign_id
LEFT JOIN stg_restaurants r ON c.restaurant_id = r.restaurant_id;
