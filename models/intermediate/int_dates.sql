-- =============================================================================
-- Intermediate Model: int_dates
-- Source: stg_calendar (for festival info), generated date range
-- Grain: one row per calendar date
--
-- Purpose: Consistent date and reporting-week dimension for all downstream
-- models. Week numbering follows the project definition (not ISO weeks):
--   Week 1 = 2026-04-06 to 2026-04-12 (dataset start, Monday)
--   Week N = consecutive 7-day windows from Week 1
--   Week 20 = 2026-08-17 to 2026-08-23
--   Week 21 = 2026-08-24 to 2026-08-30
--
-- Festival info: is_festival is TRUE if ANY city marks the date as a festival;
-- festival_names aggregates distinct festival names across cities for that date.
-- City/date grain festival data remains in stg_calendar; this table does NOT
-- create duplicate date rows.
-- =============================================================================

CREATE OR REPLACE TABLE int_dates AS
WITH RECURSIVE date_range AS (
    -- Generate all dates from the dataset start to end
    SELECT CAST('2026-04-06' AS DATE) AS date
    UNION ALL
    SELECT date + INTERVAL 1 DAY
    FROM date_range
    WHERE date < CAST('2026-10-04' AS DATE)
),
festival_agg AS (
    -- Aggregate festival info across cities (calendar is city × date grain)
    SELECT
        date,
        MAX(CASE WHEN is_festival THEN TRUE ELSE FALSE END) AS is_festival,
        string_agg(DISTINCT festival_name, ' | ') AS festival_names
    FROM stg_calendar
    GROUP BY date
)
SELECT
    d.date,
    EXTRACT(YEAR FROM d.date) AS year,
    EXTRACT(MONTH FROM d.date) AS month,
    EXTRACT(QUARTER FROM d.date) AS quarter,
    EXTRACT(DAY FROM d.date) AS day,
    EXTRACT(DOW FROM d.date) AS weekday_number,       -- 0=Sunday, 1=Monday, ..., 6=Saturday (DuckDB)
    CASE EXTRACT(DOW FROM d.date)
        WHEN 0 THEN 'Sunday'
        WHEN 1 THEN 'Monday'
        WHEN 2 THEN 'Tuesday'
        WHEN 3 THEN 'Wednesday'
        WHEN 4 THEN 'Thursday'
        WHEN 5 THEN 'Friday'
        WHEN 6 THEN 'Saturday'
    END AS weekday_name,
    -- Week start (Monday) and end (Sunday) for each project week.
    -- DuckDB EXTRACT(DOW) returns 0=Sunday..6=Saturday; offset to Monday.
    CAST(d.date - ((EXTRACT(DOW FROM d.date)::INTEGER + 6) % 7) * INTERVAL 1 DAY AS DATE) AS week_start,
    CAST(d.date - ((EXTRACT(DOW FROM d.date)::INTEGER + 6) % 7) * INTERVAL 1 DAY + 6 * INTERVAL 1 DAY AS DATE) AS week_end,
    -- Project reporting week number: Week 1 starts 2026-04-06 (Monday).
    -- Use FLOOR (not ::INTEGER which rounds) for integer division.
    CAST(FLOOR((d.date - CAST('2026-04-06' AS DATE)) / 7) AS INTEGER) + 1 AS project_week_number,
    COALESCE(f.is_festival, FALSE) AS is_festival,
    f.festival_names
FROM date_range d
LEFT JOIN festival_agg f ON d.date = f.date
ORDER BY d.date;
