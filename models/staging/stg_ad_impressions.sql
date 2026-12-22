-- =============================================================================
-- Staging Model: stg_ad_impressions
-- Source: Dataset/ad_impressions.csv
-- Grain: campaign_id × date
--
-- Transformations:
--   1. Parse date as DATE
--   2. Cast impressions and viewable_impressions to INTEGER
--   3. Preserve all source fields
-- =============================================================================

CREATE OR REPLACE TABLE stg_ad_impressions AS
SELECT
    campaign_id,
    CAST(date AS DATE) AS date,
    CAST(impressions AS INTEGER) AS impressions,
    CAST(viewable_impressions AS INTEGER) AS viewable_impressions
FROM read_csv_auto('Dataset/ad_impressions.csv', header=true);
