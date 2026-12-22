-- =============================================================================
-- Mart Dimension: dim_cities
-- Source: stg_restaurants (distinct canonical cities)
-- Grain: one row per city (city)
--
-- Purpose: Canonical city dimension with city-level Boost launch dates and
-- rollout groups, used to (a) normalize city references across facts and (b)
-- distinguish pre-launch clicks from campaign-attributable clicks.
--
-- Rollout (per README.md / data audit):
--   Group 1 (launch 2026-06-01): Bengaluru, Hyderabad, Pune, Chennai
--   Group 2 (launch 2026-07-27): Ahmedabad, Delhi, Jaipur, Kolkata, Mumbai
--
-- Transformations:
--   1. Distinct cities from stg_restaurants (9 canonical cities)
--   2. Assign rollout group and Boost launch date per documented launch dates
--   3. Original city names preserved; no aliases here (orders aliases resolved
--      upstream in stg_orders.city_standardized / int_orders.city_standardized)
-- =============================================================================

CREATE OR REPLACE TABLE dim_cities AS
WITH city_list AS (
    SELECT DISTINCT city
    FROM stg_restaurants
)
SELECT
    city,
    CASE
        WHEN city IN ('Bengaluru', 'Hyderabad', 'Pune', 'Chennai') THEN 1
        WHEN city IN ('Ahmedabad', 'Delhi', 'Jaipur', 'Kolkata', 'Mumbai') THEN 2
        ELSE NULL
    END AS city_group,
    CASE
        WHEN city IN ('Bengaluru', 'Hyderabad', 'Pune', 'Chennai') THEN CAST('2026-06-01' AS DATE)
        WHEN city IN ('Ahmedabad', 'Delhi', 'Jaipur', 'Kolkata', 'Mumbai') THEN CAST('2026-07-27' AS DATE)
        ELSE NULL
    END AS boost_launch_date,
    'Staggered rollout: Group 1 cities launched 2026-06-01; Group 2 cities launched 2026-07-27' AS launch_note
FROM city_list
ORDER BY city;

-- Primary key: city (one row per canonical city)
