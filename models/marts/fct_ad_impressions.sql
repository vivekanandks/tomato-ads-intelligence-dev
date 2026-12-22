-- =============================================================================
-- Mart Fact: fct_ad_impressions
-- Source: stg_ad_impressions joined to stg_campaigns and stg_restaurants
-- Grain: one row per campaign × date (campaign_id, date)
--
-- Purpose: Impression fact table at its native campaign × day grain, enriched
-- with campaign and restaurant/city context.
--
-- Transformations:
--   1. Join stg_ad_impressions to stg_campaigns on campaign_id (1:1 FK, no fan-out)
--   2. Join stg_campaigns to stg_restaurants on restaurant_id (1:1, no fan-out)
--   3. Preserve impressions and viewable_impressions as sourced
--   4. No deduplication (campaign_id + date unique in source)
-- =============================================================================

CREATE OR REPLACE TABLE fct_ad_impressions AS
SELECT
    i.campaign_id,
    i.date,
    i.impressions,
    i.viewable_impressions,
    cp.restaurant_id,
    r.city AS restaurant_city,
    r.cuisine AS restaurant_cuisine,
    cp.start_date AS campaign_start_date,
    cp.end_date AS campaign_end_date,
    cp.objective AS campaign_objective
FROM stg_ad_impressions i
INNER JOIN stg_campaigns cp ON i.campaign_id = cp.campaign_id
LEFT JOIN stg_restaurants r ON cp.restaurant_id = r.restaurant_id;

-- Primary key: (campaign_id, date)
