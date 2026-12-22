# M2 — 15 Mandatory Business Questions Report

**Database:** `tomato_ads.duckdb` (read-only, M1.3 validated marts)
**Reproducible script:** `analysis/02_business_questions/run_business_questions.py`
**SQL file:** `analysis/02_business_questions/business_questions.sql`
**CSV output:** `analysis/02_business_questions/business_questions_results.csv`

## Summary Answer Table

| # | Business Question | Answer | Unit |
|---|---|---|---|
| Q01 | What was total GMV over the six months? | 438146397.0 | INR |
| Q02 | How many restaurants ran Boost at least once? | 411 | restaurants |
| Q03 | What is the overall CTR of Boost? | 0.022937 | ratio |
| Q04 | What share of Boost clicks led to an order? | 0.052401 | ratio |
| Q05 | What was total ad spend? | 7774394.02 | INR |
| Q06 | What is the ROAS of Boost the way sales measures it? | 3.1099 | ratio (x) |
| Q07 | Which city has the highest CTR? | city=Ahmedabad; ctr=0.03328; clicks=73929; impressions=2221401.0 | city (CTR) |
| Q08 | Which cuisine converts clicks to orders best? | cuisine=Pizza; conversion_rate=0.059632; attributed_orders=6352; clicks=106520 | cuisine (conv rate) |
| Q09 | After launch, is the average order value different at restaurants that ran Boost? | Boost AOV=570.85 INR (182,889 orders) vs Non-Boost AOV=571.28 INR (224,917 orders); diff=-0.43 INR | INR (diff) |
| Q10 | Which week had the lowest GMV in Kolkata, and by how much did it fall? | week_num=21; week_min_date=2026-08-24 00:00:00; week_max_date=2026-08-30 00:00:00; gmv=1495020.0; prev_week_gmv=1886167.0; wow_change_inr=-391147.0; wow_change_pct=-20.74; vs_avg_inr=-289119.46 | week (INR) |
| Q11 | What share of orders were cancelled, and what share failed at payment? | total_orders=811935; cancelled_orders=32060; cancelled_share=0.039486; payment_failed_orders=12900; payment_failed_share=0.015888 | ratio |
| Q12 | Which restaurant spent the most on Boost, and how much? | restaurant_id=RCHE093; name=Che Street Food Kitchen 93; city=Chennai; cuisine=Street Food; clicks=3345; total_spend_inr=40783.67 | restaurant (INR) |
| Q13 | What share of all ad spend comes from the top 10% of advertisers? | total_advertisers=411; top_10_pct_count=42; top_10_pct_spend=1497052.76; total_spend=7774394.02; top_10_pct_share=0.192562 | ratio |
| Q14 | How did all-India GMV change in week 21 compared with week 20? | week_20_gmv=17169724.0; week_21_gmv=17270468.0; change_inr=100744.0; change_pct=0.5868; week_20_orders=30018; week_21_orders=30168 | INR (%) |
| Q15 | How many distinct customers clicked an ad and then ordered from that restaurant? | 34483 | customers |

## Validation & Sensitivity Checks

