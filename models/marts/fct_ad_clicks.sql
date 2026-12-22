-- =============================================================================
-- Mart Fact: fct_ad_clicks
-- Source: int_clicks joined to dim_cities
-- Grain: one row per click (click_id)
--
-- Purpose: Click fact table with campaign/restaurant context and explicit
-- flags separating pre-launch clicks from campaign-attributable clicks.
--
-- Pre-launch vs campaign-attributable (per UQ-05 / milestone D.4):
--   Clicks begin 2026-05-29, before the earliest city Boost launch (1 Jun 2026).
--   A click is PRE-LAUNCH when its date is strictly before its restaurant's
--   city Boost launch date — such clicks cannot be driven by a live Boost
--   campaign in that city and are excluded from attribution.
--   A click is CAMPAIGN-ATTRIBUTABLE when it occurs on/after its city's Boost
--   launch date AND falls within its campaign's flight dates inclusive
--   (campaign_start_date <= click_date <= campaign_end_date). Compare dates
--   (not raw click_ts <= campaign_end_date) so clicks on campaign_end_date
--   after 00:00:00 are not dropped. Only these clicks are eligible for
--   campaign-attributable reporting.
--   Clicks post-launch but outside any campaign flight (before
--   campaign_start_date) are flagged with is_before_campaign_start and
--   retained transparently.
--
-- Transformations:
--   1. Pass-through of int_clicks columns
--   2. Join dim_cities on restaurant_city to attach boost_launch_date
--   3. Compute is_pre_launch (click_date < boost_launch_date)
--   4. Compute is_before_campaign_start (click_date < campaign_start_date)
--   5. Compute is_campaign_attributable (post-launch AND within campaign flight dates)
--   6. No deduplication (click_id unique); no join fan-out
-- =============================================================================

CREATE OR REPLACE TABLE fct_ad_clicks AS
SELECT
    c.click_id,
    c.restaurant_id,
    c.customer_id,
    c.click_ts,
    CAST(c.click_ts AS DATE) AS click_date,
    c.campaign_id,
    c.campaign_start_date,
    c.campaign_end_date,
    c.campaign_objective,
    c.cost_inr,
    c.platform,
    c.restaurant_city,
    c.restaurant_cuisine,
    cl.boost_launch_date,
    (CAST(c.click_ts AS DATE) < cl.boost_launch_date) AS is_pre_launch,
    (CAST(c.click_ts AS DATE) < c.campaign_start_date) AS is_before_campaign_start,
    (CAST(c.click_ts AS DATE) >= cl.boost_launch_date
     AND CAST(c.click_ts AS DATE) >= c.campaign_start_date
     AND CAST(c.click_ts AS DATE) <= c.campaign_end_date) AS is_campaign_attributable
FROM int_clicks c
LEFT JOIN dim_cities cl
    ON c.restaurant_city = cl.city;

-- Primary key: click_id
