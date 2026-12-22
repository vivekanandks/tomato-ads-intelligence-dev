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
                ORDER BY customer_id IS NULL, CAST(order_ts AS TIMESTAMP), city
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
-- Lists both source copies per near-duplicate ID and explicitly flags which
-- copy was retained in stg_orders (retained_in_stg_orders = TRUE) and which
-- was excluded (retained_in_stg_orders = FALSE). The selection rule prefers
-- the copy with a non-null customer_id; for city-alias near-duplicates the
-- difference is only the city string (Bangalore vs Bengaluru), which is
-- normalized identically in city_standardized.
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
near_dup_source AS (
    SELECT s.*, d.n_copies
    FROM source s
    INNER JOIN dup_groups d ON s.order_id = d.order_id
    WHERE s.order_id IN ('O0008197', 'O0088332', 'O0258968', 'O0657796', 'O0727467')
),
stg_near_dups AS (
    SELECT * FROM stg_orders WHERE order_id IN (
        'O0008197', 'O0088332', 'O0258968', 'O0657796', 'O0727467'
    )
)
SELECT
    s.order_id,
    s.restaurant_id,
    s.customer_id,
    s.city,
    CAST(s.order_ts AS TIMESTAMP) AS order_ts,
    s.platform,
    s.app_version,
    s.payment_method,
    CAST(s.items_value_inr AS DOUBLE) AS items_value_inr,
    CAST(s.delivery_fee_inr AS DOUBLE) AS delivery_fee_inr,
    CAST(s.discount_inr AS DOUBLE) AS discount_inr,
    s.status,
    s.n_copies,
    CASE WHEN
        (s.customer_id IS NOT DISTINCT FROM stg.customer_id) AND
        (s.city IS NOT DISTINCT FROM stg.city) AND
        (CAST(s.order_ts AS TIMESTAMP) IS NOT DISTINCT FROM stg.order_ts) AND
        (s.status IS NOT DISTINCT FROM stg.status) AND
        (s.items_value_inr IS NOT DISTINCT FROM stg.items_value_inr) AND
        (s.delivery_fee_inr IS NOT DISTINCT FROM stg.delivery_fee_inr) AND
        (s.discount_inr IS NOT DISTINCT FROM stg.discount_inr)
    THEN TRUE ELSE FALSE END AS retained_in_stg_orders,
    'near_duplicate_resolved_in_staging' AS resolution,
    'One copy retained per order_id; city alias or customer_id NA/value difference' AS reason
FROM near_dup_source s
LEFT JOIN stg_near_dups stg ON s.order_id = stg.order_id
ORDER BY s.order_id, s.customer_id IS NULL;
