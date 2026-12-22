-- =============================================================================
-- Staging Model: stg_ad_clicks
-- Source: Dataset/ad_clicks.csv
-- Grain: one row per Boost click
--
-- Transformations:
--   1. Parse click_ts as TIMESTAMP
--   2. Cast cost_inr to DOUBLE
--   3. Preserve all source fields
--   4. No deduplication (click_id is unique per source data)
--
-- Notes:
--   - Clicks begin 2026-05-29 (before Boost city launch dates) — pre-launch
--     activity is preserved as-is (see UQ-05 in PROJECT_LEDGER.md)
--   - All campaign_ids and restaurant_ids join validly (0 invalid references)
-- =============================================================================

CREATE OR REPLACE TABLE stg_ad_clicks AS
SELECT
    click_id,
    restaurant_id,
    customer_id,
    CAST(click_ts AS TIMESTAMP) AS click_ts,
    campaign_id,
    CAST(cost_inr AS DOUBLE) AS cost_inr,
    platform
FROM read_csv_auto('Dataset/ad_clicks.csv', header=true);
