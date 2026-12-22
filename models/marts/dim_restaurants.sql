-- =============================================================================
-- Mart Dimension: dim_restaurants
-- Source: stg_restaurants
-- Grain: one row per restaurant (restaurant_id)
--
-- Purpose: Restaurant dimension for the analytical star schema. Pass-through of
-- the staging restaurants table with no data alteration; primary key is
-- restaurant_id.
--
-- Transformations:
--   1. Preserve all source columns and data types
--   2. No deduplication (restaurant_id is unique in source)
--   3. No imputation of missing values
-- =============================================================================

CREATE OR REPLACE TABLE dim_restaurants AS
SELECT
    restaurant_id,
    name,
    city,
    cuisine,
    rating,
    avg_item_price,
    onboarded_at
FROM stg_restaurants;

-- Primary key: restaurant_id
