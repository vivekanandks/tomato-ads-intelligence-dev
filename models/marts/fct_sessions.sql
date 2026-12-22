-- =============================================================================
-- Mart Fact: fct_sessions
-- Source: stg_sessions
-- Grain: one row per city × date × platform × app_version (city, date,
-- platform, app_version)
--
-- Purpose: Session fact table (traffic proxy) for GMV decomposition and
-- mart_daily_metrics. Pass-through of stg_sessions with no data alteration.
--
-- Transformations:
--   1. Pass-through of all stg_sessions columns
--   2. No deduplication (city + date + platform + app_version unique in source)
--   3. No imputation of missing values
-- =============================================================================

CREATE OR REPLACE TABLE fct_sessions AS
SELECT
    city,
    date,
    platform,
    app_version,
    sessions
FROM stg_sessions;

-- Primary key: (city, date, platform, app_version)
