-- =============================================================================
-- Staging Model: stg_calendar
-- Source: Dataset/calendar.csv
-- Grain: city × date
--
-- Transformations:
--   1. Parse date as DATE
--   2. Cast rain_mm to DOUBLE
--   3. Parse is_festival as BOOLEAN
--   4. Preserve festival_name (blank on non-festival days — structural, not imputed)
-- =============================================================================

CREATE OR REPLACE TABLE stg_calendar AS
SELECT
    CAST(date AS DATE) AS date,
    city,
    CAST(rain_mm AS DOUBLE) AS rain_mm,
    CASE
        WHEN CAST(is_festival AS VARCHAR) IN ('true', 'True', '1', 'yes') THEN TRUE
        ELSE FALSE
    END AS is_festival,
    festival_name
FROM read_csv_auto('Dataset/calendar.csv', header=true);
