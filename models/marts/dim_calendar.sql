-- =============================================================================
-- Mart Dimension: dim_calendar
-- Source: stg_calendar
-- Grain: one row per city × date (city, date)
--
-- Purpose: Calendar dimension with weather and festival flags at city × day
-- grain, used for mart_daily_metrics and the week-21 root-cause analysis.
--
-- Transformations:
--   1. Pass-through of stg_calendar (city × date grain)
--   2. No aggregation; city/date grain festival data preserved as-is
--   3. festival_name preserved as-is (empty/NULL on non-festival days)
-- =============================================================================

CREATE OR REPLACE TABLE dim_calendar AS
SELECT
    date,
    city,
    rain_mm,
    is_festival,
    festival_name
FROM stg_calendar;

-- Primary key: (city, date)
