-- =============================================================================
-- Staging Model: stg_campaigns
-- Source: Dataset/campaigns.csv
-- Grain: one row per Boost campaign
--
-- Transformations:
--   1. Parse start_date and end_date as DATE
--   2. Cast cpc_bid_inr and daily_budget_inr to DOUBLE
--   3. Preserve all source fields
-- =============================================================================

CREATE OR REPLACE TABLE stg_campaigns AS
SELECT
    campaign_id,
    restaurant_id,
    CAST(start_date AS DATE) AS start_date,
    CAST(end_date AS DATE) AS end_date,
    CAST(cpc_bid_inr AS DOUBLE) AS cpc_bid_inr,
    CAST(daily_budget_inr AS DOUBLE) AS daily_budget_inr,
    objective
FROM read_csv_auto('Dataset/campaigns.csv', header=true);
