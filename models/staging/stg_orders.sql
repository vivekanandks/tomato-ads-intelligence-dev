-- =============================================================================
-- Staging Model: stg_orders
-- Source: Dataset/orders.csv
-- Grain: one row per order attempt (deduplicated by order_id)
--
-- Transformations:
--   1. Deduplicate order_ids: keep one row per order_id (removes 1,200 extra copies)
--   2. City normalization: preserve original `city`, add `city_standardized`
--   3. Parse order_ts as TIMESTAMP
--   4. Cast numeric fields to DOUBLE
--   5. Compute gmv = items_value_inr + delivery_fee_inr - discount_inr
--   6. Preserve missing customer_id (no imputation)
--
-- Data quality decisions (from analysis/r/outputs/Data_Quality_Investigation_Report.md):
--   - 1,195 exact duplicate order_ids: remove extra copy (keep one row)
--   - 5 near-duplicate order_ids: keep one copy after review (city alias or
--     customer_id NA/value differences resolve to same order attempt)
--   - 400 missing customer_id: retained, not imputed
--   - 4 city aliases normalized: Bombay→Mumbai, New Delhi→Delhi,
--     Calcutta→Kolkata, Bangalore→Bengaluru
--
-- Expected row count: 811,935 (813,135 source − 1,200 extra copies)
-- =============================================================================

CREATE OR REPLACE TABLE stg_orders AS
WITH source AS (
    SELECT
        order_id,
        restaurant_id,
        customer_id,
        city,
        order_ts,
        platform,
        app_version,
        payment_method,
        items_value_inr,
        delivery_fee_inr,
        discount_inr,
        status
    FROM read_csv_auto('Dataset/orders.csv', header=true)
),
deduped AS (
    -- Keep one row per order_id. For exact duplicates, any copy is equivalent.
    -- For near-duplicates (5 IDs), all non-order_id attributes are identical
    -- except city alias (resolves to same canonical city) or customer_id
    -- (NA vs value — same order attempt). Keeping the first row by order_ts.
    SELECT *
    FROM (
        SELECT
            source.*,
            ROW_NUMBER() OVER (
                PARTITION BY order_id
                ORDER BY customer_id IS NULL, CAST(order_ts AS TIMESTAMP)
            ) AS rn
        FROM source
    )
    WHERE rn = 1
),
normalized AS (
    SELECT
        order_id,
        restaurant_id,
        customer_id,
        city,                                              -- original, preserved
        CASE city
            WHEN 'Bombay' THEN 'Mumbai'
            WHEN 'New Delhi' THEN 'Delhi'
            WHEN 'Calcutta' THEN 'Kolkata'
            WHEN 'Bangalore' THEN 'Bengaluru'
            ELSE city
        END AS city_standardized,                          -- canonical city
        CAST(order_ts AS TIMESTAMP) AS order_ts,
        platform,
        app_version,
        payment_method,
        CAST(items_value_inr AS DOUBLE) AS items_value_inr,
        CAST(delivery_fee_inr AS DOUBLE) AS delivery_fee_inr,
        CAST(discount_inr AS DOUBLE) AS discount_inr,
        status,
        CAST(items_value_inr + delivery_fee_inr - discount_inr AS DOUBLE) AS gmv
    FROM deduped
)
SELECT
    order_id,
    restaurant_id,
    customer_id,
    city,
    city_standardized,
    order_ts,
    platform,
    app_version,
    payment_method,
    items_value_inr,
    delivery_fee_inr,
    discount_inr,
    status,
    gmv
FROM normalized;

-- ---------------------------------------------------------------------------
-- Audit table: near-duplicate order IDs (5 IDs requiring explicit review)
-- These were deduplicated (one copy kept) but are logged for traceability.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE stg_orders_duplicate_audit AS
WITH source AS (
    SELECT
        order_id,
        restaurant_id,
        customer_id,
        city,
        order_ts,
        platform,
        app_version,
        payment_method,
        items_value_inr,
        delivery_fee_inr,
        discount_inr,
        status
    FROM read_csv_auto('Dataset/orders.csv', header=true)
),
dup_groups AS (
    SELECT order_id, COUNT(*) AS n_copies
    FROM source
    GROUP BY order_id
    HAVING COUNT(*) > 1
),
near_dups AS (
    SELECT s.*, d.n_copies
    FROM source s
    INNER JOIN dup_groups d ON s.order_id = d.order_id
    WHERE s.order_id IN ('O0008197', 'O0088332', 'O0258968', 'O0657796', 'O0727467')
)
SELECT
    order_id,
    restaurant_id,
    customer_id,
    city,
    CAST(order_ts AS TIMESTAMP) AS order_ts,
    platform,
    app_version,
    payment_method,
    CAST(items_value_inr AS DOUBLE) AS items_value_inr,
    CAST(delivery_fee_inr AS DOUBLE) AS delivery_fee_inr,
    CAST(discount_inr AS DOUBLE) AS discount_inr,
    status,
    n_copies,
    'near_duplicate_resolved_in_staging' AS resolution,
    'One copy retained per order_id; city alias or customer_id NA/value difference' AS reason
FROM near_dups
ORDER BY order_id;
