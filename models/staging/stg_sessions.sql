-- =============================================================================
-- Staging Model: stg_sessions
-- Source: Dataset/sessions.csv
-- Grain: city × date × platform × app_version
--
-- Transformations:
--   1. Parse date as DATE
--   2. Cast sessions to INTEGER
--   3. Preserve all source fields
-- =============================================================================

CREATE OR REPLACE TABLE stg_sessions AS
SELECT
    city,
    CAST(date AS DATE) AS date,
    platform,
    app_version,
    CAST(sessions AS INTEGER) AS sessions
FROM read_csv_auto('Dataset/sessions.csv', header=true);
