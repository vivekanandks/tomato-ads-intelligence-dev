-- =============================================================================
-- Staging Model: stg_restaurants
-- Source: Dataset/restaurants.csv
-- Grain: one row per restaurant
--
-- Transformations:
--   1. Parse onboarded_at as DATE
--   2. Cast rating and avg_item_price to DOUBLE
--   3. Preserve all source fields
-- =============================================================================

CREATE OR REPLACE TABLE stg_restaurants AS
SELECT
    restaurant_id,
    name,
    city,
    cuisine,
    CAST(rating AS DOUBLE) AS rating,
    CAST(avg_item_price AS DOUBLE) AS avg_item_price,
    CAST(onboarded_at AS DATE) AS onboarded_at
FROM read_csv_auto('Dataset/restaurants.csv', header=true);