- **Q03 CTR sensitivity (viewable impressions denominator, PD-03):** `0.035242` (`3.5242%` vs total-served CTR).
- **Q06 Attributed ROAS (in-flight clicks only):** `3.0996x` (consistent with total-click attributed ROAS; confirms sales' ~3x figure is an **attributed** metric, NOT causal incremental ROAS).
- **Q13 Top 10% floor vs ceil:** top 41 restaurants = `0.188343`; top 42 restaurants (`CEIL(0.10 * 411)`) reported in Q13.
- **Q15 Window sensitivity:** 24h (`int_attribution`) vs 48h = `37,053` distinct customers vs any post-click window = `43,177` distinct customers. Excludes 397 post-dedup orders with NULL `customer_id` (D-007).

### Attribution Window Sensitivity (Q04 / Q06, Last-Click Policy)

| Window | Attributed Orders | Attributed GMV (INR) | Conv Rate | Attributed ROAS |
|---|---:|---:|---:|---:|
| 1h | 1,749 | 1,001,088.00 | 0.2173% | 0.1288x |
| 6h | 10,532 | 5,997,276.00 | 1.3085% | 0.7714x |
| 24h | 42,176 | 24,177,663.00 | 5.2401% | 3.1099x |
| 48h | 46,129 | 26,452,567.00 | 5.7312% | 3.4025x |

### Week 21 vs Week 20 Delivered GMV by City (Supporting Q14 / M4)

| City | Week 20 GMV (INR) | Week 21 GMV (INR) | Change (INR) |
|---|---:|---:|---:|
| Kolkata | 1,886,167.00 | 1,495,020.00 | -391,147.00 |
| Bengaluru | 1,932,959.00 | 1,854,873.00 | -78,086.00 |
| Hyderabad | 1,742,063.00 | 1,717,147.00 | -24,916.00 |
| Chennai | 1,956,897.00 | 1,957,696.00 | +799.00 |
| Delhi | 1,960,441.00 | 2,032,651.00 | +72,210.00 |
| Ahmedabad | 1,957,909.00 | 2,030,358.00 | +72,449.00 |
| Jaipur | 2,154,562.00 | 2,251,425.00 | +96,863.00 |
| Mumbai | 1,659,895.00 | 1,817,580.00 | +157,685.00 |
| Pune | 1,918,831.00 | 2,113,718.00 | +194,887.00 |

## Detailed Queries & Answers

### Q01: What was total GMV over the six months?

- **Definition:** SUM(items_value_inr + delivery_fee_inr - discount_inr) for delivered orders only (D-001), deduplicated (D-006).
- **Answer:** `438146397.0` (INR)

```sql
SELECT ROUND(SUM(delivered_gmv), 2) AS value
FROM fct_orders
WHERE status = 'delivered';
```

### Q02: How many restaurants ran Boost at least once?

- **Definition:** COUNT(DISTINCT restaurant_id) in dim_campaigns (restaurants with at least one campaign).
- **Answer:** `411` (restaurants)

```sql
SELECT COUNT(DISTINCT restaurant_id) AS value
FROM dim_campaigns;
```

### Q03: What is the overall CTR of Boost?

- **Definition:** Total clicks / total impressions served (D-002). Sensitivity: viewable_impressions reported in validation notes.
- **Answer:** `0.022937` (ratio)

```sql
SELECT ROUND(
    CAST((SELECT COUNT(*) FROM fct_ad_clicks) AS DOUBLE) /
    (SELECT SUM(impressions) FROM fct_ad_impressions),
    6
) AS value;
```

### Q04: What share of Boost clicks led to an order?

- **Definition:** Attributed delivered orders (24h window, same customer_id + restaurant_id, order_ts > click_ts, last-click per D-003/D-012, PD-05 approved as operational canonical policy) / total clicks.
- **Answer:** `0.052401` (ratio)

```sql
SELECT ROUND(
    CAST((SELECT COUNT(DISTINCT order_id) FROM int_attribution) AS DOUBLE) /
    (SELECT COUNT(*) FROM fct_ad_clicks),
    6
) AS value;
```

### Q05: What was total ad spend?

- **Definition:** SUM(cost_inr) from fct_ad_clicks (includes 36 pre-launch clicks = 337.97 INR).
- **Answer:** `7774394.02` (INR)

```sql
SELECT ROUND(SUM(cost_inr), 2) AS value
FROM fct_ad_clicks;
```

### Q06: What is the ROAS of Boost the way sales measures it?

- **Definition:** Attributed ROAS = SUM(attributed delivered GMV) / SUM(ad spend) under 24h last-click attribution (D-004, D-010). Strictly descriptive — NOT causal incremental ROAS.
- **Answer:** `3.1099` (ratio (x))

```sql
SELECT ROUND(
    (SELECT SUM(order_delivered_gmv) FROM int_attribution) /
    (SELECT SUM(cost_inr) FROM fct_ad_clicks),
    4
) AS value;
```

### Q07: Which city has the highest CTR?

- **Definition:** City-level clicks / impressions served (ratio of sums, D-002), using canonical restaurant_city.
- **Answer:** `city=Ahmedabad; ctr=0.03328; clicks=73929; impressions=2221401.0` (city (CTR))

```sql
WITH c AS (
    SELECT restaurant_city AS city, COUNT(*) AS clicks
    FROM fct_ad_clicks
    GROUP BY restaurant_city
),
i AS (
    SELECT restaurant_city AS city, SUM(impressions) AS impressions
    FROM fct_ad_impressions
    GROUP BY restaurant_city
)
SELECT c.city, ROUND(CAST(c.clicks AS DOUBLE) / i.impressions, 6) AS ctr,
       c.clicks, i.impressions
FROM c
INNER JOIN i ON c.city = i.city
ORDER BY ctr DESC
LIMIT 1;
```

### Q08: Which cuisine converts clicks to orders best?

- **Definition:** Cuisine-level attributed delivered orders (24h last-click) / cuisine-level clicks.
- **Answer:** `cuisine=Pizza; conversion_rate=0.059632; attributed_orders=6352; clicks=106520` (cuisine (conv rate))

```sql
WITH c AS (
    SELECT restaurant_cuisine AS cuisine, COUNT(*) AS clicks
    FROM fct_ad_clicks
    GROUP BY restaurant_cuisine
),
a AS (
    SELECT r.cuisine, COUNT(DISTINCT attr.order_id) AS attributed_orders
    FROM int_attribution attr
    INNER JOIN dim_restaurants r ON attr.restaurant_id = r.restaurant_id
    GROUP BY r.cuisine
)
SELECT c.cuisine,
       ROUND(CAST(a.attributed_orders AS DOUBLE) / c.clicks, 6) AS conversion_rate,
       a.attributed_orders, c.clicks
FROM c
INNER JOIN a ON c.cuisine = a.cuisine
ORDER BY conversion_rate DESC
LIMIT 1;
```

### Q09: After launch, is the average order value different at restaurants that ran Boost?

- **Definition:** Comparison of delivered AOV (GMV / delivered orders) on/after each city's boost_launch_date for treated (ran Boost) vs control (never ran Boost) restaurants. Descriptive comparison, NOT causal.
- **Answer:** `Boost AOV=570.85 INR (182,889 orders) vs Non-Boost AOV=571.28 INR (224,917 orders); diff=-0.43 INR` (INR (diff))

```sql
WITH treated_flag AS (
    SELECT
        r.restaurant_id,
        r.city,
        cl.boost_launch_date,
        (cp.campaign_id IS NOT NULL) AS ran_boost
    FROM dim_restaurants r
    LEFT JOIN dim_campaigns cp ON r.restaurant_id = cp.restaurant_id
    LEFT JOIN dim_cities cl ON r.city = cl.city
)
SELECT
    tf.ran_boost,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(o.delivered_gmv), 2) AS total_gmv,
    ROUND(SUM(o.delivered_gmv) / COUNT(*), 2) AS aov
FROM fct_orders o
INNER JOIN treated_flag tf ON o.restaurant_id = tf.restaurant_id
WHERE o.status = 'delivered'
  AND o.order_date >= tf.boost_launch_date
GROUP BY tf.ran_boost
ORDER BY tf.ran_boost DESC;
```

### Q10: Which week had the lowest GMV in Kolkata, and by how much did it fall?

- **Definition:** Kolkata delivered GMV grouped by project_week_number (Week 1 = 2026-04-06 to 2026-04-12, D-008/D-014); compares lowest week against immediately prior week and Kolkata weekly mean.
- **Answer:** `week_num=21; week_min_date=2026-08-24 00:00:00; week_max_date=2026-08-30 00:00:00; gmv=1495020.0; prev_week_gmv=1886167.0; wow_change_inr=-391147.0; wow_change_pct=-20.74; vs_avg_inr=-289119.46` (week (INR))

```sql
WITH weekly AS (
    SELECT
        project_week_number AS week_num,
        MIN(order_date) AS week_min_date,
        MAX(order_date) AS week_max_date,
        ROUND(SUM(delivered_gmv), 2) AS gmv
    FROM fct_orders
    WHERE city_standardized = 'Kolkata'
      AND status = 'delivered'
    GROUP BY project_week_number
),
with_lag AS (
    SELECT
        week_num,
        week_min_date,
        week_max_date,
        gmv,
        LAG(gmv) OVER (ORDER BY week_num) AS prev_week_gmv,
        ROUND(AVG(gmv) OVER (), 2) AS avg_weekly_gmv
    FROM weekly
)
SELECT
    week_num,
    week_min_date,
    week_max_date,
    gmv,
    prev_week_gmv,
    ROUND(gmv - prev_week_gmv, 2) AS wow_change_inr,
    ROUND(100.0 * (gmv - prev_week_gmv) / prev_week_gmv, 2) AS wow_change_pct,
    ROUND(gmv - avg_weekly_gmv, 2) AS vs_avg_inr
FROM with_lag
ORDER BY gmv ASC
LIMIT 1;
```

### Q11: What share of orders were cancelled, and what share failed at payment?

- **Definition:** COUNT(status = 'cancelled') / total_orders and COUNT(status = 'payment_failed') / total_orders on deduplicated fct_orders.
- **Answer:** `total_orders=811935; cancelled_orders=32060; cancelled_share=0.039486; payment_failed_orders=12900; payment_failed_share=0.015888` (ratio)

```sql
SELECT
    COUNT(*) AS total_orders,
    COUNT(*) FILTER (WHERE status = 'cancelled') AS cancelled_orders,
    ROUND(CAST(COUNT(*) FILTER (WHERE status = 'cancelled') AS DOUBLE) / COUNT(*), 6) AS cancelled_share,
    COUNT(*) FILTER (WHERE status = 'payment_failed') AS payment_failed_orders,
    ROUND(CAST(COUNT(*) FILTER (WHERE status = 'payment_failed') AS DOUBLE) / COUNT(*), 6) AS payment_failed_share
FROM fct_orders;
```

### Q12: Which restaurant spent the most on Boost, and how much?

- **Definition:** Restaurant with highest SUM(cost_inr) in fct_ad_clicks.
- **Answer:** `restaurant_id=RCHE093; name=Che Street Food Kitchen 93; city=Chennai; cuisine=Street Food; clicks=3345; total_spend_inr=40783.67` (restaurant (INR))

```sql
SELECT
    c.restaurant_id,
    r.name,
    r.city,
    r.cuisine,
    COUNT(*) AS clicks,
    ROUND(SUM(c.cost_inr), 2) AS total_spend_inr
FROM fct_ad_clicks c
INNER JOIN dim_restaurants r ON c.restaurant_id = r.restaurant_id
GROUP BY c.restaurant_id, r.name, r.city, r.cuisine
ORDER BY total_spend_inr DESC
LIMIT 1;
```

### Q13: What share of all ad spend comes from the top 10% of advertisers?

- **Definition:** Total spend from the top 10% of restaurants ranked by ad spend (CEIL(0.10 * N_advertisers), i.e., 42 of 411 restaurants) / total ad spend. Note: exact 41-restaurant floor reported in notes.
- **Answer:** `total_advertisers=411; top_10_pct_count=42; top_10_pct_spend=1497052.76; total_spend=7774394.02; top_10_pct_share=0.192562` (ratio)

```sql
WITH rest_spend AS (
    SELECT
        restaurant_id,
        SUM(cost_inr) AS spend,
        ROW_NUMBER() OVER (ORDER BY SUM(cost_inr) DESC, restaurant_id) AS rn,
        COUNT(*) OVER () AS n_adv
    FROM fct_ad_clicks
    GROUP BY restaurant_id
)
SELECT
    MAX(n_adv) AS total_advertisers,
    CAST(CEIL(0.10 * MAX(n_adv)) AS INTEGER) AS top_10_pct_count,
    ROUND(SUM(spend) FILTER (WHERE rn <= CEIL(0.10 * n_adv)), 2) AS top_10_pct_spend,
    ROUND(SUM(spend), 2) AS total_spend,
    ROUND(SUM(spend) FILTER (WHERE rn <= CEIL(0.10 * n_adv)) / SUM(spend), 6) AS top_10_pct_share
FROM rest_spend;
```

### Q14: How did all-India GMV change in week 21 compared with week 20?

- **Definition:** All-India delivered GMV in Week 21 (2026-08-24 to 2026-08-30) minus Week 20 (2026-08-17 to 2026-08-23), per D-008/D-014.
- **Answer:** `week_20_gmv=17169724.0; week_21_gmv=17270468.0; change_inr=100744.0; change_pct=0.5868; week_20_orders=30018; week_21_orders=30168` (INR (%))

```sql
WITH wk AS (
    SELECT
        project_week_number AS week_num,
        ROUND(SUM(delivered_gmv), 2) AS gmv,
        COUNT(*) FILTER (WHERE status = 'delivered') AS delivered_orders
    FROM fct_orders
    WHERE project_week_number IN (20, 21)
    GROUP BY project_week_number
)
SELECT
    MAX(CASE WHEN week_num = 20 THEN gmv END) AS week_20_gmv,
    MAX(CASE WHEN week_num = 21 THEN gmv END) AS week_21_gmv,
    ROUND(MAX(CASE WHEN week_num = 21 THEN gmv END) - MAX(CASE WHEN week_num = 20 THEN gmv END), 2) AS change_inr,
    ROUND(100.0 * (MAX(CASE WHEN week_num = 21 THEN gmv END) - MAX(CASE WHEN week_num = 20 THEN gmv END)) /
          MAX(CASE WHEN week_num = 20 THEN gmv END), 4) AS change_pct,
    MAX(CASE WHEN week_num = 20 THEN delivered_orders END) AS week_20_orders,
    MAX(CASE WHEN week_num = 21 THEN delivered_orders END) AS week_21_orders
FROM wk;
```

### Q15: How many distinct customers clicked an ad and then ordered from that restaurant?

- **Definition:** COUNT(DISTINCT customer_id) from int_attribution (24h window, same customer_id + restaurant_id, order_ts > click_ts, delivered only). Excludes 397 post-dedup orders with NULL customer_id (D-007).
- **Answer:** `34483` (customers)

```sql
SELECT COUNT(DISTINCT customer_id) AS value
FROM int_attribution;
```
